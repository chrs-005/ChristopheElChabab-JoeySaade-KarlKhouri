"""Fixtures for the Security Reports suite (Karl Khouri)."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for folder in (HERE.parents[4], HERE.parents[2]):  # repository root (karl, joey) and karl/services (testkit)
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import testkit  # noqa: E402
from karl import reports  # noqa: E402


@pytest.fixture
def database(tmp_path, monkeypatch):
    return testkit.configure(monkeypatch, tmp_path)


@pytest.fixture
def client(database):
    with TestClient(reports.app) as test_client:
        yield test_client


@pytest.fixture
def people(client):
    return testkit.people()


class Upstream:
    """Stands in for the peer services' list APIs. Set upstream["assets"] to a list/dict body, an int status,
    an httpx.Response or an exception; unset sources answer with an empty list. Every call is recorded."""

    def __init__(self):
        self.replies, self.calls = {}, []

    def __setitem__(self, source, reply):
        self.replies[source] = reply

    def get(self, url, headers):
        self.calls.append((url, headers))
        request = httpx.Request("GET", url)
        source = next((name for name, (_, default, _) in reports.SOURCES.items() if url.endswith(default.split("/api/", 1)[1])), None)
        reply = self.replies.get(source, [])
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, httpx.Response):
            return reply
        if isinstance(reply, int):
            return httpx.Response(reply, json={"status": "error", "message": "upstream"}, request=request)
        return httpx.Response(200, json=reply, request=request)


@pytest.fixture
def upstream(monkeypatch):
    # Reports sends the shared service key to Users and Assets, so direct fetch() tests need it even without an app.
    monkeypatch.setenv("SERVICE_AUTH_SECRET", testkit.SERVICE_SECRET)
    fake = Upstream()
    monkeypatch.setattr(reports, "http_get", fake.get)
    return fake


@pytest.fixture(autouse=True)
def fresh_circuits():
    """Every test starts with all circuit breakers closed, so failures in one test never open a circuit in the next."""
    reports.reset_circuits()
    yield
    reports.reset_circuits()
