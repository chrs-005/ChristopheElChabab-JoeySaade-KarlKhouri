"""Signed-in flow across the deployed containers, through host ports only. Secrets come from the environment and
are never printed; tokens are shown only by length."""
import os, sys, time
import httpx

U, A, N, L, R = (f"http://127.0.0.1:{p}" for p in (8101, 8102, 8103, 8107, 8109))
J, K = "/api/Joey-Saade", "/api/Karl-Khouri"
stamp = time.strftime("%H%M%S")

def show(step, response, detail=""):
    print(step)
    print(f"    {response.request.method} {str(response.request.url).replace('http://127.0.0.1:', ':')} -> {response.status_code}  {detail}")

def bearer(token):
    return {"Authorization": f"Bearer {token}"}

login = httpx.post(f"{U}{J}/users/login", json={"username_or_email": os.environ["BOOTSTRAP_ADMIN_USERNAME"], "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"]})
admin = bearer(login.json()["access_token"])
admin_id = httpx.get(f"{U}{J}/users/{os.environ['BOOTSTRAP_ADMIN_USERNAME']}", headers=admin).json()["id"]
show("1. administrator signs in on Users (8101)", login, "token: <hidden>")

asset = httpx.post(f"{A}{J}/assets", headers=admin, json={"name": f"Mail Server {stamp}", "type": "Server", "ip_address": "10.0.0.10", "operating_system": "Ubuntu 24.04", "department": "IT", "owner_id": admin_id, "location": "Beirut DC", "criticality": "High"})
show("2. Assets (8102) accepts the Users token", asset, f"asset id {asset.json().get('id')}")

username, password = f"demo.employee.{stamp}", "SecurePassword123"
reg = httpx.post(f"{U}{J}/users/register", json={"full_name": "Demo Employee", "username": username, "email": f"{username}@example.com", "password": password, "department": "IT"})
uid = reg.json()["id"]
show("3. a new employee registers on Users", reg, f"user id {uid}")

me = httpx.post(f"{U}{J}/users/login", json={"username_or_email": username, "password": password})
employee = bearer(me.json()["access_token"])
for _ in range(20):
    inbox = httpx.get(f"{N}{J}/notifications/user/{uid}", headers=employee)
    if inbox.json():
        break
    time.sleep(0.5)
show("4. Users -> notifications:8003 delivered the welcome", inbox, f"{[n['title'] + ' / ' + n['event_id'] for n in inbox.json()]}")

for _ in range(20):
    logs = httpx.get(f"{L}{K}/logs/search", params={"subject_id": str(uid)}, headers=admin)
    if logs.json():
        break
    time.sleep(0.5)
show("5. Users -> audit-logs:8007 recorded the registration", logs, f"{[(x['action'], x['related_service']) for x in logs.json()]}")

assets_audit = httpx.get(f"{L}{K}/logs/search", params={"subject_id": str(asset.json().get('id')), "action": "asset_created"}, headers=admin)
show("6. the asset creation is in the audit log too", assets_audit, f"{len(assets_audit.json())} event(s)")

summary = httpx.get(f"{R}{K}/reports/summary", headers=admin, timeout=30)
body = summary.json()
available = [s for s in ("users", "assets", "threats", "vulnerabilities", "incidents", "activity") if body.get(s) is not None]
show("7. Reports (8109) reads users:8001 and assets:8002", summary, f"available: {available}")
print(f"    unavailable (Christophe's containers not deployed yet): {[(u['source'], u['status']) for u in body['unavailable']]}")
