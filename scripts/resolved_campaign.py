"""Scenario-resolved revision chain: native common plans, exact observed prefix."""
import math
import time

from instance import require
from pool_transport import validate_pool
from robust_transport import (ROBUST_FIELDS,SCENARIO_FIELDS,WITNESS_FIELDS,scenario_instance,
                              validate_robust,verify_robust,solve_robust)
from robust_rolling import (ROBUST_ROLLING_FIELDS,validate_robust_rolling,verify_robust_rolling)
from rolling import commitment_counts
from transport import ROOT,solve_model

FORECAST_FIELDS={"scenarios","weights"}|{"scenario_"+f for f in SCENARIO_FIELDS}
OBSERVED_FIELDS={"observed_"+f for f in SCENARIO_FIELDS}
RESOLVED_FIELDS=ROBUST_ROLLING_FIELDS|OBSERVED_FIELDS


def same_prefix(left,right,cutover):
    end=cutover-1
    for f in SCENARIO_FIELDS:
        a,b=left[f],right[f]
        if f.startswith("pool_"):
            require(all(x[:end]==y[:end] for x,y in zip(a,b,strict=True)),
                    "forecast rewrites resolved pool calendar")
        else:
            require(a[:end]==b[:end],"forecast rewrites resolved global calendar")


def update_forecast(previous,revision):
    require(isinstance(revision,dict) and set(revision)=={"cutover","change_budget","observed_scenario","forecast"},
            "invalid resolved revision fields")
    cut=revision["cutover"];budget=revision["change_budget"];selected=revision["observed_scenario"]
    require(type(cut) is int and 1<=cut<=previous["horizon"]+1,"invalid cutover")
    require(type(budget) is int and 0<=budget<=previous["n"],"invalid revision change budget")
    require(type(selected) is int and 1<=selected<=previous["scenarios"],"unknown observed scenario")
    forecast=revision["forecast"]
    require(isinstance(forecast,dict) and set(forecast)==FORECAST_FIELDS,"invalid scenario forecast fields")
    updated=validate_robust(previous|forecast)
    observed=scenario_instance(previous,selected-1)
    for i in range(updated["scenarios"]):
        same_prefix(observed,scenario_instance(updated,i),cut)
    return updated,observed


def validate_resolved_campaign(data):
    require(isinstance(data,dict) and set(data)=={"initial","revisions"},"invalid resolved campaign fields")
    current=validate_robust(data["initial"])
    revisions=data["revisions"]
    require(isinstance(revisions,list) and 1<=len(revisions)<=8,"resolved campaign requires 1..8 revisions")
    last=0
    for revision in revisions:
        updated,_=update_forecast(current,revision)
        require(last<revision["cutover"],"cutovers must strictly increase")
        last=revision["cutover"];current=updated
    return data


def rolling_input(data):
    return {k:data[k] for k in ROBUST_ROLLING_FIELDS}


def validate_resolved(data):
    require(isinstance(data,dict) and set(data)==RESOLVED_FIELDS,"invalid resolved stage fields")
    base=validate_robust_rolling(rolling_input(data))
    observed=validate_pool(scenario_instance(base,0)|{f:data["observed_"+f] for f in SCENARIO_FIELDS})
    for i in range(base["scenarios"]):
        same_prefix(observed,scenario_instance(base,i),base["cutover"])
    return data


def basic(solution):
    require(isinstance(solution,dict) and WITNESS_FIELDS<=set(solution),"missing prior robust witness")
    return {k:solution[k] for k in WITNESS_FIELDS}


def verify_resolved(data,solution):
    validate_resolved(data)
    require(isinstance(solution,dict) and set(solution)==WITNESS_FIELDS|{"executed_charge"},
            "invalid resolved witness fields")
    score=verify_robust_rolling(rolling_input(data),basic(solution))
    end=data["cutover"]-1
    charge=sum(v*t for v,t in zip(solution["load"][:end],data["observed_tariff"][:end],strict=True))
    require(type(solution["executed_charge"]) is int and solution["executed_charge"]==charge,
            "resolved executed charge mismatch")
    return score


