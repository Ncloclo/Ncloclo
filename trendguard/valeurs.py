"""
Toutes les valeurs, au même titre, en phrases (docs/VALEURS.md) : la fiche
d'une valeur, une section, les six résumées, les signaux du jour, les plus
fortes variations. Rachelle (en français et en anglais) et la commande
`valeurs` disent la même chose, tirée du catalogue (catalogue.py).

    python trendguard_bot.py valeurs                    # les six sections, résumées
    python trendguard_bot.py valeurs toyota or shib     # la fiche de ces valeurs
    python trendguard_bot.py valeurs devises            # une section : signaux, plus fortes hausses et baisses
    python trendguard_bot.py valeurs signaux            # ce que la règle achèterait aujourd'hui, partout

Information seulement : ni ordre, ni conseil, ni prévision.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from functools import lru_cache
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import v29

from . import acces, brvm, catalogue, market_watch, savoir, valeurs_noms
from . import capital_minimum as cm
from . import multi_actifs as ma
from . import sections_suivi as su
from . import sections_texte as tx
from .config import load_guard_config_from_env
from .texte import a_plat, jour
from .trend_strategy import TrendParams

P = TrendParams()
MOST_CARDS = 3                       # fiches montrées au plus pour une question
MOST_NAMES = 8                       # noms cités au plus dans une liste
SIGNALS = re.compile(r"\b(?:signal|signaux|signals|opportunites?|opportunities|opportunity"
                     r"|(?:acheter|achat|achats|buy) (?:aujourd hui|maintenant|du jour|today|now))\b")
MOVERS = re.compile(r"\b(?:mont(?:e|ent)|hausses?|baisses?|baissent|chut(?:e|es|ent)|gagnants?|perdants?|performances?"
                    r"|ris(?:e|es|ing|ers?)|fall(?:s|ing|ers?)?|gain(?:s|ers?)|losers?|top)\b")
# « Où acheter de l'or ? », « Comment investir en obligations ? » : l'endroit et la somme d'abord.
PLACE = re.compile(r"\b(?:ou|comment|where|how)\b(?: \w+){0,5}? (?:acheter|achete|achetes|achetez|investir|investit|procurer"
                   r"|placer (?:\w+ ){0,2}?(?:argent|economies|epargne|capital)|buy|purchase|invest)\b")
# « Dois-je acheter de l'or ? » : une décision, que personne ne prend à votre place.
DECIDE = re.compile(r"\b(?:dois je|devrais je|doit on|faut il|vaut il mieux|est ce (?:que c est )?(?:le|un) (?:bon )?moment"
                    r"|should (?:i|we)|is it (?:a good |the right )?time)\b")
# « Que dois-je acheter ? », « Quelles actions choisir ? », « Que me conseilles-tu ? » : ce que la règle achèterait aujourd'hui.
CHOICE = re.compile(r"\b(?:que|qu|quoi|quel\w*|lequel|laquelle|lesquel\w*|what|which)\b.*\b(?:acheter|choisir|investir|investissements?"
                    r"|placements?|conseill\w*|recommand\w*|buy|invest|investments?|recommend\w*|pick)\b")
BUYING = re.compile(r"\b(?:acheter|achats?|investir|investissements?|placer|conseils?|buy|buying|invest|investing|advice)\b")

SAID: Dict[str, Dict[str, Any]] = {
    "fr": {
        "kind": {"crypto": "crypto", "forex": "devise", "commodities": "matière première", "indices": "indice",
                 "stocks": "action", "bonds": "obligation"},
        "head": "**{name}** ({kind}) : {price}, {when}.", "live": "en ce moment", "close": "à la clôture du {day}",
        "pair": "1 {base} = {price} {unit}", "moves": "- Évolution : {what}.", "d1": "{x} sur la dernière séance", "h24": "{x} sur 24 heures",
        "d7": "{x} en 7 jours", "d30": "{x} en 30 jours", "d365": "{x} en un an",
        "up": "- Tendance : en hausse, {gap} au-dessus de sa moyenne de {n} séances ; elle bouge de {calm} par séance.",
        "down": "- Tendance : en baisse, {gap} au-dessous de sa moyenne de {n} séances ; elle bouge de {calm} par séance.",
        "young": "- Tendance : historique trop court pour la dire ({n} séances demandées).",
        "fixed": "- Parité fixe, ou tenue par sa banque centrale : pas de tendance à suivre.",
        "signal": "- La règle du bot : **achat possible aujourd'hui** (plus haut de {n} séances dépassé, dans une tendance "
                  "en hausse).",
        "signal_far": "- La règle du bot : elle l'achèterait aujourd'hui (plus haut de {n} séances dépassé, dans une "
                      "tendance en hausse).",
        "passed": "- La règle du bot : plus haut de {n} séances dépassé le {day}, mais sa place est fermée depuis ; elle "
                  "n'achète que le jour même.",
        "near": "- La règle du bot : proche d'un achat ; il lui manque {high} pour dépasser son plus haut de {n} séances.",
        "wait": "- La règle du bot : attendre ; il lui manque {high} pour dépasser son plus haut de {n} séances.",
        "weak": "- La règle du bot : attendre ; son élan sur {mom} séances est encore négatif ({m90}).",
        "bear": "- La règle du bot : pas d'achat tant que sa tendance est en baisse.",
        "regime": "- La règle du bot : aucun achat de crypto tant que le bitcoin reste sous sa moyenne de {n} jours.",
        "buy": "- Où l'acheter : {where}. Stop {stop} sous le prix, somme minimale {need}.",
        "none": "- Pas d'achat possible : {why}.", "local": "- Où l'acheter : {why}.",
        "places": "- Où les acheter : {what}.",
        "sold": {"binance": "Binance ({names})", "fonds": "fonds cotés à New York, chez un courtier ({names})",
                 "action": "actions cotées à New York, chez un courtier ({names})",
                 "lot": "marché des changes, par lots de 0,01, chez un courtier ({names})",
                 "unité": "titres entiers, chez un courtier ({names})", cm.LOCAL: "BRVM, par une SGI ({names})"},
        "note": "Information seulement, aux clôtures du {day} : aucun ordre réel, ni conseil, ni prévision.",
        "more": "Je n'ai détaillé que les {n} premières ; toutes sont dans la page « Toutes les valeurs ».",
        "unread": "**Toutes les valeurs** (cryptos, devises, matières premières, indices, actions, obligations) : leurs "
                  "cours ne sont pas encore lus. La première lecture se fait dans le quart d'heure, bot en marche.",
        "absent": "**{name}** ({kind}) : le bot la suit, mais son cours n'est pas encore lu.",
        "all": "**Toutes les valeurs** : {n} suivies au même titre, aux clôtures du {day}.",
        "section": "- **{name}** : {followed} valeurs suivies, {usable} achetables ; tendance en hausse pour {rising}, en baisse "
                   "pour {falling} ; {signals}.",
        "one": "**{name}** : {followed} valeurs suivies, {usable} achetables ; tendance en hausse pour {rising}, en baisse pour "
               "{falling}, aux clôtures du {day}.",
        "no_signal": "aucun signal d'achat", "n_signals": "{n} signaux d'achat : {names}", "a_signal": "1 signal d'achat : {names}",
        "signals": "**Signaux d'achat du jour**, règle du bot, aux clôtures du {day} :",
        "s_none": "- {name} : aucun{near}.", "s_some": "- {name} : {names}{near}.",
        "s_near": " ; proches d'un achat : {names}", "at": "{name} (à {x})", "at0": "{name} (plus haut dépassé)",
        "others": "{names} et {n} autres",
        "movers": "**Plus fortes variations** de la dernière séance, clôtures du {day} :",
        "m_line": "- {name} : en hausse {up} ; en baisse {down}.", "nobody": "aucune",
        "best": "- Plus fortes hausses de la séance : {names}.", "worst": "- Plus fortes baisses de la séance : {names}.",
        "sig": "- Signaux d'achat : {names}.", "sig0": "- Aucun signal d'achat aujourd'hui.",
        "close_by": "- Proches d'un achat : {names}.",
        "ask": "Demandez-moi une valeur (« prix de Toyota », « couronne suédoise », « SHIB »), une section (« les "
               "devises ») ou « signaux du jour »."},
    "en": {
        "kind": {"crypto": "crypto", "forex": "currency", "commodities": "commodity", "indices": "index",
                 "stocks": "stock", "bonds": "bond"},
        "head": "**{name}** ({kind}): {price}, {when}.", "live": "right now", "close": "at the close of {day}",
        "pair": "1 {base} = {price} {unit}", "moves": "- Change: {what}.", "d1": "{x} over the last session", "h24": "{x} over 24 hours",
        "d7": "{x} in 7 days", "d30": "{x} in 30 days", "d365": "{x} in a year",
        "up": "- Trend: up, {gap} above its {n}-session average; it moves {calm} per session.",
        "down": "- Trend: down, {gap} below its {n}-session average; it moves {calm} per session.",
        "young": "- Trend: not enough history to tell ({n} sessions needed).",
        "fixed": "- Fixed parity, or held by its central bank: no trend to follow.",
        "signal": "- The bot's rule: **a purchase is possible today** ({n}-session high broken, in an uptrend).",
        "signal_far": "- The bot's rule: it would buy it today ({n}-session high broken, in an uptrend).",
        "passed": "- The bot's rule: {n}-session high broken on {day}, but its market has been closed since; it only buys "
                  "on the same day.",
        "near": "- The bot's rule: close to a purchase; it is {high} short of its {n}-session high.",
        "wait": "- The bot's rule: wait; it is {high} short of its {n}-session high.",
        "weak": "- The bot's rule: wait; its momentum over {mom} sessions is still negative ({m90}).",
        "bear": "- The bot's rule: no purchase while its trend is down.",
        "regime": "- The bot's rule: no crypto purchase while bitcoin stays below its {n}-day average.",
        "buy": "- Where to buy it: {where}. Stop {stop} below the price, minimum amount {need}.",
        "none": "- No purchase possible: {why}.", "local": "- Where to buy it: {why}.",
        "places": "- Where to buy them: {what}.",
        "sold": {"binance": "Binance ({names})", "fonds": "funds listed in New York, through a broker ({names})",
                 "action": "shares listed in New York, through a broker ({names})",
                 "lot": "foreign exchange, in 0.01 lots, through a broker ({names})",
                 "unité": "whole shares, through a broker ({names})", cm.LOCAL: "BRVM, through an SGI ({names})"},
        "note": "Information only, at the closes of {day}: no real order, no advice, no forecast.",
        "more": "I only detailed the first {n}; all of them are on the “All assets” page.",
        "unread": "**All assets** (cryptos, currencies, commodities, indices, stocks, bonds): their prices are not read "
                  "yet. The first reading takes place within a quarter of an hour, with the bot running.",
        "absent": "**{name}** ({kind}): the bot follows it, but its price is not read yet.",
        "all": "**All assets**: {n} followed on an equal footing, at the closes of {day}.",
        "section": "- **{name}**: {followed} followed, {usable} buyable; {rising} in an uptrend, {falling} in a downtrend; "
                   "{signals}.",
        "one": "**{name}**: {followed} followed, {usable} buyable; {rising} in an uptrend, {falling} in a downtrend, at the "
               "closes of {day}.",
        "no_signal": "no buy signal", "n_signals": "{n} buy signals: {names}", "a_signal": "1 buy signal: {names}",
        "signals": "**Buy signals of the day**, the bot's rule, at the closes of {day}:",
        "s_none": "- {name}: none{near}.", "s_some": "- {name}: {names}{near}.",
        "s_near": "; close to a purchase: {names}", "at": "{name} ({x} short)", "at0": "{name} (high broken)",
        "others": "{names} and {n} more",
        "movers": "**Largest moves** of the last session, closes of {day}:",
        "m_line": "- {name}: up {up}; down {down}.", "nobody": "none",
        "best": "- Largest rises of the session: {names}.", "worst": "- Largest falls of the session: {names}.",
        "sig": "- Buy signals: {names}.", "sig0": "- No buy signal today.", "close_by": "- Close to a purchase: {names}.",
        "ask": "Ask me for an asset (“Toyota price”, “Swedish krona”, “SHIB”), a section (“currencies”) or “buy signals”."}}
# Ce que compte un cours (catalogue.unit_of), en anglais.
UNITS = {"$ l'once": "$ an ounce", "$ le baril": "$ a barrel", "$ le gallon": "$ a gallon", "$ la tonne": "$ a tonne",
         "$ la livre": "$ a pound", "$ la part": "$ a share", "$ CA la part": "C$ a share",
         "$ le million de BTU": "$ per million BTU", "€ le mégawattheure": "€ per megawatt-hour",
         "$ les 100 livres": "$ per 100 pounds", "$ la tonne courte": "$ a short ton",
         "$ les 1 000 pieds-planches": "$ per 1,000 board feet", "cents le boisseau": "cents a bushel",
         "cents la livre": "cents a pound", "cents ZAR": "ZAR cents"}


@lru_cache(maxsize=1)
def unread() -> Tuple[Dict[str, Any], ...]:
    """Les valeurs suivies, par leur nom seul : de quoi reconnaître celle dont
    parle une question avant toute lecture des cours (valeurs_noms.find)."""
    coins = {**market_watch.ASSET_NAMES, **valeurs_noms.CRYPTOS}
    return (*({"key": c + acces.QUOTE, "code": c, "section": acces.CRYPTO, "name": c.upper(), "symbol": c.upper(),
               "full": (names or (c.upper(),))[0].title()} for c, names in coins.items()),
            *({"key": c, "code": c, "section": acces.section_of(c), "name": ma.NAME[c], "symbol": acces.reference(c).symbol,
               "full": catalogue.label(c)} for c in acces.codes()))


def _say(v: tx.Voice, key: str, **facts: Any) -> str:
    return str(SAID[v.lang][key]).format(**facts)


def _pct(v: tx.Voice, x: float, spec: str = "+.1f") -> str:
    """Un pourcentage dans la langue de la réponse ; un écart minuscule garde ses décimales."""
    if abs(x) < 0.1:
        spec = spec.replace(".1f", ".2f")
    return v.number(x, spec) + (" %" if v.lang == "fr" else "%")


def name_of(r: Mapping[str, Any], v: tx.Voice = tx.FRENCH) -> str:
    """Le nom d'une valeur dans la langue de la réponse : « Bitcoin (BTC) », « Toyota »."""
    if r["section"] == acces.CRYPTO:
        full, code = str(r.get("full") or r["name"]), str(r["name"])
        return full if full.upper() == code else f"{full} ({code})"
    return valeurs_noms.ENGLISH.get(r["code"], str(r["full"])) if v.lang != "fr" else str(r["full"])


