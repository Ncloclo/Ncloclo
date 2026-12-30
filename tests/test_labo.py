"""Le laboratoire des techniques (trendguard/labo_moteur.py, techniques.py,
labo_epreuves.py) : ce que coûte un ordre, ce que voit une technique, et ce
qu'il faut pour en croire une. Cours inventés, rien d'autre."""

import numpy as np
import pandas as pd
import pytest

from trendguard import labo_epreuves as le
from trendguard import labo_moteur as lm
from trendguard import techniques as tq
from trendguard import trend_strategy as ts

COST = 0.001


def days(n, start="2015-01-01", freq="B"):
    return pd.date_range(start, periods=n, freq=freq, tz="UTC")


def section(closes, opens=None, cost=COST, **kw):
    named = {f"v{i}": s for i, s in enumerate(closes)}
    return lm.build("essai", named, {k: cost for k in named}, {f"v{i}": s for i, s in enumerate(opens)} if opens else {k: s.shift(1).fillna(s) for k, s in named.items()}, **kw)


def flat(sec, *when):
    """Un achat demandé ces jours-là, sur la première valeur."""
    out = np.zeros(sec.close.shape, bool)
    for t in when:
        out[t, 0] = True
    return out


def wavy(n, seed, drift=0.0, vol=0.01, start="2010-01-01"):
    rng = np.random.default_rng(seed)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(drift, vol, n))), index=days(n, start))


# ---------- L'exécution ----------

def test_an_order_waits_for_the_next_opening_and_pays_its_costs():
    index = days(300)
    c = pd.Series(100.0 + (np.arange(300) % 2), index=index)                      # 100, 101, 100… : volatilité de 1
    o = c.copy()
    o.iloc[261] = 104.0
    sec = section([c], [o])
    r = lm.replay(sec, flat(sec, 260), None, lm.Leave(own=False, days=5), "2015-01-01", "2016-12-31")
    (t,) = r.trades
    assert (t.bought, t.why) == (261, "temps") and t.sold == 266                   # 5 séances tenues, vendue à l'ouverture suivante
    unit = 100 * (1 + COST) - (100 - 3 * sec.vol[260, 0]) * (1 - COST)
    qty = min(0.01 * 10_000 / unit, 0.25 * 10_000 / 100)
    assert t.pnl == pytest.approx(qty * (o.iloc[266] * (1 - COST) - 104.0 * (1 + COST)), rel=1e-6)
    assert t.r == pytest.approx(t.pnl / (qty * unit), rel=1e-6) and r.value[-1] == pytest.approx(10_000 + t.pnl)


def test_the_stop_is_judged_at_the_close_and_a_gap_costs_more_than_planned():
    index = days(300)
    c = pd.Series(100.0 + (np.arange(300) % 2), index=index)
    c.iloc[270:] = 90.0
    o = c.shift(1).fillna(c)
    o.iloc[271] = 80.0                                                              # ouverture très basse le lendemain
    sec = section([c], [o])
    r = lm.replay(sec, flat(sec, 260), None, lm.Leave(own=False), "2015-01-01", "2016-12-31")
    assert [(t.why, t.sold) for t in r.trades] == [("stop", 271)] and r.trades[0].r < -4


def test_an_opening_under_the_stop_cancels_the_purchase():
    c = pd.Series(100.0 + (np.arange(300) % 2), index=days(300))
    o = c.copy()
    o.iloc[261] = 90.0
    sec = section([c], [o])
    assert lm.replay(sec, flat(sec, 260), None, lm.Leave(), "2015-01-01", "2016-12-31").trades == []


def test_a_closed_market_waits_and_a_market_that_stops_is_sold():
    long, short = days(300), days(300).delete([261, 262])
    a = pd.Series(100.0 + (np.arange(298) % 2), index=short).iloc[:280]
    b = pd.Series(50.0, index=long)
    sec = section([a, b])
    (t,) = lm.replay(sec, flat(sec, 260), None, lm.Leave(own=False), "2015-01-01", "2016-12-31").trades
    assert sec.days[t.bought] == long[263] and t.why == "fin" and sec.days[t.sold] == a.index[-1]


