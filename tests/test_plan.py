"""Independent exhaustive oracle: product of starts, then direct slot sums."""
from itertools import product
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
MZN = os.environ.get("MZN", "minizinc")
SOLVER = os.environ.get("MZN_SOLVER", "gecode")
MODEL = ROOT / "models" / "plan.mzn"


def evaluate(data, starts):
    n, h = data["n"], data["horizon"]
    if len(starts) != n or any(type(s) is not int for s in starts):
        return None
    finish = [s+d for s,d in zip(starts,data["duration"])]
    for j in range(n):
        if not data["release"][j] <= starts[j] < finish[j] <= data["deadline"][j]:
            return None
    for before, after in zip(data["predecessor"], data["successor"]):
        if finish[before-1] > starts[after-1]:
            return None
    loads = []
    for t in range(1,h+1):
        members = [j for j in range(n) if starts[j] <= t < finish[j]]
        for name in ("cpu","memory","power"):
            used = sum(data[name][j] for j in members)
            if used > data[name+"_capacity"][t-1]:
                return None
            if name=="power":
                loads.append(used)
    charge = sum(a*b for a,b in zip(loads,data["tariff"]))
    return (charge,max(finish)-1), loads


def oracle(data):
    choices = [range(r, d-duration+1) for r,d,duration in zip(
        data["release"], data["deadline"],data["duration"])]
    best = None
    for starts in product(*choices):
        v=evaluate(data,starts)
        if v is not None and (best is None or v[0] < best):
            best=v[0]
    return best


def small(n=2,h=4):
    return dict(n=n,horizon=h,edges=0,duration=[1]*n,release=[1]*n,deadline=[h+1]*n,
                cpu=[1]*n,memory=[1]*n,power=[1]*n,cpu_capacity=[n]*h,
                memory_capacity=[n]*h,power_capacity=[n]*h,tariff=[0]*h,
                predecessor=[],successor=[])


