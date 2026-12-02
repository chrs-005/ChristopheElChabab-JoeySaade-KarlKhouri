import hmac
import os
import sqlite3
import threading
import uuid
from collections import OrderedDict
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Header, Response
from pydantic import BaseModel, ConfigDict, Field

from joey.common import api_error_handler, current_user, db, error, require_role, row_dict, token_secret

from .common import PREFIX, audit_secret, date_range, fetch_rows, init_db, json_response, parse_time, stored_time

LOG_SEVERITIES = ("Information", "Warning", "Error", "Critical")
# Full listing and other users' histories stay with administrators and auditors. The handout also lets analysts
# retrieve one entry and search; only administrators delete or add manual entries.
READERS = ("Security Administrator", "Security Auditor")
DETAIL_READERS = (*READERS, "Security Analyst")


@asynccontextmanager
async def lifespan(_: FastAPI):
    token_secret(); audit_secret(); cache_settings(); init_db()
    yield


app = FastAPI(title="Karl Khouri — Security Audit Logging", lifespan=lifespan)


def write_log(conn, action, actor_user_id=None, actor_label=None, related_service="audit", subject_id=None, severity="Information", description=None, event_id=None, occurred_at=None, source="audit"):
    """Insert one entry directly. Used for this service's own events, so nothing is sent back over HTTP."""
    known = actor_user_id is not None and conn.execute("SELECT username FROM users WHERE id=?", (actor_user_id,)).fetchone()
    if known and not actor_label:
        actor_label = known["username"]
    stamp = stored_time(datetime.now(timezone.utc))
    # A user deleted before a queued event arrives keeps the historical ID without breaking the FK.
    cur = conn.execute(
        "INSERT INTO audit_logs(event_id,actor_user_id,original_actor_user_id,actor_label,action,description,severity,related_service,subject_id,occurred_at,recorded_at,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (event_id or str(uuid.uuid4()), actor_user_id if known else None, actor_user_id, actor_label, action, description or action, severity, related_service, None if subject_id is None else str(subject_id), occurred_at or stamp, stamp, source),
    )
    return cur.lastrowid


api_error_handler(app, record_denial=write_log, validation_status=400, database_unavailable_status=503)


class LogCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    event_id: str | None = Field(default=None, min_length=1, max_length=200)
    actor_user_id: int | None = None
    actor_label: str | None = Field(default=None, max_length=200)
    action: str = Field(pattern=r"^[a-z][a-z0-9_.-]{1,99}$")
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    occurred_at: str | None = None
    severity: str = "Information"
    related_service: str | None = Field(default=None, min_length=1, max_length=100)
    subject_id: str | None = Field(default=None, max_length=200)


def cache_settings():
    """Read and check the cache limits, so a bad value stops the service at startup. 0 entries turns the cache off."""
    try:
        entries = int(os.getenv("AUDIT_CACHE_MAX_ENTRIES", "256"))
        megabytes = float(os.getenv("AUDIT_CACHE_MAX_MB", "64"))
    except ValueError:
        raise RuntimeError("AUDIT_CACHE_MAX_ENTRIES must be an integer and AUDIT_CACHE_MAX_MB a number") from None
    if entries < 0 or megabytes <= 0:
        raise RuntimeError("AUDIT_CACHE_MAX_ENTRIES must be 0 or more and AUDIT_CACHE_MAX_MB above 0")
    return entries, int(megabytes * 1024 * 1024)