def short_name(r: Mapping[str, Any], v: tx.Voice = tx.FRENCH) -> str:
    """Le nom court d'une valeur, pour une liste : « SHIB », « USD/SEK », « Or »."""
    return str(r["name"]) if r["section"] == acces.CRYPTO else name_of(r, v).split(" (")[0]


def price_text(r: Mapping[str, Any], v: tx.Voice = tx.FRENCH) -> str:
    """Le cours et ce qu'il compte : « 3 619 $ l'once », « 1 USD = 9,120 SEK »,
    « 5 812 points » ; en anglais, « $3,619 an ounce »."""
    price, unit = v.price(r["close"]), str(r["unit"])
    base, slash, _quote = str(r["name"]).split(" (")[0].partition("/")
    if r["section"] == "forex" and slash:
        return _say(v, "pair", base=base, price=price, unit=unit)
    if v.lang == "fr":
        return f"{price} {unit}"
    sign, _space, rest = UNITS.get(unit, unit).partition(" ")
    return f"{sign}{price} {rest}".strip() if sign in ("$", "€", "C$") else f"{price} {UNITS.get(unit, unit)}"


def _rule(r: Mapping[str, Any], v: tx.Voice) -> str:
    """Ce que dit la règle du bot de cette valeur, et ce qui manque."""
    told = catalogue.buying(r)
    known = {"signal": "signal", "sans_acces": "signal_far", "regime": "regime", "baisse": "bear"}.get(told)
    if known:
        return _say(v, known, n=P.regime_sma if known == "regime" else P.breakout_n)
    if told not in ("attendre", "proche") or r["high"] is None:
        return ""                                    # parité fixe, historique trop court : dit ailleurs
    if (r["m90"] or 0) <= 0:
        return _say(v, "weak", mom=P.mom_n, m90=_pct(v, r["m90"] or 0.0))
    if r["high"] >= 0:                               # trop récente ou trop peu échangée : dit avec l'accès
        return "" if r["state"] else _say(v, "passed", n=P.breakout_n, day=jour(r["day"]))
    return _say(v, "near" if told == "proche" else "wait", n=P.breakout_n, high=_pct(v, -r["high"], ".1f"))


