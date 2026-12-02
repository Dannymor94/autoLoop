"""Read-only CI and QA handoff tests; synthetic API, real SQLite."""
import base64
import copy
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.github_ci import REPO, REPO_ID, WORKFLOW, WORKFLOW_ID, STEPS, COMMANDS, observe, ObservationRejected
from autoloop.database import create_database_engine,migrate,sqlite_url
from autoloop.dispatcher import Dispatcher
from autoloop.qa_handoff import prepare
from autoloop.evidence import sha256_canonical

HEAD="a"*40
BASE="b"*40
MERGE="c"*40
TREE="d"*40
PR=25
RUN=100
JOB=200

def blob(raw):
    return {"type":"file","encoding":"base64","content":base64.b64encode(raw).decode(),
        "sha":hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()}

class Remote:
    def __init__(self):
        repo={"id":REPO_ID,"full_name":REPO}
        self.pr={"number":PR,"state":"open","merged":False,"head":{"sha":HEAD,"repo":repo},
            "base":{"sha":BASE,"repo":repo},"merge_commit_sha":MERGE}
        self.run={"id":RUN,"repository":repo,"head_repository":repo,"event":"pull_request",
            "workflow_id":WORKFLOW_ID,"path":WORKFLOW,"head_sha":HEAD,"status":"completed",
            "conclusion":"success","run_attempt":1,"pull_requests":[{"number":PR,"head":self.pr["head"],"base":self.pr["base"]}]}
        self.job={"id":JOB,"name":"check","run_id":RUN,"run_attempt":1,"head_sha":HEAD,"status":"completed","conclusion":"success",
            "steps":[{"name":name,"status":"completed","conclusion":"success"} for name in STEPS]}
        self.git={"sha":MERGE,"parents":[{"sha":BASE},{"sha":HEAD}],"tree":{"sha":TREE}}
        self.workflow=blob((ROOT/WORKFLOW).read_bytes())
        self.requirements=blob(b"synthetic==1\n")
        self.log="[command]/usr/bin/git log -1 --format=%H\n"+MERGE+"\nSuccessfully set up CPython (3.12.16)\n##[group]Run "+COMMANDS[0]+"\n"
        self.drift=False
        self.pr_reads=0
    def json(self,path):
        if path=="/pulls/25":
            self.pr_reads+=1
            r=copy.deepcopy(self.pr)
            if self.drift and self.pr_reads>1:r["base"]["sha"]="e"*40
            return r
        if path=="/actions/runs/100":return copy.deepcopy(self.run)
        if path=="/actions/runs/100/attempts/1/jobs?per_page=100":return {"total_count":1,"jobs":[copy.deepcopy(self.job)]}
        if path=="/git/commits/"+MERGE:return copy.deepcopy(self.git)
        if path in ("/contents/"+WORKFLOW+"?ref="+MERGE,"/contents/"+WORKFLOW+"?ref="+BASE):
            return copy.deepcopy(self.workflow)
        if path=="/contents/requirements-dev.txt?ref="+MERGE:return copy.deepcopy(self.requirements)
        raise AssertionError(path)
    def logs(self,job):
        assert job==JOB
        return self.log

