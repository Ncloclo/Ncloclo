"""Rachelle et toutes les valeurs : elle parle de Toyota, de l'or ou de la
couronne suédoise comme du bitcoin (panel/rachelle_sujets.py,
trendguard/valeurs.py), sans prendre un autre sujet pour une valeur."""

import pytest

from panel import rachelle_commun, rachelle_en, rachelle_fr, rachelle_sujets, repartiteur
from tests.commun_valeurs import book, everything, row
from trendguard import catalogue, valeurs, valeurs_noms, verificateur


@pytest.fixture(scope="module")
def ctx():
    """Les 21 cryptos du bot et tout le catalogue, cours lus ; Toyota en signal, Sonatel à la BRVM."""
    changed = {r["key"]: r for r in (row("tm", signal=True), row("fx_sek", close=10.507, high=-0.4), row("or", close=4_295.0))}
    sonatel = dict(row("aapl"), key="brvm_snts", code="brvm_snts", name="Sonatel Sénégal", full="Sonatel Sénégal", unit="FCFA",
                   symbol="SNTS", state="sgi", need=None, close=28_500.0, trend=None, gap=None, high=None, kind="")
    seen = catalogue.view(book([changed.get(r["key"], r) for r in everything()]), None, [sonatel])
    universe = [a.upper() for a in rachelle_commun._own_cryptos(None)[:21]]
    return {"status": {"universe": universe, "state": "running", "mode": "paper"}, "valeurs": seen, "assets": [
        {"asset": a.lower(), "price": 10.0} for a in universe], "analyste": {}, "news": {"items": []}}


FRENCH = {
    "Prix de Toyota": "valeurs", "Combien vaut l'action Apple ?": "valeurs", "cours de la couronne suédoise": "valeurs",
    "Et le yen ?": "valeurs", "Que penses-tu de l'or ?": "valeurs", "SHIB monte ?": "valeurs", "Comment va Sonatel ?": "valeurs",
    "Quels sont les signaux du jour ?": "valeurs", "Comment vont les devises ?": "valeurs", "Quelles actions acheter ?": "valeurs",
    "Les plus fortes hausses du jour": "valeurs", "Montre-moi toutes les valeurs": "valeurs", "tendance du CAC 40": "valeurs",
    "Pourquoi le bot n'achète pas Toyota ?": "valeurs", "analyse de Nvidia": "valeurs", "Que valent les obligations ?": "valeurs",
    "Prix du bitcoin": "asset", "Que penses-tu de Solana ?": "valeurs", "Quelles cryptos suit le bot ?": "universe",
    "Dois-je acheter Nvidia ?": "advice", "Dois-je acheter de l'or ?": "advice", "Dois-je acheter du bitcoin ?": "advice",
    "Mets une alerte sur l'or": "alerts", "Combien font 100 dollars en euros ?": "conversion",
    "Combien font 50 000 FCFA en euros ?": "conversion", "Combien faut-il pour acheter Toyota ?": "sections",
    "Quelle somme minimale pour l'or et 2 cryptos ?": "sections", "Comment acheter des actions américaines ?": "bourses",
    "Comment investir depuis la Côte d'Ivoire ?": "bourses", "Je veux payer avec Orange Money": "paiements",
    "Comment payer avec Visa ?": "paiements", "Et la bourse ?": "finance", "Comment va le marché crypto ?": "crypto_market",
    "Comment va le bot ?": "status", "Le rapport de cette nuit": "report", "Quels sont mes objectifs ?": "objectives",
    "Quel est le total de mes positions ?": "positions", "Et le CAC 40 ?": "valeurs", "le pétrole": "valeurs",
    "Où est-ce qu'on achète de l'or ?": "advice", "Que me conseilles-tu ?": "advice", "Quel est le meilleur investissement ?": "advice",
    "Où acheter des actions ?": "bourses", "Dois-je vendre mon or ?": "advice"}
ENGLISH = {
    "Toyota price": "valeurs", "price of the Swedish krona": "valeurs", "What about gold?": "valeurs", "buy signals of the day": "valeurs",
    "How are currencies doing?": "valeurs", "Why doesn't the bot buy Toyota?": "valeurs", "top gainers today": "valeurs",
    "Should I buy Nvidia?": "advice", "Convert 100 dollars to euros": "conversion", "bitcoin price": "asset",
    "How do I buy bitcoin?": "advice", "Where can I buy gold?": "advice", "How do I pay in my country?": "paiements", "How is the crypto market doing?": "crypto_market", "Is the bot running?": "status"}


@pytest.mark.parametrize("question, topic, lang", [*((q, t, "fr") for q, t in FRENCH.items()), *((q, t, "en") for q, t in ENGLISH.items())])
def test_each_question_goes_to_its_topic(ctx, question, topic, lang):
    assert rachelle_sujets.match(question, lang, ctx)[0][1] == topic


