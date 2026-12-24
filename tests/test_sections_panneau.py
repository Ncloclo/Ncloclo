"""Vos sections dans le panneau : la page et ses données (démonstration et
vrai bot), le choix enregistré, les demandes refusées, et ce que ce droit ne
permet pas (l'essai du bot, l'argent réel)."""

import json
import logging
import os
from datetime import datetime, timezone

import pytest
from test_panel import _cfg, _json, _req, demo_server  # noqa: F401
from test_sections import IDS
from test_sections_suivi import World

import v29
from panel import interface
from panel import server as ps
from panel.control import BotControl
from panel.data import BotData
from trendguard import autorisation, savoir, sections, systeme
from trendguard import sections_suivi as su

EVERY = {k: {"on": True, "mode": "auto", "codes": []} for k in IDS}


def test_the_page_gets_everything_from_one_route(demo_server):                               # noqa: F811
    base, _app = demo_server
    code, page = _json(base + "/api/sections")
    assert code == 200 and [s["id"] for s in page["sections"]] == IDS and all(s["on"] for s in page["sections"])
    assert page["capital"] == 1_000 and not page["pending"] and len(page["trial"]["pockets"]) == 6
    assert page["grid"][0]["total"] > 0 and {r["section"] for r in page["rows"]} == set(IDS)
    for r in page["rows"]:                                                     # un marché : une somme, ou la raison
        assert (r["need"] is None) == bool(r["why"]) and (r["need"] is None or r["rough"] > 0), r["key"]
    assert "NaN" not in json.dumps(page)


def test_a_choice_is_saved_and_a_bad_one_changes_nothing(demo_server):                       # noqa: F811
    base, _app = demo_server
    url = base + "/api/sections"
    mine = dict(EVERY, forex={"on": False, "mode": "auto", "codes": []}, bonds={"on": True, "mode": "manual", "codes": ["tlt"]})
    code, page = _json(url, method="POST", body={"sections": mine, "capital": 500})
    kept = {s["id"]: (s["on"], s["mode"], s["codes"]) for s in page["sections"]}
    assert code == 200 and page["capital"] == 500 and page["pending"] and not kept["forex"][0]
    assert kept["bonds"] == (True, "manual", ["tlt"])
    for body, why in (({"sections": EVERY, "capital": 1}, "capital fictif : entre"),
                      ({"sections": EVERY, "capital": "beaucoup"}, "capital fictif"),
                      ({"sections": {"immobilier": {"on": True}}}, "section inconnue"), ({}, "section inconnue"),
                      ({"sections": {"bonds": {"on": True, "mode": "hasard"}}}, "illisible"),
                      ({"sections": {"bonds": True}}, "illisible"), ({"sections": {"bonds": {"codes": 5}}}, "illisible"),
                      ({"sections": {"crypto": {"on": True, "mode": "manual", "codes": ["zzz"]}}}, "marché inconnu"),
                      ({"sections": {"commodities": {"on": True, "mode": "manual", "codes": ["aluminium"]}}}, "sans accès")):
        code, answer = _json(url, method="POST", body=body)
        assert code == 400 and why in answer["error"], body
    after = _json(url)[1]
    assert after["capital"] == 500 and {s["id"]: (s["on"], s["mode"], s["codes"]) for s in after["sections"]} == kept


def test_choosing_needs_the_panel_itself(demo_server):                                       # noqa: F811
    base, _app = demo_server
    url = base + "/api/sections"
    assert _req(url, method="POST", body={"sections": EVERY}, headers={"X-TrendGuard": ""})[0] == 403         # autre site
    assert _req(url, method="POST", body={"sections": EVERY}, headers={"Origin": "http://exemple.fr"})[0] == 403
    assert ps.POST_ACTIONS["/api/sections"] == "SELECT_SECTIONS"
    ok = {"session_ok": True, "loopback": True}
    assert autorisation.decide("panneau", "SELECT_SECTIONS", "", ok).allowed
    assert not autorisation.decide("panneau", "SELECT_SECTIONS", "", {}).allowed                               # sans session
    for other in ("rachelle", "savoir", "libre", "evolution"):
        assert not autorisation.decide(other, "SELECT_SECTIONS", "", ok).allowed, other
    assert interface.COMMANDS[("POST", "/api/sections")][0] == "MODIFY"


