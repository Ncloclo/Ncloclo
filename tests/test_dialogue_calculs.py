"""Les calculs d'un message, faits par le code pour le modèle local, qui
calcule mal (panel/dialogue_calculs.py)."""

import pytest

from panel.dialogue_calculs import MOST, calculs, figures

EIGHT = "8 % de 500 USDT = 40 USDT ; 500 USDT + 8 % = 540 USDT ; 500 USDT − 8 % = 460 USDT"


@pytest.mark.parametrize("message, lines", [
    ("Et si 500 USDT perdent 8 % ?", [EIGHT]),
    ("si je mets 500 et que ça baisse de 8 %, il me reste combien ?", [EIGHT.replace(" USDT", "")]),
    ("j'ai 50 000 FCFA, combien risque un achat ?", ["1 % de 50 000 FCFA = 500 FCFA"]),
    ("j'ai 50\u202f000 FCFA", ["1 % de 50 000 FCFA = 500 FCFA"]),                    # espace fine insécable
    ("de 100 à 130 ça fait combien ?", ["de 100 à 130 : +30 %"]),
    ("le bitcoin est passé de 84 000 $ à 90 000 $", ["de 84 000 à 90 000 : +7,14 %"]),
    ("de 130 à 100", ["de 130 à 100 : −23,08 %"]),
    ("12x45", ["12 × 45 = 540"]),
    ("1 200 / 7", ["1 200 ÷ 7 = 171,43"]),
    ("Combien font 7 × 8 ?", ["7 × 8 = 56"]),
    ("100 - 30 %", ["30 % de 100 = 30 ; 100 + 30 % = 130 ; 100 − 30 % = 70"]),
])
def test_what_a_message_asks_to_compute_is_computed(message, lines):
    assert calculs(message) == lines


@pytest.mark.parametrize("message", [
    "le bot a perdu 5 % en 30 jours", "de 2018 à 2022 il a fait +41 % par an", "le 24/12/2026 à 8 h", "de 8 h à 18 h",
    "3 positions sur 8", "Qu'est-ce que le RSI 14 ?", "il risque 1 % par achat", "moyenne 50 jours et 200 jours",
    "10 / 0", "Combien font 5 / 0 ?", "merci", ""])
def test_what_only_counts_or_dates_is_left_alone(message):
    """Une durée, une date, un nombre de positions ou une division par zéro
    ne donnent aucun calcul : le modèle le recopierait comme un fait."""
    assert calculs(message) == []


def test_english_messages_are_read_and_written_in_english():
    assert calculs("What is 8% of $1,000.50?", "en") == [
        "8% of $1,000.5 = $80.04 ; $1,000.5 + 8% = $1,080.54 ; $1,000.5 − 8% = $920.46"]
    assert calculs("from $100 to $80", "en") == ["from 100 to 80 : −20%"]
    assert calculs("I have 500 dollars", "en") == ["1% of 500 dollars = 5 dollars"]
    assert calculs("1,000 / 3", "en") == ["1,000 ÷ 3 = 333.33"]


@pytest.mark.parametrize("message, before, lines", [
    ("et si ça m'arrive 8 fois de suite ?", ["J'ai 500 USDT, combien je perds au plus ?"],
     ["8 pertes de 1 % de suite, chacune sur ce qui reste : 500 USDT → 461,37 USDT (−7,73 %)"]),
    ("8 pertes d'affilée, ça fait combien ?", ["merci", "avec 1 000 USDT ?", "j'ai 50 USDT"],
     ["8 pertes de 1 % de suite, chacune sur ce qui reste : 1 000 USDT → 922,74 USDT (−7,73 %)"]),
    ("si je perds 2 % 5 fois de suite sur 200 USDT", ["j'ai 500 USDT"],
     ["5 pertes de 2 % de suite, chacune sur ce qui reste : 200 USDT → 180,78 USDT (−9,61 %)"]),
    ("13 achats perdants de suite ?", [], ["13 pertes de 1 % de suite, chacune sur ce qui reste : −12,25 %"]),
    ("et avec 5 % ?", ["J'ai 500 USDT"],
     ["5 % de 500 USDT = 25 USDT ; 500 USDT + 5 % = 525 USDT ; 500 USDT − 5 % = 475 USDT"]),
    ("Le bitcoin a pris 5 % ?", ["J'ai 500 USDT"], []),                       # pas la suite de la question
    ("et si je gagne 8 fois de suite ?", ["J'ai 500 USDT"], []),              # le gain d'un achat n'est pas fixé d'avance
    ("il a acheté 8 fois ?", ["J'ai 500 USDT"], []),
])
def test_a_follow_up_takes_the_last_sum_of_the_conversation(message, before, lines):
    """Les pertes se comptent l'une après l'autre : chaque achat risque 1 %
    du capital du moment, pas du capital de départ."""
    assert calculs(message, "fr", before) == lines


def test_losses_in_a_row_are_counted_in_english_too():
    assert calculs("and 8 losses in a row?", "en", ["I have $500"]) == [
        "8 losses of 1% in a row, each on what is left: $500 → $461.37 (−7.73%)"]
    assert calculs("what about 8 consecutive losses?", "en") == ["8 losses of 1% in a row, each on what is left: −7.73%"]


def test_a_message_full_of_numbers_stays_short():
    assert len(calculs("12 x 45, 13 x 46, 14 x 47, 15 x 48, 16 x 49 et 17 x 50")) == MOST
    assert [f.value for f in figures("10 120 USDT, 2,5 % et 30 jours")] == [10120.0, 2.5, 30.0]
    assert [f.counted for f in figures("10 120 USDT, 2,5 % et 30 jours")] == [False, False, True]
