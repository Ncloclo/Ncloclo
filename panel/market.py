"""Cours Binance publics pour le panneau (data-api.binance.vision : sans
clé, sans ordre, accessible partout). Sans attente (fraicheur.py) ; les
connexions vers Binance restent ouvertes (la poignée de main chiffrée, le
plus long, n'est payée qu'une fois)."""

from __future__ import annotations

import json
import queue
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

import v29

from .fraicheur import WORKERS, Fresh, Load

try:                        # installé avec ccxt ; sinon urllib, sans connexions gardées
    import requests
except ImportError:         # pragma: no cover
    requests = None

INTERVALS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400, "1d": 86400, "1w": 604800}
TICKER_TTL = 10             # secondes : Binance est relu au plus une fois par période
EVERY_TTL = 60              # toutes les paires d'un coup (réponse de plusieurs centaines de Ko)
KLINE_TTL = 30
OTHER_TTL = {"1m": 10, "1d": 300, "1w": 300}     # une minute se regarde de près, un jour change peu
DEPTH_TTL = 3               # le carnet d'ordres d'une crypto
DEPTH = 20                  # ses meilleures offres, de chaque côté
MOST = 1000                 # bougies par lecture, au plus (Binance)
SIZES = (100, 200, 500, 1000)   # bougies lues par paliers : une lecture sert tous les graphiques
UA = "TrendGuard-panneau"

_session: Any = None
_session_lock = threading.Lock()


def http_json(url: str, timeout: float = 20.0) -> Any:
    """JSON d'une adresse publique, par une connexion gardée ouverte."""
    global _session
    if requests is None:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    with _session_lock:
        if _session is None:
            _session = requests.Session()
            _session.headers["User-Agent"] = UA
            _session.mount("https://", requests.adapters.HTTPAdapter(pool_maxsize=WORKERS + 4))
    r = _session.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


