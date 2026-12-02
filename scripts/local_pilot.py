#!/usr/bin/env python3
"""Single disposable local pilot. No production DB, provider CLI or merge."""
import argparse
import getpass
import json
from pathlib import Path
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from autoloop.api import create_app
from autoloop.database import create_database_engine,migrate,sqlite_url
from autoloop.dispatcher import Dispatcher
from autoloop.durable_offline_runner import DurableOfflineRunner,WORKER

def seed(root):
    receipts=root/"receipts";receipts.mkdir(mode=0o700)
    trees=root/"trees";trees.mkdir(mode=0o700)
    worktree=trees/"synthetic";worktree.mkdir();(worktree/".git").mkdir()
    url=sqlite_url(root/"pilot.sqlite");migrate(url);engine=create_database_engine(url)
    try:
        d=Dispatcher(engine)
        for provider in ("codex","claude"):
            project="offline-"+provider
            d.add_project(project_id=project,name="Synthetic "+provider)
            d.add_plan(plan_id="plan-"+project,project_id=project,spec_hash="a"*64)
            d.add_task(task_id=project,plan_id="plan-"+project,title="Offline fixture "+provider,acceptance_spec_hash="b"*64)
            claim=d.claim_next(worker_id=WORKER,project_id=project,idempotency_key="pilot-"+project)
            runner=DurableOfflineRunner(engine,root=receipts,worktree_root=trees)
            runner.reserve(request_id=claim["request_id"],provider=provider,worktree=worktree)
            if runner.run_synthetic(claim["request_id"])["status"]!="EXIT_RECEIPT":
                raise RuntimeError("NO_SYNTHETIC_RECEIPT")
            if runner.reconcile(claim["request_id"])["status"]!="VERIFYING":
                raise RuntimeError("NO_SYNTHETIC_COMPLETION")
        d.add_project(project_id="demo-browser",name="Browser delivery demo")
        d.add_plan(plan_id="plan-browser",project_id="demo-browser",spec_hash="c"*64)
        d.add_task(task_id="browser-1",plan_id="plan-browser",title="Synthetic handoff",
            instructions="Synthetic autoLoop test only. Reply with TEST ACK; do not modify GitHub or run an agent.",acceptance_spec_hash="d"*64)
        return engine
    except BaseException:
        engine.dispose()
        raise

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ui",action="store_true",help="Serve disposable owner UI on loopback")
    parser.add_argument("--extension-id",help="Optional unpacked private Chrome extension ID")
    args=parser.parse_args()
    if args.extension_id and not args.ui:
        parser.error("--extension-id requires --ui")
    password=None
    if args.ui:
        password=getpass.getpass("Temporary local pilot password (12+ characters): ")
        if len(password)<12:
            parser.error("Password must contain at least 12 characters")
    with tempfile.TemporaryDirectory(prefix="autoloop-local-pilot-") as tmp:
        engine=seed(Path(tmp))
        try:
            print(json.dumps({"mode":"DISPOSABLE_SYNTHETIC","tasks":Dispatcher(engine).list_tasks(),
                 "provider_calls":0,"merge":False},indent=2),flush=True)
            if args.ui:
                import uvicorn
                app=create_app(engine,owner_password=password,secure_cookie=False,gateway_pilot=True,
                    route_pilot=True,device_extension_id=args.extension_id)
                print("Open http://127.0.0.1:8765/ui/ . Ctrl-C deletes the disposable pilot DB.",flush=True)
                uvicorn.run(app,host="127.0.0.1",port=8765,proxy_headers=False)
        finally:
            engine.dispose()
if __name__=="__main__":
    main()
