"""
Avant un ordre du trading manuel (docs/TRADING_MANUEL.md) : ce qui l'empêche, ce
qui doit être dit, et ce qu'il représente. Ni réseau ni fichier.

Un refus vient d'une impossibilité (pas assez d'espèces, stop au-dessus de
l'achat). Un avertissement n'empêche rien : c'est votre décision. Deux seuils
sont les règles du bot lui-même : 25 % du capital dans une position, 6 % de
risque cumulé. Celui des frais, 10 % du risque, vient d'une mesure : le bot en
laisse 8,6 % avec ses stops les plus serrés, et un stop à 0,4 % en coûterait la
moitié.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional

from . import manuel_moteur as mm
from .instruments import Instrument

RISK_HIGH = 0.02                     # part du capital risquée par un seul ordre
SHARE_HIGH = 0.25                    # part du capital dans une seule position
TOTAL_HIGH = 0.06                    # risque de toutes les positions ouvertes
FEES_HIGH = 0.10                     # frais aller-retour, en part du risque
RATIO_LOW = 1.5                      # gain visé pour 1 risqué
TRAIL_LEAST, TRAIL_MOST = 0.002, 0.5
MOST_LINES = 60                      # ordres et positions à la fois
LIFE = {"": None, "1j": 86_400.0, "7j": 7 * 86_400.0, "30j": 30 * 86_400.0}      # validité d'un ordre, en secondes
TEXT_MOST, TAG_MOST = 500, 24


def number(v: Any) -> Optional[float]:
    """Un nombre écrit dans la page, positif ; None s'il manque. Lève ValueError
    s'il est illisible."""
    if v is None or v == "":
        return None
    try:
        got = float(re.sub(r"\s", "", str(v)).replace(",", "."))
    except ValueError:
        raise ValueError(f"Ce nombre ne se lit pas : {str(v)[:20]}") from None
    if not math.isfinite(got) or got <= 0:
        raise ValueError("Un nombre doit être supérieur à zéro.")
    return got


@dataclass
class Draft:
    """Ce que la page demande."""
    kind: str
    amount: Optional[float]
    limit: Optional[float] = None
    trigger: Optional[float] = None
    stop: Optional[float] = None
    target: Optional[float] = None
    trail: Optional[float] = None
    life: str = ""
    risk: Optional[float] = None     # part du capital à risquer : la somme s'en déduit
    linked: bool = False             # lié au dernier ordre en attente de cette valeur
    tag: str = ""
    note: str = ""


def draft(body: Mapping[str, Any]) -> Draft:
    """La demande de la page, lue. Lève ValueError si elle est illisible."""
    kind, life = str(body.get("kind") or "marche"), str(body.get("life") or "")
    if kind not in mm.KINDS or life not in LIFE:
        raise ValueError("ordre inconnu")
    trail, risk = number(body.get("trail_pct")), number(body.get("risk_pct"))
    return Draft(kind, number(body.get("amount")), number(body.get("limit")) if kind in ("limite", "stop_limite") else None,
                 number(body.get("trigger")) if kind in ("stop", "stop_limite") else None, number(body.get("stop")),
                 number(body.get("target")), None if trail is None else trail / 100, life, None if risk is None else risk / 100,
                 body.get("linked") is True, str(body.get("tag") or "").strip()[:TAG_MOST], str(body.get("note") or "").strip()[:TEXT_MOST])


@dataclass
class Review:
    """L'ordre vu d'avance. `refused` et `warned` : {code : nombres à dire}."""
    entry: float
    amount: float = 0.0
    figures: Dict[str, Optional[float]] = field(default_factory=dict)
    refused: Dict[str, Dict[str, float]] = field(default_factory=dict)
    warned: Dict[str, Dict[str, float]] = field(default_factory=dict)


def expected(d: Draft, price: float, costs: mm.Costs) -> float:
    """Le cours auquel l'ordre devrait s'exécuter, glissement compris."""
    worse = 1 + costs.slip
    if d.kind == "limite":
        return min(price * worse, d.limit or price)
    if d.kind in ("stop", "stop_limite"):
        paid = max(price, d.trigger or price) * worse
        return paid if d.limit is None else min(paid, d.limit)
    return price * worse


def level(d: Draft, entry: float) -> Optional[float]:
    """Le premier stop de la position : le vôtre, ou le suiveur s'il est plus haut."""
    trailing = entry * (1 - d.trail) if d.trail else None
    return max((x for x in (d.stop, trailing) if x is not None), default=None)


def amount_for(risk: float, capital: float, entry: float, stop: float, costs: mm.Costs) -> float:
    """La somme à engager pour perdre `risk` × `capital` au stop, pas davantage."""
    per_unit = mm.loss_per_unit(entry, stop, costs)
    return risk * capital / per_unit * entry * (1 + costs.fee) if per_unit > 0 else 0.0


def fitted(amount: float, ins: Instrument) -> float:
    """La somme possible juste sous celle demandée : au centime, ou en lots
    entiers."""
    if ins.lot:
        return math.floor(amount / ins.lot + 1e-9) * ins.lot
    return math.floor(amount * 100 + 1e-6) / 100


