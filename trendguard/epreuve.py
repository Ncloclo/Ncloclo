"""De quoi le bot s'entraîne, et comment il se juge (docs/ENTRAINEMENT.md).

    questions   les questions d'entraînement que permettent ses cours : les
                siennes, et celles du modèle local
    courses_only la même matière, sans les questions du modèle local
    lesson      la leçon tirée de certains sujets (couche.fit)
    judge       les notes du réseau de DeepMind seul, puis avec une couche
                entraînée, en cinq parts, sujet par sujet : chaque question est
                posée à une couche qui n'a jamais vu son sujet
    better      la règle qui garde une couche, ou s'en passe

Une phrase dont la source ne permet pas que l'on s'entraîne dessus
(exercices.ALLOWED) n'entre dans aucune leçon ; elle reste à retrouver pendant
le jugement, comme dans la vraie bibliothèque.

Une troisième sorte de question, essayée le 29/12/2026, n'a pas été gardée :
une phrase dont le nom du sujet est caché doit retrouver les autres phrases de
ce sujet. Elle faisait perdre trois à huit questions de débutant sur trente, à
chacun des six tirages essayés.
"""

from __future__ import annotations

import hashlib
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, NamedTuple, Sequence, Set, Tuple

import numpy as np

from . import couche
from .couche import Layer, Lesson
from .exercices import Phrase
from .vecteurs import Point

FOLDS = 5                      # parts du jugement


class Asked(NamedTuple):
    """Une question d'entraînement. `right` : les phrases qui y répondent (leur
    rang) ; `unsure` : celles du même sujet dont on ignore si elles y répondent,
    et qui ne comptent donc ni pour ni contre elle."""
    text: str
    key: str
    right: Tuple[int, ...]
    unsure: Tuple[int, ...]
    source: str                 # « cours » ou « exercice »


class Marks(NamedTuple):
    """Trois notes, en (bonnes réponses, questions)."""
    beginner: Tuple[int, int]   # questions de débutant (banc_sens.py) : le bon sujet en tête
    course: Tuple[int, int]     # questions des cours : une phrase juste en tête
    exam: Tuple[int, int]       # phrases d'examen : le bon sujet parmi quatre

    @property
    def right(self) -> int:
        return self.beginner[0] + self.course[0] + self.exam[0]


class Trial(NamedTuple):
    """Une question du jugement, en nombres : son sujet (ou ses sujets), et les
    phrases justes, ou les sujets proposés."""
    point: np.ndarray
    keys: FrozenSet[str]
    right: Tuple[int, ...] = ()
    choices: Tuple[str, ...] = ()


class Material(NamedTuple):
    """De quoi s'entraîner et se juger."""
    phrases: List[Phrase]
    points: np.ndarray          # les phrases, en nombres
    keys: np.ndarray            # leur sujet
    asked: List[Asked]
    questions: np.ndarray       # les questions d'entraînement, en nombres
    beginner: List[Trial]
    exam: List[Trial]


# ══════════════════════════════════════════════════════════════════════
# De quoi s'entraîner
# ══════════════════════════════════════════════════════════════════════

def questions(phrases: Sequence[Phrase], pages: Mapping[str, Mapping[str, Any]]) -> List[Asked]:
    """Les questions d'entraînement que permettent ces phrases : celles des
    cours, et celles du modèle local (`pages` : le cahier d'exercices). Une
    phrase dont la source ne le permet pas (`free`) n'y entre jamais."""
    mine: Dict[str, List[int]] = {}
    for i, p in enumerate(phrases):
        if p.free:
            mine.setdefault(p.key, []).append(i)
    out: List[Asked] = []
    for key, rows in mine.items():
        by_ask: Dict[str, List[int]] = {}
        for i in rows:
            for a in phrases[i].asks:
                by_ask.setdefault(a, []).append(i)
        out += [Asked(a, key, tuple(right), (), "cours") for a, right in by_ask.items()]
        for i in rows:
            others = tuple(j for j in rows if j != i)
            page = pages.get(str(phrases[i].mark)) or {}
            out += [Asked(q, key, (i,), others, "exercice") for q in page.get("q") or []]
    return out


