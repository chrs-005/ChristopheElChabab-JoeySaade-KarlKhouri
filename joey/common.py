import base64
import binascii
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, Header, HTTPException

def load_local_env():
    file = Path(".env")
    if not file.exists():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        if not line or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_local_env()
PREFIX = "/api/Joey-Saade"
ROLES = ("Security Administrator", "Security Analyst", "Security Auditor", "Regular Employee")
DB_PATH = Path(os.getenv("DATABASE_PATH", "joey.db"))


def now():
    return datetime.now(timezone.utc).isoformat()


def error(status, message):
    raise HTTPException(status_code=status, detail=message)


_local = threading.local()


def _open(path):
    conn = sqlite3.connect(path, timeout=10, check_same_thread=True)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _reused(path):
    """This thread's open connection to path, opened on first use and replaced when DATABASE_PATH changes."""
    cached = getattr(_local, "conn", None)
    if cached is not None and _local.path == path:
        return cached
    if cached is not None:
        cached.close()
        _local.conn = None  # if the new open fails, nothing closed is left behind for the next request
    _local.conn, _local.path = _open(path), path
    return _local.conn


@contextmanager
def db(reuse=False):
    """One transaction: commit on success, roll back on error.

    reuse=False (default, the shared contract) opens and closes a connection each time. reuse=True (Joey Saade's
    services, Sprint II requirement 4) keeps one open connection per worker thread, which saves the open, the PRAGMA
    and the close on every request; the transaction boundaries are unchanged. A connection whose use failed is
    closed and dropped, so the next request reconnects (for example after the database file was replaced).
    """
    path = os.getenv("DATABASE_PATH", str(DB_PATH))
    conn = _reused(path) if reuse else _open(path)
    try:
        yield conn
        conn.commit()
    except Exception as exc:
        try:
            conn.rollback()
        except sqlite3.Error:
            pass
        if reuse and isinstance(exc, sqlite3.Error):
            conn.close()
            _local.conn = None
        raise
    finally:
        if not reuse:
            conn.close()


