"""Opt-in owner-confirmed browser delivery over the canonical dispatcher DB.

No new task lifecycle, no GitHub credentials, no automatic sending or execution.
The reservation and ACK are transport receipts, not an executor result.
"""
from __future__ import annotations

import hashlib
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from autoloop.database import write_tx
from autoloop.chat_routes import active_route
from autoloop.dispatcher import DispatchRejected, payload_hash
from autoloop.models import Attempt, CommandReceipt, Lease, Outbox, RunnerSession, Task

WORKER = "browser-gateway"
RESERVED = "GATEWAY_RESERVED"
ACKED = "GATEWAY_ACKED"


def require(ok, message):
    if not ok:
        raise DispatchRejected(message)


class GatewayDelivery:
    def __init__(self, engine: Engine, *, route_pilot=False):
        self.engine = engine
        self.route_pilot = route_pilot

    def _active(self, session, outbox):
        require(outbox is not None and outbox.operation == "START", "UNKNOWN_GATEWAY_COMMAND")
        p = outbox.payload
        require(isinstance(p, dict) and p.get("worker_id") == WORKER, "NOT_GATEWAY_COMMAND")
        require(outbox.payload_hash == payload_hash(p) and isinstance(p.get("instructions"), str)
                and hashlib.sha256(p["instructions"].encode()).hexdigest() == p.get("instructions_hash"), "GATEWAY_HASH_MISMATCH")
        task = session.get(Task, outbox.task_id)
        attempt = session.get(Attempt, outbox.attempt_id)
        lease = session.get(Lease, outbox.task_id)
        receipt = session.get(CommandReceipt, outbox.request_id)
        fence = p.get("fencing_token")
        require(task is not None and attempt is not None and lease is not None and receipt is not None
                and task.state == "RUNNING" and task.current_attempt_id == outbox.attempt_id
                and p.get("project_id") == task.project_id and p.get("task_id") == task.id
                and p.get("attempt_id") == attempt.id and attempt.task_id == task.id
                and type(fence) is int and fence == lease.fencing_token == attempt.fencing_token
                and attempt.worker_id == lease.worker_id == WORKER
                and receipt.operation == "START" and receipt.task_id == task.id
                and receipt.payload_hash == outbox.payload_hash
                and receipt.result.get("attempt_id") == attempt.id
                and receipt.result.get("fencing_token") == fence
                and p.get("acceptance_spec_hash") == task.acceptance_spec_hash
                and p.get("instructions_hash") == task.instructions_hash, "STALE_GATEWAY_COMMAND")
        pending_stop = session.scalar(select(CommandReceipt).where(
            CommandReceipt.task_id == task.id, CommandReceipt.operation == "STOP",
            CommandReceipt.status == "STOP_PENDING"))
        require(pending_stop is None, "OWNER_STOP_PENDING")
        return task, receipt

    def _identity(self, session, request_id, project_id, attempt_id, fencing_token, payload_digest, generation=None):
        outbox = session.scalar(select(Outbox).where(Outbox.request_id == request_id))
        task, receipt = self._active(session, outbox)
        require(project_id == task.project_id and attempt_id == outbox.attempt_id
                and type(fencing_token) is int and fencing_token == outbox.payload["fencing_token"]
                and payload_digest == outbox.payload_hash, "GATEWAY_IDENTITY_MISMATCH")
        route = active_route(session, project_id)
        if self.route_pilot or route is not None:
            require(route is not None and type(generation) is int and generation == route.generation
                    and outbox.payload.get("generation") == generation, "STALE_OR_MISSING_CHAT_GENERATION")
            require(route.handoff_confirmed, "CHAT_HANDOFF_NOT_CONFIRMED")
        return outbox, receipt

    def _metadata(self, outbox, task, record):
        return {"request_id": outbox.request_id, "project_id": task.project_id,
                "task_id": task.id, "attempt_id": outbox.attempt_id,
                "fencing_token": outbox.payload["fencing_token"], "payload_digest": outbox.payload_hash,
                "task_state": task.state,
                "delivery_state": ("READY" if record is None and outbox.status == "PENDING"
                                   else "ACKED" if record is not None and record.status == ACKED and outbox.status == "DELIVERED"
                                   else "RECONCILE_REQUIRED")}

    def list_commands(self):
        # No instructions in list endpoint; no other worker's commands.
        with Session(self.engine) as session:
            result = []
            for outbox in session.scalars(select(Outbox).where(Outbox.operation == "START").order_by(Outbox.request_id)):
                if not isinstance(outbox.payload, dict) or outbox.payload.get("worker_id") != WORKER:
                    continue
                try:
                    task, _ = self._active(session, outbox)
                except DispatchRejected:
                    continue
                row = self._metadata(outbox, task, session.get(RunnerSession, outbox.request_id))
                route = active_route(session, task.project_id)
                if self.route_pilot and (route is None or not route.handoff_confirmed or outbox.payload.get("generation") != route.generation):
                    continue
                if route is not None:
                    row.update(generation=route.generation, chat_url=route.chat_url)
                result.append(row)
            return result

    def reserve(self, *, request_id, project_id, attempt_id, fencing_token, payload_digest, generation=None):
        # Exact identity + durable reservation before exposing instructions.
        with write_tx(self.engine) as session:
            outbox, receipt = self._identity(session, request_id, project_id, attempt_id, fencing_token, payload_digest, generation)
            require(outbox.status == "PENDING" and receipt.status == "PENDING"
                    and session.get(RunnerSession, request_id) is None, "GATEWAY_DELIVERY_RECONCILE_REQUIRED")
            session.add(RunnerSession(id=request_id, attempt_id=attempt_id, status=RESERVED))
            return {"request_id": request_id, "payload_digest": payload_digest, "payload": dict(outbox.payload),
                    "delivery_state": "RESERVED", "manual_send_required": True}

    def ack(self, *, request_id, project_id, attempt_id, fencing_token, payload_digest, generation=None):
        # Owner attests transport receipt only. Never transitions task/attempt/lease.
        with write_tx(self.engine) as session:
            outbox, receipt = self._identity(session, request_id, project_id, attempt_id, fencing_token, payload_digest, generation)
            record = session.get(RunnerSession, request_id)
            require(record is not None and record.attempt_id == attempt_id, "GATEWAY_RESERVATION_REQUIRED")
            if record.status == ACKED and outbox.status == receipt.status == "DELIVERED":
                return {"request_id": request_id, "delivery_state": "ACKED", "duplicate": True}
            require(record.status == RESERVED and outbox.status == receipt.status == "PENDING", "GATEWAY_DELIVERY_RECONCILE_REQUIRED")
            record.status = ACKED
            outbox.status = receipt.status = "DELIVERED"
            return {"request_id": request_id, "delivery_state": "ACKED", "duplicate": False}
