"""Le répartiteur du bot (panel/repartiteur.py) : une question mérite-t-elle une
enquête, et que chercher pour elle ? Ce qui part sur le web tient dans des noms
de sujets et quelques mots."""

import pytest
from commun_rachelle import ctx

from panel import rachelle_sujets
from panel.repartiteur import in_talk, plan, taught, touches, wanted
from trendguard import cursus


def answered(question, lang="fr"):
    return rachelle_sujets.local_answer(question, ctx(), lang)


def planned(question, hint=""):
    return plan(question, ctx(), answered(question, "en" if hint else "fr"), hint)


def names(question, hint=""):
    """(sujet, nature) de chaque enquête d'une question."""
    return [(t.fr, t.nature) for t in planned(question, hint).themes]


@pytest.mark.parametrize("question, why", [
    ("Qu'est-ce que le RSI ?", "w_notion"),
    ("Explique le stop suiveur du bot", "w_notion"),
    ("Que penses-tu de Solana ?", "w_asset"),
    ("Et l'or ?", "w_asset"),
    ("C'est quoi un livret A ?", "w_unknown"),
    ("Pourquoi le bot attend ?", "w_analysis"),
    ("Comment calculer la taille d'une position ?", "w_research"),                    # la méthode, pas les positions du bot
    ("Analyse approfondie de l'état du bot", "w_strong"),
    # Sa réponse est déjà exacte, ou le web n'a rien à y faire.
    ("Comment va le bot ?", ""), ("Quelles sont ses positions ?", ""), ("Le bot est-il en mode réel ou paper ?", ""),
    ("Comment va la bourse ?", ""), ("Quels sont les signaux du jour ?", ""), ("Comment me protéger du piratage ?", ""),
    ("Quel temps fait-il à Abidjan ?", ""), ("Bonjour", ""), ("Combien font 17 × 23 ?", ""),
])
def test_what_deserves_an_enquiry(question, why):
    assert wanted(question, answered(question), planned=planned(question)) == (bool(why), why)


def test_a_file_or_your_request_always_opens_one():
    for question in ("Bonjour", "Comment va le bot ?"):
        assert wanted(question, answered(question), files=["0123456789ab"]) == (True, "w_files")
        assert wanted(question, answered(question), deep=True) == (True, "w_deep")             # bouton « Approfondir »


@pytest.mark.parametrize("question, themes", [
    # Ce qu'est une chose : son sujet entier, avec ses pages vérifiées.
    ("Qu'est-ce que le RSI ?", [("Relative strength index", "notion")]),
    ("RSI", [("Relative strength index", "notion")]),
    ("Qu'est-ce que le RSI et comment il se calcule ?", [("Relative strength index", "notion")]),
    ("Et l'or ?", [("Or", "valeur")]),
    ("C'est quoi la loi de l'offre et de la demande ?", [("Offre et demande", "notion")]),
    # Autre chose sur un sujet : la question telle qu'elle est posée.
    ("Pourquoi les obligations baissent quand les taux montent ?", [("Obligation (finance)", "question")]),
    ("Quel est le meilleur moment pour acheter du café ?", [("Café", "question_valeur")]),
    # Deux sujets mis en rapport : la question, puis l'essentiel de chacun.
    ("Quelle est la différence entre le RSI et le MACD ?", [
        ("Relative strength index", "rapport"), ("Relative strength index", "apercu"), ("MACD", "apercu")]),
    ("Compare l'action Apple et l'action Microsoft", [
        ("Apple (entreprise)", "rapport_valeur"), ("Apple (entreprise)", "apercu_valeur"), ("Microsoft (entreprise)", "apercu_valeur")]),
    # Un placement de tous les jours, un moyen de payer : le programme les connaît (cursus.USUAL).
    ("C'est quoi un livret A ?", [("Livret A", "notion")]), ("C'est quoi le mobile money ?", [("Paiement mobile", "notion")]),
    # Une notion qu'il ne connaît pas : son nom, tel qu'il est écrit.
    ("C'est quoi l'indice de Gini ?", [("indice de Gini", "notion")]),
    ("C'est quoi le théorème de l'impossibilité d'Arrow ?", [("théorème de l'impossibilité d'Arrow", "notion")]),
    # Le bot et ce qui est à vous ne se cherchent jamais sur le web.
    ("Pourquoi le bot attend ?", []), ("Mon argent est-il en sécurité ?", []), ("Comment va la bourse ?", []),
])
def test_what_the_bot_looks_for(question, themes):
    assert names(question) == themes


@pytest.mark.parametrize("question, first", [
    ("Quels sont les risques du bitcoin ?", "limites"), ("Le RSI est-il fiable ?", "limites"), ("Quels sont les dangers du staking ?", "limites"),
    ("Que disent les études sur le halving ?", "preuves"), ("À quoi sert un stop suiveur ?", "usage"), ("Que penses-tu du café en ce moment ?", "actualite"),
    ("Comment lire un graphique en chandeliers ?", "comment"), ("How is the RSI calculated?", "comment"), ("Qu'est-ce que le RSI ?", ""),
])
def test_what_is_asked_of_a_subject_is_answered_first(question, first):
    """« Quels sont les risques du bitcoin ? » : tout le sujet, ses risques en
    tête."""
    (theme,) = planned(question).themes
    assert (theme.first, theme.question) == (first, "") and theme.nature in ("notion", "valeur")


