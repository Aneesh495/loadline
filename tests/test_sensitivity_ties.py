import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
from test_plan import small, evaluate
from sensitivity import compare


def result(data, starts):
    (charge, finish), load = evaluate(data,starts)
    return {"status":"optimal","solution":{"starts":starts,"load":load,
            "charge":charge,"makespan":finish,"objective":charge*(data["horizon"]+1)+finish}}


class SensitivityTieTests(unittest.TestCase):
    def test_equal_cost_later_finish_is_not_optimal(self):
        a=small(n=1,h=4)
        b=a|{"tariff":[0,0,0,1]}
        with patch("sensitivity.solve", side_effect=[result(a,[1]),result(b,[3])]):
            with self.assertRaisesRegex(ValueError,"available feasible witness"):
                compare(a,b)
        with patch("sensitivity.solve", side_effect=[result(a,[3]),result(b,[1])]):
            with self.assertRaisesRegex(ValueError,"available feasible witness"):
                compare(a,b)

    def test_cheaper_but_later_can_be_optimal(self):
        a=small(n=1,h=4)|{"tariff":[0,1,2,3]}
        b=a|{"tariff":[3,2,1,0]}
        with patch("sensitivity.solve",side_effect=[result(a,[1]),result(b,[4])]):
            self.assertEqual(compare(a,b)["modeled_charge_reduction"],3)
