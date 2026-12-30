"""
Le rejeu bougie par bougie (docs/TRADING_MANUEL.md) : s'exercer sur le passé, la
suite du graphique cachée, avec exactement le moteur, les coûts et les contrôles
de la bourse fictive.

La page envoie toutes vos décisions depuis le départ, chacune à la bougie où vous
l'avez prise ; ce module rejoue l'ensemble. Rien n'est gardé ici, et rien ne
touche à votre bourse.
"""

from __future__ import annotations

from dataclasses import asdict
from typing import Any, Dict, List, Mapping, Sequence

from . import manuel_bilan as mb
from . import manuel_controle as mc
from . import manuel_moteur as mm
from .bougies import Quote
from .instruments import Instrument
from .manuel import START, Purse

MOST = 150                           # décisions par rejeu


def _decide(purse: Purse, a: Mapping[str, Any], ins: Instrument, quote: Quote) -> None:
    """Une décision, prise au cours de clôture de la bougie affichée."""
    do, costs = a.get("do"), {ins.key: ins.costs}
    if do == "buy":
        seen, _events = purse.place(mc.draft(a), ins, quote, {ins.key: quote.price}, costs)
        if seen.refused:
            raise ValueError("Cet ordre n'est pas possible à ce moment du rejeu.")
    elif do == "sell":
        purse.leave(a.get("id"), (mc.number(a.get("share")) or 100.0) / 100, ins, quote)
    elif do == "change":
        purse.change(a.get("id"), a, quote, ins.costs)
    elif do == "cancel":
        purse.cancel(a.get("id"))
    else:
        raise ValueError("décision inconnue")


def rehearse(rows: Sequence[Sequence[float]], step: float, start: float, shown: float, actions: Any, ins: Instrument) -> Dict[str, Any]:
    """Le résultat d'un rejeu commencé à la bougie `start`, dont la dernière
    affichée est `shown` (heures de début). `actions` : vos décisions, chacune
    avec sa bougie (`at`). Lève ValueError si l'une d'elles est impossible."""
    if not isinstance(actions, list) or len(actions) > MOST:
        raise ValueError(f"{MOST} décisions au plus par rejeu.")
    bars = [mm.Bar(r[0], r[0] + step, *r[1:5]) for r in rows if start <= r[0] <= shown]
    if not bars:
        raise ValueError("Aucune bougie à rejouer ici.")
    now = [bars[0].end]
    purse = Purse("", lambda: now[0])
    purse.book = mm.Book(START, START, bars[0].t, base=bars[0].close)
    todo: Dict[float, List[Mapping[str, Any]]] = {}
    for a in actions:
        todo.setdefault(float(a.get("at") or 0), []).append(a)
    for bar in bars:
        now[0] = bar.end
        purse.advance(ins.key, [bar], ins.costs)
        for a in todo.get(bar.t, []):
            _decide(purse, a, ins, Quote(bar.close, bar.end))
        purse.book.curve.append((bar.end, purse.book.value({ins.key: bar.close})))
    b, price = purse.book, bars[-1].close
    return {"account": mb.summary(b, {ins.key: price}, {ins.key: ins.costs}, price), "stats": mb.stats(b.trades), "price": price,
            "positions": [mb.line(p, price, ins.costs) for p in b.positions], "orders": [asdict(o) for o in b.orders],
            "trades": [asdict(t) for t in b.trades], "curve": b.curve, "log": [e._asdict() for e in b.log]}
