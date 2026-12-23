"""L'analyste par motifs (docs/ETUDE.md) : les règles de trading dites dans une
phrase, en français ou en anglais, ramenées aux briques de la liste fermée.

Pour chacune : le sens (achat ou vente), les nombres dits, et si la phrase
affirme vraiment la règle. Une règle niée, interdite, supposée, un indicateur
seulement nommé, une définition ou une nouvelle du marché n'en sont pas.

Le banc de phrases (tests/test_etude_phrases.py) dit ce qui doit être lu, et
ce qui ne doit pas l'être.
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional, Sequence, Tuple

from .etude_briques import AVERAGE, BRICKS, CASHES, CHANDELIER, OWN_ROLE, TOP, TRAILS, VOLUME
from .etude_lecture import (
    END,
    ENTRY_RX,
    EXIT_RX,
    GOES_ON,
    LEAVES,
    ROLES,
    TAKES,
    Line,
    motif,
    norm_of,
)

# ══════════════════════════════════════════════════════════════════════
# Le sens et la forme d'une phrase
# ══════════════════════════════════════════════════════════════════════

def num(s: str) -> float:
    """« 2,5 » ou « 2.5 » en nombre."""
    return float(s.replace(",", "."))


N = r"(?P<v>\d{1,3}(?:[.,]\d{1,2})?)"
PCT = r"\s*(?:%|pour\s*cent|pourcents?|percent)"
DAYS = r"(?:jours?|journ[ée]es?|days?|bougies?|candles?|s[ée]ances?|sessions?|p[ée]riodes?|periods?|barres?|bars?)"
WEEKS = r"(?:semaines?|weeks?)"
MONTHS = r"(?:mois|months?)"
ABOVE = (r"(?:au[\s-]dessus|au[\s-]del[àa]|\babove\b|\bover\b|sup[ée]rieur\w*|d[ée]pass\w*|franchi\w*"
         r"|crosses?\s+above|greater\s+than|higher\s+than|>)")
BELOW = (r"(?:en[\s-]dessous|au[\s-]dessous|\bdessous\b|\bsous\b|\bbelow\b|\bunder\b|inf[ée]rieur\w*"
         r"|crosses?\s+below|drops?\s+below|falls?\s+below|less\s+than|lower\s+than|<)")


def role_of(line: str, pos: int, prev: str = "") -> Optional[str]:
    """Achat ou vente : le mot de rôle le plus proche avant la règle dans sa
    phrase ; sinon le premier après ; sinon le dernier de ce qui précède
    (etude_lecture.context), si la phrase continue (pas de point, ou « et… »,
    « avec… »)."""
    start = max((m.end() for m in END.finditer(line, 0, pos)), default=0)
    stop = next((m.start() for m in END.finditer(line, pos)), len(line))
    before = [(m.end(), r) for rx, r in ROLES for m in rx.finditer(line, start, pos)]
    if before:
        return max(before)[1]
    after = [(m.start(), r) for rx, r in ROLES for m in rx.finditer(line, pos, stop)]
    if after:
        return min(after)[1]
    earlier = line[:start] if start else prev
    if not earlier.strip() or (END.search(earlier.rstrip()[-1:]) and not GOES_ON.match(line[start:pos])):
        return None
    begin = max((m.end() for m in END.finditer(earlier.rstrip()[:-1])), default=0)
    last = [(m.end(), r) for rx, r in ROLES for m in rx.finditer(earlier, begin)]
    return max(last)[1] if last else None


NOT_SAID = re.compile(r"\b(?:pas|aucune?|ni|sans|jamais|sauf|not|no|nor|never|without|unless|except\w*"
                      r"|don't|doesn't)\b")
# « jamais sans », « pas avant que », « not until » : une obligation, pas un refus.
STILL_SAID = re.compile(r"\b(?:jamais|pas|never|not)\s+(?:sans|without)\b|\b(?:until|avant\s+qu\w*|before"
                        r"|jusqu'à\s+ce\s+qu\w*)\b")
# Ce qui ouvre une autre idée : la négation d'avant ne porte plus (« pas de
# stop et j'achète… », « pas besoin d'indicateur, juste le RSI… »).
NEW_CLAUSE = re.compile(r"[:→]|\b(?:mais|but|plutôt|instead|however|par\s+contre)\b"
                        r"|,\s*(?:je|j'|on|il|elle|nous|vous|mon|ma|mes|ton|ta|tes|son|sa|ses|notre|nos|votre|vos"
                        r"|leurs?|i|we|you|they|my|your|our|their|juste|seulement|uniquement|simplement|only|just"
                        r"|simply)\b|\b(?:et|and|puis|then|ou|or)\s+(?:je|j'|on|il|elle|nous|vous|i|we|you|they)\b")
# Ce qui n'affirme rien : « peut-être RSI ou MACD » (le modèle de vision, essai
# du 22/12/2026 sur une vraie vidéo), « probablement », « maybe ».
HEDGE = re.compile(r"\b(?:peut[\s-]*[êe]tre|probablement|possiblement|vraisemblablement|[ée]ventuellement"
                   r"|semblen?t?|on\s+dirait|pourrai(?:en)?t|maybe|perhaps|possibly|probably|might|could"
                   r"|seems?|looks?\s+like)\b")
# Ce qui sépare les termes d'une énumération.
LIST_SEP = re.compile(r",|\(|\b(?:ou|et|or|and|ni|nor)\b")


def negated(line: str, pos: int) -> bool:
    """La règle dite à `pos` est-elle niée juste avant, dans sa phrase (« pas
    de MM, RSI, MACD », « ni le RSI ni le MACD », « sauf si le RSI… ») ? La
    négation porte sur toute l'énumération qu'elle ouvre : « Pas de moyennes
    mobiles, RSI, MACD, bandes de Bollinger discernables » (modèle de vision,
    essai du 22/12/2026 sur une vraie vidéo). Une supposition (« peut-être
    RSI ou MACD ») n'affirme pas davantage."""
    start = max((m.end() for m in END.finditer(line, 0, pos)), default=0)
    at = pos
    for _ in range(8):                             # les termes d'avant, tant qu'ils sont courts
        seps = list(LIST_SEP.finditer(line, start, at))
        if not seps or at - seps[-1].end() > 30 or len(line[seps[-1].end(): at].split()) > 4 \
                or NEW_CLAUSE.match(line, seps[-1].start()):
            break
        at = seps[-1].start()
    seg = line[max(start, at - 40): pos]
    cut = [m.end() for m in NEW_CLAUSE.finditer(seg)]
    seg = seg[cut[-1]:] if cut else seg
    return bool(NOT_SAID.search(seg) or HEDGE.search(seg)) and not STILL_SAID.search(seg)


