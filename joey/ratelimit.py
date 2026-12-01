"""Rate limiting and throttling for the Users and Identity service (Joey Saade, Sprint II enhancement).

Three fixed-window limits, each configurable as "<requests>/<seconds>" through the environment:

    RATE_LIMIT_LOGIN     default 5/300   login attempts per client IP and username (password guessing)
    RATE_LIMIT_REGISTER  default 3/60    registrations per client IP (account flooding)
    RATE_LIMIT_API       default 120/60  all other API requests per client IP (general throttling)

Counters live in the shared SQLite database (table rate_limits), so they survive a restart and are shared by every
worker process. One UPSERT both counts the request and starts a new window when the old one has expired, so two
concurrent requests can never both see a stale count. A request over the limit gets 429 with Retry-After; every
counted response carries X-RateLimit-Limit, X-RateLimit-Remaining and X-RateLimit-Reset. The first rejection in a
window is written to the audit outbox as a Warning, so a flood produces one audit event, not thousands.

Requests carrying the shared service key (X-Service-Key = SERVICE_AUTH_SECRET) are peer services, such as Karl
Khouri's Reports, whose calls all come from one container; they skip the general API throttle only.

The client address is the TCP peer (request.client.host). X-Forwarded-For is ignored on purpose: a client could set
it to any value and escape its own limit.
"""
import hmac
import math
import os
import time

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from functools import partial

from .common import db as _shared_db, queue_audit, service_secret

db = partial(_shared_db, reuse=True)

DEFAULTS = {"login": "5/300", "register": "3/60", "api": "120/60"}


def policy(name):
    """Return (requests, seconds) for a limit; a malformed setting is a startup error, never a silent default."""
    raw = os.getenv(f"RATE_LIMIT_{name.upper()}", DEFAULTS[name])
    try:
        requests, seconds = (int(part) for part in raw.split("/"))
    except ValueError:
        raise RuntimeError(f"RATE_LIMIT_{name.upper()} must look like 5/60 (requests/seconds)") from None
    if requests < 1 or seconds < 1:
        raise RuntimeError(f"RATE_LIMIT_{name.upper()} needs at least 1 request and 1 second")
    return requests, seconds


def check_settings():
    for name in DEFAULTS:
        policy(name)


def client_ip(request):
    return request.client.host if request.client else "unknown"


def hit(name, key):
    """Count one request for bucket name:key. Returns (allowed, limit, remaining, reset_seconds)."""
    limit, seconds = policy(name)
    current = time.time()
    expired_before = current - seconds
    with db() as conn:
        hits, window_start = conn.execute(
            """INSERT INTO rate_limits(bucket, window_start, hits) VALUES(?, ?, 1)
               ON CONFLICT(bucket) DO UPDATE SET
                 hits = CASE WHEN rate_limits.window_start <= ? THEN 1 ELSE rate_limits.hits + 1 END,
                 window_start = CASE WHEN rate_limits.window_start <= ? THEN excluded.window_start ELSE rate_limits.window_start END
               RETURNING hits, window_start""",
            (f"{name}:{key}", current, expired_before, expired_before)).fetchone()
        if hits == limit + 1:
            queue_audit(conn, "rate_limited", None, key[:200], severity="Warning",
                        description=f"{name} limit of {limit} requests per {seconds} s exceeded")
    reset = max(1, math.ceil(window_start + seconds - current))
    return hits <= limit, limit, max(0, limit - hits), reset


def clear(name, key):
    """Forget a bucket, e.g. the login counter after a successful sign-in."""
    with db() as conn:
        conn.execute("DELETE FROM rate_limits WHERE bucket=?", (f"{name}:{key}",))


def headers(limit, remaining, reset):
    return {"X-RateLimit-Limit": str(limit), "X-RateLimit-Remaining": str(remaining), "X-RateLimit-Reset": str(reset)}


def message(reset):
    return f"Too many requests, retry in {reset} seconds"


def enforce(name, key):
    """Count a request inside a route; raise 429 (through the shared error handler) when the bucket is full.

    Returns this limit's X-RateLimit headers so the route can put them on its own answer, success or error.
    """
    allowed, limit, remaining, reset = hit(name, key)
    if not allowed:
        raise HTTPException(status_code=429, detail=message(reset), headers={"Retry-After": str(reset), **headers(limit, remaining, reset)})
    return headers(limit, remaining, reset)


def rejected(limit, reset):
    """429 response for middleware, which runs outside the route exception handlers."""
    return JSONResponse(status_code=429, content={"status": "error", "message": message(reset)},
                        headers={"Retry-After": str(reset), **headers(limit, 0, reset)})


def is_peer_service(key):
    """True when the request carries the shared service key (SERVICE_AUTH_SECRET), compared in constant time."""
    return bool(key) and hmac.compare_digest(key, service_secret())
