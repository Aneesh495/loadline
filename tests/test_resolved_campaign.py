"""Scenario resolution, native exact optimization and independent prefix controls."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_robust_plan import pack,oracle as initial_oracle,evaluate_robust
from test_robust_rolling import oracle as rolling_oracle,witness
from test_rolling import scenario,base

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))


def manifest():
    original=base(scenario())
    a=original|{"tariff":[0,8,8,9,9]}
    b=original|{"tariff":[1,8,8,9,9]}
    initial=deepcopy(pack([a,b],[1,3],1))
    fields={"scenarios","weights"}|{"scenario_"+f for f in
             ("tariff","power_capacity","pool_cpu_capacity","pool_memory_capacity")}
    def forecast(a,b):return json.loads(json.dumps({k:v for k,v in pack([original|{"tariff":a},original|{"tariff":b}],[2,1],1).items() if k in fields}))
    return {"initial":initial,"revisions":[
        dict(cutover=2,change_budget=3,observed_scenario=2,forecast=forecast([1,0,8,0,1],[1,4,8,2,1])),
        dict(cutover=4,change_budget=3,observed_scenario=1,forecast=forecast([1,0,8,5,0],[1,0,8,1,2]))]}


class ResolvedHostTests(unittest.TestCase):
    def test_forecast_preflight_rejects_unobserved_and_retroactive_actuals(self):
        from resolved_campaign import validate_resolved_campaign
        d=manifest();validate_resolved_campaign(d)
        for field in ("scenario_tariff","scenario_power_capacity","scenario_pool_cpu_capacity","scenario_pool_memory_capacity"):
            bad=deepcopy(d)
            rows=bad["revisions"][1]["forecast"][field]
            for row in rows:
                if "pool" in field:row[0][0]+=1
                else:row[0]+=1
            with self.subTest(field=field),self.assertRaises(ValueError):validate_resolved_campaign(bad)
        for value in (0,3,True):
            bad=deepcopy(d);bad["revisions"][0]["observed_scenario"]=value
            with self.assertRaises(ValueError):validate_resolved_campaign(bad)
        bad=deepcopy(d);bad["revisions"][0]["observed_scenario"]=1
        with self.assertRaises(ValueError):validate_resolved_campaign(bad)

    def test_independent_prefix_witness_and_receipt_tamper(self):
        from resolved_campaign import stage_input,verify_resolved_campaign,rolling_input
        from robust_transport import ROBUST_FIELDS
        from plan import make_receipt,verify_receipt
        d=manifest()
        first=witness(d["initial"],[1,1,3],[1,2,1])
        stage1=stage_input(d["initial"],first,d["revisions"][0])
        s1=witness(rolling_input(stage1),[1,1,4],[1,2,1])|{"executed_charge":2}
        stage2=stage_input({k:stage1[k] for k in ROBUST_FIELDS},s1,d["revisions"][1])
        s2=witness(rolling_input(stage2),[1,1,5],[1,2,1])|{"executed_charge":2}
        result=dict(status="complete",initial=first,stages=[s1,s2],failed_revision=None)
        report=verify_resolved_campaign(d,result)
        self.assertEqual(report["executed_charges"],[2,2])
        self.assertEqual(report["observed_scenarios"],[2,1])
        self.assertEqual(report["committed_jobs"],[2,2])
        receipt=make_receipt(d,result,"gecode")
        self.assertEqual(receipt["format"],"loadline-resolved-campaign-v1")
        self.assertEqual(verify_receipt(d,receipt)["verified_revisions"],2)
        for altered in (s2|{"executed_charge":3},s2|{"starts":[2,1,5]}):
            forged=make_receipt(d,result|{"stages":[s1,altered]},"gecode")
            with self.assertRaises(ValueError):verify_receipt(d,forged)
        partial=result|{"status":"infeasible-revision","stages":[s1],"failed_revision":2}
        report=verify_resolved_campaign(d,partial)
        self.assertFalse(report["infeasibility_independently_proven"])
        self.assertEqual(report["verified_revisions"],1)


class ResolvedNativeTests(unittest.TestCase):
    def test_native_chain_and_direct_resolved_prefix_assertion(self):
        from resolved_campaign import run_resolved_campaign,stage_input,rolling_input,verify_resolved_campaign
        from robust_transport import ROBUST_FIELDS
        d=manifest();mzn=os.environ.get("MZN","minizinc")
        result=run_resolved_campaign(d,mzn=mzn,solver=os.environ.get("MZN_SOLVER","gecode"))
        self.assertEqual(result["status"],"complete")
        initial=result["initial"]
        self.assertEqual(evaluate_robust(d["initial"],initial["starts"],initial["pools"])[:2],initial_oracle(d["initial"]))
        prior=d["initial"];prev=initial
        for revision,sol in zip(d["revisions"],result["stages"],strict=True):
            stage=stage_input(prior,prev,revision)
            self.assertEqual(evaluate_robust({k:stage[k] for k in ROBUST_FIELDS},sol["starts"],sol["pools"])[:2],
                             rolling_oracle(rolling_input(stage)))
            prior,prev={k:stage[k] for k in ROBUST_FIELDS},sol
        self.assertTrue(verify_resolved_campaign(d,result)["complete"])
        wrong=stage_input(d["initial"],initial,d["revisions"][0])
        wrong["observed_tariff"]=[9]+wrong["observed_tariff"][1:]
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"wrong.json";path.write_text(json.dumps(wrong))
            native=subprocess.run([mzn,"--solver","gecode",str(ROOT/"models/resolved_rolling.mzn"),str(path)],
                                  capture_output=True,text=True,timeout=20)
            self.assertNotEqual(native.returncode,0)
            self.assertIn("forecast rewrites resolved global calendar",native.stderr)

    def test_cli_resolved_campaign_and_offline_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"manifest.json";path.write_text(json.dumps(manifest()))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            result=subprocess.run(cmd+["campaign",str(path)],capture_output=True,text=True,timeout=40)
            self.assertEqual(result.returncode,0,result.stderr)
            receipt=Path(tmp)/"receipt.json";receipt.write_text(result.stdout)
            replay=subprocess.run(cmd+["verify",str(path),str(receipt)],capture_output=True,text=True,timeout=20)
            self.assertEqual(replay.returncode,0,replay.stderr)
            self.assertEqual(json.loads(replay.stdout)["observed_scenarios"],[2,1])

class ResolvedCloseoutTests(unittest.TestCase):

    def test_late_closeout_or_infeasibility_cannot_escape_shared_deadline(self):
        from unittest.mock import patch
        from resolved_campaign import run_resolved_campaign,rolling_input
        for elapsed in (0.9,1.0,1.1):
            d=manifest()|{"closeout_scenario":2};clock=[0.0];calls=[]
            def first(data,**options):
                clock[0]=0.1
                return dict(status="optimal",solution=witness(data,[1,1,3],[1,2,1]))
            def revision(data,**options):
                calls.append(options["timeout"])
                k=len(calls)
                clock[0]=0.2*k if k<3 else elapsed
                solution=witness(rolling_input(data),[1,1,min(5,3+k)],[1,2,1])|{"executed_charge":2}
                if k==3:solution["executed_charge"]=4
                return dict(status="optimal",solution=solution)
            with self.subTest(elapsed=elapsed), patch("resolved_campaign.time.monotonic",side_effect=lambda:clock[0]), patch("resolved_campaign.solve_robust",side_effect=first), patch("resolved_campaign.solve_resolved",side_effect=revision):
                if elapsed>=1:
                    with self.assertRaisesRegex(ValueError,"campaign timeout"):
                        run_resolved_campaign(d,timeout=1)
                else:
                    self.assertEqual(run_resolved_campaign(d,timeout=1)["status"],"complete")
        clock=[0.0]
        def late(*args,**options):
            clock[0]=1.1
            return dict(status="infeasible",solution=None)
        with patch("resolved_campaign.time.monotonic",side_effect=lambda:clock[0]), patch("resolved_campaign.solve_robust",side_effect=late):
            with self.assertRaisesRegex(ValueError,"campaign timeout"):
                run_resolved_campaign(manifest(),timeout=1)

    def test_closeout_replay_binds_full_charge_and_all_starts(self):
        from resolved_campaign import stage_input,verify_resolved_campaign,rolling_input,closeout_input
        from robust_transport import ROBUST_FIELDS
        from plan import make_receipt,verify_receipt
        d=manifest()|{"closeout_scenario":2}
        first=witness(d["initial"],[1,1,3],[1,2,1])
        stage1=stage_input(d["initial"],first,d["revisions"][0])
        s1=witness(rolling_input(stage1),[1,1,4],[1,2,1])|{"executed_charge":2}
        stage2=stage_input({k:stage1[k] for k in ROBUST_FIELDS},s1,d["revisions"][1])
        s2=witness(rolling_input(stage2),[1,1,5],[1,2,1])|{"executed_charge":2}
        final={k:stage2[k] for k in ROBUST_FIELDS}
        close=closeout_input(final,s2,d["closeout_scenario"])
        fixed=witness(rolling_input(close),[1,1,5],[1,2,1])|{"executed_charge":4}
        result=dict(status="complete",initial=first,stages=[s1,s2],failed_revision=None,closeout=fixed)
        report=verify_receipt(d,make_receipt(d,result,"gecode"))
        self.assertTrue(report["closeout_verified"])
        self.assertEqual(report["realized_charge"],4)
        self.assertEqual(report["segment_charges"],[2,0,2])
        for forged in (fixed|{"executed_charge":3},fixed|{"starts":[1,1,4]}):
            with self.assertRaises(ValueError):verify_resolved_campaign(d,result|{"closeout":forged})
        with self.assertRaises(ValueError):verify_resolved_campaign(d,result|{"status":"infeasible-revision","failed_revision":2,"stages":[s1]})
        with self.assertRaises(ValueError):verify_resolved_campaign(d|{"closeout_scenario":True},result)
        partial=verify_resolved_campaign(d,result|{"status":"infeasible-revision","failed_revision":2,"stages":[s1],"closeout":None})
        self.assertFalse(partial["closeout_verified"])
        self.assertIsNone(partial["realized_charge"])

    def test_native_closeout_is_fixed_witness(self):
        from resolved_campaign import run_resolved_campaign,verify_resolved_campaign
        for selected in (1,2):
            data=manifest()|{"closeout_scenario":selected}
            result=run_resolved_campaign(data,mzn=os.environ.get("MZN","minizinc"),
                                         solver=os.environ.get("MZN_SOLVER","gecode"))
            self.assertEqual(result["status"],"complete")
            report=verify_resolved_campaign(data,result)
            self.assertTrue(report["closeout_verified"])
            self.assertEqual(sum(report["segment_charges"]),report["realized_charge"])
            self.assertEqual(result["closeout"]["starts"],result["stages"][-1]["starts"])
            self.assertEqual(result["closeout"]["pools"],result["stages"][-1]["pools"])
