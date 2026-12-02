"""Karl Khouri | Security Reports | Sprint II pytest suite.

Unit tests check grouping, period filtering, figure calculation and upstream error mapping in isolation;
API tests drive the FastAPI app with a stand-in upstream (conftest.Upstream), and one integration test
reads real Users and Audit Logging apps to reconcile the figures with stored records.
"""
import httpx
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import testkit
from joey import users
from karl import audit_logs, reports
from karl.common import PREFIX, date_range, parse_time

REPORTS = ["summary", "incidents", "assets", "threats", "vulnerabilities", "activity"]


def url(path):
    return f"{PREFIX}{path}"


# ---------------------------------------------------------------- unit tests: aggregation helpers

def test_group_counts_missing_values_as_unspecified_and_sorts_keys():
    records = [{"severity": "High"}, {"severity": None}, {"severity": ""}, {}, {"severity": "Critical"}, {"severity": "High"}]
    assert reports.group(records, "severity") == {"Critical": 1, "High": 2, "Unspecified": 3}
    assert list(reports.group(records, "severity")) == ["Critical", "High", "Unspecified"]


RECORDS = [{"id": 1, "created_at": "2026-10-01T00:00:00Z"}, {"id": 2, "created_at": "2026-10-02T23:59:59Z"},
           {"id": 3, "created_at": "2026-10-03T00:00:00+00:00"}, {"id": 4, "created_at": None}, {"id": 5, "created_at": "garbage"}]


@pytest.mark.parametrize("start, end, ids", [
    (None, None, [1, 2, 3, 4, 5]),               # no period: every record, readable or not
    ("2026-10-02", None, [2, 3]),
    (None, "2026-10-02", [1, 2]),                # a bare end date includes the whole day
    ("2026-10-01", "2026-10-01", [1]),
    ("2026-10-03T00:00:00Z", "2026-10-03T00:00:00Z", [3]),  # both boundaries are inclusive
    ("2026-11-01", None, []),
])
def test_within_filters_by_period_and_drops_unreadable_timestamps(start, end, ids):
    low, high = date_range(start, end)
    assert [r["id"] for r in reports.within(RECORDS, "created_at", low, high)] == ids


@pytest.mark.parametrize("value", [
    "2026-10-01",                         # bare date: start of that day, UTC
    "2026-10-01T08:30:00",                # no offset: read as UTC
    "2026-10-01T08:30:00Z",
    "2026-10-01T08:30:00.123456+03:00",   # other offsets compare at the same instant
    "2026-10-01T23:59:59-05:00",
    20261001,                             # a non-string value is read as its text, here the compact ISO date
])
def test_record_time_matches_parse_time(value):
    # The fast per-record parser must place every timestamp at the same instant as the request parser.
    assert reports.record_time(value) == parse_time(str(value), "created_at")


@pytest.mark.parametrize("value", [None, "", "garbage", "2026-13-01", 3.5, "2026-10-01T25:00:00Z"])
def test_record_time_returns_none_where_parse_time_rejects(value):
    with pytest.raises(HTTPException):
        parse_time(str(value), "created_at")
    assert reports.record_time(value) is None


def test_users_figures():
    records = [{"role": "Security Analyst", "status": "Active", "department": "IT"}, {"role": "Security Analyst", "status": "Suspended", "department": "SOC"}]
    assert reports.build("users", records) == {"total": 2, "by_role": {"Security Analyst": 2}, "by_status": {"Active": 1, "Suspended": 1}, "by_department": {"IT": 1, "SOC": 1}}


def test_asset_figures_count_only_active_high_or_critical():
    records = [{"criticality": "High", "status": "Active"}, {"criticality": "Critical", "status": "Inactive"},
               {"criticality": "Critical", "status": "Active"}, {"criticality": "Low", "status": "Active"}]
    figures = reports.build("assets", records)
    assert figures["total"] == 4 and figures["active_high_or_critical"] == 2 and figures["by_type"] == {"Unspecified": 4}


@pytest.mark.parametrize("scores, average", [([9.8, 5.0], 7.4), ([7.0, 7.0, 6.0], 6.67), ([], None), (["high", None], None), ([10, "x"], 10.0)])
def test_vulnerability_average_cvss_uses_numeric_scores_only(scores, average):
    records = [{"cvss_score": s, "status": "Open", "severity": "High"} for s in scores]
    assert reports.build("vulnerabilities", records)["average_cvss"] == average


