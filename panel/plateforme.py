"""La page « Trading manuel » du panneau (docs/TRADING_MANUEL.md) : ce qu'elle
montre, ce qu'elle demande.

Elle relie la bourse fictive (trendguard/manuel.py), vos repères (reperes.py),
les cours de toute valeur (plateforme_cours.py) et leur battement
(plateforme_moteur.py). Les règles sont dans ces modules : ici, rien ne décide.
Aucun ordre réel ne part de cette page."""

from __future__ import annotations

import time
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from trendguard import (
    acces,
    catalogue,
    evolution,
    instruments,
    manuel,
    manuel_rejeu,
    manuel_texte,
    sections_texte,
)
from trendguard import bougies as bo
from trendguard import manuel_bilan as mb
from trendguard import manuel_controle as mc
from trendguard import manuel_moteur as mm
from trendguard import reperes as rp
from trendguard import trend_strategy as ts
from trendguard.instruments import BINANCE, Instrument
from trendguard.manuel_export import trades_csv

from .market import INTERVALS
from .niveaux import rule_levels
from .plateforme_cours import Prices
from .plateforme_moteur import BITCOIN, Pulse

ROWS_SEC = 60.0                      # le catalogue relu une fois par minute
LOG_SHOWN = 80
RULE_DAYS = 500                      # jours lus pour les niveaux de la règle du bot
ELSEWHERE = "Un autre panneau tient déjà cette bourse : passez vos ordres dans celui-là."


