"""Independent tiny exhaustive control of a shared schedule across scenarios."""
from itertools import product
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest

from test_pool_plan import fixture, evaluate

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))


def robust_fixture():
    a=fixture(n=2,h=3,p=2)
    b=a|{"tariff":[9,0,1],"pool_cpu_capacity":[[1,0,1],[1,1,1]]}
    a["tariff"]=[0,9,1]
    return pack([a,b],[1,3],1)


def pack(scenarios,weights,mode):
    names=("pool_cpu_capacity","pool_memory_capacity","power_capacity","tariff")
    data={k:v for k,v in scenarios[0].items() if k not in names}
    data.update(scenarios=len(scenarios),weights=weights,objective_mode=mode)
    for name in names:data["scenario_"+name]=[v[name] for v in scenarios]
    return data


def scenario(d,k):
    names=("pool_cpu_capacity","pool_memory_capacity","power_capacity","tariff")
    out={key:value for key,value in d.items() if not key.startswith("scenario_") and key not in ("scenarios","weights","objective_mode")}
    for name in names:out[name]=d["scenario_"+name][k]
    return out


def evaluate_robust(d,starts,pools):
    values=[evaluate(scenario(d,k),starts,pools) for k in range(d["scenarios"])]
    if any(v is None for v in values):return None
    charges=[v[0] for v in values]
    cost=max(charges) if d["objective_mode"]==1 else sum(w*c for w,c in zip(d["weights"],charges))
    return cost,values[0][1],charges,values[0][2]


def oracle(d):
    best=None
    for starts in product(*(range(r,end-t+1) for r,end,t in zip(d["release"],d["deadline"],d["duration"]))):
        for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
            result=evaluate_robust(d,starts,pools)
            if result is not None and (best is None or result[:2]<best):best=result[:2]
    return best


class RobustTransportTests(unittest.TestCase):
    def test_independent_witness_and_tamper_validation(self):
        from robust_transport import validate_robust,verify_robust
        d=robust_fixture()
        validate_robust(d)
        solution={"starts":[3,3],"pools":[1,2],"load":[0,0,2],"scenario_charges":[2,2],
                  "worst_charge":2,"weighted_charge":8,"peak_load":2,"makespan":3,"objective":11}
        self.assertEqual(verify_robust(d,solution),(2,3))
        for bad in (solution|{"scenario_charges":[2,3]},solution|{"pools":[1,1]},solution|{"peak_load":1},solution|{"objective":10},solution|{"makespan":"bad"}):
            with self.assertRaises(ValueError):verify_robust(d,bad)
        for bad in (d|{"weights":[1,0]},d|{"scenarios":3},d|{"objective_mode":True},
                    d|{"scenario_tariff":[[0,1,2],[0,1,True]]}):
            with self.assertRaises(ValueError):validate_robust(bad)


class RobustNativeTests(unittest.TestCase):
    def run_instance(self,d):
        from robust_transport import solve_robust
        result=solve_robust(d,mzn=os.environ.get("MZN","minizinc"),solver=os.environ.get("MZN_SOLVER","gecode"),timeout=15)
        expected=oracle(d)
        if expected is None:
            self.assertEqual(result,{"status":"infeasible","solution":None});return
        self.assertEqual(result["status"],"optimal")
        s=result["solution"]
        observed=evaluate_robust(d,s["starts"],s["pools"])
        self.assertIsNotNone(observed)
        self.assertEqual(observed[:2],expected)
        self.assertEqual(observed[2:],(s["scenario_charges"],s["load"]))

    def test_conflicting_tariff_and_capacity_scenarios(self):
        d=robust_fixture()
        self.run_instance(d)
        self.run_instance(d|{"objective_mode":2})
        # Each scenario is feasible alone, but no common slot is feasible.
        a=fixture(n=1,h=2,p=1)|{"power_capacity":[1,0]}
        b=a|{"power_capacity":[0,1]}
        self.assertIsNotNone(oracle(pack([a],[1],1)))
        self.assertIsNotNone(oracle(pack([b],[1],1)))
        self.run_instance(pack([a,b],[1,1],1))

    def test_seeded_shared_assignments_against_exact_oracle(self):
        rng=random.Random(202612250850)
        for i in range(12):
            a=fixture(n=rng.randint(1,3),h=3,p=2)
            a["duration"]=[rng.randint(1,2) for _ in range(a["n"])]
            scenes=[a|{"tariff":[rng.randrange(5) for _ in range(3)],
                       "power_capacity":[rng.randrange(4) for _ in range(3)],
                       "pool_memory_capacity":[[rng.randrange(3) for _ in range(3)] for _ in range(2)]}
                    for _ in range(2)]
            with self.subTest(i=i):self.run_instance(pack(scenes,[1,2],1+i%2))

    def test_cli_receipt_exact_native_model_and_verify(self):
        d=robust_fixture()
        with tempfile.TemporaryDirectory() as td:
            source=Path(td)/"instance.json";source.write_text(json.dumps(d))
            command=[sys.executable,str(ROOT/"scripts/plan.py")]
            result=subprocess.run(command+["solve",str(source)],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=Path(td)/"receipt.json";receipt.write_text(result.stdout)
            v=subprocess.run(command+["verify",str(source),str(receipt)],capture_output=True,text=True,timeout=20)
            self.assertEqual(v.returncode,0,v.stderr)
            self.assertTrue(json.loads(v.stdout)["witness_verified"])
