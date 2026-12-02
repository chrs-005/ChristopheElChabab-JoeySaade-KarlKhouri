"""Security Reports: aggregates other services' APIs with the caller's token, never their tables."""
import heapq
import logging
import os
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, time as day_time, timezone

import httpx
from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException

from joey.common import api_error_handler, current_user, db, error, now, queue_audit, require_role, service_secret, token_secret

from .common import PREFIX, date_range, init_db

# Each source is the full list URL of an upstream API. Change the environment value when an owner changes ports or prefix.
SOURCES = {
    # The handout lists the Users and Identity service as a report data source ("Total number of users").
    "users": ("USER_REPORT_SOURCE", "http://127.0.0.1:8001/api/Joey-Saade/users", "created_at"),
    "assets": ("ASSET_REPORT_SOURCE", "http://127.0.0.1:8002/api/Joey-Saade/assets", "created_at"),
    "threats": ("THREAT_REPORT_SOURCE", "http://127.0.0.1:8004/api/Christophe-ElChabab/threats", "created_at"),
    "vulnerabilities": ("VULNERABILITY_REPORT_SOURCE", "http://127.0.0.1:8005/api/Christophe-ElChabab/vulnerabilities", "created_at"),
    "incidents": ("INCIDENT_REPORT_SOURCE", "http://127.0.0.1:8006/api/Christophe-ElChabab/incidents", "created_at"),
    "activity": ("AUDIT_REPORT_SOURCE", "http://127.0.0.1:8007/api/Karl-Khouri/logs", "occurred_at"),
}
# Joey Saade's services skip their general API throttle for callers that send the shared X-Service-Key; the
# user's bearer token is still sent and checked. The key goes only to these two sources.
PEER_KEY_SOURCES = ("users", "assets")
CLOSED_INCIDENT = ("Resolved", "Closed")
CLOSED_VULNERABILITY = ("Resolved", "Closed")


@asynccontextmanager
async def lifespan(_: FastAPI):
    token_secret(); service_secret(); breaker_settings(); init_db()
    yield


app = FastAPI(title="Karl Khouri — Security Reports", lifespan=lifespan)
api_error_handler(app, validation_status=400, database_unavailable_status=503)


_client = None
_client_lock = threading.Lock()


def http_get(url, headers):
    # One reused client: building a new one per call costs about a second on Windows and starved concurrent requests.
    # httpx.Client is thread-safe; the lock only stops the summary's parallel fetches from creating it twice.
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = httpx.Client(timeout=float(os.getenv("REPORT_UPSTREAM_TIMEOUT", "5")))
    return _client.get(url, headers=headers)


log = logging.getLogger("karl.reports.circuit")


def breaker_settings():
    """Read and check the breaker settings, so a bad value stops the service at startup instead of at the first report."""
    try:
        failures = int(os.getenv("REPORT_BREAKER_FAILURES", "3"))
        reset = float(os.getenv("REPORT_BREAKER_RESET_SECONDS", "30"))
    except ValueError:
        raise RuntimeError("REPORT_BREAKER_FAILURES must be an integer and REPORT_BREAKER_RESET_SECONDS a number") from None
    if failures < 1 or reset <= 0:
        raise RuntimeError("REPORT_BREAKER_FAILURES must be at least 1 and REPORT_BREAKER_RESET_SECONDS above 0")
    return failures, reset


class CircuitBreaker:
    """Circuit breaker for one upstream source.

    closed     Requests go through. Consecutive failures are counted; reaching the threshold opens the circuit.
    open       Requests fail at once with 503, without calling the upstream, until the reset time has passed.
    half_open  One trial request goes through; others still fail fast. Success closes the circuit, failure reopens it.

    A failure is a timeout, a connection error, a non-200 reply or an unreadable body. A 401/403 means the upstream
    is up and only refused this caller, so it counts as a success. State is kept per process.
    """

    def __init__(self, source, failure_threshold, reset_seconds, clock=time.monotonic):
        self.source, self.failure_threshold, self.reset_seconds, self.clock = source, failure_threshold, reset_seconds, clock
        self.state, self.failures, self.opened_at, self.trial_running, self.last_error = "closed", 0, None, False, None
        self.lock = threading.Lock()

    def refusal(self):
        """Return None if a request may go to the upstream now, otherwise why it may not."""
        with self.lock:
            if self.state == "open":
                waited = self.clock() - self.opened_at
                if waited < self.reset_seconds:
                    return f"circuit open, retry in {round(self.reset_seconds - waited, 1)} s"
                self.move("half_open", "reset time passed; next request is a trial")
            if self.state == "half_open":
                if self.trial_running:
                    return "circuit half-open, trial request in progress"
                self.trial_running = True
            return None

    def record_success(self):
        with self.lock:
            if self.state == "open":
                return  # a slow request that started before the circuit opened; only the trial may close it
            self.trial_running, self.failures, self.last_error = False, 0, None
            if self.state == "half_open":
                self.move("closed", "trial request succeeded")

    def record_failure(self, reason):
        with self.lock:
            self.trial_running, self.last_error = False, reason
            self.failures += 1
            if self.state == "half_open" or (self.state == "closed" and self.failures >= self.failure_threshold):
                self.opened_at = self.clock()
                self.move("open", f"{self.failures} consecutive failure(s), last: {reason}")

    def retry_in(self):
        with self.lock:
            if self.state != "open":
                return 0
            return max(0, round(self.reset_seconds - (self.clock() - self.opened_at), 1))

    def move(self, state, why):
        log.warning("circuit %s: %s -> %s (%s)", self.source, self.state, state, why)
        self.state = state

    def snapshot(self):
        retry = self.retry_in()
        with self.lock:
            return {"source": self.source, "state": self.state, "consecutive_failures": self.failures,
                    "failure_threshold": self.failure_threshold, "reset_seconds": self.reset_seconds,
                    "retry_in_seconds": retry, "last_error": self.last_error}


