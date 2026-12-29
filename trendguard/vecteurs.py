"""La bibliothèque retrouvée par le sens (docs/ENTRAINEMENT.md).

Chaque passage est lu une fois par le réseau de DeepMind (sens.py). Ses nombres
sont gardés à côté de son texte (`data_atelier/sens/<élément>.npz`) et
disparaissent avec lui : retirer un document efface aussi ce que le réseau en
avait tiré.

    advance   lit ce qui ne l'est pas encore, quelques secondes à la fois : les
              leçons et les cours d'abord, puis vos documents, puis le reste
    near      les passages qui répondent à une question, le meilleur
              d'abord ; rien sous le seuil : « je ne sais pas » vaut mieux
              qu'un passage à côté
    status    où en est cette lecture
    Shelf     des textes déjà lus, gardés dans un fichier

Le réseau dit si un passage répond ; ce que le bot a appris (entrainement.py)
aide à choisir le meilleur (couche.ranking). Les nombres des passages, eux, ne
changent pas.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np

from . import autonomy, documents, sens

NEAR = 0.70                    # proximité à partir de laquelle un passage répond (29/12/2026 : 31 bonnes réponses sur 32 la passent,
                               # aucune de quinze questions sans rapport avec la finance)
BATCH = 4                      # textes lus ensemble : une question attend au plus la fin d'un lot
FIRST = ("lecon", "cours", "synthese", "note")         # lus d'abord : ce que le bot a compris, et ce que vous lui avez dit
LAST = ("web", "youtube", "avis_ia")                   # lus en dernier
Point = Callable[[np.ndarray], np.ndarray]             # de quoi ranger les passages devant une question (couche.ranking)
Rows = Dict[int, np.ndarray]                           # par marque de texte, ses nombres


class Row(NamedTuple):
    """Un passage de la bibliothèque : son élément et son texte."""
    entry: Dict[str, Any]
    text: str


class Corpus(NamedTuple):
    """Les passages déjà lus par le réseau."""
    source: Any                          # la bibliothèque telle qu'elle était : une autre, et tout est revu
    rows: List[Row]
    points: np.ndarray                   # un passage par ligne, de longueur 1
    left: int                            # passages pas encore lus


def mark(title: str, text: str) -> int:
    """La marque d'un texte : son titre ou lui-même change, il est relu."""
    return int.from_bytes(hashlib.blake2b(f"{title}\0{text}".encode("utf-8"), digest_size=8).digest(), "big")


class Shelf:
    """Des textes déjà lus par le réseau, gardés dans un fichier."""

    def __init__(self, path: str):
        self.path = path
        self._stamp: Any = None
        self._rows: Rows = {}

    def rows(self) -> Rows:
        """Ce qui est gardé ; relu si le fichier a changé. Abîmé ou absent :
        rien, et ces textes seront relus."""
        try:
            st = os.stat(self.path)
            stamp = (st.st_mtime_ns, st.st_size)
            if stamp != self._stamp:
                with np.load(self.path, allow_pickle=False) as f:
                    self._rows = {int(k): v for k, v in zip(f["marks"], f["points"].astype(np.float32))}
                self._stamp = stamp
        except (OSError, ValueError, KeyError):
            self._stamp, self._rows = None, {}
        return self._rows

    def keep(self, rows: Rows) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        part = f"{self.path}.{os.getpid()}.part"
        with open(part, "wb") as fh:
            np.savez(fh, marks=np.array(list(rows), dtype=np.uint64), points=np.array(list(rows.values()), dtype=np.float16))
        autonomy.replace_file(part, self.path)

    def read(self, wanted: Dict[int, str], read: Callable[[Sequence[str]], np.ndarray], more: Callable[[], bool]) -> int:
        """Lit ceux de ces textes (par marque) qui ne sont pas gardés, tant que
        `more()` est vrai, et oublie ceux qui n'y sont plus ; rend leur nombre."""
        rows = {k: v for k, v in self.rows().items() if k in wanted}
        todo, done = [k for k in wanted if k not in rows], 0
        while done < len(todo) and more():
            some = todo[done:done + BATCH]
            rows.update(zip(some, read([wanted[k] for k in some])))
            done += len(some)
        if done:
            self.keep(rows)
        return done


