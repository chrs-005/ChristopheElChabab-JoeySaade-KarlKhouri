"""Third-party notification provider integration (Joey Saade, Sprint II enhancement for Notifications).

Every in-app notification can also be sent as an e-mail through an external provider. The in-app notification is
always stored first; the provider copy is a second channel recorded in notification_deliveries, so an outage at the
provider never makes notification creation fail.

Settings (environment):
    NOTIFICATION_PROVIDER                 "mock" sends through the provider API below; "none" (default) disables it
    NOTIFICATION_PROVIDER_URL             base URL of the provider, e.g. http://mock-provider:8010
    NOTIFICATION_PROVIDER_API_KEY         provider API key (sent as X-Api-Key; never stored or logged)
    NOTIFICATION_PROVIDER_TIMEOUT         seconds per call, default 3
    NOTIFICATION_PROVIDER_MAX_ATTEMPTS    attempts before a delivery is marked failed, default 3
    NOTIFICATION_PROVIDER_BACKOFF_SECONDS first retry delay, doubled after each failure, default 10

Outcomes of one attempt:
    2xx                                   sent; the provider's message id is kept
    408, 429, 5xx, timeout, refused       temporary: retried after the backoff until the attempts run out
    other 4xx                             permanent (e.g. recipient rejected): failed at once, never retried
Each delivery sends Idempotency-Key "notification-<id>-email", so a retry after a lost answer can never produce a
second e-mail. A delivery is claimed (status "sending" with a lease) before the call, so two workers never send the
same row; a lease left behind by a crashed worker expires and the row is picked up again.
"""
import os
import time

import httpx

from .common import db, now, queue_audit

CHANNEL = "email"
LEASE_SECONDS = 60


def kind():
    return os.getenv("NOTIFICATION_PROVIDER", "none").strip().lower()


def enabled():
    return kind() == "mock"


def _number(name, default, cast=float):
    try:
        return cast(os.getenv(name, default))
    except ValueError:
        return cast(default)


def check_settings():
    if kind() not in ("mock", "none"):
        raise RuntimeError("NOTIFICATION_PROVIDER must be 'mock' or 'none'")
    if enabled():
        if not os.getenv("NOTIFICATION_PROVIDER_URL", "").startswith(("http://", "https://")):
            raise RuntimeError("NOTIFICATION_PROVIDER_URL must be an http(s) URL when the provider is enabled")
        if len(os.getenv("NOTIFICATION_PROVIDER_API_KEY", "")) < 16:
            raise RuntimeError("NOTIFICATION_PROVIDER_API_KEY must contain at least 16 characters")


def queue(conn, notification_id):
    """Record a pending e-mail delivery for a new notification (same transaction as the notification)."""
    if not enabled():
        return None
    recipient = conn.execute("SELECT u.email FROM notifications n JOIN users u ON u.id=n.user_id WHERE n.id=?", (notification_id,)).fetchone()[0]
    stamp = now()
    return conn.execute(
        "INSERT OR IGNORE INTO notification_deliveries(notification_id,channel,provider,recipient,status,attempts,next_attempt_at,created_at,updated_at) "
        "VALUES(?,?,?,?,'pending',0,?,?,?)", (notification_id, CHANNEL, kind(), recipient, time.time(), stamp, stamp)).lastrowid


def _claim(limit):
    current = time.time()
    with db() as conn:
        rows = conn.execute(
            "SELECT d.*, n.title, n.message, n.severity, n.type FROM notification_deliveries d JOIN notifications n ON n.id=d.notification_id "
            "WHERE (d.status='pending' AND d.next_attempt_at<=?) OR (d.status='sending' AND d.next_attempt_at<=?) ORDER BY d.id LIMIT ?",
            (current, current, limit)).fetchall()
        claimed = []
        for row in rows:
            # The lease: next_attempt_at doubles as "sending until"; a worker that dies leaves it to expire.
            if conn.execute("UPDATE notification_deliveries SET status='sending', next_attempt_at=?, updated_at=? WHERE id=? AND status=? AND next_attempt_at=?",
                            (current + LEASE_SECONDS, now(), row["id"], row["status"], row["next_attempt_at"])).rowcount:
                claimed.append(dict(row))
    return claimed


