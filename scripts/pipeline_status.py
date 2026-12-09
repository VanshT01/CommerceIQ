"""Mark a pipeline run as started / succeeded / failed in audit.pipeline_runs.

    python -m scripts.pipeline_status start <run_id> [trigger]
    python -m scripts.pipeline_status success <run_id>
    python -m scripts.pipeline_status failed <run_id> [message]
"""
from __future__ import annotations

import sys

from commerceiq.db import get_engine
from ingestion.load_postgres import ensure_run, finish_run, init_warehouse


def main(argv: list[str]) -> None:
    action, run_id, *rest = argv
    engine = get_engine()
    init_warehouse(engine)
    if action == "start":
        ensure_run(engine, run_id, rest[0] if rest else "cli")
    elif action == "success":
        ensure_run(engine, run_id)
        finish_run(engine, run_id, "success")
    elif action == "failed":
        ensure_run(engine, run_id)
        finish_run(engine, run_id, "failed", " ".join(rest)[:2000] or None)
    else:
        raise SystemExit(f"unknown action {action}")


if __name__ == "__main__":
    main(sys.argv[1:])
