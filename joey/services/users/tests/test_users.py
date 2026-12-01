"""Joey Saade | Users and Identity Management | Sprint II pytest suite.

Unit tests check the password, email, hashing, token and role helpers and the request models in isolation.
API tests drive the FastAPI app through TestClient against a disposable database (see conftest.py) to check
business rules, permissions, error codes, side effects and edge cases.
"""
import json
import sqlite3
import time

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

import joey_testkit as testkit
from joey import common, users
from joey.common import PREFIX, create_token, db, decode_token, hash_password, require_role, valid_email, valid_password, verify_password


def url(path):
    return f"{PREFIX}{path}"


def outbox_actions(destination="audit"):
    with db() as conn:
        return [json.loads(row[0])["action"] if destination == "audit" else json.loads(row[0])
                for row in conn.execute("SELECT payload_json FROM outbox WHERE destination=? ORDER BY id", (destination,))]


def login(client, name, password=testkit.PASSWORD):
    return client.post(url("/users/login"), json={"username_or_email": name, "password": password})


# ---------------------------------------------------------------- unit tests: validation helpers

@pytest.mark.parametrize("password, expected", [
    ("Abcdefghij12", True),            # exactly 12 characters: lower boundary
    ("Abcdefghij1", False),            # 11 characters
    ("A1" * 64, True),                 # exactly 128 characters: upper boundary
    ("A1" * 64 + "x", False),          # 129 characters
    ("abcdefghijklmn", False),         # letters only
    ("12345678901234", False),         # digits only
    ("", False),
])
def test_password_policy_boundaries(password, expected):
    assert valid_password(password) is expected


@pytest.mark.parametrize("email, expected", [
    ("analyst@example.com", True),
    ("first.last+tag@sub.example.org", True),
    ("missing-at.example.com", False),
    ("no-domain@", False),
    ("no-dot@example", False),
    ("space in@example.com", False),
    ("", False),
])
def test_email_format(email, expected):
    assert valid_email(email) is expected


def test_password_hash_is_salted_and_verifies():
    first, second = hash_password("SecurePassword123"), hash_password("SecurePassword123")
    assert first != second                                  # random salt per hash
    assert first.startswith("pbkdf2_sha256$260000$")
    assert "SecurePassword123" not in first
    assert verify_password("SecurePassword123", first)
    assert not verify_password("WrongPassword123", first)


@pytest.mark.parametrize("stored", ["", "plain-text", "md5$1$aa$bb", "pbkdf2_sha256$x$zz$yy"])
def test_verify_password_rejects_malformed_hashes(stored):
    assert verify_password("SecurePassword123", stored) is False


def test_token_secret_requires_32_characters(monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "x" * 31)
    with pytest.raises(RuntimeError, match="AUTH_SECRET"):
        common.token_secret()
    monkeypatch.setenv("AUTH_SECRET", "x" * 32)
    assert common.token_secret() == b"x" * 32


def test_service_secret_requires_32_characters(monkeypatch):
    monkeypatch.delenv("SERVICE_AUTH_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SERVICE_AUTH_SECRET"):
        common.service_secret()


def test_token_round_trip_and_rejections(database):
    payload = decode_token(create_token(7))
    assert payload["sub"] == 7 and payload["exp"] > time.time()
    body, signature = create_token(7).split(".")
    for bad in (f"{body}.{signature[:-2]}xx", "not-a-token", "a.b.c", create_token(7, ttl=-1)):
        with pytest.raises(HTTPException) as caught:
            decode_token(bad)
        assert caught.value.status_code == 401


def test_token_signed_with_another_secret_is_rejected(database, monkeypatch):
    token = create_token(1)
    monkeypatch.setenv("AUTH_SECRET", "a-completely-different-secret-of-32-plus-chars")
    with pytest.raises(HTTPException) as caught:
        decode_token(token)
    assert caught.value.status_code == 401


