"""La couche de neurones que le bot entraîne sur ce PC (docs/ENTRAINEMENT.md).

Elle se place entre une question et la bibliothèque, après le réseau de
DeepMind (sens.py) : q devient q + (q V) Uᵀ, ramené à la longueur 1. Au départ,
elle ne change rien (U est nulle) ; l'entraînement la déplace pour qu'une
question tombe plus près des phrases qui y répondent que de toutes les autres.
Elle range les textes, à parts égales avec le réseau (`ranking`) ; lui seul dit
s'ils répondent, car l'entraînement change l'échelle des proximités : pour elle,
« Qui est le président de la France ? » s'approche plus d'un cours que deux
questions de débutant sur trois (mesuré le 29/12/2026).

    fit    l'entraînement, par descente de gradient (Adam), sur le processeur :
           la perte est celle dont EmbeddingGemma lui-même a été entraîné
           (« InfoNCE » : la bonne phrase contre toutes les autres) ; trois
           couches parties de tirages différents, dont on garde la moyenne :
           elle ne doit rien à la chance d'un tirage (29/12/2026)
    ranking      ce qui range les textes devant une question
    save, load   une couche gardée sur le disque

Le réseau de DeepMind, lui, ne change pas : ses 270 millions de nombres ne
s'entraînent pas sur ce PC. La couche en a trois cent mille, et s'entraîne en
quelques secondes. Aucun hasard caché : mêmes données, même couche.
"""

from __future__ import annotations

import os
from typing import Any, List, NamedTuple, Optional

import numpy as np

from . import autonomy
from .sens import DIM, unit

RANK = 64                      # largeur d'une couche
DRAWS = 3                      # couches dont on garde la moyenne
EPOCHS = 20                    # lectures de toutes les questions
RATE = 1e-3                    # pas de la descente
BRAKE = 3e-3                   # freine les grands déplacements : un sujet jamais vu y gagne
BATCH = 64
SHARPNESS = 0.05               # échelle des proximités, celle des réseaux de cette famille (1/20)


class Lesson(NamedTuple):
    """De quoi s'entraîner : des questions et des phrases, en nombres ; pour
    chaque question, les phrases qui y répondent (`right`) et celles qu'elle
    peut prendre pour fausses (`against`, bonnes comprises) : une phrase du
    même sujet dont on ignore si elle répond ne compte pas."""
    questions: np.ndarray
    phrases: np.ndarray
    right: np.ndarray
    against: np.ndarray


class Layer:
    """La couche. `layer(q)` : les questions déplacées."""

    def __init__(self, u: Optional[np.ndarray] = None, v: Optional[np.ndarray] = None, rank: int = RANK, seed: int = 0):
        rng = np.random.default_rng(seed)
        self.u = np.zeros((DIM, rank), dtype=np.float32) if u is None else np.asarray(u, dtype=np.float32)
        self.v = rng.normal(0, DIM ** -0.5, (DIM, rank)).astype(np.float32) if v is None else np.asarray(v, dtype=np.float32)

    def __call__(self, q: np.ndarray) -> np.ndarray:
        return unit(q + (q @ self.v) @ self.u.T)

    @property
    def size(self) -> int:
        """Nombres appris."""
        return int(self.u.size + self.v.size)


class _Adam:
    """La descente de gradient d'une matrice, à pas adaptés (Kingma et Ba)."""

    def __init__(self, p: np.ndarray):
        self.p, self.m, self.s, self.t = p, np.zeros_like(p), np.zeros_like(p), 0

    def step(self, grad: np.ndarray) -> None:
        self.t += 1
        self.m += 0.1 * (grad - self.m)
        self.s += 0.001 * (grad * grad - self.s)
        self.p -= RATE * (self.m / (1 - 0.9 ** self.t)) / (np.sqrt(self.s / (1 - 0.999 ** self.t)) + 1e-8)


def fit(lesson: Lesson, epochs: int = EPOCHS, draws: int = DRAWS) -> Layer:
    """Une couche entraînée sur cette leçon : la moyenne de `draws` couches."""
    made = [_fit(lesson, epochs, seed) for seed in range(draws)]
    return Layer(np.concatenate([x.u for x in made], axis=1) / draws, np.concatenate([x.v for x in made], axis=1))


def _fit(lesson: Lesson, epochs: int, seed: int) -> Layer:
    """Une couche, partie du tirage `seed`."""
    layer, rng = Layer(seed=seed), np.random.default_rng(seed)
    u, v = _Adam(layer.u), _Adam(layer.v)
    n = len(lesson.questions)
    for _ in range(epochs):
        order = rng.permutation(n)
        for at in range(0, n, BATCH):
            some = order[at:at + BATCH]
            q = lesson.questions[some]
            inner = q @ layer.v
            moved = q + inner @ layer.u.T
            length = np.linalg.norm(moved, axis=1, keepdims=True)
            z = moved / length
            near = np.where(lesson.against[some], z @ lesson.phrases.T / SHARPNESS, -np.inf)
            p = np.exp(near - near.max(axis=1, keepdims=True))
            p /= p.sum(axis=1, keepdims=True)
            hit = p * lesson.right[some]
            back = ((p - hit / np.maximum(hit.sum(axis=1, keepdims=True), 1e-9)) @ lesson.phrases) / (SHARPNESS * len(some))
            back = (back - (back * z).sum(axis=1, keepdims=True) * z) / length            # la longueur, ramenée à 1, n'apprend rien
            grad_u, grad_v = back.T @ inner + BRAKE * layer.u, q.T @ (back @ layer.u) + BRAKE * layer.v
            u.step(grad_u)
            v.step(grad_v)
    return layer


def ranking(q: np.ndarray, layer: Optional[Layer]) -> np.ndarray:
    """Ce qui range les textes devant ces questions, le plus grand produit
    d'abord : le réseau, et la couche à parts égales. Mieux que l'un ou l'autre
    seul pour les questions de débutant, celles des cours et les examens."""
    return q if layer is None else q + layer(q)


def save(layer: Layer, path: str) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    part = f"{path}.{os.getpid()}.part"
    with open(part, "wb") as fh:
        np.savez(fh, u=layer.u, v=layer.v)
    autonomy.replace_file(part, path)


def load(path: str) -> Optional[Layer]:
    """La couche gardée, ou None : absente, abîmée, ou d'un autre réseau."""
    try:
        with np.load(path, allow_pickle=False) as f:
            u, v = f["u"], f["v"]
    except (OSError, ValueError, KeyError):
        return None
    shapes: List[Any] = [u.shape, v.shape]
    if u.ndim != 2 or shapes[0] != shapes[1] or u.shape[0] != DIM or not (np.isfinite(u).all() and np.isfinite(v).all()):
        return None
    return Layer(u, v)