class Platform:
    """Le trading manuel vu du panneau (`app`). Sans `purse`, `marks` ni
    `prices` : la bourse et les cours réels ; la démonstration
    (demo_plateforme.py) apporte les siens."""

    EXAMPLE = False

    def __init__(self, app: Any, purse: Optional[manuel.Purse] = None, marks: Optional[rp.Marks] = None, prices: Optional[Prices] = None,
                 clock: Callable[[], float] = time.time):
        lock_file = str(getattr(app.g, "lock_file", "") or "")
        self.app, self.clock = app, clock
        self.purse = purse or manuel.Purse(manuel.path_of(lock_file), clock)
        self.marks = marks or rp.Marks(rp.path_of(lock_file), clock, mine=lambda: self.purse.held)
        self.prices = prices or Prices(app.market, lambda key: app.data.closes(key), clock=clock)
        self.pulse = Pulse(self.purse, self.marks, self.prices, self.known, self._tell, clock)
        self._rows: Tuple[float, Dict[str, Dict[str, Any]], Dict[str, Instrument]] = (0.0, {}, {})

    # ---------- Les valeurs ----------

    def _catalogue(self) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Instrument]]:
        at, rows, known = self._rows
        if not rows or self.clock() - at >= ROWS_SEC:
            read = self.app.data.rows()
            money = instruments.rates(read)
            rows = {r["key"]: r for r in read}
            known = {k: ins for k, r in rows.items() if (ins := instruments.of(r, money)) is not None}
            self._rows = (self.clock(), rows, known)
        return rows, known

    def known(self) -> Mapping[str, Instrument]:
        """Toutes les valeurs que l'on peut acheter ici."""
        return self._catalogue()[1]

    def _instrument(self, key: Any) -> Instrument:
        ins = self.known().get(str(key or ""))
        if ins is None:
            raise ValueError("Cette valeur n'est pas suivie, ou ses cours n'arrivent plus.")
        return ins

    def _quote(self, ins: Instrument) -> bo.Quote:
        quote, _stale = self.prices.quote(ins)
        if quote is None:
            raise ValueError("Aucun cours pour cette valeur en ce moment : réessayez dans un instant.")
        return quote

    def said(self, key: str) -> Dict[str, Any]:
        """De quoi nommer une valeur dans la page, même si elle n'est plus suivie."""
        row = self._catalogue()[0].get(key)
        if row is None:
            return {"key": key, "code": key, "section": "", "name": key.split("/")[0].upper(), "en": key.split("/")[0].upper()}
        return {"key": key, "code": row["code"], "section": row["section"], **catalogue.names(row)}

    def costs_of(self, keys: Iterable[str]) -> Dict[str, mm.Costs]:
        known = self.known()
        return {k: known[k].costs for k in set(keys) if k in known}

    def now_of(self, key: str) -> Dict[str, Any]:
        """Le cours du moment d'une valeur, tel que la page doit le dire."""
        q = self.prices.last(key)
        if q is None:
            return {"price": None, "change": None, "price_at": None, "open": None, "late": 0.0, "opens": None}
        now = self.clock()
        return {"price": q.price, "change": q.change, "price_at": q.at, "open": q.is_open(now), "late": q.late(now),
                "opens": q.opens if q.opens and q.opens > now else None}

    def _last_prices(self) -> Dict[str, float]:
        found = {p.key: self.prices.last(p.key) for p in self.purse.book.positions}
        return {k: q.price for k, q in found.items() if q is not None}

    # ---------- Lire ----------

    def _account(self) -> Dict[str, Any]:
        coin, b = self.prices.last(BITCOIN), self.purse.book
        return mb.summary(b, self._last_prices(), self.costs_of(p.key for p in b.positions), coin.price if coin else None)

    def _orders(self) -> List[Dict[str, Any]]:
        out = []
        for o in self.purse.book.orders:
            now, level = self.now_of(o.key), o.limit if o.kind == "limite" else o.trigger
            gap = (level / now["price"] - 1) * 100 if level and now["price"] else None
            out.append({**asdict(o), **self.said(o.key), **now, "gap_pct": gap})
        return out

    def view(self) -> Dict[str, Any]:
        """Ce que la page relit toutes les quelques secondes."""
        with self.purse.lock:
            b, costs = self.purse.book, self.costs_of(p.key for p in self.purse.book.positions)
            lines = [mb.line(p, self.now_of(p.key)["price"], costs.get(p.key, mm.Costs(0.0, 0.0))) for p in b.positions]
            return {"mode": self.app.g.run_mode, "example": self.EXAMPLE, "now": self.clock(), "account": self._account(),
                    "positions": [{**line, **self.said(line["key"]), **self.now_of(line["key"])} for line in lines],
                    "orders": self._orders(), "log": [{**e._asdict(), **self.said(e.key)} for e in b.log[-LOG_SHOWN:]],
                    "marks": self._marks(), "pulse": self.pulse.told(), "channels": bool(self.app.hub and self.app.hub.enabled),
                    "limits": {"start": manuel.START, "least": manuel.LEAST, "most": manuel.MOST}, "trades": len(b.trades)}

    def told(self) -> Dict[str, Any]:
        """Ce que Rachelle en sait : des chiffres et des noms de valeurs, jamais
        vos étiquettes ni vos notes (sa réponse peut passer par une IA en
        ligne)."""
        with self.purse.lock:
            b, costs, seen = self.purse.book, self.costs_of(p.key for p in self.purse.book.positions), self._account()
            held = []
            for p in b.positions:
                said, line = self.said(p.key), mb.line(p, self.now_of(p.key)["price"], costs.get(p.key, mm.Costs(0.0, 0.0)))
                held.append({"name": said["name"], "en": said["en"], "gain_pct": line["gain_pct"]})
            of = mb.stats(b.trades)
            return {"account": {**{k: seen[k] for k in ("value", "gain_pct", "capital", "bitcoin_pct")},
                                "since": datetime.fromtimestamp(seen["since"], timezone.utc).isoformat()},
                    "positions": held, "orders": len(b.orders), "enough": mb.ENOUGH,
                    "stats": {k: of[k] for k in ("n", "won", "mean_r", "margin_r", "verdict")}}

    def _marks(self) -> Dict[str, Any]:
        seen = self.marks.view()
        return {**seen, "alerts": [{**a, **self.said(a["key"]), **self.now_of(a["key"])} for a in seen["alerts"]],
                "fired": [{**f, **self.said(f["key"])} for f in seen["fired"]]}

    def value(self, key: str) -> Dict[str, Any]:
        """Une valeur : ce que coûte un ordre, son cours et sa séance, l'avis de
        la règle du bot, et vos dessins."""
        ins, row = self._instrument(key), self._catalogue()[0][key]
        try:
            _quote, stale = self.prices.quote(ins)
        except (OSError, ValueError):                      # source muette : la page le dit et garde le reste
            stale = True
        return {**self.said(key), **self.now_of(key), "stale": stale, "source": ins.source, "least": ins.least, "lot": ins.lot,
                "cost_pct": (ins.costs.fee + ins.costs.slip) * 100, "fee_pct": ins.costs.fee * 100, "known": ins.known, "pegged": ins.pegged,
                "access": self._where(ins), "drawn": self.marks.of(key), "row": row, "free": self.purse.book.free}

    @staticmethod
    def _where(ins: Instrument) -> str:
        """Où cette valeur s'achète pour de vrai, dans les mots du reste du panneau."""
        if ins.source == instruments.BRVM:
            return "BRVM, par une société de gestion (SGI)"
        return str(sections_texte.SAID["fr"]["where"][ins.kind]).format(s=ins.access)

    def _markers(self, key: str) -> List[Dict[str, Any]]:
        """Vos achats et vos ventes de cette valeur, à leur heure."""
        b = self.purse.book
        bought = [(p.id, p.at, p.entry) for p in b.positions if p.key == key] + [(t.id, t.at, t.entry) for t in b.trades if t.key == key]
        out = [{"t": at, "type": "buy", "price": price, "id": i} for i, at, price in bought]
        out += [{"t": e["at"], "type": "sell", "price": e["price"], "id": p.id, "why": e["why"]} for p in b.positions if p.key == key for e in p.exits]
        out += [{"t": t.left, "type": "sell", "price": t.exit, "id": t.id, "why": t.why, "r": t.r, "pnl": t.pnl} for t in b.trades if t.key == key]
        return sorted(out, key=lambda m: m["t"])

    def _rule(self, ins: Instrument) -> Optional[Dict[str, Any]]:
        """Les niveaux de la règle du bot sur cette valeur ; None si ses cours
        manquent."""
        try:
            shown = self.prices.candles(ins, "1d", RULE_DAYS)
        except (OSError, ValueError):                      # le graphique s'affiche sans
            return None
        running = ins.source == BINANCE or (shown.quote is not None and shown.quote.is_open(self.clock()))
        p = evolution.params_for(self.app.g) if ins.section == acces.CRYPTO else ts.TrendParams()
        return rule_levels(shown.rows, p, running, shown.stale)

    def candles(self, key: str, interval: str, limit: int, rule: bool = False) -> Dict[str, Any]:
        """Les bougies d'un graphique, avec vos achats et vos ventes ; `rule` :
        les niveaux de la règle du bot en plus."""
        ins = self._instrument(key)
        shown = self.prices.candles(ins, interval, limit)
        return {"key": key, "interval": interval, "candles": shown.rows, "stale": shown.stale, "closes": shown.closes, **self.now_of(key),
                "markers": self._markers(key), "strategy": self._rule(ins) if rule else None}

    def depth(self, key: str) -> Dict[str, Any]:
        """Le carnet d'ordres d'une crypto, chez Binance."""
        ins = self._instrument(key)
        if ins.source != BINANCE:
            raise ValueError("Le carnet d'ordres n'est public que pour les cryptos.")
        book, stale = self.app.market.depth(ins.code)
        return {"key": key, "stale": stale, **book}

    def history(self) -> Dict[str, Any]:
        """Vos trades clos, ce qu'ils disent, et la courbe de la bourse."""
        with self.purse.lock:
            b, rows = self.purse.book, self._catalogue()[0]
            section = lambda t: rows[t.key]["section"] if t.key in rows else ""           # noqa: E731
            by: Dict[str, Callable[[mm.Trade], str]] = {"section": section, "rule": lambda t: t.rule, "kind": lambda t: t.kind,
                                                        "why": lambda t: t.why, "tag": lambda t: t.tag}
            return {"trades": [{**asdict(t), **self.said(t.key)} for t in reversed(b.trades)], "stats": mb.stats(b.trades),
                    "by": {name: mb.split(b.trades, of) for name, of in by.items()}, "spread": mb.spread(b.trades), "enough": mb.ENOUGH,
                    "curve": [list(p) for p in b.curve], "past": self.purse.past, "account": self._account()}

    def export(self) -> Dict[str, str]:
        """Vos trades clos dans un fichier pour tableur."""
        def named(key: str) -> Sequence[str]:
            said = self.said(key)
            return said["name"], acces.SECTION_NAME.get(said["section"], said["section"])
        day = datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%Y-%m-%d")
        return {"name": f"trading-manuel-{day}.csv", "csv": trades_csv(self.purse.book.trades, named)}

    # ---------- Le rejeu ----------

    def past(self, key: str, interval: str, at: float) -> Dict[str, Any]:
        """Les bougies d'un rejeu qui commence à cette heure."""
        ins = self._instrument(key)
        rows = self.prices.around(ins, interval, at)
        return {**self.said(key), "interval": interval, "candles": rows, "start": sum(r[0] < at for r in rows), "closes": ins.source == instruments.BRVM}

    def rehearse(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Vos décisions rejouées sur ces bougies (manuel_rejeu.py). Rien n'est
        gardé."""
        ins, interval = self._instrument(body.get("key")), str(body.get("interval") or "")
        rows = self.prices.around(ins, interval, float(body.get("from") or 0))
        return manuel_rejeu.rehearse(rows, INTERVALS[interval], float(body.get("start") or 0), float(body.get("shown") or 0),
                                     body.get("actions"), ins)

    # ---------- Agir : argent fictif ----------

    def _mine(self) -> None:
        if not self.purse.hold():
            raise ValueError(ELSEWHERE)

    def _done(self, **more: Any) -> Dict[str, Any]:
        return {"ok": True, **more, "trading": self.view()}

    @staticmethod
    def _seen(r: mc.Review) -> Dict[str, Any]:
        return {"entry": r.entry, "amount": r.amount, "figures": r.figures, "refused": r.refused, "warned": r.warned}

    def _around(self) -> Tuple[Dict[str, float], Dict[str, mm.Costs]]:
        return self._last_prices(), self.costs_of(p.key for p in self.purse.book.positions)

    def check(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """L'ordre vu d'avance : somme, risque, frais, refus et avertissements."""
        ins = self._instrument(body.get("key"))
        quote = self._quote(ins)
        seen = self.purse.review(mc.draft(body), ins, quote, *self._around())
        return {**self._seen(seen), **self.now_of(ins.key), "free": self.purse.book.free, "value": self.purse.book.value(self._last_prices())}

    def order(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Poser, déplacer ou annuler un ordre fictif (`do`)."""
        self._mine()
        do = body.get("do")
        if do == "cancel":
            return self._done(events=self._events(self.purse.cancel(body.get("id"))))
        ins = self._instrument(body.get("key"))
        quote = self._quote(ins)
        self.pulse.hurry(ins.key)
        if do == "move":
            return self._done(events=self._events(self.purse.move(body.get("id"), body, ins, quote)))
        if do != "place":
            raise ValueError("demande inconnue")
        rule = str(self._catalogue()[0][ins.key].get("buying") or "")
        seen, events = self.purse.place(mc.draft(body), ins, quote, *self._around(), rule)
        if seen.refused:
            return {"ok": False, "review": self._seen(seen)}
        return self._done(review=self._seen(seen), events=self._events(events))

    def position(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Changer le stop ou l'objectif d'une position, la vendre, y renoncer
        (`do`)."""
        self._mine()
        p = next((p for p in self.purse.book.positions if str(p.id) == str(body.get("id"))), None)
        if p is None:
            raise ValueError("Cette position n'est plus ouverte.")
        do, ins = body.get("do"), self.known().get(p.key)
        if do == "stay":
            self.purse.stay(p.id)
            return self._done(events=[])
        if ins is None:                                    # ses cours n'arrivent plus : vendue au dernier connu
            ins, quote = Instrument(p.key, p.key, "", "", "", mm.Costs(0.0, 0.0), 0.0, 0.0, "", "", False, False), bo.Quote(p.last or p.entry, self.clock())
        else:
            quote = self._quote(ins)
            self.pulse.hurry(p.key)
        if do == "sell":
            return self._done(events=self._events(self.purse.leave(p.id, (mc.number(body.get("share")) or 100.0) / 100, ins, quote)))
        if do != "change":
            raise ValueError("demande inconnue")
        return self._done(events=self._events(self.purse.change(p.id, body, quote, ins.costs)))

    def note(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        self._mine()
        self.purse.annotate(body.get("id"), body.get("tag"), body.get("note"))
        return self._done()

    def restart(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Une nouvelle bourse fictive ; l'ancienne est archivée."""
        self._mine()
        self.purse.restart(mc.number(body.get("capital")) or manuel.START, self._last_prices())
        return self._done()

    def mark(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Vos alertes, vos listes, vos dessins (`do`)."""
        self._mine()
        do = body.get("do")
        if do == "alert":
            ins = self._instrument(body.get("key"))
            quote = self._quote(ins)
            self.marks.watch(body, ins.key, quote.price, quote.at, self.prices.closes(ins))
            self.pulse.hurry(ins.key)
        elif do == "unalert":
            self.marks.unwatch(body.get("id"))
        elif do == "list":
            self.marks.put_list(body.get("name"), body.get("keys"), body.get("was"))
        elif do == "unlist":
            self.marks.drop_list(body.get("name"))
        elif do == "fills":
            self.marks.set_fills(body.get("on") is True)
        elif do == "draw":
            return {"ok": True, "drawn": self.marks.draw(self._instrument(body.get("key")).key, body.get("drawn"))}
        else:
            raise ValueError("demande inconnue")
        return self._done()

    # ---------- Prévenir ----------

    def _events(self, events: Sequence[mm.Event]) -> List[Dict[str, Any]]:
        return [{**e._asdict(), **self.said(e.key)} for e in events]

    def _tell(self, events: List[mm.Event], fired: List[rp.Fired]) -> None:
        """Les messages que vous avez demandés, sur vos canaux d'alerte."""
        hub = self.app.hub
        if hub is None:
            return
        for e in events if self.marks.fills else []:
            said = manuel_texte.event(e, self.said(e.key)["name"])
            if said:
                hub(said, dedup_key=f"manuel-{e.id}-{e.what}-{e.at:.0f}", asked=True)
        for f in fired:
            if f.send:
                hub(manuel_texte.alert(f, self.said(f.key)["name"]), dedup_key=f"alerte-{f.key}-{f.kind}-{f.level}-{f.at:.0f}", asked=True)
