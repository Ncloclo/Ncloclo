"""
Les techniques d'achat et de vente que le laboratoire sait éprouver, sur toutes
les sections (docs/TECHNIQUES.md) : dix-huit façons d'acheter tirées de la
littérature, chacune avec les nombres de sa source et sa propre vente, la règle
du bot, et six autres façons de vendre. Une liste fermée : rien d'autre n'est
évalué, quoi que dise une vidéo ou une IA.

Une technique rend trois tableaux (jours × valeurs), connus à la clôture : le
jour où elle achète, le jour où elle vend, et qui passe d'abord. « Mensuel » : à
la première séance du mois, donc sans rien savoir du mois qui vient.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Tuple

import numpy as np
import pandas as pd

from .labo_moteur import Leave, Own, Section
from .strategy_lab import rsi

LEAST = 6                            # valeurs cotées pour en comparer entre elles
EVERY = {**dict.fromkeys(("momentum12", "moyenne200", "trois_vitesses", "force_relative", "sommet52", "calme", "valeur5ans"), "mois"),
         "fin_de_mois": "mois", "retournement5": "semaine", "halloween": "an"}
OWN = Leave("propre")


class Signal(NamedTuple):
    buy: np.ndarray
    sell: Optional[np.ndarray] = None
    rank: Optional[np.ndarray] = None


class Technique(NamedTuple):
    """Une façon d'acheter. `numbers` : ses nombres, ceux de sa source."""
    key: str
    family: str                      # tendance, repli, relatif, saison
    name: str
    en: str
    how: str                         # quand elle achète…
    sells: str                       # … et quand elle vend
    source: str
    numbers: Tuple[Tuple[str, float], ...]
    signal: Callable[..., Signal]
    leave: Leave = OWN

    @property
    def every(self) -> str:
        """Quand elle décide d'un achat : chaque « jour », « semaine », « mois »,
        ou une fois par « an »."""
        return EVERY.get(self.key, "jour")

    def on(self, sec: Section, numbers: Optional[Mapping[str, float]] = None) -> Signal:
        return self.signal(sec, **{k: (int(v) if float(v).is_integer() else v) for k, v in {**dict(self.numbers), **(numbers or {})}.items()})


# ---------- Outils : une valeur, puis toutes ----------

def _spread(sec: Section, of: Callable[[Own], Any]) -> np.ndarray:
    """Une condition calculée sur les séances de chaque valeur."""
    out = np.zeros(sec.close.shape, bool)
    for i, o in enumerate(sec.own):
        out[o.at, i] = np.asarray(of(o), dtype=bool)
    return out


def _values(sec: Section, of: Callable[[Own], Any], kept: int = 5) -> np.ndarray:
    """Un nombre par valeur et par jour, gardé `kept` jours place fermée."""
    out = np.full(sec.close.shape, np.nan)
    for i, o in enumerate(sec.own):
        out[o.at, i] = np.asarray(of(o), dtype=float)
    return pd.DataFrame(out).ffill(limit=kept).values


def _mean(c: pd.Series, n: int) -> pd.Series:
    return c.rolling(n, min_periods=n).mean()


def _passes(above: pd.Series, before: Optional[pd.Series] = None) -> pd.Series:
    """Le jour où une condition devient vraie."""
    return above & ~above.shift(1, fill_value=True) if before is None else above & before


def _months(sec: Section) -> np.ndarray:
    days = sec.days if sec.days.tz is None else sec.days.tz_localize(None)
    return np.asarray(days.year * 12 + days.month)


def _opening(sec: Section, o: Own) -> np.ndarray:
    """La première séance de chaque mois pour cette valeur."""
    m = _months(sec)[o.at]
    return np.r_[False, m[1:] != m[:-1]]


def _dates(sec: Section, period: np.ndarray) -> List[int]:
    """Les jours où l'on compare les valeurs entre elles : le premier de chaque
    période où la moitié d'entre elles cotent."""
    out, seen = [], None
    enough = sec.live.sum(axis=1) * 2 >= np.maximum(1, (~np.isnan(sec.close)).sum(axis=1))
    for t in np.flatnonzero(enough):
        if period[t] != seen:
            seen = period[t]
            out.append(int(t))
    return out[1:]


