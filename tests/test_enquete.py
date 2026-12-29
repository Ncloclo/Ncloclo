"""L'enquête (trendguard/enquete.py) : les questions que le bot se pose sur un
sujet, la phrase de chaque source qui y répond, ce qui reste sans réponse. Les
textes viennent de vraies pages, raccourcies ; aucune lecture ici."""

import pytest

from trendguard import enquete
from trendguard.enquete import Theme, inquire, piece

RSI = Theme("Relative strength index", "Relative strength index")
WIKI = """Le relative strength index (RSI) ou indice de force relative est un indicateur avancé d'analyse technique.
Il a été mis au point par l'ingénieur américain J. Welles Wilder à la fin des années 1970.
== Calcul ==
Le RSI se calcule en divisant la moyenne des hausses par la moyenne des baisses des quatorze dernières séances[3].
RSI = 100 − 100 / (1 + H/B) {\\displaystyle RSI}
== Utilisation ==
Les traders utilisent le RSI pour repérer les situations de surachat ou de survente d'une action.
== Limites ==
Dans une forte tendance, le RSI peut rester en surachat pendant des semaines, et donne alors de faux signaux.
== Voir aussi ==
Le RSI figure aussi parmi les indicateurs présentés dans l'article consacré à l'analyse technique des marchés.
"""
PAPER = "Findings This study shows that RSI rules do not outperform a buy-and-hold strategy once trading costs are included."
FORUM = "In practice I use RSI only as a filter; most traders lose money when they trade every single signal it gives."


def told(d, facet):
    return [e.text for p in d.parts if p.facet.id == facet for e in p.extracts]


def test_each_question_gets_the_sentence_that_answers_it():
    d = inquire(RSI, [piece("wikipedia", "encyclopedie", "Wikipédia (fr) : Relative strength index", WIKI[:200], "u1", full=WIKI, own=True),
                      piece("arxiv", "recherche", "arXiv : RSI rules", PAPER, "u2"),
                      piece("forum", "forums", "Is RSI useful?", FORUM, "u3")])
    assert told(d, "quoi")[0].startswith("Le relative strength index (RSI)")
    assert told(d, "comment") == ["Le RSI se calcule en divisant la moyenne des hausses par la moyenne des baisses des quatorze "
                                  "dernières séances."]                            # sans son appel de note, sans la formule
    assert "surachat ou de survente" in told(d, "usage")[0] and "faux signaux" in told(d, "limites")[0]
    assert told(d, "preuves") == [PAPER.removeprefix("Findings ")] and told(d, "terrain") == [FORUM]
    assert not any("article consacré" in e.text for p in d.parts for e in p.extracts)      # « Voir aussi » ne dit rien du sujet
    assert [s["n"] for s in d.sources] == [1, 2, 3] and d.open() == []
    # Ce qui manque encore appelle une seconde recherche, là où l'on peut trouver.
    assert {f.id for f in d.missing()} == {"comment", "usage", "limites", "preuves", "terrain"}
    assert all(set(f.where) <= {"forums", "web", "videos", "recherche", "reseaux"} for f in d.missing())


def test_a_sentence_serves_once_and_a_source_does_not_speak_alone():
    same = "The RSI is calculated from the average of gains and the average of losses over fourteen trading sessions."
    many = " ".join(f"The RSI is calculated with method number {k}, which divides one average price change by another." for k in "ABCDE")
    d = inquire(RSI, [piece("web", "web", "RSI explained", same, "a"), piece("web", "web", "RSI again", same, "b"),
                      piece("web", "web", "RSI methods", many.replace("method number", "smoothing"), "c")])
    how = told(d, "comment")
    assert how.count(same) == 1                                                    # la même phrase ailleurs ne compte pas deux fois
    assert sum("smoothing" in t for t in how) <= enquete.FROM_ONE
    assert len(inquire(RSI, [piece("web", "web", "RSI", same, "a")], limit=0).sources) == 0


def test_only_what_speaks_of_the_subject_is_kept():
    other = "The moving average is calculated with a simple formula, which adds the closing prices and divides them by their number."
    assert inquire(RSI, [piece("web", "web", "Moving average", other, "a")]).sources == []
    assert inquire(RSI, [piece("web", "web", "RSI", other, "a")]).sources               # le titre de la page le nomme
    carry = Theme("Carry trade", "Carry trade")
    toy = "The Carry-Along Trade is used by growers who work with a vacuum trade supplier in the toy market."
    assert inquire(carry, [piece("arxiv", "recherche", "A study", toy, "a")]).sources == []       # un autre sujet, presque le même nom


