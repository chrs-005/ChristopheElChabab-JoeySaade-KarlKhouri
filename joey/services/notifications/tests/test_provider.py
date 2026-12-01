"""Joey Saade | Notification and Alert Management | Sprint II enhancement: third-party notification provider (mock).

The provider calls go to the real mock provider application (joey.mock_provider) through an in-process transport, so
the request format, API key, idempotency and simulated outages are exercised end to end without a network. Timeouts
and refused connections, which the in-process transport cannot produce, are raised directly.
"""
import json
import threading

import httpx
import pytest
from fastapi.testclient import TestClient

import joey_testkit as testkit
from joey import mock_provider, notifications, providers
from joey.common import PREFIX, db

API_KEY = "test-provider-key-0123456789"


def url(path):
    return f"{PREFIX}{path}"


@pytest.fixture
def provider(database, monkeypatch):  # after database: its configure() clears the provider settings
    """Enable the provider and route its HTTP calls to a fresh mock provider."""
    mock_provider._messages.clear()
    mock_provider._by_key.clear()
    mock_provider._state["mode"] = "ok"
    monkeypatch.setenv("MOCK_PROVIDER_API_KEY", API_KEY)
    monkeypatch.setenv("NOTIFICATION_PROVIDER", "mock")
    monkeypatch.setenv("NOTIFICATION_PROVIDER_URL", "http://mock-provider:8010")
    monkeypatch.setenv("NOTIFICATION_PROVIDER_API_KEY", API_KEY)
    remote = TestClient(mock_provider.app)
    calls = []

    def post(target, **kwargs):
        calls.append({"url": target, "headers": kwargs.get("headers", {}), "json": kwargs.get("json")})
        return remote.post(target, json=kwargs.get("json"), headers=kwargs.get("headers"))

    monkeypatch.setattr(providers.httpx, "post", post)
    return {"calls": calls, "mode": lambda mode: mock_provider._state.__setitem__("mode", mode), "messages": mock_provider._messages}


def deliveries(notification_id=None):
    with db() as conn:
        query = "SELECT * FROM notification_deliveries" + (" WHERE notification_id=?" if notification_id else "") + " ORDER BY id"
        return [dict(r) for r in conn.execute(query, (notification_id,) if notification_id else ())]


def make_due():
    with db() as conn:
        conn.execute("UPDATE notification_deliveries SET next_attempt_at=0 WHERE status='pending'")


# ---------------------------------------------------------------- disabled by default

def test_without_a_provider_no_delivery_is_recorded(send):
    item = send()
    assert deliveries(item["id"]) == []


def test_retry_endpoint_is_503_when_no_provider_is_configured(client, people):
    response = client.post(url("/notifications/deliveries/retry"), headers=people["admin"]["headers"])
    assert response.status_code == 503 and response.json()["message"] == "Notification provider is not configured"


# ---------------------------------------------------------------- successful delivery

def test_new_notification_is_emailed_through_the_provider(provider, send, people):
    item = send(title="Phishing campaign", severity="High")
    [delivery] = deliveries(item["id"])
    assert delivery["status"] == "sent" and delivery["attempts"] == 1 and delivery["provider_message_id"].startswith("msg_")
    assert delivery["recipient"] == f"{people['employee']['username']}@example.test" and delivery["provider"] == "mock"
    [message] = provider["messages"]
    assert message["to"] == delivery["recipient"] and message["subject"] == "[High] Phishing campaign"
    assert message["idempotency_key"] == f"notification-{item['id']}-email"
    call = provider["calls"][0]
    assert call["url"] == "http://mock-provider:8010/v1/messages" and call["headers"]["X-Api-Key"] == API_KEY


def test_creation_response_is_unchanged_by_the_provider(provider, client, service_headers, alert):
    response = client.post(url("/notifications"), headers=service_headers, json=alert)
    assert response.status_code == 201 and "delivery" not in response.json()


def test_deduplicated_event_is_not_emailed_twice(provider, client, service_headers, alert):
    for _ in range(3):
        client.post(url("/notifications"), headers=service_headers, json=alert)
    assert len(deliveries()) == 1 and len(provider["messages"]) == 1


# ---------------------------------------------------------------- provider failures

