"""Karl Khouri | Security Audit Logging | Sprint II pytest suite.

Unit tests cover the time parsing, secret and validation rules in isolation; API tests drive the FastAPI app
through TestClient against a disposable database (see conftest.py) to check business rules, permissions,
error codes and edge cases.
"""
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import testkit
from joey import outbox
from joey.common import db, queue_audit
from karl import audit_logs
from karl.common import PREFIX, audit_secret, date_range, parse_time, stored_time

REAL_DELIVER = outbox.deliver_pending  # captured before the fixtures replace it
UTC = timezone.utc


def url(path):
    return f"{PREFIX}{path}"


# ---------------------------------------------------------------- unit tests: helpers and validation rules

@pytest.mark.parametrize("value, end_of_day, expected", [
    ("2026-10-01", False, datetime(2026, 10, 1, tzinfo=UTC)),
    ("2026-10-01", True, datetime(2026, 10, 1, 23, 59, 59, 999999, tzinfo=UTC)),  # a bare end date covers the whole day
    ("2026-10-01T12:00:00Z", False, datetime(2026, 10, 1, 12, tzinfo=UTC)),
    ("2026-10-01T15:00:00+03:00", False, datetime(2026, 10, 1, 12, tzinfo=UTC)),  # converted to UTC
    ("2026-10-01T12:00:00", False, datetime(2026, 10, 1, 12, tzinfo=UTC)),  # naive values are treated as UTC
])
def test_parse_time_normalises_to_utc(value, end_of_day, expected):
    assert parse_time(value, "start_date", end_of_day=end_of_day) == expected


@pytest.mark.parametrize("value", ["yesterday", "2026-13-01", "", "01/10/2026", "2026-10-01T25:00:00Z"])
def test_parse_time_rejects_invalid_values(value):
    with pytest.raises(HTTPException) as caught:
        parse_time(value, "start_date")
    assert caught.value.status_code == 400 and "start_date" in caught.value.detail


def test_date_range_accepts_open_ends_and_rejects_reversed_ranges():
    assert date_range(None, None) == (None, None)
    start, end = date_range("2026-10-01", "2026-10-01")  # same day is a valid one-day window
    assert end - start == timedelta(days=1, microseconds=-1)
    with pytest.raises(HTTPException) as caught:
        date_range("2026-10-05", "2026-10-01")
    assert caught.value.status_code == 400


def test_stored_time_is_utc_with_microseconds():
    assert stored_time(datetime(2026, 10, 1, 15, 0, tzinfo=timezone(timedelta(hours=3)))) == "2026-10-01T12:00:00.000000+00:00"


def test_audit_secret_must_be_long_and_distinct(monkeypatch):
    monkeypatch.setenv("AUDIT_SERVICE_AUTH_SECRET", "too-short")
    with pytest.raises(RuntimeError, match="at least 32"):
        audit_secret()
    monkeypatch.setenv("AUDIT_SERVICE_AUTH_SECRET", testkit.SERVICE_SECRET)
    monkeypatch.setenv("SERVICE_AUTH_SECRET", testkit.SERVICE_SECRET)
    with pytest.raises(RuntimeError, match="must differ"):
        audit_secret()  # a notification credential must not be able to write audit records
    monkeypatch.setenv("AUDIT_SERVICE_AUTH_SECRET", testkit.AUDIT_KEY)
    assert audit_secret() == testkit.AUDIT_KEY


@pytest.mark.parametrize("change", [
    {"action": "Bad Action"},            # uppercase and space
    {"action": "x"},                     # below the 2-character minimum
    {"action": "a" * 101},               # above the 100-character maximum
    {"description": ""},
    {"actor_label": "x" * 201},
    {"unexpected": "field"},             # unknown fields are rejected
])
def test_log_model_rejects_invalid_bodies(change):
    with pytest.raises(ValidationError):
        audit_logs.LogCreate(**{"action": "login_failed", **change})


@pytest.mark.parametrize("action", ["ab", "a" * 100, "user.role-changed_2"])
def test_log_model_accepts_action_boundaries(action):
    assert audit_logs.LogCreate(action=action).action == action