def test_open_counts_exclude_resolved_and_closed():
    statuses = ["Open", "Investigating", "Resolved", "Closed"]
    assert reports.build("vulnerabilities", [{"status": s} for s in statuses])["open"] == 2
    incidents = reports.build("incidents", [{"status": s, "assigned_to": None if s == "Open" else 3} for s in statuses])
    assert incidents["open"] == 2 and incidents["unassigned"] == 1


def test_activity_figures_and_recent_events():
    records = [{"action": "login_failed", "actor_label": "ghost", "occurred_at": f"2026-10-0{d}T00:00:00Z", "severity": "Warning", "related_service": "users"} for d in range(1, 8)]
    records += [{"action": "unauthorized_access", "actor_label": None, "occurred_at": None}]
    figures = reports.build("activity", records)
    assert figures["total_events"] == 8 and figures["failed_logins"] == 7 and figures["unauthorized_access"] == 1
    assert figures["top_actors"] == {"ghost": 7, "Unknown": 1}
    assert (figures["first_event_at"], figures["last_event_at"]) == ("2026-10-01T00:00:00Z", "2026-10-07T00:00:00Z")
    assert [e["occurred_at"][:10] for e in figures["recent_events"]] == ["2026-10-07", "2026-10-06", "2026-10-05", "2026-10-04", "2026-10-03"]


def test_empty_sources_give_zero_counts_not_errors():
    assert reports.build("threats", []) == {"total": 0, "by_type": {}, "by_severity": {}}
    assert reports.build("activity", [])["first_event_at"] is None


# ---------------------------------------------------------------- unit tests: upstream calls and error mapping

@pytest.mark.parametrize("reply, status, text", [
    (httpx.ConnectError("refused"), 503, "unavailable (ConnectError)"),
    (httpx.ReadTimeout("slow"), 503, "unavailable (ReadTimeout)"),
    (401, 401, "denied access"),
    (403, 403, "denied access"),
    (404, 503, "returned HTTP 404"),
    (500, 503, "returned HTTP 500"),
    (httpx.Response(200, text="not json"), 503, "invalid JSON"),
    ({"total": 3}, 503, "unexpected format"),
    ([1, 2, 3], 503, "unexpected format"),
])
def test_fetch_maps_upstream_failures(upstream, reply, status, text):
    upstream["threats"] = reply
    with pytest.raises(HTTPException) as caught:
        reports.fetch("threats", "Bearer caller-token")
    assert caught.value.status_code == status and text in caught.value.detail and "threats" in caught.value.detail


@pytest.mark.parametrize("body", [[{"id": 1}], {"items": [{"id": 1}]}, {"data": [{"id": 1}]}])
def test_fetch_accepts_lists_and_wrapped_lists(upstream, body):
    upstream["incidents"] = body
    assert reports.fetch("incidents", "Bearer x") == [{"id": 1}]


def test_fetch_uses_configured_url_and_forwards_the_callers_token(upstream, monkeypatch):
    monkeypatch.setenv("ASSET_REPORT_SOURCE", "http://assets.internal:9000/api/Joey-Saade/assets")
    reports.fetch("assets", "Bearer caller-token")
    assert upstream.calls == [("http://assets.internal:9000/api/Joey-Saade/assets",
                               {"Authorization": "Bearer caller-token", "X-Service-Key": testkit.SERVICE_SECRET})]


def test_unconfigured_source_is_unavailable(upstream, monkeypatch):
    monkeypatch.setenv("THREAT_REPORT_SOURCE", "")
    with pytest.raises(HTTPException) as caught:
        reports.fetch("threats", "Bearer x")
    assert caught.value.status_code == 503 and "THREAT_REPORT_SOURCE" in caught.value.detail and upstream.calls == []


# ---------------------------------------------------------------- API: permissions and validation

@pytest.mark.parametrize("report", REPORTS)
@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_only_administrators_and_auditors_generate_reports(client, people, upstream, report, role, expected):
    assert client.get(url(f"/reports/{report}"), headers=people[role]["headers"]).status_code == expected


@pytest.mark.parametrize("report", REPORTS)
def test_reports_require_a_token(client, upstream, report):
    assert client.get(url(f"/reports/{report}")).status_code == 401
    assert upstream.calls == []  # nothing is fetched for an unauthenticated caller


@pytest.mark.parametrize("query", ["?start_date=2026-12-01&end_date=2026-01-01", "?start_date=yesterday", "?end_date=31/12/2026"])
def test_invalid_periods_are_rejected_before_any_upstream_call(client, people, upstream, query):
    response = client.get(url(f"/reports/assets{query}"), headers=people["admin"]["headers"])
    assert response.status_code == 400 and upstream.calls == []


def test_unknown_report_is_404(client, people):
    assert client.get(url("/reports/weather"), headers=people["admin"]["headers"]).status_code == 404


