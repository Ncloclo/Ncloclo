"""
Les bougies d'une valeur hors cryptos (docs/TRADING_MANUEL.md) : ouverture, plus
haut, plus bas, clôture et volume, de la minute à la semaine, et les heures de
sa séance.

Le suivi quotidien (multi_actifs.py) ne garde que des clôtures : la règle du bot
n'a besoin de rien d'autre. Un graphique en bougies et un ordre à la minute en
demandent plus. Ces bougies se lisent à la demande, pour la valeur regardée ou
tenue, à la même source (Yahoo Finance), et ne sont pas gardées sur le disque.

Ce que donne cette source (essayé le 30/12/2026 sur les cinq sections) :

  - une minute sur quelques jours, quinze minutes sur 60 jours, une heure sur
    deux ans, un jour depuis le début ; quatre heures et une semaine se font ici ;
  - un cours en retard de 10 à 15 minutes sur certaines places (l'or à New York,
    Paris) : l'heure du cours est rendue avec lui, jamais cachée ;
  - une dernière ligne « du moment », sans durée, à fondre dans la bougie en
    cours ; des lignes vides, à passer ; une bougie du jour dont seule la clôture
    manque, à compléter par le dernier cours.
"""

from __future__ import annotations

import json
import math
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

DAY = 86_400
Row = List[float]                    # [début (UTC, secondes), ouverture, plus haut, plus bas, clôture, volume]
Fetch = Callable[[str], bytes]


class Span(NamedTuple):
    """Une unité de temps : sa durée, ce qui se demande à la source, et combien
    de jours elle remonte."""
    seconds: int
    asked: str
    reach: int


SPANS: Dict[str, Span] = {
    "1m": Span(60, "1m", 6), "5m": Span(300, "5m", 58), "15m": Span(900, "15m", 58), "1h": Span(3600, "60m", 725),
    "4h": Span(14_400, "60m", 725), "1d": Span(DAY, "1d", 20_000), "1w": Span(7 * DAY, "1d", 20_000)}
MADE_OF = {"4h": "1h", "1w": "1d"}   # ce que la source ne donne pas se fait de bougies plus courtes
URL = ("https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?period1={since}&period2={until}&interval={asked}"
       "&includePrePost=false")
WEEK_HOURS = {"forex": 120.0, "commodities": 115.0}      # heures de cotation par semaine ; une bourse : 32
BOURSE_HOURS, OPEN_DAYS = 32.0, 0.67                     # … et ses jours ouverts sur l'année
MARGIN = 5 * DAY                     # week-end et jours fériés
LATE_SEC = 1_800                     # une place au cours différé clôt chez nous plus tard que chez elle


class Quote(NamedTuple):
    """Le cours du moment, l'heure où il a été fait, la séance à laquelle il
    appartient (ou la prochaine), et la clôture de la séance d'avant."""
    price: float
    at: float
    opens: Optional[float] = None
    closes: Optional[float] = None
    before: Optional[float] = None

    @property
    def change(self) -> Optional[float]:
        """La variation depuis la clôture d'avant, en pour cent ; None si elle n'est pas connue."""
        return (self.price / self.before - 1) * 100 if self.before else None

    def is_open(self, now: float) -> bool:
        """La séance est-elle ouverte, à l'heure de ces cours ? Tant qu'un cours
        différé date de la veille, la place est encore fermée pour nous."""
        if self.opens is None or self.closes is None:
            return True
        return self.opens <= self.at < self.closes and now < self.closes + LATE_SEC

    def late(self, now: float) -> float:
        """Le retard de ce cours, en secondes, place ouverte ; 0 sinon."""
        return max(0.0, now - self.at) if self.is_open(now) else 0.0


class Close(NamedTuple):
    """La clôture d'une séance terminée : son jour (00:00 UTC), l'heure où elle
    a fini, son cours."""
    day: float
    end: float
    price: float


class Read(NamedTuple):
    rows: List[Row]
    quote: Optional[Quote]


def finished(days: Sequence[Row], quote: Optional[Quote], now: float) -> List[Close]:
    """Les séances terminées parmi ces bougies d'un jour. La source ne donne
    l'heure de fin que pour la séance du moment : les autres sont supposées
    finir à la même heure."""
    if not days or quote is None:
        return []
    running = quote.is_open(now)
    after = (quote.closes if running and quote.closes else quote.at) - days[-1][0]
    return [Close(r[0], r[0] + after, r[4]) for r in (days[:-1] if running else days)]


# ══════════════════════════════════════════════════════════════════════
# Lire une réponse
# ══════════════════════════════════════════════════════════════════════

def _number(v: Any) -> Optional[float]:
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) and v > 0 else None


def _rows(times: Sequence[Any], q: Dict[str, Sequence[Any]], quote: Optional[Quote], step: int) -> List[Row]:
    """Les lignes lisibles, ordonnées. Un plus haut sous la clôture ou un plus
    bas au-dessus (la source en donne) est ramené à elle. La dernière, encore
    sans clôture, prend le cours du moment s'il est de cette bougie-là."""
    out: List[Row] = []
    columns = [q.get(name) or [] for name in ("open", "high", "low", "close", "volume")]
    for k, t in enumerate(times):
        o, h, low, c, volume = (_number(col[k]) if k < len(col) else None for col in columns)
        if c is None and o is not None and quote is not None and k == len(times) - 1 and t <= quote.at < t + step:
            c = quote.price
        if c is None or (out and t <= out[-1][0]):
            continue
        o = c if o is None else o
        out.append([float(t), o, max(o, c, h or c), min(o, c, low or c), c, volume or 0.0])
    return out


