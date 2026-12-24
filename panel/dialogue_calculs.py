"""Les calculs d'un message, faits par le code avant de le donner au modèle
local (panel/dialogue.py) : il calcule mal (0 % au banc du 20/12/2026), mais
recopie bien. « Et si 500 USDT perdent 8 % ? » lui arrive avec « 500 USDT −
8 % = 460 USDT ». Une question qui suit (« et 8 fois de suite ? ») reprend la
dernière somme de la conversation.
"""

from __future__ import annotations

import re
from typing import List, NamedTuple, Optional, Sequence

from trendguard.texte import en, fr_plain

MOST = 4                             # lignes de calculs par message, au plus
_N = r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)"
_END = r"(?![\d\u00a0\u202f]*\d)"    # le nombre est entier : « 24 » de « 2412 » n'en est pas un
_MONEY = r"(?:usdt|usdc|usd|\$|€|euros?|dollars?|f\s?cfa|xof|francs?(?:\s+cfa)?)(?![a-z])"
FIGURE = re.compile(rf"(?<![\w.,/])(\$\s?)?({_N}){_END}\s*(%|{_MONEY})?", re.I)
# Ce qui se compte (durées, positions, dates) n'est pas une somme : « 5 % en 30 jours » ne se multiplie pas.
COUNTED = re.compile(r"\s*(?:(?:h|e|er|[èe]mes?|x|j|min|heures?|jours?|minutes?|secondes?|mois|semaines?|ans?|ann[ée]es?|fois|"
                     r"positions?|cryptos?|achats?|ventes?|trades?|march[ée]s?|actions?|hours?|days?|weeks?|months?|"
                     r"years?|times?|assets?|markets?|purchases?|sales?)\b|/\s?\d)", re.I)
CHANGE = re.compile(rf"\b(?:de|from)\s+(?:\$\s?)?({_N}){_END}\s*(?:{_MONEY})?\s+(?:à|a|to)\s+(?:\$\s?)?({_N}){_END}", re.I)
SUM = re.compile(rf"(?<![\w.,/])({_N})(?:([x×*])|\s+([x×*÷/+\-−–])\s+)({_N}){_END}(?!\s*%)", re.I)
FOLLOWS = re.compile(r"\W*(?:et|ou|ok|sinon|and|or|what about)\b", re.I)            # la question suit la précédente
IN_A_ROW = re.compile(r"(?<![\w.,/])(\d{1,3})\s+(?:(?:fois|pertes?|times|losses|(?:achats?|trades?)(?:\s+perdants?)?|losing\s+trades?)"
                      r"\s+(?:de\s+suite|d['’]affil[ée]e|[àa]\s+la\s+suite|cons[ée]cuti(?:f|ve)s?|in\s+a\s+row)|"
                      r"(?:consecutive|straight)\s+loss(?:es)?)\b", re.I)
WINS = re.compile(r"\b(?:gagn|gain|mont|hauss|win|won|profit|ris|up\b)", re.I)
SIGNS = {"x": "×", "×": "×", "*": "×", "/": "÷", "÷": "÷", "+": "+", "-": "−", "−": "−", "–": "−"}


class Figure(NamedTuple):
    """Un nombre d'un message : sa valeur, « % », sa monnaie ou "", et s'il se compte."""
    value: float
    unit: str
    counted: bool


class _Pen:
    """Écrit les nombres dans la langue de la conversation."""

    def __init__(self, lang: str):
        self.fr = lang == "fr"

    def n(self, v: float, unit: str = "") -> str:
        digits = 2 if abs(v) >= 1 else 6
        text = fr_plain(v, digits) if self.fr else re.sub(r"(\.\d*?)0+$", r"\1", en(v, f",.{digits}f")).rstrip(".")
        return f"${text}" if unit == "$" and not self.fr else f"{text} {unit}".rstrip()

    def pct(self, p: float) -> str:
        return self.n(p) + (" %" if self.fr else "%")


def _value(raw: str, lang: str) -> float:
    raw = re.sub(r"[ \u00a0\u202f]", "", raw)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw) and (lang != "fr" or raw.count(",") > 1 or "." in raw):
        raw = raw.replace(",", "")                     # « 1,000.50 »
    return float(raw.replace(",", "."))


def figures(message: str, lang: str = "fr") -> List[Figure]:
    """Les nombres d'un message, chacun avec son unité."""
    out = []
    for m in FIGURE.finditer(message or ""):
        value, unit = _value(m[2], lang), (m[3] or m[1] or "").strip()
        year = value.is_integer() and 1900 <= value <= 2100
        out.append(Figure(value, unit, not unit and (year or bool(COUNTED.match(message, m.end(2))))))
    return out


