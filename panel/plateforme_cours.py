"""Les cours de toute valeur, pour la page « Trading manuel » : bougies, cours du
moment et séance, qu'elle vienne de Binance (cryptos), de Yahoo Finance (devises,
matières premières, indices, actions, obligations) ou de la BRVM (clôtures
seulement). Sans attente (fraicheur.py)."""

from __future__ import annotations

import math
import time
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Tuple

import pandas as pd

from trendguard import bougies as bo
from trendguard import market_watch as mw
from trendguard.instruments import BINANCE, BRVM, Instrument
from trendguard.manuel_moteur import Bar

from .fraicheur import Fresh
from .market import INTERVALS, MOST

OPEN_TTL = {"1m": 20.0, "5m": 30.0, "15m": 60.0, "1h": 60.0, "4h": 120.0, "1d": 120.0, "1w": 600.0}     # place ouverte
CLOSED_TTL = 600.0
QUOTE_TTL = 30.0
SIZES = (300, 1000)                  # bougies lues par paliers : une lecture sert tous les graphiques
SPARE = 10                           # bougies de marge, pour une lecture d'un seul tenant
# Ce que chaque unité couvre en une lecture, de la plus fine à la plus large.
COVERED = {BINANCE: {iv: float((MOST - SPARE) * INTERVALS[iv]) for iv in ("1m", "5m", "15m", "1h", "4h", "1d")},
           "yahoo": {"1m": 1.0 * bo.DAY, "5m": 5.0 * bo.DAY, "15m": 50.0 * bo.DAY, "1h": 700.0 * bo.DAY, "1d": math.inf}}
LOCAL_CLOSE = 15.0 * 3600            # la BRVM clôt à 15:00 UTC : l'heure de ses cours
DAYS = 300                           # séances dont une alerte à la clôture a besoin (moyenne de 250 séances)
BEFORE, AFTER = 300, 690             # bougies d'un rejeu, avant et après son départ
PAST_TTL = 86_400.0                  # le passé ne change pas


class Shown(NamedTuple):
    """Des bougies à dessiner. `stale` : la source n'a pas répondu, ce sont les
    dernières lues ; `closes` : seules les clôtures sont connues."""
    rows: List[bo.Row]
    quote: Optional[bo.Quote]
    stale: bool
    closes: bool


