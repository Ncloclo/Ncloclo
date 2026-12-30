"""
Vos repères de la plateforme de trading (docs/TRADING_MANUEL.md) : alertes de
cours, listes de valeurs et dessins posés sur un graphique. Rien d'autre qu'un
fichier à côté de la bourse fictive, écrit par le programme qui la tient.

Une alerte ne passe aucun ordre : elle prévient. Deux familles :

  - à tout moment : le cours passe au-dessus ou en dessous d'un niveau, ou la
    valeur gagne ou perd tant depuis la dernière clôture. Les bougies manquées
    (PC éteint) sont relues, comme pour un ordre ;
  - à la clôture du jour, comme la règle du bot : RSI, moyenne, plus haut ou plus
    bas de plusieurs séances. Jugée une seule fois par séance terminée.

Une alerte sert une fois, ou se réarme dès que sa condition n'est plus vraie.
"""

from __future__ import annotations

import math
import threading
import time
from dataclasses import asdict, dataclass, fields
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

from . import autonomy
from .bougies import Close
from .manuel_controle import number
from .manuel_moteur import Bar
from .texte import fr_plain

EXT = ".manuel-reperes.json"
MOVING = ("au_dessus", "en_dessous", "hausse", "baisse")                 # jugées à tout moment
DAILY = ("rsi_haut", "rsi_bas", "moyenne_haut", "moyenne_bas", "plus_haut", "plus_bas")     # … à la clôture du jour
UPWARD = ("au_dessus", "hausse", "rsi_haut", "moyenne_haut", "plus_haut")
RSI_N = 14
SPANS = {"rsi_haut": (1, 99), "rsi_bas": (1, 99), "moyenne_haut": (5, 250), "moyenne_bas": (5, 250), "plus_haut": (5, 250),
         "plus_bas": (5, 250), "hausse": (0.1, 100), "baisse": (0.1, 100)}           # ce que vaut un niveau, par nature d'alerte
ALERTS_MOST, FIRED_KEPT = 100, 60
QUIET = 3_600                                                            # une alerte qui se réarme ne sonne pas deux fois dans l'heure
SAVE_EVERY = 300
LISTS_MOST, IN_LIST = 20, 200
DRAWN_MOST, DRAWN_ALL = 60, 600                                          # dessins par valeur, et en tout
TEXT_MOST, NAME_MOST = 160, 40
TOOLS = {"horizontale": 1, "verticale": 1, "texte": 1, "tendance": 2, "rayon": 2, "rectangle": 2, "fibonacci": 2, "canal": 3}     # points
COLORS = ("accent", "up", "down", "gold", "violet", "grey")


@dataclass
class Alert:
    """Une alerte en veille. `level` : un cours, un pourcentage, un RSI ou un
    nombre de séances, selon sa nature."""
    id: int
    key: str
    kind: str
    level: float
    at: float
    since: float                     # l'heure des cours depuis laquelle elle veille
    again: bool = False              # se réarme
    send: bool = False               # un message part aussi sur vos canaux d'alerte
    text: str = ""
    armed: bool = True               # faux : sa condition est encore vraie, elle ne sonnera qu'après être redevenue fausse
    day: float = 0.0                 # le jour de la dernière clôture jugée
    rung: float = 0.0                # quand elle a sonné pour la dernière fois


class Fired(NamedTuple):
    """Une alerte qui a sonné."""
    at: float
    key: str
    kind: str
    level: float
    price: float
    text: str
    send: bool = False


# ══════════════════════════════════════════════════════════════════════
# Une condition est-elle vraie ?
# ══════════════════════════════════════════════════════════════════════

def rsi(closes: Sequence[float], n: int = RSI_N) -> Optional[float]:
    """Le RSI de Wilder, comme sur les graphiques du panneau ; None si
    l'historique est trop court."""
    if len(closes) < n + 1:
        return None
    moves = [b - a for a, b in zip(closes, closes[1:], strict=False)]
    up, down = sum(max(0.0, m) for m in moves[:n]) / n, sum(max(0.0, -m) for m in moves[:n]) / n
    for m in moves[n:]:
        up, down = (up * (n - 1) + max(0.0, m)) / n, (down * (n - 1) + max(0.0, -m)) / n
    return 100.0 if down == 0 else 100 - 100 / (1 + up / down)


