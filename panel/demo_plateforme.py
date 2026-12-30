"""La page « Trading manuel » dans la démonstration du panneau : des cours
d'exemple pour toute valeur, une bourse fictive déjà bien remplie. Les règles
sont les vraies (trendguard/manuel*.py) ; rien n'est lu sur Internet ni écrit."""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from trendguard import bougies as bo
from trendguard import manuel_moteur as mm
from trendguard import reperes as rp
from trendguard.instruments import BINANCE, Instrument
from trendguard.manuel import START, Purse

from .demo import SHOWN, _walk
from .market import INTERVALS
from .plateforme import Platform
from .plateforme_cours import Prices, Shown

DAY = 86_400
# Section -> (retard du cours en secondes, place ouverte).
SESSIONS = {"crypto": (0, True), "forex": (30, True), "commodities": (600, True), "indices": (900, True), "stocks": (0, False), "bonds": (0, False)}
# (valeur, jours depuis l'achat, jours tenus, gain en R, vendu par, ordre, étiquette)
TRADES = (("btc/usdt", 58, 9, 2.4, "suiveur", "stop", "cassure"), ("or", 55, 14, 1.7, "objectif", "marche", "tendance"),
          ("sp500", 50, 3, -1.0, "stop", "marche", "tendance"), ("eth/usdt", 47, 2, -1.0, "stop", "stop", "cassure"),
          ("eurusd", 44, 8, 0.6, "manuel", "limite", "repli"), ("nvda", 40, 12, 3.1, "suiveur", "stop", "cassure"),
          ("cacao", 36, 5, -1.1, "stop", "marche", "tendance"), ("sol/usdt", 31, 4, -1.0, "stop", "limite", "repli"),
          ("argent", 27, 11, 1.2, "objectif", "limite", "repli"), ("nasdaq100", 21, 6, -0.4, "manuel", "marche", "tendance"),
          ("tlt", 16, 7, 0.3, "manuel", "marche", ""), ("btc/usdt", 12, 4, 1.9, "objectif", "stop", "cassure"))
# (valeur, jours depuis l'achat, cours d'achat en part du cours du moment, stop, objectif, étiquette)
HELD = (("or", 9, 0.965, 0.93, 1.12, "tendance"), ("eth/usdt", 3, 1.02, 0.94, None, "repli"), ("nvda", 6, 0.94, 0.88, 1.2, "cassure"))
RISK = 100.0                         # ce que risquait chaque trade d'exemple, en USDT


