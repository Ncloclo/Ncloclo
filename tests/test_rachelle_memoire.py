"""Ce que le bot retient d'une question posée à Rachelle (panel/memoire.py) : le
cours de son sujet se fait ou se complète (Learner.taught, cours.record), une
notion inconnue entre au programme, une réponse solide rejoint la bibliothèque.
Jamais ce qui est à vous, jamais une phrase d'examen, jamais une vidéo."""

import pytest
from commun_ecole import NOW, Web, course, pupil
from commun_rachelle import ctx

from panel import composition, memoire
from panel.demande import Job
from panel.dossier import Gathered
from panel.orchestre_textes import L
from panel.relecture import Author, Reviewed
from panel.repartiteur import plan
from trendguard import assimilation as asm
from trendguard import cours, cursus
from trendguard.enquete import inquire, piece
from trendguard.enquete_sources import Means, investigate

RSI = "Relative strength index"
MISTRAL = Author("ia:mistral", "mistral", "Mistral", "CLOUD")
QUOI = "Le relative strength index est un indicateur de marché que suivent les investisseurs de la bourse."
MORE = "Le relative strength index se calcule en divisant la moyenne des hausses par la moyenne des baisses du marché."


def read(topic):
    """Ce que lit une vraie enquête sur ce sujet, sur un web simulé."""
    _dossier, found = investigate(Means(Web()), topic.theme())
    return [p for f in found.values() for p in f.pieces]


def page_of(question="Qu'est-ce que le RSI ?", pieces=(), g=None, talk=False):
    j = Job("essai", question, ctx=ctx(), plan=plan(question, ctx(), {}), clock=lambda: NOW, talk=talk)
    g = g or Gathered(dossiers=[inquire(t, list(pieces)) for t in j.plan.themes[:1]])
    return composition.lay_out(j, g)


def topic(name=RSI):
    return cursus.called(name)


# ---------- Le cours d'un sujet ----------

def test_a_question_makes_a_course_then_only_completes_it(tmp_path):
    lr, clock = pupil(tmp_path)
    how, made = lr.taught(topic(), read(topic()))
    assert how == "cours" and made["fr"] == RSI and cours.load(lr.lib.root, topic().key)["parts"] == made["parts"]
    st = lr.state()
    assert st["cursus"]["done"][topic().key]["at"] == NOW and "question à Rachelle" in st["log"][-1]["text"]
    assert lr.taught(topic(), read(topic())) == ("connu", None)                       # la même chose, relue : rien de neuf
    # Une phrase de plus le complète ; sa date ne change pas, il sera relu quand il devait l'être.
    clock[0] += 86400
    extra = piece("forum", "forums", "RSI", "En pratique, mon expérience du relative strength index est qu'il aide à patienter sur le marché, pas à "
                                            "décider seul d'un achat en bourse.", "https://exemple.org/plus")
    how, fuller = lr.taught(topic(), [extra])
    assert how == "cours" and fuller["at"] == NOW and extra["text"] in cours.sentences(fuller) > cours.sentences(made)


def test_a_precise_question_puts_its_subject_first_at_school(tmp_path):
    """« Pourquoi le RSI trompe-t-il ? » ne fait pas un cours entier : le bot
    l'étudiera, avant tout le reste."""
    lr, _clock = pupil(tmp_path)
    assert lr.taught(topic(), read(topic()), first=False) == ("demande", None) and cours.load(lr.lib.root, topic().key) is None
    state = lr.state()["cursus"]
    assert state["asked"] == [topic().key] and cursus.next_topic(state, NOW).key == topic().key
    for k in range(cursus.ASKED_MAX + 5):
        cursus.ask(state, cursus.Topic(f"sujet {k}", "Trading", cursus.DEEPER, f"Sujet {k}"))
    assert len(state["asked"]) == cursus.ASKED_MAX and topic().key not in state["asked"]       # les plus récents


