"""Reproducible performance benchmarks. Writes reports/benchmarks.md and reports/benchmarks.json.

    python -m scripts.benchmarks

1. Query performance before/after indexes: each query is run with EXPLAIN (ANALYZE, BUFFERS) against
   an unindexed copy of the table in a scratch schema and against the indexed warehouse table.
   Median of 5 runs after 1 warm-up (both runs hit a warm buffer cache, so the comparison isolates
   access paths, not disk I/O).
2. Bulk-load strategies: COPY vs executemany INSERT for the same 20,000 order-item rows.
3. Storage formats: CSV vs Parquet (snappy) size and full-file read time per source.
4. Dashboard data access: warehouse query vs Parquet demo file vs in-memory filtering of a cached frame.

All numbers are measured on the machine that runs the script; nothing here is hand-entered.
"""
from __future__ import annotations

import io
import json
import os
import platform
import re
import statistics
import time
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import text

from commerceiq.config import PROJECT_ROOT, get_settings
from commerceiq.db import get_engine

RUNS = 5
SCRATCH = "bench"

QUERIES = {
    "Customer order history (point lookup on customer_unique_id)": (
        "fact_orders",
        "select order_id, purchased_at, order_gmv from {t} where customer_unique_id = '{cust}' order by purchased_at"),
    "One week of orders (range scan on purchased_at)": (
        "fact_orders",
        "select count(*), sum(order_gmv) from {t} where purchased_at >= '2018-03-01' and purchased_at < '2018-03-08'"),
    "State x month slice (composite index customer_state, purchase_month)": (
        "fact_orders",
        "select purchase_month, count(*), avg(delivery_days) from {t} where customer_state = 'AC' group by 1"),
    "Seller drill-down (items by seller_id)": (
        "fact_order_items",
        "select count(*), sum(price) from {t} where seller_id = '{seller}'"),
    "Full-month aggregate (planner should prefer a scan either way)": (
        "fact_orders",
        "select purchase_month, sum(order_gmv) from {t} group by 1"),
}


def _hardware() -> dict:
    info = {"platform": platform.platform(), "python": platform.python_version(), "cpus": os.cpu_count()}
    try:
        import subprocess
        info["cpu"] = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True).stdout.strip()
        mem = int(subprocess.run(["sysctl", "-n", "hw.memsize"], capture_output=True, text=True).stdout.strip() or 0)
        info["memory_gb"] = round(mem / 1024**3, 1) if mem else None
    except Exception:  # noqa: BLE001 - hardware details are best effort
        pass
    with get_engine().connect() as c:
        info["postgres"] = c.execute(text("show server_version")).scalar()
    return info


def _explain(conn, sql: str) -> tuple[float, str]:
    plan = conn.execute(text(f"explain (analyze, buffers, format json) {sql}")).scalar()
    root = plan[0]
    node = root["Plan"]
    nodes = []

    def walk(n):
        nodes.append(n["Node Type"] + (f" on {n['Relation Name']}" if "Relation Name" in n else "")
                     + (f" using {n['Index Name'][:8]}…" if "Index Name" in n else ""))
        for ch in n.get("Plans", []):
            walk(ch)
    walk(node)
    return float(root["Execution Time"]), " → ".join(dict.fromkeys(nodes))


def query_benchmarks() -> list[dict]:
    eng = get_engine()
    out = []
    with eng.begin() as c:
        c.execute(text(f"drop schema if exists {SCRATCH} cascade; create schema {SCRATCH}"))
        for t in {"fact_orders", "fact_order_items"}:
            c.execute(text(f"create table {SCRATCH}.{t} as select * from warehouse.{t}"))
            c.execute(text(f"analyze {SCRATCH}.{t}"))
        cust = c.execute(text("select customer_unique_id from warehouse.fact_orders group by 1 order by count(*) desc limit 1")).scalar()
        seller = c.execute(text("select seller_id from warehouse.fact_order_items group by 1 order by count(*) desc limit 1")).scalar()
    try:
        with eng.connect() as c:
            for name, (table, tpl) in QUERIES.items():
                row = {"query": name}
                for label, schema in [("unindexed", SCRATCH), ("indexed", "warehouse")]:
                    sql = tpl.format(t=f"{schema}.{table}", cust=cust, seller=seller)
                    _explain(c, sql)  # warm-up
                    times, plan = [], ""
                    for _ in range(RUNS):
                        ms, plan = _explain(c, sql)
                        times.append(ms)
                    row[f"{label}_ms"] = round(statistics.median(times), 3)
                    row[f"{label}_plan"] = plan
                row["speedup"] = round(row["unindexed_ms"] / row["indexed_ms"], 1) if row["indexed_ms"] else None
                out.append(row)
    finally:
        with eng.begin() as c:
            c.execute(text(f"drop schema if exists {SCRATCH} cascade"))
    return out


