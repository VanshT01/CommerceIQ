"""Executive revenue analytics: KPIs, trends, growth, concentration and mix.

Definitions (docs/metric_definitions.md): GMV = item price + freight of valid-sale orders
(status not canceled/unavailable). GMV is marketplace merchandise value, NOT Olist's revenue -
the dataset has no commission, margin, cost or refund data, so no profitability metric is computed.
"""
from __future__ import annotations

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

from analytics.common import PALETTE, brl, mart, save_frame, savefig, style
from commerceiq.db import read_sql


def kpis() -> pd.DataFrame:
    return mart("mart_executive_kpis")


def monthly() -> pd.DataFrame:
    return mart("mart_monthly_revenue", where="order by month")


def daily() -> pd.DataFrame:
    return mart("mart_daily_revenue", where="order by order_date")


def order_status_distribution() -> pd.DataFrame:
    return read_sql("""
        select order_status, count(*) as orders, round(100.0 * count(*) / sum(count(*)) over (), 2) as pct
        from warehouse.fact_orders group by 1 order by 2 desc""")


def pareto(categories: pd.DataFrame) -> dict:
    c = categories.sort_values("gmv", ascending=False).reset_index(drop=True)
    n = len(c)
    k80 = int((c["cumulative_gmv_share"] < 0.80).sum()) + 1
    top20 = max(1, round(0.2 * n))
    return {
        "categories": n,
        "categories_for_80pct_gmv": k80,
        "share_of_categories_for_80pct_gmv": k80 / n,
        "gmv_share_of_top_20pct_categories": float(c.loc[: top20 - 1, "gmv"].sum() / c["gmv"].sum()),
        "top_category": c.loc[0, "category_name"],
        "top_category_share": float(c.loc[0, "gmv_share"]),
        "top5_share": float(c.loc[:4, "gmv"].sum() / c["gmv"].sum()),
    }


def summarize() -> dict:
    k = kpis().set_index("period_scope")
    m = monthly()
    rel = m[m["is_reliable"]]
    aw = k.loc["analysis_window"]
    last, prior, py = k.loc["last_complete_month"], k.loc["prior_month"], k.loc["same_month_prior_year"]
    jan_aug = rel[rel["month"].astype(str).str[5:7].astype(int) <= 8]
    gmv17 = jan_aug[jan_aug["month"].astype(str).str[:4] == "2017"]["gmv"].sum()
    gmv18 = jan_aug[jan_aug["month"].astype(str).str[:4] == "2018"]["gmv"].sum()
    peak = rel.loc[rel["gmv"].idxmax()]
    d = daily()
    peak_day = d.loc[d["valid_orders"].idxmax()]
    return {
        "analysis_window": {"start": str(aw["start_date"]), "end": str(aw["end_date"])},
        "gmv": float(aw["gmv"]), "item_sales_value": float(aw["item_sales_value"]), "freight_value": float(aw["freight_value"]),
        "payments_observed": float(aw["payments_observed"]), "orders_placed": int(aw["orders_placed"]),
        "valid_orders": int(aw["valid_orders"]), "delivered_orders": int(aw["delivered_orders"]),
        "canceled_orders": int(aw["canceled_orders"]), "cancel_rate": float(aw["cancel_rate"]),
        "unique_customers": int(aw["unique_customers"]), "avg_order_value": float(aw["avg_order_value"]),
        "repeat_customer_rate": float(aw["repeat_customer_rate"]), "on_time_rate": float(aw["on_time_rate"]),
        "avg_review_score": float(aw["avg_review_score"]),
        "full_history_gmv": float(k.loc["full_history", "gmv"]),
        "jan_aug_gmv_2017": float(gmv17), "jan_aug_gmv_2018": float(gmv18),
        "jan_aug_yoy_growth": float(gmv18 / gmv17 - 1),
        "last_complete_month": str(last["start_date"]), "last_month_gmv": float(last["gmv"]),
        "last_month_mom_growth": float(last["gmv"] / prior["gmv"] - 1),
        "last_month_yoy_growth": float(last["gmv"] / py["gmv"] - 1),
        "peak_month": str(peak["month"]), "peak_month_gmv": float(peak["gmv"]),
        "peak_day": str(peak_day["order_date"]), "peak_day_orders": int(peak_day["valid_orders"]),
        "peak_day_event": peak_day["event_names"],
        "median_daily_orders_2018": float(d[(d["order_date"].astype(str) >= "2018-01-01") & d["is_in_analysis_window"]]["valid_orders"].median()),
        "unreliable_months": m.loc[~m["is_reliable"], "month"].astype(str).tolist(),
    }


