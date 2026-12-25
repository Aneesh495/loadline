"""Bounded robust scenario transport plus independent feasibility witness.

The native model chooses a single schedule and objective. Host-side work
validates input shapes and independently checks the reported fixed witness.
"""
from instance import require
from pool_transport import POOL_FIELDS, validate_pool, verify_pool_schedule
from transport import ROOT, solve_model

SCENARIO_FIELDS=("pool_cpu_capacity","pool_memory_capacity","power_capacity","tariff")
COMMON_FIELDS=POOL_FIELDS-set(SCENARIO_FIELDS)
ROBUST_FIELDS=COMMON_FIELDS|{"scenarios","weights","objective_mode"}|{"scenario_"+x for x in SCENARIO_FIELDS}
WITNESS_FIELDS={"starts","pools","load","scenario_charges","worst_charge","weighted_charge","peak_load","makespan","objective"}


def scenario_instance(data,index):
    return {k:data[k] for k in COMMON_FIELDS}|{k:data["scenario_"+k][index] for k in SCENARIO_FIELDS}


def validate_robust(data):
    require(isinstance(data,dict) and set(data)==ROBUST_FIELDS,"invalid robust instance fields")
    count=data["scenarios"]
    require(type(count) is int and 1<=count<=8,"invalid scenario count")
    require(type(data["objective_mode"]) is int and data["objective_mode"] in (1,2),"invalid objective mode")
    weights=data["weights"]
    require(isinstance(weights,list) and len(weights)==count and
            all(type(w) is int and 1<=w<=100 for w in weights),"invalid scenario weights")
    for name in SCENARIO_FIELDS:
        values=data["scenario_"+name]
        require(isinstance(values,list) and len(values)==count,f"invalid scenario {name} count")
    bounds=[]
    for i in range(count):
        single=validate_pool(scenario_instance(data,i))
        bounds.append(sum(c*t for c,t in zip(single["power_capacity"],single["tariff"],strict=True)))
    weighted=sum(w*b for w,b in zip(weights,bounds,strict=True))
    cost=max(bounds) if data["objective_mode"]==1 else weighted
    h=data["horizon"]
    require(weighted<=1_000_000_000 and cost*(h+1)+h<=1_000_000_000,
            "robust objective exceeds supported exact solver domain")
    return data


def verify_robust(data,solution):
    validate_robust(data)
    require(isinstance(solution,dict) and set(solution)==WITNESS_FIELDS,"invalid robust witness fields")
    require(isinstance(solution["load"],list) and len(solution["load"])==data["horizon"]
            and all(type(v) is int and 0<=v<=1000 for v in solution["load"]),"invalid robust load")
    require(type(solution["makespan"]) is int and 1<=solution["makespan"]<=data["horizon"],"invalid robust makespan")
    charges=[]
    for i in range(data["scenarios"]):
        single=scenario_instance(data,i)
        charge=sum(v*t for v,t in zip(solution["load"],single["tariff"],strict=True))
        basic={k:solution[k] for k in ("starts","pools","load","makespan")}
        basic.update(charge=charge,objective=charge*(data["horizon"]+1)+solution["makespan"])
        verify_pool_schedule(single,basic)
        charges.append(charge)
    require(isinstance(solution["scenario_charges"],list) and all(type(x) is int for x in solution["scenario_charges"])
            and solution["scenario_charges"]==charges,"scenario charge mismatch")
    worst=max(charges)
    weighted=sum(w*c for w,c in zip(data["weights"],charges,strict=True))
    cost=worst if data["objective_mode"]==1 else weighted
    makespan=solution["makespan"]
    for k,value in (("worst_charge",worst),("weighted_charge",weighted),("peak_load",max(solution["load"])),
                    ("objective",cost*(data["horizon"]+1)+makespan)):
        require(type(solution[k]) is int and solution[k]==value,f"reported robust {k} mismatch")
    return cost,makespan


def solve_robust(data,*,mzn="minizinc",solver="gecode",timeout=30):
    return solve_model(data,mzn=mzn,solver=solver,timeout=timeout,model=ROOT/"models/robust.mzn",
                       validator=validate_robust,verifier=verify_robust)