def test_only_public_pages_make_a_course(tmp_path):
    lr, _clock = pupil(tmp_path)
    for p in (piece("document", "memoire", "mes-notes.txt", QUOI, private=True), piece("video", "videos", "RSI en 5 minutes", QUOI, "https://youtu.be/x"),
              piece("avis_ia", "memoire", "avis", QUOI)):
        assert lr.taught(topic(), [p]) == ("rien", None), p["kind"]
    assert not lr.lib.entries() and cours.load(lr.lib.root, topic().key) is None


def test_completing_a_course_does_not_give_its_exam_away():
    """Une phrase gardée pour l'examen, relue sur le web, n'entre pas dans le
    cours ; l'examen reste le même, au numéro que porte maintenant sa source."""
    secret = "Le relative strength index reste parfois en surachat pendant des semaines dans une forte tendance du marché."
    old = course(RSI, [QUOI], exam=[secret], key=topic().key)
    fresh = [piece("web", "web", "Un site", MORE, "https://exemple.org/a"),
             piece("wikipedia", "encyclopedie", f"Wikipédia (fr) : {RSI}", f"{QUOI} {secret}", f"https://fr.wikipedia.org/wiki/{RSI}", own=True)]
    dossier = inquire(topic().theme(), fresh, known=cours.recall(old))
    new = cours.record(topic(), dossier, NOW + 1, old, completes=True)
    assert secret not in cours.sentences(new) and {QUOI, MORE} <= cours.sentences(new)
    assert [x["t"] for x in new["exam"]] == [secret] and new["exam"][0]["q"] == old["exam"][0]["q"]
    by = {s["n"]: s["title"] for s in new["sources"]}
    assert by[new["exam"][0]["s"]] == f"Wikipédia (fr) : {RSI}" and len(by) == len(new["sources"])
    # Sa source n'est plus citée : elle y revient, sans prendre le numéro d'une autre.
    alone = cours.record(topic(), inquire(topic().theme(), fresh[:1]), NOW + 1, old, completes=True)
    assert [s["title"] for s in alone["sources"]] == ["Un site", f"Wikipédia (fr) : {RSI}"] and alone["exam"][0]["s"] == 2
    # Refait en entier (l'École, tous les 90 jours), il peut changer d'examen.
    assert cours.record(topic(), dossier, NOW + 1, old)["exam"] != new["exam"]


# ---------- Une notion que le programme ne connaît pas ----------

LIVRET = piece("wikipedia", "encyclopedie", "Wikipédia (fr) : Livret A",
               "Le livret A est un compte d'épargne réglementé dont les intérêts sont exonérés d'impôt. Son taux suit celui de l'inflation "
               "et des marchés, que surveille la Banque de France.", "https://fr.wikipedia.org/wiki/Livret_A", own=True)


def test_a_notion_an_encyclopedia_explains_enters_the_programme(tmp_path):
    page = page_of("C'est quoi un livret A ?", [LIVRET])
    found = memoire.discovered(page.g.dossiers)
    assert (found.fr, found.key, found.level) == ("Livret A", "livret a", cursus.DEEPER)
    lr, _clock = pupil(tmp_path)
    state, said = memoire.learn(page, [], [LIVRET], "medium", lr, lr.lib, lambda f: None)
    assert state == "ok" and "Livret A" in said and "Livret A" in [t.fr for t in cursus.topics(lr.state()["cursus"])]
    assert not cursus.adopt(lr.state()["cursus"], found)                              # une seule fois
    assert not cursus.adopt({}, topic("RSI"))                                         # le programme l'a déjà


@pytest.mark.parametrize("question, pieces", [
    # Elle ne parle pas de finance.
    ("C'est quoi une omelette ?", [piece("wikipedia", "encyclopedie", "Wikipédia (fr) : Omelette", "L'omelette est une préparation culinaire à base "
                                         "d'œufs battus, salée ou sucrée selon les pays.", "https://fr.wikipedia.org/wiki/Omelette", own=True)]),
    # Aucune encyclopédie ne l'explique : un site ne suffit pas.
    ("C'est quoi un livret A ?", [dict(LIVRET, kind="web", agent="web", title="Un blog", url="https://blog.example/1")]),
    ("C'est quoi un livret A ?", []),
    # Une phrase, pas un nom.
    ("Mon voisin cache son argent sous un matelas, est-ce prudent ?", [LIVRET]),
])
def test_what_does_not_deserve_a_place_in_the_programme(question, pieces):
    assert memoire.discovered(page_of(question, pieces).g.dossiers) is None


