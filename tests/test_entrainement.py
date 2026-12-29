"""L'entraîneur du bot (trendguard/entrainement.py) : il lit, fait écrire des
exercices, s'entraîne, se juge, et ne garde une couche que si elle fait mieux."""

import os
import threading

import numpy as np
import pytest
from commun_sens import Net, keep_course

from trendguard import banc_sens, couche, documents, entrainement, exercices, modeles, sens
from trendguard.entrainement import Trainer
from trendguard.epreuve import Marks
from trendguard.exercices import Writer

SUBJECTS = ("Effet de levier", "Dividende", "Courtier", "Ordre stop", "Intérêts composés", "Dax")
BEFORE, BETTER, WORSE = Marks((3, 6), (4, 12), (5, 6)), Marks((4, 6), (9, 12), (6, 6)), Marks((2, 6), (12, 12), (6, 6))


@pytest.fixture
def root(tmp_path, monkeypatch):
    """Six petits cours, et des seuils à leur taille."""
    monkeypatch.setattr(entrainement, "ENOUGH", 10)
    monkeypatch.setattr(entrainement, "SUBJECTS", 5)
    folder = str(tmp_path / "atelier")
    for n, name in enumerate(SUBJECTS):
        keep_course(folder, name, [(f"{name} : qu'est-ce que c'est ?", [f"{name} : explication{n} premiere{n}.", f"{name} : explication{n} seconde{n}."]),
                                   (f"À quoi sert {name} ?", [f"{name} : usage{n} exemple{n}."])], exam=[f"____ secret{n} explication{n}."])
    return folder


def trainer(root, net=None):
    clock = [1e6]
    return Trainer(documents.Library(root), net or Net(), clock=lambda: clock[0], tick=lambda: 0.0), clock


def write(text):
    """Le modèle local simulé : une question par phrase, avec un de ses mots."""
    return {"fr": [f"Que veut dire {text.split('PHRASE : ')[1].split(' ')[-2]} au juste ?"]}


GEMMA = Writer("gemma", write)


def test_a_step_reads_writes_and_trains(root, monkeypatch):
    monkeypatch.setattr(entrainement, "judge", lambda m: (BEFORE, BETTER))
    t, _clock = trainer(root)
    first = t.step(writer=GEMMA)
    assert "texte(s) lu(s) par le sens" in first and "question(s) d'exercice écrite(s) sur 18 phrase(s)" in first
    assert "entraîné" not in first                                    # les exercices viennent d'être écrits : le réseau doit d'abord les lire
    second = t.step(writer=GEMMA)
    assert "entraîné sur" in second and second.endswith("couche gardée")
    st = t.status()
    assert st["in_use"] and st["size"] == 2 * 768 * couche.RANK * couche.DRAWS and st["exercises"] == 18 and st["waiting"] == 0
    assert st["runs"][-1]["kept"] and st["runs"][-1]["before"]["beginner"] == [3, 6] and st["runs"][-1]["elsewhere"] == [0, 15]
    assert st["runs"][-1]["exercises"] is False and (st["runs"][-1]["used"], st["runs"][-1]["asked"]) == (12, 30)   # à égalité, les cours seuls
    assert t.step(writer=GEMMA) == ""                                  # plus rien à lire, à écrire, ni à apprendre aujourd'hui


def test_the_exercises_are_used_only_when_they_help(root, monkeypatch):
    """Deux leçons jugées, celle des cours seuls et celle qui y ajoute les
    exercices du modèle local : la meilleure sert, et on dit laquelle."""
    with_them, lessons = [BETTER], []
    monkeypatch.setattr(entrainement, "judge", lambda m: (BEFORE, with_them[0] if any(a.source == "exercice" for a in m.asked) else BETTER))
    monkeypatch.setattr(couche, "fit", lambda lesson, fit=couche.fit: lessons.append(len(lesson.questions)) or fit(lesson))
    t, clock = trainer(root)
    first = t.train(ready(t))                                         # rien d'écrit encore : une seule leçon
    assert "exercices" not in first and t.status()["runs"][-1]["exercises"] is None
    t.book.write(GEMMA, t.known().phrases, 90.0, lambda: False, t.tick)
    with_them[0] = Marks((5, 6), (9, 12), (6, 6))
    said = t.train(ready(t))
    assert "entraîné sur 30 questions" in said and "exercices du modèle local : utiles, gardés ; couche gardée" in said
    with_them[0] = Marks((2, 6), (12, 12), (6, 6))                    # mieux au total, moins bien pour un débutant : la règle l'écarte
    said = t.train(ready(t))
    assert "entraîné sur 12 questions" in said and "essayés, ils n'aidaient pas ; couche gardée" in said
    assert [r["exercises"] for r in t.status()["runs"]] == [None, True, False] and lessons == [12, 30, 12]


