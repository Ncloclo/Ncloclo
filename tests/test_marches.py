"""Les marchés hors cryptos dans le panneau : l'état de chacun pour la règle,
les courbes des cartes (cryptos et BRVM comprises) et la fenêtre de détail.
Lecture seule : jamais un ordre."""

import os

import numpy as np
import pandas as pd
import pytest
from test_panel import _cfg, _json, demo_server  # noqa: F401  (fixture du serveur de démonstration)

from panel.data import BotData
from trendguard import acces
from trendguard import multi_actifs as ma


def _series(n=900, drift=0.001, seed=1, start="2023-01-02"):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start, periods=n, tz="UTC")
    return pd.Series(100 * np.exp(np.cumsum(drift + rng.normal(0, 0.01, n))), index=idx)


def _cache(folder, codes):
    folder.mkdir(parents=True, exist_ok=True)
    for k, code in enumerate(codes):
        _series(seed=10 + k).rename("close").to_frame().to_csv(folder / f"{code}.csv", index_label="date")
    return str(folder)


def test_each_market_has_one_page_in_the_menu_order():
    assert [k for k, _c in ma.CLASSES] == ["commodities", "forex", "indices", "stocks", "bonds"]
    assert {c for _k, c in ma.CLASSES} == set(ma.CATEGORIES)
    every = [code for _k, c in ma.CLASSES for code in ma.codes_of(c)]
    assert sorted(every) == sorted(ma.ALL_CODES) and len(every) == len(set(every))
    assert ma.codes_of("Matières premières")[0] == "or"
    assert "mu" in ma.codes_of("Actions") and "qqq" in ma.codes_of("Indices")


def test_market_detail_agrees_with_the_daily_rule_summary():
    close = pd.DataFrame({"or": _series(seed=2), "wti": _series(drift=-0.001, seed=3)})
    daily = {r["code"]: r for r in ma.summary(close)}
    for code in close.columns:
        d = ma.market_detail(code, close[code])
        assert (d["trend"], d["signal"]) == (daily[code]["trend"], daily[code]["signal"])
        assert d["close"] == pytest.approx(float(close[code].iloc[-1]))
        assert d["date"] == str(close.index[-1].date())
    s, d = close["or"], ma.market_detail("or", close["or"])
    assert d["changes"]["1m"] == pytest.approx((s.iloc[-1] / s.iloc[-22] - 1) * 100)
    assert d["sma"] == pytest.approx(s.iloc[-150:].mean())
    assert d["breakout"] == pytest.approx(s.iloc[-31:-1].max())         # plus haut des 30 séances précédentes
    assert d["stop"] < d["close"] and d["vol_pct"] > 0
    assert d["symbol"] == "GC=F"
    assert ma.market_detail("or", pd.Series(dtype=float))["close"] is None


def test_chart_points_and_card_curves():
    s = _series(n=600)
    pts = ma.market_points(s)
    assert len(pts) == 600 and pts[148]["sma"] is None and pts[149]["sma"] is not None   # moyenne dès la 150e séance
    assert all(a["t"] < b["t"] for a, b in zip(pts, pts[1:]))
    assert pts[-1]["close"] == pytest.approx(s.iloc[-1], rel=1e-6) and pts[0]["high"] is None and pts[30]["high"]
    assert 0 < len(ma.market_points(s, days=30)) <= 23
    for win in ma.SPARK_SESSIONS:
        curve = ma.spark(s, win)
        assert 2 <= len(curve) <= ma.SPARK_POINTS and curve[-1] == pytest.approx(s.iloc[-1], rel=1e-6)
    assert len(ma.spark(s, "1m")) == 22
    daily = pd.Series(np.arange(1.0, 401.0), index=pd.date_range("2026-01-01", periods=400, tz="UTC"))
    assert len(ma.spark(daily, "1m", sessions_of=ma.SPARK_DAYS)) == 31                   # une crypto s'échange aussi le dimanche


