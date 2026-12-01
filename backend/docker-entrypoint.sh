#!/bin/sh
# Container start for the SolarAIM backend. Used only by the Docker image.
#   1. wait until both databases accept connections
#   2. run the migrations (RUN_MIGRATIONS=false skips this)
#   3. seed the demo plant and the master user when SEED_MASTER_PASSWORD is set
#   4. exec the command (uvicorn on 0.0.0.0:8000 by default)
set -eu

python - <<'PY'
import os
import sys
import time

import psycopg

urls = [os.environ.get("APPLICATION_DATABASE_URL", ""), os.environ.get("TELEMETRY_DATABASE_URL", "")]
if not all(urls):
    sys.exit("APPLICATION_DATABASE_URL and TELEMETRY_DATABASE_URL are required")
deadline = time.monotonic() + float(os.environ.get("DB_WAIT_SECONDS", "60"))
for url in urls:
    dsn = url.replace("postgresql+psycopg://", "postgresql://", 1)
    while True:
        try:
            psycopg.connect(dsn, connect_timeout=3).close()
            break
        except psycopg.Error as exc:
            if time.monotonic() > deadline:
                sys.exit(f"database not reachable: {type(exc).__name__}")
            print("waiting for database...", flush=True)
            time.sleep(2)
print("databases reachable", flush=True)
PY

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
    python -m app.cli migrate
fi

if [ -n "${SEED_MASTER_PASSWORD:-}" ]; then
    python -m app.cli seed
else
    echo "SEED_MASTER_PASSWORD not set: skipping seed (no master user is created)."
fi

exec "$@"