def test_denied_request_is_queued_for_the_audit_log(client, people, upstream):
    client.get(url("/reports/assets"), headers=people["analyst"]["headers"])
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE destination='audit' AND payload_json LIKE '%unauthorized_access%'") == 1


# ---------------------------------------------------------------- API: report content

def test_report_metadata_filters_and_audit_event(client, people, upstream):
    upstream["incidents"] = [{"status": "Open", "severity": "High", "assigned_to": None, "created_at": "2026-10-01T10:00:00Z"},
                             {"status": "Closed", "severity": "Low", "assigned_to": 4, "created_at": "2026-10-10T10:00:00Z"}]
    body = client.get(url("/reports/incidents?end_date=2026-10-05"), headers=people["auditor"]["headers"]).json()
    assert body["report"] == "incidents" and body["generated_by"] == "auditor" and body["filters"] == {"start_date": None, "end_date": "2026-10-05"}
    assert body["total"] == 1 and body["open"] == 1 and body["unassigned"] == 1
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE destination='audit' AND payload_json LIKE '%report_generated%'") == 1


@pytest.mark.parametrize("reply, status", [(httpx.ConnectError("down"), 503), (500, 503), (403, 403)])
def test_single_report_returns_the_upstream_failure(client, people, upstream, reply, status):
    upstream["vulnerabilities"] = reply
    response = client.get(url("/reports/vulnerabilities"), headers=people["admin"]["headers"])
    assert response.status_code == status and response.json()["status"] == "error" and "vulnerabilities" in response.json()["message"]
    assert testkit.count("SELECT COUNT(*) FROM outbox WHERE payload_json LIKE '%report_generated%'") == 0  # nothing was generated


def test_summary_marks_failed_sources_as_unavailable_never_zero(client, people, upstream):
    upstream["assets"] = [{"criticality": "High", "status": "Active"}]
    upstream["threats"] = httpx.ConnectError("down")
    upstream["incidents"] = 500
    body = client.get(url("/reports/summary"), headers=people["admin"]["headers"]).json()
    assert body["complete"] is False and body["threats"] is None and body["incidents"] is None
    assert {(u["source"], u["status"]) for u in body["unavailable"]} == {("threats", 503), ("incidents", 503)}
    assert body["assets"]["total"] == 1 and body["users"]["total"] == 0 and body["activity"]["total_events"] == 0


def test_complete_summary_reads_all_six_sources(client, people, upstream):
    body = client.get(url("/reports/summary"), headers=people["auditor"]["headers"]).json()
    assert body["complete"] is True and body["unavailable"] == []
    assert sorted(u.split("/api/", 1)[1] for u, _ in upstream.calls) == sorted(d.split("/api/", 1)[1] for _, d, _ in reports.SOURCES.values())


# ---------------------------------------------------------------- integration with real peer apps

def test_users_and_activity_reports_reconcile_with_stored_records(client, people, monkeypatch):
    service = {"X-Service-Key": testkit.AUDIT_KEY}
    with TestClient(users.app) as users_client, TestClient(audit_logs.app) as logs_client:
        for i in range(3):
            logs_client.post(url("/logs"), json={"event_id": f"f{i}", "actor_label": "ghost", "action": "login_failed", "severity": "Warning", "related_service": "users"}, headers=service)
        routes = {"http://127.0.0.1:8001": users_client, "http://127.0.0.1:8007": logs_client}

        def real_get(target, headers):
            for base, app_client in routes.items():
                if target.startswith(base):
                    return app_client.get(target[len(base):], headers=headers)
            raise httpx.ConnectError("not running in this test")
        monkeypatch.setattr(reports, "http_get", real_get)
        admin = people["admin"]["headers"]
        stored_users = users_client.get("/api/Joey-Saade/users", headers=admin).json()
        stored_logs = logs_client.get(url("/logs"), headers=admin).json()
        summary = client.get(url("/reports/summary"), headers=admin).json()
    assert summary["users"]["total"] == len(stored_users) == 4
    assert summary["users"]["by_role"] == {"Regular Employee": 1, "Security Administrator": 1, "Security Analyst": 1, "Security Auditor": 1}
    assert summary["activity"]["total_events"] == len(stored_logs) and summary["activity"]["failed_logins"] == 3
    assert {u["source"] for u in summary["unavailable"]} == {"assets", "threats", "vulnerabilities", "incidents"}


# ---------------------------------------------------------------- circuit breaker (Sprint II enhancement)