# « N'achetez jamais quand… », « avoid buying when… » : la condition est celle où
# l'on n'agit PAS. « Je n'achète que si… », « never buy unless… » en est une où
# l'on agit.
_ACTS = r"(?:achet|ach[eè]t|vend|entr|sort|buy|sell|enter|exit)\w*"
FORBIDS = re.compile(r"\b(?:n'|ne\s+)" + _ACTS + r"\s+(?:pas|jamais)\b|\b(?:ne\s+)?(?:pas|jamais)\s+" + _ACTS
                     + r"|\b[ée]vite\w*\s+(?:d'|de\s+)" + _ACTS + r"|\bavoid\s+" + _ACTS
                     + r"|\b(?:never|don't|do\s+not|not)\s+" + _ACTS)
UNLESS = re.compile(r"\s*(?:\w+\s+){0,4}?(?:sans|avant|sauf|tant\s+que|unless|until|without|before)\b")
FORBIDDEN_BELOW = "la source interdit l'achat sous cette moyenne : lue comme l'achat au-dessus"


def forbidden(line: str, pos: int) -> bool:
    """La phrase interdit-elle d'agir dans la condition dite à `pos` ?"""
    start = max((m.end() for m in END.finditer(line, 0, pos)), default=0)
    last = None
    for last in FORBIDS.finditer(line, start, pos):
        pass
    if last is None or UNLESS.match(line, last.end()):
        return False
    between = line[last.end(): pos]
    return not any(rx.search(between) for rx, _r in ROLES)      # « ne vendez pas là : achetez quand… »


# Quelqu'un le fait : « j'utilise », « on place », « we use » ; « je vais vous
# expliquer le MACD » n'en fait rien.
DOES = re.compile(r"\b(?:utilis\w*|emploi\w*|employ\w*|pla[cç]\w*|mets|met|mettez|mettre|mettons|pose[rz]?|remont\w*"
                  r"|d[ée]plac\w*|laiss\w*|prot[ée]g\w*|s[ée]curis\w*|appliqu\w*|use|uses|using|placing|set|put|trail|move"
                  r"|let|protect\w*|apply)\b")
SIGNALS = re.compile(r"[^,.;:]{0,40}?\b(?:est|is|donne|gives|comme|as)\s+(?:un|une|a|an|mon|notre|my|our)\s+(?:\w+\s+){0,2}?"
                     r"(?:signal\s+(?:d'achat|de\s+vente|d'entr[ée]e|de\s+sortie)|(?:buy|sell|entry|exit)\s+signal)")
WHEN = re.compile(r"\b(?:quand|lorsqu\w*|si|d[èe]s\s+qu\w*|when\w*|if|once|as\s+soon\s+as)\b")
ACTION = motif(ENTRY_RX.pattern + rf"|\b(?:{LEAVES})\b")
# « Le stop suiveur est un ordre… », « le RSI mesure… », « a été inventé » : une
# définition ou de l'histoire, pas une règle.
DEFINES = re.compile(r"[^,.;:]{0,40}?\b(?:(?:est|sont|is|are|was|were)\s+(?:un|une|des|le|la|les|l'|a|an|the|one)\b"
                     r"|(?:mesure\w*|measures?|permet\w*|allows?|d[ée]signe\w*|consiste\w*|a\s+[ée]t[ée]|sert\s+[àa]"
                     r"|was\s+\w+ed|refers?\s+to)\b)")


def used(line: str, pos: int, prev: str) -> bool:
    """Une règle dite sans aucun nombre (« au golden cross », « avec un stop
    suiveur ») n'en est une que si la source s'en sert : quelqu'un le fait, un
    achat ou une vente l'annonce (avant elle, ou après « quand… »), ou le
    titre de sa liste. Un indicateur seulement nommé, défini ou raconté n'est
    pas une règle (essai du 23/12/2026 sur la bibliothèque du propriétaire :
    « MACD ; », « Trailing Stop Engine »)."""
    start = max((m.end() for m in END.finditer(line, 0, pos)), default=0)
    stop = next((m.start() for m in END.finditer(line, pos)), len(line))
    before, after = line[start:pos], line[pos:stop]
    if SIGNALS.match(after):
        return True
    if DEFINES.match(after):
        return False
    if ACTION.search(before) or DOES.search(before):
        return True
    if ACTION.search(after):
        return bool(WHEN.search(before))
    return not TAKES_ONLY.search(before) and role_of(line, pos, prev) is not None


TAKES_ONLY = motif(TAKES)
# Ce qui donne son sens à un MACD (« croise », « haussier », « au-dessus »).
MOVES = re.compile(r"crois\w*|coup\w*|\bcross\w*|hauss\w*|baiss\w*|bull\w*|bear\w*|positi\w*|n[ée]gati\w*|" + ABOVE + "|" + BELOW)
# Ce qui fait d'un indicateur une condition : un côté, un croisement, une
# cassure, un filtre, une obligation.
SENSE = re.compile(MOVES.pattern + r"|\bcass\w*|\bbreak\w*|plus\s+(?:hauts?|bas)\b|\bhighest\b|\blowest\b|\bhighs?\b|\blows?\b"
                   r"|\bsommets?\b|\bcreux\b|r[ée]sistances?|touch\w*|rebond\w*|bounc\w*|retour\w*|retest\w*|surven\w*"
                   r"|surach\w*|oversold|overbought|filtr\w*|\bfilter\w*|\btendances?\b|\btrends?\b|\bsens\b|direction\w*"
                   r"|condition\w*|obligatoire\w*|\brequi(?:s\w*|red)\b|\bdoi(?:t|vent)\b|\bmust\b")
