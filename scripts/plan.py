"""Local CLI for native Loadline plans and source-bound feasibility receipts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

from instance import read_bounded_text, require, strict_json, validate
from transport import ROOT, solve, verify_schedule
from sensitivity import compare
from pool_transport import validate_pool, solve_pool, verify_pool_schedule
from robust_transport import validate_robust, solve_robust, verify_robust
from regret_study import study, verify_study_result
from frontier_study import frontier, verify_frontier
from capacity_study import capacity, verify_capacity
from overload_study import overload, verify_overload
from rolling import validate_rolling, solve_rolling, verify_rolling_schedule, commitment_counts
from rolling_campaign import validate_campaign, run_campaign, verify_campaign_result
from robust_rolling import validate_robust_rolling, solve_robust_rolling, verify_robust_rolling
from resolved_campaign import validate_resolved_campaign, run_resolved_campaign, verify_resolved_campaign
from stability_study import stability as stability_study, verify_stability

def model_for(data):
    return ROOT/("models/robust_rolling.mzn" if "cutover" in data and "scenarios" in data else "models/rolling.mzn" if "cutover" in data else "models/robust.mzn" if "scenarios" in data else "models/pools.mzn" if "pools" in data else "models/plan.mzn")


def read_input(path):
    data=strict_json(read_bounded_text(path))
    if isinstance(data,dict) and "revisions" in data:
        return validate_resolved_campaign(data) if isinstance(data.get("initial"),dict) and "scenarios" in data["initial"] else validate_campaign(data)
    if isinstance(data,dict) and "cutover" in data:
        return validate_robust_rolling(data) if "scenarios" in data else validate_rolling(data)
    if isinstance(data,dict) and "scenarios" in data:
        return validate_robust(data)
    return validate_pool(data) if isinstance(data,dict) and "pools" in data else validate(data)


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def model_digest(data,regret=False,frontier=False,capacity=False,overload=False,stability=False):
    if stability:
        names=("models/robust_core.mzn","models/handover.mzn","models/observed_prefix.mzn","models/stability.mzn")
        return sha(canonical({name:sha((ROOT/name).read_bytes()) for name in names}))
    if "revisions" in data and "scenarios" in data.get("initial",{}):
        names=("models/robust.mzn","models/robust_core.mzn","models/handover.mzn","models/observed_prefix.mzn","models/resolved_rolling.mzn")
        return sha(canonical({name:sha((ROOT/name).read_bytes()) for name in names}))
    if "cutover" in data and "scenarios" in data:
        names=("models/robust.mzn","models/robust_core.mzn","models/robust_rolling.mzn","models/handover.mzn","models/observed_prefix.mzn")
        return sha(canonical({name:sha((ROOT/name).read_bytes()) for name in names}))
    if "cutover" in data or "revisions" in data:
        names=("models/pools.mzn","models/rolling.mzn","models/handover.mzn")
        return sha(canonical({name:sha((ROOT/name).read_bytes()) for name in names}))
    if overload:
        return sha((ROOT/"models/overload.mzn").read_bytes())
    if capacity:
        names=("models/capacity.mzn","models/robust_core.mzn")
    elif frontier:
        names=("models/frontier.mzn","models/robust_core.mzn")
    elif regret:
        names=("models/pools.mzn","models/robust_core.mzn","models/regret.mzn")
    elif "scenarios" in data:
        names=("models/robust.mzn","models/robust_core.mzn")
    else:
        return sha(model_for(data).read_bytes())
    return sha(canonical({name:sha((ROOT/name).read_bytes()) for name in names}))


def make_receipt(data,result,solver,regret=False,frontier=False,capacity=False,overload=False,stability=False):
    payload={"format":"loadline-stability-v1" if stability else "loadline-overload-v1" if overload else "loadline-capacity-v1" if capacity else "loadline-frontier-v1" if frontier else "loadline-regret-v1" if regret else "loadline-resolved-campaign-v1" if "revisions" in data and "scenarios" in data.get("initial",{}) else "loadline-campaign-v1" if "revisions" in data else "loadline-robust-rolling-v1" if "cutover" in data and "scenarios" in data else "loadline-rolling-v1" if "cutover" in data else "loadline-plan-v1","instance_sha256":sha(canonical(data)),
             "model_sha256":model_digest(data,regret,frontier,capacity,overload,stability),"solver":solver,"result":result}
    return payload|{"receipt_sha256":sha(canonical(payload))}


def verify_receipt(data,receipt,expected=None):
    require(isinstance(receipt,dict) and set(receipt)=={"format","instance_sha256","model_sha256","solver","result","receipt_sha256"},
            "invalid receipt fields")
    payload={key:value for key,value in receipt.items() if key!="receipt_sha256"}
    require(receipt["format"] in ("loadline-plan-v1","loadline-resolved-campaign-v1","loadline-campaign-v1","loadline-rolling-v1","loadline-robust-rolling-v1","loadline-stability-v1","loadline-regret-v1","loadline-frontier-v1","loadline-capacity-v1","loadline-overload-v1") and receipt["solver"] in ("gecode","coin-bc"),"invalid receipt format")
    is_resolved=receipt["format"]=="loadline-resolved-campaign-v1"
    is_campaign=receipt["format"] in ("loadline-campaign-v1","loadline-resolved-campaign-v1")
    require(is_resolved==("revisions" in data and "scenarios" in data.get("initial",{})),"resolved receipt format mismatch")
    require(is_campaign==("revisions" in data),"campaign receipt format mismatch")
    is_stability=receipt["format"]=="loadline-stability-v1"
    is_robust_rolling=receipt["format"] in ("loadline-robust-rolling-v1","loadline-stability-v1")
    is_rolling=receipt["format"] in ("loadline-rolling-v1","loadline-robust-rolling-v1","loadline-stability-v1")
    require(is_rolling==("cutover" in data),"rolling receipt format mismatch")
    require(is_robust_rolling==("cutover" in data and "scenarios" in data),"robust rolling receipt format mismatch")
    regret=receipt["format"]=="loadline-regret-v1"
    is_frontier=receipt["format"]=="loadline-frontier-v1"
    is_capacity=receipt["format"]=="loadline-capacity-v1"
    is_overload=receipt["format"]=="loadline-overload-v1"
    require(not (regret or is_frontier or is_capacity or is_overload) or "scenarios" in data,"scenario receipt requires scenario instance")
    require(receipt["receipt_sha256"]==sha(canonical(payload)),"receipt digest mismatch")
    require(expected is None or receipt["receipt_sha256"]==expected,"expected receipt digest mismatch")
    require(receipt["instance_sha256"]==sha(canonical(data)),"instance digest mismatch")
    require(receipt["model_sha256"]==model_digest(data,regret,is_frontier,is_capacity,is_overload,is_stability),"model digest mismatch")
    result=receipt["result"]
    if is_stability:
        moves,cost,span=verify_stability(data,result)
        return {"witness_verified":True,"optimality_independently_proven":False,
                "changed_jobs":moves,"cost":cost,"makespan":span,"receipt_sha256":receipt["receipt_sha256"]}
    if is_campaign:
        verifier=verify_resolved_campaign if is_resolved else verify_campaign_result
        return verifier(data,result)|{"receipt_sha256":receipt["receipt_sha256"]}
    if is_overload:
        deficit=verify_overload(data,result)
        return {"witness_verified":True,"infeasibility_independently_proven":deficit>0,
                "maximum_deficit_independently_proven":False,"receipt_sha256":receipt["receipt_sha256"]}
    if is_capacity:
        verify_capacity(data,result)
        return {"witness_verified":True,"optimality_independently_proven":False,
                "receipt_sha256":receipt["receipt_sha256"]}
    if is_frontier:
        verify_frontier(data,result)
        return {"witness_verified":True,"frontier_completeness_independently_proven":False,
                "optimality_independently_proven":False,"receipt_sha256":receipt["receipt_sha256"]}
    if regret:
        verify_study_result(data,result)
        return {"witness_verified":True,"optimality_independently_proven":False,
                "receipt_sha256":receipt["receipt_sha256"]}
    require(isinstance(result,dict) and set(result)=={"status","solution"} and result["status"]=="optimal",
            "no independently verifiable feasible witness")
    verifier=verify_robust_rolling if is_robust_rolling else verify_rolling_schedule if is_rolling else verify_robust if "scenarios" in data else verify_pool_schedule if "pools" in data else verify_schedule
    verifier(data,result["solution"])
    if is_rolling:
        committed,changed=commitment_counts(data,result["solution"])
        return {"witness_verified":True,"optimality_independently_proven":False,
                "committed_jobs":committed,"changed_jobs":changed,"receipt_sha256":receipt["receipt_sha256"]}
    return {"witness_verified":True,"optimality_independently_proven":False,
            "receipt_sha256":receipt["receipt_sha256"]}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest="command",required=True)
    run=commands.add_parser("solve")
    run.add_argument("instance",type=Path)
    run.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    run.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    run.add_argument("--timeout",type=int,default=30)
    campaign=commands.add_parser("campaign")
    campaign.add_argument("instance",type=Path)
    campaign.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    campaign.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    campaign.add_argument("--timeout",type=int,default=30)
    stable=commands.add_parser("stability")
    stable.add_argument("instance",type=Path)
    stable.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    stable.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    stable.add_argument("--timeout",type=int,default=30)
    stable.add_argument("--cost-limit",type=int,required=True)
    regret=commands.add_parser("regret")
    regret.add_argument("instance",type=Path)
    regret.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    regret.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    regret.add_argument("--timeout",type=int,default=30)
    pareto=commands.add_parser("frontier")
    pareto.add_argument("instance",type=Path)
    pareto.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    pareto.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    pareto.add_argument("--timeout",type=int,default=30)
    pareto.add_argument("--point-limit",type=int,default=32)
    relief=commands.add_parser("capacity")
    relief.add_argument("instance",type=Path)
    relief.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    relief.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    relief.add_argument("--timeout",type=int,default=30)
    relief.add_argument("--max-relief",type=int,required=True)
    cut=commands.add_parser("overload")
    cut.add_argument("instance",type=Path)
    cut.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    cut.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    cut.add_argument("--timeout",type=int,default=30)
    paired=commands.add_parser("compare")
    paired.add_argument("instance",type=Path)
    paired.add_argument("alternative",type=Path)
    paired.add_argument("--mzn",default=os.environ.get("MZN","minizinc"))
    paired.add_argument("--solver",choices=("gecode","coin-bc"),default=os.environ.get("MZN_SOLVER","gecode"))
    paired.add_argument("--timeout",type=int,default=30)
    check=commands.add_parser("verify")
    check.add_argument("instance",type=Path)
    check.add_argument("receipt",type=Path)
    check.add_argument("--expected-sha256")
    args=parser.parse_args(argv)
    try:
        data=read_input(args.instance)
        if args.command=="campaign":
            runner=run_resolved_campaign if "scenarios" in data.get("initial",{}) else run_campaign
            result=runner(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            report=make_receipt(data,result,args.solver)
            status=0 if result["status"]=="complete" else 3
        elif args.command=="solve":
            require("revisions" not in data,"use campaign for a revision chain")
            solver=solve_robust_rolling if "cutover" in data and "scenarios" in data else solve_rolling if "cutover" in data else solve_robust if "scenarios" in data else solve_pool if "pools" in data else solve
            result=solver(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            report=make_receipt(data,result,args.solver)
            status=0 if result["status"]=="optimal" else 3
        elif args.command=="stability":
            result=stability_study(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout,cost_limit=args.cost_limit)
            report=make_receipt(data,result,args.solver,stability=True)
            status=0 if result["status"]=="optimal" else 3
        elif args.command=="regret":
            result=study(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            report=make_receipt(data,result,args.solver,regret=True)
            status=0 if result["status"]=="optimal" else 3
        elif args.command=="frontier":
            result=frontier(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout,point_limit=args.point_limit)
            report=make_receipt(data,result,args.solver,frontier=True)
            status=0 if result["status"]=="complete" else 3
        elif args.command=="capacity":
            result=capacity(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout,max_relief=args.max_relief)
            report=make_receipt(data,result,args.solver,capacity=True)
            status=0 if result["status"]=="optimal" else 3
        elif args.command=="overload":
            result=overload(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            report=make_receipt(data,result,args.solver,overload=True)
            status=0 if result["status"]=="overload-proven" else 3
        elif args.command=="compare":
            other=read_input(args.alternative)
            require("revisions" not in data and "revisions" not in other and "pools" not in data and "pools" not in other,"tariff comparison currently supports single-pool inputs")
            report=compare(data,other,mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            status=0 if report["status"]=="optimal" else 3
        else:
            report=verify_receipt(data,strict_json(read_bounded_text(args.receipt)),args.expected_sha256)
            status=0 if report["witness_verified"] else 3
    except (ValueError,OSError) as error:
        print(f"loadline: {error}",file=sys.stderr)
        return 2
    print(canonical(report).decode("utf-8"))
    return status


if __name__=="__main__":
    sys.exit(main())
