"""Une valeur lue sur Internet, sans faire attendre le panneau : déjà lue, elle
est rendue tout de suite, puis relue en arrière-plan ; consultée à l'instant,
elle est tenue à jour d'avance ; deux demandes en même temps n'en font qu'une.
Les lecteurs de cours (market.py, plateforme_cours.py) en héritent."""

from __future__ import annotations

import queue
import threading
import time
import weakref
from typing import Any, Callable, Dict, Optional, Set, Tuple

MAX_STALE = 600             # une valeur plus vieille n'est pas montrée sans être relue
KEEP_FRESH_SEC = 45         # valeur consultée depuis moins de 45 s : tenue à jour d'avance
WORKERS = 4                 # lectures simultanées en arrière-plan
KEPT_MOST = 400             # valeurs gardées en mémoire : au-delà, la plus ancienne s'en va

Load = Callable[[], Any]


def _worker(ref: "weakref.ref[Fresh]", tasks: "queue.Queue[Tuple[str, Load]]",
            stop: threading.Event) -> None:
    """Relit en arrière-plan les valeurs demandées ; s'arrête avec son lecteur."""
    while not stop.is_set():
        try:
            key, load = tasks.get(timeout=1.0)
        except queue.Empty:
            if ref() is None:
                return
            continue
        reader = ref()
        if reader is None:
            return
        reader._run(key, load, must=False)
        del reader


def _keeper(ref: "weakref.ref[Fresh]", stop: threading.Event) -> None:
    """Tient à jour d'avance les valeurs consultées à l'instant."""
    while not stop.wait(1.0):
        reader = ref()
        if reader is None:
            return
        reader._refresh_due()
        del reader


class Fresh:
    """Des valeurs gardées, chacune relue après sa période. `name` : le nom de
    ses fils."""

    def __init__(self, name: str, background: bool = True, clock: Callable[[], float] = time.time):
        self.name = name
        self.background = background
        self.clock = clock
        self._cache: Dict[str, Tuple[float, Any]] = {}
        self._failed: Set[str] = set()                   # dernière lecture ratée (réseau)
        self._loading: Dict[str, threading.Event] = {}   # une seule lecture par valeur à la fois
        self._used: Dict[str, Tuple[float, float, Load]] = {}
        self._lock = threading.Lock()
        self._tasks: "queue.Queue[Tuple[str, Load]]" = queue.Queue()
        self._stop = threading.Event()
        self._started = False
        self._warming = threading.local()

    def kept(self, key: str, ttl: float, load: Load,
                valid: Callable[[Any], bool] = lambda value: True) -> Tuple[Any, bool]:
        """(valeur, périmée). Fraîche : rendue. Un peu vieille : rendue tout de
        suite et relue en arrière-plan. Absente ou trop vieille : lue
        maintenant (les demandes simultanées attendent la même lecture). En
        cas de panne réseau, la dernière valeur connue est rendue et signalée
        périmée."""
        hit: Optional[Tuple[float, Any]] = None
        for _ in range(2):
            now = self.clock()
            with self._lock:
                hit = self._cache.get(key)
                if hit is not None and not valid(hit[1]):
                    hit = None
                if not getattr(self._warming, "on", False):
                    self._used[key] = (now, ttl, load)
                failed = key in self._failed
                running = self._loading.get(key)
                age = now - hit[0] if hit is not None else MAX_STALE
                if hit is not None and age < ttl:
                    return hit[1], failed
                later = hit is not None and self.background and age < MAX_STALE
                if not later and running is None:
                    self._loading[key] = threading.Event()
            if later:
                self._refresh(key, load)
                return hit[1], failed
            if running is None:
                return self._run(key, load, hit)
            running.wait(timeout=30)
        if hit is not None:
            return hit[1], True
        raise OSError("cours indisponibles")

    def _run(self, key: str, load: Load, hit: Optional[Tuple[float, Any]] = None,
             must: bool = True) -> Tuple[Any, bool]:
        """Lit la valeur et la range dans le cache (la lecture est annoncée
        dans `_loading` par celui qui l'a décidée)."""
        try:
            value = load()
        except Exception:
            with self._lock:
                self._failed.add(key)
            if hit is not None:
                return hit[1], True
            if must:
                raise
            return None, True
        else:
            with self._lock:
                self._cache[key] = (self.clock(), value)
                self._failed.discard(key)
                if len(self._cache) > KEPT_MOST:
                    del self._cache[min(self._cache, key=lambda k: self._cache[k][0])]
            return value, False
        finally:
            with self._lock:
                done = self._loading.pop(key, None)
            if done is not None:
                done.set()

    def _refresh(self, key: str, load: Load) -> None:
        """Demande une relecture en arrière-plan (rien si elle est en cours)."""
        with self._lock:
            if key in self._loading:
                return
            self._loading[key] = threading.Event()
            start = not self._started
            self._started = True
        if start:
            ref = weakref.ref(self)
            for _ in range(WORKERS):
                threading.Thread(target=_worker, args=(ref, self._tasks, self._stop),
                                 daemon=True, name=self.name).start()
            threading.Thread(target=_keeper, args=(ref, self._stop), daemon=True,
                             name=self.name + "-avance").start()
        self._tasks.put((key, load))

    def _refresh_due(self) -> None:
        """Relit d'avance les valeurs consultées à l'instant dont la période
        est écoulée : la page suivante les trouve à jour."""
        now = self.clock()
        with self._lock:
            for key in [k for k, (used, _ttl, _load) in self._used.items()
                        if now - used >= KEEP_FRESH_SEC]:
                del self._used[key]
            due = [(key, load) for key, (_used, ttl, load) in self._used.items()
                   if key in self._cache and now - self._cache[key][0] >= ttl
                   and key not in self._loading]
        for key, load in due:
            self._refresh(key, load)

    def close(self) -> None:
        """Arrête les lectures en arrière-plan."""
        self._stop.set()
