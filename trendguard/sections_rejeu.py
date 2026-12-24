"""
Toutes les sections dans un même portefeuille : la règle du bot rejouée sur les
cryptos, devises, matières premières, indices, actions et obligations, « au
même titre » (docs/SECTIONS.md ; étude : research/sections.py).

Rien de la règle ne change : cassure, momentum, stops, 1 % de risque par
position, 8 positions, 6 % de risque cumulé, 25 % du capital par position, et
la boucle de backtest du bot (trend_strategy.backtest). Chaque marché garde le
régime déjà validé pour lui : BTC au-dessus de sa moyenne de 150 jours pour les
cryptos (stops resserrés sinon, comme le bot), sa propre moyenne de 150 séances
pour les autres ; et le coût de l'accès retenu (acces.py).

Une seule chose est nouvelle : qui passe d'abord quand plusieurs marchés
donnent leur signal. Le bot prend le plus fort momentum, ce qui sert presque
toujours une crypto. Ici, la section qui a le moins de positions passe d'abord,
avec son meilleur signal. Quatre partages du capital sont étudiés (SHARES).

Le calendrier compte tous les jours, week-ends compris : un marché fermé garde
son dernier cours (15 jours au plus) et ne peut ni casser un plus haut, ni être
acheté.
"""

from __future__ import annotations

import dataclasses
from collections import Counter
from dataclasses import dataclass, field
from typing import AbstractSet, Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import acces
from . import multi_actifs as ma
from . import trend_strategy as ts

CLOSED_DAYS = 15                     # jours de fermeture d'une place, au plus (fêtes d'Asie comprises)
MAJORS = ("eurusd", "gbpusd", "audusd", "nzdusd", "usdcad", "usdchf", "usdjpy")     # la monnaie des lots de change
STRONGEST, TURNS, EQUAL, POCKETS = "momentum", "tour", "part", "poches"
SHARES: Tuple[Tuple[str, str], ...] = (
    (STRONGEST, "capital commun, au plus fort momentum (le classement du bot)"),
    (TURNS, "capital commun, les sections à tour de rôle"),
    (EQUAL, "capital commun, à tour de rôle, une part égale au plus par section"),
    (POCKETS, "une poche séparée et égale par section"))

Chosen = Callable[[int], AbstractSet[str]]


@dataclass(frozen=True)
class Market:
    """Un marché du portefeuille : sa section, et les conditions de son accès."""
    key: str
    section: str
    params: ts.TrendParams           # la règle, aux coûts de cet accès
    lot: float = 0.0                 # plus petit achat, en part fixe (USDT)…
    lot_per_close: float = 0.0       # … et en part du cours (lots, titres entiers)

    def least(self, close: float) -> float:
        return self.lot + self.lot_per_close * close


@dataclass
class Frame:
    """Tous les marchés sur le calendrier commun, prêts à être rejoués."""
    index: pd.DatetimeIndex
    cols: Dict[str, Dict[str, np.ndarray]]
    allowed: Dict[str, np.ndarray]                   # régime : achat permis ce jour-là
    btc_up: np.ndarray                               # régime BTC (stops des cryptos)
    markets: Dict[str, Market] = field(default_factory=dict)


def market_of(key: str, p: ts.TrendParams, rates: Optional[Dict[str, float]] = None) -> Market:
    """Les conditions d'un marché, d'après son accès retenu. `rates` : ce que
    valent les monnaies en dollars (acces.dollars)."""
    access = acces.reference(key)
    fixed = acces.smallest_lot(key, access, 0.0, rates)
    return Market(key, acces.section_of(key), acces.params_at(access, p), lot=fixed,
                  lot_per_close=acces.smallest_lot(key, access, 1.0, rates) - fixed)