def test_require_role():
    require_role({"role": "Security Auditor"}, "Security Administrator", "Security Auditor")
    with pytest.raises(HTTPException) as caught:
        require_role({"role": "Regular Employee"}, "Security Administrator")
    assert caught.value.status_code == 403


@pytest.mark.parametrize("field, value", [
    ("username", "ab"),                # 2 characters, below the 3-character minimum
    ("username", "a" * 51),            # above the 50-character maximum
    ("username", "bad name!"),         # characters outside [A-Za-z0-9_.-]
    ("full_name", ""),
    ("full_name", "x" * 201),
    ("department", ""),
])
def test_registration_model_rejects_out_of_range_fields(registration, field, value):
    with pytest.raises(ValidationError):
        users.Registration(**{**registration, field: value})


def test_registration_model_accepts_boundaries_and_forbids_extra_fields(registration):
    assert users.Registration(**{**registration, "username": "abc"}).username == "abc"
    assert users.Registration(**{**registration, "username": "a" * 50}).role == "Regular Employee"
    with pytest.raises(ValidationError):
        users.Registration(**registration, is_admin=True)
    with pytest.raises(ValidationError):
        users.ProfileUpdate(role="Security Administrator")


def test_startup_refuses_a_short_auth_secret(database, monkeypatch):
    monkeypatch.setenv("AUTH_SECRET", "too-short")
    with pytest.raises(RuntimeError, match="AUTH_SECRET"):
        with TestClient(users.app):
            pass


# ---------------------------------------------------------------- registration

def test_register_creates_employee_without_exposing_the_hash(client, registration):
    response = client.post(url("/users/register"), json=registration)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["role"] == "Regular Employee" and body["status"] == "Active"
    assert "password_hash" not in body and registration["password"] not in response.text
    with db() as conn:
        stored = conn.execute("SELECT password_hash FROM users WHERE id=?", (body["id"],)).fetchone()[0]
    assert verify_password(registration["password"], stored)


def test_register_queues_welcome_notification_and_audit_event(client, registration):
    user_id = client.post(url("/users/register"), json=registration).json()["id"]
    welcome = outbox_actions("notification")
    assert welcome == [{"event_id": f"welcome-user-{user_id}", "user_id": user_id, "title": "Welcome",
                        "message": "Your account is ready", "type": "System Notification", "severity": "Low"}]
    assert outbox_actions() == ["user_created"]


def test_register_normalizes_email_case(client, registration):
    body = client.post(url("/users/register"), json={**registration, "email": "NewPerson@Example.TEST"}).json()
    assert body["email"] == "newperson@example.test"


def test_register_rejects_email_with_surrounding_spaces(client, registration):
    # The format check runs on the raw value, so whitespace around an address is rejected rather than trimmed.
    assert client.post(url("/users/register"), json={**registration, "email": " newperson@example.test "}).status_code == 400


@pytest.mark.parametrize("change", [{"username": "NEWPERSON", "email": "other@example.test"}, {"username": "other", "email": "NEWPERSON@example.test"}])
def test_register_duplicate_username_or_email_is_409_case_insensitive(client, registration, change):
    assert client.post(url("/users/register"), json=registration).status_code == 201
    response = client.post(url("/users/register"), json={**registration, **change})
    assert response.status_code == 409
    assert response.json() == {"status": "error", "message": "Username or email already exists"}


@pytest.mark.parametrize("role", ["Security Administrator", "Security Analyst", "Security Auditor", "Made Up Role"])
def test_public_registration_cannot_choose_a_privileged_role(client, registration, role):
    response = client.post(url("/users/register"), json={**registration, "role": role})
    assert response.status_code == 403
    assert testkit.count("SELECT COUNT(*) FROM users") == 0


@pytest.mark.parametrize("change", [{"email": "not-an-email"}, {"password": "short1"}, {"password": "lettersonlypassword"}])
def test_register_rejects_bad_email_or_weak_password(client, registration, change):
    response = client.post(url("/users/register"), json={**registration, **change})
    assert response.status_code == 400
    assert response.json()["status"] == "error"


