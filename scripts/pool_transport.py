"""Strict multi-pool input, independent assignment witness, native optimizer."""
from instance import FIELDS, require, validate
from transport import ROOT, SOLUTION_FIELDS, solve_model

POOL_FIELDS=(FIELDS-{"cpu_capacity","memory_capacity"})|{"pools","pool_cpu_capacity","pool_memory_capacity","eligible"}


def validate_pool(data):
    require(isinstance(data,dict) and set(data)==POOL_FIELDS,"invalid pool instance fields")
    n,h,p=data["n"],data["horizon"],data["pools"]
    require(type(p) is int and 1<=p<=8,"invalid pools")
    require(type(n) is int and 1<=n<=40 and type(h) is int and 1<=h<=96,"invalid pool dimensions")
    base={k:data[k] for k in FIELDS if k not in ("cpu_capacity","memory_capacity")}
    validate(base|{"cpu_capacity":[0]*h,"memory_capacity":[0]*h})
    for name,rows,cols,limit in (("pool_cpu_capacity",p,h,1000),("pool_memory_capacity",p,h,1000),("eligible",n,p,1)):
        matrix=data[name]
        require(isinstance(matrix,list) and len(matrix)==rows,f"invalid {name} rows")
        require(all(isinstance(row,list) and len(row)==cols and all(type(v) is int and 0<=v<=limit for v in row)
                    for row in matrix),f"invalid {name} values or columns")
    return data


def verify_pool_schedule(data,solution):
    validate_pool(data)
    require(isinstance(solution,dict) and set(solution)==SOLUTION_FIELDS|{"pools"},"invalid pool solution fields")
    n,h,p=data["n"],data["horizon"],data["pools"]
    starts,assigned=solution["starts"],solution["pools"]
    require(all(isinstance(v,list) and len(v)==n and all(type(i) is int for i in v) for v in (starts,assigned)),
            "invalid pool witness dimensions")
    end=[s+d for s,d in zip(starts,data["duration"],strict=True)]
    for i in range(n):
        require(data["release"][i]<=starts[i]<end[i]<=data["deadline"][i],"pool witness violates window")
        require(1<=assigned[i]<=p and data["eligible"][i][assigned[i]-1]==1,"pool witness violates eligibility")
    for a,b in zip(data["predecessor"],data["successor"],strict=True):
        require(end[a-1]<=starts[b-1],"pool witness violates precedence")
    loads=[]
    for t in range(1,h+1):
        active=[j for j in range(n) if starts[j]<=t<end[j]]
        for k in range(1,p+1):
            for resource in ("cpu","memory"):
                demand=sum(data[resource][j] for j in active if assigned[j]==k)
                require(demand<=data["pool_"+resource+"_capacity"][k-1][t-1],f"pool witness exceeds {resource}")
        power=sum(data["power"][j] for j in active)
        require(power<=data["power_capacity"][t-1],"pool witness exceeds global power")
        loads.append(power)
    require(isinstance(solution["load"],list) and all(type(v) is int for v in solution["load"]) and solution["load"]==loads,
            "reported pool loads mismatch")
    charge=sum(a*b for a,b in zip(loads,data["tariff"],strict=True))
    makespan=max(end)-1
    for field,value in (("charge",charge),("makespan",makespan),("objective",charge*(h+1)+makespan)):
        require(type(solution[field]) is int and solution[field]==value,f"reported pool {field} mismatch")
    return charge,makespan


def solve_pool(data,*,mzn="minizinc",solver="gecode",timeout=30):
    return solve_model(data,mzn=mzn,solver=solver,timeout=timeout,model=ROOT/"models/pools.mzn",
                       validator=validate_pool,verifier=verify_pool_schedule)
