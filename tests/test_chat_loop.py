"""AL-514 tests; no real API calls."""
import base64
import copy
import hashlib
import json
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import chat_loop as m

COMMIT="a"*40
def initial():
    return {"schema":1,"epoch":m.EPOCH,"revision":1,"rounds":[{"round":n,
        "state":"READY" if n==1 else "WAITING","claim":None,"result":None,"ack":None} for n in (1,2,3)]}

class Remote:
    def __init__(self):
        self.current=initial()
        self.source=copy.deepcopy(self.current)
        self.writes=0
        self.fail=False
    def blob(self,q):
        return hashlib.sha1(json.dumps(q,sort_keys=True).encode()).hexdigest()
    def __call__(self,path,token,body=None):
        if body is None:
            q=self.source if path.endswith("ref="+COMMIT) else self.current
            return {"encoding":"base64","sha":self.blob(q),"content":base64.b64encode(json.dumps(q).encode()).decode()}
        if body["sha"]!=self.blob(self.current):raise RuntimeError("CAS_CONFLICT")
        self.current=json.loads(base64.b64decode(body["content"]))
        self.writes+=1
        if self.fail:raise TimeoutError("lost response")
        return {}

class LoopTests(unittest.TestCase):
    def test_claim_result_and_duplicate(self):
        r=Remote()
        self.assertEqual(m.execute("fake",COMMIT,101,1,r)["status"],"RESULT")
        self.assertEqual(r.writes,2)
        self.assertEqual(r.current["revision"],3)
        self.assertEqual(m.execute("fake",COMMIT,101,2,r)["status"],"STALE_NO_EXECUTION")
        self.assertEqual(r.writes,2)
    def test_lost_claim_response_no_retry(self):
        r=Remote();r.fail=True
        with self.assertRaises(TimeoutError):m.execute("fake",COMMIT,101,1,r)
        self.assertEqual(r.current["rounds"][0]["state"],"CLAIMED")
        r.fail=False
        self.assertEqual(m.execute("fake",COMMIT,101,2,r)["status"],"STALE_NO_EXECUTION")
        self.assertEqual(r.writes,1)
    def test_invalid_sequence_and_revision(self):
        for mutate in (lambda q:q["rounds"][1].update(state="READY"),lambda q:q.update(revision=2)):
            q=initial();mutate(q)
            with self.assertRaises(ValueError):m.validate(q)
    def test_result_tamper(self):
        r=Remote();m.execute("fake",COMMIT,101,1,r)
        r.current["rounds"][0]["result"]["value"]["value"]=100
        with self.assertRaises(ValueError):m.validate(r.current)
