"""Les mots d'une question en anglais (trendguard/anglais.py) : une table, sans
IA ; ce qu'elle ne sait pas est dit, jamais deviné."""

from trendguard import anglais
from trendguard.texte import plain


def test_the_words_of_a_question_are_searched_in_english():
    assert anglais.english("impôts gains crypto Côte Ivoire") == ["tax", "profit", "crypto", "ivory coast"]
    assert anglais.english("impôts gains crypto Côte Ivoire", 2) == ["tax", "profit"]
    assert anglais.english("le la des", 3) == [] == anglais.english("")


def test_a_word_it_does_not_know_is_said():
    said, unknown = anglais.sentence("stratégie trading zorglub")
    assert said == ["strategy", "trading"] and unknown == ["zorglub"]
    assert anglais.sentence("épargne")[1] == []


def test_the_table_says_each_word_once_as_a_question_is_read():
    """Sans accent ni majuscule ; un mot écrit deux fois aurait deux sens, et
    le premier serait perdu sans un mot."""
    forms = [w for line in anglais.TABLE.split("\n") for w in line.split(": ")[1].split()]
    assert not [w for w in forms if plain(w) != w] and not [w for w in forms if forms.count(w) > 1]
    assert not anglais.LITTLE & set(forms)
