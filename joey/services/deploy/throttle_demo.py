"""Send N requests to GET /users as the administrator and summarise the answers (general API throttling demo).

    python joey/services/deploy/throttle_demo.py 125
"""
import collections
import os
import sys

import httpx

USERS = "http://127.0.0.1:8101/api/Joey-Saade"
count = int(sys.argv[1]) if len(sys.argv) > 1 else 125
token = httpx.post(f"{USERS}/users/login", json={"username_or_email": os.environ["BOOTSTRAP_ADMIN_USERNAME"], "password": os.environ["BOOTSTRAP_ADMIN_PASSWORD"]}).json()["access_token"]
codes, first_blocked, already = collections.Counter(), None, None
with httpx.Client(headers={"Authorization": f"Bearer {token}"}) as client:
    for n in range(1, count + 1):
        response = client.get(f"{USERS}/users")
        codes[response.status_code] += 1
        if already is None and "x-ratelimit-remaining" in response.headers:
            # Requests this address had already made in the current window, including this script's sign-in.
            already = int(response.headers["x-ratelimit-limit"]) - int(response.headers["x-ratelimit-remaining"]) - 1
        if response.status_code == 429 and first_blocked is None:
            first_blocked = (n, response)
print(f"requests already counted in this window before the loop (sign-in included): {already}")
print(f"{count} x GET /users as the administrator -> " + ", ".join(f"{code}: {total}" for code, total in sorted(codes.items())))
if first_blocked:
    n, response = first_blocked
    keep = ("retry-after", "x-ratelimit-limit", "x-ratelimit-remaining", "x-ratelimit-reset")
    print(f"first 429 at request {n}: {response.json()}")
    print("  " + "  ".join(f"{k}={response.headers[k]}" for k in keep if k in response.headers))
