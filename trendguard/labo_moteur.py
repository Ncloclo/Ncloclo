"""
Le banc d'essai du laboratoire (docs/TECHNIQUES.md) : une façon d'acheter et une
façon de vendre, rejouées sur toutes les valeurs d'une section, avec l'argent
d'une poche. Ni réseau ni fichier : les cours entrent, la courbe et les trades
sortent.

Décidé à la clôture, exécuté à l'ouverture suivante de la valeur (une crypto ne
ferme pas : son ouverture est la clôture de la veille). Le stop se juge à la
clôture, comme celui du bot : un trou de cotation coûte plus que le risque prévu,
et c'est compté.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import trend_strategy as ts

KEPT = 15                            # jours de fermeture d'une place : son dernier cours est gardé
TRADED = 30                          # cryptos permises : les plus échangées du jour (docs/TOUTES_LES_VALEURS.md : au-delà, la règle perd)
ODD_OPEN = 0.25                      # ouverture à plus de 25 % de la veille ET de la clôture du jour : erreur de cotation
YEAR = 365.25


@dataclass
class Own:
    """Une valeur sur ses propres séances."""
    code: str
    at: np.ndarray                   # la place de chaque séance dans le calendrier commun
    close: pd.Series
    vol: np.ndarray


@dataclass
class Section:
    """Les valeurs d'une section sur leur calendrier commun (jours × valeurs)."""
    name: str
    days: pd.DatetimeIndex
    own: List[Own]
    close: np.ndarray                # le dernier cours connu, gardé KEPT jours
    open: np.ndarray                 # l'ouverture de la séance
    live: np.ndarray                 # une séance a eu lieu ce jour-là
    vol: np.ndarray                  # la volatilité du bot, connue à la clôture
    mom: np.ndarray                  # l'élan du bot, qui classe les achats
    ready: np.ndarray                # assez d'historique (et de volume pour une crypto), les jours de séance
    cost: np.ndarray                 # frais et écart d'un ordre, par valeur
    last: np.ndarray                 # dernière séance d'une valeur qui n'est plus cotée ; au-delà du calendrier pour les autres
    bull: Optional[np.ndarray] = None        # le régime qui commande toute la section (le bitcoin, pour les cryptos)

    @property
    def codes(self) -> List[str]:
        return [o.code for o in self.own]

    @property
    def ready_now(self) -> np.ndarray:
        """`ready`, gardé les jours où la place est fermée."""
        if self._ready_now is None:
            seen = np.where(self.live, self.ready.astype(float), np.nan)
            self._ready_now = pd.DataFrame(seen).ffill(limit=KEPT).fillna(0.0).values > 0.5
        return self._ready_now

    _ready_now: Optional[np.ndarray] = field(default=None, repr=False)


def _clean_open(opened: pd.Series, close: pd.Series) -> pd.Series:
    """L'ouverture, ou la clôture du jour quand elle manque ou qu'elle est
    aberrante : l'achat attend alors un jour de plus, sans cours inventé."""
    before = close.shift(1)
    odd = ((opened / before - 1).abs() > ODD_OPEN) & ((opened / close - 1).abs() > ODD_OPEN)
    return opened.where((opened > 0) & ~odd, close)


def _calendar(closes: Dict[str, pd.Series]) -> pd.DatetimeIndex:
    """Tous les jours où l'une de ces valeurs a coté."""
    stamps = np.unique(np.concatenate([pd.DatetimeIndex(s.index).as_unit("ns").asi8 for s in closes.values()]))
    zone = next(iter(closes.values())).index.tz                  # type: ignore[attr-defined]
    return pd.DatetimeIndex(pd.to_datetime(stamps, unit="ns", utc=True)) if zone is not None else pd.DatetimeIndex(pd.to_datetime(stamps, unit="ns"))