_breakers = {}
_breakers_lock = threading.Lock()


def circuit(source):
    with _breakers_lock:
        if source not in _breakers:
            _breakers[source] = CircuitBreaker(source, *breaker_settings())
        return _breakers[source]


def reset_circuits():
    """Forget every breaker's state (used by tests and by a restart)."""
    with _breakers_lock:
        _breakers.clear()


def fetch(source, authorization):
    """Return the upstream record list through the source's circuit breaker, or raise an error naming the failed
    source. No default or cached data is substituted: cached records were read with another caller's token."""
    variable, default, _ = SOURCES[source]
    url = os.getenv(variable, default)
    if not url:
        error(503, f"{source} source is not configured ({variable})")
    breaker = circuit(source)
    refused = breaker.refusal()
    if refused:
        error(503, f"{source} service is unavailable ({refused})")
    try:
        records = call_upstream(source, url, authorization)
    except HTTPException as exc:
        if exc.status_code in (401, 403):
            breaker.record_success()
        else:
            breaker.record_failure(exc.detail)
        raise
    except Exception as exc:
        breaker.record_failure(type(exc).__name__)
        raise
    breaker.record_success()
    return records


def call_upstream(source, url, authorization):
    try:
        headers = {"Authorization": authorization}
        if source in PEER_KEY_SOURCES:
            headers["X-Service-Key"] = service_secret()
        response = http_get(url, headers)
    except httpx.HTTPError as exc:
        error(503, f"{source} service is unavailable ({type(exc).__name__})")
    if response.status_code in (401, 403):
        error(response.status_code, f"{source} service denied access to this report")
    if response.status_code != 200:
        error(503, f"{source} service returned HTTP {response.status_code}")
    try:
        body = response.json()
    except ValueError:
        error(503, f"{source} service returned invalid JSON")
    records = body.get("items", body.get("data")) if isinstance(body, dict) else body
    if not isinstance(records, list) or not all(isinstance(x, dict) for x in records):
        error(503, f"{source} service returned an unexpected format")
    return records


def record_time(value):
    """A record's timestamp as an aware datetime, or None when it is unreadable. Same rules as common.parse_time.

    parse_time is written for request parameters: it raises HTTPException (400) on bad input and normalises to UTC.
    Called once per upstream record, that cost 71% of within(). Aware datetimes compare correctly in any offset, so
    no conversion is needed, and an unreadable value returns None without building an exception.
    """
    if not isinstance(value, str):
        value = str(value)
    try:
        parsed = datetime.fromisoformat(value)  # Python 3.11+ also accepts the trailing "Z" that parse_time replaces
    except ValueError:
        return None
    if len(value) == 10:
        parsed = datetime.combine(parsed.date(), day_time.min)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def within(records, field, start, end):
    if not start and not end:
        return records
    kept = []
    for record in records:
        stamp = record_time(record.get(field))
        if stamp is None:
            continue  # Records without a readable timestamp cannot be placed in a requested period.
        if (not start or stamp >= start) and (not end or stamp <= end):
            kept.append(record)
    return kept


def group(records, field):
    return dict(sorted(Counter(str(r.get(field) or "Unspecified") for r in records).items()))


