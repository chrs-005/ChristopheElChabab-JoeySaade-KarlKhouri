"""Fixtures for the Asset Management suite (Joey Saade)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parents[4], HERE.parents[2]):  # repository root (joey) and joey/services (joey_testkit)
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import joey_testkit as testkit  # noqa: E402
from joey import assets  # noqa: E402


@pytest.fixture
def database(tmp_path, monkeypatch):
    return testkit.configure(monkeypatch, tmp_path)


@pytest.fixture
def client(database):
    with TestClient(assets.app) as test_client:  # runs the lifespan: secret checks and schema creation
        yield test_client


@pytest.fixture
def people(client):
    return testkit.people()


@pytest.fixture
def asset_body(people):
    """A valid new-asset body owned by the employee; tests copy it and change one field at a time."""
    return {"name": "Mail Server", "type": "Server", "ip_address": "10.0.0.10", "operating_system": "Ubuntu 24.04",
            "department": "IT", "owner_id": people["employee"]["id"], "location": "Beirut DC", "criticality": "High"}


@pytest.fixture
def make_asset(client, people, asset_body):
    """Create an asset as the administrator and return its JSON; keyword arguments override fields."""
    def create(**changes):
        response = client.post(f"{assets.PREFIX}/assets", headers=people["admin"]["headers"], json={**asset_body, **changes})
        assert response.status_code == 201, response.text
        return response.json()
    return create
