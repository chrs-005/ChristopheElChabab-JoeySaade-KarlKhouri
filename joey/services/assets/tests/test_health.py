"""Joey Saade | Asset Management | Sprint II enhancement: health and readiness checks.

/health is liveness (no database, no authentication); /ready runs the configuration, database, schema, disk and
outbox checks. Failures are real where practical: the database path pointing at a directory, a renamed table, a
short secret. Disk space is simulated, because filling a disk in a test is not reasonable.
"""
import json
import sqlite3
from collections import namedtuple

import pytest
from fastapi.testclient import TestClient

import joey_testkit as testkit
from joey import assets, health
from joey.common import db

PATHS_AND_ERRORS = ("joey-test.db", "sqlite3", "Traceback", "OperationalError", "C:\\", "/tmp")


def body_has_no_internals(response):
    return not any(text in response.text for text in PATHS_AND_ERRORS)


# ---------------------------------------------------------------- liveness

def test_health_is_200_without_authentication(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok" and body["service"] == "assets" and body["uptime_seconds"] >= 0
    assert response.headers["cache-control"] == "no-store"


def test_health_never_touches_the_database(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path))  # a directory: every database call would fail
    assert client.get("/health").status_code == 200


# ---------------------------------------------------------------- readiness: success

def test_ready_is_200_with_every_check_passing(client):
    response = client.get("/ready")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ok" and body["ready"] is True and body["service"] == "assets"
    assert set(body["checks"]) == {"configuration", "database", "schema", "outbox", "disk"}
    assert all(check["status"] == "ok" for check in body["checks"].values())
    assert body["checks"]["database"]["latency_ms"] >= 0
    assert body["checks"]["schema"]["detail"] == "4 required tables present"
    assert body["checks"]["outbox"]["pending"] == 0
    assert body_has_no_internals(response)


def test_ready_needs_no_token(client):
    assert client.get("/ready", headers={"Authorization": "Bearer forged.token"}).status_code == 200


def test_health_routes_are_documented_and_outside_the_api_prefix(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert "/health" in paths and "/ready" in paths


# ---------------------------------------------------------------- readiness: failures (503)

def assert_not_ready(response, failed_check):
    assert response.status_code == 503
    assert response.headers["retry-after"] == "5"
    body = response.json()
    assert body["status"] == "error" and body["ready"] is False
    assert body["message"] == f"Service not ready: {failed_check} check failed"
    assert body["checks"][failed_check]["status"] == "fail"
    assert body_has_no_internals(response)
    return body


def test_unreachable_database_makes_the_service_not_ready(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
    body = assert_not_ready(client.get("/ready"), "database")
    assert body["checks"]["database"]["detail"] == "database unreachable"
    assert "schema" not in body["checks"] and "outbox" not in body["checks"]  # skipped, not reported twice


def test_missing_database_file_is_reported_and_not_created(client, monkeypatch, tmp_path):
    missing = tmp_path / "not-there.db"
    monkeypatch.setenv("DATABASE_PATH", str(missing))
    assert_not_ready(client.get("/ready"), "database")
    assert not missing.exists()


@pytest.mark.parametrize("table", ["asset_history", "assets"])
def test_missing_table_makes_the_service_not_ready(client, database, table):
    with db() as conn:
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute(f"ALTER TABLE {table} RENAME TO {table}_hidden")
    body = assert_not_ready(client.get("/ready"), "schema")
    assert body["checks"]["schema"]["detail"] == f"missing table(s): {table}"
    with db() as conn:
        conn.execute(f"ALTER TABLE {table}_hidden RENAME TO {table}")
    assert client.get("/ready").status_code == 200  # recovers as soon as the table is back


@pytest.mark.parametrize("name", ["AUTH_SECRET", "SERVICE_AUTH_SECRET"])
def test_short_secret_makes_the_service_not_ready(client, monkeypatch, name):
    monkeypatch.setenv(name, "too-short")
    body = assert_not_ready(client.get("/ready"), "configuration")
    assert name in body["checks"]["configuration"]["detail"]
    assert "too-short" not in client.get("/ready").text  # the value itself is never shown


def test_low_disk_space_makes_the_service_not_ready(client, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(health.shutil, "disk_usage", lambda _: usage(10 * 2**30, 10 * 2**30 - 10 * 2**20, 10 * 2**20))
    body = assert_not_ready(client.get("/ready"), "disk")
    assert body["checks"]["disk"]["free_mb"] == 10 and "minimum 50 MB" in body["checks"]["disk"]["detail"]


def test_disk_threshold_is_configurable(client, monkeypatch):
    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(health.shutil, "disk_usage", lambda _: usage(10 * 2**30, 0, 10 * 2**20))
    monkeypatch.setenv("READY_MIN_FREE_MB", "5")
    assert client.get("/ready").status_code == 200


def test_two_failures_are_both_named(client, monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
    monkeypatch.setenv("AUTH_SECRET", "x")
    response = client.get("/ready")
    assert response.status_code == 503 and response.json()["message"] == "Service not ready: configuration, database check failed"


# ---------------------------------------------------------------- degraded, but still ready

def queue_events(n):
    with db() as conn:
        conn.executemany("INSERT INTO outbox(event_id,destination,payload_json,created_at) VALUES(?,?,?,?)",
                         [(f"backlog-{i}", "audit", json.dumps({"n": i}), "2026-12-01T00:00:00+00:00") for i in range(n)])


def test_outbox_backlog_over_the_limit_is_degraded_not_failed(client, monkeypatch):
    monkeypatch.setenv("READY_MAX_OUTBOX", "3")
    queue_events(4)
    response = client.get("/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded" and body["ready"] is True
    assert body["checks"]["outbox"] == {"status": "degraded", "detail": "4 event(s) waiting (limit 3)", "pending": 4}


def test_delivered_events_do_not_count_as_backlog(client, monkeypatch):
    monkeypatch.setenv("READY_MAX_OUTBOX", "3")
    queue_events(5)
    with db() as conn:
        conn.execute("UPDATE outbox SET delivered_at='2026-12-01T00:00:01+00:00'")
    assert client.get("/ready").json()["checks"]["outbox"]["pending"] == 0


# ---------------------------------------------------------------- behaviour of the checks themselves

def test_invalid_threshold_setting_falls_back_to_the_default(monkeypatch):
    monkeypatch.setenv("READY_MAX_OUTBOX", "lots")
    assert health._setting("READY_MAX_OUTBOX", "1000") == 1000


def test_readiness_does_not_write_to_the_database(client, database):
    before = database.stat().st_mtime_ns
    for _ in range(3):
        client.get("/ready")
    assert database.stat().st_mtime_ns == before


def test_api_routes_are_unaffected(client, people, make_asset):
    make_asset()
    assert client.get("/api/Joey-Saade/assets", headers=people["admin"]["headers"]).status_code == 200
