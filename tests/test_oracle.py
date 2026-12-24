"""Independent check of the exhaustive oracle's evidence boundary."""
import json
import unittest
from pathlib import Path

from test_plan import evaluate, oracle, small


class OracleTests(unittest.TestCase):
    def test_known_fixture_optimum_and_mutated_witness(self):
        data=json.loads((Path(__file__).resolve().parents[1]/"fixtures/night.json").read_text())
        self.assertEqual(oracle(data),(45,8))
        self.assertIsNone(evaluate(data,[1,1,1,1]))
        self.assertIsNone(evaluate(data,[4,5,6,7]))

    def test_independent_resource_caps_and_boundary(self):
        for name in ("cpu","memory","power"):
            model=small(2,2)
            model[name+"_capacity"]=[1,1]
            self.assertIsNone(evaluate(model,[1,1]))
            self.assertEqual(evaluate(model,[1,2]),((0,2),[1,1]))
            model[name+"_capacity"]=[0,0]
            self.assertIsNone(oracle(model))

    def test_false_or_noninteger_start_never_becomes_an_integer(self):
        model=small(1,2)
        for bad in (True,1.0,"1",0,3):
            self.assertIsNone(evaluate(model,[bad]))
        self.assertEqual(oracle(model),(0,1))
