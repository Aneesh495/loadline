"""Native robust handover decisions against a separate joint enumeration."""
from copy import deepcopy
from itertools import product
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from test_rolling import scenario as anchor,base
from test_robust_plan import pack,evaluate_robust
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def instance():
    a=base(anchor())
    a["tariff"]=[9,9,9,0,1]
    b=deepcopy(a)|{"tariff":[9,9,1,9,0]}
    return pack([a,b],[1,3],1)|{k:anchor()[k] for k in ("cutover","previous_starts","previous_pools","change_budget")}

def robust_base(d):
    return {k:v for k,v in d.items() if k not in ("cutover","previous_starts","previous_pools","change_budget")}

def oracle(d):
    best=None
    for starts in product(*(range(r,e-t+1) for r,e,t in zip(d["release"],d["deadline"],d["duration"]))):
        for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
            changed=0
            for j in range(d["n"]):
                previous=(d["previous_starts"][j],d["previous_pools"][j])
                if previous[0]<d["cutover"]:
                    if (starts[j],pools[j])!=previous:break
                else:
                    if starts[j]<d["cutover"]:break
                    changed+=(starts[j],pools[j])!=previous
            else:
                if changed>d["change_budget"]:continue
                value=evaluate_robust(robust_base(d),starts,pools)
                if value is not None and (best is None or value[:2]<best):best=value[:2]
    return best

def witness(d,starts,pools):
    cost,span,charges,loads=evaluate_robust(robust_base(d),starts,pools)
    return dict(starts=starts,pools=pools,load=loads,scenario_charges=charges,worst_charge=max(charges),
                weighted_charge=sum(w*c for w,c in zip(d["weights"],charges)),
                peak_load=max(loads),makespan=span,objective=cost*(d["horizon"]+1)+span)

class RobustRollingTests(unittest.TestCase):
    def test_scenario_prefix_and_witness(self):
        from robust_rolling import validate_robust_rolling,verify_robust_rolling
        d=instance()
        validate_robust_rolling(d)
        for field in ("scenario_tariff","scenario_power_capacity","scenario_pool_cpu_capacity","scenario_pool_memory_capacity"):
            bad=deepcopy(d)
            if "pool" in field:bad[field][1][0][0]+=1
            else:bad[field][1][0]+=1
            with self.subTest(field=field),self.assertRaises(ValueError):validate_robust_rolling(bad)
        good=witness(d,[1,4,4],[1,2,1])
        self.assertEqual(verify_robust_rolling(d,good),(36,4))
        with self.assertRaises(ValueError):verify_robust_rolling(d|{"change_budget":3},witness(d,[2,4,4],[1,2,1]))
        with self.assertRaises(ValueError):verify_robust_rolling(d|{"change_budget":0},good)

    def test_native_minimax_and_weighted_handover(self):
        from robust_rolling import solve_robust_rolling
        d=instance();rng=random.Random(1051)
        cases=[d,d|{"objective_mode":2},d|{"change_budget":0}]
        blocked=deepcopy(d);blocked["scenario_power_capacity"][1][1]=0;cases.append(blocked)
        for i in range(10):
            v=deepcopy(d)
            v["change_budget"]=rng.randrange(4);v["objective_mode"]=1+i%2
            for s in range(v["scenarios"]):
                v["scenario_tariff"][s][1:]=[rng.randrange(8) for _ in range(4)]
                v["scenario_power_capacity"][s][1:]=[rng.randrange(4) for _ in range(4)]
            cases.append(v)
        for case in cases:
            with self.subTest(mode=case["objective_mode"],budget=case["change_budget"]):
                answer=solve_robust_rolling(case,mzn=os.environ.get("MZN","minizinc"),solver=os.environ.get("MZN_SOLVER","gecode"))
                expected=oracle(case)
                if expected is None:self.assertEqual(answer,{"status":"infeasible","solution":None})
                else:
                    self.assertEqual(answer["status"],"optimal")
                    sol=answer["solution"]
                    self.assertEqual(evaluate_robust(robust_base(case),sol["starts"],sol["pools"])[:2],expected)

    def test_robust_rolling_receipt_binds_all_models(self):
        from plan import make_receipt,verify_receipt,canonical,sha
        d=instance();good=witness(d,[1,4,4],[1,2,1])
        r=make_receipt(d,{"status":"optimal","solution":good},"gecode")
        self.assertEqual(r["format"],"loadline-robust-rolling-v1")
        self.assertEqual(verify_receipt(d,r)["changed_jobs"],1)
        names=("models/robust.mzn","models/robust_core.mzn","models/robust_rolling.mzn","models/handover.mzn","models/observed_prefix.mzn")
        self.assertEqual(r["model_sha256"],sha(canonical({p:sha((ROOT/p).read_bytes()) for p in names})))
        forged=make_receipt(d,{"status":"optimal","solution":witness(d,[2,4,4],[1,2,1])},"gecode")
        with self.assertRaises(ValueError):verify_receipt(d,forged)

    def test_cli_robust_rolling_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);p=root/"input.json";p.write_text(json.dumps(instance()))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            result=subprocess.run(cmd+["solve",str(p)],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=root/"receipt.json";receipt.write_text(result.stdout)
            replay=subprocess.run(cmd+["verify",str(p),str(receipt)],capture_output=True,text=True,timeout=20)
            self.assertEqual(replay.returncode,0,replay.stderr)
            self.assertTrue(json.loads(replay.stdout)["witness_verified"])
