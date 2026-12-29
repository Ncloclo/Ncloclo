"""Ranger une phrase à la bonne question (trendguard/enquete.py), ou l'écarter.
Chaque cas est une faute relevée le 29/12/2026 en relisant vingt réponses
faites de vraies pages : la phrase, d'où elle vient, et où elle doit aller."""

import pytest

from trendguard import enquete
from trendguard.enquete import Theme, choose, inquire, piece, rank


def value(section, name, symbol, full=""):
    """Une valeur suivie, telle que le programme la connaît (cursus.known_as)."""
    return (("key", f"{section}:{symbol}"), ("code", symbol), ("section", section), ("name", name), ("full", full or name), ("symbol", symbol))


STAKING = Theme("Staking (cryptomonnaie)", "Staking (cryptocurrency)", "crypto", pages=("~Preuve d'enjeu", "~Proof of stake"))
STOP = Theme("Ordre stop", "Stop-loss order", pages=("~Ordre de bourse", "~Order (exchange)"))
APPLE = Theme("Apple (entreprise)", "Apple Inc.", "", "valeur", values=(value("stocks", "Apple", "AAPL", "Apple Inc."),))
COFFEE = Theme("Café", "Coffee", "macro", "valeur", values=(value("commodities", "Café", "KC=F", "Café arabica"),))
BITCOIN = Theme("Bitcoin", "Bitcoin", "crypto", "valeur", values=(value("crypto", "Bitcoin", "BTCUSDT"),))
DOLLAR = Theme("Dollar américain", "United States dollar", "macro", "valeur", values=(value("forex", "Dollar américain", "DX-Y.NYB"),))
INFLATION = Theme("Inflation", "Inflation")
FORUM, WIKI, STUDY, VIDEO = "forum", "wikipedia", "etude", "video"


def placed(theme, *pieces, **kw):
    """(question, phrase) de tout ce qui répond."""
    return [(p.facet.id, e.text) for p in inquire(theme, list(pieces), **kw).parts for e in p.extracts]


@pytest.mark.parametrize("theme, kind, title, text, facet", [
    # Le même mot, un autre sens.
    (STAKING, FORUM, "Tell HN: my startup", "People who are staking their reputations on these numbers should think twice; in practice I "
                                            "would never do it.", ""),
    (STAKING, FORUM, "Is staking worth it?", "In practice I use staking to earn rewards on tokens, but the crypto market can fall faster "
                                             "than the yield.", "terrain"),
    (APPLE, STUDY, "Demand in the apple market", "We find that the price of the apple crop falls when the harvest is late in the season.", ""),
    (APPLE, STUDY, "Apple stock returns", "We find that Apple stock returns are higher in the weeks after a product launch.", "preuves"),
    (APPLE, WIKI, "Apple", "Apple Plans est une application de cartographie que propose Apple sur ses appareils mobiles.", ""),
    # Un ordre « stop-loss » n'est ni une perte ni un risque ; il en limite un.
    (STOP, "web", "Stop-loss order", "A stop-loss order is placed with a broker, and it turns into a market order at the stop price.", ""),
    # La vidéo d'une valeur dit surtout où ira son cours.
    (BITCOIN, VIDEO, "Bitcoin : où va le cours ?", "Le bitcoin monte et peut atteindre un nouveau record, un signal que les traders "
                                                  "utilisent pour acheter.", ""),
    # Un cours qui « devrait » : aucune prévision n'est répétée.
    (BITCOIN, "web", "Bitcoin", "Le cours du bitcoin devrait continuer à monter grâce à la demande des investisseurs.", ""),
])
def test_a_sentence_goes_where_it_answers_or_nowhere(theme, kind, title, text, facet):
    assert placed(theme, piece(kind, "x", title, text, "u")) == ([(facet, text)] if facet else [])