def _melted(last: Row, more: Row) -> Row:
    """Deux lignes de la même bougie."""
    return [last[0], last[1], max(last[2], more[2]), min(last[3], more[3]), more[4], last[5] + more[5]]


def _settled(rows: List[Row], step: int) -> List[Row]:
    """La ligne du moment, sans durée ni volume, fondue dans la bougie en cours."""
    if len(rows) > 1:
        before, now = rows[-2], rows[-1]
        flat = now[1] == now[2] == now[3] == now[4] and not now[5]
        if now[0] < before[0] + step or (flat and now[0] <= before[0] + 2 * step):
            return [*rows[:-2], _melted(before, now)]
    return rows


def _dated(rows: Sequence[Row], offset: int) -> List[Row]:
    """Des bougies d'un jour, rangées au jour de la place, 00:00 UTC, comme
    celles de Binance."""
    out: List[Row] = []
    for r in rows:
        day = float((int(r[0]) + offset) // DAY * DAY)
        if out and out[-1][0] == day:
            out[-1] = _melted(out[-1], r)
        else:
            out.append([day, *r[1:]])
    return out


def parse(raw: bytes, interval: str) -> Read:
    """Les bougies et le cours du moment d'une réponse, dans une unité que donne
    la source. Lève ValueError si elle refuse la valeur ou ne rend pas ce qu'on
    attend d'elle."""
    chart = (json.loads(raw).get("chart") or {})
    found = (chart.get("result") or [None])[0]
    if not found:
        raise ValueError(str((chart.get("error") or {}).get("description") or "aucun cours pour cette valeur"))
    meta = found.get("meta") or {}
    price, at = _number(meta.get("regularMarketPrice")), meta.get("regularMarketTime")
    session = ((meta.get("currentTradingPeriod") or {}).get("regular")) or {}
    quote = Quote(price, float(at), session.get("start"), session.get("end")) if price and at else None
    step, shift = SPANS[interval].seconds, int(meta.get("gmtoffset") or 0)
    rows = _rows(found.get("timestamp") or [], ((found.get("indicators") or {}).get("quote") or [{}])[0], quote, step)
    if interval != "1d":
        return Read(_settled(rows, step), quote)
    rows = _dated(rows, shift)
    if quote is not None:
        today = (int(quote.at) + shift) // DAY * DAY
        quote = quote._replace(before=next((r[4] for r in reversed(rows) if r[0] < today), None))
    return Read(rows, quote)


# ══════════════════════════════════════════════════════════════════════
# Regrouper
# ══════════════════════════════════════════════════════════════════════

def grouped(rows: Sequence[Row], interval: str) -> List[Row]:
    """Des bougies d'une heure en bougies de quatre heures, comptées depuis
    l'ouverture de chaque séance ; des bougies d'un jour en semaines."""
    out: List[Row] = []
    first, place = 0.0, None
    for k, r in enumerate(rows):
        if interval == "1w":
            day = datetime.fromtimestamp(r[0], timezone.utc)
            start = (day - timedelta(days=day.weekday())).timestamp()
            mark: Tuple[float, ...] = (start,)
        else:
            if k == 0 or r[0] - rows[k - 1][0] > 2 * 3600 or r[0] - first >= DAY:       # une nouvelle séance
                first = r[0]
            start, mark = r[0], (first, (r[0] - first) // SPANS["4h"].seconds)
        if out and mark == place:
            out[-1] = _melted(out[-1], r)
        else:
            out.append([start, *r[1:]])
        place = mark
    return out


# ══════════════════════════════════════════════════════════════════════
# Demander
# ══════════════════════════════════════════════════════════════════════

def lasting(interval: str, count: int, section: str) -> float:
    """Le temps, en secondes, que prennent `count` bougies : une bourse n'ouvre
    qu'une trentaine d'heures par semaine."""
    span = SPANS[interval]
    busy = OPEN_DAYS if span.seconds >= DAY else WEEK_HOURS.get(section, BOURSE_HOURS) / 168
    return count * span.seconds / busy + MARGIN


def read(symbol: str, interval: str, limit: int, section: str, fetch: Fetch, now: float, since: Optional[float] = None,
         until: Optional[float] = None) -> Read:
    """Les `limit` dernières bougies d'une valeur, et son cours du moment ;
    `since` : toutes celles depuis cette heure (jusqu'à `until`), à la place.
    Jamais plus loin que ce que garde la source."""
    span = SPANS[interval]
    start = max(now - lasting(interval, limit, section) if since is None else since, now - span.reach * DAY)
    url = URL.format(symbol=urllib.parse.quote(symbol), since=int(start), until=int(min(now + DAY, until or now + DAY)), asked=span.asked)
    got = parse(fetch(url), MADE_OF.get(interval, interval))
    rows = grouped(got.rows, interval) if interval in MADE_OF else got.rows
    return Read(rows if since is not None else rows[-limit:], got.quote)


def finest(gap: float, most: Dict[str, float]) -> str:
    """L'unité la plus fine qui couvre `gap` secondes. `most` : ce que chaque
    unité peut couvrir en une lecture, de la plus fine à la plus large."""
    return next((interval for interval, covered in most.items() if gap <= covered), list(most)[-1])
