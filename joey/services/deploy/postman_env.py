"""Fill a private copy of postman/joey-sprint2.environment.template.json for the running Compose deployment.

Usage (repository root, deployment up, bootstrap administrator created):
    python joey/services/deploy/postman_env.py <output.json>

Creates demo accounts (one per non-administrator role, password DEMO_PASSWORD), an asset and a notification if they do
not exist yet, signs every account in and writes their tokens into <output.json>. The administrator's password is read
from the environment (BOOTSTRAP_ADMIN_*) and never printed. Tokens expire after one hour. Keep <output.json> out of Git.
"""
import json
import os
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[3]
USERS, ASSETS, NOTES = "http://127.0.0.1:8101/api/Joey-Saade", "http://127.0.0.1:8102/api/Joey-Saade", "http://127.0.0.1:8103/api/Joey-Saade"
DEMO_PASSWORD = "DemoPassword2026"
DEMO = {"analyst": "Security Analyst", "auditor": "Security Auditor", "employee": "Regular Employee"}


def login(username, password):
    response = httpx.post(f"{USERS}/users/login", json={"username_or_email": username, "password": password})
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def main(output):
    admin = login(os.environ["BOOTSTRAP_ADMIN_USERNAME"], os.environ["BOOTSTRAP_ADMIN_PASSWORD"])
    values = {"adminToken": admin["Authorization"][7:]}
    for key, role in DEMO.items():
        username = f"demo.{key}"
        found = httpx.get(f"{USERS}/users/{username}", headers=admin)
        if found.status_code == 404:
            created = httpx.post(f"{USERS}/users/register", json={"full_name": f"Demo {role}", "username": username, "email": f"{username}@example.com", "password": DEMO_PASSWORD, "department": "Security"})
            created.raise_for_status()
            user = created.json()
            if role != "Regular Employee":
                httpx.patch(f"{USERS}/users/{user['id']}/admin", headers=admin, json={"role": role}).raise_for_status()
        else:
            user = found.json()
        values[f"{key}Token"] = login(username, DEMO_PASSWORD)["Authorization"][7:]
        if key == "employee":
            values["employeeId"], values["employeeUsername"] = str(user["id"]), username
    listed = httpx.get(f"{ASSETS}/assets", headers=admin).json()
    asset = listed[0] if listed else httpx.post(f"{ASSETS}/assets", headers=admin, json={"name": "Demo Mail Server", "type": "Server", "ip_address": "10.0.0.30", "operating_system": "Ubuntu 24.04", "department": "IT", "owner_id": int(values["employeeId"]), "location": "Beirut DC", "criticality": "High"}).json()
    values["assetId"] = str(asset["id"])
    values["demoPassword"] = DEMO_PASSWORD
    template = json.loads((ROOT / "postman" / "joey-sprint2.environment.template.json").read_text(encoding="utf-8"))
    for entry in template["values"]:
        if entry["key"] in values:
            entry["value"] = values[entry["key"]]
    Path(output).write_text(json.dumps(template, indent=2), encoding="utf-8")
    print(f"environment written with {len(values)} values (tokens not shown)")


if __name__ == "__main__":
    main(sys.argv[1])
