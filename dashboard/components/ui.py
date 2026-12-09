"""Reusable UI building blocks."""
from __future__ import annotations

import html

import streamlit as st


def header(title: str, subtitle: str) -> None:
    st.title(title)
    st.markdown(f"<div class='ciq-sub'>{html.escape(subtitle)}</div>", unsafe_allow_html=True)


def kpi(label: str, value: str, delta: str | None = None, direction: str | None = None, help_text: str | None = None) -> None:
    cls = f"dlt {direction}" if direction else "dlt"
    tip = f" title='{html.escape(help_text)}'" if help_text else ""
    d = f"<div class='{cls}'>{html.escape(delta)}</div>" if delta else "<div class='dlt'>&nbsp;</div>"
    st.markdown(f"<div class='ciq-card'{tip}><div class='lbl'>{html.escape(label)}</div>"
                f"<div class='val'>{html.escape(value)}</div>{d}</div>", unsafe_allow_html=True)


def kpi_row(items: list[dict]) -> None:
    cols = st.columns(len(items))
    for c, it in zip(cols, items, strict=True):
        with c:
            kpi(**it)


def section(title: str) -> None:
    st.markdown(f"<div class='ciq-section'>{html.escape(title)}</div>", unsafe_allow_html=True)


def insight(text: str) -> None:
    st.markdown(f"<div class='ciq-insight'>{text}</div>", unsafe_allow_html=True)


def warn(text: str) -> None:
    st.markdown(f"<div class='ciq-warn'>{text}</div>", unsafe_allow_html=True)


def empty_state(what: str, how: str) -> None:
    st.info(f"**{what}** is not available yet. {how}")
