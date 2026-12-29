"""Les extraits que Rachelle cite (trendguard/extraits.py) : ils commencent
par ce qui répond, sans marques de mise en page, et sa réponse ne dit rien
deux fois. Textes tirés de cours réels (Wikipédia, CC BY-SA 4.0)."""

import pytest

from panel import rachelle_passages as passages
from trendguard import extraits as rx

ASK = "C'est quoi un ETF ?"
FNB = ("Un fonds négocié en bourse (FNB), appelé en anglais : exchange-traded fund (ETF), est un fonds de placement qui "
       "regroupe un ensemble de valeurs mobilières.")
HISTORY = ("== Historique et vue d'ensemble du marché des FNB ==\n"
           "Aux États-Unis, John Bogle crée en 1976 le premier fonds indiciel. C'était un fonds mutuel et non un FNB.")
COURSE = f"""{HISTORY}

== Voir aussi ==
=== Définition ===
{FNB} Ses parts s'achètent en **bourse**.

== Notes =="""


def test_a_quote_starts_where_the_answer_is():
    """« C'est quoi un ETF ? » citait « == Historique et vue d'ensemble… »."""
    said = rx.extract(ASK, COURSE, 200)
    assert said.startswith("[…] Un fonds négocié en bourse (FNB)") and len(said) <= 201
    assert rx.definition(ASK, COURSE) == FNB and rx.definition(ASK, HISTORY) == ""
    whole = rx.extract(ASK, COURSE, 5000)                    # assez court : entier, chaque titre devant son texte
    assert whole.startswith("Historique et vue d'ensemble du marché des FNB : Aux États-Unis, John Bogle")
    assert "Définition : Un fonds" in whole and whole.endswith("Ses parts s'achètent en bourse.")
    assert "Voir aussi" not in whole and "Notes" not in whole  # un titre sans texte ne dit rien


@pytest.mark.parametrize("question, text, start", [
    # Sans définition : la première phrase qui parle du sujet, et celle d'avant quand elle y renvoie.
    ("C'est quoi le VIX ?", "Le CBOE calcule cet indice. Il est surnommé le VIX, ou indice de la peur. " + "Il monte. " * 20,
     "Le CBOE calcule cet indice."),
    ("C'est quoi le VIX ?", "La bourse a ses indices. Le CBOE calcule le VIX chaque jour. " + "Il monte. " * 20,
     "[…] Le CBOE calcule le VIX"),
    # Une autre question : la phrase qui reprend le plus de ses mots, pas la définition.
    ("Pourquoi la volatilité augmente la nuit ?", "La volatilité est une mesure des variations. " + "Elle se calcule. " * 9
     + "La nuit, la volatilité augmente, faute d'acheteurs. Fin.", "[…] La nuit, la volatilité augmente"),
    # Rien de la question : depuis le début.
    ("Pourquoi le bot attend ?", "Une première phrase. " + "Une autre. " * 30, "Une première phrase."),
])
def test_where_a_quote_starts(question, text, start):
    assert rx.extract(question, text, 120).startswith(start)


def test_layout_marks_never_reach_the_reader():
    said = rx.extract(ASK, "Résumé : ## Wikipédia == Le marché == Un **ETF** se vend. `code`\n- Une puce\n### Une question ?\nOui.", 900)
    assert said == "Résumé : Wikipédia Le marché : Un ETF se vend. code Une puce Une question ? Oui."
    assert rx.sentences("Créé par J. Welles Wilder en 1978. Il va de 0 à 100.") == [
        "Créé par J. Welles Wilder en 1978.", "Il va de 0 à 100."]
    assert rx.sentences("You buy metals (e.g. Gold) in one year. Then you wait.") == ["You buy metals (e.g. Gold) in one year.", "Then you wait."]
    assert rx.excerpt("un deux trois quatre", 12) == "un deux…" and rx.excerpt(None) == ""


def test_every_sentence_knows_its_section():
    """Un titre vaut pour toutes les phrases qui le suivent, et un titre sans
    texte pour aucune : l'enquête y lit à quelle question elles répondent."""
    said = rx.sections(COURSE)
    assert [s.title for s in said] == ["Historique et vue d'ensemble du marché des FNB"] * 2 + ["Définition"] * 2
    assert said[2].text == FNB


def test_a_note_call_goes_a_link_stays():
    """« [3] » renvoie à une source que le lecteur n'a pas sous les yeux."""
    text = "Un ordre stop vend sous un seuil [3]. Voir [1](https://exemple.org) pour la suite."
    assert rx.extract("À quoi sert un ordre stop ?", text) == (
        "Un ordre stop vend sous un seuil. Voir [1](https://exemple.org) pour la suite.")


def test_the_gist_moves_out_of_the_answer_instead_of_being_repeated():
    rest = "La règle attend une cassure. " * 25
    answer = f"**Contexte**\nLe marché est baissier. La tendance descend. Le bitcoin recule.\n\n**Suite**\n{rest}"
    lead, body = rx.gist(answer)
    assert lead == "Le marché est baissier. La tendance descend."
    assert body.startswith("**Contexte**\nLe bitcoin recule.\n\n**Suite**") and "baissier" not in body
    # La suite ouvre maintenant sa partie : « De plus » n'y relie plus rien.
    lead, body = rx.gist(f"**La réponse**\nLe marché est baissier. La tendance descend. De plus, le bitcoin recule.\n\n**Suite**\n{rest}")
    assert body.startswith("**La réponse**\nLe bitcoin recule.") and rx.opened("Le prix baisse. De plus, il pleut.").endswith("De plus, il pleut.")
    # Un paragraphe parti tout entier emporte son titre.
    lead, body = rx.gist(f"**Contexte**\nLe marché est baissier. La tendance descend.\n\n**Suite**\n{rest}")
    assert lead.startswith("Le marché est baissier.") and body.startswith("**Suite**")
    # Courte, en liste, ou sans première phrase assez brève : la réponse reste entière.
    for whole in ("Le marché est baissier. La tendance descend.", f"**Points**\n- Le marché est baissier.\n{rest}",
                  "Un mot " * 90 + ". " + rest):
        assert rx.gist(whole) == ("", whole.strip())


def test_the_library_quotes_the_passage_that_defines_first():
    found = [{"id": "a", "name": "Histoire", "kind": "cours", "score": 0.9, "text": HISTORY + " Un ETF se vend en bourse."},
             {"id": "b", "name": "Cours", "kind": "cours", "score": 0.8, "text": COURSE},
             {"id": "c", "name": "Cuisine", "kind": "texte", "score": 0.9, "text": "L'omelette se cuit à la poêle."}]
    assert [p["id"] for p in passages.best_passages(ASK, found)] == ["b", "a"]
    assert [p["id"] for p in passages.best_passages("Comment acheter un ETF en bourse ?", found)] == ["a", "b"]
    # Rapproché par le sens (vecteurs.py) : gardé, même sans un mot en commun.
    other = {"id": "c", "text": "Emprunter pour investir multiplie les pertes.", "score": 0.74}
    assert passages.best_passages("Comment tout perdre avec un crédit ?", [other]) == []
    assert passages.best_passages("Comment tout perdre avec un crédit ?", [dict(other, sense=True)]) == [dict(other, sense=True)]
    r = passages.from_documents({"answer": "?", "topics": []}, found, "fr", ASK)
    first = r["answer"].split("\n")[1]
    assert r["answer"].startswith("D'après votre bibliothèque :") and FNB in first and first.endswith("(Cours, à vérifier)")
