"""
Les épreuves du laboratoire (docs/TECHNIQUES.md) : on choisit sur une époque, on
vérifie une seule fois sur deux autres. Écrites le 30/12/2026, avant toute
mesure ; ne pas les assouplir après coup.

`search` compare les façons d'acheter et de vendre sur l'époque de recherche
seulement. `Verdict` fait passer à un couple les neuf épreuves sur les époques
de vérification : « retenue », « à l'essai », ou « refusée ».
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import techniques as tq
from .labo_moteur import Leave, Result, Section, figures, joined, replay

SEARCHED, LEAST = 60, 30             # trades exigés : à la recherche, puis dans chaque vérification
KEPT_BUYS, KEPT_PAIRS = 3, 3
SURE = 1.645                         # 95 %, d'un seul côté
DRAWS, HALVES, GOOD = 200, 200, 0.90
LUCKY = 0.95
MISSED = 2                           # épreuves 5 à 9 manquées, au plus, pour rester « à l'essai »
RETAINED, TRIED, REFUSED = "retenue", "essai", "refusee"
EULER = 0.5772156649


class Epoch(NamedTuple):
    name: str
    start: str
    end: str
    only: Optional[np.ndarray] = None        # les valeurs permises


class Pair(NamedTuple):
    """Une façon d'acheter et une façon de vendre."""
    buy: str
    leave: str = "propre"

    @property
    def key(self) -> str:
        return f"{self.buy}+{self.leave}"


@dataclass(frozen=True)
class Shift:
    """Ce qu'une épreuve change au rejeu."""
    numbers: Tuple[Tuple[str, float], ...] = ()
    scale: float = 1.0               # les nombres de la vente, multipliés
    costs: float = 1.0
    late: int = 0
    without: Tuple[int, ...] = ()


AS_IS = Shift()


class Bench:
    """Une section, ses trois époques, et ce qui a déjà été rejoué."""

    def __init__(self, sec: Section, epochs: Sequence[Epoch], seed: int = 20_261_230):
        self.sec, self.epochs, self.seed = sec, list(epochs), seed
        self._signals: Dict[Any, tq.Signal] = {}
        self._leaves: Dict[Any, Tuple[Leave, Optional[np.ndarray]]] = {}
        self._runs: Dict[Any, Result] = {}

    def signal(self, buy: str, numbers: Mapping[str, float]) -> tq.Signal:
        key = (buy, tuple(sorted(numbers.items())))
        if key not in self._signals:
            self._signals[key] = tq.BY_KEY[buy].on(self.sec, numbers)
        return self._signals[key]

    def leaving(self, pair: Pair, sig: tq.Signal, scale: float) -> Tuple[Leave, Optional[np.ndarray]]:
        if pair.leave == "propre":
            own = tq.BY_KEY[pair.buy].leave
            return tq.scaled(own, scale), sig.sell
        key = (pair.leave, scale)
        if key not in self._leaves:
            self._leaves[key] = tq.leaving(self.sec, pair.leave, scale)
        return self._leaves[key]

    def run(self, pair: Pair, k: int, shift: Shift = AS_IS, only: Optional[np.ndarray] = None, buys: Optional[np.ndarray] = None) -> Result:
        """Un couple sur la k-ième époque (0 : la recherche)."""
        e, plain = self.epochs[k], only is None and buys is None
        if plain and (pair, k, shift) in self._runs:
            return self._runs[(pair, k, shift)]
        sig = self.signal(pair.buy, dict(shift.numbers))
        leave, sell = self.leaving(pair, sig, shift.scale)
        allowed = np.ones(len(self.sec.own), bool) if e.only is None else e.only.copy()
        allowed[list(shift.without)] = False
        if only is not None:
            allowed &= only
        got = replay(self.sec, sig.buy if buys is None else buys, sell, leave, e.start, e.end, sig.rank, shift.costs, shift.late, allowed)
        if plain:
            self._runs[(pair, k, shift)] = got
        return got

    def proof(self, pair: Pair, shift: Shift = AS_IS, only: Optional[np.ndarray] = None, buys: Optional[np.ndarray] = None) -> Result:
        """Les deux époques de vérification, bout à bout."""
        return joined([self.run(pair, k, shift, only, buys) for k in (1, 2)])


    def together(self, pairs: Sequence[Pair], k: int) -> Result:
        """Plusieurs couples à la fois sur la k-ième époque, chacun avec une part
        égale de la poche, sans jamais la remettre à niveau."""
        parts = [self.run(p, k) for p in pairs]
        value = np.mean([r.value / r.value[0] for r in parts], axis=0) * parts[0].value[0]
        return Result(parts[0].days, value, np.mean([r.invested for r in parts], axis=0), [t for r in parts for t in r.trades])


# ---------- Chercher ----------