class ReadCache:
    """Least-recently-used cache of encoded JSON responses for the log listing, search and user-history reads.

    Every entry belongs to one (generation, version) value of the database's audit_log_version row. A read that finds a different
    version clears the whole cache first, so an insert, deletion or FK update made by any process is never hidden.
    The role check runs before the cache is consulted, and the cached data is the same for every role allowed to
    read it, so the cache never widens access.
    """

    def __init__(self, max_entries, max_bytes):
        self.max_entries, self.max_bytes = max_entries, max_bytes
        self.entries, self.size, self.version = OrderedDict(), 0, None
        self.hits = self.misses = self.invalidations = self.evictions = 0
        self.lock = threading.Lock()

    def get(self, key, version):
        with self.lock:
            if version != self.version:
                if self.version is not None:
                    self.invalidations += 1
                self.entries.clear()
                self.size, self.version = 0, version
            body = self.entries.get(key)
            if body is None:
                self.misses += 1
                return None
            self.entries.move_to_end(key)
            self.hits += 1
            return body

    def put(self, key, version, body):
        with self.lock:
            if version != self.version or self.max_entries == 0 or len(body) > self.max_bytes:
                return  # the data changed while this response was built, the cache is off, or the body is too large
            self.entries[key] = body
            self.size += len(body)
            while len(self.entries) > self.max_entries or self.size > self.max_bytes:
                _, dropped = self.entries.popitem(last=False)
                self.size -= len(dropped)
                self.evictions += 1

    def stats(self):
        with self.lock:
            lookups = self.hits + self.misses
            return {"enabled": self.max_entries > 0, "entries": len(self.entries), "bytes": self.size,
                    "max_entries": self.max_entries, "max_bytes": self.max_bytes, "data_version": self.version and self.version[1],
                    "hits": self.hits, "misses": self.misses, "hit_ratio": round(self.hits / lookups, 3) if lookups else None,
                    "invalidations": self.invalidations, "evictions": self.evictions}


_cache = None
_cache_lock = threading.Lock()


def read_cache():
    global _cache
    with _cache_lock:
        if _cache is None:
            _cache = ReadCache(*cache_settings())
        return _cache


def reset_cache():
    """Drop the cache and its counters (used by tests and benchmarks)."""
    global _cache
    with _cache_lock:
        _cache = None


def cached_rows(key, sql, args=()):
    """Serve a read from the cache, or run it and cache the encoded result.

    The version check and the query share one read transaction, so the stored body always matches the version it
    is filed under. Returns the same bytes as json_response, with an X-Cache: HIT or MISS header.
    """
    cache = read_cache()
    with db() as conn:
        conn.execute("BEGIN")
        version = tuple(conn.execute("SELECT generation, version FROM audit_log_version WHERE id = 1").fetchone())
        body = cache.get(key, version)
        outcome = "HIT"
        if body is None:
            outcome = "MISS"
            body = json_response(fetch_rows(conn, sql, args)).body
            cache.put(key, version, body)
    return Response(body, media_type="application/json", headers={"X-Cache": outcome})


def principal(authorization: str | None = Header(default=None), x_service_key: str | None = Header(default=None)):
    if x_service_key:
        if not hmac.compare_digest(x_service_key, audit_secret()):
            error(401, "Invalid service credential")
        return {"service": True}
    return current_user(authorization)


def get_log(conn, id):
    item = conn.execute("SELECT * FROM audit_logs WHERE id=?", (id,)).fetchone()
    if not item:
        error(404, "Log entry not found")
    return item


@app.post(f"{PREFIX}/logs", status_code=201)
def create_log(data: LogCreate, response: Response, actor=Depends(principal)):
    if data.severity not in LOG_SEVERITIES:
        error(400, "Invalid severity")
    if actor.get("service"):
        if not data.event_id or not data.related_service:
            error(400, "Service events require event_id and related_service")
        occurred = parse_time(data.occurred_at, "occurred_at") if data.occurred_at else datetime.now(timezone.utc)
        if occurred > datetime.now(timezone.utc) + timedelta(minutes=5):
            error(400, "occurred_at cannot be in the future")
        actor_id, label, source = data.actor_user_id, data.actor_label, "service"
    else:
        require_role(actor, "Security Administrator")
        # People cannot attribute entries to someone else or backdate them; both come from the token and the clock.
        if data.actor_user_id is not None or data.actor_label is not None or data.occurred_at is not None:
            error(400, "Actor and time are derived from the authenticated request")
        occurred = datetime.now(timezone.utc)
        actor_id, label, source = actor["id"], actor["username"], "user"
    try:
        with db() as conn:
            log_id = write_log(conn, data.action, actor_id, label, data.related_service or "manual", data.subject_id, data.severity, data.description, data.event_id, stored_time(occurred), source)
            return row_dict(get_log(conn, log_id))
    except sqlite3.IntegrityError:
        # Retried or concurrently delivered event: the first stored copy wins.
        with db() as conn:
            existing = conn.execute("SELECT * FROM audit_logs WHERE event_id=?", (data.event_id,)).fetchone()
        if not existing:
            raise
        response.status_code = 200
        return row_dict(existing)


