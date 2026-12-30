"""
La bourse fictive du trading manuel (docs/TRADING_MANUEL.md) : vos ordres, vos
positions et vos trades, à part de l'essai du bot, qui reste celui de sa seule
règle. 10 000 USDT au départ.

    Purse        le fichier de la bourse, ses ordres, ce que le marché en fait
    manuel_moteur     l'exécution, bougie après bougie
    manuel_controle   ce qui est refusé, ce qui est signalé
    manuel_bilan      ce que disent les trades

Le programme peut s'arrêter : au retour, les bougies manquées sont rejouées, et
un stop touché cette nuit-là est exécuté à son cours. Un seul programme écrit ce
fichier à la fois (`held`). Aucun ordre réel ne part d'ici.
"""

from __future__ import annotations

import os
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import v29

from . import autonomy
from . import manuel_bilan as mb
from . import manuel_controle as mc
from . import manuel_moteur as mm
from .bougies import LATE_SEC, Quote
from .instruments import Instrument

EXT = ".manuel.json"
START, LEAST, MOST = 10_000.0, 100.0, 1_000_000.0
PAST_KEPT = 12                       # bourses terminées, montrées en résumé
CURVE_EVERY = 1_800                  # secondes entre deux points de la courbe…
CURVE_FINE = 14 * 86_400             # … tous gardés deux semaines, puis un par jour
SAVE_EVERY = 300                     # secondes entre deux écritures quand rien ne s'est passé : relire des bougies ne change rien
SMALLEST_PART = 0.01


def path_of(lock_file: str) -> str:
    """Le fichier de la bourse, à côté de la base du compte Démo, quel que soit
    le compte du bot en service ; "" sans dossier (essais)."""
    beside = autonomy.sidecar(lock_file, EXT)
    return autonomy.of_mode(beside, "paper") if beside else ""


