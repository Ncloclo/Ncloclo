"""Rachelle et vos comptes (panel/rachelle_comptes.py) : elle dit lequel est en
service et ce qui manque avant le Live, dans les mots de la page « Comptes ».
Jamais un montant de votre compte Binance."""

import re

import pytest
from commun_rachelle import ctx

from panel import rachelle_sujets
from panel.rachelle_comptes import SAID, accounts_text, mode_said
from panel.repartiteur import plan, wanted

STEPS = [{"key": "cle", "label": "Votre compte Binance est relié", "ok": True, "todo": ""},
         {"key": "droits", "label": "La clé achète et vend, jamais ne retire", "ok": None, "todo": ""},
         {"key": "capital", "label": "Le capital du bot est fixé", "ok": False, "todo": "Écrivez la somme."},
         {"key": "porte", "label": "Le bot a fait ses preuves en Démo", "ok": False, "todo": ""},
         {"key": "verrous", "label": "Vos deux verrous sont écrits, de votre main", "ok": False, "todo": ""}]
DEMO = {"unread": "", "value": 10_120.0, "gain_pct": 1.2, "capital": 10_000.0, "since": "2026-12-01T00:00:00+00:00", "asked": 10_000.0,
        "waiting": False, "bot": {"whole": True, "value": 10_120.0, "cap": 0.0}}
LIVE = {"linked": True, "testnet": False, "cap": 0.0, "ready": False, "positions": 0, "steps": STEPS}


def told(mode="paper", demo=None, live=None):
    """Ce que le panneau dit à Rachelle (`Accounts.told`)."""
    return dict(ctx(), status=dict(ctx()["status"], mode=mode),
                comptes={"mode": mode, "demo": {**DEMO, **(demo or {})}, "live": {**LIVE, **(live or {})}})


@pytest.mark.parametrize("question, lang, topic", [
    ("Montre-moi mes comptes", "fr", "comptes"), ("Combien vaut mon compte démo ?", "fr", "comptes"),
    ("Comment passer en live ?", "fr", "comptes"), ("Quel est le capital du bot ?", "fr", "comptes"),
    ("À quoi sert le bouton Live ?", "fr", "comptes"), ("Le bot utilise-t-il de l'argent réel ?", "fr", "comptes"),
    ("Show me my accounts", "en", "comptes"), ("How do I go live?", "en", "comptes"),
    ("What is the bot capital?", "en", "comptes"),
    # Des mots proches, un autre sujet.
    ("Quand passer en réel ?", "fr", "chantiers"), ("Compte démo MetaTrader", "fr", "courtiers"),
    ("Comment créer mon compte ?", "fr", "account"),
])
def test_the_question_leads_to_the_right_answer(question, lang, topic):
    assert rachelle_sujets.local_answer(question, told(), lang)["topics"][0] == topic


@pytest.mark.parametrize("question", ["Montre-moi mes comptes", "Comment passer en live ?", "Combien vaut mon compte démo ?"])
def test_your_accounts_are_never_looked_up_on_the_web(question):
    answer = rachelle_sujets.local_answer(question, told(), "fr")
    assert wanted(question, answer, planned=plan(question, told(), answer)) == (False, "")


def test_both_languages_say_the_same_things():
    assert set(SAID["fr"]) == set(SAID["en"])
    for key, text in SAID["fr"].items():
        assert sorted(re.findall(r"{\w+}", text)) == sorted(re.findall(r"{\w+}", SAID["en"][key])), key


def test_the_demo_account_and_what_is_missing_before_live():
    said = accounts_text(told(), "fr")
    assert "Aujourd'hui : compte Démo, argent fictif" in said and "10 120 USDT fictifs, +1,2 % depuis le départ (10 000 USDT, le 01/12/2026)" in said
    assert "Capital du bot en Démo : tout le compte" in said
    assert "il reste 4 étape(s) sur 5" in said and "relier votre compte Binance" not in said           # déjà faite
    assert said.index("vérifier la clé") < said.index("fixer le capital du bot") < said.index("écrire vos deux verrous")
    english = accounts_text(told(), "en")
    assert "Demo account: 10,120 fictional USDT, +1.2% since the start" in english and "4 step(s) out of 5 remain" in english
    assert " ; " not in english


def test_what_you_entrust_and_a_trial_that_waits():
    said = accounts_text(told(demo={"bot": {"whole": False, "cap": 500.0, "value": 512.5}, "waiting": True, "asked": 20_000.0},
                              live={"cap": 250.0}), "fr")
    assert "500 USDT confiés, qui valent 512,50 USDT" in said and "nouvel essai à 20 000 USDT" in said
    assert "Capital du bot en Live : 250 USDT, jamais plus" in said


def test_in_live_she_says_real_money_and_what_the_bot_holds():
    said = accounts_text(told("live", live={"positions": 2, "cap": 250.0}), "fr")
    assert "Aujourd'hui : compte Live, argent réel" in said and "2 position(s) réelle(s)" in said and "Avant le Live" not in said
    assert mode_said("live", "en") == "Live account, real money" and mode_said("paper", "fr") == "compte Démo, argent fictif"


def test_what_your_binance_account_holds_is_never_said():
    """Même si un montant se glissait dans ce que le panneau lui donne."""
    leaked = told(live={"account": {"ok": True, "total": 4321.0, "free": 1234.0}, "bot": {"value": 987.0}})
    for lang in ("fr", "en"):
        said = accounts_text(leaked, lang)
        assert not re.search(r"4\D?321|1\D?234|987", said)
        assert ("ne l'écris jamais ici" if lang == "fr" else "never write it here") in said


def test_an_unread_state_is_said_never_zero():
    for seen in ({"unread": "La base ne se lit pas."}, {"value": None}):
        said = accounts_text(told(demo=seen), "fr")
        assert "son état ne se lit pas" in said and "0 USDT" not in said
    assert "aucun compte Binance n'est relié" in accounts_text(ctx(), "fr")                           # rien ne lui est encore parvenu
