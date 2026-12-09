import numpy as np
import pandas as pd

from ml import demand_forecasting as dfc


def _series(days=200):
    idx = pd.date_range("2017-06-01", periods=days, freq="D")
    weekly = np.tile([100, 110, 105, 98, 90, 60, 55], days // 7 + 1)[:days]
    return pd.Series(weekly + np.linspace(0, 20, days), index=idx, dtype=float)


def test_seasonal_naive_repeats_last_week():
    s = _series()
    fc = dfc.seasonal_naive(s, 10)
    assert np.allclose(fc[:7], s.iloc[-7:].to_numpy()) and np.allclose(fc[7:], s.iloc[-7:-4].to_numpy())


def test_naive_last():
    assert (dfc.naive_last(_series(), 3) == _series().iloc[-1]).all()


def test_lag_features_never_look_past_the_origin():
    s = _series()
    h = 28
    future = pd.date_range(s.index[-1] + pd.Timedelta(days=1), periods=h)
    full = pd.concat([s, pd.Series(np.nan, index=future)])
    f = dfc._lag_features(full, future, h)
    # every lag feature on every future day is computed from observed history only
    assert f.filter(like="lag").notna().all().all()


def test_backtest_uses_only_history_before_each_origin(monkeypatch):
    s = _series(260)
    seen = []

    def spy(history, h):
        seen.append(history.index[-1])
        return np.repeat(history.iloc[-1], h)

    monkeypatch.setattr(dfc, "MODELS", {"spy": spy})
    monkeypatch.setattr(dfc, "load_calendar", lambda: pd.DataFrame())
    origins = [pd.Timestamp("2017-12-01"), pd.Timestamp("2018-01-01")]
    bt = dfc.backtest(s, origins, h=14)
    assert seen == [o - pd.Timedelta(days=1) for o in origins]
    assert bt.groupby("origin")["date"].min().tolist() == origins
    assert bt["horizon"].max() == 14
