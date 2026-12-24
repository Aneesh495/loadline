"""Independent exhaustive assignment/start oracle for heterogeneous pools."""
from itertools import product
import json
import os
from pathlib import Path
import random
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
MODEL=ROOT/"models/pools.mzn"
MZN=os.environ.get("MZN","minizinc")
SOLVER=os.environ.get("MZN_SOLVER","gecode")


def fixture(n=2,h=3,p=2):
    return dict(n=n,horizon=h,pools=p,edges=0,duration=[1]*n,release=[1]*n,deadline=[h+1]*n,
                cpu=[1]*n,memory=[1]*n,power=[1]*n,
                pool_cpu_capacity=[[1]*h for _ in range(p)],pool_memory_capacity=[[1]*h for _ in range(p)],
                power_capacity=[n]*h,tariff=[0]*h,eligible=[[1]*p for _ in range(n)],predecessor=[],successor=[])


def evaluate(d,starts,pools):
    n,h=d["n"],d["horizon"]
    if len(starts)!=n or len(pools)!=n:return None
    ends=[s+t for s,t in zip(starts,d["duration"])]
    for j,(s,f,k) in enumerate(zip(starts,ends,pools)):
        if not d["release"][j]<=s<f<=d["deadline"][j] or not 1<=k<=d["pools"] or not d["eligible"][j][k-1]:return None
    if any(ends[a-1]>starts[b-1] for a,b in zip(d["predecessor"],d["successor"])):return None
    loads=[]
    for t in range(1,h+1):
        active=[j for j in range(n) if starts[j]<=t<ends[j]]
        load=sum(d["power"][j] for j in active)
        if load>d["power_capacity"][t-1]:return None
        for k in range(1,d["pools"]+1):
            for resource in ("cpu","memory"):
                if sum(d[resource][j] for j in active if pools[j]==k)>d["pool_"+resource+"_capacity"][k-1][t-1]:return None
        loads.append(load)
    return sum(x*y for x,y in zip(loads,d["tariff"])),max(ends)-1,loads


def oracle(d):
    best=None
    for starts in product(*(range(r,end-t+1) for r,end,t in zip(d["release"],d["deadline"],d["duration"]))):
        for pools in product(range(1,d["pools"]+1),repeat=d["n"]):
            result=evaluate(d,starts,pools)
            if result is not None and (best is None or result[:2]<best):best=result[:2]
    return best


class PoolModelTests(unittest.TestCase):
    def run_model(self, d):
        with tempfile.TemporaryDirectory() as r:
            file=Path(r)/"instance.json";file.write_text(json.dumps(d))
            p=subprocess.run([MZN,"--solver",SOLVER,str(MODEL),str(file)],capture_output=True,text=True,timeout=20)
        self.assertEqual(p.returncode,0,p.stderr)
        best=oracle(d)
        if best is None:
            self.assertEqual(p.stdout.strip(),"=====UNSATISFIABLE=====")
            return
        self.assertEqual(p.stdout.strip().splitlines()[-1],"==========")
        sol=json.loads([l for l in p.stdout.splitlines() if l.startswith("{")][-1])
        observed=evaluate(d,sol["starts"],sol["pools"])
        self.assertIsNotNone(observed)
        self.assertEqual(observed[:2],best)
        self.assertEqual((sol["charge"],sol["makespan"],sol["load"]),observed)
        self.assertEqual(sol["objective"],sol["charge"]*(d["horizon"]+1)+sol["makespan"])

    def test_eligible_pool_memory_and_global_power(self):
        d=fixture()|{"eligible":[[1,0],[0,1]],"pool_memory_capacity":[[0,1,1],[1,1,1]],"tariff":[0,1,9]}
        self.run_model(d)
        self.run_model(d|{"power_capacity":[0,0,0]})
        self.run_model(d|{"eligible":[[1,0],[1,0]],"pool_cpu_capacity":[[0,0,0],[2,2,2]]})

    def test_seeded_pool_assignments_against_oracle(self):
        rng=random.Random(20261224)
        for i in range(16):
            d=fixture(n=rng.randint(1,3),h=3,p=2)
            n=d["n"]
            d["eligible"]=[[rng.randint(0,1),1] if j%2 else [1,rng.randint(0,1)] for j in range(n)]
            d["duration"]=[rng.randint(1,2) for _ in range(n)]
            d["tariff"]=[rng.randint(0,4) for _ in range(3)]
            for res in ("cpu","memory"):
                d["pool_"+res+"_capacity"]=[[rng.randint(0,2) for _ in range(3)] for _ in range(2)]
            d["power_capacity"]=[rng.randint(0,3) for _ in range(3)]
            with self.subTest(i=i):self.run_model(d)
