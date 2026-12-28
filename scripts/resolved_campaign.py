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
    require(isinstance(data,dict) and set(data) in ({"initial","revisions"},{"initial","revisions","closeout_scenario"}),"invalid resolved campaign fields")
    current=validate_robust(data["initial"])
    revisions=data["revisions"]
    require(isinstance(revisions,list) and 1<=len(revisions)<=8,"resolved campaign requires 1..8 revisions")
    last=0
    for revision in revisions:
        updated,_=update_forecast(current,revision)
        require(last<revision["cutover"],"cutovers must strictly increase")
        last=revision["cutover"];current=updated
    if "closeout_scenario" in data:
        selected=data["closeout_scenario"]
        require(type(selected) is int and 1<=selected<=current["scenarios"],"unknown closeout scenario")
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


def closeout_input(current,prior,selected):
    """Use the declared final realized scenario and freeze every job."""
    observed=scenario_instance(current,selected-1)
    forecast={"scenarios":1,"weights":[1]}|{"scenario_"+f:[observed[f]] for f in SCENARIO_FIELDS}
    stage=stage_input(current,prior,dict(cutover=current["horizon"]+1,change_budget=0,
                                       observed_scenario=selected,forecast=forecast))
    # A single realized scenario uses ordinary exact charge, irrespective of
    # the original forecast's minimax/weighted preference.
    return validate_resolved(stage|{"objective_mode":1})


def with_closeout(data,result,witness=None):
    return result|{"closeout":witness} if "closeout_scenario" in data else result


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
    require(time.monotonic()<deadline,"resolved campaign timeout, no verified complete result")
    if first["status"]!="optimal":
        return with_closeout(data,dict(status="infeasible-initial",initial=None,stages=[],failed_revision=0))
    initial=prior=first["solution"]
    stages=[]
    for index,revision in enumerate(data["revisions"],1):
        stage=stage_input(current,prior,revision)
        result=solve_resolved(stage,**options())
        require(time.monotonic()<deadline,"resolved campaign timeout, no verified complete result")
        if result["status"]!="optimal":
            return with_closeout(data,dict(status="infeasible-revision",initial=initial,stages=stages,failed_revision=index))
        prior=result["solution"];stages.append(prior)
        current={k:stage[k] for k in ROBUST_FIELDS}
    close=None
    if "closeout_scenario" in data:
        close_result=solve_resolved(closeout_input(current,prior,data["closeout_scenario"]),**options())
        require(time.monotonic()<deadline,"resolved campaign timeout, no verified complete result")
        require(close_result["status"]=="optimal","inconsistent final resolved witness")
        close=close_result["solution"]
    return with_closeout(data,dict(status="complete",initial=initial,stages=stages,failed_revision=None),close)


def verify_resolved_campaign(data,result):
    validate_resolved_campaign(data)
    fields={"status","initial","stages","failed_revision"}
    if "closeout_scenario" in data:fields.add("closeout")
    require(isinstance(result,dict) and set(result)==fields,
            "invalid resolved campaign result")
    status,stages,failed=result["status"],result["stages"],result["failed_revision"]
    require(status in ("complete","infeasible-initial","infeasible-revision") and isinstance(stages,list),
            "invalid resolved campaign status")
    total=len(data["revisions"])
    if status!="complete":require(result.get("closeout") is None,"failed campaign has closeout witness")
    if status=="complete":
        require(len(stages)==total and failed is None,"incomplete resolved campaign witness")
    elif status=="infeasible-initial":
        require(type(failed) is int and failed==0 and result["initial"] is None and not stages,
                "invalid initial failure witness")
        report=dict(witness_verified=False,complete=False,verified_revisions=0,committed_jobs=[],
                    changed_jobs=[],executed_charges=[],observed_scenarios=[],failed_revision=0,
                    infeasibility_independently_proven=False,optimality_independently_proven=False)
        if "closeout_scenario" in data:report.update(closeout_verified=False,realized_charge=None,segment_charges=None)
        return report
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
    report=dict(witness_verified=True,complete=status=="complete",verified_revisions=len(stages),
                committed_jobs=committed,changed_jobs=changed,executed_charges=charges,observed_scenarios=observed,
                failed_revision=failed,infeasibility_independently_proven=False,optimality_independently_proven=False)
    if "closeout_scenario" in data:
        report["closeout_verified"]=False
        report["realized_charge"]=None
        report["segment_charges"]=None
        if status=="complete":
            close=closeout_input(current,prior,data["closeout_scenario"])
            witness=result["closeout"]
            verify_resolved(close,witness)
            require(commitment_counts(close,witness)==(current["n"],0),"closeout changed a committed job")
            total_charge=witness["executed_charge"]
            prefixes=[0]+charges+[total_charge]
            segments=[b-a for a,b in zip(prefixes,prefixes[1:])]
            require(all(x>=0 for x in segments),"realized charge decreased")
            report.update(closeout_verified=True,realized_charge=total_charge,segment_charges=segments)
    return report
