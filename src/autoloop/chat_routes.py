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


def verified_checkpoint(session, project_id, digest=None):
    query = select(Event).join(Task, Event.task_id == Task.id).where(Task.project_id == project_id, Event.event_type == "CHECKPOINT_SAVED").order_by(Event.seq.desc())
    event = next((e for e in session.scalars(query) if digest is None or e.details.get("checkpoint_hash") == digest), None)
    require(event is not None, "CHECKPOINT_MISSING")
    data = dict(event.details)
    recorded = data.pop("checkpoint_hash", None)
    data.pop("checkpoint_id", None)
    task = session.get(Task, event.task_id)
    require(recorded == sha256_canonical(data) and (digest is None or digest == recorded)
            and data.get("task_id") == task.id and data.get("attempt_id") == event.attempt_id
            and event.attempt_id == task.current_attempt_id
            and data.get("acceptance_spec_hash") == task.acceptance_spec_hash, "CHECKPOINT_STALE")
    return event, recorded, data


def route_snapshot(row):
    return {"project_id": row.project_id, "generation": row.generation,
            "chat_url": row.chat_url, "reason": row.reason, "checkpoint_hash": row.checkpoint_hash,
            "handoff_confirmed": row.handoff_confirmed}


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
            require(current is None or current.handoff_confirmed, "CHAT_HANDOFF_NOT_CONFIRMED")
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
                    .where(Attempt.task_id == t.id, RunnerSession.status.in_(("GATEWAY_RESERVED", "STARTING", "WRAPPER_RESERVED", "RUNNING"))).limit(1))
                require(unresolved is None, "DELIVERY_RECONCILIATION_REQUIRED")
            if current is None:
                require(reason == "INITIAL" and checkpoint_hash is None, "INITIAL_BIND_REQUIRED")
            else:
                require(reason != "INITIAL" and isinstance(checkpoint_hash,str) and SHA.fullmatch(checkpoint_hash)
                        and checkpoint_hash != current.checkpoint_hash, "CHECKPOINT_REQUIRED")
                event, recorded, _ = verified_checkpoint(session, project_id)
                require(recorded == checkpoint_hash and event.occurred_at >= current.created_at, "CHECKPOINT_STALE")
            row = ChatRoute(project_id=project_id, generation=expected_generation+1,
                            chat_url=chat_url, reason=reason, checkpoint_hash=checkpoint_hash,
                            handoff_confirmed=current is None)
            session.add(row)
            session.flush()
            return route_snapshot(row)

    def checkpoint_for_handoff(self, project_id, generation):
        with Session(self.engine) as session:
            route = active_route(session, project_id)
            require(route is not None and type(generation) is int and route.generation == generation, "STALE_GENERATION")
            require(route.checkpoint_hash is not None and not route.handoff_confirmed, "NO_PENDING_HANDOFF")
            _, digest, data = verified_checkpoint(session, project_id, route.checkpoint_hash)
            return {"project_id": project_id, "generation": generation, "checkpoint_hash": digest, "checkpoint": data}

    def confirm_handoff(self, project_id, generation, checkpoint_hash):
        with write_tx(self.engine) as session:
            route = active_route(session, project_id)
            require(route is not None and type(generation) is int and route.generation == generation, "STALE_GENERATION")
            require(route.checkpoint_hash is not None and checkpoint_hash == route.checkpoint_hash, "CHECKPOINT_MISMATCH")
            if not route.handoff_confirmed:
                verified_checkpoint(session, project_id, checkpoint_hash)
                route.handoff_confirmed = True
            return route_snapshot(route)
