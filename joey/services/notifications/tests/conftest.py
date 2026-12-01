"""Fixtures for the Notification and Alert Management suite (Joey Saade)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parents[4], HERE.parents[2]):  # repository root (joey) and joey/services (joey_testkit)
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import joey_testkit as testkit  # noqa: E402
from joey import notifications  # noqa: E402


@pytest.fixture
def database(tmp_path, monkeypatch):
    return testkit.configure(monkeypatch, tmp_path)


@pytest.fixture
def client(database):
    with TestClient(notifications.app) as test_client:  # runs the lifespan: secret checks and schema creation
        yield test_client


@pytest.fixture
def people(client):
    return testkit.people()


@pytest.fixture
def service_headers():
    return {"X-Service-Key": testkit.SERVICE_SECRET}


@pytest.fixture
def alert(people):
    """A valid peer-service alert for the employee; tests copy it and change one field at a time."""
    return {"user_id": people["employee"]["id"], "title": "Incident assigned", "message": "Incident 12 is assigned to you",
            "type": "Incident Assignment", "severity": "High", "event_id": "incident-12-assigned"}


@pytest.fixture
def send(client, service_headers, alert):
    """Deliver a notification through the service key and return its JSON; keyword arguments override fields."""
    def create(**changes):
        response = client.post(f"{notifications.PREFIX}/notifications", headers=service_headers, json={**alert, **changes})
        assert response.status_code == 201, response.text
        return response.json()
    return create
