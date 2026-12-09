"""Evaluation utilities shared by the classification and forecasting models."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
    roc_curve,
)


# ---------------------------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------------------------
def classification_metrics(y: np.ndarray, p: np.ndarray, threshold: float) -> dict:
    y = np.asarray(y).astype(int)
    pred = (p >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "n": int(len(y)), "positives": int(y.sum()), "base_rate": float(y.mean()),
        "roc_auc": float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else None,
        "pr_auc": float(average_precision_score(y, p)) if y.sum() > 0 else None,
        "brier": float(brier_score_loss(y, p)),
        "threshold": float(threshold),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "flagged_share": float(pred.mean()),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


@dataclass(frozen=True)
class CostModel:
    """HYPOTHETICAL operational cost model (relative cost units, not BRL).

    A missed late delivery costs `cost_missed_late` (support contact, poorer review, lost repeat
    business). Flagging an order triggers an intervention (proactive message / expedite check) costing
    `cost_intervention`, which avoids `intervention_effectiveness` of the late-order cost.
    """
    cost_missed_late: float = 1.0
    cost_intervention: float = 0.15
    intervention_effectiveness: float = 0.5

    def expected_cost(self, y: np.ndarray, p: np.ndarray, threshold: float) -> float:
        pred = p >= threshold
        y = np.asarray(y).astype(bool)
        fn = (~pred & y).sum()
        tp = (pred & y).sum()
        flagged = pred.sum()
        return float(fn * self.cost_missed_late + flagged * self.cost_intervention
                     + tp * (1 - self.intervention_effectiveness) * self.cost_missed_late) / len(y)


def choose_threshold(y: np.ndarray, p: np.ndarray, cost: CostModel, grid: np.ndarray | None = None) -> dict:
    """Pick the threshold minimising expected cost on the VALIDATION set (never the test set)."""
    grid = np.round(np.arange(0.02, 0.95, 0.01), 2) if grid is None else grid
    costs = np.array([cost.expected_cost(y, p, t) for t in grid])
    best = int(costs.argmin())
    return {"threshold": float(grid[best]), "expected_cost_per_order": float(costs[best]),
            "cost_if_no_intervention": float(np.mean(y) * cost.cost_missed_late),
            "cost_model": asdict(cost), "grid": grid.tolist(), "costs": costs.round(5).tolist()}


def curves(y: np.ndarray, p: np.ndarray, n_bins: int = 10) -> dict[str, pd.DataFrame]:
    prec, rec, thr = precision_recall_curve(y, p)
    fpr, tpr, _ = roc_curve(y, p)
    frac_pos, mean_pred = calibration_curve(y, p, n_bins=n_bins, strategy="quantile")
    step = max(1, len(prec) // 400)
    return {
        "pr": pd.DataFrame({"precision": prec[::step], "recall": rec[::step]}),
        "roc": pd.DataFrame({"fpr": fpr[:: max(1, len(fpr) // 400)], "tpr": tpr[:: max(1, len(tpr) // 400)]}),
        "calibration": pd.DataFrame({"mean_predicted": mean_pred, "observed_rate": frac_pos}),
    }


def segment_performance(df: pd.DataFrame, segment_col: str, threshold: float, min_n: int = 200) -> pd.DataFrame:
    rows = []
    for seg, g in df.groupby(segment_col, observed=True):
        if len(g) < min_n or g["y"].nunique() < 2:
            continue
        m = classification_metrics(g["y"].to_numpy(), g["p"].to_numpy(), threshold)
        rows.append({"segment": str(seg), "n": m["n"], "late_rate": m["base_rate"], "mean_predicted": float(g["p"].mean()),
                     "roc_auc": m["roc_auc"], "pr_auc": m["pr_auc"], "precision": m["precision"], "recall": m["recall"]})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------------------------
# Forecasting
# ---------------------------------------------------------------------------------------------
def forecast_metrics(actual: np.ndarray, forecast: np.ndarray) -> dict:
    a, f = np.asarray(actual, float), np.asarray(forecast, float)
    err = f - a
    return {"mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err**2))),
            "wape": float(np.sum(np.abs(err)) / np.sum(np.abs(a))) if np.sum(np.abs(a)) > 0 else None,
            "bias": float(np.mean(err)), "n": int(len(a))}
