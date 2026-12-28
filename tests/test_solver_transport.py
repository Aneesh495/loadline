import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
DATA = json.loads((ROOT / "fixtures/night.json").read_text())
SOL = dict(starts=[5,7,5,6], load=[0,0,0,0,7,6,4,4], charge=45,makespan=8,objective=413)


def wire(solution=SOL, terminal="=========="):
    return json.dumps(solution) + "\n----------\n" + terminal + "\n"


class TransportTests(unittest.TestCase):
    def test_only_terminal_verified_solution_is_accepted(self):
        from transport import parse_result
        self.assertEqual(parse_result(DATA, wire())["solution"], SOL)
        for value in (wire(terminal="=====UNKNOWN====="), wire(terminal=""),
                      wire(terminal="=====UNSATISFIABLE====="), wire()+"unexpected",
                      "==========\n", json.dumps(SOL)+"\n==========\n"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_result(DATA,value)
        self.assertEqual(parse_result(DATA,"=====UNSATISFIABLE=====\n"), {"status":"infeasible","solution":None})

    def test_independent_schedule_rejects_forgery(self):
        from transport import parse_result
        for patch in ({"starts":[5,5,5,6]}, {"starts":[True,7,5,6]}, {"starts":[4,7,5,6]},
                      {"load":[0]*8}, {"charge":44}, {"objective":412}, {"makespan":7},
                      {"starts":[5,7,5,6,7]}, {"extra":0}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                parse_result(DATA,wire(SOL | patch))
        conflict = wire().replace('"charge": 45','"charge": 1, "charge": 45')
        with self.assertRaises(ValueError):
            parse_result(DATA,conflict)


    def test_completed_native_result_observed_after_deadline_is_not_success(self):
        from unittest.mock import patch
        from transport import solve
        for elapsed in (0.5, 1.0, 1.25):
            clock=[0.0]
            class Finished:
                returncode=0
                def __init__(self, args, stdout, stderr):
                    stdout.write(wire().encode())
                    stdout.flush()
                def poll(self):
                    clock[0]=elapsed
                    return 0
                def wait(self):
                    return 0
            with self.subTest(elapsed=elapsed), patch("transport.subprocess.Popen",Finished), patch("transport.time.monotonic",side_effect=lambda:clock[0]):
                if elapsed>=1:
                    with self.assertRaisesRegex(ValueError,"timeout"):
                        solve(DATA,timeout=1)
                else:
                    self.assertEqual(solve(DATA,timeout=1)["solution"],SOL)

    def test_native_result_and_infeasible(self):
        from transport import solve
        mzn = os.environ.get("MZN","minizinc")
        solver = os.environ.get("MZN_SOLVER","gecode")
        result = solve(DATA, mzn=mzn, solver=solver)
        self.assertEqual(result["status"],"optimal")
        self.assertEqual((result["solution"]["charge"],result["solution"]["makespan"]),(45,8))
        blocked = DATA | {"cpu_capacity":[0]*8}
        self.assertEqual(solve(blocked,mzn=mzn,solver=solver)["status"],"infeasible")