def _relative(sec: Section, score: np.ndarray, able: np.ndarray, period: np.ndarray, best: float, keep: float) -> Signal:
    """Les mieux notées de la section : achetées dans le premier `best`, gardées
    tant qu'elles restent dans le premier `keep` et que `able` tient."""
    buy, sell, dates = np.zeros(score.shape, bool), np.zeros(score.shape, bool), _dates(sec, period)
    for k, t in enumerate(dates):
        known = np.isfinite(score[t]) & sec.ready_now[t]
        n = int(known.sum())
        place = np.full(score.shape[1], n)
        place[np.argsort(-np.where(known, score[t], -np.inf), kind="stable")[:n]] = np.arange(n)
        if n >= LEAST:
            buy[t] = known & able[t] & (place < n * best)
        until = dates[k + 1] if k + 1 < len(dates) else len(score)
        sell[t:until] = ~(known & able[t] & (place < n * keep))
    return Signal(buy, sell, score)


# ---------- Tendance ----------

def _channel(sec: Section, high: int, low: int) -> Signal:
    return Signal(_spread(sec, lambda o: o.close > o.close.shift(1).rolling(high, min_periods=high).max()),
                  _spread(sec, lambda o: o.close < o.close.shift(1).rolling(low, min_periods=low).min()))


def _monthly(sec: Section, up: Callable[[pd.Series], pd.Series]) -> Signal:
    """Une condition jugée une fois par mois, à la première séance."""
    def judged(o: Own, wanted: bool) -> np.ndarray:
        state = up(o.close)
        return _opening(sec, o) & (state == (1.0 if wanted else 0.0)).values
    return Signal(_spread(sec, lambda o: judged(o, True)), _spread(sec, lambda o: judged(o, False)))


def _known(state: pd.Series, *needs: pd.Series) -> pd.Series:
    """Vrai (1), faux (0), ou inconnu quand un nombre manque."""
    out = state.astype(float)
    for x in needs:
        out = out.where(x.notna())
    return out


def _momentum(sec: Section, months: int) -> Signal:
    return _monthly(sec, lambda c: _known(c > c.shift(months), c.shift(months)))


def _average(sec: Section, mean: int) -> Signal:
    return _monthly(sec, lambda c: _known(c > _mean(c, mean), _mean(c, mean)))


def _cross(sec: Section, short: int, long: int) -> Signal:
    return Signal(_spread(sec, lambda o: _passes(_mean(o.close, short) > _mean(o.close, long)) & _mean(o.close, long).shift(1).notna()),
                  _spread(sec, lambda o: _mean(o.close, short) < _mean(o.close, long)))


def _speeds(sec: Section, short: int, middle: int, long: int) -> Signal:
    return _monthly(sec, lambda c: _known(sum((c > c.shift(n)).astype(int) for n in (short, middle, long)) >= 2, c.shift(max(short, middle, long))))


def _macd(sec: Section, fast: int, slow: int, signal: int) -> Signal:
    def lines(c: pd.Series) -> Tuple[pd.Series, pd.Series]:
        line = c.ewm(span=fast, adjust=False, min_periods=fast).mean() - c.ewm(span=slow, adjust=False, min_periods=slow).mean()
        return line, line.ewm(span=signal, adjust=False, min_periods=signal).mean()

    def bought(o: Own) -> pd.Series:
        line, slower = lines(o.close)
        return _passes(line > slower) & (line > 0)
    return Signal(_spread(sec, bought), _spread(sec, lambda o: np.less(*lines(o.close))))


def _keltner(sec: Section, mean: int, wide: float) -> Signal:
    def middle(c: pd.Series) -> pd.Series:
        return c.ewm(span=mean, adjust=False, min_periods=mean).mean()
    return Signal(_spread(sec, lambda o: _passes(o.close > middle(o.close) + wide * pd.Series(o.vol))), _spread(sec, lambda o: o.close < middle(o.close)))


def _squeeze(sec: Section, mean: int, gaps: float, calm: int, since: int) -> Signal:
    def bought(o: Own) -> pd.Series:
        mid, sd = _mean(o.close, mean), o.close.rolling(mean, min_periods=mean).std()
        width = sd / mid
        lately = width.rolling(since, min_periods=since).min() <= width.rolling(calm, min_periods=calm).min()
        return _passes(o.close > mid + gaps * sd) & lately
    return Signal(_spread(sec, bought), _spread(sec, lambda o: o.close < _mean(o.close, mean)))


# ---------- Repli dans une tendance ----------

