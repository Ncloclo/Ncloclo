"""Les agents d'étude de bout en bout (trendguard/etude.py) : une source de
l'Atelier est écoutée, regardée, comprise, vérifiée, rejouée et jugée sur ce
PC. Aucun modèle n'est appelé sans modèle local ; la règle du bot ne change
jamais : une stratégie qui passe devient une proposition."""

import json
import os
import re
from types import SimpleNamespace

import pytest
from commun_etude import DOC, EN, FR, brick, read, real_lines, results, row
from test_atelier import _app
from test_conseiller import FakeEditor, _advisor, _run
from test_dictionnaires import load

from panel import atelier as pat
from trendguard import autonomy, etude, figures
from trendguard import documents as doc
from trendguard import etude_briques as briques
from trendguard import etude_lecture as lecture
from trendguard import etude_regles as regles
from trendguard import etude_rejeu as rejeu

# ---------- L'œil ----------

def test_frames_where_rules_are_said_and_the_ffmpeg_commands(tmp_path):
    times = figures.frame_times(600.0, [100.0, 105.0, 300.0])
    assert 102.0 in times and 302.0 in times and 107.0 not in times and len(times) <= figures.MAX_FRAMES
    assert all(b - a >= figures.FRAME_GAP for a, b in zip(times, times[1:]))
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(stdout="", stderr="  Duration: 00:12:34.56, start: 0.000000, bitrate: 1 kb/s")
    assert figures.video_duration("v.mp4", run) == pytest.approx(754.56)
    assert figures.video_duration("v.mp4", lambda *a, **k: SimpleNamespace(stdout="", stderr="")) is None
    out = tmp_path / "x.jpg"

    def run_grab(cmd, **kw):
        calls.append(cmd)
        out.write_bytes(b"jpg")
        return SimpleNamespace()
    assert figures.grab("v.mp4", 61.3, str(out), run_grab)
    cmd = calls[-1]
    assert cmd[0] == "ffmpeg" and cmd[cmd.index("-ss") + 1] == "61.3" and cmd[cmd.index("-frames:v") + 1] == "1"
    assert not any("://" in c for c in cmd)                                     # rien ne part sur le réseau
    assert lecture.stamp_of(3725.9) == "01:02:05" and lecture.seconds("01:02:05") == 3725.0


# ---------- Confidentialité ----------