class Vectors:
    """Les passages d'une bibliothèque (documents.Library), en nombres. `read`
    lit des textes (sens.Reader) ; `point` : ce que le bot a appris pour les
    ranger."""

    def __init__(self, lib: Any, read: Any = None, point: Point = lambda q: q, clock: Callable[[], float] = time.monotonic):
        self.lib, self.read, self.point, self.clock = lib, read or sens.READER, point, clock
        self.lock = threading.RLock()
        self._shelves: Dict[str, Shelf] = {}
        self._corpus: Optional[Corpus] = None

    def shelf(self, eid: str) -> Shelf:
        """Les passages lus d'un élément."""
        return self._shelves.setdefault(eid, Shelf(os.path.join(self.lib.root, documents.SENSE, f"{eid}.npz")))

    # ---------- Lecture ----------

    def _held(self) -> List[Tuple[Dict[str, Any], List[str]]]:
        """Chaque élément de la bibliothèque et ses passages, dans l'ordre où
        les lire."""
        groups: Dict[str, Tuple[Dict[str, Any], List[str]]] = {}
        for entry, chunk, _words in self.lib._corpus()[0]:
            groups.setdefault(entry["id"], (entry, []))[1].append(chunk)
        rank = {k: 0 for k in FIRST} | {k: 2 for k in LAST}
        return sorted(groups.values(), key=lambda g: rank.get(str(g[0].get("kind")), 1))

    def corpus(self) -> Corpus:
        """Les passages lus, prêts à être comparés. Refait seulement quand la
        bibliothèque ou une lecture l'a changé."""
        with self.lock:
            source = self.lib._corpus()
            if self._corpus is not None and self._corpus.source is source:
                return self._corpus
            rows, points, left = [], [], 0
            for entry, chunks in self._held():
                known = self.shelf(entry["id"]).rows()
                for chunk in chunks:
                    v = known.get(mark(str(entry.get("name") or ""), chunk))
                    if v is None:
                        left += 1
                    else:
                        rows.append(Row(entry, chunk))
                        points.append(v)
            self._corpus = Corpus(source, rows, np.array(points, dtype=np.float32).reshape(len(points), sens.DIM), left)
            return self._corpus

    def advance(self, seconds: float, leave: Callable[[], bool] = lambda: False) -> int:
        """Lit des passages pendant `seconds` secondes environ, ou jusqu'à ce
        que `leave()` soit vrai (une question arrive) ; rend leur nombre."""
        end, done = self.clock() + seconds, 0

        def more() -> bool:
            return self.clock() < end and not leave()
        for entry, chunks in self._held():
            title = str(entry.get("name") or "")
            read = self.shelf(entry["id"]).read({mark(title, c): sens.passage(title, c) for c in chunks}, self.read, more)
            if read:
                done += read
                with self.lock:
                    self._corpus = None
            if not more():
                break
        return done

    # ---------- Recherche ----------

    def weigh(self, question: str, points: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        """Devant une question, chaque texte (`points`, en nombres) : sa
        proximité (0 à 1), et sa note, la plus haute au meilleur."""
        q = self.read([sens.question(question)])
        return points @ q[0], points @ self.point(q)[0]

    def near(self, question: str, k: int = 4, kinds: Optional[Sequence[str]] = None, floor: float = NEAR) -> List[Dict[str, Any]]:
        """Les passages qui répondent à la question, le meilleur d'abord, comme
        `Library.search` les rend ; `score` : leur proximité (0 à 1), `floor` ou
        plus. [] : aucun, ou le réseau n'est pas prêt."""
        if not question.strip() or self.read.why():
            return []
        held = self.corpus()
        if not held.rows:
            return []
        score, note = self.weigh(question, held.points)
        out: List[Dict[str, Any]] = []
        seen = set()
        for i in np.argsort(-note, kind="stable"):
            if len(out) >= k:
                break
            entry, text = held.rows[i]
            if score[i] < floor or (kinds and entry.get("kind") not in kinds) or (entry["id"], text[:80]) in seen:
                continue
            seen.add((entry["id"], text[:80]))
            out.append({"id": entry["id"], "name": entry.get("name", ""), "kind": entry.get("kind", ""), "text": text,
                        "score": round(float(min(1.0, score[i])), 3), "sense": True})
        return out

    def status(self) -> Dict[str, Any]:
        """Où en est la lecture : passages lus, et à lire."""
        why = self.read.missing()
        held = None if why else self.corpus()
        return {"missing": why, "read": len(held.rows) if held else 0, "left": held.left if held else 0}
