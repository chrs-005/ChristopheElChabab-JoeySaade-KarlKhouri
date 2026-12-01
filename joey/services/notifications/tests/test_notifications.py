"""Joey Saade | Notification and Alert Management | Sprint II pytest suite.

Unit tests check the caller-resolution and ownership rules and the request model in isolation. API tests drive
the FastAPI app through TestClient against a disposable database (see conftest.py) to check service-key delivery,
event deduplication, per-user scoping, the role matrix, read acknowledgement, error codes and edge cases.
"""
import json
import sqlite3

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pydantic import ValidationError

import joey_testkit as testkit
from joey import notifications
from joey.common import PREFIX, db


def url(path):
    return f"{PREFIX}{path}"


def audit_actions():
    with db() as conn:
        return [json.loads(row[0])["action"] for row in conn.execute("SELECT payload_json FROM outbox WHERE destination='audit' ORDER BY id")]


# ---------------------------------------------------------------- unit tests

def test_principal_accepts_the_service_key(database):
    with TestClient(notifications.app):
        assert notifications.principal(None, testkit.SERVICE_SECRET) == {"service": True}


def test_principal_with_wrong_service_key_falls_back_to_bearer_and_fails(database):
    with TestClient(notifications.app):
        with pytest.raises(HTTPException) as caught:
            notifications.principal(None, "wrong-key-with-at-least-32-characters-xx")
    assert caught.value.status_code == 401


@pytest.mark.parametrize("role, own, allowed", [
    ("Regular Employee", True, True), ("Regular Employee", False, False),
    ("Security Analyst", True, True), ("Security Analyst", False, False),
    ("Security Administrator", False, True), ("Security Auditor", False, True),
])
def test_scoped_user(role, own, allowed):
    actor = {"id": 1, "role": role}
    if allowed:
        notifications.scoped_user(actor, 1 if own else 2)
    else:
        with pytest.raises(HTTPException) as caught:
            notifications.scoped_user(actor, 1 if own else 2)
        assert caught.value.status_code == 403


@pytest.mark.parametrize("field, value", [("title", ""), ("title", "x" * 201), ("message", ""), ("message", "x" * 2001), ("event_id", "e" * 201)])
def test_model_length_limits(alert, field, value):
    with pytest.raises(ValidationError):
        notifications.NotificationCreate(**{**alert, field: value})


def test_model_accepts_upper_boundaries_and_forbids_extra_fields(alert):
    model = notifications.NotificationCreate(**{**alert, "title": "t" * 200, "message": "m" * 2000, "event_id": "e" * 200})
    assert len(model.message) == 2000
    with pytest.raises(ValidationError):
        notifications.NotificationCreate(**alert, status="Read")


# ---------------------------------------------------------------- creation and deduplication

def test_service_creates_unread_notification(client, service_headers, alert):
    response = client.post(url("/notifications"), headers=service_headers, json=alert)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "Unread" and body["read_at"] is None and body["event_id"] == alert["event_id"]
    assert audit_actions() == ["notification_created"]


def test_same_event_id_is_delivered_once(client, service_headers, alert):
    # Retried deliveries (Users outbox, Karl's playbook overdue alerts) rely on this deduplication.
    first = client.post(url("/notifications"), headers=service_headers, json=alert).json()
    again = client.post(url("/notifications"), headers=service_headers, json={**alert, "title": "Changed on retry"})
    assert again.status_code == 201 and again.json() == first
    assert testkit.count("SELECT COUNT(*) FROM notifications") == 1
    assert audit_actions() == ["notification_created"]


def test_playbook_overdue_alert_format_is_accepted_and_deduplicated(client, service_headers, people):
    alert = {"user_id": people["analyst"]["id"], "title": "Response action overdue", "message": "Step 2 of playbook 3 is overdue",
             "type": "Security Alert", "severity": "Medium", "event_id": f"playbook-action-7-overdue-{people['analyst']['id']}"}
    ids = {client.post(url("/notifications"), headers=service_headers, json=alert).json()["id"] for _ in range(3)}
    assert len(ids) == 1


def test_service_notification_requires_event_id(client, service_headers, alert):
    body = {k: v for k, v in alert.items() if k != "event_id"}
    response = client.post(url("/notifications"), headers=service_headers, json=body)
    assert response.status_code == 400 and response.json()["message"] == "Service notifications require event_id"


