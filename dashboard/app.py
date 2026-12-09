"""CommerceIQ - Streamlit entry point.

    streamlit run dashboard/app.py
COMMERCEIQ_DATA_BACKEND=postgres (default) queries the local warehouse; =demo reads the read-only
precomputed dataset in data/demo (used for the public demo).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="CommerceIQ", page_icon="📊", layout="wide", initial_sidebar_state="expanded")

from dashboard.components import filters, theme  # noqa: E402
from dashboard.services.data_service import get_service  # noqa: E402

theme.apply()
svc = get_service()

with st.sidebar:
    st.markdown("## 📊 CommerceIQ")
    st.caption("E-commerce intelligence on the Olist Brazilian marketplace")
    mode = "Local warehouse (PostgreSQL)" if svc.backend == "postgres" else "Read-only demo (precomputed aggregates)"
    st.markdown(f"<span class='ciq-badge'>{mode}</span><span class='ciq-badge'>Historical data</span>", unsafe_allow_html=True)
    st.caption("Orders 04 Sep 2016 – 17 Oct 2018 · analysis window Jan 2017 – Aug 2018 · amounts in BRL (R$). "
               "Not live transactions.")

health = svc.health()
if not health.get("ok"):
    st.error(f"Data backend unavailable ({svc.backend}): {health.get('error')}")
    st.markdown("Run `make db-up && make pipeline` for the local warehouse, or set `COMMERCEIQ_DATA_BACKEND=demo` "
                "after `make demo-data`.")
    st.stop()

st.session_state["filters"] = filters.render_sidebar()
with st.sidebar:
    st.divider()
    st.caption("Source: Olist Brazilian E-Commerce Public Dataset (Kaggle, CC BY-NC-SA 4.0). "
               "GMV is marketplace merchandise value, not Olist revenue.")

pages = [
    st.Page("views/1_executive_overview.py", title="Executive Overview", icon="🏠", default=True),
    st.Page("views/2_customer_intelligence.py", title="Customer Intelligence", icon="👥"),
    st.Page("views/3_products_sellers.py", title="Products & Sellers", icon="🏷️"),
    st.Page("views/4_logistics.py", title="Logistics & Operations", icon="🚚"),
    st.Page("views/5_predictive.py", title="Predictive Analytics", icon="🔮"),
    st.Page("views/6_quality_statistics.py", title="Data Quality & Statistics", icon="🧪"),
]
st.navigation(pages).run()
