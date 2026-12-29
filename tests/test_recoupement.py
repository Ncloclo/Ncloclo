"""Le contrôle de vos contenus (trendguard/recoupement.py) : une affirmation
est confirmée par les mots d'une source indépendante, ou par le modèle local
avec les mots exacts de cette source ; jamais par vos propres documents, ni par
la mise en page d'un cours."""

import commun_ecole as ce

from trendguard import cours
from trendguard import documents as doc
from trendguard import recoupement as rc

RSI = ("Le RSI mesure la vitesse des mouvements de prix sur 14 périodes, entre 0 et 100.",
       "Un RSI au-dessus de 70 signale un marché suracheté, un RSI sous 30 un marché survendu.")
STOP = ("A trailing stop sells the asset once its price has fallen by a chosen percentage from its peak.",)


def library(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"))
    for name, says in (("RSI", RSI), ("Stop suiveur", STOP)):
        c = ce.course(name, says)
        cours.save(lib.root, c)
        lib.add_course(name, cours.text(c), cours.page(c), c["matter"])
    return lib


def test_a_claim_is_confirmed_by_the_words_and_the_figures_of_a_source(tmp_path):
    lib = library(tmp_path)
    out = rc.check(lib, "moi", "Le RSI au-dessus de 70 signale un marché suracheté.")
    assert out["model"] and out["rows"] == [{
        "t": "Le RSI au-dessus de 70 signale un marché suracheté.", "v": rc.CONFIRMED, "by": "mots",
        "source": "Wikipédia (fr) : RSI", "url": "https://fr.wikipedia.org/wiki/RSI", "quote": RSI[1]}]
    wrong = rc.check(lib, "moi", "Le RSI au-dessus de 55 signale un marché suracheté.")["rows"][0]
    assert wrong["v"] == rc.ABSENT and wrong["source"] == ""                    # un autre nombre n'est pas la même chose
    denied = rc.check(lib, "moi", "Un RSI au-dessus de 70 ne signale jamais un marché suracheté.")["rows"][0]
    assert denied["v"] == rc.ABSENT                                             # l'une nie, l'autre affirme


def test_neither_your_own_document_nor_the_layout_of_a_course_confirms_anything(tmp_path):
    """« Ne change jamais la règle de trading », en tête de chaque cours,
    « confirmait » qu'un stop suiveur ne redescend jamais (28/12/2026)."""
    lib = library(tmp_path)
    said = "La présidente de la tontine garde le cahier des cotisations du marché central."
    me = lib.add_text("Mes notes", said)
    other = lib.add_text("Autres notes", said)
    assert other["id"] and rc.check(lib, me["id"], said)["rows"][0]["v"] == rc.ABSENT
    head = "Ce cours lu sur le web public est à vérifier et ne change jamais la règle de trading."
    assert rc.check(lib, "moi", head)["rows"][0]["v"] == rc.ABSENT
    lib.add_derived("web", "Wikipédia (fr) : Bougie", "La bougie éclaire : elle a une mèche et un corps de cire.", me["id"], "https://x")
    assert rc.nearest(lib, "moi", "La bougie de trading a un corps et une mèche.") == []      # la page ne parle pas des marchés


def test_the_same_thing_is_recognised_in_english_and_with_another_word():
    said = rc.terms("La bougie haussière montre que les acheteurs dominent")
    assert said.keys() >= rc.terms("bullish candlestick buyers").keys()
    assert "70" in rc.terms("au-dessus de 70") and rc.terms("prix").keys() == rc.terms("price").keys() == rc.terms("cours").keys()


def test_the_local_model_is_believed_only_with_the_exact_words(tmp_path):
    lib = library(tmp_path)
    claims = ("Un stop suiveur vend quand le prix recule d'un pourcentage choisi depuis son sommet.\n"
              "Un stop suiveur achète quand le prix monte d'un pourcentage choisi.")
    asked = []

    def model(answers):
        return lambda text: asked.append(text) or {"avis": answers}
    good = "sells the asset once its price has fallen by a chosen percentage"
    out = rc.check(lib, "moi", claims, model([{"n": 1, "dit": "confirme", "citation": good}, {"n": "2", "dit": "Contredit", "citation": good}]))
    assert [r["v"] for r in out["rows"]] == [rc.CONFIRMED, rc.DENIED] and out["model"]
    assert out["rows"][1]["quote"] == good and out["rows"][1]["by"] == "modele"
    assert "1. AFFIRMATION : Un stop suiveur vend" in asked[0] and "EXTRAIT : A trailing stop sells" in asked[0]
    for bad in ({"n": 1, "dit": "confirme", "citation": "the asset is always sold at a profit"},      # mots inventés
                {"n": 1, "dit": "confirme", "citation": ""}, {"n": 1, "dit": "peut-être", "citation": good}, {"n": 9, "dit": "confirme"}):
        assert rc.check(lib, "moi", claims, model([bad]))["rows"][0]["v"] == rc.ABSENT
    silent = rc.check(lib, "moi", claims, lambda text: None)
    assert not silent["model"] and rc.count(silent) == {rc.CONFIRMED: 0, rc.DENIED: 0, rc.ABSENT: 2}
    assert rc.said("Vidéo", silent) == "contrôlé « Vidéo » : 0 affirmation(s) confirmée(s), 0 contredite(s), 2 sans source (sans le modèle local)"


def test_only_what_can_be_checked_is_a_claim():
    said = rc.claims("C'est important. " + " ".join(f"Le taux {k} de la banque centrale influence le prix de l'or." for k in range(9)))
    assert len(said) == rc.CLAIMS and all("taux" in s for s in said)
    assert rc.claims("") == []
