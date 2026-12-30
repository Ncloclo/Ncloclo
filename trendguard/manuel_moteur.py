"""
Le moteur des ordres fictifs du trading manuel (docs/TRADING_MANUEL.md) : ce que
le marché fait d'un ordre, bougie après bougie. Ni réseau, ni fichier, ni
horloge : des ordres, des positions et des cours entrent, ce qui s'est passé en
sort. Aucun ordre réel ne part d'ici.

Un ordre d'achat exécuté devient une position, vendue par son stop, son stop
suiveur, son objectif, ou par vous. Achat seulement et sans levier, comme au
comptant.

Quand une bougie ne dit pas ce qui est arrivé d'abord, le pire est retenu :

  - le stop et l'objectif sont touchés dans la même bougie : c'est le stop ;
  - le cours ouvre au-delà du stop : la vente se fait à l'ouverture, plus bas que
    le stop demandé ;
  - un achat à cours limité n'est exécuté que si le cours passe SOUS la limite :
    la toucher ne suffit pas ;
  - le stop suiveur remonte à la fin de chaque bougie, jamais pendant ;
  - une bougie commencée avant l'ordre, ou avant votre dernier changement, ne
    compte que par sa clôture : le reste a pu avoir lieu avant.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Type, TypeVar

# Un ordre d'achat : au marché, quand le cours redescend, quand il dépasse un
# niveau, ou quand il le dépasse sans vouloir payer plus qu'une limite.
KINDS = ("marche", "limite", "stop", "stop_limite")
LOG_KEPT = 400                       # lignes du journal gardées


class Bar(NamedTuple):
    """Une bougie fermée, de `t` à `end` ; ou le cours du moment (`tick`)."""
    t: float
    end: float
    open: float
    high: float
    low: float
    close: float


class Costs(NamedTuple):
    """Ce que coûte un ordre, par côté : frais, et glissement du cours."""
    fee: float
    slip: float


def tick(t: float, price: float) -> Bar:
    """Le cours du moment : une bougie qui n'a pas duré."""
    return Bar(t, t, price, price, price, price)


@dataclass
class Order:
    """Un achat en attente. `amount` : la somme engagée, frais compris. `limit` :
    le cours maximal ; `trigger` : le cours qui le déclenche. `stop`, `target`,
    `trail` : ce qui vendra la position. `since` : l'heure des cours depuis
    laquelle ces conditions valent."""
    id: int
    key: str
    kind: str
    amount: float
    at: float
    since: float
    limit: Optional[float] = None
    trigger: Optional[float] = None
    stop: Optional[float] = None
    target: Optional[float] = None
    trail: Optional[float] = None    # part du cours : 0,05 suit à 5 % du plus haut
    until: Optional[float] = None    # au-delà, l'ordre est retiré ; None : tant que vous ne l'annulez pas
    seen: float = 0.0                # fin de la dernière bougie déjà lue
    armed: bool = False              # stop-limite : le cours l'a déclenché, il attend sa limite
    group: int = 0                   # ordres liés : le premier exécuté retire les autres
    rule: str = ""                   # ce que la règle du bot disait de cette valeur ce jour-là (catalogue.buying)
    tag: str = ""
    note: str = ""


@dataclass
class Position:
    """Un achat exécuté. `cost` : ce qu'il a coûté, frais compris ; `risk` : ce
    que son premier stop faisait perdre (None : aucun stop) ; `back` : ce que les
    ventes partielles ont déjà rendu."""
    id: int
    key: str
    kind: str
    qty: float
    entry: float
    cost: float
    at: float
    since: float
    stop: Optional[float] = None
    target: Optional[float] = None
    trail: Optional[float] = None
    peak: float = 0.0
    risk: Optional[float] = None
    first_stop: Optional[float] = None
    bought: float = 0.0              # quantité achetée au départ
    back: float = 0.0
    fees: float = 0.0
    seen: float = 0.0
    leaving: float = 0.0             # part à vendre dès que possible : votre demande, marché fermé
    low: float = 0.0                 # le plus bas et le plus haut depuis l'achat
    high: float = 0.0
    last: float = 0.0                # dernier cours lu : ce qu'elle vaut tant que le suivant n'arrive pas
    exits: List[Dict[str, Any]] = field(default_factory=list)
    rule: str = ""
    tag: str = ""
    note: str = ""