def build(name: str, closes: Dict[str, pd.Series], costs: Dict[str, float], opens: Optional[Dict[str, pd.Series]] = None,
          volumes: Optional[Dict[str, pd.Series]] = None, p: Optional[ts.TrendParams] = None, leader: str = "", most: int = 0) -> Section:
    """Réunit les valeurs d'une section. `opens` absent : un marché qui ne
    ferme pas. `volumes` : en dollars, exigés comme le bot. `leader` : la valeur
    dont le régime commande toute la section (le bitcoin). `most` : seulement les
    plus échangées de chaque jour, tant."""
    p = p or ts.TrendParams()
    index = _calendar(closes)
    shape = (len(index), len(closes))
    close, opened, vol, mom = (np.full(shape, np.nan) for _ in range(4))
    live, ready, traded = np.zeros(shape, bool), np.zeros(shape, bool), np.zeros(shape)
    own, last = [], np.zeros(len(closes), int)
    for i, (code, raw) in enumerate(closes.items()):
        c = raw.astype(float)
        at = index.get_indexer(c.index)
        f = ts.asset_features(c, p, volumes[code].reindex(c.index) if volumes else None)
        live[at, i], close[at, i], vol[at, i], mom[at, i] = True, c.values, f["vol"].values, f["mom"].values
        last[i] = at[-1] if index[-1] - c.index[-1] > pd.Timedelta(days=KEPT) else len(index)
        opened[at, i] = (_clean_open(opens[code].reindex(c.index), c) if opens else c.shift(1).fillna(c)).values
        ready[at, i] = (f["age"].values >= p.min_history) & (f["vol30"].values >= p.min_volume_usd)
        traded[at, i] = np.nan_to_num(f["vol30"].values, posinf=0.0)
        own.append(Own(code, at, c.reset_index(drop=True), f["vol"].values))
    if most:
        ready &= (-traded).argsort(axis=1, kind="stable").argsort(axis=1, kind="stable") < most
    held = pd.DataFrame(close).ffill(limit=KEPT).values
    bull = ts.btc_regime(closes[leader], p).reindex(index).ffill().fillna(False).values.astype(bool) if leader else None
    return Section(name, index, own, held, opened, live, pd.DataFrame(vol).ffill(limit=KEPT).values,
                   pd.DataFrame(mom).ffill(limit=KEPT).values, ready, np.array([costs[c] for c in closes]), last, bull)


@dataclass(frozen=True)
class Leave:
    """Comment une position se ferme, en plus de son stop de départ."""
    name: str = "propre"
    own: bool = True                 # la vente propre à la façon d'acheter
    trail: float = 0.0               # stop suiveur : tant de fois la volatilité sous la plus haute clôture…
    tight: float = 0.0               # … resserré à tant de fois quand le régime de la section est baissier
    target: float = 0.0              # vente à tant de fois le risque
    days: int = 0                    # vente après tant de séances


@dataclass(frozen=True)
class Purse:
    """L'argent d'une poche et ses plafonds : ceux du bot."""
    start: float = 10_000.0
    risk: float = 0.01
    most: int = 8
    part: float = 0.25
    total: float = 0.06
    stop: float = 3.0                # stop de départ, en fois la volatilité


PURSE = Purse()


class Trade(NamedTuple):
    """Une position fermée. `r` : son gain, en fois le risque de départ."""
    code: int
    bought: int
    sold: int
    r: float
    pnl: float
    why: str


@dataclass
class Held:
    """Une position tenue."""
    qty: float
    paid: float
    unit: float                      # risque par titre, coûts compris
    entry: float
    stop: float
    high: float
    bought: int
    days: int = 0


@dataclass
class Result:
    """La courbe d'une poche et ses trades."""
    days: pd.DatetimeIndex
    value: np.ndarray
    invested: np.ndarray             # part de la poche placée, chaque jour
    trades: List[Trade] = field(default_factory=list)

    @property
    def daily(self) -> np.ndarray:
        return np.diff(self.value) / self.value[:-1] if len(self.value) > 1 else np.zeros(0)


