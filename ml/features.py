"""Leakage-safe feature construction for the late-delivery model.

Prediction timestamp: the moment an order is APPROVED (payment confirmed). Every feature must be
known at that moment:
* order/basket attributes, product dimensions, customer & seller location, and the promised delivery
  window (shown to the customer at purchase);
* historical seller and regional delivery performance computed ONLY from orders whose delivery
  outcome was already observed (delivered_at strictly before the current order's purchase time).

Never used: actual carrier/delivery timestamps, delivery duration, review scores or any outcome of
the current order or of orders delivered after the prediction time.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from commerceiq.db import read_sql

# Smoothing for historical late rates: (late + PRIOR_WEIGHT * PRIOR_RATE) / (n + PRIOR_WEIGHT).
# PRIOR_RATE is a fixed hyperparameter (roughly the 2017 delivered-order late rate), not fitted on
# evaluation data.
PRIOR_RATE = 0.07
PRIOR_WEIGHT = 10.0
REGION_WINDOW_DAYS = 30

NUMERIC_FEATURES = [
    "purchase_hour", "purchase_dow", "purchase_month", "approval_delay_hours", "item_count", "distinct_sellers",
    "log_items_value", "freight_value", "freight_ratio", "total_weight_kg", "total_volume_l", "max_item_weight_kg",
    "promised_days", "distance_km", "same_state", "seller_prior_orders", "seller_prior_late_rate_smoothed",
    "seller_prior_avg_delivery_days", "seller_is_new", "state_recent_late_rate", "state_recent_orders",
]
CATEGORICAL_FEATURES = ["customer_state", "seller_state", "category_group"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
TARGET = "is_late"


def load_order_base() -> pd.DataFrame:
    """One row per order with items, with basket/product aggregates. Includes outcome columns that
    are used ONLY to build the target and lagged history - never as same-order features."""
    return read_sql("""
        with prod as (
            select i.order_id,
                   sum(p.weight_g) / 1000.0                                      as total_weight_kg,
                   sum(p.volume_cm3) / 1000.0                                    as total_volume_l,
                   max(p.weight_g) / 1000.0                                      as max_item_weight_kg
            from warehouse.fact_order_items i join warehouse.dim_products p using (product_id)
            group by i.order_id)
        select o.order_id, o.purchased_at, o.approved_at, o.order_status, o.delivery_status,
               o.delivered_at, o.delivery_days, o.is_late,
               o.item_count, o.distinct_sellers, o.items_value, o.freight_value, o.promised_days,
               o.seller_customer_distance_km as distance_km, o.customer_state,
               o.primary_seller_id, o.primary_seller_state as seller_state, o.primary_category,
               p.total_weight_kg, p.total_volume_l, p.max_item_weight_kg
        from warehouse.fact_orders o
        left join prod p using (order_id)
        where o.item_count > 0""")


def _prior_counts(events: pd.DataFrame, queries: pd.DataFrame, key: str, value_cols: list[str]) -> pd.DataFrame:
    """For each query (key, ts) return cumulative sums of value_cols over events of the same key with
    event_ts STRICTLY before ts. Implemented with merge_asof on sorted cumulative sums (O(n log n))."""
    ev = events.sort_values("event_ts").copy()
    for c in value_cols:
        ev[f"cum_{c}"] = ev.groupby(key)[c].cumsum()
    ev["cum_n"] = ev.groupby(key).cumcount() + 1
    q = queries.reset_index().sort_values("ts")
    merged = pd.merge_asof(q, ev[[key, "event_ts", "cum_n"] + [f"cum_{c}" for c in value_cols]],
                           left_on="ts", right_on="event_ts", by=key, direction="backward", allow_exact_matches=False)
    merged = merged.set_index("index").sort_index()
    out = merged[["cum_n"] + [f"cum_{c}" for c in value_cols]].fillna(0)
    return out


def seller_history(base: pd.DataFrame) -> pd.DataFrame:
    """Seller performance known before each order's purchase timestamp."""
    delivered = base[base["delivery_status"].isin(["late", "on_time"]) & base["delivered_at"].notna()]
    events = pd.DataFrame({"primary_seller_id": delivered["primary_seller_id"], "event_ts": delivered["delivered_at"],
                           "late": delivered["is_late"].astype(float), "days": delivered["delivery_days"].astype(float)})
    queries = pd.DataFrame({"primary_seller_id": base["primary_seller_id"], "ts": base["purchased_at"]}, index=base.index)
    c = _prior_counts(events, queries, "primary_seller_id", ["late", "days"])
    n = c["cum_n"]
    return pd.DataFrame({
        "seller_prior_orders": n,
        "seller_prior_late_rate_smoothed": (c["cum_late"] + PRIOR_WEIGHT * PRIOR_RATE) / (n + PRIOR_WEIGHT),
        "seller_prior_avg_delivery_days": np.where(n > 0, c["cum_days"] / n.replace(0, np.nan), np.nan),
        "seller_is_new": (n == 0).astype(int),
    }, index=base.index)