def _send(delivery):
    """One provider call. Returns ("sent", message_id) | ("retry", reason) | ("failed", reason)."""
    message = {"channel": CHANNEL, "to": delivery["recipient"], "subject": f"[{delivery['severity']}] {delivery['title']}",
               "body": delivery["message"], "reference": f"notification-{delivery['notification_id']}"}
    headers = {"X-Api-Key": os.getenv("NOTIFICATION_PROVIDER_API_KEY", ""), "Idempotency-Key": f"notification-{delivery['notification_id']}-{CHANNEL}"}
    url = os.getenv("NOTIFICATION_PROVIDER_URL", "").rstrip("/") + "/v1/messages"
    try:
        response = httpx.post(url, json=message, headers=headers, timeout=_number("NOTIFICATION_PROVIDER_TIMEOUT", "3"))
    except httpx.TimeoutException:
        return "retry", "provider timed out"
    except httpx.HTTPError:
        return "retry", "provider unreachable"
    if 200 <= response.status_code < 300:
        try:
            return "sent", str(response.json()["id"])[:100]
        except (ValueError, KeyError, TypeError):
            return "retry", "provider answered without a message id"
    code = response.json().get("error", "") if response.headers.get("content-type", "").startswith("application/json") else ""
    reason = f"provider returned {response.status_code}{' ' + str(code)[:60] if code else ''}"
    if response.status_code in (408, 429) or response.status_code >= 500:
        return "retry", reason
    return "failed", reason


def deliver_due(limit=50):
    """Send every delivery that is due; returns counts per outcome. Safe to run from several workers at once."""
    if not enabled():
        return {"sent": 0, "retry": 0, "failed": 0}
    counts = {"sent": 0, "retry": 0, "failed": 0}
    max_attempts = _number("NOTIFICATION_PROVIDER_MAX_ATTEMPTS", "3", int)
    backoff = _number("NOTIFICATION_PROVIDER_BACKOFF_SECONDS", "10")
    for delivery in _claim(limit):
        outcome, detail = _send(delivery)
        attempts = delivery["attempts"] + 1
        if outcome == "retry" and attempts >= max_attempts:
            outcome = "failed"
        with db() as conn:
            if outcome == "sent":
                conn.execute("UPDATE notification_deliveries SET status='sent', attempts=?, provider_message_id=?, last_error=NULL, updated_at=? WHERE id=?",
                             (attempts, detail, now(), delivery["id"]))
            elif outcome == "retry":
                conn.execute("UPDATE notification_deliveries SET status='pending', attempts=?, next_attempt_at=?, last_error=?, updated_at=? WHERE id=?",
                             (attempts, time.time() + backoff * 2 ** (attempts - 1), detail, now(), delivery["id"]))
            else:
                conn.execute("UPDATE notification_deliveries SET status='failed', attempts=?, last_error=?, updated_at=? WHERE id=?",
                             (attempts, detail, now(), delivery["id"]))
                queue_audit(conn, "notification_delivery_failed", None, "notifications", related_service="notifications",
                            subject_id=delivery["notification_id"], severity="Warning", description=f"E-mail delivery failed after {attempts} attempt(s): {detail}")
        counts[outcome] += 1
    return counts


def requeue_failed():
    """Put failed deliveries back in the queue (administrator action after a provider outage); returns how many."""
    with db() as conn:
        return conn.execute("UPDATE notification_deliveries SET status='pending', attempts=0, next_attempt_at=?, updated_at=? WHERE status='failed'",
                            (time.time(), now())).rowcount
