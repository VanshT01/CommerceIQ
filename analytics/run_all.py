"""Refresh every analytics output (parquet/JSON in data/exports/analytics, PNG in reports/figures).

    python -m analytics.run_all                # all modules + recommendations
    python -m analytics.run_all --only revenue cohorts
"""
from __future__ import annotations

import argparse
import time
from datetime import UTC, datetime

from analytics import cohorts, customers, logistics, revenue, segmentation, sellers, statistics
from analytics.common import save_json
from commerceiq.logging import get_logger

log = get_logger("analytics")

MODULES = {
    "revenue": revenue.run, "customers": customers.run, "segmentation": segmentation.run,
    "cohorts": cohorts.run, "sellers": sellers.run, "logistics": logistics.run, "statistics": statistics.run,
}


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--only", nargs="*", choices=list(MODULES))
    args = p.parse_args(argv)
    results, timings = {}, {}
    for name in args.only or MODULES:
        t0 = time.perf_counter()
        results[name] = MODULES[name]()
        timings[name] = round(time.perf_counter() - t0, 2)
        log.info("analytics module complete", extra={"analytics_module": name, "seconds": timings[name]})
    if not args.only:
        results["generated_at"] = datetime.now(UTC).isoformat()
        results["timings_seconds"] = timings
        save_json(results, "analytics_summary")
        from analytics import recommendations
        recommendations.run()
    return results


if __name__ == "__main__":
    main()
