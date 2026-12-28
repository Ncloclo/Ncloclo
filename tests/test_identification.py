"""L'identification d'un contenu (trendguard/identification.py) : technique,
cours, consignes, actualité, données ou autre ; votre correction passe avant
tout, l'avis du modèle local seulement quand les signes hésitent ; rien ne part
vers le web pour ce qui ne s'apprend pas ou ne parle pas de finance."""

import pytest

from trendguard import cursus
from trendguard import identification as ident

NOW = 1_800_000_000.0                      # 15 janvier 2027

TECHNIQUE = (
    "Voici ma stratégie de swing trading sur les cryptos, en graphique journalier.\n"
    "On achète quand le prix casse le plus haut des 20 derniers jours et que le RSI 14 est au-dessus de 50.\n"
    "On vend quand le prix clôture sous la moyenne mobile 50 jours.\n"
    "Le stop loss se place à 2 fois l'ATR sous le prix d'achat.\n"
    "On ne risque que 1 % du capital par trade, et le take profit est à 3 fois le risque.\n")
COURSE = (
    "Chapitre 1 : les obligations.\n"
    "Définition : on appelle obligation un titre de créance émis par un État ou une entreprise.\n"
    "Par exemple, un État emprunte sur dix ans et verse un coupon chaque année à l'investisseur.\n"
    "Le rendement d'une obligation monte quand son prix baisse : c'est le principe à comprendre d'abord.\n"
    "Exercice : calculez le rendement courant d'une obligation dont le coupon est de 5.\n"
    "Résumé de la leçon : le prix d'une obligation et les taux d'intérêt vont en sens inverse.\n")
ORDERS = (
    "PROMPT ÉTAPE 9. Tu es un architecte logiciel. Tu dois construire le moteur de stratégie du bot de trading.\n"
    "Mission : implémente le moteur, ses contrats de données et ses schémas JSON.\n"
    "Tu ne dois jamais envoyer d'ordre réel. Interdictions : aucune clé d'API dans le code.\n"
    "Livrables obligatoires : le code, les tests, la documentation. Critères d'acceptation : tous les tests passent.\n"
    "Le moteur doit lire le RSI, la moyenne mobile, l'ATR, le volume et le MACD. Il doit refuser un signal périmé.\n")
NEWS = (
    "Le bitcoin recule de 4 % après la décision de la banque centrale.\n"
    "Le 12 janvier 2027, la Réserve fédérale a annoncé qu'elle gardait ses taux inchangés, selon Reuters.\n"
    "Hier, les investisseurs ont vendu leurs actions et leurs cryptomonnaies à Wall Street.\n")
FIGURES = "\n".join(f"2026-12-{d:02d};{87000 + 13 * d};{88000 + 17 * d};{86000 + 11 * d};{1500 + d}" for d in range(1, 29))
TALE = ("Le vieux meunier habitait près de la rivière, ou bien au bord du bois, selon la saison.\n"
        "Il était une fois un âne qui ne voulait plus avancer, et personne ne savait pourquoi.\n"
        "Or le meunier avait promis de livrer sa farine avant la nuit, et le chemin était long.\n") * 3


@pytest.mark.parametrize("text, kind, name, code", [
    (TECHNIQUE, "video", "Stratégie de cassure", ident.TECHNIQUE),
    (COURSE, "pdf", "Les obligations", ident.COURSE),
    (ORDERS, "document", "Prompt étape 9", ident.ORDERS),
    (NEWS, "texte", "Le bitcoin recule", ident.NEWS),
    (FIGURES, "tableur", "cours_btc", ident.DATA),
    (TALE, "document", "Le meunier", ident.OTHER)])
def test_each_content_is_told_apart(text, kind, name, code):
    seen = ident.identify(text, kind, NOW, name)
    assert seen.code == code, seen
    assert seen.sure
    assert seen.finance == (code not in (ident.OTHER, ident.DATA))
    assert seen.study == (code == ident.TECHNIQUE)


def test_what_is_seen_can_be_read_again():
    """Les signes d'une décision restent lisibles : règles, notions, sujets."""
    seen = ident.identify(TECHNIQUE, "video", NOW, "Stratégie de cassure")
    assert seen.rules >= 2 and "rsi" in " ".join(seen.notions).lower()
    lesson = ident.identify(COURSE, "pdf", NOW)
    assert lesson.matter == "Obligations" and not lesson.study
    kept = lesson.kept(len(COURSE))
    assert kept["code"] == ident.COURSE and kept["chars"] == len(COURSE) and kept["v"] == ident.VERSION