def ready(t):
    """De quoi s'entraîner, une fois tout lu."""
    t.shelf.read(t._wanted(t.known(), t._asked(t.known())), t.read, lambda: True)
    m = t.material()
    assert m is not None
    return m


def test_the_network_is_fetched_once_and_a_failure_is_said(root, monkeypatch):
    t, _clock = trainer(root, Net(closed="réseau à installer"))
    here, go, folders = threading.Event(), threading.Event(), []

    def install(say, folder, step):
        folders.append(folder)
        step(0.43)
        here.set()
        go.wait(10)
        say("model_quantized.onnx : délai dépassé")
        return False
    monkeypatch.setattr(sens, "install", install)
    assert t.install() and here.wait(10) and t.status()["installing"] == "43 %"
    assert not t.install()                                             # un seul téléchargement à la fois
    go.set()
    for th in [th for th in threading.enumerate() if th.name == "reseau-du-sens"]:
        th.join(10)
    st = t.status()
    assert st["installing"] == "" and st["failed"] == "délai dépassé" and folders == [t.read.folder]
    t.read.closed = ""
    assert not t.install()                                             # il est là


def test_the_sentences_of_an_exam_never_enter_a_lesson(root):
    t, _clock = trainer(root)
    t.step(writer=GEMMA)
    t.shelf.read(t._wanted(t.known(), t._asked(t.known())), t.read, lambda: True)
    m = t.material()
    assert len(m.exam) == 6 and not any("secret" in a.text for a in m.asked) and not any("secret" in p.text for p in m.phrases)
    assert not any("secret" in p["text"] for p in t.passages.near("secret1", 50, floor=-1))
    assert all(len(set(e.choices)) == 4 and e.keys < set(e.choices) for e in m.exam)
    assert not {q for q, _k in banc_sens.QUESTIONS} & {a.text for a in m.asked}                 # ni le banc qui le juge


def test_a_question_that_leads_elsewhere_is_not_kept(root):
    """Le contrôle : une question produite qui ne ramène pas à son sujet
    n'entraîne personne."""
    aside = {"fr": ["Quel temps fera-t-il demain matin ?"]}
    t, _clock = trainer(root)
    t.step(writer=Writer("gemma", lambda text: aside if "Dax" in text else write(text)))
    entrainement.CHECKED, kept = 3, entrainement.CHECKED
    try:
        t.shelf.read(t._wanted(t.known(), t._asked(t.known())), t.read, lambda: True)
        m = t.material()
    finally:
        entrainement.CHECKED = kept
    exercises = [a for a in m.asked if a.source == "exercice"]
    assert len(exercises) == 15 and not any("temps" in a.text for a in exercises)


def test_it_does_without_a_layer_that_does_no_better(root, monkeypatch):
    notes = [(BEFORE, BETTER)]
    monkeypatch.setattr(entrainement, "judge", lambda m: notes[0])
    t, clock = trainer(root)
    t.step()
    q = Net()(["effet levier"])
    assert t.layer() is not None and not np.allclose(t.point(q), q)
    keep_course(root, "Obligation", [("Quoi ?", ["Une obligation est une dette.", "Elle rapporte un intérêt.", "Un État en émet."])])
    keep_course(root, "Action", [("Quoi ?", ["Une action est une part.", "Elle donne un vote.", "Une société en émet."])])
    notes[0], clock[0] = (BEFORE, WORSE), clock[0] + 2 * entrainement.EVERY
    assert t.step().endswith("pas mieux, couche écartée")
    assert t.layer() is None and np.allclose(t.point(q), q)
    assert [r["kept"] for r in t.status()["runs"]] == [True, False]


def test_training_waits_a_day_and_new_questions(root, monkeypatch):
    monkeypatch.setattr(entrainement, "judge", lambda m: (BEFORE, BETTER))
    t, clock = trainer(root)
    assert "entraîné" in t.step() and t.due() is None
    clock[0] += entrainement.EVERY
    assert t.due() is None                                            # un jour a passé, mais rien de neuf à apprendre
    for n in range(3):
        keep_course(root, f"Notion {n}", [(f"Notion {n} ?", [f"notion{n} detail{n}.", f"notion{n} autre{n}."])])
    assert "entraîné" in t.step()
    keep_course(root, "Une seule", [("Une seule notion ?", ["Une seule phrase de plus."])])
    clock[0] += entrainement.EVERY
    assert "entraîné" not in t.step()                                 # presque rien de neuf : pas encore
    clock[0] += entrainement.AGAIN
    assert "entraîné" in t.step()                                     # une semaine a passé


