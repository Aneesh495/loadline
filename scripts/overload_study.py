"""Native necessary overload-cut search and independently verified certificate."""
from instance import require
from robust_transport import validate_robust
from transport import ROOT,solve_model

PROJECTION_FIELDS={"n","horizon","pools","scenarios","duration","release","deadline","cpu","memory","power",
                   "eligible","scenario_power_capacity","scenario_pool_cpu_capacity","scenario_pool_memory_capacity"}
POINT_FIELDS={"left","right","resource","pools","mandatory_slots","forced_jobs","demand","capacity","deficit"}


def projection(data):
    validate_robust(data)
    return {k:data[k] for k in PROJECTION_FIELDS}


def validate_projection(d):
    require(isinstance(d,dict) and set(d)==PROJECTION_FIELDS,"invalid overload input")
    h,count=d["horizon"],d["scenarios"]
    require(type(h) is int and 1<=h<=96 and type(count) is int and 1<=count<=8,"invalid overload dimensions")
    validate_robust(d|{"edges":0,"predecessor":[],"successor":[],"weights":[1]*count,
                       "objective_mode":1,"scenario_tariff":[[0]*h for _ in range(count)]})
    return d


def verify_point(d,p):
    validate_projection(d)
    require(isinstance(p,dict) and set(p)==POINT_FIELDS,"invalid overload point fields")
    require(all(type(p[k]) is int for k in ("left","right","resource","demand","capacity","deficit")),
            "invalid overload integer")
    left,right,res=p["left"],p["right"],p["resource"]
    pools=p["pools"]
    require(1<=left<=right<=d["horizon"] and res in (1,2,3),"invalid overload window or resource")
    require(isinstance(pools,list) and len(pools)==d["pools"] and all(type(v) is int and v in (0,1) for v in pools)
            and (not any(pools))==(res==1),"invalid overload pool subset")
    # Directly enumerate every permitted start, independently from native
    # endpoint minimization. Precedence is deliberately not needed for this
    # necessary lower bound: additional constraints only restrict starts.
    mandatory=[]
    for start,end,duration in zip(d["release"],d["deadline"],d["duration"],strict=True):
        mandatory.append(min(sum(s<=t<s+duration for t in range(left,right+1))
                             for s in range(start,end-duration+1)))
    forced=[int(res==1 or all(not allowed or pools[k] for k,allowed in enumerate(row))) for row in d["eligible"]]
    for key,values in (("mandatory_slots",mandatory),("forced_jobs",forced)):
        require(isinstance(p[key],list) and all(type(x) is int for x in p[key]) and p[key]==values,
                f"reported {key} mismatch")
    demand=sum(s*v for s,v,f in zip(mandatory,d[{1:"power",2:"cpu",3:"memory"}[res]],forced,strict=True) if f)
    if res==1:
        available=sum(min(row[t-1] for row in d["scenario_power_capacity"]) for t in range(left,right+1))
    else:
        table=d["scenario_pool_"+{2:"cpu",3:"memory"}[res]+"_capacity"]
        available=sum(min(row[k][t-1] for row in table) for t in range(left,right+1)
                      for k,v in enumerate(pools) if v)
    require((p["demand"],p["capacity"],p["deficit"])==(demand,available,demand-available),"overload totals mismatch")
    # The generic result parser checks monotone minimization scores; negating
    # the native maximum deficit preserves that independent invariant.
    return (-p["deficit"],)


def overload(data,*,mzn="minizinc",solver="gecode",timeout=30):
    d=projection(data)
    result=solve_model(d,mzn=mzn,solver=solver,timeout=timeout,model=ROOT/"models/overload.mzn",
                        validator=validate_projection,verifier=verify_point)
    require(result["status"]=="optimal","native overload search returned an unexpected infeasible model")
    point=result["solution"]
    return {"status":"overload-proven" if point["deficit"]>0 else "no-overload-certificate","solution":point}


def verify_overload(data,report):
    d=projection(data)
    require(isinstance(report,dict) and set(report)=={"status","solution"},"invalid overload report")
    negative,=verify_point(d,report["solution"])
    require(report["status"]==("overload-proven" if negative<0 else "no-overload-certificate"),
            "overload verdict mismatch")
    return -negative
