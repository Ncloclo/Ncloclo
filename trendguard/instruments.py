"""
Ce qu'il faut savoir d'une valeur pour en simuler l'achat (docs/TRADING_MANUEL.md) :
d'où viennent ses cours, ce que coûte un ordre, et le plus petit ordre possible.

Toutes les valeurs du catalogue s'essaient en argent fictif, même celles qu'une
petite somme ne peut pas acheter pour de vrai. Les coûts sont ceux de l'accès
retenu par le bot (acces.py). Sans accès connu, ils sont estimés, et c'est dit :

  - actions de la BRVM : 1,4 % par ordre (courtage d'une SGI autour de 1 %,
    commissions de la bourse 0,3 %, taxe ; fluxbourse.com, lu le 30/12/2026) ;
  - les autres : 0,1 % par ordre, le double d'un fonds de New York.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Mapping, Optional, Sequence

from . import acces
from . import capital_minimum as cm
from . import multi_actifs as ma
from . import trend_strategy as ts
from .manuel_moteur import Costs

BINANCE, YAHOO, BRVM = "binance", "yahoo", "brvm"
LOCAL = "brvm_"                      # clé d'une action de la BRVM (catalogue.regional)
LOCAL_COST, GUESSED_COST = 0.014, 0.001


@dataclass(frozen=True)
class Instrument:
    """Une valeur prête à être simulée. `lot` : la somme d'un lot ou d'un titre
    entier, qui ne se coupe pas (0 : toute somme) ; `known` : ses coûts sont ceux
    d'un accès réel, pas une estimation."""
    key: str
    code: str
    section: str
    source: str
    symbol: str
    costs: Costs
    least: float
    lot: float
    kind: str
    access: str
    pegged: bool
    known: bool


def rates(rows: Sequence[Mapping[str, Any]]) -> Dict[str, float]:
    """Ce que vaut une unité de chaque grande monnaie, en dollars, d'après le
    catalogue : de quoi compter un lot de change ou un titre entier."""
    return acces.dollars({str(r["code"]): float(r["close"]) for r in rows if r["section"] == "forex" and r["close"]})


def of(row: Mapping[str, Any], money: Optional[Mapping[str, float]] = None) -> Optional[Instrument]:
    """La valeur d'une ligne du catalogue ; None si ses cours n'arrivent plus
    (paire fermée chez Binance) ou si la valeur de son lot est inconnue."""
    key, code, section = str(row["key"]), str(row["code"]), str(row["section"])
    if row.get("state") == cm.CLOSED:
        return None
    if key.startswith(LOCAL):
        return Instrument(key, code, section, BRVM, str(row.get("symbol") or ""), Costs(LOCAL_COST, 0.0), acces.ORDER, 0.0, "", "", False, False)
    access = acces.reference(key)
    p = acces.params_at(access, ts.TrendParams())
    costs = Costs(p.fee, p.slippage) if access.kind else Costs(GUESSED_COST, 0.0)
    if section == acces.CRYPTO:
        return Instrument(key, code, section, BINANCE, code.upper(), costs, acces.ORDER, 0.0, access.kind, access.symbol, False, True)
    lot = acces.smallest_lot(code, access, float(row.get("close") or 0.0), dict(money or {}))
    if lot != lot or code not in ma.SYMBOL:                              # monnaie sans cours : NaN
        return None
    return Instrument(key, code, section, YAHOO, ma.SYMBOL[code], costs, max(acces.ORDER, lot), lot, access.kind, access.symbol,
                      bool(row.get("pegged")), bool(access.kind))
