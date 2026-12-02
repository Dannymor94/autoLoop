"""Private, owner-attested chat routes. Never opens or submits to a chat."""
import re
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from autoloop.database import write_tx
from autoloop.dispatcher import DispatchRejected
from autoloop.evidence import sha256_canonical
from autoloop.models import ChatRoute, Project, Task, Lease, Event, RunnerSession, Attempt

ROUTE = re.compile(r"https://chatgpt\.com/(?:g/g-p-[a-zA-Z0-9-]+/)?c/([a-zA-Z0-9-]{8,128})")
SHA = re.compile(r"[0-9a-f]{64}")


def require(ok, reason):
    if not ok:
        raise DispatchRejected(reason)


def active_route(session, project_id):
    return session.scalar(select(ChatRoute).where(ChatRoute.project_id == project_id)
                          .order_by(ChatRoute.generation.desc()).limit(1))


def route_snapshot(row):
    return {"project_id": row.project_id, "generation": row.generation,
            "chat_url": row.chat_url, "reason": row.reason, "checkpoint_hash": row.checkpoint_hash}


class ChatRoutes:
    def __init__(self, engine: Engine):
        self.engine = engine

    def list(self):
        with Session(self.engine) as session:
            return [route_snapshot(row) for p in session.scalars(select(Project).order_by(Project.id))
                    if (row := active_route(session, p.id)) is not None]

    def bind(self, *, project_id, expected_generation, chat_url, reason, checkpoint_hash=None):
        require(type(expected_generation) is int and expected_generation >= 0, "BAD_GENERATION")
        require(isinstance(chat_url, str) and len(chat_url) <= 512 and ROUTE.fullmatch(chat_url), "INVALID_CHAT_URL")
        require(reason in ("INITIAL", "CONTEXT_LIMIT", "OWNER_CHANGE"), "UNSUPPORTED_ROTATION_REASON")
        with write_tx(self.engine) as session:
            require(session.get(Project, project_id) is not None, "UNKNOWN_PROJECT")
            current = active_route(session, project_id)
            require(expected_generation == (current.generation if current else 0), "STALE_GENERATION")
            # Refuse reuse across project histories and alternate paths to the same chat.
            cid = ROUTE.fullmatch(chat_url).group(1).lower()
            require(not any(ROUTE.fullmatch(r.chat_url).group(1).lower() == cid
                            for r in session.scalars(select(ChatRoute))), "CHAT_ALREADY_USED")
            tasks = list(session.scalars(select(Task).where(Task.project_id == project_id)))
            require(not any(t.state in ("RUNNING", "VERIFYING", "MERGING")
                            or ((lease := session.get(Lease, t.id)) is not None and lease.worker_id is not None)
                            for t in tasks), "PROJECT_NOT_QUIESCENT")
            for t in tasks:
                unresolved = session.scalar(select(RunnerSession).join(Attempt, RunnerSession.attempt_id == Attempt.id)
                    .where(Attempt.task_id == t.id, RunnerSession.status.in_(("GATEWAY_RESERVED", "STARTING"))).limit(1))
                require(unresolved is None, "DELIVERY_RECONCILIATION_REQUIRED")
            if current is None:
                require(reason == "INITIAL" and checkpoint_hash is None, "INITIAL_BIND_REQUIRED")
            else:
                require(reason != "INITIAL" and isinstance(checkpoint_hash,str) and SHA.fullmatch(checkpoint_hash)
                        and checkpoint_hash != current.checkpoint_hash, "CHECKPOINT_REQUIRED")
                events = list(session.scalars(select(Event).join(Task, Event.task_id == Task.id)
                    .where(Task.project_id == project_id, Event.event_type == "CHECKPOINT_SAVED")
                    .order_by(Event.seq.desc()).limit(1)))
                require(len(events) == 1, "CHECKPOINT_MISSING")
                event = events[0]
                data = dict(event.details)
                digest = data.pop("checkpoint_hash", None)
                data.pop("checkpoint_id", None)
                task = session.get(Task, event.task_id)
                require(digest == checkpoint_hash == sha256_canonical(data)
                        and data.get("task_id") == task.id
                        and data.get("attempt_id") == event.attempt_id
                        and data.get("acceptance_spec_hash") == task.acceptance_spec_hash
                        and event.occurred_at >= current.created_at, "CHECKPOINT_STALE")
            row = ChatRoute(project_id=project_id, generation=expected_generation+1,
                            chat_url=chat_url, reason=reason, checkpoint_hash=checkpoint_hash)
            session.add(row)
            session.flush()
            return route_snapshot(row)
