"""Shared pytest helpers for Joey Saade's three Sprint II service suites.

Every test gets its own throwaway SQLite file under pytest's tmp_path and test-only secrets, so the
Sprint I database, the Sprint II demonstration database and real .env values are never opened or changed.
"""
from joey.common import create_token, db, hash_password, now

AUTH_SECRET = "test-auth-secret-with-at-least-32-characters"
SERVICE_SECRET = "test-service-secret-with-at-least-32-characters"
AUDIT_KEY = "test-audit-secret-with-at-least-32-characters"
PASSWORD = "SecurePassword123"
ROLES = {
    "admin": "Security Administrator",
    "analyst": "Security Analyst",
    "auditor": "Security Auditor",
    "employee": "Regular Employee",
}
_HASH = None


def configure(monkeypatch, tmp_path):
    """Point the services at a fresh database and test secrets; keep queued outbox events local."""
    database = tmp_path / "joey-test.db"
    monkeypatch.setenv("DATABASE_PATH", str(database))
    monkeypatch.setenv("AUTH_SECRET", AUTH_SECRET)
    monkeypatch.setenv("SERVICE_AUTH_SECRET", SERVICE_SECRET)
    monkeypatch.setenv("AUDIT_SERVICE_AUTH_SECRET", AUDIT_KEY)
    for name in ("AUDIT_SERVICE_URL", "NOTIFICATION_SERVICE_URL", "NOTIFICATION_PROVIDER", "NOTIFICATION_PROVIDER_URL", "NOTIFICATION_PROVIDER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    # The Users rate limits at their production defaults, whatever the surrounding shell or test run has set.
    for name, value in (("RATE_LIMIT_LOGIN", "5/300"), ("RATE_LIMIT_REGISTER", "3/60"), ("RATE_LIMIT_API", "120/60")):
        monkeypatch.setenv(name, value)
    # Background delivery would make real network calls; tests inspect the outbox rows instead.
    monkeypatch.setattr("joey.outbox.deliver_pending", lambda: None)
    return database


def password_hash():
    """One real PBKDF2 hash of PASSWORD, computed once per test run (hashing is deliberately slow)."""
    global _HASH
    if _HASH is None:
        _HASH = hash_password(PASSWORD)
    return _HASH


def add_user(username, role="Regular Employee", status="Active"):
    """Insert a user who can log in with PASSWORD; return its id, role and a valid bearer header."""
    with db() as conn:
        user_id = conn.execute("INSERT INTO user_id_allocations DEFAULT VALUES").lastrowid
        conn.execute(
            "INSERT INTO users(id,full_name,username,email,password_hash,department,role,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
            (user_id, username.title(), username, f"{username}@example.test", password_hash(), "IT", role, status, now()),
        )
    return {"id": user_id, "username": username, "role": role, "headers": {"Authorization": f"Bearer {create_token(user_id)}"}}


def people():
    """One user per role, keyed admin / analyst / auditor / employee."""
    return {key: add_user(key, role) for key, role in ROLES.items()}


def count(sql, *args):
    with db() as conn:
        return conn.execute(sql, args).fetchone()[0]
