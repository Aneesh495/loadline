"""Minimum disruption within a finite-scenario charge ceiling."""
import math
import time

from instance import require
from robust_transport import WITNESS_FIELDS
from robust_rolling import ROBUST_ROLLING_FIELDS, validate_robust_rolling, verify_robust_rolling
from rolling import commitment_counts
from frontier_study import bounds
from transport import ROOT, solve_model

PHASE_FIELDS={"phase","fixed_moves","fixed_cost","cost_limit"}


def validate_limit(data,limit):
    validate_robust_rolling(data)
    require(type(limit) is int and 0<=limit<=1_000_000_000,"invalid scenario cost limit")


def common(data):
    return {k:data[k] for k in ROBUST_ROLLING_FIELDS}


def validate_phase(data):
    require(isinstance(data,dict) and set(data)==ROBUST_ROLLING_FIELDS|PHASE_FIELDS,"invalid stability phase fields")
    d=common(data)
    validate_limit(d,data["cost_limit"])
    require(type(data["phase"]) is int and 1<=data["phase"]<=3,"invalid stability phase")
    require(type(data["fixed_moves"]) is int and 0<=data["fixed_moves"]<=d["change_budget"],"invalid fixed moves")
    require(type(data["fixed_cost"]) is int and 0<=data["fixed_cost"]<=bounds(d)[0],"invalid fixed cost")
    return data


def witness(data,point,limit):
    require(isinstance(point,dict) and set(point)==WITNESS_FIELDS|{"moves"},"invalid stability witness fields")
    require(all(type(point[k]) is int for k in ("worst_charge","weighted_charge","makespan","moves","objective")),
            "invalid stability metric")
    cost=point["worst_charge"] if data["objective_mode"]==1 else point["weighted_charge"]
    span=point["makespan"]
    basic={k:point[k] for k in WITNESS_FIELDS}|{"objective":cost*(data["horizon"]+1)+span}
    verify_robust_rolling(data,basic)
    _,moves=commitment_counts(data,basic)
    require(point["moves"]==moves,"reported changed-job count mismatch")
    require(cost<=limit,"scenario cost ceiling exceeded")
    return moves,cost,span


def verify_phase(data,point):
    validate_phase(data)
    values=witness(common(data),point,data["cost_limit"])
    phase=data["phase"]
    require(phase==1 or values[0]==data["fixed_moves"],"fixed move count mismatch")
    require(phase<3 or values[1]==data["fixed_cost"],"fixed cost mismatch")
    require(point["objective"]==values[phase-1],"stability phase objective mismatch")
    return (values[phase-1],)


def stability(data,*,cost_limit,mzn="minizinc",solver="gecode",timeout=30):
    validate_limit(data,cost_limit)
    require(type(timeout) is int and 1<=timeout<=120,"invalid stability timeout")
    deadline=time.monotonic()+timeout
    def run(phase,moves=0,cost=0):
        left=deadline-time.monotonic()
        require(left>0,"stability timeout, no verified result")
        return solve_model(data|dict(phase=phase,fixed_moves=moves,fixed_cost=cost,cost_limit=cost_limit),
                           mzn=mzn,solver=solver,timeout=min(timeout,math.ceil(left)),
                           model=ROOT/"models/stability.mzn",validator=validate_phase,verifier=verify_phase)
    first=run(1)
    if first["status"]=="infeasible":
        return dict(status="infeasible-within-limit",cost_limit=cost_limit,solution=None)
    moves=first["solution"]["moves"]
    second=run(2,moves)
    require(second["status"]=="optimal","inconsistent fixed moves phase")
    cost=second["solution"]["worst_charge"] if data["objective_mode"]==1 else second["solution"]["weighted_charge"]
    last=run(3,moves,cost)
    require(last["status"]=="optimal","inconsistent fixed cost phase")
    return dict(status="optimal",cost_limit=cost_limit,solution=last["solution"])


def verify_stability(data,report):
    require(isinstance(report,dict) and set(report)=={"status","cost_limit","solution"} and report["status"]=="optimal",
            "no independently verifiable stability witness")
    validate_limit(data,report["cost_limit"])
    v=witness(data,report["solution"],report["cost_limit"])
    require(report["solution"]["objective"]==v[2],"final stability objective mismatch")
    return v