# ---------- Une réponse à garder ----------

def test_a_kept_answer_never_holds_an_exam_sentence(tmp_path):
    lr, _clock = pupil(tmp_path)
    secret = "Le relative strength index reste parfois en surachat pendant des semaines dans une forte tendance du marché."
    cours.save(lr.lib.root, course(RSI, [QUOI], exam=[secret], key=topic().key))
    page = page_of("Quelle est la différence entre le RSI et le MACD ?", [
        piece("web", "web", "RSI", f"{MORE[:-1]}, alors que le MACD compare deux moyennes mobiles.", "https://exemple.org/a")])
    page.main = f"Le RSI mesure la force du marché [1]. {secret} Le MACD compare deux moyennes."
    texts = [Reviewed(MISTRAL, True, page.main, [], "")]
    assert memoire.learn(page, texts, [], "medium", lr, lr.lib, lambda f: None) == ("vide", L["learn_none"][0])      # pas assez solide
    assert memoire.learn(page, texts, [], "high", lr, lr.lib, lambda f: None) == ("ok", L["learn_answer"][0])
    kept = [e for e in lr.lib.entries() if e["kind"] == "avis_ia"][0]
    text = lr.lib.text_of(kept["id"])
    assert secret not in text and "Le MACD compare deux moyennes" in text and "[1] RSI (https://exemple.org/a)" in text
    assert kept["by"] == ["mistral"] and kept["kinds"] == ["web"]


def test_what_is_yours_and_what_changes_every_day_are_not_kept(tmp_path):
    lr, _clock = pupil(tmp_path)
    mine = Gathered(own=[piece("document", "memoire", "notes", QUOI, private=True)], dossiers=[inquire(topic().theme(), [])])
    assert memoire.learn(page_of(g=mine), [], [], "high", lr, lr.lib, lambda f: None) == ("saute", L["learn_private"][0])
    page = page_of("Pourquoi l'or monte quand le dollar baisse ?", [])
    page.main = "L'or monte parce que le dollar baisse, dit la presse de ce matin. " * 3
    assert "or" in [t.key for t in page.job.plan.topics] and not memoire._keep(page, [], "high", lr.lib)


# ---------- Le bot étudie déjà ----------

def test_a_lesson_waits_for_the_bot_to_finish_studying(tmp_path):
    lr, _clock = pupil(tmp_path)
    later, pieces = [], read(topic())
    with asm._RUN:                                                                   # il étudie en ce moment
        short = memoire.WAIT
        memoire.WAIT = 0.05
        try:
            state, said = memoire.learn(page_of(pieces=pieces), [], pieces, "high", lr, lr.lib, later.append)
        finally:
            memoire.WAIT = short
    assert (state, said) == ("ok", L["learn_later"][0]) and cours.load(lr.lib.root, topic().key) is None
    memoire.catch_up(lr, later[0])
    assert cours.load(lr.lib.root, topic().key)

    def broken():
        raise OSError("disque plein")
    memoire.catch_up(lr, broken)                                                     # la réponse est déjà partie : c'est écrit, rien ne casse
    assert "cours non enregistré" in lr.state()["log"][-1]["text"]


def test_a_failure_is_said_in_the_route(tmp_path, monkeypatch):
    lr, _clock = pupil(tmp_path)
    monkeypatch.setattr(lr, "taught", lambda *a: 1 / 0)
    assert memoire.learn(page_of(), [], [], "high", lr, lr.lib, lambda f: None)[0] == "echec"
    # Dans une conversation, le modèle local a entendu la réponse : c'est dit.
    state, said = memoire.learn(page_of("Bonjour", g=Gathered(), talk=True), [], [], "low", lr, lr.lib, lambda f: None)
    assert state == "ok" and said.endswith(L["learn_talk"][0])