class Till:
    """Une poche au travail : ce qu'elle tient, ce qui attend l'ouverture. Le
    banc la fait vivre d'un bout à l'autre d'une époque ; l'équipe du trading
    auto (equipe.py) la reprend chaque soir où elle en était : les mêmes
    décisions, au même endroit."""

    def __init__(self, sec: Section, leave: Leave, sell: Optional[np.ndarray], purse: Purse, k: np.ndarray, late: int):
        self.sec, self.leave, self.sell, self.purse, self.k, self.late = sec, leave, sell, purse, k, late
        self.cash = purse.start
        self.held: Dict[int, Held] = {}
        self.buys: Dict[int, Tuple[float, float, float, int]] = {}          # valeur -> (titres, stop, risque par titre, attente)
        self.sells: Dict[int, Tuple[str, int]] = {}
        self.trades: List[Trade] = []

    def close(self, i: int, t: int, price: float, why: str) -> None:
        h = self.held.pop(i)
        got = h.qty * price * (1 - self.k[i])
        self.cash += got
        self.trades.append(Trade(i, h.bought, t, (got - h.paid) / (h.qty * h.unit), got - h.paid, why))

    def morning(self, t: int) -> None:
        """L'ouverture : ce qui a été décidé avant s'exécute, les ventes d'abord."""
        live, opened = self.sec.live[t], self.sec.open[t]
        for i, (why, wait) in list(self.sells.items()):
            if live[i]:
                if wait:
                    self.sells[i] = (why, wait - 1)
                else:
                    del self.sells[i]
                    self.close(i, t, opened[i], why)
        for i, (qty, stop, unit, wait) in list(self.buys.items()):
            if not live[i]:
                continue
            if wait:
                self.buys[i] = (qty, stop, unit, wait - 1)
                continue
            del self.buys[i]
            price = opened[i] * (1 + self.k[i])
            qty = min(qty, self.cash / price)
            if opened[i] <= stop or qty * price < 1.0:            # ouvert sous son stop : l'achat n'a plus de sens
                continue
            self.cash -= qty * price
            self.held[i] = Held(qty, qty * price, unit, price, stop, opened[i], t)

    def evening(self, t: int) -> None:
        """La clôture : les stops montent, les ventes se décident."""
        sec, how = self.sec, self.leave
        for i, h in list(self.held.items()):
            if t >= sec.last[i]:                                 # la valeur n'est plus cotée : vendue à son dernier cours
                self.sells.pop(i, None)
                self.close(i, t, sec.close[t, i], "fin")
                continue
            if not sec.live[t, i] or i in self.sells:
                continue
            c = sec.close[t, i]
            h.days += 1
            h.high = max(h.high, c)
            if how.trail and sec.vol[t, i] > 0:
                k = how.tight if how.tight and sec.bull is not None and not sec.bull[t] else how.trail
                h.stop = max(h.stop, h.high - k * sec.vol[t, i])
            why = ("stop" if c <= h.stop else "propre" if how.own and self.sell is not None and self.sell[t, i]
                   else "objectif" if how.target and c >= h.entry + how.target * h.unit else "temps" if how.days and h.days >= how.days else "")
            if why:
                self.sells[i] = (why, self.late)

    def worth(self, t: int) -> Tuple[float, float]:
        """Ce que vaut la poche à la clôture, et la part placée."""
        placed = sum(h.qty * self.sec.close[t, i] for i, h in self.held.items() if self.sec.close[t, i] == self.sec.close[t, i])
        return self.cash + placed, placed

    def order(self, t: int, wanted: np.ndarray, rank: np.ndarray, value: float) -> None:
        """Les achats du soir : les mieux classés d'abord, dans les plafonds."""
        sec, purse = self.sec, self.purse
        staying = [h for i, h in self.held.items() if i not in self.sells]
        room, risk = purse.most - len(staying) - len(self.buys), sum(h.qty * h.unit for h in staying) + sum(q * u for q, _s, u, _w in self.buys.values())
        for i in wanted[np.argsort(-rank[wanted], kind="stable")]:
            if room <= 0 or risk + purse.risk * value > purse.total * value + 1e-9:
                break
            c, vol = sec.close[t, i], sec.vol[t, i]
            if i in self.held or i in self.buys or not vol > 0:
                continue
            stop = c - purse.stop * vol
            unit = c * (1 + self.k[i]) - stop * (1 - self.k[i])
            if stop <= 0:
                continue
            qty = min(purse.risk * value / unit, purse.part * value / c)
            self.buys[int(i)] = (qty, stop, unit, self.late)
            room, risk = room - 1, risk + qty * unit


