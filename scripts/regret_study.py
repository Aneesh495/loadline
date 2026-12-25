"""Native minimax-regret scenario workbench and independent receipt witness."""
import math
import time

from instance import require
from pool_transport import solve_pool, verify_pool_schedule
from robust_transport import ROBUST_FIELDS, WITNESS_FIELDS, scenario_instance, validate_robust, verify_robust
from transport import ROOT, solve_model


def validate_regret(data):
    require(isinstance(data,dict) and set(data)==ROBUST_FIELDS|{"scenario_optima"},"invalid regret instance")
    common={k:data[k] for k in ROBUST_FIELDS}
    validate_robust(common)
    optima=data["scenario_optima"]
    require(isinstance(optima,list) and len(optima)==data["scenarios"],"invalid scenario optima length")
    for i,value in enumerate(optima):
        scenario=scenario_instance(common,i)
        bound=sum(a*b for a,b in zip(scenario["power_capacity"],scenario["tariff"],strict=True))
        require(type(value) is int and 0<=value<=bound,"invalid scenario optimum")
    return data


def verify_regret(data,solution):
    validate_regret(data)
    require(isinstance(solution,dict) and set(solution)==WITNESS_FIELDS|{"scenario_regrets","worst_regret","weighted_regret"},
            "invalid regret witness fields")
    common={k:data[k] for k in ROBUST_FIELDS}
    basic={k:solution[k] for k in WITNESS_FIELDS}
    cost=solution["worst_charge"] if data["objective_mode"]==1 else solution["weighted_charge"]
    require(type(cost) is int and type(solution["makespan"]) is int,"invalid robust witness objective")
    basic["objective"]=cost*(data["horizon"]+1)+solution["makespan"]
    verify_robust(common,basic)
    regrets=[c-o for c,o in zip(solution["scenario_charges"],data["scenario_optima"],strict=True)]
    require(all(x>=0 for x in regrets) and isinstance(solution["scenario_regrets"],list) and
            all(type(x) is int for x in solution["scenario_regrets"]) and solution["scenario_regrets"]==regrets,
            "scenario regret mismatch or better-than-optimum witness")
    worst=max(regrets)
    weighted=sum(w*r for w,r in zip(data["weights"],regrets,strict=True))
    for k,v in (("worst_regret",worst),("weighted_regret",weighted),("objective",worst*(data["horizon"]+1)+solution["makespan"])):
        require(type(solution[k]) is int and solution[k]==v,f"reported {k} mismatch")
    return worst,solution["makespan"]


def study(data,*,mzn="minizinc",solver="gecode",timeout=30):
    validate_robust(data)
    require(type(timeout) is int and 1<=timeout<=120,"invalid solver timeout")
    deadline=time.monotonic()+timeout
    def options():
        left=deadline-time.monotonic()
        require(left>0,"regret study timeout, no verified result")
        return dict(mzn=mzn,solver=solver,timeout=min(timeout,math.ceil(left)))
    optima=[]
    for i in range(data["scenarios"]):
        single=solve_pool(scenario_instance(data,i),**options())
        if single["status"]!="optimal":
            return dict(status="infeasible-scenario",scenario=i+1,scenario_optima=optima,solution=None)
        optima.append(single["solution"])
    derived=data|{"scenario_optima":[v["charge"] for v in optima]}
    result=solve_model(derived,**options(),model=ROOT/"models/regret.mzn",validator=validate_regret,verifier=verify_regret)
    return dict(status="optimal" if result["status"]=="optimal" else "infeasible-shared",
                scenario_optima=optima,solution=result["solution"])


def verify_study_result(data,result):
    validate_robust(data)
    require(isinstance(result,dict) and set(result)=={"status","scenario_optima","solution"} and
            result["status"]=="optimal","no independently verifiable feasible regret witness")
    rows=result["scenario_optima"]
    require(isinstance(rows,list) and len(rows)==data["scenarios"],"invalid scenario witness count")
    for i,row in enumerate(rows):
        verify_pool_schedule(scenario_instance(data,i),row)
    return verify_regret(data|{"scenario_optima":[row["charge"] for row in rows]},result["solution"])
