"""Direct exhaustive robust power-relief oracle and receipt controls."""
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_pool_plan import fixture
from test_robust_plan import pack,evaluate_robust
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def example():
    a=fixture(n=2,h=2,p=2)|{"power_capacity":[0,0],"tariff":[0,4]}
    b=a|{"tariff":[2,0],"power_capacity":[0,1]}
    return pack([a,b],[1,3],1)

def adjusted(d,relief):
    return d|{"scenario_power_capacity":[[min(1000,c+relief) for c in row] for row in d["scenario_power_capacity"]]}

def oracle(d,limit):
    for relief in range(limit+1):
        best=None
        instance=adjusted(d,relief)
        for starts in product(*(range(r,end-t+1) for r,end,t in zip(d["release"],d["deadline"],d["duration"]))):
            for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
                v=evaluate_robust(instance,starts,pools)
                if v is not None and (best is None or v[:2]<best):best=v[:2]
        if best is not None:return (relief,*best)
    return None

class CapacityStudyTests(unittest.TestCase):
    def test_witness_recomputes_exact_minimum_relief_for_fixed_schedule(self):
        from capacity_study import verify_capacity
        d=example()
        s={"starts":[1,2],"pools":[1,1],"load":[1,1],"scenario_charges":[4,2],
           "worst_charge":4,"weighted_charge":10,"peak_load":1,"makespan":2,"objective":2,"relief":1}
        report={"status":"optimal","max_relief":2,"solution":s}
        self.assertEqual(verify_capacity(d,report),(1,4,2))
        for invalid in (report|{"solution":s|{"relief":2}},report|{"solution":s|{"relief":0}},
                        report|{"solution":s|{"objective":1}},report|{"max_relief":0}):
            with self.assertRaises(ValueError):verify_capacity(d,invalid)
    def test_native_minimum_relief_against_exhaustive_oracle(self):
        from capacity_study import capacity,verify_capacity
        d=example()
        opts={"mzn":os.environ.get("MZN","minizinc"),"timeout":30}
        for mode in (1,2):
            instance=d|{"objective_mode":mode}
            for limit in (0,1,2):
                r=capacity(instance,max_relief=limit,**opts)
                expected=oracle(instance,limit)
                if expected is None:
                    self.assertEqual(r,{"status":"infeasible-within-limit","max_relief":limit,"solution":None})
                else:self.assertEqual(verify_capacity(instance,r),expected)
        # Power relief cannot cure unrelated pool eligibility or CPU capacity.
        impossible=d|{"scenario_pool_cpu_capacity":[[[0,0],[0,0]],[[0,0],[0,0]]]}
        self.assertIsNone(oracle(impossible,3))
        self.assertEqual(capacity(impossible,max_relief=3,**opts)["status"],"infeasible-within-limit")
    def test_cli_capacity_receipt_and_invalid_limit(self):
        from plan import canonical,sha
        d=example()
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/"input.json";source.write_text(json.dumps(d))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            r=subprocess.run(cmd+["capacity",str(source),"--max-relief","2"],capture_output=True,text=True,timeout=35)
            self.assertEqual(r.returncode,0,r.stderr)
            report=json.loads(r.stdout)
            self.assertEqual(report["format"],"loadline-capacity-v1")
            path=Path(td)/"receipt.json";path.write_text(r.stdout)
            v=subprocess.run(cmd+["verify",str(source),str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(v.returncode,0,v.stderr)
            self.assertFalse(json.loads(v.stdout)["optimality_independently_proven"])
            report["result"]["solution"]["relief"]=2
            report.pop("receipt_sha256");report["receipt_sha256"]=sha(canonical(report))
            path.write_text(json.dumps(report))
            v=subprocess.run(cmd+["verify",str(source),str(path)],capture_output=True,text=True,timeout=10)
            self.assertEqual(v.returncode,2)
            self.assertEqual(v.stdout,"")
            bad=subprocess.run(cmd+["capacity",str(source),"--max-relief","1001"],capture_output=True,text=True,timeout=10)
            self.assertEqual(bad.returncode,2)
