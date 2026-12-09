"""Reproducible training entry point.

    python -m ml.train                 # both models
    python -m ml.train --model late    # late-delivery classifier only
    python -m ml.train --model demand  # demand forecaster only
"""
from __future__ import annotations

import argparse
import json

from commerceiq.logging import get_logger
from ml import demand_forecasting, late_delivery

log = get_logger("ml.train")


def main(argv: list[str] | None = None) -> dict:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", choices=["all", "late", "demand"], default="all")
    args = p.parse_args(argv)
    out = {}
    if args.model in ("all", "late"):
        m = late_delivery.train_and_evaluate()
        out["late_delivery"] = {"selected_model": m["selected_model"], "threshold": m["threshold"]["threshold"],
                                "test": {k: m["test_metrics"][k] for k in ("roc_auc", "pr_auc", "brier", "precision", "recall", "f1")}}
    if args.model in ("all", "demand"):
        m = demand_forecasting.run()
        out["demand_forecast"] = {"selected_model": m["selected_model"], "metrics": m["metrics"]}
    print(json.dumps(out, indent=2, default=str))
    return out


if __name__ == "__main__":
    main()
