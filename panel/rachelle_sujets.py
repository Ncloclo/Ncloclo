"""De quoi parle une question : les sujets reconnus, du plus probable au moins
probable, et la réponse intégrée qui en découle, dans la langue demandée.
"""

from __future__ import annotations

import unicodedata
from typing import Any, Dict, List, Tuple

from trendguard import analyste

from . import rachelle_en as en
from .rachelle_commun import assets_named, norm, plain
from .rachelle_fr import CLOSERS, OPENERS, SCOPE, SUGGESTIONS, TOPIC_BY_ID, TOPICS

SOCIAL = {"hello", "who", "thanks", "bye"}      # réponses déjà personnelles

OPINION = ("prix", "cours", "vaut", "valeur", "penses", "pensez", "pense", "avis", "analyse", "analyser",
           "opinion", "tendance", "fiche", "infos", "point sur", "parle moi", "parlez moi", "price", "worth",
           "think", "analysis", "outlook")


def match(message: str, lang: str = "fr") -> List[Tuple[int, str]]:
    """Sujets reconnus, du plus probable au moins probable ; hors du
    français, les mots-clés anglais comptent aussi."""
    text = f" {plain(message)} "
    raw = unicodedata.normalize("NFKC", message or "").lower()
    named = assets_named(message)
    scores: Dict[str, int] = {}
    for tid, keys, _fn, _acts in TOPICS:
        score = 0
        if lang != "fr":
            keys = keys + en.KEYS.get(tid, ())
            score += sum(2 for k in en.WORLD_KEYS.get(tid, ()) if not k.isascii() and k in raw)
            keys = keys + tuple(k for k in en.WORLD_KEYS.get(tid, ()) if k.isascii())
        if tid == "analyste" and analyste.named(text.strip()):
            score += 10                               # une matière première nommée : l'analyste répond
        for k in keys:
            weak = k.startswith("~")                  # mot trop général : poids faible
            k = k.lstrip("~")
            if f" {k} " in text:
                score += 1 if weak else 2 + k.count(" ") * 2   # une expression pèse plus
        scores[tid] = score
    if named:
        # Une crypto citée : sa fiche, surtout pour son cours ou un avis. Un autre
        # sujet nommé passe devant (« pourquoi le bot a vendu ADA ? »), et une
        # alerte sur une crypto reste une question d'alertes.
        opinion = any(f" {w} " in text for w in OPINION)
        other = [t for t, s in scores.items() if s >= 2 and t != "asset" and t not in SOCIAL]
        scores["asset"] += 1 if "alerts" in other or (other and not opinion) else 4 + (5 if opinion else 0)
    order = {tid: i for i, (tid, *_rest) in enumerate(TOPICS)}
    ranked = sorted(((s, -order[t], t) for t, s in scores.items() if s), reverse=True)
    return [(s, tid) for s, _o, tid in ranked]


def polite(text: str, message: str, lang: str = "fr") -> str:
    """Formule d'accueil et de conclusion, variées mais stables pour une même
    question."""
    k = sum(map(ord, message))
    openers, closers = (OPENERS, CLOSERS) if lang == "fr" else (en.OPENERS, en.CLOSERS)
    return f"{openers[k % len(openers)]}\n{text}\n{closers[(k // 7) % len(closers)]}"


def speaks(lang: Any) -> str:
    """La langue des réponses intégrées : le français, ou l'anglais pour
    toute autre langue (l'appareil ou l'IA traduisent ensuite)."""
    return "fr" if str(lang or "fr").lower().split("-")[0] == "fr" else "en"


def topic_text(tid: str, ctx: Dict[str, Any], lang: str) -> str:
    """Le texte d'un sujet dans la langue des réponses ; un sujet sans texte
    anglais répond en français, en le disant."""
    if lang == "fr":
        return TOPIC_BY_ID[tid][2](ctx)
    fn = en.EN.get(tid)
    return fn(ctx) if fn else en.FRENCH_ONLY + "\n" + TOPIC_BY_ID[tid][2](ctx)


def local_answer(message: str, ctx: Dict[str, Any], lang: str = "fr") -> Dict[str, Any]:
    """Réponse intégrée, tirée de l'état du bot : le sujet le plus probable
    (et le second s'il l'est autant), la fiche d'une crypto citée après un
    conseil ; une question incomprise reçoit des idées de questions."""
    lang = speaks(lang)
    sugg = SUGGESTIONS if lang == "fr" else en.SUGGESTIONS
    found = match(message, lang)
    if not found:
        text = ("Je suis désolée, je n'ai pas bien compris votre question. " + SCOPE + " Voici quelques idées :"
                if lang == "fr" else en.NOT_UNDERSTOOD)
        return {"answer": text, "actions": [], "topics": [], "suggestions": sugg[:5], "lang": lang}
    # « Merci, et la bourse ? » : la vraie question passe avant la politesse.
    useful = [f for f in found if f[1] not in SOCIAL]
    if useful:
        found = useful
    best = found[0][1]
    tid, _keys, _fn, actions = TOPIC_BY_ID[best]
    ctx = dict(ctx, message=message)          # un sujet peut viser une crypto précise
    text = topic_text(tid, ctx, lang)
    shown = [tid]                             # les sujets montrés (le cerveau du bot transmet les autres)
    # Deux sujets aussi probables : les deux réponses (ex. « stop et risque »).
    if (tid not in SOCIAL and len(found) > 1 and found[1][0] == found[0][0]
            and found[1][1] not in SOCIAL):
        text += "\n\n" + topic_text(found[1][1], ctx, lang)
        shown.append(found[1][1])
    # « Dois-je acheter du bitcoin ? » : la réponse prudente, puis la fiche de la crypto.
    if tid in ("advice", "comite") and "asset" not in shown and assets_named(message, ctx):
        text += "\n\n" + topic_text("asset", ctx, lang)
        shown.append("asset")
    if tid not in SOCIAL:
        text = polite(text, message, lang)
    return {"answer": text, "actions": actions, "topics": [t for _s, t in found[:3]], "shown": shown,
            "suggestions": [s for s in sugg if norm(s) != norm(message)][:4], "lang": lang}
