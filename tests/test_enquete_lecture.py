"""Lire une source d'une enquête (trendguard/enquete_lecture.py) : ce qui est
une phrase, ce qui renvoie à une autre, ce que l'on garde devant elle. Chaque
cas vient d'une vraie page citée à tort le 29/12/2026."""

import pytest

from trendguard.enquete import piece
from trendguard.enquete_lecture import LONG, connected, leans, lines_of, readable


def web(text, kind="web", **kw):
    return piece(kind, "web", "Un site", text, "u", **kw)


@pytest.mark.parametrize("sentence", [
    "Trend Following Bond Yields And Prices In The Eurozone And Beyond Europe.",                # un sommaire
    "Le stop suiveur protège-t-il vraiment les gains déjà acquis par un investisseur ?",        # une question
    "RSI = 100 - 100 / (1 + RS), where RS^2 = {U/D} and SMMA(U)SMMA(U+D) is the smoothed sum.",  # une formule
    "which is why the trailing stop is popular with investors who cannot watch the market.",    # un morceau de phrase
    "159 liters) of benchmark crude oil—a reference price for buyers and sellers of crude oil.",  # un autre, coupé dans sa parenthèse
    "Main article: Order (exchange), which lists every type of order used by an exchange today.",
    "You agree to buy the metal in one year from now for a price of (e.g.).",                   # sa formule est partie
    "Dans cette vidéo, je vous explique comment utiliser le RSI pour gagner en bourse.",        # une promesse
    "In particular carry trade risks carry trade risks are studied for ten currencies.",        # un texte abîmé
    # Une étude qui dit ce qu'elle fait, sans dire ce qu'elle trouve.
    "This paper examines the relationship between the price of oil and inflation in Malaysia.",
    "The primary object of this research is to inspect the link between gold and the dollar.",
    "We explain these findings by the behaviour of investors who hold bonds until they mature.",
    "We show summary statistics and t-statistics for the sample of stocks that we have used.",
    "We execute a data-science-driven technique that makes short-term forecasts of the stock market.",
    "Trop court.", "x" * (LONG + 1) + "."])
def test_what_answers_nothing_is_never_quoted(sentence):
    assert not readable(sentence)


@pytest.mark.parametrize("sentence, kind", [
    ("Le RSI est un indicateur de marché que suivent les investisseurs de la bourse.", "wikipedia"),
    ("This paper documents that carry traders are subject to crash risk in times of stress.", "etude"),      # elle dit ce qu'elle trouve
    ("In practice I use the RSI only as a filter, because it gives many false signals.", "forum"),           # un avis, pas un plan d'étude
    ("Les cours de l'or reculent après la hausse du dollar américain", "actualite"),                          # un titre n'a pas de point
])
def test_what_states_something_is_kept(sentence, kind):
    assert readable(sentence, kind)


@pytest.mark.parametrize("sentence", [
    "Cette structure vient d'une préférence naturelle des investisseurs pour les échéances courtes.",
    "Il est divisé en 100 cents.", "C'est donc le département du Trésor qui en décide.", "The arrangement created a new central bank.",
    "Destinés à des investisseurs professionnels, ils sont tenus à des ratios très souples.",
    "Si elle est négative ou nulle, les intérêts acquis sont ramenés à zéro.", "This is done to avoid the cost of proof-of-work schemes.",
    "At that time, the price of an ounce was fixed by law.", "L'accord affirme que le dollar est surévalué."])
def test_a_sentence_that_speaks_of_another_one_is_known(sentence):
    assert leans(sentence)


@pytest.mark.parametrize("sentence", [
    "Il faut distinguer le risque de marché du risque spécifique.", "Il est possible de tracer des bougies de deux minutes.",
    "It is important to know the currency of the bond.", "This paper finds that the carry trade can lose a lot.",
    "Celui qui détient une action touche un dividende.", "L'accord de Bretton Woods fixe le dollar à l'or.",
    "Le RSI est un indicateur ; il va de 0 à 100."])
def test_a_sentence_that_stands_alone_is_left_alone(sentence):
    assert not leans(sentence)


def test_a_condition_already_says_of_whom_when_the_sentence_names_its_subject():
    said = "Quand il dépasse 70, le RSI signale un marché en surachat."
    assert leans(said) and not leans(said, named=True)
    assert connected("Cependant, le RSI trompe parfois.") and connected("In addition, the RSI fails.") and not connected("Le RSI trompe.")


def test_a_sentence_keeps_before_it_the_one_it_speaks_of():
    first = "La courbe des taux monte le plus souvent avec l'échéance des emprunts."
    second = "Cette structure vient d'une préférence naturelle des investisseurs pour les échéances courtes."
    lines = lines_of(web(f"{first} {second}"))
    assert [(x.text, x.lead) for x in lines] == [(first, ""), (f"{first} {second}", first)]
    # Celle à qui elle renvoie manque, ou renvoie elle-même trop loin : elle n'est pas citée.
    assert lines_of(web(second)) == []
    far = "Elle dépend aussi du risque que chacun d'eux accepte de prendre sur un marché aussi vaste que celui des emprunts d'État."
    long = first[:-1] + ", " + "que ce soit en euros, en dollars ou en yens, " * 6 + "partout dans le monde."
    assert [x.lead for x in lines_of(web(f"{long} {second} {far}"))][:1] == [""]
    assert not any(far in x.text and first[:40] not in x.text for x in lines_of(web(f"{long} {second} {far}")))


def test_a_list_does_not_stick_to_the_sentence_that_follows():
    """« 1 minute » n'est pas une phrase : « Il est tout à fait possible… » ne
    renvoie pas à elle."""
    text = "Les unités de temps les plus courantes\n1 minute.\nIl est tout à fait possible de tracer des bougies de deux minutes sur un graphique."
    assert [x.text for x in lines_of(web(text))] == ["Il est tout à fait possible de tracer des bougies de deux minutes sur un graphique."]


def test_the_first_sentence_of_an_article_is_cut_not_lost():
    said = "La courbe des taux est la représentation graphique " + "du taux d'intérêt d'une obligation selon son échéance, " * 9 + "en finance."
    own = lines_of(web(said, own=True))
    assert len(said) > LONG and len(own) == 1 and own[0].text.endswith("…") and len(own[0].text) <= LONG
    assert lines_of(web(said)) == []                                                    # ailleurs, trop longue : une autre phrase la dira


def test_marks_and_labels_are_taken_off():
    text = ("Apple [ˈæpəl] est une entreprise américaine[3] qui vend des téléphones et des ordinateurs.\n== Voir aussi ==\n"
            "Le titre d'Apple figure parmi les plus échangés de la bourse américaine depuis vingt ans.")
    assert [x.text for x in lines_of(web(text))] == ["Apple est une entreprise américaine qui vend des téléphones et des ordinateurs."]
    for label in ("Findings ", "Abstract", "Design/methodology/approach: "):
        assert lines_of(web(f"{label}The RSI does not beat the market once trading costs are included.", "etude"))[0].text.startswith("The RSI")


def test_a_headline_is_one_sentence_and_a_video_needs_a_verb():
    title = "CAC 40 en hausse, L'Oréal, carry trade... Le journal de la Bourse du jeudi 17 décembre 2026"
    assert [x.text for x in lines_of(web(title, "actualite"))] == [title]
    # Un titre de vidéo promet une réponse : ce n'en est pas une.
    promise = "Bourse BRVM : la différence entre une action et une obligation, avec un exemple réel de la cote."
    assert lines_of(web(promise, "video")) == [] and lines_of(web("Une obligation rapporte un coupon fixé d'avance à celui qui la détient.", "video"))