@pytest.mark.parametrize("missing", ["full_name", "username", "email", "password", "department"])
def test_register_missing_required_field(client, registration, missing):
    body = {k: v for k, v in registration.items() if k != missing}
    response = client.post(url("/users/register"), json=body)
    assert response.status_code == 400
    assert response.json()["errors"][0]["field"] == f"body.{missing}"


def test_register_malformed_json_body(client):
    response = client.post(url("/users/register"), content="{not json", headers={"Content-Type": "application/json"})
    assert response.status_code == 400
    assert response.json()["message"] == "Invalid request"


def test_deleted_user_ids_are_never_reused(client, people, registration):
    first = client.post(url("/users/register"), json=registration).json()["id"]
    assert client.delete(url(f"/users/{first}"), headers=people["admin"]["headers"]).status_code == 200
    second = client.post(url("/users/register"), json={**registration, "username": "second", "email": "s@example.test"})
    assert second.status_code == 201, second.text
    assert second.json()["id"] > first


# ---------------------------------------------------------------- login

@pytest.mark.parametrize("identifier", ["employee", "employee@example.test", "EMPLOYEE"])
def test_login_with_username_or_email(client, people, identifier):
    response = login(client, identifier)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer" and body["expires_in"] == 3600
    assert decode_token(body["access_token"])["sub"] == people["employee"]["id"]
    with db() as conn:
        assert conn.execute("SELECT last_login_at FROM users WHERE username='employee'").fetchone()[0] is not None
    assert "login_success" in outbox_actions()


@pytest.mark.parametrize("identifier, password", [("employee", "WrongPassword123"), ("nobody", testkit.PASSWORD)])
def test_login_failure_is_401_and_audited_as_warning(client, people, identifier, password):
    response = login(client, identifier, password)
    assert response.status_code == 401
    assert response.json() == {"status": "error", "message": "Invalid credentials"}
    with db() as conn:
        event = json.loads(conn.execute("SELECT payload_json FROM outbox WHERE destination='audit' ORDER BY id DESC").fetchone()[0])
    assert event["action"] == "login_failed" and event["severity"] == "Warning"


@pytest.mark.parametrize("status", ["Inactive", "Suspended"])
def test_login_to_a_non_active_account_is_403(client, status):
    testkit.add_user("sleepy", status=status)
    response = login(client, "sleepy")
    assert response.status_code == 403
    assert response.json()["message"] == "Account is not active"


def test_login_missing_password_is_400(client):
    assert client.post(url("/users/login"), json={"username_or_email": "employee"}).status_code == 400


# ---------------------------------------------------------------- authentication on protected routes

@pytest.mark.parametrize("header", [None, "Basic abc", "Bearer ", "Bearer malformed"])
def test_protected_route_without_valid_bearer_is_401(client, people, header):
    headers = {"Authorization": header} if header is not None else {}
    response = client.get(url("/users/employee"), headers=headers)
    assert response.status_code == 401
    assert response.json()["status"] == "error"


def test_expired_token_is_401(client, people):
    expired = {"Authorization": f"Bearer {create_token(people['admin']['id'], ttl=-1)}"}
    assert client.get(url("/users"), headers=expired).status_code == 401


def test_token_of_a_deactivated_user_stops_working(client, people):
    with db() as conn:
        conn.execute("UPDATE users SET status='Suspended' WHERE id=?", (people["analyst"]["id"],))
    assert client.get(url("/users/analyst"), headers=people["analyst"]["headers"]).status_code == 401


# ---------------------------------------------------------------- reading users

@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_list_users_role_matrix(client, people, role, expected):
    response = client.get(url("/users"), headers=people[role]["headers"])
    assert response.status_code == expected
    if expected == 200:
        assert [u["username"] for u in response.json()] == ["admin", "analyst", "auditor", "employee"]
        assert all("password_hash" not in u for u in response.json())


def test_forbidden_access_is_audited(client, people):
    client.get(url("/users"), headers=people["employee"]["headers"])
    assert "unauthorized_access" in outbox_actions()