def stage_input(previous,prior,revision):
    verify_robust(previous,basic(prior))
    updated,observed=update_forecast(previous,revision)
    return validate_resolved(updated|{"cutover":revision["cutover"],"change_budget":revision["change_budget"],
            "previous_starts":prior["starts"],"previous_pools":prior["pools"]}|
            {"observed_"+f:observed[f] for f in SCENARIO_FIELDS})


def solve_resolved(data,*,mzn="minizinc",solver="gecode",timeout=30):
    return solve_model(data,mzn=mzn,solver=solver,timeout=timeout,
                       model=ROOT/"models/resolved_rolling.mzn",validator=validate_resolved,
                       verifier=verify_resolved)


def run_resolved_campaign(data,*,mzn="minizinc",solver="gecode",timeout=30):
    validate_resolved_campaign(data)
    require(type(timeout) is int and 1<=timeout<=120,"invalid resolved campaign timeout")
    deadline=time.monotonic()+timeout
    def options():
        remaining=deadline-time.monotonic()
        require(remaining>0,"resolved campaign timeout, no verified complete result")
        return dict(mzn=mzn,solver=solver,timeout=min(timeout,math.ceil(remaining)))
    current=data["initial"]
    first=solve_robust(current,**options())
    if first["status"]!="optimal":
        return dict(status="infeasible-initial",initial=None,stages=[],failed_revision=0)
    initial=prior=first["solution"]
    stages=[]
    for index,revision in enumerate(data["revisions"],1):
        stage=stage_input(current,prior,revision)
        result=solve_resolved(stage,**options())
        if result["status"]!="optimal":
            return dict(status="infeasible-revision",initial=initial,stages=stages,failed_revision=index)
        prior=result["solution"];stages.append(prior)
        current={k:stage[k] for k in ROBUST_FIELDS}
    return dict(status="complete",initial=initial,stages=stages,failed_revision=None)


def verify_resolved_campaign(data,result):
    validate_resolved_campaign(data)
    require(isinstance(result,dict) and set(result)=={"status","initial","stages","failed_revision"},
            "invalid resolved campaign result")
    status,stages,failed=result["status"],result["stages"],result["failed_revision"]
    require(status in ("complete","infeasible-initial","infeasible-revision") and isinstance(stages,list),
            "invalid resolved campaign status")
    total=len(data["revisions"])
    if status=="complete":
        require(len(stages)==total and failed is None,"incomplete resolved campaign witness")
    elif status=="infeasible-initial":
        require(type(failed) is int and failed==0 and result["initial"] is None and not stages,
                "invalid initial failure witness")
        return dict(witness_verified=False,complete=False,verified_revisions=0,committed_jobs=[],
                    changed_jobs=[],executed_charges=[],observed_scenarios=[],failed_revision=0,
                    infeasibility_independently_proven=False,optimality_independently_proven=False)
    else:
        require(type(failed) is int and 1<=failed<=total and len(stages)==failed-1,
                "invalid failed-revision prefix")
    current=data["initial"];prior=result["initial"]
    verify_robust(current,prior)
    committed=[];changed=[];charges=[];observed=[]
    for revision,solution in zip(data["revisions"],stages):
        stage=stage_input(current,prior,revision)
        verify_resolved(stage,solution)
        end=stage["cutover"]-1
        prior_charge=sum(v*t for v,t in zip(prior["load"][:end],stage["observed_tariff"][:end],strict=True))
        require(solution["executed_charge"]==prior_charge,"executed load or cost changed at handover")
        n,c=commitment_counts(stage,solution)
        committed.append(n);changed.append(c);charges.append(prior_charge);observed.append(revision["observed_scenario"])
        current={k:stage[k] for k in ROBUST_FIELDS};prior=solution
    return dict(witness_verified=True,complete=status=="complete",verified_revisions=len(stages),
                committed_jobs=committed,changed_jobs=changed,executed_charges=charges,observed_scenarios=observed,
                failed_revision=failed,infeasibility_independently_proven=False,optimality_independently_proven=False)
