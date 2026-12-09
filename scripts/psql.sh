#!/usr/bin/env bash
# Open psql against the local docker warehouse (uses .env credentials).
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; [ -f .env ] && . ./.env; set +a
export PGPASSWORD="${WAREHOUSE_PASSWORD:-commerceiq_local_dev}"
if command -v psql >/dev/null 2>&1; then
  exec psql -h "${WAREHOUSE_HOST:-localhost}" -p "${WAREHOUSE_PORT:-5433}" -U "${WAREHOUSE_USER:-commerceiq}" -d "${WAREHOUSE_DB:-commerceiq}" "$@"
else
  exec docker compose exec -T warehouse psql -U commerceiq -d commerceiq "$@"
fi
