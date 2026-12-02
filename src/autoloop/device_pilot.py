"""Opt-in loopback pilot: per-command, short-lived owner capabilities.

Not remote device enrollment. A bearer capability is held only in the popup
memory and scoped to one request, generation and exact chat URL.
"""
import hashlib
import re
import secrets
import threading
import time

from fastapi import Depends, HTTPException, Request
from pydantic import BaseModel, Field, StrictBool

from autoloop.gateway_delivery import GatewayDelivery

LOOPBACK = "http://127.0.0.1:8765"
TTL = 300


class IssueBody(BaseModel):
    request_id: str = Field(min_length=1, max_length=120)
    confirmed: StrictBool


class DeviceBody(BaseModel):
    chat_url: str = Field(min_length=1, max_length=512)
    confirmed: StrictBool = False


def install_device_pilot(app, *, engine, extension_id, sessions, require_write):
    if not re.fullmatch(r"[a-p]{32}", extension_id):
        raise ValueError("INVALID_CHROME_EXTENSION_ID")
    origin = "chrome-extension://" + extension_id
    gateway = GatewayDelivery(engine, route_pilot=True)
    records = {}
    lock = threading.RLock()

    def loopback(request):
        if str(request.base_url).rstrip("/") != LOOPBACK or request.client is None or request.client.host != "127.0.0.1":
            raise HTTPException(403, "LOOPBACK_ONLY")

    def purge():
        now = time.monotonic()
        for key, record in list(records.items()):
            owner = sessions.get(record["owner"])
            if record["expires"] <= now or not owner or owner[0] <= now:
                records.pop(key, None)

    def revoke(owner):
        with lock:
            for key, record in list(records.items()):
                if record["owner"] == owner:
                    records.pop(key, None)

    def row_for(scope):
        row = next((r for r in gateway.list_commands() if r["request_id"] == scope["request_id"]), None)
        if row is None or any(row.get(k) != scope.get(k) for k in ("project_id","attempt_id","generation","fencing_token","payload_digest","chat_url")):
            raise HTTPException(409, "COMMAND_SCOPE_CHANGED")
        return row

    @app.post("/api/gateway/device-ticket")
    def issue(body: IssueBody, request: Request, owner: str = Depends(require_write)):
        loopback(request)
        if request.headers.get("Origin") != LOOPBACK or not body.confirmed:
            raise HTTPException(403, "OWNER_CONFIRMATION_REQUIRED")
        with lock:
            purge()
            if owner not in sessions or sessions[owner][0] <= time.monotonic():
                raise HTTPException(401, "OWNER_LOGIN_REQUIRED")
            row = next((r for r in gateway.list_commands() if r["request_id"] == body.request_id), None)
            if row is None or row["delivery_state"] not in ("READY","RECONCILE_REQUIRED"):
                raise HTTPException(409, "COMMAND_NOT_AVAILABLE")
            # At most one ticket per request; a fresh ticket revokes the old one.
            for key, record in list(records.items()):
                if record["scope"]["request_id"] == body.request_id:
                    records.pop(key, None)
            if len(records) >= 32:
                raise HTTPException(429, "TICKET_LIMIT")
            token = secrets.token_urlsafe(32)
            digest = hashlib.sha256(token.encode()).hexdigest()
            records[digest] = {"owner": owner, "expires": time.monotonic()+TTL, "scope": dict(row)}
            return {"ticket": token, "expires_in_seconds": TTL, "request_id": body.request_id}

    def use(operation, body, request):
        loopback(request)
        if request.headers.get("Origin") != origin:
            raise HTTPException(403, "EXTENSION_ORIGIN_REQUIRED")
        auth = request.headers.get("Authorization", "")
        if not re.fullmatch(r"Bearer [A-Za-z0-9_-]{43}", auth):
            raise HTTPException(401, "DEVICE_TICKET_REQUIRED")
        key = hashlib.sha256(auth[7:].encode()).hexdigest()
        with lock:
            purge()
            record = records.get(key)
            if not record:
                raise HTTPException(401, "DEVICE_TICKET_EXPIRED")
            scope = record["scope"]
            row = row_for(scope)
            if body.chat_url != scope["chat_url"]:
                raise HTTPException(409, "WRONG_CHAT")
            if operation == "status":
                return row
            if not body.confirmed:
                raise HTTPException(403, "OWNER_CONFIRMATION_REQUIRED")
            args = {k: row[k] for k in ("request_id","project_id","attempt_id","generation","fencing_token","payload_digest")}
            if operation == "reserve":
                return gateway.reserve(**args)
            if operation == "ack":
                result = gateway.ack(**args)
                records.pop(key, None)
                return result
            raise AssertionError("unreachable")

    @app.post("/api/device/status")
    def status(body: DeviceBody, request: Request):
        return use("status", body, request)

    @app.post("/api/device/reserve")
    def reserve(body: DeviceBody, request: Request):
        return use("reserve", body, request)

    @app.post("/api/device/ack")
    def ack(body: DeviceBody, request: Request):
        return use("ack", body, request)

    return revoke
