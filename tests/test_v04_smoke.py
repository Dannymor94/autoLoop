"""Deterministic tests for the disposable dispatcher fixtures."""
import base64
import copy
import json
import sys
import threading
import unittest
import urllib.error
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import v04_smoke as s


class Remote:
    def __init__(self):
        self.lock=threading.Lock()
        self.race={"schema":1,"fixture":"AL-510-RACE","revision":0,"winner":None}
        self.ack={"schema":1,"fixture":"AL-503C","revision":1,"command_id":s.CID,"state":"CLAIMED","claim_id":"claim-actions-001-8f29c6d1","evidence_comment_id":None}
        self.comment={"id":123,"user":{"login":s.OWNER,"id":s.OWNER_ID},"issue_url":s.API+"/issues/17","body":"AUTOLOOP_ACK "+s.CID+" "+self.ack["claim_id"]}
        self.comments=[self.comment]
        self.writes=0
        self.fail_after_write=False
        self.sha=lambda q: __import__("hashlib").sha1(json.dumps(q,sort_keys=True).encode()).hexdigest()

    def __call__(self,path,token,body=None):
        with self.lock:
            if path.startswith("/issues/comments/"):
                return copy.deepcopy(self.comment)
            if path.startswith("/issues/17/comments?"):
                return copy.deepcopy(self.comments)
            is_race="race-probe.json" in path
            q=self.race if is_race else self.ack
            if body is None:
                return {"encoding":"base64","sha":self.sha(q),"content":base64.b64encode(json.dumps(q).encode()).decode()}
            if body["sha"] != self.sha(q):
                raise urllib.error.HTTPError("https://example.invalid",409,"conflict",{},None)
            new=json.loads(base64.b64decode(body["content"]))
            self.writes+=1
            if is_race:self.race=new
            else:self.ack=new
            if self.fail_after_write:
                raise TimeoutError("response lost after commit")
            return {}


class SmokeTests(unittest.TestCase):
    def test_race(self):
        r=Remote()
        self.assertEqual(s.race("fake",r)["result"],"PASS")
        self.assertEqual(r.writes,1)
        self.assertEqual(s.race("fake",r)["result"],"ALREADY_COMPLETED")
        self.assertEqual(r.writes,1)

    def test_ack_only(self):
        r=Remote()
        self.assertEqual(s.reconcile("fake",r)["result"],"ACK_RECONCILED")
        self.assertEqual(r.ack["revision"],2)
        self.assertEqual(s.reconcile("fake",r)["result"],"ALREADY_ACKED")
        self.assertEqual(r.writes,1)

    def test_timeout_after_commit(self):
        r=Remote();r.fail_after_write=True
        with self.assertRaises(TimeoutError):s.reconcile("fake",r)
        self.assertEqual(r.writes,1)
        r.fail_after_write=False
        self.assertEqual(s.reconcile("fake",r)["result"],"ALREADY_ACKED")
        self.assertEqual(r.writes,1)

    def test_no_ack_and_unknown(self):
        r=Remote();r.comments=[]
        self.assertEqual(s.reconcile("fake",r)["result"],"WAITING_ACK")
        self.assertEqual(r.writes,0)
        r.ack.update(state="UNKNOWN",revision=2)
        r.comments=[r.comment]
        self.assertEqual(s.reconcile("fake",r)["result"],"ACK_RECONCILED")
        self.assertEqual(r.ack["revision"],3)

    def test_wrong_author_and_duplicate(self):
        for mode in ("author","duplicate","claim","issue"):
            r=Remote()
            if mode=="author":r.comment["user"]["id"]=1
            elif mode=="duplicate":r.comments.append(copy.deepcopy(r.comment))
            elif mode=="claim":r.comment["body"]+="x"
            else:r.comment["issue_url"]+="0"
            with self.assertRaises(ValueError):s.reconcile("fake",r)
            self.assertEqual(r.writes,0)

    def test_no_arbitrary_target(self):
        with self.assertRaises(ValueError):s.put("fake","main","queue.json","a"*40,{},Remote())
