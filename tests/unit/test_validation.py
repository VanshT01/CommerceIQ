from pathlib import Path

import pandas as pd
import pytest

from ingestion.schemas import SOURCES, SourceSpec
from ingestion.validate_sources import (
    SchemaValidationError,
    SourceDiscoveryError,
    blocking_failures,
    coerce_types,
    convert_column,
    discover_sources,
    domain_rules,
    mark_duplicate_keys,
    validate_header,
    validate_source,
)


def test_convert_column_types():
    assert convert_column(pd.Series(["1.5", "x", None]), "float").isna().tolist() == [False, True, True]
    ints = convert_column(pd.Series(["3", "3.5", "abc"]), "int")
    assert ints.iloc[0] == 3 and ints.iloc[1:].isna().all()
    ts = convert_column(pd.Series(["2018-01-02 10:00:00", "02/01/2018"]), "timestamp")
    assert ts.iloc[0] == pd.Timestamp("2018-01-02 10:00") and pd.isna(ts.iloc[1])
    assert convert_column(pd.Series(["  a "]), "string").iloc[0] == "a"
    with pytest.raises(ValueError):
        convert_column(pd.Series(["1"]), "decimal")


def test_coerce_types_records_reasons_for_invalid_and_missing_required():
    spec = SOURCES["order_items"]
    raw = pd.DataFrame({c: ["x"] * 3 for c in spec.columns})
    raw["order_id"] = ["o1", None, "o3"]
    raw["order_item_id"] = ["1", "1", "1"]
    raw["shipping_limit_date"] = ["2018-01-01 00:00:00"] * 3
    raw["price"] = ["10.0", "5", "not-a-number"]
    raw["freight_value"] = ["1.0", "1.0", "1.0"]
    _, reasons = coerce_types(spec, raw)
    assert reasons.iloc[0] == ""
    assert "missing_required:order_id" in reasons.iloc[1]
    assert "invalid_float:price" in reasons.iloc[2]


def test_domain_rules_reject_negative_price_and_flag_zero_freight():
    spec = SOURCES["order_items"]
    typed = pd.DataFrame({"price": [10.0, -1.0, 5.0], "freight_value": [0.0, 2.0, 3.0]})
    reasons, flags = domain_rules(spec, typed, pd.Series(["", "", ""], dtype=object))
    assert reasons.tolist() == ["", "negative_price", ""]
    assert flags["zero_freight_items"] == 1


def test_review_score_out_of_range_rejected():
    typed = pd.DataFrame({"review_score": pd.array([5, 0, 6, None], dtype="Int64")})
    reasons, _ = domain_rules(SOURCES["order_reviews"], typed, pd.Series([""] * 4, dtype=object))
    assert reasons.tolist() == ["", "review_score_out_of_range", "review_score_out_of_range", ""]


def test_duplicate_keys_keep_first():
    spec = SourceSpec("t", "t.csv", {"k": "string", "v": "int"}, primary_key=("k",))
    typed = pd.DataFrame({"k": ["a", "b", "a"], "v": [1, 2, 3]})
    reasons, n = mark_duplicate_keys(spec, typed, pd.Series([""] * 3, dtype=object))
    assert n == 1 and reasons.tolist() == ["", "", "duplicate_primary_key"]


def test_header_validation_detects_missing_columns():
    spec = SourceSpec("t", "t.csv", {"a": "string", "b": "int"}, primary_key=("a",))
    with pytest.raises(SchemaValidationError):
        validate_header(spec, pd.DataFrame({"a": ["x"]}))


def test_discover_sources_reports_missing_files(tmp_path: Path):
    with pytest.raises(SourceDiscoveryError, match="Missing expected source files"):
        discover_sources(tmp_path)
    with pytest.raises(SourceDiscoveryError, match="not found"):
        discover_sources(tmp_path / "nope")


def test_validate_source_quarantines_bad_rows_and_keeps_good(tmp_path: Path):
    spec = SOURCES["order_payments"]
    p = tmp_path / spec.filename
    p.write_text("order_id,payment_sequential,payment_type,payment_installments,payment_value\n"
                 "o1,1,credit_card,2,100.50\n"
                 "o2,1,boleto,1,-3\n"
                 "o3,1,voucher,1,abc\n"
                 "o1,1,credit_card,2,100.50\n")
    vs = validate_source(spec, p)
    assert len(vs.valid) == 1 and len(vs.rejected) == 3
    reasons = set(vs.rejected["reject_reason"])
    assert {"negative_payment", "invalid_float:payment_value", "duplicate_primary_key"} <= reasons
    assert vs.rows_read == 4 and len(vs.checksum) == 64
    assert vs.rejected["_source_row_number"].tolist() == [2, 3, 4]


def test_blocking_failures_threshold():
    class Fake:
        def __init__(self, n_valid, n_rej):
            self.valid, self.rejected = pd.DataFrame(index=range(n_valid)), pd.DataFrame(index=range(n_rej))
            self.spec = SOURCES["orders"]

        @property
        def rows_read(self):
            return len(self.valid) + len(self.rejected)

    assert blocking_failures({"orders": Fake(1000, 5)}) == []
    assert blocking_failures({"orders": Fake(100, 5)})
