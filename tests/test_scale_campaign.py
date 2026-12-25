"""Representative 16-job, 24-slot, heterogeneous campaign with an independent block DP."""
from copy import deepcopy
from itertools import product
import json
import os
from pathlib import Path
import sys
import time
import unittest
from test_robust_plan import pack,evaluate_robust

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

FIELDS=("tariff","power_capacity","pool_cpu_capacity","pool_memory_capacity")


def campaign_fixture():
    n=16;h=24;p=3
    duration=[];release=[];deadline=[];cpu=[];memory=[];power=[];eligible=[];pre=[];suc=[]
    for g in range(4):
        start=6*g+1
        duration.extend([2,2,1,1]);release.extend([start]*4);deadline.extend([start+6]*4)
        cpu.extend([2,1,1,2]);memory.extend([1,2,2,1]);power.extend([2,2,1,3])
        eligible.extend([[1,1,0],[0,1,1],[1,0,1],[1,1,0]])
        pre.extend([4*g+1,4*g+2]);suc.extend([4*g+3,4*g+4])
    common=dict(n=n,horizon=h,pools=p,edges=len(pre),duration=duration,release=release,
                deadline=deadline,cpu=cpu,memory=memory,power=power,eligible=eligible,
                predecessor=pre,successor=suc)
    def calendar(k):
        # Explicit synthetic price profiles, pool limits and a periodic maintenance slot.
        return dict(tariff=[1+((t+2*k)%6) for t in range(h)],
                    power_capacity=[6+((t+k)%3) for t in range(h)],
                    pool_cpu_capacity=[[2+int((t+k+i)%5==0) for t in range(h)] for i in range(p)],
                    pool_memory_capacity=[[2+int((t+2*k+i)%7==0) for t in range(h)] for i in range(p)])
    def packed(rows,weights):return pack([common|row for row in rows],weights,1)
    initial=packed([calendar(k) for k in range(3)],[1,2,1])
    current=initial;revisions=[]
    for idx,(cut,selected,count) in enumerate(((7,2,2),(13,1,3),(19,3,2))):
        observed={f:current["scenario_"+f][selected-1] for f in FIELDS}
        rows=[calendar(4+idx*3+k) for k in range(count)]
        for row in rows:
            for f in FIELDS:
                if f.startswith("pool_"):
                    for i in range(p):row[f][i][:cut-1]=observed[f][i][:cut-1]
                else:row[f][:cut-1]=observed[f][:cut-1]
        full=packed(rows,list(range(1,count+1)))
        forecast={k:deepcopy(v) for k,v in full.items() if k in ("scenarios","weights") or k.startswith("scenario_")}
        revisions.append(dict(cutover=cut,observed_scenario=selected,change_budget=8,forecast=forecast))
        current=full
    return dict(initial=initial,revisions=revisions,closeout_scenario=2)


def nondominated(points):
    # Costs are all nonnegative and weights positive. Keeping only coordinate-
    # wise minima preserves feasibility under remaining additive moves/costs
    # and the max operation on span. This oracle never calls MiniZinc.
    points=sorted(set(points))
    result=[]
    for candidate in points:
        if not any(all(a<=b for a,b in zip(other,candidate,strict=True)) for other in result):
            result.append(candidate)
    return result


