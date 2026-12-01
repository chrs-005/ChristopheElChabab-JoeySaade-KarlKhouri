"""Print the mock provider's received messages; runs inside the notifications container (same network and key).
    Get-Content joey/services/deploy/provider_messages.py | docker compose exec -T notifications python -
"""
import os
import httpx

messages = httpx.get("http://mock-provider:8010/v1/messages", headers={"X-Api-Key": os.environ["NOTIFICATION_PROVIDER_API_KEY"]}).json()
print(f"mock-provider has accepted {len(messages)} message(s); latest first:")
for m in messages[:5]:
    print(f"  {m['id']}  to={m['to']}  subject={m['subject']!r}  idempotency_key={m['idempotency_key']}")