def test_provider_outage_keeps_the_notification_and_schedules_a_retry(provider, client, service_headers, alert):
    provider["mode"]("down")
    response = client.post(url("/notifications"), headers=service_headers, json=alert)
    assert response.status_code == 201  # the in-app notification never depends on the provider
    [delivery] = deliveries()
    assert delivery["status"] == "pending" and delivery["attempts"] == 1
    assert delivery["last_error"] == "provider returned 503 provider_unavailable"
    assert 8 <= delivery["next_attempt_at"] - providers.time.time() <= 10  # first backoff: 10 s


def test_backoff_doubles_and_attempts_run_out(provider, send, monkeypatch):
    provider["mode"]("down")
    item = send()
    delays = []
    for _ in range(2):
        make_due()
        before = providers.time.time()
        providers.deliver_due()
        row = deliveries(item["id"])[0]
        delays.append(round(row["next_attempt_at"] - before))
    row = deliveries(item["id"])[0]
    assert delays[0] == 20 and row["status"] == "failed" and row["attempts"] == 3  # 10 s, 20 s, then give up


def test_failed_delivery_is_audited(provider, send):
    provider["mode"]("down")
    send()
    for _ in range(2):
        make_due()
        providers.deliver_due()
    with db() as conn:
        events = [json.loads(r[0]) for r in conn.execute("SELECT payload_json FROM outbox WHERE destination='audit'")]
    failed = [e for e in events if e["action"] == "notification_delivery_failed"]
    assert len(failed) == 1 and failed[0]["severity"] == "Warning" and "after 3 attempt(s)" in failed[0]["description"]


def test_permanent_rejection_fails_at_once_without_retry(provider, send):
    provider["mode"]("reject")
    item = send()
    [row] = deliveries(item["id"])
    assert row["status"] == "failed" and row["attempts"] == 1 and row["last_error"] == "provider returned 422 invalid_recipient"


@pytest.mark.parametrize("raised, reason", [(httpx.ReadTimeout("slow"), "provider timed out"), (httpx.ConnectError("refused"), "provider unreachable")])
def test_timeouts_and_refused_connections_are_retried(provider, send, monkeypatch, raised, reason):
    def broken(*args, **kwargs):
        raise raised
    monkeypatch.setattr(providers.httpx, "post", broken)
    item = send()
    [row] = deliveries(item["id"])
    assert row["status"] == "pending" and row["last_error"] == reason


def test_wrong_api_key_is_a_permanent_failure(provider, send, monkeypatch):
    monkeypatch.setenv("NOTIFICATION_PROVIDER_API_KEY", "wrong-key-0123456789")
    item = send()
    assert deliveries(item["id"])[0]["last_error"] == "provider returned 401"


def test_a_lost_answer_never_sends_a_second_email(provider, send, monkeypatch):
    real_post = providers.httpx.post
    state = {"first": True}

    def lose_first_answer(*args, **kwargs):
        response = real_post(*args, **kwargs)  # the provider accepts the message...
        if state.pop("first", False):
            raise httpx.ReadTimeout("answer lost")  # ...but the answer never arrives
        return response

    monkeypatch.setattr(providers.httpx, "post", lose_first_answer)
    item = send()
    make_due()
    providers.deliver_due()
    [row] = deliveries(item["id"])
    assert row["status"] == "sent" and row["attempts"] == 2
    assert len(provider["messages"]) == 1  # same Idempotency-Key: the provider returned the first message


def test_recovery_after_an_outage_through_the_retry_endpoint(provider, client, people, send):
    provider["mode"]("down")
    item = send()
    for _ in range(2):
        make_due()
        providers.deliver_due()
    assert deliveries(item["id"])[0]["status"] == "failed"
    provider["mode"]("ok")
    response = client.post(url("/notifications/deliveries/retry?include_failed=true"), headers=people["admin"]["headers"])
    assert response.status_code == 200 and response.json() == {"requeued": 1, "sent": 1, "retry": 0, "failed": 0}
    assert deliveries(item["id"])[0]["status"] == "sent"


def test_retry_without_include_failed_leaves_failed_deliveries_alone(provider, client, people, send):
    provider["mode"]("reject")
    send()
    provider["mode"]("ok")
    response = client.post(url("/notifications/deliveries/retry"), headers=people["admin"]["headers"])
    assert response.json() == {"requeued": 0, "sent": 0, "retry": 0, "failed": 0}


# ---------------------------------------------------------------- concurrency and crash recovery