def block_oracle(data,anchor=None):
    """Enumerate every block schedule and combine exact cost vectors."""
    h=data["horizon"];S=data["scenarios"];p=data["pools"]
    groups=[range(g*4,(g+1)*4) for g in range(4)]
    budget=anchor["change_budget"] if anchor else data["n"]
    cut=anchor["cutover"] if anchor else 1
    for i,j in zip(data["predecessor"],data["successor"],strict=True):
        assert (i-1)//4==(j-1)//4
    # Disjoint windows imply no resource interaction across groups.
    assert all(max(data["deadline"][j] for j in groups[g])<=min(data["release"][j] for j in groups[g+1]) for g in range(3))
    frontier=[(0,*(0 for _ in range(S)),0)]; enumerated=0
    for group in groups:
        ids=list(group)
        choices=[]
        for j in ids:
            if anchor and anchor["previous_starts"][j]<cut:
                choices.append([(anchor["previous_starts"][j],anchor["previous_pools"][j])])
            else:
                choices.append([(start,k+1) for start in range(max(cut,data["release"][j]),data["deadline"][j]-data["duration"][j]+1)
                                for k in range(p) if data["eligible"][j][k]])
        options=[]
        begin=min(data["release"][j] for j in ids);end=max(data["deadline"][j] for j in ids)
        for assignment in product(*choices):
            enumerated+=1
            starts={j:assignment[i][0] for i,j in enumerate(ids)}
            pools={j:assignment[i][1] for i,j in enumerate(ids)}
            if any(starts[a-1]+data["duration"][a-1]>starts[b-1] for a,b in zip(data["predecessor"],data["successor"]) if a-1 in ids):continue
            moves=sum((starts[j],pools[j])!=(anchor["previous_starts"][j],anchor["previous_pools"][j]) for j in ids) if anchor else 0
            if moves>budget:continue
            charges=[0]*S
            for t in range(begin,end):
                active=[j for j in ids if starts[j]<=t<starts[j]+data["duration"][j]]
                load=sum(data["power"][j] for j in active)
                if any(load>data["scenario_power_capacity"][s][t-1] for s in range(S)):break
                if any(sum(data[r][j] for j in active if pools[j]==k+1)>data["scenario_pool_"+r+"_capacity"][s][k][t-1]
                       for r in ("cpu","memory") for s in range(S) for k in range(p)):break
                for s in range(S):charges[s]+=load*data["scenario_tariff"][s][t-1]
            else:
                options.append((moves,*charges,max(starts[j]+data["duration"][j]-1 for j in ids)))
        opts=nondominated(options)
        frontier=nondominated((a[0]+b[0],*(a[i]+b[i] for i in range(1,S+1)),max(a[-1],b[-1]))
                              for a in frontier for b in opts if a[0]+b[0]<=budget)
    if not frontier:return None,enumerated
    score=lambda row: max(row[1:-1]) if data["objective_mode"]==1 else sum(c*w for c,w in zip(row[1:-1],data["weights"],strict=True))
    return min((score(row),row[-1]) for row in frontier),enumerated


class ScaleCampaignTests(unittest.TestCase):
    def test_vector_pruning_matches_direct_product(self):
        from random import Random
        rng=Random(1150)
        for _ in range(200):
            groups=[[tuple(rng.randrange(5) for _ in range(5)) for _ in range(4)] for _ in range(3)]
            budget=rng.randrange(10)
            def combine(a,b):
                return (a[0]+b[0],*(a[i]+b[i] for i in range(1,4)),max(a[-1],b[-1]))
            direct=[combine(combine(a,b),c) for a,b,c in product(*groups) if a[0]+b[0]+c[0]<=budget]
            frontier=[(0,0,0,0,0)]
            for group in groups:
                frontier=nondominated(combine(a,b) for a in frontier for b in nondominated(group) if a[0]+b[0]<=budget)
            score=lambda x:(max(x[1:-1]),x[-1])
            self.assertEqual(min(map(score,direct),default=None),min(map(score,frontier),default=None))

    def test_scale_fixture_and_independent_optimum(self):
        from resolved_campaign import validate_resolved_campaign
        fixture=campaign_fixture();validate_resolved_campaign(fixture)
        self.assertEqual(fixture,json.loads((ROOT/"fixtures/industrial-campaign.json").read_text()))
        optimum,count=block_oracle(fixture["initial"])
        self.assertIsNotNone(optimum)
        self.assertGreater(count,1000)

    def test_native_industrial_campaign_matches_block_oracle(self):
        from resolved_campaign import run_resolved_campaign,verify_resolved_campaign,stage_input,rolling_input
        from robust_transport import ROBUST_FIELDS
        fixture=campaign_fixture();start=time.monotonic()
        report=run_resolved_campaign(fixture,mzn=os.environ.get("MZN","minizinc"),
                    solver=os.environ.get("MZN_SOLVER","gecode"),timeout=90)
        native_seconds=time.monotonic()-start
        self.assertEqual(report["status"],"complete")
        previous=fixture["initial"];prior=report["initial"]
        initial,count=block_oracle(previous)
        self.assertEqual(evaluate_robust(previous,prior["starts"],prior["pools"])[:2],initial)
        scores=[initial];enumerated=count
        for revision,solution in zip(fixture["revisions"],report["stages"],strict=True):
            stage=stage_input(previous,prior,revision)
            next_data={k:stage[k] for k in ROBUST_FIELDS}
            value,count=block_oracle(next_data,rolling_input(stage))
            self.assertEqual(evaluate_robust(next_data,solution["starts"],solution["pools"])[:2],value)
            scores.append(value);enumerated+=count
            previous,prior=next_data,solution
        replay=verify_resolved_campaign(fixture,report)
        self.assertTrue(replay["closeout_verified"])
        self.assertEqual(replay["committed_jobs"],[4,8,12])
        self.assertEqual(sum(replay["segment_charges"]),replay["realized_charge"])
        print("industrial-scale",json.dumps(dict(jobs=16,slots=24,pools=3,revisions=3,
                      scores=scores,enumerated_block_assignments=enumerated,
                      native_seconds=round(native_seconds,3),realized_charge=replay["realized_charge"],
                      segment_charges=replay["segment_charges"]),sort_keys=True))