def test_every_kind_of_value_has_its_card_curve(tmp_path):
    """Une crypto, une matière première, une action de la BRVM : la même
    demande, chacune lue dans son dossier."""
    data = BotData(_cfg(tmp_path), market=None)
    data.multi_cache, data.brvm_cache = _cache(tmp_path / "multi", ["or", "ble"]), str(tmp_path / "brvm")
    data.crypto_cache = str(tmp_path / "cryptos")
    (tmp_path / "brvm").mkdir()
    (tmp_path / "brvm" / "snts.csv").write_text("date,close,volume\n2026-12-22,28000,5\n2026-12-23,28500,7\n", "utf-8")
    (tmp_path / "cryptos").mkdir()
    days = pd.date_range("2026-01-01", periods=100).strftime("%Y-%m-%d")
    (tmp_path / "cryptos" / "btc.csv").write_text(
        "time,PriceUSD,volume_reported_spot_usd_1d\n" + "".join(f"{d},{100 + k},9\n" for k, d in enumerate(days)), "utf-8")
    page = data.sparks("btc/usdt,or,brvm_snts,eurusd,../../.env,OR,ble", "3m")
    assert set(page["sparks"]) == {"btc/usdt", "or", "brvm_snts", "ble"} and page["window"] == "3m"
    assert page["sparks"]["brvm_snts"] == [28000.0, 28500.0] and page["sparks"]["btc/usdt"][-1] == 199.0
    assert len(page["sparks"]["or"]) == 64 and len(page["sparks"]["btc/usdt"]) == 92           # 63 séances, 91 jours
    assert data.sparks("or", "dix ans")["window"] == "1y" and data.sparks("")["sparks"] == {}
    assert len(data.sparks(",".join(["or"] * 500))["sparks"]) == 1


def test_a_curve_follows_the_file_the_bot_rewrites(tmp_path):
    data = BotData(_cfg(tmp_path), market=None)
    data.multi_cache = _cache(tmp_path / "multi", ["or"])
    before = data.sparks("or", "1m")["sparks"]["or"][-1]
    path = tmp_path / "multi" / "or.csv"
    path.write_text(path.read_text("utf-8") + "2026-12-24 00:00:00+00:00,4242.0\n", "utf-8")
    os.utime(path, (2e9, 2e9))
    assert data.sparks("or", "1m")["sparks"]["or"][-1] == 4242.0 != before


def test_the_detail_window_reads_the_daily_cache(tmp_path):
    data = BotData(_cfg(tmp_path), market=None)
    data.multi_cache = _cache(tmp_path / "multi", ["or"])
    one = data.market_info("or", 365)
    assert one["detail"]["code"] == "or" and one["points"] and one["sma"] == ma.REGIME_N
    for bad in ("eurusd", "inconnu"):
        with pytest.raises(ValueError):
            data.market_info(bad)


def test_the_demo_draws_every_value(demo_server):  # noqa: F811
    base, _app = demo_server
    for section in acces.SECTION_NAME:
        code, page = _json(f"{base}/api/values?section={section}")
        assert code == 200 and {r["section"] for r in page["rows"]} == {section}
        keys = [r["key"] for r in page["rows"] if not r["code"].startswith("brvm_")][:60]
        code, got = _json(f"{base}/api/sparks?window=5y&keys={','.join(keys)}")
        assert code == 200 and list(got["sparks"]) == keys
        assert all(2 <= len(c) <= ma.SPARK_POINTS for c in got["sparks"].values())
    code, one = _json(base + "/api/market?code=or")
    assert code == 200 and one["value"]["key"] == "or" and len(one["points"]) > 250
    assert _json(base + "/api/market?code=inconnu")[0] == 400


def test_a_newly_listed_market_is_shown_without_a_rule_signal():
    """Anthropic, cotée depuis le 19/11/2026 : visible, jamais un signal tant
    qu'elle n'a pas l'historique que la règle exige (250 séances)."""
    s = pd.Series([83.0, 84.2, 82.6, 81.9], index=pd.bdate_range("2026-11-19", periods=4, tz="UTC"))
    d = ma.market_detail("ant", s)
    assert d["close"] == 81.9 and d["sma"] is None and not d["trend"] and not d["signal"]
    assert d["changes"]["1m"] is None
    assert [p["sma"] for p in ma.market_points(s)] == [None] * 4 and len(ma.spark(s, "1y")) == 4
