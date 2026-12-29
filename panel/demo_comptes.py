"""Les trois comptes, dans la démonstration du panneau : un compte Démo à
10 000 USDT, un compte Binance d'exemple, des étapes à moitié faites. Tout est
en mémoire : rien n'est lu chez Binance, écrit dans `.env`, ni lancé.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, Dict, Mapping, Optional

from trendguard import compte_binance, comptes
from trendguard.config import BOT_CAPITAL, GuardConfig
from trendguard.systeme import account_start

from .comptes import USUAL, Accounts
from .demo import BASE_PRICES

BALANCES = (("USDT", 812.4), ("BTC", 0.004), ("ETH", 0.05), ("LDUSDT", 60.0))
GATE = {"open": False, "missing": ["Essai Démo : trades clos : 6 sur 10 au moins"], "items": [
    ("Portes 1 à 7", True, "franchies"), ("Essai Démo : durée", True, "74 jour(s) sur 60 au moins"),
    ("Essai Démo : trades clos", False, "6 sur 10 au moins"), ("Arrêt d'urgence et mode sûr", True, "prêts")]}


def sample(*_asked: Any) -> Dict[str, Any]:
    """Un compte Binance d'exemple, sous la forme de `compte_binance.read`."""
    found = compte_binance.balances({"balances": [{"asset": a, "free": v} for a, v in BALANCES]},
                                    {a.upper(): px for a, px in BASE_PRICES.items()})
    return {"ok": True, "refused": False, "why": "", "testnet": False,
            "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "rights": {"trade": True, "withdraw": False, "extra": [], "ip": True, "age": 12}, **found}


class DemoAccounts(Accounts):
    """Les règles sont les vraies ; ce qu'elles lisent et écrivent ne sort pas
    d'ici."""

    EXAMPLE = True

    def __init__(self, app: Any):
        super().__init__(app, read=sample)
        self._env = {"BINANCE_API_KEY": "exemple", "BINANCE_API_SECRET": "exemple"}
        self._own = GuardConfig(db_file=":memory:", lock_file=os.devnull, log_file=os.devnull, paper_capital=float(USUAL))
        self._trial: Optional[Dict[str, Any]] = None                    # l'essai ouvert pendant cette visite

    @property
    def g(self) -> GuardConfig:
        return self._own

    def settings(self) -> comptes.Now:
        return comptes.now_set(self._env)

    def measure(self) -> Dict[str, Any]:
        return dict(GATE)

    def demo_state(self) -> Dict[str, Any]:
        return self._trial or super().demo_state()

    def write(self, values: Dict[str, str]) -> None:
        old = self.demo_state()
        self._env.update(values)
        self._own = comptes.with_sums(self._own, values)
        if set(values) & {"TG_PAPER_CAPITAL", BOT_CAPITAL["paper"]}:
            self._trial = self._opened(old)

    def _opened(self, old: Mapping[str, Any]) -> Dict[str, Any]:
        """Un nouvel essai, comme le bot l'ouvre à son démarrage."""
        g, now = self._own, datetime.now(timezone.utc).isoformat(timespec="seconds")
        ended = {"capital": account_start(old), "started_at": old.get("started_at"), "ended_at": now,
                 "trades": old.get("trades") or [], "realized_pnl_total": old.get("realized_pnl_total") or 0.0}
        return {"started_at": now, "capital_basis": {"paper_capital": g.paper_capital, "max_capital": g.max_capital}, "trades": [],
                "paper": {"cash": g.paper_capital, "holdings": {}}, "paper_archive": [*(old.get("paper_archive") or []), ended]}

    def _done(self, told: str) -> Dict[str, Any]:
        """Ici, aucun bot à redémarrer : l'essai est déjà ouvert."""
        return super()._done(told.replace(comptes.AT_NEXT_START, "").strip())

    def switch(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        raise ValueError("Indisponible en démonstration.")
