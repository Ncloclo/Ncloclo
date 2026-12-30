"""La page « Trading auto » dans la démonstration du panneau : la vraie équipe, sur
des cours d'exemple, avec quelques jours de réunions déjà tenues. Les avis des IA
sont écrits d'avance ; rien n'est lu sur Internet ni écrit sur le disque."""

from __future__ import annotations

import threading
import time
import zlib
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Mapping, Optional

import pandas as pd

from trendguard import equipe_avis as ea
from trendguard.bougies import Quote
from trendguard.instruments import Instrument
from trendguard.manuel import START, Purse

from .equipe import Auto

DAYS, HISTORY = 6, 520               # réunions déjà tenues ; séances d'historique par valeur
FEW = ("btc/usdt", "eth/usdt", "sol/usdt", "bnb/usdt", "xrp/usdt", "link/usdt", "eurusd", "usdjpy", "or", "argent", "cuivre", "wti", "mais", "soja",
       "sp500", "nasdaq100", "dax", "cac40", "nikkei225", "ftse100", "nvda", "aapl", "msft", "tte", "amzn", "googl", "tlt", "ief")
SAID = {ea.FOR: ("La hausse des trois derniers mois tient, sans excès sur les cinq dernières séances.", "Le recul du mois reste petit face à l'année."),
        ea.AGAINST: ("Le cours est déjà loin au-dessus de sa moyenne de 200 séances.", "L'élan des trois derniers mois faiblit."), ea.SILENT: ("",)}


def advice(facts: str) -> List[ea.Opinion]:
    """L'avis d'exemple du modèle de ce PC : toujours le même pour les mêmes faits."""
    k = zlib.crc32(facts.encode())
    view = (ea.FOR, ea.FOR, ea.AGAINST, ea.SILENT)[k % 4]
    return [ea.Opinion(ea.LOCAL, view, SAID[view][k // 4 % len(SAID[view])], 0 if view == ea.SILENT else 55 + k // 16 % 30)]


class DemoAuto(Auto):
    EXAMPLE = True

    def __init__(self, app: Any):
        self.at: Optional[float] = None                          # l'heure des réunions passées, le temps de les tenir
        self._series: Dict[str, pd.Series] = {}
        self._filling, self._filled = threading.Lock(), False
        super().__init__(app, app.trading, self._clock, Purse("", self._clock), advice)
        self.team.known = self.few

    def _clock(self) -> float:
        return self.at or time.time()

    def few(self) -> Mapping[str, Instrument]:
        """Six valeurs par section : assez pour des réunions, sans faire attendre la page."""
        known = self.desk.known()
        return {k: known[k] for k in FEW if k in known}

    def closes(self, key: str) -> pd.Series:
        if key not in self._series:
            example: Any = self.desk.prices                      # les cours d'exemple de demo_plateforme.py
            rows = example.rows_of(self.desk.known()[key], "1d", HISTORY)
            self._series[key] = pd.Series([r[4] for r in rows], index=pd.to_datetime([r[0] for r in rows], unit="s", utc=True).normalize())
        before = pd.Timestamp(datetime.fromtimestamp(self._clock(), timezone.utc).date(), tz="UTC")
        return self._series[key][self._series[key].index < before]

    def volumes(self, key: str) -> pd.Series:
        return self.closes(key) * 0 + 1e8

    def quote(self, ins: Instrument) -> Optional[Quote]:
        if self.at is None:
            return super().quote(ins)
        return Quote(float(self.closes(ins.key).iloc[-1]), self.at)

    def headlines(self, key: str) -> List[str]:
        return []

    def view(self) -> Dict[str, Any]:
        self._fill()
        return super().view()

    def _fill(self) -> None:
        """Tient les réunions des derniers jours, à la première visite."""
        with self._filling:
            if self._filled:
                return
            self._filled = True
            now = datetime.fromtimestamp(time.time(), timezone.utc)
            self.at = (now - timedelta(days=DAYS)).replace(hour=0, minute=20).timestamp()
            self.team.restart(START)                             # le battement a pu commencer avant la première visite
            self.team.on = True
            for k in range(DAYS, -1, -1):
                self.at = (now - timedelta(days=k)).replace(hour=0, minute=25).timestamp()
                if self.at > time.time():
                    break
                self.team.meet()
                self.purse.snapshot({p.key: q.price for p in self.purse.book.positions if (q := self.quote(self.few()[p.key])) is not None},
                                    float(self.closes("btc/usdt").iloc[-1]))
            self.at = None
            for p in self.purse.book.positions:                  # leur cours du moment, sans attendre le premier battement
                self.quote(self.few()[p.key])
