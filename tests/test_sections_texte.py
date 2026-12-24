"""Vos sections en phrases (sections_texte.py) et chez Rachelle, en français et
en anglais : ce que la question demande, la somme et d'où elle vient, un
montant trop petit, les mêmes chiffres dans les deux langues."""

import re
import string

import pytest

from panel import rachelle_commun as rc
from panel import rachelle_sujets as rs
from panel.demo import DemoData, DemoMarket
from trendguard import acces, devise
from trendguard import capital_minimum as cm
from trendguard import sections_texte as tx

ENGLISH = tx.Voice("en")


@pytest.fixture(scope="module")
def seen():
    return DemoData(DemoMarket()).sections()


@pytest.fixture(scope="module")
def ctx(seen):
    money = dict(devise.view("XOF", 1_000.0, 1_000.0, devise.XOF_PER_EUR / 1.16, None, 0.02, 0.0), eurusdt=1.16)
    return {"sections": seen, "status": {"mode": "paper", "state": "running", "equity": 1_000.0, "devise": money,
                                         "universe": [r["code"] for r in seen["rows"] if r["section"] == "crypto"]}}


def row(section, need, code="x", rough=None, **more):
    """Une ligne du tableau, réduite à ce que lit le calcul."""
    return dict({"key": code, "code": code, "name": code, "section": section, "kind": "fonds", "symbol": code.upper(),
                 "state": "", "need": need, "rough": rough or need}, **more)


# ---------- Lire une question ----------

@pytest.mark.parametrize("question, counts", [
    ("Quel capital pour 5 cryptos, deux devises et un indice ?", {"crypto": 5, "forex": 2, "indices": 1}),
    ("12 matières premières et 3 obligations", {"commodities": 12, "bonds": 3}),
    ("three stocks, one currency and 10 coins", {"stocks": 3, "forex": 1, "crypto": 10}),
    ("combien faut-il pour trader ?", {}), ("le CAC 40 et l'or", {})])
def test_numbers_are_read_in_a_question(question, counts):
    assert tx.counts_in(question) == counts


def test_sections_and_markets_are_read_in_a_question(seen):
    assert tx.sections_in("minimum pour les matières premières et les actions ?") == ["commodities", "stocks"]
    assert tx.sections_in("bonds or currencies") == ["forex", "bonds"] and tx.sections_in("le bitcoin") == []

    def named(question, cryptos=()):
        return [r["code"] for r in tx.markets_in(question, seen["rows"], cryptos)]
    assert set(named("BTC, l'or et Apple", ["btc"])) == {"btc", "or", "aapl"}
    assert set(named("l'euro et le yen")) == {"eurusd", "usdjpy"} and named("le CAC 40") == ["cac40"]
    assert named("Quelle est votre strategy ?") == []                 # une société, mais d'abord un mot courant


@pytest.mark.parametrize("question", [
    "Combien faut-il pour l'or ?", "Quel est le capital minimum ?", "somme minimale pour 3 actions", "il me faut combien ?",
    "Combien dois-je mettre ?", "Quel budget pour 2 devises ?", "How much do I need?", "How much money is required?",
    "What is the minimum investment?"])
def test_a_sum_is_asked(question):
    assert tx.asks_sum(question)


@pytest.mark.parametrize("question", [
    "Combien faut-il de jours avant le réel ?", "Combien de temps faut-il ?", "Combien faut-il de trades ?",
    "Combien d'argent le bot a-t-il gagné ?", "How much did the bot earn?", "Quel est mon capital ?"])
def test_a_duration_or_a_result_is_not_a_sum_asked(question):
    assert not tx.asks_sum(question)


@pytest.mark.parametrize("message, lang, found", [
    ("avec 50 000 FCFA", "fr", (50_000, "XOF")), ("1 000,50 USDT", "fr", (1_000.5, "USD")), ("20 €", "fr", (20, "EUR")),
    ("1,000 USDT", "en", (1_000, "USD")), ("1,000.50 dollars", "en", (1_000.5, "USD")), ("12,5 euros", "en", (12.5, "EUR")),
    ("1,000.50 USDT", "fr", (1_000.5, "USD")), ("rien", "fr", (0, ""))])
