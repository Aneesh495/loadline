"""Bounded calendar revision chain driven by native rolling optimization."""
import math
import time

from instance import require
from pool_transport import validate_pool, solve_pool, verify_pool_schedule
from rolling import base_instance, validate_rolling, solve_rolling, verify_rolling_schedule, commitment_counts

CALENDAR_FIELDS={"tariff","power_capacity","pool_cpu_capacity","pool_memory_capacity"}


def validate_campaign(data):
    require(isinstance(data,dict) and set(data)=={"initial","revisions"},"invalid campaign fields")
    current=validate_pool(data["initial"])
    revisions=data["revisions"]
    require(isinstance(revisions,list) and 1<=len(revisions)<=8,"campaign requires 1..8 revisions")
    previous_cutover=0
    for revision in revisions:
        require(isinstance(revision,dict) and set(revision)=={"cutover","change_budget","calendar"},
                "invalid revision fields")
        cut,budget,calendar=revision["cutover"],revision["change_budget"],revision["calendar"]
        require(type(cut) is int and previous_cutover<cut<=current["horizon"]+1,"cutovers must strictly increase")
        require(type(budget) is int and 0<=budget<=current["n"],"invalid revision change budget")
        require(isinstance(calendar,dict) and set(calendar)==CALENDAR_FIELDS,"invalid revision calendar fields")
        updated=validate_pool(current|calendar)
        for field in CALENDAR_FIELDS:
            old,new=current[field],updated[field]
            if field.startswith("pool_"):
                require(all(a[:cut-1]==b[:cut-1] for a,b in zip(old,new,strict=True)),
                        "revision changes executed pool calendar")
            else:
                require(old[:cut-1]==new[:cut-1],"revision changes executed global calendar")
        current=updated
        previous_cutover=cut
    return data


def stage_input(previous_instance,previous_solution,revision):
    # Every consumed predecessor witness has already been independently
    # checked; also validate its full feasibility against its prior calendar.
    verify_pool_schedule(previous_instance,previous_solution)
    return validate_rolling(previous_instance|revision["calendar"]|{
        "cutover":revision["cutover"],"change_budget":revision["change_budget"],
        "previous_starts":previous_solution["starts"],"previous_pools":previous_solution["pools"],
    })


def run_campaign(data,*,mzn="minizinc",solver="gecode",timeout=30):
    validate_campaign(data)
    require(type(timeout) is int and 1<=timeout<=120,"invalid campaign timeout")
    deadline=time.monotonic()+timeout
    def options():
        remaining=deadline-time.monotonic()
        require(remaining>0,"campaign timeout, no verified complete result")
        return dict(mzn=mzn,solver=solver,timeout=min(timeout,math.ceil(remaining)))
    current=data["initial"]
    first=solve_pool(current,**options())
    require(time.monotonic()<deadline,"campaign timeout, no verified complete result")
    if first["status"]!="optimal":
        return dict(status="infeasible-initial",initial=None,stages=[],failed_revision=0)
    initial=previous=first["solution"]
    stages=[]
    for i,revision in enumerate(data["revisions"],1):
        stage=stage_input(current,previous,revision)
        result=solve_rolling(stage,**options())
        require(time.monotonic()<deadline,"campaign timeout, no verified complete result")
        if result["status"]!="optimal":
            return dict(status="infeasible-revision",initial=initial,stages=stages,failed_revision=i)
        previous=result["solution"]
        stages.append(previous)
        current=base_instance(stage)
    return dict(status="complete",initial=initial,stages=stages,failed_revision=None)


def verify_campaign_result(data,result):
    validate_campaign(data)
    require(isinstance(result,dict) and set(result)=={"status","initial","stages","failed_revision"},
            "invalid campaign result")
    status,stages,failed=result["status"],result["stages"],result["failed_revision"]
    require(status in ("complete","infeasible-initial","infeasible-revision") and isinstance(stages,list),
            "invalid campaign status")
    total=len(data["revisions"])
    if status=="complete":
        require(len(stages)==total and failed is None,"incomplete campaign witness")
    elif status=="infeasible-initial":
        require(type(failed) is int and failed==0 and result["initial"] is None and not stages,
                "invalid initial failure witness")
        return dict(witness_verified=False,complete=False,verified_revisions=0,committed_jobs=[],
                    changed_jobs=[],failed_revision=0,infeasibility_independently_proven=False)
    else:
        require(type(failed) is int and 1<=failed<=total and len(stages)==failed-1,
                "invalid failed-revision prefix")
    previous_instance=data["initial"]
    previous=result["initial"]
    verify_pool_schedule(previous_instance,previous)
    committed,changed=[],[]
    for revision,solution in zip(data["revisions"],stages):
        stage=stage_input(previous_instance,previous,revision)
        verify_rolling_schedule(stage,solution)
        n,c=commitment_counts(stage,solution)
        committed.append(n);changed.append(c)
        previous_instance,previous=base_instance(stage),solution
    return dict(witness_verified=True,complete=status=="complete",verified_revisions=len(stages),
                committed_jobs=committed,changed_jobs=changed,failed_revision=failed,
                infeasibility_independently_proven=False,optimality_independently_proven=False)
