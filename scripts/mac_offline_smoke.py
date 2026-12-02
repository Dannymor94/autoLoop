#!/usr/bin/env python3
"""Disposable Mac/Linux smoke. No agents, account login, external API or merge."""
import json
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.database import create_database_engine,migrate,sqlite_url
from autoloop.dispatcher import Dispatcher
from autoloop.durable_offline_runner import DurableOfflineRunner,WORKER

def main():
    report=[]
    for provider in ("codex","claude"):
        with tempfile.TemporaryDirectory(prefix="autoloop-offline-") as tmp:
            root=Path(tmp); receipts=root/"receipts";receipts.mkdir(mode=0o700)
            trees=root/"trees";trees.mkdir();tree=trees/"synthetic";tree.mkdir();(tree/".git").mkdir()
            url=sqlite_url(root/"pilot.sqlite");migrate(url);engine=create_database_engine(url)
            try:
                d=Dispatcher(engine)
                d.add_project(project_id="P",name="Synthetic")
                d.add_plan(plan_id="PL",project_id="P",spec_hash="a"*64)
                d.add_task(task_id="A",plan_id="PL",title="Offline synthetic test",acceptance_spec_hash="b"*64)
                request=d.claim_next(worker_id=WORKER,idempotency_key="smoke-start")["request_id"]
                runner=DurableOfflineRunner(engine,root=receipts,worktree_root=trees)
                runner.reserve(request_id=request,provider=provider,worktree=tree)
                if runner.run_synthetic(request)["status"]!="EXIT_RECEIPT":
                    raise RuntimeError("NO_EXIT_RECEIPT")
                restarted=DurableOfflineRunner(engine,root=receipts,worktree_root=trees)
                first=restarted.reconcile(request)
                if first["status"]!="VERIFYING" or restarted.reconcile(request)!=first or d.pending_outbox():
                    raise RuntimeError("RECONCILIATION_FAILED")
                report.append({"fixture":provider,"result":"PASS","task_state":"VERIFYING","provider_calls":0})
            finally:
                engine.dispose()
    print(json.dumps({"mode":"OFFLINE_SYNTHETIC","fixtures":report,"merge":False},indent=2))
if __name__=="__main__":
    main()
