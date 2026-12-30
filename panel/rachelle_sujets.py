"""De quoi parle une question : les sujets reconnus, du plus probable au moins
probable, et la réponse intégrée qui en découle, dans la langue demandée.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from trendguard import analyste, sections_texte, valeurs
from trendguard.texte import norm, plain

from . import rachelle_en as en
from .rachelle_commun import AMOUNT_ASKED, advice_asked, assets_named, values_named
from .rachelle_fr import (
    ADVICE,
    CLOSERS,
    DATA_NAMES,
    LOST,
    OPENERS,
    SCOPE,
    SUGGESTIONS,
    TOPIC_BY_ID,
    TOPICS,
    UNREAD,
)
from .rachelle_pourquoi import asked

SOCIAL = {"hello", "who", "thanks", "bye"}      # réponses déjà personnelles
# Les sujets qui énoncent des faits, et les données sans lesquelles ils
# seraient faux (« aucune position », « désactivée ») ; les autres expliquent.
NEEDS: Dict[str, Tuple[str, ...]] = {
    "status": ("state", "status"), "sante": ("state", "status"), "universe": ("state", "status"),
    "evolution": ("state", "status"), "positions": ("state", "positions"), "trades": ("state", "trades"),
    "asset": ("state", "assets"),
    "performance": ("state", "status", "trades"), "anticipation": ("state", "anticipation"),
    "news": ("news",), "crypto_market": ("news",), "finance": ("news",), "report": ("report",),
    "bourses": ("bourses",), "courtiers": ("courtiers",), "analyste": ("analyste",),
    "sections": ("sections",), "valeurs": ("valeurs",), "comptes": ("comptes",), "manuel": ("manuel",),
    "auto": ("auto",)}
# Les réponses générales sur les marchés : la fiche d'une valeur nommée (Toyota,
# la couronne suédoise, SHIB…) répond mieux, et passe devant elles.
GENERAL = frozenset({"asset", "universe", "crypto_market", "finance", "bourses", "analyse", "regle", "trend", "breakout",
                     "atr", "volume"})

NEWS = ("actualite", "actualites", "nouvelles", "news", "headlines")
OPINION = ("prix", "cours", "vaut", "valeur", "penses", "pensez", "pense", "avis", "analyse", "analyser",
           "opinion", "tendance", "fiche", "infos", "point sur", "parle moi", "parlez moi", "price", "worth",
           "think", "analysis", "outlook")


def sum_asked(message: str, named: Sequence[str]) -> int:
    """Le poids d'une question de somme minimale (sujet « sections ») : pour
    des nombres de marchés (« 5 cryptos et 2 devises »), pour un marché nommé
    (« combien faut-il pour l'or ? »), ou à partir d'un montant (« que puis-je
    acheter avec 200 USDT ? »)."""
    counts = sections_texte.counts_in(message)
    asked = sections_texte.asks_sum(message)
    if asked or (AMOUNT_ASKED.search(message or "") and sections_texte.asks_reach(message)
                 and not re.search(r"\b(?:dois je|devrais je|should i)\b", plain(message))):      # un conseil n'est pas une somme
        return 20 if counts or named or sections_texte.sections_in(message) or analyste.named(plain(message)) else 8
    return 8 if len(counts) > 1 and max(counts.values()) > 1 else 0


def _weigh_values(others: Sequence[Mapping[str, Any]], opinion: bool, commodity: bool, scores: Dict[str, int]) -> None:
    """Une question nomme une valeur hors des cryptos du bot (`others`) : sa
    fiche passe devant les réponses générales sur les marchés, mais derrière un
    autre sujet nommé (« une alerte sur l'or », « les frais sur Toyota »), sauf
    pour un cours ou un avis. Une des 17 matières premières de l'analyste
    (`commodity`) : sa fiche, puis l'avis de l'analyste."""
    if scores["conversion"] >= 2 and all(r["section"] == "forex" for r in others):
        scores["valeurs"] += 1                        # « 100 dollars en euros » : une conversion
        return
    rest = [t for t, s in scores.items() if s >= 2 and t not in SOCIAL | GENERAL | {"valeurs", "analyste"}]
    if "alerts" in rest or (rest and not opinion):
        scores["valeurs"] += 1
        if {"alerts", "advice", "manuel"} & set(rest):          # « dois-je acheter de l'or ? » : les faits (`advised`), pas l'analyste
            scores["analyste"] = min(scores["analyste"], 1)
        return
    scores["valeurs"] += max(4 + (5 if opinion else 0), 1 + max(scores[t] for t in GENERAL))
    if commodity:
        scores["valeurs"] = scores["analyste"] = max(scores["valeurs"], scores["analyste"])


def match(message: str, lang: str = "fr", ctx: Optional[Dict[str, Any]] = None) -> List[Tuple[int, str]]:
    """Sujets reconnus, du plus probable au moins probable ; hors du
    français, les mots-clés anglais comptent aussi. `ctx` : les données du
    panneau, qui disent quelles cryptos sont celles du bot et quelles valeurs
    sont suivies."""
    text = f" {plain(message)} "
    raw = unicodedata.normalize("NFKC", message or "").lower()
    named, others = assets_named(message, ctx), values_named(message, ctx)
    commodity = bool(analyste.named(text.strip()))
    apart = f" {plain(AMOUNT_ASKED.sub(' ', message or ''))} "     # « 200 USDT » : une somme, pas une question sur l'USDT
    scores: Dict[str, int] = {}
    for tid, keys, _fn, _acts in TOPICS:
        score = 0
        if lang != "fr":
            keys = keys + en.KEYS.get(tid, ())
            score += sum(2 for k in en.WORLD_KEYS.get(tid, ()) if not k.isascii() and k in raw)
            keys = keys + tuple(k for k in en.WORLD_KEYS.get(tid, ()) if k.isascii())
        if tid == "analyste" and commodity:
            score += 10                               # une matière première nommée : l'analyste répond
        if tid == "sections":
            score += sum_asked(message, [*named, *(r["code"] for r in others)])
        for k in keys:
            weak = k.startswith("~")                  # mot trop général : poids faible
            k = k.lstrip("~")
            if f" {k} " in (apart if tid == "stablecoin" else text):
                score += 1 if weak else 2 + k.count(" ") * 2   # une expression pèse plus
        scores[tid] = score
    if valeurs.asks_place(message):                   # « où est-ce qu'on achète de l'or ? »
        scores["advice"] = max(scores["advice"], 3)
    opinion = any(f" {w} " in text for w in OPINION)
    if named:
        # Une crypto citée : sa fiche, surtout pour son cours ou un avis. Un autre
        # sujet nommé passe devant (« pourquoi le bot a vendu ADA ? »), et une
        # alerte sur une crypto reste une question d'alertes.
        other = [t for t, s in scores.items() if s >= 2 and t != "asset" and t not in SOCIAL]
        scores["asset"] += 1 if "alerts" in other or (other and not opinion) else 4 + (5 if opinion else 0)
    if others:
        _weigh_values(others, opinion, commodity, scores)
    if asked(message, ctx) is not None:                # « Pourquoi l'or monte quand les taux baissent ? » : la raison d'abord
        scores["pourquoi"] = 1 + max(scores.values())
    if (named or others or sections_texte.sections_in(message)) and any(f" {w} " in text for w in NEWS):
        scores["news"] = 1 + max(scores.values())     # « actualités de Toyota », « nouvelles de l'or »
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


def missing(tid: str, ctx: Dict[str, Any]) -> List[str]:
    """Les données dont ce sujet a besoin et qui ne se lisent pas."""
    return [k for k in NEEDS.get(tid, ()) if k in (ctx.get("illisible") or {})]


def names_of(keys: Iterable[str], lang: str) -> str:
    """Le nom de ces données dans la langue des réponses, une fois chacun."""
    names = DATA_NAMES if lang == "fr" else en.DATA_NAMES
    return ", ".join(dict.fromkeys(names.get(k, k) for k in keys))


def unread_note(shown: Iterable[str], ctx: Dict[str, Any], lang: str) -> str:
    """La fin d'une réponse quand une partie des données ne se lit pas ; "" si
    tout se lit, ou si un des sujets montrés (`shown`) le dit déjà."""
    unread = ctx.get("illisible") or {}
    if not unread or any(missing(t, ctx) for t in shown):
        return ""
    return (UNREAD if lang == "fr" else en.UNREAD).format(what=names_of(unread, lang))


def topic_text(tid: str, ctx: Dict[str, Any], lang: str) -> str:
    """Le texte d'un sujet dans la langue des réponses ; un sujet sans texte
    anglais répond en français, en le disant. Un sujet de faits dont la
    donnée ne se lit pas le dit, au lieu d'un faux zéro."""
    lost = missing(tid, ctx)
    if lost:
        why = ctx["illisible"][lost[0]]
        return (LOST.format(what=names_of(lost, lang), why=why if lost[0] == "state" else f"Cause : {why}.")
                if lang == "fr" else en.LOST.format(what=names_of(lost, lang)))
    if lang == "fr":
        return TOPIC_BY_ID[tid][2](ctx)
    fn = en.EN.get(tid)
    return fn(ctx) if fn else en.FRENCH_ONLY + "\n" + TOPIC_BY_ID[tid][2](ctx)


def advised(ctx: Dict[str, Any], lang: str) -> Tuple[str, str]:
    """« Dois-je acheter de l'or ? », « Où acheter des obligations ? », « Que me
    conseilles-tu ? » : jamais un conseil, mais les faits du jour de ce que la
    question nomme (rachelle_commun.advice_asked) et ce que dit la règle du bot.
    Rend le texte, et le sujet dont viennent ces faits."""
    asked, words = advice_asked(ctx), ADVICE if lang == "fr" else en.ADVICE
    tips = ((ctx.get("anticipation") or {}).get("advice") or [])[:4] if asked.tips and "trial" in words else []
    parts = [] if asked.place else [f"{words['open']} {words['facts']}"]
    parts.append(topic_text(asked.card, ctx, lang))
    if asked.selling and asked.card != "sell":
        parts.append(words["sell"])
    if tips:
        parts.append("\n".join([words["trial"], *(f"- {t}" for t in tips)]))
    return "\n\n".join([*parts, words["close"]]), asked.card


def local_answer(message: str, ctx: Dict[str, Any], lang: str = "fr") -> Dict[str, Any]:
    """Réponse intégrée, tirée de l'état du bot : le sujet le plus probable
    (et le second s'il l'est autant), les faits du jour pour un achat ou une
    vente (`advised`) ; une question incomprise reçoit des idées de questions."""
    lang = speaks(lang)
    sugg = SUGGESTIONS if lang == "fr" else en.SUGGESTIONS
    found = match(message, lang, ctx)
    if not found:
        text = ("Je suis désolée, je n'ai pas bien compris votre question. " + SCOPE + " Voici quelques idées :"
                if lang == "fr" else en.NOT_UNDERSTOOD)
        return {"answer": text, "actions": [], "topics": [], "suggestions": sugg[:5], "lang": lang}
    # « Merci, et la bourse ? » : la vraie question passe avant la politesse.
    useful = [f for f in found if f[1] not in SOCIAL]
    if useful:
        found = useful
    best = found[0][1]
    if best in ("valeurs", "asset", "analyste") and (found[0][0], "advice") in found[1:2]:
        best = "advice"                       # « Où acheter des obligations ? » : la section, et ce qu'il faut pour en acheter
    tid, _keys, _fn, actions = TOPIC_BY_ID[best]
    ctx = dict(ctx, message=message)          # un sujet peut viser une crypto précise
    text, card = advised(ctx, lang) if tid == "advice" else (topic_text(tid, ctx, lang), "")
    shown = [tid, card] if card else [tid]    # les sujets montrés (le cerveau du bot transmet les autres)
    actions = [*actions, *TOPIC_BY_ID[card][3]] if card else actions
    # Deux sujets aussi probables : les deux réponses (ex. « stop et risque »).
    if (tid not in SOCIAL and len(found) > 1 and found[1][0] == found[0][0]
            and found[1][1] not in SOCIAL and found[1][1] not in shown):
        text += "\n\n" + topic_text(found[1][1], ctx, lang)
        shown.append(found[1][1])
        actions = [*actions, *(a for a in TOPIC_BY_ID[found[1][1]][3] if a not in actions)]
    # « Que pense le comité de l'or ? » : son avis, puis la fiche de la valeur.
    if tid == "comite" and not {"asset", "valeurs"} & set(shown):
        for card, named in (("valeurs", values_named(message, ctx)), ("asset", assets_named(message, ctx))):
            if named:
                text += "\n\n" + topic_text(card, ctx, lang)
                shown.append(card)
                break
    if tid not in SOCIAL and not missing(tid, ctx):
        text = polite(text, message, lang)
    return {"answer": text, "actions": actions, "topics": [t for _s, t in found[:3]], "shown": shown,
            "named": [r["key"] for r in values_named(message, ctx)],
            "suggestions": [s for s in sugg if norm(s) != norm(message)][:4], "lang": lang}
