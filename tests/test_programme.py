"""Le programme d'études (trendguard/programme.py) : sa forme, et l'entrée d'un
sujet découvert par le bot, que vous validez dans le Conseiller."""

import pytest

from trendguard import cursus, programme

SOURCE = open(programme.__file__, encoding="utf-8").read()


def test_the_table_can_be_read_and_names_no_subject_twice():
    assert len(programme.MATTERS) == 8 and programme.LEVELS == ("Licence", "Master", "Doctorat")
    keys = [cursus.key(s.fr) for s in programme.SUBJECTS]
    assert len(keys) == len(set(keys)) >= 285
    assert all(s.fr and s.en and len(s.pages) == 2 and all(s.pages) for s in programme.SUBJECTS)


def test_a_validated_subject_enters_at_the_end_of_its_level():
    new = programme.with_subject(SOURCE, "Cryptos", "Master", "Preuve d'autorité", "Proof of authority", ("", "Proof of authority"))
    assert len(new.splitlines()) == len(SOURCE.splitlines()) + 1
    space = {}
    exec(compile(new, "programme.py", "exec"), space)                   # le fichier se lit toujours
    added = [s for s in space["SUBJECTS"] if s.fr == "Preuve d'autorité"]
    assert len(added) == 1 and len(space["SUBJECTS"]) == len(programme.SUBJECTS) + 1
    s = added[0]
    assert (s.matter, s.level, s.en, s.pages) == ("Cryptos", "Master", "Proof of authority", (programme.NONE, "Proof of authority"))
    last = programme.with_subject(SOURCE, programme.MATTERS[-1], "Doctorat", "Prêt perpétuel", "Perpetual loan", ("Prêt perpétuel", ""))
    exec(compile(last, "programme.py", "exec"), space)                  # le dernier niveau, juste avant la fin de la table
    assert space["SUBJECTS"][-1].fr == "Prêt perpétuel" and space["SUBJECTS"][-1].pages == ("Prêt perpétuel", programme.NONE)


def test_a_name_that_could_break_the_file_is_refused():
    for name in ('Un"""sujet', "Un | sujet", "Un # sujet", "Un\nsujet", "Un\\sujet", " "):
        with pytest.raises(ValueError):
            programme.with_subject(SOURCE, "Cryptos", "Master", name, "x", ("", ""))
    with pytest.raises(ValueError, match="déjà au programme"):
        programme.with_subject(SOURCE, "Trading", "Licence", "moyenne mobile", "Moving average", ("", ""))
    with pytest.raises(ValueError, match="absent du programme"):
        programme.with_subject(SOURCE, "Cuisine", "Master", "Pâte", "Dough", ("", ""))
