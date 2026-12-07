"""Print a JSON snapshot of what the SolarAIM API now serves (read-only).

    docker compose exec -T backend python - < northbound-sim/scripts/api_snapshot.py

Signs in as master with SEED_MASTER_PASSWORD from the container env; the
password and token are never printed.
"""

import json
import os
import urllib.request

API = os.environ.get("API", "http://127.0.0.1:8000").rstrip("/")


def call(path: str, token: str | None = None, body: dict | None = None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(f"{API}{path}", data=None if body is None else json.dumps(body).encode(),
                                 method="GET" if body is None else "POST", headers=headers)
    with urllib.request.urlopen(req, timeout=600) as resp:
        return json.loads(resp.read())


token = call("/api/v1/auth/login", body={"username": "master", "password": os.environ["SEED_MASTER_PASSWORD"]})["access_token"]
plants = call("/api/v1/plants", token)
plant = plants[0] if isinstance(plants, list) else plants["items"][0]
pid = plant["id"]
inverters = call(f"/api/v1/plants/{pid}/inverters", token)
cycles = call(f"/api/v1/plants/{pid}/cycles", token)
rows = cycles if isinstance(cycles, list) else cycles.get("items", cycles)
snapshot = {
    "source_health": call("/api/v1/operations/source-health", token),
    "plant": plant,
    "inverters": [{k: i.get(k) for k in ("code", "name", "active")} for i in (inverters if isinstance(inverters, list) else inverters.get("items", []))],
    "latest": call(f"/api/v1/plants/{pid}/latest", token),
    "plant_reading": call(f"/api/v1/plants/{pid}/plant-reading", token),
    "cycles_recent": rows[:8] if isinstance(rows, list) else rows,
}
print(json.dumps(snapshot, indent=2, default=str))