def at_risk(book: mm.Book, costs: Mapping[str, mm.Costs]) -> float:
    """Ce que perdraient toutes les positions si leurs stops étaient touchés
    maintenant ; celles sans stop comptent pour leur valeur d'achat."""
    total = 0.0
    for p in book.positions:
        stop, _kind = mm.stop_of(p)
        share = p.cost * p.qty / p.bought
        total += share if stop is None else max(0.0, share - p.qty * mm.net(stop, costs.get(p.key, mm.Costs(0.0, 0.0))))
    return total


def _impossible(d: Draft, r: Review, stop: Optional[float], ins: Instrument, book: mm.Book) -> None:
    if d.kind in ("limite", "stop_limite") and d.limit is None:
        r.refused["limite_absente"] = {}
    if d.kind in ("stop", "stop_limite") and d.trigger is None:
        r.refused["declenchement_absent"] = {}
    if d.stop is not None and d.stop >= r.entry:
        r.refused["stop_haut"] = {"entry": r.entry}
    if d.target is not None and d.target <= r.entry:
        r.refused["objectif_bas"] = {"entry": r.entry}
    if d.trail is not None and not TRAIL_LEAST <= d.trail <= TRAIL_MOST:
        r.refused["suiveur"] = {"least": TRAIL_LEAST * 100, "most": TRAIL_MOST * 100}
    if d.risk is not None and stop is None:
        r.refused["risque_sans_stop"] = {}
    if len(book.orders) + len(book.positions) >= MOST_LINES:
        r.refused["trop"] = {"most": MOST_LINES}
    if r.amount <= 0 and d.amount is None and d.risk is None:
        r.refused["somme"] = {}
    elif r.amount < ins.least - 1e-6:
        r.refused["minimum"] = {"least": ins.least, "lot": ins.lot}
    if r.amount > book.free + 1e-6:
        r.refused["especes"] = {"free": book.free}


def _said(d: Draft, r: Review, price: float, ins: Instrument, total: float, capital: float) -> None:
    f = r.figures
    if f["risk"] is None:
        r.warned["sans_stop"] = {}
    else:
        if (f["fees_share"] or 0.0) > FEES_HIGH:
            r.warned["stop_serre"] = {"share": (f["fees_share"] or 0.0) * 100}
        if (f["risk_share"] or 0.0) > RISK_HIGH + 1e-9:
            r.warned["risque"] = {"share": (f["risk_share"] or 0.0) * 100}
        if capital and (total + (f["risk"] or 0.0)) / capital > TOTAL_HIGH + 1e-9:
            r.warned["risque_total"] = {"share": (total + (f["risk"] or 0.0)) / capital * 100}
        if f["ratio"] is not None and f["ratio"] < RATIO_LOW:
            r.warned["ratio"] = {"ratio": f["ratio"]}
    if (f["share"] or 0.0) > SHARE_HIGH + 1e-9:
        r.warned["gros"] = {"share": (f["share"] or 0.0) * 100}
    if ins.pegged:
        r.warned["parite"] = {}
    if not ins.known:
        r.warned["estime"] = {"cost": (ins.costs.fee + ins.costs.slip) * 100}
    if (d.kind == "limite" and d.limit is not None and d.limit >= price) or (d.trigger is not None and d.trigger <= price):
        r.warned["aussitot"] = {}


def review(d: Draft, book: mm.Book, ins: Instrument, price: float, value: float, total: float = 0.0) -> Review:
    """L'ordre vu d'avance, au cours `price`. `value` : ce que vaut la bourse
    aujourd'hui ; `total` : ce que risquent déjà ses positions (`at_risk`)."""
    r = Review(expected(d, price, ins.costs))
    stop = level(d, r.entry)
    if d.risk is not None and stop is not None and stop < r.entry:
        r.amount = fitted(min(amount_for(d.risk, value, r.entry, stop, ins.costs), book.free), ins)
    elif d.amount is not None:
        r.amount = fitted(d.amount, ins)
    qty = r.amount / (r.entry * (1 + ins.costs.fee))
    risk = None if stop is None or stop >= r.entry else qty * mm.loss_per_unit(r.entry, stop, ins.costs)
    gain = None if d.target is None or d.target <= r.entry else qty * d.target * (1 - ins.costs.fee) - r.amount
    fees = qty * (r.entry + (stop or r.entry)) * (ins.costs.fee + ins.costs.slip)
    r.figures = {"qty": qty, "stop": stop, "risk": risk, "gain": gain, "fees": fees, "even": mm.even(r.entry, ins.costs),
                 "share": r.amount / value if value else None, "risk_share": risk / value if risk is not None and value else None,
                 "ratio": gain / risk if gain is not None and risk else None, "fees_share": fees / risk if risk else None,
                 "lots": r.amount / ins.lot if ins.lot else None}
    _impossible(d, r, stop, ins, book)
    _said(d, r, price, ins, total, value)
    return r
