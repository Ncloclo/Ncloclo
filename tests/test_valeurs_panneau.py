"""Toutes les valeurs dans le panneau : leurs deux routes, les cours du moment
des cryptos, les actions de la BRVM, les graphiques des cryptos suivies."""

import json

import pytest
from test_panel import _cfg, _json, demo_server  # noqa: F401  (fixture du serveur de démonstration)

from panel import interface
from panel import server as ps
from panel.control import BotControl
from panel.data import BotData
from panel.market import Market
from tests.commun_valeurs import DAY, NAMES, book, everything
from trendguard import acces, brvm, savoir
from trendguard import sections_suivi as su

BRVM = {"session": DAY, "error": "", "sessions": 1, "indices": [], "activity": {}, "stocks": [
    {"symbol": "SNTS", "name": "Sonatel Senegal", "volume": 10.0, "prev": 28000.0, "open": 28000.0, "close": 28500.0, "change": 1.79}]}


def test_the_demo_shows_the_six_sections_the_same_way(demo_server):                          # noqa: F811
    base, _app = demo_server
    code, page = _json(base + "/api/values")
    assert code == 200 and {r["section"] for r in page["rows"]} == set(acces.SECTION_NAME) and "NaN" not in json.dumps(page)
    assert all(r["unit"] and r["close"] for r in page["rows"]) and any(r["code"] == "brvm_snts" for r in page["rows"])
    code, brief = _json(base + "/api/overview")
    assert code == 200 and "rows" not in brief and brief["count"] == len(page["rows"])
    assert [s["id"] for s in brief["sections"]] == [k for k, _n in acces.SECTIONS]
    assert [s["followed"] for s in brief["sections"]] == [s["followed"] for s in page["sections"]]
    assert len(json.dumps(brief)) < 40_000                                       # le tableau de bord reste léger
    assert all(s["on"] and s["pocket"] for s in brief["sections"]) and len(brief["stake"]) == len(brief["trial"]["positions"])
    assert {r["key"] for r in page["rows"] if r["held"]} == {p["key"] for p in brief["trial"]["positions"]}


def test_a_section_page_receives_only_its_values(demo_server):                               # noqa: F811
    base, _app = demo_server
    every = _json(base + "/api/values")[1]
    order = list(dict.fromkeys(r["section"] for r in every["rows"]))
    assert order == [k for k, _n in acces.SECTIONS]                               # les sections dans leur ordre
    page = _json(base + "/api/values?section=forex")[1]
    assert [r["key"] for r in page["rows"]] == [r["key"] for r in every["rows"] if r["section"] == "forex"]
    assert page["sections"] == every["sections"] and page["rows"][0]["key"] == "eurusd"            # la plus connue d'abord
    cryptos = [r["volume"] for r in every["rows"] if r["section"] == "crypto"]
    assert cryptos == sorted(cryptos, reverse=True) and _json(base + "/api/values?section=derives")[1]["rows"] == []


def test_a_held_value_carries_its_position(demo_server):                                      # noqa: F811
    base, app = demo_server
    held = _json(base + "/api/overview")[1]["trial"]["positions"]
    others = [p for p in held if p["section"] != "crypto"]
    assert others and _json(base + "/api/market?code=" + others[0]["key"])[1]["value"]["position"] == others[0]
    free = next(r for r in app.data.values()["rows"] if not r["held"])
    assert app.data.value(free["key"])["position"] is None and app.data.value("inconnu") is None


def test_every_detail_window_tells_the_same_facts(demo_server):                               # noqa: F811
    """Une crypto, une devise, une action : la même fiche, avec où elle s'achète."""
    base, app = demo_server
    _code, shib = _json(base + "/api/candles?asset=shib&interval=1d&limit=60&levels=1")
    _code, gold = _json(base + "/api/market?code=or")
    assert set(shib["value"]) == set(gold["value"]) >= {"buying", "stop_pct", "fees_pct", "need", "where", "why", "mine", "held", "en"}
    assert (shib["value"]["section"], gold["value"]["section"]) == ("crypto", "commodities") and gold["value"]["where"]
    assert "value" not in _json(base + "/api/candles?asset=shib&interval=1d&limit=60")[1]
    card = next(r for r in app.data.values("commodities")["rows"] if r["key"] == "or")
    assert app.data._multi_close().index[-1].date().isoformat() >= card["day"]                    # une séance ouverte peut suivre
    assert gold["detail"]["date"] == card["day"] and gold["detail"]["close"] == pytest.approx(card["close"], rel=1e-4)