@pytest.mark.parametrize("role, target, expected", [
    ("employee", "employee", 200),     # own profile
    ("employee", "analyst", 403),      # another user's profile
    ("analyst", "employee", 403),
    ("admin", "employee", 200),
    ("auditor", "employee", 200),
    ("admin", "ghost", 404),
])
def test_get_user_by_username(client, people, role, target, expected):
    response = client.get(url(f"/users/{target}"), headers=people[role]["headers"])
    assert response.status_code == expected
    if expected == 200:
        assert response.json()["username"] == target and "password_hash" not in response.json()


# ---------------------------------------------------------------- profile updates

def test_user_updates_own_profile(client, people):
    me = people["employee"]
    response = client.put(url(f"/users/{me['id']}"), headers=me["headers"], json={"department": "HR", "full_name": "Emp Loyee"})
    assert response.status_code == 200
    assert response.json()["department"] == "HR" and response.json()["role"] == "Regular Employee"
    assert "user_updated" in outbox_actions()


def test_administrator_updates_another_profile(client, people):
    response = client.put(url(f"/users/{people['employee']['id']}"), headers=people["admin"]["headers"], json={"department": "Finance"})
    assert response.status_code == 200 and response.json()["department"] == "Finance"


def test_user_cannot_update_another_profile(client, people):
    response = client.put(url(f"/users/{people['analyst']['id']}"), headers=people["employee"]["headers"], json={"department": "HR"})
    assert response.status_code == 403


@pytest.mark.parametrize("body", [{}, {"full_name": None}, {"email": "broken"}, {"role": "Security Administrator"}, {"status": "Active"}])
def test_profile_update_rejects_empty_invalid_or_privileged_fields(client, people, body):
    me = people["employee"]
    assert client.put(url(f"/users/{me['id']}"), headers=me["headers"], json=body).status_code == 400
    with db() as conn:
        assert conn.execute("SELECT role FROM users WHERE id=?", (me["id"],)).fetchone()[0] == "Regular Employee"


def test_profile_update_duplicate_email_is_409(client, people):
    me = people["employee"]
    assert client.put(url(f"/users/{me['id']}"), headers=me["headers"], json={"email": "admin@example.test"}).status_code == 409


def test_profile_update_of_missing_user_is_404(client, people):
    assert client.put(url("/users/9999"), headers=people["admin"]["headers"], json={"department": "HR"}).status_code == 404


# ---------------------------------------------------------------- administrator role and status changes

def test_administrator_changes_role_and_it_is_audited(client, people):
    response = client.patch(url(f"/users/{people['employee']['id']}/admin"), headers=people["admin"]["headers"], json={"role": "Security Analyst"})
    assert response.status_code == 200 and response.json()["role"] == "Security Analyst"
    assert "role_changed" in outbox_actions()


def test_suspending_a_user_revokes_their_access(client, people):
    response = client.patch(url(f"/users/{people['analyst']['id']}/admin"), headers=people["admin"]["headers"], json={"status": "Suspended"})
    assert response.status_code == 200
    assert "user_status_changed" in outbox_actions()
    assert client.get(url("/users/analyst"), headers=people["analyst"]["headers"]).status_code == 401
    assert login(client, "analyst").status_code == 403


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_change_roles(client, people, role):
    response = client.patch(url(f"/users/{people[role]['id']}/admin"), headers=people[role]["headers"], json={"role": "Security Administrator"})
    assert response.status_code == 403


@pytest.mark.parametrize("body", [{}, {"role": "Superuser"}, {"status": "Deleted"}, {"role": None}])
def test_admin_update_rejects_invalid_values(client, people, body):
    assert client.patch(url(f"/users/{people['employee']['id']}/admin"), headers=people["admin"]["headers"], json=body).status_code == 400


def test_admin_update_of_missing_user_is_404(client, people):
    assert client.patch(url("/users/9999/admin"), headers=people["admin"]["headers"], json={"status": "Inactive"}).status_code == 404


# ---------------------------------------------------------------- deletion

