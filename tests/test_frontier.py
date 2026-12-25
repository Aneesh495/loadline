"""Tiny exhaustive Pareto oracle independent of the dominance-cut model."""
from itertools import product
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_pool_plan import fixture
from test_robust_plan import pack, evaluate_robust
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def example():
    a=fixture(n=2,h=3,p=2)|{"tariff":[3,1,0]}
    return pack([a],[1],1)

def score(data,s):
    cost=s["worst_charge"] if data["objective_mode"]==1 else s["weighted_charge"]
    return cost,s["peak_load"],s["makespan"]

def oracle(d):
    points=set()
    for starts in product(*(range(r,end-t+1) for r,end,t in zip(d["release"],d["deadline"],d["duration"]))):
        for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
            v=evaluate_robust(d,starts,pools)
            if v is not None:points.add((v[0],max(v[3]),v[1]))
    return sorted(p for p in points if not any(q!=p and all(a<=b for a,b in zip(q,p)) for q in points))

class FrontierTests(unittest.TestCase):
    def test_report_verifies_witness_not_claim_of_completeness(self):
        from frontier_study import verify_frontier
        d=example()
        s={"starts":[3,3],"pools":[1,2],"load":[0,0,2],"scenario_charges":[0],
           "worst_charge":0,"weighted_charge":0,"peak_load":2,"makespan":3,"objective":3}
        report={"status":"limit","point_limit":1,"points":[s]}
        self.assertEqual(verify_frontier(d,report),[(0,2,3)])
        for bad in (report|{"points":[s|{"peak_load":1}]},report|{"points":[s|{"objective":2}]},
                    report|{"points":[s,s],"point_limit":2},report|{"point_limit":2},
                    report|{"point_limit":True}):
            with self.assertRaises(ValueError):verify_frontier(d,bad)
    def test_native_complete_frontier_and_bounded_prefix(self):
        from frontier_study import frontier,verify_frontier
        d=example()
        self.assertEqual(oracle(d),[(0,2,3),(1,1,3),(2,2,2),(4,1,2),(6,2,1)])
        opts={"mzn":os.environ.get("MZN","minizinc"),"timeout":30}
        actual=frontier(d,**opts)
        self.assertEqual(actual["status"],"complete")
        self.assertEqual(verify_frontier(d,actual),oracle(d))
        short=frontier(d,point_limit=2,**opts)
        self.assertEqual(short["status"],"limit")
        self.assertEqual(verify_frontier(d,short),oracle(d)[:2])
        exact=frontier(d,point_limit=5,**opts)
        self.assertEqual(exact["status"],"complete")
    def test_native_robust_weighted_and_infeasible(self):
        from frontier_study import frontier,verify_frontier
        a=fixture(n=2,h=3,p=2)|{"tariff":[1,5,0]}
        b=a|{"tariff":[3,0,2],"pool_cpu_capacity":[[1,0,1],[1,1,1]]}
        opts={"mzn":os.environ.get("MZN","minizinc"),"timeout":30}
        for mode in (1,2):
            d=pack([a,b],[1,3],mode)
            actual=frontier(d,**opts)
            self.assertEqual(actual["status"],"complete")
            self.assertEqual(verify_frontier(d,actual),oracle(d))
        d=pack([a,b|{"power_capacity":[0,0,0]}],[1,3],1)
        self.assertEqual(frontier(d,**opts),{"status":"infeasible","point_limit":32,"points":[]})
    def test_cli_receipt_and_tampering(self):
        from plan import canonical,sha,model_digest
        d=example()
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/"input.json"; source.write_text(json.dumps(d))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            r=subprocess.run(cmd+["frontier",str(source),"--point-limit","2"],capture_output=True,text=True,timeout=35)
            self.assertEqual(r.returncode,3,r.stderr)
            report=json.loads(r.stdout)
            self.assertEqual(report["format"],"loadline-frontier-v1")
            self.assertEqual(report["model_sha256"],sha(canonical({n:sha((ROOT/n).read_bytes()) for n in ("models/frontier.mzn","models/robust_core.mzn")})))
            path=Path(td)/"receipt.json";path.write_text(r.stdout)
            v=subprocess.run(cmd+["verify",str(source),str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(v.returncode,0,v.stderr)
            self.assertFalse(json.loads(v.stdout)["frontier_completeness_independently_proven"])
            report["result"]["points"][0]["peak_load"]=1
            report.pop("receipt_sha256");report["receipt_sha256"]=sha(canonical(report))
            path.write_text(json.dumps(report))
            v=subprocess.run(cmd+["verify",str(source),str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(v.returncode,2)
            self.assertEqual(v.stdout,"")
