import numpy as np
import pandas as pd
import pytest

from ml.evaluation import CostModel, choose_threshold, classification_metrics, forecast_metrics
from ml.features import _prior_counts, chronological_split, labelled, seller_history


def _base():
    """Synthetic orders for two sellers. Seller A's first order is delivered late on 01-10."""
    return pd.DataFrame({
        "primary_seller_id": ["A", "A", "A", "B"],
        "customer_state": ["SP", "SP", "RJ", "SP"],
        "purchased_at": pd.to_datetime(["2018-01-01", "2018-01-05", "2018-01-12", "2018-01-02"]),
        "delivered_at": pd.to_datetime(["2018-01-10", "2018-01-08", "2018-01-20", "2018-01-03"]),
        "delivery_status": ["late", "on_time", "on_time", "on_time"],
        "is_late": [True, False, False, False],
        "delivery_days": [9.0, 3.0, 8.0, 1.0],
    })


def test_prior_counts_use_only_events_strictly_before_query():
    ev = pd.DataFrame({"k": ["a", "a", "a"], "event_ts": pd.to_datetime(["2018-01-01", "2018-01-02", "2018-01-03"]),
                       "v": [1.0, 1.0, 1.0]})
    q = pd.DataFrame({"k": ["a", "a", "b"], "ts": pd.to_datetime(["2018-01-02", "2018-01-10", "2018-01-10"])})
    c = _prior_counts(ev, q, "k", ["v"])
    # the event at exactly 2018-01-02 must NOT count for a query at 2018-01-02
    assert c["cum_n"].tolist() == [1, 3, 0]


def test_seller_history_has_no_target_leakage():
    h = seller_history(_base())
    # order 2 (purchased 01-05): seller A's first order was purchased earlier but delivered 01-10 -> unknown yet
    assert h.loc[1, "seller_prior_orders"] == 0
    # order 3 (purchased 01-12): both earlier A orders delivered by then (01-08 on-time, 01-10 late)
    assert h.loc[2, "seller_prior_orders"] == 2
    assert h.loc[0, "seller_is_new"] == 1
    # smoothed rate stays within (0, 1) and moves towards the observed rate
    assert 0 < h.loc[2, "seller_prior_late_rate_smoothed"] < 1


def test_labelled_excludes_undelivered_and_canceled():
    df = pd.DataFrame({"delivery_status": ["late", "on_time", "not_delivered", "canceled"], "approval_delay_hours": [1, None, 2, 3]})
    assert labelled(df)["delivery_status"].tolist() == ["late"]


def test_chronological_split_is_ordered_and_disjoint():
    ts = pd.date_range("2017-01-01", "2018-08-31", freq="D")
    df = pd.DataFrame({"purchased_at": ts, "y": np.arange(len(ts))})
    s = chronological_split(df, "2017-12-01", "2018-01-01", "2018-04-01", "2018-04-01", "2018-09-01")
    assert s["train"]["purchased_at"].max() < pd.Timestamp("2017-12-01")
    assert s["validation"]["purchased_at"].min() >= pd.Timestamp("2018-01-01")  # December embargo
    assert s["test"]["purchased_at"].min() >= pd.Timestamp("2018-04-01")
    idx = [set(v.index) for v in s.values()]
    assert not (idx[0] & idx[1]) and not (idx[1] & idx[2])


def test_threshold_minimises_cost_on_supplied_set_only():
    rng = np.random.default_rng(0)
    y = rng.random(5000) < 0.1
    p = np.clip(y * 0.3 + rng.random(5000) * 0.5, 0, 1)
    cm = CostModel()
    res = choose_threshold(y, p, cm)
    assert res["expected_cost_per_order"] == pytest.approx(min(res["costs"]), abs=1e-5)
    assert res["expected_cost_per_order"] <= res["cost_if_no_intervention"] + 1e-9
    # flagging nobody costs exactly the late base rate
    assert cm.expected_cost(y, p, 1.01) == pytest.approx(y.mean())


def test_classification_metrics_confusion_matrix():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.6, 0.4, 0.9])
    m = classification_metrics(y, p, 0.5)
    assert m["confusion_matrix"] == {"tn": 1, "fp": 1, "fn": 1, "tp": 1}
    assert m["precision"] == pytest.approx(0.5) and m["recall"] == pytest.approx(0.5)


def test_forecast_metrics():
    m = forecast_metrics(np.array([10.0, 20.0]), np.array([12.0, 18.0]))
    assert m["mae"] == pytest.approx(2.0)
    assert m["wape"] == pytest.approx(4 / 30)
    assert m["bias"] == pytest.approx(0.0)
