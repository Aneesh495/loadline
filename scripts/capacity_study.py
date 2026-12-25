"""Native bounded power-relief optimization and independent schedule witness."""
import math
import time

from instance import require
from robust_transport import ROBUST_FIELDS,WITNESS_FIELDS,validate_robust,verify_robust
from frontier_study import bounds,score
from transport import ROOT,solve_model

EXTRA={"max_relief","phase","fixed_relief","fixed_cost"}


def with_relief(data,relief):
    return data|{"scenario_power_capacity":[[min(1000,c+relief) for c in row]
                                            for row in data["scenario_power_capacity"]]}


def validate_limit(data,limit):
    validate_robust(data)
    require(type(limit) is int and 0<=limit<=1000,"invalid maximum power relief")
    # The complete range of native costs must fit the existing integer domain.
    validate_robust(with_relief(data,limit))


def common(data):
    return {k:data[k] for k in ROBUST_FIELDS}


def validate_phase(data):
    require(isinstance(data,dict) and set(data)==ROBUST_FIELDS|EXTRA,"invalid capacity phase")
    d=common(data); limit=data["max_relief"]
    validate_limit(d,limit)
    require(type(data["phase"]) is int and 1<=data["phase"]<=3,"invalid phase")
    require(type(data["fixed_relief"]) is int and 0<=data["fixed_relief"]<=limit,"invalid fixed relief")
    require(type(data["fixed_cost"]) is int and 0<=data["fixed_cost"]<=bounds(with_relief(d,limit))[0],
            "invalid fixed cost")
    return data


def witness(data,point,limit):
    require(isinstance(point,dict) and set(point)==WITNESS_FIELDS|{"relief"},"invalid capacity witness fields")
    require(all(type(point[k]) is int for k in ("relief","worst_charge","weighted_charge","makespan","objective")),
            "invalid capacity witness metric")
    relief=point["relief"]
    require(0<=relief<=limit,"relief exceeds bound")
    basic={k:point[k] for k in WITNESS_FIELDS}
    cost,_,span=score(data,basic)
    verify_robust(with_relief(data,relief),basic|{"objective":cost*(data["horizon"]+1)+span})
    required=max(0,max(load-cap for row in data["scenario_power_capacity"]
                       for load,cap in zip(point["load"],row,strict=True)))
    require(relief==required,"reported relief mismatch")
    return relief,cost,span


def verify_phase(data,point):
    validate_phase(data)
    v=witness(common(data),point,data["max_relief"])
    phase=data["phase"]
    require(phase==1 or v[0]==data["fixed_relief"],"point violates fixed relief")
    require(phase<3 or v[1]==data["fixed_cost"],"point violates fixed cost")
    require(point["objective"]==v[phase-1],"capacity objective mismatch")
    return (v[phase-1],)


def capacity(data,*,max_relief,mzn="minizinc",solver="gecode",timeout=30):
    validate_limit(data,max_relief)
    require(type(timeout) is int and 1<=timeout<=120,"invalid solver timeout")
    deadline=time.monotonic()+timeout
    def run(phase,relief=0,cost=0):
        remaining=deadline-time.monotonic()
        require(remaining>0,"capacity study timeout, no verified result")
        return solve_model(data|{"max_relief":max_relief,"phase":phase,"fixed_relief":relief,"fixed_cost":cost},
                           mzn=mzn,solver=solver,timeout=min(timeout,math.ceil(remaining)),
                           model=ROOT/"models/capacity.mzn",validator=validate_phase,verifier=verify_phase)
    first=run(1)
    if first["status"]=="infeasible":
        return {"status":"infeasible-within-limit","max_relief":max_relief,"solution":None}
    relief=first["solution"]["relief"]
    second=run(2,relief)
    require(second["status"]=="optimal","inconsistent fixed relief phase")
    cost=score(data,second["solution"])[0]
    third=run(3,relief,cost)
    require(third["status"]=="optimal","inconsistent fixed cost phase")
    return {"status":"optimal","max_relief":max_relief,"solution":third["solution"]}


def verify_capacity(data,report):
    require(isinstance(report,dict) and set(report)=={"status","max_relief","solution"} and report["status"]=="optimal",
            "no independently verifiable capacity witness")
    validate_limit(data,report["max_relief"])
    if not isinstance(report["solution"],dict):
        raise ValueError("invalid capacity solution")
    result=witness(data,report["solution"],report["max_relief"])
    require(report["solution"]["objective"]==result[2],"final capacity objective mismatch")
    return result
