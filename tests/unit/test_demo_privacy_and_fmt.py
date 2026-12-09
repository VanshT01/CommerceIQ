import pandas as pd
import pytest

from bi.demo_data import FORBIDDEN_COLUMNS, validate_demo_dataset
from dashboard.components.fmt import brl, pct


def _write_explorers(d, item_status="delivered"):
    pd.DataFrame({"order_key": [1, 2], "purchase_date": ["2018-01-01", "2018-01-02"],
                  "order_status": ["delivered", "canceled"]}).to_parquet(d / "order_explorer.parquet")
    pd.DataFrame({"order_key": [1], "purchase_date": ["2018-01-01"], "order_status": [item_status]}).to_parquet(
        d / "item_explorer.parquet")


def test_demo_validation_passes_for_aggregates(tmp_path):
    _write_explorers(tmp_path)
    pd.DataFrame({"customer_state": ["SP"], "gmv": [1.0]}).to_parquet(tmp_path / "mart.parquet")
    validate_demo_dataset(tmp_path)


@pytest.mark.parametrize("col", sorted(FORBIDDEN_COLUMNS))
def test_demo_validation_rejects_identifying_columns(tmp_path, col):
    pd.DataFrame({col: ["x"]}).to_parquet(tmp_path / "leak.parquet")
    with pytest.raises(ValueError, match="identifying"):
        validate_demo_dataset(tmp_path)


def test_demo_validation_rejects_inconsistent_keys(tmp_path):
    _write_explorers(tmp_path, item_status="shipped")
    with pytest.raises(ValueError, match="order_key"):
        validate_demo_dataset(tmp_path)


def test_brl_uses_brazilian_separators():
    assert brl(15683706.74) == "R$ 15.683.707"
    assert brl(160.18, 2) == "R$ 160,18"
    assert brl(15683706.74, compact=True) == "R$ 15,68 mi"
    assert brl(float("nan")) == "-" and pct(0.0304) == "3.0%"
