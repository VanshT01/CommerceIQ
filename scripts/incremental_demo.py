"""Demonstrate dbt incremental processing with chronological batches of the (static) Olist history.

The dataset is historical, so "new data arriving" is simulated with the dbt var ``batch_end_date``,
which hides orders purchased on/after that date from the staging layer:

  batch 1: full refresh with orders before 2017-07-01
  batch 2: incremental run with orders before 2018-01-01   (only new + look-back rows processed)
  batch 3: incremental run with all orders
  check  : incremental result == a from-scratch full refresh (row counts, GMV, key uniqueness)

Writes reports/incremental_demo.md with the measured results and restores the full warehouse.
"""
from __future__ import annotations

import json
import subprocess
import time
from datetime import UTC, datetime

from commerceiq.config import PROJECT_ROOT
from commerceiq.db import read_sql

DBT_DIR = PROJECT_ROOT / "dbt_commerceiq"
DBT = str(PROJECT_ROOT / ".venv" / "bin" / "dbt") if (PROJECT_ROOT / ".venv" / "bin" / "dbt").exists() else "dbt"
SELECT = "+fact_orders +fact_order_items"
STATS_SQL = """
select (select count(*) from warehouse.fact_orders)                         as fact_orders_rows,
       (select count(distinct order_id) from warehouse.fact_orders)         as fact_orders_distinct,
       (select count(*) from warehouse.fact_order_items)                    as fact_items_rows,
       (select round(sum(item_gmv), 2) from warehouse.fact_order_items)     as items_gmv,
       (select max(purchased_at) from warehouse.fact_orders)                as high_water_mark
"""


def dbt(args: list[str], batch_end: str | None) -> float:
    cmd = [DBT, *args, "--profiles-dir", str(DBT_DIR), "--project-dir", str(DBT_DIR)]
    if batch_end:
        cmd += ["--vars", json.dumps({"batch_end_date": batch_end})]
    t0 = time.perf_counter()
    subprocess.run(cmd, check=True, capture_output=True, text=True)
    return time.perf_counter() - t0


def snapshot(label: str, seconds: float) -> dict:
    row = read_sql(STATS_SQL).iloc[0].to_dict()
    return {"step": label, "dbt_seconds": round(seconds, 1), **{k: str(v) for k, v in row.items()}}


def main() -> None:
    steps = []
    steps.append(snapshot("batch 1: full refresh, orders < 2017-07-01",
                          dbt(["run", "--full-refresh", "-s", *SELECT.split()], "2017-07-01")))
    # Each batch rebuilds the (cheap) upstream views/tables for the new data horizon; the two
    # incremental facts only process rows newer than their high-water mark minus the look-back.
    steps.append(snapshot("batch 2: incremental, orders < 2018-01-01", dbt(["run", "-s", *SELECT.split()], "2018-01-01")))
    steps.append(snapshot("batch 3: incremental, all orders", dbt(["run", "-s", *SELECT.split()], None)))
    incremental = steps[-1]
    steps.append(snapshot("reference: full refresh, all orders",
                          dbt(["run", "--full-refresh", "-s", "fact_orders", "fact_order_items"], None)))
    reference = steps[-1]
    keys = ["fact_orders_rows", "fact_orders_distinct", "fact_items_rows", "items_gmv"]
    match = all(incremental[k] == reference[k] for k in keys)
    # restore every downstream model to the complete state
    dbt(["build"], None)

    lines = ["# Incremental Processing Demonstration", "",
             f"_Executed {datetime.now(UTC):%Y-%m-%d %H:%M UTC} by `python -m scripts.incremental_demo`._", "",
             "The Olist data is static history; chronological batches are simulated with the dbt var "
             "`batch_end_date`. `fact_orders` and `fact_order_items` are incremental "
             "(`delete+insert`, look-back window `incremental_lookback_days`).", "",
             "| Step | dbt seconds | fact_orders rows | distinct order_id | fact_order_items rows | item GMV (BRL) | high-water mark |",
             "|---|---:|---:|---:|---:|---:|---|"]
    for s in steps:
        lines.append(f"| {s['step']} | {s['dbt_seconds']} | {s['fact_orders_rows']} | {s['fact_orders_distinct']} | "
                     f"{s['fact_items_rows']} | {s['items_gmv']} | {s['high_water_mark']} |")
    lines += ["", f"**Incremental result identical to full refresh: {'YES' if match else 'NO'}** "
              f"(compared {', '.join(keys)}).", ""]
    out = PROJECT_ROOT / "reports" / "incremental_demo.md"
    out.write_text("\n".join(lines))
    print("\n".join(lines))
    if not match:
        raise SystemExit("incremental result differs from full refresh")


if __name__ == "__main__":
    main()