def test_an_amount_is_read_as_people_write_it(message, lang, found):
    assert rc.amount_asked(message, lang) == found


# ---------- La somme, et d'où elle vient ----------

def test_the_sum_is_explained():
    table = [row("crypto", 22), row("crypto", 30, "btc"), row("crypto", 40, "sol", 55), row("indices", 25, "cac")]
    text = tx.minimum_text(table, {"crypto": 9, "indices": 1})
    assert text.split("\n") == [
        "Pour 3 cryptos et 1 indice : **80 USDT** au moins aujourd'hui, 110 USDT pour tenir aussi les jours agités.",
        "- Une poche égale par section : 2 poches de 40 USDT. C'est sol, la valeur la plus exigeante, qui en fixe la taille.",
        "- Cryptos : 40 USDT pour 3 (la plus exigeante : sol).", "- Indices : 25 USDT pour 1 (cac).",
        "- Au-delà, il n'y en a pas assez (Cryptos : 9 demandées, 3 achetables)."]
    one = tx.minimum_text(table, {"indices": 1})
    assert one.startswith("Pour 1 indice : **25 USDT** au moins aujourd'hui, jours agités compris.") and "poche" not in one
    assert "Dites combien" in tx.minimum_text(table, {})


def test_a_sum_is_never_rounded_below_what_it_takes():
    assert (tx.FRENCH.usdt(21.01), tx.FRENCH.usdt(1_000.0)) == ("22 USDT", "1 000 USDT")
    assert (tx.FRENCH.held(33.33), tx.FRENCH.held(166.67)) == ("33 USDT", "167 USDT")         # un montant déjà en main
    cfa = tx.Voice("fr", 565.48, "FCFA", 0)
    assert cfa.both(21.01) == "22 USDT (≈ 11 881 FCFA)" and tx.FRENCH.both(21.01) == "22 USDT"
    assert tx.Voice("en", 0.862, "EUR", 2).both(1_200.004) == "1,201 USDT (≈ 1,034.41 EUR)"


def test_a_few_dear_markets_are_pointed_out():
    table = [row("forex", 22, "dxy"), row("forex", 23, "eurusd"), row("forex", 4_000, "usdjpy"), row("bonds", 24)]
    text = tx.minimum_text(table, {"forex": 3, "bonds": 1})
    assert "**8 000 USDT**" in text and "- Bien moins cher : 2 au lieu de 3 dans « Devises », et 48 USDT suffisent." in text
    assert "Bien moins cher" not in tx.minimum_text(table, {"forex": 2, "bonds": 1})


def test_the_sum_by_number_of_markets():
    table = [row("crypto", 22 + i, f"c{i}") for i in range(4)] + [row("bonds", 22, f"b{i}") for i in range(3)]
    text = tx.numbers_text({"rows": table, "day": "2026-12-23"}, ["crypto", "bonds"])
    assert text.split("\n") == [
        "**Somme minimale selon le nombre de valeurs** (stops du 23/12/2026) :",
        "- Cryptos : 1 : 22 USDT ; 2 : 23 USDT ; 3 : 24 USDT ; les 4 : 25 USDT.", "- Obligations : 1 à 3 : 22 USDT.",
        "- Ensemble, une poche égale par section : 1 : 44 USDT ; 2 : 46 USDT ; 3 : 48 USDT ; 4 : 50 USDT."]