def _money(messages: Sequence[str], lang: str) -> List[Figure]:
    """La première somme trouvée, message après message, dans une liste."""
    return next(([f] for said in messages for f in figures(said, lang) if f.unit not in ("", "%")), [])


def _in_a_row(message: str, lang: str, pen: _Pen, before: Sequence[str]) -> List[str]:
    """Des pertes qui se suivent : chacune se compte sur ce qui reste ; 1 %
    chacune, ce que risque un achat du bot, sauf si le message le dit."""
    m = IN_A_ROW.search(message)
    n = int(m[1] or 0) if m and not WINS.search(message) else 0
    p = next((f.value for f in figures(message, lang) if f.unit == "%"), 1.0)
    if not (2 <= n <= 100 and 0 < p < 100):
        return []
    left, total = (1 - p / 100) ** n, _money([message, *before], lang)
    head = (f"{n} pertes de {pen.pct(p)} de suite, chacune sur ce qui reste : " if pen.fr
            else f"{n} losses of {pen.pct(p)} in a row, each on what is left: ")
    lost = pen.pct((left - 1) * 100)
    if not total:
        return [head + lost]
    a = total[0]
    return [f"{head}{pen.n(a.value, a.unit)} → {pen.n(a.value * left, a.unit)} ({lost})"]


def _shares(message: str, lang: str, pen: _Pen, alone: bool, before: Sequence[str]) -> List[str]:
    """Un pourcentage d'une somme, et cette somme augmentée ou diminuée
    d'autant ; pour une somme seule (`alone` : rien d'autre à calculer), 1 %,
    ce que risque un achat du bot."""
    found = [f for f in figures(message, lang) if not f.counted]
    shares = list(dict.fromkeys(f.value for f in found if f.unit == "%"))[:2]
    money, bare = [f for f in found if f.unit not in ("", "%")], [f for f in found if not f.unit]
    if shares and not money and not bare and FOLLOWS.match(message):
        money = _money(before, lang)
    of, out = "de" if pen.fr else "of", []
    for a in list(dict.fromkeys(money or (bare if len(bare) == 1 else [])))[:2]:
        whole = pen.n(a.value, a.unit)
        for p in shares:
            part = a.value * p / 100
            out.append(f"{pen.pct(p)} {of} {whole} = {pen.n(part, a.unit)} ; {whole} + {pen.pct(p)} = "
                       f"{pen.n(a.value + part, a.unit)} ; {whole} − {pen.pct(p)} = {pen.n(a.value - part, a.unit)}")
        if money and not shares and alone and len(money) == 1:
            out.append(f"{pen.pct(1)} {of} {whole} = {pen.n(a.value / 100, a.unit)}")
    return out


def _changes(message: str, lang: str, pen: _Pen) -> List[str]:
    """L'écart entre deux valeurs : « de 100 à 130 : +30 % »."""
    out = []
    for m in CHANGE.finditer(message or ""):
        a, b = _value(m[1], lang), _value(m[2], lang)
        years = 1900 <= a <= 2100 and 1900 <= b <= 2100
        if a > 0 and not years and not COUNTED.match(message, m.end(1)) and not COUNTED.match(message, m.end(2)):
            change = (b / a - 1) * 100
            out.append((f"de {pen.n(a)} à {pen.n(b)}" if pen.fr else f"from {pen.n(a)} to {pen.n(b)}")
                       + f" : {'+' if change > 0 else ''}{pen.pct(change)}")
    return out


def _sums(message: str, lang: str, pen: _Pen) -> List[str]:
    """Une opération écrite : « 12 x 45 », « 1 200 / 7 »."""
    out = []
    for m in SUM.finditer(message or ""):
        a, sign, b = _value(m[1], lang), SIGNS[(m[2] or m[3]).lower()], _value(m[4], lang)
        if sign == "÷" and b == 0:
            continue
        v = {"×": a * b, "÷": a / b if b else 0.0, "+": a + b, "−": a - b}[sign]
        out.append(f"{pen.n(a)} {sign} {pen.n(b)} = {pen.n(v)}")
    return out


def calculs(message: str, lang: str = "fr", before: Optional[Sequence[str]] = None) -> List[str]:
    """Les calculs que demande un message, exacts, à recopier tels quels ;
    MOST au plus, aucun si le message n'en appelle pas. `before` : vos
    messages précédents, le dernier d'abord."""
    pen, before = _Pen(lang), before or ()
    row = _in_a_row(message, lang, pen, before)
    lines = _sums(message, lang, pen) + _changes(message, lang, pen)
    return row or list(dict.fromkeys(lines + _shares(message, lang, pen, not lines, before)))[:MOST]
