"""Karl Khouri | Security Playbook and Response Automation | Sprint II pytest suite.

Unit tests check the request models, assignee rules and execution-state calculation directly; API tests drive
the FastAPI app against a disposable database for the response workflow, permissions, error codes and history.
"""
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import testkit
from joey.common import db
from karl import playbooks
from karl.common import PREFIX, init_db

UTC = timezone.utc


def url(path):
    return f"{PREFIX}{path}"


# ---------------------------------------------------------------- unit tests: models and rules

@pytest.mark.parametrize("fields", [
    {"description": "Warn staff"},                                # step number is required for a new action
    {"description": "Warn staff", "step_order": 0},               # numbering starts at 1
    {"description": "", "step_order": 1},
    {"description": "Warn staff", "step_order": 1, "title": "x" * 201},
    {"description": "Warn staff", "step_order": 1, "status": "Completed"},  # unknown fields are rejected
])
def test_action_model_rejects_invalid_bodies(fields):
    with pytest.raises(ValidationError):
        playbooks.ActionCreate(**fields)


def test_action_model_defaults_are_optional():
    action = playbooks.ActionCreate(description="Warn staff", step_order=1)
    assert action.title is None and action.assigned_to is None


def test_playbook_model_limits_steps_to_fifty():
    step = {"description": "d"}
    assert len(playbooks.PlaybookCreate(name="n", description="d", category="Other", severity="Low", steps=[step] * 50).steps) == 50
    with pytest.raises(ValidationError):
        playbooks.PlaybookCreate(name="n", description="d", category="Other", severity="Low", steps=[step] * 51)


def test_status_model_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        playbooks.StatusUpdate(status="In Progress", completed_by=1)


@pytest.mark.parametrize("current, allowed", [("Pending", "In Progress"), ("In Progress", "Completed"), ("Completed", None)])
def test_status_moves_only_forward(current, allowed):
    assert playbooks.NEXT_STATUS.get(current) == allowed


def test_check_assignee_accepts_only_active_analysts_and_administrators(people):
    suspended = testkit.add_user("suspended", "Security Analyst", status="Suspended")
    with db() as conn:
        playbooks.check_assignee(conn, people["analyst"]["id"])
        playbooks.check_assignee(conn, people["admin"]["id"])
        for user_id in (people["employee"]["id"], people["auditor"]["id"], suspended["id"], 999999):
            with pytest.raises(HTTPException) as caught:
                playbooks.check_assignee(conn, user_id)
            assert caught.value.status_code == 400


def test_playbook_detail_reports_execution_state(client, people, playbook, change):
    first, second = (a["id"] for a in playbook["actions"])
    analyst = people["analyst"]

    def state():
        with db() as conn:
            return playbooks.playbook_detail(conn, playbook["id"])
    assert (state()["execution_status"], state()["completed_steps"]) == ("Not Started", 0)
    change(first, analyst, status="In Progress")
    assert state()["execution_status"] == "In Progress"
    change(first, analyst, status="Completed")
    change(second, analyst, status="In Progress")
    change(second, analyst, status="Completed")
    assert (state()["execution_status"], state()["completed_steps"], state()["total_steps"]) == ("Completed", 2, 2)
    with db() as conn, pytest.raises(HTTPException) as caught:
        playbooks.playbook_detail(conn, 999999)
    assert caught.value.status_code == 404


# ---------------------------------------------------------------- creating playbooks

@pytest.mark.parametrize("role, expected", [("admin", 201), ("analyst", 403), ("auditor", 403), ("employee", 403)])
def test_only_administrators_create_playbooks(client, people, body, role, expected):
    assert client.post(url("/playbooks"), json=body, headers=people[role]["headers"]).status_code == expected


def test_creation_requires_a_token(client, body):
    assert client.post(url("/playbooks"), json=body).status_code == 401


def test_creator_steps_and_timestamps_come_from_the_server(client, people, playbook):
    assert playbook["created_by"] == people["admin"]["id"] and playbook["created_at"] == playbook["updated_at"]
    assert [a["step_order"] for a in playbook["actions"]] == [1, 2] and playbook["execution_status"] == "Not Started"
    assert all(a["status"] == "Pending" for a in playbook["actions"])


