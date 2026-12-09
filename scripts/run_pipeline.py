"""Run the full CommerceIQ pipeline locally WITHOUT Airflow (same steps as the DAG).

    python -m scripts.run_pipeline                    # all steps
    python -m scripts.run_pipeline --from dbt_test    # resume from a step
    python -m scripts.run_pipeline --only refresh_analytics

Stops at the first failing step so invalid analytics are never published.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "orchestration" / "dags"))
from pipeline_steps import STEPS  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--from", dest="start", choices=[s.task_id for s in STEPS])
    p.add_argument("--only", choices=[s.task_id for s in STEPS])
    args = p.parse_args(argv)
    steps = STEPS
    if args.only:
        steps = [s for s in STEPS if s.task_id == args.only]
    elif args.start:
        steps = STEPS[[s.task_id for s in STEPS].index(args.start):]

    run_id = os.getenv("COMMERCEIQ_RUN_ID") or f"local__{datetime.now(UTC):%Y%m%dT%H%M%S}__{uuid.uuid4().hex[:6]}"
    venv_bin = Path(sys.executable).parent
    env = {**os.environ, "COMMERCEIQ_RUN_ID": run_id, "CQ_PY": sys.executable,
           "CQ_DBT": str(venv_bin / "dbt") if (venv_bin / "dbt").exists() else (shutil.which("dbt") or "dbt")}
    py = [sys.executable, "-m", "scripts.pipeline_status"]
    subprocess.run([*py, "start", run_id, "local_runner"], cwd=ROOT, env=env, check=True)
    timings = {}
    for step in steps:
        print(f"==> {step.task_id}: {step.description}", flush=True)
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(["bash", "-c", step.command], cwd=ROOT, env=env, timeout=step.timeout_minutes * 60)
        except subprocess.TimeoutExpired:
            proc = subprocess.CompletedProcess(step.command, returncode=124)
        timings[step.task_id] = round(time.perf_counter() - t0, 1)
        if proc.returncode != 0:
            subprocess.run([*py, "failed", run_id, f"step {step.task_id} exited {proc.returncode}"], cwd=ROOT, env=env)
            print(f"FAILED at {step.task_id} (exit {proc.returncode}); downstream steps not run.", file=sys.stderr)
            return proc.returncode
    subprocess.run([*py, "success", run_id], cwd=ROOT, env=env, check=True)
    print(json.dumps({"run_id": run_id, "step_seconds": timings, "total_seconds": round(sum(timings.values()), 1)}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
