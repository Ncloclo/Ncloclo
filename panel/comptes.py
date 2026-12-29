"""La page « Comptes » du panneau (docs/COMPTES.md) : Démo, Live · Binance, et
le capital du bot.

Elle montre et transmet. Les règles sont dans trendguard/comptes.py, la lecture
de Binance, sans ordre possible, dans trendguard/compte_binance.py. Passer d'un
compte à l'autre est confié à la commande `comptes`, un programme à part : elle
vérifie tout de nouveau, arrête le bot, écrit le compte et rouvre le panneau. Ni
une clé ni un verrou de l'argent réel ne passent par cette page.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import v29
from trendguard import autonomy, compte_binance, comptes
from trendguard.config import ACCOUNT_NAMES, GuardConfig
from trendguard.systeme import UnreadableState, account_start, realized_since

KEPT_SEC = 60.0                # le compte lu chez Binance et la porte du réel servent une minute
PAST = 12                      # essais Démo terminés montrés, les plus récents
PATIENCE_SEC = 900             # sans nouvelle depuis un quart d'heure, un changement de compte n'a pas abouti
UNFINISHED = "Le changement n'a pas abouti."
LOG = ".comptes.log"
USUAL = 10_000                 # la somme proposée pour un compte Démo


class Accounts:
    """Les trois comptes vus du panneau (`app`). `read` lit le compte Binance ;
    la démonstration du panneau (demo_comptes.py) remplace ce qui lit ou écrit."""

    EXAMPLE = False

    def __init__(self, app: Any, read: Callable[..., Dict[str, Any]] = compte_binance.read,
                 clock: Callable[[], float] = time.monotonic):
        self.app, self.read, self.clock = app, read, clock
        self._lock = threading.Lock()
        self._seen: Tuple[float, Optional[int], Optional[Dict[str, Any]]] = (0.0, None, None)     # (quand, quelle clé, le compte)
        self._gate: Tuple[float, Optional[Dict[str, Any]]] = (0.0, None)

    # ---------- D'où viennent les choses ----------

    @property
    def g(self) -> GuardConfig:
        config: GuardConfig = self.app.g
        return config

    def settings(self) -> comptes.Now:
        return comptes.now_set()

    def demo_state(self) -> Dict[str, Any]:
        state: Dict[str, Any] = self.app.data.demo_state()
        return state

    def measure(self) -> Dict[str, Any]:
        return comptes.gate_now(self.g)

    def write(self, values: Dict[str, str]) -> None:
        """Écrit dans `.env`, et le panneau suit aussitôt."""
        comptes.write_env(values)
        self.app.g = self.app.data.g = self.app.control.g = comptes.with_sums(self.g, values)

    def prices(self) -> Dict[str, float]:
        """Le cours en USDT de chaque crypto de Binance."""
        return {base.upper(): price for base, (price, _change) in self.app.market.everything()[0].items()}

    # ---------- Lire ----------

    def account(self, now: comptes.Now, ask: bool) -> Optional[Dict[str, Any]]:
        """Le compte Binance (compte_binance.read), relu une fois par minute au
        plus. `ask` faux : le dernier lu, sans rien demander à Binance. None :
        aucune clé, ou pas encore lu."""
        if not (now.key and now.secret):
            return None
        who = hash((now.key, now.secret, now.testnet))
        with self._lock:
            at, whose, seen = self._seen
        mine = seen if whose == who else None
        if not ask or (mine is not None and self.clock() - at < KEPT_SEC):
            return mine
        seen = self.read(now.key, now.secret, now.testnet, self.prices)
        with self._lock:
            self._seen = (self.clock(), who, seen)
        return seen

    def gate(self) -> Dict[str, Any]:
        """La porte du réel, mesurée une fois par minute au plus."""
        with self._lock:
            at, seen = self._gate
        if seen is None or self.clock() - at >= KEPT_SEC:
            seen = self.measure()
            with self._lock:
                self._gate = (self.clock(), seen)
        return seen

    def priced(self, rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Ces positions au cours du moment ; sans lui, elles valent leur prix
        d'achat (comptes.account)."""
        if rows:
            try:
                now, _stale = self.app.market.tickers([r["asset"] for r in rows])
            except Exception:                      # Binance injoignable : la page reste lisible
                now = {}
            for r in rows:
                r["price"] = (now.get(r["asset"]) or {}).get("price")
        return rows

    def _demo(self) -> Dict[str, Any]:
        """Le compte Démo : argent fictif, quel que soit le compte en service."""
        try:
            st = self.demo_state()
        except UnreadableState as e:
            return {"unread": e.told, "asked": self.g.paper_capital}
        start = account_start(st) or self.g.paper_capital
        acct = comptes.account(self.priced(comptes.demo_rows(st)), float((st.get("paper") or {}).get("cash", start)), start)
        return {**acct, "unread": "", "asked": self.g.paper_capital, "waiting": comptes.waiting(self.g, st),
                "since": st.get("started_at"), "trades": len(st.get("trades") or []),
                "bot": comptes.bot_part(acct, comptes.demo_cap(self.g), realized_since(st)), "past": comptes.past_trials(st)[:PAST]}

    def _bot_in_live(self, real: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
        """Le capital du bot dans le compte Live en service, tel que le bot le
        compte lui-même."""
        try:
            st = self.app.data.state()
            rows = self.priced(self.app.data.holdings(st))
        except UnreadableState as e:
            return {"unread": e.told}
        if real is None or not real["ok"]:
            return {"positions": len(rows)}
        return {"positions": len(rows), "bot": comptes.bot_part(comptes.account(rows, real["free"], None), self.g.max_capital,
                                                                realized_since(st))}

    def _live(self, ask: bool) -> Dict[str, Any]:
        """Le compte Live : ce que Binance en dit, et ce qui manque avant lui."""
        now = self.settings()
        real = self.account(now, ask)
        found = comptes.steps(now, real, self.gate())
        out = {"linked": bool(now.key and now.secret), "testnet": now.testnet, "cap": now.cap, "steps": found,
               "ready": comptes.ready(found), "phrase": comptes.PHRASE, "account": real, "bot": None, "positions": 0, "unread": ""}
        return {**out, **self._bot_in_live(real)} if self.g.run_mode == "live" else out

    def _last(self) -> Optional[Dict[str, Any]]:
        """L'issue du dernier changement de compte (`ok` à None : en cours)."""
        path = comptes.note_path(self.g)
        seen = autonomy.read_json(path) if path else {}
        at = v29._parse_iso(str(seen.get("at") or ""))
        if at is None:
            return None
        late = seen.get("ok") is None and (datetime.now(timezone.utc) - at).total_seconds() > PATIENCE_SEC
        return {"at": seen["at"], "to": seen.get("to"), "ok": False if late else seen.get("ok"),
                "why": UNFINISHED if late else seen.get("why") or ""}

    def _sections(self) -> Optional[float]:
        """La somme du portefeuille fictif de vos sections, None si vos choix ne
        se lisent pas."""
        try:
            return float(self.app.data.sections_capital())
        except (OSError, ValueError, KeyError):
            return None

    def view(self, real: bool = False) -> Dict[str, Any]:
        """Les trois comptes, sans clé ni secret. `real` : le compte Binance est
        relu, s'il est relié."""
        return {"mode": self.g.run_mode, "example": self.EXAMPLE, "here": bool(self.app.loopback), "demo": self._demo(),
                "live": self._live(real), "sections": self._sections(), "last": self._last(),
                "limits": {"demo": [comptes.DEMO_LEAST, comptes.DEMO_MOST], "live": comptes.LIVE_LEAST, "usual": USUAL}}

    def told(self) -> Dict[str, Any]:
        """Ce que Rachelle peut en dire. Jamais les montants de votre compte
        Binance : ils ne s'écrivent que sur la page « Comptes »."""
        seen = self.view()
        live = seen["live"]
        return {**seen, "live": {**{k: live[k] for k in ("linked", "testnet", "cap", "ready", "positions")},
                                 "steps": [{k: s[k] for k in ("key", "label", "ok", "todo")} for s in live["steps"]]}}

    # ---------- Régler ----------

    def _done(self, told: str) -> Dict[str, Any]:
        return {"ok": True, "message": told, "accounts": self.view()}

    def set_demo(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Le compte Démo : sa somme (`sum` ; `again` : recommencer à la même),
        ou ce que vous confiez au bot de ce compte (`capital`, 0 : tout)."""
        if "capital" in body:
            return self._done(comptes.set_bot_capital(self.g, "paper", body["capital"], self.write))
        return self._done(comptes.set_demo(self.g, body.get("sum"), self.demo_state(), body.get("again") is True, self.write))

    def set_live(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Ce que vous confiez au bot de votre compte Binance (`sum`)."""
        return self._done(comptes.set_bot_capital(self.g, "live", body.get("sum"), self.write))

    def switch(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Changer de compte (`to` : live ou paper). Refusé tant qu'une
        condition manque ; accepté, la commande `comptes` prend la suite."""
        to = "live" if body.get("to") == "live" else "paper"
        if to == self.g.run_mode:
            raise ValueError(f"Le compte {ACCOUNT_NAMES[to]} est déjà en service.")
        if (self._last() or {"ok": True})["ok"] is None:
            raise ValueError("Un changement de compte est déjà en cours.")
        comptes.commanded("RUN_MODE")
        if to == "live":
            now = self.settings()
            why = comptes.why_not_live(comptes.steps(now, self.account(now, True), self.gate()))
            if not why and not comptes.confirmed(body.get("phrase")):
                why = f"Recopiez « {comptes.PHRASE} » pour confirmer."
        else:
            why = comptes.why_not_back(self.app.data.holdings())
        if why:
            raise ValueError(why)
        return self._launch(to)

    def _launch(self, to: str) -> Dict[str, Any]:
        """La commande `comptes` change de compte, dans un programme qui survit
        au redémarrage du panneau. La phrase, déjà recopiée ici, lui dit
        seulement qu'elle vient du panneau."""
        comptes.note(self.g, to, None, "")
        if not autonomy.launch_tool(self.g, ["comptes", "live" if to == "live" else "retour", "--phrase", comptes.PHRASE], LOG):
            comptes.note(self.g, to, False, "Le programme qui change de compte n'a pas pu démarrer.")
            raise ValueError("Le programme qui change de compte n'a pas pu démarrer.")
        return self._done(f"Passage au compte {ACCOUNT_NAMES[to]} : le bot finit son cycle, puis le panneau se rouvre. "
                          "Il attendra votre clic sur AUTO.")
