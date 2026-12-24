"""Paired tariff scenarios with independent exact two-job oracle."""
import json
import os
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from test_plan import small,oracle,evaluate


class SensitivityTests(unittest.TestCase):
    def test_reprice_and_reoptimize_same_constraints(self):
        from sensitivity import compare
        a=small(n=2,h=4)|{"tariff":[0,0,5,5],"duration":[2,2],"power_capacity":[1]*4}
        # Keep two jobs nonoverlapping for a same-cost independent control.
        b=a|{"tariff":[5,5,0,0]}
        args={"mzn":os.environ.get("MZN","minizinc"),"solver":os.environ.get("MZN_SOLVER","gecode")}
        report=compare(a,b,**args)
        self.assertEqual(report["status"],"optimal")
        self.assertEqual((report["baseline"]["charge"],report["baseline"]["makespan"]),oracle(a))
        self.assertEqual((report["alternative"]["charge"],report["alternative"]["makespan"]),oracle(b))
        repriced=evaluate(b,report["baseline"]["starts"])[0][0]
        self.assertEqual(report["baseline_at_alternative_tariff"],repriced)
        self.assertEqual(report["modeled_charge_reduction"],0)
        # A single job shifts from an early cheap slot to a later cheap slot.
        a=small(n=1,h=4)|{"tariff":[0,2,4,5]}
        b=a|{"tariff":[5,4,2,0]}
        report=compare(a,b,**args)
        self.assertEqual(report["baseline"]["starts"],[1])
        self.assertEqual(report["alternative"]["starts"],[4])
        self.assertEqual(report["modeled_charge_reduction"],5)

    def test_requires_same_non_tariff_inputs(self):
        from sensitivity import compare
        a=small(1,4)
        with self.assertRaisesRegex(ValueError,"only tariff"):
            compare(a,a|{"cpu_capacity":[2]*4})