def asks_place(question: str) -> bool:
    """La question demande-t-elle où, ou comment, acheter (et non s'il le faut) ?"""
    flat = a_plat(question)
    return bool(PLACE.search(flat)) and not DECIDE.search(flat)


def card(r: Mapping[str, Any], v: tx.Voice = tx.FRENCH, place: bool = False) -> str:
    """La fiche d'une valeur, la même pour toutes : cours, évolution, tendance,
    ce que dit la règle, où elle s'achète et à partir de quelle somme ; `place` :
    la question demande où l'acheter, cette ligne passe devant."""
    kind = SAID[v.lang]["kind"][r["section"]]
    if r["close"] is None:
        return _say(v, "absent", name=name_of(r, v), kind=kind)
    when = _say(v, "live") if r.get("live") else _say(v, "close", day=jour(r["day"]))
    lines = [_say(v, "head", name=name_of(r, v), kind=kind, price=price_text(r, v), when=when)]
    moves = [_say(v, "h24" if k == "d1" and r.get("live") else k, x=_pct(v, r[k])) for k in ("d1", "d7", "d30", "d365")
             if r[k] is not None]
    lines += [_say(v, "moves", what=", ".join(moves))] if moves and not r["pegged"] else []
    if r["pegged"]:
        lines.append(_say(v, "fixed"))
    elif r["trend"] is None:
        lines.append(_say(v, "young", n=P.regime_sma))
    else:
        lines.append(_say(v, "up" if r["trend"] else "down", gap=_pct(v, abs(r["gap"]), ".1f"), n=P.regime_sma,
                          calm=_pct(v, r["calm"] or 0.0, ".1f")))
    rule = _rule(r, v)
    lines += [rule] if rule else []
    if r["pegged"]:
        return "\n".join(lines)
    if r["need"] is not None:
        where = str(tx.SAID[v.lang]["where"][r["kind"]]).format(s=r["symbol"])
        lines.insert(1 if place else len(lines), _say(v, "buy", where=where, stop=_pct(v, r["stop_pct"], ".1f"), need=v.both(r["need"])))
    else:
        why = (cm.WHY if v.lang == "fr" else tx.SAID["en"]["why"]).get(r["state"], "")
        if why:
            lines.insert(1 if place else len(lines), _say(v, "local" if r["state"] == cm.LOCAL else "none", why=why))
    return "\n".join(lines)