class Prices(Fresh):
    """Les cours de toute valeur. `market` : ceux de Binance ; `local` : les
    clôtures gardées d'une action de la BRVM."""

    def __init__(self, market: Any, local: Callable[[str], pd.Series], fetch: bo.Fetch = mw.http_get, background: bool = True,
                 clock: Callable[[], float] = time.time):
        super().__init__("cours-marches", background, clock)
        self.market, self.local, self.fetch = market, local, fetch
        self._quotes: Dict[str, bo.Quote] = {}
        self._sizes: Dict[str, int] = {}

    # ---------- La BRVM : une clôture par séance ----------

    def _local(self, ins: Instrument) -> Tuple[List[bo.Row], Optional[bo.Quote]]:
        s = self.local(ins.key).dropna()
        rows = [[float(day.timestamp()), *[float(v)] * 4, 0.0] for day, v in s.items()]
        if not rows:
            return rows, None
        day, before = rows[-1][0], rows[-2][4] if len(rows) > 1 else None
        return rows, bo.Quote(rows[-1][4], day + LOCAL_CLOSE, day, day + LOCAL_CLOSE, before)

    # ---------- Le cours du moment ----------

    def last(self, key: str) -> Optional[bo.Quote]:
        """Le dernier cours lu de cette valeur, sans rien demander."""
        return self._quotes.get(key)

    def _seen(self, ins: Instrument, quote: Optional[bo.Quote]) -> None:
        old = self._quotes.get(ins.key)
        if quote is None or (old is not None and quote.at < old.at):
            return
        if quote.before is None and old is not None and old.opens == quote.opens:      # des bougies courtes ne disent pas la veille
            quote = quote._replace(before=old.before)
        self._quotes[ins.key] = quote

    def _alive(self, ins: Instrument) -> bool:
        """Faut-il relire souvent cette valeur ? Oui place ouverte, et aux heures
        habituelles de sa séance : la source annonce une ouverture en retard."""
        known, now = self._quotes.get(ins.key), self.clock()
        if known is None or known.opens is None or known.closes is None:
            return True
        return known.is_open(now) or (now - known.opens) % bo.DAY < known.closes - known.opens

    def _coin(self, ins: Instrument) -> Tuple[Optional[bo.Quote], bool]:
        """Une crypto n'a pas de séance : sa variation est celle de 24 heures."""
        got, stale = self.market.tickers([ins.code])
        seen = got.get(ins.code) or {}
        price, change = seen.get("price"), seen.get("change_pct")
        if not price:
            return None, stale
        before = float(price) / (1 + float(change) / 100) if change is not None and change > -100 else None
        return bo.Quote(float(price), self.clock(), before=before), stale

    def quote(self, ins: Instrument) -> Tuple[Optional[bo.Quote], bool]:
        """Le cours du moment, et s'il est resté sans réponse."""
        if ins.source == BRVM:
            quote, stale = self._local(ins)[1], False
        elif ins.source == BINANCE:
            quote, stale = self._coin(ins)
        else:
            def load() -> Optional[bo.Quote]:
                return bo.read(ins.symbol, "1d", 2, ins.section, self.fetch, self.clock()).quote
            quote, stale = self.kept(f"quote:{ins.symbol}", QUOTE_TTL if self._alive(ins) else CLOSED_TTL, load)
        self._seen(ins, quote)
        return self._quotes.get(ins.key), stale

    # ---------- Les bougies d'un graphique ----------

    def candles(self, ins: Instrument, interval: str, limit: int) -> Shown:
        if interval not in INTERVALS:
            raise ValueError(f"intervalle inconnu : {interval}")
        limit = max(10, min(MOST, int(limit)))
        if ins.source == BRVM:
            rows, quote = self._local(ins)
            return Shown(rows[-limit:], quote, False, True)
        if ins.source == BINANCE:
            rows, stale = self.market.klines(ins.code, interval, limit)
            quote = self._coin(ins)[0]
            self._seen(ins, quote)
            return Shown(rows, quote, stale, False)
        key = f"candles:{ins.symbol}:{interval}"
        with self._lock:
            size = max(self._sizes.get(key, 0), next(s for s in SIZES if s >= limit))
            self._sizes[key] = size

        def load() -> Tuple[bo.Read, int]:
            return bo.read(ins.symbol, interval, size, ins.section, self.fetch, self.clock()), size
        (got, _size), stale = self.kept(key, OPEN_TTL[interval] if self._alive(ins) else CLOSED_TTL, load, valid=lambda v: v[1] >= size)
        self._seen(ins, got.quote)
        return Shown(got.rows[-limit:], got.quote, stale, False)

    def closes(self, ins: Instrument) -> List[bo.Close]:
        """Les clôtures des séances terminées, sur un peu plus d'un an."""
        if ins.source == BINANCE:
            rows, _stale = self.market.klines(ins.code, "1d", DAYS)
            return [bo.Close(r[0], r[0] + bo.DAY, r[4]) for r in rows if r[0] + bo.DAY <= self.clock()]
        if ins.source == BRVM:
            return [bo.Close(r[0], r[0] + LOCAL_CLOSE, r[4]) for r in self._local(ins)[0]]
        shown = self.candles(ins, "1d", DAYS)
        return bo.finished(shown.rows, shown.quote, self.clock())

    # ---------- Le rejeu ----------

    def around(self, ins: Instrument, interval: str, at: float) -> List[bo.Row]:
        """Les bougies fermées autour de cette heure : BEFORE avant, de quoi lire
        le graphique, et AFTER après, qui seront découvertes une à une."""
        if interval not in INTERVALS:
            raise ValueError(f"intervalle inconnu : {interval}")
        now, step = self.clock(), INTERVALS[interval]
        if ins.source == BRVM:
            rows = self._local(ins)[0]
        elif ins.source == BINANCE:
            rows = self.kept(f"past:{ins.key}:{interval}:{int(at)}", PAST_TTL, lambda: self.market.since(ins.code, interval, at - BEFORE * step))[0]
        else:
            if at < now - bo.SPANS[interval].reach * bo.DAY:
                raise ValueError("Cette unité de temps ne remonte pas si loin : choisissez-en une plus large.")
            first, last = at - bo.lasting(interval, BEFORE, ins.section), at + bo.lasting(interval, AFTER, ins.section)
            rows = self.kept(f"past:{ins.key}:{interval}:{int(at)}", PAST_TTL, lambda: bo.read(
                ins.symbol, interval, 0, ins.section, self.fetch, now, since=first, until=last).rows)[0]
        closed = [r for r in rows if r[0] + step <= now]
        start = next((k for k, r in enumerate(closed) if r[0] >= at), len(closed))
        return closed[max(0, start - BEFORE):start + AFTER]

    # ---------- Ce qu'un ordre n'a pas encore vu ----------

    def follow(self, ins: Instrument, since: float) -> Tuple[List[Bar], Optional[bo.Quote]]:
        """Les bougies fermées depuis `since`, dans l'unité la plus fine que la
        source garde encore, et le cours du moment."""
        now = self.clock()
        if ins.source == BRVM:
            rows, quote = self._local(ins)
            self._seen(ins, quote)
            return [Bar(r[0], r[0] + LOCAL_CLOSE, *r[1:5]) for r in rows if r[0] + LOCAL_CLOSE > since], quote
        interval = bo.finest(now - since, COVERED[ins.source])
        step = float(INTERVALS[interval])
        if ins.source == BINANCE:
            quote = self._coin(ins)[0]
            rows = self.market.since(ins.code, interval, since // step * step) if now - since >= step else []       # aucune ne s'est fermée
            closed = [r for r in rows if r[0] + step <= now]
        else:
            rows, quote = bo.read(ins.symbol, interval, 0, ins.section, self.fetch, now, since=since - step)
            over = quote is not None and not quote.is_open(now)                                                     # séance finie : sa dernière bougie aussi
            closed = [r for r in rows if quote is not None and (r[0] + step <= quote.at or (over and r[0] < quote.at))]
        self._seen(ins, quote)
        return [Bar(r[0], r[0] + step, *r[1:5]) for r in closed], quote