def build(crypto: pd.DataFrame, volume: pd.DataFrame, others: pd.DataFrame,
          p: Optional[ts.TrendParams] = None) -> Frame:
    """Assemble cryptos (clôtures et volumes Binance) et autres marchés
    (clôtures Yahoo) sur un calendrier de tous les jours."""
    p = p or ts.TrendParams()
    first, last = crypto.index[0], crypto.index[-1]
    index = pd.date_range(first, last, freq="D")
    close = crypto.reindex(index)
    cols, regime = ts.precompute(close, volume.reindex(index), p)
    out = {a + acces.QUOTE: c for a, c in cols.items()}
    allowed = {a: regime for a in out}
    raw = others.reindex(index.union(others.index)) if len(others.columns) else pd.DataFrame(index=index)
    keep = raw.index.isin(index)
    if len(raw.columns):
        trend = ma.own_trend(raw, limit=CLOSED_DAYS)
        for a, c in ma.features(raw, p, limit=CLOSED_DAYS).items():
            out[a] = {k: v[keep] for k, v in c.items()}
            allowed[a] = trend[a][keep]
    rates = acces.dollars({c: float(others[c].dropna().iloc[-1]) for c in MAJORS if c in others and others[c].notna().any()})
    return Frame(index, out, allowed, regime, {a: market_of(a, p, rates) for a in out})


def _sized(m: Market, s: Dict[str, float], risk_quote: float, equity: float, cash: float,
           room: Optional[float]) -> Optional[Dict[str, Any]]:
    """L'achat d'un marché, dimensionné comme le bot aux coûts de son accès ;
    None s'il est trop petit pour y être passé. `room` : ce que sa section
    peut encore prendre du capital."""
    p = m.params
    entry, stop, unit = ts.entry_levels(s["close"], s["vol"], p)
    if stop <= 0 or unit <= 0:
        return None
    if room is not None:
        if room <= 0:
            return None
        p = dataclasses.replace(p, max_position_pct=min(p.max_position_pct, room / equity))
    sized = ts.size_position(entry, unit, risk_quote, equity, cash, p)
    if sized is None or not sized[0] * entry >= m.least(s["close"]):          # plus petit achat inconnu (NaN) : refusé
        return None
    qty, cost = sized
    return {"asset": m.key, "qty": qty, "ref_price": s["close"], "entry": entry, "stop": stop, "vol": s["vol"],
            "risk_quote": qty * unit, "cost": cost, "mom": s["mom"]}


def plan_by_turns(holdings: Dict[str, ts.Holding], snap: Dict[str, Dict[str, float]], equity: float, cash: float,
                  mult: float, markets: Dict[str, Market], p: ts.TrendParams, together: bool = False,
                  share: Optional[float] = None) -> List[Dict[str, Any]]:
    """Achats du jour : la section qui a le moins de positions passe d'abord,
    avec son meilleur signal ; à égalité, le plus fort momentum. Signaux,
    tailles et plafonds de plan_entries. `together` : une seule file, au plus
    fort momentum (le classement du bot). `share` : part du capital qu'une
    section peut occuper au plus."""
    group = (lambda a: "") if together else (lambda a: markets[a].section)
    waiting: Dict[str, List[Tuple[float, str]]] = {}
    for a, s in snap.items():
        if a not in holdings and ts.entry_signal(s, p):
            waiting.setdefault(group(a), []).append((s["mom"], a))
    for queue in waiting.values():
        queue.sort()                                 # le meilleur signal en dernier
    count = Counter(group(a) for a in holdings)
    used = {g: 0.0 for g in waiting}
    for a, h in holdings.items():
        if group(a) in used:
            used[group(a)] += h.qty * snap[a]["close"] if a in snap else h.cost
    open_risk = sum(h.risk_quote for h in holdings.values())
    risk_quote, most = p.risk_pct * equity * mult, p.max_total_risk * equity * mult + 1e-9
    plans: List[Dict[str, Any]] = []
    while waiting and risk_quote > 0 and len(holdings) + len(plans) < p.max_positions:
        g = min(waiting, key=lambda k: (count[k], -waiting[k][-1][0]))
        _mom, a = waiting[g].pop()
        if not waiting[g]:
            del waiting[g]
        if open_risk + risk_quote > most:
            break
        room = None if share is None else share * equity - used[g]
        plan = _sized(markets[a], snap[a], risk_quote, equity, cash, room)
        if plan is None:
            continue
        plans.append(plan)
        cash -= plan["cost"]
        open_risk += plan["risk_quote"]
        used[g] += plan["qty"] * plan["ref_price"]
        count[g] += 1
    return plans