# La légende d'un graphique : un indicateur, ses réglages et le cours qu'il
# suit (« SMA 200 close 0 », « RSI 14 clôture », « BB 20 SMA close 2 »).
LEGEND = motif(r"\b(?:sma|ema|wma|rma|smma|hma|vwma|ma|mm|mme|mms|rsi|bb|macd|stoch\w*|cci|roc|mom|average|exponential|simple"
               r"|moyenne|mobile|exponentielle|bollinger|bands?|bandes?)\b[\s\d(,;:.-]{1,16}(?:sma\s+|ema\s+)?"
               r"(?:close|cl[ôo]ture|open|ouverture|hl2|hlc3|ohlc4)\b")


def shown(line: str, pos: int, prev: str) -> bool:
    """L'indicateur n'est-il que montré, avec ses réglages ? « SMA 200 close
    0 » au coin d'un graphique, « Donchian 20 » dans une liste, « voici la
    moyenne mobile 200 » : rien ne dit quoi en faire, ce n'est pas une règle
    (essai du 23/12/2026 : 17 légendes sur 22 étaient lues comme des achats)."""
    start = max((m.end() for m in END.finditer(line, 0, pos)), default=0)
    stop = next((m.start() for m in END.finditer(line, pos)), len(line))
    said = line[start:stop]
    if SENSE.search(said):
        return False
    return bool(LEGEND.search(said)) or not (ACTION.search(said) or DOES.search(said)
                                             or role_of(line, pos, prev) is not None)


# Une nouvelle : ce que le prix a fait, pas ce qu'il faut faire.
FACT = re.compile(r"\b(?:a|ont|avai(?:en)?t|vien(?:nen)?t\s+de|has|have|had|just)\s+(?:\w+\s+)?(?:atteint|touch\w+|cass\w+"
                  r"|franchi\w*|d[ée]pass\w*|battu|reached|hit|broken|broke|crossed|touched|made|set|closed)\b"
                  r"|\b(?:hit|reached|touched|broke)\b|\b(?:hier|yesterday|last\s+week|(?:la\s+semaine|le\s+mois)\s+derni\w*"
                  r"|aujourd'hui|today)\b")


def affirmed(kind: str, said: Dict[str, bool], line: str, pos: int, prev: str) -> bool:
    """Ce que les motifs reconnaissent est-il une règle que la source donne ?
    Ni niée, ni interdite, ni seulement nommée ou montrée, ni une nouvelle du
    marché."""
    if negated(line, pos) or forbidden(line, pos):
        return False
    if not any(said.values()):
        return used(line, pos, prev)
    if BRICKS[kind].role == "entree" and FACT.search(line) and role_of(line, pos, prev) is None:
        return False
    return kind in OWN_ROLE or not shown(line, pos, prev)


# ══════════════════════════════════════════════════════════════════════
# Un détecteur par famille d'indicateurs
# ══════════════════════════════════════════════════════════════════════

Found = Tuple[str, Dict[str, float], Dict[str, bool], int, str]   # brique, paramètres, dits, position, note


def _all(params: Dict[str, float]) -> Dict[str, bool]:
    return {k: True for k in params}


THRESH = r"\s*(?:les?\s+|la\s+|the\s+|a\s+|de\s+|des\s+|à\s+|level\s+|niveau\s+|zone\s+(?:des?\s+)?)?(\d{1,2})\b(?!\s*%)"


# Un autre sujet que l'indicateur dont on parle.
SUBJECT = motif(r"prix|cours|cl[ôo]ture|price|close|moyennes?|averages?|\bmacd\b|bollinger|volumes?|stop|\bma\b|\bmm\b")


def _rsi_again(t: str, start: int, stop: int, period: float, said_p: bool) -> List[Found]:
    """Le second seuil d'une même phrase : « … sous 30 et je vends quand il
    dépasse 70 » parle encore du RSI."""
    end = next((m.start() for m in END.finditer(t, start)), len(t))
    seg = t[start: min(stop, end, start + 110)]
    lo, hi = re.search(BELOW + THRESH, seg), re.search(ABOVE + THRESH, seg)
    pick = min((x for x in (lo, hi) if x), key=lambda x: x.start(), default=None)
    if pick is None or SUBJECT.search(seg[: pick.start()]):
        return []
    role, seuil = role_of(t, start + pick.start()), float(pick.group(1))
    kind = "rsi_sous" if pick is lo and role == "entree" else "rsi_sortie" if pick is hi and role == "sortie" else ""
    q = {"jours": period, "seuil": seuil}
    return [(kind, q, {"jours": said_p, "seuil": True}, start + pick.start(), "")] if kind else []


