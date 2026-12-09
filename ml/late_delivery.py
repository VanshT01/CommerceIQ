"""Model A - late-delivery risk at order approval.

Target: delivered calendar date > estimated (promised) delivery date, for delivered orders.
Splits (chronological, by purchase timestamp):
    train       2017-01-01 .. 2017-11-30
    (embargo)   2017-12    - excluded so that every training label was observable before validation
                             starts (typical delivery takes 1-4 weeks)
    validation  2018-01-01 .. 2018-03-31   model selection + decision threshold
    test        2018-04-01 .. 2018-08-31   reported once, never used for any choice
Preprocessing is inside sklearn Pipelines and fitted on the training split only.
"""
from __future__ import annotations

import json
import platform
from datetime import UTC, datetime
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from analytics.common import PALETTE, savefig, style
from commerceiq.config import get_settings
from commerceiq.logging import get_logger
from ml import evaluation as ev
from ml.features import (
    CATEGORICAL_FEATURES,
    FEATURES,
    NUMERIC_FEATURES,
    TARGET,
    build_dataset,
    chronological_split,
    labelled,
)

log = get_logger("ml.late_delivery")
SEED = 42
MODEL_VERSION = "late_delivery_v1"
SPLITS = {"train_start": "2017-01-01", "train_end": "2017-12-01", "val_start": "2018-01-01", "val_end": "2018-04-01",
          "test_start": "2018-04-01", "test_end": "2018-09-01"}


def _preprocessor(scale: bool) -> ColumnTransformer:
    num_steps = [("impute", SimpleImputer(strategy="median", add_indicator=True))]
    if scale:
        num_steps.append(("scale", StandardScaler()))
    return ColumnTransformer([
        ("num", Pipeline(num_steps), NUMERIC_FEATURES),
        ("cat", OneHotEncoder(handle_unknown="ignore", min_frequency=20, sparse_output=False), CATEGORICAL_FEATURES),
    ])


def candidate_models() -> dict[str, Pipeline]:
    return {
        "dummy_prior": Pipeline([("prep", _preprocessor(False)), ("clf", DummyClassifier(strategy="prior"))]),
        "logistic_regression": Pipeline([("prep", _preprocessor(True)),
                                         ("clf", LogisticRegression(C=0.5, max_iter=3000, random_state=SEED))]),
        "random_forest": Pipeline([("prep", _preprocessor(False)),
                                   ("clf", RandomForestClassifier(n_estimators=300, min_samples_leaf=20, max_features="sqrt",
                                                                  n_jobs=-1, random_state=SEED))]),
        "hist_gradient_boosting": Pipeline([("prep", _preprocessor(False)),
                                            ("clf", HistGradientBoostingClassifier(learning_rate=0.05, max_iter=300,
                                                                                   max_leaf_nodes=31, min_samples_leaf=50,
                                                                                   l2_regularization=1.0, random_state=SEED))]),
    }