@pytest.mark.parametrize("change, expected", [
    ({"category": "Weather"}, 400),
    ({"severity": "Huge"}, 400),
    ({"name": ""}, 400),  # Pydantic validation
    ({"steps": [{"description": "d", "step_order": 2}]}, 400),                              # gap: must start at 1
    ({"steps": [{"description": "a", "step_order": 1}, {"description": "b", "step_order": 1}]}, 400),  # duplicate number
    ({"steps": [{"description": "d", "assigned_to": 999999}]}, 400),                        # unknown assignee
    ({"steps": [{"description": "d"}] * 51}, 400),  # Pydantic validation
    ({"created_by": 1}, 400),  # Pydantic validation
])
def test_invalid_playbooks_are_rejected_and_nothing_is_stored(client, people, body, change, expected):
    response = client.post(url("/playbooks"), json={**body, **change}, headers=people["admin"]["headers"])
    assert response.status_code == expected and response.json()["status"] == "error"
    assert testkit.count("SELECT COUNT(*) FROM playbooks") == 0 and testkit.count("SELECT COUNT(*) FROM response_actions") == 0


def test_employee_cannot_be_assigned_at_creation(client, people, body):
    steps = [{"description": "d", "assigned_to": people["employee"]["id"]}]
    assert client.post(url("/playbooks"), json={**body, "steps": steps}, headers=people["admin"]["headers"]).status_code == 400


def test_names_are_unique_ignoring_case(client, people, body, playbook):
    response = client.post(url("/playbooks"), json={**body, "name": "phishing RESPONSE"}, headers=people["admin"]["headers"])
    assert response.status_code == 409 and "already exists" in response.json()["message"]


def test_playbook_without_steps_is_allowed(client, people, body):
    created = client.post(url("/playbooks"), json={**body, "steps": []}, headers=people["admin"]["headers"]).json()
    assert created["total_steps"] == 0 and created["execution_status"] == "Not Started"


# ---------------------------------------------------------------- reading

@pytest.mark.parametrize("role, expected", [("admin", 200), ("analyst", 200), ("auditor", 200), ("employee", 403)])
def test_read_permissions(client, people, playbook, role, expected):
    headers = people[role]["headers"]
    assert client.get(url("/playbooks"), headers=headers).status_code == expected
    assert client.get(url(f"/playbooks/{playbook['id']}"), headers=headers).status_code == expected
    assert client.get(url(f"/playbooks/{playbook['id']}/history"), headers=headers).status_code == expected


@pytest.mark.parametrize("query, count", [("", 1), ("?category=Phishing", 1), ("?category=Malware", 0), ("?severity=High", 1), ("?category=Phishing&severity=Low", 0)])
def test_list_filters(client, people, playbook, query, count):
    assert len(client.get(url(f"/playbooks{query}"), headers=people["auditor"]["headers"]).json()) == count


@pytest.mark.parametrize("path", ["/playbooks/999999", "/playbooks/999999/history"])
def test_missing_playbooks_return_404(client, people, path):
    response = client.get(url(path), headers=people["admin"]["headers"])
    assert response.status_code == 404 and response.json()["message"] == "Playbook not found"


# ---------------------------------------------------------------- adding response actions

@pytest.mark.parametrize("role, expected", [("admin", 201), ("analyst", 201), ("auditor", 403), ("employee", 403)])
def test_add_action_permissions(client, people, playbook, role, expected):
    response = client.post(url(f"/playbooks/{playbook['id']}/actions"), json={"description": "Warn staff", "step_order": 3}, headers=people[role]["headers"])
    assert response.status_code == expected


@pytest.mark.parametrize("order, expected", [(2, 409), (1, 409), (4, 400), (3, 201)])
def test_actions_must_use_the_next_step_number(client, people, playbook, order, expected):
    response = client.post(url(f"/playbooks/{playbook['id']}/actions"), json={"description": "Warn staff", "step_order": order}, headers=people["analyst"]["headers"])
    assert response.status_code == expected
    if expected != 201:
        assert "next step is 3" in response.json()["message"]


