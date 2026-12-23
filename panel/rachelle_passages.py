"""Les passages de la bibliothèque de l'Atelier et les leçons : lesquels
répondent vraiment à une question, et comment Rachelle les cite.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from .rachelle_garde import redact
from .rachelle_pertinence import closeness

DOC_ALONE = 0.34        # part (pondérée) des mots de la question qu'un passage doit reprendre, au moins


def _excerpt(text: str, n: int = 400) -> str:
    """Un passage sur une ligne, coupé entre deux mots."""
    t = re.sub(r"\s+", " ", text or "").strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def relevant_passage(question: str, passage: Dict[str, Any]) -> bool:
    """Un passage de la bibliothèque répond-il vraiment à la question ? Il
    reprend assez de ses mots (`score` de la recherche) et parle de son sujet
    (`closeness`)."""
    return float(passage.get("score") or 0) >= DOC_ALONE and closeness(question, str(passage.get("text") or "")) > 0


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
