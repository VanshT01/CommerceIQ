"""Shared helpers for analytics modules: warehouse reads, output persistence and chart styling."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from commerceiq.config import get_settings  # noqa: E402
from commerceiq.db import read_sql  # noqa: E402

PALETTE = ["#1F3A5F", "#2F7F86", "#E0A03A", "#C8553D", "#6C8EAD", "#8E7DBE", "#7A9E7E", "#B5B5B5"]
BRL = "R$"


def mart(name: str, schema: str = "analytics", where: str = "") -> pd.DataFrame:
    return read_sql(f"select * from {schema}.{name} {where}")


def out_dir() -> Path:
    d = get_settings().analytics_out_dir
    d.mkdir(parents=True, exist_ok=True)
    return d


def save_frame(df: pd.DataFrame, name: str) -> Path:
    path = out_dir() / f"{name}.parquet"
    df.to_parquet(path, index=False)
    return path


def load_frame(name: str) -> pd.DataFrame:
    return pd.read_parquet(out_dir() / f"{name}.parquet")


def _jsonable(o: Any) -> Any:
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return None if np.isnan(o) else float(o)
    if isinstance(o, (pd.Timestamp,)):
        return o.isoformat()
    if isinstance(o, np.bool_):
        return bool(o)
    return str(o)


def save_json(obj: Any, name: str) -> Path:
    path = out_dir() / f"{name}.json"
    path.write_text(json.dumps(obj, indent=2, default=_jsonable))
    return path


def load_json(name: str) -> Any:
    return json.loads((out_dir() / f"{name}.json").read_text())


def fig_path(name: str) -> Path:
    d = get_settings().figures_dir
    d.mkdir(parents=True, exist_ok=True)
    return d / f"{name}.png"


def style() -> None:
    plt.rcParams.update({
        "figure.figsize": (10, 5), "figure.dpi": 110, "axes.spines.top": False, "axes.spines.right": False,
        "axes.titleweight": "bold", "axes.titlesize": 12, "axes.grid": True, "grid.alpha": 0.25,
        "axes.prop_cycle": matplotlib.cycler(color=PALETTE), "font.size": 10,
    })


def savefig(fig, name: str) -> Path:
    path = fig_path(name)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    return path


def brl(x: float, decimals: int = 0) -> str:
    """Brazilian Real formatting: R$ 1.234.567,89."""
    if x is None or (isinstance(x, float) and np.isnan(x)):
        return "-"
    s = f"{x:,.{decimals}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"{BRL} {s}"


def pct(x: float, decimals: int = 1) -> str:
    return "-" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x * 100:.{decimals}f}%"