def test_new_action_is_pending_unassigned_and_titled_from_its_description(client, people, playbook):
    description = "Notify every department head about the phishing wave and ask them to brief staff today"  # > 80 characters
    response = client.post(url(f"/playbooks/{playbook['id']}/actions"), json={"description": description, "step_order": 3}, headers=people["analyst"]["headers"])
    action = response.json()
    assert action["status"] == "Pending" and action["assigned_to"] is None and action["title"] == description[:80]
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE destination='notification' AND event_id=?", f"playbook-action-{action['id']}-assigned") == 0


def test_action_for_missing_playbook_returns_404(client, people):
    assert client.post(url("/playbooks/999999/actions"), json={"description": "d", "step_order": 1}, headers=people["admin"]["headers"]).status_code == 404


def test_assigned_steps_queue_one_notification_each(client, people, playbook):
    with db() as conn:
        rows = conn.execute("SELECT event_id, payload_json FROM outbox WHERE destination='notification' ORDER BY id").fetchall()
    assert [r["event_id"] for r in rows] == [f"playbook-action-{a['id']}-assigned" for a in playbook["actions"]]
    payload = json.loads(rows[0]["payload_json"])
    assert payload["user_id"] == people["analyst"]["id"] and payload["severity"] == "High" and "Step 1" in payload["message"]


# ---------------------------------------------------------------- status workflow

def test_steps_run_in_order_without_skipping_or_going_back(client, people, playbook, change):
    first, second = (a["id"] for a in playbook["actions"])
    analyst = people["analyst"]
    blocked = change(second, analyst, status="In Progress")
    assert blocked.status_code == 409 and blocked.json()["message"] == "Step 1 must be completed first"
    assert change(first, analyst, status="Completed").status_code == 409  # cannot skip In Progress
    started = change(first, analyst, status="In Progress").json()
    assert started["status"] == "In Progress" and started["started_at"] is not None
    finished = change(first, analyst, status="Completed").json()
    assert finished["completed_by"] == analyst["id"] and finished["completed_at"] is not None
    assert change(first, analyst, status="In Progress").status_code == 409  # no going back
    assert change(second, people["admin"], status="In Progress").status_code == 200


@pytest.mark.parametrize("role, expected", [("admin", 200), ("analyst", 200), ("auditor", 403), ("employee", 403)])
def test_status_update_permissions(client, people, playbook, change, role, expected):
    assert change(playbook["actions"][0]["id"], people[role], status="In Progress").status_code == expected


@pytest.mark.parametrize("fields, expected", [
    ({}, 400),                                                    # nothing to change
    ({"status": "Done"}, 400),
    ({"note": "only a note"}, 400),
    ({"assigned_to": "x"}, 400),  # Pydantic validation
    ({"status": "In Progress", "completion_date": "2026-10-01T00:00:00Z"}, 400),  # date only with Completed
])
def test_invalid_status_requests(client, people, playbook, change, fields, expected):
    assert change(playbook["actions"][0]["id"], people["admin"], **fields).status_code == expected


def test_missing_action_returns_404(client, people, change):
    assert change(999999, people["admin"], status="In Progress").status_code == 404


def test_unassigned_action_cannot_change_status(client, people, playbook, change):
    action = client.post(url(f"/playbooks/{playbook['id']}/actions"), json={"description": "Warn staff", "step_order": 3}, headers=people["admin"]["headers"]).json()
    for step in playbook["actions"]:
        change(step["id"], people["analyst"], status="In Progress")
        change(step["id"], people["analyst"], status="Completed")
    response = change(action["id"], people["analyst"], status="In Progress")
    assert response.status_code == 409 and "Assign the action" in response.json()["message"]


@pytest.mark.parametrize("offset, expected", [
    (timedelta(days=-1), 400),        # before the step started
    (timedelta(days=1), 400),         # in the future
    (timedelta(minutes=4), 200),      # within the five-minute clock tolerance
    (timedelta(0), 200),
])
def test_completion_date_rules(client, people, playbook, change, offset, expected):
    first = playbook["actions"][0]["id"]
    change(first, people["analyst"], status="In Progress")
    stamp = (datetime.now(UTC) + offset).isoformat()
    response = change(first, people["analyst"], status="Completed", completion_date=stamp)
    assert response.status_code == expected
    if expected == 200:
        assert response.json()["completed_at"] == datetime.fromisoformat(stamp).isoformat()