def state_recent_history(base: pd.DataFrame, window_days: int = REGION_WINDOW_DAYS) -> pd.DataFrame:
    """Late rate of deliveries to the customer's state COMPLETED in the previous `window_days`
    before the purchase timestamp (captures operational shocks without using future outcomes)."""
    delivered = base[base["delivery_status"].isin(["late", "on_time"]) & base["delivered_at"].notna()]
    events = pd.DataFrame({"customer_state": delivered["customer_state"], "event_ts": delivered["delivered_at"],
                           "late": delivered["is_late"].astype(float)})
    now = _prior_counts(events, pd.DataFrame({"customer_state": base["customer_state"], "ts": base["purchased_at"]},
                                             index=base.index), "customer_state", ["late"])
    past = _prior_counts(events, pd.DataFrame({"customer_state": base["customer_state"],
                                               "ts": base["purchased_at"] - pd.Timedelta(days=window_days)},
                                              index=base.index), "customer_state", ["late"])
    n = now["cum_n"] - past["cum_n"]
    late = now["cum_late"] - past["cum_late"]
    return pd.DataFrame({"state_recent_orders": n,
                         "state_recent_late_rate": (late + PRIOR_WEIGHT * PRIOR_RATE) / (n + PRIOR_WEIGHT)},
                        index=base.index)


def basket_features(base: pd.DataFrame, top_categories: list[str] | None = None) -> pd.DataFrame:
    ts = pd.to_datetime(base["purchased_at"])
    f = pd.DataFrame(index=base.index)
    f["purchase_hour"] = ts.dt.hour
    f["purchase_dow"] = ts.dt.dayofweek
    f["purchase_month"] = ts.dt.month
    f["approval_delay_hours"] = (pd.to_datetime(base["approved_at"]) - ts).dt.total_seconds() / 3600
    f["item_count"] = base["item_count"]
    f["distinct_sellers"] = base["distinct_sellers"]
    f["log_items_value"] = np.log1p(base["items_value"].astype(float))
    f["freight_value"] = base["freight_value"].astype(float)
    f["freight_ratio"] = base["freight_value"].astype(float) / base["items_value"].astype(float).clip(lower=1)
    f["total_weight_kg"] = base["total_weight_kg"].astype(float)
    f["total_volume_l"] = base["total_volume_l"].astype(float)
    f["max_item_weight_kg"] = base["max_item_weight_kg"].astype(float)
    f["promised_days"] = base["promised_days"].astype(float)
    f["distance_km"] = base["distance_km"].astype(float)
    f["same_state"] = (base["customer_state"] == base["seller_state"]).astype(int)
    f["customer_state"] = base["customer_state"].fillna("unknown")
    f["seller_state"] = base["seller_state"].fillna("unknown")
    cats = top_categories if top_categories is not None else []
    f["category_group"] = np.where(base["primary_category"].isin(cats), base["primary_category"], "other")
    return f


def build_dataset(base: pd.DataFrame | None = None, top_n_categories: int = 25,
                  category_cutoff: str = "2018-01-01") -> pd.DataFrame:
    """Full modelling table: features for every order plus the target for delivered orders.
    The top-category list is computed from orders before `category_cutoff` (training period)."""
    base = load_order_base() if base is None else base
    base = base.reset_index(drop=True)
    base["purchased_at"] = pd.to_datetime(base["purchased_at"])
    base["delivered_at"] = pd.to_datetime(base["delivered_at"])
    train_part = base[base["purchased_at"] < category_cutoff]
    top = train_part["primary_category"].value_counts().head(top_n_categories).index.tolist()
    feats = pd.concat([basket_features(base, top), seller_history(base), state_recent_history(base)], axis=1)
    feats["order_id"] = base["order_id"]
    feats["purchased_at"] = base["purchased_at"]
    feats["delivery_status"] = base["delivery_status"]
    feats[TARGET] = base["is_late"].astype("boolean")
    return feats


def labelled(df: pd.DataFrame) -> pd.DataFrame:
    """Rows with an observed outcome. Canceled/unavailable (never shipped) and not-yet-delivered or
    lost orders (status shipped/invoiced/... without a delivery date at the snapshot) are excluded:
    their on-time outcome is undefined or censored."""
    return df[df["delivery_status"].isin(["late", "on_time"]) & df["approval_delay_hours"].notna()].copy()


def chronological_split(df: pd.DataFrame, train_end: str, val_start: str, val_end: str, test_start: str,
                        test_end: str, train_start: str = "2017-01-01") -> dict[str, pd.DataFrame]:
    ts = df["purchased_at"]
    splits = {
        "train": df[(ts >= train_start) & (ts < train_end)],
        "validation": df[(ts >= val_start) & (ts < val_end)],
        "test": df[(ts >= test_start) & (ts < test_end)],
    }
    assert splits["train"]["purchased_at"].max() < splits["validation"]["purchased_at"].min()
    assert splits["validation"]["purchased_at"].max() < splits["test"]["purchased_at"].min()
    return splits
