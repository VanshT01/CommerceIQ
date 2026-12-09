"""Shared sidebar filters with explicit semantics.

* Date range       -> order purchase date.
* Order status     -> status at the data snapshot (default: all valid, i.e. non-canceled, statuses).
* Customer region  -> region of the customer's state at order time.
* Product category -> keeps orders containing >= 1 item in the category; merchandise metrics then
                      count only the matching items (item grain), order metrics count the order once.
* Seller region    -> same item-level rule using the seller's state.

Pages that are methodologically fixed (cohorts, RFM, seller ranking, model evaluation) state that the
global filters do not apply, rather than silently producing invalid results.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd
import streamlit as st

from dashboard.services import cache

REGIONS = ["North", "Northeast", "Center-West", "Southeast", "South"]
VALID_STATUSES = ["delivered", "shipped", "invoiced", "processing", "approved", "created"]
ALL_STATUSES = VALID_STATUSES + ["canceled", "unavailable"]
ANALYSIS_START, ANALYSIS_END = pd.Timestamp("2017-01-01"), pd.Timestamp("2018-08-31")


@dataclass(frozen=True)
class Filters:
    start: pd.Timestamp
    end: pd.Timestamp
    statuses: tuple[str, ...]
    customer_regions: tuple[str, ...]
    categories: tuple[str, ...]
    seller_regions: tuple[str, ...]

    @property
    def item_level(self) -> bool:
        return bool(self.categories or self.seller_regions)

    def describe(self) -> str:
        parts = [f"{self.start:%d %b %Y} – {self.end:%d %b %Y}"]
        if set(self.statuses) != set(VALID_STATUSES):
            parts.append("status: " + ", ".join(self.statuses))
        if self.customer_regions:
            parts.append("customer region: " + ", ".join(self.customer_regions))
        if self.categories:
            parts.append(f"{len(self.categories)} categor{'y' if len(self.categories) == 1 else 'ies'}")
        if self.seller_regions:
            parts.append("seller region: " + ", ".join(self.seller_regions))
        return " · ".join(parts)


def render_sidebar() -> Filters:
    st.sidebar.markdown("### Filters")
    d = st.sidebar.date_input("Purchase date", value=(ANALYSIS_START.date(), ANALYSIS_END.date()),
                              min_value=pd.Timestamp("2016-09-01").date(), max_value=pd.Timestamp("2018-10-31").date(),
                              help="Default = complete-month analysis window. Earlier/later months are sparse or truncated.")
    start, end = (pd.Timestamp(d[0]), pd.Timestamp(d[1])) if isinstance(d, tuple) and len(d) == 2 else (ANALYSIS_START, ANALYSIS_END)
    statuses = st.sidebar.multiselect("Order status", ALL_STATUSES, default=VALID_STATUSES,
                                      help="GMV conventions exclude canceled/unavailable orders. Add them to inspect cancellations.")
    cregions = st.sidebar.multiselect("Customer region", REGIONS, help="Region of the customer's delivery address.")
    try:
        cats = sorted(cache.items()["category_name"].dropna().unique().tolist())
    except Exception:  # noqa: BLE001 - empty state handled by pages
        cats = []
    categories = st.sidebar.multiselect("Product category", cats, help="Orders with at least one item in the category; "
                                        "merchandise value counts only matching items.")
    sregions = st.sidebar.multiselect("Seller region", REGIONS, help="Region of the seller shipping the item.")
    return Filters(start, end, tuple(statuses or VALID_STATUSES), tuple(cregions), tuple(categories), tuple(sregions))


def get() -> Filters:
    return st.session_state.get("filters") or Filters(ANALYSIS_START, ANALYSIS_END, tuple(VALID_STATUSES), (), (), ())


def apply(f: Filters) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return (orders, items) after applying filters, with consistent order membership."""
    o, i = cache.orders(), cache.items()
    om = (o["purchase_date"] >= f.start) & (o["purchase_date"] <= f.end) & o["order_status"].isin(f.statuses)
    if f.customer_regions:
        om &= o["customer_region"].isin(f.customer_regions)
    o = o[om]
    i = i[i["order_key"].isin(o["order_key"])]
    if f.categories:
        i = i[i["category_name"].isin(f.categories)]
    if f.seller_regions:
        i = i[i["seller_region"].isin(f.seller_regions)]
    if f.item_level:
        o = o[o["order_key"].isin(i["order_key"])]
    return o, i
