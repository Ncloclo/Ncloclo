"""L'École vue du panneau (docs/ECOLE.md) : ce que les agents ont fait de
chacun de vos contenus, votre mot sur ce qu'il est, et ce que l'École propose au
Conseiller (un sujet découvert entre au programme, vos consignes sans suite),
jamais appliqué sans vous."""

import pytest
from commun_ecole import course
from commun_etude import DOC
from test_atelier import _app
from test_conseiller import FakeEditor, _advisor, _run

from panel import conseiller as cs
from panel import server as ps
from trendguard import cadence, cours, cursus, etude, etude_agents, programme

ORDERS = ("PROMPT ÉTAPE 71 : tu dois créer le module de risque du marché. Construis les tests, implémente la stratégie, puis génère "
          "les contrats de données. Le code doit être typé. Livrables : fichiers à créer, workflow de la volatilité. ") * 3


def known(name, solid=True):
    """Un cours sur une notion découverte, recoupé ou non."""
    c = course(name, [f"La {name.lower()} rémunère le risque."], matter="Obligations", level="Approfondissements", key=cursus.key(name))
    part = c["parts"][0]
    c["parts"] = [dict(part, id=f"p{k}", voices=2 if solid else 1) for k in range(cours.SOLID)]
    return c


# ---------- Ce que l'École propose ----------

class Programme(FakeEditor):
    """L'éditeur ouvert sur le vrai programme."""

    def read(self, path):
        return {"path": path, "content": open(programme.__file__, encoding="utf-8").read(), "sha": "abc", "protected": self.protected}


def test_a_subject_the_bot_discovered_enters_the_programme_when_you_say_so(tmp_path):
    ed = Programme()
    adv = _advisor(tmp_path, run=_run, editor=ed)
    with adv.learner.session() as st:
        cursus.extend(st.setdefault("cursus", {}), ["Prime de terme", "Prime floue"], "Obligations", level="Doctorat")
    for c in (known("Prime de terme"), known("Prime floue", solid=False), known("Moyenne mobile")):
        cours.save(adv.lib.root, c)
    adv.review()
    [p] = [p for p in adv.view()["proposals"] if p["kind"] == cs.SUBJECT]            # ni le cours peu sûr, ni un sujet déjà au programme
    assert p["title"] == "Entrer « Prime de terme » au programme (Obligations, Doctorat)" and p["fix"] == cs.SUBJECT
    assert "4 questions répondues, dont 4 recoupées" in p["why"] and "annulable" in p["advice"] and not ed.saved
    assert adv.apply(p["id"])["ok"]
    [(path, content, message, base)] = ed.saved
    assert (path, base) == (cs.PROGRAMME, "abc") and message.startswith("Conseiller : Entrer « Prime de terme »")
    space = {}
    exec(compile(content, "programme.py", "exec"), space)
    new = next(s for s in space["SUBJECTS"] if s.fr == "Prime de terme")
    assert (new.matter, new.level, new.pages[0]) == ("Obligations", "Doctorat", "Prime de terme")
    assert next(x for x in adv.view()["proposals"] if x["id"] == p["id"])["status"] == "appliquée"


def test_your_instructions_without_a_follow_up_are_told_once_not_built(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    for name in ("PROMPT ÉTAPE 71 _ RISQUE", "PROMPTS 72 À 74", "PROMPT ÉTAPE 11 _ RISK ENGINE"):
        adv.lib.add_text(name, ORDERS + name)
    with adv.learner.session() as st:
        adv.learner.identify(st, adv.learner.own())
    adv.review()
    [p] = [p for p in adv.view()["proposals"] if p["kind"] == "consignes"]
    assert p["title"] == "2 consigne(s) sans suite connue (étapes 71 à 74)" and not p["fix"]     # l'étape 11 : docs/MOTEUR_RISQUE.md
    assert "Le bot ne construit rien seul" in p["advice"]
    with pytest.raises(ValueError, match="à la main"):
        adv.apply(p["id"])


# ---------- La page Atelier ----------

def test_the_page_shows_what_the_agents_did_and_your_word_comes_first(tmp_path, market, monkeypatch):
    monkeypatch.setattr(etude, "busy_pc", lambda: "le PC est sur batterie")
    monkeypatch.setattr(etude_agents, "on_battery", lambda: False)
    adv = _advisor(tmp_path)
    app = _app(tmp_path)
    app.library, app.advisor = adv.lib, adv
    app.runner = cadence.Runner(adv.learner)
    e = adv.lib.add_text("Stratégie", DOC)
    with adv.learner.session() as st:
        adv.learner.identify(st, adv.learner.own())
    seen = app.api("GET", "/api/atelier", {}, {})[1]["routes"][e["id"]]
    assert (seen["nature"], seen["by"], seen["advice"]) == ("technique", "signes", {"code": "etude_a_venir"})

    assert ps.POST_ACTIONS["/api/atelier/nature"] == "TEACH_BOT"
    assert app.api("POST", "/api/atelier/nature", {}, {"id": e["id"], "nature": "poème"})[0] == 400
    assert app.api("POST", "/api/atelier/nature", {}, {"id": "zz", "nature": "cours"})[1]["ok"] is False
    code, r = app.api("POST", "/api/atelier/nature", {}, {"id": e["id"], "nature": "consignes"})
    assert code == 200 and r["ok"] and "prochain cycle" in r["message"]
    seen = app.api("GET", "/api/atelier", {}, {})[1]["routes"][e["id"]]
    assert (seen["nature"], seen["by"], seen["advice"]["code"]) == ("consignes", "vous", "sans_numero")

    app.studies = etude.Analyzer(app.library, env={}, loader=lambda: (market.close, market.volume))
    app.studies._market = market
    assert app.studies.brief(e["id"]) == {} == app.studies.brief("pas un identifiant")
    code, r = app.api("POST", "/api/atelier/nature", {}, {"id": e["id"], "nature": "technique"})
    assert code == 200 and "treize agents commence" in r["message"]                              # jamais étudiée : elle l'est
    app.studies.thread.join(120)
    brief = app.studies.brief(e["id"])
    assert brief["status"] == "fini" and brief["rules"] and brief["ideas"] and app.studies.brief(e["id"]) is brief       # relue si elle change
    seen = app.api("GET", "/api/atelier", {}, {})[1]["routes"][e["id"]]
    assert seen["analysis"]["rules"] == brief["rules"] and seen["validation"]["study"] == brief["verdict"]
    assert seen["advice"]["code"] in ("regle_tient", "proposee")
    code, r = app.api("POST", "/api/atelier/nature", {}, {"id": e["id"], "nature": "technique"})
    assert "prochain cycle" in r["message"]                                                      # étudiée une fois : pas relancée
    demo = _app(tmp_path / "demo")
    demo.demo, demo.runner = True, app.runner
    assert "routes" not in demo.api("GET", "/api/atelier", {}, {})[1]
