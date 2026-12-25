#!/usr/bin/env bash
# Start the shop inside its container: the API first, then the website.
set -euo pipefail

cd /shop/server
python -m alembic upgrade head
if [[ "${DEMO_MODE:-false}" == "true" ]]; then
  python -m seed.load --if-empty
fi

# 127.0.0.1 keeps the API private to this container.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8050 --no-access-log &
python - <<'PY'
import sys, time, urllib.request

# Two minutes, because a free server has only part of a processor.
for _ in range(240):
    try:
        urllib.request.urlopen("http://127.0.0.1:8050/healthz", timeout=1)
        sys.exit(0)
    except OSError:
        time.sleep(0.5)
sys.exit("The API did not start")
PY

cd /shop/web
# Leaves room for the API on a server with 512 MB.
export NODE_OPTIONS="--max-old-space-size=192"
HOST=0.0.0.0 PORT="${PORT:-10000}" node server.js &

# If either one stops, stop the container, so the host starts a fresh one.
wait -n
exit 1
