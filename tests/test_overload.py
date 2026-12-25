"""Independent direct enumeration of window and eligible-pool overload cuts."""
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_pool_plan import fixture
from test_robust_plan import pack
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def example():
    a=fixture(n=2,h=2,p=3)|{"duration":[2,2],"cpu":[2,2],"eligible":[[1,1,0],[1,1,0]],
        "pool_cpu_capacity":[[1,1],[1,1],[10,10]],"power_capacity":[10,10]}
    b=a|{"pool_cpu_capacity":[[1,0],[1,1],[10,10]]}
    return pack([a,b],[1,1],1)

def direct(d,left,right,resource,pools):
    mandatory=[min(sum(start<=t<start+dur for t in range(left,right+1))
                  for start in range(r,end-dur+1))
               for r,end,dur in zip(d["release"],d["deadline"],d["duration"])]
    forced=[resource==1 or all(not allowed or pools[k] for k,allowed in enumerate(row)) for row in d["eligible"]]
    demand=sum(s*demand for s,demand,f in zip(mandatory,d[{1:"power",2:"cpu",3:"memory"}[resource]],forced) if f)
    if resource==1:
        cap=sum(min(row[t-1] for row in d["scenario_power_capacity"]) for t in range(left,right+1))
    else:
        table=d["scenario_pool_"+{2:"cpu",3:"memory"}[resource]+"_capacity"]
        cap=sum(min(row[k][t-1] for row in table) for t in range(left,right+1)
                for k,v in enumerate(pools) if v)
    return mandatory,forced,demand,cap,demand-cap

def oracle(d):
    best=-10**9
    for left in range(1,d["horizon"]+1):
        for right in range(left,d["horizon"]+1):
            for res in (1,2,3):
                subsets=[(0,)*d["pools"]] if res==1 else [p for p in product((0,1),repeat=d["pools"]) if any(p)]
                for pools in subsets:best=max(best,direct(d,left,right,res,pools)[-1])
    return best

class OverloadTests(unittest.TestCase):
    def test_fixed_certificate_and_tampering(self):
        from overload_study import verify_overload
        d=example()
        p={"left":1,"right":2,"resource":2,"pools":[1,1,0],"mandatory_slots":[2,2],
           "forced_jobs":[1,1],"demand":8,"capacity":3,"deficit":5}
        report={"status":"overload-proven","solution":p}
        self.assertEqual(verify_overload(d,report),5)
        for invalid in (p|{"capacity":4},p|{"forced_jobs":[1,0]},p|{"mandatory_slots":[1,2]},
                        p|{"pools":[1,0,0]},p|{"resource":1},p|{"deficit":True}):
            with self.assertRaises(ValueError):verify_overload(d,report|{"solution":invalid})
        with self.assertRaises(ValueError):verify_overload(d,report|{"status":"no-overload-certificate"})
    def test_native_hall_subset_and_global_overload_match_direct_enumeration(self):
        from overload_study import overload,verify_overload
        opts={"mzn":os.environ.get("MZN","minizinc"),"timeout":30}
        d=example()
        r=overload(d,**opts)
        self.assertEqual(r["status"],"overload-proven")
        self.assertEqual(verify_overload(d,r),oracle(d))
        self.assertEqual(r["solution"]["pools"],[1,1,0])
        self.assertEqual(r["solution"]["resource"],2)
        self.assertEqual(r["solution"]["deficit"],5)
        a=fixture(n=2,h=3,p=1)|{"duration":[2,2],"power":[2,2],"power_capacity":[1,1,1]}
        d=pack([a],[1],1)
        r=overload(d,**opts)
        self.assertEqual(verify_overload(d,r),oracle(d))
        self.assertGreater(r["solution"]["deficit"],0)
    def test_no_overload_does_not_mean_precedence_feasible(self):
        from overload_study import overload,verify_overload
        a=fixture(n=2,h=3,p=2)|{"edges":2,"predecessor":[1,2],"successor":[2,1]}
        d=pack([a],[1],1)
        r=overload(d,mzn=os.environ.get("MZN","minizinc"))
        self.assertEqual(r["status"],"no-overload-certificate")
        self.assertLessEqual(verify_overload(d,r),0)
        self.assertEqual(r["solution"]["deficit"],oracle(d))
    def test_cli_certificate_receipt(self):
        from plan import canonical,sha
        d=example()
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"input.json";path.write_text(json.dumps(d))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            r=subprocess.run(cmd+["overload",str(path)],capture_output=True,text=True,timeout=35)
            self.assertEqual(r.returncode,0,r.stderr)
            report=json.loads(r.stdout);self.assertEqual(report["format"],"loadline-overload-v1")
            out=Path(td)/"receipt.json";out.write_text(r.stdout)
            v=subprocess.run(cmd+["verify",str(path),str(out)],capture_output=True,text=True,timeout=10)
            self.assertEqual(v.returncode,0,v.stderr)
            self.assertTrue(json.loads(v.stdout)["infeasibility_independently_proven"])
            report["result"]["solution"]["demand"]=7
            report.pop("receipt_sha256");report["receipt_sha256"]=sha(canonical(report))
            out.write_text(json.dumps(report))
            v=subprocess.run(cmd+["verify",str(path),str(out)],capture_output=True,text=True,timeout=10)
            self.assertEqual(v.returncode,2)
