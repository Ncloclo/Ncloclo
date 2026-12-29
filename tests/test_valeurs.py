"""Les fiches et les résumés de toutes les valeurs, en français et en anglais
(trendguard/valeurs.py)."""

import re

import pytest

from tests.commun_valeurs import book, everything, row
from trendguard import acces, catalogue, savoir, valeurs
from trendguard import sections_suivi as su
from trendguard import sections_texte as tx

ENGLISH = tx.Voice("en")


def seen(*changed):
    """Tout le catalogue, avec ces lignes à la place des leurs."""
    new = {r["key"]: r for r in changed}
    return catalogue.view(book([new.get(r["key"], r) for r in everything()]))


def test_every_section_gets_the_same_card():
    """Cours, évolution, tendance, règle, accès : cinq lignes, quelle que soit la valeur."""
    for key in ("btc/usdt", "eurusd", "or", "cac40", "aapl", "tlt"):
        r = row(key)
        for v in (tx.FRENCH, ENGLISH):
            text = valeurs.card(r, v).split("\n")
            assert len(text) == 5 and valeurs.name_of(r, v) in text[0] and "{" not in "".join(text)


@pytest.mark.parametrize("key, close, french, english", (
    ("or", 3619.0, "3 619 $ l'once", "$3,619 an ounce"), ("ble", 553.25, "553,2 cents le boisseau", "553.2 cents a bushel"),
    ("fx_sek", 10.507, "1 USD = 10,507 SEK", "1 USD = 10.507 SEK"), ("cac40", 8356.0, "8 356 points", "8,356 points"),
    ("mc", 512.0, "512,0 €", "€512.0"), ("shib/usdt", 0.00000318, "0,000003180 USDT", "0.000003180 USDT"),
    ("uranium", 25.0, "25,000 $ CA la part", "C$25.000 a share")))
def test_a_price_is_written_as_it_is_said(key, close, french, english):
    r = row(key, close=close)
    assert (valeurs.price_text(r).replace(" ", " ").replace(" ", " "), valeurs.price_text(r, ENGLISH)) == (french, english)


@pytest.mark.parametrize("facts, words", (
    ({"signal": True}, "achat possible aujourd'hui"), ({"high": -0.4}, "proche d'un achat ; il lui manque 0,4 %"),
    ({"high": -12.0}, "attendre ; il lui manque 12,0 %"), ({"m90": -3.0}, "élan sur 90 séances est encore négatif (−3,0 %)"),
    ({"trend": False, "gap": -8.0}, "pas d'achat tant que sa tendance est en baisse"),
    ({"high": 1.2}, "dépassé le 23/12/2026, mais sa place est fermée depuis")))
def test_the_card_says_what_the_rule_waits_for(facts, words):
    text = valeurs.card(row("aapl", **facts))
    assert words in text and "somme minimale 30 USDT" in text


def test_a_value_nobody_can_buy_says_why_and_never_calls_to_buy():
    text = valeurs.card(row("riz", signal=True, state="sans_acces", need=None))
    assert "elle l'achèterait aujourd'hui" in text and "Pas d'achat possible : aucun accès connu" in text
    assert "achat possible aujourd'hui" not in text and " : " not in text.split("Pas d'achat possible : ")[1]
    thin = valeurs.card(row("home/usdt", high=3.0, state="peu_echangee", need=None))
    assert "trop peu échangée" in thin and "fermée" not in thin


def test_a_fixed_parity_is_never_a_purchase():
    """Franc CFA, riyal… : ni signal, ni achat, ni somme."""
    text = valeurs.card(row("fx_xof", signal=True))
    assert "Parité fixe" in text and "achat" not in text.lower() and "USDT" not in text


def test_cryptos_wait_for_bitcoin():
    assert "tant que le bitcoin reste sous" in valeurs.card(row("eth/usdt", up=False, trend=False))


def test_a_value_not_read_yet_says_so():
    empty = dict.fromkeys(("close", "day", "d1", "d7", "d30", "d365", "gap", "high", "m90", "calm", "trend"))
    assert "n'est pas encore lu" in valeurs.card(row("aapl", **empty))
    assert "ne sont pas encore lus" in valeurs.answer(catalogue.view(None), "prix de Toyota")


def test_the_question_chooses_the_answer():
    view = seen(row("tm", signal=True), row("fx_sek", high=-0.2), row("gpro", d1=56.0), row("lcid", d1=-9.0))

    def ask(question, v=tx.FRENCH):
        return valeurs.answer(view, question, v)
    assert ask("prix de Toyota").startswith("**Toyota** (action)") and "aucun ordre réel" in ask("prix de Toyota")
    assert ask("Swedish krona price", ENGLISH).startswith("**USD/SEK (Swedish krona)** (currency)")
    signals = ask("quels sont les signaux du jour ?")
    assert "- Actions : Toyota." in signals and "USD/SEK (à 0,2 %)" in signals and "- Obligations : aucun" in signals
    assert "GoPro +56,0 %" in ask("les plus fortes hausses du jour") and "Lucid −9,0 %" in ask("les plus fortes baisses")
    assert ask("les devises").startswith("**Devises** : 93 valeurs suivies")
    whole = ask("toutes les valeurs")
    assert whole.count("\n- **") == 6 and "1 signal d'achat : Toyota" in whole and "aucun signal d'achat" in whole
    assert "6 sections" not in whole and "Demandez-moi une valeur" in whole


def test_only_three_cards_are_detailed():
    text = valeurs.answer(seen(), "apple, nvidia, tesla, amazon et microsoft")
    assert text.count("- Tendance") == 3 and "les 3 premières" in text


def test_the_two_languages_say_the_same_things():
    french, english = valeurs.SAID["fr"], valeurs.SAID["en"]
    assert set(french) == set(english) and set(french["kind"]) == set(english["kind"]) == set(acces.SECTION_NAME)

    def fields(text):
        return {k: fields(t) for k, t in text.items()} if isinstance(text, dict) else set(re.findall(r"{(\w+)}", text))
    assert [k for k in french if k != "kind" and fields(french[k]) != fields(english[k])] == []
    units = {r["unit"] for r in everything() if r["section"] == "commodities"}
    assert units <= set(valeurs.UNITS)


def test_the_command_reads_the_bot_s_book(tmp_path, monkeypatch, capsys):
    path = str(tmp_path / "savoir.sqlite")
    monkeypatch.setenv("TG_SAVOIR_DB", path)
    memory = savoir.Memory(path)
    memory.put(su.KEY, book(everything()))
    memory.close()
    assert valeurs.main(["toyota", "or", "shib"]) == 0
    said = capsys.readouterr().out
    assert "Toyota (action)" in said and "Or (matière première)" in said and "SHIBA INU (SHIB) (crypto)" in said
    assert valeurs.main([]) == 0 and "Toutes les valeurs : " in capsys.readouterr().out
