"""Production transport independently checks pool eligibility and capacity."""
import json
import os
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from test_pool_plan import fixture,evaluate,oracle


class PoolTransportTests(unittest.TestCase):
    def test_strict_validation_constraints_and_native_witness(self):
        from pool_transport import validate_pool, solve_pool, verify_pool_schedule
        d=fixture()|{"eligible":[[1,0],[0,1]],"pool_memory_capacity":[[0,1,1],[1,1,1]],"tariff":[0,1,9]}
        for patch in ({"pools":True},{"eligible":[[1,0],[0,2]]},{"pool_cpu_capacity":[[1],[1]]},
                      {"pool_memory_capacity":[[1,1,1],[1.,1,1]]},{"cpu_capacity":[1,1,1]}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):validate_pool(d|patch)
        result=solve_pool(d,mzn=os.environ.get("MZN","minizinc"),solver=os.environ.get("MZN_SOLVER","gecode"))
        self.assertEqual(result["status"],"optimal")
        sol=result["solution"]
        self.assertEqual(verify_pool_schedule(d,sol),oracle(d))
        self.assertEqual(evaluate(d,sol["starts"],sol["pools"])[:2],oracle(d))
        for patch in ({"pools":[2,2]},{"pools":[True,2]},{"starts":[1,1]},
                      {"load":[0,0,0]},{"objective":sol["objective"]+1}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):verify_pool_schedule(d,sol|patch)