def test_the_other_way_round_says_what_a_sum_can_buy():
    table = [row("crypto", 22), row("crypto", 30, "btc"), row("forex", 22, "dxy"), row("bonds", 40, "tlt")]
    three = ["crypto", "forex", "bonds"]
    assert tx.reach_text(table, 120, three).split("\n") == [
        "Avec 120 USDT, en 3 poches égales de 40 USDT :", "- Cryptos : 2 sur 2 à votre portée.",
        "- Devises : 1 sur 1 à votre portée.", "- Obligations : 1 sur 1 à votre portée."]
    less = tx.reach_text(table, 100, three)                          # trop peu pour les trois : deux, et lesquelles
    assert "C'est trop peu pour 3 sections à la fois : il faudrait 120 USDT." in less
    assert "en tient 2 au choix, en poches de 50 USDT. Valeurs achetables : cryptos 2 sur 2, devises 1 sur 1" in less
    assert "- Ce montant en tient 2, en poches de 25 USDT. Valeurs achetables : cryptos 1 sur 2, devises 1 sur 1." in (
        tx.reach_text(table, 50, three))
    assert "n'en tient qu'une. Valeurs achetables, selon celle que vous prenez : cryptos 2 sur 2" in tx.reach_text(table, 42, three)
    assert "C'est trop peu pour acheter : une seule section demande 22 USDT." in tx.reach_text(table, 10, three)
    assert "Aucune valeur" in tx.reach_text(table, 100, ["stocks"])
    assert tx.reach_text(table, 88, ["crypto"], said="50 000 FCFA").startswith("Avec 50 000 FCFA, soit 88 USDT :")


def test_what_the_sum_can_buy_is_what_the_sum_asked_for(seen):
    """Les deux questions se répondent : la somme minimale pour des nombres
    permet exactement ces nombres, un dollar de moins n'y suffit plus."""
    counts = {"crypto": 5, "indices": 3, "bonds": 2}
    total = cm.estimate(seen["rows"], counts)["total"]
    can = cm.reach(seen["rows"], total + 1e-6, list(counts))
    assert all(can[k][0] >= n for k, n in counts.items())
    less = cm.reach(seen["rows"], total - 1, list(counts))
    assert any(less[k][0] < n for k, n in counts.items())


# ---------- Rachelle ----------

ASKED = [
    ("Quelle est la somme minimale pour 5 cryptos, 2 devises et 1 indice ?", "How much for 5 cryptos, 2 currencies and 1 index?"),
    ("Combien faut-il pour l'or ?", "How much do I need for gold?"),
    ("Avec 200 USDT, que puis-je acheter ?", "With 200 USDT, what can I buy?"),
    ("Est-ce que 100 USDT suffisent pour 3 obligations ?", "Is 100 USDT enough for 3 bonds?"),
    ("Avec 50 USDT, que puis-je acheter ?", "With 50 USDT, what can I buy?"),
    ("Quel est le capital minimum ?", "What is the minimum capital?"),
    ("Quel minimum pour les devises et les actions ?", "What is the minimum for currencies and stocks?"),
    ("Où en est le portefeuille de mes sections ?", "How is the portfolio of my sections?")]


def figures(text):
    """Les nombres d'une réponse, sans la façon de les écrire ; l'exemple de
    la fin et la phrase de politesse n'en sont pas."""
    kept = [line for line in text.split("\n") if "« 5 cryptos" not in line and "“5 cryptos" not in line]
    plain = re.sub(r"(?<=\d)[ \u202f\u00a0,](?=\d{3}(?!\d))", "", "\n".join(kept))
    return re.findall(r"\d+(?:[.,]\d+)?", plain.replace(",", "."))


@pytest.mark.parametrize("french, english", ASKED)
def test_both_languages_give_the_same_figures(ctx, french, english):
    fr, en = rc.about_sections(dict(ctx, message=french), "fr"), rc.about_sections(dict(ctx, message=english), "en")
    assert figures(fr) == figures(en) and len(figures(fr)) >= 3
    for word in (" cryptos et ", "au moins", "achetables", "Portefeuille", "poche", "somme"):
        assert word not in en


def test_the_sentences_exist_in_both_languages():
    fr, en = tx.SAID["fr"], tx.SAID["en"]
    assert set(fr) == set(en) and set(en["why"]) == set(cm.WHY)

    def holes(value):
        return {name for _t, name, _s, _c in string.Formatter().parse(value) if name}
    for key, value in fr.items():
        if isinstance(value, dict):
            assert set(value) == set(en[key]), key
        elif isinstance(value, str):
            assert holes(value) == holes(en[key]), key