def _rsi(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    said_rsi = list(re.finditer(r"\brsi\b", t))
    for n, m in enumerate(said_rsi):
        after = t[m.end(): m.end() + 90]
        period, said_p, rest = 14.0, False, after
        pm = re.match(r"\s*(?:\(\s*|de\s+|à\s+|sur\s+|on\s+|of\s+)?(\d{1,2})\s*(\)|p[ée]riodes?|periods?|jours?|days?"
                      r"|bougies?|candles?)?", after)
        if pm and (int(pm.group(1)) <= 25 or pm.group(2)):
            period, said_p, rest = float(pm.group(1)), True, after[pm.end():]
        lo, hi = re.search(BELOW + THRESH, rest), re.search(ABOVE + THRESH, rest)
        win = t[max(0, m.start() - 60): m.end() + 90]
        role = role_of(t, m.start(), prev)
        pick = min((x for x in (lo, hi) if x), key=lambda x: x.start(), default=None)
        if pick is not None:
            seuil = float(pick.group(1))
            if pick is lo:
                if role != "sortie":
                    out.append(("rsi_sous", {"jours": period, "seuil": seuil}, {"jours": said_p, "seuil": True},
                                m.start(), ""))
            elif role == "sortie" or (role is None and seuil >= 65):
                out.append(("rsi_sortie", {"jours": period, "seuil": seuil}, {"jours": said_p, "seuil": True},
                            m.start(), ""))
            else:
                out.append(("rsi_au_dessus", {"jours": period, "seuil": seuil}, {"jours": said_p, "seuil": True},
                            m.start(), ""))
            out += _rsi_again(t, m.end() + len(after) - len(rest) + pick.end(), said_rsi[n + 1].start()
                              if n + 1 < len(said_rsi) else len(t), period, said_p)
        elif re.search(r"surven\w*|oversold|survente", win) and role != "sortie":
            out.append(("rsi_sous", {"jours": period, "seuil": 30.0}, {"jours": said_p}, m.start(), ""))
        elif re.search(r"surach\w*|overbought", win):
            out.append(("rsi_sortie", {"jours": period, "seuil": 70.0}, {"jours": said_p}, m.start(), ""))
    return out


MA_RX = (
    motif(r"(?:moyennes?\s+mobiles?|moving\s+averages?)(?:\s+(?:simples?|exponentielles?|exponential|arithm\w+|rapides?"
          r"|lentes?|courtes?|longues?))?\s*(?:de\s+|à\s+|sur\s+|des\s+|of\s+)?\(?(\d{1,3})\b(?!\s*%|[.,]\d)"),
    motif(r"\b(?:(?:sma|ema|mme|mms|wma|mm)\s?-?\(?|ma-?\(?)(\d{1,3})\b(?!\s*%|[.,]\d)"),
    # « ma 50 » : « ma » est aussi « mon » ; après un article ou un sens, c'est une moyenne.
    motif(r"(?:\b(?:la|une|the|its|sa)|[<>]|\babove|\bbelow|\bover|\bunder)\s*ma\s(\d{1,3})\b(?!\s*%|[.,]\d)"),
    motif(r"\bmoyennes?\s+(?:rapides?|lentes?|courtes?|longues?)\s*(?:de\s+|à\s+|sur\s+)?\(?(\d{1,3})\b(?!\s*%|[.,]\d)"),
    motif(r"\b(\d{1,3})[\s-]*(?:jours?|days?|day|p[ée]riodes?|periods?|period|bougies?)?[\s-]*"
          r"(?:simple\s+|exponential\s+|weighted\s+)?(?:sma|ema|mme|mms|ma|moving\s+averages?|moyennes?\s+mobiles?)\b"),
    motif(r"(?<!\ben )\bmoyenne\s+(?:de\s+|à\s+|sur\s+|des\s+)?(\d{1,3})\s*(?:derni[eè]r\w*\s+)?"
          r"(?:jours?|p[ée]riodes?|s[ée]ances?|bougies?)\b"),
)
AND_NUM = re.compile(r"\s*(?:et|and|/|,)\s*(?:la\s+|the\s+|une\s+|a\s+)?(\d{1,3})\b(?!\s*%|[.,]\d)")


# « la moyenne 50 », sans « mobile » ni « jours » : retenue seulement face à
# une autre moyenne ou après un sens (« au-dessus de la moyenne 200 ») ; « en
# moyenne 50 trades » n'est pas une moyenne mobile.
BARE_MA = re.compile(r"(?<!\ben )\bmoyennes?\s+(\d{1,3})\b(?!\s*%|[.,]\d)")
DOWN = re.compile(BELOW + r"|baiss\w*|bearish|\bdown\b|vers\s+le\s+bas")


def _clause(t: str, start: int, stop: int) -> str:
    """Le texte de start à stop, coupé au prochain mot d'achat ou de vente :
    « … croise la MM50 et je vends quand elle repasse en dessous »."""
    cut = min((m.start() for rx, _r in ROLES for m in rx.finditer(t, start, stop)), default=stop)
    return t[start:cut]


# La moyenne d'autre chose que le prix : « le volume dépasse sa moyenne 20
# jours », « la moyenne mobile 14 du RSI ».
PRICE = r"\bprix\b|\bcours\b|cl[ôo]ture\w*|\bprices?\b|\bclose[sd]?\b|\bbougies?\b|\bcandles?\b"
OTHER = VOLUME + (r"|\bobv\b|\batr\b|volatilit\w*|\brsi\b|\bmacd\b|\badx\b|\bcci\b|stochasti\w*|\bspread\b"
                  r"|open\s+interest|\bfunding\b")
WHAT = re.compile(f"(?P<prix>{PRICE})|{OTHER}")
OF_OTHER = re.compile(r"\s*(?:jours?|days?|p[ée]riodes?|periods?|s[ée]ances?)?\s*(?:(?:du|des|de\s+la|de\s+l'|of\s+the|of|on\s+the"
                      r"|on)\s*(?:" + OTHER + r")|(?<=average )volume|(?<=averages )volume)")
OWNED = re.compile(r"\b(?:sa|its|leur|their)\s+(?:propre\s+|own\s+)?$")
CLAUSE = re.compile(r",(?!\d)|\b(?:et|and|mais|but|puis|then|avec|with|ou|or)\b")


def _of_price(t: str, start: int, stop: int) -> bool:
    """La moyenne dite entre start et stop est-elle celle du prix ? Ce qui lui
    est comparé est le dernier sujet de sa proposition ; de toute la phrase
    pour « sa » moyenne (« le volume monte et dépasse sa moyenne »)."""
    if OF_OTHER.match(t, stop):
        return False
    begin = max((m.end() for m in END.finditer(t, 0, start)), default=0)
    if not OWNED.search(t[begin:start]):
        begin = max((m.end() for m in CLAUSE.finditer(t, begin, start)), default=begin)
    last = None
    for last in WHAT.finditer(t, begin, start):
        pass
    return last is None or bool(last.group("prix"))


def _ma_mentions(t: str) -> List[Tuple[int, int, float]]:
    seen: Dict[int, Tuple[int, int, float]] = {}

    def add(m: re.Match, n: float) -> None:
        seen[m.start(1)] = (m.start(), m.end(), n)
        more = AND_NUM.match(t, m.end())
        if more and 2 <= float(more.group(1)) <= 400:
            seen[more.start(1)] = (more.start(), more.end(), float(more.group(1)))

    def new(m: re.Match) -> bool:
        return 2 <= float(m.group(1)) <= 400 and not any(abs(m.start(1) - s) < 3 for s in seen)
    for rx in MA_RX:
        for m in rx.finditer(t):
            if new(m):
                add(m, float(m.group(1)))
    bare = [m for m in BARE_MA.finditer(t) if new(m)]
    for m in bare:
        sided = re.search(ABOVE + "|" + BELOW, t[max(0, m.start() - 25): m.start()])
        if seen or len(bare) >= 2 or sided or AND_NUM.match(t, m.end()):
            add(m, float(m.group(1)))
    return sorted(x for x in seen.values() if _of_price(t, x[0], x[1]))


def _ma(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    ms = _ma_mentions(t)
    golden = re.search(r"golden\s+cross|croix\s+(?:dor[ée]e|d'or)", t)
    death = re.search(r"death\s+cross|croix\s+de\s+la\s+mort", t)
    cross = re.search(r"croise\w*|croisement|crossover|\bcross(?:es|ing)?\b", t)
    distinct = sorted({n for _a, _b, n in ms})
    pair = {"courte": distinct[0], "longue": distinct[1]} if len(distinct) >= 2 else {}
    if golden:
        out.append(("croisement_moyennes", pair or {"courte": 50.0, "longue": 200.0}, _all(pair), golden.start(), ""))
    if death:
        out.append(("croisement_inverse", pair or {"courte": 50.0, "longue": 200.0}, _all(pair), death.start(), ""))
    if golden or death:
        return out
    used: set = set()
    if cross and pair:
        down = DOWN.search(_clause(t, cross.start(), cross.end() + 40))
        role = role_of(t, cross.start(), prev)
        kind = "croisement_inverse" if (role == "sortie" or down) else "croisement_moyennes"
        out.append((kind, pair, _all(pair), cross.start(), ""))
        return out
    for (a0, a1, na), (b0, b1, nb) in zip(ms, ms[1:]):
        gap = t[a1:b0]
        if len(gap) > 50 or re.search(r"\d", gap) or na == nb:
            continue
        role = role_of(t, a0, prev)
        q = {"courte": min(na, nb), "longue": max(na, nb)}
        over, under = re.search(ABOVE, gap), re.search(BELOW, gap)
        if na > nb:                                    # « la MM200 sous la MM50 » : la même chose, à l'envers
            over, under = under, over
        if re.search(r"\bcoupe\w*\b", gap) and na < nb:  # « la EMA 9 coupe la EMA 21 vers le haut »
            down = DOWN.search(_clause(t, b1, b1 + 30))
            out.append(("croisement_inverse" if down or role == "sortie" else "croisement_moyennes", q, _all(q), a0, ""))
        elif over and role != "sortie":
            out.append(("croisement_moyennes", q, _all(q), a0, ""))
        elif under and role == "sortie":
            out.append(("croisement_inverse", q, _all(q), a0, ""))
        elif not (over or under):
            continue
        used |= {na, nb}                               # l'une face à l'autre : aucune face au prix
    for a0, a1, n in ms:
        if n in used:
            continue
        before = t[max(0, a0 - 45): a0]
        ab = [x.end() for x in re.finditer(ABOVE, before)]
        be = [x.end() for x in re.finditer(BELOW, before)]
        dirn = None if not (ab or be) else ("above" if max(ab, default=-1) > max(be, default=-1) else "below")
        role = role_of(t, a0, prev)
        mean = re.search(r"retour|back\s+(?:above|to)|revert\w*|mean\s+reversion", t[max(0, a0 - 60): a1 + 30])
        if role == "sortie":
            kind = "retour_moyenne" if (dirn == "above" or mean) else "sous_moyenne"
            out.append((kind, {"jours": n}, {"jours": True}, a0, ""))
        elif forbidden(t, a0):
            if dirn == "below":                        # « n'achetez jamais sous la moyenne 200 »
                out.append(("moyenne_au_dessus", {"jours": n}, {"jours": True}, a0, FORBIDDEN_BELOW))
        elif dirn != "below":
            note = "" if dirn == "above" else "lue comme filtre de tendance (prix au-dessus de la moyenne)"
            out.append(("moyenne_au_dessus", {"jours": n}, {"jours": True}, a0, note))
    return out


def _macd(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    for m in re.finditer(r"\bmacd\b", t):
        nums = re.match(r"\s*\(?\s*(\d{1,2})\s*[,;/ ]\s*(\d{1,2})\s*[,;/ ]\s*(\d{1,2})", t[m.end(): m.end() + 40])
        q = {"rapide": float(nums.group(1)), "lente": float(nums.group(2)), "signal": float(nums.group(3))} \
            if nums else {}
        said = _clause(t, m.end(), min(len(t), m.end() + 60))
        if not nums and not MOVES.search(t[max(0, m.start() - 25): m.start()] + " " + said):
            continue                                   # « j'utilise le MACD » : aucun sens dit
        role = role_of(t, m.start(), prev)
        bear = DOWN.search(said)
        kind = "macd_baissier" if role == "sortie" or (bear and role != "entree") else "macd_haussier"
        out.append((kind, q, _all(q), m.start(), ""))
    return out


BAND = re.compile(r"\bband(?:es?|s)?\s+(?:de\s+bollinger\s+)?(?:du\s+)?(?P<a>bas(?:se)?|haute?|inf[ée]rieure|sup[ée]rieure)\b"
                  r"|\b(?P<b>lower|upper|bottom|top)\s+(?:bollinger\s+)?band")
LOWER, UPPER = re.compile(r"\bbas(?:se)?\b|inf[ée]r|lower|bottom"), re.compile(r"\bhaute?\b|sup[ée]r|upper|\btop\b")


def _side(t: str, m: re.Match, prev: str) -> str:
    """La bande que dit l'achat : la bande nommée avec un achat, sinon le côté
    dit près de « Bollinger » ; "" si aucune : rien n'est deviné."""
    bands = [x for x in BAND.finditer(t) if role_of(t, x.start(), prev) != "sortie"]
    if bands:
        return "basse" if LOWER.search(bands[0].group(0)) else "haute"
    win = t[max(0, m.start() - 50): m.end() + 60]
    low, high = LOWER.search(win) or re.search(BELOW, win), UPPER.search(win) or re.search(ABOVE + r"|cassure|breakout", win)
    return "" if bool(low) == bool(high) else "basse" if low else "haute"


def _bollinger(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    for m in re.finditer(r"bollinger", t):
        win = t[max(0, m.start() - 50): m.end() + 60]
        nums = [num(x) for x in re.findall(r"(?<![\d.,])(\d{1,3}(?:[.,]\d)?)(?![\d])", t[m.end(): m.end() + 50])]
        q: Dict[str, float] = {}
        for x in nums:
            if "jours" not in q and x == int(x) and 5 <= x <= 100:
                q["jours"] = x
            elif "jours" in q and "ecarts" not in q and 1 <= x <= 4:
                q["ecarts"] = x
        role = role_of(t, m.start(), prev)
        if role == "sortie":
            if re.search(r"milieu|m[ée]dian\w*|middle|centrale|moyenne|\bmean\b|basis", win):
                out.append(("retour_moyenne", {"jours": q.get("jours", 20.0)}, {"jours": "jours" in q}, m.start(), ""))
            continue
        side = _side(t, m, prev)
        if side:
            out.append((f"bollinger_{side}", q, _all(q), m.start(), ""))
    return out


MA_WORDS = re.compile(r"moyenne|average|\b(?:sma|ema|mm|ma)\b")
BREAK_RX = (
    motif(r"(?:cassure|cass[ée]\w*|casse|breakout|break(?:s|ing)?(?:\s*out|\s+above)?|plus\s+hauts?|highest(?:\s+high)?"
          r"|new\s+highs?|highs?\s+(?:of|over)\s+the\s+(?:last|past|previous)|\bsommets?|donchian"
        r"|r[ée]sistance)(?P<gap>[^\d]{0,45}?)(?P<n>\d{1,3})\s*(?:derni[eè]r\w*\s+|last\s+|past\s+|previous\s+"
        r"|pr[ée]c[ée]dent\w*\s+)?(?P<u>" + DAYS + "|" + WEEKS + ")"),
    motif(r"(?P<n>\d{1,3})[\s-]*(?P<u>" + DAYS + "|" + WEEKS + r")[\s-]*(?P<gap>)(?:highs?|breakout|plus\s+haut"
        r"|cassure|donchian)"),
    motif(r"donchian(?P<gap>\D{0,12}?)(?P<n>\d{1,3})\b(?P<u>)"),
)
LOW_RX = (
    motif(r"(?:plus\s+bas|lowest(?:\s+low)?|lows?\s+(?:of|over)\s+the\s+(?:last|past|previous)|creux|canal\s+bas)"
        r"(?P<gap>[^\d]{0,45}?)(?P<n>\d{1,3})\s*(?:derni[eè]r\w*\s+|last\s+|past\s+|previous\s+"
        r"|pr[ée]c[ée]dent\w*\s+)?(?P<u>" + DAYS + "|" + WEEKS + ")"),
    motif(r"(?P<n>\d{1,3})[\s-]*(?P<u>" + DAYS + "|" + WEEKS + r")[\s-]*(?P<gap>)(?:lows?|plus\s+bas)"),
)


def _days(m: re.Match) -> float:
    n = float(m.group("n"))
    return n * 7 if re.match(WEEKS, m.group("u") or "", re.I) else n


STOP_LOW = "stop placé sous un plus bas : lu comme une vente sous ce plus bas"


def _channels(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    for rx in BREAK_RX:
        for m in rx.finditer(t):
            if MA_WORDS.search(m.group("gap") or "") or re.search(r"\bbas\b|\blow", m.group("gap") or ""):
                continue
            if role_of(t, m.start(), prev) != "sortie":
                out.append(("cassure", {"jours": _days(m)}, {"jours": True}, m.start(), ""))
    for rx in LOW_RX:
        for m in rx.finditer(t):
            if MA_WORDS.search(m.group("gap") or ""):
                continue
            stop = re.search(r"\bstop\b[^.;!?]{0,60}$", t[: m.start()])
            if stop or role_of(t, m.start(), prev) == "sortie":
                out.append(("canal_bas", {"jours": _days(m)}, {"jours": True}, m.start(), STOP_LOW if stop else ""))
    return out


STOP_WORD = r"(?:stop[\s-]*loss|stop[\s-]*suiveur|stop[\s-]*glissant|trailing[\s-]*stop|stop|\bsl\b)"
VOLA = r"\s*(?:x|×|fois)?\s*(?:l'|le\s+|la\s+|les?\s+|the\s+)?(?:atr|volatilit\w*)"
# L'écart ne passe pas un autre « stop » : dans « jamais de stop serré, mon
# stop est à 8 % », le 8 % est celui du second.
STOP_PCT = motif(STOP_WORD + r"(?P<gap>(?:(?!stop)[^\d]){0,35}?)" + N + PCT)
STOP_VOL = motif(STOP_WORD + r"(?P<gap>(?:(?!stop)[^\d]){0,40}?)" + N + VOLA)
# « a 2% stop loss », « a 3 ATR trailing stop » : l'anglais met le nombre avant.
PCT_STOP = motif(N + PCT + r"[\s-]*(?P<gap>)(?:hard\s+|initial\s+|fixed\s+|trailing[\s-]*)?stop\b")
VOL_STOP = motif(N + r"\s*(?:x|×)?\s*atr[\s-]*(?P<gap>)(?:hard\s+|initial\s+|fixed\s+|trailing[\s-]*)?stop\b")
TOO = motif(r"(?<!pas )\btrop\b|(?<!not )\btoo\b")
VOL_ONLY = motif(N + r"\s*(?:x|×|fois)\s*(?:l'|le\s+|la\s+|les?\s+|the\s+)?(?:atr|volatilit\w*)")
TRAIL_WORD = motif(TRAILS + "|" + CHANDELIER)


def _stops(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    taken: List[int] = []
    for rx, unit in ((STOP_PCT, "pourcent"), (STOP_VOL, "multiple"), (PCT_STOP, "pourcent"), (VOL_STOP, "multiple")):
        for m in rx.finditer(t):
            if any(abs(m.start("v") - s) < 3 for s in taken) or TOO.search(t[m.end(): m.end() + 20]):
                continue                               # déjà lu ; ou « un stop à 2 % est trop serré »
            trailing = TRAIL_WORD.search(t[max(0, m.start() - 25): m.end()])
            kind = ("suiveur_" if trailing else "stop_") + ("pourcentage" if unit == "pourcent" else "volatilite")
            out.append((kind, {unit: num(m.group("v"))}, {unit: True}, m.start(), ""))
            taken.append(m.start("v"))
    if re.search(r"\bstop|\bsl\b|" + CHANDELIER, t):
        for m in VOL_ONLY.finditer(t):
            if not any(abs(m.start("v") - s) < 3 for s in taken):
                trailing = TRAIL_WORD.search(t)
                kind = "suiveur_volatilite" if trailing else "stop_volatilite"
                out.append((kind, {"multiple": num(m.group("v"))}, {"multiple": True}, m.start(), ""))
    if not any(k.startswith("suiveur") for k, *_r in out):
        m = TRAIL_WORD.search(t)
        if m and re.search(r"stop|trailing|" + CHANDELIER, t):
            out.append(("suiveur_volatilite", {}, {}, m.start(), "pas de réglage dit : valeur usuelle"))
    return out


VAGUE = r"objectifs?|targets?|cibles?"       # d'une vente, d'un rendement annuel, d'un poids de portefeuille…
TARGET_WORD = rf"(?:take[\s-]*profits?|prises?\s+de\s+(?:profits?|b[ée]n[ée]fices?)|{CASHES}|\btp\d?\b|{VAGUE})"
TGT_PCT = motif(rf"(?P<w>{TARGET_WORD})(?P<gap>[^\d]{{0,30}}?)" + N + PCT)
# « Je vends à +10 % », « sell when the trade is up 10% ».
SELL_UP = motif(rf"\b(?:{LEAVES})(?P<gap>[^.;!?\d]{{0,40}}?)(?:\+\s*|\bup\s+(?:by\s+)?|\ben\s+gain\s+de\s+)" + N + PCT)
NOT_A_SALE = motif(r"rendement|returns?\b|volatil\w*|allocation|poids|weights?|gagner|earn|performance|croissance|growth"
                   r"|\brc\b|annuel\w*|mensuel\w*|annual\w*|monthly|yearly|par\s+(?:an|mois|semaine|jour|ann[ée]e)\b"
                   r"|(?:per|a|each|every)\s+(?:year|month|week|day)\b|chaque\s+(?:mois|ann[ée]e|semaine|jour)")
TRADED = motif(r"\b(?:mon|ton|votre|notre|son|my|your|our|his|her)\s+(?:\w+\s+){0,2}?(?:objectif|target|cible)|\btrades?\b"
               r"|positions?\b|\bstop|\bprix\b|\bcours\b|\bprice\b|take[\s-]*profit|b[ée]n[ée]fices?|\bgains?\b|profits?\b")


def _sale(t: str, m: re.Match, prev: str) -> bool:
    """Un objectif en pourcentage est-il une vente ? « Objectif de rendement
    de 10 % par an », « Target weight = 20 % » n'en sont pas ; un mot vague
    demande que la phrase, ou celle d'avant, parle d'un trade."""
    if NOT_A_SALE.search(t[m.start(): m.end() + 25]):
        return False
    vague = re.match(VAGUE, m.group("w"))
    around = t + " " + prev
    return not vague or bool(TRADED.search(around) or any(rx.search(around) for rx, _r in ROLES))


RR = motif(r"(?:risques?[\s/-]*(?:rendement|r[ée]compense|gain)s?|risk[\s/-]*(?:to[\s-]*)?reward|\br\s*[:/]\s*r\b"
         r"|\brrr?\b|ratio)(?P<gap>[^\d]{0,25}?)1\s*(?:[:/]|pour|for|to|sur)\s*" + N)
RR_MULT = motif(N + r"\s*(?:r\b|fois\s+(?:le\s+|mon\s+|votre\s+|ton\s+|son\s+|notre\s+)?risque"
                  r"|times\s+(?:the\s+|my\s+|your\s+|our\s+)?risk)")


def _targets(t: str, prev: str) -> List[Found]:
    out: List[Found] = [("objectif_pourcentage", {"pourcent": num(m.group("v"))}, {"pourcent": True}, m.start(), "")
                        for m in [x for x in TGT_PCT.finditer(t) if _sale(t, x, prev)] + list(SELL_UP.finditer(t))]
    out += [("objectif_r", {"multiple": num(m.group("v"))}, {"multiple": True}, m.start(), "")
            for m in RR.finditer(t)]
    if not out and (re.search(TARGET_WORD, t) or EXIT_RX.search(t)):
        out += [("objectif_r", {"multiple": num(m.group("v"))}, {"multiple": True}, m.start(), "")
                for m in RR_MULT.finditer(t)]
    return out


DUR_RX = (
    motif(rf"\b(?:{LEAVES}|garde\w*|conserve\w*|hold\w*)(?P<gap>[^\d]{{0,40}}?)"
          r"(?:apr[èe]s|after|au\s+bout\s+(?:de|d')|pendant|for|during)\s*(?P<n>\d{1,3})\s*(?P<u>" + DAYS + "|" + WEEKS
          + ")"),
    motif(r"(?:apr[èe]s|after|au\s+bout\s+de)\s*(?P<n>\d{1,3})\s*(?P<u>" + DAYS + "|" + WEEKS + r")(?P<gap>[^\d]{0,30}?)"
          rf"\b(?:{LEAVES})"),
)


def _duration(t: str, prev: str) -> List[Found]:
    return [("duree", {"jours": _days(m)}, {"jours": True}, m.start(), "") for rx in DUR_RX for m in rx.finditer(t)]


MOM_RX = motif(r"(?P<w>momentum|rate\s+of\s+change|\broc\b|force\s+relative|relative\s+strength|performance|rendement"
             r"|\breturns?\b|hausse|progression)(?P<gap>[^\d]{0,30}?)(?:sur|over|de|of|des|depuis)\s*"
             r"(?:les?\s+|the\s+)?(?:derni[eè]r\w*\s+|last\s+|past\s+)?(?P<n>\d{1,3})\s*(?P<u>" + DAYS + "|" + WEEKS
             + "|" + MONTHS + ")")
RET_MOM = motif(r"(?P<n>\d{1,3})[\s-]*(?P<u>" + DAYS + "|" + WEEKS + "|" + MONTHS + r")[\s-]*"
                r"(?P<w>momentum|rate\s+of\s+change|returns?\b|performance)")
POSITIVE = motif(r"positi\w*|>\s*0|sup[ée]rieur\w*\s+à\s+(?:z[ée]ro|0)|au[\s-]dessus\s+de\s+(?:z[ée]ro|0)"
               r"|above\s+(?:zero|0)|greater\s+than\s+(?:zero|0)|en\s+hausse")


def _momentum(t: str, prev: str) -> List[Found]:
    out: List[Found] = []
    for m in list(MOM_RX.finditer(t)) + list(RET_MOM.finditer(t)):
        win = t[max(0, m.start() - 40): m.end() + 40]
        if re.search(r"\brsi\b|index|indice", win) or role_of(t, m.start(), prev) == "sortie":
            continue
        strong = re.match(r"momentum|rate|roc|force|relative", m.group("w"))
        if not (strong or POSITIVE.search(win)):
            continue
        n = float(m.group("n"))
        u = m.group("u")
        n = n * 7 if re.match(WEEKS, u, re.I) else n * 30 if re.match(MONTHS, u, re.I) else n
        out.append(("momentum_positif", {"jours": n}, {"jours": True}, m.start(), ""))
    return out


# « Volume supérieur à sa moyenne 20 jours », « volume > 1,5 × MM20 », « 2 times
# the average volume ».
TIMES = motif(r"(?<![\d.,])(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:x\b|×|fois|times)|(?:x|×)\s*(\d{1,2}(?:[.,]\d{1,2})?)")
MORE = motif(ABOVE + r"|plus\s+(?:[ée]lev|fort|grand|important|gros)\w*\s+que|exc[eèé]d\w*|exceed\w*|(?:larger|bigger|more)\s+than")
VOL_DAYS = motif(rf"{AVERAGE}(?:\s+mobiles?)?\s*(?:\(|de\s+|des\s+|sur\s+|à\s+|of\s+|over\s+)?(?:les?\s+|the\s+|last\s+)*"
                 r"(?P<a>\d{1,3})\b(?!\s*(?:x\b|×|fois|times|%)|[.,]\d)"
                 r"|(?P<b>\d{1,3})[\s-]*" + DAYS + r"?[\s-]*(?:simple\s+|exponential\s+|moving\s+)*" + AVERAGE)


def _volume(t: str, prev: str) -> List[Found]:
    """Le volume au-dessus de sa moyenne ; « sous sa moyenne », « en hausse »
    ou une vente sur le volume ne se testent pas."""
    out: List[Found] = []
    for m in re.finditer(VOLUME, t):
        begin = max((x.end() for x in END.finditer(t, 0, m.start())), default=0)
        stop = next((x.start() for x in END.finditer(t, m.end())), len(t))
        after = t[m.end(): min(stop, m.end() + 90)]
        cut = CLAUSE.search(after, 3)
        after = after[: cut.start()] if cut and re.search(AVERAGE, after[: cut.start()]) else after
        before = t[max(begin, m.start() - 45): m.start()]
        where = after if re.search(AVERAGE, after) else before if re.search(AVERAGE + r"\s*(?:\w+\s+){0,2}$", before) else ""
        mean = re.search(AVERAGE, where)
        if not mean or role_of(t, m.start(), prev) == "sortie":
            continue
        times = TIMES.search(where)
        if not (MORE.search(where) or times) or re.search(BELOW, where):
            continue
        q: Dict[str, float] = {}
        days = VOL_DAYS.search(where)
        if days:
            q["jours"] = float(days.group("a") or days.group("b"))
        if times:
            q["fois"] = num(times.group(1) or times.group(2))
        out.append(("volume_fort", q, _all(q), m.start(), ""))
    return out


DETECTORS = (_rsi, _ma, _macd, _bollinger, _channels, _stops, _targets, _duration, _momentum, _volume)

# ══════════════════════════════════════════════════════════════════════
# Les notions du trading (aiguilleur)
# ══════════════════════════════════════════════════════════════════════

# Les notions qui disent qu'une source parle de trading. Des mots précis : un
# programme dit aussi « break », « return » ou « stop ».
CONCEPTS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("achat ou vente", motif(ENTRY_RX.pattern + "|" + EXIT_RX.pattern)),
    ("moyennes mobiles", motif(r"moyennes?\s+mobiles?|moving\s+averages?|golden\s+cross|croix\s+(?:dor[ée]e|de\s+la\s+mort)")),
    ("RSI", motif(r"\brsi\b|surachat|survente|oversold|overbought")),
    ("MACD", motif(r"\bmacd\b")),
    ("bandes de Bollinger", motif(r"bollinger")),
    ("cassure", motif(r"breakouts?\b|donchian|(?:cassure|casse|cass[ée]\w*|break\w*|franchi\w*)[^.;!?]{0,40}?" + TOP)),
    ("stop", motif(r"stop[\s-]*loss|stops?\s+suiveurs?|trailing[\s-]*stop|(?:mon|ton|votre|un|le|my|your|a|the)\s+stop\b")),
    ("objectif", motif(r"take[\s-]*profits?|risk[\s/&-]*(?:to[\s-]*)?reward|prises?\s+de\s+(?:profit|b[ée]n[ée]fice)"
                       r"|objectifs?\s+de\s+(?:gain|prix|profit|cours)|price\s+targets?")),
    ("volatilité", motif(r"\batr\b|average\s+true\s+range|volatilit\w*")),
    ("tendance", motif(r"tendances?\s+(?:haussi|baissi)\w*|suivi\s+de\s+tendance|(?:up|down)trends?\b|trend[\s-]*following"
                       r"|march[ée]s?\s+(?:haussi|baissi)\w*|(?:bull|bear)\w*\s+(?:market|trend)")),
    ("supports et résistances", motif(r"r[ée]sistances?\b|supports?\s+(?:et|and|level|majeur)|supply\s+(?:and|&|zone)"
                                      r"|offre\s+et\s+(?:de\s+)?(?:la\s+)?demande|order\s*blocks?\b")),
    ("bougies", motif(r"chandeliers?\s+japonais|candlesticks?\b|bougies?\b")),
    ("marchés", motif(r"\btrad(?:es?|er|ers|ing)\b|\bscalp\w*|\bforex\b|crypto\w*|bitcoin|\bbtc\b|\bbourses?\b"
                      r"|stock\s+market")),
)


def concepts(lines: Sequence[Line]) -> Dict[str, int]:
    """Les notions du trading dites dans la source, et sur combien de lignes."""
    norm = [norm_of(x) for x in lines]
    out = {name: sum(1 for t in norm if pattern.search(t)) for name, pattern in CONCEPTS}
    return {k: v for k, v in out.items() if v}
