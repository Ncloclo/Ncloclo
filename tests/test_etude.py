"""Le bureau des études de bout en bout (trendguard/etude.py) : une vidéo, un
audio, une image ou un document de l'Atelier passe par les treize agents, sur
ce PC. Aucune IA en ligne n'est appelée ; la règle du bot ne change jamais."""

import json
import os
import time

import pytest
from commun_etude import DOC, FR, RECIPE, add_media, ffmpeg, local_model

import v29
from trendguard import autonomy, etude, etude_agents, modele_local, modeles
from trendguard import documents as doc
from trendguard import etude_contradicteur as contradicteur
from trendguard import etude_regles as regles
from trendguard import etude_rejeu as rejeu
from trendguard.config import LIVE_UNIVERSE_DEFAULT

AGENTS = [s for s, _label in etude_agents.STEPS]
BOTH = [{"type": "cassure", "params": {"jours": 20}, "citation": "casse le plus haut des 20 derniers jours"},
        {"type": "rsi_sous", "params": {"jours": 14, "seuil": 30}, "citation": "RSI sous 30"}]


@pytest.fixture
def lib(tmp_path):
    return doc.Library(str(tmp_path / "lib"), env={})


@pytest.fixture
def desk(lib, market, monkeypatch):
    """Un bureau d'essai : `desk(ask=…)`, sur le marché inventé ; le PC est
    sur secteur et a de la mémoire."""
    monkeypatch.setattr(etude, "busy_pc", lambda: "")
    monkeypatch.setattr(etude_agents, "on_battery", lambda: False)

    def make(**kw):
        an = etude.Analyzer(lib, loader=lambda: (market.close, market.volume), **kw)
        an._market = market
        return an
    return make


def statuses(rep):
    return {s["id"]: s["status"] for s in rep["steps"]}


def detail(rep, agent):
    return next(s["detail"] for s in rep["steps"] if s["id"] == agent)


# ---------- Les treize agents, de bout en bout ----------

def test_the_agents_end_to_end_learn_and_keep_the_proof(lib, desk):
    e = lib.add_text("Ma stratégie", DOC)
    ask, told = local_model(BOTH, remarques=["achat en tendance"]), []
    an = desk(ask=ask)
    rep = an.analyze(e["id"], say=told.append)
    assert rep["status"] == "fini" and not rep["error"] and rep["version"] == etude_agents.VERSION
    done = statuses(rep)
    assert list(done) == AGENTS and len(AGENTS) == 13
    assert {k for k, v in done.items() if v != "fait"} == {"oreille", "oeil"}   # un texte : ni son, ni images
    assert [t.split(" ")[0] for t in told] == ["✓" if v == "fait" else "–" for v in done.values()]
    systems = [s for s, _text in ask.demandes]
    assert systems[0] == regles.SYSTEM and "plus haut des 20" in ask.demandes[0][1]
    assert systems.count(contradicteur.SYSTEM) == 3                             # chaque règle gardée est relue
    assert any(d["raison"].startswith("aucune trace dans la source") for d in rep["ecartees"])     # RSI inventé
    assert [x["type"] for x in rep["spec"]["entree"]] == ["cassure", "croisement_moyennes"]
    assert rep["spec"]["entree"][0]["par"] == "motifs et modèle local"
    assert rep["spec"]["entree"][0]["contre"]["avis"] == "tient"
    assert [x["type"] for x in rep["spec"]["sortie"]] == ["stop_volatilite", "canal_bas"] and rep["spec"]["stop_ajoute"]
    assert rep["verdict"]["code"] in ("a_etudier", "ne_bat_pas", "trop_peu") and rep["remarques"] == ["achat en tendance"]
    grafts = rep["greffes"]
    assert grafts["nouvelles"] == len(grafts["essais"]) >= 3 and grafts["verdict"]["code"] in ("regle_tient", "a_etudier")
    assert len(rep["fiche"]) == 8 and rep["a_completer"] is False and rep["sujet"]["retenu"]
    json.dumps(an.report(e["id"]), allow_nan=False)