@pytest.mark.parametrize("sentence", [
    "Trend Following Bond Yields And Prices In The Eurozone And Beyond Europe.",                # un sommaire
    "Le stop suiveur protège-t-il vraiment les gains déjà acquis par un investisseur ?",        # une question
    "RSI = 100 - 100 / (1 + RS), where RS^2 = {U/D} and SMMA(U)SMMA(U+D) is the smoothed sum.", # une formule
    "which is why the trailing stop is popular with investors who cannot watch the market.",    # un morceau de phrase
    "Main article: Order (exchange), which lists every type of order used by an exchange today.",
    "You agree to buy the metal in one year from now for a price of (e.g.).", "Trop court.", "x" * 500 + "."])
def test_what_is_not_a_sentence_is_never_quoted(sentence):
    assert not enquete.readable(sentence)


def test_initials_name_a_subject_only_in_a_text_about_markets_that_does_not_spell_them_otherwise():
    fund = Theme("Fonds négocié en bourse", "Exchange-traded fund")
    says = "Un ETF est un fonds coté qui permet de détenir un indice entier avec un seul achat en bourse."
    assert told(inquire(fund, [piece("web", "web", "Débuter", says, "a")]), "quoi") == [says]
    for elsewhere in ("The RSI is measured with a questionnaire that nurses fill in at the hospital every single week.",
                      "Repetitive strain injury (RSI) is a risk that traders share with everyone who types on a keyboard all day.",
                      "RSI (repetitive strain injury) is measured by the hours that traders spend in front of a screen each day."):
        assert inquire(RSI, [piece("web", "web", "RSI", elsewhere, "a")]).sources == []
    spelt = "The relative-strength index (RSI) is measured from closing prices, and traders use it with great care."
    assert inquire(RSI, [piece("web", "web", "Blog", f"{spelt} The RSI is measured from fourteen sessions as a default formula.", "a")]).sources


def test_a_sentence_that_leans_on_the_one_before_keeps_it():
    text = "Le halving divise la récompense des mineurs de bitcoin par deux. Il revient environ tous les quatre ans depuis 2012."
    lines = enquete.lines_of(piece("web", "web", "Halving", text))
    assert lines[1].text == text and lines[0].text.endswith("par deux.")


def test_a_followed_value_is_studied_for_what_moves_its_price():
    gold = Theme("Or (métal)", "Gold", "macro", "valeur")
    text = ("L'or est un métal précieux que l'on fond en lingots depuis l'Antiquité.\n== Propriétés ==\n"
            "L'or fond à 1 064 degrés, et sa densité dépasse de beaucoup celle du plomb ordinaire.\n== Cours ==\n"
            "Le cours de l'or monte souvent quand le dollar baisse et quand l'inflation inquiète les marchés.\n")
    d = inquire(gold, [piece("wikipedia", "encyclopedie", "Wikipédia (fr) : Or", text, "u", full=text, own=True)])
    assert told(d, "moteurs") == ["Le cours de l'or monte souvent quand le dollar baisse et quand l'inflation inquiète les marchés."]
    assert not any("1 064" in e.text for p in d.parts for e in p.extracts)              # le métal n'est pas le marché
    assert "Or : que se passe-t-il en ce moment ?" in d.open()


def test_a_question_is_asked_as_it_was_written():
    t = Theme("Halving", "Bitcoin halving", "crypto", "question", "Pourquoi le halving fait-il parfois monter le bitcoin ?")
    d = inquire(t, [piece("web", "web", "Halving", "Le halving fait parfois monter le bitcoin parce que l'offre nouvelle diminue de "
                                                   "moitié alors que la demande reste la même.", "u")])
    assert d.parts[0].facet.id == "reponse" and "parce que l'offre" in told(d, "reponse")[0]
    assert enquete.asked(d.parts[0].facet, t) == t.question and enquete.asked(d.parts[2].facet, t, "en") == "How it works"
    assert d.open() == [] and inquire(t, []).open() == [t.question]        # ses autres questions ne sont là que pour aider