def _xy(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    return df[FEATURES], df[TARGET].astype(int).to_numpy()


def train_and_evaluate(out_dir: Path | None = None) -> dict:
    out_dir = out_dir or get_settings().artifacts_dir / "late_delivery"
    out_dir.mkdir(parents=True, exist_ok=True)
    data = labelled(build_dataset())
    s = chronological_split(data, SPLITS["train_end"], SPLITS["val_start"], SPLITS["val_end"], SPLITS["test_start"],
                            SPLITS["test_end"], SPLITS["train_start"])
    (xtr, ytr), (xva, yva), (xte, yte) = _xy(s["train"]), _xy(s["validation"]), _xy(s["test"])
    log.info("late-delivery splits", extra={k: len(v) for k, v in s.items()})

    comparison, fitted = [], {}
    for name, pipe in candidate_models().items():
        pipe.fit(xtr, ytr)
        fitted[name] = pipe
        p_va = pipe.predict_proba(xva)[:, 1]
        m = ev.classification_metrics(yva, p_va, threshold=0.5)
        comparison.append({"model": name, "split": "validation", **{k: m[k] for k in ("roc_auc", "pr_auc", "brier")}})
    comp = pd.DataFrame(comparison)
    best_name = comp[comp["model"] != "dummy_prior"].sort_values("pr_auc", ascending=False).iloc[0]["model"]
    best = fitted[best_name]

    cost = ev.CostModel()
    p_va = best.predict_proba(xva)[:, 1]
    thr = ev.choose_threshold(yva, p_va, cost)
    threshold = thr["threshold"]

    # Final, one-time test evaluation of every model at the validation-chosen threshold.
    test_rows = []
    for name, pipe in fitted.items():
        p_te_m = pipe.predict_proba(xte)[:, 1]
        m = ev.classification_metrics(yte, p_te_m, threshold if name == best_name else 0.5)
        test_rows.append({"model": name, "split": "test", **{k: m[k] for k in ("roc_auc", "pr_auc", "brier")}})
    comp = pd.concat([comp, pd.DataFrame(test_rows)], ignore_index=True)

    p_te = best.predict_proba(xte)[:, 1]
    test_metrics = ev.classification_metrics(yte, p_te, threshold)
    val_metrics = ev.classification_metrics(yva, p_va, threshold)
    test_metrics["expected_cost_per_order"] = cost.expected_cost(yte, p_te, threshold)
    test_metrics["cost_if_no_intervention"] = float(yte.mean() * cost.cost_missed_late)
    cur = ev.curves(yte, p_te)

    # Permutation importance on the validation split (model-agnostic, on raw input features).
    rng = np.random.default_rng(SEED)
    idx = rng.choice(len(xva), size=min(8000, len(xva)), replace=False)
    pi = permutation_importance(best, xva.iloc[idx], yva[idx], scoring="average_precision", n_repeats=5,
                                random_state=SEED, n_jobs=-1)
    importance = (pd.DataFrame({"feature": FEATURES, "importance_mean": pi.importances_mean, "importance_std": pi.importances_std})
                  .sort_values("importance_mean", ascending=False))

    # Error analysis on test.
    te = s["test"].assign(y=yte, p=p_te)
    te["promised_bucket"] = pd.cut(te["promised_days"], [0, 14, 21, 28, 35, 200], labels=["<=14d", "15-21d", "22-28d", "29-35d", ">35d"])
    te["value_bucket"] = pd.qcut(np.expm1(te["log_items_value"]), 4, labels=["Q1 low", "Q2", "Q3", "Q4 high"])
    te["purchase_month_label"] = te["purchased_at"].dt.strftime("%Y-%m")
    region_map = {"AC": "North", "AM": "North", "AP": "North", "PA": "North", "RO": "North", "RR": "North", "TO": "North",
                  "AL": "Northeast", "BA": "Northeast", "CE": "Northeast", "MA": "Northeast", "PB": "Northeast",
                  "PE": "Northeast", "PI": "Northeast", "RN": "Northeast", "SE": "Northeast", "DF": "Center-West",
                  "GO": "Center-West", "MS": "Center-West", "MT": "Center-West", "ES": "Southeast", "MG": "Southeast",
                  "RJ": "Southeast", "SP": "Southeast", "PR": "South", "RS": "South", "SC": "South"}
    te["customer_region"] = te["customer_state"].map(region_map).fillna("unknown")
    segments = pd.concat([
        ev.segment_performance(te, "customer_region", threshold).assign(dimension="customer_region"),
        ev.segment_performance(te, "promised_bucket", threshold).assign(dimension="promised_window"),
        ev.segment_performance(te, "value_bucket", threshold).assign(dimension="order_value_quartile"),
        ev.segment_performance(te, "purchase_month_label", threshold).assign(dimension="purchase_month"),
    ], ignore_index=True)

    # Feature defaults for the dashboard what-if form (training medians / modes).
    defaults = {c: float(xtr[c].median()) for c in NUMERIC_FEATURES}
    defaults.update({c: str(xtr[c].mode().iloc[0]) for c in CATEGORICAL_FEATURES})
    categories = {c: sorted(xtr[c].unique().tolist()) for c in CATEGORICAL_FEATURES}

    joblib.dump(best, out_dir / "model.joblib")
    comp.to_parquet(out_dir / "model_comparison.parquet", index=False)
    importance.to_parquet(out_dir / "feature_importance.parquet", index=False)
    segments.to_parquet(out_dir / "segment_performance.parquet", index=False)
    for k, v in cur.items():
        v.to_parquet(out_dir / f"curve_{k}.parquet", index=False)
    pd.DataFrame({"threshold": thr["grid"], "expected_cost": thr["costs"]}).to_parquet(out_dir / "threshold_costs.parquet", index=False)

    metadata = {
        "model_version": MODEL_VERSION, "selected_model": best_name,
        "trained_at": datetime.now(UTC).isoformat(), "random_seed": SEED,
        "prediction_timestamp": "order approval (payment confirmed)",
        "target": "delivered calendar date > estimated delivery date (delivered orders only)",
        "splits": SPLITS, "split_sizes": {k: int(len(v)) for k, v in s.items()},
        "split_late_rates": {k: float(v[TARGET].astype(int).mean()) for k, v in s.items()},
        "features": {"numeric": NUMERIC_FEATURES, "categorical": CATEGORICAL_FEATURES},
        "hyperparameters": {k: (str(v) if not isinstance(v, (int, float, str, bool, type(None))) else v)
                            for k, v in best.named_steps["clf"].get_params().items()},
        "selection_metric": "validation PR-AUC",
        "threshold": thr, "validation_metrics": val_metrics, "test_metrics": test_metrics,
        "dataset_version": _dataset_version(),
        "feature_defaults": defaults, "feature_categories": categories,
        "environment": {"python": platform.python_version(), "sklearn": sklearn.__version__},
        "exclusions": "Canceled/unavailable orders (never shipped) and orders without a delivery date at the data snapshot "
                      "(censored outcome) are excluded. December 2017 is an embargo gap between train and validation.",
        "limitations": [
            "Trained on 2017 historical data; late rates shift strongly over time (validation 2018-Q1 had unusually high lateness), so calibration drifts.",
            "Carrier, route and warehouse capacity data are not available; distance is a straight-line proxy.",
            "Predictions are decision support for prioritising checks, not guarantees; costs in the threshold model are hypothetical.",
        ],
    }
    (out_dir / "metadata.json").write_text(json.dumps(metadata, indent=2, default=str))
    _plots(cur, importance, test_metrics)
    log.info("late-delivery model trained", extra={"model": best_name, "test_pr_auc": test_metrics["pr_auc"]})
    return metadata


def _dataset_version() -> str:
    manifest = get_settings().processed_dir / "_manifest.json"
    if manifest.exists():
        m = json.loads(manifest.read_text())
        return "olist:" + m["sources"]["orders"]["source_checksum"][:12]
    return "unknown"


def _plots(cur: dict, importance: pd.DataFrame, m: dict) -> None:
    style()
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    axes[0].plot(cur["pr"]["recall"], cur["pr"]["precision"], color=PALETTE[0])
    axes[0].axhline(m["base_rate"], ls="--", c="grey", label=f"base rate {m['base_rate']:.3f}")
    axes[0].set(xlabel="Recall", ylabel="Precision", title=f"Precision-recall (test) - PR-AUC {m['pr_auc']:.3f}")
    axes[0].legend()
    axes[1].plot(cur["calibration"]["mean_predicted"], cur["calibration"]["observed_rate"], marker="o", color=PALETTE[3])
    lim = max(cur["calibration"].max().max(), 0.05)
    axes[1].plot([0, lim], [0, lim], ls="--", c="grey")
    axes[1].set(xlabel="Mean predicted probability", ylabel="Observed late rate", title=f"Calibration (test) - Brier {m['brier']:.4f}")
    savefig(fig, "late_delivery_pr_calibration")
    top = importance.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(top["feature"], top["importance_mean"], xerr=top["importance_std"], color=PALETTE[1])
    ax.set_title("Permutation importance (drop in validation PR-AUC)")
    savefig(fig, "late_delivery_feature_importance")


def load_model(artifacts_dir: Path | None = None):
    d = (artifacts_dir or get_settings().artifacts_dir) / "late_delivery"
    return joblib.load(d / "model.joblib"), json.loads((d / "metadata.json").read_text())


def predict_proba(model, rows: pd.DataFrame) -> np.ndarray:
    missing = [c for c in FEATURES if c not in rows.columns]
    if missing:
        raise ValueError(f"Missing features: {missing}")
    return model.predict_proba(rows[FEATURES])[:, 1]