@app.get(f"{PREFIX}/logs")
def list_logs(actor=Depends(current_user)):
    require_role(actor, *READERS)
    return cached_rows(("list",), "SELECT * FROM audit_logs ORDER BY occurred_at DESC, id DESC")


@app.get(f"{PREFIX}/logs/search")
def search_logs(actor_user_id: int | None = None, action: str | None = None, severity: str | None = None, related_service: str | None = None, subject_id: str | None = None, start_date: str | None = None, end_date: str | None = None, actor=Depends(current_user)):
    require_role(actor, *DETAIL_READERS)
    if severity is not None and severity not in LOG_SEVERITIES:
        error(400, "Invalid severity")
    start, end = date_range(start_date, end_date)
    clauses, args = [], []
    for column, value in (("original_actor_user_id", actor_user_id), ("action", action), ("severity", severity), ("related_service", related_service), ("subject_id", subject_id)):
        if value is not None:
            clauses.append(f"{column}=?")
            args.append(value)
    if start:
        clauses.append("occurred_at>=?"); args.append(stored_time(start))
    if end:
        clauses.append("occurred_at<=?"); args.append(stored_time(end))
    query = "SELECT * FROM audit_logs" + (" WHERE " + " AND ".join(clauses) if clauses else "")
    # Keyed on the normalised SQL and values, so "2026-10-01" and "2026-10-01T00:00:00Z" share one entry.
    return cached_rows(("search", query, tuple(args)), query + " ORDER BY occurred_at DESC, id DESC", args)


@app.get(f"{PREFIX}/logs/user/{{user_id}}")
def logs_for_user(user_id: int, actor=Depends(current_user)):
    require_role(actor, *READERS)  # no self-access exception: a user's history is Administrator/Auditor-only
    # An empty list when the user has no available logs.
    return cached_rows(("user", user_id), "SELECT * FROM audit_logs WHERE original_actor_user_id=? ORDER BY occurred_at DESC, id DESC", (user_id,))


@app.get(f"{PREFIX}/logs/cache")
def cache_stats(actor=Depends(current_user)):
    """Read-only cache counters for administrators and auditors. Declared before /logs/{id} so the path matches."""
    require_role(actor, *READERS)
    return read_cache().stats()


@app.get(f"{PREFIX}/logs/{{id}}")
def read_log(id: int, actor=Depends(current_user)):
    require_role(actor, *DETAIL_READERS)
    with db() as conn:
        return row_dict(get_log(conn, id))


@app.delete(f"{PREFIX}/logs/{{id}}")
def delete_log(id: int, actor=Depends(current_user)):
    require_role(actor, "Security Administrator")
    with db() as conn:
        item = get_log(conn, id)
        if item["action"] == "audit_log_deleted":
            error(409, "Deletion records are permanent")
        conn.execute("DELETE FROM audit_logs WHERE id=?", (id,))
        write_log(conn, "audit_log_deleted", actor["id"], actor["username"], subject_id=id, severity="Warning", description=f"Deleted log {id} ({item['action']} from {item['related_service']})")
    return {"message": "Log entry deleted"}