@pytest.mark.parametrize("lang", ("fr", "en"))
def test_her_own_suggestions_are_all_understood(ctx, lang):
    for question in (rachelle_fr if lang == "fr" else rachelle_en).SUGGESTIONS:
        assert rachelle_sujets.match(question, lang, ctx), question


def answer(ctx, question, lang="fr"):
    return rachelle_sujets.local_answer(question, ctx, lang)


def test_a_share_gets_the_same_card_as_a_crypto(ctx):
    r = answer(ctx, "Prix de Toyota")
    assert "**Toyota** (action)" in r["answer"] and "achat possible aujourd'hui" in r["answer"] and r["named"] == ["tm"]
    assert r["actions"] == [{"label": "Toutes les valeurs", "href": "#values"}] and "aucun ordre réel" in r["answer"]
    assert "**USD/SEK (Swedish krona)** (currency)" in answer(ctx, "price of the Swedish krona", "en")["answer"]
    assert "28 500" in answer(ctx, "cours de Sonatel")["answer"] and "SGI" in answer(ctx, "cours de Sonatel")["answer"]


def test_a_crypto_the_bot_does_not_buy_has_its_card_too(ctx):
    """24/12/2026 : seules les cryptos achetées par le bot avaient une réponse ; 388 sont suivies."""
    for question, name in (("Prix de SHIB", "SHIBA INU"), ("Que penses-tu de Solana ?", "Solana"), ("cours de TURBO", "Turbo")):
        assert name in answer(ctx, question)["answer"], question
    assert answer(ctx, "Prix du bitcoin")["shown"] == ["asset"]                          # les siennes gardent leur fiche détaillée
    both = answer(ctx, "Prix du bitcoin et de Toyota")["answer"]
    assert "Bitcoin (BTC)" in both and "**Toyota**" in both


def test_an_advice_is_never_given_but_the_facts_follow(ctx):
    r = answer(ctx, "Dois-je acheter Nvidia ?")
    assert r["shown"] == ["advice", "valeurs"] and "NVIDIA" in r["answer"].upper()


BEAR = {"anticipation": {"ready": True, "advice": ["Marché baissier : aucun achat tant que BTC reste sous 69 977 $."]}}


@pytest.mark.parametrize("question, first, where", (
    ("Où acheter de l'or ?", "**Or** (matière première)", "Binance (PAXG)"),
    ("Comment acheter de l'argent métal ?", "**Argent** (matière première)", "SLV"),
    ("Où acheter Toyota ?", "**Toyota** (action)", "action TM, cotée à New York"),
    ("Où acheter des obligations ?", "**Obligations** :", "fonds cotés à New York, chez un courtier (TLT"),
    ("Comment investir dans les indices ?", "**Indices** :", "SPY"),
    ("Où acheter des devises ?", "**Devises** :", "marché des changes, par lots de 0,01"),
    ("Comment acheter du bitcoin ?", "**Bitcoin (BTC)** (crypto)", "Binance (BTC)")))
def test_where_to_buy_comes_first_for_every_section(ctx, question, first, where):
    """29/12/2026 : « Où acheter de l'or ? » s'ouvrait sur les cryptos et la moyenne du bitcoin."""
    lines = answer({**ctx, **BEAR}, question)["answer"].split("\n")
    assert lines[1].startswith(first) and lines[2].startswith("- Où l") and where in lines[2]
    assert ("BTC" in "\n".join(lines)) == ("bitcoin" in question)


def test_the_bot_s_cryptos_are_told_only_to_who_asks_about_them(ctx):
    seen = {**ctx, **BEAR}
    for question in ("Dois-je acheter de l'or ?", "Dois-je acheter Nvidia ?", "Dois-je vendre mes obligations ?", "Faut-il acheter des devises ?"):
        text = answer(seen, question)["answer"]
        assert "69 977" not in text and "crypto" not in text.lower(), question
    for question in ("Dois-je acheter du bitcoin ?", "Que dois-je acheter ?", "Quelle crypto acheter ?", "Dois-je vendre ?"):
        assert "69 977" in answer(seen, question)["answer"], question


@pytest.mark.parametrize("question", ("Que dois-je acheter ?", "Que me conseilles-tu ?", "Quel est le meilleur investissement ?",
                                      "Dans quoi investir ?", "Est-ce le moment d'acheter ?"))
def test_an_open_advice_shows_the_six_sections(ctx, question):
    r = answer(ctx, question)
    assert "Je ne peux pas décider à votre place" in r["answer"] and r["shown"] == ["advice", "valeurs"]
    for section in ("Cryptos", "Devises", "Matières premières", "Indices", "Actions", "Obligations"):
        assert f"- {section} : " in r["answer"], section
    assert "- Actions : Toyota" in r["answer"] and r["actions"] == [{"label": "Toutes les valeurs", "href": "#values"}]