def replay(sec: Section, buy: np.ndarray, sell: Optional[np.ndarray], leave: Leave, start: str, end: str, rank: Optional[np.ndarray] = None,
           costs: float = 1.0, late: int = 0, only: Optional[np.ndarray] = None, purse: Purse = PURSE) -> Result:
    """Une poche du `start` au `end`. `buy`, `sell` : vrai le jour où la
    condition l'est, à la clôture. `rank` : qui passe d'abord (l'élan, par
    défaut). `costs` : les frais multipliés. `late` : jours de retard de plus.
    `only` : les valeurs permises."""
    t0, t1 = sec.days.searchsorted(pd.Timestamp(start, tz=sec.days.tz)), sec.days.searchsorted(pd.Timestamp(end, tz=sec.days.tz), side="right")
    till = Till(sec, leave, sell, purse, sec.cost * costs, late)
    allowed = buy & sec.ready if only is None else buy & sec.ready & only
    order_of = np.nan_to_num(sec.mom if rank is None else rank, nan=-1e18)
    value, invested, anything = np.empty(t1 - t0), np.zeros(t1 - t0), allowed.any(axis=1)
    for t in range(t0, t1):
        if till.sells or till.buys:
            till.morning(t)
        if till.held:
            till.evening(t)
        worth, placed = till.worth(t)
        value[t - t0], invested[t - t0] = worth, placed / worth if worth > 0 else 0.0
        if anything[t] and t + 1 < t1 and worth > 0:
            till.order(t, np.flatnonzero(allowed[t]), order_of[t], worth)
    for i in list(till.held):                                    # la période finit : tout est soldé au dernier cours
        till.close(i, t1 - 1, sec.close[t1 - 1, i], "fin")
    if len(value):
        value[-1] = till.cash
    return Result(sec.days[t0:t1], value, invested, till.trades)


# ---------- Mesurer ----------

def years(res: Result) -> float:
    return (res.days[-1] - res.days[0]).days / YEAR if len(res.days) > 1 else 0.0


def figures(res: Result) -> Dict[str, float]:
    """Ce que dit une courbe : rendement annuel, pire baisse, Calmar, Sharpe,
    trades et R moyen. Les rendements quotidiens servent au Sharpe : les trades
    tenus ensemble se ressemblent, leur nombre tromperait."""
    span, v, d = years(res), res.value, res.daily
    growth = (v[-1] / v[0]) ** (1 / span) - 1 if span and v[-1] > 0 else -1.0
    fall = float((v / np.maximum.accumulate(v) - 1).min())
    per_year = len(d) / span if span else 0.0
    sharpe = float(d.mean() / d.std(ddof=1) * math.sqrt(per_year)) if len(d) > 2 and d.std() > 0 else 0.0
    rs = [x.r for x in res.trades]
    return {"years": span, "total": float(v[-1] / v[0] - 1), "growth": growth, "fall": fall, "calmar": growth / -fall if fall < 0 else 0.0, "sharpe": sharpe,
            "n": len(rs), "mean_r": float(np.mean(rs)) if rs else 0.0, "won": float(np.mean([r > 0 for r in rs])) if rs else 0.0,
            "invested": float(res.invested.mean()) if len(res.invested) else 0.0}


def joined(parts: Sequence[Result]) -> Result:
    """Plusieurs époques bout à bout, comme une seule poche."""
    value, scale = [], 1.0
    for r in parts:
        value.append(r.value / r.value[0] * scale)
        scale = float(value[-1][-1])
    return Result(parts[0].days.append([r.days for r in parts[1:]]), np.concatenate(value) * parts[0].value[0],
                  np.concatenate([r.invested for r in parts]), [t for r in parts for t in r.trades])


def held_equal(sec: Section, start: str, end: str, only: Optional[np.ndarray] = None) -> Result:
    """La section achetée à parts égales et gardée, remise à parts égales
    chaque mois : ce qu'on aurait eu sans technique (frais de remise ignorés, à
    son avantage)."""
    t0, t1 = sec.days.searchsorted(pd.Timestamp(start, tz=sec.days.tz)), sec.days.searchsorted(pd.Timestamp(end, tz=sec.days.tz), side="right")
    close = sec.close[t0:t1] if only is None else np.where(only, sec.close[t0:t1], np.nan)
    ready = sec.ready[t0:t1]
    month = sec.days[t0:t1].to_period("M").asi8 if sec.days.tz is None else sec.days[t0:t1].tz_localize(None).to_period("M").asi8
    value, parts, cash = np.ones(len(close)), np.zeros(close.shape[1]), 1.0
    for t in range(len(close)):
        now = np.nan_to_num(close[t])
        if t:
            lost = (parts > 0) & (now <= 0)                      # plus cotée : gardée en espèces à son dernier cours
            if lost.any():
                cash += float((parts[lost] * np.nan_to_num(close[t - 1])[lost]).sum())
                parts[lost] = 0.0
            value[t] = cash + float((parts * now).sum())
        if t == 0 or month[t] != month[t - 1]:
            able = ready[t] & (now > 0)
            if able.any():
                parts, cash = np.where(able, value[t] / able.sum() / np.where(now > 0, now, 1.0), 0.0), 0.0
    return Result(sec.days[t0:t1], value * 10_000.0, np.ones(len(value)))
