"""Ce que partagent les essais de l'entraînement : un faux réseau de DeepMind,
qui rapproche deux textes selon leurs mots, et de petits cours."""

import hashlib

import numpy as np

from trendguard import cours, sens
from trendguard.documents import words


def direction(word):
    """Une direction au hasard, toujours la même pour un mot."""
    seed = int.from_bytes(hashlib.blake2b(word.encode(), digest_size=8).digest(), "big")
    return np.random.default_rng(seed).normal(size=sens.DIM)


class Net:
    """Le réseau simulé : un texte est la somme de ses mots, un mot de `alike`
    valant son synonyme. `read` : tout ce qu'il a lu ; `closed` : ce qui
    l'empêche de lire."""

    def __init__(self, alike=(), closed=""):
        self.alike, self.closed, self.read, self.folder = dict(alike), closed, [], "reseau"

    def missing(self):
        return self.closed

    def why(self):
        return self.closed

    def __call__(self, texts, batch=8):
        self.read += texts
        rows = []
        for text in texts:
            said = text.split("| query: ")[-1] if "| query: " in text else text.removeprefix("title: ").replace(" | text: ", " ")
            rows.append(np.sum([direction(self.alike.get(w, w)) for w in words(said) or ["rien"]], axis=0))
        return sens.unit(np.array(rows, dtype=np.float32))


def keep_course(root, name, parts, exam=(), kind="wikipedia"):
    """Un cours gardé dans la bibliothèque `root` ; rend la clé de son sujet.
    `parts` : (question, [phrases]) ; `exam` : les phrases mises de côté, le
    nom du sujet caché."""
    key = cours.key_of(name)
    cours.save(root, {
        "key": key, "fr": name, "en": name, "matter": "Trading", "level": "Licence", "nature": "notion", "at": 0.0, "v": 3, "learnt": [], "open": [],
        "sources": [{"n": 1, "kind": kind, "title": name, "url": "https://exemple.org", "at": "", "who": "", "own": True, "wide": False}],
        "parts": [{"id": f"p{k}", "title": "", "ask": ask, "voices": 1,
                   "extracts": [{"t": t, "s": 1, "lang": "fr", "k": 9.0, "at": n} for n, t in enumerate(said)]} for k, (ask, said) in enumerate(parts)],
        "exam": [{"q": q, "t": q.replace(cours.HIDDEN, name), "s": 1, "lang": "fr", "of": "p0"} for q in exam]})
    return key
