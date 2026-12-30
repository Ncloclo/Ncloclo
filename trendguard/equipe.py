"""
L'équipe du trading auto (docs/TRADING_AUTO.md) : une réunion par jour, et une
bourse fictive qu'elle fait vivre seule sur les six sections.

    veilleur       les clôtures de chaque section sont-elles arrivées ?
    spécialistes   un par section (equipe_specialiste.py) : sa technique décide
                   des ventes, des stops et des idées d'achat
    conseillers    le contradicteur et les IA (equipe_avis.py) : un avis sur
                   chaque idée ; sans preuve, il ne compte pas
    risque         ce qui tient dans la bourse ; il a le dernier mot
    exécutant      les ordres, par le moteur du trading manuel (manuel.Purse)
    auditeur       les avis notés, les techniques suivies (equipe_notes.py)

Argent fictif seulement : rien d'ici n'atteint l'essai du bot, ni Binance. L'équipe
ne change aucune règle ; elle ne travaille que si vous l'avez mise en service.
"""

from __future__ import annotations

import contextlib
import math
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from . import acces, autonomy
from . import equipe_avis as ea
from . import equipe_notes as en
from . import equipe_specialiste as es
from . import manuel_controle as mc
from . import techniques as tq
from .bougies import Quote
from .equipe_choix import BY_SECTION, OUT, RULE, Choice
from .instruments import Instrument
from .manuel import Purse
from .manuel_moteur import Costs

EXT, PURSE_EXT = ".equipe.json", ".auto.json"
SECTIONS: Tuple[str, ...] = tuple(k for k, _label in acces.SECTIONS)
BITCOIN = "btc" + acces.QUOTE
AFTER = (0, 20)                      # heure UTC : le suivi du jour a lu les clôtures de la veille
PATIENCE_H, RETRY_MIN = 3, 15        # clôtures en retard : on les attend trois heures, en regardant tous les quarts d'heure
STALE = {acces.CRYPTO: 1}            # jours depuis la dernière séance, au plus, pour acheter…
STALE_OTHERS = 5                     # … hors cryptos : un long week-end férié
CRASH = 1.0                          # stop catastrophe : une volatilité sous le stop de clôture, comme le bot
DAY_LOSS = 0.08                      # perte du jour qui interdit d'acheter, comme le bot (garde.py)
ASKED = 6                            # idées soumises aux IA par réunion : le modèle du PC en lit une en vingt secondes
KEPT, RESULTS = 40, 600
WAIT = 5.0                           # secondes laissées à une réunion pour finir, quand vous changez un réglage

Quotes = Callable[[Instrument], Optional[Quote]]
Advisers = Callable[[str], Sequence[ea.Opinion]]


def path_of(lock_file: str, ext: str) -> str:
    """Le fichier de l'équipe (ou de sa bourse), à côté de la base du compte
    Démo ; "" sans dossier (essais)."""
    beside = autonomy.sidecar(lock_file, ext)
    return autonomy.of_mode(beside, "paper") if beside else ""


