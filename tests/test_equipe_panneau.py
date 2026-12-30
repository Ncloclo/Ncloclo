"""La page « Trading auto » vue du panneau (panel/equipe.py), sa démonstration, et
ce que Rachelle en dit (panel/rachelle_auto.py). Rien ne sort d'ici."""

import os
import re
from types import SimpleNamespace

import pytest
from commun_rachelle import ctx

from panel import rachelle_sujets
from panel import server as ps
from panel.equipe import Auto
from panel.rachelle_auto import SAID, auto_text
from panel.repartiteur import plan, wanted
from trendguard import autorisation, manuel
from trendguard import equipe as eq
from trendguard import equipe_avis as ea
from trendguard.config import GuardConfig
from trendguard.equipe_choix import BY_SECTION, FIGURES, OUT, RETAINED, RULE, TRIED


@pytest.fixture(scope="module")
def demo():
    return ps.build_app(GuardConfig(db_file=":memory:", lock_file=os.devnull, log_file=os.devnull), demo=True)


# ---------- Ce que l'étude a choisi ----------

def test_every_section_has_a_choice_and_its_figures():
    assert set(BY_SECTION) == set(eq.SECTIONS) == set(FIGURES)
    for section, ch in BY_SECTION.items():
        assert ch.status in (RETAINED, TRIED, RULE, OUT) and len(FIGURES[section]["epochs"]) == 3
        if ch.active:
            assert ch.mean_r > 0 and ch.spread_r > 0 and ch.trades >= 60
        assert (ch.status == RETAINED) == (ch.active and not FIGURES[section]["missed"])


# ---------- La page ----------

def test_the_demonstration_shows_a_team_that_has_already_met(demo):
    code, seen = demo.api("GET", "/api/auto", {}, {})
    assert code == 200 and seen["example"] and seen["on"] and len(seen["meetings"]) >= 5 and seen["next"] > seen["now"]
    assert {s["section"] for s in seen["sections"]} == set(eq.SECTIONS) and all(s["study"] for s in seen["sections"])
    assert seen["positions"] and all(p["closing"] < p["high"] * 1.001 and p["buy"] for p in seen["positions"])
    talked = [i for m in seen["meetings"] for i in m["ideas"]]
    assert talked and all(i["name"] and i["opinions"][0]["by"] == ea.CRITIC and (i["id"] or i["refused"]) for i in talked)
    assert seen["rivals"][0]["rule"] == 1.0 and {r["by"] for r in seen["board"]} >= {ea.CRITIC, ea.LOCAL}


def test_you_switch_choose_and_start_over(demo):
    code, off = demo.api("POST", "/api/auto/switch", {}, {"on": False})
    assert code == 200 and not off["auto"]["on"] and off["auto"]["next"] is None
    code, picked = demo.api("POST", "/api/auto/choose", {}, {"sections": ["indices", "crypto", "lune"]})
    assert code == 200 and [s["section"] for s in picked["auto"]["sections"] if s["open"]] == ["crypto", "indices"]
    assert demo.api("POST", "/api/auto/choose", {}, {"sections": []})[0] == 400
    code, new = demo.api("POST", "/api/auto/restart", {}, {"capital": "5 000"})
    assert code == 200 and new["auto"]["account"]["capital"] == 5_000.0 and new["auto"]["meetings"] == [] and new["auto"]["positions"] == []
    assert demo.api("POST", "/api/auto/restart", {}, {"capital": 5})[0] == 400


def test_only_fictional_money_and_only_from_your_session():
    for path, action in ps.POST_ACTIONS.items():
        if path.startswith("/api/auto/"):
            assert action == "RUN_TEAM"
    assert autorisation.decide("panneau", "RUN_TEAM", context={"session_ok": True}).allowed
    for who in ("rachelle", "bot", "equipe", "ia"):
        assert not autorisation.decide(who, "RUN_TEAM", context={"session_ok": True}).allowed
    assert not autorisation.decide("equipe", "TRADE_LIVE").allowed and autorisation.separation_of_duties() == []


def test_the_files_stand_beside_the_paper_database(tmp_path):
    """Même quand le bot est en Live : la bourse de l'équipe reste fictive, et à
    part de celle du trading manuel."""
    live = str(tmp_path / "trendguard_live.lock")
    assert eq.path_of(live, eq.PURSE_EXT) == str(tmp_path / "trendguard_paper.auto.json") != manuel.path_of(live)
    assert eq.path_of(live, eq.EXT) == str(tmp_path / "trendguard_paper.equipe.json")


def bare(tmp_path, **team):
    """La page sur un panneau réduit à ses fichiers."""
    app = SimpleNamespace(g=GuardConfig(db_file=":memory:", lock_file=str(tmp_path / "trendguard_paper.lock"), log_file=os.devnull), hub=None,
                          data=SimpleNamespace(crypto_cache=str(tmp_path)), news_view=lambda: {"items": [
                              {"title": "L'or au plus haut", "values": [{"key": "or", "title": True}]}, {"title": "Le blé recule", "values": [{"key": "or", "title": False}]}]})
    desk = SimpleNamespace(known=dict, prices=SimpleNamespace(last=lambda k: None, quote=lambda i: (_ for _ in ()).throw(OSError("coupé"))), marks=SimpleNamespace(fills=False),
                           said=lambda k: {"name": k, "en": k}, now_of=lambda k: {"price": None}, costs_of=lambda keys: {})
    return Auto(app, desk)