@dataclass
class Trade:
    """Une position entièrement vendue. `r` : le gain compté en risques de départ
    (None : elle n'avait pas de stop)."""
    id: int
    key: str
    kind: str
    qty: float
    entry: float
    exit: float
    cost: float
    pnl: float
    at: float
    left: float
    why: str
    fees: float
    r: Optional[float] = None
    risk: Optional[float] = None
    first_stop: Optional[float] = None
    low: float = 0.0
    high: float = 0.0
    parts: int = 1
    rule: str = ""
    tag: str = ""
    note: str = ""


class Event(NamedTuple):
    """Ce qui vient de se passer : « ordre », « achat », « vente »,
    « allegement », « expire », « annule », « change »."""
    at: float
    what: str
    key: str
    id: int
    price: Optional[float] = None
    pnl: Optional[float] = None
    why: str = ""


T = TypeVar("T")


def _read(kind: Type[T], raw: Mapping[str, Any]) -> T:
    """Une ligne gardée sur le disque ; un champ d'une autre version est ignoré."""
    names = {f.name for f in fields(kind)}                               # type: ignore[arg-type]
    return kind(**{k: v for k, v in raw.items() if k in names})


@dataclass
class Book:
    """La bourse fictive : ses espèces, ses ordres, ses positions, ses trades."""
    capital: float
    cash: float
    since: float
    orders: List[Order] = field(default_factory=list)
    positions: List[Position] = field(default_factory=list)
    trades: List[Trade] = field(default_factory=list)
    log: List[Event] = field(default_factory=list)
    curve: List[Tuple[float, float]] = field(default_factory=list)       # (heure, valeur)
    count: int = 0
    base: Optional[float] = None     # le bitcoin au départ : ce qu'il aurait fait sans vous

    @property
    def free(self) -> float:
        """Les espèces libres : celles que n'attend aucun ordre."""
        return self.cash - sum(o.amount for o in self.orders)

    def next_id(self) -> int:
        self.count += 1
        return self.count

    def value(self, prices: Mapping[str, float]) -> float:
        """Ce que vaut la bourse : ses espèces, et ses positions au cours du
        moment (au dernier lu pour celles dont le cours manque)."""
        return self.cash + sum(p.qty * prices.get(p.key, p.last or p.entry) for p in self.positions)

    def as_json(self) -> Dict[str, Any]:
        return {**asdict(self), "log": [list(e) for e in self.log[-LOG_KEPT:]]}

    @classmethod
    def from_json(cls, raw: Mapping[str, Any]) -> "Book":
        """Lève KeyError, TypeError ou ValueError si le fichier est illisible."""
        return cls(float(raw["capital"]), float(raw["cash"]), float(raw["since"]),
                   [_read(Order, o) for o in raw.get("orders") or []], [_read(Position, p) for p in raw.get("positions") or []],
                   [_read(Trade, t) for t in raw.get("trades") or []], [Event(*e) for e in raw.get("log") or []],
                   [(float(t), float(v)) for t, v in raw.get("curve") or []], int(raw.get("count") or 0), raw.get("base"))


# ══════════════════════════════════════════════════════════════════════
# Un stop, un achat, une vente
# ══════════════════════════════════════════════════════════════════════

def stop_of(p: Position) -> Tuple[Optional[float], str]:
    """Le stop en vigueur et sa nature : le vôtre, ou le suiveur s'il est plus
    haut."""
    trailing = p.peak * (1 - p.trail) if p.trail else None
    if trailing is not None and (p.stop is None or trailing > p.stop):
        return trailing, "suiveur"
    return p.stop, "stop"


def net(price: float, costs: Costs) -> float:
    """Ce que rend une unité vendue à ce cours, frais et glissement déduits."""
    return price * (1 - costs.slip) * (1 - costs.fee)


def loss_per_unit(price: float, stop: float, costs: Costs) -> float:
    """Ce que perd une unité achetée à `price` et vendue à son stop, frais et
    glissement compris."""
    return price * (1 + costs.fee) - net(stop, costs)


