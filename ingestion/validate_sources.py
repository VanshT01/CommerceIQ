"""Source discovery, schema validation, type conversion, quarantine and profiling.

Validation outcome per record:
* valid    -> kept, typed, exported to Parquet and loaded to ``raw``.
* rejected -> written to the quarantine area with a reason (never silently dropped).
* flagged  -> kept (it is genuine source data) but counted in the quality report, e.g.
              geolocation points outside Brazil, which are filtered with a documented rule in dbt.

Missing values are classified as *expected* (documented business reasons such as a canceled order
having no delivery date) or *unexpected* (required columns), and only the latter cause rejection.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from commerceiq.config import get_settings
from commerceiq.logging import get_logger
from ingestion.download_data import sha256_file
from ingestion.schemas import LOAD_ORDER, SOURCES, SourceSpec

log = get_logger("ingestion.validate")

TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
# Rough bounding box of Brazil (incl. islands); used to flag implausible geolocation points.
BRAZIL_LAT = (-34.0, 5.5)
BRAZIL_LNG = (-74.5, -28.5)
MAX_REJECT_FRACTION = 0.01  # a source with >1% rejected records fails validation


class SourceDiscoveryError(RuntimeError):
    pass


class SchemaValidationError(RuntimeError):
    pass


@dataclass
class ValidatedSource:
    spec: SourceSpec
    path: Path
    checksum: str
    valid: pd.DataFrame
    rejected: pd.DataFrame  # original string values + reject_reason
    flags: dict[str, int] = field(default_factory=dict)
    profile: dict = field(default_factory=dict)

    @property
    def rows_read(self) -> int:
        return len(self.valid) + len(self.rejected)


# ---------------------------------------------------------------------------------------------
# Discovery & reading
# ---------------------------------------------------------------------------------------------
def discover_sources(raw_dir: Path) -> dict[str, Path]:
    if not raw_dir.is_dir():
        raise SourceDiscoveryError(f"Raw data directory not found: {raw_dir}")
    found, missing = {}, []
    for name, spec in SOURCES.items():
        path = raw_dir / spec.filename
        if path.is_file():
            found[name] = path
        else:
            missing.append(spec.filename)
    if missing:
        raise SourceDiscoveryError(f"Missing expected source files in {raw_dir}: {sorted(missing)}")
    unexpected = sorted(p.name for p in raw_dir.glob("*.csv") if p.name not in {s.filename for s in SOURCES.values()})
    if unexpected:
        log.warning("unexpected csv files ignored", extra={"files": unexpected})
    return found


def read_raw(spec: SourceSpec, path: Path) -> pd.DataFrame:
    """Read every column as text so that type conversion failures can be detected explicitly."""
    df = pd.read_csv(path, dtype=str, keep_default_na=False, na_values=[""], encoding=spec.encoding)
    df.columns = [c.strip() for c in df.columns]
    return df


def validate_header(spec: SourceSpec, df: pd.DataFrame) -> None:
    missing = [c for c in spec.columns if c not in df.columns]
    if missing:
        raise SchemaValidationError(f"{spec.filename}: missing columns {missing}")
    extra = [c for c in df.columns if c not in spec.columns]
    if extra:
        log.warning("extra columns ignored", extra={"source": spec.name, "columns": extra})


# ---------------------------------------------------------------------------------------------
# Type conversion
# ---------------------------------------------------------------------------------------------
def convert_column(series: pd.Series, logical_type: str) -> pd.Series:
    if logical_type == "string":
        return series.str.strip().astype("string")
    if logical_type == "float":
        return pd.to_numeric(series, errors="coerce").astype("float64")
    if logical_type == "int":
        num = pd.to_numeric(series, errors="coerce")
        non_integer = num.notna() & (num != np.floor(num))
        num = num.mask(non_integer)
        return num.astype("Int64")
    if logical_type == "timestamp":
        return pd.to_datetime(series, format=TIMESTAMP_FORMAT, errors="coerce")
    raise ValueError(f"Unknown logical type {logical_type}")


def coerce_types(spec: SourceSpec, raw: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series]:
    """Return the typed frame and a Series of reject reasons ('' for valid rows)."""
    raw = raw[list(spec.columns)].copy()
    typed = pd.DataFrame(index=raw.index)
    reasons = pd.Series("", index=raw.index, dtype=object)
    for col, ltype in spec.columns.items():
        typed[col] = convert_column(raw[col], ltype)
        bad = raw[col].notna() & typed[col].isna()
        reasons = _append_reason(reasons, bad, f"invalid_{ltype}:{col}")
    for col in spec.required:
        reasons = _append_reason(reasons, typed[col].isna() & raw[col].isna(), f"missing_required:{col}")
    return typed, reasons


def _append_reason(reasons: pd.Series, mask: pd.Series, reason: str) -> pd.Series:
    if mask.any():
        reasons = reasons.copy()
        reasons[mask] = np.where(reasons[mask] == "", reason, reasons[mask] + ";" + reason)
    return reasons


def domain_rules(spec: SourceSpec, typed: pd.DataFrame, reasons: pd.Series) -> tuple[pd.Series, dict[str, int]]:
    """Business-domain checks. Hard violations are rejected; plausibility issues are flagged."""
    flags: dict[str, int] = {}
    if spec.name == "order_items":
        reasons = _append_reason(reasons, typed["price"] < 0, "negative_price")
        reasons = _append_reason(reasons, typed["freight_value"] < 0, "negative_freight")
        flags["zero_freight_items"] = int((typed["freight_value"] == 0).sum())
    elif spec.name == "order_payments":
        reasons = _append_reason(reasons, typed["payment_value"] < 0, "negative_payment")
        flags["zero_value_payments"] = int((typed["payment_value"] == 0).sum())
        flags["zero_installment_payments"] = int((typed["payment_installments"] == 0).sum())
        flags["payment_type_not_defined"] = int((typed["payment_type"] == "not_defined").sum())
    elif spec.name == "order_reviews":
        reasons = _append_reason(reasons, ~typed["review_score"].isin([1, 2, 3, 4, 5]) & typed["review_score"].notna(),
                                 "review_score_out_of_range")
    elif spec.name == "geolocation":
        outside = ~(typed["geolocation_lat"].between(*BRAZIL_LAT) & typed["geolocation_lng"].between(*BRAZIL_LNG))
        flags["points_outside_brazil_bbox"] = int(outside.sum())
        flags["exact_duplicate_rows"] = int(typed[list(spec.columns)].duplicated().sum())
    elif spec.name == "orders":
        ts = typed
        flags["approved_before_purchase"] = int((ts.order_approved_at < ts.order_purchase_timestamp).sum())
        flags["carrier_before_purchase"] = int((ts.order_delivered_carrier_date < ts.order_purchase_timestamp).sum())
        flags["delivered_before_carrier"] = int((ts.order_delivered_customer_date < ts.order_delivered_carrier_date).sum())
        flags["delivered_status_without_delivery_date"] = int(
            ((ts.order_status == "delivered") & ts.order_delivered_customer_date.isna()).sum())
        flags["delivery_date_on_non_delivered_status"] = int(
            ((ts.order_status != "delivered") & ts.order_delivered_customer_date.notna()).sum())
    elif spec.name == "products":
        flags["products_without_category"] = int(typed["product_category_name"].isna().sum())
        dims = ["product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]
        flags["products_with_zero_weight"] = int((typed["product_weight_g"] == 0).sum())
        reasons = _append_reason(reasons, (typed[dims] < 0).any(axis=1), "negative_dimension")
    return reasons, flags


def mark_duplicate_keys(spec: SourceSpec, typed: pd.DataFrame, reasons: pd.Series) -> tuple[pd.Series, int]:
    if not spec.primary_key:
        return reasons, 0
    dup = typed.duplicated(list(spec.primary_key), keep="first")
    return _append_reason(reasons, dup, "duplicate_primary_key"), int(dup.sum())


# ---------------------------------------------------------------------------------------------
# Validation of a single source and of the whole dataset (incl. foreign keys)
# ---------------------------------------------------------------------------------------------
def validate_source(spec: SourceSpec, path: Path) -> ValidatedSource:
    raw = read_raw(spec, path)
    validate_header(spec, raw)
    raw.insert(0, "_source_row_number", np.arange(1, len(raw) + 1, dtype="int64"))
    typed, reasons = coerce_types(spec, raw)
    typed.insert(0, "_source_row_number", raw["_source_row_number"])
    reasons, flags = domain_rules(spec, typed, reasons)
    reasons, n_dup = mark_duplicate_keys(spec, typed, reasons)
    flags["duplicate_primary_keys"] = n_dup
    bad = reasons != ""
    rejected = raw.loc[bad].copy()
    rejected["reject_reason"] = reasons[bad]
    vs = ValidatedSource(spec=spec, path=path, checksum=sha256_file(path), valid=typed.loc[~bad].reset_index(drop=True),
                         rejected=rejected.reset_index(drop=True), flags=flags)
    vs.profile = profile_frame(spec, typed, raw_rows=len(raw))
    return vs


def check_foreign_keys(sources: dict[str, ValidatedSource]) -> dict[str, dict]:
    """Check FKs between validated sources; quarantine orphans of severity 'error'."""
    results: dict[str, dict] = {}
    for name in LOAD_ORDER:
        vs = sources.get(name)
        if vs is None:
            continue
        for fk in vs.spec.foreign_keys:
            parent = sources.get(fk.ref_source)
            if parent is None:
                continue
            parent_keys = set(parent.valid[fk.ref_column].dropna())
            child = vs.valid[fk.column]
            orphan = child.notna() & ~child.isin(parent_keys)
            n = int(orphan.sum())
            key = f"{name}.{fk.column} -> {fk.ref_source}.{fk.ref_column}"
            results[key] = {"orphans": n, "severity": fk.severity,
                            "orphan_values_sample": sorted(child[orphan].dropna().unique().tolist())[:5]}
            if n and fk.severity == "error":
                moved = vs.valid.loc[orphan].copy()
                moved["reject_reason"] = f"orphan_fk:{fk.column}"
                vs.rejected = pd.concat([vs.rejected, moved.astype(str)], ignore_index=True)
                vs.valid = vs.valid.loc[~orphan].reset_index(drop=True)
    return results


def validate_all(raw_dir: Path | None = None) -> tuple[dict[str, ValidatedSource], dict[str, dict]]:
    raw_dir = raw_dir or get_settings().raw_dir
    paths = discover_sources(raw_dir)
    sources = {}
    for name in LOAD_ORDER:
        sources[name] = validate_source(SOURCES[name], paths[name])
        log.info("validated source", extra={"source": name, "valid": len(sources[name].valid),
                                             "rejected": len(sources[name].rejected)})
    fk = check_foreign_keys(sources)
    return sources, fk


def blocking_failures(sources: dict[str, ValidatedSource]) -> list[str]:
    problems = []
    for name, vs in sources.items():
        frac = len(vs.rejected) / max(vs.rows_read, 1)
        if frac > MAX_REJECT_FRACTION:
            problems.append(f"{name}: {frac:.2%} of records rejected (limit {MAX_REJECT_FRACTION:.0%})")
    return problems


# ---------------------------------------------------------------------------------------------
# Profiling
# ---------------------------------------------------------------------------------------------
def profile_frame(spec: SourceSpec, typed: pd.DataFrame, raw_rows: int) -> dict:
    cols = {}
    for col, ltype in spec.columns.items():
        s = typed[col]
        info = {
            "logical_type": ltype,
            "pandas_dtype": str(s.dtype),
            "missing": int(s.isna().sum()),
            "missing_pct": round(float(s.isna().mean() * 100), 3),
            "distinct": int(s.nunique(dropna=True)),
            "missing_expected_reason": spec.expected_missing.get(col),
        }
        if ltype == "timestamp" and s.notna().any():
            info["min"], info["max"] = str(s.min()), str(s.max())
        elif ltype in ("int", "float") and s.notna().any():
            info.update(min=float(s.min()), max=float(s.max()), mean=round(float(s.mean()), 4))
        cols[col] = info
    key_dups = int(typed.duplicated(list(spec.primary_key)).sum()) if spec.primary_key else None
    return {
        "source": spec.name,
        "filename": spec.filename,
        "rows": raw_rows,
        "columns": len(spec.columns),
        "primary_key": list(spec.primary_key) if spec.primary_key else None,
        "duplicate_key_rows": key_dups,
        "exact_duplicate_rows": int(typed.drop(columns=["_source_row_number"]).duplicated().sum()),
        "column_profile": cols,
    }


def build_quality_report(sources: dict[str, ValidatedSource], fk: dict[str, dict]) -> dict:
    return {
        "sources": {
            n: {**vs.profile, "checksum_sha256": vs.checksum, "valid_rows": len(vs.valid),
                "rejected_rows": len(vs.rejected),
                "reject_reasons": vs.rejected["reject_reason"].value_counts().to_dict() if len(vs.rejected) else {},
                "flags": vs.flags}
            for n, vs in sources.items()
        },
        "foreign_keys": fk,
        "blocking_failures": blocking_failures(sources),
    }


def render_quality_markdown(report: dict) -> str:
    lines = ["# Source Data Quality Report", "",
             "_Generated by `python -m ingestion.pipeline profile` from the actual Olist CSV files._", "",
             "## Summary", "", "| Source | File | Rows | Columns | Valid | Rejected | Duplicate keys | Exact dup rows |",
             "|---|---|---:|---:|---:|---:|---:|---:|"]
    for n, s in report["sources"].items():
        lines.append(f"| {n} | `{s['filename']}` | {s['rows']:,} | {s['columns']} | {s['valid_rows']:,} | "
                     f"{s['rejected_rows']:,} | {s['duplicate_key_rows'] if s['duplicate_key_rows'] is not None else 'n/a (no natural key)'} | "
                     f"{s['exact_duplicate_rows']:,} |")
    lines += ["", "## Referential integrity", "", "| Relationship | Orphan rows | Severity | Sample orphan values |", "|---|---:|---|---|"]
    for k, v in report["foreign_keys"].items():
        sample = ", ".join(f"`{x}`" for x in v["orphan_values_sample"]) or "-"
        lines.append(f"| {k} | {v['orphans']:,} | {v['severity']} | {sample} |")
    lines += ["", "## Quality flags (kept, handled downstream)", "", "| Source | Flag | Rows |", "|---|---|---:|"]
    for n, s in report["sources"].items():
        for flag, cnt in s["flags"].items():
            lines.append(f"| {n} | {flag} | {cnt:,} |")
    lines += ["", "## Column profiles", ""]
    for n, s in report["sources"].items():
        lines += [f"### {n}", "", "| Column | Type | Missing % | Distinct | Min | Max | Expected-missing reason |",
                  "|---|---|---:|---:|---|---|---|"]
        for c, p in s["column_profile"].items():
            lines.append(f"| {c} | {p['logical_type']} | {p['missing_pct']:.3f} | {p['distinct']:,} | "
                         f"{p.get('min', '')} | {p.get('max', '')} | {p.get('missing_expected_reason') or ''} |")
        lines.append("")
    status = "PASS" if not report["blocking_failures"] else "FAIL: " + "; ".join(report["blocking_failures"])
    lines += ["## Validation status", "", f"**{status}**", ""]
    return "\n".join(lines)


def write_quarantine(sources: dict[str, ValidatedSource], run_id: str, out_dir: Path | None = None) -> dict[str, int]:
    out = (out_dir or get_settings().quarantine_dir) / run_id
    counts = {}
    for name, vs in sources.items():
        counts[name] = len(vs.rejected)
        if len(vs.rejected):
            out.mkdir(parents=True, exist_ok=True)
            vs.rejected.to_csv(out / f"{name}_rejected.csv", index=False)
    return counts


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Validate Olist source files and write a quality report")
    parser.add_argument("--raw-dir", type=Path)
    parser.add_argument("--report", type=Path, default=get_settings().reports_dir / "data_quality_report.md")
    args = parser.parse_args(argv)
    sources, fk = validate_all(args.raw_dir)
    report = build_quality_report(sources, fk)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render_quality_markdown(report))
    args.report.with_suffix(".json").write_text(json.dumps(report, indent=2, default=str))
    if report["blocking_failures"]:
        raise SystemExit(f"Validation failed: {report['blocking_failures']}")


if __name__ == "__main__":
    main()