def _dip(sec: Section, days: int, under: float, mean: int, back: int) -> Signal:
    return Signal(_spread(sec, lambda o: (rsi(o.close, days) < under) & (o.close > _mean(o.close, mean))),
                  _spread(sec, lambda o: o.close > _mean(o.close, back)), -_values(sec, lambda o: rsi(o.close, days)))


def _pullback(sec: Section, near: int, short: int, long: int) -> Signal:
    return Signal(_spread(sec, lambda o: _passes(o.close > _mean(o.close, near)) & (_mean(o.close, short) > _mean(o.close, long))))


# ---------- Relatif : les valeurs de la section entre elles ----------

def _strength(sec: Section, long: int, skip: int, best: float, keep: float) -> Signal:
    score = _values(sec, lambda o: o.close.shift(skip) / o.close.shift(long) - 1)
    return _relative(sec, score, score > 0, _months(sec), best, keep)


def _near_high(sec: Section, days: int, best: float, keep: float) -> Signal:
    score = _values(sec, lambda o: o.close / o.close.rolling(days, min_periods=days).max())
    return _relative(sec, score, np.isfinite(score), _months(sec), best, keep)


def _quiet(sec: Section, days: int, mean: int, best: float, keep: float) -> Signal:
    score = -_values(sec, lambda o: np.log(o.close / o.close.shift(1)).rolling(days, min_periods=days).std())
    above = _values(sec, lambda o: _known(o.close > _mean(o.close, mean), _mean(o.close, mean))) == 1.0
    return _relative(sec, score, above, _months(sec), best, keep)


def _losers(sec: Section, days: int, mean: int, best: float) -> Signal:
    score = -_values(sec, lambda o: o.close / o.close.shift(days) - 1)
    above = _values(sec, lambda o: _known(o.close > _mean(o.close, mean), _mean(o.close, mean))) == 1.0
    weeks = np.asarray((sec.days if sec.days.tz is None else sec.days.tz_localize(None)).to_period("W").asi8)
    return Signal(_relative(sec, score, above & (score > 0), weeks, best, 1.0).buy, None, score)


def _cheap(sec: Section, long: int, skip: int, best: float, keep: float) -> Signal:
    score = -_values(sec, lambda o: o.close.shift(skip) / o.close.shift(long) - 1)
    return _relative(sec, score, np.isfinite(score), _months(sec), best, keep)


# ---------- Saison ----------

def _turn(sec: Section, before: int, after: int) -> Signal:
    """De l'avant-dernier jour ouvré du mois à la troisième séance du suivant."""
    days = (sec.days if sec.days.tz is None else sec.days.tz_localize(None)).values.astype("datetime64[D]")
    ends = (days.astype("datetime64[M]") + np.timedelta64(1, "M")).astype("datetime64[D]")
    left = np.busday_count(days + np.timedelta64(1, "D"), ends)  # jours ouvrés qui restent dans le mois

    def bought(o: Own) -> np.ndarray:
        x = left[o.at] <= before
        return x & ~np.r_[True, x[:-1]]

    def sold(o: Own) -> np.ndarray:
        m = pd.Series(_months(sec)[o.at])
        return (m.groupby(m).cumcount() + 1 == after).values
    return Signal(_spread(sec, bought), _spread(sec, sold))


def _winter(sec: Section, enter: int, leave: int) -> Signal:
    def first(o: Own, month: int) -> np.ndarray:
        return _opening(sec, o) & ((_months(sec)[o.at] - 1) % 12 + 1 == month)
    return Signal(_spread(sec, lambda o: first(o, enter)), _spread(sec, lambda o: first(o, leave)))


# ---------- La règle du bot ----------

def _bot(sec: Section, high: int, mean: int) -> Signal:
    """Cassure, élan positif et régime ; ses stops font le reste."""
    broke = _spread(sec, lambda o: o.close > o.close.shift(1).rolling(high, min_periods=high).max())
    if sec.bull is not None:
        up = np.repeat(sec.bull[:, None], broke.shape[1], axis=1)
    else:
        up = _spread(sec, lambda o: o.close > _mean(o.close, mean))
    return Signal(broke & up & (np.nan_to_num(sec.mom, nan=-1.0) > 0))