def even(price: float, costs: Costs) -> float:
    """Le cours de vente au stop qui rend juste ce que l'achat a coûté."""
    return price * (1 + costs.fee) / net(1.0, costs)


def _unseen(bar: Bar, since: float, seen: float) -> Optional[Bar]:
    """Ce qu'une condition posée à `since`, déjà confrontée aux bougies jusqu'à
    `seen`, doit lire de cette bougie : tout, sa clôture seulement, ou rien."""
    if bar.t >= max(since, seen):
        return bar
    return tick(bar.end, bar.close) if bar.end > max(since, seen) else None


def _bought_at(o: Order, bar: Bar, costs: Costs) -> Optional[Tuple[float, str]]:
    """Le cours payé si cette bougie exécute l'ordre, glissement compris, et
    comment il y est venu : dès l'« ouverture », en « baisse » (limite) ou en
    « hausse » (dépassement)."""
    worse = 1 + costs.slip
    if o.kind == "marche":
        return bar.open * worse, "ouverture"
    if o.limit is not None and (o.kind == "limite" or o.armed):
        if bar.open <= o.limit:
            return min(bar.open * worse, o.limit), "ouverture"
        return (o.limit, "baisse") if bar.low < o.limit else None
    level = o.trigger or 0.0
    opened = bar.open >= level
    if not opened and bar.high < level:
        return None
    hit, how = (bar.open, "ouverture") if opened else (level, "hausse")
    if o.kind == "stop" or o.limit is None:
        return hit * worse, how
    o.armed = True
    if hit <= o.limit:
        return min(hit * worse, o.limit), how
    return (o.limit, "baisse") if opened and bar.low < o.limit else None      # ouvert au-dessus de la limite, puis redescendu


def _refusal(o: Order, price: float) -> str:
    """Pourquoi un ordre ne s'exécute plus à ce cours ("" : il s'exécute)."""
    if o.stop is not None and price <= o.stop:
        return "sous_stop"
    if o.target is not None and price >= o.target:
        return "sur_objectif"
    return ""


def _rest(bar: Bar, price: float, how: str) -> Bar:
    """Ce qui a pu suivre l'achat dans la même bougie. Dès l'ouverture : tout.
    En hausse, le plus bas a pu venir avant lui ; en baisse, le plus haut : seule
    la clôture est alors sûre."""
    low, high = bar.close if how == "hausse" else bar.low, bar.close if how == "baisse" else bar.high
    return Bar(bar.t, bar.end, price, max(price, high), min(price, low), bar.close)


def _buy(book: Book, o: Order, price: float, at: float, costs: Costs) -> Position:
    """L'ordre exécuté : ses espèces deviennent une position."""
    qty = o.amount / (price * (1 + costs.fee))
    p = Position(o.id, o.key, o.kind, qty, price, o.amount, at, at, o.stop, o.target, o.trail, price, bought=qty,
                 fees=qty * price * costs.fee, seen=at, low=price, high=price, last=price, rule=o.rule, tag=o.tag, note=o.note)
    level, _kind = stop_of(p)
    p.first_stop = level
    p.risk = None if level is None else qty * loss_per_unit(price, level, costs)
    book.cash -= o.amount
    book.positions.append(p)
    book.log.append(Event(at, "achat", o.key, o.id, price))
    return p


def _sold_at(p: Position, bar: Bar) -> Optional[Tuple[float, str]]:
    """Le cours et la raison de la vente si cette bougie la déclenche."""
    if p.leaving:
        return bar.open, "manuel"
    stop, kind = stop_of(p)
    if stop is not None and bar.open <= stop:
        return bar.open, kind
    if p.target is not None and bar.open >= p.target:
        return bar.open, "objectif"
    if stop is not None and bar.low <= stop:
        return stop, kind
    if p.target is not None and bar.high > p.target:
        return p.target, "objectif"
    return None


