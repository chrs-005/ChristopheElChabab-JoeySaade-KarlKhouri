"""Repeatable profiling workloads for Karl Khouri's three services (Sprint II, requirement 4).

Each workload runs the real FastAPI app in-process through Starlette's TestClient against a fresh SQLite file,
so routing, validation, authentication, database access and JSON serialisation are all measured. Data is
generated from a fixed random seed, so the before and after runs process identical inputs.

Outbox delivery is switched off (as in the pytest suites): it would otherwise make network calls to the
notification/audit services, which belong to the deployment, not to the code being profiled.
"""
import json
import os
import random
import sys
import tempfile
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
# The code under test: the working tree, or an exported commit (run_profile.py --commit) for the "before" run.
CODE = Path(os.environ.get("KARL_PROFILE_SOURCE", REPO))
sys.path.insert(0, str(CODE))

SECRETS = {
    "AUTH_SECRET": "profiling-auth-secret-with-at-least-32-characters",
    "SERVICE_AUTH_SECRET": "profiling-service-secret-with-at-least-32-characters",
    "AUDIT_SERVICE_AUTH_SECRET": "profiling-audit-secret-with-at-least-32-characters",
}
SEED = 2026
BASE_TIME = datetime(2026, 8, 1, tzinfo=timezone.utc)

