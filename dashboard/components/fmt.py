"""Formatting helpers (Brazilian Real, percentages)."""
from __future__ import annotations

import math


def _isnan(x) -> bool:
    return x is None or (isinstance(x, float) and math.isnan(x))


def brl(x, decimals: int = 0, compact: bool = False) -> str:
    if _isnan(x):
        return "-"
    if compact and abs(x) >= 1e6:
        return "R$ " + f"{x / 1e6:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " mi"
    if compact and abs(x) >= 1e3:
        return "R$ " + f"{x / 1e3:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") + " mil"
    s = f"{x:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def pct(x, decimals: int = 1) -> str:
    return "-" if _isnan(x) else f"{x * 100:.{decimals}f}%"


def num(x, decimals: int = 0) -> str:
    return "-" if _isnan(x) else f"{x:,.{decimals}f}"