def test_no_model_is_called_without_a_local_one(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(etude, "_local_json", lambda env, text: called.append(text))
    for env in ({}, {"TG_LLM_LOCAL_URL": "https://api.example.com/v1"}):
        an = etude.Analyzer(doc.Library(str(tmp_path / "lib"), env=env))
        rep = {"notes": [], "remarques": []}
        assert an.read_with_model(rep, lecture.lines_of(FR)) == []
        assert rep["notes"] == ["Modèle local absent : règles relevées par motifs seulement."]
    assert called == []


# ---------- Les sept agents, de bout en bout ----------

def test_the_agents_end_to_end_learn_and_keep_the_proof(tmp_path, market):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Ma stratégie", DOC)
    asked = []

    def ask(system, text):
        asked.append((system, text))
        return {"entree": [{"type": "cassure", "params": {"jours": 20}, "citation": "casse le plus haut des 20 jours"},
                           {"type": "rsi_sous", "params": {"jours": 14, "seuil": 30}, "citation": "RSI sous 30"}],
                "sortie": [], "remarques": ["achat en tendance"]}
    an = etude.Analyzer(lib, loader=lambda: (market.close, market.volume), ask=ask)
    an._market = market
    rep = an.analyze(e["id"])
    assert rep["status"] == "fini" and not rep["error"]
    assert [s["status"] for s in rep["steps"]] == ["fait", "sauté", "fait", "fait", "fait", "fait", "fait"]
    assert asked and asked[0][0] == regles.SYSTEM and "plus haut des 20" in asked[0][1]
    assert any(d["raison"].startswith("aucune trace dans la vidéo") for d in rep["ecartees"])   # RSI inventé
    assert [x["type"] for x in rep["spec"]["entree"]] == ["cassure", "croisement_moyennes"]
    assert rep["spec"]["entree"][0]["par"] == "motifs et modèle local"
    assert [x["type"] for x in rep["spec"]["sortie"]] == ["stop_volatilite", "canal_bas"] and rep["spec"]["stop_ajoute"]
    assert rep["verdict"]["code"] in ("a_etudier", "ne_bat_pas", "trop_peu") and rep["remarques"] == ["achat en tendance"]
    json.dumps(an.report(e["id"]), allow_nan=False)
    learned = [x for x in lib.entries() if x["kind"] == "synthese" and x.get("source") == e["id"]]
    assert len(learned) == 1 and lib.text_of(learned[0]["id"]).startswith("Stratégie vue dans « Ma stratégie »")
    an.analyze(e["id"])                                                         # revue : la leçon est remplacée
    assert len([x for x in lib.entries() if x["kind"] == "synthese"]) == 1
    with pytest.raises(ValueError, match="pas de stratégie"):
        an.start(learned[0]["id"])                                              # ce que le bot a appris : non
    view = an.view()
    assert [r["id"] for r in view["items"]] == [e["id"]] and view["min_trades"] == rejeu.MIN_TRADES
    lib.remove(e["id"])                                                         # vidéo retirée : analyse aussi
    assert an.view()["items"] == [] and not os.listdir(an.folder())


def test_starting_checks_the_item_and_runs_one_analysis_at_a_time(tmp_path, market):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Méthode", DOC)
    an = etude.Analyzer(lib, loader=lambda: (market.close, market.volume))
    for bad, msg in (("", "introuvable"), ("0123456789ab", "introuvable")):
        with pytest.raises(ValueError, match=msg):
            an.start(bad)
    lib._update(e["id"], status="lecture en cours")
    with pytest.raises(ValueError, match="lecture pas finie"):
        an.start(e["id"])
    lib._update(e["id"], status="lu")
    an.busy = "ffffffffffff"
    with pytest.raises(ValueError, match="déjà en cours"):
        an.start(e["id"])
    an.busy = None
    r = an.start(e["id"])
    an.thread.join(120)
    assert r["ok"] and "lancée" in r["message"] and an.busy is None
    assert an.view()["items"][0]["status"] == "fini"
    rep = an.report(e["id"])
    rep["status"] = "en cours"
    autonomy.write_json(an._path(e["id"]), rep)
    assert an.view()["items"][0]["status"] == "interrompue"                    # panneau relancé en pleine analyse


def test_an_agent_failure_is_written_in_the_report(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Méthode", DOC)

    def broken():
        raise RuntimeError("données absentes")
    an = etude.Analyzer(lib, loader=broken)
    an.start(e["id"])
    an.thread.join(60)
    rep = an.report(e["id"])
    assert rep["status"] == "erreur" and "données absentes" in rep["error"]
    assert next(s for s in rep["steps"] if s["id"] == "testeur")["status"] == "échec"


def test_the_terminal_command(tmp_path, monkeypatch, market):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    lib.add_text("Ma méthode", DOC)
    monkeypatch.setattr(etude, "load_market", lambda cache=None: (market.close, market.volume))
    out = []
    assert etude.cli(lib, "méthode", say=out.append) == 0
    assert any(x.startswith("✓ Le juge") for x in out) and any("Verdict : " in x for x in out)
    assert etude.cli(lib, "inconnue", say=out.append) == 1 and "Élément introuvable" in out[-2]
    monkeypatch.setattr(doc, "Library", lambda: lib)
    assert doc.main(["strategie", "inconnue"]) == 1


# ---------- Le Conseiller et le panneau ----------

def test_a_strategy_that_passes_becomes_a_proposal_you_decide(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    eid = adv.lib.entries()[0]["id"]
    rep = {"id": eid, "name": "ma vidéo.mp4", "status": "fini",
           "spec": {"entree": [{"texte": "clôture au-dessus du plus haut des 20 jours précédents"}],
                    "sortie": [{"texte": "stop initial à 3 × la volatilité sous l'achat"}]},
           "verdict": {"code": "a_etudier", "texte": "À étudier : essai."}}
    p = adv.propose_strategy(rep)
    adv.review()                                                                # le diagnostic la garde
    props = {x["id"]: x for x in adv.view()["proposals"]}
    assert props[p["id"]]["kind"] == "stratégie" and props[p["id"]]["status"] == "nouvelle"
    assert not props[p["id"]]["fix"] and "research/" in props[p["id"]]["advice"]
    with pytest.raises(ValueError, match="étude reproductible"):
        adv.apply(p["id"])                                                      # jamais d'un bouton
    adv.dismiss(p["id"])
    adv.propose_strategy(rep)                                                   # revue : votre décision tient
    assert {x["id"]: x for x in adv.view()["proposals"]}[p["id"]]["status"] == "écartée"
    other = _advisor(tmp_path / "b", run=_run, editor=FakeEditor())            # analyse faite dans le terminal
    oid = other.lib.entries()[0]["id"]
    os.makedirs(os.path.join(other.lib.root, etude.DIR))
    autonomy.write_json(os.path.join(other.lib.root, etude.DIR, f"{oid}.json"), dict(rep, id=oid))
    other.review()
    assert any(x["kind"] == "stratégie" for x in other.view()["proposals"])


def test_the_panel_route_runs_the_agents_on_this_pc(tmp_path, market):
    app = _app(tmp_path)
    e = app.library.add_text("Stratégie", DOC)
    assert app.api("GET", "/api/atelier", {}, {})[1]["strategies"] is None    # pas d'agents : rien
    assert app.api("POST", "/api/atelier/strategie", {}, {"id": e["id"]})[0] == 400
    app.videos = etude.Analyzer(app.library, env={}, loader=lambda: (market.close, market.volume))
    code, r = app.api("POST", "/api/atelier/strategie", {}, {"id": e["id"]})
    assert code == 200 and r["ok"]
    app.videos.thread.join(120)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert code == 200 and view["strategies"]["items"][0]["status"] == "fini"
    assert view["notes"] == pat.NOTES and "aucune vidéo n'est téléchargée" in pat.NOTES[-1]
    assert app.api("POST", "/api/atelier/strategie", {}, {"id": "zz"})[0] == 400


# ---------- Les textes du panneau ont leur anglais ----------

# Mots qui font d'une partie variable une phrase française (i18n.js : FRENCH).
FRENCH = re.compile(r"[èêàùçôîûëïœ]|\b(?:le|les|des|du|une|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre"
                    r"|vos|aux|cette|ces|qui|elle|ou|par|plus|chaque|aucun|aucune|depuis|selon|jour|jours|été|être)\b",
                    re.I)


def _patterns(en):
    out = []
    for fr in en:
        if not re.search(r"\{\d+\}", fr):
            continue
        rx = "".join("(.*?)" if re.fullmatch(r"\{\d+\}", part) else re.escape(part)
                     for part in re.split(r"(\{\d+\})", fr))
        out.append((re.compile("^" + rx + "$", re.S), len(re.sub(r"\{\d+\}", "", fr))))
    return out


def test_every_text_of_the_agents_has_its_english(market, tmp_path):
    """Comme i18n.js : le texte exact, ou un modèle à trous ({0}) dont la
    partie fixe pèse au moins 20 % du texte, et 50 % quand une partie
    variable est une phrase française que le dictionnaire ne connaît pas."""
    en = load("en")
    pats = _patterns(en)

    def fits(rx, fixed, text):
        m = rx.match(text)
        raw = m and any(v.strip() not in en and FRENCH.search(v) for v in m.groups())
        return bool(m) and fixed >= 0.2 * len(text) and not (raw and fixed < 0.5 * len(text))

    def translated(text):
        return text in en or any(fits(rx, fixed, text) for rx, fixed in pats)
    texts = [lb for _k, lb in etude.STEPS] + [lb for _k, lb in rejeu.VERSIONS] + list(rejeu.NOTES) + list(pat.NOTES)
    texts += [briques.label({"type": k, "params": briques.checked(k, {}, {})[0]}) for k in briques.BRICKS]
    m = SimpleNamespace(periods=[("2018-2022", "", ""), ("depuis 2023", "", "")],
                        reference={"trendguard": {"2018-2022": row(1.0), "depuis 2023": row(1.0)},
                                   "trendguard_frais_doubles": {"2018-2022": row(1.0), "depuis 2023": row(1.0)}})
    spec = {"entree": [brick("cassure", jours=20)], "sortie": []}
    for res in (results(2, 2, 2, 2), results(0, 0, 0, 0), results(2, 2, 2, 2, trades=3)):
        t = rejeu.judge(spec, res, m)["texte"]
        texts += [t, t.split(" :")[0]]
    t = rejeu.judge({"entree": [], "sortie": []}, None, None)["texte"]
    texts += [t, t.split(" :")[0]]
    _by, found, sig = read(EN + "[00:03:00] Je risque 5 % de mon capital par trade.\n[00:03:10] Pas de stop.")
    spec, dropped = rejeu.build_spec(regles.merge(found, []) + [brick("rsi_au_dessus", 9, jours=14, seuil=60)])
    w = {"distance_mediane": 1.0, "distance_serree": 1.0, "poids_median": 40.0, "poids_serre": 40.0}
    for a in rejeu.alerts(sig, spec, {"frais": w}):
        texts += [a["titre"], a["detail"]]
    texts += [d["raison"] for d in dropped] + [e["note"] for e in spec["sortie"] if e["note"]]
    found, sig = regles.extract(real_lines()[0])                                   # stop non traduit, stop serré affiché
    spec, _ = rejeu.build_spec(regles.merge(found, []))
    _f, said = regles.extract(lecture.lines_of("[00:00:05] Je mets un petit stop, juste sous la mèche."))
    for a in rejeu.alerts(sig, spec, None) + rejeu.alerts(said, spec, None):
        texts += [a["titre"], a["detail"]]
    texts += [why for _rx, why in briques.LOOSE.values()] + [e["note"] for e in spec["sortie"] if e["note"]]
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Ma stratégie", DOC)
    an = etude.Analyzer(lib, ask=lambda system, text: {               # trois règles que le vérificateur écarte
        "entree": [{"type": "rsi_sous", "params": {}, "citation": "RSI"},
                   {"type": "moyenne_au_dessus", "params": {"jours": 200}, "citation": "la moyenne mobile 50 est"}],
        "sortie": [{"type": "sous_moyenne", "params": {}, "citation": "moyenne mobile"}]})
    an._market = market
    rep = an.analyze(e["id"])
    assert len(rep["ecartees"]) == 3
    texts += [x["label"] for x in rep["steps"]] + [x["detail"] for x in rep["steps"]] + rep["notes"]
    texts += [d["raison"] for d in rep["ecartees"]] + [x["texte"] for x in rep["spec"]["entree"] + rep["spec"]["sortie"]]
    missing = [t for t in texts if t and not translated(t)]
    assert not missing, missing
