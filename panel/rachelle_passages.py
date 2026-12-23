"""Les passages de la bibliothèque de l'Atelier et les leçons : lesquels
répondent vraiment à une question, et comment Rachelle les cite.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from trendguard import documents

from .rachelle_garde import redact

DOC_ALONE = 0.34        # part (pondérée) des mots de la question qu'un passage doit reprendre, au moins


def _excerpt(text: str, n: int = 400) -> str:
    """Un passage sur une ligne, coupé entre deux mots."""
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


# Mots trop généraux pour dire le sujet d'une question (« bot », « faire »…).
GENERIC = frozenset(documents.words(
    "bot rachelle peux peut pouvez faire fais dire dis donne donner moi toi quoi aujourd hui moment explique "
    "expliquer parle parler sais savoir veux voudrais aimerais merci bonjour question reponse chose choses "
    "tell explain please know"))

# Vocabulaire de la finance et des marchés : un passage qui n'en parle pas ne
# répond pas à une question d'un seul mot (« RSI » ramenait un livre
# d'assembleur, où RSI est un registre du processeur).
FINANCE = frozenset(documents.words(
    "prix cours marche marches trading trader bourse bourses action actions crypto cryptos cryptomonnaie "
    "cryptomonnaies bitcoin btc ethereum eth binance usdt dollar dollars euro euros devise devises taux inflation "
    "banque banques finance financier financiere economie investir investissement investisseur portefeuille "
    "risque risques rendement rendements volatilite moyenne moyennes mobile indicateur indicateurs oscillateur "
    "signal signaux tendance tendances achat achats vente ventes acheter vendre ordre ordres stop position "
    "positions capital gain gains perte pertes profit benefice dividende obligation obligations indice indices "
    "volume liquidite spread levier marge futures options petrole matieres premieres forex stablecoin halving "
    "blockchain token defi exchange courtier broker surachat survente momentum support resistance chandelier "
    "bougie bougies cloture haussier baissier hausse baisse krach capitalisation dominance strategie backtest "
    "drawdown sharpe allocation diversification arbitrage spot market price stock stocks trade trend index fund "
    "asset return returns risk volatility portfolio investment investor bond equity rate currency bull bear buy "
    "sell order loss moving average indicator strength regime brvm"))


def relevant_passage(question: str, passage: Dict[str, Any]) -> bool:
    """Un passage de la bibliothèque répond-il vraiment à la question ? Il
    doit reprendre au moins la moitié des mots utiles de la question (deux
    au moins) ; pour une question d'un seul mot utile, il doit en plus
    parler de finance (deux mots du domaine), sinon un mot commun suffirait
    (« bugs » ramenait un livre de piratage, « image » un contrat
    d'assurance)."""
    q = set(documents.words(question)) - GENERIC
    if not q or float(passage.get("score") or 0) < DOC_ALONE:
        return False
    w = set(documents.words(passage.get("text") or ""))
    hit = q & w
    if len(q) >= 2:
        return len(hit) >= max(2, (len(q) + 1) // 2)
    return bool(hit) and len((w & FINANCE) - q) >= 2


def from_documents(local: Dict[str, Any], found: List[Dict[str, Any]], lang: str = "fr",
                   question: str = "") -> Dict[str, Any]:
    """Quand Rachelle ne connaissait pas le sujet, les passages des
    documents du propriétaire (bibliothèque de l'Atelier, lue sur ce PC) qui
    répondent vraiment à la question (`relevant_passage` ; sans question,
    ceux qui en sont assez proches). Une réponse intégrée reste telle
    quelle : la mémoire passe alors par l'orchestre."""
    if local.get("topics"):
        return local
    good = [p for p in found if (relevant_passage(question, p) if question
                                 else float(p.get("score") or 0) >= DOC_ALONE)][:3]
    if not good:
        return local
    lines = "\n".join(f"• « {_excerpt(p['text'])} » ({p['name']}{_unchecked(p, lang)})" for p in good)
    text = ("D'après vos documents :" if lang == "fr" else "From your documents:") + "\n" + lines
    return dict(local, answer=redact(text), documents=[{"id": p["id"], "name": p["name"]} for p in good])


def lesson_answer(lesson: Dict[str, Any], lang: str = "fr") -> Dict[str, Any]:
    """La réponse d'une leçon apprise dans l'Atelier : elle passe avant la
    réponse intégrée et avant l'IA."""
    note = ("(Leçon que vous m'avez apprise dans l'Atelier.)" if lang == "fr"
            else "(A lesson you taught me in the Workshop.)")
    return {"answer": redact(lesson["answer"]) + "\n" + note, "actions": [], "suggestions": [],
            "source": "leçon", "lang": lang, "lesson": lesson["id"]}


# Ce que le bot a rapporté du web ou d'une IA (trendguard/assimilation.py) :
# public, mais à vérifier. Le reste de la bibliothèque (vos fichiers, textes,
# leçons et les synthèses qu'en fait le bot) ne quitte jamais ce PC.
PUBLIC_KINDS = ("web", "youtube", "avis_ia", "cours")       # lu sur le web public : « à vérifier »


def _unchecked(p: Dict[str, Any], lang: str = "fr") -> str:
    return (", à vérifier" if lang == "fr" else ", to check") if p.get("kind") in PUBLIC_KINDS else ""
