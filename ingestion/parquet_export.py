"""Write validated, typed source data to Parquet (snappy) plus a manifest.

The Parquet layer is the hand-off between validation and warehouse loading: the loader reads
these files instead of re-parsing CSVs, and they are also the input to the optional S3 adapter.
"""
from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from commerceiq.config import get_settings
from commerceiq.logging import get_logger
from ingestion.validate_sources import ValidatedSource

log = get_logger("ingestion.parquet")

MANIFEST = "_manifest.json"


def export_parquet(sources: dict[str, ValidatedSource], run_id: str, out_dir: Path | None = None) -> dict:
    out = out_dir or get_settings().processed_dir
    out.mkdir(parents=True, exist_ok=True)
    entries = {}
    for name, vs in sources.items():
        path = out / f"{name}.parquet"
        table = pa.Table.from_pandas(vs.valid, preserve_index=False)
        pq.write_table(table, path, compression="snappy")
        if len(vs.rejected):
            (out / "_rejected").mkdir(exist_ok=True)
            vs.rejected.astype(str).to_parquet(out / "_rejected" / f"{name}.parquet", index=False)
        else:
            (out / "_rejected" / f"{name}.parquet").unlink(missing_ok=True)
        entries[name] = {
            "parquet_file": path.name,
            "source_file": vs.spec.filename,
            "source_checksum": vs.checksum,
            "rows_read": vs.rows_read,
            "rows_valid": len(vs.valid),
            "rows_rejected": len(vs.rejected),
            "csv_bytes": vs.path.stat().st_size,
            "parquet_bytes": path.stat().st_size,
        }
        log.info("parquet written", extra={"source": name, "rows": len(vs.valid), "bytes": path.stat().st_size})
    manifest = {"run_id": run_id, "created_at": datetime.now(UTC).isoformat(), "sources": entries}
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2))
    return manifest


def read_manifest(out_dir: Path | None = None) -> dict:
    path = (out_dir or get_settings().processed_dir) / MANIFEST
    if not path.exists():
        raise FileNotFoundError(f"{path} not found - run the export-parquet step first")
    return json.loads(path.read_text())
