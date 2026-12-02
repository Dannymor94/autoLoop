"""AL-507: real local synthetic subprocess, durable receipt, canonical fencing."""
import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.database import create_database_engine,migrate,sqlite_url
from autoloop.dispatcher import Dispatcher,DispatchRejected
from autoloop.durable_offline_runner import DurableOfflineRunner,WORKER
from autoloop.runner_worker import RunnerWorker
from autoloop.runner import MockAdapter

class DurableRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)
        self.receipts=self.root/"receipts";self.receipts.mkdir(mode=0o700)
        self.trees=self.root/"trees";self.trees.mkdir()
        self.tree=self.trees/"pilot";self.tree.mkdir();(self.tree/".git").mkdir()
        url=sqlite_url(self.root/"db.sqlite");migrate(url)
        self.engine=create_database_engine(url)
        self.d=Dispatcher(self.engine)
        self.d.add_project(project_id="P",name="Synthetic")
        self.d.add_plan(plan_id="PL",project_id="P",spec_hash="a"*64)
        self.d.add_task(task_id="A",plan_id="PL",title="Test",acceptance_spec_hash="b"*64)
        self.claim=self.d.claim_next(worker_id=WORKER,idempotency_key="test-start")
        self.rid=self.claim["request_id"]
        self.directory=self.receipts/self.claim["attempt_id"]
        self.worker=self.reopen()
    def tearDown(self):
        self.engine.dispose();self.temp.cleanup()
    def reopen(self):
        return DurableOfflineRunner(self.engine,root=self.receipts,worktree_root=self.trees)
    def reserve(self,provider="codex"):
        return self.worker.reserve(request_id=self.rid,provider=provider,worktree=self.tree)
    def test_codex_synthetic_exit_recovery(self):
        self.reserve()
        self.assertEqual(self.worker.run_synthetic(self.rid)["status"],"EXIT_RECEIPT")
        self.assertEqual(self.d.get_task("A")["state"],"RUNNING")
        with self.assertRaises((DispatchRejected,FileExistsError)):
            self.reopen().run_synthetic(self.rid)
        first=self.reopen().reconcile(self.rid)
        self.assertEqual(first["status"],"VERIFYING")
        self.assertEqual(self.reopen().reconcile(self.rid),first)
        self.assertEqual(self.d.pending_outbox(),[])
    def test_claude_synthetic_exit_recovery(self):
        self.reserve("claude")
        self.worker.run_synthetic(self.rid)
        self.assertEqual(self.reopen().reconcile(self.rid)["status"],"VERIFYING")
    def test_lost_response_after_db_evidence(self):
        self.reserve();self.worker.run_synthetic(self.rid)
        with patch.object(self.worker.d,"runner_completed",side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):self.worker.reconcile(self.rid)
        self.assertEqual(self.d.get_task("A")["state"],"RUNNING")
        self.assertEqual(self.reopen().reconcile(self.rid)["status"],"VERIFYING")
    def test_intent_without_receipt_never_relaunches(self):
        self.reserve()
        with patch("autoloop.durable_offline_runner.run_attempt",side_effect=RuntimeError("crash")):
            with self.assertRaises(RuntimeError):self.worker.run_synthetic(self.rid)
        self.assertEqual(self.reopen().reconcile(self.rid)["status"],"UNKNOWN")
        with self.assertRaises(FileExistsError):self.reopen().run_synthetic(self.rid)
        self.assertEqual(self.d.get_task("A")["state"],"RUNNING")
    def test_tampered_prompt_rejected(self):
        self.reserve();(self.directory/"prompt.txt").write_text("different")
        with self.assertRaisesRegex(RuntimeError,"PROMPT_HASH_MISMATCH"):self.worker.run_synthetic(self.rid)
        self.assertFalse((self.directory/"dispatch.intent").exists())
    def test_stop_and_stale_fence(self):
        self.reserve()
        self.d.request_stop(task_id="A",idempotency_key="stop-pending")
        with self.assertRaisesRegex(DispatchRejected,"OWNER_STOP_PENDING"):self.worker.run_synthetic(self.rid)
        self.assertFalse((self.directory/"dispatch.intent").exists())
    def test_legacy_worker_isolated(self):
        with self.assertRaisesRegex(DispatchRejected,"WRAPPER_COMMAND_REQUIRES_DURABLE_RUNNER"):
            RunnerWorker(self.engine).deliver_start(request_id=self.rid,adapter=MockAdapter(allowed_worktree_root=self.trees),worktree=self.tree)
        payload=self.d.pending_outbox()[0]["payload_hash"]
        with self.assertRaisesRegex(DispatchRejected,"WRAPPER_COMMAND_REQUIRES_DURABLE_RUNNER"):
            self.d.acknowledge_delivery(request_id=self.rid,payload_digest=payload)
    def test_tampered_exit_rejected(self):
        self.reserve();self.worker.run_synthetic(self.rid)
        (self.directory/"stdout.jsonl").write_text('{"type":"turn.completed","other":1}\n')
        self.assertEqual(self.reopen().reconcile(self.rid)["status"],"UNKNOWN")
        self.assertEqual(self.d.get_task("A")["state"],"RUNNING")

    def test_completion_cannot_bypass_exit_evidence(self):
        with self.assertRaisesRegex(DispatchRejected,"WRAPPER_EXIT_EVIDENCE_REQUIRED"):
            self.d.runner_completed(task_id="A",attempt_id=self.claim["attempt_id"],fencing_token=1,artifact_hash="a"*64)
        self.assertEqual(self.d.get_task("A")["state"],"RUNNING")

    def test_stop_after_exit_record_before_completion(self):
        self.reserve();self.worker.run_synthetic(self.rid)
        with patch.object(self.worker.d,"runner_completed",side_effect=TimeoutError):
            with self.assertRaises(TimeoutError):self.worker.reconcile(self.rid)
        self.d.request_stop(task_id="A",idempotency_key="stop-after-exit")
        with self.assertRaisesRegex(DispatchRejected,"OWNER_STOP_PENDING"):
            self.reopen().reconcile(self.rid)
        self.assertEqual(self.d.get_task("A")["state"],"RUNNING")