class Team:
    """L'équipe, sa mémoire et sa bourse. `known` : toutes les valeurs que l'on
    peut essayer ; `closes`, `volumes` : l'historique d'une valeur ; `quote` :
    son cours du moment ; `advisers` : les IA, qui reçoivent des faits ;
    `headlines` : les titres récents d'une valeur."""

    def __init__(self, purse: Purse, path: str, known: Callable[[], Mapping[str, Instrument]], closes: es.Closes, volumes: es.Closes, quote: Quotes,
                 clock: Callable[[], float] = time.time, advisers: Optional[Advisers] = None, headlines: Callable[[str], Sequence[str]] = lambda key: (),
                 names: Callable[[str], str] = lambda key: key, choices: Optional[Mapping[str, Choice]] = None):
        self.purse, self.path, self.known, self.closes, self.volumes, self.quote = purse, path, known, closes, volumes, quote
        self.clock, self.advisers, self.headlines, self.names = clock, advisers, headlines, names
        self.study: Mapping[str, Choice] = BY_SECTION if choices is None else choices
        self.lock, self._meeting = threading.RLock(), threading.Lock()       # une réunion dure : seules ses écritures prennent `lock`
        self.busy = ""                                           # ce que fait l'équipe en ce moment, pour la page
        self._empty()
        self.reread()

    # ---------- La mémoire ----------

    def _empty(self) -> None:
        self.on, self.sections = False, list(SECTIONS)
        self.bets: Dict[int, es.Bet] = {}
        self.notes = en.Notebook()
        self.results: List[Dict[str, Any]] = []
        self.meetings: List[Dict[str, Any]] = []
        self.judged: Dict[str, str] = {}
        self.since = ""                                          # premier jour de cette bourse
        self.met, self.tried = "", 0.0
        self.rivals: List[Dict[str, Any]] = []

    def reread(self) -> None:
        raw = (autonomy.read_to_rewrite if self.purse.held else autonomy.read_json)(self.path) if self.path else {}
        if not raw:
            return
        self.on = raw.get("on") is True
        self.sections = [s for s in raw.get("sections") or [] if s in SECTIONS] or list(SECTIONS)
        self.bets = {int(b["id"]): es.Bet.of(b) for b in raw.get("bets") or []}
        self.notes = en.Notebook(raw.get("calls") or [])
        self.results, self.meetings, self.rivals = (list(raw.get(k) or []) for k in ("results", "meetings", "rivals"))
        self.judged = {str(k): str(v) for k, v in (raw.get("judged") or {}).items()}
        self.since, self.met = str(raw.get("since") or ""), str(raw.get("met") or "")

    def save(self) -> None:
        if self.path and self.purse.held:
            autonomy.write_json(self.path, {
                "version": 1, "on": self.on, "sections": self.sections, "since": self.since, "met": self.met, "judged": self.judged,
                "bets": [b.plain() for b in self.bets.values()], "calls": self.notes.plain(), "results": self.results[-RESULTS:],
                "meetings": self.meetings[-KEPT:], "rivals": self.rivals[-RESULTS:]})

    # ---------- Vos décisions ----------

    def switch(self, on: bool) -> None:
        """Met l'équipe en service, ou en pause : ses positions gardent alors
        leur stop catastrophe, et plus rien ne se décide."""
        with self.lock:
            self.on, self.tried = on, 0.0
            self.save()

    def choose(self, wanted: Any) -> None:
        picked = [s for s in SECTIONS if s in (wanted if isinstance(wanted, list) else [])]
        if not picked:
            raise ValueError("Gardez au moins une section.")
        with self._between(), self.lock:
            self.sections = picked
            self.save()

    def restart(self, capital: float) -> None:
        """Une nouvelle bourse ; l'ancienne est archivée. Les avis notés restent :
        ce que l'équipe a appris de ses conseillers ne s'efface pas."""
        with self._between(), self.lock:
            self.purse.restart(capital, self._prices(self.known()))
            on, sections, notes = self.on, self.sections, self.notes
            self._empty()
            self.on, self.sections, self.notes = on, sections, notes
            self.save()

    @contextlib.contextmanager
    def _between(self) -> Iterator[None]:
        """Entre deux réunions : jamais pendant que des ordres se décident."""
        if not self._meeting.acquire(timeout=WAIT):
            raise ValueError("L'équipe est en réunion : réessayez dans quelques minutes.")
        try:
            yield
        finally:
            self._meeting.release()

    # ---------- Quand se réunir ----------

    def choice(self, section: str) -> Choice:
        return self.study.get(section) or Choice(section, OUT)

    def due(self) -> bool:
        """Une réunion par jour, une fois les clôtures de la veille arrivées."""
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        if not self.on or self.met == now.date().isoformat() or (now.hour, now.minute) < AFTER:
            return False
        if self.clock() - self.tried < RETRY_MIN * 60:
            return False
        self.tried = self.clock()
        s = self.closes(BITCOIN).dropna()
        fresh = len(s) > 0 and s.index[-1].date() >= now.date() - timedelta(days=1)
        return fresh or now.hour * 60 + now.minute >= AFTER[0] * 60 + AFTER[1] + PATIENCE_H * 60

    # ---------- La réunion ----------

    def meet(self) -> Dict[str, Any]:
        """La réunion du jour, et son compte rendu."""
        with self._between():
            try:
                return self._meet()
            finally:
                self.busy = ""

    def _meet(self) -> Dict[str, Any]:
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        self.settle()
        known, day = self.known(), now.date().isoformat()
        worth = self.purse.book.value(self._prices(known))
        active = [s for s in self.sections if self.choice(s).active]
        minutes: Dict[str, Any] = {"at": self.clock(), "day": day, "worth": worth, "sections": [], "sold": [], "ideas": [], "frozen": self._frozen(worth)}
        self.since = self.since or day
        ideas: List[es.Idea] = []
        rivals: Dict[str, Dict[str, float]] = {}
        for s in self.sections:
            self.busy = "specialiste:" + s
            row, found = self._section(s, known, worth / max(1, len(active)), now, minutes["sold"], rivals)
            minutes["sections"].append(row)
            ideas += found
        self._compare(day, rivals)
        voices = self.notes.voices()
        for k, idea in enumerate(ideas):
            self.busy = "conseillers:" + idea.key
            opinions = self._opinions(idea, k < ASKED, known)    # hors du verrou : les IA prennent leur temps
            with self.lock:
                self.notes.add(self.judged[idea.section], idea.section, idea.key, idea.close, opinions)
                minutes["ideas"].append(self._decide(idea, opinions, voices, known, minutes["frozen"]))
        self.busy = "auditeur"
        with self.lock:
            minutes["graded"], minutes["voices"] = self.notes.grade(self.closes), voices
            self.met = day
            self.meetings.append(minutes)
            self.save()
        return minutes

    def _section(self, s: str, known: Mapping[str, Instrument], pocket: float, now: datetime, sold: List[Dict[str, Any]],
                 rivals: Dict[str, Dict[str, float]]) -> Tuple[Dict[str, Any], List[es.Idea]]:
        """Le veilleur, puis le spécialiste d'une section."""
        ch = self.choice(s)
        row: Dict[str, Any] = {"section": s, "status": ch.status, "buy": ch.buy, "leave": ch.leave, "trouble": "", "values": 0, "day": "", "ideas": 0,
                               "held": sum(b.section == s for b in self.bets.values())}
        sec = es.read(s, known, self.closes, self.volumes)
        if sec is None:
            return {**row, "trouble": "donnees"}, []
        self._rival(sec, ch, rivals)
        if not ch.active:
            return {**row, "values": len(sec.own), "day": str(sec.days[-1].date())}, []
        mine = [b for b in self.bets.values() if b.section == s]
        held = {p.id: es.Tenure(p.qty, p.cost, p.entry, p.at) for p in self.purse.book.positions if p.id in self.bets}
        j = es.judge(sec, ch, mine, held, pocket, now, self.judged.get(s, ""))
        for ident, why in j.sells.items():
            sold.append(self._sell(self.bets[ident], why, known))
        late = j.late > STALE.get(s, STALE_OTHERS)
        self.judged[s] = j.day
        watch = en.health(ch, [r["r"] for r in self.results if r["section"] == s and r["buy"] == ch.buy])
        good = [] if late or watch == en.STOPPED else j.ideas
        return {**row, "values": j.values, "day": j.day, "trouble": "vieux" if late else watch, "ideas": len(good), "sold": len(j.sells)}, good

    def _opinions(self, idea: es.Idea, ask: bool, known: Mapping[str, Instrument]) -> List[ea.Opinion]:
        out = [ea.objections(idea, self._twin(idea))]
        if ask and self.advisers is not None:
            tech = tq.BY_KEY[self.choice(idea.section).buy]
            facts = ea.facts_text(idea, self.names(idea.key), acces.SECTION_NAME[idea.section].lower(), f"{tech.name} ({tech.how})",
                                  self.judged[idea.section], self.headlines(idea.key))
            out += self.advisers(facts)
        return out

    def _twin(self, idea: es.Idea) -> str:
        """La position déjà tenue qui bouge presque comme cette valeur ("" :
        aucune) : le même pari, deux fois."""
        mine = self.closes(idea.key).dropna().iloc[-120:].pct_change()
        for b in self.bets.values():
            other = self.closes(b.key).dropna().iloc[-120:].pct_change()
            both = pd.concat([mine, other], axis=1).dropna()
            if b.key != idea.key and len(both) >= 60 and both.corr().iloc[0, 1] > 0.85:
                return b.key
        return ""

    # ---------- Le risque, puis l'ordre ----------

    def _frozen(self, worth: float) -> bool:
        """Une perte du jour de 8 % : aucun achat jusqu'à demain, comme le bot."""
        since = self.clock() - 86_400
        before = [v for t, v in self.purse.book.curve if t <= since]
        return bool(before) and worth / before[-1] - 1 <= -DAY_LOSS

    def _decide(self, idea: es.Idea, opinions: Sequence[ea.Opinion], voices: Sequence[str], known: Mapping[str, Instrument], frozen: bool) -> Dict[str, Any]:
        """Le gestionnaire du risque : la somme, ou un refus. Une voix prouvée
        qui parle contre, ou une technique surveillée, réduit de moitié."""
        ins, ch = known[idea.key], self.choice(idea.section)
        amount = idea.qty * idea.close * (1 + ins.costs.fee + ins.costs.slip)
        against = [o.by for o in opinions if o.view == ea.AGAINST and o.by in voices]
        watched = en.health(ch, [r["r"] for r in self.results if r["section"] == idea.section and r["buy"] == ch.buy]) == en.WATCH
        amount *= 0.5 if against or watched else 1.0
        row = {"key": idea.key, "section": idea.section, "close": idea.close, "stop": idea.stop, "facts": idea.facts, "amount": amount, "halved": against,
               "opinions": [o._asdict() for o in opinions], "refused": "", "id": 0}
        if ins.lot:
            amount = math.floor(amount / ins.lot) * ins.lot
        free = self.purse.book.free
        why = "pause" if not self.on else "gel" if frozen else "lot" if ins.lot and not amount else "minimum" if amount < ins.least else "especes" if min(amount, free) < ins.least else ""
        quote = None if why else self.quote(ins)
        if why or quote is None:
            return {**row, "refused": why or "cours", "least": max(ins.lot, ins.least)}
        return {**row, **self._order(idea, ins, quote, min(amount, free) if not ins.lot else amount)}

    def _order(self, idea: es.Idea, ins: Instrument, quote: Quote, amount: float) -> Dict[str, Any]:
        """L'exécutant : un ordre au marché, avec son stop catastrophe."""
        tech, known = tq.BY_KEY[self.choice(idea.section).buy], self.known()
        crash = max(idea.stop - CRASH * idea.vol, idea.stop * 0.5)
        costs: Dict[str, Costs] = {p.key: known[p.key].costs for p in self.purse.book.positions if p.key in known}
        seen, events = self.purse.place(mc.Draft("marche", amount, stop=crash, tag=tech.name[:mc.TAG_MOST]), ins, quote, self._prices(known), costs)
        if seen.refused:
            return {"refused": next(iter(seen.refused))}
        ident, asked = events[0].id, self.judged[idea.section]
        risk = amount / (idea.close * (1 + ins.costs.fee + ins.costs.slip)) * idea.unit
        self.bets[ident] = es.Bet(ident, idea.section, idea.key, tech.key, self.choice(idea.section).leave, asked, idea.stop, idea.unit, planned=risk, judged=asked)
        return {"id": ident, "amount": amount, "risk": risk, "waits": not quote.is_open(self.clock())}

    def _sell(self, b: es.Bet, why: str, known: Mapping[str, Instrument]) -> Dict[str, Any]:
        ins = known.get(b.key)
        quote = self.quote(ins) if ins is not None else None
        row = {"key": b.key, "section": b.section, "why": why, "id": b.id}
        if ins is None or quote is None:
            return {**row, "trouble": "cours"}                   # vendue à la prochaine réunion ; son stop catastrophe veille
        self.purse.leave(b.id, 1.0, ins, quote)
        return {**row, "waits": not quote.is_open(self.clock())}

    def _prices(self, known: Mapping[str, Instrument]) -> Dict[str, float]:
        out: Dict[str, float] = {}
        for p in self.purse.book.positions:
            quote = self.quote(known[p.key]) if p.key in known else None
            if quote is not None:
                out[p.key] = quote.price
        return out

    # ---------- Ce qui s'est passé depuis ----------

    def settle(self) -> None:
        """Range les paris finis : leur gain, en R, sert à juger la technique."""
        with self.lock:
            book = self.purse.book
            alive, done = {o.id for o in book.orders} | {p.id for p in book.positions}, {t.id: t for t in book.trades}
            for ident in [i for i in self.bets if i not in alive]:
                b, t = self.bets.pop(ident), done.get(ident)
                if t is not None:
                    self.results.append({"id": ident, "section": b.section, "key": b.key, "buy": b.buy, "leave": b.leave, "at": t.at, "left": t.left,
                                         "pnl": t.pnl, "r": t.pnl / b.planned if b.planned else 0.0, "why": t.why})

    # ---------- Les rivales ----------

    def _rival(self, sec: Any, ch: Choice, rivals: Dict[str, Dict[str, float]]) -> None:
        """La même poche sans l'équipe : la technique seule, puis la règle gelée
        du bot, depuis le premier jour."""
        end = str(sec.days[-1].date())
        for name, choice in (("alone", ch), ("rule", Choice(sec.name, RULE))):
            if not choice.active or end <= self.since:
                rivals.setdefault(name, {})[sec.name] = 1.0
                continue
            r = es.follow(sec, choice, self.since, end)
            rivals.setdefault(name, {})[sec.name] = float(r.value[-1] / r.value[0]) if len(r.value) else 1.0

    def _compare(self, day: str, rivals: Dict[str, Dict[str, float]]) -> None:
        """Ce que vaudrait la bourse, laissée à chacune des rivales : une part
        égale par section."""
        active = [s for s in self.sections if self.choice(s).active]
        row = {"day": day}
        for name, over in (("alone", active), ("rule", self.sections)):
            got = [rivals.get(name, {}).get(s, 1.0) for s in over]
            row[name] = round(sum(got) / len(got), 5) if got else 1.0            # type: ignore[assignment]
        self.rivals = [r for r in self.rivals if r["day"] != day] + [row]
