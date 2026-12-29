"""Les exercices que le modèle local écrit (trendguard/exercices.py) : seules
les phrases dont la source le permet en reçoivent, et une question mal écrite
n'est jamais gardée."""

import json

import pytest

from trendguard import exercices as ex


def course(key, fr, parts, kinds=("wikipedia",), en="", exam=()):
    """Un cours : `parts` : (question, [(phrase, langue, source)])."""
    return {"key": key, "fr": fr, "en": en, "sources": [{"n": n, "kind": k} for n, k in enumerate(kinds, 1)],
            "parts": [{"ask": ask, "extracts": [{"t": t, "lang": lang, "s": s} for t, lang, s in said]} for ask, said in parts],
            "exam": [{"q": q} for q in exam]}


def test_only_the_sources_that_allow_it_are_used_for_training():
    c = course("or", "Or", [("L'or : qu'est-ce que c'est ?", [("L'or est un métal.", "fr", 1), ("Gold is a metal.", "en", 2),
                                                             ("Un avis lu sur un forum.", "fr", 3)]),
                            ("À quoi sert l'or ?", [("L'or est un métal.", "fr", 1)])],
               kinds=("wikipedia", "arxiv", "mastodon"), en="Gold", exam=["____ fond à 1 064 °C."])
    held = ex.phrases([c])
    assert [(p.text, p.title, p.free) for p in held] == [
        ("L'or est un métal.", "Or", True), ("Gold is a metal.", "Gold", True), ("Un avis lu sur un forum.", "Or", False)]
    assert held[0].asks == ("L'or : qu'est-ce que c'est ?", "À quoi sert l'or ?")            # une phrase, deux questions du cours
    assert not any("1 064" in p.text for p in held)                                       # une phrase d'examen n'y est jamais


@pytest.mark.parametrize("question, good", [
    ("Pourquoi emprunter pour investir est-il risqué ?", True),
    ("What happens if the price falls while I sleep?", True),
    ("L'or est un métal.", False),                                                          # pas une question
    ("Quoi ?", False), ("Pourquoi " + "très " * 40 + "cher ?", False),                      # trop courte, trop longue
    ("C'est quoi ? Et pourquoi ?", False),                                                  # deux questions
    ("Que dit cette phrase sur l'or ?", False), ("According to the text, what is gold?", False),
    ("Que mentionne l'auteur à propos des taux ?", False),
])
def test_a_question_must_make_sense_without_its_sentence(question, good):
    assert ex.fits(question) is good


def test_what_the_model_answers_is_sorted_out():
    a, b, c = "Pourquoi l'or rassure-t-il ?", "Que vaut ce métal ?", "Why do people buy gold?"
    assert ex.read({"fr": [a, b], "en": c}) == [a, b, c]
    assert ex.read({"fr": a, "en": None}) == [a] and ex.read({}) == [] and ex.read({"fr": [a, a, 3, None, "Selon le texte, quoi ?"]}) == [a]
    assert ex.read({"fr": {"un": a}, "en": [c]}) == []                                      # une réponse d'une autre forme
    assert ex.read({"fr": ["Que vaut ce métal ??", "Que vaut ce métal ?"]}) == [b]            # un point d'interrogation de trop


def library(n=4, per=3):
    return ex.phrases([course(f"s{k}", f"Sujet {k}", [("Quoi ?", [(f"Phrase {i} du sujet {k}.", "fr", 1) for i in range(per)])])
                       for k in range(n)])


def test_the_notebook_goes_round_every_subject_and_never_asks_twice(tmp_path):
    held, asked = library(), []
    book = ex.Notebook(str(tmp_path / "ici" / "exercices.json"), clock=lambda: 5.0)

    def ask(text):
        asked.append(text)
        return {"fr": ["Une question assez longue ?", "Et encore une autre question ?"], "en": "bad"}
    first = [p.key for p in book.todo(held)[:4]]
    assert sorted(first) == ["s0", "s1", "s2", "s3"]                                        # un tour de tous les sujets d'abord
    late = iter([0.0, 0.0, 0.0, 99.0])
    gemma = ex.Writer("gemma", ask)
    assert book.write(gemma, held, 10, tick=lambda: next(late)) == (2, 4)                   # le temps donné, pas plus
    assert asked[0].startswith("SUJET : Sujet ") and "\nPHRASE : Phrase " in asked[0]
    page = next(iter(book.pages().values()))
    assert page == {"key": first[0], "q": ["Une question assez longue ?", "Et encore une autre question ?"], "by": "gemma", "at": 5.0}
    assert book.write(gemma, held, 1e9)[0] == 10 and len(set(asked)) == 12 and book.todo(held) == []
    assert book.write(gemma, held, 1e9) == (0, 0)


def test_a_question_comes_first_and_a_silent_model_ends_the_step(tmp_path):
    held, book = library(), ex.Notebook(str(tmp_path / "exercices.json"))
    silent, dry = ex.Writer("muet", lambda text: None), ex.Writer("à court", lambda text: {"fr": []})
    assert book.write(dry, held, 1e9, leave=lambda: True) == (0, 0)
    assert book.write(silent, held, 1e9) == (0, 0) and book.pages() == {}                   # pas de réponse : la phrase attend toujours
    assert book.write(dry, held, 1e9) == (12, 0) and book.todo(held) == []                  # rien de bon : pas redemandée


def test_a_subject_gets_its_share_and_no_more(tmp_path):
    held = library(1, ex.PER_SUBJECT + 5)
    assert len(ex.Notebook(str(tmp_path / "e.json")).todo(held)) == ex.PER_SUBJECT


def test_a_study_that_talks_about_itself_gets_no_question(tmp_path):
    """« Que montrons-nous ? » : personne ne le demanderait. 129 phrases sur 1 141 étaient de celles-là (29/12/2026)."""
    said = ["We show how threshold effects lead to synchronization.", "The paper analyzes the default risk of a coupon bond.",
            "Nous étudions le risque de défaut.", "A bond pays a coupon.", "Our findings highlight a tension."]
    held = ex.phrases([course("o", "Obligation", [("Quoi ?", [(t, "en", 1) for t in said])], kinds=("arxiv",))])
    assert [p.text for p in ex.Notebook(str(tmp_path / "e.json")).todo(held)] == ["A bond pays a coupon."]


def test_a_broken_notebook_is_put_aside_not_erased(tmp_path):
    path = tmp_path / "exercices.json"
    path.write_text("{abime", encoding="utf-8")
    book = ex.Notebook(str(path))
    assert book.pages() == {}
    book.write(ex.Writer("gemma", lambda text: {"fr": ["Une question assez longue ?"]}), library(1, 1), 1e9)
    assert len(json.loads(path.read_text(encoding="utf-8"))["phrases"]) == 1
    assert any("abime" in p.name for p in tmp_path.iterdir())


def test_the_prompt_treats_the_sentence_as_data():
    assert "DONNÉE" in ex.PROMPT and '{"fr"' in ex.PROMPT