class Clock:
    """A controllable monotonic clock, so open -> half-open needs no real waiting."""

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    fake = Clock()
    monkeypatch.setenv("REPORT_BREAKER_FAILURES", "3")
    monkeypatch.setenv("REPORT_BREAKER_RESET_SECONDS", "30")
    monkeypatch.setattr(reports.CircuitBreaker.__init__, "__defaults__", (fake,))
    return fake


def threat_calls(upstream):
    return sum("threats" in call_url for call_url, _ in upstream.calls)


def fail(source, times):
    for _ in range(times):
        with pytest.raises(HTTPException):
            reports.fetch(source, "Bearer t")


def test_circuit_opens_after_threshold_and_then_fails_fast(upstream, clock):
    upstream["threats"] = httpx.ConnectError("down")
    fail("threats", 2)
    assert reports.circuit("threats").state == "closed"  # two failures stay under the threshold of three
    fail("threats", 1)
    assert reports.circuit("threats").state == "open" and threat_calls(upstream) == 3
    with pytest.raises(HTTPException) as caught:
        reports.fetch("threats", "Bearer t")
    assert caught.value.status_code == 503 and "circuit open, retry in 30.0 s" in caught.value.detail
    assert threat_calls(upstream) == 3  # the open circuit did not call the upstream


def test_successes_reset_the_failure_count(upstream, clock):
    upstream["threats"] = 500
    fail("threats", 2)
    upstream["threats"] = []
    reports.fetch("threats", "Bearer t")
    upstream["threats"] = 500
    fail("threats", 2)
    assert reports.circuit("threats").state == "closed" and reports.circuit("threats").failures == 2


@pytest.mark.parametrize("reply", [httpx.ReadTimeout("slow"), 500, 404, httpx.Response(200, text="not json"), {"total": 3}])
def test_every_upstream_failure_shape_counts(upstream, clock, reply):
    upstream["threats"] = reply
    fail("threats", 3)
    assert reports.circuit("threats").state == "open"


@pytest.mark.parametrize("status", [401, 403])
def test_caller_denials_do_not_open_the_circuit(upstream, clock, status):
    upstream["threats"] = status
    for _ in range(5):
        with pytest.raises(HTTPException) as caught:
            reports.fetch("threats", "Bearer t")
        assert caught.value.status_code == status  # the upstream is up; it refused this caller
    assert reports.circuit("threats").state == "closed" and threat_calls(upstream) == 5


def test_half_open_trial_success_closes_the_circuit(upstream, clock):
    upstream["threats"] = httpx.ConnectError("down")
    fail("threats", 3)
    clock.now += 29.9
    fail("threats", 1)
    assert reports.circuit("threats").state == "open" and threat_calls(upstream) == 3  # still waiting
    clock.now += 0.1
    upstream["threats"] = [{"id": 1}]
    assert reports.fetch("threats", "Bearer t") == [{"id": 1}]  # the trial request
    breaker = reports.circuit("threats")
    assert breaker.state == "closed" and breaker.failures == 0 and threat_calls(upstream) == 4


def test_half_open_trial_failure_reopens_for_a_full_period(upstream, clock):
    upstream["threats"] = 500
    fail("threats", 3)
    clock.now += 30
    fail("threats", 1)  # the trial fails
    breaker = reports.circuit("threats")
    assert breaker.state == "open" and threat_calls(upstream) == 4 and breaker.retry_in() == 30
    clock.now += 30
    upstream["threats"] = []
    reports.fetch("threats", "Bearer t")
    assert breaker.state == "closed"


def test_half_open_lets_only_one_trial_through(upstream, clock):
    upstream["threats"] = 500
    fail("threats", 3)
    clock.now += 30
    breaker = reports.circuit("threats")
    assert breaker.refusal() is None and breaker.state == "half_open"  # the trial has started
    with pytest.raises(HTTPException) as caught:
        reports.fetch("threats", "Bearer t")
    assert caught.value.status_code == 503 and "trial request in progress" in caught.value.detail
    assert threat_calls(upstream) == 3


def test_late_success_does_not_close_an_open_circuit(clock):
    breaker = reports.CircuitBreaker("threats", 1, 30)
    breaker.record_failure("down")
    breaker.record_success()  # a slow request that started before the circuit opened
    assert breaker.state == "open"


def test_each_source_has_its_own_circuit(upstream, clock):
    upstream["threats"] = httpx.ConnectError("down")
    fail("threats", 3)
    assert reports.fetch("assets", "Bearer t") == [] and reports.circuit("assets").state == "closed"


