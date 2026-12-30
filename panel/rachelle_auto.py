"""Le trading auto dit par Rachelle, en français et en anglais
(docs/TRADING_AUTO.md) : où en est la bourse de l'équipe, quelle technique suit
chaque section, et ce que la dernière réunion a décidé.

Elle le lit par `Auto.told` (equipe.py). Elle montre, elle ne règle rien et ne
passe aucun ordre.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping

from trendguard.texte import en, fr, jour

SHOWN = 6                            # positions nommées
SECTIONS_EN = {"crypto": "Cryptos", "forex": "Currencies", "commodities": "Commodities", "indices": "Indices", "stocks": "Stocks", "bonds": "Bonds"}
SAID: Dict[str, Dict[str, str]] = {
    "fr": {
        "head": "**Trading auto** : une équipe d'agents fait vivre seule une bourse fictive, sur les six sections.",
        "off": "- Elle est en pause : vous la mettez en service sur la page « Trading auto ».",
        "purse": "- En service. Sa bourse : {value} USDT fictifs, {pc} % depuis le {day}.",
        "rivals": "- Sur la même période : la règle du bot {rule} %, chaque technique sans l'équipe {alone} %{coin}.", "coin": ", le bitcoin conservé {pc} %",
        "held": "- Elle tient {n} position(s) ; {orders} ordre(s) en attente{names}.",
        "last": "- Dernière réunion, le {day} : {ideas} idée(s), {placed} ordre(s), {sold} vente(s).",
        "follows": "- Ce que suit chaque section : {list}.", "out": "- À l'écart, faute d'une technique qui gagne après frais : {list}.",
        "retenue": "retenue", "essai": "à l'essai", "regle": "la règle du bot",
        "who": "- Chaque jour, peu après minuit UTC : un veilleur vérifie les cours, six spécialistes proposent, un contradicteur et les modèles "
               "d'IA donnent leur avis, un gestionnaire du risque tranche, un exécutant passe les ordres, un auditeur note tout le monde.",
        "honest": "Argent fictif seulement, et aucun profit n'est promis : l'étude a refusé bien plus de techniques qu'elle n'en a gardé."},
    "en": {
        "head": "**Auto trading**: a team of agents runs a fictitious portfolio by itself, across the six sections.",
        "off": "- It is paused: you put it into service on the “Auto trading” page.",
        "purse": "- In service. Its portfolio: {value} fictitious USDT, {pc}% since {day}.",
        "rivals": "- Over the same period: the bot's rule {rule}%, each technique without the team {alone}%{coin}.", "coin": ", bitcoin held {pc}%",
        "held": "- It holds {n} position(s); {orders} order(s) waiting{names}.",
        "last": "- Last meeting, on {day}: {ideas} idea(s), {placed} order(s), {sold} sale(s).",
        "follows": "- What each section follows: {list}.", "out": "- Kept out, for lack of a technique that wins after fees: {list}.",
        "retenue": "retained", "essai": "on trial", "regle": "the bot's rule",
        "who": "- Every day, shortly after midnight UTC: a watcher checks the prices, six specialists propose, a critic and the AI models give their "
               "opinion, a risk manager decides, an executor places the orders, an auditor grades everyone.",
        "honest": "Fictitious money only, and no profit is promised: the study rejected far more techniques than it kept."},
}


def _held(seen: Mapping[str, Any], lang: str) -> str:
    write, percent = (fr, " %") if lang == "fr" else (en, "%")
    rows = [f"{p['name' if lang == 'fr' else 'en']} {write(p['gain_pct'], '+.1f')}{percent}" for p in (seen.get("positions") or [])[:SHOWN]]
    more = len(seen.get("positions") or []) - SHOWN
    return (" : " if lang == "fr" else ": ") + ", ".join(rows) + (", …" if more > 0 else "") if rows else ""


def _techniques(seen: Mapping[str, Any], lang: str) -> List[str]:
    """Une technique par section ; celles qui restent en dehors, à part."""
    w, rows = SAID[lang], [s for s in seen.get("sections") or [] if s["open"]]

    def label(s: Mapping[str, Any]) -> str:
        return str(s["label"]).lower() if lang == "fr" else SECTIONS_EN[s["section"]].lower()
    active = [f"{label(s)}, {w['regle']}" if s["status"] == "regle" else f"{label(s)}, {s['name' if lang == 'fr' else 'en']} ({w[s['status']]})"
              for s in rows if s["status"] != "ecart"]
    out = [label(s) for s in rows if s["status"] == "ecart"]
    mark = " ; " if lang == "fr" else "; "
    return ([w["follows"].format(list=mark.join(active))] if active else []) + ([w["out"].format(list=", ".join(out))] if out else [])


def auto_text(ctx: Mapping[str, Any], lang: str) -> str:
    """Le trading auto en quelques lignes."""
    seen, w, write = ctx.get("auto") or {}, SAID[lang], fr if lang == "fr" else en
    a, rival, last, lines = seen.get("account") or {}, seen.get("rivals"), seen.get("last"), [w["head"]]
    if not seen.get("on"):
        lines.append(w["off"])
    elif a:
        lines.append(w["purse"].format(value=write(a["value"], ",.0f"), pc=write(a["gain_pct"], "+.1f"), day=jour(a["since"])))
        if rival:
            coin = "" if a.get("bitcoin_pct") is None else w["coin"].format(pc=write(a["bitcoin_pct"], "+.1f"))
            lines.append(w["rivals"].format(rule=write((rival["rule"] - 1) * 100, "+.1f"), alone=write((rival["alone"] - 1) * 100, "+.1f"), coin=coin))
        lines.append(w["held"].format(n=len(seen.get("positions") or []), orders=int(seen.get("orders") or 0), names=_held(seen, lang)))
    if last:
        lines.append(w["last"].format(day=jour(last["day"]), ideas=last["ideas"], placed=last["placed"], sold=last["sold"]))
    return "\n".join([*lines, *_techniques(seen, lang), w["who"], w["honest"]])
