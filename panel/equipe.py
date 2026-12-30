"""La page « Trading auto » du panneau (docs/TRADING_AUTO.md) : l'équipe d'agents,
sa bourse fictive, ses comptes rendus.

Les décisions sont dans trendguard/equipe*.py ; ici, on montre et on transmet. Les
cours et le battement sont ceux du trading manuel (plateforme*.py) ; la bourse,
elle, est à part. Aucun ordre réel ne part de cette page."""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional

import pandas as pd

from trendguard import acces, clotures, manuel, manuel_texte
from trendguard import equipe as eq
from trendguard import equipe_avis as ea
from trendguard import manuel_bilan as mb
from trendguard import manuel_controle as mc
from trendguard import manuel_moteur as mm
from trendguard import market_watch as mw
from trendguard import reperes as rp
from trendguard import techniques as tq
from trendguard.bougies import Quote
from trendguard.equipe_choix import FIGURES
from trendguard.instruments import Instrument

from .plateforme import ELSEWHERE, Platform
from .plateforme_moteur import BITCOIN, Pulse

LOOK_EVERY = 60.0                    # secondes entre deux regards sur l'heure de la réunion
SHOWN = 14                           # comptes rendus montrés
LOG_SHOWN = 60


class Auto:
    """Le trading auto vu du panneau (`app`). `desk` : la page « Trading
    manuel », dont il partage les valeurs et les cours."""

    EXAMPLE = False

    def __init__(self, app: Any, desk: Platform, clock: Callable[[], float] = time.time, purse: Optional[manuel.Purse] = None,
                 advisers: Optional[eq.Advisers] = None):
        lock_file = str(getattr(app.g, "lock_file", "") or "")
        self.app, self.desk, self.clock = app, desk, clock
        self.purse = purse or manuel.Purse(eq.path_of(lock_file, eq.PURSE_EXT), clock)
        self.team = eq.Team(self.purse, "" if purse is not None else eq.path_of(lock_file, eq.EXT), desk.known, self.closes, self.volumes, self.quote,
                            clock, advisers or self.advise, self.headlines, lambda key: str(desk.said(key)["name"]))
        self.pulse = Pulse(self.purse, rp.Marks(), desk.prices, desk.known, self._tell, clock)
        self.trouble = ""                                        # la dernière panne d'une réunion, dite dans la page

    # ---------- Ce que l'équipe lit ----------

    def closes(self, key: str) -> pd.Series:
        return self.app.data.closes(key)

    def volumes(self, key: str) -> pd.Series:
        """Le volume d'une crypto, en dollars, gardé avec ses clôtures."""
        path = os.path.join(self.app.data.crypto_cache, key.removesuffix(acces.QUOTE) + ".csv")
        return clotures.read(path, "time", "volume_reported_spot_usd_1d")

    def quote(self, ins: Instrument) -> Optional[Quote]:
        try:
            return self.desk.prices.quote(ins)[0]
        except (OSError, ValueError):                            # source muette : l'équipe le dit et passe
            return self.desk.prices.last(ins.key)

    def advise(self, facts: str) -> List[ea.Opinion]:
        """L'avis du modèle de ce PC, puis des IA en ligne : des faits publics."""
        here = ea.ask_local(facts)
        return ([here] if here is not None else []) + ea.ask_online(facts)

    def headlines(self, key: str) -> List[str]:
        """Les titres récents qui nomment cette valeur."""
        try:
            items = self.app.news_view()["items"]
        except (OSError, ValueError, KeyError):                  # sans actualités, l'avis se donne sur les cours
            return []
        return [str(i["title"]) for i in items if any(v["key"] == key and v["title"] for v in i.get("values") or [])][:4]

    def _tell(self, events: List[mm.Event], _fired: List[rp.Fired]) -> None:
        """Un ordre exécuté, une position vendue : sur vos canaux, si vous l'avez
        demandé pour le trading manuel."""
        hub = self.app.hub
        if hub is None or not self.desk.marks.fills:
            return
        for e in events:
            said = manuel_texte.event(e, str(self.desk.said(e.key)["name"]))
            if said:
                hub(said.replace("Trading manuel", "Trading auto", 1), asked=True)

    # ---------- Lire ----------

    def _next(self) -> Optional[float]:
        """L'heure de la prochaine réunion ; None en pause."""
        if not self.team.on:
            return None
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        today = now.replace(hour=eq.AFTER[0], minute=eq.AFTER[1], second=0, microsecond=0)
        return (today if self.team.met != now.date().isoformat() else today + timedelta(days=1)).timestamp()

    def view(self) -> Dict[str, Any]:
        """Ce que la page relit toutes les quelques secondes."""
        team, now = self.team, self.clock()
        with self.purse.lock:
            b, prices = self.purse.book, {k: v for k, v in ((p.key, self.desk.now_of(p.key)["price"]) for p in self.purse.book.positions) if v}
            costs = self.desk.costs_of(p.key for p in b.positions)
            coin = self.desk.prices.last(BITCOIN)
            lines = [mb.line(p, prices.get(p.key), costs.get(p.key, mm.Costs(0.0, 0.0))) for p in b.positions]
            seen = {"mode": self.app.g.run_mode, "example": self.EXAMPLE, "now": now, "account": mb.summary(b, prices, costs, coin.price if coin else None),
                    "positions": [self._bet(line) for line in lines],
                    "orders": [{**self.desk.said(o.key), **self.desk.now_of(o.key), "id": o.id, "amount": o.amount, "at": o.at} for o in b.orders],
                    "log": [{**e._asdict(), **self.desk.said(e.key)} for e in b.log[-LOG_SHOWN:]], "curve": [list(p) for p in b.curve],
                    "limits": {"start": manuel.START, "least": manuel.LEAST, "most": manuel.MOST}, "trades": len(b.trades), "stats": mb.stats(b.trades)}
        return {**seen, "on": team.on, "held": self.purse.held, "busy": team.busy, "trouble": self.trouble, "pulse": self.pulse.told(), "since": team.since,
                "met": team.met, "next": self._next(), "sections": self._sections(), "meetings": [self._minutes(m) for m in team.meetings[-SHOWN:]][::-1],
                "board": team.notes.board(), "rivals": team.rivals, "results": [{**r, **self.desk.said(r["key"])} for r in team.results[-LOG_SHOWN:]][::-1]}

    def _bet(self, line: Mapping[str, Any]) -> Dict[str, Any]:
        """Une position, avec ce qu'en sait l'équipe : son stop de clôture, sa
        technique, son gain en fois le risque prévu."""
        b = self.team.bets.get(line["id"])
        more = {} if b is None else {"closing": b.stop, "buy": b.buy, "leave": b.leave, "days": b.days, "r": line["gain"] / b.planned if b.planned else None}
        return {**line, **more, **self.desk.said(line["key"]), **self.desk.now_of(line["key"])}

    def _sections(self) -> List[Dict[str, Any]]:
        """Chaque section : la technique qu'elle suit, d'où elle vient, ce
        qu'elle a donné dans l'étude et depuis."""
        out = []
        for s, label in acces.SECTIONS:
            ch, done = self.team.choice(s), [r["r"] for r in self.team.results if r["section"] == s]
            tech = tq.BY_KEY[ch.buy]
            sells = next((said for k, said, _en, _l in tq.LEAVES if k == ch.leave), tech.sells)
            out.append({"section": s, "label": label, "open": s in self.team.sections, "status": ch.status, "buy": ch.buy, "leave": ch.leave, "name": tech.name,
                        "en": tech.en, "how": tech.how, "source": tech.source, "sells": sells, "every": tech.every, "since": ch.day,
                        "study": FIGURES.get(s), "live": {"n": len(done), "mean_r": sum(done) / len(done) if done else None},
                        "health": eq.en.health(ch, done), "held": sum(b.section == s for b in self.team.bets.values())})
        return out

    def _minutes(self, m: Mapping[str, Any]) -> Dict[str, Any]:
        """Un compte rendu, chaque valeur avec son nom."""
        def named(row: Mapping[str, Any]) -> Dict[str, Any]:
            twin = next((w.removeprefix("jumeau:") for o in row.get("opinions") or [] for w in str(o["why"]).split() if w.startswith("jumeau:")), "")
            return {**row, **self.desk.said(row["key"]), "twin": self.desk.said(twin) if twin else None}
        return {**m, "ideas": [named(i) for i in m["ideas"]], "sold": [named(r) for r in m["sold"]]}

    def told(self) -> Dict[str, Any]:
        """Ce que Rachelle en sait : des chiffres et des noms, rien d'autre."""
        v = self.view()
        last = v["meetings"][0] if v["meetings"] else None
        return {"on": v["on"], "account": {**{k: v["account"][k] for k in ("value", "gain_pct", "capital", "bitcoin_pct")},
                                           "since": datetime.fromtimestamp(v["account"]["since"], timezone.utc).isoformat()},
                "positions": [{"name": p["name"], "en": p["en"], "gain_pct": p["gain_pct"]} for p in v["positions"]], "orders": len(v["orders"]),
                "sections": [{k: s[k] for k in ("section", "label", "status", "name", "en", "open")} for s in v["sections"]],
                "last": None if last is None else {"day": last["day"], "ideas": len(last["ideas"]), "placed": sum(bool(i["id"]) for i in last["ideas"]),
                                                   "sold": len(last["sold"])},
                "rivals": v["rivals"][-1] if v["rivals"] else None, "trades": v["trades"]}

    # ---------- Agir : argent fictif ----------

    def _mine(self) -> None:
        if not self.purse.hold():
            raise ValueError(ELSEWHERE)

    def switch(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Mettre l'équipe en service, ou en pause."""
        self._mine()
        self.team.switch(body.get("on") is True)
        return {"ok": True, "auto": self.view()}

    def choose(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Les sections qu'elle suit."""
        self._mine()
        self.team.choose(body.get("sections"))
        return {"ok": True, "auto": self.view()}

    def restart(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Une nouvelle bourse ; l'ancienne est archivée."""
        self._mine()
        self.team.restart(mc.number(body.get("capital")) or manuel.START)
        return {"ok": True, "auto": self.view()}

    # ---------- Le temps passe ----------

    def look(self) -> bool:
        """Réunit l'équipe si son heure est venue ; vrai si elle l'a fait."""
        if not self.purse.hold():
            self.team.reread()
            return False
        self.team.settle()
        if not self.team.due():
            return False
        try:
            self.team.meet()
            self.trouble = ""
        except (OSError, ValueError, KeyError) as e:             # dite dans la page ; un nouvel essai dans un quart d'heure
            self.trouble = mw.site_error(e)
        return not self.trouble

    def run(self, stop: threading.Event) -> None:
        """Le fil de l'équipe, à côté du battement de sa bourse."""
        threading.Thread(target=self.pulse.run, args=(stop,), daemon=True, name="trading-auto-cours").start()
        while not stop.is_set():
            try:
                self.look()
            except Exception as e:                               # une panne inattendue est dite, et le tour suivant réessaie
                self.trouble = type(e).__name__
            stop.wait(LOOK_EVERY)