def steady_cpu():
    """Ask Windows to run this process at full speed so before/after runs compare like for like.

    On hybrid CPUs, Windows 11 may put a background process into EcoQoS power throttling and move it to the
    efficiency cores. In trial runs that made identical code 3-6x slower from one run to the next. This opts this
    process out (SetProcessInformation, ProcessPowerThrottling) and raises its priority; nothing outside it changes.
    """
    if sys.platform != "win32":
        return "not needed outside Windows"
    import ctypes
    from ctypes import wintypes

    class PowerThrottlingState(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetProcessInformation.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel32.SetPriorityClass.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    process = kernel32.GetCurrentProcess()
    state = PowerThrottlingState(1, 0x1, 0x0)  # current version; control EXECUTION_SPEED; state off = never throttle
    throttling_off = kernel32.SetProcessInformation(process, 4, ctypes.byref(state), ctypes.sizeof(state))  # 4 = ProcessPowerThrottling
    high_priority = kernel32.SetPriorityClass(process, 0x80)  # HIGH_PRIORITY_CLASS
    return f"power throttling {'disabled' if throttling_off else 'unchanged'}, priority {'high' if high_priority else 'normal'}"


CPU_MODE = steady_cpu()

for name, value in SECRETS.items():
    os.environ[name] = value
for name in ("AUDIT_SERVICE_URL", "NOTIFICATION_SERVICE_URL"):
    os.environ.pop(name, None)
# Requirement 4 profiles the uncached code paths, so the Audit Logging read cache (a later Sprint II enhancement) is off
# here unless a run sets it explicitly. cache_benchmark.py measures the cache separately.
os.environ.setdefault("AUDIT_CACHE_MAX_ENTRIES", "0")
# The Playbooks overdue-action check (another later enhancement) would run in the background during a profile.
os.environ.setdefault("PLAYBOOK_ALERT_INTERVAL_SECONDS", "0")

import joey.outbox  # noqa: E402

joey.outbox.deliver_pending = lambda: None  # same switch-off as the pytest suites

from fastapi.testclient import TestClient  # noqa: E402
from joey.common import create_token, db, now  # noqa: E402


@contextmanager
def fresh_database():
    """A new, empty SQLite file for one run; removed afterwards."""
    folder = tempfile.mkdtemp(prefix="karl-profile-")
    os.environ["DATABASE_PATH"] = str(Path(folder) / "profile.db")
    try:
        yield os.environ["DATABASE_PATH"]
    finally:
        for file in Path(folder).iterdir():
            file.unlink()
        Path(folder).rmdir()


def add_users(spec):
    """Insert users directly (password hashing is the Users service's concern) and return them with tokens."""
    users = []
    with db() as conn:
        for username, role in spec:
            cur = conn.execute(
                "INSERT INTO users(full_name,username,email,password_hash,department,role,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
                (username.title(), username, f"{username}@example.test", "not-used", "Security", role, "Active", now()),
            )
            conn.execute("INSERT OR IGNORE INTO user_id_allocations(id) VALUES(?)", (cur.lastrowid,))
            users.append({"id": cur.lastrowid, "username": username, "role": role})
    for user in users:
        user["headers"] = {"Authorization": f"Bearer {create_token(user['id'], ttl=86400)}"}
    return users


def stamp(rng, days=90):
    return (BASE_TIME + timedelta(seconds=rng.randrange(days * 86400))).isoformat(timespec="microseconds")


def expect(response, *codes):
    if response.status_code not in codes:
        raise RuntimeError(f"{response.request.method} {response.request.url} -> {response.status_code}: {response.text[:300]}")
    return response


# --------------------------------------------------------------------------------------------- Audit Logging
AUDIT_ACTIONS = ("login_success", "login_failed", "user_updated", "asset_created", "asset_updated", "threat_created",
                 "vulnerability_updated", "incident_assigned", "report_generated", "playbook_created",
                 "unauthorized_access", "response_action_status_changed")
AUDIT_SERVICES = ("users", "assets", "notifications", "threats", "vulnerabilities", "incidents", "audit-logs", "playbooks", "reports")
SEVERITY_WEIGHTS = (("Information", 70), ("Warning", 20), ("Error", 7), ("Critical", 3))


class AuditLogging:
    name = "audit-logs"
    module = "karl.audit_logs"
    title = "Security Audit Logging"
    seeded_rows = 20_000
    created = 500
    retried = 100
    SEARCHES = (
        "?action=login_failed",
        "?severity=Critical&start_date=2026-09-01&end_date=2026-09-30",
        "?related_service=users&action=user_updated",
        "?actor_user_id=7",
        "?start_date=2026-10-15",
        "?subject_id=123",
    )
    line_functions = ("list_logs", "search_logs", "logs_for_user", "read_log", "create_log", "write_log")
    description = (f"{seeded_rows:,} stored entries (12 actions, 9 services, 4 severities, 20 actors, 90 days) inserted before timing; "
                   f"then {created} service-key POSTs plus {retried} duplicate retries, 3 full listings, 60 searches "
                   f"(6 filter mixes), 60 user histories and 300 single-entry reads")

    def setup(self):
        from karl import audit_logs
        self.app = audit_logs
        self.client = TestClient(audit_logs.app)
        self.client.__enter__()  # runs the lifespan: secret checks and init_db
        users = add_users([("admin", "Security Administrator"), ("auditor", "Security Auditor"), ("analyst", "Security Analyst")]
                          + [(f"user{i:02d}", "Regular Employee") for i in range(17)])
        self.admin, self.auditor, self.analyst = users[0], users[1], users[2]
        rng = random.Random(SEED)
        severities = [s for s, w in SEVERITY_WEIGHTS for _ in range(w)]
        rows = []
        for i in range(self.seeded_rows):
            actor = rng.choice(users)
            occurred = stamp(rng)
            action = rng.choice(AUDIT_ACTIONS)
            rows.append((f"seed-{i}", actor["id"], actor["id"], actor["username"], action, f"Seeded {action} event {i}",
                         rng.choice(severities), rng.choice(AUDIT_SERVICES), str(rng.randrange(1, 400)), occurred, occurred, "service"))
        with db() as conn:
            conn.executemany("INSERT INTO audit_logs(event_id,actor_user_id,original_actor_user_id,actor_label,action,description,severity,"
                             "related_service,subject_id,occurred_at,recorded_at,source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        self.service = {"X-Service-Key": SECRETS["AUDIT_SERVICE_AUTH_SECRET"]}
        self.user_ids = [u["id"] for u in users]

    def teardown(self):
        self.client.__exit__(None, None, None)

    def phases(self):
        c, admin, auditor, analyst = self.client, self.admin["headers"], self.auditor["headers"], self.analyst["headers"]
        rng = random.Random(SEED + 1)

        def create():
            for i in range(self.created):
                expect(c.post("/api/Karl-Khouri/logs", headers=self.service, json={
                    "event_id": f"workload-{i}", "action": rng.choice(AUDIT_ACTIONS), "related_service": rng.choice(AUDIT_SERVICES),
                    "actor_user_id": rng.choice(self.user_ids), "severity": "Information", "description": f"Workload event {i}"}), 201)
            for i in range(self.retried):
                expect(c.post("/api/Karl-Khouri/logs", headers=self.service, json={
                    "event_id": f"workload-{i}", "action": "login_success", "related_service": "users"}), 200)

        def listing():
            for _ in range(3):
                expect(c.get("/api/Karl-Khouri/logs", headers=auditor), 200)

        def search():
            for i in range(60):
                expect(c.get("/api/Karl-Khouri/logs/search" + self.SEARCHES[i % len(self.SEARCHES)], headers=analyst), 200)

        def history():
            for i in range(60):
                expect(c.get(f"/api/Karl-Khouri/logs/user/{self.user_ids[i % len(self.user_ids)]}", headers=admin), 200)

        def detail():
            for i in range(300):
                expect(c.get(f"/api/Karl-Khouri/logs/{(i * 67) % self.seeded_rows + 1}", headers=analyst), 200)

        return [("create (600 POST)", create), ("list (3 GET, 20,500 rows)", listing), ("search (60 GET)", search),
                ("user history (60 GET)", history), ("detail (300 GET)", detail)]

    def search_queries(self):
        """The SQL search_logs builds for each workload search, rebuilt with the same column order and time format."""
        from urllib.parse import parse_qsl
        from karl.common import date_range, stored_time
        queries = {}
        for search in self.SEARCHES:
            params = dict(parse_qsl(search[1:]))
            clauses, args = [], []
            for column, key in (("original_actor_user_id", "actor_user_id"), ("action", "action"), ("severity", "severity"),
                                ("related_service", "related_service"), ("subject_id", "subject_id")):
                if key in params:
                    clauses.append(f"{column}=?")
                    args.append(int(params[key]) if key == "actor_user_id" else params[key])
            start, end = date_range(params.get("start_date"), params.get("end_date"))
            if start:
                clauses.append("occurred_at>=?"); args.append(stored_time(start))
            if end:
                clauses.append("occurred_at<=?"); args.append(stored_time(end))
            queries[search] = ("SELECT * FROM audit_logs WHERE " + " AND ".join(clauses) + " ORDER BY occurred_at DESC, id DESC", args)
        return queries

    def function_benchmarks(self):
        """SQLite time of each workload search on its own: plain tuples, no row conversion, no HTTP, best of 7.

        This separates the effect of the schema's indexes from the serialisation changes measured end to end.
        The actor search uses the same index before and after, so it is the control.
        """
        import sqlite3
        import timeit
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            results = {}
            for search, (sql, args) in self.search_queries().items():
                rows = len(conn.execute(sql, args).fetchall())
                results[f"SQL search {search} ({rows:,} rows)"] = min(timeit.repeat(lambda: conn.execute(sql, args).fetchall(), number=1, repeat=7))
            return results
        finally:
            conn.close()

    def query_plans(self):
        import sqlite3
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            lines = ["SQLite EXPLAIN QUERY PLAN for each workload search (the SQL search_logs runs)", ""]
            for search, (sql, args) in self.search_queries().items():
                lines.append(f"{search}\n  {sql}")
                lines += [f"  -> {row[3]}" for row in conn.execute("EXPLAIN QUERY PLAN " + sql, args)]
                lines.append("")
            return "\n".join(lines)
        finally:
            conn.close()

    def memory_target(self):
        """The full listing request path, called directly in this thread so memory_profiler can attribute lines."""
        from fastapi.encoders import jsonable_encoder
        from fastapi.responses import Response
        actor = {k: v for k, v in self.auditor.items() if k != "headers"}

        def list_logs_request():
            result = self.app.list_logs(actor=actor)
            body = result.body if isinstance(result, Response) else json.dumps(jsonable_encoder(result)).encode()
            return len(body)
        return list_logs_request


# --------------------------------------------------------------------------------------------- Playbooks
CATEGORIES = ("Malware", "Phishing", "Ransomware", "Unauthorized Access", "Data Breach", "Denial of Service", "Insider Threat",
              "Vulnerability Remediation", "Other")
PLAYBOOK_SEVERITIES = ("Low", "Medium", "High", "Critical")


class Playbooks:
    name = "playbooks"
    module = "karl.playbooks"
    title = "Security Playbook and Response Automation"
    seeded_playbooks = 400
    steps = 6
    created = 40
    line_functions = ("list_playbooks", "playbook_detail", "get_history", "create_playbook", "insert_step", "update_action_status")
    description = (f"{seeded_playbooks} stored playbooks with {steps} steps each ({seeded_playbooks * steps:,} actions, mixed states, "
                   f"history rows) inserted before timing; then {created} playbook creations with 5 assigned steps, 5 full listings, "
                   f"10 category-filtered listings, 200 detail reads, 200 history reads, 100 status/assignment updates and "
                   f"{created} added steps")

    def setup(self):
        from karl import playbooks
        self.app = playbooks
        self.client = TestClient(playbooks.app)
        self.client.__enter__()
        users = add_users([("admin", "Security Administrator"), ("auditor", "Security Auditor")]
                          + [(f"analyst{i}", "Security Analyst") for i in range(6)])
        self.admin, self.auditor, self.analysts = users[0], users[1], users[2:]
        rng = random.Random(SEED)
        with db() as conn:
            for p in range(1, self.seeded_playbooks + 1):
                created = stamp(rng)
                cur = conn.execute("INSERT INTO playbooks(name,description,category,severity,created_by,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                                   (f"Seeded playbook {p}", f"Response plan {p}", CATEGORIES[p % len(CATEGORIES)],
                                    PLAYBOOK_SEVERITIES[p % 4], self.admin["id"], created, created))
                done = rng.randrange(self.steps + 1)
                for order in range(1, self.steps + 1):
                    status = "Completed" if order <= done else "In Progress" if order == done + 1 and rng.random() < 0.5 else "Pending"
                    assignee = rng.choice(self.analysts)
                    action = conn.execute("INSERT INTO response_actions(playbook_id,step_order,title,description,assigned_to,status,created_at,"
                                          "started_at,completed_at,completed_by) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                          (cur.lastrowid, order, f"Step {order}", f"Do step {order} of playbook {p}", assignee["id"], status, created,
                                           created if status != "Pending" else None, created if status == "Completed" else None,
                                           assignee["id"] if status == "Completed" else None)).lastrowid
                    history = [(None, "Pending")] + ([("Pending", "In Progress")] if status != "Pending" else []) + ([("In Progress", "Completed")] if status == "Completed" else [])
                    for before, after in history:
                        conn.execute("INSERT INTO action_history(action_id,original_action_id,playbook_id,original_playbook_id,from_status,to_status,"
                                     "changed_by,changed_by_label,changed_at,note) VALUES(?,?,?,?,?,?,?,?,?,?)",
                                     (action, action, cur.lastrowid, cur.lastrowid, before, after, assignee["id"], assignee["username"], created, None))

    def teardown(self):
        self.client.__exit__(None, None, None)

    def phases(self):
        c, admin, auditor = self.client, self.admin["headers"], self.auditor["headers"]
        analyst = self.analysts[0]["headers"]
        created_ids, first_steps = [], []

        def create():
            for i in range(self.created):
                body = {"name": f"Workload playbook {i}", "description": "Created by the profiling workload", "category": CATEGORIES[i % 9],
                        "severity": PLAYBOOK_SEVERITIES[i % 4],
                        "steps": [{"description": f"Step {s} of workload playbook {i}", "assigned_to": self.analysts[(i + s) % 6]["id"]} for s in range(1, 6)]}
                result = expect(c.post("/api/Karl-Khouri/playbooks", headers=admin, json=body), 201).json()
                created_ids.append(result["id"])
                first_steps.append(result["actions"][0]["id"])

        def listing():
            for _ in range(5):
                expect(c.get("/api/Karl-Khouri/playbooks", headers=auditor), 200)

        def filtered():
            for i in range(10):
                expect(c.get(f"/api/Karl-Khouri/playbooks?category={CATEGORIES[i % 9]}", headers=auditor), 200)

        def detail():
            for i in range(200):
                expect(c.get(f"/api/Karl-Khouri/playbooks/{(i * 7) % self.seeded_playbooks + 1}", headers=analyst), 200)

        def history():
            for i in range(200):
                expect(c.get(f"/api/Karl-Khouri/playbooks/{(i * 11) % self.seeded_playbooks + 1}/history", headers=auditor), 200)

        def update():
            for i, action in enumerate(first_steps):
                expect(c.put(f"/api/Karl-Khouri/actions/{action}/status", headers=analyst, json={"status": "In Progress"}), 200)
                expect(c.put(f"/api/Karl-Khouri/actions/{action}/status", headers=analyst, json={"status": "Completed", "note": "done"}), 200)
                if i < 20:
                    expect(c.put(f"/api/Karl-Khouri/actions/{action + 1}/status", headers=admin, json={"assigned_to": self.analysts[(i + 3) % 6]["id"]}), 200)

        def add():
            for i, playbook in enumerate(created_ids):
                expect(c.post(f"/api/Karl-Khouri/playbooks/{playbook}/actions", headers=analyst,
                              json={"step_order": 6, "description": f"Extra step for playbook {i}", "assigned_to": self.analysts[i % 6]["id"]}), 201)

        return [("create (40 POST, 5 steps each)", create), ("list (5 GET, 440 playbooks)", listing), ("filtered list (10 GET)", filtered),
                ("detail (200 GET)", detail), ("history (200 GET)", history), ("status/assign (100 PUT)", update), ("add step (40 POST)", add)]

    HISTORY_SQL = "SELECT * FROM action_history WHERE original_playbook_id=? ORDER BY id"

    def function_benchmarks(self):
        """SQLite time of the history query alone (get_history's SQL), for 100 playbooks, plain tuples, best of 7."""
        import sqlite3
        import timeit
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            ids = [(i * 11) % self.seeded_playbooks + 1 for i in range(100)]
            run = lambda: [conn.execute(self.HISTORY_SQL, (i,)).fetchall() for i in ids]
            rows = conn.execute("SELECT COUNT(*) FROM action_history").fetchone()[0]
            return {f"SQL history query x100 ({rows:,} history rows stored)": min(timeit.repeat(run, number=1, repeat=7))}
        finally:
            conn.close()

    def query_plans(self):
        import sqlite3
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        try:
            plan = [f"  -> {row[3]}" for row in conn.execute("EXPLAIN QUERY PLAN " + self.HISTORY_SQL, (1,))]
            return "\n".join(["SQLite EXPLAIN QUERY PLAN for the history query get_history runs", "", self.HISTORY_SQL, *plan, ""])
        finally:
            conn.close()

    def memory_target(self):
        from fastapi.encoders import jsonable_encoder
        from fastapi.responses import Response
        actor = {k: v for k, v in self.auditor.items() if k != "headers"}

        def list_playbooks_request():
            result = self.app.list_playbooks(actor=actor)
            body = result.body if isinstance(result, Response) else json.dumps(jsonable_encoder(result)).encode()
            return len(body)
        return list_playbooks_request