def test_a_value_is_known_by_its_section_and_its_wider_page():
    """« Le pétrole » est le Brent que suit le bot, et l'article sur tout le
    marché du pétrole ; « le Brent », le sien."""
    oil, brent = planned("Et le pétrole ?").themes[0], planned("Que penses-tu du Brent ?").themes[0]
    assert (oil.fr, brent.fr) == ("Pétrole", "Brent (pétrole)") and oil.values == brent.values and dict(oil.values[0])["section"] == "commodities"
    both = planned("Compare l'action Apple et l'action Microsoft").themes[0]
    assert [dict(v)["name"] for v in both.values] == ["Apple", "Microsoft"]


@pytest.mark.parametrize("question, kept", [
    # Un mot-clé en commun ne suffit pas : ni les conseils de sécurité du panneau, ni les trades du bot.
    ("Comment se protéger de l'inflation ?", []), ("C'est quoi le carry trade ?", []), ("Comment diversifier son portefeuille ?", []),
    # Ce qu'elle sait du monde, le bot lui-même, ce qui est à vous, un sujet nommé en entier.
    ("Qu'est-ce que le RSI ?", ["rsi"]), ("Explique le stop suiveur du bot", ["stop"]), ("Comment diversifier mon portefeuille ?", ["portefeuille"]),
    ("C'est quoi le moteur de risque ?", ["moteur_risque"]),
])
def test_what_the_bot_adds_must_touch_the_question(question, kept):
    local = answered(question)
    told = local.get("shown") or local["topics"][:1]
    assert [tid for tid in told if touches(question, tid, planned(question))] == kept


def test_a_question_with_no_known_subject_goes_with_its_own_words():
    (theme,) = planned("Quel est l'impact d'un krach obligataire sur les banques régionales ?").themes
    assert theme.loose and theme.nature == "question" and "krach obligataire" in theme.fr
    (theme,) = planned("Comment calculer la taille d'une position ?").themes
    assert (theme.fr, theme.en) == ("taille position", "position sizing")                     # la table connaît tous ses mots


def test_the_words_of_a_question_are_searched_in_both_languages():
    asked, gold, dollar = planned("Pourquoi l'or monte quand le dollar baisse ?").themes
    assert asked.words == ("monte baisse", "rise fall") and asked.others == (("Dollar américain", "United States dollar"),)
    assert (gold.question, dollar.question) == ("", "") and gold.pages == ("Or d'investissement", "Gold as an investment")
    # Un appareil en anglais : ses mots sont déjà les bons.
    question = "Why does gold rise when the dollar falls?"
    asked = planned(question, question).themes[0]
    assert (asked.fr, asked.words) == ("Or", ("", "rise falls"))
    (free,) = planned("What is an order block?", "What is an order block?").themes
    assert (free.fr, free.en) == ("order block", "order block")


@pytest.mark.parametrize("question, looks", [
    ("Qu'est-ce que le RSI ?", True), ("Pourquoi l'or monte quand le dollar baisse ?", True), ("Compare le RSI et le MACD", True),
    # Une suite, un calcul, un mot en passant : le modèle local a le fil.
    ("Et l'or ?", False), ("Tu es sûre pour le RSI ?", False), ("Merci, le RSI est clair", False), ("Combien font 17 × 23 ?", False),
    ("J'aime bien le café", False), ("Bonjour", False), ("Pourquoi le bot attend ?", False),
])
def test_in_a_conversation_only_a_real_question_is_looked_up(question, looks):
    assert in_talk(question, answered(question), planned(question)) is looks


def test_a_question_that_does_not_name_its_subject_is_recognised_by_the_courses():
    asked = []

    def guess(question):
        asked.append(question)
        return cursus.called("Ordre stop")
    lost = "Comment limiter une perte si le cours chute pendant la nuit ?"
    got = plan(lost, ctx(), answered(lost), guess=guess)
    assert got.guessed and [t.fr for t in got.topics] == ["Ordre stop"]
    assert got.themes[0].fr == "Ordre stop" and got.themes[0].question == lost and got.themes[0].words[0]
    assert taught(got) is None                                       # une supposition ne s'enseigne pas
    mine = "Comment limiter ma perte si le cours chute pendant que je dors ?"
    [theme] = plan(mine, ctx(), answered(mine), guess=guess).themes
    assert theme.fr == "Ordre stop" and not theme.question and not any(theme.words)      # ce que vous dites de vous reste ici
    # Rien à deviner : le sujet est nommé, défini, ou c'est le bot ou votre compte.
    for clear in ("Le RSI est-il fiable ?", "C'est quoi un livret A ?", "Pourquoi le bot attend ?", "Quelles sont mes positions ?"):
        plan(clear, ctx(), answered(clear), guess=guess)
    assert asked == [lost, mine]
    free = plan(lost, ctx(), answered(lost), guess=lambda question: None)          # les cours ne s'accordent pas : ses propres mots
    assert free == plan(lost, ctx(), answered(lost)) and not free.topics and not free.guessed


def test_only_a_question_about_one_subject_teaches_it():
    assert taught(planned("Qu'est-ce que le RSI ?")).fr == "Relative strength index"
    assert taught(planned("Pourquoi les obligations baissent quand les taux montent ?")).fr == "Obligation (finance)"
    assert taught(planned("Quelle est la différence entre le RSI et le MACD ?")) is None
    assert taught(planned("C'est quoi l'indice de Gini ?")) is None and taught(planned("Bonjour")) is None
    assert not planned("Qu'est-ce que le RSI ?").poses() and planned("Pourquoi le RSI donne-t-il de faux signaux ?").poses()
