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


@pytest.mark.parametrize("text, foreign", [
    (FR, False), (EN, False), ("RSI 14, MACD", False),
    # Une étude autrichienne, un message turc : cités le 29/12/2026 dans une réponse en français.
    ("Die Zinsstrukturkurve ist nicht nur für Banken wichtig, sondern auch für den Staat und die Anleger.", True),
    ("Enflasyona karşı korunmak isteyen yatırımcılar genellikle altın, hisse senedi ve gayrimenkul gibi varlıklara yönelir, fakat hepsi risk taşır.", True),
    ("La inflación es más alta cuando los precios suben, pero también según el país y las políticas del banco central.", True),
])
def test_a_text_the_bot_cannot_read_is_noticed(text, foreign):
    assert texte.etrangere(text) is foreign


def test_a_text_without_accents_keeps_its_places():
    """On y cherche un renvoi, un nom, puis on lit la phrase elle-même au même
    endroit."""
    said = "Élevé, l’intérêt d’un prêt pèse."
    assert texte.a_plat_ponctue(said) == "eleve, l'interet d'un pret pese." and len(texte.a_plat_ponctue(said)) == len(said)


@pytest.mark.parametrize("value, digits, said", [(-1234.5, 2, "-1234,5"), (0.0000046, 8, "0,0000046"), (1_234_567.891, 2, "1234567,89"),
                                                 (10.0, 8, "10"), (-0.004, 2, "0")])
def test_a_spreadsheet_can_add_up_our_numbers(value, digits, said):
    """Ni espace, ni « − » : un tableur français y lirait un texte."""
    assert texte.tableur(value, digits) == said