# ---------------------------------------------------------------- creating entries

def test_service_event_is_stored_once_per_event_id(client, service_headers, event):
    first = client.post(url("/logs"), json=event, headers=service_headers)
    assert first.status_code == 201 and first.json()["source"] == "service"
    again = client.post(url("/logs"), json=event, headers=service_headers)
    assert again.status_code == 200 and again.json()["id"] == first.json()["id"]  # retry returns the original
    assert testkit.count("SELECT COUNT(*) FROM audit_logs WHERE event_id='evt-1'") == 1


@pytest.mark.parametrize("headers", [
    {},                                                         # no credential at all
    {"X-Service-Key": "wrong-key-with-at-least-32-characters!!"},
    {"X-Service-Key": testkit.SERVICE_SECRET},                  # the notification key is not an audit key
    {"Authorization": "Bearer not-a-token"},
    {"Authorization": "Basic YWRtaW46cGFzcw=="},
])
def test_creation_requires_valid_credentials(client, event, headers):
    response = client.post(url("/logs"), json=event, headers=headers)
    assert response.status_code == 401 and response.json()["status"] == "error"


@pytest.mark.parametrize("change", [
    {"event_id": None},
    {"related_service": None},
    {"severity": "Loud"},
    {"occurred_at": "2999-01-01T00:00:00Z"},
    {"occurred_at": "not-a-date"},
])
def test_service_event_validation(client, service_headers, event, change):
    assert client.post(url("/logs"), json={**event, **change}, headers=service_headers).status_code == 400
    assert testkit.count("SELECT COUNT(*) FROM audit_logs") == 0


@pytest.mark.parametrize("minutes, expected", [(4, 201), (6, 400)])
def test_future_timestamp_tolerance_is_five_minutes(client, service_headers, event, minutes, expected):
    occurred = (datetime.now(UTC) + timedelta(minutes=minutes)).isoformat()
    assert client.post(url("/logs"), json={**event, "occurred_at": occurred}, headers=service_headers).status_code == expected


def test_manual_entry_takes_actor_and_time_from_the_token(client, people):
    before = datetime.now(UTC)
    response = client.post(url("/logs"), json={"action": "manual_note", "description": "Reviewed firewall"}, headers=people["admin"]["headers"])
    assert response.status_code == 201
    body = response.json()
    assert body["actor_user_id"] == people["admin"]["id"] and body["actor_label"] == "admin" and body["source"] == "user"
    assert parse_time(body["occurred_at"], "occurred_at") >= before - timedelta(seconds=1)


@pytest.mark.parametrize("spoof", [{"actor_user_id": 99}, {"actor_label": "someone_else"}, {"occurred_at": "2026-01-01T00:00:00Z"}])
def test_manual_entry_cannot_name_another_actor_or_time(client, people, spoof):
    response = client.post(url("/logs"), json={"action": "manual_note", **spoof}, headers=people["admin"]["headers"])
    assert response.status_code == 400 and "derived" in response.json()["message"]


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_add_manual_entries(client, people, role):
    assert client.post(url("/logs"), json={"action": "manual_note"}, headers=people[role]["headers"]).status_code == 403


def test_event_for_unknown_user_keeps_the_original_id(client, service_headers, event):
    response = client.post(url("/logs"), json={**event, "actor_user_id": 424242, "actor_label": None}, headers=service_headers)
    assert response.status_code == 201
    assert response.json()["actor_user_id"] is None and response.json()["original_actor_user_id"] == 424242


# ---------------------------------------------------------------- reading permissions