def test_one_more_day_of_delay_and_doubled_costs():
    c = pd.Series(100.0 + (np.arange(300) % 2), index=days(300))
    sec = section([c])
    how = lm.Leave(own=False, days=5)
    on_time, late = (lm.replay(sec, flat(sec, 260), None, how, "2015-01-01", "2016-12-31", late=k).trades[0] for k in (0, 1))
    assert (late.bought, late.sold) == (on_time.bought + 1, on_time.sold + 2)
    dear = lm.replay(sec, flat(sec, 260), None, how, "2015-01-01", "2016-12-31", costs=2.0).trades[0]
    assert dear.r < on_time.r


def test_the_purse_keeps_its_limits():
    many = [wavy(400, k, 0.001) for k in range(30)]
    sec = section(many)
    buy = np.zeros(sec.close.shape, bool)
    buy[300] = True
    till = lm.Till(sec, lm.Leave(own=False), None, lm.PURSE, sec.cost, 0)
    till.order(300, np.arange(30), np.nan_to_num(sec.mom[300]), 10_000.0)
    asked = [(i, q * sec.close[300, i], q * u) for i, (q, _s, u, _w) in till.buys.items()]
    assert 1 <= len(asked) <= lm.PURSE.most and sum(r for _i, _v, r in asked) <= 600.0 + 1e-6 and max(v for _i, v, _r in asked) <= 2_500.0 + 1e-6
    best = sorted(range(30), key=lambda i: -sec.mom[300, i])[:len(asked)]
    assert sorted(i for i, _v, _r in asked) == sorted(best)                         # l'élan le plus fort d'abord


def test_the_bench_agrees_with_the_backtest_of_the_bot():
    """La règle du bot, rejouée par sa propre boucle et par le banc : presque les
    mêmes trades (le banc achète à l'ouverture suivante)."""
    index = pd.date_range("2018-01-01", periods=1500, freq="D", tz="UTC")
    rng = np.random.default_rng(3)
    close = pd.DataFrame({a: 100 * np.exp(np.cumsum(rng.standard_t(4, 1500) * 0.02 + 0.001 + 0.004 * np.sin(np.arange(1500) / 90 + k)))
                          for k, a in enumerate(("btc", "eth", "ada", "xrp", "ltc"))}, index=index)
    volume = close * 0 + 1e8
    p = ts.TrendParams()
    sec = lm.build("crypto", {a: close[a] for a in close}, {a: p.fee + p.slippage for a in close}, volumes={a: volume[a] for a in close}, leader="btc")
    sig = tq.BOT.on(sec)
    mine = lm.figures(lm.replay(sec, sig.buy, sig.sell, tq.BOT.leave, "2018-01-01", "2022-02-08"))
    his = ts.backtest(close, volume, p, "2018-01-01", "2022-02-08").metrics
    assert his["trades"] >= 20 and abs(mine["n"] - his["trades"]) <= 3
    assert mine["growth"] * 100 == pytest.approx(his["cagr_pct"], abs=3.0) and mine["mean_r"] == pytest.approx(his["expectancy_r"], abs=0.15)


# ---------- Ce que voit une technique ----------

@pytest.fixture(scope="module")
def market():
    return [wavy(1_700, k, 0.0004 * (k % 3), 0.008 + 0.002 * (k % 4)) for k in range(9)]


@pytest.mark.parametrize("key", sorted(tq.BY_KEY))
def test_no_technique_sees_the_future(market, key):
    """Les mêmes décisions, que la suite soit connue ou non."""
    cut = 1_555
    whole, short = section(market), section([c.iloc[:cut] for c in market])
    a, b = tq.BY_KEY[key].on(whole), tq.BY_KEY[key].on(short)
    assert (a.buy[:cut] == b.buy).all() and a.buy.any()
    if a.sell is not None:
        assert (a.sell[:cut] == b.sell).all()


@pytest.mark.parametrize("key", [k for k, *_ in tq.LEAVES])
def test_no_way_of_selling_sees_the_future(market, key):
    whole, short = section(market), section([c.iloc[:1_555] for c in market])
    (style, a), (_same, b) = tq.leaving(whole, key), tq.leaving(short, key)
    assert (a is None and b is None and not style.own) or (a[:1_555] == b).all()


