"""Least-change robust planning under an explicit scenario charge ceiling."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from test_robust_rolling import instance, robust_base, witness
from test_robust_plan import evaluate_robust
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def oracle(d,cap):
    best=None
    for starts in product(*(range(r,e-t+1) for r,e,t in zip(d["release"],d["deadline"],d["duration"]))):
        for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
            moves=0
            for j in range(d["n"]):
                old=(d["previous_starts"][j],d["previous_pools"][j])
                new=(starts[j],pools[j])
                if old[0]<d["cutover"]:
                    if new!=old:break
                else:
                    if new[0]<d["cutover"]:break
                    moves+=new!=old
            else:
                if moves>d["change_budget"]:continue
                v=evaluate_robust(robust_base(d),starts,pools)
                if v is not None and v[0]<=cap and (best is None or (moves,*v[:2])<best):
                    best=(moves,*v[:2])
    return best

class StabilityTests(unittest.TestCase):
    def test_independent_minimal_disruption_witness_and_tampering(self):
        from stability_study import verify_stability
        from plan import make_receipt,verify_receipt
        d=instance()|{"change_budget":3}
        good=witness(d,[1,3,4],[1,2,1])|{"moves":0,"objective":4}
        report=dict(status="optimal",cost_limit=28,solution=good)
        self.assertEqual(verify_stability(d,report),(0,28,4))
        r=make_receipt(d,report,"gecode",stability=True)
        self.assertEqual(r["format"],"loadline-stability-v1")
        self.assertTrue(verify_receipt(d,r)["witness_verified"])
        for bad in (report|{"cost_limit":27},report|{"solution":good|{"moves":1}},report|{"solution":good|{"objective":28}}):
            with self.assertRaises(ValueError):verify_stability(d,bad)
        with self.assertRaises(ValueError):verify_receipt(d,make_receipt(d,report|{"cost_limit":27},"gecode",stability=True))

    def test_native_three_phase_stability_against_joint_oracle(self):
        from stability_study import stability,verify_stability
        d=instance()|{"change_budget":3}
        for mode,caps in ((1,[19,20,27,28]),(2,[73,74,85,111])):
            for cap in caps:
                q=d|{"objective_mode":mode}
                expected=oracle(q,cap)
                result=stability(q,cost_limit=cap,mzn=os.environ.get("MZN","minizinc"),solver=os.environ.get("MZN_SOLVER","gecode"))
                if expected is None:self.assertEqual(result,{"status":"infeasible-within-limit","cost_limit":cap,"solution":None})
                else:self.assertEqual(verify_stability(q,result),expected)
        self.assertEqual([oracle(d,c)[0] for c in (20,27,28)],[2,1,0])

    def test_cli_stability_receipt_and_invalid_cap(self):
        d=instance()|{"change_budget":3}
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"input.json";p.write_text(json.dumps(d))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            result=subprocess.run(cmd+["stability",str(p),"--cost-limit","27"],capture_output=True,text=True,timeout=35)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=Path(tmp)/"receipt.json";receipt.write_text(result.stdout)
            check=subprocess.run(cmd+["verify",str(p),str(receipt)],capture_output=True,text=True,timeout=15)
            self.assertEqual(check.returncode,0,check.stderr)
            self.assertEqual(json.loads(result.stdout)["result"]["solution"]["moves"],1)
            bad=subprocess.run(cmd+["stability",str(p),"--cost-limit","-1"],capture_output=True,text=True,timeout=10)
            self.assertEqual(bad.returncode,2)
