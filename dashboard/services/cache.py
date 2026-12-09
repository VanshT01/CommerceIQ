"""Streamlit-cached loaders. Data is loaded once per process (historical data does not change during a
session); filtering happens on small in-memory frames, never by re-running warehouse transformations."""
from __future__ import annotations

import joblib
import pandas as pd
import streamlit as st

from dashboard.services.data_service import DataUnavailable, get_service


@st.cache_data(show_spinner="Loading data…", ttl=3600)
def table(name: str) -> pd.DataFrame:
    return get_service().table(name)


@st.cache_data(show_spinner=False, ttl=3600)
def analysis(name: str) -> pd.DataFrame:
    return get_service().analysis(name)


@st.cache_data(show_spinner=False, ttl=3600)
def analysis_json(name: str):
    return get_service().analysis_json(name)


@st.cache_data(show_spinner=False, ttl=3600)
def artifact(model: str, name: str) -> pd.DataFrame:
    return get_service().artifact(model, name)


@st.cache_data(show_spinner=False, ttl=3600)
def artifact_json(model: str, name: str = "metadata"):
    return get_service().artifact_json(model, name)


@st.cache_resource(show_spinner="Loading model…")
def model(name: str):
    return joblib.load(get_service().model_path(name))


@st.cache_data(show_spinner=False, ttl=3600)
def quality_report() -> dict:
    return get_service().quality_report()


@st.cache_data(show_spinner=False, ttl=3600)
def orders() -> pd.DataFrame:
    o = table("order_explorer")
    o["purchase_date"] = pd.to_datetime(o["purchase_date"])
    return o


@st.cache_data(show_spinner=False, ttl=3600)
def items() -> pd.DataFrame:
    i = table("item_explorer")
    i["purchase_date"] = pd.to_datetime(i["purchase_date"])
    return i


def safe(fn, *args):
    """Return (data, error_message) so pages can render meaningful empty states."""
    try:
        return fn(*args), None
    except (DataUnavailable, FileNotFoundError, KeyError) as exc:
        return None, str(exc)