def load_benchmarks(n: int = 20_000) -> list[dict]:
    eng = get_engine()
    df = pd.read_sql(text(f"select order_id, order_item_id, product_id, seller_id, price, freight_value "
                          f"from warehouse.fact_order_items limit {n}"), eng)
    ddl = (f"create table {SCRATCH}.load_test (order_id text, order_item_id int, product_id text, seller_id text, "
           "price numeric, freight_value numeric)")
    res = []
    with eng.begin() as c:
        c.execute(text(f"drop schema if exists {SCRATCH} cascade; create schema {SCRATCH}"))
    try:
        for method in ["executemany INSERT", "COPY FROM STDIN"]:
            with eng.begin() as c:
                c.execute(text(f"drop table if exists {SCRATCH}.load_test"))
                c.execute(text(ddl))
            raw = eng.raw_connection()
            try:
                cur = raw.cursor()
                t0 = time.perf_counter()
                if method.startswith("COPY"):
                    buf = io.StringIO()
                    df.to_csv(buf, index=False, header=False)
                    buf.seek(0)
                    cur.copy_expert(f"copy {SCRATCH}.load_test from stdin with (format csv)", buf)
                else:
                    cur.executemany(f"insert into {SCRATCH}.load_test values (%s,%s,%s,%s,%s,%s)",
                                    [tuple(r) for r in df.itertuples(index=False)])
                raw.commit()
                secs = time.perf_counter() - t0
            finally:
                raw.close()
            res.append({"method": method, "rows": len(df), "seconds": round(secs, 3), "rows_per_second": int(len(df) / secs)})
    finally:
        with eng.begin() as c:
            c.execute(text(f"drop schema if exists {SCRATCH} cascade"))
    return res


def format_benchmarks() -> list[dict]:
    s = get_settings()
    from ingestion.schemas import SOURCES
    rows = []
    for name, spec in SOURCES.items():
        csv, pq = s.raw_dir / spec.filename, s.processed_dir / f"{name}.parquet"
        if not (csv.exists() and pq.exists()):
            continue
        t0 = time.perf_counter()
        pd.read_csv(csv, dtype=str, encoding="utf-8-sig")
        t_csv = time.perf_counter() - t0
        t0 = time.perf_counter()
        pd.read_parquet(pq)
        t_pq = time.perf_counter() - t0
        rows.append({"source": name, "csv_mb": round(csv.stat().st_size / 1e6, 2), "parquet_mb": round(pq.stat().st_size / 1e6, 2),
                     "size_ratio": round(csv.stat().st_size / pq.stat().st_size, 1), "csv_read_s": round(t_csv, 3),
                     "parquet_read_s": round(t_pq, 3)})
    return rows