def test_administrator_creates_notification_without_event_id(client, people, alert):
    body = {k: v for k, v in alert.items() if k != "event_id"}
    response = client.post(url("/notifications"), headers=people["admin"]["headers"], json=body)
    assert response.status_code == 201 and response.json()["event_id"] is None


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_users_other_than_administrators_cannot_create(client, people, alert, role):
    assert client.post(url("/notifications"), headers=people[role]["headers"], json=alert).status_code == 403


@pytest.mark.parametrize("headers", [{}, {"X-Service-Key": "x" * 40}, {"Authorization": "Bearer forged.token"}])
def test_create_without_valid_credentials_is_401(client, alert, headers):
    assert client.post(url("/notifications"), headers=headers, json=alert).status_code == 401


@pytest.mark.parametrize("change", [{"type": "Spam"}, {"severity": "Urgent"}, {"type": "security alert"}])
def test_invalid_type_or_severity_is_400(client, service_headers, alert, change):
    response = client.post(url("/notifications"), headers=service_headers, json={**alert, **change})
    assert response.status_code == 400 and response.json()["message"] == "Invalid notification type or severity"


@pytest.mark.parametrize("value", notifications.TYPES)
def test_every_documented_type_is_accepted(send, value):
    assert send(type=value, event_id=f"type-{value}")["type"] == value


def test_unknown_recipient_is_400(client, service_headers, alert):
    response = client.post(url("/notifications"), headers=service_headers, json={**alert, "user_id": 4242})
    assert response.status_code == 400 and response.json()["message"] == "Recipient does not exist"


@pytest.mark.parametrize("missing", ["user_id", "title", "message", "type", "severity"])
def test_missing_required_field_is_400(client, service_headers, alert, missing):
    body = {k: v for k, v in alert.items() if k != missing}
    response = client.post(url("/notifications"), headers=service_headers, json=body)
    assert response.status_code == 400 and response.json()["errors"][0]["field"] == f"body.{missing}"


# ---------------------------------------------------------------- per-user listing

def test_user_lists_own_notifications_newest_first(client, people, send):
    first, second = send(event_id="a"), send(event_id="b")
    response = client.get(url(f"/notifications/user/{people['employee']['id']}"), headers=people["employee"]["headers"])
    assert response.status_code == 200 and [n["id"] for n in response.json()] == [second["id"], first["id"]]


def test_user_with_no_notifications_gets_empty_list(client, people):
    response = client.get(url(f"/notifications/user/{people['employee']['id']}"), headers=people["employee"]["headers"])
    assert response.status_code == 200 and response.json() == []


@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 200)])
def test_list_for_employee_role_matrix(client, people, send, role, expected):
    send()
    assert client.get(url(f"/notifications/user/{people['employee']['id']}"), headers=people[role]["headers"]).status_code == expected


def test_list_for_unknown_user_is_404_for_administrator(client, people):
    assert client.get(url("/notifications/user/4242"), headers=people["admin"]["headers"]).status_code == 404


# ---------------------------------------------------------------- search

@pytest.fixture
def mixed(send, people):
    return [
        send(event_id="e1", type="Security Alert", severity="High"),
        send(event_id="e2", type="Threat Alert", severity="Low"),
        send(event_id="a1", user_id=people["analyst"]["id"], type="Security Alert", severity="Critical"),
    ]


@pytest.mark.parametrize("query, count", [("", 3), ("?type=Security Alert", 2), ("?severity=Low", 1), ("?status=Unread", 3), ("?status=Read", 0), ("?type=Security Alert&severity=Low", 0)])
def test_administrator_search_filters(client, people, mixed, query, count):
    response = client.get(url(f"/notifications/search{query}"), headers=people["admin"]["headers"])
    assert response.status_code == 200 and len(response.json()) == count


def test_analyst_search_is_limited_to_own_notifications(client, people, mixed):
    response = client.get(url("/notifications/search"), headers=people["analyst"]["headers"])
    assert [n["event_id"] for n in response.json()] == ["a1"]
    other = client.get(url(f"/notifications/search?user_id={people['employee']['id']}"), headers=people["analyst"]["headers"])
    assert other.status_code == 403