@pytest.mark.parametrize("theme, head, text, facet", [
    (BITCOIN, "Blocs", "La taille d'un bloc de Bitcoin a une limite fixée à un mégaoctet dans le protocole d'origine.", ""),
    (BITCOIN, "Volatilité", "Le cours du bitcoin est très volatil, et un investisseur risque d'y perdre toute sa mise.", "limites"),
    (COFFEE, "Introduction en Europe", "Le café arrive à Venise au début du XVIIe siècle, apporté par des marchands venus d'Orient.", ""),
    (COFFEE, "Étymologie", "Café est un des rares termes universels, présent dans pratiquement toutes les langues.", ""),
    (COFFEE, "Marché", "Un café contient plus ou moins de caféine selon la variété, la récolte et la torréfaction.", ""),
    (COFFEE, "Marché", "Le prix du café monte quand le gel détruit une partie de la récolte au Brésil.", "moteurs"),
    (DOLLAR, "Pièces", "Le dollar américain est divisé en cent cents, que frappe la monnaie des États-Unis.", ""),
])
def test_a_section_of_an_article_answers_only_what_its_sentence_says(theme, head, text, facet):
    page = piece(WIKI, "encyclopedie", theme.fr, f"Rien ici.\n== {head} ==\n{text}", "u", own=True)
    assert placed(theme, page) == ([(facet, text)] if facet else [])


def test_what_a_thing_is_for_is_not_asked_of_everything():
    """« À quoi sert Apple ? », « À quoi sert l'inflation ? » : des questions
    sans réponse, dont le bot remplissait la case."""
    def asked(theme):
        return [f.id for f in enquete.facets_of(theme, [])]
    assert "usage" in asked(STAKING) and "usage" in asked(COFFEE)
    assert not any("usage" in asked(t) for t in (APPLE, DOLLAR, INFLATION))
    # Celle que l'on pose passe d'abord.
    assert asked(BITCOIN._replace(first="limites"))[0] == "limites"
    # L'actualité d'une notion ne s'ajoute que si des titres en parlent : un cours n'en lit aucun.
    assert "actualite" not in asked(STAKING)
    assert [f.id for f in enquete.facets_of(STAKING, [piece("actualite", "google", "x", "x")])][-1] == "actualite"


def test_a_name_that_means_something_else_is_known_by_the_encyclopedia():
    """« Stop‐loss order » est aussi un ordre entre des variables aléatoires,
    pour les actuaires."""
    page = piece(WIKI, "encyclopedie", "Order (exchange)",
                 "An order is an instruction to buy or sell on a trading venue such as a stock market or a cryptocurrency exchange. A stop-loss "
                 "order is an order to sell a stock once its price reaches a specified level, known as the stop price. It limits the loss of an "
                 "investor who holds the security when the market falls.", "u1", wide=True)
    actuary = piece(STUDY, "recherche", "Convex and stop-loss order",
                    "We show that the stop-loss order of two random variables is preserved by the convolution of claims that insurers add up.", "u2")
    trader = piece(STUDY, "recherche", "Stop-loss orders and price cascades",
                   "We find that stop-loss orders contribute to price cascades when the market falls, because traders sell at the same price.", "u3")
    assert [t for f, t in placed(STOP, page, actuary, trader) if f == "preuves"] == [trader["text"]]
    assert ("preuves", actuary["text"]) in placed(STOP, actuary)                        # sans l'encyclopédie, rien ne le dit


def test_a_wider_article_explains_its_subject_in_its_first_sentences():
    """« Preuve d'enjeu » explique le staking sans le nommer ; plus bas, elle
    parle d'autre chose."""
    page = piece(WIKI, "encyclopedie", "Preuve d'enjeu",
                 "La preuve d'enjeu est une méthode par laquelle une chaîne de blocs atteint un consensus. Le validateur est choisi au hasard, et "
                 "le calcul repose sur la part de jetons qu'il a bloquée.\n== Peercoin ==\nPeercoin est une cryptomonnaie qui permet de "
                 "l'utiliser depuis 2012.", "u", wide=True)
    got = dict(placed(STAKING, page))
    assert set(got) == {"quoi", "comment"} and "part de jetons" in got["comment"] and not any("Peercoin" in t for t in got.values())


# ---------- Une question posée ----------

def asks(fr, en, question, words, others=(), nature="question", **kw):
    return Theme(fr, en, "macro", nature, question, others=others, words=words, **kw)


def test_a_question_that_compares_wants_what_differs():
    """« L'action et l'obligation sont deux titres » ne dit pas ce qui les
    distingue ; deux cours « corrélés » non plus."""
    t = asks("Action (finance)", "Stock", "Quelle est la différence entre une action et une obligation ?", ("", ""),
             (("Obligation (finance)", "Bond (finance)"),), "rapport")
    said = "Le risque d'une obligation est plus faible que celui d'une action, car ses détenteurs sont remboursés les premiers en bourse."
    same = "Une action et une obligation sont deux titres que l'on achète en bourse, et leurs cours sont corrélés."
    assert placed(t, piece("web", "web", "Bourse", f"{said} {same}", "u")) == [("reponse", said)]


