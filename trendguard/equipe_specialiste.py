"""
Le spécialiste d'une section (docs/TRADING_AUTO.md) : il applique la technique
que l'étude a retenue pour elle, avec le banc du laboratoire (labo_moteur.Till).
Les mêmes décisions, le même calcul, qu'un test ou qu'un soir de réunion.

    read      les valeurs de sa section, prêtes à être jugées
    judge     ce que disent les séances nouvelles : ventes, stops relevés, idées
    follow    la même section laissée à la règle gelée du bot, pour comparer
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import acces, labo_donnees
from . import labo_moteur as lm
from . import techniques as tq
from .equipe_choix import Choice
from .instruments import BRVM, Instrument

MISSED = 3                           # séances manquées (PC éteint) dont un achat reste bon à prendre
MONTH = 31                           # au départ, une technique mensuelle reprend sa dernière décision
LEAST = 260                          # séances qu'il faut pour juger une valeur
# Ce que personne ne pourrait tenir : les taux, ou le renouvellement du contrat, mangent le gain (docs/TECHNIQUES.md).
DEAR = labo_donnees.DEAR | {"gaz", "ble"}


@dataclass
class Bet:
    """Un pari de l'équipe : son ordre, puis sa position. `stop` : jugé à la
    clôture, il ne fait que monter."""
    id: int
    section: str
    key: str
    buy: str
    leave: str
    asked: str                       # la clôture qui l'a décidé
    stop: float
    unit: float                      # ce que risque un titre, coûts compris
    high: float = 0.0
    days: int = 0
    judged: str = ""                 # la dernière séance jugée
    planned: float = 0.0             # ce que le pari risquait, en USDT

    @classmethod
    def of(cls, raw: Mapping[str, Any]) -> "Bet":
        return cls(**{f.name: raw[f.name] for f in fields(cls) if f.name in raw})

    def plain(self) -> Dict[str, Any]:
        return asdict(self)


class Tenure(NamedTuple):
    """Une position telle que la bourse la connaît."""
    qty: float
    paid: float
    entry: float
    at: float


class Idea(NamedTuple):
    """Un achat que le spécialiste propose."""
    section: str
    key: str
    qty: float
    close: float
    stop: float
    unit: float
    vol: float
    facts: Dict[str, Optional[float]]


class Judged(NamedTuple):
    day: str                         # la dernière séance de la section
    late: int                        # jours depuis cette séance
    sells: Dict[int, str]            # pari -> pourquoi
    ideas: List[Idea]
    values: int


Closes = Callable[[str], pd.Series]


def eligible(section: str, known: Mapping[str, Instrument]) -> List[Instrument]:
    """Les valeurs qu'une technique peut vraiment suivre : un accès connu, un
    historique, un portage supportable."""
    return [i for k, i in sorted(known.items()) if i.section == section and i.known and not i.pegged and i.source != BRVM and k not in DEAR]


def read(section: str, known: Mapping[str, Instrument], closes: Closes, volumes: Closes) -> Optional[lm.Section]:
    """La section à ses dernières clôtures ; None si aucune valeur n'est prête."""
    got: Dict[str, pd.Series] = {}
    for ins in eligible(section, known):
        s = closes(ins.key).dropna()
        if len(s) >= LEAST:
            got[ins.key] = s if s.index.tz is not None else s.tz_localize("UTC")
    leader = "btc" + acces.QUOTE if section == acces.CRYPTO else ""
    if not got or (leader and leader not in got):
        return None
    traded = {k: volumes(k).reindex(s.index) for k, s in got.items()} if leader else None
    return lm.build(section, got, {k: known[k].costs.fee + known[k].costs.slip for k in got}, volumes=traded, leader=leader,
                    most=lm.TRADED if leader else 0)


def _day(sec: lm.Section, t: int) -> str:
    return str(sec.days[t].date())


def _signal(sec: lm.Section, choice: Choice) -> Tuple[tq.Signal, lm.Leave, Optional[np.ndarray]]:
    tech = tq.BY_KEY[choice.buy]
    sig = tech.on(sec, choice.numbers)
    leave, sell = (tech.leave, sig.sell) if choice.leave == "propre" else tq.leaving(sec, choice.leave)
    return sig, leave, sell