def test_a_question_about_two_subjects_is_answered_by_what_speaks_of_both():
    """« La différence entre le RSI et le MACD » : dire ce qu'est le RSI n'y
    répond pas ; l'aperçu de chaque sujet, lui, ne laisse rien d'ouvert."""
    t = RSI._replace(nature="question", question="Quelle est la différence entre le RSI et le MACD ?", others=(("MACD", "MACD"),), words=("", ""))
    assert t.names() == ("Relative strength index", "MACD") and "MACD" in t.asking() and RSI.asking() == RSI.fr
    both = "The difference between the RSI and the MACD is simple, because the RSI has two bounds while the MACD has none on the market."
    alone = "The RSI is a market indicator that measures the strength of recent price moves over fourteen trading sessions."
    d = inquire(t, [piece("forum", "forums", "RSI or MACD", both, "a"), piece("web", "web", "RSI", alone, "b")])
    assert told(d, "reponse") == [both] and d.open() == []
    look = inquire(RSI._replace(nature="apercu"), [])
    assert {p.facet.id for p in look.parts} == {"quoi", "comment", "limites"} and look.open() == []


def test_free_words_count_even_far_from_each_other():
    """Une question sans sujet connu se cherche avec ses mots ; un nom, lui, ne
    se coupe pas (« carry along trade » n'est pas le « carry trade »)."""
    text = "Un bon trader suit une longue formation avant de le devenir, parce que la bourse punit les débutants pressés."
    free = Theme("devenir trader", nature="question", question="Comment devenir un bon trader en bourse ?", loose=True)
    page = piece("web", "web", "Se former", text, "a")
    assert told(inquire(free, [page]), "reponse") == [text] and inquire(free._replace(loose=False), [page]).sources == []


def test_a_headline_answers_what_is_happening():
    """Un titre de presse n'a pas de point final : aucun n'était cité (29/12/2026)."""
    news = [piece("actualite", "google", f"{x} (Le Journal)", x, f"u{k}") for k, x in enumerate((
        "Le cours de l'or recule après la hausse du dollar américain", "L'or, une valeur refuge…"))]
    d = inquire(Theme("Or", "Gold", nature="valeur"), news)
    assert told(d, "actualite") == ["Le cours de l'or recule après la hausse du dollar américain"]
    assert not enquete.Named(("Or",), "x").within("Le blé monte ; or, le cours du maïs baisse.")    # la conjonction


def test_what_the_bot_already_knows_joins_what_it_reads():
    """Un cours redevient un dossier : ses phrases gardent leur question, une
    page relue ne compte qu'une fois, et une question posée reprend celles qui
    ont ses mots."""
    known = inquire(RSI, [piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI", WIKI, "u1", full=WIKI, own=True)])
    again = piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI", WIKI, "u1", full=WIKI, own=True)
    new = piece("forum", "forums", "RSI", "En pratique, j'utilise le RSI avec la tendance du marché, jamais tout seul.", "u2")
    d = inquire(RSI, [again, new], known=known)
    assert [s["url"] for s in d.sources] == ["u1", "u2"] and [s["n"] for s in d.sources] == [1, 2]
    said = [e.text for p in d.parts for e in p.extracts]
    assert len(said) == len(set(said)) and told(d, "quoi") == told(known, "quoi")
    alone = inquire(RSI._replace(nature="question", question="Sur combien de périodes le RSI se calcule-t-il ?"), [], known=known)
    assert "quatorze dernières séances" in told(alone, "reponse")[0]


def test_what_an_ai_reads_is_numbered_cut_and_without_your_documents():
    mine = piece("document", "documents", "Mes notes", "Selon moi le RSI est un indicateur de bourse que je règle sur sept séances.", private=True)
    d = inquire(RSI, [piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI", WIKI, "u1", full=WIKI, own=True), mine])
    part = d.parts[0]
    assert any(e.source is mine for e in part.extracts)
    said = enquete.brief(part, RSI)
    assert said.startswith("QUESTION : Relative strength index : qu'est-ce que c'est ?") and "[1]" in said and "sept séances" in said
    assert "sept séances" not in enquete.brief(part, RSI, private=False)
    assert len(enquete.brief(part, RSI, width=120)) < 300
