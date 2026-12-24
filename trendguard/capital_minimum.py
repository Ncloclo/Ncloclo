"""
La somme minimale pour trader, selon le nombre de cryptos, de devises, de
matières premières, d'indices, d'actions et d'obligations (docs/SECTIONS.md).

D'où vient le minimum. À chaque achat, le bot ne risque que 1 % du capital
jusqu'au stop, sans mettre plus de 25 % du capital dans un marché. Plus un
marché est agité, plus son stop est loin, plus l'achat est petit. Or un ordre
trop petit est refusé (5 USDT chez Binance, à l'achat comme à la revente au
stop), et un lot de change ou un titre entier ne se coupe pas. Le capital
minimum d'un marché est donc celui où cet achat passe tout juste : l'inverse
exact de la taille calculée par le bot (trend_strategy.size_position).

Comment les nombres comptent. Chaque section choisie a sa propre poche, toutes
égales (l'étude research/sections.py a retenu ce partage) :

  - dans une poche, un marché de plus n'ajoute rien à la somme, sauf s'il est
    plus exigeant que les autres : c'est lui qui fixe la taille de la poche ;
  - une section de plus ajoute une poche entière ;
  - somme minimale = nombre de sections × la poche la plus exigeante.

Deux montants : avec les stops du jour, et « jours agités », la somme qui
suffisait 95 % des jours depuis un an (les stops s'éloignent quand un marché
s'agite). Avec elle, chaque marché devient achetable, pas tous à la fois : une
poche tient de quatre à six positions (25 % du capital au plus chacune, 6 % de
risque cumulé). Information seulement : aucune décision du bot n'en dépend.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

from . import acces
from . import multi_actifs as ma
from . import sections_rejeu as sr
from . import trend_strategy as ts

ROUGH = 0.95                         # part des jours de l'année couverte par « jours agités »
YEAR = 365
STEPS = (1, 2, 3, 5, 10, 15, 20, 30, 50, 75, 100, 150, 200, 300)  # nombres du tableau
# Pourquoi un marché suivi ne compte pas dans les nombres.
NO_ACCESS, CLOSED, YOUNG, THIN = "sans_acces", "fermee", "recente", "peu_echangee"
LOCAL = "sgi"                        # action de la BRVM : catalogue.regional
WHY = {NO_ACCESS: "aucun accès connu en petite somme (suivi seulement)",
       CLOSED: "paire fermée chez Binance",
       YOUNG: "cotation trop récente (la règle attend 250 séances)",
       THIN: "trop peu échangée (la règle exige 5 millions de dollars par jour)",
       LOCAL: "auprès d'une SGI, société de bourse agréée de l'UEMOA (hors de portée du bot)"}


def needed(close: np.ndarray, vol: np.ndarray, p: ts.TrendParams, order: float = acces.ORDER, step: float = 0.0,
           lot: float = 0.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(capital minimum, part du capital prise par l'achat, distance du stop en
    fraction du prix, coûts compris) pour chaque jour. `order` : plus petit
    ordre accepté, compté sur la revente au stop avec 5 % de marge ; `step` :
    pas de quantité, qui arrondit l'achat vers le bas ; `lot` : valeur du plus
    petit achat quand il se compte en lots ou en titres entiers."""
    entry, _stop, unit = ts.entry_levels(close, vol, p)           # la formule du bot, sur tout un historique
    share = np.minimum(p.risk_pct * entry / unit, p.max_position_pct)
    resale = entry * (1 + p.fee) - unit                           # une unité revendue à son stop, frais déduits
    with np.errstate(divide="ignore", invalid="ignore"):
        qty = order * (1 + ts.MIN_NOTIONAL_MARGIN) / np.where(resale > 0, resale, np.nan) + step
        need = np.maximum(qty * entry, lot) / share
    return need, share, np.asarray(unit / entry)


def name_of(key: str) -> str:
    """Le nom d'un marché : le symbole d'une crypto, le nom des autres."""
    return key.removesuffix(acces.QUOTE).upper() if key.endswith(acces.QUOTE) else ma.NAME.get(key, key)


def _state(key: str, access: acces.Access, last: Dict[str, float], filters: Dict[str, Dict[str, float]],
           p: ts.TrendParams) -> str:
    """Pourquoi ce marché ne compte pas, ou « » s'il compte."""
    if not access.kind:
        return NO_ACCESS
    if access.kind == "binance" and filters and access.symbol not in filters:
        return CLOSED
    if not np.isfinite(last["age"]) or last["age"] < p.min_history:
        return YOUNG
    return THIN if not last["vol30"] >= p.min_volume_usd else ""