def cards(picked: Sequence[Mapping[str, Any]], v: tx.Voice = tx.FRENCH, day: str = "", place: bool = False) -> str:
    """Les fiches des valeurs nommées, trois au plus."""
    out = [card(r, v, place) for r in picked[:MOST_CARDS]]
    out += [_say(v, "more", n=MOST_CARDS)] if len(picked) > MOST_CARDS else []
    return "\n\n".join(out + [_say(v, "note", day=jour(day))])


# ---------- Une section, et les six ----------

def _names(items: Sequence[str], v: tx.Voice, most: int = MOST_NAMES) -> str:
    said = ", ".join(items[:most])
    return _say(v, "others", names=said, n=len(items) - most) if len(items) > most else said


def _signals(mine: Sequence[Mapping[str, Any]], v: tx.Voice) -> List[str]:
    return [short_name(r, v) for r in mine if catalogue.buying(r) == "signal"]


def _near(mine: Sequence[Mapping[str, Any]], v: tx.Voice, most: int = 3) -> List[str]:
    ready = sorted((r for r in mine if catalogue.buying(r) == "proche" and not r["state"]), key=lambda r: -r["high"])
    return [_say(v, "at" if r["high"] < 0 else "at0", name=short_name(r, v), x=_pct(v, -r["high"], ".1f"))
            for r in ready[:most]]


