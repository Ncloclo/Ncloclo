"""Animation du rejeu : même décisions que le backtest, page autonome,
portefeuille paper lu sans modifier la base du bot."""

import json
import logging
import os

import ccxt
import pytest

import trendguard_bot as tg
import v29
from test_trendguard import N_DAYS, SIM_FROM, synthetic_market
from trendguard import replay_animation as ra
from trendguard import trend_strategy as ts


@pytest.fixture(scope="module")
def replay():
    close, volume = synthetic_market()
    start = str(close.index[SIM_FROM].date())
    return close, volume, start, ra.build_replay(close, volume, start)


def test_replay_matches_backtest_and_is_consistent(replay):
    close, volume, start, data = replay
    bt = ts.backtest(close, volume, ts.TrendParams(), start,
                     str(close.index[N_DAYS - 1].date()))
    closed = [e for e in data["episodes"] if e["d1"] is not None]
    assert [round(e["pnl"], 2) for e in closed] == [round(t["pnl"], 2) for t in bt.trades]
    assert data["equity"][-1] == pytest.approx(bt.equity.iloc[-1], rel=1e-6)
    n = len(data["dates"])
    assert n == N_DAYS - SIM_FROM and len(data["equity"]) == len(data["events"]) == n
    for e in data["episodes"]:
        held = (e["d1"] if e["d1"] is not None else n) - e["d0"]
        assert len(e["stops"]) == len(e["dis"]) == held          # un stop par jour détenu
        assert all(b >= a for a, b in zip(e["stops"], e["stops"][1:]))   # ne descend jamais
        assert all(d < s for d, s in zip(e["dis"], e["stops"]))   # catastrophe sous clôture
    buys = sum(len(ev["e"]) for ev in data["events"])
    sells = sum(len(ev["x"]) for ev in data["events"])
    assert buys == len(data["episodes"]) and sells == len(closed) == data["metrics"]["trades"]
    # Réglages montrés par la page : ceux du rejeu, arrêt d'urgence compris ;
    # un jour sous arrêt d'urgence est marqué (ici, jamais).
    assert data["params"]["risk_pct"] == 0.01 and data["params"]["kill_drawdown"] == 0.40
    assert data["params"]["kill_resume_days"] == 60
    assert not any(ev.get("h") or ev.get("r") for ev in data["events"])


def _page(data, **extra):
    if not os.path.exists(ra.TEMPLATE):
        pytest.skip("gabarit absent (image Docker)")
    return ra.render_html({**data, "generated": "2026-09-27 12:00 UTC",
                           "paper_live": None, **extra})


def _payload(page):
    block = page.split('<script type="application/json" id="replay-data">', 1)[1]
    return json.loads(block.split("</script>", 1)[0])


def test_render_html_is_a_standalone_page(replay):
    *_, data = replay
    page = _page(data)
    assert page.startswith("<!doctype html>") and "<title>Rejeu TrendGuard</title>" in page
    # Style et script intégrés : rien à charger à côté de la page.
    assert ra.PLACEHOLDER not in page and ra.CSS_TAG not in page and ra.JS_TAG not in page
    assert "<style>" in page and '"use strict"' in page
    assert "Content-Security-Policy" in page and "connect-src" not in page   # default-src 'none'
    assert _payload(page)["dates"] == data["dates"]


def test_render_html_writes_strict_json_without_losing_trade(replay):
    """Sans trade perdant (période calme, aucun trade), le facteur de profit
    vaut l'infini : la page doit rester du JSON strict, sinon JSON.parse
    échoue et la page se croit sans données."""
    *_, data = replay
    metrics = {**data["metrics"], "profit_factor": float("inf"), "sharpe": float("nan")}
    page = _page(data, metrics=metrics)
    block = page.split('<script type="application/json" id="replay-data">', 1)[1]
    block = block.split("</script>", 1)[0]
    assert "Infinity" not in block and "NaN" not in block
    payload = json.loads(block, parse_constant=lambda c: pytest.fail(f"constante {c}"))
    assert payload["metrics"]["profit_factor"] is None and payload["metrics"]["sharpe"] is None


def test_render_html_data_cannot_inject_markup(replay):
    """Un texte des données (nom, date…) ne peut ni fermer le bloc JSON ni
    ajouter une balise à la page."""
    *_, data = replay
    evil = "</script><script>alert(1)</script><!--"
    page = _page(data, generated=evil)
    assert evil not in page and page.count("<script") == 2
    assert _payload(page)["generated"] == evil


def test_paper_portfolio_read_only(tmp_path):
    close, _ = synthetic_market()
    db = str(tmp_path / "tg.db")
    store = v29.Store(db, logging.getLogger("t"))
    store.set_kv(tg.TrendGuardBot.STATE_KEY, {
        "last_decision_day": "2026-09-25", "paper": {"cash": 5_000.0, "holdings": {"eth": {
            "qty": 1.5, "entry": 2000.0, "stop": 1800.0, "high": 2100.0, "disaster": 1700.0,
            "entry_date": "2026-09-26T00:02:00+00:00", "risk_quote": 100.0, "cost": 3000.0}}}})
    store.close()
    before = os.path.getmtime(db)
    live = ra.read_paper_portfolio(db, close)
    assert live["last_decision_day"] == "2026-09-25"
    assert live["holdings"][0]["a"] == "eth" and live["holdings"][0]["date"] == "2026-09-26"
    assert live["holdings"][0]["last"] == pytest.approx(close["eth"].iloc[-1], rel=1e-5)
    assert os.path.getmtime(db) == before
    assert ra.read_paper_portfolio(str(tmp_path / "absente.db"), close) is None


def test_public_klines_without_market_list():
    """Bougies demandées directement (/api/v3/klines, hôte public sans
    restriction géographique) : pas de téléchargement de la liste des
    marchés, valeurs Binance (texte) converties en nombres."""
    calls = []

    class Raw:
        def publicGetKlines(self, params):
            calls.append(params)
            return [[1790467200000, "84433.11", "85159.03", "84257.07", "84494.00", "812.5",
                     1790553599999, "0", 1, "0", "0", "0"]]

        def load_markets(self):
            raise AssertionError("liste des marchés inutile")

    rows = ra.PublicKlines(Raw()).fetch_ohlcv("BTC/USDT", "1d", since=1790380800000, limit=5)
    assert rows == [[1790467200000, 84433.11, 85159.03, 84257.07, 84494.0, 812.5]]
    assert calls == [{"symbol": "BTCUSDT", "interval": "1d", "limit": 5, "startTime": 1790380800000}]
    assert ra.public_client().urls["api"]["public"] == ra.PUBLIC_DATA_API


def test_public_klines_fetch_time_and_network_error():
    """fetch_time délègue et convertit en entier ; une panne réseau n'est
    pas avalée (le retard/l'échec doit rester visible, pas un succès
    silencieux)."""
    class Raw:
        def fetch_time(self):
            return 1790467200123.0

    assert ra.PublicKlines(Raw()).fetch_time() == 1790467200123

    class Down:
        def fetch_time(self):
            raise ccxt.NetworkError("data-api.binance.vision injoignable")

        def publicGetKlines(self, params):
            raise ccxt.NetworkError("data-api.binance.vision injoignable")

    with pytest.raises(ccxt.NetworkError):
        ra.PublicKlines(Down()).fetch_time()
    with pytest.raises(ccxt.NetworkError):
        ra.PublicKlines(Down()).fetch_ohlcv("BTC/USDT")
