#!/bin/sh
set -eu
if [ "${DEMO_MODE:-}" != "true" ] || [ "${DEMO_SEED:-}" != "true" ]; then
  echo "Demo image requires explicit demo mode and initialization" >&2
  exit 1
fi
# Refuse existing unmarked databases before any migration runs.
python -m app.demo_seed preflight
alembic upgrade head
python -m app.demo_seed seed
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-10000}" --workers 1 --limit-concurrency 64
