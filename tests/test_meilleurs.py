"""Idées des meilleurs suiveurs de tendance (research/meilleurs.py) : crochets
de renforts et de cash rémunéré du backtest, filtres, taux du cash et verdict
fixé d'avance."""

import pandas as pd
import pytest

from research import meilleurs
from test_trendguard import SIM_FROM, synthetic_market
from trendguard import trend_strategy as ts


def _window(close):
    return str(close.index[SIM_FROM].date()), str(close.index[-1].date())


def test_without_add_on_the_loop_is_the_bot_loop():
    close, volume = synthetic_market()
    p = ts.TrendParams()
    start, end = _window(close)
    base = ts.backtest(close, volume, p, start, end)
    same = ts.backtest(close, volume, p, start, end, hooks=ts.BacktestHooks(add_on=(2.0, 0, 0.5)))
    assert [round(t["pnl"], 9) for t in same.trades] == [round(t["pnl"], 9) for t in base.trades]
    assert same.equity.iloc[-1] == pytest.approx(base.equity.iloc[-1], rel=1e-12)


def test_add_ons_stay_under_the_portfolio_caps():
    close, volume = synthetic_market()
    p = ts.TrendParams()
    start, end = _window(close)
    res = ts.backtest(close, volume, p, start, end, hooks=ts.BacktestHooks(add_on=(0.5, 3, 0.5)))
    assert res.trades
    assert (res.exposure <= 1.0 + 1e-9).all()                       # jamais plus que le capital
    assert all(t["r"] > -2.5 for t in res.trades)                  # risque compté avec les renforts


def test_the_top_third_keeps_the_strongest_momentum():
    snap = {a: {"mom": float(m)} for a, m in zip("abcdef", (6, 5, 4, 3, 2, 1))}
    snap["g"] = {"mom": float("nan")}
    assert set(meilleurs.top_third(0, snap)) == {"a", "b"}


def test_a_variant_must_beat_the_rule_on_both_periods():
    stats = {"ref": [{"calmar": 1.6}, {"calmar": 0.9}],
             "both": [{"calmar": 1.7}, {"calmar": 1.0}],
             "one": [{"calmar": 1.9}, {"calmar": 0.8}]}
    assert meilleurs.passing(stats) == ["both"]


def test_the_volatility_target_is_bounded():
    hooks = meilleurs.vol_target(0.08, 0.5, 1.5)()
    scale = hooks.risk_scale
    assert scale is not None
    values = [scale(i, 100.0 * (1.2 if i % 2 else 0.8), 100.0) for i in range(80)]
    assert values[0] == 1.0                                        # volatilité encore inconnue
    assert values[-1] == pytest.approx(0.5)                        # très volatil : borne basse


def test_cash_paid_at_zero_changes_nothing_and_a_positive_rate_adds_interest():
    close, volume = synthetic_market()
    p = ts.TrendParams()
    start, end = _window(close)
    base = ts.backtest(close, volume, p, start, end)
    zero = ts.backtest(close, volume, p, start, end, hooks=ts.BacktestHooks(cash_yield=lambda i: 0.0))
    paid = ts.backtest(close, volume, p, start, end, hooks=ts.BacktestHooks(cash_yield=lambda i: 0.05))
    assert zero.equity.iloc[-1] == pytest.approx(base.equity.iloc[-1], rel=1e-12)
    assert paid.equity.iloc[-1] > base.equity.iloc[-1]


def test_the_cash_rate_is_the_one_known_the_day_before(tmp_path):
    days = pd.date_range("2024-01-01", periods=5, freq="D", tz="UTC")
    pd.DataFrame({"date": days[[0, 2]], "close": [4.0, 5.0]}).to_csv(tmp_path / "us3m.csv",
                                                                     index=False)
    rates = meilleurs.cash_rates(pd.DataFrame(index=days), str(tmp_path))
    assert list(rates) == pytest.approx([0.0, 0.04, 0.04, 0.05, 0.05])


def test_without_rate_file_the_cash_earns_nothing(tmp_path):
    days = pd.date_range("2024-01-01", periods=3, freq="D", tz="UTC")
    assert list(meilleurs.cash_rates(pd.DataFrame(index=days), str(tmp_path))) == [0.0, 0.0, 0.0]