def test_a_breakdown_of_a_meeting_is_said_and_tried_again(tmp_path, monkeypatch):
    page = bare(tmp_path)
    page.team.switch(True)
    monkeypatch.setattr(page.team, "due", lambda: True)
    monkeypatch.setattr(page.team, "meet", lambda: (_ for _ in ()).throw(OSError("disque plein")))
    assert not page.look() and page.trouble and page.view()["trouble"] == page.trouble
    monkeypatch.setattr(page.team, "meet", dict)
    assert page.look() and page.trouble == ""


def test_a_second_panel_only_reads(tmp_path):
    first, second = bare(tmp_path), bare(tmp_path)
    assert first.purse.hold() and not second.look()
    with pytest.raises(ValueError, match="autre panneau"):
        second.switch({"on": True})
    first.switch({"on": True})
    second.look()
    assert second.team.on
    first.purse.release()


def test_what_the_advisers_read(tmp_path, monkeypatch):
    page = bare(tmp_path)
    assert page.headlines("or") == ["L'or au plus haut"] and page.quote(SimpleNamespace(key="or")) is None
    (tmp_path / "eth.csv").write_text("time,PriceUSD,volume_reported_spot_usd_1d\n2026-12-28,3000,5000000\n2026-12-29,3100,7000000\n", encoding="utf-8")
    assert page.volumes("eth/usdt").tolist() == [5_000_000.0, 7_000_000.0]
    monkeypatch.setattr(ea, "ask_local", lambda facts: None)
    monkeypatch.setattr(ea, "ask_online", lambda facts: [ea.Opinion("claude", "pour")])
    assert page.advise("FAITS") == [ea.Opinion("claude", "pour")]


# ---------- Rachelle ----------

ACCOUNT = {"value": 10_180.0, "gain_pct": 1.8, "capital": 10_000.0, "since": "2026-12-01T00:00:00+00:00", "bitcoin_pct": -2.0}
SECTIONS = [{"section": "crypto", "label": "Cryptos", "status": "regle", "name": "Règle du bot", "en": "The bot's rule", "open": True},
            {"section": "commodities", "label": "Matières premières", "status": "essai", "name": "Les plus calmes", "en": "The calmest", "open": True},
            {"section": "forex", "label": "Devises", "status": "ecart", "name": "Règle du bot", "en": "The bot's rule", "open": True},
            {"section": "bonds", "label": "Obligations", "status": "essai", "name": "X", "en": "X", "open": False}]


def told(**more):
    return dict(ctx(), auto={"on": True, "account": ACCOUNT, "positions": [{"name": "Or", "en": "Gold", "gain_pct": 2.5}], "orders": 1, "sections": SECTIONS,
                             "last": {"day": "2026-12-30", "ideas": 3, "placed": 2, "sold": 1}, "rivals": {"day": "2026-12-30", "alone": 1.021, "rule": 0.99}, "trades": 4, **more})


@pytest.mark.parametrize("question, lang, topic", [
    ("Que fait l'équipe du trading auto ?", "fr", "auto"), ("À quoi sert le bouton Trading auto ?", "fr", "auto"),
    ("Quelle est la meilleure technique pour les indices ?", "fr", "auto"), ("Quelles techniques de trading le bot suit-il ?", "fr", "auto"),
    ("Qu'a décidé la dernière réunion ?", "fr", "auto"), ("What is the auto trading team doing?", "en", "auto"),
    ("Which technique do you use for stocks?", "en", "auto"),
    # Des mots proches, un autre sujet.
    ("Où en est mon trading manuel ?", "fr", "manuel"), ("Que pense le comité d'agents ?", "fr", "comite"),
    ("Quel est l'objectif du bot ?", "fr", "objectives"),
])
def test_the_question_leads_to_the_right_answer(question, lang, topic):
    assert rachelle_sujets.local_answer(question, told(), lang)["topics"][0] == topic


def test_the_team_is_never_looked_up_on_the_web():
    question = "Que fait l'équipe du trading auto ?"
    answer = rachelle_sujets.local_answer(question, told(), "fr")
    assert wanted(question, answer, planned=plan(question, told(), answer)) == (False, "")


def test_both_languages_say_the_same_things():
    assert set(SAID["fr"]) == set(SAID["en"])
    for key, text in SAID["fr"].items():
        assert sorted(re.findall(r"{\w+}", text)) == sorted(re.findall(r"{\w+}", SAID["en"][key])), key


def test_rachelle_says_where_the_team_stands():
    said = auto_text(told(), "fr")
    assert "10 180 USDT fictifs, +1,8 % depuis le 01/12/2026" in said and "la règle du bot −1,0 %, chaque technique sans l'équipe +2,1 %, le bitcoin conservé −2,0 %" in said
    assert "Or +2,5 %" in said and "3 idée(s), 2 ordre(s), 1 vente(s)" in said
    assert "cryptos, la règle du bot ; matières premières, Les plus calmes (à l'essai)" in said and "À l'écart, faute d'une technique qui gagne après frais : devises." in said
    assert "obligations" not in said and "aucun profit n'est promis" in said                      # une section que vous avez fermée n'est pas citée
    english = auto_text(told(), "en")
    assert "commodities, The calmest (on trial)" in english and " ; " not in english
    paused = auto_text(told(on=False), "fr")
    assert "en pause" in paused and "10 180" not in paused
    assert "Trading auto" in auto_text(ctx(), "fr")                                               # rien ne lui est encore parvenu


def test_the_demonstration_tells_rachelle(demo):
    seen = demo.assistant_context()["auto"]
    assert {s["section"] for s in seen["sections"]} == set(eq.SECTIONS) and "facts" not in repr(seen)
    assert "Trading auto" in rachelle_sujets.local_answer("Que fait l'équipe du trading auto ?", demo.assistant_context(), "fr")["answer"]