def search(bench: Bench) -> Tuple[List[Pair], List[Dict[str, Any]]]:
    """Les couples à vérifier, au plus KEPT_PAIRS, et tout ce qui a été essayé."""
    tried: List[Dict[str, Any]] = []

    def measure(pair: Pair) -> Dict[str, Any]:
        row = {"pair": pair, **figures(bench.run(pair, 0))}
        tried.append(row)
        return row

    def best(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
        return sorted((r for r in rows if r["n"] >= SEARCHED and r["mean_r"] > 0 and r["sharpe"] > 0), key=lambda r: -r["sharpe"])
    first = best([measure(Pair(t.key)) for t in tq.TECHNIQUES])[:KEPT_BUYS]
    for row in first:
        for key, _fr, _en, _leave in tq.LEAVES:
            measure(Pair(row["pair"].buy, key))
    out: List[Pair] = []
    for row in best(tried):
        if row["pair"].buy not in {p.buy for p in out}:
            out.append(row["pair"])
    return out[:KEPT_PAIRS], tried


# ---------- Vérifier ----------

class Trial(NamedTuple):
    key: str
    ok: bool
    value: float                     # ce qui a été mesuré
    bar: float                       # ce qu'il fallait


def beyond(res: Result) -> float:
    """Le gain quotidien, en marges d'erreur : Sharpe × racine des années."""
    f = figures(res)
    return f["sharpe"] * math.sqrt(f["years"])


def deflated(daily: np.ndarray, tried: int) -> float:
    """La probabilité que ce rapport de Sharpe dépasse celui que le meilleur de
    `tried` essais sans valeur atteindrait par chance (Bailey et López de Prado,
    2014)."""
    d = daily[np.isfinite(daily)]
    if len(d) < 30 or d.std() == 0:
        return 0.0
    z, n = (d - d.mean()) / d.std(), len(d)
    sr, skew, kurt = d.mean() / d.std(ddof=1), float((z ** 3).mean()), float((z ** 4).mean())
    normal = NormalDist()
    luck = 0.0 if tried < 2 else ((1 - EULER) * normal.inv_cdf(1 - 1 / tried) + EULER * normal.inv_cdf(1 - 1 / (tried * math.e))) / math.sqrt(n - 1)
    return normal.cdf((sr - luck) * math.sqrt(n - 1) / math.sqrt(max(1e-9, 1 - skew * sr + (kurt - 1) / 4 * sr * sr)))


def _mean_r(res: Result) -> float:
    return figures(res)["mean_r"]


def _halves(bench: Bench, pair: Pair) -> float:
    """La part des moitiés de marchés, tirées au sort, où le couple gagne."""
    rng, n = np.random.default_rng(bench.seed), len(bench.sec.own)
    won = []
    for _ in range(HALVES):
        half = np.zeros(n, bool)
        half[rng.permutation(n)[:n // 2]] = True
        won += [_mean_r(bench.proof(pair, only=half)) > 0, _mean_r(bench.proof(pair, only=~half)) > 0]
    return float(np.mean(won))


def _luck(bench: Bench, pair: Pair) -> float:
    """La part des achats décalés au sort dans le temps que le couple bat : les
    mêmes ventes, les mêmes marchés, aussi souvent, à d'autres dates."""
    rng, buys = np.random.default_rng(bench.seed + 1), bench.signal(pair.buy, {}).buy
    t0 = int(bench.sec.days.searchsorted(pd.Timestamp(bench.epochs[1].start, tz=bench.sec.days.tz)))
    mine, span = figures(bench.proof(pair))["sharpe"], len(buys) - t0
    beaten = 0
    for _ in range(DRAWS):
        moved = buys.copy()
        moved[t0:] = np.roll(buys[t0:], int(rng.integers(20, span - 20)), axis=0)
        beaten += mine > figures(bench.proof(pair, buys=moved & bench.sec.ready_now))["sharpe"]
    return beaten / DRAWS


def near(pair: Pair) -> List[Shift]:
    """Les voisins d'un couple : chaque nombre de l'achat, puis de la vente."""
    out = [Shift(numbers=tuple(q.items())) for q in tq.neighbours(tq.BY_KEY[pair.buy])]
    own = tq.BY_KEY[pair.buy].leave
    return out + ([] if pair.leave == "propre" and not (own.trail or own.target or own.days) else [Shift(scale=0.8), Shift(scale=1.25)])


def trials(bench: Bench, pair: Pair, verified: int) -> List[Trial]:
    """Les neuf épreuves, dans l'ordre. `verified` : couples vérifiés en tout,
    toutes sections réunies."""
    each = [figures(bench.run(pair, k)) for k in range(3)]
    proof = bench.proof(pair)
    doubled = [_mean_r(bench.run(pair, k, Shift(costs=2.0))) for k in (1, 2)]
    delayed = [_mean_r(bench.run(pair, k, Shift(late=1))) for k in (1, 2)]
    around = [_mean_r(bench.proof(pair, s)) for s in near(pair)]
    gained: Dict[int, float] = {}
    for x in proof.trades:
        gained[x.code] = gained.get(x.code, 0.0) + x.r
    star = max(gained, key=lambda i: gained[i], default=-1)
    alone = _mean_r(bench.proof(pair, Shift(without=(star,)))) if star >= 0 else 0.0
    halves, luck, sure = _halves(bench, pair), _luck(bench, pair), deflated(proof.daily, verified)
    margin = beyond(proof)
    return [Trial("trades", min(each[1]["n"], each[2]["n"]) >= LEAST, min(each[1]["n"], each[2]["n"]), LEAST),
            Trial("gain", min(f["mean_r"] for f in each) > 0 and margin > SURE, margin, SURE),
            Trial("frais", min(doubled) > 0, min(doubled), 0.0), Trial("retard", min(delayed) > 0, min(delayed), 0.0),
            Trial("voisins", min(around, default=1.0) > 0, min(around, default=0.0), 0.0), Trial("sans_meilleur", alone > 0, alone, 0.0),
            Trial("moities", halves >= GOOD, halves, GOOD), Trial("hasard", luck >= LUCKY, luck, LUCKY), Trial("essais", sure >= LUCKY, sure, LUCKY)]


def standing(passed: Sequence[Trial]) -> bool:
    """Les quatre premières épreuves : de quoi être suivi en argent fictif."""
    return all(t.ok for t in passed[:4])


def verdict(passed: Sequence[Trial]) -> str:
    """« retenue » : tout est réussi ; « essai » : les quatre premières, et deux
    manquées au plus ensuite ; sinon « refusee »."""
    if all(t.ok for t in passed):
        return RETAINED
    return TRIED if standing(passed) and sum(not t.ok for t in passed[4:]) <= MISSED else REFUSED
