"""Les alertes (docs/ETUDE.md) : ce qu'une source dit, et que le bot ne teste
pas tel quel. Promesse de gain, martingale, levier, stop absent ou serré,
cadence courte, risque par trade élevé.

Une alerte veut une phrase qui le conseille : « ne tradez jamais sans stop »,
« pas de martingale », « évitez le levier » disent le contraire, et n'en
donnent aucune (`refused`).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple

from . import trend_strategy as ts
from .etude_lecture import END, VENUES, Line, motif
from .etude_motifs import STOP_PCT, N, forbidden, negated, num
from .texte import fr, fr_plain

TIGHT = 10.0                         # frais aller-retour en % du risque : au-delà, stop serré
ROUND_TRIP = 2 * (ts.TrendParams().fee + ts.TrendParams().slippage) * 100   # 0,4 % : frais et glissement du bot

TF_CONTEXT = motif(r"bougies?|chandeliers?|candles?|candlesticks?|timeframes?|time\s+frames?|unit[ée]s?\s+de\s+temps"
                 r"|\but\b|graphiques?|charts?|scalp\w*|swing")
TF_RULES = (
    (motif(r"\b(?:m|min)(1|5|15|30)\b"), "m", True),
    (motif(r"\bh(1|2|4|6|8|12)\b"), "h", True),
    (motif(r"\b(1|3|5|15|30)\s*(?:min(?:ute)?s?|mn)\b"), "m", True),
    (motif(r"\b(1|2|4|6|8|12)\s*(?:h|heures?|hours?|hrs?|hourly)\b"), "h", True),
    (motif(r"\b(?:daily|journali[eè]re?s?|quotidien\w*|d1|1d|bougies?\s+(?:de\s+)?jour|en\s+jour)\b"), "1d", True),
    (motif(r"\b(?:weekly|hebdo\w*|w1|1w)\b"), "1w", True),
    (motif(r"\bscalp\w*"), "1m", False),
    (motif(r"\b(?:day[\s-]*trad\w*|intraday|intra[\s-]*journali\w*|intra[\s-]*day)\b"), "intraday", False),
)
# « BTC/USDT 1D Binance » : l'en-tête d'un graphique dit son unité de temps.
CHART_HEAD = motif(rf"\b\d{{1,3}}\s?(?:min|mn|[mhdw])[\s,·|-]{{0,3}}{VENUES}\b")
UNIT = {"m": (1, "min"), "h": (60, "h"), "d": (1440, "jour"), "w": (10080, "semaine")}   # minutes, nom


def _unit(code: str) -> Tuple[float, str]:
    m = re.fullmatch(r"(\d+)([mhdw])", code)
    if not m:
        return 720.0, code                        # « intraday » : une demi-journée
    minutes, name = UNIT[m.group(2)]
    return int(m.group(1)) * minutes, f"{m.group(1)} {name}"


def unit_name(code: str) -> str:
    """Une unité de temps en mots : « 5m » → « 5 min », « 1d » → « 1 jour »."""
    return _unit(code)[1]


def units_said(sig: Dict[str, Any]) -> List[str]:
    """Les unités de temps dites, la plus dite d'abord ; à égalité, la plus
    courte : une source multi-unités prend sa direction en 4 h et ses entrées
    en 5 min (vraie vidéo, 22/12/2026)."""
    return sorted(sig["unites"], key=lambda u: (-sig["unites"][u], _unit(u)[0]))


LEV_WORD = motif(r"effet\s+de\s+levier|levier|leverage")
LEV_RX = motif(r"(?:effet\s+de\s+levier|levier|leverage[d]?)(?P<gap>[^\d]{0,15}?)(?:x\s*|×\s*)?(\d{1,3})\s*(?:x|×|fois)?\b"
               r"(?!\s*(?:%|pour\s*cent|percent))")
LEV_X = (motif(r"\b[x×]\s?(\d{1,3})\b"), motif(r"\b(\d{1,3})\s?[x×](?!\s*(?:l'|le\s+|la\s+|les?\s+|the\s+)?"
                                            r"(?:atr|volatilit))"))
LEV_CONTEXT = motif(r"levier|leverage|marge|margin|futures?|perp\w*|contrats?\s+(?:à\s+terme|perp[ée]tuels?)|liquidat\w*")
MARTINGALE = motif(r"martingale|doubl\w+\s+(?:la\s+|sa\s+|ta\s+|votre\s+|ma\s+|notre\s+)?(?:mise|position|taille|lot)s?"
                 r"|doubl\w*\s+(?:the\s+|your\s+|my\s+)?(?:position|stake|size|lot|bet)s?"
                 r"|moyenn\w+\s+(?:à|a)\s+la\s+baisse|average\s+(?:down|your\s+losers)|averaging\s+down"
                 r"|renforc\w*\s+(?:(?:à|a|en)\s+(?:la\s+)?perte|(?:\w+\s+){0,2}?perdante?s?)"
                 r"|add\w*\s+to\s+(?:a\s+|your\s+)?los\w+|doubl\w*\s+down")
PROMISE = motif(r"garanti\w*|sans\s+(?:aucun\s+)?risques?|z[ée]ro\s+risque|risk[\s-]*free|guarantee\w*|\bno\s+risk"
              r"|jamais\s+perdre|ne\s+perd\w*\s+jamais|never\s+lose|argent\s+facile|easy\s+money|devenir\s+riche"
              r"|get\s+rich|[àa]\s+(?:coup\s+s[ûu]r|tous\s+les\s+coups)"
              r"|(?:works?|wins?|marche|fonctionne|gagne\w*)\s+(?:dans\s+|[àa]\s+)?(?:100|9\d)\s*%|(?:100|9\d)\s*%\s*(?:de\s+)?(?:r[ée]ussite|gagnant\w*|win\w*|taux\s+de\s+r[ée]ussite"
              r"|de\s+trades\s+gagnants|accuracy|pr[ée]cision)|(?:r[ée]ussite|win\s*rate|winrate|taux\s+de\s+r[ée]ussite"
              r"|accuracy|pr[ée]cision)\D{0,15}(?:100|9\d)\s*%")
NEGATION = motif(r"\b(?:pas|aucune?|rien|ni|personne\s+ne|not|no|nothing|nobody|isn't|aren't|doesn't|don't|can't|cannot"
                 r"|n'est|n'existe|ne\s+\w+\s+pas)\b|\bne\s+$")
# Dit après, avec un verbe : « une stratégie sans risque, ça n'existe pas ».
DENIED = motif(r"[^.;!?]{0,30}?(?:n'existe|n'est|ne\s+\w+\s+(?:pas|jamais)|isn't|aren't|(?:does|do)(?:n't|\s+not)|never)\b")
NO_STOP = motif(r"pas\s+(?:de|besoin\s+de)\s+stop|sans\s+stop|aucun\s+stop|jamais\s+de\s+stop|no\s+stop(?:[\s-]*loss)?"
              r"|without\s+(?:a\s+|any\s+)?stop|never\s+use\s+(?:a\s+)?stop|don'?t\s+(?:use|need)\s+(?:a\s+)?stop")
# Le stop dont parle la source, même quand aucune brique ne le dit (« juste
# au-dessus de ma bougie de réjection ») ; « la chasse aux stops » n'en est pas un.
STOP_SAID = motif(r"stop[\s-]*loss|(?<![\w-])sl\b|(?:mon|ton|votre|notre|son|leur|le|un|my|your|our|their|the|a)\s+"
                r"stop\b(?!\s*(?:hunt|des\s|de\s+chasse))|(?:plac\w*|mettre|mets|met|mettez|set|put)\s+"
                r"(?:[\w'-]+\s+){0,2}?stop\b|\bstop\s*:\s*\d")
TIGHT_STOP = motif(r"stop[\s-]*(?:loss\s+)?(?:[\w'-]+\s+){0,2}?(?:serr[ée]s?|tr[èe]s\s+courts?|courts?|petits?"
                 r"|r[ée]duits?|tight|small)\b|(?:tight|small|petits?|courts?)\s+stops?\b")
# « Pas de stop serré », « pas de stop loss à 2 % » : un stop précis est nié,
# pas tout stop.
QUALIFIED = motif(r"(?:[\s-]*loss)?\s+(?:(?:trop\s+|aussi\s+|tr[èe]s\s+|too\s+)?(?:serr|court|petit|r[ée]duit|large"
                r"|tight|small|wide|close)|(?:à|a|at|de|of)\s+\d)")
# L'outil de position d'un graphique : « Stop: 5,24 (0,122 %) » (écart de prix,
# puis le même en % du prix).
SHOWN_STOP = motif(r"\bstop\s*:?\s*\d{1,6}(?:[.,]\d+)?\s*[(（]\s*(?P<p>\d{1,2}(?:[.,]\d{1,3})?)\s*%?\s*[)）]")
RISK_RX = motif(r"(?:risque\w*|risk\w*)(?P<gap>[^\d]{0,25}?)" + N + r"\s*%\s*(?:du|de\s+(?:son|ton|votre|mon|notre"
              r"|leur)|of\s+(?:the\s+|your\s+|my\s+|our\s+)?|par\s+trade\s+|per\s+trade\s+)?\s*(?:capital|compte"
              r"|account|portefeuille|portfolio|[ée]quit[ée]|equity|trade)")


# ══════════════════════════════════════════════════════════════════════
# Ce que la source conseille, ce qu'elle refuse
# ══════════════════════════════════════════════════════════════════════

AVOID = motif(r"\b(?:[ée]vite\w*|[ée]viter|proscri\w*|bannis\w*|bannir|fuy\w*|fuir|oublie\w*|m[ée]fi\w*|d[ée]conseill\w*"
              r"|refus\w*|interdi\w*|laisse\w*\s+tomber|hors\s+de\s+question|avoid\w*|forget|stay\s+away\s+from"
              r"|out\s+of\s+the\s+question)\b[^.;!?:]{0,30}$")
# « Pas plus de 5x », « never use more than… » : une limite, donc un usage.
UP_TO = motif(r"\b(?:pas|jamais|not|no|never|don't)\s+(?:\w+\s+){0,3}?(?:plus|more|over|above|au[\s-]del[àa])\b")
SHUNNED = motif(r"\s*,?\s*(?:(?:est|sont|c'est|reste\w*|is|are|it's)\s+)?(?:à\s+(?:[ée]viter|proscrire|bannir|fuir)"
                r"|interdite?s?\b|ne\s+(?:marche\w*|fonctionne\w*)\s+(?:pas|jamais)|(?:doesn't|never)\s+works?"
                r"|(?:une\s+|a\s+)?(?:folie|erreur|mauvaise\s+id[ée]e|mistake|bad\s+idea)\b)")
# « Jamais sans stop », « pas de trade sans stop » : deux négations, une obligation.
NOT_WITHOUT = motif(r"\b(?:jamais|pas|aucune?|never|not|no|don't)\b[^.;!?:]{0,30}$")


def refused(t: str, a: int, b: int) -> bool:
    """La source refuse-t-elle ce qu'elle dit entre a et b ? « Je n'utilise pas
    de levier », « ne doublez jamais la mise », « évitez les stops trop
    serrés », « la martingale est à éviter »."""
    said = t[max((m.end() for m in END.finditer(t, 0, a)), default=0): a]
    if UP_TO.search(said):
        return False
    return negated(t, a) or forbidden(t, a) or bool(AVOID.search(said) or SHUNNED.match(t, b))


def without_stop(t: str) -> bool:
    """La phrase conseille-t-elle de trader sans stop ? Ni « pas de stop
    serré » (un stop précis est nié, pas tout stop), ni « jamais sans stop »."""
    for m in NO_STOP.finditer(t):
        said = t[max((e.end() for e in END.finditer(t, 0, m.start())), default=0): m.start()]
        if not QUALIFIED.match(t, m.end()) and not (
                m.group(0).startswith(("sans", "without")) and NOT_WITHOUT.search(said)) and not AVOID.search(said):
            return True
    return False


def signals() -> Dict[str, Any]:
    """Les signaux d'une source, avant de la lire."""
    return {"unites": Counter(), "levier": [], "levier_dit": False, "martingale": [], "promesse": [], "sans_stop": [],
            "risque": [], "stop_dit": [], "stop_serre": [], "stop_pct": [], "preuves": {}}