def test_two_workers_never_send_the_same_delivery(provider, send, monkeypatch):
    provider["mode"]("down")
    send()  # queued, first attempt failed
    provider["mode"]("ok")
    make_due()
    results = []
    workers = [threading.Thread(target=lambda: results.append(providers.deliver_due())) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    assert sum(r["sent"] for r in results) == 1 and len(provider["messages"]) == 1


def test_a_lease_left_by_a_crashed_worker_expires(provider, send):
    provider["mode"]("down")
    item = send()
    with db() as conn:
        conn.execute("UPDATE notification_deliveries SET status='sending', next_attempt_at=0")  # worker died mid-send
    provider["mode"]("ok")
    providers.deliver_due()
    assert deliveries(item["id"])[0]["status"] == "sent"


def test_an_active_lease_is_respected(provider, send):
    provider["mode"]("down")
    item = send()
    with db() as conn:
        conn.execute("UPDATE notification_deliveries SET status='sending', next_attempt_at=?", (providers.time.time() + 60,))
    provider["mode"]("ok")
    assert providers.deliver_due()["sent"] == 0 and deliveries(item["id"])[0]["status"] == "sending"


# ---------------------------------------------------------------- endpoints and permissions

@pytest.mark.parametrize("role, expected", [("admin", 200), ("auditor", 200), ("analyst", 403), ("employee", 403)])
def test_delivery_list_role_matrix(provider, client, people, send, role, expected):
    send()
    response = client.get(url("/notifications/deliveries"), headers=people[role]["headers"])
    assert response.status_code == expected
    if expected == 200:
        assert len(response.json()) == 1 and API_KEY not in response.text


def test_delivery_list_filters_by_status(provider, client, people, send):
    send(event_id="ok-1")
    provider["mode"]("reject")
    send(event_id="rejected-1")
    failed = client.get(url("/notifications/deliveries?status=failed"), headers=people["admin"]["headers"]).json()
    assert [d["status"] for d in failed] == ["failed"]
    assert client.get(url("/notifications/deliveries?status=lost"), headers=people["admin"]["headers"]).status_code == 400


@pytest.mark.parametrize("role, expected", [("employee", 200), ("admin", 200), ("auditor", 200), ("analyst", 403)])
def test_deliveries_of_one_notification_follow_its_ownership(provider, client, people, send, role, expected):
    item = send()  # the employee's notification
    assert client.get(url(f"/notifications/{item['id']}/deliveries"), headers=people[role]["headers"]).status_code == expected


def test_deliveries_of_a_missing_notification_is_404(client, people):
    assert client.get(url("/notifications/9999/deliveries"), headers=people["admin"]["headers"]).status_code == 404


@pytest.mark.parametrize("role", ["auditor", "analyst", "employee"])
def test_only_administrators_trigger_a_retry(provider, client, people, role):
    assert client.post(url("/notifications/deliveries/retry"), headers=people[role]["headers"]).status_code == 403


def test_deleting_a_notification_removes_its_deliveries(provider, client, people, send):
    item = send()
    client.delete(url(f"/notifications/{item['id']}"), headers=people["admin"]["headers"])
    assert deliveries() == []


# ---------------------------------------------------------------- configuration

@pytest.mark.parametrize("env, value", [("NOTIFICATION_PROVIDER", "carrier-pigeon"), ("NOTIFICATION_PROVIDER_URL", "mock-provider:8010"), ("NOTIFICATION_PROVIDER_API_KEY", "short")])
def test_bad_provider_settings_stop_the_service_at_startup(provider, database, monkeypatch, env, value):
    monkeypatch.setenv(env, value)
    with pytest.raises(RuntimeError):
        with TestClient(notifications.app):
            pass


# ---------------------------------------------------------------- the mock provider itself

def test_mock_provider_requires_its_api_key(provider):
    remote = TestClient(mock_provider.app)
    body = {"channel": "email", "to": "a@example.test", "subject": "s", "body": "b"}
    assert remote.post("/v1/messages", json=body).status_code == 401
    assert remote.post("/v1/messages", json=body, headers={"X-Api-Key": "x" * 20}).status_code == 401
    assert remote.post("/v1/messages", json=body, headers={"X-Api-Key": API_KEY}).status_code == 202


def test_mock_provider_rejects_unknown_simulation_modes(provider):
    remote = TestClient(mock_provider.app)
    assert remote.post("/v1/simulate", json={"mode": "explode"}, headers={"X-Api-Key": API_KEY}).status_code == 400
    assert remote.get("/health").json()["mode"] == "ok"
