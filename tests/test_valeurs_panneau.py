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
    for path in ("/api/values", "/api/overview"):
        assert interface.COMMANDS[("GET", path)][0] == "READ"
    assert "valeurs" in interface.TOPIC_SOURCES
