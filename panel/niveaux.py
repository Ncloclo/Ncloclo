"""La règle du bot sur un graphique : ses niveaux jour par jour, calculés par la
fonction même de la stratégie (trend_strategy.asset_features), pour une crypto
comme pour toute autre valeur."""

from __future__ import annotations

import math
from typing import Any, Dict, Optional, Sequence

import pandas as pd

from trendguard import trend_strategy as ts


def _num(v: Any) -> Optional[float]:
    return float(v) if v is not None and math.isfinite(float(v)) else None


def rule_levels(rows: Sequence[Sequence[float]], p: ts.TrendParams, running: bool, stale: bool = False) -> Optional[Dict[str, Any]]:
    """Pour chaque jour de ces bougies : le plus haut des N clôtures précédentes,
    que la clôture doit dépasser ; la volatilité (stop initial = clôture − k ×
    volatilité) ; et le momentum. `running` : le dernier jour n'est pas fini ; il
    n'a alors que son niveau de cassure, connu dès l'ouverture. None si
    l'historique est trop court."""
    if len(rows) <= p.breakout_n:
        return None
    f = ts.asset_features(pd.Series([float(r[4]) for r in rows]), p)
    days = []
    for i, r in enumerate(rows):
        closed = not (running and i == len(rows) - 1)
        days.append([int(r[0]), _num(f["prior_high"].iloc[i]), _num(f["vol"].iloc[i]) if closed else None,
                     _num(f["mom"].iloc[i]) if closed else None])
    return {"days": days, "breakout_n": p.breakout_n, "atr_n": p.atr_n, "init_stop_atr": p.init_stop_atr, "mom_n": p.mom_n, "stale": stale}
