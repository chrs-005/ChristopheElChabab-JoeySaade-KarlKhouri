"""Print the rate-limit counters and rate_limited audit events from the shared database.

Runs inside the users container:  Get-Content joey/services/deploy/ratelimit_state.py | docker compose exec -T users python -
"""
import json
import sqlite3
import time

conn = sqlite3.connect("/data/sprint2.db")
print("rate_limits (bucket, hits, seconds since the window started):")
for bucket, hits, start in conn.execute("SELECT bucket, hits, window_start FROM rate_limits ORDER BY bucket"):
    print(f"  {bucket:<40} {hits:>4}   {round(time.time() - start):>4} s")
print("rate_limited audit events in the outbox:")
for payload, delivered in conn.execute("SELECT payload_json, delivered_at FROM outbox WHERE payload_json LIKE '%rate_limited%' ORDER BY id"):
    event = json.loads(payload)
    print(f"  {event['occurred_at'][:19]}  {event['description']:<48} {'delivered to audit-logs' if delivered else 'pending (next delivery run)'}")
