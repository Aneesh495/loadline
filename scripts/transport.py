"""Run the native optimizer and independently verify every reported schedule.

A feasible witness can be checked independently, but optimality/infeasibility
is a statement of the actual solver's completed search. Unknown or incomplete
output is never represented as an optimal schedule.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

from instance import require, strict_json, validate

ROOT = Path(__file__).resolve().parents[1]
MAX_OUTPUT = 1 << 20
SOLUTION_FIELDS = {"starts","load","charge","makespan","objective"}


def verify_schedule(data, solution):
    require(isinstance(solution, dict) and set(solution) == SOLUTION_FIELDS, "invalid solution fields")
    n, h = data["n"], data["horizon"]
    starts = solution["starts"]
    require(isinstance(starts,list) and len(starts)==n and all(type(s) is int for s in starts), "invalid start vector")
    end = [s+d for s,d in zip(starts,data["duration"],strict=True)]
    for i in range(n):
        require(data["release"][i] <= starts[i] < end[i] <= data["deadline"][i], "schedule violates window")
    for a,b in zip(data["predecessor"],data["successor"],strict=True):
        require(end[a-1] <= starts[b-1], "schedule violates precedence")
    # Difference arrays sum each half-open interval independently of the
    # MiniZinc activity matrix and avoid recomputing its exact encoding.
    loads = {}
    for resource in ("cpu","memory","power"):
        changes=[0]*(h+2)
        for s,f,d in zip(starts,end,data[resource],strict=True):
            changes[s]+=d
            changes[f]-=d
        current=0
        rows=[]
        for slot in range(1,h+1):
            current+=changes[slot]
            require(0 <= current <= data[resource+"_capacity"][slot-1],f"schedule exceeds {resource} capacity")
            rows.append(current)
        loads[resource]=rows
    charge=sum(a*b for a,b in zip(loads["power"],data["tariff"],strict=True))
    makespan=max(end)-1
    reported=solution["load"]
    require(isinstance(reported,list) and all(type(x) is int for x in reported) and reported==loads["power"],
            "reported load mismatch")
    for field,value in (("charge",charge),("makespan",makespan),("objective",charge*(h+1)+makespan)):
        require(type(solution[field]) is int and solution[field]==value, f"reported {field} mismatch")
    return charge,makespan


def parse_result(data, text, *, validator=validate, verifier=verify_schedule):
    validator(data)
    require(isinstance(text,str) and len(text.encode("utf-8")) <= MAX_OUTPUT,"solver output exceeds limit")
    lines=text.strip().splitlines()
    require(bool(lines),"missing solver terminal result")
    if lines==["=====UNSATISFIABLE====="]:
        return {"status":"infeasible","solution":None}
    require(lines[-1]=="==========","solver did not establish a completed optimum")
    rows=lines[:-1]
    require(len(rows)>=2 and len(rows)%2==0,"invalid solution framing")
    best=None
    previous=None
    for i in range(0,len(rows),2):
        require(rows[i+1]=="----------","invalid solution separator")
        candidate=strict_json(rows[i])
        score=verifier(data,candidate)
        require(previous is None or score<=previous,"solver solution objective increased")
        previous=score
        best=candidate
    return {"status":"optimal","solution":best}


def solve(data, *, mzn="minizinc", solver="gecode", timeout=30):
    return solve_model(data,mzn=mzn,solver=solver,timeout=timeout,
                       model=ROOT/"models/plan.mzn",validator=validate,verifier=verify_schedule)


def solve_model(data, *, mzn, solver, timeout, model, validator, verifier):
    validator(data)
    require(type(timeout) is int and 1<=timeout<=120,"invalid solver timeout")
    require(solver in ("gecode","coin-bc"),"unsupported solver")
    with tempfile.TemporaryDirectory(prefix="loadline-") as root:
        root=Path(root)
        snapshot=root/"instance.json"
        snapshot.write_text(json.dumps(data,separators=(",",":")),encoding="utf-8")
        # Native command line is a fixed token vector, not a shell.
        with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
            proc=subprocess.Popen([mzn,"--solver",solver,str(model),str(snapshot)],
                                  stdout=out,stderr=err)
            deadline=time.monotonic()+timeout
            try:
                while proc.poll() is None:
                    if time.monotonic()>=deadline:
                        raise ValueError("solver timeout, no verified result")
                    if max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)>MAX_OUTPUT:
                        raise ValueError("solver output exceeds limit")
                    time.sleep(.025)
                require(time.monotonic()<deadline,"solver timeout, no verified result")
                require(max(os.fstat(out.fileno()).st_size,os.fstat(err.fileno()).st_size)<=MAX_OUTPUT,
                        "solver output exceeds limit")
                require(proc.returncode==0,"solver exited unsuccessfully")
                out.seek(0)
                result=parse_result(data,out.read(MAX_OUTPUT+1).decode("utf-8"),validator=validator,verifier=verifier)
                require(time.monotonic()<deadline,"solver timeout, no verified result")
                return result
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
