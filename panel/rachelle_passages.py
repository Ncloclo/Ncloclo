"""Les passages de la bibliothèque de l'Atelier et les leçons : lesquels
répondent vraiment à une question, et comment Rachelle les cite.
"""

from __future__ import annotations

from typing import Any, Dict, List

from trendguard.extraits import definition, extract
from trendguard.garde_fou import redact
from trendguard.pertinence import asks_what, closeness

DOC_ALONE = 0.34        # part (pondérée) des mots de la question qu'un passage doit reprendre, au moins


def relevant_passage(question: str, passage: Dict[str, Any]) -> bool:
    """Un passage de la bibliothèque répond-il vraiment à la question ? Il
    reprend assez de ses mots (`score` de la recherche) et parle de son sujet
    (`closeness`) ; ou bien le réseau du bot l'en a rapproché par le sens
    (`sense`, vecteurs.py), même sans un mot en commun."""
    return bool(passage.get("sense")) or float(passage.get("score") or 0) >= DOC_ALONE and closeness(question, str(passage.get("text") or "")) > 0


def best_passages(question: str, found: List[Dict[str, Any]], n: int = 3) -> List[Dict[str, Any]]:
    """Les passages qui répondent vraiment à la question, `n` au plus ; pour
    « C'est quoi… ? », ceux qui disent ce qu'est la chose d'abord."""
    good = [p for p in found if relevant_passage(question, p)]
    what = asks_what(question)
    return sorted(good, key=lambda p: what and not definition(question, str(p.get("text") or "")))[:n]


def from_documents(local: Dict[str, Any], found: List[Dict[str, Any]], lang: str, question: str) -> Dict[str, Any]:
    """Quand Rachelle ne connaissait pas le sujet, les passages de la
    bibliothèque de l'Atelier (vos documents et ce que le bot a appris, lus
    sur ce PC) qui répondent vraiment à la question. Une réponse intégrée
    reste telle quelle : le bot cherche alors dans sa mémoire (bureau.py)."""
    good = [] if local.get("topics") else best_passages(question, found)
    if not good:
        return local
    lines = "\n".join(f"• « {extract(question, p['text'])} » ({p['name']}{_unchecked(p, lang)})" for p in good)
    text = ("D'après votre bibliothèque :" if lang == "fr" else "From your library:") + "\n" + lines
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
