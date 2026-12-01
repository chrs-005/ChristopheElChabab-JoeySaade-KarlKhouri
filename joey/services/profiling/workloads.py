"""Repeatable workloads for profiling Joey Saade's three services (Sprint II, requirement 4).

Every run starts from a fresh SQLite file seeded from SEED, and drives the real FastAPI app in-process through
Starlette's TestClient, so each request goes through routing, validation, the token check, SQLite and JSON encoding.
Outbox delivery and the notification provider are switched off, as in the pytest suites.

The code under test is imported from CODE_ROOT (the working tree, or a read-only `git archive` export of an older
commit when run_profile.py is given --commit), so before and after use this same file.
"""
import contextlib
import json
import os
import random
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
CODE_ROOT = Path(os.environ.get("PROFILE_CODE_ROOT", REPO))
sys.path.insert(0, str(CODE_ROOT))

SEED = 2026
os.environ.update({
    "AUTH_SECRET": "profile-auth-secret-with-at-least-32-characters",
    "SERVICE_AUTH_SECRET": "profile-service-secret-with-at-least-32-chars",
    "AUDIT_SERVICE_AUTH_SECRET": "profile-audit-secret-with-at-least-32-chars",
    "NOTIFICATION_PROVIDER": "none",
    # The Users throttle stays on (its cost is part of every request) but never blocks the workload.
    "RATE_LIMIT_LOGIN": "1000000/60", "RATE_LIMIT_REGISTER": "1000000/60", "RATE_LIMIT_API": "1000000/60",
})
for name in ("AUDIT_SERVICE_URL", "NOTIFICATION_SERVICE_URL"):
    os.environ.pop(name, None)

CPU_MODE = "normal"
try:  # a steadier clock: keep the harness on the performance cores at high priority (Windows)
    import psutil
    process = psutil.Process()
    if hasattr(psutil, "HIGH_PRIORITY_CLASS"):
        process.nice(psutil.HIGH_PRIORITY_CLASS)
        CPU_MODE = "high priority"
except Exception:  # noqa: BLE001 - measurements still work, only with more noise
    pass

from fastapi.testclient import TestClient  # noqa: E402

from joey import common  # noqa: E402

PREFIX = common.PREFIX
PASSWORD = "ProfilePassword2026"
ROLES = ("Security Administrator", "Security Analyst", "Security Auditor", "Regular Employee")
DEPARTMENTS = ("IT", "Finance", "HR", "Security", "Operations", "Legal", "Sales", "Engineering")
NOW = "2026-12-01T10:00:00+00:00"


def expect(response, status):
    if response.status_code != status:
        raise AssertionError(f"{response.request.method} {response.request.url} -> {response.status_code}: {response.text[:300]}")
    return response


@contextlib.contextmanager
def fresh_database():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = Path(folder) / "profile.db"
        os.environ["DATABASE_PATH"] = str(path)
        common.init_db()
        try:
            yield path
        finally:
            os.environ.pop("DATABASE_PATH", None)


@contextlib.contextmanager
def connect():
    """A committed and always closed connection (sqlite3's own context manager commits but never closes)."""
    conn = sqlite3.connect(os.environ["DATABASE_PATH"])
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def seed_users(conn, count, rng):
    """count users with one real password hash (hashing 2,000 passwords would only slow the seeding)."""
    hashed = common.hash_password(PASSWORD)
    rows = []
    for i in range(1, count + 1):
        role = "Security Administrator" if i == 1 else rng.choice(ROLES)
        rows.append((i, f"User {i}", f"user{i:05d}", f"user{i:05d}@example.test", hashed, rng.choice(DEPARTMENTS), role, "Active", NOW))
    conn.executemany("INSERT INTO user_id_allocations(id) VALUES(?)", [(r[0],) for r in rows])
    conn.executemany("INSERT INTO users(id,full_name,username,email,password_hash,department,role,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)", rows)


def bearer(user_id):
    return {"Authorization": f"Bearer {common.create_token(user_id)}"}


