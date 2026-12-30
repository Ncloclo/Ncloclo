"""Le battement de la page « Trading manuel » (docs/TRADING_MANUEL.md) : tant que
le panneau est ouvert, il lit les cours qu'attendent vos ordres, vos positions et
vos alertes, et les leur fait vivre. Fermé puis rouvert, il relit les bougies
manquées : un stop touché cette nuit-là est vendu à son cours.

Chaque valeur est lue à sa cadence : dix secondes pour une crypto, une minute
pour une place ouverte, dix minutes pour une place fermée. Un second panneau, qui
ne tient pas la bourse, ne fait que la relire."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Mapping, Optional

from trendguard import manuel_moteur as mm
from trendguard import market_watch as mw
from trendguard import reperes as rp
from trendguard.instruments import BINANCE, Instrument
from trendguard.manuel import Purse

from .plateforme_cours import Prices

EVERY = 5.0                          # secondes entre deux tours
COIN_EVERY, OPEN_EVERY, SHUT_EVERY = 10.0, 60.0, 600.0
BITCOIN = "btc/usdt"                 # ce qu'auraient fait les mêmes espèces laissées en bitcoin

Told = Callable[[List[mm.Event], List[rp.Fired]], None]


class Pulse:
    """Fait avancer la bourse (`purse`) et les repères (`marks`) au rythme des
    cours. `known` : toutes les valeurs négociables ; `tell` : prévient de ce qui
    s'est passé."""

    def __init__(self, purse: Purse, marks: rp.Marks, prices: Prices, known: Callable[[], Mapping[str, Instrument]],
                 tell: Told = lambda events, fired: None, clock: Callable[[], float] = time.time):
        self.purse, self.marks, self.prices, self.known, self.tell, self.clock = purse, marks, prices, known, tell, clock
        self.troubles: Dict[str, str] = {}                                 # valeur -> pourquoi ses cours manquent
        self.stopped = ""                                                  # une panne de ce programme, dite dans la page
        self._next: Dict[str, float] = {}
        self._turning = threading.Lock()

    def _pace(self, ins: Instrument, watched: bool) -> float:
        quote = self.prices.last(ins.key)
        if not watched or (quote is not None and not quote.is_open(self.clock())):
            return SHUT_EVERY                                              # place fermée, ou alerte jugée à la clôture seulement
        return COIN_EVERY if ins.source == BINANCE else OPEN_EVERY

    def hurry(self, key: str) -> None:
        """Un ordre ou une alerte vient d'être posé : cette valeur est relue au
        prochain tour."""
        self._next.pop(key, None)

    def turn(self) -> None:
        """Un tour : les valeurs dont l'heure est venue, puis la courbe."""
        with self._turning:
            mine = self.purse.hold()
            if not mine:                                                   # tenue par un autre panneau : il s'en occupe
                self.purse.reread()
                self.marks.reread()
            known, now = self.known(), self.clock()
            busy, moving, closing = self.purse.busy(), self.marks.moving(), self.marks.closing()
            for key in {**busy, **moving, **dict.fromkeys(closing)}:
                ins = known.get(key)
                if ins is None or now < self._next.get(key, 0.0):
                    continue
                since = [seen[key] for seen in (busy, moving) if key in seen]
                self._next[key] = now + self._pace(ins, bool(since))
                try:
                    self._live(ins, min(since) if since else None, key in closing, mine)
                    self.troubles.pop(key, None)
                except (OSError, ValueError, KeyError) as e:               # source muette : dit dans la page, relue à son tour
                    self.troubles[key] = mw.site_error(e)
            if mine:
                self.purse.sweep()
                self._point(known)
                self.marks.settle()

    def _live(self, ins: Instrument, since: Optional[float], closing: bool, mine: bool) -> None:
        """Une valeur : ses bougies depuis `since` (None : seules ses clôtures
        comptent), et ce qu'elles déclenchent."""
        if not mine:
            self.prices.quote(ins)                                         # pour l'afficher à son cours
            return
        bars: List[mm.Bar] = []
        if since is not None:
            bars, quote = self.prices.follow(ins, since)
            if quote is not None and quote.is_open(self.clock()):
                bars = [*bars, mm.tick(quote.at, quote.price)]
        events = self.purse.advance(ins.key, bars, ins.costs)
        fired = self.marks.advance(ins.key, bars, self.prices.closes(ins) if closing else [])
        if events or fired:
            self.tell(events, fired)

    def _point(self, known: Mapping[str, Instrument]) -> None:
        """Un point de la courbe, si tous les cours sont connus : une position
        comptée à son prix d'achat y ferait un faux creux."""
        held = {p.key: self.prices.last(p.key) for p in self.purse.book.positions}
        if any(q is None for q in held.values()) or BITCOIN not in known:
            return
        try:
            coin, _stale = self.prices.quote(known[BITCOIN])
        except OSError:                                                    # Binance injoignable : le point suivant le dira
            return
        self.purse.snapshot({k: q.price for k, q in held.items() if q is not None}, coin.price if coin else None)

    def run(self, stop: threading.Event) -> None:
        """Tourne jusqu'à `stop`. Une panne inattendue n'arrête pas le suivi :
        elle est dite dans la page, et le tour suivant réessaie."""
        while not stop.is_set():
            try:
                self.turn()
                self.stopped = ""
            except Exception as e:                                         # dite dans la page (« suivi en panne »)
                self.stopped = type(e).__name__
            stop.wait(EVERY)
        self.purse.release()

    def told(self) -> Dict[str, Any]:
        return {"held": self.purse.held, "stopped": self.stopped, "troubles": dict(self.troubles)}
