"""
Le bilan du trading manuel (docs/TRADING_MANUEL.md) : ce que vaut la bourse
fictive, ce que disent les trades clos, et s'ils suffisent pour conclure.

Le gain se compte en R : combien de fois le risque de départ (la perte au premier
stop). Un trade sans stop n'a pas de R. La moyenne est donnée avec sa marge
d'erreur : tant qu'elle contient zéro, le résultat peut n'être que de la chance.
"""

from __future__ import annotations

import math
import statistics
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from . import manuel_moteur as mm
from .manuel_controle import at_risk

ENOUGH = 30                          # trades clos avant de commencer à conclure
SURE = 2.0                           # la marge d'erreur, en écarts-types de la moyenne (environ 95 %)


def worst_fall(curve: Sequence[Tuple[float, float]]) -> float:
    """La plus forte baisse depuis un plus haut (−0,12 : 12 %)."""
    peak, worst = 0.0, 0.0
    for _t, v in curve:
        peak = max(peak, v)
        worst = min(worst, v / peak - 1) if peak else worst
    return worst


def summary(book: mm.Book, prices: Mapping[str, float], costs: Mapping[str, mm.Costs], bitcoin: Optional[float] = None) -> Dict[str, Any]:
    """La bourse en chiffres, au cours du moment. `bitcoin` : son cours, pour
    dire ce qu'auraient fait les mêmes espèces laissées en bitcoin."""
    value = book.value(prices)
    running = sum(p.qty * prices.get(p.key, p.last or p.entry) + p.back - p.cost for p in book.positions)
    risk = at_risk(book, costs)
    return {"capital": book.capital, "since": book.since, "value": value, "cash": book.cash, "free": book.free,
            "reserved": book.cash - book.free, "invested": value - book.cash, "gain": value - book.capital,
            "gain_pct": (value / book.capital - 1) * 100, "running": running, "closed": sum(t.pnl for t in book.trades),
            "risk": risk, "risk_pct": risk / value * 100 if value else 0.0, "fall_pct": worst_fall([*book.curve, (0.0, value)]) * 100,
            "bitcoin_pct": (bitcoin / book.base - 1) * 100 if bitcoin and book.base else None}


def line(p: mm.Position, price: Optional[float], costs: mm.Costs) -> Dict[str, Any]:
    """Une position au cours du moment : son gain, en argent, en % et en R, et
    ce qu'il lui reste jusqu'à son stop."""
    now, (stop, kind) = price or p.last or p.entry, mm.stop_of(p)
    gain = p.qty * now + p.back - p.cost
    return {"id": p.id, "key": p.key, "qty": p.qty, "entry": p.entry, "price": price, "cost": p.cost, "value": p.qty * now, "at": p.at,
            "gain": gain, "gain_pct": gain / p.cost * 100, "r": gain / p.risk if p.risk else None, "stop": stop, "stop_kind": kind,
            "own_stop": p.stop, "target": p.target, "trail_pct": p.trail * 100 if p.trail else None, "risk": p.risk, "first_stop": p.first_stop,
            "left_pct": (stop / now - 1) * 100 if stop else None, "even": mm.even(p.entry, costs), "leaving": p.leaving,
            "sold_part": 1 - p.qty / p.bought, "low": p.low, "high": p.high, "fees": p.fees, "rule": p.rule, "tag": p.tag, "note": p.note}


def _streak(trades: Sequence[mm.Trade], won: bool) -> int:
    """La plus longue suite de gains, ou de pertes."""
    best = run = 0
    for t in trades:
        run = run + 1 if (t.pnl > 0) == won and t.pnl != 0 else 0
        best = max(best, run)
    return best


def _margin(rs: Sequence[float]) -> Optional[float]:
    """La marge d'erreur de la moyenne de ces R ; None sous cinq trades."""
    return SURE * statistics.stdev(rs) / math.sqrt(len(rs)) if len(rs) >= 5 else None


def verdict(n: int, rs: Sequence[float]) -> str:
    """Ce que valent `n` trades clos, dont `rs` sont les résultats en R : un mot
    que la page et Rachelle disent en clair. « aucun » ; « peu » : trop peu pour
    juger ; « sans_stop » : trop peu ont un stop, donc un R ; « prouve » : une
    moyenne au-delà de sa marge d'erreur ; « hasard » : gagnants, mais la marge
    comprend zéro ; « perd »."""
    if not n:
        return "aucun"
    if n < ENOUGH:
        return "peu"
    if len(rs) < ENOUGH:
        return "sans_stop"
    mean = statistics.mean(rs)
    return "perd" if mean <= 0 else "prouve" if mean > (_margin(rs) or 0.0) else "hasard"


def stats(trades: Sequence[mm.Trade]) -> Dict[str, Any]:
    """Ce que disent ces trades clos."""
    won, lost = [t.pnl for t in trades if t.pnl > 0], [t.pnl for t in trades if t.pnl < 0]
    rs = [t.r for t in trades if t.r is not None]
    mean = statistics.mean(rs) if rs else None
    # Jusqu'où un gagnant est d'abord descendu, en part de son risque : de quoi juger la place du stop.
    heat = [(t.entry - t.low) / (t.entry - t.first_stop) for t in trades if t.pnl > 0 and t.first_stop and t.entry > t.first_stop]
    return {"n": len(trades), "won": len(won), "lost": len(lost), "win_pct": len(won) / len(trades) * 100 if trades else None,
            "pnl": sum(t.pnl for t in trades), "fees": sum(t.fees for t in trades),
            "mean_won": statistics.mean(won) if won else None, "mean_lost": statistics.mean(lost) if lost else None,
            "payoff": statistics.mean(won) / -statistics.mean(lost) if won and lost else None,
            "factor": sum(won) / -sum(lost) if lost else None, "mean": statistics.mean([t.pnl for t in trades]) if trades else None,
            "mean_r": mean, "margin_r": _margin(rs), "best": max((t.pnl for t in trades), default=None),
            "worst": min((t.pnl for t in trades), default=None), "best_run": _streak(trades, True), "worst_run": _streak(trades, False),
            "held": statistics.median([t.left - t.at for t in trades]) if trades else None,
            "heat": statistics.mean(heat) if heat else None, "without_stop": sum(t.risk is None for t in trades),
            "verdict": verdict(len(trades), rs)}


def split(trades: Sequence[mm.Trade], of: Callable[[mm.Trade], str]) -> List[Dict[str, Any]]:
    """Les mêmes trades rangés (par section, étiquette, avis de la règle…), du
    groupe le plus fourni au moins fourni."""
    groups: Dict[str, List[mm.Trade]] = {}
    for t in trades:
        groups.setdefault(of(t), []).append(t)
    rows = [{"name": name, **{k: s[k] for k in ("n", "win_pct", "pnl", "mean_r", "factor")}}
            for name, mine in groups.items() for s in [stats(mine)]]
    return sorted(rows, key=lambda r: (-r["n"], r["name"]))


def spread(trades: Sequence[mm.Trade]) -> List[Dict[str, Any]]:
    """Combien de trades par tranche d'un R, de −3 et moins à +5 et plus."""
    counts = {k: 0 for k in range(-3, 6)}
    for t in trades:
        if t.r is not None:
            counts[max(-3, min(5, math.floor(t.r)))] += 1
    return [{"from": k, "n": n} for k, n in counts.items()]
