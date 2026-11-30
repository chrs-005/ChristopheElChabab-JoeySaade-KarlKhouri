"""Shared pytest helpers for Karl Khouri's three Sprint II service suites.

Every test gets its own throwaway SQLite file under pytest's tmp_path and test-only secrets, so the
Sprint I database, the demonstration database and any real .env values are never opened or changed.
Users are inserted directly and receive signed tokens from the shared joey.common helper; this skips
the deliberately slow password hashing, which belongs to the Users service's own tests.
"""
from joey.common import create_token, db, now

AUTH_SECRET = "test-auth-secret-with-at-least-32-characters"
SERVICE_SECRET = "test-service-secret-with-at-least-32-characters"
AUDIT_KEY = "test-audit-secret-with-at-least-32-characters"
ROLES = {
    "admin": "Security Administrator",
    "analyst": "Security Analyst",
    "auditor": "Security Auditor",
    "employee": "Regular Employee",
}


def configure(monkeypatch, tmp_path):
    """Point every service at a fresh database and test secrets; keep queued outbox events local."""
    database = tmp_path / "karl-test.db"
    monkeypatch.setenv("DATABASE_PATH", str(database))
    monkeypatch.setenv("AUTH_SECRET", AUTH_SECRET)
    monkeypatch.setenv("SERVICE_AUTH_SECRET", SERVICE_SECRET)
    monkeypatch.setenv("AUDIT_SERVICE_AUTH_SECRET", AUDIT_KEY)
    for name in ("AUDIT_SERVICE_URL", "NOTIFICATION_SERVICE_URL"):
        monkeypatch.delenv(name, raising=False)
    # Background delivery would try real network calls; tests inspect the outbox rows instead.
    monkeypatch.setattr("joey.outbox.deliver_pending", lambda: None)
    return database


def add_user(username, role="Regular Employee", status="Active"):
    """Create a user row and return its id, role and a valid bearer header."""
    with db() as conn:
        cur = conn.execute(
            "INSERT INTO users(full_name,username,email,password_hash,department,role,status,created_at) VALUES(?,?,?,?,?,?,?,?)",
            (username.title(), username, f"{username}@example.test", "unused-in-tests", "IT", role, status, now()),
        )
        conn.execute("INSERT OR IGNORE INTO user_id_allocations(id) VALUES(?)", (cur.lastrowid,))
    return {"id": cur.lastrowid, "username": username, "role": role, "headers": {"Authorization": f"Bearer {create_token(cur.lastrowid)}"}}


def people():
    """One user per role, keyed admin / analyst / auditor / employee."""
    return {key: add_user(key, role) for key, role in ROLES.items()}


def count(sql, *args):
    with db() as conn:
        return conn.execute(sql, args).fetchone()[0]
