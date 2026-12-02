"""Local synthetic-only integration of the durable wrapper and canonical DB.

Real provider execution intentionally unavailable until host preflight and
process-tree isolation have been validated. No web endpoint or remote executor.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import sys
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from autoloop.attempt_wrapper import load_attempt_spec, reconcile_attempt, run_attempt
from autoloop.database import write_tx
from autoloop.dispatcher import Dispatcher, DispatchRejected, payload_hash
from autoloop.evidence import sha256_canonical
from autoloop.models import CommandReceipt, Event, Outbox, RunnerSession
from autoloop.runner import RunnerCommand, validate_command

RESERVED = "WRAPPER_RESERVED"
FINISHED = "WRAPPER_FINISHED"
WORKER = "offline-wrapper"
PROVIDERS = {"codex", "claude"}


def require(ok, reason):
    if not ok:
        raise DispatchRejected(reason)


def exclusive_file(path, data):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os,"O_NOFOLLOW",0), 0o600)
    with os.fdopen(fd,"wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    parent = os.open(path.parent,os.O_RDONLY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)


class DurableOfflineRunner:
    """One trusted local test worker; never invokes a subscription provider."""
    def __init__(self, engine, *, root: Path, worktree_root: Path):
        self.engine=engine
        self.d=Dispatcher(engine)
        self.root=root.resolve(strict=True)
        self.worktree_root=worktree_root.resolve(strict=True)
        require(self.root.is_dir() and self.worktree_root.is_dir() and
                not self.root.is_relative_to(self.worktree_root) and
                not self.worktree_root.is_relative_to(self.root), "SEPARATE_PRIVATE_ROOTS_REQUIRED")
        require(self.root.stat().st_mode & 0o077 == 0, "PRIVATE_RECEIPT_ROOT_REQUIRED")

    def _active(self, session, request_id):
        outbox=session.scalar(select(Outbox).where(Outbox.request_id==request_id))
        require(outbox is not None and outbox.operation=="START","UNKNOWN_START_COMMAND")
        p=outbox.payload
        require(isinstance(p,dict) and p.get("worker_id")==WORKER and type(p.get("fencing_token")) is int,
                "NOT_OFFLINE_WRAPPER_COMMAND")
        task,attempt,lease=self.d._validate_attempt(session,task_id=outbox.task_id,
              attempt_id=outbox.attempt_id,fencing_token=p["fencing_token"])
        receipt=session.get(CommandReceipt,request_id)
        require(task.state=="RUNNING" and receipt is not None and receipt.operation=="START"
                and receipt.task_id==task.id and receipt.payload_hash==outbox.payload_hash==payload_hash(p)
                and p.get("project_id")==task.project_id and p.get("task_id")==task.id
                and p.get("attempt_id")==attempt.id and p.get("acceptance_spec_hash")==task.acceptance_spec_hash
                and p.get("instructions_hash")==task.instructions_hash,"STALE_WRAPPER_COMMAND")
        require(session.scalar(select(CommandReceipt).where(CommandReceipt.task_id==task.id,
                CommandReceipt.operation=="STOP",CommandReceipt.status=="STOP_PENDING").limit(1)) is None,
                "OWNER_STOP_PENDING")
        return outbox,task,receipt

    def _event(self, session, task, attempt_id, name, details):
        session.add(Event(task_id=task.id,event_type=name,from_state=task.state,to_state=task.state,
             task_version=task.version,attempt_id=attempt_id,details=details))

    def reserve(self, *, request_id, provider, worktree):
        require(provider in PROVIDERS,"UNKNOWN_PROVIDER")
        with write_tx(self.engine) as session:
            outbox,task,receipt=self._active(session,request_id)
            require(session.get(RunnerSession,request_id) is None and outbox.status==receipt.status=="PENDING",
                    "WRAPPER_ALREADY_RESERVED")
            command=RunnerCommand(request_id,outbox.payload,outbox.payload_hash,worktree)
            validate_command(command,allowed_worktree_root=self.worktree_root)
            require(str(UUID(outbox.attempt_id))==outbox.attempt_id,"INVALID_ATTEMPT")
            # Manifest location is derived exclusively from the dispatcher ID.
            directory=self.root/outbox.attempt_id
            directory.mkdir(mode=0o700,exist_ok=False)
            prompt=directory/"prompt.txt"
            raw=outbox.payload["instructions"].encode()
            exclusive_file(prompt,raw)
            manifest={"version":1,"attempt_id":outbox.attempt_id,"request_id":request_id,
                 "fencing_token":outbox.payload["fencing_token"],"provider":provider,
                 "worktree":str(worktree.resolve()),"prompt_path":str(prompt),
                 "prompt_sha256":hashlib.sha256(raw).hexdigest(),
                 "timeout_seconds":10,"grace_seconds":2,"max_turns":1,"model":None}
            data=json.dumps(manifest,sort_keys=True,separators=(",",":")).encode()
            digest=hashlib.sha256(data).hexdigest()
            exclusive_file(directory/"manifest.json",data)
            load_attempt_spec(directory/"manifest.json",expected_sha256=digest,allowed_worktree_root=self.worktree_root)
            session.add(RunnerSession(id=request_id,attempt_id=outbox.attempt_id,status=RESERVED))
            self._event(session,task,outbox.attempt_id,"WRAPPER_RESERVED",
                        {"request_id":request_id,"manifest_hash":digest,"payload_hash":outbox.payload_hash})
            return {"request_id":request_id,"manifest_hash":digest,"status":RESERVED}

    def _spec(self,session,request_id):
        outbox=session.scalar(select(Outbox).where(Outbox.request_id==request_id))
        record=session.get(RunnerSession,request_id)
        require(outbox is not None and record is not None and record.attempt_id==outbox.attempt_id
                and record.status in (RESERVED,FINISHED),"WRAPPER_RESERVATION_REQUIRED")
        events=[e for e in session.scalars(select(Event).where(Event.attempt_id==outbox.attempt_id,
                Event.event_type=="WRAPPER_RESERVED")) if e.details.get("request_id")==request_id]
        require(len(events)==1 and events[0].details.get("payload_hash")==outbox.payload_hash==payload_hash(outbox.payload),
                "WRAPPER_MANIFEST_UNBOUND")
        directory=self.root/outbox.attempt_id
        require(not directory.is_symlink() and directory.is_dir(),"PRIVATE_ATTEMPT_DIRECTORY_REQUIRED")
        spec=load_attempt_spec(directory/"manifest.json",expected_sha256=events[0].details["manifest_hash"],
                allowed_worktree_root=self.worktree_root)
        require(spec.request_id==request_id and spec.attempt_id==outbox.attempt_id
                and spec.fencing_token==outbox.payload["fencing_token"]
                and spec.prompt_path==directory/"prompt.txt" and spec.prompt_sha256==outbox.payload["instructions_hash"],
                "WRAPPER_IDENTITY_MISMATCH")
        return outbox,record,spec

    def run_synthetic(self, request_id):
        # Serialize eligibility and the small synthetic subprocess with the
        # canonical writer. This deliberately is NOT a real long-running CLI
        # launch pattern: real Stop/process-group reconciliation needs a
        # separate host protocol. A crash leaves the prior durable reservation.
        with write_tx(self.engine) as session:
            self._active(session,request_id)
            _,record,spec=self._spec(session,request_id)
            require(record.status==RESERVED,"WRAPPER_ALREADY_FINISHED")
            # Never rerun even if an earlier invocation left no exit receipt.
            directory=self.root/spec.attempt_id
            exclusive_file(directory/"dispatch.intent",b"offline-only\n")
            event={"type":"turn.completed" if spec.provider=="codex" else "result"}
            argv=[sys.executable,"-I","-c","import json,sys;sys.stdin.read();print(json.dumps("+repr(event)+"))"]
            result=run_attempt(spec,attempts_root=self.root,env={"PATH":os.defpath},argv=argv)
            return {"status":"EXIT_RECEIPT" if result else "UNKNOWN"}

    def reconcile(self, request_id):
        # Commit receipt evidence first, then use the existing idempotent
        # runner_completed boundary. A second read can recover either window.
        with write_tx(self.engine) as session:
            outbox,record,spec=self._spec(session,request_id)
            observation=reconcile_attempt(spec,attempts_root=self.root)
            if observation["status"]!="FINISHED":
                return {"status":"UNKNOWN" if observation["status"]=="NOT_STARTED" else observation["status"]}
            result=observation["receipt"]
            if result["exit_code"]!=0 or result["terminal_event"]!=("turn.completed" if spec.provider=="codex" else "result"):
                return {"status":"FAILED_RECONCILIATION_REQUIRED"}
            require((self.root/spec.attempt_id/"dispatch.intent").is_file(),"WRAPPER_DISPATCH_INTENT_MISSING")
            digest=sha256_canonical(result)
            if record.status==RESERVED:
                _,task,receipt=self._active(session,request_id)
                require(outbox.status==receipt.status=="PENDING","WRAPPER_RECEIPT_RACE")
                record.status=FINISHED
                outbox.status=receipt.status="DELIVERED"
                self._event(session,task,spec.attempt_id,"WRAPPER_EXIT_RECORDED",
                     {"request_id":request_id,"artifact_hash":digest,"manifest_hash":spec.command_sha256})
            else:
                events=[e for e in session.scalars(select(Event).where(Event.attempt_id==spec.attempt_id,
                       Event.event_type=="WRAPPER_EXIT_RECORDED")) if e.details.get("request_id")==request_id]
                require(len(events)==1 and events[0].details.get("artifact_hash")==digest,"WRAPPER_EXIT_CONFLICT")
            task_id=outbox.task_id
        task=self.d.runner_completed(task_id=task_id,attempt_id=spec.attempt_id,
              fencing_token=spec.fencing_token,artifact_hash=digest)
        return {"status":"VERIFYING","task":task,"artifact_hash":digest}