def init_db():
    with db() as conn:
        needs_user_id_seed = not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='user_id_allocations'").fetchone()
        conn.executescript((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
        if needs_user_id_seed:
            # Upgrade once. Deleted registrations still have welcome events;
            # deleted bootstrap administrators are represented in audit events.
            conn.execute("INSERT OR IGNORE INTO user_id_allocations(id) SELECT id FROM users")
            for (event_id,) in conn.execute("SELECT event_id FROM outbox WHERE event_id LIKE 'welcome-user-%'"):
                suffix = event_id.removeprefix("welcome-user-")
                if suffix.isdecimal():
                    conn.execute("INSERT OR IGNORE INTO user_id_allocations(id) VALUES(?)", (int(suffix),))
            for (payload_json,) in conn.execute("SELECT payload_json FROM outbox WHERE destination='audit'"):
                payload = json.loads(payload_json)
                ids = [payload.get("actor_user_id")]
                if payload.get("related_service") == "users":
                    ids.append(payload.get("subject_id"))
                for value in ids:
                    if str(value).isdecimal():
                        conn.execute("INSERT OR IGNORE INTO user_id_allocations(id) VALUES(?)", (int(value),))


def row_dict(row, *excluded):
    return {key: row[key] for key in row.keys() if key not in excluded}


def queue_audit(conn, action, actor_user_id=None, actor_label=None, related_service="users", subject_id=None, severity="Information", description=None):
    event_id = str(uuid.uuid4())
    payload = {"event_id": event_id, "actor_user_id": actor_user_id, "actor_label": actor_label, "action": action, "description": description or action, "occurred_at": now(), "severity": severity, "related_service": related_service, "subject_id": str(subject_id) if subject_id is not None else None}
    conn.execute("INSERT INTO outbox(event_id,destination,payload_json,created_at) VALUES(?,?,?,?)", (event_id, "audit", json.dumps(payload), now()))


def hash_password(password):
    salt = secrets.token_bytes(16)
    rounds = 260_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, rounds)
    return f"pbkdf2_sha256${rounds}${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        algorithm, rounds, salt, expected = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds))
        return hmac.compare_digest(actual, bytes.fromhex(expected))
    except (ValueError, TypeError):
        return False


def token_secret():
    value = os.getenv("AUTH_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("AUTH_SECRET must contain at least 32 characters")
    return value.encode()


def service_secret():
    value = os.getenv("SERVICE_AUTH_SECRET", "")
    if len(value) < 32:
        raise RuntimeError("SERVICE_AUTH_SECRET must contain at least 32 characters")
    return value


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def create_token(user_id, ttl=3600):
    payload = {"sub": user_id, "exp": int(time.time()) + ttl, "nonce": secrets.token_hex(8)}
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    signature = _b64(hmac.new(token_secret(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


def decode_token(token):
    try:
        body, signature = token.split(".")
        expected = _b64(hmac.new(token_secret(), body.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            error(401, "Invalid token")
        payload = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
        if not isinstance(payload.get("sub"), int) or payload.get("exp", 0) <= time.time():
            error(401, "Expired or invalid token")
        return payload
    except (ValueError, KeyError, json.JSONDecodeError, binascii.Error, UnicodeDecodeError):
        error(401, "Invalid token")


def _resolve_user(authorization, reuse):
    if not authorization or not authorization.startswith("Bearer "):
        error(401, "Missing bearer token")
    payload = decode_token(authorization[7:])
    with db(reuse=reuse) as conn:
        user = conn.execute("SELECT * FROM users WHERE id=?", (payload["sub"],)).fetchone()
    if not user or user["status"] != "Active":
        error(401, "Account unavailable")
    return row_dict(user, "password_hash")


def current_user(authorization: str | None = Header(default=None)):
    return _resolve_user(authorization, reuse=False)


def current_user_reused(authorization: str | None = Header(default=None)):
    """current_user on this thread's reused connection (opt-in, Joey Saade's services)."""
    return _resolve_user(authorization, reuse=True)


def require_role(user, *roles):
    if user["role"] not in roles:
        error(403, "User does not have permission to perform this operation")


def require_service(x_service_key: str | None = Header(default=None)):
    if not x_service_key or not hmac.compare_digest(x_service_key, service_secret()):
        error(401, "Invalid service credential")
    return True


def valid_password(password):
    return len(password) >= 12 and len(password) <= 128 and bool(re.search(r"[A-Za-z]", password)) and bool(re.search(r"\d", password))


def valid_email(email):
    return bool(re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email))


# SQLite messages that mean the database is temporarily out of reach (file not openable, held by another writer,
# disk or permission trouble), as opposed to a programming or schema fault such as "no such table".
UNAVAILABLE_DATABASE_ERRORS = ("unable to open", "database is locked", "database is busy", "disk i/o error", "readonly database")
RETRY_AFTER_SECONDS = "5"


def database_unavailable(exc):
    return isinstance(exc, sqlite3.OperationalError) and any(text in str(exc).lower() for text in UNAVAILABLE_DATABASE_ERRORS)


def api_error_handler(app, record_denial=None, validation_status=422, database_unavailable_status=None):
    """Give every error the same JSON shape: {"status": "error", "message": ...}.

    validation_status is the code for request-body/parameter validation failures. It defaults to 422 (Sprint I
    behaviour) so services switch to 400 (Sprint II requirement 5) by passing validation_status=400 themselves.
    database_unavailable_status (opt-in, e.g. 503) is returned with a Retry-After header when the database is
    temporarily unreachable (see UNAVAILABLE_DATABASE_ERRORS); without it those errors stay a generic 500.
    Unhandled exceptions become a generic 500 without exception details; the traceback goes only to the server log.
    """
    # The audit service passes a direct writer so its own denials are not sent back to itself over HTTP.
    record_denial = record_denial or queue_audit
    import logging

    from fastapi import Request
    from fastapi.exceptions import RequestValidationError
    from fastapi.responses import JSONResponse
    from starlette.exceptions import HTTPException as StarletteHTTPException

    logger = logging.getLogger("joey.errors")

    # Registered for Starlette's base class so unknown routes (404) and wrong methods (405) use the same shape.
    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if exc.status_code == 403:
            try:
                header = request.headers.get("authorization", "")
                actor_id = decode_token(header[7:])["sub"] if header.startswith("Bearer ") else None
                with db() as conn:
                    record_denial(conn, "unauthorized_access", actor_id, related_service=app.title, description=f"Forbidden {request.method} {request.url.path}", severity="Warning")
            except Exception:
                pass  # Denial must not become a server error when audit storage is unavailable.
        return JSONResponse(status_code=exc.status_code, content={"status": "error", "message": exc.detail}, headers=getattr(exc, "headers", None))

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        return JSONResponse(status_code=validation_status, content={"status": "error", "message": "Invalid request", "errors": [{"field": ".".join(map(str, x["loc"])), "message": x["msg"]} for x in exc.errors()]})

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        if database_unavailable_status and database_unavailable(exc):
            # Temporary: the same request can succeed once the database is reachable again, so tell the client when to retry.
            logger.warning("Database unavailable on %s %s: %s", request.method, request.url.path, exc)
            return JSONResponse(status_code=database_unavailable_status, content={"status": "error", "message": "Service temporarily unavailable, please retry later"}, headers={"Retry-After": RETRY_AFTER_SECONDS})
        # Only the exception type is logged here; uvicorn logs the traceback. The client never sees either.
        logger.error("Unhandled %s on %s %s", type(exc).__name__, request.method, request.url.path)
        return JSONResponse(status_code=500, content={"status": "error", "message": "Internal server error"})