def test_a_word_of_every_day_is_not_a_subject_of_the_programme():
    """« Or » (la conjonction) classait des livres de contes en « Matières
    premières » (28/12/2026, bibliothèque du propriétaire)."""
    seen = ident.identify(TALE, "document", NOW, "Le meunier")
    assert seen.subjects == () and seen.matter == ""
    assert ("Matières premières", "Or (métal)") not in cursus.subjects_in("Or il pleuvait, et l'or du soir brillait.")
    assert cursus.subjects_in("Le ratio de Sharpe mesure le rendement par unité de risque.")


def test_an_instruction_read_aloud_is_not_an_order_sheet():
    """Une vidéo dit « tu dois » à celui qui la regarde : ce n'est pas un
    cahier des charges."""
    assert ident.identify(ORDERS, "video", NOW, "").code != ident.ORDERS
    few = TECHNIQUE + "Tu dois respecter ton stop.\n"
    assert ident.identify(few, "document", NOW, "").code == ident.TECHNIQUE


def test_an_old_piece_of_news_is_not_news():
    old = NEWS.replace("12 janvier 2027", "12 janvier 2019")
    assert ident.identify(old, "texte", NOW).code != ident.NEWS
    assert ident.identify(NEWS.replace("12 janvier 2027", "12/01/2027"), "texte", NOW).code == ident.NEWS
    assert ident.identify(NEWS.replace("12 janvier 2027", "January 12 2027"), "texte", NOW).code == ident.NEWS


def test_a_short_note_on_the_markets_is_learnt():
    """Deux lignes tapées dans l'Atelier : c'est pour que le bot les apprenne."""
    seen = ident.identify("Le stop suit la volatilité du marché. Le risque par trade reste à un pour cent.", "note", NOW)
    assert seen.code == ident.COURSE and seen.finance and not seen.sure


def test_an_empty_or_tiny_text_is_never_sure_of_anything_else():
    seen = ident.identify("", "image", NOW)
    assert seen.code == ident.OTHER and not seen.study and not seen.finance


def test_the_owner_comes_first_then_the_signs_then_the_local_model():
    assert ident.settled({}, {}) == ("", "") and not ident.learnt({}, {})
    doubt = {"nature": {"code": ident.COURSE, "sure": False, "finance": True}}
    clear = {"nature": {"code": ident.COURSE, "sure": True, "finance": True}}
    assert ident.settled({}, doubt) == (ident.COURSE, "signes")
    assert ident.settled({}, {**doubt, "nature_model": ident.NEWS}) == (ident.NEWS, "modele")
    assert ident.settled({}, {**doubt, "nature_model": "n'importe quoi"}) == (ident.COURSE, "signes")
    assert ident.settled({}, {**clear, "nature_model": ident.NEWS}) == (ident.COURSE, "signes")   # le modèle ne l'emporte pas
    mine = {**clear, "nature_model": ident.NEWS}
    assert ident.settled({"nature": ident.OTHER}, mine) == (ident.OTHER, "vous") and not ident.learnt({"nature": ident.OTHER}, mine)
    assert ident.settled({"nature": "autre chose"}, clear) == (ident.COURSE, "signes")


def test_only_what_is_learnt_and_speaks_of_finance_sends_its_keywords():
    def kept(code, finance):
        return {"nature": {"code": code, "sure": True, "finance": finance}}
    assert ident.searched({}, kept(ident.COURSE, True)) and ident.searched({}, kept(ident.TECHNIQUE, True))
    assert not ident.searched({}, kept(ident.COURSE, False))       # un cours de réseau reste sur ce PC
    for code in (ident.ORDERS, ident.NEWS, ident.DATA, ident.OTHER):
        assert not ident.searched({}, kept(code, True))
    assert not ident.searched({}, {}) and not ident.searched({"nature": ident.OTHER}, kept(ident.COURSE, True))


def test_the_studies_leave_building_instructions_and_follow_your_word():
    """Au 28/12/2026, quatorze des vingt-huit études portaient sur des consignes
    pour construire le bot : rien de testable, des heures de calcul."""
    video, orders = {"kind": "video", "name": "Cassure"}, {"kind": "document", "name": "Prompt étape 9"}
    assert ident.wants(video, TECHNIQUE, NOW)[0]
    good, why = ident.wants(orders, ORDERS, NOW)
    assert not good and why.startswith("consignes, ")
    assert ident.wants({**orders, "nature": ident.TECHNIQUE}, ORDERS, NOW) == (True, "technique, votre choix")
    assert not ident.wants({**video, "nature": ident.COURSE}, TECHNIQUE, NOW)[0]


def test_a_content_read_again_is_identified_again():
    doc = {"nature": ident.identify(COURSE, "pdf", NOW).kept(100)}
    assert ident.stale({}, 100) and not ident.stale(doc, 100) and ident.stale(doc, 101)
    doc["nature"]["v"] = ident.VERSION - 1
    assert ident.stale(doc, 100)