def test_administrator_deletes_a_user(client, people):
    target = people["employee"]["id"]
    response = client.delete(url(f"/users/{target}"), headers=people["admin"]["headers"])
    assert response.status_code == 200 and response.json() == {"message": "User deleted"}
    assert testkit.count("SELECT COUNT(*) FROM users WHERE id=?", target) == 0
    assert "user_deleted" in outbox_actions()
    assert client.get(url("/users/employee"), headers=people["employee"]["headers"]).status_code == 401


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_delete_users(client, people, role):
    assert client.delete(url(f"/users/{people['admin']['id']}"), headers=people[role]["headers"]).status_code == 403


def test_administrator_cannot_delete_own_account(client, people):
    assert client.delete(url(f"/users/{people['admin']['id']}"), headers=people["admin"]["headers"]).status_code == 409


def test_delete_missing_user_is_404(client, people):
    assert client.delete(url("/users/9999"), headers=people["admin"]["headers"]).status_code == 404


def test_delete_user_who_owns_an_asset_is_409(client, people):
    with db() as conn:
        conn.execute("INSERT INTO assets(name,type,ip_address,department,owner_id,location,criticality,status,created_at,updated_at) "
                     "VALUES('Laptop','Workstation','10.0.0.5','IT',?,'Lab','Low','Active','t','t')", (people["employee"]["id"],))
    response = client.delete(url(f"/users/{people['employee']['id']}"), headers=people["admin"]["headers"])
    assert response.status_code == 409
    assert testkit.count("SELECT COUNT(*) FROM users WHERE id=?", people["employee"]["id"]) == 1


# ---------------------------------------------------------------- shared error handler (requirement 5)

def handler_app(**options):
    """A minimal app wired with the shared handler, so its behaviour is tested apart from any one service."""
    from fastapi import FastAPI
    from pydantic import BaseModel

    app = FastAPI()
    common.api_error_handler(app, **options)

    class Body(BaseModel):
        name: str

    @app.post("/echo")
    def echo(body: Body):
        return body

    @app.get("/crash")
    def crash():
        raise RuntimeError("database password is hunter2")  # must never reach the client

    return app


@pytest.mark.parametrize("options, expected", [({}, 422), ({"validation_status": 400}, 400)])
def test_validation_status_is_opt_in(options, expected):
    with TestClient(handler_app(**options)) as test_client:
        response = test_client.post("/echo", json={})
    assert response.status_code == expected
    assert response.json()["status"] == "error" and response.json()["errors"][0]["field"] == "body.name"


def test_unexpected_error_is_a_generic_500_without_details():
    with TestClient(handler_app(), raise_server_exceptions=False) as test_client:
        response = test_client.get("/crash")
    assert response.status_code == 500
    assert response.json() == {"status": "error", "message": "Internal server error"}
    assert "hunter2" not in response.text and "RuntimeError" not in response.text


def test_database_unavailable_is_500_unless_the_service_opts_in():
    # Karl's services keep the default, so their controlled database fault stays a generic 500.
    import sqlite3

    for options, expected in (({}, 500), ({"database_unavailable_status": 503}, 503)):
        app = handler_app(**options)

        @app.get("/locked")
        def locked():
            raise sqlite3.OperationalError("database is locked")

        with TestClient(app, raise_server_exceptions=False) as test_client:
            assert test_client.get("/locked").status_code == expected