def test_too_little_to_learn_from_is_no_training(root, monkeypatch):
    t, _clock = trainer(root)
    monkeypatch.setattr(entrainement, "ENOUGH", 10_000)
    assert "entraîné" not in t.step() and t.material() is None
    monkeypatch.setattr(entrainement, "ENOUGH", 1)
    monkeypatch.setattr(entrainement, "SUBJECTS", 7)
    assert t.material() is None


def test_the_owner_can_go_back_to_the_origin_and_return(root, monkeypatch):
    monkeypatch.setattr(entrainement, "judge", lambda m: (BEFORE, BETTER))
    t, _clock = trainer(root)
    t.step()
    assert t.status()["in_use"]
    t.origin(True)
    assert t.layer() is None and t.status()["off"] and not t.status()["in_use"]
    assert os.path.exists(t.path("couche.npz"))                       # rien n'est effacé
    t.origin(False)
    assert t.layer() is not None and not t.status()["off"]


def test_a_question_finds_its_subject_by_meaning(root):
    t, _clock = trainer(root, Net(alike={"emprunter": "levier"}))
    t.step()
    assert t.subjects("emprunter effet", 1)[0][0] == "effet de levier"
    assert [k for k, _s in t.subjects("emprunter effet", 5, among=("dax", "dividende"))][0] in ("dax", "dividende")
    assert t.subjects("") == [] and trainer(root, Net(closed="absent"))[0].subjects("levier") == []


def test_the_subject_of_a_question_is_said_only_when_its_courses_agree(root):
    t, _clock = trainer(root, Net(alike={"emprunter": "levier"}))
    t.step()
    assert t.subject("emprunter effet") == "effet de levier"          # trois phrases, les meilleures, toutes de ce cours
    assert t.subject("effet dividende") == "" and t.subject("la météo de demain") == "" and t.subject(" ") == ""
    assert trainer(root, Net(closed="absent"))[0].subject("effet de levier") == ""


def test_a_course_written_since_is_seen(root):
    t, _clock = trainer(root)
    n = len(t.known().phrases)
    keep_course(root, "Obligation", [("Quoi ?", ["Une obligation est une dette."])])
    assert len(t.known().phrases) == n + 1


def test_a_question_stops_the_step_at_once(root):
    net, asked = Net(), []
    t, _clock = trainer(root, net)
    assert t.step(lambda: True, Writer("gemma", asked.append)) == "" and asked == [] and net.read == []
    t, _clock = trainer(root, Net(closed="la mémoire du PC est presque pleine"))
    assert t.step(writer=GEMMA) == ""


def test_the_exercises_are_written_by_the_model_that_answers(tmp_path, monkeypatch):
    env = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions", "TG_LLM_LOCAL_MODEL": "grand", "TG_LLM_LOCAL_RAPIDE": "gemma",
           "TG_LLM_DB": str(tmp_path / "llm.db")}
    assert entrainement.writer(env) is None                           # aucun modèle n'a encore passé son banc
    modeles.Ledger(env["TG_LLM_DB"]).close()
    asked = []
    monkeypatch.setattr(entrainement, "local_json", lambda *a: asked.append(a) or {"fr": []})
    for name, model in ((modeles.QUICK, "gemma"), (modeles.LOCAL, "grand")):
        monkeypatch.setattr(modeles, "voice", lambda env, trace, name=name: name)
        got = entrainement.writer(env)
        assert got.name == model and got.ask("PHRASE") == {"fr": []}
        assert asked[-1] == (env, "exercices", exercices.PROMPT, "PHRASE", exercices.TOKENS, name)
    assert entrainement.writer({"TG_LLM_DB": env["TG_LLM_DB"]}) is None


def test_the_owner_can_switch_it_off():
    assert entrainement.wanted({}) and not entrainement.wanted({"TG_ATELIER_ENTRAINEMENT": "false"})


def test_the_terminal_says_where_it_is(root, monkeypatch, capsys):
    monkeypatch.setattr(entrainement.documents, "DIR", root)
    monkeypatch.setattr(entrainement.sens, "READER", Net())
    monkeypatch.setattr(entrainement.documents.Library.__init__, "__defaults__", (root, None))
    monkeypatch.setattr(entrainement, "judge", lambda m: (BEFORE, BETTER))
    monkeypatch.setattr(entrainement, "up", lambda env: False)
    assert entrainement.main(["apprendre"]) == 0
    out = capsys.readouterr().out
    assert "couche gardée" in out and "questions de débutant 4/6 (sans elle 3)" in out and "en service" in out
    entrainement.main(["origine"])
    assert "mise de côté" in capsys.readouterr().out
    entrainement.main(["reprendre"])
    entrainement.main(["chercher", "effet", "de", "levier"])
    out = capsys.readouterr().out
    assert "sujet « effet de levier » : 0," in out                    # une proximité, écrite comme ailleurs
