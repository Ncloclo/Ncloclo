"""Les études vues du panneau (docs/ETUDE.md) : ce qui réussit toutes les
épreuves devient une proposition du Conseiller, jamais un changement du bot ;
la page Atelier lance une étude ou met toute la bibliothèque en file."""

import os

import pytest
from commun_etude import DOC
from test_atelier import _app
from test_conseiller import FakeEditor, _advisor, _run

from panel import atelier as pat
from panel import server as ps
from trendguard import autonomy, etude, etude_agents, greffes

IDEA = greffes.classics()[0]


def whole(eid):
    """Une étude dont la stratégie entière bat la règle du bot."""
    return {"id": eid, "name": "ma vidéo.mp4", "status": "fini",
            "spec": {"entree": [{"texte": "clôture au-dessus du plus haut des 20 jours précédents"}],
                     "sortie": [{"texte": "stop initial à 3 × la volatilité sous l'achat"}]},
            "verdict": {"code": "a_etudier", "texte": "À étudier : essai."}}


def graft(eid, code="a_etudier"):
    """Une étude dont une idée, greffée sur la règle du bot, réussit tout."""
    tried = {"cle": IDEA.key, "texte": IDEA.text, "code": code, "raison": "réussit toutes les épreuves", "essayees": 29,
             "periodes": {"2018-2022": {"calmar": 1.85}, "depuis 2023": {"calmar": 1.2}, "jamais vue": {"total": 4.0}}}
    lost = dict(tried, cle="autre", texte="une idée ratée", code="echec")
    return {"id": eid, "name": "livre.pdf", "status": "fini", "verdict": {"code": "ne_bat_pas", "texte": "La règle tient."},
            "greffes": {"essais": [lost, tried], "verdict": {"code": code},
                        "reference": {"2018-2022": {"calmar": 1.62}, "depuis 2023": {"calmar": None}}}}


def keep(lib, rep):
    """Écrit une étude et sa mémoire, comme une commande du terminal."""
    folder = os.path.join(lib.root, etude.DIR)
    os.makedirs(folder, exist_ok=True)
    autonomy.write_json(os.path.join(folder, f"{rep['id']}.json"), rep)
    ideas = {r["cle"]: dict(r, sources=[]) for r in (rep.get("greffes") or {}).get("essais") or []}
    greffes.Memory(folder).save({"idees": ideas})


def proposals(adv):
    return {p["id"]: p for p in adv.view()["proposals"]}


# ---------- Le Conseiller ----------

def test_a_strategy_that_passes_becomes_a_proposal_you_decide(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    rep = whole(adv.lib.entries()[0]["id"])
    [p] = adv.propose_study(rep)
    adv.review()                                                                # le diagnostic la garde
    mine = proposals(adv)[p["id"]]
    assert mine["kind"] == "stratégie" and mine["status"] == "nouvelle" and "ma vidéo.mp4" in mine["title"]
    assert not mine["fix"] and "research/" in mine["advice"] and "plus haut des 20 jours" in mine["why"]
    with pytest.raises(ValueError, match="étude reproductible"):
        adv.apply(p["id"])                                                      # jamais d'un bouton
    adv.dismiss(p["id"])
    adv.propose_study(rep)                                                      # revue : votre décision tient
    assert proposals(adv)[p["id"]]["status"] == "écartée"


def test_a_study_made_in_the_terminal_is_proposed_too(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    keep(adv.lib, whole(adv.lib.entries()[0]["id"]))
    adv.review()
    assert [p["title"] for p in proposals(adv).values() if p["kind"] == "stratégie"] == [
        "Stratégie vue dans « ma vidéo.mp4 » : à étudier"]


def test_an_idea_that_passes_is_proposed_then_withdrawn_when_it_no_longer_does(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    eid = adv.lib.entries()[0]["id"]
    rep = graft(eid)
    keep(adv.lib, rep)
    [p] = adv.propose_study(rep)                                                # la stratégie entière, elle, a échoué
    assert p["title"] == f"Idée à étudier : {IDEA.text}"
    assert "2018-2022 : Calmar 1,85 contre 1,62 pour la règle ; depuis 2023 : Calmar 1,20 contre — pour la règle" in p["why"]
    assert "Ce n'est pas une garantie de gain." in p["why"] and "jamais vue" not in p["why"]
    assert f'python -m research.greffes --cache data_binance --idee "{IDEA.key}" --essayees 29' in p["advice"]
    adv.review()
    assert proposals(adv)[p["id"]]["status"] == "nouvelle"
    with pytest.raises(ValueError, match="étude reproductible"):
        adv.apply(p["id"])
    keep(adv.lib, graft(eid, code="echec"))                                     # jugée de nouveau : elle ne passe plus
    adv.review()
    assert p["id"] not in proposals(adv)


# ---------- La page Atelier ----------

def test_the_panel_studies_one_file_or_the_whole_library(tmp_path, market, monkeypatch):
    monkeypatch.setattr(etude, "busy_pc", lambda: "le PC est sur batterie")
    monkeypatch.setattr(etude_agents, "on_battery", lambda: False)
    app = _app(tmp_path)
    e = app.library.add_text("Stratégie", DOC)
    assert app.api("GET", "/api/atelier", {}, {})[1]["studies"] is None         # pas d'agents : rien
    assert app.api("POST", "/api/atelier/etudier", {}, {"id": e["id"]})[0] == 400
    app.studies = etude.Analyzer(app.library, env={}, loader=lambda: (market.close, market.volume))
    app.studies._market = market
    assert app.api("POST", "/api/atelier/etudier", {}, {"id": "zz"})[0] == 400
    code, r = app.api("POST", "/api/atelier/etudier", {}, {"id": e["id"]})
    assert code == 200 and r["ok"] and "« Stratégie »" in r["message"]
    app.studies.thread.join(120)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert code == 200 and [x["status"] for x in view["studies"]["items"]] == ["fini"]
    assert view["notes"] == pat.NOTES and any("aucune vidéo n'est téléchargée" in x for x in pat.NOTES)
    code, r = app.api("POST", "/api/atelier/etudier", {}, {"tout": True})       # en file : le PC est sur batterie
    assert code == 200 and "Toute la bibliothèque est en file" in r["message"]
    assert app.api("POST", "/api/atelier/remove", {}, {"id": e["id"]})[1]["ok"]
    assert app.studies.report(e["id"]) == {} and app.api("GET", "/api/atelier", {}, {})[1]["studies"]["items"] == []


def test_a_study_needs_the_right_to_teach_and_never_runs_in_demo(tmp_path):
    assert ps.POST_ACTIONS["/api/atelier/etudier"] == "TEACH_BOT"
    app = _app(tmp_path)
    app.studies, app.demo = etude.Analyzer(app.library, env={}), True
    e = app.library.add_text("Stratégie", DOC)
    for body in ({"id": e["id"]}, {"tout": True}):
        assert app.api("POST", "/api/atelier/etudier", {}, body)[0] == 400
    assert app.studies.thread is None and app.api("GET", "/api/atelier", {}, {})[1]["studies"] is None