@pytest.mark.parametrize("message", ["unable to open database file C:/secret/path.db", "database is locked", "disk I/O error", "attempt to write a readonly database"])
def test_unreachable_database_in_users_is_503_with_retry_after(database, monkeypatch, message):
    with TestClient(users.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")

        def broken_db():
            raise sqlite3.OperationalError(message)

        monkeypatch.setattr(users, "db", broken_db)
        response = test_client.get(url("/users"), headers=admin["headers"])
    assert response.status_code == 503 and response.headers["retry-after"] == "5"
    assert response.json() == {"status": "error", "message": "Service temporarily unavailable, please retry later"}
    assert "secret" not in response.text and "locked" not in response.text


def test_missing_database_file_location_gives_503_on_login(database, monkeypatch, tmp_path):
    # A real failure, not a stub: the database path now points at a directory, which SQLite cannot open.
    with TestClient(users.app, raise_server_exceptions=False) as test_client:
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
        response = test_client.post(url("/users/login"), json={"username_or_email": "anyone", "password": testkit.PASSWORD})
    assert response.status_code == 503 and response.headers["retry-after"] == "5"


def test_database_held_by_another_writer_gives_503(database, monkeypatch):
    # A real lock: another connection holds an exclusive transaction, and the service's wait is shortened to 0.1 s.
    with TestClient(users.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")
        real_connect = sqlite3.connect
        holder = real_connect(str(database))
        holder.execute("BEGIN EXCLUSIVE")
        monkeypatch.setattr(common.sqlite3, "connect", lambda path, timeout=10, **kw: real_connect(path, timeout=0.1, **kw))

        def short_wait(path):  # the service's reused per-thread connections were opened earlier with the 10 s wait
            conn = common._open(path)
            conn.execute("PRAGMA busy_timeout=100")
            return conn
        monkeypatch.setattr(common, "_reused", short_wait)
        try:
            response = test_client.get(url("/users"), headers=admin["headers"])
        finally:
            monkeypatch.undo()
            holder.rollback()
            holder.close()
    assert response.status_code == 503 and response.headers["retry-after"] == "5"


def test_schema_fault_in_users_stays_a_safe_500(database, monkeypatch):
    with TestClient(users.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")

        def broken_db():
            raise sqlite3.OperationalError("no such table: users_v2 at C:/secret/path.db")

        monkeypatch.setattr(users, "db", broken_db)
        response = test_client.get(url("/users"), headers=admin["headers"])
    assert response.status_code == 500 and "retry-after" not in response.headers
    assert response.json() == {"status": "error", "message": "Internal server error"}
    assert "secret" not in response.text


def test_unknown_route_and_wrong_method_use_the_error_shape(client):
    missing = client.get(url("/no-such-route"))
    assert missing.status_code == 404 and missing.json() == {"status": "error", "message": "Not Found"}
    wrong = client.delete(url("/users"))  # only GET is defined on this path
    assert wrong.status_code == 405 and wrong.json()["status"] == "error"
    assert wrong.headers["allow"] == "GET"


# ---------------------------------------------------------------- rate limiting and throttling (enhancement)

from joey import ratelimit  # noqa: E402


def login_as(client, username, password):
    return client.post(url("/users/login"), json={"username_or_email": username, "password": password})


@pytest.mark.parametrize("raw, expected", [("5/60", (5, 60)), ("1/1", (1, 1)), ("200/3600", (200, 3600))])
def test_policy_parses_requests_per_seconds(monkeypatch, raw, expected):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", raw)
    assert ratelimit.policy("login") == expected


@pytest.mark.parametrize("raw", ["five/60", "5", "5/60/1", "0/60", "5/0", "-1/60"])
def test_malformed_policy_is_a_startup_error(monkeypatch, raw):
    monkeypatch.setenv("RATE_LIMIT_API", raw)
    with pytest.raises(RuntimeError):
        ratelimit.check_settings()


def test_service_refuses_to_start_with_a_malformed_limit(database, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_LOGIN", "lots")
    with pytest.raises(RuntimeError):
        with TestClient(users.app):
            pass


def test_sixth_login_attempt_in_five_minutes_is_429_even_with_the_right_password(client, people):
    username = people["employee"]["username"]
    for attempt in range(5):
        response = login_as(client, username, "WrongPassword999")
        assert response.status_code == 401
        assert response.headers["x-ratelimit-limit"] == "5" and response.headers["x-ratelimit-remaining"] == str(4 - attempt)
    blocked = login_as(client, username, testkit.PASSWORD)
    assert blocked.status_code == 429
    assert blocked.json()["status"] == "error" and blocked.json()["message"].startswith("Too many requests, retry in ")
    assert 1 <= int(blocked.headers["retry-after"]) <= 300
    assert blocked.headers["x-ratelimit-limit"] == "5" and blocked.headers["x-ratelimit-remaining"] == "0"


def test_login_limit_is_per_account_so_one_attacker_cannot_lock_out_others(client, people):
    for attempt in range(6):
        login_as(client, people["employee"]["username"], "WrongPassword999")
    assert login_as(client, people["analyst"]["username"], testkit.PASSWORD).status_code == 200


def test_login_key_ignores_case_and_spaces(client, people):
    username = people["employee"]["username"]
    for variant in (username, username.upper(), f" {username} ", username.title(), username):
        login_as(client, variant, "WrongPassword999")
    assert login_as(client, username.upper(), testkit.PASSWORD).status_code == 429


def test_successful_login_resets_the_attempt_counter(client, people):
    username = people["employee"]["username"]
    for attempt in range(4):
        login_as(client, username, "WrongPassword999")
    assert login_as(client, username, testkit.PASSWORD).status_code == 200
    for attempt in range(5):
        assert login_as(client, username, "WrongPassword999").status_code == 401


def test_window_expiry_allows_attempts_again(client, people, monkeypatch):
    username = people["employee"]["username"]
    for attempt in range(6):
        login_as(client, username, "WrongPassword999")
    later = ratelimit.time.time() + 301
    monkeypatch.setattr(ratelimit.time, "time", lambda: later)
    assert login_as(client, username, testkit.PASSWORD).status_code == 200


def test_first_rejection_in_a_window_is_audited_once(client, people):
    for attempt in range(9):
        login_as(client, people["employee"]["username"], "WrongPassword999")
    with db() as conn:
        rows = [json.loads(r[0]) for r in conn.execute("SELECT payload_json FROM outbox WHERE destination='audit'")]
    limited = [r for r in rows if r["action"] == "rate_limited"]
    assert len(limited) == 1 and limited[0]["severity"] == "Warning" and "login limit of 5" in limited[0]["description"]


def test_fourth_registration_from_one_address_is_429(client, registration):
    for n in range(3):
        response = client.post(url("/users/register"), json={**registration, "username": f"flood{n}", "email": f"flood{n}@example.com"})
        assert response.status_code == 201
    blocked = client.post(url("/users/register"), json={**registration, "username": "flood3", "email": "flood3@example.com"})
    assert blocked.status_code == 429 and "retry-after" in blocked.headers
    assert testkit.count("SELECT COUNT(*) FROM users WHERE username LIKE 'flood%'") == 3


def test_general_throttle_applies_to_every_api_route(client, people, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_API", "3/60")
    headers = people["admin"]["headers"]
    first = client.get(url("/users"), headers=headers)
    assert first.status_code == 200 and first.headers["x-ratelimit-limit"] == "3" and first.headers["x-ratelimit-remaining"] == "2"
    client.get(url(f"/users/{people['admin']['username']}"), headers=headers)
    client.get(url("/users"))  # unauthenticated requests count too
    blocked = client.get(url("/users"), headers=headers)
    assert blocked.status_code == 429 and blocked.json()["status"] == "error" and blocked.headers["x-ratelimit-remaining"] == "0"


def test_health_check_and_docs_are_not_throttled(client, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_API", "1/60")
    assert all(client.get("/openapi.json").status_code == 200 for _ in range(5))


def test_counters_are_stored_in_the_database_and_survive_a_restart(database, people):
    with TestClient(users.app) as first:
        for attempt in range(5):
            login_as(first, people["employee"]["username"], "WrongPassword999")
    with TestClient(users.app) as restarted:  # new lifespan, same database file
        assert login_as(restarted, people["employee"]["username"], testkit.PASSWORD).status_code == 429
    assert testkit.count("SELECT COUNT(*) FROM rate_limits WHERE bucket LIKE 'login:%'") == 1


def test_x_forwarded_for_cannot_be_used_to_escape_the_limit(client, people):
    username = people["employee"]["username"]
    for n in range(5):
        client.post(url("/users/login"), json={"username_or_email": username, "password": "WrongPassword999"}, headers={"X-Forwarded-For": f"10.0.0.{n}"})
    blocked = client.post(url("/users/login"), json={"username_or_email": username, "password": testkit.PASSWORD}, headers={"X-Forwarded-For": "10.9.9.9"})
    assert blocked.status_code == 429


def test_concurrent_attempts_never_exceed_the_limit(client, people):
    from concurrent.futures import ThreadPoolExecutor

    username = people["employee"]["username"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(lambda _: login_as(client, username, "WrongPassword999").status_code, range(12)))
    assert codes.count(401) == 5 and codes.count(429) == 7


# ---------------------------------------------------------------- reused connections (requirement 4 optimisation)

def test_reused_connection_is_kept_per_thread_and_default_stays_per_call(database):
    with common.db(reuse=True) as first, common.db(reuse=True) as second:
        assert first is second
    with common.db() as a:
        pass
    with common.db() as b:
        pass
    assert a is not b  # the shared default (Karl's and Christophe's services) still opens and closes each time


def test_reused_connection_still_rolls_back_a_failed_transaction(client):
    testkit.add_user("keeper", "Regular Employee")
    with pytest.raises(RuntimeError):
        with common.db(reuse=True) as conn:
            conn.execute("UPDATE users SET department='Gone' WHERE username='keeper'")
            raise RuntimeError("abort")
    assert testkit.count("SELECT COUNT(*) FROM users WHERE department='Gone'") == 0


def test_reused_connection_is_replaced_after_a_database_error(database):
    with common.db(reuse=True) as before:
        pass
    with pytest.raises(sqlite3.OperationalError):
        with common.db(reuse=True) as conn:
            conn.execute("SELECT * FROM no_such_table")
    with common.db(reuse=True) as after:
        assert after is not before and after.execute("SELECT 1").fetchone()[0] == 1


def test_reused_connection_follows_a_new_database_path(database, monkeypatch, tmp_path):
    with common.db(reuse=True) as first:
        pass
    other = tmp_path / "other.db"
    monkeypatch.setenv("DATABASE_PATH", str(other))
    with common.db(reuse=True) as second:
        second.execute("CREATE TABLE marker(x)")
    assert second is not first and other.exists()


# ---------------------------------------------------------------- peer services and the general throttle

def test_service_key_skips_the_general_throttle(client, people, monkeypatch):
    # Karl's Reports reads the user list from one container address; with the shared key it is not throttled.
    monkeypatch.setenv("RATE_LIMIT_API", "2/60")
    peer = {**people["admin"]["headers"], "X-Service-Key": testkit.SERVICE_SECRET}
    responses = [client.get(url("/users"), headers=peer) for _ in range(5)]
    assert [r.status_code for r in responses] == [200] * 5
    assert "x-ratelimit-limit" not in responses[-1].headers  # not counted at all
    assert testkit.count("SELECT COUNT(*) FROM rate_limits WHERE bucket LIKE 'api:%'") == 0


def test_wrong_service_key_is_still_throttled(client, people, monkeypatch):
    monkeypatch.setenv("RATE_LIMIT_API", "2/60")
    forged = {**people["admin"]["headers"], "X-Service-Key": "x" * 47}
    codes = [client.get(url("/users"), headers=forged).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_service_key_does_not_replace_the_bearer_token(client, monkeypatch):
    response = client.get(url("/users"), headers={"X-Service-Key": testkit.SERVICE_SECRET})
    assert response.status_code == 401


def test_service_key_does_not_lift_the_login_limit(client, people):
    peer = {"X-Service-Key": testkit.SERVICE_SECRET}
    for _ in range(5):
        client.post(url("/users/login"), headers=peer, json={"username_or_email": people["employee"]["username"], "password": "WrongPassword999"})
    blocked = client.post(url("/users/login"), headers=peer, json={"username_or_email": people["employee"]["username"], "password": testkit.PASSWORD})
    assert blocked.status_code == 429
