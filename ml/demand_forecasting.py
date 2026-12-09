"""Model B - marketplace demand forecasting (daily valid orders), with rolling-origin backtesting.

Series: daily valid orders 2017-01-01 .. 2018-08-31 (608 days). Sparse 2016 months and the truncated
Sep/Oct 2018 data are excluded - a truncated month must not be mistaken for a demand collapse.

Candidates (chosen for a ~20-month series; no model needs more than one seasonal year):
    naive_last        last observed value
    seasonal_naive_7  value from the same weekday one week before the forecast origin
    ets_damped        Holt-Winters: additive damped trend + additive weekly seasonality
    hgb_direct        gradient boosting on calendar + lag (>= horizon) features, direct multi-step
Backtest: 9 origins, every 28 days from 2018-01-01, each forecasting the next 28 days using only
data before the origin. Metrics: MAE, RMSE, WAPE overall and by horizon week.
Prediction intervals: empirical 10th/90th percentiles of backtest errors of the selected model per
horizon week (assumes future errors resemble past errors) - an 80% interval.
"""
from __future__ import annotations

import json
import warnings
from datetime import UTC, datetime
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from statsmodels.tsa.holtwinters import ExponentialSmoothing

from analytics.common import PALETTE, savefig, style
from commerceiq.config import get_settings
from commerceiq.db import read_sql
from commerceiq.logging import get_logger
from ml.evaluation import forecast_metrics

log = get_logger("ml.forecast")
SEED = 42
HORIZON = 28
SERIES_START, SERIES_END = "2017-01-01", "2018-08-31"
MODEL_VERSION = "demand_forecast_v1"


def load_series() -> pd.Series:
    df = read_sql(f"""select order_date, valid_orders, is_national_holiday, is_commercial_event
                      from analytics.mart_daily_revenue
                      where order_date between '{SERIES_START}' and '{SERIES_END}' order by order_date""")
    s = df.set_index(pd.to_datetime(df["order_date"]))["valid_orders"].astype(float).asfreq("D")
    if s.isna().any():
        raise ValueError("daily series has gaps")
    return s


def load_calendar() -> pd.DataFrame:
    cal = read_sql("""select calendar_date, is_national_holiday, is_commercial_event, coalesce(event_names, '') as event_names
                      from warehouse.dim_date""")
    cal.index = pd.to_datetime(cal["calendar_date"])
    return cal


# ---------------------------------------------------------------------------------------------
# Models: each takes history (pd.Series) and returns a forecast for the next `h` days.
# ---------------------------------------------------------------------------------------------
def naive_last(history: pd.Series, h: int) -> np.ndarray:
    return np.repeat(history.iloc[-1], h)


def seasonal_naive(history: pd.Series, h: int, season: int = 7) -> np.ndarray:
    last_season = history.iloc[-season:].to_numpy()
    return np.array([last_season[i % season] for i in range(h)])


def ets_damped(history: pd.Series, h: int) -> np.ndarray:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(history, trend="add", damped_trend=True, seasonal="add", seasonal_periods=7,
                                   initialization_method="estimated").fit(optimized=True)
    return np.clip(fit.forecast(h).to_numpy(), 0, None)


def _calendar_features(index: pd.DatetimeIndex, cal: pd.DataFrame) -> pd.DataFrame:
    f = pd.DataFrame(index=index)
    f["dow"] = index.dayofweek
    f["dom"] = index.day
    f["month"] = index.month
    f["holiday"] = cal.reindex(index)["is_national_holiday"].fillna(False).astype(int).to_numpy()
    f["black_friday_week"] = 0
    for bf in cal.index[cal["event_names"].str.contains("Black Friday")]:
        f.loc[(index >= bf - pd.Timedelta(days=1)) & (index <= bf + pd.Timedelta(days=4)), "black_friday_week"] = 1
    f["commercial_event"] = cal.reindex(index)["is_commercial_event"].fillna(False).astype(int).to_numpy()
    return f