@pytest.mark.parametrize("question", [q for q, _en in ASKED] + [
    "Combien d'argent faut-il pour commencer ?", "Combien faut-il pour BTC, l'or et Apple ?", "minimum pour les devises ?",
    "Avec 50 000 FCFA, combien de marchés puis-je trader ?", "5 cryptos et l'or, il me faut combien ?",
    "Est-ce que 100 USDT suffisent pour 5 cryptos et 2 devises ?", "Comment choisir mes sections ?",
    "analyser et afficher la somme minimale du capital nécessaire en fonction des nombres de cryptos, devises, matières "
    "premières, indices, actions, obligations"])
def test_sums_and_sections_are_asked_to_the_sections(question):
    assert rs.match(question)[0][1] == "sections"


@pytest.mark.parametrize("question, topic", [
    ("Quel est mon capital ?", "status"), ("Faut-il acheter du bitcoin ?", "advice"), ("Combien font 200 USDT en FCFA ?", "conversion"),
    ("Avec 200 USDT, dois-je acheter du bitcoin ?", "advice"), ("Combien faut-il de jours avant le réel ?", "paper"),
    ("Que penses-tu de l'or ?", "valeurs"), ("Combien de cryptos suit le bot ?", "universe"),
    ("Est-ce que l'or est assez stable ?", "valeurs"), ("Comment choisir les cryptos du bot ?", "selection")])
def test_other_questions_keep_their_topic(question, topic):
    assert rs.match(question)[0][1] == topic


def test_an_amount_in_francs_is_converted_at_the_rate_of_the_bot(ctx):
    text = rc.about_sections(dict(ctx, message="Avec 50 000 FCFA, que puis-je acheter ?"), "fr")
    assert text.startswith("Avec 50 000 FCFA, soit 88 USDT") and re.search(r"il faudrait \d+ USDT \(≈ [\d ]+ FCFA\)", text)
    euros = rc.about_sections(dict(ctx, message="Avec 50 euros, que puis-je acheter ?"), "fr")
    assert euros.startswith("Avec 50 euros, soit 58 USDT")


def test_a_named_market_says_where_it_is_bought(ctx):
    gold = rc.about_sections(dict(ctx, message="Combien faut-il pour l'or ?"), "fr")
    assert gold.startswith("**Or (once, $)** : ") and "Où : Binance (PAXG)." in gold
    metal = rc.about_sections(dict(ctx, message="Combien faut-il pour l'aluminium ?"), "fr")
    assert "aucun accès connu" in metal and "USDT" not in metal.split("\n")[0]
    mixed = rc.about_sections(dict(ctx, message="Combien pour 5 cryptos et l'or ?"), "fr")
    assert "- Matières premières : " in mixed and "(Or (once, $))" in mixed             # l'or, pas la moins chère


def test_the_answers_promise_nothing(ctx):
    for question, _english in ASKED:
        text = rc.about_sections(dict(ctx, message=question), "fr")
        assert "argent fictif" in text or "Portefeuille fictif" in text
    whole = rc.about_sections(dict(ctx, message="Mes sections"), "fr")
    assert "n'a pas rapporté plus que les cryptos seules" in whole and "Le passé ne garantit rien" in whole


def test_before_the_first_reading(ctx):
    text = rc.about_sections({"message": "Mes sections", "sections": {}}, "fr")
    assert "pas encore lus" in text and "not read yet" in rc.about_sections({"message": "My sections"}, "en")
    lost = rs.local_answer("Mes sections", dict(ctx, sections=None, illisible={"sections": "fichier abîmé"}))["answer"]
    assert "vos sections" in lost and "fichier abîmé" in lost and "USDT" not in lost


def test_the_trial_is_told_pocket_by_pocket(seen):
    text = tx.wallet_text(seen["trial"])
    assert text.startswith("Portefeuille fictif ouvert le ") and len(text.split("\n")) == 1 + len(acces.SECTIONS)
    assert tx.trial_text(None).startswith("Aucune section ouverte") and tx.wallet_text(None, ENGLISH).startswith("No open section")
