"""Mock third-party notification provider (Joey Saade, Sprint II enhancement for Notification and Alert Management).

A stand-in for an external e-mail/SMS API such as a transactional mail service. It runs as its own container
(mock-provider:8010) so the Notifications service talks to it over the network exactly as it would to a real
provider: HTTPS-style JSON API, an API key, idempotency keys, timeouts and outages.

    POST /v1/messages        send one message; X-Api-Key required; Idempotency-Key makes retries safe (same key ->
                             same message id, never a second message). 202 {"id": "msg_...", "status": "queued"}
    GET  /v1/messages        messages accepted so far (newest first), for demonstrations and tests
    POST /v1/simulate        demo control: {"mode": "ok" | "down" | "slow" | "reject"}
                               down   -> 503 for every send (a provider outage)
                               slow   -> waits MOCK_PROVIDER_SLOW_SECONDS before answering (default 5; a timeout)
                               reject -> 422 for every send (a permanent error such as an invalid address)
    GET  /health             liveness

Messages are kept in memory: the mock forgets everything on restart, like a sandbox account would.
"""
import hmac
import os
import threading
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

app = FastAPI(title="Mock notification provider")
_lock = threading.Lock()
_messages = []            # newest last
_by_key = {}              # idempotency key -> message
_state = {"mode": "ok"}
MODES = ("ok", "down", "slow", "reject")


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid")
    channel: str = Field(pattern="^(email|sms)$")
    to: str = Field(min_length=3, max_length=320)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=4000)
    reference: str | None = Field(default=None, max_length=200)


class Simulation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: str


def _authorise(key):
    expected = os.getenv("MOCK_PROVIDER_API_KEY", "")
    if len(expected) < 16 or not key or not hmac.compare_digest(key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.post("/v1/messages", status_code=202)
def send(message: Message, x_api_key: str | None = Header(default=None), idempotency_key: str | None = Header(default=None)):
    _authorise(x_api_key)
    mode = _state["mode"]
    if mode == "down":
        return JSONResponse(status_code=503, content={"error": "provider_unavailable", "message": "Provider temporarily unavailable"})
    if mode == "slow":
        time.sleep(float(os.getenv("MOCK_PROVIDER_SLOW_SECONDS", "5")))
    if mode == "reject":
        return JSONResponse(status_code=422, content={"error": "invalid_recipient", "message": "Recipient rejected by provider"})
    with _lock:
        if idempotency_key and idempotency_key in _by_key:
            existing = _by_key[idempotency_key]
            return {"id": existing["id"], "status": existing["status"], "duplicate": True}
        record = {"id": f"msg_{uuid.uuid4().hex[:12]}", "status": "queued", "received_at": datetime.now(timezone.utc).isoformat(),
                  "idempotency_key": idempotency_key, **message.model_dump()}
        _messages.append(record)
        if idempotency_key:
            _by_key[idempotency_key] = record
    return {"id": record["id"], "status": record["status"], "duplicate": False}


@app.get("/v1/messages")
def messages(x_api_key: str | None = Header(default=None)):
    _authorise(x_api_key)
    with _lock:
        return list(reversed(_messages))


@app.post("/v1/simulate")
def simulate(simulation: Simulation, x_api_key: str | None = Header(default=None)):
    _authorise(x_api_key)
    if simulation.mode not in MODES:
        raise HTTPException(status_code=400, detail=f"mode must be one of {', '.join(MODES)}")
    _state["mode"] = simulation.mode
    return {"mode": simulation.mode}


@app.get("/health")
def health():
    return {"status": "ok", "mode": _state["mode"], "messages": len(_messages)}
