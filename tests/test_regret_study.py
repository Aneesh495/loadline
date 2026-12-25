"""Scenario-optimum controls and native minimax regret, with exact tiny oracle."""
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


def contrast():
    a=fixture(n=1,h=3,p=1)|{"tariff":[100,102,110]}
    b=a|{"tariff":[9,0,3]}
    return pack([a,b],[1,1],1)


class RegretTests(unittest.TestCase):
    def test_independent_regret_receipt_witness(self):
        from regret_study import verify_study_result
        d=contrast()
        a={"starts":[1],"pools":[1],"load":[1,0,0],"charge":100,"makespan":1,"objective":401}
        b={"starts":[2],"pools":[1],"load":[0,1,0],"charge":0,"makespan":2,"objective":2}
        shared={"starts":[2],"pools":[1],"load":[0,1,0],"scenario_charges":[102,0],"worst_charge":102,
                "weighted_charge":102,"peak_load":1,"scenario_regrets":[2,0],"worst_regret":2,
                "weighted_regret":2,"makespan":2,"objective":10}
        result={"status":"optimal","scenario_optima":[a,b],"solution":shared}
        self.assertEqual(verify_study_result(d,result),(2,2))
        for bad in (result|{"solution":shared|{"worst_regret":1}},
                    result|{"scenario_optima":[a|{"charge":99},b]},
                    result|{"solution":shared|{"scenario_regrets":[True,0]}}):
            with self.assertRaises(ValueError):verify_study_result(d,bad)

    def test_receipt_binds_all_native_model_dependencies(self):
        from plan import model_digest,canonical,sha
        data=contrast()
        for regret,names in ((False,("models/robust.mzn","models/robust_core.mzn")),
                             (True,("models/pools.mzn","models/robust_core.mzn","models/regret.mzn"))):
            expected=sha(canonical({n:sha((ROOT/n).read_bytes()) for n in names}))
            self.assertEqual(model_digest(data,regret),expected)
        self.assertNotEqual(model_digest(data),model_digest(data,True))

    def test_native_regret_optimum_differs_from_worst_absolute_charge(self):
        from regret_study import study, verify_study_result
        d=contrast()
        result=study(d,mzn=os.environ.get("MZN","minizinc"))
        self.assertEqual(result["status"],"optimal")
        self.assertEqual([x["charge"] for x in result["scenario_optima"]],[100,0])
        s=result["solution"]
        self.assertEqual(s["starts"],[2])
        self.assertEqual(s["scenario_charges"],[102,0])
        self.assertEqual(s["scenario_regrets"],[2,0])
        self.assertEqual(s["worst_regret"],2)
        self.assertEqual(s["objective"],10)
        self.assertEqual(verify_study_result(d,result),(2,2))
        expected=min((max(v[2][0]-100,v[2][1]),v[1]) for start in range(1,4)
                     if (v:=evaluate_robust(d,[start],[1])) is not None)
        self.assertEqual(expected,(2,2))
        with self.assertRaises(ValueError):
            verify_study_result(d,result|{"solution":s|{"scenario_regrets":[0,0]}})

    def test_individually_feasible_but_shared_infeasible(self):
        from regret_study import study
        a=fixture(n=1,h=2,p=1)|{"power_capacity":[1,0]}
        b=a|{"power_capacity":[0,1]}
        result=study(pack([a,b],[1,1],1),mzn=os.environ.get("MZN","minizinc"))
        self.assertEqual(result["status"],"infeasible-shared")
        self.assertIsNone(result["solution"])
        self.assertEqual(len(result["scenario_optima"]),2)
        bad=a|{"power_capacity":[0,0]}
        self.assertEqual(study(pack([a,bad],[1,1],1),mzn=os.environ.get("MZN","minizinc"))["status"],"infeasible-scenario")

    def test_regret_receipt_detects_changed_report(self):
        d=contrast()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); source=root/"input.json";source.write_text(json.dumps(d))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            r=subprocess.run(cmd+["regret",str(source)],capture_output=True,text=True,timeout=20)
            self.assertEqual(r.returncode,0,r.stderr)
            obj=json.loads(r.stdout);self.assertEqual(obj["format"],"loadline-regret-v1")
            path=root/"receipt.json";path.write_text(r.stdout)
            v=subprocess.run(cmd+["verify",str(source),str(path)],capture_output=True,text=True,timeout=20)
            self.assertEqual(v.returncode,0,v.stderr)
            obj["result"]["solution"]["worst_regret"]=0
            obj.pop("receipt_sha256")
            obj["receipt_sha256"]=hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            path.write_text(json.dumps(obj))
            denied=subprocess.run(cmd+["verify",str(source),str(path)],capture_output=True,text=True,timeout=20)
            self.assertEqual(denied.returncode,2)
            self.assertEqual(denied.stdout,"")