def build(source, records):
    total = len(records)
    if source == "users":
        return {"total": total, "by_role": group(records, "role"), "by_status": group(records, "status"), "by_department": group(records, "department")}
    if source == "assets":
        return {"total": total, "by_type": group(records, "type"), "by_criticality": group(records, "criticality"), "by_status": group(records, "status"), "by_department": group(records, "department"), "active_high_or_critical": sum(r.get("status") == "Active" and r.get("criticality") in ("High", "Critical") for r in records)}
    if source == "threats":
        return {"total": total, "by_type": group(records, "type"), "by_severity": group(records, "severity")}
    if source == "vulnerabilities":
        scores = [r["cvss_score"] for r in records if isinstance(r.get("cvss_score"), (int, float))]
        return {"total": total, "by_severity": group(records, "severity"), "by_status": group(records, "status"), "open": sum(r.get("status") not in CLOSED_VULNERABILITY for r in records), "average_cvss": round(sum(scores) / len(scores), 2) if scores else None}
    if source == "incidents":
        return {"total": total, "by_status": group(records, "status"), "by_severity": group(records, "severity"), "open": sum(r.get("status") not in CLOSED_INCIDENT for r in records), "unassigned": sum(r.get("assigned_to") is None for r in records)}
    # min/max and nlargest give the same first, last and five most recent events as two full sorts, in one pass each.
    dated = [r for r in records if r.get("occurred_at")]
    stamps = [str(r["occurred_at"]) for r in dated]
    recent = heapq.nlargest(5, dated, key=lambda r: str(r["occurred_at"]))
    return {"total_events": total, "by_action": group(records, "action"), "by_severity": group(records, "severity"), "by_service": group(records, "related_service"), "failed_logins": sum(r.get("action") == "login_failed" for r in records), "unauthorized_access": sum(r.get("action") == "unauthorized_access" for r in records), "top_actors": dict(Counter(str(r.get("actor_label") or "Unknown") for r in records).most_common(10)), "first_event_at": min(stamps) if stamps else None, "last_event_at": max(stamps) if stamps else None, "recent_events": [{k: r.get(k) for k in ("occurred_at", "action", "actor_label", "related_service", "severity")} for r in recent]}


def report(source, actor, authorization, start_date, end_date, background_tasks):
    require_role(actor, "Security Administrator", "Security Auditor")
    start, end = date_range(start_date, end_date)
    records = within(fetch(source, authorization), SOURCES[source][2], start, end)
    record_generation(actor, source, background_tasks)
    return {"report": source, "generated_at": now(), "generated_by": actor["username"], "filters": {"start_date": start_date, "end_date": end_date}, **build(source, records)}


def record_generation(actor, source, background_tasks):
    with db() as conn:
        queue_audit(conn, "report_generated", actor["id"], actor["username"], related_service="reports", subject_id=source)
    from joey.outbox import deliver_pending
    background_tasks.add_task(deliver_pending)


@app.get(f"{PREFIX}/reports/summary")
def summary(background_tasks: BackgroundTasks, start_date: str | None = None, end_date: str | None = None, actor=Depends(current_user), authorization: str | None = Header(default=None)):
    require_role(actor, "Security Administrator", "Security Auditor")
    start, end = date_range(start_date, end_date)
    sections, unavailable = {}, []
    # The six upstream requests run at the same time, so the summary waits for the slowest source instead of the
    # sum of all six. Results are still read in SOURCES order, so the response is unchanged.
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        pending = {source: pool.submit(fetch, source, authorization) for source in SOURCES}
        for source, (_, _, field) in SOURCES.items():
            try:
                sections[source] = build(source, within(pending[source].result(), field, start, end))
            except HTTPException as exc:
                # A missing source is reported as unavailable (null), never as zero records.
                sections[source] = None
                unavailable.append({"source": source, "status": exc.status_code, "message": exc.detail})
    record_generation(actor, "summary", background_tasks)
    return {"report": "summary", "generated_at": now(), "generated_by": actor["username"], "filters": {"start_date": start_date, "end_date": end_date}, "complete": not unavailable, "unavailable": unavailable, **sections}


def route(source):
    def handler(background_tasks: BackgroundTasks, start_date: str | None = None, end_date: str | None = None, actor=Depends(current_user), authorization: str | None = Header(default=None)):
        return report(source, actor, authorization, start_date, end_date, background_tasks)
    handler.__name__ = f"{source}_report"
    return handler


@app.get(f"{PREFIX}/reports/circuits")
def circuits(actor=Depends(current_user)):
    """Read-only state of each upstream circuit breaker; a source never called yet is reported as closed."""
    require_role(actor, "Security Administrator", "Security Auditor")
    return [circuit(source).snapshot() for source in SOURCES]


for _source in ("incidents", "assets", "threats", "vulnerabilities", "activity"):
    app.get(f"{PREFIX}/reports/{_source}")(route(_source))
