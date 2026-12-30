"""
Ce que les cours disent d'une raison (docs/MECANISMES.md) : une relation
connue se voit-elle d'une semaine à l'autre ? Et ces six dernières semaines,
qu'ont fait les causes connues ?

    together   les variations hebdomadaires de deux choses, ensemble ou en sens
               contraire, sur 2018-2022 puis depuis 2023
    lately     ce qu'une chose a fait ces six dernières semaines

Des cours que le bot garde déjà, aucune requête. Une corrélation n'est pas une
cause : elle dit si la raison se voit, pas si elle est vraie.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import NamedTuple, Optional, Tuple

import pandas as pd

import v29

from . import clotures
from .mecanismes import Value
from .mecanismes_mots import SERIES

SPANS = (("2018", "2022"), ("2023", ""))
WEEKS = 60                     # en dessous, une corrélation ne dit rien
SEEN, CLEAR = 0.15, 0.35       # 0,15 : deux fois l'erreur d'une mesure faite sur 200 semaines
LATELY = 6                     # semaines
STILL = 0.25                   # sous ce quart de son mouvement habituel, une chose n'a « presque pas bougé »
IN_POINTS = frozenset(("us10y",))                      # un taux varie en points, pas en pourcentage de lui-même


class Together(NamedTuple):
    """Deux choses mesurées ensemble : la corrélation de leurs variations
    hebdomadaires sur chaque période, et le sens que la raison annonce."""
    sign: int
    rows: Tuple[Tuple[str, str, float, int], ...]      # de, à (« » : aujourd'hui), corrélation, semaines

    @property
    def seen(self) -> str:
        """« net », « faible », « non » (aucun lien, ou un lien qui change d'une
        période à l'autre) ou « inverse »."""
        same = [r * self.sign for _a, _b, r, _n in self.rows]
        if min(same) >= SEEN:
            return "net" if min(same) >= CLEAR else "faible"
        return "inverse" if max(same) <= -SEEN else "non"


class Lately(NamedTuple):
    """Ce qu'une chose a fait : jusqu'à quel jour, de combien (en points pour
    un taux), et dans quel sens (0 : presque rien)."""
    day: str
    change: float
    points: bool
    way: int


@lru_cache(maxsize=64)
def _file(path: str, _stamp: int, crypto: bool) -> pd.Series:
    return clotures.read(path, "time", "PriceUSD") if crypto else clotures.read(path)


def _read(folder: str, name: str, crypto: bool = False) -> pd.Series:
    """Un fichier de clôtures, relu seulement s'il a changé ; vide s'il
    manque."""
    path = os.path.join(v29.FILES_DIR, folder, f"{name}.csv")
    try:
        s = _file(path, os.stat(path).st_mtime_ns, crypto)
    except (OSError, ValueError):                      # absent, ou une première ligne inattendue
        return pd.Series(dtype=float)
    return s[s > 0]


def closes(code: str) -> pd.Series:
    """Les clôtures d'une valeur suivie, du plus loin que le bot les garde. Une
    crypto : l'historique des études, puis celui que les sections tiennent à
    jour."""
    if not code.endswith("USDT"):
        return _read("data_multi", code)
    old, new = (_read(folder, code[:-4].lower(), crypto=True) for folder in ("data_binance", "data_sections"))
    joined = pd.concat([old, new[new.index > old.index[-1]]]) if len(old) and len(new) else old if len(old) else new
    return joined


def _weekly(code: str) -> pd.Series:
    """Le dernier cours de chaque semaine."""
    s = closes(code)
    return s.resample("W-FRI").last().dropna() if len(s) else s


def _change(code: str, weeks: int) -> pd.Series:
    s = _weekly(code)
    return s.diff(weeks) if code in IN_POINTS else s.pct_change(weeks, fill_method=None)


def code_of(cid: str, value: Optional[Value] = None) -> Tuple[str, int]:
    """Le cours qui mesure une chose, et son sens ; celui de la valeur que nomme
    la question (« Nvidia »), jamais un autre à sa place : le S&P 500 ne dit
    rien de Sonatel. ("", 1) : rien ne la mesure."""
    if value:
        return (value.series, value.sign) if len(closes(value.series)) else ("", 1)
    return SERIES.get(cid, ("", 1))


def together(cause: str, effect: str, sign: int, causes: Optional[Value] = None, effects: Optional[Value] = None) -> Optional[Together]:
    """La relation, telle que les cours la montrent ; None : l'une des deux
    n'est mesurée par aucun cours, ou pas depuis assez longtemps. `causes`,
    `effects` : les valeurs suivies que nomme la question."""
    (a, sa), (b, sb) = code_of(cause, causes), code_of(effect, effects)
    if not a or not b or a == b:
        return None
    both = pd.concat([_change(a, 1) * sa, _change(b, 1) * sb], axis=1, join="inner").dropna()
    rows = []
    for start, end in SPANS:
        part = both.loc[start:end] if end else both.loc[start:]                      # type: ignore[misc]
        r = float(part.corr().iloc[0, 1]) if len(part) >= WEEKS else float("nan")
        if r == r:                                     # un cours immobile n'a pas de corrélation
            rows.append((start, end, r, len(part)))
    return Together(sign, tuple(rows)) if rows else None


def lately(cid: str, value: Optional[Value] = None) -> Optional[Lately]:
    """Ce qu'une chose a fait ces six dernières semaines."""
    code, sign = code_of(cid, value)
    moves = _change(code, LATELY).dropna() if code else pd.Series(dtype=float)
    if len(moves) < WEEKS:
        return None
    usual, last = float(moves.loc["2023":].std() if len(moves.loc["2023":]) >= WEEKS else moves.std()), float(moves.iloc[-1]) * sign     # type: ignore[misc]
    way = 0 if abs(last) < STILL * usual else 1 if last > 0 else -1
    return Lately(closes(code).index[-1].date().isoformat(), last, code in IN_POINTS, way)