THIRD, HALF = 1 / 3, 1 / 2
BOT = Technique("regle", "tendance", "Règle du bot", "The bot's rule", "à la cassure de 30 séances, élan positif, marché haussier",
              "stop suiveur à 5 × la volatilité",
                "TrendGuard, gelée le 23/05/2026", (("high", 30), ("mean", 150)), _bot, Leave("suiveur du bot", own=False, trail=5.0, tight=2.0))
TECHNIQUES: Tuple[Technique, ...] = (
    Technique("tortues55", "tendance", "Tortues, 55 séances", "Turtles, 55 sessions", "au-dessus du plus haut de 55 séances",
              "sous le plus bas de 20 séances",
              "les Tortues, système 2 (Faith, 2007)", (("high", 55), ("low", 20)), _channel),
    Technique("tortues20", "tendance", "Tortues, 20 séances", "Turtles, 20 sessions", "au-dessus du plus haut de 20 séances",
              "sous le plus bas de 10 séances",
              "les Tortues, système 1 (Faith, 2007)", (("high", 20), ("low", 10)), _channel),
    Technique("momentum12", "tendance", "Élan sur 12 mois", "12-month momentum", "chaque mois, si le cours dépasse celui d'il y a 12 mois",
              "chaque mois, s'il ne le dépasse plus",
              "Moskowitz, Ooi et Pedersen, 2012", (("months", 252),), _momentum),
    Technique("moyenne200", "tendance", "Moyenne de 200 séances", "200-session average", "chaque mois, si le cours dépasse sa moyenne de 200 séances",
              "chaque mois, s'il ne la dépasse plus",
              "Faber, 2007", (("mean", 200),), _average),
    Technique("croix50_200", "tendance", "Croisement 50 et 200", "50 and 200 crossover", "quand la moyenne de 50 séances passe au-dessus de celle de 200",
              "quand elle repasse dessous",
              "Brock, Lakonishok et LeBaron, 1992", (("short", 50), ("long", 200)), _cross),
    Technique("trois_vitesses", "tendance", "Trois vitesses", "Three speeds", "chaque mois, si le cours monte sur deux durées au moins : 1, 3 et 12 mois",
              "chaque mois, s'il n'en reste qu'une",
              "Hurst, Ooi et Pedersen, 2017", (("short", 21), ("middle", 63), ("long", 252)), _speeds),
    Technique("macd", "tendance", "MACD", "MACD", "quand le MACD passe au-dessus de son signal, au-dessus de zéro",
              "quand il repasse dessous", "Appel, 1979",
              (("fast", 12), ("slow", 26), ("signal", 9)), _macd),
    Technique("keltner", "tendance", "Canal de Keltner", "Keltner channel", "quand le cours sort par le haut de son canal de volatilité",
              "sous le milieu du canal", "Keltner, 1960",
              (("mean", 20), ("wide", 2.0)), _keltner),
    Technique("resserrement", "tendance", "Resserrement de Bollinger", "Bollinger squeeze", "à la sortie par le haut, après six mois de bandes au plus étroit",
              "sous la moyenne de 20 séances",
              "Bollinger, 2001", (("mean", 20), ("gaps", 2.0), ("calm", 125), ("since", 10)), _squeeze),
    Technique("rsi2", "repli", "Repli RSI 2", "RSI 2 dip", "après un creux de deux séances, dans une tendance haussière",
              "au premier rebond, au-dessus de la moyenne de 5 séances",
              "Connors et Alvarez, 2008", (("days", 2), ("under", 10), ("mean", 200), ("back", 5)), _dip),
    Technique("repli20", "repli", "Repli sur la moyenne 20", "Pullback to the 20 average", "quand le cours repasse au-dessus de sa moyenne de 20 séances, en tendance haussière",
              "stop suiveur à 5 × la volatilité",
              "Connors et Raschke, 1995", (("near", 20), ("short", 50), ("long", 200)), _pullback, Leave("propre", own=False, trail=5.0)),
    Technique("force_relative", "relatif", "Force relative", "Relative strength", "chaque mois, le tiers de la section qui a le plus monté en un an, s'il monte",
              "chaque mois, si la valeur sort de la première moitié",
              "Jegadeesh et Titman, 1993 ; Antonacci, 2014", (("long", 252), ("skip", 21), ("best", THIRD), ("keep", HALF)), _strength),
    Technique("sommet52", "relatif", "Près du sommet annuel", "Near the yearly high", "chaque mois, le tiers de la section le plus près de son plus haut d'un an",
              "chaque mois, si la valeur sort de la première moitié",
              "George et Hwang, 2004", (("days", 252), ("best", THIRD), ("keep", HALF)), _near_high),
    Technique("calme", "relatif", "Les plus calmes", "The calmest", "chaque mois, le tiers le moins agité de la section, en tendance haussière",
              "chaque mois, si la valeur sort de la première moitié ou de sa tendance",
              "Blitz et van Vliet, 2007", (("days", 252), ("mean", 200), ("best", THIRD), ("keep", HALF)), _quiet),
    Technique("retournement5", "relatif", "Rebond des perdants", "Rebound of the losers", "chaque semaine, le tiers qui a le plus baissé, en tendance haussière",
              "après 5 séances",
              "Lehmann, 1990 ; Jegadeesh, 1990", (("days", 5), ("mean", 200), ("best", THIRD)), _losers, Leave("propre", own=False, days=5)),
    Technique("valeur5ans", "relatif", "Les oubliées de cinq ans", "Five-year laggards", "chaque mois, le tiers qui a le moins monté en cinq ans",
              "chaque mois, si la valeur sort de la première moitié",
              "De Bondt et Thaler, 1985", (("long", 1260), ("skip", 252), ("best", THIRD), ("keep", HALF)), _cheap),
    Technique("fin_de_mois", "saison", "Fin de mois", "Turn of the month", "l'avant-dernier jour ouvré du mois",
              "à la troisième séance du mois suivant",
              "Lakonishok et Smidt, 1988 ; McConnell et Xu, 2008", (("before", 1), ("after", 3)), _turn),
    Technique("halloween", "saison", "Hiver boursier", "Halloween", "au début de novembre",
              "au début de mai", "Bouman et Jacobsen, 2002",
              (("enter", 11), ("leave", 5)), _winter),
)
BY_KEY: Dict[str, Technique] = {t.key: t for t in (BOT, *TECHNIQUES)}
FIXED = frozenset({"best", "keep", "enter", "leave", "before"})        # nombres sans voisins : une part, un mois