def charts() -> list[str]:
    style()
    paths = []
    m = monthly()
    m["month"] = pd.to_datetime(m["month"])
    fig, ax = plt.subplots()
    ax.bar(m["month"], m["gmv"] / 1e6, width=20, color=[PALETTE[0] if r else "#C9CED6" for r in m["is_reliable"]])
    ax.set_title("Monthly marketplace GMV (R$ millions) - grey bars are incomplete/sparse months")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b\n%Y"))
    paths.append(str(savefig(fig, "monthly_gmv")))

    d = daily()
    d["order_date"] = pd.to_datetime(d["order_date"])
    d = d[d["is_in_analysis_window"]]
    fig, ax = plt.subplots()
    ax.plot(d["order_date"], d["valid_orders"], lw=0.6, alpha=0.5, label="Daily valid orders")
    ax.plot(d["order_date"], d["orders_rolling_28d_avg"], lw=2, label="28-day average")
    bf = d[d["event_names"].fillna("").str.contains("Black Friday")]
    for _, r in bf.iterrows():
        ax.annotate("Black Friday", (r["order_date"], r["valid_orders"]), xytext=(10, -10), textcoords="offset points")
    ax.set_title("Daily order volume (analysis window)")
    ax.legend()
    paths.append(str(savefig(fig, "daily_orders")))

    rel = m[m["gmv_mom_growth"].notna()]
    fig, ax = plt.subplots()
    ax.bar(rel["month"], rel["gmv_mom_growth"] * 100, width=20, color=[PALETTE[1] if v >= 0 else PALETTE[3] for v in rel["gmv_mom_growth"]])
    ax.set_title("Month-over-month GMV growth (%) - reliable months only")
    paths.append(str(savefig(fig, "gmv_mom_growth")))

    cats = mart("mart_category_performance", where="order by gmv desc")
    top = cats.head(15).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.barh(top["category_label"], top["gmv_share"] * 100, color=PALETTE[0])
    ax.set_title("Top 15 categories - share of GMV (%)")
    paths.append(str(savefig(fig, "category_contribution")))

    fig, ax = plt.subplots()
    ax.plot(range(1, len(cats) + 1), cats["cumulative_gmv_share"] * 100, marker="o", ms=3)
    ax.axhline(80, ls="--", c="grey")
    ax.set_xlabel("Categories ranked by GMV")
    ax.set_title("Category Pareto curve - cumulative share of GMV (%)")
    paths.append(str(savefig(fig, "category_pareto")))

    geo = mart("mart_geographic_performance", where="order by gmv desc")
    fig, ax = plt.subplots()
    ax.bar(geo["state_code"], geo["gmv_share"] * 100, color=PALETTE[1])
    ax.set_title("GMV share by customer state (%)")
    paths.append(str(savefig(fig, "regional_contribution")))

    pay = mart("mart_payment_analysis").groupby("payment_type", as_index=False)["payment_value"].sum()
    fig, ax = plt.subplots(figsize=(6, 6))
    ax.pie(pay["payment_value"], labels=pay["payment_type"], autopct="%1.1f%%", colors=PALETTE)
    ax.set_title("Payment value by method")
    paths.append(str(savefig(fig, "payment_mix")))

    st = order_status_distribution()
    fig, ax = plt.subplots()
    ax.bar(st["order_status"], st["orders"], color=PALETTE[4])
    ax.set_yscale("log")
    ax.set_title("Order status distribution (log scale)")
    paths.append(str(savefig(fig, "order_status")))
    return paths


def run() -> dict:
    s = summarize()
    cats = mart("mart_category_performance")
    s["pareto"] = pareto(cats)
    save_frame(order_status_distribution(), "order_status_distribution")
    s["figures"] = charts()
    s["display"] = {"gmv": brl(s["gmv"]), "aov": brl(s["avg_order_value"], 2)}
    return s
