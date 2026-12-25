"""Independent rolling horizon enumeration and witness controls."""
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from itertools import product
from test_pool_plan import fixture, evaluate
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def scenario():
    return fixture(n=3,h=5,p=2)|dict(duration=[2,1,1],edges=1,
        predecessor=[1],successor=[3],tariff=[9,9,9,0,1],
        cutover=2,previous_starts=[1,3,4],previous_pools=[1,2,1],change_budget=1)

def base(d):
    return {k:v for k,v in d.items() if k not in ("cutover","previous_starts","previous_pools","change_budget")}

def exhaustive(d):
    best=None
    for starts in product(*(range(r,e-t+1) for r,e,t in zip(d["release"],d["deadline"],d["duration"]))):
        for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
            changed=0
            for i,(s,k) in enumerate(zip(starts,pools)):
                old=(d["previous_starts"][i],d["previous_pools"][i])
                if old[0]<d["cutover"]:
                    if (s,k)!=old:break
                else:
                    if s<d["cutover"]:break
                    changed+=(s,k)!=old
            else:
                if changed>d["change_budget"]:continue
                v=evaluate(base(d),starts,pools)
                if v is not None and (best is None or v[:2]<best):best=v[:2]
    return best

def witness(d,starts,pools):
    charge,span,loads=evaluate(base(d),starts,pools)
    return dict(starts=starts,pools=pools,load=loads,charge=charge,makespan=span,
                objective=charge*(d["horizon"]+1)+span)

class RollingTests(unittest.TestCase):
    def test_handover_witness_and_budget(self):
        from rolling import validate_rolling,verify_rolling_schedule
        d=scenario()
        self.assertEqual(verify_rolling_schedule(d,witness(d,[1,4,4],[1,2,1])),(18,4))
        for starts,pools in (([2,4,4],[1,2,1]),([1,4,4],[2,2,1]),([1,1,4],[1,2,1])):
            self.assertIsNotNone(evaluate(base(d),starts,pools))
            with self.assertRaises(ValueError):verify_rolling_schedule(d|{"change_budget":3},witness(d,starts,pools))
        with self.assertRaises(ValueError):
            verify_rolling_schedule(d|{"change_budget":0},witness(d,[1,4,4],[1,2,1]))
        for patch in ({"cutover":True},{"cutover":0},{"change_budget":4},{"previous_starts":[1,2]},
                      {"previous_pools":[1,3,1]},{"previous_starts":[4,3,4]}):
            with self.assertRaises(ValueError):validate_rolling(d|patch)

    def test_native_replan_matches_exhaustive(self):
        from rolling import solve_rolling
        d=scenario()
        rng=random.Random(1050)
        cases=[d,d|{"change_budget":0},d|{"cutover":6},d|{"power_capacity":[0]*5}]
        for _ in range(12):
            cases.append(d|{"tariff":[rng.randrange(8) for _ in range(5)],
                            "change_budget":rng.randrange(4),"cutover":rng.randrange(1,7),
                            "power_capacity":[rng.randrange(3) for _ in range(5)]})
        for case in cases:
            with self.subTest(case=case):
                expect=exhaustive(case)
                result=solve_rolling(case,mzn=os.environ.get("MZN","minizinc"),solver=os.environ.get("MZN_SOLVER","gecode"))
                if expect is None:self.assertEqual(result,{"status":"infeasible","solution":None})
                else:
                    self.assertEqual(result["status"],"optimal")
                    self.assertEqual((result["solution"]["charge"],result["solution"]["makespan"]),expect)

    def test_receipt_refuses_rehashed_history_rewrite(self):
        from plan import make_receipt,verify_receipt,canonical,sha
        d=scenario()
        good=witness(d,[1,4,4],[1,2,1])
        r=make_receipt(d,{"status":"optimal","solution":good},"gecode")
        self.assertEqual(r["format"],"loadline-rolling-v1")
        self.assertTrue(verify_receipt(d,r)["witness_verified"])
        self.assertEqual(verify_receipt(d,r)["committed_jobs"],1)
        self.assertEqual(verify_receipt(d,r)["changed_jobs"],1)
        bad=witness(d,[2,4,4],[1,2,1])
        forged=make_receipt(d,{"status":"optimal","solution":bad},"gecode")
        with self.assertRaises(ValueError):verify_receipt(d,forged)
        self.assertEqual(r["model_sha256"],sha(canonical({p:sha((ROOT/p).read_bytes()) for p in ("models/pools.mzn","models/rolling.mzn","models/handover.mzn")})))

    def test_cli_rolling_solve_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"input.json";p.write_text(json.dumps(scenario()))
            args=[sys.executable,str(ROOT/"scripts/plan.py")]
            r=subprocess.run(args+["solve",str(p)],capture_output=True,text=True,timeout=20)
            self.assertEqual(r.returncode,0,r.stderr)
            receipt=root/"receipt.json";receipt.write_text(r.stdout)
            v=subprocess.run(args+["verify",str(p),str(receipt)],capture_output=True,text=True,timeout=20)
            self.assertEqual(v.returncode,0,v.stderr)
            self.assertEqual(json.loads(v.stdout)["committed_jobs"],1)
