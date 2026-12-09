"""Command-line entry point for the ingestion pipeline.

    python -m ingestion.pipeline download         # acquire dataset into data/raw/olist
    python -m ingestion.pipeline validate         # schema/type/key/FK validation (fails on blocking issues)
    python -m ingestion.pipeline profile          # write reports/data_quality_report.{md,json}
    python -m ingestion.pipeline export-parquet   # validated typed data -> data/processed/*.parquet
    python -m ingestion.pipeline load [--force]   # Parquet -> PostgreSQL raw schema (idempotent)
    python -m ingestion.pipeline run              # all of the above in order

The run id is taken from COMMERCEIQ_RUN_ID (Airflow passes its run id) or generated.
"""
from __future__ import annotations

import argparse
import json
import os
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

from commerceiq.config import get_settings
from commerceiq.db import get_engine
from commerceiq.logging import get_logger
from ingestion import download_data, load_postgres, parquet_export, validate_sources

log = get_logger("ingestion.pipeline")


def new_run_id() -> str:
    return os.getenv("COMMERCEIQ_RUN_ID") or f"cli__{datetime.now(UTC):%Y%m%dT%H%M%S}__{uuid.uuid4().hex[:6]}"


def step_validate(raw_dir: Path | None = None) -> dict:
    sources, fk = validate_sources.validate_all(raw_dir)
    report = validate_sources.build_quality_report(sources, fk)
    out = get_settings().reports_dir / "validation"
    out.mkdir(parents=True, exist_ok=True)
    summary = {n: {"valid": s["valid_rows"], "rejected": s["rejected_rows"]} for n, s in report["sources"].items()}
    (out / "validation_results.json").write_text(json.dumps(
        {"generated_at": datetime.now(UTC).isoformat(), "summary": summary, "foreign_keys": report["foreign_keys"],
         "blocking_failures": report["blocking_failures"]}, indent=2))
    if report["blocking_failures"]:
        raise SystemExit(f"Validation failed: {report['blocking_failures']}")
    return summary


def step_profile(raw_dir: Path | None = None) -> Path:
    sources, fk = validate_sources.validate_all(raw_dir)
    report = validate_sources.build_quality_report(sources, fk)
    path = get_settings().reports_dir / "data_quality_report.md"
    path.write_text(validate_sources.render_quality_markdown(report))
    path.with_suffix(".json").write_text(json.dumps(report, indent=2, default=str))
    log.info("profiling report written", extra={"path": str(path)})
    return path


def step_export(run_id: str, raw_dir: Path | None = None) -> dict:
    sources, _ = validate_sources.validate_all(raw_dir)
    blocking = validate_sources.blocking_failures(sources)
    if blocking:
        raise SystemExit(f"Refusing to export: {blocking}")
    validate_sources.write_quarantine(sources, run_id)
    return parquet_export.export_parquet(sources, run_id)


def step_load(run_id: str, force: bool = False) -> list[dict]:
    results = load_postgres.load_from_parquet(run_id, force=force)
    return [r.__dict__ for r in results]


def run_all(force_load: bool = False, source_dir: Path | None = None) -> str:
    run_id = new_run_id()
    t0 = time.perf_counter()
    download_data.acquire(source_dir)
    engine = get_engine()
    load_postgres.init_warehouse(engine)
    load_postgres.ensure_run(engine, run_id)
    try:
        timings = {}
        for name, fn in [("validate", lambda: step_validate()), ("profile", lambda: str(step_profile())),
                         ("export_parquet", lambda: step_export(run_id)["sources"]),
                         ("load_raw", lambda: step_load(run_id, force_load))]:
            s = time.perf_counter()
            out = fn()
            timings[name] = round(time.perf_counter() - s, 3)
            load_postgres.record_step(engine, run_id, name, {"seconds": timings[name], "output": out})
        load_postgres.record_step(engine, run_id, "ingestion_total", {"seconds": round(time.perf_counter() - t0, 3)})
        log.info("ingestion complete", extra={"run_id": run_id, "timings": timings})
        return run_id
    except BaseException as exc:
        load_postgres.finish_run(engine, run_id, "failed", str(exc)[:2000])
        raise


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download")
    d.add_argument("--source-dir", type=Path)
    d.add_argument("--force", action="store_true")
    sub.add_parser("validate")
    sub.add_parser("profile")
    sub.add_parser("export-parquet")
    ld = sub.add_parser("load")
    ld.add_argument("--force", action="store_true", help="re-sync even if the file checksum was already loaded")
    r = sub.add_parser("run")
    r.add_argument("--force-load", action="store_true")
    r.add_argument("--source-dir", type=Path)
    r.add_argument("--finish", action="store_true", help="mark the pipeline run successful at the end")
    args = parser.parse_args(argv)

    if args.cmd == "download":
        download_data.acquire(args.source_dir, force=args.force)
    elif args.cmd == "validate":
        print(json.dumps(step_validate(), indent=2))
    elif args.cmd == "profile":
        print(step_profile())
    elif args.cmd == "export-parquet":
        step_export(new_run_id())
    elif args.cmd == "load":
        run_id = new_run_id()
        engine = get_engine()
        load_postgres.init_warehouse(engine)
        load_postgres.ensure_run(engine, run_id)
        # When an orchestrator owns the run (COMMERCEIQ_RUN_ID set), only record this step; the
        # orchestrator marks the overall run as success/failed. Standalone CLI runs close their own run.
        owned = os.getenv("COMMERCEIQ_RUN_ID") is None
        try:
            results = step_load(run_id, args.force)
            print(json.dumps(results, indent=2))
            load_postgres.record_step(engine, run_id, "load_raw", {"sources": results})
            if owned:
                load_postgres.finish_run(engine, run_id, "success")
        except BaseException as exc:
            load_postgres.finish_run(engine, run_id, "failed", str(exc)[:2000])
            raise
    elif args.cmd == "run":
        run_id = run_all(args.force_load, args.source_dir)
        # Standalone invocations own their run and close it; under an orchestrator (COMMERCEIQ_RUN_ID set)
        # later steps still follow, so the run is only closed when --finish is passed.
        if args.finish or os.getenv("COMMERCEIQ_RUN_ID") is None:
            load_postgres.finish_run(get_engine(), run_id, "success")
        print(run_id)


if __name__ == "__main__":
    main()
