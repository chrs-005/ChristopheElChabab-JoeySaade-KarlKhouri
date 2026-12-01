"""Health and readiness checks (Joey Saade, Sprint II enhancement for Asset Management).

Two unauthenticated endpoints, kept apart on purpose:

    GET /health   liveness: the process is up and answering. It never touches the database, so a database outage
                  cannot make an orchestrator kill a process that would recover by itself.
    GET /ready    readiness: can this instance serve requests right now? Runs every check below and answers 200
                  when all pass, or 503 with Retry-After when any fails, so a load balancer stops routing to it.

Checks (each reports status ok / degraded / fail and a short reason; never a path, SQL or exception text):

    configuration  AUTH_SECRET and SERVICE_AUTH_SECRET are set and at least 32 characters
    database       a connection opens and answers SELECT 1; reports the latency in milliseconds
    schema         the tables this service needs exist
    disk           free space where the database lives is above READY_MIN_FREE_MB (default 50)
    outbox         audit events waiting for delivery; above READY_MAX_OUTBOX (default 1000) the instance is
                   "degraded": still ready, because requests are served and events are only delayed
"""
import os
import shutil
import sqlite3
import time
from pathlib import Path

from fastapi.responses import JSONResponse

STARTED = time.monotonic()
RETRY_AFTER_SECONDS = "5"


def _setting(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return int(default)


def _connect(path):
    """Open the existing database without ever creating it: a probe must not leave an empty file behind."""
    return sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=rw", uri=True, timeout=2)


def check_configuration():
    weak = [name for name in ("AUTH_SECRET", "SERVICE_AUTH_SECRET") if len(os.getenv(name, "")) < 32]
    return ("fail", f"{', '.join(weak)} missing or shorter than 32 characters") if weak else ("ok", "secrets configured")


def check_database(path):
    started = time.perf_counter()
    try:
        conn = _connect(path)
        try:
            conn.execute("SELECT 1").fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return "fail", "database unreachable", None
    return "ok", "database answered", round((time.perf_counter() - started) * 1000, 2)


def check_schema(path, tables):
    try:
        conn = _connect(path)
        try:
            found = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        finally:
            conn.close()
    except sqlite3.Error:
        return "fail", "schema could not be read"
    missing = [table for table in tables if table not in found]
    return ("fail", f"missing table(s): {', '.join(missing)}") if missing else ("ok", f"{len(tables)} required tables present")


def check_disk(path):
    minimum = _setting("READY_MIN_FREE_MB", "50")
    try:
        free_mb = shutil.disk_usage(Path(path).resolve().parent).free // (1024 * 1024)
    except OSError:
        return "fail", "disk space unknown", None
    return ("ok" if free_mb >= minimum else "fail"), f"{free_mb} MB free (minimum {minimum} MB)", free_mb


def check_outbox(path):
    limit = _setting("READY_MAX_OUTBOX", "1000")
    try:
        conn = _connect(path)
        try:
            pending = conn.execute("SELECT COUNT(*) FROM outbox WHERE delivered_at IS NULL").fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return "fail", "outbox could not be read", None
    return ("ok" if pending <= limit else "degraded"), f"{pending} event(s) waiting (limit {limit})", pending


def readiness(service, tables):
    """Run every check and build the /ready answer: 200 when nothing failed, otherwise 503 with Retry-After."""
    path = os.getenv("DATABASE_PATH", "joey.db")
    checks = {}
    status, reason = check_configuration()
    checks["configuration"] = {"status": status, "detail": reason}
    status, reason, latency = check_database(path)
    checks["database"] = {"status": status, "detail": reason, "latency_ms": latency}
    if status == "ok":  # schema and outbox need the database; a second failure would only repeat the first
        status, reason = check_schema(path, tables)
        checks["schema"] = {"status": status, "detail": reason}
        status, reason, pending = check_outbox(path)
        checks["outbox"] = {"status": status, "detail": reason, "pending": pending}
    status, reason, free_mb = check_disk(path)
    checks["disk"] = {"status": status, "detail": reason, "free_mb": free_mb}

    failed = [name for name, check in checks.items() if check["status"] == "fail"]
    degraded = [name for name, check in checks.items() if check["status"] == "degraded"]
    body = {"service": service, "ready": not failed, "uptime_seconds": round(time.monotonic() - STARTED, 1), "checks": checks}
    if failed:
        body = {"status": "error", "message": f"Service not ready: {', '.join(failed)} check failed", **body}
        return JSONResponse(status_code=503, content=body, headers={"Retry-After": RETRY_AFTER_SECONDS, "Cache-Control": "no-store"})
    body = {"status": "degraded" if degraded else "ok", **body}
    return JSONResponse(status_code=200, content=body, headers={"Cache-Control": "no-store"})


def liveness(service):
    return JSONResponse(status_code=200, content={"status": "ok", "service": service, "uptime_seconds": round(time.monotonic() - STARTED, 1)},
                        headers={"Cache-Control": "no-store"})