def test_the_lesson_is_kept_once_and_leaves_with_its_source(lib, desk):
    e = lib.add_text("Ma stratégie", DOC)
    an = desk()
    an.analyze(e["id"])
    learned = [x for x in lib.entries() if x["kind"] == "synthese" and x.get("source") == e["id"]]
    assert len(learned) == 1 and lib.text_of(learned[0]["id"]).startswith("Stratégie vue dans « Ma stratégie »")
    rep = an.analyze(e["id"])                                                   # revue : la leçon est remplacée
    assert len([x for x in lib.entries() if x["kind"] == "synthese"]) == 1 and rep["essais"] == 2
    assert rep["greffes"]["nouvelles"] == 0                                     # idées déjà mesurées : reprises
    with pytest.raises(ValueError, match="pas de stratégie"):
        an.start(learned[0]["id"])                                              # ce que le bot a appris : non
    view = an.view()
    assert [r["id"] for r in view["items"]] == [e["id"]] and view["min_trades"] == rejeu.MIN_TRADES
    assert view["ideas"]["count"] >= 3 and view["ideas"]["best"][0]["sources"] == ["Ma stratégie"]
    lib.remove(e["id"])
    assert an.view()["items"] == [] and not [f for f in os.listdir(an.folder()) if f.startswith(e["id"])]
    for name in os.listdir(an.folder()):                                        # l'idée reste comptée, sans son nom
        with open(os.path.join(an.folder(), name), encoding="utf-8") as fh:
            assert "Ma stratégie" not in fh.read()


def test_no_model_is_called_without_a_local_one(lib, desk, monkeypatch):
    called = []
    monkeypatch.setattr(etude_agents, "local_json", lambda *a: called.append(a))
    e = lib.add_text("Ma stratégie", FR)
    for env in ({}, {"TG_LLM_LOCAL_URL": "https://api.example.com/v1", "TG_LLM_LOCAL_MODEL": "x"}):
        rep = desk(env=env).analyze(e["id"])
        assert "Modèle local absent : règles relevées par motifs seulement, sans contradicteur." in rep["notes"]
        assert detail(rep, "contradicteur") == "modèle local absent" and rep["couverture"] == {}
    assert called == []


def test_a_source_about_something_else_is_left_alone(lib, desk):
    e = lib.add_text("Risotto", RECIPE)
    lib.add_derived("synthese", etude_agents.lesson_name("Risotto"), "vieille leçon", source=e["id"])
    an = desk(ask=local_model())
    rep = an.analyze(e["id"])
    assert rep["verdict"]["code"] == "hors_sujet" and rep["status"] == "fini" and "greffes" not in rep
    assert set(statuses(rep).values()) == {"fait", "sauté"} and detail(rep, "juge") == "source hors sujet"
    assert an.ask.demandes == [] and [x["kind"] for x in lib.entries()] == ["note"]      # ni modèle, ni leçon


# ---------- Vidéo, audio, image ----------

@pytest.fixture
def eyes(monkeypatch):
    """FFmpeg, RapidOCR et le modèle de vision, simulés."""
    monkeypatch.setattr(doc, "tools", lambda env=None: {"ffmpeg": True, "ocr": True, "vision": True, "vision_model": "essai"})
    monkeypatch.setattr(doc, "ocr_text", lambda data: "Stop loss 2 ATR" if data.endswith(b"60.000") else "")
    # Ce qu'un modèle de vision écrit d'un graphique : des indicateurs affichés, pas des règles.
    monkeypatch.setattr(doc, "vision_text", lambda data, env, post, prompt: "Graphique journalier, moyenne mobile 200.")


