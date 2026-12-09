"""Logistics & operations analytics: stage durations, lateness by region/category/distance, and the
association between delivery performance and reviews.

Distance = great-circle distance between zip-prefix centroids of customer and primary seller. It is
a proxy for shipping distance, NOT the actual route distance.
"""
from __future__ import annotations

import matplotlib.pyplot as plt
import pandas as pd

from analytics.common import PALETTE, mart, save_frame, savefig, style
from commerceiq.db import read_sql

DELIVERED_IN_WINDOW = """
    from warehouse.fact_orders
    where delivery_status in ('late', 'on_time')
      and purchased_at >= '2017-01-01' and purchased_at < '2018-09-01'
"""


def stage_durations() -> pd.DataFrame:
    return read_sql(f"""
        select 'Purchase -> approval (days)' as stage, avg(hours_to_approval) / 24 as mean,
               percentile_cont(0.5) within group (order by hours_to_approval) / 24 as median,
               percentile_cont(0.9) within group (order by hours_to_approval) / 24 as p90 {DELIVERED_IN_WINDOW}
        union all
        select 'Approval -> carrier (days)', avg(days_approval_to_carrier),
               percentile_cont(0.5) within group (order by days_approval_to_carrier),
               percentile_cont(0.9) within group (order by days_approval_to_carrier) {DELIVERED_IN_WINDOW}
        union all
        select 'Carrier -> customer (days)', avg(days_carrier_to_customer),
               percentile_cont(0.5) within group (order by days_carrier_to_customer),
               percentile_cont(0.9) within group (order by days_carrier_to_customer) {DELIVERED_IN_WINDOW}
        union all
        select 'Total purchase -> delivery (days)', avg(delivery_days),
               percentile_cont(0.5) within group (order by delivery_days),
               percentile_cont(0.9) within group (order by delivery_days) {DELIVERED_IN_WINDOW}
        union all
        select 'Promised (estimated) window (days)', avg(promised_days),
               percentile_cont(0.5) within group (order by promised_days),
               percentile_cont(0.9) within group (order by promised_days) {DELIVERED_IN_WINDOW}
    """)


def distance_deciles() -> pd.DataFrame:
    return read_sql(f"""
        with d as (select *, ntile(10) over (order by seller_customer_distance_km) as decile
                   {DELIVERED_IN_WINDOW} and seller_customer_distance_km is not null)
        select decile, min(seller_customer_distance_km) as min_km, max(seller_customer_distance_km) as max_km,
               count(*) as orders, avg(is_late::int) as late_rate, avg(delivery_days) as avg_delivery_days,
               avg(promised_days) as avg_promised_days, avg(review_score) as avg_review
        from d group by decile order by decile""")


def monthly_late_rate() -> pd.DataFrame:
    return read_sql("""
        select purchase_month, sum(delivered_orders) as delivered_orders, sum(late_orders) as late_orders,
               sum(late_orders)::numeric / sum(delivered_orders) as late_rate,
               sum(avg_delivery_days * delivered_orders) / sum(delivered_orders) as avg_delivery_days,
               sum(avg_promised_days * delivered_orders) / sum(delivered_orders) as avg_promised_days
        from analytics.mart_delivery_performance group by 1 order by 1""")


def review_by_delivery_bucket() -> pd.DataFrame:
    r = mart("mart_review_analysis")
    g = r.groupby("delivery_bucket").apply(
        lambda x: pd.Series({"orders": x["orders"].sum(),
                             "avg_review": (x["review_score"] * x["orders"]).sum() / x["orders"].sum(),
                             "share_1_2_star": x.loc[x["review_score"] <= 2, "orders"].sum() / x["orders"].sum()}),
        include_groups=False).reset_index()
    return g.sort_values("delivery_bucket")


def state_centroids() -> pd.DataFrame:
    """Customer-weighted centroid per state for map bubbles (state-level only: privacy-safe)."""
    return read_sql("""
        select c.customer_state as state_code, avg(g.latitude)::float as lat, avg(g.longitude)::float as lon
        from warehouse.dim_customers c join warehouse.dim_geography g on g.zip_code_prefix = c.customer_zip_code_prefix
        where g.has_coordinates group by 1""")


