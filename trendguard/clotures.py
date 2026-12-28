"""Les clôtures gardées par le bot, un fichier par valeur (`data_multi/`,
`data_sections/`, `data_brvm/`) : une date, puis des nombres, une séance par
ligne. Une seule lecture pour les trois.

Laisser pandas reconnaître les dates coûtait plus que tout le reste : 44 ms par
fichier, et la page des pays du monde s'ouvrait en 8 secondes (24/12/2026).
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd


def read(path: str, day: str = "date", price: str = "close") -> pd.Series:
    """Les clôtures d'un fichier (colonnes `day` et `price`), datées en UTC et
    dans son ordre ; vide s'il n'existe pas. Une ligne coupée (courant perdu
    pendant l'écriture) ne compte pas."""
    if not os.path.exists(path):
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], tz="UTC"))
    with open(path, encoding="utf-8") as fh:
        head, *lines = fh.read().splitlines()
    names = head.split(",")
    at, value = names.index(day), names.index(price)
    rows = [cells for line in lines if len(cells := line.split(",")) > max(at, value)]
    when = pd.DatetimeIndex(np.array([r[at][:19] for r in rows], dtype="datetime64[us]"), name=day)
    return pd.Series([float(r[value] or "nan") for r in rows], index=when.tz_localize("UTC"), name=price, dtype=float)