def replay(frame: Frame, start: str, end: str, capital: float, chosen: Chosen, mode: str = TURNS,
           sections: int = len(acces.SECTIONS), p: Optional[ts.TrendParams] = None) -> ts.PortfolioResult:
    """Le portefeuille d'un capital commun, du jour `start` au jour `end`, par
    la boucle du bot. `chosen(i)` : les marchés choisis le jour i ; un marché
    retiré du choix reste géré jusqu'à sa vente."""
    p = p or ts.TrendParams()
    free = dataclasses.replace(p, fee=0.0, slippage=0.0)          # chaque marché porte ses propres coûts
    costs = {a: m.params.fee + m.params.slippage for a, m in frame.markets.items()}
    share = 1 / max(1, sections) if mode == EQUAL else None

    def plan(i: int, holdings: Dict[str, ts.Holding], snap: Dict[str, Dict[str, float]], equity: float, cash: float,
             mult: float) -> List[Dict[str, Any]]:
        wanted = chosen(i)
        able = {a: s for a, s in snap.items() if a in holdings or (a in wanted and frame.allowed[a][i])}
        return plan_by_turns(holdings, able, equity, cash, mult, frame.markets, p, mode == STRONGEST, share)

    def tighten(i: int, holdings: Dict[str, ts.Holding], snap: Dict[str, Dict[str, float]]) -> List[Tuple[str, str]]:
        """Régime BTC baissier : les stops des cryptos se resserrent, comme le bot."""
        if not frame.btc_up[i]:
            for a, h in holdings.items():
                if frame.markets[a].section == acces.CRYPTO and np.isfinite(snap[a]["vol"]):
                    h.stop = max(h.stop, ts.trailing_stop(h.high, snap[a]["vol"], p, False))
        return []

    hooks = ts.BacktestHooks(plan=plan, sell=tighten, exec_cost=lambda a, _notional, _side: costs[a])
    always = np.ones(len(frame.index), dtype=bool)
    shell = pd.DataFrame(index=frame.index)
    return ts.backtest(shell, None, free, start, end, capital=capital, pre=(frame.cols, always), hooks=hooks)


def pocket_parts(frame: Frame, start: str, end: str, capital: float, chosen: Chosen, sections: Sequence[str],
                 p: Optional[ts.TrendParams] = None) -> Dict[str, ts.PortfolioResult]:
    """Une poche séparée par section, de même taille au départ, jamais
    rééquilibrée : le portefeuille de chacune."""
    parts = {}
    for section in sections:
        inside = {a for a, m in frame.markets.items() if m.section == section}
        parts[section] = replay(frame, start, end, capital / len(sections),
                                lambda i, _in=inside: chosen(i) & _in, p=p)
    return parts


def pockets(frame: Frame, start: str, end: str, capital: float, chosen: Chosen, sections: Sequence[str],
            p: Optional[ts.TrendParams] = None) -> ts.PortfolioResult:
    """Toutes les poches ensemble : la somme de leurs portefeuilles."""
    parts = list(pocket_parts(frame, start, end, capital, chosen, sections, p).values())
    equity = sum(r.equity for r in parts[1:]) + parts[0].equity
    trades = sorted((t for r in parts for t in r.trades), key=lambda t: t["exit_date"])
    held = sum(r.exposure * r.equity for r in parts[1:]) + parts[0].exposure * parts[0].equity
    out = ts.PortfolioResult(equity, trades, held / equity, p or ts.TrendParams())
    out.metrics = ts.compute_metrics(equity, trades)
    out.holdings = {a: h for r in parts for a, h in r.holdings.items()}
    return out
