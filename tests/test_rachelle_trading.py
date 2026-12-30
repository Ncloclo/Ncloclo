"""Rachelle et votre trading manuel (panel/rachelle_trading.py) : elle dit où en
est votre bourse fictive et ce que valent vos trades clos, dans les mots de la
page. Elle ne passe aucun ordre."""

import re

import pytest
from commun_rachelle import ctx

from panel import rachelle_sujets
from panel.rachelle_trading import SAID, trading_text
from panel.repartiteur import plan, wanted
from trendguard import manuel_bilan

ACCOUNT = {"value": 10_240.0, "gain_pct": 2.4, "capital": 10_000.0, "since": "2026-11-01T00:00:00+00:00", "bitcoin_pct": -3.1}
HELD = [{"name": "Or", "en": "Gold", "gain_pct": 3.5}, {"name": "ETH", "en": "ETH", "gain_pct": -2.1}]
STATS = {"n": 12, "won": 7, "mean_r": 0.64, "margin_r": 0.93, "verdict": "peu"}


def told(**more):
    """Ce que le panneau dit à Rachelle (`Platform.told`)."""
    return dict(ctx(), manuel={"account": ACCOUNT, "positions": HELD, "orders": 2, "enough": 30, "stats": STATS, **more})


@pytest.mark.parametrize("question, lang, topic", [
    ("Comment trader moi-même ?", "fr", "manuel"), ("Où en est mon trading manuel ?", "fr", "manuel"),
    ("Comment passer un ordre ?", "fr", "manuel"), ("Montre-moi mes ordres en attente", "fr", "manuel"),
    ("Que vaut ma bourse fictive ?", "fr", "manuel"), ("À quoi sert le bouton Trading manuel ?", "fr", "manuel"),
    ("Je veux acheter de l'or moi-même", "fr", "manuel"), ("Comment m'exercer au trading ?", "fr", "manuel"),
    ("Où est la carte de chaleur ?", "fr", "manuel"), ("Quel est mon bilan ?", "fr", "manuel"),
    ("Peut-on vendre Toyota manuellement ?", "fr", "manuel"), ("Où en est mon ordre sur l'or ?", "fr", "manuel"),
    ("How do I trade by myself?", "en", "manuel"), ("Can I buy gold manually?", "en", "manuel"),
    ("Show me my pending orders", "en", "manuel"), ("What is the manual trading button for?", "en", "manuel"),
    ("Where is the heat map?", "en", "manuel"),
    # Des mots proches, un autre sujet.
    ("C'est quoi un ordre limite ?", "fr", "ordre"), ("What is a limit order?", "en", "ordre"),
    ("Quelles sont mes positions ?", "fr", "positions"), ("Dois-je acheter de l'or ?", "fr", "advice"),
    ("Combien vaut mon compte démo ?", "fr", "comptes"), ("Qu'est-ce qu'un stop suiveur ?", "fr", "stop"),
    ("Et la bourse ?", "fr", "finance"), ("Compte démo MetaTrader", "fr", "courtiers"),
])
def test_the_question_leads_to_the_right_answer(question, lang, topic):
    assert rachelle_sujets.local_answer(question, told(), lang)["topics"][0] == topic


@pytest.mark.parametrize("question", ["Où en est mon trading manuel ?", "Montre-moi mes ordres en attente", "Je veux acheter de l'or moi-même"])
def test_your_trading_is_never_looked_up_on_the_web(question):
    answer = rachelle_sujets.local_answer(question, told(), "fr")
    assert wanted(question, answer, planned=plan(question, told(), answer)) == (False, "")


def test_both_languages_say_the_same_things():
    assert set(SAID["fr"]) == set(SAID["en"])
    for key, text in SAID["fr"].items():
        assert sorted(re.findall(r"{\w+}", text)) == sorted(re.findall(r"{\w+}", SAID["en"][key])), key


def test_the_purse_its_positions_and_its_orders():
    said = trading_text(told(), "fr")
    assert "10 240 USDT fictifs, +2,4 % depuis le départ (10 000 USDT, le 01/11/2026)" in said and "Le bitcoin conservé sur la même période : −3,1 %" in said
    assert "2 position(s) et 2 ordre(s) en attente : Or +3,5 %, ETH −2,1 %." in said
    assert "Trades clos : 12, dont 7 gagnant(s). Trop peu pour juger" in said and "au moins 30" in said
    english = trading_text(told(), "en")
    assert "10,240 fictitious USDT, +2.4% since the start (10,000 USDT, on 01/11/2026)" in english and "Gold +3.5%, ETH −2.1%" in english
    assert " ; " not in english
    many = trading_text(told(positions=[{"name": f"V{k}", "en": f"V{k}", "gain_pct": 0.0} for k in range(9)]), "fr")
    assert "9 position(s)" in many and "V5" in many and "V6" not in many and "…" in many


@pytest.mark.parametrize("verdict, stats, fr, en", [
    ("sans_stop", {}, "trop peu avec un stop pour juger", "too few of them with a stop to judge"),
    ("prouve", {"mean_r": 0.8, "margin_r": 0.3}, "+0,80 R par trade en moyenne, au-delà de la marge d'erreur (±0,30). Rien ne garantit la suite",
     "+0.80 R per trade on average, beyond the margin of error (±0.30)"),
    ("hasard", {"mean_r": 0.2, "margin_r": 0.3}, "la chance peut encore l'expliquer", "luck can still explain it"),
    ("perd", {"mean_r": -0.4, "margin_r": 0.3}, "−0,40 R par trade en moyenne : ils perdent", "−0.40 R per trade on average: they lose"),
])
def test_what_your_trades_are_worth(verdict, stats, fr, en):
    seen = told(stats={**STATS, "n": 40, "won": 18, **stats, "verdict": verdict})
    assert fr in trading_text(seen, "fr") and en in trading_text(seen, "en")


def test_every_verdict_of_the_review_has_its_sentence():
    rs = {"aucun": (0, []), "peu": (29, [1.0] * 29), "sans_stop": (40, [1.0] * 29), "prouve": (30, [1.0] * 30), "hasard": (30, [-1.0, 1.1] * 15),
          "perd": (30, [-1.0] * 30)}
    for name, (n, results) in rs.items():
        assert manuel_bilan.verdict(n, results) == name and (name == "aucun" or name in SAID["fr"])


def test_an_empty_purse_is_waiting_for_you():
    said = trading_text(told(positions=[], orders=0, stats={**STATS, "n": 0, "won": 0, "mean_r": None, "margin_r": None, "verdict": "aucun"}), "fr")
    assert "Aucun ordre pour l'instant : votre bourse de 10 000 USDT fictifs vous attend" in said and "Trades clos" not in said


def test_she_places_no_order_and_says_live_is_not_open():
    for seen in (told(), ctx()):                                                 # même si rien ne lui est encore parvenu
        said = trading_text(seen, "fr")
        assert "Aucun ordre réel ne part de cette page" in said and "c'est toujours vous qui les passez" in said
    assert "USDT" not in trading_text(ctx(), "fr")


def test_an_unread_purse_is_said_never_zero():
    lost = dict(ctx(), illisible={"manuel": "la bourse ne se lit pas"})
    said = rachelle_sujets.topic_text("manuel", lost, "fr")
    assert said.startswith("Je ne peux pas vous le dire pour l'instant") and "votre trading manuel" in said
    assert "your manual trading" in rachelle_sujets.topic_text("manuel", lost, "en")
