"""Owner-only mobile API. No shell endpoint and no bearer token in frontend storage."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import secrets
import time

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StrictBool, StrictInt
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from autoloop.context import ContextTracker
from autoloop.dispatcher import DispatchRejected, Dispatcher
from autoloop.gateway_delivery import GatewayDelivery
from autoloop.chat_routes import ChatRoutes
from autoloop.device_pilot import install_device_pilot


ROOT = Path(__file__).resolve().parents[2]
COOKIE_NAME = "autoloop_owner_session"
SESSION_SECONDS = 3600


class LoginBody(BaseModel):
    password: str


class CommandBody(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=200)


class GatewayBody(BaseModel):
    project_id: str = Field(min_length=1, max_length=120)
    attempt_id: str = Field(min_length=1, max_length=120)
    fencing_token: StrictInt = Field(gt=0)
    payload_digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool
    generation: StrictInt | None = Field(default=None, gt=0)


class GatewayClaimBody(CommandBody):
    generation: StrictInt = Field(gt=0)
    confirmed: StrictBool


class HandoffBody(BaseModel):
    generation: StrictInt = Field(gt=0)
    checkpoint_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool


class CheckpointBody(BaseModel):
    attempt_id: str = Field(min_length=1,max_length=120)
    checkpoint_id: str = Field(min_length=1,max_length=120)
    head_sha: str = Field(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")
    base_sha: str = Field(pattern=r"^(?:[a-f0-9]{40}|[a-f0-9]{64})$")
    summary: str = Field(min_length=1,max_length=16000)
    next_safe_action: str = Field(min_length=1,max_length=4000)
    open_questions: list[str] = Field(default_factory=list,max_length=50)
    confirmed: StrictBool


class ChatBindBody(BaseModel):
    expected_generation: StrictInt = Field(ge=0)
    chat_url: str = Field(max_length=512)
    reason: str
    checkpoint_hash: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")
    confirmed: StrictBool


def create_app(engine: Engine, *, owner_password: str, secure_cookie: bool = True, gateway_pilot: bool = False, route_pilot: bool = False, device_extension_id: str | None = None) -> FastAPI:
    if not owner_password or len(owner_password) < 12:
        raise ValueError("AUTOLOOP_UI_PASSWORD_REQUIRED_MIN_12")
    if not secure_cookie and not str(engine.url).startswith("sqlite:///"):
        raise ValueError("INSECURE_SESSION_ONLY_ALLOWED_FOR_LOCAL_TEST")
    dispatcher = Dispatcher(engine)
    context_tracker = ContextTracker(engine)
    app = FastAPI(title="autoLoop owner API", version="0.3.0-dev", docs_url=None, redoc_url=None, openapi_url=None)
    sessions: dict[str, tuple[float, str]] = {}
    login_failures: dict[str, list[float]] = defaultdict(list)
    revoke_device_tickets = lambda _session: None

    @app.exception_handler(DispatchRejected)
    def rejected(_request: Request, exc: DispatchRejected) -> JSONResponse:
        return JSONResponse(status_code=409, content={"error": str(exc)})

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; frame-ancestors 'none'"
        return response

    def require_owner(request: Request) -> str:
        session = request.cookies.get(COOKIE_NAME, "")
        record = sessions.get(session)
        if not record or record[0] <= time.monotonic():
            raise HTTPException(status_code=401, detail="OWNER_LOGIN_REQUIRED")
        return session

    def require_write(request: Request, session: str = Depends(require_owner)) -> str:
        supplied = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(supplied, sessions[session][1]):
            raise HTTPException(status_code=403, detail="CSRF_REQUIRED")
        origin = request.headers.get("Origin")
        expected = str(request.base_url).rstrip("/")
        if origin and origin.rstrip("/") != expected:
            raise HTTPException(status_code=403, detail="ORIGIN_MISMATCH")
        return session

    @app.get("/health")
    def health() -> dict:
        with Session(engine) as session:
            session.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.post("/api/login")
    def login(body: LoginBody, request: Request, response: Response) -> dict:
        ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        failures = [stamp for stamp in login_failures[ip] if now - stamp < 60]
        login_failures[ip] = failures
        if len(failures) >= 5:
            raise HTTPException(status_code=429, detail="TRY_LATER")
        if not secrets.compare_digest(body.password, owner_password):
            login_failures[ip].append(now)
            raise HTTPException(status_code=401, detail="INVALID_CREDENTIALS")
        login_failures.pop(ip, None)
        session_id = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        sessions[session_id] = (now + SESSION_SECONDS, csrf_token)
        response.set_cookie(COOKIE_NAME, session_id, max_age=SESSION_SECONDS, httponly=True, secure=secure_cookie, samesite="strict", path="/")
        return {"status": "AUTHENTICATED", "expires_in_seconds": SESSION_SECONDS}

    @app.get("/api/session")
    def session_info(session: str = Depends(require_owner)) -> dict:
        # CSRF is ephemeral and held in JS memory only, never localStorage.
        return {"authenticated": True, "csrf_token": sessions[session][1], "device_pilot": device_extension_id is not None}

    @app.post("/api/logout")
    def logout(response: Response, session: str = Depends(require_write)) -> dict:
        sessions.pop(session, None)
        revoke_device_tickets(session)
        response.delete_cookie(COOKIE_NAME, path="/")
        return {"status": "LOGGED_OUT"}

    @app.get("/api/tasks")
    def tasks(_session: str = Depends(require_owner)) -> list[dict]:
        return dispatcher.list_tasks()

    @app.get("/api/tasks/{task_id}/events")
    def task_events(task_id: str, _session: str = Depends(require_owner)) -> list[dict]:
        return dispatcher.events_for(task_id)

    @app.get("/api/attempts/{attempt_id}/usage")
    def attempt_usage(attempt_id: str, _session: str = Depends(require_owner)) -> dict:
        return context_tracker.observed_usage(attempt_id)

    @app.post("/api/tasks/{task_id}/stop")
    def stop_task(task_id: str, body: CommandBody, _session: str = Depends(require_write)) -> dict:
        return dispatcher.request_stop(task_id=task_id, idempotency_key=body.idempotency_key)

    @app.post("/api/tasks/{task_id}/resume")
    def resume_task(task_id: str, body: CommandBody, _session: str = Depends(require_write)) -> dict:
        return dispatcher.resume_owner_stop(task_id=task_id, idempotency_key=body.idempotency_key)

    if route_pilot and not gateway_pilot:
        raise ValueError("ROUTE_PILOT_REQUIRES_GATEWAY")
    if gateway_pilot:
        gateway = GatewayDelivery(engine, route_pilot=route_pilot)

        def gateway_write(request: Request, session: str = Depends(require_write)) -> str:
            if request.headers.get("Origin") != str(request.base_url).rstrip("/"):
                raise HTTPException(status_code=403, detail="GATEWAY_ORIGIN_REQUIRED")
            return session

        if route_pilot:
            routes = ChatRoutes(engine)

            @app.post("/api/gateway/projects/{project_id}/claim")
            def claim_gateway(project_id: str, body: GatewayClaimBody, _session: str = Depends(gateway_write)):
                if not body.confirmed:
                    raise HTTPException(status_code=403, detail="OWNER_CONFIRMATION_REQUIRED")
                return dispatcher.claim_next(worker_id="browser-gateway", project_id=project_id,
                    generation=body.generation, idempotency_key=body.idempotency_key)

            @app.post("/api/gateway/tasks/{task_id}/checkpoint")
            def save_checkpoint(task_id: str, body: CheckpointBody, _session: str = Depends(gateway_write)):
                if not body.confirmed:
                    raise HTTPException(status_code=403, detail="OWNER_CONFIRMATION_REQUIRED")
                return context_tracker.checkpoint(task_id=task_id, **body.model_dump(exclude={"confirmed"}))

            @app.get("/api/gateway/routes/{project_id}/checkpoint")
            def handoff_checkpoint(project_id: str, generation: int, _session: str = Depends(require_owner)):
                return routes.checkpoint_for_handoff(project_id, generation)

            @app.post("/api/gateway/routes/{project_id}/handoff")
            def confirm_handoff(project_id: str, body: HandoffBody, _session: str = Depends(gateway_write)):
                if not body.confirmed:
                    raise HTTPException(status_code=403, detail="OWNER_CONFIRMATION_REQUIRED")
                return routes.confirm_handoff(project_id, body.generation, body.checkpoint_hash)

            @app.get("/api/gateway/routes")
            def chat_routes(_session: str = Depends(require_owner)) -> list[dict]:
                return routes.list()

            @app.post("/api/gateway/routes/{project_id}")
            def chat_bind(project_id: str, body: ChatBindBody, _session: str = Depends(gateway_write)) -> dict:
                if not body.confirmed:
                    raise HTTPException(status_code=403, detail="OWNER_CONFIRMATION_REQUIRED")
                return routes.bind(project_id=project_id, **body.model_dump(exclude={"confirmed"}))

        @app.get("/api/gateway/commands")
        def gateway_commands(_session: str = Depends(require_owner)) -> list[dict]:
            return gateway.list_commands()

        @app.post("/api/gateway/commands/{request_id}/reserve")
        def gateway_reserve(request_id: str, body: GatewayBody, _session: str = Depends(gateway_write)) -> dict:
            if not body.confirmed:
                raise HTTPException(status_code=403, detail="OWNER_CONFIRMATION_REQUIRED")
            return gateway.reserve(request_id=request_id, **body.model_dump(exclude={"confirmed"}))

        @app.post("/api/gateway/commands/{request_id}/ack")
        def gateway_ack(request_id: str, body: GatewayBody, _session: str = Depends(gateway_write)) -> dict:
            if not body.confirmed:
                raise HTTPException(status_code=403, detail="OWNER_CONFIRMATION_REQUIRED")
            return gateway.ack(request_id=request_id, **body.model_dump(exclude={"confirmed"}))

    if device_extension_id is not None:
        if not (gateway_pilot and route_pilot) or secure_cookie:
            raise ValueError("DEVICE_PILOT_REQUIRES_LOOPBACK_ROUTE_MODE")
        revoke_device_tickets = install_device_pilot(app, engine=engine,
            extension_id=device_extension_id, sessions=sessions, require_write=require_write)

    app.mount("/ui", StaticFiles(directory=ROOT / "web", html=True), name="ui")
    return app