def at_close(kind: str, level: float, closes: Sequence[float]) -> Optional[bool]:
    """Cette clôture (la dernière) remplit-elle la condition ? None : pas assez
    d'historique pour le dire."""
    if kind in ("rsi_haut", "rsi_bas"):
        got = rsi(closes)
        return None if got is None else got >= level if kind == "rsi_haut" else got <= level
    n = int(level)
    if len(closes) < n + 1:
        return None
    if kind in ("moyenne_haut", "moyenne_bas"):
        mean = sum(closes[-n:]) / n
        return closes[-1] > mean if kind == "moyenne_haut" else closes[-1] < mean
    before = closes[-n - 1:-1]
    return closes[-1] > max(before) if kind == "plus_haut" else closes[-1] < min(before)


def threshold(a: Alert, closes: Sequence[Close], at: float) -> Optional[float]:
    """Le cours qui fait sonner, à cette heure, une alerte à tout moment ; une
    variation se compte depuis la dernière clôture d'alors."""
    if a.kind in ("au_dessus", "en_dessous"):
        return a.level
    last = next((c.price for c in reversed(closes) if c.end <= at), None)
    return None if last is None else last * (1 + a.level / 100 if a.kind == "hausse" else 1 - a.level / 100)


def beyond(kind: str, price: float, limit: float) -> bool:
    return price >= limit if kind in UPWARD else price <= limit


def _passed(a: Alert, bars: Sequence[Bar], closes: Sequence[Close]) -> Optional[Tuple[float, float]]:
    """L'heure et le cours où cette alerte à tout moment a sonné, dans ces
    bougies. Celle qui a commencé avant l'alerte ne compte que par sa clôture."""
    rung: Optional[Tuple[float, float]] = None
    for b in bars:
        limit = threshold(a, closes, b.t)
        if limit is None or b.end <= a.since:
            continue
        up = a.kind in UPWARD
        best = b.close if b.t < a.since else b.high if up else b.low
        if a.armed and beyond(a.kind, best, limit) and b.end - a.rung >= QUIET:
            rung = rung or (b.end, max(limit, b.open) if up else min(limit, b.open))
            a.armed = not beyond(a.kind, b.close, limit)
        elif not beyond(a.kind, b.close, limit):
            a.armed = True                                               # revenue de l'autre côté
    return rung


def _closed(a: Alert, closes: Sequence[Close]) -> Optional[Tuple[float, float]]:
    """La séance où cette alerte à la clôture a sonné. Chaque séance terminée est
    jugée une seule fois, avec ce que l'on savait ce jour-là."""
    rung: Optional[Tuple[float, float]] = None
    prices = [c.price for c in closes]
    for k, c in enumerate(closes):
        if c.day <= a.day:
            continue
        true = at_close(a.kind, a.level, prices[:k + 1])
        if true and a.armed:
            rung = rung or (c.end, c.price)
        a.armed, a.day = not true, c.day
    return rung


# ══════════════════════════════════════════════════════════════════════
# Lire ce que la page envoie
# ══════════════════════════════════════════════════════════════════════

def words(v: Any, most: int) -> str:
    """Un texte court, d'une seule ligne."""
    return " ".join(str(v or "").split())[:most]


def _point(raw: Any) -> Tuple[float, float]:
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError("dessin illisible")
    t, price = float(raw[0]), float(raw[1])
    if not (math.isfinite(t) and math.isfinite(price) and 0 <= t < 1e11 and abs(price) < 1e15):
        raise ValueError("dessin illisible")
    return t, price


def drawing(raw: Any) -> Dict[str, Any]:
    """Un dessin de la page, lu ; ValueError s'il n'en est pas un."""
    tool = str((raw or {}).get("tool") or "") if isinstance(raw, dict) else ""
    points = (raw or {}).get("points") if tool else None
    if tool not in TOOLS or not isinstance(points, list) or len(points) != TOOLS[tool]:
        raise ValueError("dessin illisible")
    color = str(raw.get("color") or "")
    return {"tool": tool, "points": [list(_point(p)) for p in points], "color": color if color in COLORS else COLORS[0],
            "text": words(raw.get("text"), TEXT_MOST)}


