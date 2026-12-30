"""Votre trading manuel dit par Rachelle, en français et en anglais
(docs/TRADING_MANUEL.md) : où en est votre bourse fictive, ce que disent vos
trades clos, et ce que la page permet.

Elle le lit par `Platform.told` (plateforme.py), sans vos notes ni vos
étiquettes : une réponse approfondie peut passer par une IA en ligne. Elle
montre, elle ne passe aucun ordre.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping

from trendguard.texte import en, fr, jour

SHOWN = 6                            # positions nommées
SAID: Dict[str, Dict[str, str]] = {
    "fr": {
        "head": "**Votre trading manuel** : vous décidez, la page exécute, en argent fictif, sur toutes les valeurs des six sections.",
        "purse": "- Votre bourse : {value} USDT fictifs, {pc} % depuis le départ ({start} USDT, le {day}).",
        "bitcoin": "- Le bitcoin conservé sur la même période : {pc} %.",
        "none": "- Aucun ordre pour l'instant : votre bourse de {start} USDT fictifs vous attend.",
        "held": "- En cours : {n} position(s) et {orders} ordre(s) en attente{names}.",
        "peu": "- Trades clos : {n}, dont {won} gagnant(s). Trop peu pour juger une méthode : comptez-en au moins {enough}.",
        "sans_stop": "- Trades clos : {n}, trop peu avec un stop pour juger : sans stop, un trade n'a pas de risque de départ.",
        "prouve": "- Trades clos : {n}, soit {r} R par trade en moyenne, au-delà de la marge d'erreur (±{margin}). Rien ne garantit la suite.",
        "hasard": "- Trades clos : {n}, soit {r} R par trade en moyenne ; la marge d'erreur (±{margin}) comprend zéro, la chance peut encore "
                "l'expliquer.",
        "perd": "- Trades clos : {n}, soit {r} R par trade en moyenne : ils perdent. La vue « Bilan » dit ce qui les distingue.",
        "page": "- Pour un ordre : choisissez la valeur, le type (au marché, limite, stop d'achat, stop-limite), la somme ou la part à risquer, "
                "puis un stop et un objectif. Le ticket dit d'avance la perte au stop et les frais.",
        "more": "- Et aussi : dessiner sur le graphique, poser une alerte, filtrer les marchés, relire votre bilan, vous exercer sur le passé "
                "(« Rejeu »).",
        "live": "- En Live : pas encore ouvert. Aucun ordre réel ne part de cette page.",
        "you": "Vos ordres, c'est toujours vous qui les passez, sur la page « Trading manuel ». Moi, je vous les montre seulement."},
    "en": {
        "head": "**Your manual trading**: you decide, the page carries it out, with fictitious money, on every asset of the six sections.",
        "purse": "- Your portfolio: {value} fictitious USDT, {pc}% since the start ({start} USDT, on {day}).",
        "bitcoin": "- Bitcoin held over the same period: {pc}%.",
        "none": "- No order yet: your portfolio of {start} fictitious USDT is waiting for you.",
        "held": "- Open: {n} position(s) and {orders} order(s) waiting{names}.",
        "peu": "- Closed trades: {n}, {won} of them winning. Too few to judge a method: count at least {enough}.",
        "sans_stop": "- Closed trades: {n}, too few of them with a stop to judge: without a stop, a trade has no starting risk.",
        "prouve": "- Closed trades: {n}, {r} R per trade on average, beyond the margin of error (±{margin}). Nothing guarantees what comes next.",
        "hasard": "- Closed trades: {n}, {r} R per trade on average; the margin of error (±{margin}) includes zero, luck can still explain it.",
        "perd": "- Closed trades: {n}, {r} R per trade on average: they lose. The “Review” view shows what sets them apart.",
        "page": "- To place an order: choose the asset, the type (at market, limit, buy stop, stop-limit), the amount or the share to risk, then "
                "a stop and a target. The ticket tells you in advance the loss at the stop and the fees.",
        "more": "- And also: draw on the chart, set an alert, filter the markets, read your review, practise on the past (“Replay”).",
        "live": "- In Live: not open yet. No real order leaves this page.",
        "you": "Your orders are always placed by you, on the “Manual trading” page. I only show them to you."},
}


def _held(seen: Mapping[str, Any], lang: str) -> str:
    """Les positions nommées, avec leur gain du moment : « Or +3,5 %, ETH −2,1 % »."""
    write, percent = (fr, " %") if lang == "fr" else (en, "%")
    rows = [f"{p['name' if lang == 'fr' else 'en']} {write(p['gain_pct'], '+.1f')}{percent}" for p in (seen.get("positions") or [])[:SHOWN]]
    more = len(seen.get("positions") or []) - SHOWN
    return (" : " if lang == "fr" else ": ") + ", ".join(rows) + (", …" if more > 0 else "") if rows else ""


def _verdict(seen: Mapping[str, Any], lang: str) -> List[str]:
    """Ce que valent les trades clos, dans les mots de manuel_bilan.verdict."""
    s, write = seen.get("stats") or {}, fr if lang == "fr" else en
    if not s.get("n"):
        return []
    r, margin = (write(s[k], spec) if s.get(k) is not None else "–" for k, spec in (("mean_r", "+.2f"), ("margin_r", ".2f")))
    return [SAID[lang][s["verdict"]].format(n=s["n"], won=s["won"], enough=seen.get("enough"), r=r, margin=margin)]


def trading_text(ctx: Mapping[str, Any], lang: str) -> str:
    """Votre trading manuel en quelques lignes."""
    seen, w, write = ctx.get("manuel") or {}, SAID[lang], fr if lang == "fr" else en
    a, lines = seen.get("account") or {}, [w["head"]]
    if a and (seen.get("positions") or seen.get("orders") or (seen.get("stats") or {}).get("n")):
        lines.append(w["purse"].format(value=write(a["value"], ",.0f"), pc=write(a["gain_pct"], "+.1f"), start=write(a["capital"], ",.0f"), day=jour(a["since"])))
        if a.get("bitcoin_pct") is not None:
            lines.append(w["bitcoin"].format(pc=write(a["bitcoin_pct"], "+.1f")))
        lines.append(w["held"].format(n=len(seen.get("positions") or []), orders=int(seen.get("orders") or 0), names=_held(seen, lang)))
        lines += _verdict(seen, lang)
    elif a:
        lines.append(w["none"].format(start=write(a["capital"], ",.0f")))
    return "\n".join([*lines, w["page"], w["more"], w["live"], w["you"]])