def charts(stages, deciles, monthly, buckets) -> list[str]:
    style()
    paths = []
    fig, ax = plt.subplots()
    ax.plot(pd.to_datetime(monthly["purchase_month"]), monthly["late_rate"] * 100, marker="o")
    ax.set_title("Late-delivery rate by purchase month (%)")
    paths.append(str(savefig(fig, "late_rate_trend")))
    fig, ax = plt.subplots()
    ax.bar(deciles["decile"].astype(str), deciles["late_rate"] * 100, color=PALETTE[3])
    ax.set_xlabel("Seller-customer straight-line distance decile (1 = closest)")
    ax.set_title("Late-delivery rate by distance decile (%)")
    paths.append(str(savefig(fig, "late_rate_by_distance")))
    fig, ax = plt.subplots()
    ax.bar(buckets["delivery_bucket"].str[3:], buckets["avg_review"], color=PALETTE[1])
    ax.set_ylim(1, 5)
    ax.tick_params(axis="x", rotation=30)
    ax.set_title("Average review score by delivery vs promised date")
    paths.append(str(savefig(fig, "review_by_delivery_bucket")))
    return paths


def run() -> dict:
    stages, deciles, monthly, buckets = stage_durations(), distance_deciles(), monthly_late_rate(), review_by_delivery_bucket()
    geo = mart("mart_geographic_performance")
    cats = mart("mart_category_performance")
    for df, name in [(stages, "delivery_stage_durations"), (deciles, "late_rate_by_distance_decile"),
                     (monthly, "late_rate_by_month"), (buckets, "review_by_delivery_bucket"),
                     (state_centroids(), "state_centroids")]:
        save_frame(df, name)
    big_states = geo[geo["orders"] >= 1000]
    worst = big_states.sort_values("late_rate", ascending=False).iloc[0]
    best = big_states.sort_values("late_rate").iloc[0]
    big_cats = cats[cats["delivered_orders"] >= 500]
    worst_cat = big_cats.sort_values("late_rate", ascending=False).iloc[0]
    region = geo.groupby("region").apply(
        lambda x: pd.Series({"orders": x["orders"].sum(),
                             "late_rate": (x["late_rate"] * x["orders"]).sum() / x["orders"].sum(),
                             "avg_delivery_days": (x["avg_delivery_days"] * x["orders"]).sum() / x["orders"].sum()}),
        include_groups=False).reset_index()
    save_frame(region, "delivery_by_region")
    peak = monthly.loc[monthly["late_rate"].idxmax()]
    on_time = buckets[buckets["delivery_bucket"].str[:1].isin(["1", "2", "3"])]
    late15 = buckets[buckets["delivery_bucket"].str.startswith("7")].iloc[0]
    return {
        "stage_medians_days": dict(zip(stages["stage"], stages["median"].round(2), strict=True)),
        "worst_state_late_rate": {"state": worst["state_code"], "late_rate": float(worst["late_rate"]), "orders": int(worst["orders"])},
        "best_state_late_rate": {"state": best["state_code"], "late_rate": float(best["late_rate"]), "orders": int(best["orders"])},
        "region_late_rates": region.to_dict(orient="records"),
        "worst_category_late_rate": {"category": worst_cat["category_name"], "late_rate": float(worst_cat["late_rate"]),
                                     "delivered_orders": int(worst_cat["delivered_orders"])},
        "distance_decile_1_late_rate": float(deciles.iloc[0]["late_rate"]),
        "distance_decile_10_late_rate": float(deciles.iloc[-1]["late_rate"]),
        "distance_decile_10_min_km": float(deciles.iloc[-1]["min_km"]),
        "peak_late_month": str(peak["purchase_month"]), "peak_late_rate": float(peak["late_rate"]),
        "avg_review_on_time_or_early": float((on_time["avg_review"] * on_time["orders"]).sum() / on_time["orders"].sum()),
        "avg_review_15plus_days_late": float(late15["avg_review"]),
        "share_1_2_star_15plus_days_late": float(late15["share_1_2_star"]),
        "figures": charts(stages, deciles, monthly, buckets),
    }
