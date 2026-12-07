"""Confirm every proposed Northbound asset mapping through the SolarAIM API.

This is what pressing **Confirm** on each row of the Asset mappings screen does:
GET /api/v1/operations/asset-mappings, POST each proposal, repeat until there
are no new proposals (plant first, then inverters, then strings).

Run inside the backend container, which already has the seeded password:

    docker compose exec -T backend python - < northbound-sim/scripts/confirm_mappings.py

Env: API (default http://127.0.0.1:8000), SOLARAIM_USER (default master),
SEED_MASTER_PASSWORD. The password and the access token are never printed.

Each GET lists assets from the source (stations, getDevList, getDevRealKpi).
Real-Time Device Data is budgeted per 5 minutes (section 4.2), so after a few
GETs the backend's own limiter makes the next one wait; the timeout is long.
"""

import json
import os
import urllib.request

API = os.environ.get("API", "http://127.0.0.1:8000").rstrip("/")


def request(method: str, path: str, body: dict | None = None, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=900) as resp:
        return json.loads(resp.read())


token = request(
    "POST",
    "/api/v1/auth/login",
    {"username": os.environ.get("SOLARAIM_USER", "master"), "password": os.environ["SEED_MASTER_PASSWORD"]},
)["access_token"]

total: dict[str, int] = {}
for round_no in range(1, 6):
    listing = request("GET", "/api/v1/operations/asset-mappings", token=token)
    proposed = listing["proposed"]
    print(f"round {round_no}: confirmed={len(listing['confirmed'])} proposed={len(proposed)}", flush=True)
    if not proposed:
        break
    for row in proposed:
        confirmed = request(
            "POST",
            "/api/v1/operations/asset-mappings",
            {k: row[k] for k in ("asset_type", "asset_id", "source_key", "source_asset_id")},
            token=token,
        )
        total[row["asset_type"]] = total.get(row["asset_type"], 0) + 1
        if row["asset_type"] != "string":
            print(f"  confirmed {row['asset_type']} {row['code']} -> {confirmed['source_key']}:{confirmed['source_asset_id']}")
print(f"confirmed this run: {total}")
final = request("GET", "/api/v1/operations/asset-mappings", token=token)
by_type: dict[str, int] = {}
for row in final["confirmed"]:
    if row["source_key"] == "northbound":
        by_type[row["asset_type"]] = by_type.get(row["asset_type"], 0) + 1
print(f"northbound mappings now: {by_type}; proposals left: {len(final['proposed'])}")