def test_reassignment_records_history_notification_and_audit(client, people, playbook, change):
    first = playbook["actions"][0]["id"]
    other = testkit.add_user("other", "Security Analyst")
    response = change(first, people["analyst"], assigned_to=other["id"], note="handover")
    assert response.status_code == 200 and response.json()["assigned_to"] == other["id"]
    history = client.get(url(f"/playbooks/{playbook['id']}/history"), headers=people["auditor"]["headers"]).json()
    assert history[-1]["note"] == "Assigned to other" and history[-1]["from_status"] == history[-1]["to_status"] == "Pending"
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE event_id LIKE ?", f"playbook-action-{first}-reassigned-%") == 1
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE destination='audit' AND payload_json LIKE '%response_action_assigned%'") == 1


def test_assignment_rules_on_update(client, people, playbook, change):
    first = playbook["actions"][0]["id"]
    assert change(first, people["admin"], assigned_to=people["employee"]["id"]).status_code == 400
    change(first, people["analyst"], status="In Progress")
    change(first, people["analyst"], status="Completed")
    response = change(first, people["admin"], assigned_to=people["admin"]["id"])
    assert response.status_code == 409 and response.json()["message"] == "A completed action cannot be reassigned"


def test_every_change_is_written_to_history_and_audit_outbox(client, people, playbook, change):
    first = playbook["actions"][0]["id"]
    change(first, people["analyst"], status="In Progress", note="started")
    change(first, people["analyst"], status="Completed")
    history = client.get(url(f"/playbooks/{playbook['id']}/history"), headers=people["admin"]["headers"]).json()
    assert [(h["from_status"], h["to_status"]) for h in history] == [(None, "Pending"), (None, "Pending"), ("Pending", "In Progress"), ("In Progress", "Completed")]
    assert history[2]["note"] == "started" and history[2]["changed_by_label"] == "analyst"
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE destination='audit' AND payload_json LIKE '%response_action_status_changed%'") == 2


# ---------------------------------------------------------------- deletion and IDs

def test_playbook_with_action_in_progress_cannot_be_deleted(client, people, playbook, change):
    change(playbook["actions"][0]["id"], people["analyst"], status="In Progress")
    response = client.delete(url(f"/playbooks/{playbook['id']}"), headers=people["admin"]["headers"])
    assert response.status_code == 409 and response.json()["message"] == "Playbook has an action in progress"


@pytest.mark.parametrize("role", ["analyst", "auditor", "employee"])
def test_only_administrators_delete(client, people, playbook, role):
    assert client.delete(url(f"/playbooks/{playbook['id']}"), headers=people[role]["headers"]).status_code == 403


def test_deletion_removes_actions_but_keeps_history(client, people, playbook):
    admin = people["admin"]["headers"]
    assert client.delete(url(f"/playbooks/{playbook['id']}"), headers=admin).status_code == 200
    assert client.get(url(f"/playbooks/{playbook['id']}"), headers=admin).status_code == 404
    assert client.delete(url(f"/playbooks/{playbook['id']}"), headers=admin).status_code == 404
    assert testkit.count("SELECT COUNT(*) FROM response_actions") == 0
    history = client.get(url(f"/playbooks/{playbook['id']}/history"), headers=admin).json()
    assert len(history) == 2 and all(h["action_id"] is None and h["original_playbook_id"] == playbook["id"] for h in history)


def test_deleted_ids_are_never_reused(client, people, body, playbook):
    admin = people["admin"]["headers"]
    client.delete(url(f"/playbooks/{playbook['id']}"), headers=admin)
    second = client.post(url("/playbooks"), json={**body, "name": "Second"}, headers=admin)
    assert second.status_code == 201, second.text  # reused action IDs once collided with queued notification IDs (HTTP 500)
    assert second.json()["id"] > playbook["id"] and second.json()["actions"][0]["id"] > playbook["actions"][-1]["id"]


def test_user_referenced_by_a_playbook_cannot_be_deleted(client, people, playbook):
    with db() as conn, pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        conn.execute("DELETE FROM users WHERE id=?", (people["analyst"]["id"],))


