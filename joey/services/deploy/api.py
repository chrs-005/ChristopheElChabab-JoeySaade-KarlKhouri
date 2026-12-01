"""api.py METHOD PORT PATH [fields...]: one request as the bootstrap administrator; prints status and compact JSON.
The password comes from the environment and the token is never printed."""
import json, os, sys
import httpx
method, port, path, *fields = sys.argv[1:]
base = f"http://127.0.0.1:{port}"
prefix = "/api/Karl-Khouri" if port in ("8107", "8108", "8109") else "/api/Joey-Saade"
token = httpx.post("http://127.0.0.1:8101/api/Joey-Saade/users/login", json={"username_or_email": os.environ["BOOTSTRAP_ADMIN_USERNAME"], "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"]}).json()["access_token"]
r = httpx.request(method, base + prefix + path, headers={"Authorization": f"Bearer {token}"})
body = r.json()
if fields:
    pick = lambda d: {k: d.get(k) for k in fields}
    body = [pick(x) for x in body] if isinstance(body, list) else pick(body)
print(f"{method} :{port}{prefix}{path} -> {r.status_code}")
print(json.dumps(body, indent=None)[:600])