def test_a_video_is_heard_watched_and_understood(lib, desk, eyes):
    talk = "\n".join(x for x in FR.split("\n") if "ATR" not in x)
    e = add_media(lib, "cours.mp4", "video", talk)
    rep = desk(ask=local_model(), run=ffmpeg).analyze(e["id"])
    done = statuses(rep)
    assert done["oreille"] == done["oeil"] == "fait" and done["lecteur"] == "sauté" and rep["sujet"]["langue"] == "fr"
    assert detail(rep, "oreille").startswith("5 ligne(s) horodatée(s), 3 minute(s), ")
    assert detail(rep, "oeil").startswith("3 image(s) regardée(s), 1 avec du texte, ")
    stop = rep["spec"]["sortie"][0]
    assert stop["type"] == "stop_volatilite" and "texte à l'écran" in stop["preuve"] and not rep["spec"]["stop_ajoute"]
    assert {f["t"] for f in rep["frames"]} >= {"00:01:00"} and any(f["vision"] for f in rep["frames"])


def test_a_silent_video_is_judged_on_what_it_shows(lib, desk, monkeypatch):
    monkeypatch.setattr(doc, "tools", lambda env=None: {"ffmpeg": True, "ocr": True, "vision": False, "vision_model": None})
    screens = {b"0.000": "Buy when price is above the 200-day moving average", b"60.000": "RSI 14 below 30 = buy",
               b"120.000": "Stop loss 2 ATR"}
    monkeypatch.setattr(doc, "ocr_text", lambda data: screens[data.split(b" ")[-1]])
    e = add_media(lib, "muette.mp4", "video", "[langue reconnue : en]\n[00:00:01] Music.\n[00:02:30] Thank you.")
    rep = desk(run=ffmpeg).analyze(e["id"])
    assert rep["sujet"]["retenu"] and {x["type"] for x in rep["spec"]["entree"]} == {"moyenne_au_dessus", "rsi_sous"}
    assert any(n.startswith("Peu de paroles") for n in rep["notes"])
    empty = add_media(lib, "vacances.mp4", "video", "[langue reconnue : fr]\n[00:00:01] La mer est belle.")
    monkeypatch.setattr(doc, "ocr_text", lambda data: "")
    assert desk(run=ffmpeg).analyze(empty["id"])["verdict"]["code"] == "hors_sujet"


def test_an_audio_has_no_images_and_a_picture_no_sound(lib, desk, eyes):
    rep = desk().analyze(add_media(lib, "podcast.mp3", "audio", FR)["id"])
    assert statuses(rep)["oreille"] == "fait" and detail(rep, "oeil") == "pas d'images dans ce genre de fichier"
    seen = "[texte lu dans l'image]\nBuy when RSI 14 is below 30\nStop loss 2 ATR"
    rep = desk().analyze(add_media(lib, "capture.png", "image", seen)["id"])
    assert detail(rep, "lecteur") == "le texte d'une image est lu par l'œil" and statuses(rep)["oreille"] == "sauté"
    assert statuses(rep)["oeil"] == "fait" and [x["type"] for x in rep["spec"]["entree"]] == ["rsi_sous"]
    assert "texte de l'image" in rep["spec"]["entree"][0]["preuve"]


def test_a_picture_described_on_arrival_is_not_described_again(lib, desk, eyes, monkeypatch):
    def again(*_a, **_k):
        raise AssertionError("déjà décrite")
    monkeypatch.setattr(doc, "vision_text", again)
    seen = ("[texte lu dans l'image]\nBuy when RSI 14 is below 30\n\n"
            "[description par le modèle de vision local]\nUn graphique journalier de BTC.")
    rep = desk().analyze(add_media(lib, "capture.png", "image", seen)["id"])
    assert detail(rep, "oeil") == "1 image(s) regardée(s), 1 avec du texte, 1 décrite(s) par le modèle de vision"
    assert rep["frames"] == [{"t": "", "texte": "Buy when RSI 14 is below 30", "vision": "Un graphique journalier de BTC."}]
    assert not [n for n in rep["notes"] if "décrite" in n]


def test_a_foreign_language_and_an_incomplete_reading_are_said(lib, desk):
    e = add_media(lib, "video.mp4", "audio", FR.replace("reconnue : fr", "reconnue : de"))
    assert any(n.startswith("Langue reconnue : de.") for n in desk().analyze(e["id"])["notes"])
    book = lib.add_text("Livre", DOC)
    lib._update(book["id"], how="150 pages scannées lues, 30 non lues")
    assert "Lecture incomplète : 150 pages scannées lues, 30 non lues." in desk().analyze(book["id"])["notes"]


