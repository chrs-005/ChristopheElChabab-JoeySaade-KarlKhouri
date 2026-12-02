"""Generate Karl Khouri's Sprint II Postman collection: requirement 5 status codes and the three enhancements.

Run from the repository root:  python postman/generate_karl_sprint2.py
Writes postman/karl-sprint2.collection.json and postman/karl-sprint2.environment.template.json (no tokens).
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
SAFE_503 = ("pm.test('Retry-After 5 and no internal details', () => { pm.expect(pm.response.headers.get('Retry-After')).to.eql('5'); "
            "pm.expect(pm.response.json()).to.eql({status: 'error', message: 'Service temporarily unavailable, please retry later'}); });")
UNAVAILABLE = ("Controlled fault, not a debug endpoint: before sending, the shared database file is made unreadable with "
               "`docker exec -u root audit-logs sh -c 'chmod 000 /data/sprint2.db'`, and restored afterwards with `chmod 644`. "
               "Team rule: a database that cannot be reached is temporary, so the answer is 503 with Retry-After.")


def schema_fault(table):
    return ("Controlled fault that retrying cannot fix, not a debug endpoint: before sending, a table this request needs is renamed with "
            f"`docker exec audit-logs python -c \"import sqlite3; c=sqlite3.connect('/data/sprint2.db'); c.execute('ALTER TABLE {table} RENAME TO {table}_hidden'); c.commit()\"`, "
            "and renamed back afterwards. The answer is a generic 500; the detail goes only to the server log.")


audit = folder("Requirement 5 - Security Audit Logging", [
    request("400 invalid request body (action format)", "POST", "auditUrl", "/logs", "adminToken", {"action": "Bad Action", "description": "Manual note"}, 400),
    request("400 invalid search filter (severity)", "GET", "auditUrl", "/logs/search?severity=Loud", "adminToken", expect=400),
    request("401 missing token", "GET", "auditUrl", "/logs", expect=401),
    request("403 analyst cannot list all logs", "GET", "auditUrl", "/logs", "analystToken", expect=403),
    request("404 log entry does not exist", "GET", "auditUrl", "/logs/999999", "adminToken", expect=404),
    request("500 unexpected error (controlled schema fault)", "GET", "auditUrl", "/logs/1", "adminToken", expect=500, description=schema_fault("audit_logs"), checks=[SAFE_500]),
    request("503 database unavailable (controlled fault)", "GET", "auditUrl", "/logs", "adminToken", expect=503, description=UNAVAILABLE, checks=[SAFE_503]),
])

playbooks = folder("Requirement 5 - Security Playbooks", [
    request("400 invalid category", "POST", "playbookUrl", "/playbooks", "adminToken",
            {"name": "Phishing response", "description": "Contain a phishing campaign", "category": "Weather", "severity": "High", "steps": []}, 400),
    request("400 missing required field (description)", "POST", "playbookUrl", "/playbooks", "adminToken",
            {"name": "Phishing response", "category": "Phishing", "severity": "High"}, 400),
    request("401 missing token", "GET", "playbookUrl", "/playbooks", expect=401),
    request("403 analyst cannot create playbooks", "POST", "playbookUrl", "/playbooks", "analystToken",
            {"name": "Phishing response", "description": "Contain a phishing campaign", "category": "Phishing", "severity": "High", "steps": []}, 403),
    request("404 playbook does not exist", "GET", "playbookUrl", "/playbooks/999999", "adminToken", expect=404),
    request("500 unexpected error (controlled schema fault)", "GET", "playbookUrl", "/playbooks", "adminToken", expect=500, description=schema_fault("playbooks"), checks=[SAFE_500]),
    request("503 database unavailable (controlled fault)", "GET", "playbookUrl", "/playbooks", "adminToken", expect=503, description=UNAVAILABLE, checks=[SAFE_503]),
])

reports = folder("Requirement 5 - Security Reports", [
    request("400 invalid date filter", "GET", "reportUrl", "/reports/assets?start_date=yesterday", "adminToken", expect=400),
    request("401 missing token", "GET", "reportUrl", "/reports/summary", expect=401),
    request("403 analyst cannot generate reports", "GET", "reportUrl", "/reports/summary", "analystToken", expect=403),
    request("404 unknown report", "GET", "reportUrl", "/reports/weather", "adminToken", expect=404),
    request("500 unexpected error (controlled schema fault)", "GET", "reportUrl", "/reports/activity", "adminToken", expect=500, description=schema_fault("outbox"), checks=[SAFE_500]),
    request("503 database unavailable (controlled fault)", "GET", "reportUrl", "/reports/summary", "adminToken", expect=503, description=UNAVAILABLE, checks=[SAFE_503]),
    request("503 threats service unavailable (upstream)", "GET", "reportUrl", "/reports/threats", "adminToken", expect=503,
            description="Christophe's Threats container is not running in this deployment, so the upstream call fails."),
])

breaker = folder("Enhancement - Circuit breaker (Reports)", [
    request("Activity report", "GET", "reportUrl", "/reports/activity", "adminToken",
            description="Run while the audit-logs container is stopped (503, then circuit open), and again after it restarts (200)."),
    request("Circuit breaker states", "GET", "reportUrl", "/reports/circuits", "auditorToken", expect=200),
])

caching = folder("Enhancement - Caching (Audit Logging)", [
    request("Search failed logins (administrator)", "GET", "auditUrl", "/logs/search?action=login_failed", "adminToken", expect=200,
            checks=["pm.test('X-Cache header present', () => pm.expect(pm.response.headers.get('X-Cache')).to.be.oneOf(['HIT', 'MISS']));"]),
    request("Search failed logins (auditor)", "GET", "auditUrl", "/logs/search?action=login_failed", "auditorToken", expect=200),
    request("Full listing (20,000 entries)", "GET", "auditUrl", "/logs", "adminToken", expect=200),
    request("Add a manual log entry", "POST", "auditUrl", "/logs", "adminToken", {"action": "login_failed", "description": "Manual entry to show invalidation", "severity": "Warning"}, 201),
    request("Analyst still cannot list logs", "GET", "auditUrl", "/logs", "analystToken", expect=403),
    request("Cache counters", "GET", "auditUrl", "/logs/cache", "auditorToken", expect=200),
])

alerts = folder("Enhancement - Incomplete workflow alerts (Playbooks)", [
    request("Create playbook with a step for the analyst", "POST", "playbookUrl", "/playbooks", "adminToken",
            {"name": "Ransomware containment", "description": "Isolate infected hosts", "category": "Ransomware", "severity": "Critical",
             "steps": [{"title": "Isolate host", "description": "Disconnect the infected laptop from the network", "assigned_to": "{{analystIdNumber}}"}]}, 201,
            checks=["pm.environment.set('actionId', pm.response.json().actions[0].id);"]),
    request("Run the overdue check", "POST", "playbookUrl", "/actions/alerts/scan", "adminToken", expect=200),
    request("Alerts sent", "GET", "playbookUrl", "/actions/alerts", "auditorToken", expect=200),
    request("Analyst's notifications", "GET", "notificationUrl", "/notifications/user/{{analystId}}", "analystToken", expect=200),
])

collection = {
    "info": {"name": "Karl Khouri - Sprint II (requirement 5 and enhancements)",
             "description": "Security Audit Logging, Security Playbook and Response Automation, Security Reports.",
             "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
    "item": [audit, playbooks, reports, breaker, caching, alerts],
}
text = json.dumps(collection, indent=2).replace('\\"{{analystIdNumber}}\\"', "{{analystId}}")  # a number in the raw JSON body
assert "analystIdNumber" not in text
(ROOT / "karl-sprint2.collection.json").write_text(text + "\n", encoding="utf-8")
environment = {"name": "Karl Khouri - Sprint II (template)", "values": [
    {"key": key, "value": value, "type": kind, "enabled": True} for key, value, kind in [
        ("auditUrl", "http://localhost:8107/api/Karl-Khouri", "default"), ("playbookUrl", "http://localhost:8108/api/Karl-Khouri", "default"),
        ("reportUrl", "http://localhost:8109/api/Karl-Khouri", "default"), ("notificationUrl", "http://localhost:8103/api/Joey-Saade", "default"),
        ("analystId", "", "default"), ("adminToken", "", "secret"), ("analystToken", "", "secret"), ("auditorToken", "", "secret"),
        ("employeeToken", "", "secret")]]}
(ROOT / "karl-sprint2.environment.template.json").write_text(json.dumps(environment, indent=2) + "\n", encoding="utf-8")
print("written")
