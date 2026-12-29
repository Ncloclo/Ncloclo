"""De quoi le bot s'entraîne et comment il se juge (trendguard/epreuve.py) :
jamais noté sur ce qu'il a vu, et rien d'interdit dans une leçon."""

import numpy as np
from commun_sens import Net

from trendguard import couche, epreuve, sens
from trendguard.epreuve import Marks, Trial
from trendguard.exercices import Phrase


def phrase(key, text, asks=("Quoi ?",), free=True):
    return Phrase(key, key.title(), text, "fr", tuple(asks), free)


def material(subjects=10, per=3):
    """Une petite matière : par sujet, trois phrases, une question du cours et
    une question d'examen."""
    net = Net()
    phrases = [phrase(f"sujet{k}", f"mot{k} detail{k}{i}", (f"Quoi mot{k} ?",)) for k in range(subjects) for i in range(per)]
    asked = epreuve.questions(phrases, {})
    keys = np.array([p.key for p in phrases])
    beginner = [Trial(net([f"mot{k}"])[0], frozenset({f"sujet{k}"})) for k in range(subjects)]
    beginner.append(Trial(net(["mot0 mot1"])[0], frozenset({"sujet0", "sujet1"})))                # deux sujets y répondent
    exam = [Trial(net([f"detail{k}0"])[0], frozenset({f"sujet{k}"}), (), tuple(f"sujet{(k + j) % subjects}" for j in range(4)))
            for k in range(subjects)]
    return epreuve.Material(phrases, net([p.text for p in phrases]), keys, asked, net([a.text for a in asked]), beginner, exam)


def test_two_kinds_of_questions_come_from_the_courses():
    held = [phrase("or", "L'or est un métal précieux que les banques centrales gardent en réserve depuis très longtemps.", ("Quoi ?", "Pour quoi faire ?")),
            phrase("or", "Le cours de l'or monte souvent quand les investisseurs prennent peur et cherchent un refuge sûr.", ("Pour quoi faire ?",)),
            phrase("or", "Un avis de forum sur l'or.", free=False), phrase("ble", "Le blé se sème en automne dans beaucoup de pays tempérés du monde.")]
    got = epreuve.questions(held, {str(held[1].mark): {"q": ["Où se réfugie-t-on ?"]}, str(held[2].mark): {"q": ["Jamais ?"]}})
    seen = {(a.source, a.text): (a.right, a.unsure) for a in got if a.key == "or"}
    assert seen[("cours", "Pour quoi faire ?")] == ((0, 1), ()) and seen[("cours", "Quoi ?")] == ((0,), ())
    assert seen[("exercice", "Où se réfugie-t-on ?")] == ((1,), (0,))                            # l'autre phrase : on ignore si elle répond
    assert not any(2 in a.right + a.unsure or a.text == "Jamais ?" for a in got)                 # la phrase du forum n'entre nulle part


def test_a_lesson_holds_nothing_of_the_other_subjects_nor_of_a_closed_source():
    m = material(4)
    m.phrases[1] = m.phrases[1]._replace(free=False)
    got = epreuve.lesson(m, {"sujet0", "sujet1"})
    assert len(got.questions) == 2 and got.right.shape == got.against.shape == (2, 12)
    assert got.against[0].tolist() == [True, False] + [True] * 4 + [False] * 6
    unsure = epreuve.lesson(m._replace(asked=[m.asked[0]._replace(right=(0,), unsure=(2,))], questions=m.questions[:1]), {"sujet0"})
    assert unsure.right[0].nonzero()[0].tolist() == [0] and unsure.against[0].nonzero()[0].tolist() == [0]


def test_every_question_is_put_to_a_layer_that_never_saw_its_subject(monkeypatch):
    m, lessons, scored = material(), [], []

    def fit(lesson):
        lessons.append({m.phrases[i].key for i in lesson.against.any(axis=0).nonzero()[0]})
        return couche.Layer()
    real = epreuve._score

    def score(m, move, mine):
        scored.append({t for t in {p.key for p in m.phrases} if mine(frozenset({t}))})
        return real(m, move, mine)
    monkeypatch.setattr(epreuve, "_score", score)
    before, after = epreuve.judge(m, fit)
    assert len(lessons) == epreuve.FOLDS and all(not seen & lessons[k // 2] for k, seen in enumerate(scored))
    assert set().union(*scored) == {p.key for p in m.phrases}                                    # chaque sujet a été jugé
    part = epreuve.folds(m)
    assert part["sujet0"] == part["sujet1"]                                                      # la même question les réunit
    assert before == after == Marks((11, 11), (10, 10), (10, 10))                                # une couche neuve ne change rien


def test_the_marks_count_what_is_right():
    m = material(4)
    wrong = epreuve._score(m, lambda q: sens.unit(-q), lambda keys: True)
    good = epreuve._score(m, lambda q: q, lambda keys: True)
    assert good == Marks((5, 5), (4, 4), (4, 4)) and wrong.right < good.right
    assert epreuve._score(m, lambda q: q, lambda keys: False) == Marks((0, 0), (0, 0), (0, 0))   # une part vide


def test_a_layer_is_kept_only_if_it_does_better():
    base = Marks((30, 50), (200, 249), (40, 49))
    assert epreuve.better(base, Marks((30, 50), (201, 249), (40, 49)))
    assert not epreuve.better(base, base)                                                        # pas mieux : on s'en passe
    assert not epreuve.better(base, Marks((29, 50), (240, 249), (49, 49)))                       # mieux aux examens, moins bien pour vous : non
