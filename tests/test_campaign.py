"""Chronological handover chain using actual public CLI and independent witness."""
from copy import deepcopy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from test_rolling import scenario,base,exhaustive,witness
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def manifest():
    original=base(scenario())
    original["tariff"]=[0,0,8,9,9]
    # At slot2 a cheaper window opens in slots4/5. At slot4, tariff
    # changes again; prior starts before 4 must remain immutable.
    calendars=[]
    for cutoff,tariffs in ((2,[0,0,8,0,1]),(4,[0,0,8,5,0])):
        calendar={k:deepcopy(original[k]) for k in
                  ("tariff","power_capacity","pool_cpu_capacity","pool_memory_capacity")}
        calendar["tariff"]=tariffs
        calendars.append(dict(cutover=cutoff,change_budget=3,calendar=calendar))
    return dict(initial=original,revisions=calendars)

class CampaignTests(unittest.TestCase):

    def test_campaign_rejects_last_solver_result_beyond_shared_deadline(self):
        from unittest.mock import patch
        from rolling_campaign import run_campaign
        for elapsed in (0.9,1.0,1.1):
            d=manifest();clock=[0.0];calls=[]
            def initial(data,**options):
                clock[0]=0.1
                return dict(status="optimal",solution=witness(data,[1,1,3],[1,2,1]))
            def revision(data,**options):
                calls.append(options["timeout"])
                clock[0]=0.4 if len(calls)==1 else elapsed
                return dict(status="optimal",solution=witness(data,[1,1,3+len(calls)],[1,2,1]))
            with self.subTest(elapsed=elapsed), patch("rolling_campaign.time.monotonic",side_effect=lambda:clock[0]), patch("rolling_campaign.solve_pool",side_effect=initial), patch("rolling_campaign.solve_rolling",side_effect=revision):
                if elapsed>=1:
                    with self.assertRaisesRegex(ValueError,"campaign timeout"):
                        run_campaign(d,timeout=1)
                else:
                    self.assertEqual(run_campaign(d,timeout=1)["status"],"complete")

    def test_manifest_rejects_retroactive_updates(self):
        from rolling_campaign import validate_campaign
        d=manifest();validate_campaign(d)
        for field in ("tariff","power_capacity","pool_cpu_capacity","pool_memory_capacity"):
            bad=deepcopy(d)
            value=bad["revisions"][1]["calendar"][field]
            if field.startswith("pool"):value[0][0]+=1
            else:value[0]+=1
            with self.subTest(field=field),self.assertRaises(ValueError):validate_campaign(bad)
        bad=deepcopy(d);bad["revisions"][1]["cutover"]=2
        with self.assertRaises(ValueError):validate_campaign(bad)

    def test_independent_replay_rejects_forged_prefix_and_status(self):
        from rolling_campaign import verify_campaign_result, stage_input
        from plan import make_receipt,verify_receipt
        d=manifest();initial=witness(d["initial"],[1,1,3],[1,2,1])
        first=stage_input(d["initial"],initial,d["revisions"][0])
        s1=witness(first,[1,1,4],[1,2,1])
        second=stage_input(base(first),s1,d["revisions"][1])
        s2=witness(second,[1,1,5],[1,2,1])
        result=dict(status="complete",initial=initial,stages=[s1,s2],failed_revision=None)
        report=verify_campaign_result(d,result)
        self.assertEqual(report["verified_revisions"],2)
        self.assertEqual(report["committed_jobs"],[2,2])
        r=make_receipt(d,result,"gecode")
        self.assertEqual(r["format"],"loadline-campaign-v1")
        self.assertEqual(verify_receipt(d,r)["verified_revisions"],2)
        bad=witness(second,[2,1,5],[1,2,1])
        forged=make_receipt(d,result|{"stages":[s1,bad]},"gecode")
        with self.assertRaises(ValueError):verify_receipt(d,forged)
        with self.assertRaises(ValueError):verify_campaign_result(d,result|{"status":"infeasible-revision","failed_revision":2})
        partial=dict(status="infeasible-revision",initial=initial,stages=[s1],failed_revision=2)
        check=verify_campaign_result(d,partial)
        self.assertEqual(check["verified_revisions"],1)
        self.assertFalse(check["complete"])
        self.assertFalse(check["infeasibility_independently_proven"])
        empty=dict(status="infeasible-initial",initial=None,stages=[],failed_revision=0)
        report=verify_campaign_result(d,empty)
        self.assertFalse(report["witness_verified"])
        with tempfile.TemporaryDirectory() as tmp:
            inp=Path(tmp)/"input.json";inp.write_text(json.dumps(d))
            rec=Path(tmp)/"receipt.json";rec.write_text(json.dumps(make_receipt(d,empty,"gecode")))
            out=subprocess.run([sys.executable,str(ROOT/"scripts/plan.py"),"verify",str(inp),str(rec)],
                               capture_output=True,text=True,timeout=20)
            self.assertEqual(out.returncode,3)
            self.assertFalse(json.loads(out.stdout)["witness_verified"])

    def test_native_chain_matches_each_independent_optimum(self):
        from rolling_campaign import run_campaign,verify_campaign_result,stage_input
        d=manifest()
        result=run_campaign(d,mzn=os.environ.get("MZN","minizinc"),solver=os.environ.get("MZN_SOLVER","gecode"))
        self.assertEqual(result["status"],"complete")
        prior=d["initial"]
        prev=result["initial"]
        for revision,solution in zip(d["revisions"],result["stages"],strict=True):
            stage=stage_input(prior,prev,revision)
            self.assertEqual((solution["charge"],solution["makespan"]),exhaustive(stage))
            prior,prev=base(stage),solution
        self.assertEqual(verify_campaign_result(d,result)["verified_revisions"],2)
        failed=deepcopy(d);failed["revisions"][0]["calendar"]["power_capacity"]=[3,0,0,0,0]
        # Prefix remains identical to initial capacity at slot1.
        failed["revisions"][1]["calendar"]["power_capacity"]=[3,0,0,0,0]
        answer=run_campaign(failed,mzn=os.environ.get("MZN","minizinc"))
        self.assertEqual(answer["status"],"infeasible-revision")
        self.assertEqual(answer["failed_revision"],1)
        self.assertFalse(verify_campaign_result(failed,answer)["infeasibility_independently_proven"])

    def test_campaign_cli_and_offline_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);data=root/"data.json";data.write_text(json.dumps(manifest()))
            cmd=[sys.executable,str(ROOT/"scripts/plan.py")]
            out=subprocess.run(cmd+["campaign",str(data)],capture_output=True,text=True,timeout=30)
            self.assertEqual(out.returncode,0,out.stderr)
            receipt=root/"receipt.json";receipt.write_text(out.stdout)
            verified=subprocess.run(cmd+["verify",str(data),str(receipt)],capture_output=True,text=True,timeout=20)
            self.assertEqual(verified.returncode,0,verified.stderr)
            self.assertTrue(json.loads(verified.stdout)["complete"])