def _facts(sec: lm.Section, t: int, i: int) -> Dict[str, Optional[float]]:
    """Ce que disent les clôtures d'une valeur, pour les conseillers."""
    c = sec.own[i].close
    now = float(c.iloc[-1])

    def change(n: int) -> Optional[float]:
        return (now / float(c.iloc[-1 - n]) - 1) * 100 if len(c) > n else None
    year = c.iloc[-252:]
    mean = float(c.iloc[-200:].mean()) if len(c) >= 200 else None
    vol = sec.vol[t, i]
    return {"d1": change(1), "d5": change(5), "d21": change(21), "d63": change(63), "d252": change(252), "high": (now / float(year.max()) - 1) * 100,
            "mean200": (now / mean - 1) * 100 if mean else None, "calm": float(vol / now * 100), "stretch": (now - mean) / float(vol) if mean and vol > 0 else None}


def judge(sec: lm.Section, choice: Choice, bets: Sequence[Bet], held: Mapping[int, Tenure], pocket: float, now: datetime, since: str = "") -> Judged:
    """Les séances nouvelles d'une section, dans l'ordre : les paris tenus
    (`held`, par leur numéro) sont jugés à chaque clôture, puis viennent les
    idées du soir. `pocket` : l'argent de la section ; `since` : la dernière
    séance déjà vue ("" : première réunion)."""
    sig, leave, sell = _signal(sec, choice)
    codes, last = {o.code: i for i, o in enumerate(sec.own)}, len(sec.days) - 1
    till = lm.Till(sec, leave, sell, lm.PURSE, sec.cost, 0)
    starts: Dict[int, List[Tuple[Bet, lm.Held]]] = {}
    for b in bets:
        i = codes.get(b.key)
        if i is None:
            continue
        have = held.get(b.id)
        if have is None:                                         # l'ordre attend encore son ouverture
            till.buys[i] = (b.planned / b.unit, b.stop, b.unit, 0)
            continue
        opened = pd.Timestamp(datetime.fromtimestamp(have.at, timezone.utc).date(), tz="UTC")
        first = max(int(sec.days.searchsorted(opened)), int(sec.days.searchsorted(pd.Timestamp(b.judged or b.asked, tz="UTC"), side="right")))
        starts.setdefault(min(first, last + 1), []).append((b, lm.Held(have.qty, have.paid, b.unit, have.entry, b.stop, max(b.high, have.entry), first, b.days)))
    for t in range(min(starts, default=last + 1), last + 1):
        for b, h in starts.pop(t, []):
            till.held[codes[b.key]] = h
        till.evening(t)
    for waiting in starts.values():                              # rien de nouveau pour eux : ils comptent dans les plafonds
        for b, h in waiting:
            till.held[codes[b.key]] = h
    by = {codes[b.key]: b for b in bets if b.key in codes and b.id in held}
    sells = {by[i].id: why for i, (why, _w) in till.sells.items() if i in by}
    sells.update({by[x.code].id: x.why for x in till.trades if x.code in by})                      # plus cotée
    for i, h in till.held.items():
        by[i].stop, by[i].high, by[i].days, by[i].judged = h.stop, h.high, h.days, _day(sec, last)
    before = set(till.buys)
    till.order(last, _wanted(sec, sig, sell, choice, since), np.nan_to_num(sec.mom[last] if sig.rank is None else sig.rank[last], nan=-1e18), pocket)
    ideas = [Idea(sec.name, sec.own[i].code, qty, float(sec.close[last, i]), stop, unit, float(sec.vol[last, i]), _facts(sec, last, i))
             for i, (qty, stop, unit, _w) in till.buys.items() if i not in before]
    return Judged(_day(sec, last), (now.date() - sec.days[last].date()).days, sells, ideas, len(sec.own))


def _wanted(sec: lm.Section, sig: tq.Signal, sell: Optional[np.ndarray], choice: Choice, since: str) -> np.ndarray:
    """Les valeurs à acheter ce soir : un signal de la dernière séance, ou d'une
    séance manquée. À la première réunion, une technique qui décide une fois par
    mois reprend sa dernière décision, sans attendre le mois suivant."""
    last = len(sec.days) - 1
    back = MONTH if not since and tq.BY_KEY[choice.buy].every == "mois" else MISSED
    first = int(sec.days.searchsorted(sec.days[last] - pd.Timedelta(days=back), side="right"))
    if since:
        first = max(first, int(sec.days.searchsorted(pd.Timestamp(since, tz="UTC"), side="right")))
    if first > last:
        return np.zeros(0, int)
    asked = sig.buy[first:last + 1] & sec.ready_now[first:last + 1]
    good = asked.any(axis=0) & (sec.close[last] > 0)
    if sell is not None:
        good &= ~sell[last]
    return np.flatnonzero(good)


def follow(sec: lm.Section, choice: Choice, start: str, end: str) -> lm.Result:
    """Une poche menée par cette technique depuis `start`, sans l'équipe."""
    sig, leave, sell = _signal(sec, choice)
    return lm.replay(sec, sig.buy, sell, leave, start, end, sig.rank)
