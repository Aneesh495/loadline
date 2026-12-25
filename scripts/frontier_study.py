"""Run native dominance-cut search; check fixed witnesses independently."""
import time
import math

from instance import require
from robust_transport import ROBUST_FIELDS, WITNESS_FIELDS, validate_robust, verify_robust
from transport import ROOT, solve_model

SEARCH_FIELDS={"cut_count","cut_cost","cut_peak","cut_span","phase","fixed_cost","fixed_peak"}


def common(data):
    return {key:data[key] for key in ROBUST_FIELDS}


def bounds(data):
    charges=[sum(c*t for c,t in zip(cap,tariff,strict=True))
             for cap,tariff in zip(data["scenario_power_capacity"],data["scenario_tariff"],strict=True)]
    cost=max(charges) if data["objective_mode"]==1 else sum(w*c for w,c in zip(data["weights"],charges,strict=True))
    return (cost,1000,data["horizon"])


def validate_phase(data):
    require(isinstance(data,dict) and set(data)==ROBUST_FIELDS|SEARCH_FIELDS,"invalid frontier phase fields")
    validate_robust(common(data))
    count=data["cut_count"]
    require(type(count) is int and 0<=count<=32,"invalid cut count")
    require(type(data["phase"]) is int and 1<=data["phase"]<=3,"invalid frontier phase")
    limits=bounds(data)
    for field,limit,minimum in zip(("cut_cost","cut_peak","cut_span"),limits,(0,1,1),strict=True):
        v=data[field]
        require(isinstance(v,list) and len(v)==count and all(type(x) is int and minimum<=x<=limit for x in v),f"invalid {field}")
    for field,limit in zip(("fixed_cost","fixed_peak"),limits[:2],strict=True):
        require(type(data[field]) is int and 0<=data[field]<=limit,f"invalid {field}")
    return data


def score(data,point):
    return (point["worst_charge"] if data["objective_mode"]==1 else point["weighted_charge"],
            point["peak_load"],point["makespan"])


def witness_score(data,point):
    require(isinstance(point,dict) and set(point)==WITNESS_FIELDS,"invalid frontier point fields")
    require(all(type(point[k]) is int for k in ("worst_charge","weighted_charge","peak_load","makespan","objective")),
            "invalid frontier metric")
    values=score(data,point)
    verify_robust(data,point|{"objective":values[0]*(data["horizon"]+1)+values[2]})
    return values


def verify_phase(data,point):
    validate_phase(data)
    values=witness_score(common(data),point)
    for cut in zip(data["cut_cost"],data["cut_peak"],data["cut_span"],strict=True):
        require(any(v<c for v,c in zip(values,cut,strict=True)),"point violates dominance cut")
    phase=data["phase"]
    require(phase==1 or values[0]==data["fixed_cost"],"point violates fixed cost")
    require(phase<3 or values[1]==data["fixed_peak"],"point violates fixed peak")
    require(point["objective"]==values[phase-1],"phase objective mismatch")
    return (values[phase-1],)


def phase_input(data,points,phase,fixed_cost=0,fixed_peak=0):
    scores=[score(data,p) for p in points]
    return data|{"cut_count":len(points),"cut_cost":[v[0] for v in scores],
                 "cut_peak":[v[1] for v in scores],"cut_span":[v[2] for v in scores],
                 "phase":phase,"fixed_cost":fixed_cost,"fixed_peak":fixed_peak}


def frontier(data,*,mzn="minizinc",solver="gecode",timeout=30,point_limit=32):
    validate_robust(data)
    require(type(point_limit) is int and 1<=point_limit<=32,"invalid point limit")
    require(type(timeout) is int and 1<=timeout<=120,"invalid solver timeout")
    deadline=time.monotonic()+timeout
    points=[]
    def run(phase,cost=0,peak=0):
        remaining=deadline-time.monotonic()
        require(remaining>0,"frontier study timeout, no verified complete result")
        return solve_model(phase_input(data,points,phase,cost,peak),mzn=mzn,solver=solver,
                           timeout=min(timeout,math.ceil(remaining)),model=ROOT/"models/frontier.mzn",
                           validator=validate_phase,verifier=verify_phase)
    while True:
        first=run(1)
        if first["status"]=="infeasible":
            return {"status":"complete" if points else "infeasible","point_limit":point_limit,"points":points}
        if len(points)==point_limit:
            return {"status":"limit","point_limit":point_limit,"points":points}
        cost=score(data,first["solution"])[0]
        second=run(2,cost)
        require(second["status"]=="optimal","inconsistent fixed cost phase")
        peak=score(data,second["solution"])[1]
        third=run(3,cost,peak)
        require(third["status"]=="optimal","inconsistent fixed peak phase")
        points.append(third["solution"])


def verify_frontier(data,report):
    validate_robust(data)
    require(isinstance(report,dict) and set(report)=={"status","point_limit","points"} and
            report["status"] in ("complete","limit"),"no independently verifiable frontier points")
    limit,points=report["point_limit"],report["points"]
    require(type(limit) is int and 1<=limit<=32 and isinstance(points,list) and 1<=len(points)<=limit,
            "invalid frontier point count")
    require(report["status"]!="limit" or len(points)==limit,"invalid limited frontier")
    observed=[]
    for p in points:
        v=witness_score(data,p)
        require(p["objective"]==v[2],"final makespan objective mismatch")
        require(not observed or observed[-1]<v,"frontier points not in strict lexicographic order")
        require(not any(all(a<=b for a,b in zip(q,v,strict=True)) for q in observed),"dominated reported point")
        observed.append(v)
    return observed
