"""AL-503 smoke ledger, no network side effects."""
import copy
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import browser_queue as bq


def seed():
    return {"schema":1,"revision":0,"commands":[
        {"command_id":cid,"project_id":"autoLoop","session_generation":1,
         "depends_on":bq.IDS[i-1] if i else None,"state":"WAITING" if i else "READY",
         "claim_id":None,"evidence_comment_id":None}
        for i,cid in enumerate(bq.IDS)]}


class BrowserQueueTests(unittest.TestCase):
    def test_five_sequential_commands(self):
        q=seed()
        for i,cid in enumerate(bq.IDS):
            claim=f"claim-smoke-{i:06d}"
            q=bq.transition(q,"claim",cid,claim)
            self.assertEqual(q["commands"][i]["state"],"CLAIMED")
            with self.assertRaises(ValueError):
                bq.transition(q,"claim",cid,claim)
            if i<4:
                with self.assertRaises(ValueError):
                    bq.transition(q,"claim",bq.IDS[i+1],"claim-other-000001")
            q=bq.transition(q,"ack",cid,claim,100+i)
        self.assertEqual(q["revision"],10)
        self.assertTrue(all(c["state"]=="ACKED" for c in q["commands"]))

    def test_unknown_only_reconciles(self):
        cid=bq.IDS[0];claim="claim-smoke-000001"
        q=bq.transition(seed(),"claim",cid,claim)
        q=bq.transition(q,"unknown",cid,claim)
        for op,token,ev in [("claim",claim,None),("ack","wrong-claim-000001",11),("ack",claim,None)]:
            with self.assertRaises(ValueError):
                bq.transition(q,op,cid,token,ev)
        q=bq.transition(q,"ack",cid,claim,11)
        self.assertEqual(q["commands"][1]["state"],"READY")

    def test_reject_bad_identity_and_out_of_order(self):
        for key,value in [("project_id","other"),("session_generation",True),("state","WAITING"),("claim_id","fake")]:
            q=seed();q["commands"][0][key]=value
            with self.assertRaises(ValueError):bq.validate(q)
        q=seed();q["commands"][1]["state"]="READY"
        with self.assertRaises(ValueError):bq.validate(q)

    def test_ack_requires_exact_owner_evidence(self):
        cid=bq.IDS[0];claim="claim-smoke-000001"
        c={"id":123,"user":{"login":bq.OWNER},"issue_url":bq.API+"/issues/11","body":f"AUTOLOOP_ACK {cid} {claim}"}
        bq.verify_comment(c,cid,claim,123)
        for key,value in [("id",124),("user",{"login":"other"}),("issue_url",bq.API+"/issues/7"),("body","wrong")]:
            bad=copy.deepcopy(c);bad[key]=value
            with self.assertRaises(ValueError):bq.verify_comment(bad,cid,claim,123)

    def test_cas_conflict_not_retried(self):
        q=seed();sha="a"*40
        with patch.object(bq,"load",return_value=(q,sha)),patch.object(bq,"request",side_effect=RuntimeError("conflict")) as req:
            with self.assertRaises(RuntimeError):bq.execute("fake","claim",bq.IDS[0],"claim-smoke-000001")
            req.assert_called_once()
            self.assertEqual(req.call_args.args[2]["sha"],sha)
            self.assertEqual(req.call_args.args[2]["branch"],bq.BRANCH)
        self.assertEqual(q,seed())

    def test_unverified_ack_never_writes(self):
        q=bq.transition(seed(),"claim",bq.IDS[0],"claim-smoke-000001")
        with patch.object(bq,"load",return_value=(q,"a"*40)),patch.object(bq,"request",return_value={}) as req:
            with self.assertRaises(ValueError):bq.execute("fake","ack",bq.IDS[0],"claim-smoke-000001",123)
            req.assert_called_once_with("/issues/comments/123","fake")

    def test_isolated_profile_and_confirmed_write(self):
        _, _, ids=bq.PROFILES["al508"]
        q={"schema":1,"revision":0,"commands":[
            {"command_id":cid,"project_id":"autoLoop","session_generation":1,
             "depends_on":ids[i-1] if i else None,"state":"WAITING" if i else "READY",
             "claim_id":None,"evidence_comment_id":None} for i,cid in enumerate(ids)]}
        with self.assertRaises(ValueError):bq.validate(q)
        claim="claim-smoke-ux-000001"
        new=bq.transition(q,"claim",ids[0],claim,profile="al508")
        with patch.object(bq,"load",side_effect=[(q,"a"*40),(new,"b"*40)]),patch.object(bq,"request",return_value={}) as req:
            self.assertEqual(bq.execute("fake","claim",ids[0],claim,profile="al508"),new)
            self.assertEqual(req.call_args.args[2]["branch"],"smoke/al-508-queue")
        with patch.object(bq,"load",side_effect=[(q,"a"*40),(q,"a"*40)]),patch.object(bq,"request",return_value={}) as req:
            with self.assertRaisesRegex(ValueError,"POST_WRITE_RECONCILIATION_REQUIRED"):
                bq.execute("fake","claim",ids[0],claim,profile="al508")
            req.assert_called_once()
        c={"id":123,"user":{"login":bq.OWNER},"issue_url":bq.API+"/issues/13","body":f"AUTOLOOP_ACK {ids[0]} {claim}"}
        bq.verify_comment(c,ids[0],claim,123,"al508")
        with self.assertRaises(ValueError):bq.verify_comment(c,ids[0],claim,123,"al503")

    def test_ack_only_reconciler(self):
        cid=bq.IDS[0];claim="claim-smoke-000001"
        q=bq.transition(seed(),"claim",cid,claim)
        comment={"id":123,"user":{"login":bq.OWNER},"issue_url":bq.API+"/issues/11","body":f"AUTOLOOP_ACK {cid} {claim}"}
        new=bq.transition(q,"ack",cid,claim,123)
        with patch.object(bq,"load",return_value=(q,"a"*40)),patch.object(bq,"request",return_value=[comment]),patch.object(bq,"execute",return_value=new) as ex:
            self.assertEqual(bq.reconcile("fake",profile="al503")["result"],"ACK_RECONCILED")
            ex.assert_called_once_with("fake","ack",cid,claim,123,profile="al503")
        for comments in ([],[comment,comment],[{**comment,"user":{"login":"other"}}]):
            with patch.object(bq,"load",return_value=(q,"a"*40)),patch.object(bq,"request",return_value=comments),patch.object(bq,"execute") as ex:
                if not comments:
                    self.assertEqual(bq.reconcile("fake",profile="al503")["result"],"WAITING_FOR_ACK")
                else:
                    with self.assertRaises(ValueError):bq.reconcile("fake",profile="al503")
                ex.assert_not_called()
        with patch.object(bq,"load",return_value=(seed(),"a"*40)),patch.object(bq,"request") as req:
            self.assertEqual(bq.reconcile("fake",profile="al503")["result"],"NO_PENDING_ACK")
            req.assert_not_called()