def _sell(book: Book, p: Position, price: float, why: str, at: float, costs: Costs) -> None:
    """Vend la position, ou la part demandée (`leaving`). Un objectif est un
    ordre à cours limité : pas de glissement."""
    share = p.leaving if 0 < p.leaving < 1 else 1.0
    got_at = price if why == "objectif" else price * (1 - costs.slip)
    qty = p.qty if share == 1.0 else p.qty * share
    fee = qty * got_at * costs.fee
    got = qty * got_at - fee
    book.cash += got
    p.back += got
    p.fees += fee
    p.exits.append({"at": at, "qty": qty, "price": got_at, "got": got, "why": why})
    p.leaving = 0.0
    if share < 1.0:
        p.qty -= qty
        book.log.append(Event(at, "allegement", p.key, p.id, got_at, got - p.cost * qty / p.bought, why))
        return
    book.positions.remove(p)
    pnl, mean = p.back - p.cost, sum(e["qty"] * e["price"] for e in p.exits) / p.bought
    book.trades.append(Trade(p.id, p.key, p.kind, p.bought, p.entry, mean, p.cost, pnl, p.at, at, why, p.fees,
                             pnl / p.risk if p.risk and p.risk > 0 else None, p.risk, p.first_stop, p.low, p.high, len(p.exits),
                             p.rule, p.tag, p.note))
    p.qty = 0.0
    book.log.append(Event(at, "vente", p.key, p.id, got_at, pnl, why))


def _hold(p: Position, bar: Bar) -> None:
    """La bougie est passée : extrêmes de la position, et plus haut que suit le
    stop. Le cours du moment ne le remonte pas : la bougie en cours, une fois
    fermée, le confronterait à un plus bas d'avant ce plus haut."""
    p.low, p.high, p.last = min(p.low, bar.low), max(p.high, bar.high), bar.close
    if bar.end > bar.t:
        p.peak, p.seen = max(p.peak, bar.high), bar.end


# ══════════════════════════════════════════════════════════════════════
# Le marché avance
# ══════════════════════════════════════════════════════════════════════

def _positions(book: Book, key: str, bar: Bar, costs: Costs) -> None:
    for p in [p for p in book.positions if p.key == key]:
        read = _unseen(bar, p.since, p.seen)
        if read is None:
            continue
        for _part in range(2):                                           # une part vendue à l'ouverture, le reste vit la suite
            out = _sold_at(p, read) if p.qty > 0 else None
            if out is not None:
                _sell(book, p, *out, at=read.end, costs=costs)
        if p.qty > 0:
            _hold(p, read)


def _unlink(book: Book, done: Order, at: float) -> None:
    """Les ordres liés à celui-ci sont retirés : un seul devait s'exécuter."""
    for o in [o for o in book.orders if done.group and o.group == done.group]:
        book.orders.remove(o)
        book.log.append(Event(at, "annule", o.key, o.id, why="lie"))


def _orders(book: Book, key: str, bar: Bar, costs: Costs) -> None:
    for o in [o for o in book.orders if o.key == key]:
        if o not in book.orders:                                         # retiré par l'ordre lié, exécuté juste avant
            continue
        if o.until is not None and bar.t >= o.until:
            book.orders.remove(o)
            book.log.append(Event(o.until, "expire", o.key, o.id))
            continue
        read = _unseen(bar, o.since, o.seen)
        if read is None:
            continue
        paid = _bought_at(o, read, costs)
        if bar.end > bar.t:
            o.seen = bar.end
        if paid is None:
            continue
        price = paid[0]
        book.orders.remove(o)
        refused = _refusal(o, price)
        if refused:
            book.log.append(Event(read.end, "annule", o.key, o.id, price, why=refused))
            continue
        _unlink(book, o, read.end)
        p, rest = _buy(book, o, price, read.end, costs), _rest(read, *paid)
        out = _sold_at(p, rest)
        if out is None:
            p.low, p.high, p.last = rest.low, rest.high, rest.close
        else:
            _sell(book, p, *out, at=read.end, costs=costs)


def feed(book: Book, key: str, bars: Sequence[Bar], costs: Costs) -> List[Event]:
    """Le marché de cette valeur avance de ces bougies, dans l'ordre. Rend ce qui
    s'est passé. Une bougie déjà lue ne change rien."""
    before = len(book.log)
    for bar in bars:
        _positions(book, key, bar, costs)                                # d'abord ce qui était déjà tenu
        _orders(book, key, bar, costs)
    return book.log[before:]