def test_selling_what_one_owns(ctx):
    """29/12/2026 : « mon or » répondait sur la crypto Monad (MON)."""
    text = answer(ctx, "Dois-je vendre mon or ?")["answer"]
    assert "**Or** (matière première)" in text and "Monad" not in text and "elle vend quand la clôture passe sous son stop" in text
    assert "Pour vendre, cette règle" not in answer(ctx, "Dois-je acheter de l'or ?")["answer"]


def test_the_same_in_english(ctx):
    r = answer(ctx, "Should I buy bonds?", "en")["answer"]
    assert "I can't decide for you" in r and "**Bonds**" in r and "funds listed in New York, through a broker (TLT" in r
    assert answer(ctx, "Where can I buy gold?", "en")["answer"].split("\n")[2].startswith("- Where to buy it: Binance (PAXG)")
    assert "- Stocks: Toyota" in answer(ctx, "What should I buy?", "en")["answer"]


def test_gold_shows_its_card_then_the_analyst(ctx):
    r = answer(ctx, "Que penses-tu de l'or ?")
    assert r["shown"] == ["valeurs", "analyste"] and "4 295 $ l'once" in r["answer"].replace(" ", " ").replace(" ", " ")
    assert [a["href"] for a in r["actions"]] == ["#values", "#analyst"]


def test_without_any_reading_she_says_so(ctx):
    blind = {k: v for k, v in ctx.items() if k != "valeurs"}
    waiting = answer(blind, "Prix de Toyota")["answer"]
    assert "ne sont pas encore lus" in waiting and "**Marchés financiers" in waiting       # en attendant, les cours des actualités
    broken = dict(blind, illisible={"valeurs": "base abîmée"})
    assert "cours de toutes les valeurs" in answer(broken, "Prix de Toyota")["answer"]
    assert "prices of all assets" in answer(broken, "Toyota price", "en")["answer"]


@pytest.mark.parametrize("lang, question, equal, values", (
    ("fr", "Quel est l'objectif du bot ?", "au même titre", "valeurs"),
    ("en", "What is the bot's goal?", "on an equal footing", "assets")))
def test_the_goal_is_not_only_about_cryptos(ctx, lang, question, equal, values):
    text = answer(ctx, question, lang)["answer"]
    assert equal in text and f"{len(ctx['valeurs']['rows'])} {values}" in text and "Binance" in text
    trial = {"capital": 300.0, "start": "2026-12-24", "until": "", "sections": ["crypto", "forex"], "equity": 300.0, "positions": []}
    status = answer(dict(ctx, sections={"trial": trial}), "Comment va le bot ?" if lang == "fr" else "Is the bot running?", lang)["answer"]
    assert "300 USDT" in status and "24/12/2026" in status


def test_a_named_value_is_deepened_and_a_section_is_a_fact(ctx):
    def w(question):
        return repartiteur.wanted(question, answer(ctx, question))
    assert w("Que penses-tu de Toyota ?") == (True, "w_asset") and w("Prix de SHIB") == (True, "w_asset")
    assert w("Quels sont les signaux du jour ?") == (False, "") and w("Comment vont les devises ?") == (False, "")


@pytest.mark.parametrize("sentence, reason", (
    ("Toyota va monter demain.", "forecast"), ("Le prix de l'or devrait grimper.", "forecast"),
    ("La couronne suédoise va baisser.", "forecast"), ("Personne ne sait si Toyota va monter.", ""),
    ("Toyota est un constructeur automobile japonais.", ""), ("Le nombre de clients de la banque va augmenter.", "")))
def test_no_price_forecast_on_any_value(sentence, reason):
    assert verificateur.problem(sentence, [], ())[0] == reason


@pytest.mark.parametrize("key, french, english", (
    ("tm", "Toyota (entreprise)", "Toyota (company)"), ("or", "Or (matière première)", "Gold (commodity)"),
    ("fx_sek", "couronne suédoise", "Swedish krona"), ("eurusd", "Euro", "Euro"), ("tlt", "Obligation (finance)", "Bond (finance)"),
    ("cac40", "CAC 40 (indice boursier)", "CAC 40 (stock index)"), ("shib/usdt", "SHIBA INU (cryptomonnaie)", "SHIBA INU (cryptocurrency)")))
def test_the_web_is_asked_about_the_value_itself(key, french, english):
    assert valeurs_noms.article(row(key)) == (french, english)


def test_every_value_is_known_by_name_before_any_reading():
    rows = valeurs.unread()
    assert len({r["key"] for r in rows}) == len(rows) > 500
    assert [r["code"] for r in valeurs_noms.find("Toyota, l'or et Solana", rows)] == ["tm", "or", "sol"]