# ---------------------------------------------------------------- schema migration (karl/common.py)

def test_older_database_is_upgraded_without_losing_rows(tmp_path, monkeypatch):
    testkit.configure(monkeypatch, tmp_path)
    from joey.common import init_db as users_init
    users_init()
    schema = (Path(playbooks.__file__).parent / "schema.sql").read_text(encoding="utf-8")
    old = schema.replace(" AUTOINCREMENT", "").replace(" assigned_to INTEGER REFERENCES", " assigned_to INTEGER NOT NULL REFERENCES")
    with db() as conn:
        conn.executescript(old)
        conn.execute("INSERT INTO users(id,full_name,username,email,password_hash,department,role,status,created_at) VALUES(1,'A','a','a@example.test','h','IT','Security Administrator','Active','now')")
        conn.execute("INSERT INTO playbooks(id,name,description,category,severity,created_by,created_at,updated_at) VALUES(2,'P','d','Other','Low',1,'now','now')")
        conn.execute("INSERT INTO action_history(original_action_id,original_playbook_id,to_status,changed_by_label,changed_at) VALUES(7,5,'Pending','a','now')")
        conn.execute("INSERT INTO outbox(event_id,destination,payload_json,created_at) VALUES('playbook-action-9-assigned','notification','{}','now')")
    init_db()
    init_db()  # running twice is harmless
    with db() as conn:
        assert all("AUTOINCREMENT" in conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,)).fetchone()[0] for t in ("audit_logs", "playbooks", "response_actions"))
        assert conn.execute("SELECT name FROM playbooks WHERE id=2").fetchone()[0] == "P"
        sequence = dict(conn.execute("SELECT name, seq FROM sqlite_sequence").fetchall())
    assert sequence["playbooks"] == 5 and sequence["response_actions"] == 9  # IDs still referenced elsewhere are skipped


# ---------------------------------------------------------------- incomplete-workflow alerts (Sprint II enhancement)

import threading  # noqa: E402

import httpx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from joey import notifications  # noqa: E402
from joey.outbox import deliver_pending as real_deliver_pending  # noqa: E402  (captured before testkit switches it off)


def created_at(action_id):
    with db() as conn:
        return datetime.fromisoformat(conn.execute("SELECT created_at FROM response_actions WHERE id=?", (action_id,)).fetchone()[0])


def scan_after(action_id, minutes):
    """Run the check as if `minutes` had passed since the action was created (threshold: 1440 minutes by default)."""
    return playbooks.scan_overdue_actions(created_at(action_id) + timedelta(minutes=minutes))


def overdue_notifications():
    with db() as conn:
        rows = conn.execute("SELECT payload_json FROM outbox WHERE destination='notification' AND event_id LIKE '%-overdue-%' ORDER BY id")
        return [json.loads(r[0]) for r in rows]


def test_action_within_the_threshold_is_not_alerted(playbook):
    summary = scan_after(playbook["actions"][0]["id"], 1439)
    assert summary["pending"] == 2 and summary["overdue"] == 0 and summary["alerted"] == [] and overdue_notifications() == []


def test_overdue_pending_actions_notify_the_assignee(playbook, people):
    summary = scan_after(playbook["actions"][1]["id"], 1441)
    analyst = people["analyst"]["id"]
    alerted = [(a["step_order"], a["user_id"], a["recipient"]) for a in summary["alerted"]]
    assert summary["overdue"] == 2 and alerted == [(1, analyst, "assignee"), (2, analyst, "assignee")]
    first = overdue_notifications()[0]
    assert first["user_id"] == analyst and first["title"] == "Response action overdue"
    assert first["type"] == "Security Alert" and first["severity"] == "High"
    assert "Step 1 of playbook 'Phishing response' (Block sender) has been Pending for 1d 0h 1m" in first["message"]
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE destination='audit' AND payload_json LIKE '%response_action_overdue%'") == 2


def test_repeated_scans_do_not_alert_twice(playbook):
    first_action = playbook["actions"][0]["id"]
    scan_after(first_action, 1441)
    for minutes in (1442, 3000, 10000):
        summary = scan_after(first_action, minutes)
        assert summary["overdue"] == 2 and summary["alerted"] == [] and summary["already_alerted"] == 2
    assert len(overdue_notifications()) == 2 and testkit.count("SELECT COUNT(*) FROM action_alerts") == 2