@pytest.fixture
def bot(tmp_path):
    """Le vrai lecteur du panneau, avec tout le catalogue et la BRVM dans son noyau de savoir."""
    g = _cfg(tmp_path, savoir=True, savoir_db=str(tmp_path / "savoir.db"), universe=("BTC", "ETH"))
    memory = savoir.Memory(g.savoir_db)
    memory.put(su.KEY, dict(book(everything()), names=NAMES))
    memory.put(brvm.KEY, BRVM)
    memory.close()
    asked, down = [], [False]

    def fetch(url):
        asked.append(url)
        if down[0]:
            raise OSError("réseau coupé")
        if "/klines" in url:
            return [[1790467200000 + i * 3_600_000, "1", "2", "0.5", "1.5", "10"] for i in range(100)]
        return [{"symbol": "BTCUSDT", "lastPrice": "90000", "openPrice": "100000"},
                {"symbol": "SOLUSDT", "lastPrice": "120", "openPrice": "0"}, {"symbol": "BTCEUR", "lastPrice": "80000", "openPrice": "1"},
                {"symbol": "ETHUSDT", "lastPrice": "0", "openPrice": "2700"}]
    market = Market(fetch, background=False)
    data = BotData(g, market)
    data.brvm_cache = str(tmp_path / "data_brvm")
    return data, ps.PanelApp(g, data, market, BotControl(g), None), asked, down


def row(page, key):
    return next(r for r in page["rows"] if r["key"] == key)


def test_the_real_page_shows_live_prices_and_the_regional_shares(bot):
    data, _app, asked, _down = bot
    page = data.values()
    assert len(page["rows"]) == len(everything()) + 1 and page["missing"] == []
    btc, sol, eth, snts = (row(page, k) for k in ("btc/usdt", "sol/usdt", "eth/usdt", "brvm_snts"))
    assert (btc["close"], btc["d1"], btc["live"]) == (90_000.0, pytest.approx(-10.0), True)
    assert (sol["close"], sol["d1"], sol["live"]) == (120.0, 1.0, True)                      # variation inconnue : celle du carnet
    assert (eth["close"], eth["live"]) == (100.0, False)                                     # cours nul : jamais montré
    assert (snts["name"], snts["close"], snts["unit"], snts["state"], snts["d1"]) == ("Sonatel Sénégal", 28500.0, "FCFA", "sgi", 1.79)
    data.values()
    assert len(asked) == 1 and "type=MINI" in asked[0]                                       # une seule lecture par minute


def test_without_internet_the_last_close_stays(bot):
    data, _app, asked, down = bot
    down[0] = True
    btc = row(data.values(), "btc/usdt")
    assert (btc["close"], btc["live"], btc["day"]) == (100.0, False, DAY) and asked


def test_the_dashboard_never_waits_for_the_network(bot):
    data, _app, asked, _down = bot
    brief = data.overview()
    assert not asked and brief["count"] == len(everything()) + 1 and "missing" not in brief
    assert {s["id"]: s["followed"] for s in brief["sections"]}["stocks"] == sum(acces.section_of(c) == "stocks" for c in acces.codes()) + 1


def test_rachelle_receives_every_value(bot):
    _data, app, _asked, _down = bot
    told = app.assistant_context()["valeurs"]
    assert len(told["rows"]) == len(everything()) + 1 and len(told["sections"]) == 6


def test_every_followed_crypto_has_its_chart(bot):
    _data, app, _asked, _down = bot
    assert "sol" not in app.cryptos()
    assert len(app.candles("SOL", "1h", 48)["candles"]) == 48
    with pytest.raises(ValueError, match="crypto inconnue"):
        app.candles("zzz", "1h", 48)


def test_a_page_without_any_reading_still_opens(tmp_path):
    data = BotData(_cfg(tmp_path, savoir=False), Market(lambda url: []))
    assert data.values()["rows"] == [] and data.overview()["count"] == 0 and data.followed()


def test_both_routes_only_read():
    for path in ("/api/values", "/api/overview", "/api/sparks"):
        assert interface.COMMANDS[("GET", path)][0] == "READ"
    assert "valeurs" in interface.TOPIC_SOURCES
