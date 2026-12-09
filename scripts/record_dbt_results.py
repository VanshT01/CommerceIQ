"""Persist dbt node results (target/run_results.json) into audit.dbt_results for the dashboard."""
from __future__ import annotations

import json
import os
import sys

from sqlalchemy import text

from commerceiq.config import PROJECT_ROOT
from commerceiq.db import get_engine
from ingestion.load_postgres import init_warehouse


def main(command: str) -> int:
    path = PROJECT_ROOT / "dbt_commerceiq" / "target" / "run_results.json"
    rr = json.loads(path.read_text())
    meta = rr["metadata"]
    rows = [{
        "inv": meta["invocation_id"], "run": os.getenv("COMMERCEIQ_RUN_ID"), "cmd": command,
        "uid": r["unique_id"], "rt": r["unique_id"].split(".")[0], "st": r["status"],
        "f": r.get("failures"), "t": round(r.get("execution_time") or 0, 3), "msg": (r.get("message") or "")[:1000],
        "gen": meta["generated_at"],
    } for r in rr["results"]]
    engine = get_engine()
    init_warehouse(engine)
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO audit.dbt_results (invocation_id, run_id, command, unique_id, resource_type, status, failures,
                                           execution_time, message, generated_at)
            VALUES (:inv, :run, :cmd, :uid, :rt, :st, :f, :t, :msg, :gen)
            ON CONFLICT (invocation_id, unique_id) DO NOTHING"""), rows)
    print(f"recorded {len(rows)} dbt results ({command})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "build"))