class Workload:
    name = ""
    module = ""

    def setup(self):
        self.rng = random.Random(SEED)
        self.app = __import__(f"joey.{self.module}", fromlist=["app"])
        with connect() as conn:
            self.seed(conn)
        self.client = TestClient(self.app.app)
        self.client.__enter__()

    def teardown(self):
        self.client.__exit__(None, None, None)

    def url(self, path):
        return f"{PREFIX}{path}"


class Users(Workload):
    name, module = "users", "users"
    USERS = 2000

    def seed(self, conn):
        seed_users(conn, self.USERS, self.rng)
        self.admin = bearer(1)
        self.targets = [f"user{self.rng.randint(2, self.USERS):05d}" for _ in range(300)]
        self.editable = [self.rng.randint(2, self.USERS) for _ in range(150)]

    def phases(self):
        return [
            ("list all users x30", lambda: [expect(self.client.get(self.url("/users"), headers=self.admin), 200) for _ in range(30)]),
            ("get user by username x300", lambda: [expect(self.client.get(self.url(f"/users/{u}"), headers=self.admin), 200) for u in self.targets]),
            ("update profile x150", lambda: [expect(self.client.put(self.url(f"/users/{i}"), headers=self.admin, json={"department": "Security"}), 200) for i in self.editable]),
            ("login by email x10", lambda: [expect(self.client.post(self.url("/users/login"), json={"username_or_email": f"user{i:05d}@example.test", "password": PASSWORD}), 200) for i in range(2, 12)]),
        ]

    line_targets = [("joey.users", "list_users"), ("joey.common", "row_dict"), ("joey.common", "current_user"), ("joey.ratelimit", "hit"), ("joey.users", "login")]
    queries = {
        "login lookup": ("SELECT * FROM users WHERE username=? OR email=?", ("user00042@example.test", "user00042@example.test")),
        "token check": ("SELECT * FROM users WHERE id=?", (42,)),
        "list users": ("SELECT * FROM users ORDER BY id", ()),
    }


class Assets(Workload):
    name, module = "assets", "assets"
    USERS, ASSETS, HISTORY_PER_ASSET = 500, 5000, 4
    TYPES = ("Server", "Workstation", "Database", "Application", "Network Device", "Cloud Resource")

    def seed(self, conn):
        seed_users(conn, self.USERS, self.rng)
        assets, history = [], []
        for i in range(1, self.ASSETS + 1):
            assets.append((i, f"Asset {i} {self.rng.choice(('mail', 'web', 'db', 'vpn', 'hr', 'erp'))}", self.rng.choice(self.TYPES),
                           f"10.{self.rng.randint(0, 255)}.{self.rng.randint(0, 255)}.{self.rng.randint(1, 254)}", "Ubuntu 24.04",
                           self.rng.choice(DEPARTMENTS), self.rng.randint(2, self.USERS), "Beirut DC", self.rng.choice(("Low", "Medium", "High", "Critical")),
                           "Active", NOW, NOW))
            for _ in range(self.HISTORY_PER_ASSET):
                history.append((i, i, 1, NOW, json.dumps({"status": "Active"}), json.dumps({"status": "Active"}), "update"))
        conn.executemany("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", assets)
        conn.executemany("INSERT INTO asset_history(asset_id,original_asset_id,changed_by,changed_at,before_json,after_json,action) VALUES(?,?,?,?,?,?,?)", history)
        self.admin = bearer(1)
        self.ids = [self.rng.randint(1, self.ASSETS) for _ in range(300)]
        self.searches = [f"?type={self.rng.choice(self.TYPES)}&criticality=Critical" for _ in range(60)] + \
                        [f"?department={self.rng.choice(DEPARTMENTS)}" for _ in range(60)] + [f"?ip_address=10.1.1.{n}" for n in range(60)]

    def phases(self):
        body = {"name": "New server", "type": "Server", "ip_address": "10.9.9.9", "operating_system": "Ubuntu 24.04", "department": "IT",
                "owner_id": 2, "location": "Beirut DC", "criticality": "High"}
        return [
            ("list all assets x10", lambda: [expect(self.client.get(self.url("/assets"), headers=self.admin), 200) for _ in range(10)]),
            ("search by filters x180", lambda: [expect(self.client.get(self.url(f"/assets/search{q}"), headers=self.admin), 200) for q in self.searches]),
            ("asset history x300", lambda: [expect(self.client.get(self.url(f"/assets/{i}/history"), headers=self.admin), 200) for i in self.ids]),
            ("get asset x300", lambda: [expect(self.client.get(self.url(f"/assets/{i}"), headers=self.admin), 200) for i in self.ids]),
            ("create asset x150", lambda: [expect(self.client.post(self.url("/assets"), headers=self.admin, json=body), 201) for _ in range(150)]),
        ]

    line_targets = [("joey.assets", "list_assets"), ("joey.assets", "search_assets"), ("joey.assets", "get_history"), ("joey.common", "row_dict")]
    queries = {
        "history of one asset": ("SELECT * FROM asset_history WHERE original_asset_id=? ORDER BY id", (42,)),
        "search type + criticality": ("SELECT * FROM assets WHERE type=? AND criticality=? ORDER BY id", ("Server", "Critical")),
        "search department": ("SELECT * FROM assets WHERE department=? ORDER BY id", ("IT",)),
        "search ip address": ("SELECT * FROM assets WHERE ip_address=? ORDER BY id", ("10.1.1.1",)),
    }