def _moved(mine: Sequence[Mapping[str, Any]], v: tx.Voice, up: bool, most: int = 3) -> List[str]:
    """Les plus fortes hausses (ou baisses) de la séance, parmi les valeurs qui s'échangent vraiment."""
    moving = [r for r in mine if r["d1"] is not None and not r["pegged"] and not r["state"] and (r["d1"] > 0) == up and r["d1"]]
    moving.sort(key=lambda r: -r["d1"] if up else r["d1"])
    return [f"{short_name(r, v)} {_pct(v, r['d1'])}" for r in moving[:most]]


def _in(rows: Sequence[Mapping[str, Any]], section: str) -> List[Mapping[str, Any]]:
    return [r for r in rows if r["section"] == section]


def _places(mine: Sequence[Mapping[str, Any]], v: tx.Voice) -> str:
    """Où s'achètent les valeurs d'une section, les plus connues citées ; "" si aucune ne s'achète."""
    sold: Dict[str, List[str]] = {}
    for r in mine:
        kind = cm.LOCAL if r["state"] == cm.LOCAL else str(r["kind"]) if r["need"] is not None else ""
        if kind in SAID[v.lang]["sold"]:
            sold.setdefault(kind, []).append(str(r["symbol"]))
    ranked = sorted(sold.items(), key=lambda x: -len(x[1]))
    return str(tx.SAID[v.lang]["semi"]).join(SAID[v.lang]["sold"][k].format(names=_names(s, v, 4)) for k, s in ranked)


