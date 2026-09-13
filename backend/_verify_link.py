import httpx

BASE = "http://localhost:8000"
c = httpx.Client(timeout=60)
mid = "CRG-2026-89689"

cur = c.get(f"{BASE}/officer/complaints/{mid}").json()
print("current link_status:", cur["link_status"], "| primary:", cur["primary_complaint_id"])

if cur["link_status"] is None:
    print("confirm:", c.post(f"{BASE}/officer/complaints/{mid}/link/confirm").json())

detail = c.get(f"{BASE}/officer/complaints/{mid}").json()
print("after -> link_status:", detail["link_status"], "| possibly_related:", detail["possibly_related"])
print("primary priority:", c.get(f"{BASE}/officer/complaints/CRG-2026-60445").json()["live_priority"])