# ---------- Vendre autrement ----------

LEAVES: Tuple[Tuple[str, str, str, Leave], ...] = (
    ("suiveur5", "stop suiveur à 5 × la volatilité", "5 × volatility trailing stop", Leave("suiveur5", own=False, trail=5.0)),
    ("chandelier3", "stop suiveur à 3 × la volatilité", "3 × volatility trailing stop", Leave("chandelier3", own=False, trail=3.0)),
    ("canal20", "sous le plus bas de 20 séances", "below the 20-session low", Leave("canal20")),
    ("moyenne50", "sous la moyenne de 50 séances", "below the 50-session average", Leave("moyenne50")),
    ("objectif2", "à 2 fois le risque", "at twice the risk", Leave("objectif2", own=False, target=2.0)),
    ("temps20", "après 20 séances", "after 20 sessions", Leave("temps20", own=False, days=20)))


def scaled(leave: Leave, k: float) -> Leave:
    """La même vente, ses nombres multipliés par `k`."""
    return replace(leave, trail=leave.trail * k, tight=leave.tight * k, target=leave.target * k, days=max(1, round(leave.days * k)) if leave.days else 0)


def leaving(sec: Section, key: str, k: float = 1.0) -> Tuple[Leave, Optional[np.ndarray]]:
    """Une autre façon de vendre : son style, et ses jours de vente s'ils
    dépendent du marché. `k` : ses nombres multipliés (ses voisins)."""
    style = next(leave for name, _fr, _en, leave in LEAVES if name == key)
    if key == "canal20":
        n = round(20 * k)
        return style, _spread(sec, lambda o: o.close < o.close.shift(1).rolling(n, min_periods=n).min())
    if key == "moyenne50":
        return style, _spread(sec, lambda o: o.close < _mean(o.close, round(50 * k)))
    return scaled(style, k), None


def neighbours(tech: Technique) -> List[Dict[str, float]]:
    """Ses voisins : chaque nombre × 0,8, puis × 1,25 (d'un jour au moins)."""
    out: List[Dict[str, float]] = []
    for name, v in tech.numbers:
        for k in () if name in FIXED else (0.8, 1.25):
            near = v * k if isinstance(v, float) and not float(v).is_integer() or name in ("wide", "gaps") else float(max(1, math.floor(v * k) if k < 1 else math.ceil(v * k)))
            if near != v:
                out.append({name: near})
    return out