# ---------- Pannes, silences et reprises ----------

def test_a_blind_eye_or_a_failing_graft_does_not_stop_the_study(lib, desk, eyes, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("plus de mémoire")
    monkeypatch.setattr(etude_agents.Eye, "video", broken)
    monkeypatch.setattr(etude_agents.greffes, "improve", broken)
    rep = desk(run=ffmpeg).analyze(add_media(lib, "v.mp4", "video", FR)["id"])
    done = statuses(rep)
    assert done["oeil"] == done["ameliorateur"] == "échec" and done["juge"] == done["professeur"] == "fait"
    assert rep["status"] == "fini" and detail(rep, "oeil") == "RuntimeError : plus de mémoire"


def test_a_failure_the_study_cannot_do_without_is_written(lib):
    e = lib.add_text("Méthode", DOC)

    def broken():
        raise RuntimeError("données absentes")
    an = etude.Analyzer(lib, loader=broken)
    an.start(e["id"])
    an.thread.join(60)
    rep = an.report(e["id"])
    assert rep["status"] == "erreur" and "données absentes" in rep["error"] and an.busy is None
    assert statuses(rep)["testeur"] == "échec"


def test_a_silent_model_is_asked_again_later_and_only_for_what_is_missing(lib, desk):
    e = lib.add_text("Ma stratégie", DOC)
    now = [time.time()]
    asked = []
    an = desk(ask=lambda system, text: asked.append(text), clock=lambda: now[0])
    rep = an.analyze(e["id"])
    assert len(asked) == etude_agents.SILENT and rep["a_completer"]             # deux silences : on n'insiste pas
    assert any("ils lui seront redemandés" in n for n in rep["notes"])
    assert rep["spec"]["entree"][0]["contre"]["avis"] == "sans avis" and rep["status"] == "fini"
    assert an._unfinished() is None                                             # pas tout de suite
    now[0] += etude.AGAIN + 1
    assert an._unfinished()["id"] == e["id"]
    an.ask = local_model(BOTH)
    rep = an.analyze(e["id"])
    assert not rep["a_completer"] and an._unfinished() is None and len(an.ask.demandes) == 4
    an.ask = local_model()
    an.analyze(e["id"])
    assert an.ask.demandes == []                                                # tout est dans le carnet


def test_an_answer_cut_before_the_verdict_is_a_silence(lib, desk):
    e = lib.add_text("Ma stratégie", DOC)
    an = desk(ask=lambda system, text: {"entree": [], "sortie": []} if system == regles.SYSTEM else {
        "citation": "j'achète quand", "coupee": True})
    rep = an.analyze(e["id"])
    assert rep["a_completer"] and detail(rep, "contradicteur").endswith("3 sans avis")
    an.ask = local_model()
    assert not an.analyze(e["id"])["a_completer"]


def test_an_unrequested_study_spares_the_battery(lib, desk, monkeypatch):
    e = lib.add_text("Ma stratégie", DOC)
    monkeypatch.setattr(etude_agents, "on_battery", lambda: True)
    an = desk(ask=local_model(BOTH))
    rep = an.analyze(e["id"], alone=True)
    assert an.ask.demandes == [] and rep["a_completer"] and any("(PC sur batterie)" in n for n in rep["notes"])
    assert not an.analyze(e["id"])["a_completer"] and an.ask.demandes          # demandée : il répond


def test_a_source_removed_during_its_study_leaves_no_trace(lib, desk):
    e = lib.add_text("Ma stratégie", DOC)

    def ask(system, text):
        lib.remove(e["id"])
        return {"entree": [], "sortie": []}
    an = desk(ask=ask)
    with pytest.raises(etude_agents.Removed):
        an.analyze(e["id"])
    assert an.reports() == [] and not [f for f in os.listdir(an.folder()) if f.startswith(e["id"])]
    assert lib.entries() == []


# ---------- Le bureau ----------

def test_starting_checks_the_item_and_runs_one_study_at_a_time(lib, desk):
    e = lib.add_text("Méthode", DOC)
    an = desk()
    for bad in ("", "0123456789ab", "../index"):
        with pytest.raises(ValueError, match="introuvable"):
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
    assert an.view()["items"][0]["status"] == "interrompue"                    # panneau relancé en pleine étude
    assert an._unfinished()["id"] == e["id"]                                    # elle sera reprise


def test_a_report_of_the_first_version_is_shown_and_done_again(lib, desk):
    e = lib.add_text("Méthode", DOC)
    an = desk()
    os.makedirs(an.folder())
    old = {"id": e["id"], "name": "Méthode", "status": "fini", "at": time.time(), "date": "2026-12-22", "steps": [],
           "frames": [{"t": "00:00:05", "texte": "x" * 900, "vision": ""}], "verdict": {"code": "ne_bat_pas", "texte": "…"}}
    autonomy.write_json(an._path(e["id"]), old)
    autonomy.write_json(an._path("f" * 12), dict(old, id="f" * 12))             # d'une source retirée depuis
    items = an.view()["items"]
    assert [r["id"] for r in items] == [e["id"]] and len(items[0]["frames"][0]["texte"]) == 400
    assert not os.path.exists(an._path("f" * 12)) and an._unfinished()["id"] == e["id"]
    autonomy.write_json(an._path(e["id"]), dict(old, essais=etude.TRIES))
    assert an._unfinished() is None                                             # trois essais au plus


def test_new_files_are_studied_alone_when_the_pc_allows_it(lib, desk, monkeypatch):
    before = lib.add_text("Déjà là", DOC)
    lib._update(before["id"], added=time.time() - 60)      # l'horloge de Windows avance par pas de 15 ms
    an = desk()
    assert an.auto() is None and an.view()["auto"] == {"on": True, "why": "", "waiting": 0}
    e = lib.add_text("Nouveau", DOC)
    assert an.view()["auto"]["waiting"] == 1
    monkeypatch.setattr(etude, "busy_pc", lambda: "le PC est sur batterie")
    assert an.auto() is None and an.view()["auto"]["why"] == "le PC est sur batterie"
    an._env = {etude.AUTO: "false"}
    assert an.auto() is None and "TG_ATELIER_ETUDE=false" in an.view()["auto"]["why"] and not an.view()["auto"]["on"]
    an._env = None
    monkeypatch.setattr(etude, "busy_pc", lambda: "")
    assert an.auto()["id"] == e["id"]
    an.thread.join(120)
    assert an.report(e["id"])["status"] == "fini" and an.auto() is None and an.view()["auto"]["waiting"] == 0


def test_the_whole_library_is_queued_on_request(lib, desk):
    before = lib.add_text("Déjà là", DOC)
    lib.add_text("Risotto", RECIPE)
    an = desk()
    an.auto()
    r = an.everything()
    assert r["ok"] and "Toute la bibliothèque" in r["message"]
    for _ in range(200):
        if an.thread is not None:
            break
        time.sleep(0.05)
    an.thread.join(120)
    assert an.report(before["id"])["status"] == "fini" and [r["id"] for r in an.reports()] == [before["id"]]


def test_the_pc_says_when_it_cannot_study(monkeypatch):
    monkeypatch.setattr(etude, "on_battery", lambda: True)
    assert etude.busy_pc() == "le PC est sur batterie"
    monkeypatch.setattr(etude, "on_battery", lambda: False)
    for free, why in ((0.4, "la mémoire du PC est presque pleine (0,4 Go libres)"), (4.0, ""), (None, "")):
        monkeypatch.setattr(etude.systeme, "pc_resources", lambda free=free: {"ram_free": free})
        assert etude.busy_pc() == why
    monkeypatch.setattr(etude.systeme, "pc_resources", lambda: {"ram_free": 0.4})
    assert etude_agents.free_memory() == " ; mémoire libre du PC : 0,4 Go"


def test_no_study_starts_alone_while_the_local_model_rests(lib, desk, monkeypatch, tmp_path):
    lib.add_text("Nouveau", DOC)
    an = desk()
    lib.add_text("Encore un", DOC)
    monkeypatch.setattr(etude, "busy_pc", lambda: "")
    monkeypatch.setattr(etude, "resting", lambda env, now: 1_800_000_000.0)
    an._env = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions"}
    assert an.auto() is None and an.thread is None
    hour = time.strftime("%H:%M", time.localtime(1_800_000_000))
    assert an.view()["auto"]["why"] == (f"le modèle local se repose jusqu'à {hour} : ses dernières lectures, trop "
                                        "lentes, n'ont rien donné")
    monkeypatch.setattr(etude, "resting", lambda env, now: 0.0)
    monkeypatch.setattr(etude, "up", lambda env: False)
    assert an.auto() is None and an.view()["auto"]["why"] == modeles.LOCAL_DOWN      # Ollama fermé : elle attend
    modele_local.engage()
    assert an._tired() == "vous parlez avec le modèle local : l'étude attend la fin de la conversation"
    modele_local.disengage()
    monkeypatch.setattr(etude, "guest", lambda env: True)
    assert an._tired() == "un autre programme se sert d'Ollama : l'étude attend qu'il ait fini"
    an._env = {}                                                               # sans modèle local, rien à attendre
    assert an._tired() == ""


def test_an_idea_that_passes_is_followed_once_a_day(lib, desk, market, monkeypatch):
    an, read = desk(), []
    monkeypatch.setattr(etude, "load_recent", lambda: read.append(1) or (market.close, market.volume))
    assert an.follow() == [] and not read                                       # rien « à étudier » : rien à lire
    key = "cassure:jours=20:reglage"
    seen = market.close.index[-60].strftime("%Y-%m-%d")
    an.memory().save({"mesure": {"donnees": seen}, "idees": {key: {
        "cle": key, "texte": "achat à la cassure", "code": "a_etudier", "raison": "", "epreuves": [1]}}})
    rows = an.follow()
    assert len(rows) == 1 and rows[0]["jours"] == 59 and an.follow() == rows and read == [1]
    assert an.view()["follow"] == rows


def test_the_daily_follow_up_never_downloads(monkeypatch, tmp_path):
    """Historique du bot absent ou incomplet (installation neuve, évolution
    éteinte) : le suivi attend, il ne télécharge pas 21 cryptos."""
    asked = []
    monkeypatch.setattr(v29, "FILES_DIR", str(tmp_path))
    monkeypatch.setattr(etude, "load_market", lambda cache=None: asked.append(cache) or ("cours", "volumes"))
    assert etude.load_recent() == (None, None)
    cache = tmp_path / "data_evolution"
    cache.mkdir()
    for a in LIVE_UNIVERSE_DEFAULT:
        assert etude.load_recent() == (None, None) and not asked
        (cache / f"{a.lower()}.csv").touch()
    assert etude.load_recent() == ("cours", "volumes") and asked == [str(cache)]


# ---------- Le terminal ----------

def test_the_terminal_studies_a_file_and_lists_the_ideas(lib, market, monkeypatch):
    lib.add_text("Ma méthode", DOC)
    monkeypatch.setattr(etude, "load_market", lambda cache=None: (market.close, market.volume))
    out = []
    assert etude.cli(lib, "méthode", say=out.append) == 0
    assert any(x.startswith("✓ Le juge") for x in out) and "Verdict sur la stratégie entière : " in out[-1]
    out.clear()
    assert etude.show_ideas(lib, say=out.append) == 0 and any("marge exigée" in x for x in out)
    assert etude.cli(lib, "inconnue", say=out.append) == 1 and "Élément introuvable" in out[-2]
    monkeypatch.setattr(doc, "Library", lambda: lib)
    assert doc.main(["etudier", "inconnue"]) == doc.main(["strategie", "inconnue"]) == 1 and doc.main(["idees"]) == 0
