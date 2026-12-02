"""Synthetic pipeline, using real local Git and SQLite; no provider or remote merge."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.database import create_database_engine,migrate,sqlite_url
from autoloop.dispatcher import Dispatcher,DispatchRejected
from autoloop.runner import MockAdapter
from autoloop.runner_worker import RunnerWorker
from autoloop.qa import Gatekeeper,CIProof,QAProof

class SyntheticRefs:
    def current_head(self,task_id):return "a"*40
    def current_base(self,task_id):return "b"*40

class PipelineTests(unittest.TestCase):
    def test_synthetic_result_reaches_qa_gate_without_merge(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);worktree=root/"worktree";worktree.mkdir()
            subprocess.run(["git","init","-q",str(worktree)],check=True,capture_output=True)
            url=sqlite_url(root/"pilot.sqlite");migrate(url);engine=create_database_engine(url)
            try:
                d=Dispatcher(engine)
                d.add_project(project_id="P",name="Synthetic")
                d.add_plan(plan_id="PL",project_id="P",spec_hash="a"*64)
                d.add_task(task_id="A",plan_id="PL",title="Synthetic first",acceptance_spec_hash="b"*64)
                d.add_task(task_id="B",plan_id="PL",title="Dependent",acceptance_spec_hash="b"*64,dependency_ids=["A"])
                claim=d.claim_next(worker_id="mock",idempotency_key="first-tick")
                self.assertEqual(claim["task_id"],"A")
                worker=RunnerWorker(engine)
                worker.deliver_start(request_id=claim["request_id"],adapter=MockAdapter(allowed_worktree_root=root),worktree=worktree)
                self.assertEqual(d.get_task("A")["state"],"RUNNING")
                self.assertTrue(worker.deliver_start(request_id=claim["request_id"],adapter=MockAdapter(allowed_worktree_root=root),worktree=worktree)["duplicate_delivery"])
                self.assertEqual(RunnerWorker(engine).collect_mock_result(claim["request_id"])["state"],"VERIFYING")
                # Explicit test doubles, never presented as observed CI or independent QA.
                ci=CIProof(run_id="synthetic",head_sha="a"*40,base_sha="b"*40,tested_tree_sha="c"*40,
                    workflow_ref="synthetic",conclusion="success",check_commands=("test",),
                    lockfile_sha256_by_path={},ci_workflow_sha256_by_path={"synthetic":"d"*64},tool_versions={})
                qa=QAProof(session_id="synthetic-qa",qa_actor="mock-qa",developer_actor="mock-dev",verdict="PASS",
                    head_sha=ci.head_sha,base_sha=ci.base_sha,tested_tree_sha=ci.tested_tree_sha,
                    fresh_session=True,read_only_source=True,has_push_credentials=False,has_developer_reasoning=False)
                with self.assertRaisesRegex(DispatchRejected,"MERGE_POLICY_DISABLED"):
                    Gatekeeper(engine,refs=SyntheticRefs()).authorize(task_id="A",attempt_id=claim["attempt_id"],
                        ci=ci,qa=qa,changed_paths=["src/toy.py"],allow_merge=False)
                self.assertEqual(d.get_task("A")["state"],"VERIFYING")
                self.assertEqual(d.get_task("B")["state"],"BLOCKED")
                self.assertIsNone(d.claim_next(worker_id="mock",idempotency_key="next-tick"))
            finally:
                engine.dispose()