class Purse:
    """La bourse, son fichier et son verrou. `path` vide : en mémoire (essais,
    démonstration)."""

    def __init__(self, path: str = "", clock: Callable[[], float] = time.time):
        self.path, self.clock = path, clock
        self.lock = threading.RLock()
        self._mine: Optional[v29.ProcessLock] = None
        self.past: List[Dict[str, Any]] = []
        self.book = mm.Book(START, START, clock())
        self.changed, self._saved = False, 0.0
        self.reread()

    # ---------- Le fichier ----------

    def reread(self) -> None:
        """La bourse telle qu'elle est sur le disque : au départ, puis à chaque
        affichage quand c'est un autre programme qui la tient. Illisible, elle
        n'est remplacée que par celui qui la tient, et mise de côté."""
        raw = (autonomy.read_to_rewrite if self._mine else autonomy.read_json)(self.path) if self.path else {}
        if not raw:
            return
        try:
            book = mm.Book.from_json(raw["book"])
        except (KeyError, TypeError, ValueError):
            if self._mine:
                autonomy.replace_file(self.path, self.path + ".abime")
            return
        self.book, self.past = book, [p for p in raw.get("past") or [] if isinstance(p, dict)]

    def hold(self) -> bool:
        """Prend la bourse pour ce programme ; faux si un autre la tient déjà
        (un second panneau) : elle ne fait alors que se lire."""
        if not self.path or self._mine is not None:
            return True
        lock = v29.ProcessLock(self.path + ".lock")
        try:
            lock.acquire()
        except SystemExit:
            return False
        with self.lock:
            self._mine = lock
            self.reread()
        return True

    @property
    def held(self) -> bool:
        return not self.path or self._mine is not None

    def release(self) -> None:
        if self._mine is not None:
            self._mine.release()
            self._mine = None

    def save(self) -> None:
        """Écrit la bourse. Sans le verrou, rien : un autre programme l'écrit."""
        self.changed, self._saved = False, self.clock()
        if self.path and self._mine is not None:
            autonomy.write_json(self.path, {"version": 1, "book": self.book.as_json(), "past": self.past[:PAST_KEPT]})

    def _done(self, events: List[mm.Event]) -> List[mm.Event]:
        self.save()
        return events

    # ---------- Ordres ----------

    def review(self, d: mc.Draft, ins: Instrument, quote: Quote, prices: Mapping[str, float], costs: Mapping[str, mm.Costs]) -> mc.Review:
        """L'ordre vu d'avance."""
        with self.lock:
            return mc.review(d, self.book, ins, quote.price, self.book.value(prices), mc.at_risk(self.book, costs))

    def place(self, d: mc.Draft, ins: Instrument, quote: Quote, prices: Mapping[str, float], costs: Mapping[str, mm.Costs],
              rule: str = "") -> Tuple[mc.Review, List[mm.Event]]:
        """Pose l'ordre s'il est possible, et le confronte au cours du moment,
        place ouverte. Rend sa revue, et ce qui s'est passé (rien : refusé)."""
        with self.lock:
            seen = self.review(d, ins, quote, prices, costs)
            if seen.refused:
                return seen, []
            b, now = self.book, self.clock()
            life = mc.LIFE[d.life]
            o = mm.Order(b.next_id(), ins.key, d.kind, seen.amount, now, quote.at, d.limit, d.trigger, d.stop, d.target, d.trail,
                         None if life is None else now + life, seen=quote.at, group=self._link(ins.key) if d.linked else 0, rule=rule,
                         tag=d.tag, note=d.note)
            before = len(b.log)
            b.log.append(mm.Event(now, "ordre", ins.key, o.id, d.limit or d.trigger))
            b.orders.append(o)
            if quote.is_open(now):
                mm.feed(b, ins.key, [mm.tick(quote.at, quote.price)], ins.costs)
            return seen, self._done(b.log[before:])

    def _link(self, key: str) -> int:
        """Le groupe du dernier ordre en attente de cette valeur ; lui aussi y
        entre. 0 : aucun ordre à lier."""
        last = next((o for o in reversed(self.book.orders) if o.key == key), None)
        if last is None:
            return 0
        last.group = last.group or last.id
        return last.group

    def _order(self, ident: Any) -> mm.Order:
        found = next((o for o in self.book.orders if str(o.id) == str(ident)), None)
        if found is None:
            raise ValueError("Cet ordre n'est plus en attente.")
        return found

    def _position(self, ident: Any) -> mm.Position:
        found = next((p for p in self.book.positions if str(p.id) == str(ident)), None)
        if found is None:
            raise ValueError("Cette position n'est plus ouverte.")
        return found

    def cancel(self, ident: Any) -> List[mm.Event]:
        with self.lock:
            o = self._order(ident)
            self.book.orders.remove(o)
            self.book.log.append(mm.Event(self.clock(), "annule", o.key, o.id, why="vous"))
            return self._done(self.book.log[-1:])

    # ---------- Positions ----------

    def _guards(self, p: mm.Position, want: Mapping[str, Any], price: float, costs: mm.Costs) -> None:
        """Un nouveau stop se tient sous le cours, un objectif au-dessus : sinon
        la position serait vendue à l'instant, sans que vous l'ayez demandé."""
        if want.get("even") is True:
            want = {**want, "stop": mm.even(p.entry, costs)}
        if "stop" in want:
            stop = mc.number(want["stop"])
            if stop is not None and stop >= price:
                raise ValueError("Ce stop est au-dessus du cours : la vente serait immédiate. Pour vendre maintenant, utilisez « Vendre ».")
            p.stop = stop
        if "target" in want:
            target = mc.number(want["target"])
            if target is not None and target <= price:
                raise ValueError("Cet objectif est sous le cours : la vente serait immédiate. Pour vendre maintenant, utilisez « Vendre ».")
            p.target = target
        if "trail_pct" in want:
            trail = mc.number(want["trail_pct"])
            if trail is not None and not mc.TRAIL_LEAST <= trail / 100 <= mc.TRAIL_MOST:
                raise ValueError("Le stop suiveur se règle entre 0,2 % et 50 %.")
            if trail is None:
                p.trail = None
            elif p.trail is None or abs(p.trail - trail / 100) > 1e-9:
                p.trail, p.peak = trail / 100, price                     # il suit à partir de maintenant

    def change(self, ident: Any, want: Mapping[str, Any], quote: Quote, costs: mm.Costs) -> List[mm.Event]:
        """Change le stop, l'objectif ou le stop suiveur d'une position ; un
        champ absent ne bouge pas, un champ vide est retiré."""
        with self.lock:
            p = self._position(ident)
            before = (p.stop, p.target, p.trail, p.peak)
            try:
                self._guards(p, want, quote.price, costs)
            except ValueError:
                p.stop, p.target, p.trail, p.peak = before
                raise
            p.since = max(p.since, quote.at)
            self.book.log.append(mm.Event(self.clock(), "change", p.key, p.id, mm.stop_of(p)[0]))
            return self._done(self.book.log[-1:])

    def move(self, ident: Any, want: Mapping[str, Any], ins: Instrument, quote: Quote) -> List[mm.Event]:
        """Déplace un ordre en attente : ses cours, pas sa somme."""
        with self.lock:
            o = self._order(ident)
            new = {k: mc.number(want[k]) for k in ("limit", "trigger", "stop", "target") if k in want}
            limit, trigger = new.get("limit", o.limit), new.get("trigger", o.trigger)
            d = mc.Draft(o.kind, o.amount, limit, trigger, new.get("stop", o.stop), new.get("target", o.target), o.trail)
            entry = mc.expected(d, quote.price, ins.costs)
            if (o.kind in ("limite", "stop_limite") and limit is None) or (o.kind in ("stop", "stop_limite") and trigger is None):
                raise ValueError("Cet ordre a besoin de son cours d'achat.")
            if d.stop is not None and d.stop >= entry:
                raise ValueError("Le stop doit rester sous le cours d'achat.")
            if d.target is not None and d.target <= entry:
                raise ValueError("L'objectif doit rester au-dessus du cours d'achat.")
            o.limit, o.trigger, o.stop, o.target = limit, trigger, d.stop, d.target
            o.since, o.armed = quote.at, False
            self.book.log.append(mm.Event(self.clock(), "change", o.key, o.id, limit or trigger))
            if quote.is_open(self.clock()):
                mm.feed(self.book, o.key, [mm.tick(quote.at, quote.price)], ins.costs)
            return self._done(self.book.log[-1:])

    def leave(self, ident: Any, share: float, ins: Instrument, quote: Quote) -> List[mm.Event]:
        """Vend la position, ou une part (`share`) : au cours du moment, ou à la
        prochaine ouverture si la place est fermée."""
        if not SMALLEST_PART <= share <= 1:
            raise ValueError("La part à vendre va de 1 % à 100 %.")
        with self.lock:
            p = self._position(ident)
            p.leaving = self._part(p, share, ins, quote.price)
            before = len(self.book.log)
            if quote.is_open(self.clock()):
                mm.feed(self.book, p.key, [mm.tick(max(quote.at, p.since, p.seen), quote.price)], ins.costs)
            return self._done(self.book.log[before:])

    @staticmethod
    def _part(p: mm.Position, share: float, ins: Instrument, price: float) -> float:
        """La part qui peut vraiment se vendre : des lots entiers ; sinon tout,
        si la vente ou ce qui resterait était sous le plus petit ordre."""
        if ins.lot:
            count = max(1, round(p.cost * p.qty / p.bought / ins.lot))
            return max(1, round(share * count)) / count
        smaller = min(share, 1 - share) if share < 1 else 1.0
        return share if p.qty * price * smaller >= ins.least else 1.0

    def stay(self, ident: Any) -> None:
        """Renonce à une vente demandée place fermée."""
        with self.lock:
            self._position(ident).leaving = 0.0
            self.save()

    def annotate(self, ident: Any, tag: Any, note: Any) -> None:
        """L'étiquette et la note d'un ordre, d'une position ou d'un trade."""
        with self.lock:
            b = self.book
            rows: Sequence[Any] = [*b.orders, *b.positions, *b.trades]
            row = next((x for x in rows if str(x.id) == str(ident)), None)
            if row is None:
                raise ValueError("Cette ligne n'existe plus.")
            row.tag, row.note = str(tag or "").strip()[:mc.TAG_MOST], str(note or "").strip()[:mc.TEXT_MOST]
            self.save()

    # ---------- Le temps passe ----------

    def busy(self) -> Dict[str, float]:
        """Les valeurs que le marché peut faire bouger ici, et depuis quand
        leurs cours n'ont pas été lus."""
        with self.lock:
            out: Dict[str, float] = {}
            rows: Sequence[Any] = [*self.book.orders, *self.book.positions]
            for x in rows:
                seen = max(x.since, x.seen)
                out[x.key] = min(out.get(x.key, seen), seen)
            return out

    def advance(self, key: str, bars: Sequence[mm.Bar], costs: mm.Costs) -> List[mm.Event]:
        """Le marché a fait ces bougies : ce qui s'est passé ici."""
        with self.lock:
            events = mm.feed(self.book, key, bars, costs)
            self.changed = self.changed or bool(bars)
            if events:
                self.save()
            return events

    def sweep(self) -> List[mm.Event]:
        """Retire les ordres dont la validité est passée, place fermée comprise :
        une fois lus tous les cours qui pouvaient encore les exécuter."""
        with self.lock:
            b, now = self.book, self.clock()
            gone = [o for o in b.orders if o.until is not None and now >= o.until + LATE_SEC]
            for o in gone:
                b.orders.remove(o)
                b.log.append(mm.Event(o.until or now, "expire", o.key, o.id))
            return self._done(b.log[-len(gone):]) if gone else []

    def snapshot(self, prices: Mapping[str, float], bitcoin: Optional[float]) -> None:
        """Un point de la courbe, toutes les demi-heures ; les plus vieux sont
        éclaircis à un par jour. La bourse est réécrite de temps en temps."""
        with self.lock:
            b, now = self.book, self.clock()
            if b.base is None and bitcoin:
                b.base, self.changed = bitcoin, True
            if not b.curve or now - b.curve[-1][0] >= CURVE_EVERY:
                b.curve.append((now, round(b.value(prices), 2)))
                old = [pt for pt in b.curve if now - pt[0] > CURVE_FINE]
                daily = {int(t // 86_400): (t, v) for t, v in old}
                b.curve = [*daily.values(), *b.curve[len(old):]]
                self.changed = True
            if self.changed and now - self._saved >= SAVE_EVERY:
                self.save()

    # ---------- Recommencer ----------

    def restart(self, capital: float, prices: Mapping[str, float]) -> None:
        """Une nouvelle bourse. L'ancienne est rangée dans son propre fichier,
        entière, et son résumé reste montré."""
        if not LEAST <= capital <= MOST:
            raise ValueError("La somme va de 100 à 1 000 000 USDT.")
        with self.lock:
            old, now = self.book, self.clock()
            if old.trades or old.positions or old.orders:
                s = mb.stats(old.trades)
                self.past.insert(0, {"since": old.since, "ended": now, "capital": old.capital, "value": old.value(prices),
                                     **{k: s[k] for k in ("n", "win_pct", "mean_r", "pnl")}})
                if self.path and self._mine is not None:
                    stamp = datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d-%H%M%S")
                    autonomy.write_json(os.path.splitext(self.path)[0] + f"-{stamp}.json", {"version": 1, "book": old.as_json()})
            self.book = mm.Book(capital, capital, now, count=old.count)
            self.save()