# --------------------------------------------------------------------------------------------- Reports
class FakeResponse:
    """Stands in for an httpx response from another service: real JSON bytes, parsed by .json() like httpx."""
    status_code = 200

    def __init__(self, content):
        self.content = content

    def json(self):
        return json.loads(self.content)


class Reports:
    name = "reports"
    module = "karl.reports"
    title = "Security Reports"
    latency = 0.020
    sizes = {"users": 2_000, "assets": 5_000, "threats": 5_000, "vulnerabilities": 5_000, "incidents": 5_000, "activity": 20_000}
    line_functions = ("summary", "report", "fetch", "within", "build", "group")
    description = ("six upstream list APIs replaced by a stub that waits 20 ms (simulated network latency) and returns real JSON: "
                   "2,000 users, 5,000 each of assets, threats, vulnerabilities and incidents, 20,000 audit events; then 5 summaries "
                   "without a period, 5 summaries for 2026-09-01..2026-09-30 and 4 period-filtered reports of each of the 5 single types")

    def setup(self):
        from karl import reports
        self.app = reports
        self.client = TestClient(reports.app)
        self.client.__enter__()
        self.admin, self.auditor = add_users([("admin", "Security Administrator"), ("auditor", "Security Auditor")])
        rng = random.Random(SEED)
        departments = ("IT", "Finance", "HR", "Operations", "Legal", None)
        records = {
            "users": [{"id": i, "role": rng.choice(("Security Administrator", "Security Analyst", "Security Auditor", "Regular Employee")),
                       "status": rng.choice(("Active", "Active", "Inactive", "Suspended")), "department": rng.choice(departments),
                       "created_at": stamp(rng)} for i in range(self.sizes["users"])],
            "assets": [{"id": i, "type": rng.choice(("Server", "Workstation", "Laptop", "Router", "Database")), "criticality": rng.choice(("Low", "Medium", "High", "Critical")),
                        "status": rng.choice(("Active", "Inactive", "Under Maintenance")), "department": rng.choice(departments), "created_at": stamp(rng)} for i in range(self.sizes["assets"])],
            "threats": [{"id": i, "type": rng.choice(("Malware", "Phishing", "DDoS", "Insider", None)), "severity": rng.choice(("Low", "Medium", "High", "Critical")),
                         "created_at": stamp(rng) if rng.random() > 0.01 else "not a date"} for i in range(self.sizes["threats"])],
            "vulnerabilities": [{"id": i, "severity": rng.choice(("Low", "Medium", "High", "Critical")), "status": rng.choice(("Open", "In Progress", "Resolved", "Closed")),
                                 "cvss_score": round(rng.uniform(0, 10), 1) if rng.random() > 0.05 else None, "created_at": stamp(rng)} for i in range(self.sizes["vulnerabilities"])],
            "incidents": [{"id": i, "status": rng.choice(("Open", "Investigating", "Resolved", "Closed")), "severity": rng.choice(("Low", "Medium", "High", "Critical")),
                           "assigned_to": rng.choice((None, 3, 4, 5)), "created_at": stamp(rng)} for i in range(self.sizes["incidents"])],
            "activity": [{"id": i, "action": rng.choice(AUDIT_ACTIONS), "severity": rng.choice(("Information", "Warning", "Error", "Critical")),
                          "related_service": rng.choice(AUDIT_SERVICES), "actor_label": f"user{rng.randrange(40)}", "occurred_at": stamp(rng)} for i in range(self.sizes["activity"])],
        }
        self.payloads = {source: json.dumps(rows).encode() for source, rows in records.items()}
        by_url = {os.getenv(variable, default): source for source, (variable, default, _) in reports.SOURCES.items()}
        latency = self.latency

        def http_get(url, headers):
            time.sleep(latency)
            return FakeResponse(self.payloads[by_url[url]])
        self.original_http_get = reports.http_get
        reports.http_get = http_get

    def teardown(self):
        self.app.http_get = self.original_http_get
        self.client.__exit__(None, None, None)

    def phases(self):
        c, admin, auditor = self.client, self.admin["headers"], self.auditor["headers"]
        period = "?start_date=2026-09-01&end_date=2026-09-30"

        def summary():
            for _ in range(5):
                assert expect(c.get("/api/Karl-Khouri/reports/summary", headers=auditor), 200).json()["complete"]

        def summary_period():
            for _ in range(5):
                expect(c.get("/api/Karl-Khouri/reports/summary" + period, headers=admin), 200)

        def single():
            for source in ("incidents", "assets", "threats", "vulnerabilities", "activity"):
                for _ in range(4):
                    expect(c.get(f"/api/Karl-Khouri/reports/{source}{period}", headers=auditor), 200)

        return [("summary (5 GET, 6 sources)", summary), ("summary with period (5 GET)", summary_period), ("single reports with period (20 GET)", single)]

    def function_benchmarks(self):
        """Single-threaded timings of the period filter and the report figures on the workload's upstream data.

        The summary fetches its sources in parallel threads, and profilers then charge threads waiting on each
        other for the global interpreter lock to whichever function is running. These timings call the two
        functions directly in one thread, with no HTTP and no profiler: the best of 7 runs for each function.
        """
        import timeit
        from karl.common import date_range
        reports = self.app
        data = {source: json.loads(payload) for source, payload in self.payloads.items()}
        start, end = date_range("2026-09-01", "2026-09-30")
        others = [s for s in data if s != "activity"]
        cases = {
            "within(): period filter, all 6 sources (42,000 records)": lambda: [reports.within(data[s], reports.SOURCES[s][2], start, end) for s in data],
            "build(): activity figures (20,000 events)": lambda: reports.build("activity", data["activity"]),
            "build(): other 5 sources (22,000 records)": lambda: [reports.build(s, data[s]) for s in others],
        }
        return {name: min(timeit.repeat(fn, number=1, repeat=7)) for name, fn in cases.items()}

    def memory_target(self):
        from fastapi import BackgroundTasks
        actor = {k: v for k, v in self.auditor.items() if k != "headers"}

        def summary_request():
            result = self.app.summary(BackgroundTasks(), "2026-09-01", "2026-09-30", actor=actor, authorization=self.auditor["headers"]["Authorization"])
            return len(json.dumps(result))
        return summary_request


SERVICES = {cls.name: cls for cls in (AuditLogging, Playbooks, Reports)}