def courses_only(m: Material) -> Material:
    """La même matière, sans les questions du modèle local."""
    kept = [k for k, a in enumerate(m.asked) if a.source == "cours"]
    return m._replace(asked=[m.asked[k] for k in kept], questions=m.questions[kept])


def lesson(m: Material, seen: Set[str]) -> Lesson:
    """La leçon tirée des seuls sujets de `seen`."""
    here = np.array([p.free and p.key in seen for p in m.phrases], dtype=bool)
    which = [k for k, a in enumerate(m.asked) if a.key in seen]
    right, against = np.zeros((2, len(which), len(m.phrases)), dtype=bool)
    against[:] = here
    for row, k in enumerate(which):
        right[row, list(m.asked[k].right)] = True
        against[row, list(m.asked[k].unsure)] = False
    return Lesson(m.questions[which], m.points, right, against)


# ══════════════════════════════════════════════════════════════════════
# Juger
# ══════════════════════════════════════════════════════════════════════

def folds(m: Material) -> Dict[str, int]:
    """La part de chaque sujet. Deux sujets qui répondent à la même question de
    débutant vont ensemble : la couche notée n'en a vu aucun."""
    head = {k: k for k in set(m.keys)}

    def first(k: str) -> str:
        while head[k] != k:
            k = head[k]
        return k
    for t in m.beginner:
        one, *others = sorted(t.keys)
        for k in others:
            head[first(k)] = first(one)
    return {k: hashlib.blake2b(first(k).encode("utf-8"), digest_size=2).digest()[0] % FOLDS for k in head}


def _score(m: Material, move: Point, mine: Callable[[FrozenSet[str]], bool]) -> Marks:
    """Les notes de ce qui range les phrases (`move`) sur les questions dont le
    sujet est de cette part."""
    def near(trials: Sequence[Trial]) -> np.ndarray:
        return move(np.array([t.point for t in trials])) @ m.points.T
    beginner = [t for t in m.beginner if mine(t.keys)]
    course = [Trial(q, frozenset({a.key}), a.right) for a, q in zip(m.asked, m.questions)
              if a.source == "cours" and mine(frozenset({a.key}))]
    exam = [t for t in m.exam if mine(t.keys)]
    good = [0, 0, 0]
    if beginner:
        good[0] = sum(str(m.keys[i]) in t.keys for t, i in zip(beginner, near(beginner).argmax(axis=1)))
    if course:
        good[1] = sum(int(i) in t.right for t, i in zip(course, near(course).argmax(axis=1)))
    for t, row in zip(exam, near(exam) if exam else ()):
        best = max(t.choices, key=lambda k: float(row[m.keys == k].max(initial=-np.inf)))
        good[2] += best in t.keys
    return Marks((good[0], len(beginner)), (good[1], len(course)), (good[2], len(exam)))


def _sum(parts: Sequence[Marks]) -> Marks:
    totals = [(sum(p[k][0] for p in parts), sum(p[k][1] for p in parts)) for k in range(3)]
    return Marks(*totals)


def judge(m: Material, fit: Callable[[Lesson], Layer] = couche.fit) -> Tuple[Marks, Marks]:
    """(le réseau de DeepMind seul, avec une couche entraînée), notés sur les
    mêmes questions. Chaque question est posée à une couche qui n'a jamais vu
    son sujet."""
    part = folds(m)
    before, after = [], []
    for f in range(FOLDS):
        def mine(keys: FrozenSet[str], f: int = f) -> bool:
            return all(part.get(k) == f for k in keys)
        layer = fit(lesson(m, {k for k, p in part.items() if p != f}))
        before.append(_score(m, lambda q: q, mine))
        after.append(_score(m, lambda q, layer=layer: couche.ranking(q, layer), mine))
    return _sum(before), _sum(after)


def better(before: Marks, after: Marks) -> bool:
    """La règle, écrite avant toute mesure : jamais moins bien pour une question
    de débutant, et mieux au total."""
    return after.beginner[0] >= before.beginner[0] and after.right > before.right
