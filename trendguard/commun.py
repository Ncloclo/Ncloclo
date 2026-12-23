"""Petites fonctions communes : une seule écriture de chacune.

Chaque module avait la sienne ; deux copies finissent toujours par ne plus
dire la même chose. Ici, rien que des calculs sans état : ni réseau, ni
fichier, ni réglage. Textes et nombres pour l'utilisateur : `texte.py` ;
fichiers du bot : `autonomy.py` ; lecture du web : `market_watch.http_get`.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Optional, Tuple

import numpy as np


def as_number(v: Any) -> Optional[float]:
    """Le nombre, ou None : absent, illisible ou infini."""
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def strict_json(x: Any) -> Any:
    """Le même objet en JSON strict : nombres de numpy convertis, NaN et
    infini devenus null. Sans perte, le facteur de profit vaut l'infini ;
    « Infinity » n'est pas du JSON, et la page qui le lit croit alors ses
    données absentes."""
    if isinstance(x, (float, np.floating)):
        return float(x) if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k if isinstance(k, (str, int, float)) or k is None else str(k): strict_json(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [strict_json(v) for v in x]
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.integer):
        return int(x)
    return x


def moments(x: np.ndarray) -> Tuple[float, float, float, float]:
    """Moyenne, écart-type, asymétrie, aplatissement (3 pour une loi normale)."""
    x = np.asarray(x, dtype=float)
    m, s = float(x.mean()), float(x.std(ddof=1)) if len(x) > 1 else 0.0
    if s <= 0:
        return m, 0.0, 0.0, 3.0
    z = (x - m) / s
    return m, s, float((z ** 3).mean()), float((z ** 4).mean())


def session_day(now: datetime, after: Tuple[int, int]) -> str:
    """La dernière séance close d'une place : aujourd'hui à partir de `after`
    (heure et minute UTC) un jour de semaine, sinon le jour de semaine
    d'avant."""
    day = now if (now.hour, now.minute) >= after else now - timedelta(days=1)
    while day.weekday() >= 5:
        day -= timedelta(days=1)
    return day.date().isoformat()


def recent(day: Any, now: datetime, days: int) -> bool:
    """Cette date (ISO, UTC) a-t-elle `days` jours au plus ? Absente ou
    illisible : non."""
    try:
        at = datetime.fromisoformat(str(day)).replace(tzinfo=timezone.utc)
    except ValueError:
        return False
    return now - at <= timedelta(days=days)