READ_MATRIX = [
    # (path template, role, expected status)
    *[("/logs", role, code) for role, code in (("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403))],
    *[("/logs/search?action=login_failed", role, code) for role, code in (("admin", 200), ("auditor", 200), ("analyst", 200), ("employee", 403))],
    *[("/logs/{log}", role, code) for role, code in (("admin", 200), ("auditor", 200), ("analyst", 200), ("employee", 403))],
    *[("/logs/user/{employee}", role, code) for role, code in (("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403))],
    *[("/logs/user/{self}", role, code) for role, code in (("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403))],
]


@pytest.mark.parametrize("template, role, expected", READ_MATRIX)
def test_read_permissions_follow_the_handout(client, people, seeded, template, role, expected):
    path = template.format(log=seeded[0], employee=people["employee"]["id"], self=people[role]["id"])
    response = client.get(url(path), headers=people[role]["headers"])
    assert response.status_code == expected, response.text


@pytest.mark.parametrize("path", ["/logs", "/logs/search", "/logs/1", "/logs/user/1"])
def test_reads_require_a_token(client, path):
    response = client.get(url(path))
    assert response.status_code == 401 and response.json() == {"status": "error", "message": "Missing bearer token"}


def test_denials_are_written_directly_not_through_the_outbox(client, people):
    assert client.get(url("/logs"), headers=people["employee"]["headers"]).status_code == 403
    assert testkit.count("SELECT COUNT(*) FROM audit_logs WHERE action='unauthorized_access' AND original_actor_user_id=?", people["employee"]["id"]) == 1
    assert testkit.count("SELECT COUNT(*) FROM outbox") == 0  # no HTTP loop back into this service


def test_list_is_newest_first(client, people, seeded):
    rows = client.get(url("/logs"), headers=people["auditor"]["headers"]).json()
    assert [r["id"] for r in rows] == list(reversed(seeded))


# ---------------------------------------------------------------- search

@pytest.mark.parametrize("query, expected", [
    ("", {"asset_created", "login_failed", "login_success"}),
    ("?related_service=users", {"login_failed", "login_success"}),
    ("?severity=Warning&related_service=users", {"login_failed"}),
    ("?action=login_success&severity=Warning", set()),          # filters are AND-combined
    ("?subject_id=101", {"asset_created"}),
    ("?actor_user_id=424242", set()),
])
def test_search_filters_are_combined(client, people, seeded, query, expected):
    rows = client.get(url(f"/logs/search{query}"), headers=people["analyst"]["headers"]).json()
    assert {r["action"] for r in rows} == expected


@pytest.mark.parametrize("query, count", [
    ("?end_date=2026-10-02", 2),                                  # bare end date includes that whole day
    ("?start_date=2026-10-02T12:00:00Z", 2),                      # start boundary is inclusive
    ("?start_date=2026-10-02T12:00:01Z", 1),
    ("?start_date=2026-10-01&end_date=2026-10-01", 1),
    ("?start_date=2026-10-04", 0),
])
def test_search_date_boundaries(client, people, seeded, query, count):
    assert len(client.get(url(f"/logs/search{query}"), headers=people["admin"]["headers"]).json()) == count


@pytest.mark.parametrize("query, expected", [
    ("?severity=Loud", 400),
    ("?start_date=yesterday", 400),
    ("?start_date=2026-10-05&end_date=2026-10-01", 400),
    ("?actor_user_id=abc", 400),  # Pydantic validation
])
def test_search_rejects_invalid_filters(client, people, query, expected):
    response = client.get(url(f"/logs/search{query}"), headers=people["admin"]["headers"])
    assert response.status_code == expected and response.json()["status"] == "error"


def test_search_returns_actor_history_after_seeded_events(client, people, seeded):
    rows = client.get(url(f"/logs/search?actor_user_id={people['employee']['id']}"), headers=people["admin"]["headers"]).json()
    assert len(rows) == 3


# ---------------------------------------------------------------- single entries, user history and deletion

def test_missing_and_malformed_ids(client, people):
    assert client.get(url("/logs/999999"), headers=people["admin"]["headers"]).status_code == 404
    assert client.get(url("/logs/abc"), headers=people["admin"]["headers"]).status_code == 400


def test_user_without_activity_gets_an_empty_list(client, people):
    response = client.get(url("/logs/user/999999"), headers=people["auditor"]["headers"])
    assert response.status_code == 200 and response.json() == []


def test_deletion_is_recorded_and_deletion_records_are_permanent(client, people, seeded):
    admin = people["admin"]["headers"]
    assert client.delete(url(f"/logs/{seeded[0]}"), headers=admin).status_code == 200
    assert client.get(url(f"/logs/{seeded[0]}"), headers=admin).status_code == 404
    assert client.delete(url(f"/logs/{seeded[0]}"), headers=admin).status_code == 404
    record = client.get(url("/logs/search?action=audit_log_deleted"), headers=admin).json()
    assert len(record) == 1 and record[0]["subject_id"] == str(seeded[0]) and record[0]["severity"] == "Warning"
    response = client.delete(url(f"/logs/{record[0]['id']}"), headers=admin)
    assert response.status_code == 409 and response.json()["message"] == "Deletion records are permanent"


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_delete(client, people, seeded, role):
    assert client.delete(url(f"/logs/{seeded[0]}"), headers=people[role]["headers"]).status_code == 403
    assert testkit.count("SELECT COUNT(*) FROM audit_logs WHERE id=?", seeded[0]) == 1


def test_deleted_log_ids_are_never_reused(client, people):
    admin = people["admin"]["headers"]
    newest = client.post(url("/logs"), json={"action": "manual_note"}, headers=admin).json()
    client.delete(url(f"/logs/{newest['id']}"), headers=admin)
    following = client.post(url("/logs"), json={"action": "manual_note"}, headers=admin).json()
    assert following["id"] > newest["id"]


def test_entries_are_immutable(client, seeded):
    with db() as conn, pytest.raises(sqlite3.IntegrityError, match="immutable"):
        conn.execute("UPDATE audit_logs SET action='tampered' WHERE id=?", (seeded[0],))


def test_history_survives_user_deletion(client, people, seeded):
    employee = people["employee"]["id"]
    with db() as conn:
        conn.execute("DELETE FROM users WHERE id=?", (employee,))  # foreign key sets actor_user_id to NULL
    rows = client.get(url(f"/logs/user/{employee}"), headers=people["admin"]["headers"]).json()
    assert len(rows) == 3 and all(r["actor_user_id"] is None and r["actor_label"] == "employee" for r in rows)


# ---------------------------------------------------------------- delivery from other services' outbox

def test_outbox_events_are_retried_until_the_audit_service_accepts_them(client, people, monkeypatch):
    with db() as conn:
        queue_audit(conn, "asset_updated", people["admin"]["id"], "admin", related_service="assets", subject_id=5)
    monkeypatch.setenv("AUDIT_SERVICE_URL", "http://audit.test")
    monkeypatch.setattr("joey.outbox.httpx.post", lambda *a, **k: (_ for _ in ()).throw(httpx.ConnectError("audit down")))
    REAL_DELIVER()
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE delivered_at IS NULL AND attempts=1 AND last_error LIKE '%audit down%'") == 1

    def forward(target, json, headers, timeout):
        return client.post(target.replace("http://audit.test", ""), json=json, headers=headers)
    monkeypatch.setattr("joey.outbox.httpx.post", forward)
    REAL_DELIVER()
    REAL_DELIVER()  # already delivered: nothing is sent twice
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE delivered_at IS NOT NULL") == 1
    assert testkit.count("SELECT COUNT(*) FROM audit_logs WHERE action='asset_updated' AND source='service'") == 1


# ---------------------------------------------------------------- read cache (Sprint II enhancement)

def get(client, who, path):
    return client.get(url(path), headers=who["headers"])


def stats():
    return audit_logs.read_cache().stats()


@pytest.mark.parametrize("path", ["/logs", "/logs/search?action=login_failed", "/logs/user/{employee}"])
def test_second_read_is_a_hit_with_identical_body(client, people, seeded, path):
    path = path.format(employee=people["employee"]["id"])
    first, second = get(client, people["admin"], path), get(client, people["auditor"], path)
    assert (first.status_code, first.headers["X-Cache"]) == (200, "MISS")
    assert (second.status_code, second.headers["X-Cache"]) == (200, "HIT")
    assert second.content == first.content and second.headers["content-type"] == "application/json"
    assert (stats()["hits"], stats()["misses"]) == (1, 1)


def test_service_insert_invalidates(client, people, seeded, service_headers, event):
    assert len(get(client, people["admin"], "/logs").json()) == 3
    assert client.post(url("/logs"), json=event, headers=service_headers).status_code == 201
    response = get(client, people["admin"], "/logs")
    assert response.headers["X-Cache"] == "MISS" and len(response.json()) == 4 and stats()["invalidations"] == 1


def test_deletion_invalidates(client, people, seeded):
    get(client, people["admin"], "/logs/search?action=asset_created")
    assert client.delete(url(f"/logs/{seeded[0]}"), headers=people["admin"]["headers"]).status_code == 200
    response = get(client, people["admin"], "/logs/search?action=asset_created")
    assert response.headers["X-Cache"] == "MISS" and response.json() == []


def test_cached_data_never_bypasses_role_checks(client, people, seeded):
    get(client, people["admin"], "/logs")
    get(client, people["admin"], f"/logs/user/{people['employee']['id']}")
    get(client, people["admin"], "/logs/search?action=login_failed")
    assert get(client, people["analyst"], "/logs").status_code == 403
    assert get(client, people["analyst"], f"/logs/user/{people['employee']['id']}").status_code == 403
    assert get(client, people["employee"], "/logs/search?action=login_failed").status_code == 403
    assert client.get(url("/logs")).status_code == 401
    # The three denials were recorded as new entries, so the next read sees them.
    response = get(client, people["admin"], "/logs/search?action=unauthorized_access")
    assert response.headers["X-Cache"] == "MISS" and len(response.json()) == 3


def test_user_deleted_by_another_process_invalidates(client, people, seeded):
    # The Users service deletes users in its own process; the FK then sets actor_user_id to NULL on their entries.
    assert {row["actor_user_id"] for row in get(client, people["admin"], "/logs").json()} == {people["employee"]["id"]}
    with sqlite3.connect(os.environ["DATABASE_PATH"]) as other:
        other.execute("PRAGMA foreign_keys=ON")
        other.execute("DELETE FROM users WHERE id=?", (people["employee"]["id"],))
    response = get(client, people["admin"], "/logs")
    assert response.headers["X-Cache"] == "MISS" and {row["actor_user_id"] for row in response.json()} == {None}


def test_equivalent_searches_share_an_entry_and_different_ones_do_not(client, people, seeded):
    assert get(client, people["admin"], "/logs/search?start_date=2026-10-02").headers["X-Cache"] == "MISS"
    assert get(client, people["analyst"], "/logs/search?start_date=2026-10-02T00:00:00Z").headers["X-Cache"] == "HIT"
    assert get(client, people["admin"], "/logs/search?start_date=2026-10-03").headers["X-Cache"] == "MISS"
    assert get(client, people["admin"], f"/logs/user/{people['employee']['id']}").headers["X-Cache"] == "MISS"


def test_cache_status_endpoint(client, people, seeded):
    get(client, people["admin"], "/logs"); get(client, people["admin"], "/logs")
    body = get(client, people["auditor"], "/logs/cache").json()
    assert body["enabled"] is True and body["entries"] == 1 and body["hits"] == 1 and body["misses"] == 1 and body["hit_ratio"] == 0.5
    assert body["bytes"] == len(get(client, people["admin"], "/logs").content) and body["max_entries"] == 256


@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_cache_status_access(client, people, role, expected):
    assert get(client, people[role], "/logs/cache").status_code == expected


def test_disabled_cache_always_misses(client, people, seeded, monkeypatch):
    monkeypatch.setenv("AUDIT_CACHE_MAX_ENTRIES", "0")
    audit_logs.reset_cache()
    assert [get(client, people["admin"], "/logs").headers["X-Cache"] for _ in range(3)] == ["MISS"] * 3
    assert stats()["enabled"] is False and stats()["entries"] == 0


def test_least_recently_used_entry_is_evicted():
    cache = audit_logs.ReadCache(max_entries=2, max_bytes=1000)
    cache.get("a", ("g", 1)); cache.put("a", ("g", 1), b"A")
    cache.put("b", ("g", 1), b"B")
    assert cache.get("a", ("g", 1)) == b"A"  # "a" is now the most recently used
    cache.put("c", ("g", 1), b"C")
    assert cache.get("b", ("g", 1)) is None and cache.get("a", ("g", 1)) == b"A" and cache.evictions == 1


def test_byte_limit_evicts_and_oversized_bodies_are_not_stored():
    cache = audit_logs.ReadCache(max_entries=10, max_bytes=10)
    cache.get("a", ("g", 1)); cache.put("a", ("g", 1), b"123456")
    cache.put("b", ("g", 1), b"123456")
    assert list(cache.entries) == ["b"] and cache.size == 6
    cache.put("c", ("g", 1), b"x" * 11)
    assert "c" not in cache.entries


def test_response_built_during_a_change_is_not_stored():
    cache = audit_logs.ReadCache(max_entries=10, max_bytes=100)
    cache.get("a", ("g", 1))
    cache.get("b", ("g", 2))  # another request saw a newer version meanwhile
    cache.put("a", ("g", 1), b"old")
    assert cache.get("a", ("g", 2)) is None


def test_another_database_with_the_same_counter_is_a_change():
    cache = audit_logs.ReadCache(max_entries=10, max_bytes=100)
    cache.get("a", ("first", 5)); cache.put("a", ("first", 5), b"old")
    assert cache.get("a", ("second", 5)) is None and cache.invalidations == 1


def test_every_write_bumps_the_version(client, people, seeded):
    def version():
        with db() as conn:
            return conn.execute("SELECT version FROM audit_log_version").fetchone()[0]
    before = version()
    client.delete(url(f"/logs/{seeded[0]}"), headers=people["admin"]["headers"])  # one delete plus one deletion record
    assert version() == before + 2


@pytest.mark.parametrize("variable, value", [("AUDIT_CACHE_MAX_ENTRIES", "-1"), ("AUDIT_CACHE_MAX_ENTRIES", "many"), ("AUDIT_CACHE_MAX_MB", "0")])
def test_invalid_cache_settings_stop_startup(monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)
    with pytest.raises(RuntimeError):
        audit_logs.cache_settings()


def test_replaced_database_with_the_same_counter_is_not_served_from_cache(client, people, seeded, tmp_path, monkeypatch):
    first = get(client, people["admin"], "/logs")
    with db() as conn:
        counter = conn.execute("SELECT version FROM audit_log_version").fetchone()[0]
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "replacement.db"))  # e.g. the volume was recreated
    from karl.common import init_db
    init_db()
    admin = testkit.people()["admin"]
    with db() as conn:
        conn.execute("UPDATE audit_log_version SET version=?", (counter,))  # same counter value, different database
    response = get(client, admin, "/logs")
    assert response.headers["X-Cache"] == "MISS" and response.json() == [] and first.json() != []


# ---------------------------------------------------------------- requirement 5: database unavailable (503) and unexpected error (500)

def test_unreachable_database_returns_503_with_retry_after(people, tmp_path, monkeypatch):
    """Controlled fault: the database path becomes a folder, so SQLite cannot open it. Team rule: a database that cannot
    be reached is temporary, so the answer is 503 with Retry-After, and no internal detail."""
    from fastapi.testclient import TestClient
    with TestClient(audit_logs.app, raise_server_exceptions=False) as faulty:
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
        response = faulty.get(url("/logs"), headers=people["admin"]["headers"])
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
    assert response.json() == {"status": "error", "message": "Service temporarily unavailable, please retry later"}
    assert str(tmp_path) not in response.text and "sqlite" not in response.text.lower() and "Traceback" not in response.text


def test_schema_fault_returns_a_safe_500(people, monkeypatch):
    """Controlled fault that retrying cannot fix: a table the request needs is renamed away, so the answer is a
    generic 500 with no internal detail."""
    import os
    import sqlite3
    from fastapi.testclient import TestClient
    with TestClient(audit_logs.app, raise_server_exceptions=False) as faulty:
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        conn.execute("ALTER TABLE audit_logs RENAME TO audit_logs_hidden")
        conn.commit()
        conn.close()
        response = faulty.get(url("/logs"), headers=people["admin"]["headers"])
    assert response.status_code == 500
    assert response.json() == {"status": "error", "message": "Internal server error"}
    assert "audit_logs" not in response.text and "sqlite" not in response.text.lower() and "Traceback" not in response.text