class ObserverTests(unittest.TestCase):
    def observe(self,r):
        return observe(r,pr_number=PR,run_id=RUN)
    def test_exact_metadata_and_no_acceptance(self):
        r=Remote()
        result=self.observe(r)
        self.assertEqual(result.tested_commit_sha,MERGE)
        self.assertEqual(result.tested_tree_sha,TREE)
        self.assertEqual(result.python_version,"3.12.16")
        self.assertFalse(result.report()["acceptance_authorized"])
    def test_run_not_successful(self):
        r=Remote();r.run["conclusion"]="failure"
        with self.assertRaisesRegex(ObservationRejected,"CI_NOT_SUCCESSFUL"):self.observe(r)
    def test_skipped_step_rejected(self):
        r=Remote();r.job["steps"][-1]["conclusion"]="skipped"
        with self.assertRaisesRegex(ObservationRejected,"CI_REQUIRED_STEP_MISSING"):self.observe(r)
    def test_wrong_workflow_or_repo_rejected(self):
        for key,val in (("workflow_id",1),("head_repository",{"id":0})):
            r=Remote();r.run[key]=val
            with self.assertRaisesRegex(ObservationRejected,"WRONG_CI_RUN"):self.observe(r)
    def test_merge_parent_order_and_actual_checkout(self):
        r=Remote();r.git["parents"].reverse()
        with self.assertRaisesRegex(ObservationRejected,"CI_MERGE_PARENTS_MISMATCH"):self.observe(r)
        r=Remote();r.log=r.log.replace(MERGE,HEAD)
        with self.assertRaisesRegex(ObservationRejected,"CI_TESTED_COMMIT_STALE"):self.observe(r)
    def test_tampered_workflow_and_blob(self):
        r=Remote();r.workflow=blob(b"changed")
        with self.assertRaisesRegex(ObservationRejected,"UNTRUSTED_WORKFLOW"):self.observe(r)
        r=Remote();r.requirements["sha"]="0"*40
        with self.assertRaisesRegex(ObservationRejected,"GITHUB_BLOB_MISMATCH"):self.observe(r)
    def test_ref_drift(self):
        r=Remote();r.drift=True
        with self.assertRaisesRegex(ObservationRejected,"PR_CHANGED_DURING_OBSERVATION"):self.observe(r)
    def test_missing_setup_evidence_cannot_be_forged_in_test_output(self):
        r=Remote();r.log="##[group]Run "+COMMANDS[0]+"\n"+r.log
        with self.assertRaisesRegex(ObservationRejected,"CI_SETUP_EVIDENCE_AMBIGUOUS"):self.observe(r)

class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.spec=b"synthetic acceptance spec"
        url=sqlite_url(self.root/"db.sqlite");migrate(url)
        self.engine=create_database_engine(url)
        self.d=Dispatcher(self.engine)
        self.d.add_project(project_id="P",name="Synthetic",repo_url="https://github.com/"+REPO)
        self.d.add_plan(plan_id="PL",project_id="P",spec_hash="f"*64)
        self.d.add_task(task_id="T",plan_id="PL",title="Synthetic",acceptance_spec_hash=hashlib.sha256(self.spec).hexdigest())
        self.claim=self.d.claim_next(worker_id="offline-wrapper",idempotency_key="test-claim")
        self.observation=observe(Remote(),pr_number=PR,run_id=RUN)
        self.output=self.root/"qa.json"
    def tearDown(self):
        self.engine.dispose();self.temp.cleanup()
    def finish(self):
        self.d.runner_completed(task_id="T",attempt_id=self.claim["attempt_id"],fencing_token=1,artifact_hash="e"*64)
    def prepare(self,spec=None):
        return prepare(self.engine,task_id="T",attempt_id=self.claim["attempt_id"],observation=self.observation,
                       acceptance_spec=self.spec if spec is None else spec,output=self.output)
    def test_handoff_requires_verified_attempt_and_spec(self):
        with self.assertRaisesRegex(ObservationRejected,"TASK_NOT_READY_FOR_QA"):self.prepare()
        self.finish()
        with self.assertRaisesRegex(ObservationRejected,"ACCEPTANCE_SPEC_CHANGED"):self.prepare(b"wrong")
        self.assertFalse(self.output.exists())
    def test_private_immutable_request_no_transition(self):
        self.finish()
        result=self.prepare()
        packet=json.loads(self.output.read_text())
        self.assertEqual(packet.pop("request_hash"),sha256_canonical(packet))
        self.assertEqual(result["status"],"QA_REQUEST_ONLY")
        self.assertFalse(packet["merge_authorized"])
        self.assertFalse(packet["repair_authorized"])
        self.assertEqual(self.output.stat().st_mode & 0o777,0o600)
        with self.assertRaises(FileExistsError):self.prepare()
        self.assertEqual(self.d.get_task("T")["state"],"VERIFYING")