def dashboard_benchmarks() -> list[dict]:
    from dashboard.services.data_service import DataService
    res = []
    t0 = time.perf_counter()
    o = DataService("postgres").table("order_explorer")
    res.append({"step": "Warehouse query: order explorer (99k orders, pseudonymised)", "seconds": round(time.perf_counter() - t0, 3)})
    demo = get_settings().demo_dir / "order_explorer.parquet"
    if demo.exists():
        t0 = time.perf_counter()
        pd.read_parquet(demo)
        res.append({"step": "Demo Parquet read of the same dataset", "seconds": round(time.perf_counter() - t0, 3)})
    o["purchase_date"] = pd.to_datetime(o["purchase_date"])
    times = []
    for _ in range(RUNS):
        t0 = time.perf_counter()
        f = o[(o["purchase_date"] >= "2018-01-01") & (o["customer_region"] == "Southeast") & o["is_valid_sale"]]
        f.groupby(f["purchase_date"].dt.to_period("M"))["order_gmv"].sum()
        times.append(time.perf_counter() - t0)
    res.append({"step": "Filter + monthly aggregate on cached in-memory frame (what a cached rerun does)",
                "seconds": round(statistics.median(times), 4)})
    return res


def render(r: dict) -> str:
    h = r["hardware"]
    lines = ["# Performance Benchmarks", "",
             f"_Measured {r['measured_at'][:19]} UTC by `python -m scripts.benchmarks`._ "
             f"Hardware: {h.get('cpu', 'n/a')}, {h.get('memory_gb', '?')} GB RAM, {h['cpus']} CPUs; {h['platform']}; "
             f"PostgreSQL {h['postgres']} in Docker; Python {h['python']}.", "",
             "Numbers vary run to run. They show relative effects on this laptop and are not production SLAs.", "",
             f"## 1. Query latency before and after indexes (median of {RUNS} EXPLAIN ANALYZE runs, warm cache)", "",
             "| Query | Unindexed (ms) | Indexed (ms) | Speed-up | Indexed plan |", "|---|---:|---:|---:|---|"]
    for q in r["queries"]:
        lines.append(f"| {q['query']} | {q['unindexed_ms']:.2f} | {q['indexed_ms']:.2f} | {q['speedup']}x | {q['indexed_plan']} |")
    lines += ["", "Selective predicates (point lookups, short ranges, filtered drill-downs) gain the most from indexes. "
              "Whole-table aggregates do not benefit: Postgres still scans every row, so those indexes would only add write cost. "
              "This is why only filter and join columns used by the dashboard and marts are indexed.", "",
              "## 2. Bulk loading", "", "| Method | Rows | Seconds | Rows/second |", "|---|---:|---:|---:|"]
    lines += [f"| {x['method']} | {x['rows']:,} | {x['seconds']:.3f} | {x['rows_per_second']:,} |" for x in r["loading"]]
    lines += ["", "The ingestion layer uses COPY into a temporary table followed by a set-based upsert.", "",
              "## 3. CSV vs Parquet", "", "| Source | CSV MB | Parquet MB | Size ratio | CSV read s | Parquet read s |", "|---|---:|---:|---:|---:|---:|"]
    lines += [f"| {x['source']} | {x['csv_mb']} | {x['parquet_mb']} | {x['size_ratio']}x | {x['csv_read_s']} | {x['parquet_read_s']} |" for x in r["formats"]]
    tc, tp = sum(x["csv_mb"] for x in r["formats"]), sum(x["parquet_mb"] for x in r["formats"])
    lines += [f"| **Total** | {tc:.1f} | {tp:.1f} | {tc / tp:.1f}x | | |", "",
              "## 4. Dashboard data access", "", "| Step | Seconds |", "|---|---:|"]
    lines += [f"| {x['step']} | {x['seconds']} |" for x in r["dashboard"]]
    lines += ["", "Streamlit `st.cache_data` keeps the loaded frame in memory, so changing a filter only pays the last row's cost, "
              "not the warehouse query. The public demo reads Parquet and needs no database.", ""]
    return "\n".join(lines)


def main() -> dict:
    r = {"measured_at": datetime.now(UTC).isoformat(), "hardware": _hardware(), "queries": query_benchmarks(),
         "loading": load_benchmarks(), "formats": format_benchmarks(), "dashboard": dashboard_benchmarks()}
    out = PROJECT_ROOT / "reports"
    (out / "benchmarks.json").write_text(json.dumps(r, indent=2))
    md = render(r)
    (out / "benchmarks.md").write_text(re.sub(r"\n{3,}", "\n\n", md))
    print(md)
    return r


if __name__ == "__main__":
    main()
