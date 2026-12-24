import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"scripts/plan.py"
FIXTURE=ROOT/"fixtures/night.json"


class CliTests(unittest.TestCase):
    def call(self,*args):
        return subprocess.run([sys.executable,str(SCRIPT),*map(str,args)],cwd="/tmp",
                              capture_output=True,text=True,timeout=20)

    def test_run_and_verify_from_another_directory(self):
        with tempfile.TemporaryDirectory() as root:
            result=self.call("solve",FIXTURE)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=json.loads(result.stdout)
            self.assertEqual(receipt["result"]["status"],"optimal")
            self.assertEqual(receipt["result"]["solution"]["charge"],45)
            path=Path(root)/"receipt.json"
            path.write_text(result.stdout)
            verified=self.call("verify",FIXTURE,path,"--expected-sha256",receipt["receipt_sha256"])
            self.assertEqual(verified.returncode,0,verified.stderr)
            report=json.loads(verified.stdout)
            self.assertTrue(report["witness_verified"])
            self.assertFalse(report["optimality_independently_proven"])
            receipt["result"]["solution"]["load"]=[0]*8
            receipt.pop("receipt_sha256")
            data=json.dumps(receipt,sort_keys=True,separators=(",",":")).encode()
            receipt["receipt_sha256"]=hashlib.sha256(data).hexdigest()
            path.write_text(json.dumps(receipt))
            denied=self.call("verify",FIXTURE,path)
            self.assertEqual(denied.returncode,2)
            self.assertEqual(denied.stdout,"")

    def test_invalid_and_infeasible_distinguished(self):
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"input.json"
            data=json.loads(FIXTURE.read_text())
            p.write_text(json.dumps(data|{"cpu_capacity":[0]*8}))
            outcome=self.call("solve",p)
            self.assertEqual(outcome.returncode,3,outcome.stderr)
            self.assertEqual(json.loads(outcome.stdout)["result"],{"status":"infeasible","solution":None})
            receipt=Path(root)/"receipt.json"
            receipt.write_text(outcome.stdout)
            self.assertEqual(self.call("verify",p,receipt).returncode,2)
            p.write_text('{"n":1,"n":2}')
            failed=self.call("solve",p)
            self.assertEqual(failed.returncode,2)
            self.assertEqual(failed.stdout,"")

    def test_pool_receipt_binds_model_and_assignment(self):
        from test_pool_plan import fixture
        with tempfile.TemporaryDirectory() as root:
            p=Path(root)/"pool.json"
            p.write_text(json.dumps(fixture()|{"eligible":[[1,0],[0,1]],"tariff":[0,1,9]}))
            result=self.call("solve",p)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=json.loads(result.stdout)
            self.assertEqual(receipt["result"]["solution"]["pools"],[1,2])
            self.assertEqual(receipt["model_sha256"],hashlib.sha256((ROOT/"models/pools.mzn").read_bytes()).hexdigest())
            r=Path(root)/"receipt.json";r.write_text(result.stdout)
            self.assertEqual(self.call("verify",p,r).returncode,0)
            self.assertEqual(self.call("verify",FIXTURE,r).returncode,2)