def test_overlapping_scans_alert_once(playbook):
    at = created_at(playbook["actions"][1]["id"]) + timedelta(minutes=1441)
    start, results = threading.Barrier(4), []

    def scan():
        start.wait()
        results.append(playbooks.scan_overdue_actions(at))

    workers = [threading.Thread(target=scan) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert sum(len(r["alerted"]) for r in results) == 2 and len(overdue_notifications()) == 2


def test_unassigned_action_alerts_the_playbook_creator(client, people, body):
    body = {**body, "steps": [{"title": "Triage", "description": "Decide the owner"}]}
    created = client.post(url("/playbooks"), json=body, headers=people["admin"]["headers"]).json()
    alert = scan_after(created["actions"][0]["id"], 1441)["alerted"][0]
    assert (alert["user_id"], alert["recipient"]) == (people["admin"]["id"], "playbook creator")
    assert "It has no assignee; you created this playbook." in overdue_notifications()[0]["message"]


def test_reassignment_alerts_the_new_assignee_once(playbook, people, change):
    first = playbook["actions"][0]["id"]
    scan_after(first, 1441)
    other = testkit.add_user("analyst2", "Security Analyst")
    assert change(first, people["admin"], assigned_to=other["id"]).status_code == 200
    summary = scan_after(first, 1500)
    assert [(a["action_id"], a["user_id"]) for a in summary["alerted"]] == [(first, other["id"])]
    assert summary["already_alerted"] == 1  # step 2, still with the first analyst
    assert scan_after(first, 1600)["alerted"] == []


def test_started_and_completed_actions_are_not_alerted(playbook, people, change):
    first, second = (a["id"] for a in playbook["actions"])
    change(first, people["analyst"], status="In Progress")
    assert [a["action_id"] for a in scan_after(second, 1441)["alerted"]] == [second]  # only the step still Pending
    change(first, people["analyst"], status="Completed")
    change(second, people["analyst"], status="In Progress")
    summary = scan_after(second, 5000)
    assert summary["pending"] == 0 and summary["alerted"] == []


def test_alert_reaches_the_notifications_service_once_even_when_redelivered(playbook, people, monkeypatch):
    monkeypatch.setenv("NOTIFICATION_SERVICE_URL", "http://notifications.test")
    with TestClient(notifications.app) as notify:
        def post(target, json, headers, timeout):
            if "notifications.test" in target:
                return notify.post(target.replace("http://notifications.test", ""), json=json, headers=headers)
            return httpx.Response(503, request=httpx.Request("POST", target))
        monkeypatch.setattr("joey.outbox.httpx.post", post)
        scan_after(playbook["actions"][0]["id"], 1441)
        real_deliver_pending()
        with db() as conn:  # the reply was lost, so the outbox sends the same events again
            conn.execute("UPDATE outbox SET delivered_at=NULL WHERE event_id LIKE '%-overdue-%'")
        real_deliver_pending()
        with db() as conn:
            stored = conn.execute("SELECT event_id FROM notifications WHERE title='Response action overdue'").fetchall()
    assert sorted(r[0] for r in stored) == sorted(e["event_id"] for e in overdue_notifications())
    assert len(stored) == 2
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE event_id LIKE '%-overdue-%' AND delivered_at IS NULL") == 0


def test_scan_endpoint_and_alert_list(client, people, playbook):
    with db() as conn:
        backdated = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
        conn.execute("UPDATE response_actions SET created_at=? WHERE id=?", (backdated, playbook["actions"][0]["id"]))
    first = client.post(url("/actions/alerts/scan"), headers=people["admin"]["headers"]).json()
    again = client.post(url("/actions/alerts/scan"), headers=people["admin"]["headers"]).json()
    assert (first["threshold_minutes"], first["overdue"], len(first["alerted"])) == (1440, 1, 1)
    assert (again["overdue"], again["alerted"], again["already_alerted"]) == (1, [], 1)
    rows = client.get(url("/actions/alerts"), headers=people["auditor"]["headers"]).json()
    assert len(rows) == 1 and rows[0]["original_action_id"] == playbook["actions"][0]["id"] and rows[0]["current_status"] == "Pending"
    assert client.get(url(f"/actions/alerts?user_id={people['admin']['id']}"), headers=people["admin"]["headers"]).json() == []


@pytest.mark.parametrize("role, expected", [("admin", 200), ("analyst", 403), ("auditor", 403), ("employee", 403)])
def test_only_administrators_trigger_a_scan(client, people, role, expected):
    assert client.post(url("/actions/alerts/scan"), headers=people[role]["headers"]).status_code == expected


@pytest.mark.parametrize("role, expected", [("admin", 200), ("analyst", 200), ("auditor", 200), ("employee", 403)])
def test_alert_list_access(client, people, role, expected):
    assert client.get(url("/actions/alerts"), headers=people[role]["headers"]).status_code == expected


def test_alert_endpoints_require_a_token(client):
    assert client.get(url("/actions/alerts")).status_code == 401
    assert client.post(url("/actions/alerts/scan")).status_code == 401


def test_alert_history_survives_playbook_deletion(client, people, playbook):
    scan_after(playbook["actions"][0]["id"], 1441)
    assert client.delete(url(f"/playbooks/{playbook['id']}"), headers=people["admin"]["headers"]).status_code == 200
    rows = client.get(url("/actions/alerts"), headers=people["admin"]["headers"]).json()
    assert len(rows) == 2 and {r["action_id"] for r in rows} == {None} and {r["current_status"] for r in rows} == {None}


def test_threshold_is_configurable(playbook, monkeypatch):
    monkeypatch.setenv("PLAYBOOK_ALERT_PENDING_MINUTES", "30")
    first = playbook["actions"][0]["id"]
    assert scan_after(first, 29)["alerted"] == []
    summary = scan_after(first, 31)
    assert summary["threshold_minutes"] == 30 and len(summary["alerted"]) == 2
    assert "over the 30-minute limit" in overdue_notifications()[0]["message"]


def test_background_check_runs_on_its_own(people, body, monkeypatch):
    monkeypatch.setenv("PLAYBOOK_ALERT_PENDING_MINUTES", "0.001")  # 60 ms
    monkeypatch.setenv("PLAYBOOK_ALERT_INTERVAL_SECONDS", "0.05")
    with TestClient(playbooks.app) as live:  # a second app start, which reads the short interval
        live.post(url("/playbooks"), json=body, headers=people["admin"]["headers"])
        for _ in range(100):
            if testkit.count("SELECT COUNT(*) FROM action_alerts") == 2:
                break
            threading.Event().wait(0.05)
    assert testkit.count("SELECT COUNT(*) FROM action_alerts") == 2


@pytest.mark.parametrize("variable, value", [("PLAYBOOK_ALERT_PENDING_MINUTES", "0"), ("PLAYBOOK_ALERT_PENDING_MINUTES", "soon"),
                                             ("PLAYBOOK_ALERT_INTERVAL_SECONDS", "-1")])
def test_invalid_alert_settings_stop_startup(monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)
    with pytest.raises(RuntimeError):
        playbooks.alert_settings()


# ---------------------------------------------------------------- requirement 5: database unavailable (503) and unexpected error (500)

def test_unreachable_database_returns_503_with_retry_after(people, tmp_path, monkeypatch):
    """Controlled fault: the database path becomes a folder, so SQLite cannot open it. Team rule: a database that cannot
    be reached is temporary, so the answer is 503 with Retry-After, and no internal detail."""
    from fastapi.testclient import TestClient
    with TestClient(playbooks.app, raise_server_exceptions=False) as faulty:
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
        response = faulty.get(url("/playbooks"), headers=people["admin"]["headers"])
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
    with TestClient(playbooks.app, raise_server_exceptions=False) as faulty:
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        conn.execute("ALTER TABLE playbooks RENAME TO playbooks_hidden")
        conn.commit()
        conn.close()
        response = faulty.get(url("/playbooks"), headers=people["admin"]["headers"])
    assert response.status_code == 500
    assert response.json() == {"status": "error", "message": "Internal server error"}
    assert "playbooks" not in response.text and "sqlite" not in response.text.lower() and "Traceback" not in response.text