def test_summary_uses_fallback_for_an_open_circuit(client, people, upstream, clock):
    upstream["incidents"] = httpx.ConnectError("down")
    for _ in range(3):
        client.get(url("/reports/summary"), headers=people["admin"]["headers"])
    calls = len(upstream.calls)
    body = client.get(url("/reports/summary"), headers=people["admin"]["headers"]).json()
    assert body["complete"] is False and body["incidents"] is None and body["assets"] == reports.build("assets", [])
    assert body["unavailable"] == [{"source": "incidents", "status": 503, "message": "incidents service is unavailable (circuit open, retry in 30.0 s)"}]
    assert len(upstream.calls) == calls + 5  # the five healthy sources were read; incidents was not called


def test_circuit_status_endpoint(client, people, upstream, clock):
    upstream["threats"] = 500
    for _ in range(3):
        client.get(url("/reports/threats"), headers=people["admin"]["headers"])
    states = {c["source"]: c for c in client.get(url("/reports/circuits"), headers=people["auditor"]["headers"]).json()}
    assert list(states) == list(reports.SOURCES)
    assert states["threats"] == {"source": "threats", "state": "open", "consecutive_failures": 3, "failure_threshold": 3,
                                 "reset_seconds": 30.0, "retry_in_seconds": 30.0, "last_error": "threats service returned HTTP 500"}
    assert states["assets"]["state"] == "closed"


@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_circuit_status_access(client, people, role, expected):
    assert client.get(url("/reports/circuits"), headers=people[role]["headers"]).status_code == expected


def test_circuit_status_requires_a_token(client):
    assert client.get(url("/reports/circuits")).status_code == 401


@pytest.mark.parametrize("variable, value", [("REPORT_BREAKER_FAILURES", "0"), ("REPORT_BREAKER_FAILURES", "three"), ("REPORT_BREAKER_RESET_SECONDS", "-1")])
def test_invalid_breaker_settings_stop_startup(monkeypatch, variable, value):
    monkeypatch.setenv(variable, value)
    with pytest.raises(RuntimeError):
        reports.breaker_settings()


# ---------------------------------------------------------------- requirement 5: database unavailable (503) and unexpected error (500)

def test_unreachable_database_returns_503_with_retry_after(people, tmp_path, monkeypatch):
    """Controlled fault: the database path becomes a folder, so SQLite cannot open it. Team rule: a database that cannot
    be reached is temporary, so the answer is 503 with Retry-After, and no internal detail."""
    from fastapi.testclient import TestClient
    with TestClient(reports.app, raise_server_exceptions=False) as faulty:
        monkeypatch.setenv("DATABASE_PATH", str(tmp_path))
        response = faulty.get(url("/reports/summary"), headers=people["admin"]["headers"])
    assert response.status_code == 503
    assert response.headers["Retry-After"] == "5"
    assert response.json() == {"status": "error", "message": "Service temporarily unavailable, please retry later"}
    assert str(tmp_path) not in response.text and "sqlite" not in response.text.lower() and "Traceback" not in response.text


def test_schema_fault_returns_a_safe_500(people, upstream, monkeypatch):
    """Controlled fault that retrying cannot fix: a table the request needs is renamed away, so the answer is a
    generic 500 with no internal detail."""
    import os
    import sqlite3
    from fastapi.testclient import TestClient
    with TestClient(reports.app, raise_server_exceptions=False) as faulty:
        conn = sqlite3.connect(os.environ["DATABASE_PATH"])
        conn.execute("ALTER TABLE outbox RENAME TO outbox_hidden")
        conn.commit()
        conn.close()
        response = faulty.get(url("/reports/summary"), headers=people["admin"]["headers"])
    assert response.status_code == 500
    assert response.json() == {"status": "error", "message": "Internal server error"}
    assert "outbox" not in response.text and "sqlite" not in response.text.lower() and "Traceback" not in response.text


# ---------------------------------------------------------------- Users API throttle exemption for peer services

def test_users_and_assets_calls_carry_the_service_key_and_the_user_token(client, people, upstream):
    """Joey Saade's Users service skips its per-address API throttle for callers with the shared X-Service-Key; every
    Reports call comes from one container, so Reports sends the key to Users and Assets only, next to the user's token."""
    import testkit
    response = client.get(url("/reports/summary"), headers=people["admin"]["headers"])
    assert response.status_code == 200
    sent = {source: headers for called, headers in upstream.calls
            for source, (_, default, _) in reports.SOURCES.items() if called.endswith(default.split("/api/", 1)[1])}
    assert set(sent) == set(reports.SOURCES)
    for source, headers in sent.items():
        assert headers["Authorization"] == people["admin"]["headers"]["Authorization"]
        if source in ("users", "assets"):
            assert headers["X-Service-Key"] == testkit.SERVICE_SECRET
        else:
            assert "X-Service-Key" not in headers