class DemoPrices(Prices):
    """Des cours d'exemple, recalés sur la clôture du catalogue."""

    def __init__(self, app: Any):
        super().__init__(app.market, lambda key: pd.Series(dtype=float), lambda url: b"", background=False)
        self.app = app

    def rows_of(self, ins: Instrument, interval: str, count: int, end: Optional[float] = None) -> List[bo.Row]:
        step = INTERVALS[interval]
        name = ins.code if ins.source == BINANCE else ins.key
        rows = _walk(name, step, count, int(time.time() if end is None else end) // step * step)
        close = next((r["close"] for r in self.app.data.rows() if r["key"] == ins.key), None)
        k = close / SHOWN.get(name, 10.0) if close and ins.source != BINANCE else 1.0
        return [[r[0], *(v * k for v in r[1:5]), r[5]] for r in rows]

    def quote(self, ins: Instrument) -> Tuple[Optional[bo.Quote], bool]:
        late, is_open = SESSIONS[ins.section]
        now, price = time.time(), self.rows_of(ins, "1h", 30)[-1][4]
        opened, closes = (None, None) if ins.section == "crypto" else (now - 3 * 3600, now + 4 * 3600) if is_open else (now + 15 * 3600, now + 21 * 3600)
        row: Dict[str, Any] = next((r for r in self.app.data.rows() if r["key"] == ins.key), {})
        change = self.market.everything()[0][ins.code][1] if ins.source == BINANCE else row.get("d1")      # la même que dans les listes
        before = price / (1 + (change or 0.0) / 100)
        self._quotes[ins.key] = bo.Quote(price, now - late if is_open else now - 5 * 3600, opened, closes, before)
        return self._quotes[ins.key], False

    def candles(self, ins: Instrument, interval: str, limit: int) -> Shown:
        return Shown(self.rows_of(ins, interval, max(10, min(1000, int(limit)))), self.quote(ins)[0], False, False)

    def closes(self, ins: Instrument) -> List[bo.Close]:
        return [bo.Close(r[0], r[0] + DAY, r[4]) for r in self.rows_of(ins, "1d", 300)[:-1]]

    def around(self, ins: Instrument, interval: str, at: float) -> List[bo.Row]:
        end = min(time.time() - INTERVALS[interval], at + 400 * INTERVALS[interval])
        return self.rows_of(ins, interval, 700, end)

    def follow(self, ins: Instrument, since: float) -> Tuple[List[mm.Bar], Optional[bo.Quote]]:
        return [], self.quote(ins)[0]


class DemoPlatform(Platform):
    EXAMPLE = True

    def __init__(self, app: Any):
        super().__init__(app, purse=Purse(), marks=rp.Marks(), prices=DemoPrices(app))
        self._filled = False

    def view(self) -> Dict[str, Any]:
        self._fill()
        return super().view()

    def told(self) -> Dict[str, Any]:
        self._fill()
        return super().told()

    def history(self) -> Dict[str, Any]:
        self._fill()
        return super().history()

    def _fill(self) -> None:
        """Garnit la bourse à la première visite : les cours d'exemple n'existent
        qu'une fois le catalogue calculé. Deux visites à la fois : la seconde attend."""
        with self.purse.lock:
            if not self._filled:
                self._filled = True
                self._furnish()

    def _furnish(self) -> None:
        b, now, known = self.purse.book, time.time(), self.known()
        b.since = now - 60 * DAY
        b.curve = []
        if "btc/usdt" in known:                            # le bitcoin du premier jour, dans la même série que le graphique du bilan
            b.base = next(r[4] for r in self.prices.candles(known["btc/usdt"], "1d", 63).rows if r[0] + DAY > b.since)       # type: ignore[union-attr]
        for key, ago, held, r, why, kind, tag in TRADES:
            if key in known:
                b.trades.append(self._trade(b.next_id(), known[key], now - ago * DAY, held, r, why, kind, tag))
        for key, ago, paid, stop, target, tag in HELD:
            if key in known:
                price = self.prices.quote(known[key])[0].price            # type: ignore[union-attr]
                b.positions.append(self._position(b.next_id(), known[key], now - ago * DAY, price, paid, stop, target, tag))
        gained, value = sum(t.pnl for t in b.trades), START
        b.cash = START + gained - sum(p.cost for p in b.positions)
        for t in b.trades:
            value += t.pnl
            b.curve.append((t.left, round(value, 2)))
        b.curve = [(b.since, START), *sorted(b.curve)]
        self._wait(known, now)

    @staticmethod
    def _trade(ident: int, ins: Instrument, at: float, held: float, r: float, why: str, kind: str, tag: str) -> mm.Trade:
        entry, stop = 100.0, 92.0
        qty = RISK / mm.loss_per_unit(entry, stop, ins.costs)
        cost, pnl = qty * entry * (1 + ins.costs.fee), r * RISK
        left = (cost + pnl) / qty / (1 - ins.costs.fee)
        return mm.Trade(ident, ins.key, kind, qty, entry, left, cost, pnl, at, at + held * DAY, why, qty * (entry + left) * ins.costs.fee, r, RISK, stop,
                        min(left, 96.0), max(left, 104.0), tag=tag, rule="signal" if r > 1 else "attendre")

    @staticmethod
    def _position(ident: int, ins: Instrument, at: float, price: float, paid: float, stop: float, target: Optional[float], tag: str) -> mm.Position:
        entry, cost = price * paid, 1_500.0
        qty = cost / (entry * (1 + ins.costs.fee))
        return mm.Position(ident, ins.key, "marche", qty, entry, cost, at, at, price * stop, price * target if target else None, None, entry,
                           qty * mm.loss_per_unit(entry, price * stop, ins.costs), price * stop, qty, fees=qty * entry * ins.costs.fee, seen=at,
                           low=entry * 0.98, high=entry * 1.03, last=price, tag=tag)

    def _wait(self, known: Any, now: float) -> None:
        """Deux ordres en attente, deux alertes, une liste."""
        b = self.purse.book
        for key, kind, part in (("btc/usdt", "limite", 0.95), ("gbpusd", "stop", 1.03)):
            if key in known:
                price = self.prices.quote(known[key])[0].price            # type: ignore[union-attr]
                b.orders.append(mm.Order(b.next_id(), key, kind, max(800.0, known[key].least), now - DAY, now, price * part if kind == "limite" else None,
                                         price * part if kind == "stop" else None, price * part * 0.94))
                self.marks.alerts.append(rp.Alert(len(self.marks.alerts) + 1, key, "en_dessous" if part < 1 else "au_dessus", price * part, now, now))
        self.marks.count = len(self.marks.alerts)
        self.marks.lists["Favoris"] = [k for k in ("btc/usdt", "or", "eurusd", "sp500", "nvda", "tlt") if k in known]