def rows(frame: sr.Frame, filters: Optional[Dict[str, Dict[str, float]]] = None,
         p: Optional[ts.TrendParams] = None) -> List[Dict[str, Any]]:
    """Chaque marché à sa dernière clôture : où il s'achète, ce que dit la
    règle, son stop, et le capital minimum (jour, jours agités). `filters` :
    les minimums lus chez Binance (acces.read_filters)."""
    p, filters = p or ts.TrendParams(), filters or {}
    out = []
    for key, c in frame.cols.items():
        market, access = frame.markets[key], acces.reference(key)
        last = {k: float(v[-1]) for k, v in c.items()}
        close, vol = c["close"][-YEAR:], c["vol"][-YEAR:]
        rule = filters.get(access.symbol, {}) if access.kind == "binance" else {}
        lot = market.lot + market.lot_per_close * close
        need, share, stop = needed(close, vol, market.params, max(acces.ORDER, rule.get("min", 0.0)),
                                   rule.get("step", 0.0), lot)
        state = _state(key, access, last, filters, p)
        known = need[np.isfinite(need)]
        counts = not state and len(known) and np.isfinite(need[-1])
        cost = market.params.fee + market.params.slippage
        out.append({
            "key": key, "code": key.removesuffix(acces.QUOTE), "section": market.section,
            "name": name_of(key), "kind": access.kind, "symbol": access.symbol, "also": access.also, "state": state,
            "close": last["close"] if np.isfinite(last["close"]) else None,
            "up": bool(frame.allowed[key][-1]),
            "signal": bool(frame.allowed[key][-1] and ts.entry_signal(last, p)),
            "stop_pct": float(stop[-1] * 100) if counts else None,
            "share_pct": float(share[-1] * 100) if counts else None,
            "fees_pct": float(2 * cost / stop[-1] * 100) if counts else None,
            "need": float(need[-1]) if counts else None,
            "rough": float(max(need[-1], np.quantile(known, ROUGH))) if counts else None})
    order = {k: i for i, (k, _n) in enumerate(acces.SECTIONS)}
    return sorted(out, key=lambda r: (order.get(r["section"], 99), r["need"] is None, r["need"] or 0.0, r["key"]))


def usable(table: Sequence[Dict[str, Any]], section: str, field: str = "need") -> List[Dict[str, Any]]:
    """Les marchés d'une section qui comptent, du moins au plus exigeant."""
    return sorted((r for r in table if r["section"] == section and r[field] is not None), key=lambda r: r[field])


def estimate(table: Sequence[Dict[str, Any]], counts: Dict[str, int], field: str = "need") -> Dict[str, Any]:
    """Somme minimale pour ces nombres de marchés par section (les moins
    exigeants d'abord) : une poche égale par section demandée. `limit` : le
    marché qui fixe la somme ; `parts` : la poche dont chaque section aurait
    besoin à elle seule."""
    parts, picked = {}, {}
    for section, _name in acces.SECTIONS:
        n = max(0, int(counts.get(section, 0)))
        chosen = usable(table, section, field)[:n]
        if chosen:
            picked[section] = [r["key"] for r in chosen]
            parts[section] = {"count": len(chosen), "asked": n, "need": chosen[-1][field], "limit": chosen[-1]["name"]}
    if not parts:
        return {"total": 0.0, "pocket": 0.0, "sections": 0, "parts": {}, "picked": {}, "limit": ""}
    worst = max(parts.values(), key=lambda x: x["need"])
    return {"total": worst["need"] * len(parts), "pocket": worst["need"], "sections": len(parts), "parts": parts,
            "picked": picked, "limit": worst["limit"]}


def cheaper(table: Sequence[Dict[str, Any]], got: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Quand quelques marchés d'une section coûtent bien plus que le reste (un
    lot de change) : combien en garder pour diviser la somme par deux au moins,
    ou None. `got` : le calcul (`estimate`)."""
    worst = next((k for k, x in got["parts"].items() if x["need"] == got["pocket"]), None)
    if worst is None:
        return None
    others = max((x["need"] for k, x in got["parts"].items() if k != worst), default=0.0)
    mine, count = usable(table, worst), got["parts"][worst]["count"]
    for n in range(count - 1, 0, -1):
        pocket = max(others, mine[n - 1]["need"])
        if pocket * 2 <= got["pocket"]:
            return {"section": worst, "n": n, "instead": count, "total": pocket * got["sections"]}
    return None


def reach(table: Sequence[Dict[str, Any]], capital: float, sections: Sequence[str],
          field: str = "need") -> Dict[str, Tuple[int, int]]:
    """Avec ce capital partagé en poches égales : pour chaque section choisie,
    (marchés achetables, marchés qui comptent)."""
    share = capital / max(1, len(sections))
    return {k: (sum(r[field] <= share for r in usable(table, k, field)), len(usable(table, k, field))) for k in sections}


def grid(table: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Le tableau « selon le nombre » : pour 1, 2, 3, 5… marchés par section
    (0 : tous), la poche que demande chaque section (absente si elle compte
    moins de marchés) et la somme pour toutes à la fois, en poches égales."""
    lists = {k: (usable(table, k), usable(table, k, "rough")) for k, _n in acces.SECTIONS}
    most = max((len(calm) for calm, _rough in lists.values()), default=0)
    out = []
    for n in [s for s in STEPS if s < most] + ([0] if most else []):
        cells = {}
        for section, (calm, rough) in lists.items():
            if calm and n <= len(calm):
                at = (n or len(calm)) - 1
                cells[section] = {"count": at + 1, "need": calm[at]["need"], "limit": calm[at]["name"],
                                  "rough": rough[at]["rough"]}
        counts = {k: n or most for k in lists}
        calm_all, rough_all = estimate(table, counts), estimate(table, counts, "rough")
        out.append({"n": n, "cells": cells, "total": calm_all["total"], "limit": calm_all["limit"],
                    "rough": rough_all["total"]})
    return out

