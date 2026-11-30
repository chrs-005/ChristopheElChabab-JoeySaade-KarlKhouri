"""Fixtures for the Security Playbook and Response Automation suite (Karl Khouri)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parents[4], HERE.parents[2]):  # repository root (karl, joey) and karl/services (testkit)
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import testkit  # noqa: E402
from karl import playbooks  # noqa: E402


@pytest.fixture
def database(tmp_path, monkeypatch):
    return testkit.configure(monkeypatch, tmp_path)


@pytest.fixture
def client(database):
    with TestClient(playbooks.app) as test_client:
        yield test_client


@pytest.fixture
def people(client):
    return testkit.people()


@pytest.fixture
def body(people):
    """A valid playbook with two steps assigned to the analyst."""
    analyst = people["analyst"]["id"]
    return {"name": "Phishing response", "description": "Contain a phishing campaign", "category": "Phishing", "severity": "High",
            "steps": [{"title": "Block sender", "description": "Block the sender domain", "assigned_to": analyst},
                      {"title": "Purge mail", "description": "Remove delivered messages", "assigned_to": analyst}]}


@pytest.fixture
def playbook(client, people, body):
    response = client.post(f"{playbooks.PREFIX}/playbooks", json=body, headers=people["admin"]["headers"])
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture
def change(client):
    """PUT /actions/{id}/status as a given user; returns the response."""
    def put(action_id, user, **fields):
        return client.put(f"{playbooks.PREFIX}/actions/{action_id}/status", json=fields, headers=user["headers"])
    return put