class PlanTests(unittest.TestCase):
    def run_model(self,data,model=MODEL):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"input.json"
            path.write_text(json.dumps(data))
            return subprocess.run([MZN,"--solver",SOLVER,str(model),str(path)],
                                  capture_output=True,text=True,timeout=20)

    def solve(self,data):
        result=self.run_model(data)
        self.assertEqual(result.returncode,0,result.stderr)
        expected=oracle(data)
        if expected is None:
            self.assertIn("=====UNSATISFIABLE=====",result.stdout)
            self.assertFalse(any(line.startswith("{") for line in result.stdout.splitlines()))
            return None
        self.assertEqual(result.stdout.strip().splitlines()[-1],"==========",result.stdout)
        solutions=[json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
        self.assertTrue(solutions,result.stdout)
        for sol in solutions:
            observed=evaluate(data,sol["starts"])
            self.assertIsNotNone(observed,sol)
            self.assertEqual(sol["load"],observed[1])
            self.assertEqual((sol["charge"],sol["makespan"]),observed[0])
            self.assertEqual(sol["objective"],sol["charge"]*(data["horizon"]+1)+sol["makespan"])
        self.assertEqual((solutions[-1]["charge"],solutions[-1]["makespan"]),expected)
        return solutions[-1]

    def test_fixture_exact_oracle(self):
        fixture=json.loads((ROOT/"fixtures/night.json").read_text())
        result=self.solve(fixture)
        self.assertIsNotNone(result)
        self.assertEqual(result["load"][3],0)

    def test_maintenance_and_independent_resource_limits(self):
        for resource in ("cpu","memory","power"):
            with self.subTest(resource=resource):
                d=small(n=2,h=4)
                d["duration"]=[2,2]
                d[resource+"_capacity"]=[1,1,1,1]
                d["tariff"]=[9,1,1,9]
                sol=self.solve(d)
                self.assertEqual(sol["makespan"],4)
                d[resource+"_capacity"][1]=0
                self.assertIsNone(self.solve(d))

    def test_precedence_half_open_and_cycle(self):
        d=small(n=2,h=3)
        d.update(edges=1,predecessor=[1],successor=[2],duration=[2,1])
        sol=self.solve(d)
        self.assertEqual(sol["starts"],[1,3])
        d.update(edges=2,predecessor=[1,2],successor=[2,1])
        self.assertIsNone(self.solve(d))

    def test_charge_priority_over_completion_and_tie(self):
        d=small(n=1,h=4)
        d["tariff"]=[5,3,0,0]
        sol=self.solve(d)
        self.assertEqual((sol["starts"],sol["charge"],sol["makespan"]),([3],0,3))
        d["tariff"]=[0,0,0,0]
        self.assertEqual(self.solve(d)["starts"],[1])

    def test_seeded_exhaustive_cases(self):
        rng=random.Random(20261224)
        feasible=0
        for case in range(24):
            n,h=rng.randint(1,4),rng.randint(3,6)
            data=small(n,h)
            for j in range(n):
                d=rng.randint(1,min(3,h))
                r=rng.randint(1,h-d+1)
                data["duration"][j]=d
                data["release"][j]=r
                data["deadline"][j]=rng.randint(r+d,h+1)
                for name in ("cpu","memory","power"):
                    data[name][j]=rng.randint(1,3)
            for name in ("cpu","memory","power"):
                data[name+"_capacity"]=[(3*n if case%2==0 else rng.randint(0,6)) for _ in range(h)]
            data["tariff"]=[rng.randint(0,9) for _ in range(h)]
            if n>1 and case%2==1 and case%3==0:
                data.update(edges=1,predecessor=[1],successor=[n])
            with self.subTest(case=case):
                feasible+=self.solve(data) is not None
        self.assertGreaterEqual(feasible,12)
        self.assertLess(feasible,24)

    def test_transitive_precedence_reduction_preserves_feasible_plans_not_direct_edges(self):
        # A positive-duration finish-before-start chain implies its direct
        # transitive shortcut. Compare the *entire* small feasible set with
        # the independent slot oracle, then both actual native optimizations.
        rng = random.Random(2035)
        for case in range(8):
            data = small(3, 5)
            data["duration"] = [1, 1 + case % 2, 1]
            data["tariff"] = [rng.randrange(8) for _ in range(5)]
            data["cpu_capacity"] = [2, 2, 2, 2, 2]
            reduced = data | {"edges": 2, "predecessor": [1, 2], "successor": [2, 3]}
            expanded = data | {"edges": 3, "predecessor": [1, 2, 1], "successor": [2, 3, 3]}
            starts = product(range(1, 6), repeat=3)
            feasible = [(start, evaluate(reduced, list(start))) for start in starts
                        if evaluate(reduced, list(start)) is not None]
            expanded_set = [(start, evaluate(expanded, list(start)))
                            for start in product(range(1, 6), repeat=3)
                            if evaluate(expanded, list(start)) is not None]
            self.assertEqual(feasible, expanded_set)
            self.assertTrue(feasible)
            a, b = self.solve(reduced), self.solve(expanded)
            self.assertEqual((a["charge"], a["makespan"]), (b["charge"], b["makespan"]))
            self.assertEqual(evaluate(reduced, b["starts"]), evaluate(expanded, b["starts"]))
        # Dropping a nonredundant edge changes feasibility, even though the
        # vehicles of the comparison have the same resource/tariff data.
        broken = expanded | {"edges": 1, "predecessor": [1], "successor": [3]}
        witness = [1, 1, 4]
        self.assertIsNotNone(evaluate(broken, witness))
        self.assertIsNone(evaluate(expanded, witness))

    def test_invalid_window_capacity_and_edge_no_result(self):
        for patch in (dict(duration=[0,1]),dict(cpu_capacity=[-1]*4),
                      dict(edges=1,predecessor=[1],successor=[1]),
                      dict(deadline=[1,5])):
            with self.subTest(patch=patch):
                d=small()|patch
                r=self.run_model(d)
                self.assertNotEqual(r.returncode,0,(r.stdout,r.stderr))
                self.assertFalse(any(line.startswith("{") for line in r.stdout.splitlines()))


if __name__=="__main__":
    unittest.main()
