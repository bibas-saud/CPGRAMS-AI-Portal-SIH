#!/usr/bin/env bash
# Render start command: migrate, seed demo data once, then serve.
set -euo pipefail

python -m alembic upgrade head
python -m app.scripts.seed_demo --if-empty

exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}"