def notice(t: str, around: str, line: Line, sig: Dict[str, Any]) -> None:
    """Cadence, levier, martingale, promesses, stop, risque par trade : ce que
    dit une ligne (t, normalisée ; `around` : avec ses voisines), ajouté à sig."""
    def advised(rx: "re.Pattern[str]") -> List["re.Match[str]"]:
        return [m for m in rx.finditer(t) if not refused(t, m.start(), m.end())]
    t = t.replace("pas de temps", "unité  temps")          # une cadence, pas une négation (même longueur)
    for rx, unit, needs in TF_RULES:
        for m in advised(rx):
            if needs and not (TF_CONTEXT.search(around) or CHART_HEAD.search(t)):
                continue
            code = unit if unit in ("1d", "1w", "1m", "intraday") else f"{m.group(1)}{unit}"
            sig["unites"][code] += 1
            sig["preuves"].setdefault(f"unite:{code}", line.proof)
    spans = []
    for m in advised(LEV_RX):
        sig["levier"].append(float(m.group(2)))
        sig["preuves"].setdefault("levier", line.proof)
        spans.append(m.span())
    if LEV_CONTEXT.search(around):
        for rx in LEV_X:
            for m in advised(rx):
                if any(a <= m.start() < b for a, b in spans):
                    continue                       # déjà compté avec le mot « levier »
                sig["levier"].append(float(m.group(1)))
                sig["preuves"].setdefault("levier", line.proof)
                spans.append(m.span())
    if advised(LEV_WORD):
        sig["levier_dit"] = True
        sig["preuves"].setdefault("levier", line.proof)
    if advised(MARTINGALE):
        sig["martingale"].append(line.proof)
    if without_stop(t):
        sig["sans_stop"].append(line.proof)
    else:
        if any(not negated(t, m.start()) for m in STOP_SAID.finditer(t)):
            sig["stop_dit"].append(line.proof)
        if any("trop" not in m.group(0) and "too " not in m.group(0) for m in advised(TIGHT_STOP)):
            sig["stop_serre"].append(line.proof)          # « un stop trop serré saute » : une mise en garde
        for m in list(STOP_PCT.finditer(t)) + list(SHOWN_STOP.finditer(t)):
            v = num(m.group("v") if m.re is STOP_PCT else m.group("p"))
            if v > 0 and not negated(t, m.start()):
                sig["stop_pct"].append((v, line.proof))
    for m in PROMISE.finditer(t):
        if m.group(0).startswith(("jamais", "ne ", "never")) or not (
                NEGATION.search(t[max(0, m.start() - 25): m.start()]) or DENIED.match(t, m.end())):
            sig["promesse"].append(line.proof)
            break
    for m in advised(RISK_RX):
        if "plus" in m.group("gap") or "more" in m.group("gap") or not NEGATION.search(m.group("gap")):
            sig["risque"].append(num(m.group("v")))        # « ne risquez jamais plus de 2 % » en risque 2


