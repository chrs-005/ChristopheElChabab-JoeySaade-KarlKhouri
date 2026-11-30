"""Fixtures for the Users and Identity Management suite (Joey Saade)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parents[4], HERE.parents[2]):  # repository root (joey) and joey/services (joey_testkit)
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import joey_testkit as testkit  # noqa: E402
from joey import users  # noqa: E402


@pytest.fixture
def database(tmp_path, monkeypatch):
    return testkit.configure(monkeypatch, tmp_path)


@pytest.fixture
def client(database):
    with TestClient(users.app) as test_client:  # runs the lifespan: secret checks and schema creation
        yield test_client


@pytest.fixture
def people(client):
    return testkit.people()


@pytest.fixture
def registration():
    """A valid public registration body; tests copy it and change one field at a time."""
    return {"full_name": "New Person", "username": "newperson", "email": "newperson@example.test",
            "password": testkit.PASSWORD, "department": "IT"}
