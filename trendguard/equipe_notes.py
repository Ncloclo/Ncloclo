"""
L'auditeur du trading auto (docs/TRADING_AUTO.md) : ce que valent les avis des
conseillers, et ce que devient chaque technique en vrai.

Un avis est noté vingt séances plus tard, que l'achat ait eu lieu ou non : tous
servent à apprendre. Un conseiller n'obtient une voix que si ses « contre »
tombent juste nettement plus souvent que le hasard ; elle se perd de la même
façon. Une technique dont les trades font bien moins que ce que l'étude
annonçait est surveillée, puis suspendue.
"""

from __future__ import annotations

import math
import statistics
from dataclasses import asdict, dataclass, fields
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import pandas as pd

from .equipe_avis import AGAINST, FOR, Opinion
from .equipe_choix import Choice

AHEAD = 20                           # séances entre un avis et sa note
PROVEN = 30                          # « contre » notés avant qu'une voix puisse compter
SURE = 1.645                         # 95 %, d'un seul côté
WATCHED = 20                         # trades clos avant de juger une technique en vrai
KEPT = 4_000
FINE, WATCH, STOPPED = "", "surveillee", "suspendue"


@dataclass
class Call:
    """Un avis rendu. `result` : ce qu'a fait le cours en vingt séances, en %."""
    day: str
    section: str
    key: str
    close: float
    by: str
    view: str
    sure: int = 0
    result: Optional[float] = None

    @classmethod
    def of(cls, raw: Mapping[str, Any]) -> "Call":
        return cls(**{f.name: raw[f.name] for f in fields(cls) if f.name in raw})

    @property
    def right(self) -> Optional[bool]:
        if self.result is None or self.view not in (FOR, AGAINST):
            return None
        return (self.result > 0) == (self.view == FOR)


class Notebook:
    """Le carnet des avis."""

    def __init__(self, rows: Sequence[Mapping[str, Any]] = ()):
        self.calls: List[Call] = [Call.of(r) for r in rows]

    def plain(self) -> List[Dict[str, Any]]:
        return [asdict(c) for c in self.calls[-KEPT:]]

    def add(self, day: str, section: str, key: str, close: float, opinions: Sequence[Opinion]) -> None:
        """Les avis d'un soir sur une valeur ; le même avis n'entre qu'une fois."""
        seen = {(c.day, c.key, c.by) for c in self.calls}
        self.calls += [Call(day, section, key, close, o.by, o.view, o.sure) for o in opinions if (day, key, o.by) not in seen]

    def grade(self, closes: Callable[[str], pd.Series]) -> int:
        """Note les avis arrivés à échéance ; combien l'ont été."""
        done, read = 0, {}
        for c in self.calls:
            if c.result is not None:
                continue
            if c.key not in read:
                s = closes(c.key).dropna()
                read[c.key] = s if s.index.tz is not None else s.tz_localize("UTC")
            s = read[c.key]
            at = int(s.index.searchsorted(pd.Timestamp(c.day, tz="UTC"), side="right")) - 1 + AHEAD
            if 0 <= at - AHEAD and at < len(s):
                c.result, done = (float(s.iloc[at]) / c.close - 1) * 100, done + 1
        return done

    def board(self) -> List[Dict[str, Any]]:
        """Chaque conseiller : ses avis, ce qu'ils ont donné, et s'il a une voix."""
        graded = [c for c in self.calls if c.result is not None]
        ideas = {(c.day, c.key): c.result for c in graded}
        fell = statistics.mean([(r or 0.0) <= 0 for r in ideas.values()]) if ideas else 0.0
        out = []
        for by in dict.fromkeys(c.by for c in self.calls):
            mine = [c for c in graded if c.by == by and c.right is not None]
            against = [c for c in mine if c.view == AGAINST]
            hit = statistics.mean([bool(c.right) for c in against]) if against else None
            out.append({"by": by, "said": sum(c.by == by for c in self.calls), "graded": len(mine),
                        "right": statistics.mean([bool(c.right) for c in mine]) if mine else None, "against": len(against), "against_right": hit,
                        "fell": fell if ideas else None, "voice": _proved(hit, len(against), fell)})
        return out

    def voices(self) -> List[str]:
        return [str(r["by"]) for r in self.board() if r["voice"]]


def _proved(hit: Optional[float], n: int, chance: float) -> bool:
    """Ses « contre » tombent-ils juste plus souvent que les cours ne baissent ?"""
    if hit is None or n < PROVEN:
        return False
    spread = math.sqrt(max(chance * (1 - chance), 0.01) / n)
    return hit - chance > SURE * spread


def health(choice: Choice, results: Sequence[float]) -> str:
    """Une technique en vrai, face à ce que l'étude annonçait (en R)."""
    n = len(results)
    if n < WATCHED:
        return FINE
    mean, spread = statistics.mean(results), max(statistics.stdev(results), choice.spread_r) / math.sqrt(n)
    if mean > choice.mean_r - SURE * spread:
        return FINE
    return STOPPED if mean <= 0 else WATCH