# ══════════════════════════════════════════════════════════════════════
# Ce que le juge en dit
# ══════════════════════════════════════════════════════════════════════

LOSING = ("1m", "3m", "5m", "15m", "30m", "1h", "2h", "intraday")


def alerts(sig: Dict[str, Any], spec: Dict[str, Any], results: Optional[Dict[str, Any]]) -> List[Dict[str, str]]:
    """Ce que le juge signale : promesse, martingale, levier, stop absent ou
    serré, plusieurs réglages d'une même règle, cadence courte, risque par
    trade élevé."""
    out: List[Dict[str, str]] = []
    pv = sig["preuves"]

    def add(code: str, title: str, detail: str, proof: str = "") -> None:
        out.append({"code": code, "titre": title, "detail": detail, "preuve": proof})
    if sig["promesse"]:
        add("promesse", "Promesse de gain", "La source promet un gain ou un taux de réussite très élevé : aucune "
            "stratégie ne garantit un gain, et un taux de réussite ne dit rien du gain moyen par trade.",
            sig["promesse"][0])
    if sig["martingale"]:
        add("martingale", "Martingale", "Doubler la mise après une perte mène à la ruine sur une série de pertes "
            "(8 à 13 de suite sont normales pour le bot) ; le bot risque 1 % par trade, toujours. Non testé.",
            sig["martingale"][0])
    lev = [x for x in sig["levier"] if x >= 2]
    if lev or sig["levier_dit"]:
        x = f" (×{fr_plain(max(lev))})" if lev else ""
        add("levier", "Levier", f"La source parle de levier{x} : le bot trade au comptant, et aucun levier n'a passé "
            "son étude (docs/LEVIER.md). Testée sans levier.", pv.get("levier", ""))
    if sig["sans_stop"]:
        add("sans_stop", "Pas de stop", "La source dit de trader sans stop : le bot en exige un. Celui du bot (3 × la "
            "volatilité) est ajouté pour la tester.", sig["sans_stop"][0])
    elif spec.get("stop_ajoute") and sig.get("stop_dit"):
        add("stop_non_traduit", "Stop non traduit", "La source place son stop autrement qu'en pourcentage du prix ou en "
            "multiple de la volatilité (sous un creux, au-dessus d'une bougie, écart en points…) : aucune brique ne le "
            "dit. Celui du bot (3 × la volatilité) est ajouté pour la tester.", sig["stop_dit"][0])
    elif spec.get("stop_ajoute"):
        add("stop_absent", "Stop non dit", "La source ne donne pas de stop : celui du bot (3 × la volatilité) est "
            "ajouté pour la tester.")
    several = spec.get("reglages") or []
    if several:
        add("reglages", "Plusieurs réglages de la même règle", "La source dit la même règle avec plusieurs nombres ("
            + " ; ".join(t for x in several[:2] for t in x[:3]) + ") : elle décrit peut-être plusieurs stratégies, ou un "
            "réglage choisi après coup. La plus précise, puis la plus répétée, est testée ; chacune est greffée à part.")
    units = units_said(sig)
    if units:
        unit = units[0]
        if unit in LOSING:
            add("cadence", f"Cadence courte ({unit_name(unit)})", "5 min, 15 min et 1 h : toujours perdantes une fois "
                "les frais comptés (−1 % à −10 %, docs/BOT_TRADING_4H.md) ; plus court, les frais pèsent davantage. "
                "Testée ici en journalier, la cadence du bot.", pv.get(f"unite:{unit}", ""))
        elif unit.endswith("h"):
            add("cadence_4h", f"Cadence de {unit_name(unit)}", "En 4 h, le meilleur résultat mesuré : +44 % sur 9 ans, "
                "contre +1 165 % pour BTC conservé (docs/BOT_TRADING_4H.md). Testée ici en journalier, la cadence du "
                "bot.", pv.get(f"unite:{unit}", ""))
    risk = [x for x in sig["risque"] if x > 2]
    if risk:
        add("risque", "Risque par trade élevé", f"La source risque {fr_plain(max(risk))} % du capital par trade ; le "
            "bot garde 1 % (il faut s'attendre à des séries de 8 à 13 pertes). Testée avec 1 %.")
    w = (results or {}).get("frais")
    shown = min(sig.get("stop_pct") or [(0.0, "")], key=lambda x: (x[0] <= 0, x[0]))
    if w and w["poids_median"] > TIGHT:
        add("stop_serre", "Stop serré", f"Les frais aller-retour (0,4 %) mangent {fr(w['poids_median'], '.1f')} % du "
            f"risque d'un trade en médiane (stop à {fr(w['distance_mediane'], '.1f')} % du prix), contre 4,6 % pour "
            f"TrendGuard : au-delà de {fr(TIGHT, '.0f')} %, l'avantage s'efface.")
    elif shown[0] > 0 and ROUND_TRIP / shown[0] * 100 > TIGHT:      # le stop dit par la source, même non traduit
        add("stop_serre", "Stop serré", f"La source place son stop à {fr_plain(shown[0], 3)} % du prix : les frais "
            f"aller-retour (0,4 %) en mangent {fr(ROUND_TRIP / shown[0] * 100, '.0f')} % du risque d'un trade, contre "
            f"4,6 % pour TrendGuard ; au-delà de {fr(TIGHT, '.0f')} %, l'avantage s'efface.", shown[1])
    elif sig.get("stop_serre"):
        add("stop_serre", "Stop serré", "La source dit de placer un stop serré : plus le stop est proche du prix, plus "
            f"les frais aller-retour (0,4 %) pèsent sur le risque d'un trade (4,6 % pour TrendGuard) ; au-delà de "
            f"{fr(TIGHT, '.0f')} %, l'avantage s'efface.", sig["stop_serre"][0])
    return out
