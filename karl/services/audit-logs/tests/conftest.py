"""Fixtures for the Security Audit Logging suite (Karl Khouri)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parents[4], HERE.parents[2]):  # repository root (karl, joey) and karl/services (testkit)
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import testkit  # noqa: E402
from karl import audit_logs  # noqa: E402


@pytest.fixture
def database(tmp_path, monkeypatch):
    return testkit.configure(monkeypatch, tmp_path)


@pytest.fixture
def client(database):
    with TestClient(audit_logs.app) as test_client:  # runs the lifespan: secret checks and schema creation
        yield test_client


@pytest.fixture
def people(client):
    return testkit.people()


@pytest.fixture
def service_headers():
    return {"X-Service-Key": testkit.AUDIT_KEY}


@pytest.fixture
def event():
    """A valid peer-service event body; tests copy and change one field at a time."""
    return {"event_id": "evt-1", "actor_label": "ghost", "action": "login_failed", "description": "Bad password",
            "severity": "Warning", "related_service": "users", "subject_id": "ghost"}


@pytest.fixture
def seeded(client, people, service_headers):
    """Three events by the employee on 1, 2 and 3 October 2026 at noon UTC; returns their IDs in that order."""
    rows = [("asset_created", "Information", "assets"), ("login_failed", "Warning", "users"), ("login_success", "Information", "users")]
    ids = []
    for day, (action, severity, service) in enumerate(rows, 1):
        response = client.post(f"{audit_logs.PREFIX}/logs", headers=service_headers, json={
            "event_id": f"seed-{day}", "actor_user_id": people["employee"]["id"], "actor_label": "employee", "action": action,
            "severity": severity, "related_service": service, "subject_id": str(100 + day), "occurred_at": f"2026-10-0{day}T12:00:00Z"})
        assert response.status_code == 201, response.text
        ids.append(response.json()["id"])
    return ids


@pytest.fixture(autouse=True)
def fresh_cache():
    """Every test starts with an empty read cache and zeroed counters."""
    audit_logs.reset_cache()
    yield
    audit_logs.reset_cache()