def test_the_way_a_price_moves_must_be_the_one_asked():
    """Ce qui a fait monter le yen n'explique pas sa baisse ; mais « l'or monte
    quand le dollar baisse » répond aussi à la question inverse."""
    yen = asks("Yen", "Japanese yen", "Pourquoi le yen baisse face au dollar ?", ("baisse", "falls"), (("Dollar américain", "United States dollar"),),
               "rapport")
    fall = "The gap between interest rates led to a weak yen against the United States dollar on the currency market."
    rise = "The Plaza Accord led to a rapid rise in the value of the Japanese yen against the United States dollar."
    got = rank(yen, [piece("web", "web", "Yen", f"{rise} {fall}", "u")])["reponse"]
    assert max(got, key=lambda e: e.score).text == fall
    gold = asks("Or", "Gold", "Pourquoi l'or monte quand le dollar baisse ?", ("monte baisse", "rise fall"), (("Dollar américain", "US dollar"),), "rapport")
    mirror = "Quand le dollar américain monte, l'or coûte plus cher hors des États-Unis : moins d'acheteurs, et son prix baisse."
    assert placed(gold, piece("web", "web", "L'or", mirror, "u")) == [("reponse", mirror)]


def test_a_word_is_taken_up_whole_not_by_its_first_letters():
    """« Protéger » n'est pas « protests » : une dépêche tunisienne répondait
    à « Comment se protéger de l'inflation ? »."""
    t = asks("Inflation", "Inflation", "Comment se protéger de l'inflation ?", ("protéger", "protect"))
    assert placed(t, piece("web", "web", "Inflation", "The president blamed inflation for the protests that shook the market.", "u")) == []
    good = "Un placement indexé protège l'épargne de l'inflation, car son taux monte avec les prix."
    assert placed(t, piece("web", "web", "Inflation", good, "u")) == [("reponse", good)]


# ---------- Rien n'est dit deux fois ----------

def test_a_sentence_already_read_is_not_said_again():
    first = "Une obligation est une créance sur son émetteur, représentative d'une dette de long terme."
    second = "Cette dette est émise dans une devise précise et donne droit à un intérêt fixe ou variable."
    bond = Theme("Obligation (finance)", "Bond (finance)", "macro")
    d = inquire(bond, [piece(WIKI, "encyclopedie", "Obligation (finance)", f"{first} {second}", "u", own=True)])
    said = [e for p in d.parts for e in p.extracts]
    assert [e.text for e in said] == [first, second] and said[1].lead == first and said[1].whole() == f"{first} {second}"
    told = enquete.told_in(said)
    assert enquete.said_once(said[0], told) is None
    # Coupée, elle reste la même ; ce qui reste, trop court pour se lire seul, s'en va avec elle.
    short = enquete.Extract(f"{first[:60]}… Il est divisé en parts.", said[0].source, "fr", 3.0, 1, lead=f"{first[:60]}…")
    assert enquete.said_once(short, told) is None


def test_a_weaker_answer_only_adds_doubt():
    page = piece("web", "web", "x", "x", "u")
    texts = ("Le prix monte quand la demande dépasse l'offre.", "Une banque centrale achète des lingots chaque année.",
             "Les mines produisent moins depuis dix ans partout.")
    many = {"reponse": [enquete.Extract(t, dict(page, url=t), "fr", s, 0) for t, s in zip(texts, (8.0, 6.0, 5.0), strict=True)]}
    assert [e.score for e in choose(asks("Or", "Gold", "?", ("", "")), many).parts[0].extracts] == [8.0, 6.0]


def test_an_old_fact_only_answers_a_question_of_history():
    said = "En 1929, le krach de Wall Street ruine des milliers d'investisseurs, parce qu'ils avaient acheté leurs actions à crédit."
    crash = Theme("Krach", "Stock market crash")
    page = piece("web", "web", "Krach", said, "u")
    assert placed(crash, page) == []
    asked = asks("Krach", "Stock market crash", "Pourquoi le krach de 1929 a-t-il ruiné des investisseurs ?", ("ruiné investisseurs", "ruined investors"))
    assert placed(asked, page) == [("reponse", said)]
