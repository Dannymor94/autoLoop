"""Durable outbox handoff; fail closed across uncertain external starts."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from autoloop.database import write_tx
from autoloop.dispatcher import DispatchRejected, Dispatcher
from autoloop.models import CommandReceipt, Event, Outbox, RunnerSession
from autoloop.runner import CodexCliAdapter, MockAdapter, RunnerCommand


class RunnerWorker:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.dispatcher = Dispatcher(engine)

    def deliver_start(self, *, request_id: str, adapter: MockAdapter | CodexCliAdapter, worktree: Path, model: str | None = None) -> dict:
        """Never replay a START whose outcome is uncertain after a crash."""
        with write_tx(self.engine) as session:
            outbox = session.scalar(select(Outbox).where(Outbox.request_id == request_id))
            if outbox is None or outbox.operation != "START":
                raise DispatchRejected("UNKNOWN_START_COMMAND")
            if outbox.payload.get("worker_id") == "offline-wrapper":
                raise DispatchRejected("WRAPPER_COMMAND_REQUIRES_DURABLE_RUNNER")
            if outbox.payload.get("worker_id") == "browser-gateway":
                raise DispatchRejected("GATEWAY_COMMAND_REQUIRES_OWNER_HANDOFF")
            existing = session.get(RunnerSession, request_id)
            if existing is not None:
                if outbox.status == "DELIVERED" and existing.status in {"COMPLETED", "RUNNING"}:
                    return {"request_id": request_id, "status": existing.status, "duplicate_delivery": True}
                raise DispatchRejected("DELIVERY_OUTCOME_UNKNOWN")
            p = outbox.payload
            task, attempt, lease = self.dispatcher._validate_attempt(session, task_id=outbox.task_id,
                attempt_id=outbox.attempt_id, fencing_token=p.get("fencing_token"))
            receipt = session.get(CommandReceipt, request_id)
            if (task.state != "RUNNING" or outbox.status != "PENDING" or receipt is None
                    or receipt.status != "PENDING" or receipt.operation != "START"
                    or receipt.task_id != task.id or receipt.payload_hash != outbox.payload_hash
                    or p.get("task_id") != task.id or p.get("project_id") != task.project_id
                    or p.get("attempt_id") != attempt.id or p.get("worker_id") != lease.worker_id
                    or type(p.get("fencing_token")) is not int
                    or p.get("acceptance_spec_hash") != task.acceptance_spec_hash
                    or p.get("instructions_hash") != task.instructions_hash):
                raise DispatchRejected("STALE_OR_INVALID_START")
            pending_stop = session.scalar(select(CommandReceipt).where(
                CommandReceipt.task_id == task.id, CommandReceipt.operation == "STOP",
                CommandReceipt.status == "STOP_PENDING").limit(1))
            if pending_stop is not None:
                raise DispatchRejected("OWNER_STOP_PENDING")
            command = RunnerCommand(request_id=request_id, payload=outbox.payload, payload_hash=outbox.payload_hash, worktree=worktree, model=model)
            # Validate before reserving the runner slot; no external API is called.
            from autoloop.runner import validate_command
            validate_command(command, allowed_worktree_root=adapter.root)
            session.add(RunnerSession(id=request_id, attempt_id=outbox.attempt_id, status="STARTING"))

        # Intentionally do not retry on exception: a crash or timeout between
        # spawn and acknowledgement can have started an external process.
        if isinstance(adapter, MockAdapter):
            result = adapter.execute(command)
            status = "COMPLETED"
            runner_pid = None
        else:
            adapter.launch(command)
            status = "RUNNING"
            runner_pid = adapter.active[request_id].pid

        with write_tx(self.engine) as session:
            record = session.get(RunnerSession, request_id)
            outbox = session.scalar(select(Outbox).where(Outbox.request_id == request_id))
            if record is None or record.status != "STARTING" or outbox is None:
                raise DispatchRejected("RUNNER_SESSION_RACE")
            record.status = status
            record.pid = runner_pid
            outbox.status = "DELIVERED"
            receipt = session.get(CommandReceipt, request_id)
            if receipt is None or receipt.status != "PENDING":
                raise DispatchRejected("START_RECEIPT_RACE")
            receipt.status = "DELIVERED"
            if isinstance(adapter, MockAdapter):
                task = self.dispatcher._require_task(session, outbox.task_id)
                session.add(Event(task_id=task.id, event_type="MOCK_RESULT_RECORDED", from_state=task.state,
                    to_state=task.state, task_version=task.version, attempt_id=outbox.attempt_id,
                    details={"request_id": request_id, "payload_hash": outbox.payload_hash,
                             "fencing_token": command.payload["fencing_token"], "result_hash": result["result_hash"]}))
        return {"request_id": request_id, "status": status, "duplicate_delivery": False}

    def collect_mock_result(self, request_id: str) -> dict:
        """Only for synthetic tests. No LLM output can call this method remotely."""
        with Session(self.engine) as session:
            outbox = session.scalar(select(Outbox).where(Outbox.request_id == request_id))
            record = session.get(RunnerSession, request_id)
            if outbox is None or outbox.operation != "START" or outbox.status != "DELIVERED" or record is None or record.status != "COMPLETED" or record.attempt_id != outbox.attempt_id:
                raise DispatchRejected("MOCK_RESULT_NOT_PROVEN")
            events = [e for e in session.scalars(select(Event).where(
                Event.task_id == outbox.task_id, Event.attempt_id == outbox.attempt_id,
                Event.event_type == "MOCK_RESULT_RECORDED")) if e.details.get("request_id") == request_id]
            if len(events) != 1:
                raise DispatchRejected("MOCK_RESULT_NOT_PROVEN")
            evidence = events[0].details
            if evidence.get("payload_hash") != outbox.payload_hash or evidence.get("fencing_token") != outbox.payload.get("fencing_token"):
                raise DispatchRejected("MOCK_RESULT_MISMATCH")
            task_id, attempt_id = outbox.task_id, outbox.attempt_id
            fencing_token, artifact_hash = evidence["fencing_token"], evidence["result_hash"]
        return self.dispatcher.runner_completed(task_id=task_id, attempt_id=attempt_id,
            fencing_token=fencing_token, artifact_hash=artifact_hash)