def test_each_technique_buys_when_it_says():
    up = pd.Series(np.linspace(100, 200, 700), index=days(700))
    sec = section([up] + [wavy(700, k, start="2015-01-01") for k in range(6)])
    broke = tq.BY_KEY["tortues55"].on(sec).buy[:, 0]
    assert not broke[:55].any() and broke[56:].all()
    monthly = np.flatnonzero(tq.BY_KEY["moyenne200"].on(sec).buy[:, 0])
    assert len(monthly) >= 20 and all(sec.days[t].month != sec.days[t - 1].month for t in monthly)
    turn = np.flatnonzero(tq.BY_KEY["fin_de_mois"].on(sec).buy[:, 0])
    assert all(np.busday_count(sec.days[t].date() + pd.Timedelta(days=1), (sec.days[t] + pd.offsets.MonthBegin(1)).date()) == 1 for t in turn)
    winter = tq.BY_KEY["halloween"].on(sec)
    assert {sec.days[t].month for t in np.flatnonzero(winter.buy[:, 0])} == {11} and {sec.days[t].month for t in np.flatnonzero(winter.sell[:, 0])} == {5}
    strong = tq.BY_KEY["force_relative"].on(sec)
    assert strong.buy.sum(axis=1).max() <= 3                                       # un tiers de sept valeurs


def test_neighbours_move_each_number_but_not_the_shares():
    assert tq.neighbours(tq.BY_KEY["tortues55"]) == [{"high": 44.0}, {"high": 69.0}, {"low": 16.0}, {"low": 25.0}]
    assert {k for q in tq.neighbours(tq.BY_KEY["force_relative"]) for k in q} == {"long", "skip"}
    assert {"wide": 1.6} in tq.neighbours(tq.BY_KEY["keltner"]) and tq.neighbours(tq.BY_KEY["rsi2"])[0] == {"days": 1.0}


# ---------- Ce qu'il faut pour en croire une ----------

def bench(closes):
    sec = section(closes)
    return le.Bench(sec, [le.Epoch("recherche", "2010-01-01", "2013-12-31"), le.Epoch("a", "2014-01-01", "2016-12-31"), le.Epoch("b", "2017-01-01", "2019-12-31")])


@pytest.fixture(autouse=True)
def quick(monkeypatch):
    monkeypatch.setattr(le, "DRAWS", 20)
    monkeypatch.setattr(le, "HALVES", 8)


def test_a_market_without_memory_gives_nothing():
    b = bench([wavy(2_600, 100 + k, -0.0002) for k in range(12)])
    pairs, tried = le.search(b)
    assert len(tried) >= len(tq.TECHNIQUES)
    assert all(le.verdict(le.trials(b, p, 18)) == le.REFUSED for p in pairs)


def test_real_trends_pass_the_trials():
    """De longues hausses et de longues baisses, propres à chaque valeur."""
    def trending(k):
        rng, out = np.random.default_rng(k), []
        while len(out) < 2_600:
            out += list(rng.normal(rng.choice([-0.004, 0.005]), 0.008, int(rng.integers(90, 260))))
        return pd.Series(50 * np.exp(np.cumsum(out[:2_600])), index=days(2_600, "2010-01-01"))
    b = bench([trending(k) for k in range(16)])
    pairs, _tried = le.search(b)
    assert pairs and len({p.buy for p in pairs}) == len(pairs) <= le.KEPT_PAIRS
    passed = le.trials(b, pairs[0], 18)
    assert [t.key for t in passed] == ["trades", "gain", "frais", "retard", "voisins", "sans_meilleur", "moities", "hasard", "essais"]
    assert le.verdict(passed) in (le.RETAINED, le.TRIED) and passed[1].value > le.SURE


def test_the_verdict_forgives_two_late_trials_never_an_early_one():
    def said(*missed):
        return [le.Trial(str(k), k not in missed, 0.0, 0.0) for k in range(9)]
    assert le.verdict(said()) == le.RETAINED and le.verdict(said(7, 8)) == le.TRIED
    assert le.verdict(said(6, 7, 8)) == le.REFUSED and le.verdict(said(1)) == le.REFUSED


def test_many_attempts_raise_the_bar():
    rng = np.random.default_rng(1)
    daily = rng.normal(0.0008, 0.01, 2_000)
    alone, among = le.deflated(daily, 1), le.deflated(daily, 100)
    assert alone > 0.95 > among and le.deflated(np.zeros(100), 5) == 0.0


def test_epochs_put_end_to_end_are_one_purse():
    sec = section([wavy(800, 5, 0.001)])
    a, b = (lm.held_equal(sec, s, e) for s, e in (("2011-01-03", "2011-12-30"), ("2012-01-02", "2012-12-31")))
    whole = lm.joined([a, b])
    assert whole.value[-1] / whole.value[0] == pytest.approx(a.value[-1] / a.value[0] * b.value[-1] / b.value[0])
