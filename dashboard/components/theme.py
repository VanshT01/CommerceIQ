"""Visual design system: palette, Plotly template and CSS for the CommerceIQ dashboard."""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

NAVY, TEAL, AMBER, RED, SLATE, VIOLET, SAGE, GREY = "#1F3A5F", "#2F7F86", "#E0A03A", "#C8553D", "#6C8EAD", "#8E7DBE", "#7A9E7E", "#AEB6C1"
SEQ = [NAVY, TEAL, AMBER, RED, SLATE, VIOLET, SAGE, GREY]
GOOD, BAD = TEAL, RED

pio.templates["commerceiq"] = go.layout.Template(layout=go.Layout(
    font=dict(family="Inter, -apple-system, Segoe UI, Roboto, sans-serif", size=13, color="#1B2430"),
    colorway=SEQ, paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    title=dict(font=dict(size=15, color="#1B2430"), x=0, xanchor="left"),
    margin=dict(l=10, r=10, t=48, b=10),
    xaxis=dict(showgrid=False, linecolor="#D5DAE1", ticks="outside", tickcolor="#D5DAE1"),
    yaxis=dict(gridcolor="#E9EDF2", zeroline=False),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1, title_text=""),
    hoverlabel=dict(bgcolor="white", font_size=12),
))
pio.templates.default = "commerceiq"

CSS = """
<style>
  .block-container {padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1400px;}
  h1, h2, h3 {letter-spacing: -0.01em;}
  h1 {font-size: 1.75rem !important; font-weight: 700 !important; color: #1B2430;}
  .ciq-sub {color:#5B6676; font-size:0.95rem; margin-top:-0.6rem; margin-bottom:1.1rem;}
  .ciq-card {background:#FFFFFF; border:1px solid #E3E7ED; border-radius:12px; padding:14px 16px 12px 16px;
             box-shadow:0 1px 2px rgba(16,24,40,0.04); height:100%;}
  .ciq-card .lbl {color:#5B6676; font-size:0.78rem; text-transform:uppercase; letter-spacing:0.04em; font-weight:600;}
  .ciq-card .val {color:#1B2430; font-size:1.35rem; font-weight:700; margin-top:2px;}
  .ciq-card .dlt {font-size:0.8rem; margin-top:2px; color:#5B6676;}
  .ciq-card .dlt.up {color:#2F7F86;} .ciq-card .dlt.down {color:#C8553D;}
  .ciq-insight {background:#EEF5F6; border-left:4px solid #2F7F86; border-radius:8px; padding:12px 16px; margin:6px 0 10px 0;
                color:#1B2430; font-size:0.93rem;}
  .ciq-warn {background:#FFF6E8; border-left:4px solid #E0A03A; border-radius:8px; padding:10px 14px; margin:6px 0 10px 0;
             color:#4A3A1A; font-size:0.88rem;}
  .ciq-section {margin-top:1.4rem; margin-bottom:0.2rem; font-weight:700; font-size:1.1rem; color:#1B2430;
                border-bottom:1px solid #E3E7ED; padding-bottom:4px;}
  .ciq-badge {display:inline-block; padding:2px 8px; border-radius:999px; font-size:0.72rem; font-weight:600;
              background:#E8EEF6; color:#1F3A5F; margin-right:6px;}
  [data-testid="stSidebar"] {background:#FFFFFF; border-right:1px solid #E3E7ED;}
  [data-testid="stMetricValue"] {font-size:1.4rem;}
</style>
"""


def apply() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
