"""Le parcours d'un contenu (trendguard/parcours.py) : ce que chaque agent de
l'École en a fait, et ce que le bot en conseille ; les consignes numérotées sont
rapprochées des documents du bot."""

from trendguard import parcours as pc
from trendguard import recoupement as rc
from trendguard.identification import COURSE, DATA, NEWS, ORDERS, OTHER, TECHNIQUE

DONE = {"status": "fini", "verdict": "ne_bat_pas", "passed": False, "rules": 3, "dropped": 4, "ideas": 5}


def content(code, name="Ma vidéo", **doc):
    return {"id": "a1", "name": name}, {"nature": {"code": code, "sure": True, "finance": True, "matter": "Trading"}, **doc}


def advice(code, name="Ma vidéo", marks=(0, 0), study=None, **doc):
    return pc.route(*content(code, name, **doc), marks, study or {})["advice"]


def test_the_five_agents_are_read_from_what_the_others_wrote():
    checked = {"at": 5.0, "model": True, "rows": [{"t": "a", "v": rc.CONFIRMED}, {"t": "b", "v": rc.DENIED}, {"t": "c", "v": rc.ABSENT}]}
    r = pc.route(*content(TECHNIQUE, how="modèle local", notions=["stop"], found=4, answers=2, agreement=0.4, check=checked,
                          nature_model="cours"), (8, 2), DONE)
    assert (r["nature"], r["by"], r["matter"], r["model"]) == (TECHNIQUE, "signes", "Trading", "cours")
    assert r["analysis"] == {"how": "modèle local", "notions": ["stop"], "rules": 3, "dropped": 4}
    assert (r["control"][rc.CONFIRMED], r["control"][rc.DENIED], r["control"][rc.ABSENT]) == (1, 1, 1)
    assert [x["t"] for x in r["control"]["said"]] == ["a", "b"] and r["control"]["pages"] == 4       # « sans source » : un nombre suffit
    assert r["validation"] == {"right": 8, "wrong": 2, "study": "ne_bat_pas", "status": "fini", "ideas": 5}
    assert r["advice"] == {"code": "regle_tient"}
    mine = pc.route({"id": "a1", "name": "x", "nature": COURSE}, content(TECHNIQUE)[1])
    assert (mine["nature"], mine["by"]) == (COURSE, "vous")


def test_each_content_gets_the_advice_that_fits_it():
    assert advice(TECHNIQUE)["code"] == "etude_a_venir"
    assert advice(TECHNIQUE, study={**DONE, "status": "en cours"})["code"] == "etude_en_cours"
    assert advice(TECHNIQUE, study={**DONE, "status": "interrompue"})["code"] == "etude_a_reprendre"
    assert advice(TECHNIQUE, study={**DONE, "passed": True})["code"] == "proposee"
    assert advice(TECHNIQUE, study={**DONE, "verdict": "non_testable", "ideas": 0})["code"] == "rien_de_testable"
    assert advice(COURSE)["code"] == "a_lire"
    assert advice(COURSE, understood_at=1.0)["code"] == "a_exercer"
    assert advice(COURSE, understood_at=1.0, marks=(7, 3))["code"] == "su"
    assert advice(COURSE, understood_at=1.0, marks=(6, 4))["code"] == "a_revoir"
    assert advice(COURSE, understood_at=1.0, marks=(9, 1), check={"rows": [{"v": rc.DENIED}]})["code"] == "a_verifier"
    assert [advice(c)["code"] for c in (NEWS, DATA, OTHER)] == ["vieillit", "consultable", "garde"]
    assert pc.route({"id": "a1", "name": "x"}, {})["advice"] == {"code": "a_identifier"}


def test_numbered_instructions_are_matched_with_the_documents_of_the_bot():
    assert pc.steps_named("PROMPT ÉTAPE 9 _ STRATEGY ENGINE.md") == [9] and pc.steps_named("STEP 29 _ X") == [29]
    assert pc.steps_named("PROMPTS 41 À 43") == [41, 42, 43] and pc.steps_named("RENFORCEMENT") == []
    assert pc.steps_named("jamais au réel sans étapes (§54)") == []
    known = pc.followed()
    assert "MOTEUR_RISQUE.md" in known[11] and "MOTEUR_STRATEGIE.md" in known[9] and "PLATEFORME.md" in known[3]
    assert not any(name.endswith("_ETAT.md") for docs in known.values() for name in docs)
    told = advice(ORDERS, "PROMPT ÉTAPE 11 _ RISK ENGINE")
    assert told["code"] == "suivie" and "MOTEUR_RISQUE.md" in told["docs"]
    assert advice(ORDERS, "ÉTAPES 71 À 80")["code"] == "a_decider" and advice(ORDERS, "RENFORCEMENT")["code"] == "sans_numero"
    entries = [{"id": "a", "name": "ÉTAPES 71 À 80"}, {"id": "b", "name": "PROMPT ÉTAPE 11"}, {"id": "c", "name": "ÉTAPE 90"}]
    state = {k: content(ORDERS)[1] for k in "ab"} | {"c": content(COURSE)[1]}
    assert [(e["id"], left[0], left[-1]) for e, left in pc.missing(entries, state)] == [("a", 71, 80)]
    assert pc.spans([33, 34, 35, 41, 50, 51]) == "33 à 35, 41, 50 à 51" and pc.spans([]) == ""


def test_the_marks_of_a_content_come_from_its_own_questions():
    state = {"docs": {"a1": content(COURSE, understood_at=1.0)[1]},
             "quiz": {"x": {"source": "a1", "right": 3, "wrong": 1}, "y": {"source": "a1", "right": 4}, "z": {"source": "b2", "wrong": 9}}}
    every = pc.every([{"id": "a1", "name": "Vidéo"}, {"id": "n0", "name": "Neuf"}], state)
    assert (every["a1"]["validation"]["right"], every["a1"]["validation"]["wrong"]) == (7, 1)
    assert every["a1"]["advice"] == {"code": "su"} and every["n0"]["nature"] == ""