@pytest.fixture
def bot(tmp_path):
    """Le vrai lecteur du panneau, avec le carnet du suivi quotidien dans son noyau de savoir."""
    world = World(tmp_path)
    g = _cfg(tmp_path, savoir=True, savoir_db=str(tmp_path / "savoir.db"), universe=("BTC", "ETH", "XRP"))
    world.g = g
    memory = savoir.Memory(g.savoir_db)
    memory.put(su.KEY, world.read(datetime(2026, 9, 1, 0, 30, tzinfo=timezone.utc)))
    memory.close()
    return BotData(g, market=None), g


def test_the_real_page_reads_the_daily_follow_up(bot):
    data, _g = bot
    page = data.sections()
    assert page["day"] == "2026-08-31" and len(page["rows"]) == 10 and page["trial"]["capital"] == sections.CAPITAL
    assert not page["saved"] and not page["pending"]


def test_a_real_choice_goes_to_its_own_file_only(bot, tmp_path):
    data, g = bot
    before = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    page = data.save_sections({k: {"on": k == "crypto", "mode": "auto", "codes": []} for k in IDS}, 300)
    assert page["saved"] and page["pending"] and page["capital"] == 300 and [s["on"] for s in page["sections"]] == [True] + [False] * 5
    after = {p.name: p.read_bytes() for p in tmp_path.iterdir() if p.is_file()}
    assert set(after) - set(before) == {"tg.sections.json"}                  # ni l'état du bot, ni sa sélection de cryptos
    assert all(after[k] == v for k, v in before.items())
    assert sections.read_choices(g)["history"][-1]["capital"] == 300
    assert os.path.exists(str(tmp_path / "tg.sections.json"))


def test_the_panel_shows_the_cryptos_the_bot_really_follows(bot):
    """24/12/2026 : le fichier .env demandait 21 cryptos, pas encore appliquées ; le bot en suivait 46, et le panneau
    n'en montrait et n'en laissait cocher que 21."""
    data, g = bot
    app = ps.PanelApp(g, data, None, BotControl(g), None)
    assert app.cryptos() == ["btc", "eth", "xrp"] == data.sections()["known"]["crypto"]      # rien de gardé : le fichier
    store = v29.Store(g.db_file, logging.getLogger("essai"))
    store.set_kv(systeme.STATE_KEY, {"reglages": {"TG_UNIVERSE": ["ADA", "BTC", "SOL", "XRP"]}})
    store.close()
    real = ["btc", "xrp", "ada", "sol"]
    assert app.cryptos() == app.settings_view()["universe"] == real
    assert data.sections()["known"]["crypto"] == sorted({"eth", *real})          # celles du bot, et toutes celles de Binance
    assert app.selection_view()["active"] == [r["asset"] for r in app.assets()["assets"]] == real
    assert data.save_selection("manual", ["sol"])["manual"] == ["sol"] == app.selection_view()["active"]
    with pytest.raises(ValueError, match="crypto inconnue"):
        data.save_selection("manual", ["eth"])                                                # demandée, pas encore appliquée
    only = {"crypto": {"on": True, "mode": "manual", "codes": ["sol"]}}
    assert data.save_sections(only, None)["sections"][0]["codes"] == ["sol"]
    with pytest.raises(ValueError, match="marché inconnu"):
        data.save_sections({"crypto": {"on": True, "mode": "manual", "codes": ["zzz"]}}, None)
    with open(g.db_file, "wb") as fh:
        fh.write(b"abime" * 400)
    assert app.cryptos() == ["btc", "eth", "xrp"]                                             # état illisible : le fichier


def test_a_page_without_any_reading_still_opens(tmp_path):
    page = BotData(_cfg(tmp_path, savoir=False), market=None).sections()
    assert page["rows"] == [] and page["trial"] is None and [s["id"] for s in page["sections"]] == IDS
