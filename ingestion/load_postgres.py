"""Idempotent, transactional bulk loading of validated Parquet data into PostgreSQL ``raw``.

For each source (parents first):
1. ``CREATE TABLE IF NOT EXISTS raw.<source>`` from the declarative spec, with a primary key on the
   natural key (or on the source record number when the file has no natural key).
2. If the same file checksum was already loaded successfully and the table row count still matches,
   the source is skipped (``skipped_unchanged``) unless ``force=True``.
3. Otherwise, in ONE transaction: ``COPY`` the frame into a temporary table, ``INSERT ... ON CONFLICT
   DO UPDATE`` only rows whose values changed, and delete raw rows that no longer exist in the
   source. A failure at any point rolls the whole source back, leaving the previous state intact.

Re-running the loader therefore never duplicates rows: unchanged data produces 0 inserts,
0 updates and 0 deletes. Every attempt is written to ``audit.ingestion_file_audit``.
"""
from __future__ import annotations

import io
import json
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from commerceiq.config import PROJECT_ROOT, get_settings
from commerceiq.db import get_engine
from commerceiq.logging import get_logger
from ingestion.parquet_export import read_manifest
from ingestion.schemas import LOAD_ORDER, METADATA_COLUMNS, PG_TYPES, SOURCES, SourceSpec

log = get_logger("ingestion.load")


@dataclass
class LoadResult:
    source: str
    status: str
    rows_loaded: int
    inserted: int = 0
    updated: int = 0
    deleted: int = 0
    duration_s: float = 0.0


def init_warehouse(engine: Engine) -> None:
    sql = (PROJECT_ROOT / "warehouse" / "init.sql").read_text()
    with engine.begin() as conn:
        conn.exec_driver_sql(sql)


def create_table_sql(spec: SourceSpec) -> str:
    cols = [f'"{c}" {PG_TYPES[t]}' for c, t in spec.columns.items()]
    cols += [f'"{c}" {ddl}' for c, ddl in METADATA_COLUMNS.items()]
    pk = ", ".join(f'"{c}"' for c in spec.key_columns)
    return (f"CREATE TABLE IF NOT EXISTS raw.{spec.table} (\n  " + ",\n  ".join(cols) +
            f",\n  CONSTRAINT pk_raw_{spec.table} PRIMARY KEY ({pk})\n)")


