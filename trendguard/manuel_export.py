"""
Vos trades du trading manuel dans un tableur (docs/TRADING_MANUEL.md) : un
fichier CSV à la française, colonnes séparées par « ; », virgule décimale.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from typing import Callable, List, Optional, Sequence

from .manuel_moteur import Trade
from .manuel_texte import KIND, RULE, SOLD
from .texte import tableur

COLUMNS = ("Valeur", "Section", "Ordre", "Achat (UTC)", "Cours d'achat", "Vente (UTC)", "Cours de vente", "Quantité", "Somme (USDT)",
           "Gain (USDT)", "Gain (R)", "Premier stop", "Vendu par", "Frais (USDT)", "Règle du bot", "Étiquette", "Note")


def _number(v: Optional[float], digits: int = 8) -> str:
    return "" if v is None else tableur(v, digits)


def _time(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%d/%m/%Y %H:%M")


def _safe(text: str) -> str:
    """Un texte qui commence comme une formule serait calculé par le tableur."""
    return "'" + text if text[:1] in ("=", "+", "-", "@") else text


def trades_csv(trades: Sequence[Trade], named: Callable[[str], Sequence[str]]) -> str:
    """Les trades clos, du plus ancien au plus récent. `named` : le nom et la
    section d'une valeur."""
    out = io.StringIO()
    w = csv.writer(out, delimiter=";", lineterminator="\r\n")
    w.writerow(COLUMNS)
    for t in trades:
        row: List[str] = [*map(_safe, named(t.key)), KIND.get(t.kind, t.kind), _time(t.at), _number(t.entry), _time(t.left), _number(t.exit), _number(t.qty),
                          _number(t.cost, 2), _number(t.pnl, 2), _number(t.r, 2), _number(t.first_stop), SOLD.get(t.why, t.why), _number(t.fees, 2), RULE.get(t.rule, "sans avis"),
                          _safe(t.tag), _safe(t.note)]
        w.writerow(row)
    return out.getvalue()
