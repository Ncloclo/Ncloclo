"""Vos comptes dits par Rachelle, en français et en anglais (docs/COMPTES.md) :
lequel est en service, ce que vaut la Démo, le capital du bot, et ce qu'il reste
à faire avant le Live.

Elle les lit par `Accounts.told` (comptes.py), qui ne lui donne aucun montant de
votre compte Binance : une réponse approfondie peut passer par une IA en ligne.
Elle montre, elle ne règle rien.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping

from trendguard.texte import en, fr, jour

SAID: Dict[str, Dict[str, str]] = {
    "fr": {
        "paper": "compte Démo, argent fictif", "live": "compte Live, argent réel",
        "head": "**Vos comptes** : un seul est en service à la fois. Aujourd'hui : {now}.",
        "demo": "- Compte Démo : {value} USDT fictifs{gain}.", "gain": ", {pc} % depuis le départ ({start} USDT{since})",
        "since": ", le {day}", "lost": "- Compte Démo : son état ne se lit pas pour l'instant.",
        "whole": "- Capital du bot en Démo : tout le compte.",
        "part": "- Capital du bot en Démo : {cap} USDT confiés, qui valent {value} USDT.",
        "waiting": "- Un nouvel essai à {asked} USDT s'ouvrira dès que le bot aura redémarré.",
        "linked": "- Compte Live : votre compte Binance est relié. Ce qu'il contient ne se voit que sur la page « Comptes » ; je "
                  "ne l'écris jamais ici.",
        "unlinked": "- Compte Live : aucun compte Binance n'est relié.",
        "cap": "- Capital du bot en Live : {cap} USDT, jamais plus.", "no_cap": "- Capital du bot en Live : pas encore fixé.",
        "left": "- Avant le Live, il reste {n} étape(s) sur {total} : {names}. La page « Comptes » les explique une par une.",
        "ready": "- Tout est prêt pour le Live : il ne manque que votre décision.",
        "held": "- Le bot tient {n} position(s) réelle(s) : le retour en Démo attend qu'elles soient vendues.",
        "you": "Changer une somme, passer en Live ou revenir en Démo : c'est toujours vous, sur la page « Comptes ». Moi, je vous "
               "les montre seulement.",
        "cle": "relier votre compte Binance", "droits": "vérifier la clé (acheter et vendre, jamais retirer)",
        "capital": "fixer le capital du bot", "porte": "laisser le bot faire ses preuves en Démo",
        "verrous": "écrire vos deux verrous de votre main"},
    "en": {
        "paper": "Demo account, fictional money", "live": "Live account, real money",
        "head": "**Your accounts**: only one is in service at a time. Today: {now}.",
        "demo": "- Demo account: {value} fictional USDT{gain}.", "gain": ", {pc}% since the start ({start} USDT{since})",
        "since": ", on {day}", "lost": "- Demo account: its state cannot be read right now.",
        "whole": "- Bot capital in Demo: the whole account.",
        "part": "- Bot capital in Demo: {cap} USDT entrusted, now worth {value} USDT.",
        "waiting": "- A new trial at {asked} USDT will open as soon as the bot has restarted.",
        "linked": "- Live account: your Binance account is linked. What it holds only shows on the “Accounts” page; I never write "
                  "it here.",
        "unlinked": "- Live account: no Binance account is linked.",
        "cap": "- Bot capital in Live: {cap} USDT, never more.", "no_cap": "- Bot capital in Live: not set yet.",
        "left": "- Before going Live, {n} step(s) out of {total} remain: {names}. The “Accounts” page explains them one by one.",
        "ready": "- Everything is ready for Live: only your decision is missing.",
        "held": "- The bot holds {n} real position(s): going back to Demo waits until they are sold.",
        "you": "Changing an amount, going Live or back to Demo: it is always you, on the “Accounts” page. I only show them to you.",
        "cle": "link your Binance account", "droits": "check the key (buy and sell, never withdraw)",
        "capital": "set the bot capital", "porte": "let the bot prove itself in Demo",
        "verrous": "write your two locks by hand"},
}


def mode_said(mode: Any, lang: str) -> str:
    """Le compte en service, en mots : « compte Démo, argent fictif »."""
    return SAID[lang]["live" if mode == "live" else "paper"]


def _sum(v: Any, lang: str) -> str:
    number = float(v or 0)
    return (fr if lang == "fr" else en)(number, ",.0f" if number == int(number) else ",.2f")


def _demo(demo: Mapping[str, Any], lang: str) -> List[str]:
    """Le compte Démo : sa valeur, son gain, ce qu'il en confie au bot."""
    w, bot = SAID[lang], demo.get("bot") or {}
    if demo.get("unread") or demo.get("value") is None:
        return [w["lost"]]
    gain = ""
    if demo.get("gain_pct") is not None:
        gain = w["gain"].format(pc=(fr if lang == "fr" else en)(float(demo["gain_pct"]), "+.1f"), start=_sum(demo["capital"], lang),
                                since=w["since"].format(day=jour(demo["since"])) if demo.get("since") else "")
    lines = [w["demo"].format(value=_sum(round(demo["value"], 2), lang), gain=gain),
             w["whole"] if bot.get("whole") else w["part"].format(cap=_sum(bot.get("cap"), lang),
                                                                  value=_sum(round(bot.get("value") or 0, 2), lang))]
    return [*lines, w["waiting"].format(asked=_sum(demo.get("asked"), lang))] if demo.get("waiting") else lines


def accounts_text(ctx: Mapping[str, Any], lang: str) -> str:
    """Vos trois comptes en quelques lignes, et ce qui manque avant le Live."""
    seen, w = ctx.get("comptes") or {}, SAID[lang]
    live, steps = seen.get("live") or {}, (seen.get("live") or {}).get("steps") or []
    mode = seen.get("mode") or (ctx.get("status") or {}).get("mode")
    lines = [w["head"].format(now=mode_said(mode, lang)), *_demo(seen.get("demo") or {}, lang),
             w["linked"] if live.get("linked") else w["unlinked"],
             w["cap"].format(cap=_sum(live["cap"], lang)) if live.get("cap") else w["no_cap"]]
    left = [w.get(s["key"], s["label"]) for s in steps if s["ok"] is not True]
    if mode == "live":
        lines += [w["held"].format(n=live["positions"])] if live.get("positions") else []
    elif steps:
        lines.append(w["left"].format(n=len(left), total=len(steps), names=(" ; " if lang == "fr" else "; ").join(left)) if left else w["ready"])
    return "\n".join([*lines, w["you"]])
