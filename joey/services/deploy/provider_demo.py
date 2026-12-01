"""Third-party provider demonstration against the running Compose deployment, one step per call.

    python joey/services/deploy/provider_demo.py send        create a notification, show its delivery (sent)
    python joey/services/deploy/provider_demo.py outage      (provider stopped) create one, show it waiting
    python joey/services/deploy/provider_demo.py recover     (provider back) retry, show the same delivery sent
    python joey/services/deploy/provider_demo.py provider    the provider's own message list (inside the network)

The administrator signs in with the BOOTSTRAP_ADMIN_* values from the environment; no token or key is printed.
The id of the outage notification is kept in a small state file next to this script's temporary folder.
"""
import json
import os
import sys
import tempfile
from pathlib import Path

import httpx

USERS, NOTES, PREFIX = "http://127.0.0.1:8101", "http://127.0.0.1:8103", "/api/Joey-Saade"
STATE = Path(tempfile.gettempdir()) / "joey-provider-demo.json"
KEEP = ("id", "notification_id", "channel", "recipient", "status", "attempts", "provider_message_id", "last_error")


def admin():
    token = httpx.post(f"{USERS}{PREFIX}/users/login", json={"username_or_email": os.environ["BOOTSTRAP_ADMIN_USERNAME"], "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"]}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def show(label, response, rows=None):
    print(f"{label}\n  {response.request.method} {str(response.request.url).replace('http://127.0.0.1:', ':')} -> {response.status_code}")
    body = response.json()
    for row in rows if rows is not None else ([body] if isinstance(body, dict) else body):
        print("  " + json.dumps({k: row[k] for k in KEEP if k in row} if "notification_id" in row else row))


def create(headers, title):
    employee = httpx.get(f"{USERS}{PREFIX}/users/demo.employee", headers=headers).json()["id"]
    body = {"user_id": employee, "title": title, "message": "Review the sign-in from 203.0.113.7", "type": "Security Alert", "severity": "High"}
    response = httpx.post(f"{NOTES}{PREFIX}/notifications", headers=headers, json=body)
    show("create notification", response, [{k: response.json()[k] for k in ("id", "user_id", "title", "status")}])
    return response.json()["id"]


def deliveries(headers, note_id, label):
    """Wait until the background attempt after the 201 has finished (status no longer 'sending'), then show it."""
    import time
    for _ in range(40):
        response = httpx.get(f"{NOTES}{PREFIX}/notifications/{note_id}/deliveries", headers=headers)
        if response.json() and response.json()[0]["status"] != "sending":
            break
        time.sleep(0.25)
    show(label, response)


def main(step):
    headers = admin()
    if step == "send":
        deliveries(headers, create(headers, "Suspicious login from a new country"), "its e-mail delivery")
    elif step == "outage":
        note_id = create(headers, "Malware detected on a workstation")
        STATE.write_text(json.dumps({"id": note_id}))
        deliveries(headers, note_id, "its e-mail delivery while the provider is down")
    elif step == "recover":
        note_id = json.loads(STATE.read_text())["id"]
        show("administrator retry (include failed)", httpx.post(f"{NOTES}{PREFIX}/notifications/deliveries/retry?include_failed=true", headers=headers))
        deliveries(headers, note_id, "the same delivery after recovery")
    elif step == "provider":
        show("deliveries recorded by Notifications (latest 5)", httpx.get(f"{NOTES}{PREFIX}/notifications/deliveries", headers=headers),
             httpx.get(f"{NOTES}{PREFIX}/notifications/deliveries", headers=headers).json()[:5])


if __name__ == "__main__":
    main(sys.argv[1])