def _lag_features(full: pd.Series, index: pd.DatetimeIndex, h: int) -> pd.DataFrame:
    """Only lags >= h are used, so every feature is known at the forecast origin (direct strategy)."""
    f = pd.DataFrame(index=index)
    for lag in (h, h + 7, h + 14, h + 21):
        f[f"lag_{lag}"] = full.shift(lag).reindex(index).to_numpy()
    f[f"roll7_lag{h}"] = full.shift(h).rolling(7).mean().reindex(index).to_numpy()
    f[f"roll28_lag{h}"] = full.shift(h).rolling(28).mean().reindex(index).to_numpy()
    f["trend_t"] = (index - pd.Timestamp(SERIES_START)).days
    return f


def hgb_direct(history: pd.Series, h: int, cal: pd.DataFrame | None = None) -> np.ndarray:
    cal = load_calendar() if cal is None else cal
    future_idx = pd.date_range(history.index[-1] + pd.Timedelta(days=1), periods=h, freq="D")
    full = pd.concat([history, pd.Series(np.nan, index=future_idx)])
    x_all = pd.concat([_calendar_features(full.index, cal), _lag_features(full, full.index, h)], axis=1)
    train_mask = x_all.index.isin(history.index) & x_all[f"lag_{h + 21}"].notna()
    model = HistGradientBoostingRegressor(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=10,
                                          loss="absolute_error", random_state=SEED)
    model.fit(x_all[train_mask], history.reindex(x_all.index[train_mask]))
    return np.clip(model.predict(x_all.loc[future_idx]), 0, None)


MODELS = {"naive_last": naive_last, "seasonal_naive_7": seasonal_naive, "ets_damped": ets_damped, "hgb_direct": hgb_direct}


def backtest(series: pd.Series, origins: list[pd.Timestamp], h: int = HORIZON) -> pd.DataFrame:
    cal = load_calendar()
    rows = []
    for origin in origins:
        hist = series[series.index < origin]
        actual = series[(series.index >= origin) & (series.index < origin + pd.Timedelta(days=h))]
        for name, fn in MODELS.items():
            fc = fn(hist, len(actual), cal) if name == "hgb_direct" else fn(hist, len(actual))
            rows.append(pd.DataFrame({"origin": origin, "model": name, "date": actual.index,
                                      "horizon": np.arange(1, len(actual) + 1), "actual": actual.to_numpy(), "forecast": fc}))
    return pd.concat(rows, ignore_index=True)


def default_origins(series: pd.Series, h: int = HORIZON) -> list[pd.Timestamp]:
    origins, o = [], pd.Timestamp("2018-01-01")
    while o + pd.Timedelta(days=h - 1) <= series.index[-1]:
        origins.append(o)
        o += pd.Timedelta(days=h)
    last = series.index[-1] - pd.Timedelta(days=h - 1)
    if origins and last > origins[-1]:
        origins.append(last)
    return origins


