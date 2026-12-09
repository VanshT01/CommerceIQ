#!/usr/bin/env bash
# End-to-end pipeline smoke test on a SYNTHETIC fixture (CI and local). It never touches the real
# data directories or the main `commerceiq` database: every path and the database are redirected.
#   WAREHOUSE_DB=commerceiq_test scripts/ci_fixture_build.sh
set -euo pipefail
PY="${PY:-python}"
DBT="${DBT:-dbt}"
WORK="${CI_WORK_DIR:-$(mktemp -d)}"
export WAREHOUSE_DB="${WAREHOUSE_DB:-commerceiq_test}"
if [ "$WAREHOUSE_DB" = "commerceiq" ]; then echo "refusing to run the fixture build against the main database" >&2; exit 2; fi
export COMMERCEIQ_RAW_DIR="$WORK/raw" COMMERCEIQ_PROCESSED_DIR="$WORK/processed" COMMERCEIQ_QUARANTINE_DIR="$WORK/quarantine"
export COMMERCEIQ_EXPORTS_DIR="$WORK/exports" COMMERCEIQ_REPORTS_DIR="$WORK/reports" COMMERCEIQ_ARTIFACTS_DIR="$WORK/artifacts"
export COMMERCEIQ_RUN_ID="ci_$(date +%s)" LOG_FORMAT="${LOG_FORMAT:-text}"
mkdir -p "$WORK/reports"

echo "== synthetic fixture -> $WORK"
"$PY" -m tests.fixtures.make_synthetic_olist --out "$COMMERCEIQ_RAW_DIR" --orders "${FIXTURE_ORDERS:-1500}"
"$PY" -c "
from sqlalchemy import text
from commerceiq.db import get_engine
from ingestion.load_postgres import init_warehouse, ensure_run
e = get_engine(); init_warehouse(e); ensure_run(e, '$COMMERCEIQ_RUN_ID', 'ci')"
"$PY" -m ingestion.pipeline validate
"$PY" -m ingestion.pipeline export-parquet
"$PY" -m ingestion.pipeline load
echo "== second load must be a no-op (idempotency)"
"$PY" -m ingestion.pipeline load --force | "$PY" -c "
import json, sys
res = json.load(sys.stdin)
changes = sum(r['inserted'] + r['updated'] + r['deleted'] for r in res)
print('changes on forced reload:', changes); sys.exit(1 if changes else 0)"
cd dbt_commerceiq
"$DBT" build --target ci --profiles-dir . --fail-fast
echo "== fixture pipeline OK"