def path_of(lock_file: str) -> str:
    """Le fichier de vos repères, à côté de la bourse fictive (manuel.path_of)."""
    beside = autonomy.sidecar(lock_file, EXT)
    return autonomy.of_mode(beside, "paper") if beside else ""


class Marks:
    """Vos repères et leur fichier. `path` vide : en mémoire (essais,
    démonstration). `mine` : ce programme a-t-il le droit d'écrire ?"""

    def __init__(self, path: str = "", clock: Callable[[], float] = time.time, mine: Callable[[], bool] = lambda: True):
        self.path, self.clock, self.mine = path, clock, mine
        self.lock = threading.RLock()
        self.alerts: List[Alert] = []
        self.fired: List[Fired] = []
        self.lists: Dict[str, List[str]] = {}
        self.drawn: Dict[str, List[Dict[str, Any]]] = {}
        self.fills = False                                               # un message aussi quand un ordre s'exécute
        self.count = 0
        self.changed, self._saved = False, 0.0
        self.reread()

    # ---------- Le fichier ----------

    def reread(self) -> None:
        raw = (autonomy.read_to_rewrite if self.mine() else autonomy.read_json)(self.path) if self.path else {}
        if not raw:
            return
        names = {f.name for f in fields(Alert)}
        with self.lock:
            try:
                alerts = [Alert(**{k: v for k, v in a.items() if k in names}) for a in raw.get("alerts") or []]
                fired = [Fired(*f) for f in raw.get("fired") or []]
                lists = {str(k): [str(x) for x in v] for k, v in (raw.get("lists") or {}).items()}
                drawn = {str(k): [drawing(d) for d in v] for k, v in (raw.get("drawn") or {}).items()}
            except (AttributeError, TypeError, ValueError):
                if self.mine():
                    autonomy.replace_file(self.path, self.path + ".abime")
                return
            self.alerts, self.fired, self.lists, self.drawn = alerts, fired, lists, drawn
            self.count, self.fills = int(raw.get("count") or 0), raw.get("fills") is True

    def save(self) -> None:
        self.changed, self._saved = False, self.clock()
        if self.path and self.mine():
            autonomy.write_json(self.path, {"version": 1, "count": self.count, "fills": self.fills, "alerts": [asdict(a) for a in self.alerts],
                                            "fired": [list(f) for f in self.fired], "lists": self.lists, "drawn": self.drawn})

    def settle(self) -> None:
        """Garde de temps en temps jusqu'où les cours ont été lus."""
        with self.lock:
            if self.changed and self.clock() - self._saved >= SAVE_EVERY:
                self.save()

    def view(self) -> Dict[str, Any]:
        with self.lock:
            return {"alerts": [asdict(a) for a in self.alerts], "fired": [f._asdict() for f in self.fired], "fills": self.fills,
                    "lists": [{"name": name, "keys": list(keys)} for name, keys in self.lists.items()]}

    def set_fills(self, wanted: bool) -> None:
        """Un message sur vos canaux quand un ordre s'exécute, ou non."""
        with self.lock:
            self.fills = wanted
            self.save()

    # ---------- Alertes ----------

    def watch(self, body: Mapping[str, Any], key: str, price: float, at: float, closes: Sequence[Close]) -> Alert:
        """Pose une alerte. `closes` : les séances terminées. Une condition déjà
        remplie sonnerait à l'instant : elle est refusée."""
        kind, level = str(body.get("kind") or ""), number(body.get("level"))
        if kind not in MOVING + DAILY or level is None:
            raise ValueError("Choisissez une condition et son niveau.")
        least, most = SPANS.get(kind, (0.0, math.inf))
        if not least <= level <= most:
            raise ValueError(f"Ce niveau va de {fr_plain(least)} à {fr_plain(most)}.")
        if kind in DAILY and not closes:
            raise ValueError("Les clôtures de cette valeur ne se lisent pas : réessayez dans un moment.")
        with self.lock:
            if len(self.alerts) >= ALERTS_MOST:
                raise ValueError(f"{ALERTS_MOST} alertes au plus : retirez-en une.")
            a = Alert(self.count + 1, key, kind, level, self.clock(), at, body.get("again") is True, body.get("send") is True,
                      words(body.get("text"), TEXT_MOST))
            limit = threshold(a, closes, at) if kind in MOVING else None
            true = at_close(kind, level, [c.price for c in closes]) if kind in DAILY else limit is not None and beyond(kind, price, limit)
            if true:
                raise ValueError("Cette condition est déjà remplie : choisissez un autre niveau.")
            a.day = closes[-1].day if closes else 0.0
            self.count = a.id
            self.alerts.append(a)
            self.save()
            return a

    def unwatch(self, ident: Any) -> None:
        """Retire une alerte ; « sonnees » efface celles qui ont déjà sonné."""
        with self.lock:
            if ident == "sonnees":
                self.fired = []
            elif not any(str(a.id) == str(ident) for a in self.alerts):
                raise ValueError("Cette alerte n'existe plus.")
            else:
                self.alerts = [a for a in self.alerts if str(a.id) != str(ident)]
            self.save()

    def moving(self) -> Dict[str, float]:
        """Les valeurs veillées à tout moment, et depuis quand leurs cours n'ont
        pas été lus."""
        with self.lock:
            out: Dict[str, float] = {}
            for a in [a for a in self.alerts if a.kind in MOVING]:
                out[a.key] = min(out.get(a.key, a.since), a.since)
            return out

    def closing(self) -> List[str]:
        """Les valeurs dont une alerte a besoin des clôtures."""
        with self.lock:
            return sorted({a.key for a in self.alerts if a.kind not in ("au_dessus", "en_dessous")})

    def advance(self, key: str, bars: Sequence[Bar], closes: Sequence[Close]) -> List[Fired]:
        """Le marché a fait ces bougies, et terminé ces séances (toutes celles
        que l'on connaît). Rend les alertes qui viennent de sonner."""
        with self.lock:
            out: List[Fired] = []
            for a in [a for a in self.alerts if a.key == key]:
                rung = _passed(a, bars, closes) if a.kind in MOVING else _closed(a, closes)
                if rung is not None:
                    out.append(Fired(rung[0], key, a.kind, a.level, rung[1], a.text, a.send))
                    a.rung = rung[0]
                    if not a.again:
                        self.alerts.remove(a)
                if bars and a.kind in MOVING:
                    a.since, self.changed = max(a.since, bars[-1].end), True
            self.fired = [*reversed(out), *self.fired][:FIRED_KEPT]
            if out:
                self.save()
            return out

    # ---------- Listes ----------

    def put_list(self, name: Any, keys: Any, was: Any = "") -> None:
        """Crée, remplace ou renomme (`was`) une liste de valeurs."""
        name, was = words(name, NAME_MOST), words(was, NAME_MOST)
        if not name or not isinstance(keys, list):
            raise ValueError("Donnez un nom à cette liste.")
        clean = list(dict.fromkeys(str(k)[:80] for k in keys))[:IN_LIST]
        with self.lock:
            if name not in self.lists and was not in self.lists and len(self.lists) >= LISTS_MOST:
                raise ValueError(f"{LISTS_MOST} listes au plus.")
            if was and was != name and name in self.lists:
                raise ValueError("Une liste porte déjà ce nom.")
            if was in self.lists and was != name:
                self.lists = {(name if k == was else k): v for k, v in self.lists.items()}
            self.lists[name] = clean
            self.save()

    def drop_list(self, name: Any) -> None:
        with self.lock:
            if self.lists.pop(words(name, NAME_MOST), None) is None:
                raise ValueError("Cette liste n'existe plus.")
            self.save()

    # ---------- Dessins ----------

    def of(self, key: str) -> List[Dict[str, Any]]:
        with self.lock:
            return [dict(d) for d in self.drawn.get(key, [])]

    def draw(self, key: str, rows: Any) -> List[Dict[str, Any]]:
        """Remplace les dessins de cette valeur par ceux-ci."""
        if not isinstance(rows, list) or len(rows) > DRAWN_MOST:
            raise ValueError(f"{DRAWN_MOST} dessins au plus par valeur.")
        clean = [drawing(r) for r in rows]
        with self.lock:
            others = sum(len(v) for k, v in self.drawn.items() if k != key)
            if clean and others + len(clean) > DRAWN_ALL:
                raise ValueError(f"{DRAWN_ALL} dessins au plus en tout.")
            self.drawn.pop(key, None)
            if clean:
                self.drawn[key] = clean
            self.save()
            return clean