def section_text(seen: Mapping[str, Any], section: str, v: tx.Voice = tx.FRENCH, place: bool = False) -> str:
    """Une section : combien de valeurs, ses signaux, ses plus fortes variations, où
    elles s'achètent (en tête si la question le demande : `place`)."""
    mine, s = _in(seen["rows"], section), next(x for x in seen["sections"] if x["id"] == section)
    signals, near = _signals(mine, v), _near(mine, v, 5)
    lines = [_say(v, "one", name=v.section(section), followed=s["followed"], usable=s["usable"], rising=s["rising"],
                  falling=s["falling"], day=jour(s["day"])),
             _say(v, "sig", names=_names(signals, v)) if signals else _say(v, "sig0")]
    if section == acces.CRYPTO and not s["open"]:
        lines.append(_say(v, "regime", n=P.regime_sma))
    lines += [_say(v, "close_by", names=", ".join(near))] if near else []
    for key, up in (("best", True), ("worst", False)):
        moved = _moved(mine, v, up, 5)
        lines += [_say(v, key, names=", ".join(moved))] if moved else []
    where = _places(mine, v)
    if where:
        lines.insert(1 if place else len(lines), _say(v, "places", what=where))
    return "\n".join(lines)


def summary_text(seen: Mapping[str, Any], v: tx.Voice = tx.FRENCH) -> str:
    """Les six sections, une ligne chacune."""
    lines = [_say(v, "all", n=len(seen["rows"]), day=jour(seen["day"]))]
    for s in seen["sections"]:
        names = _signals(_in(seen["rows"], s["id"]), v)
        told = "n_signals" if len(names) > 1 else "a_signal" if names else "no_signal"
        lines.append(_say(v, "section", name=v.section(s["id"]), followed=s["followed"], usable=s["usable"],
                          rising=s["rising"], falling=s["falling"], signals=_say(v, told, n=len(names), names=_names(names, v, 4))))
    return "\n".join(lines + [_say(v, "ask")])