def test_employee_cannot_search(client, people):
    assert client.get(url("/notifications/search"), headers=people["employee"]["headers"]).status_code == 403


def test_search_with_non_numeric_user_id_is_400(client, people):
    assert client.get(url("/notifications/search?user_id=abc"), headers=people["admin"]["headers"]).status_code == 400


# ---------------------------------------------------------------- detail, mark as read, delete

@pytest.mark.parametrize("role, expected", [("employee", 200), ("admin", 200), ("auditor", 200), ("analyst", 403)])
def test_get_notification_role_matrix(client, people, send, role, expected):
    item = send()
    assert client.get(url(f"/notifications/{item['id']}"), headers=people[role]["headers"]).status_code == expected


def test_get_missing_notification_is_404(client, people):
    response = client.get(url("/notifications/9999"), headers=people["employee"]["headers"])
    assert response.status_code == 404 and response.json()["message"] == "Notification not found"


def test_mark_read_sets_timestamp_once(client, people, send):
    item = send()
    first = client.put(url(f"/notifications/{item['id']}/read"), headers=people["employee"]["headers"])
    assert first.status_code == 200 and first.json()["status"] == "Read" and first.json()["read_at"]
    second = client.put(url(f"/notifications/{item['id']}/read"), headers=people["employee"]["headers"])
    assert second.json()["read_at"] == first.json()["read_at"]                 # idempotent
    assert audit_actions().count("notification_read") == 1


@pytest.mark.parametrize("role, expected", [("auditor", 403), ("analyst", 403), ("admin", 200)])
def test_mark_read_permissions(client, people, send, role, expected):
    item = send()
    assert client.put(url(f"/notifications/{item['id']}/read"), headers=people[role]["headers"]).status_code == expected


def test_mark_read_missing_notification_is_404(client, people):
    assert client.put(url("/notifications/9999/read"), headers=people["employee"]["headers"]).status_code == 404


def test_administrator_deletes_notification(client, people, send):
    item = send()
    response = client.delete(url(f"/notifications/{item['id']}"), headers=people["admin"]["headers"])
    assert response.status_code == 200 and response.json() == {"message": "Notification deleted"}
    assert testkit.count("SELECT COUNT(*) FROM notifications") == 0
    assert audit_actions()[-1] == "notification_deleted"


@pytest.mark.parametrize("role", ["employee", "analyst", "auditor"])
def test_only_administrators_delete_notifications(client, people, send, role):
    item = send()
    assert client.delete(url(f"/notifications/{item['id']}"), headers=people[role]["headers"]).status_code == 403


def test_delete_missing_notification_is_404(client, people):
    assert client.delete(url("/notifications/9999"), headers=people["admin"]["headers"]).status_code == 404


def test_recipient_with_notifications_cannot_be_deleted(client, people, send):
    send()
    with db() as conn, pytest.raises(sqlite3.IntegrityError):  # ON DELETE RESTRICT
        conn.execute("DELETE FROM users WHERE id=?", (people["employee"]["id"],))


# ---------------------------------------------------------------- 503 vs 500 (requirement 5)

def test_unreachable_database_gives_503_with_retry_after(database, monkeypatch, tmp_path):
    # A real failure: after startup the database path points at a directory, which SQLite cannot open.
    with TestClient(notifications.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
        response = test_client.get(url("/notifications/search"), headers=admin["headers"])
    assert response.status_code == 503 and response.headers["retry-after"] == "5"
    assert response.json() == {"status": "error", "message": "Service temporarily unavailable, please retry later"}


def test_schema_fault_stays_a_generic_500(database, monkeypatch):
    with TestClient(notifications.app, raise_server_exceptions=False) as test_client:
        admin = testkit.add_user("admin", "Security Administrator")

        def broken_db():
            raise sqlite3.OperationalError("no such column: secret_column")

        monkeypatch.setattr(notifications, "db", broken_db)
        response = test_client.get(url("/notifications/search"), headers=admin["headers"])
    assert response.status_code == 500 and "retry-after" not in response.headers
    assert response.json() == {"status": "error", "message": "Internal server error"} and "secret" not in response.text