def ensure_run(engine: Engine, run_id: str, trigger: str = "cli") -> None:
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO audit.pipeline_runs (run_id, trigger, status) VALUES (:r, :t, 'running')
            ON CONFLICT (run_id) DO NOTHING"""), {"r": run_id, "t": trigger})


def record_step(engine: Engine, run_id: str, step: str, payload: dict) -> None:
    with engine.begin() as conn:
        conn.execute(text("""
            UPDATE audit.pipeline_runs SET steps = steps || jsonb_build_object(CAST(:s AS text), CAST(:p AS jsonb))
            WHERE run_id = :r"""), {"s": step, "p": json.dumps(payload, default=str), "r": run_id})


def finish_run(engine: Engine, run_id: str, status: str, error: str | None = None) -> None:
    with engine.begin() as conn:
        conn.execute(text("""UPDATE audit.pipeline_runs SET status=:s, finished_at=now(), error_message=:e
                             WHERE run_id=:r"""), {"s": status, "e": error, "r": run_id})


def _already_loaded(engine: Engine, spec: SourceSpec, checksum: str) -> bool:
    with engine.connect() as conn:
        row = conn.execute(text("""
            SELECT rows_loaded FROM audit.ingestion_file_audit
            WHERE source_name=:n AND file_checksum=:c AND status IN ('success')
            ORDER BY finished_at DESC LIMIT 1"""), {"n": spec.name, "c": checksum}).first()
        if row is None:
            return False
        current = conn.execute(text(f"SELECT count(*) FROM raw.{spec.table}")).scalar_one()
        return int(current) == int(row.rows_loaded)


def _frame_to_copy_buffer(df: pd.DataFrame) -> io.StringIO:
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False, na_rep="\\N", date_format="%Y-%m-%d %H:%M:%S")
    buf.seek(0)
    return buf


def upsert_frame(engine: Engine, spec: SourceSpec, df: pd.DataFrame, *, checksum: str, run_id: str,
                 fail_after_copy: Callable[[], None] | None = None) -> tuple[int, int, int]:
    """Synchronise raw.<table> with ``df`` inside a single transaction. Returns (ins, upd, del)."""
    data_cols = ["_source_row_number", *spec.columns]
    key = list(spec.key_columns)
    col_list = ", ".join(f'"{c}"' for c in data_cols)
    tmp_defs = ", ".join([f'"_source_row_number" BIGINT'] + [f'"{c}" {PG_TYPES[t]}' for c, t in spec.columns.items()])
    non_key = [c for c in data_cols if c not in key]
    set_clause = ", ".join(f'"{c}" = EXCLUDED."{c}"' for c in non_key)
    distinct_lhs = ", ".join(f't."{c}"' for c in non_key)
    distinct_rhs = ", ".join(f'EXCLUDED."{c}"' for c in non_key)
    key_list = ", ".join(f'"{c}"' for c in key)
    key_join = " AND ".join(f't."{c}" = s."{c}"' for c in key)

    raw_conn = engine.raw_connection()
    try:
        cur = raw_conn.cursor()
        cur.execute(create_table_sql(spec))
        cur.execute(f"CREATE TEMP TABLE tmp_load ({tmp_defs}) ON COMMIT DROP")
        cur.copy_expert(f"COPY tmp_load ({col_list}) FROM STDIN WITH (FORMAT csv, NULL '\\N')",
                        _frame_to_copy_buffer(df[data_cols]))
        if fail_after_copy is not None:
            fail_after_copy()  # test hook used to prove transactional rollback
        cur.execute(f"""
            INSERT INTO raw.{spec.table} AS t ({col_list}, _source_file, _source_checksum, _pipeline_run_id, _loaded_at)
            SELECT {col_list}, %s, %s, %s, now() FROM tmp_load
            ON CONFLICT ({key_list}) DO UPDATE SET {set_clause},
                _source_file = EXCLUDED._source_file, _source_checksum = EXCLUDED._source_checksum,
                _pipeline_run_id = EXCLUDED._pipeline_run_id, _loaded_at = now()
            WHERE ({distinct_lhs}) IS DISTINCT FROM ({distinct_rhs})
            RETURNING (xmax = 0) AS inserted""", (spec.filename, checksum, run_id))
        flags = [r[0] for r in cur.fetchall()]
        inserted, updated = sum(flags), len(flags) - sum(flags)
        cur.execute(f"DELETE FROM raw.{spec.table} t WHERE NOT EXISTS (SELECT 1 FROM tmp_load s WHERE {key_join})")
        deleted = cur.rowcount
        raw_conn.commit()
        return inserted, updated, deleted
    except Exception:
        raw_conn.rollback()
        raise
    finally:
        raw_conn.close()


def write_quarantine_records(engine: Engine, name: str, checksum: str, run_id: str, rejected: pd.DataFrame) -> None:
    if rejected.empty:
        return
    rows = [{"n": name, "c": checksum, "rn": int(r["_source_row_number"]), "rr": r["reject_reason"],
             "rec": json.dumps({k: (None if pd.isna(v) else str(v)) for k, v in r.items()}), "r": run_id}
            for _, r in rejected.iterrows()]
    with engine.begin() as conn:
        conn.execute(text("""
            INSERT INTO audit.quarantine_records (source_name, file_checksum, source_row_number, reject_reason, record, run_id)
            VALUES (:n, :c, :rn, :rr, CAST(:rec AS jsonb), :r)
            ON CONFLICT (source_name, file_checksum, source_row_number) DO NOTHING"""), rows)


def load_source(engine: Engine, name: str, df: pd.DataFrame, meta: dict, run_id: str, force: bool = False) -> LoadResult:
    spec = SOURCES[name]
    started = datetime.now(UTC)
    t0 = time.perf_counter()
    with engine.begin() as conn:
        conn.exec_driver_sql(create_table_sql(spec))
        audit_id = conn.execute(text("""
            INSERT INTO audit.ingestion_file_audit (run_id, source_name, source_file, file_checksum, started_at,
                rows_read, rows_rejected, status)
            VALUES (:r, :n, :f, :c, :s, :rr, :rj, 'running') RETURNING audit_id"""),
            {"r": run_id, "n": name, "f": spec.filename, "c": meta["source_checksum"], "s": started,
             "rr": meta["rows_read"], "rj": meta["rows_rejected"]}).scalar_one()
    try:
        if not force and _already_loaded(engine, spec, meta["source_checksum"]):
            result = LoadResult(name, "skipped_unchanged", rows_loaded=len(df))
        else:
            ins, upd, dele = upsert_frame(engine, spec, df, checksum=meta["source_checksum"], run_id=run_id)
            result = LoadResult(name, "success", rows_loaded=len(df), inserted=ins, updated=upd, deleted=dele)
        result.duration_s = time.perf_counter() - t0
        with engine.begin() as conn:
            conn.execute(text("""
                UPDATE audit.ingestion_file_audit SET finished_at=now(), rows_loaded=:l, rows_inserted=:i,
                    rows_updated=:u, rows_deleted=:d, duration_s=:t, status=:s WHERE audit_id=:a"""),
                {"l": result.rows_loaded, "i": result.inserted, "u": result.updated, "d": result.deleted,
                 "t": round(result.duration_s, 3), "s": result.status, "a": audit_id})
        log.info("source loaded", extra={"source": name, **{k: v for k, v in result.__dict__.items() if k != "source"}})
        return result
    except Exception as exc:
        with engine.begin() as conn:
            conn.execute(text("""UPDATE audit.ingestion_file_audit SET finished_at=now(), status='failed',
                                 error_message=:e, duration_s=:t WHERE audit_id=:a"""),
                         {"e": str(exc)[:2000], "t": round(time.perf_counter() - t0, 3), "a": audit_id})
        log.exception("source load failed", extra={"source": name})
        raise


def load_from_parquet(run_id: str, processed_dir: Path | None = None, force: bool = False,
                      engine: Engine | None = None) -> list[LoadResult]:
    engine = engine or get_engine()
    processed = processed_dir or get_settings().processed_dir
    manifest = read_manifest(processed)
    init_warehouse(engine)
    ensure_run(engine, run_id)
    results = []
    for name in LOAD_ORDER:
        meta = manifest["sources"][name]
        df = pd.read_parquet(processed / meta["parquet_file"])
        rejected_path = processed / "_rejected" / f"{name}.parquet"
        if rejected_path.exists():
            write_quarantine_records(engine, name, meta["source_checksum"], run_id, pd.read_parquet(rejected_path))
        results.append(load_source(engine, name, df, meta, run_id, force=force))
    return results