def signals_text(seen: Mapping[str, Any], chosen: Sequence[str], v: tx.Voice = tx.FRENCH) -> str:
    """Ce que la règle achèterait aujourd'hui, section par section."""
    lines = [_say(v, "signals", day=jour(seen["day"]))]
    for section in chosen:
        mine = _in(seen["rows"], section)
        names, near = _signals(mine, v), _near(mine, v)
        told = _say(v, "s_near", names=", ".join(near)) if near else ""
        lines.append(_say(v, "s_some", name=v.section(section), names=_names(names, v), near=told) if names
                     else _say(v, "s_none", name=v.section(section), near=told))
    return "\n".join(lines)


def movers_text(seen: Mapping[str, Any], chosen: Sequence[str], v: tx.Voice = tx.FRENCH) -> str:
    """Les plus fortes variations de la dernière séance, section par section."""
    nobody = _say(v, "nobody")
    return "\n".join([_say(v, "movers", day=jour(seen["day"]))] + [
        _say(v, "m_line", name=v.section(k), up=", ".join(_moved(_in(seen["rows"], k), v, True)) or nobody,
             down=", ".join(_moved(_in(seen["rows"], k), v, False)) or nobody) for k in chosen])


def answer(seen: Mapping[str, Any], question: str, v: tx.Voice = tx.FRENCH) -> str:
    """La réponse à une question sur les valeurs. `seen` : catalogue.view."""
    rows, flat = seen.get("rows") or [], a_plat(question)
    if not rows:
        return _say(v, "unread")
    picked, place = valeurs_noms.find(question, rows), asks_place(question)
    if picked:
        return cards(picked, v, seen["day"], place)
    named = tx.sections_in(question)
    if SIGNALS.search(flat) or CHOICE.search(flat) or (BUYING.search(flat) and not named):
        text = signals_text(seen, named or list(acces.SECTION_NAME), v)
    elif MOVERS.search(flat) and len(named) != 1:
        text = movers_text(seen, named or list(acces.SECTION_NAME), v)
    elif named:
        text = "\n\n".join(section_text(seen, k, v, place) for k in named)
    else:
        return summary_text(seen, v)
    return text + "\n" + _say(v, "note", day=jour(seen["day"]))


def main(argv: Optional[List[str]] = None) -> int:
    """Commande `valeurs` : résumé (défaut), une section, des valeurs nommées, ou « signaux »."""
    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Toutes les valeurs suivies, au même titre (information)")
    ap.add_argument("mots", nargs="*", help="valeurs (toyota or shib), section (devises), ou « signaux »")
    args = ap.parse_args(argv)
    gcfg = load_guard_config_from_env()
    memory = savoir.Memory(gcfg.savoir_db or savoir.DEFAULT_DB, readonly=True)
    try:
        local = catalogue.regional(memory.get(brvm.KEY), os.path.join(v29.FILES_DIR, "data_brvm"))
        seen = catalogue.view(memory.get(su.KEY), more=local)
    finally:
        memory.close()
    asked = " ".join(args.mots)
    named = valeurs_noms.find(asked, seen["rows"], listed=True)
    text = cards(named, day=seen["day"]) if named else answer(seen, asked)
    print(text.replace("**", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