class Market(Fresh):
    """Les cours publics de Binance, au plus une lecture par période."""

    def __init__(self, fetch: Callable[[str], Any] = http_json, quote: str = "USDT",
                 background: bool = True, clock: Callable[[], float] = time.time):
        super().__init__("cours-binance", background, clock)
        self.fetch = fetch
        self.quote = quote
        self._bases: Set[str] = set()
        self._sizes: Dict[str, int] = {}

    # ---------- Cours et bougies ----------

    def symbol(self, base: str) -> str:
        return f"{base.upper()}{self.quote}"

    def tickers(self, bases: Iterable[str]) -> Tuple[Dict[str, Dict[str, float]], bool]:
        """Cours et variation sur 24 h. Une seule lecture sert toutes les
        pages : les cryptos demandées s'ajoutent à celles déjà suivies."""
        wanted = [b.lower() for b in bases]
        with self._lock:
            self._bases.update(wanted)
            symbols = sorted(self.symbol(b) for b in self._bases)

        def load() -> Dict[str, Dict[str, float]]:
            url = (f"{v29.PUBLIC_DATA_API}/ticker/24hr?symbols="
                   + urllib.parse.quote(json.dumps(symbols, separators=(",", ":"))))
            out = {}
            for t in self.fetch(url):
                base = t["symbol"][:-len(self.quote)].lower()
                out[base] = {"price": float(t["lastPrice"]),
                             "change_pct": float(t["priceChangePercent"]),
                             "high": float(t["highPrice"]), "low": float(t["lowPrice"]),
                             "volume_quote": float(t["quoteVolume"])}
            return out
        data, stale = self.kept("tickers:" + ",".join(symbols), TICKER_TTL, load)
        return {b: data[b] for b in wanted if b in data}, stale

    def everything(self) -> Tuple[Dict[str, Tuple[float, Optional[float]]], bool]:
        """{crypto : (cours, variation sur 24 h en %)} pour toutes les paires
        USDT de Binance, en une seule lecture (page « Toutes les valeurs »)."""
        def load() -> Dict[str, Tuple[float, Optional[float]]]:
            out = {}
            for t in self.fetch(f"{v29.PUBLIC_DATA_API}/ticker/24hr?type=MINI&symbolStatus=TRADING"):
                symbol, price, first = str(t["symbol"]), float(t["lastPrice"]), float(t["openPrice"])
                if symbol.endswith(self.quote) and price > 0:
                    out[symbol[:-len(self.quote)].lower()] = (price, (price / first - 1) * 100 if first > 0 else None)
            return out
        return self.kept("everything", EVERY_TTL, load)

    def klines(self, base: str, interval: str = "1h", limit: int = 300
               ) -> Tuple[List[List[float]], bool]:
        """Les `limit` dernières bougies [t, ouverture, haut, bas, clôture,
        volume]. Lues par paliers et gardées par crypto et intervalle : un
        graphique plus court est servi sans nouvelle lecture."""
        if interval not in INTERVALS:
            raise ValueError(f"intervalle inconnu : {interval}")
        limit = max(10, min(MOST, int(limit)))
        key = f"klines:{base.lower()}:{interval}"
        with self._lock:
            size = max(self._sizes.get(key, 0), next(s for s in SIZES if s >= limit))
            self._sizes[key] = size

        def load() -> Dict[str, Any]:
            return {"rows": self._klines(base, interval, limit=size), "size": size}
        got, stale = self.kept(key, OTHER_TTL.get(interval, KLINE_TTL), load, valid=lambda value: value["size"] >= size)
        return got["rows"][-limit:], stale

    def _klines(self, base: str, interval: str, **more: int) -> List[List[float]]:
        q = urllib.parse.urlencode({"symbol": self.symbol(base), "interval": interval, **more})
        return [[int(r[0]) // 1000] + [float(x) for x in r[1:6]] for r in self.fetch(f"{v29.PUBLIC_DATA_API}/klines?{q}")]

    def since(self, base: str, interval: str, start: float) -> List[List[float]]:
        """Les bougies qui commencent à `start` ou après, MOST au plus, relues à
        chaque fois : ce qu'un ordre fictif n'a pas encore vu."""
        return self._klines(base, interval, startTime=int(start * 1000), limit=MOST)

    def depth(self, base: str) -> Tuple[Dict[str, List[List[float]]], bool]:
        """Le carnet d'ordres : les meilleures offres d'achat (`bids`) et de
        vente (`asks`), [cours, quantité], de la meilleure à la moins bonne."""
        def load() -> Dict[str, List[List[float]]]:
            got = self.fetch(f"{v29.PUBLIC_DATA_API}/depth?" + urllib.parse.urlencode({"symbol": self.symbol(base), "limit": DEPTH}))
            return {side: [[float(price), float(qty)] for price, qty in got[side]] for side in ("bids", "asks")}
        return self.kept(f"depth:{base.lower()}", DEPTH_TTL, load)

    def regime(self, sma: int = 150, show: int = 365) -> Tuple[Dict[str, Any], bool]:
        """BTC journalier et sa moyenne `sma` jours (régime du bot)."""
        rows, stale = self.klines("btc", "1d", sma + show)
        closes = [r[4] for r in rows]
        points = []
        for i, r in enumerate(rows):
            avg: Optional[float] = (sum(closes[i - sma + 1:i + 1]) / sma) if i >= sma - 1 else None
            points.append({"t": r[0], "close": r[4], "sma": avg})
        points = [p for p in points if p["sma"] is not None][-show:]
        bull = bool(points and points[-1]["close"] > points[-1]["sma"])
        return {"points": points, "bull": bull, "sma": sma}, stale

    def warm(self, bases: Iterable[str], charts: Iterable[Tuple[str, str, int]] = (),
             sparks: bool = True) -> None:
        """Lit d'avance ce que les pages afficheront : cours de `bases`, leurs
        bougies horaires (`sparks` : courbes des cartes) et les bougies de
        `charts` [(crypto, intervalle, nombre)]. Une panne est ignorée : la
        page relira elle-même."""
        bases = [b.lower() for b in bases]
        jobs: List[Load] = [lambda: self.tickers(bases)]
        if sparks:
            jobs += [lambda b=b: self.klines(b, "1h", SIZES[0]) for b in bases]
        jobs += [lambda c=c: self.klines(*c) for c in charts]
        todo: "queue.Queue[Load]" = queue.Queue()
        for job in jobs:
            todo.put(job)

        def run() -> None:
            self._warming.on = True          # lecture d'avance : pas une consultation
            while True:
                try:
                    job = todo.get_nowait()
                except queue.Empty:
                    return
                try:
                    job()
                except Exception:        # lecture d'avance : la page relira ce cours à la demande
                    pass
        threads = [threading.Thread(target=run, daemon=True, name="cours-binance-avance")
                   for _ in range(min(WORKERS, len(jobs)))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
