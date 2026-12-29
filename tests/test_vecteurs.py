"""La bibliothèque retrouvée par le sens (trendguard/vecteurs.py) : un passage
est lu une fois, disparaît avec son texte, et rien n'est cité quand rien ne
répond."""

import os

import pytest
from commun_sens import Net

from trendguard import documents, sens, vecteurs


@pytest.fixture
def lib(tmp_path):
    return documents.Library(str(tmp_path / "atelier"))


def shelves(lib):
    folder = os.path.join(lib.root, documents.SENSE)
    return sorted(os.listdir(folder)) if os.path.isdir(folder) else []


def test_a_passage_is_read_once_and_courses_come_first(lib):
    web = lib.add_derived("web", "Une page", "Le café monte quand le Brésil gèle.", "x")["id"]
    note = lib.add_text("Ma note", "Je garde mes positions deux semaines.")["id"]
    course = lib.add_course("Effet de levier", "Emprunter pour investir multiplie les pertes.")["id"]
    net = Net()
    v = vecteurs.Vectors(lib, net)
    assert v.corpus().left == 3 and v.status() == {"missing": "", "read": 0, "left": 3}
    assert v.advance(60) == 3 and shelves(lib) == sorted(f"{e}.npz" for e in (web, note, course))
    assert ["levier" in net.read[0].lower(), "note" in net.read[1].lower(), "page" in net.read[2].lower()] == [True] * 3
    assert v.advance(60) == 0 and len(net.read) == 3 and v.corpus().left == 0
    again = Net()                                                     # le panneau redémarre : rien n'est relu
    assert vecteurs.Vectors(lib, again).advance(60) == 0 and again.read == []


def test_reading_stops_for_a_question_and_goes_on_later(lib):
    for n in range(3):
        lib.add_text(f"Note {n}", f"Une remarque numéro {n} sur le blé.")
    v, asked = vecteurs.Vectors(lib, Net()), []
    assert v.advance(60, lambda: bool(asked) or asked.append(1) is not None) <= 1
    assert v.corpus().left >= 2 and v.advance(60) >= 2 and v.corpus().left == 0
    late = iter([0.0, 0.0, 99.0, 99.0, 99.0, 99.0])                   # le temps donné est écoulé
    lib.add_text("Note 4", "Une dernière remarque sur le blé.")
    assert vecteurs.Vectors(lib, Net(), clock=lambda: next(late)).advance(10) <= 1


def test_removing_a_document_removes_what_was_read_of_it(lib):
    eid = lib.add_text("À retirer", "Un secret sur mes comptes.")["id"]
    v = vecteurs.Vectors(lib, Net())
    v.advance(60)
    assert shelves(lib) == [f"{eid}.npz"] and v.near("Un secret sur mes comptes", floor=0.5)
    lib.remove(eid)
    assert shelves(lib) == [] and v.near("Un secret sur mes comptes", floor=0.5) == []


def test_a_changed_text_is_read_again_and_the_old_one_forgotten(lib):
    eid = lib.add_course("Or", "L'or est un métal précieux.")["id"]
    v = vecteurs.Vectors(lib, Net())
    v.advance(60)
    lib.add_course("Or", "L'or sert de réserve aux banques centrales.")
    assert v.corpus().left == 1 and v.advance(60) == 1
    new = next(e["id"] for e in lib.entries() if e["name"].endswith("Or"))
    assert len(v.shelf(new).rows()) == 1 and (new == eid or shelves(lib) == [f"{new}.npz"])


def test_it_finds_by_meaning_what_no_common_word_would_find(lib):
    lib.add_course("Effet de levier", "Emprunter multiplie les pertes.")
    lib.add_text("Recette", "Battre les œufs avec le sucre.")
    net = Net(alike={"credit": "emprunter", "danger": "pertes", "augmente": "multiplie"})
    v = vecteurs.Vectors(lib, net)
    v.advance(60)
    question = "crédit danger augmente"
    assert lib.search(question, 3) == []                              # par les mots : rien
    got = v.near(question, floor=0.5)
    assert [p["name"] for p in got] == ["Cours : Effet de levier"] and got[0]["sense"] and 0.5 <= got[0]["score"] <= 1
    assert got[0]["text"] == "Emprunter multiplie les pertes." and got[0]["kind"] == "cours"
    assert v.near(question, floor=0.99) == [] and v.near("   ") == [] and v.near(question, kinds=("texte",), floor=0.5) == []


def test_the_library_answers_by_meaning_first_then_by_words(lib):
    lib.add_course("Effet de levier", "Emprunter multiplie les pertes.")
    lib.add_text("Crédit", "Un crédit se rembourse chaque mois.")
    question = "crédit danger augmente"
    assert [p["name"] for p in lib.nearest(question, 3)] == ["Crédit"]             # sans le réseau : les mots
    lib.sense = vecteurs.Vectors(lib, Net(alike={"credit": "emprunter", "danger": "pertes", "augmente": "multiplie"}), )
    assert [p["name"] for p in lib.nearest(question, 3)] == ["Crédit"]             # rien de lu encore : les mots
    lib.sense.advance(60)
    got = lib.nearest(question, 3)
    assert [p["name"] for p in got] == ["Cours : Effet de levier", "Crédit"] and got[0]["sense"] and "sense" not in got[1]
    assert [p["name"] for p in lib.nearest(question, 1)] == ["Cours : Effet de levier"]
    assert len(lib.nearest("Emprunter multiplie les pertes", 5)) == 1              # trouvé deux fois, cité une fois


def test_what_was_learnt_chooses_but_the_network_says_if_it_answers(lib):
    lib.add_course("Effet de levier", "Emprunter multiplie les pertes.")
    lib.add_course("Levier", "Emprunter multiplie aussi les gains.")
    lib.add_course("Or", "Métal précieux réserve banques.")
    net = Net()
    v = vecteurs.Vectors(lib, net)
    v.advance(60)
    first = [p["name"] for p in v.near("emprunter multiplie levier", floor=0.5)]
    learnt = vecteurs.Vectors(lib, net, point=lambda q: net([sens.question("métal précieux réserve banques gains aussi")]))
    second = learnt.near("emprunter multiplie levier", floor=0.5)
    assert first == ["Cours : Effet de levier", "Cours : Levier"]
    assert [p["name"] for p in second] == ["Cours : Levier", "Cours : Effet de levier"]        # l'or, premier de ce rang, ne répond pas
    assert second[0]["score"] < second[1]["score"]                                       # la proximité reste celle du réseau


def test_a_network_that_cannot_read_answers_nothing(lib):
    lib.add_course("Or", "L'or est un métal.")
    v = vecteurs.Vectors(lib, Net(closed="la mémoire du PC est presque pleine"))
    assert v.near("l'or") == [] and v.status()["missing"]


def test_a_broken_file_is_read_again(lib):
    eid = lib.add_course("Or", "L'or est un métal.")["id"]
    v = vecteurs.Vectors(lib, Net())
    v.advance(60)
    with open(os.path.join(lib.root, documents.SENSE, f"{eid}.npz"), "wb") as fh:
        fh.write(b"abime")
    net = Net()
    again = vecteurs.Vectors(lib, net)
    assert again.corpus().left == 1 and again.advance(60) == 1 and len(net.read) == 1
