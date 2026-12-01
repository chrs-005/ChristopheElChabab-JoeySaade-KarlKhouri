"""Generate Joey Saade's Sprint II Postman collection: requirement 5 status codes for Users, Assets and Notifications.

Run from the repository root:  python postman/generate_joey_sprint2.py
Writes postman/joey-sprint2.collection.json and postman/joey-sprint2.environment.template.json (no tokens).
The base URLs point at the Compose deployment's host ports (8101-8103). joey/services/deploy/postman_env.py fills a
private copy of the environment with demo-account tokens; that copy is never committed.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def request(name, method, base, path, token=None, body=None, expect=None, description="", checks=()):
    item = {"name": name, "request": {"method": method, "header": [], "url": f"{{{{{base}}}}}{path}", "description": description}}
    if token:
        item["request"]["auth"] = {"type": "bearer", "bearer": [{"key": "token", "value": f"{{{{{token}}}}}", "type": "string"}]}
    else:
        item["request"]["auth"] = {"type": "noauth"}
    if body is not None:
        item["request"]["body"] = {"mode": "raw", "raw": json.dumps(body, indent=2), "options": {"raw": {"language": "json"}}}
        item["request"]["header"].append({"key": "Content-Type", "value": "application/json"})
    tests = []
    if expect:
        tests.append(f"pm.test('Status {expect}', () => pm.response.to.have.status({expect}));")
        if expect >= 400:
            tests.append("pm.test('Error body has status and message', () => { const b = pm.response.json(); "
                         "pm.expect(b.status).to.eql('error'); pm.expect(b.message).to.be.a('string'); });")
    tests.extend(checks)
    if tests:
        item["event"] = [{"listen": "test", "script": {"type": "text/javascript", "exec": tests}}]
    return item


def folder(name, items, description=""):
    return {"name": name, "description": description, "item": items}


SAFE_500 = "pm.test('No internal details', () => pm.expect(pm.response.json()).to.eql({status: 'error', message: 'Internal server error'}));"
RETRY_503 = ("pm.test('Retry-After header and generic body', () => { pm.response.to.have.header('Retry-After'); "
             "pm.expect(pm.response.json()).to.eql({status: 'error', message: 'Service temporarily unavailable, please retry later'}); });")
UNAVAILABLE = ("Controlled fault: before sending, the shared database file is made unreadable with "
               "`docker exec -u root users chmod 000 /data/sprint2.db`, and restored straight after with `chmod 644`. "
               "SQLite reports `unable to open database file`; the service answers 503 with Retry-After because the same "
               "request succeeds once the database is reachable again.")


def schema_fault(table):
    return (f"Controlled fault: before sending, the `{table}` table is renamed in the shared database "
            f"(`ALTER TABLE {table} RENAME TO {table}_hidden`) and renamed back straight after. SQLite reports "
            "`no such table`, a fault that retrying cannot fix, so the service answers a generic 500 and logs the detail.")


REGISTRATION = {"full_name": "Postman Demo", "username": "postman.demo", "email": "postman.demo@example.com",
                "password": "SecurePassword123", "department": "IT"}

users = folder("Requirement 5 - Users and Identity Management", [
    request("400 invalid email and password", "POST", "usersUrl", "/users/register", body={**REGISTRATION, "email": "not-an-email", "password": "short"}, expect=400),
    request("400 missing required field (email)", "POST", "usersUrl", "/users/register", body={k: v for k, v in REGISTRATION.items() if k != "email"}, expect=400,
            checks=["pm.test('Names the missing field', () => pm.expect(pm.response.json().errors[0].field).to.eql('body.email'));"]),
    request("401 missing token", "GET", "usersUrl", "/users", expect=401),
    request("401 wrong password", "POST", "usersUrl", "/users/login", body={"username_or_email": "{{employeeUsername}}", "password": "WrongPassword999"}, expect=401),
    request("403 employee cannot list users", "GET", "usersUrl", "/users", "employeeToken", expect=403),
    request("403 registration cannot assign a privileged role", "POST", "usersUrl", "/users/register", body={**REGISTRATION, "role": "Security Administrator"}, expect=403),
    request("404 user does not exist", "GET", "usersUrl", "/users/no.such.user", "adminToken", expect=404),
    request("500 schema fault (controlled)", "POST", "usersUrl", "/users/register", body=REGISTRATION, expect=500, description=schema_fault("user_id_allocations"), checks=[SAFE_500]),
    request("503 database unavailable (controlled)", "GET", "usersUrl", "/users", "adminToken", expect=503, description=UNAVAILABLE, checks=[RETRY_503]),
])

ASSET = {"name": "Postman Server", "type": "Server", "ip_address": "10.0.0.20", "operating_system": "Ubuntu 24.04",
         "department": "IT", "owner_id": "{{employeeId}}", "location": "Beirut DC", "criticality": "High"}


def asset_body(**change):
    raw = json.dumps({**ASSET, **change}, indent=2)
    return raw.replace('"{{employeeId}}"', "{{employeeId}}")


assets = folder("Requirement 5 - Asset Management", [
    request("400 invalid IP address", "POST", "assetsUrl", "/assets", "adminToken", {}, 400),
    request("400 owner does not exist", "POST", "assetsUrl", "/assets", "adminToken", {}, 400),
    request("401 missing token", "GET", "assetsUrl", "/assets", expect=401),
    request("403 analyst cannot create assets", "POST", "assetsUrl", "/assets", "analystToken", {}, 403),
    request("404 asset does not exist", "GET", "assetsUrl", "/assets/999999", "adminToken", expect=404),
    request("500 schema fault (controlled)", "GET", "assetsUrl", "/assets/{{assetId}}/history", "adminToken", expect=500, description=schema_fault("asset_history"), checks=[SAFE_500]),
    request("503 database unavailable (controlled)", "GET", "assetsUrl", "/assets", "adminToken", expect=503, description=UNAVAILABLE, checks=[RETRY_503]),
])
# owner_id is a number, so these bodies are written as raw text with the variable unquoted.
for item, change in zip([assets["item"][0], assets["item"][1], assets["item"][3]], [{"ip_address": "999.1.1.1"}, {"owner_id": 999999}, {}]):
    item["request"]["body"]["raw"] = asset_body(**change)

NOTE = {"user_id": "{{employeeId}}", "title": "Postman check", "message": "Requirement 5 demonstration", "type": "Security Alert", "severity": "Low"}


def note_body(**change):
    return json.dumps({**NOTE, **change}, indent=2).replace('"{{employeeId}}"', "{{employeeId}}")


notifications = folder("Requirement 5 - Notification and Alert Management", [
    request("400 invalid notification type", "POST", "notificationsUrl", "/notifications", "adminToken", {}, 400),
    request("400 recipient does not exist", "POST", "notificationsUrl", "/notifications", "adminToken", {}, 400),
    request("401 missing token", "GET", "notificationsUrl", "/notifications/search", expect=401),
    request("403 employee cannot search all notifications", "GET", "notificationsUrl", "/notifications/search", "employeeToken", expect=403),
    request("404 notification does not exist", "GET", "notificationsUrl", "/notifications/999999", "adminToken", expect=404),
    request("500 schema fault (controlled)", "GET", "notificationsUrl", "/notifications/search", "adminToken", expect=500, description=schema_fault("notifications"), checks=[SAFE_500]),
    request("503 database unavailable (controlled)", "GET", "notificationsUrl", "/notifications/search", "adminToken", expect=503, description=UNAVAILABLE, checks=[RETRY_503]),
])
for item, change in zip([notifications["item"][0], notifications["item"][1]], [{"type": "Spam"}, {}]):
    body = note_body(**change)
    if not change:
        body = body.replace("{{employeeId}}", "999999")
    item["request"]["body"]["raw"] = body

LIMIT_HEADERS = "pm.test('Login limit headers', () => { pm.response.to.have.header('X-RateLimit-Limit'); pm.response.to.have.header('X-RateLimit-Remaining'); });"
RETRY = "pm.test('Retry-After header', () => pm.response.to.have.header('Retry-After'));"
rate_limiting = folder("Enhancement - Rate limiting (Users)", [
    request("Rate limit 1 - wrong password (send 5 times)", "POST", "usersUrl", "/users/login",
            body={"username_or_email": "{{employeeUsername}}", "password": "WrongPassword999"},
            description="Send five times within five minutes: each answer is 401 and X-RateLimit-Remaining counts down 4, 3, 2, 1, 0.",
            checks=["pm.test('401 or 429', () => pm.expect(pm.response.code).to.be.oneOf([401, 429]));", LIMIT_HEADERS]),
    request("Rate limit 2 - right password while blocked", "POST", "usersUrl", "/users/login",
            body={"username_or_email": "{{employeeUsername}}", "password": "{{demoPassword}}"}, expect=429,
            description="Right after the five failures: the correct password is refused too until the window ends (Retry-After).", checks=[RETRY]),
    request("Rate limit 3 - registration flood (send 4 times)", "POST", "usersUrl", "/users/register",
            body={"full_name": "Flood Test", "username": "flood{{$randomInt}}", "email": "flood{{$randomInt}}@example.com", "password": "SecurePassword123", "department": "IT"},
            description="Three registrations per minute per address are accepted (201); the fourth is 429.",
            checks=["pm.test('201 or 429', () => pm.expect(pm.response.code).to.be.oneOf([201, 429]));"]),
], "Users and Identity Management enhancement: per-address and per-account limits with 429, Retry-After and X-RateLimit headers.")

READY_SHAPE = "pm.test('All five checks reported', () => pm.expect(Object.keys(pm.response.json().checks)).to.include.members(['configuration', 'database', 'disk']));"
health_checks = folder("Enhancement - Health and readiness (Assets)", [
    request("Health 1 - liveness", "GET", "assetsRoot", "/health", expect=200,
            description="Liveness: answers while the process runs. No authentication and no database access.",
            checks=["pm.test('status ok', () => pm.expect(pm.response.json().status).to.eql('ok'));"]),
    request("Health 2 - readiness (all checks pass)", "GET", "assetsRoot", "/ready", expect=200,
            description="Readiness: configuration, database (with latency), schema, outbox backlog and disk space.",
            checks=["pm.test('ready', () => pm.expect(pm.response.json().ready).to.eql(true));", READY_SHAPE]),
    request("Health 3 - readiness while the database is unreachable", "GET", "assetsRoot", "/ready", expect=503,
            description=UNAVAILABLE.replace("the service answers 503 with Retry-After because the same request succeeds once the database is reachable again.", "readiness fails the database check and answers 503 with Retry-After."),
            checks=["pm.test('Retry-After header', () => pm.response.to.have.header('Retry-After'));",
                    "pm.test('database check failed', () => pm.expect(pm.response.json().checks.database.status).to.eql('fail'));"]),
    request("Health 4 - liveness while the database is unreachable", "GET", "assetsRoot", "/health", expect=200,
            description="Same controlled fault: liveness still answers 200, so an orchestrator does not restart a process that only waits for its database."),
    request("Health 5 - readiness while a table is missing", "GET", "assetsRoot", "/ready", expect=503,
            description=schema_fault("asset_history").replace("so the service answers a generic 500 and logs the detail.", "so readiness fails the schema check and names the missing table."),
            checks=["pm.test('schema check failed', () => pm.expect(pm.response.json().checks.schema.status).to.eql('fail'));"]),
], "Asset Management enhancement: /health (liveness) and /ready (readiness) outside the API prefix, no authentication.")

NEW_NOTE = {"user_id": "{{employeeId}}", "title": "Suspicious login from a new country", "message": "Review the sign-in from 203.0.113.7",
            "type": "Security Alert", "severity": "High"}
SAVE_ID = "pm.test('Saved notification id', () => { const id = pm.response.json().id; pm.expect(id).to.be.a('number'); pm.environment.set('notificationId', id); });"
provider_folder = folder("Enhancement - Third-party notification provider (Notifications)", [
    request("Provider 1 - create a notification", "POST", "notificationsUrl", "/notifications", "adminToken", {}, 201,
            description="The in-app notification is stored, and an e-mail copy is queued for the external provider (mock-provider:8010).", checks=[SAVE_ID]),
    request("Provider 2 - its e-mail delivery (sent)", "GET", "notificationsUrl", "/notifications/{{notificationId}}/deliveries", "adminToken", expect=200,
            checks=["pm.test('sent with a provider message id', () => { const d = pm.response.json()[0]; pm.expect(d.status).to.eql('sent'); pm.expect(d.provider_message_id).to.match(/^msg_/); });"]),
    request("Provider 3 - create during a provider outage", "POST", "notificationsUrl", "/notifications", "adminToken", {}, 201,
            description="Run while the provider container is stopped (docker compose stop mock-provider): creation still succeeds.", checks=[SAVE_ID]),
    request("Provider 4 - delivery waiting for a retry", "GET", "notificationsUrl", "/notifications/{{notificationId}}/deliveries", "adminToken", expect=200,
            checks=["pm.test('pending with the reason', () => { const d = pm.response.json()[0]; pm.expect(d.status).to.eql('pending'); pm.expect(d.last_error).to.be.a('string'); });"]),
    request("Provider 5 - pending deliveries (auditor)", "GET", "notificationsUrl", "/notifications/deliveries?status=pending", "auditorToken", expect=200),
    request("Provider 6 - retry after the provider is back", "POST", "notificationsUrl", "/notifications/deliveries/retry?include_failed=true", "adminToken", expect=200,
            description="Run after docker compose start mock-provider: due and failed deliveries are sent now. The background retry loop (every 15 s) may already have sent them, so sent can be 0.",
            checks=["pm.test('counts reported', () => pm.expect(pm.response.json()).to.have.all.keys('requeued', 'sent', 'retry', 'failed'));"]),
    request("Provider 7 - the same delivery after recovery", "GET", "notificationsUrl", "/notifications/{{notificationId}}/deliveries", "adminToken", expect=200,
            checks=["pm.test('sent after retry', () => { const d = pm.response.json()[0]; pm.expect(d.status).to.eql('sent'); pm.expect(d.attempts).to.be.above(1); });"]),
], "Notification and Alert Management enhancement: e-mail copies through an external provider with retries, backoff and idempotency keys.")
for item in (provider_folder["item"][0], provider_folder["item"][2]):
    item["request"]["body"]["raw"] = json.dumps(NEW_NOTE, indent=2).replace('"{{employeeId}}"', "{{employeeId}}")

for prefix, group in (("Users", users), ("Assets", assets), ("Notifications", notifications)):
    for item in group["item"]:
        item["name"] = f"{prefix} {item['name']}"

collection = {
    "info": {"_postman_id": "6a0f3c2e-5b1d-4e7a-9c2f-3d5e7a9b1c4d", "name": "Joey Saade - Sprint II", "description": "Requirement 5 error handling and the three enhancements for Users, Assets and Notifications against the Compose deployment (host ports 8101-8103). Every error body is {status: 'error', message}.",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "item": [users, assets, notifications, rate_limiting, health_checks, provider_folder],
}
environment = {"id": "8c1e2d3f-4a5b-4c6d-8e7f-9a0b1c2d3e4f", "name": "Joey Saade - Sprint II (Compose)", "values": [
    {"key": "usersUrl", "value": "http://127.0.0.1:8101/api/Joey-Saade", "enabled": True},
    {"key": "assetsUrl", "value": "http://127.0.0.1:8102/api/Joey-Saade", "enabled": True},
    {"key": "notificationsUrl", "value": "http://127.0.0.1:8103/api/Joey-Saade", "enabled": True},
    {"key": "assetsRoot", "value": "http://127.0.0.1:8102", "enabled": True},
    *({"key": key, "value": "", "type": "secret" if key.endswith(("Token", "Password")) else "default", "enabled": True}
      for key in ("adminToken", "analystToken", "auditorToken", "employeeToken", "employeeUsername", "employeeId", "assetId", "demoPassword", "notificationId")),
]}

(ROOT / "joey-sprint2.collection.json").write_text(json.dumps(collection, indent=2) + "\n", encoding="utf-8")
(ROOT / "joey-sprint2.environment.template.json").write_text(json.dumps(environment, indent=2) + "\n", encoding="utf-8")
print("wrote joey-sprint2.collection.json and joey-sprint2.environment.template.json")
