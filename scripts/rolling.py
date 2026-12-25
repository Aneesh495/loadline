"""Rolling calendar handover: native schedule, independent commitment witness."""
from instance import require
from pool_transport import POOL_FIELDS, validate_pool, verify_pool_schedule
from transport import ROOT, solve_model

ROLLING_FIELDS=POOL_FIELDS|{"cutover","previous_starts","previous_pools","change_budget"}


def base_instance(data):
    return {k:data[k] for k in POOL_FIELDS}


def validate_rolling(data):
    require(isinstance(data,dict) and set(data)==ROLLING_FIELDS,"invalid rolling instance fields")
    base=base_instance(data)
    validate_pool(base)
    n,h,p=base["n"],base["horizon"],base["pools"]
    require(type(data["cutover"]) is int and 1<=data["cutover"]<=h+1,"invalid cutover")
    require(type(data["change_budget"]) is int and 0<=data["change_budget"]<=n,"invalid change budget")
    starts,pools=data["previous_starts"],data["previous_pools"]
    require(all(isinstance(v,list) and len(v)==n and all(type(x) is int for x in v)
                for v in (starts,pools)),"invalid previous schedule vectors")
    for j in range(n):
        require(base["release"][j]<=starts[j] and starts[j]+base["duration"][j]<=base["deadline"][j],
                "prior job violates its window")
        require(1<=pools[j]<=p and base["eligible"][j][pools[j]-1]==1,"prior job violates eligibility")
    for a,b in zip(base["predecessor"],base["successor"],strict=True):
        require(starts[a-1]+base["duration"][a-1]<=starts[b-1],"prior dependency violated")
    # The preceding plan may be infeasible under newly revised future
    # calendars; validating historical actual capacity belongs to the chain.
    return data


def commitment_counts(data,solution):
    cutoff=data["cutover"]
    committed=changed=0
    for old_s,old_p,new_s,new_p in zip(data["previous_starts"],data["previous_pools"],
                                      solution["starts"],solution["pools"],strict=True):
        if old_s<cutoff:
            committed+=1
            require((old_s,old_p)==(new_s,new_p),"committed job moved or migrated")
        else:
            require(new_s>=cutoff,"pending job moved into executed prefix")
            changed+=int((old_s,old_p)!=(new_s,new_p))
    require(changed<=data["change_budget"],"change budget exceeded")
    return committed,changed


def verify_rolling_schedule(data,solution):
    validate_rolling(data)
    score=verify_pool_schedule(base_instance(data),solution)
    commitment_counts(data,solution)
    return score


def solve_rolling(data,*,mzn="minizinc",solver="gecode",timeout=30):
    return solve_model(data,mzn=mzn,solver=solver,timeout=timeout,
                       model=ROOT/"models/rolling.mzn",validator=validate_rolling,
                       verifier=verify_rolling_schedule)
