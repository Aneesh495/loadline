"""Local CLI for native Loadline plans and source-bound feasibility receipts."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys

from instance import read_bounded_text, read_instance, require, strict_json
from transport import ROOT, solve, verify_schedule
from sensitivity import compare

MODEL=ROOT/"models/plan.mzn"


def canonical(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def make_receipt(data,result,solver):
    payload={"format":"loadline-plan-v1","instance_sha256":sha(canonical(data)),
             "model_sha256":sha(MODEL.read_bytes()),"solver":solver,"result":result}
    return payload|{"receipt_sha256":sha(canonical(payload))}


def verify_receipt(data,receipt,expected=None):
    require(isinstance(receipt,dict) and set(receipt)=={"format","instance_sha256","model_sha256","solver","result","receipt_sha256"},
            "invalid receipt fields")
    payload={key:value for key,value in receipt.items() if key!="receipt_sha256"}
    require(receipt["format"]=="loadline-plan-v1" and receipt["solver"] in ("gecode","coin-bc"),"invalid receipt format")
    require(receipt["receipt_sha256"]==sha(canonical(payload)),"receipt digest mismatch")
    require(expected is None or receipt["receipt_sha256"]==expected,"expected receipt digest mismatch")
    require(receipt["instance_sha256"]==sha(canonical(data)),"instance digest mismatch")
    require(receipt["model_sha256"]==sha(MODEL.read_bytes()),"model digest mismatch")
    result=receipt["result"]
    require(isinstance(result,dict) and set(result)=={"status","solution"} and result["status"]=="optimal",
            "no independently verifiable feasible witness")
    verify_schedule(data,result["solution"])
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
        data=read_instance(args.instance)
        if args.command=="solve":
            result=solve(data,mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            report=make_receipt(data,result,args.solver)
            status=0 if result["status"]=="optimal" else 3
        elif args.command=="compare":
            report=compare(data,read_instance(args.alternative),mzn=args.mzn,solver=args.solver,timeout=args.timeout)
            status=0 if report["status"]=="optimal" else 3
        else:
            report=verify_receipt(data,strict_json(read_bounded_text(args.receipt)),args.expected_sha256)
            status=0
    except (ValueError,OSError) as error:
        print(f"loadline: {error}",file=sys.stderr)
        return 2
    print(canonical(report).decode("utf-8"))
    return status


if __name__=="__main__":
    sys.exit(main())