def summarise_backtest(bt: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    overall = (bt.groupby("model").apply(lambda g: pd.Series(forecast_metrics(g["actual"], g["forecast"])), include_groups=False)
               .reset_index().sort_values("mae"))
    bt = bt.assign(horizon_week=((bt["horizon"] - 1) // 7 + 1))
    by_h = (bt.groupby(["model", "horizon_week"]).apply(lambda g: pd.Series(forecast_metrics(g["actual"], g["forecast"])),
                                                        include_groups=False).reset_index())
    return overall, by_h


def run(out_dir: Path | None = None) -> dict:
    out_dir = out_dir or get_settings().artifacts_dir / "demand_forecast"
    out_dir.mkdir(parents=True, exist_ok=True)
    series = load_series()
    origins = default_origins(series)
    bt = backtest(series, origins)
    overall, by_h = summarise_backtest(bt)
    best = overall.iloc[0]["model"]
    baseline_mae = overall.set_index("model").loc["seasonal_naive_7", "mae"]
    sel = bt[bt["model"] == best].assign(err=lambda d: d["actual"] - d["forecast"],
                                         horizon_week=lambda d: (d["horizon"] - 1) // 7 + 1)
    q = sel.groupby("horizon_week")["err"].quantile([0.1, 0.9]).unstack()

    cal = load_calendar()
    fc = hgb_direct(series, HORIZON, cal) if best == "hgb_direct" else MODELS[best](series, HORIZON)
    f_idx = pd.date_range(series.index[-1] + pd.Timedelta(days=1), periods=HORIZON, freq="D")
    hw = (np.arange(HORIZON)) // 7 + 1
    forecast = pd.DataFrame({"date": f_idx, "forecast": fc, "lower_80": np.clip(fc + q.loc[hw, 0.1].to_numpy(), 0, None),
                             "upper_80": fc + q.loc[hw, 0.9].to_numpy()})
    coverage = float(((sel["err"] >= sel["horizon_week"].map(q[0.1])) & (sel["err"] <= sel["horizon_week"].map(q[0.9]))).mean())
    resid = sel[["date", "err"]].rename(columns={"err": "residual"})

    weekly = series.resample("W-SUN").sum()
    weekly = weekly[weekly.index <= series.index[-1]]
    dow = series.groupby(series.index.dayofweek).mean() / series.mean()

    bt.to_parquet(out_dir / "backtest_predictions.parquet", index=False)
    overall.to_parquet(out_dir / "backtest_overall.parquet", index=False)
    by_h.to_parquet(out_dir / "backtest_by_horizon.parquet", index=False)
    forecast.to_parquet(out_dir / "forecast.parquet", index=False)
    resid.to_parquet(out_dir / "residuals.parquet", index=False)
    series.rename("valid_orders").rename_axis("date").reset_index().to_parquet(out_dir / "history.parquet", index=False)
    pd.DataFrame({"weekday": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], "index_vs_mean": dow.to_numpy()}).to_parquet(
        out_dir / "weekday_profile.parquet", index=False)

    meta = {
        "model_version": MODEL_VERSION, "trained_at": datetime.now(UTC).isoformat(), "random_seed": SEED,
        "target": "daily valid (non-canceled) orders", "series_period": [SERIES_START, SERIES_END],
        "series_length_days": int(len(series)), "horizon_days": HORIZON,
        "backtest_origins": [str(o.date()) for o in origins],
        "selected_model": best, "selection_metric": "backtest MAE (all origins, horizons 1-28)",
        "metrics": overall.to_dict(orient="records"),
        "selected_vs_seasonal_naive_mae_improvement": float(1 - overall.set_index("model").loc[best, "mae"] / baseline_mae),
        "interval_method": "Empirical 10th/90th percentiles of backtest errors per horizon week (80% interval)",
        "interval_empirical_coverage_in_backtest": coverage,
        "forecast_period": [str(f_idx[0].date()), str(f_idx[-1].date())],
        "forecast_note": "Forecast for Sep 2018. The dataset's Sep/Oct 2018 records are truncated, so this forecast cannot be validated against actuals.",
        "weekly_series_weeks": int(len(weekly)),
        "limitations": [
            "Only ~20 months of reliable history: yearly seasonality cannot be estimated beyond one Black Friday.",
            "Holiday effects are represented by a seed calendar; promotions and marketing spend are unobserved.",
            "Errors measured on 2018 origins only; regime changes (e.g., the May-2018 truckers' strike) are not modelled explicitly.",
        ],
    }
    (out_dir / "metadata.json").write_text(json.dumps(meta, indent=2, default=str))
    _plots(series, forecast, sel, by_h)
    log.info("demand forecast trained", extra={"selected": best})
    return meta


def _plots(series, forecast, sel, by_h) -> None:
    style()
    fig, ax = plt.subplots(figsize=(12, 5))
    recent = series[series.index >= "2018-03-01"]
    ax.plot(recent.index, recent.values, color=PALETTE[0], lw=1, label="Actual daily orders")
    ax.plot(sel["date"], sel["forecast"], color=PALETTE[2], lw=1, label="Backtest forecasts (28-day blocks)")
    ax.plot(forecast["date"], forecast["forecast"], color=PALETTE[3], lw=2, label="Forecast Sep 2018")
    ax.fill_between(forecast["date"], forecast["lower_80"], forecast["upper_80"], color=PALETTE[3], alpha=0.2, label="80% interval")
    ax.legend()
    ax.set_title("Daily orders: actual vs rolling-origin backtest and forward forecast")
    savefig(fig, "demand_forecast")
    fig, ax = plt.subplots()
    for m, g in by_h.groupby("model"):
        ax.plot(g["horizon_week"], g["mae"], marker="o", label=m)
    ax.set(xlabel="Horizon week", ylabel="MAE (orders/day)", title="Backtest MAE by forecast horizon")
    ax.legend()
    savefig(fig, "forecast_mae_by_horizon")