class Notifications(Workload):
    name, module = "notifications", "notifications"
    USERS, NOTIFICATIONS = 2000, 50000
    TYPES = ("Incident Assignment", "Security Alert", "System Notification", "Threat Alert", "Vulnerability Alert")

    def seed(self, conn):
        seed_users(conn, self.USERS, self.rng)
        rows = [(self.rng.randint(1, self.USERS), f"Alert {i}", "Something needs attention", self.rng.choice(self.TYPES),
                 self.rng.choice(("Low", "Medium", "High", "Critical")), self.rng.choice(("Unread", "Read")), NOW, None, f"seed-{i}")
                for i in range(1, self.NOTIFICATIONS + 1)]
        conn.executemany("INSERT INTO notifications(user_id,title,message,type,severity,status,created_at,read_at,event_id) VALUES(?,?,?,?,?,?,?,?,?)", rows)
        self.admin = bearer(1)
        self.service = {"X-Service-Key": os.environ["SERVICE_AUTH_SECRET"]}
        self.recipients = [self.rng.randint(1, self.USERS) for _ in range(300)]
        self.unread = [r[0] for r in conn.execute("SELECT id FROM notifications WHERE status='Unread' ORDER BY id LIMIT 300")]

    def phases(self):
        def deliver():
            for n in range(400):
                body = {"user_id": self.recipients[n % 300], "title": "Playbook step overdue", "message": "Step 2 is overdue",
                        "type": "Security Alert", "severity": "Medium", "event_id": f"playbook-action-{n % 200}-overdue"}
                expect(self.client.post(self.url("/notifications"), headers=self.service, json=body), 201)  # half are retries
        return [
            ("list for one user x300", lambda: [expect(self.client.get(self.url(f"/notifications/user/{u}"), headers=self.admin), 200) for u in self.recipients]),
            ("search by user x200", lambda: [expect(self.client.get(self.url(f"/notifications/search?user_id={u}&status=Unread"), headers=self.admin), 200) for u in self.recipients[:200]]),
            ("service delivery with dedup x400", deliver),
            ("mark as read x300", lambda: [expect(self.client.put(self.url(f"/notifications/{i}/read"), headers=self.admin), 200) for i in self.unread]),
        ]

    line_targets = [("joey.notifications", "list_for_user"), ("joey.notifications", "search_notifications"), ("joey.notifications", "create_notification"), ("joey.common", "row_dict")]
    queries = {
        "notifications of one user": ("SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC", (42,)),
        "search user + status": ("SELECT * FROM notifications WHERE user_id=? AND status=? ORDER BY id DESC", (42, "Unread")),
        "dedup by event_id": ("SELECT * FROM notifications WHERE event_id=?", ("seed-42",)),
    }


SERVICES = {"users": Users, "assets": Assets, "notifications": Notifications}
