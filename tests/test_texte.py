"""Les textes (trendguard/texte.py) : dans quelle langue l'un est écrit, et si
c'est celle qu'on attendait ; le pluriel qu'un nombre décide."""

import pytest

from trendguard import texte

FR = ("Le stop suit le cours de la valeur, et la position est vendue quand elle passe sous lui. "
      "C'est la règle du bot, pour toutes les valeurs.")
EN = ("The stop follows the price of the asset, and the position is sold when it falls below it. "
      "This is the rule of the bot, for all the assets.")


def test_the_language_of_a_text_is_read_in_its_small_words():
    assert texte.langue(FR) == "fr" and texte.langue(EN) == "en"
    assert texte.langue("RSI 14, MACD") == "" and texte.langue("") == ""       # trop court pour le dire
    assert texte.langue(FR + " " + EN) == ""                                   # moitié-moitié : ni l'une, ni l'autre


def test_an_answer_in_the_other_language_is_noticed():
    assert texte.autre_langue(EN, "fr") and texte.autre_langue(FR, "en")
    assert not texte.autre_langue(FR, "fr") and not texte.autre_langue(EN, "en")
    assert not texte.autre_langue("Buy the dip, and hold.", "fr")              # une expression citée n'est pas une réponse
    assert not texte.autre_langue(EN, "de")                                    # une langue que le bot ne sait pas juger


@pytest.mark.parametrize("lang, before, after", [
    ("fr", "6 question(s) répondue(s) sur 6 ; 1 recoupée(s) ; 0 source(s) réunie(s)", "6 questions répondues sur 6 ; 1 recoupée ; 0 source réunie"),
    ("en", "1 of 6 question(s) answered; 1 sentence(s) removed; 0 source(s)", "1 of 6 questions answered; 1 sentence removed; 0 sources"),
    ("fr", "Des source(s), et f(s) = 2 (s)", "Des sources, et f(s) = 2 (s)"),
])
def test_a_number_decides_the_plural(lang, before, after):
    assert texte.accorde(before, lang) == after
