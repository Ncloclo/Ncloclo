"""Le sens d'un texte, lu sur ce PC (docs/ENTRAINEMENT.md).

EmbeddingGemma 2 est un réseau de neurones ouvert de Google DeepMind (licence
Apache 2.0, une centaine de langues). Il change un texte en 768 nombres : deux
textes qui disent la même chose ont des nombres proches, même avec d'autres
mots, même dans une autre langue. « Pourquoi emprunter pour investir est
dangereux ? » retrouve ainsi un cours anglais sur l'effet de levier, qui ne
contient aucun de ces mots.

    install    ses fichiers, téléchargés une fois (346 Mo), leur empreinte
               vérifiée : le bot n'emploie que ceux qu'il a essayés
    missing    ce qui manque pour s'en servir ("" : rien)
    Reader     lit des textes ; sa mémoire (environ 450 Mo) est rendue au PC
               quand personne ne lui demande plus rien
    question, passage   la façon d'écrire à ce réseau, celle de ses auteurs

Facultatif : sans lui, le bot cherche par les mots, comme avant. Aucun texte ne
quitte le PC.
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import threading
import urllib.request
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence

import numpy as np

import v29

from . import autonomy, systeme
from . import market_watch as mw

NAME = "EmbeddingGemma 2 (Google DeepMind)"
REPO = "https://huggingface.co/onnx-community/embeddinggemma-2-ONNX/resolve/daa72c51243991dfcaf9f9137d2c573d8f7790c0/"
FOLDER = os.path.join(v29.FILES_DIR, "data_sens", "embeddinggemma-2")
DIM = 768                      # nombres par texte
LONGEST = 512                  # jetons lus d'un texte : un passage de la bibliothèque en a environ 350
THREADS = 4                    # au-delà, ce PC ne lit pas plus vite et le reste attend
IDLE = 180.0                   # secondes sans lecture avant de rendre sa mémoire
ROOM = 0.8                     # Go libres dans la mémoire du PC pour le charger : il en prend environ 0,45
BLOCK = 1 << 20


class File(NamedTuple):
    """Un fichier du modèle : où il est publié, sa taille et son empreinte, relevées le 29/12/2026."""
    path: str
    size: int
    sha256: str


FILES = {
    "tokenizer.json": File("tokenizer.json", 32_170_510, "4d777ef5bdc1aa36227abdfb77c3e49e7b9c892d16e1b6bda41c393504828be4"),
    "model_quantized.onnx": File("onnx/model_quantized.onnx", 495_165,
                                 "d06edd601f851c633a2519304cbeb8dc6170d7ceb61b436625c17fb9b6e74953"),
    "model_quantized.onnx_data": File("onnx/model_quantized.onnx_data", 313_724_928,
                                      "278a7ff1248c3618e4bd11a607fc54f7bdc7778854230f3956d3f86bd9db4f3b"),
}


def question(text: str) -> str:
    """Une question, écrite comme ce réseau l'attend."""
    return f"task: search result | query: {text}"


def passage(title: str, text: str) -> str:
    """Un passage et son titre, écrits comme ce réseau l'attend."""
    return f"title: {title or 'none'} | text: {text}"


# ══════════════════════════════════════════════════════════════════════
# Ses fichiers
# ══════════════════════════════════════════════════════════════════════

def tools() -> str:
    """Les outils de Python qui manquent pour le lire ("" : aucun)."""
    return " et ".join(t for t in ("onnxruntime", "tokenizers") if importlib.util.find_spec(t) is None)


def missing(folder: str = "") -> str:
    """Ce qui manque pour s'en servir, en mots ("" : rien)."""
    if tools():
        return f"{tools()} à installer (requirements-atelier.txt)"
    absent = [n for n, f in FILES.items() if _size(os.path.join(folder or FOLDER, n)) != f.size]
    return "" if not absent else "réseau de DeepMind à installer : `trendguard_bot.py entrainement installer`"


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return -1


def _fetch(url: str, path: str, want: File, opener: Callable[..., Any], came: Callable[[int], None]) -> None:
    """Un fichier, écrit au fur et à mesure (`came` : les octets arrivés) et
    gardé seulement s'il est exactement celui qui a été essayé."""
    seen, size = hashlib.sha256(), 0
    part = path + ".part"
    try:
        with opener(urllib.request.Request(url, headers={"User-Agent": mw.UA}), timeout=60) as answer, open(part, "wb") as fh:
            while size <= want.size:
                block = answer.read(BLOCK)
                if not block:
                    break
                size += len(block)
                seen.update(block)
                fh.write(block)
                came(size)
        if size != want.size or seen.hexdigest() != want.sha256:
            raise ValueError(f"{os.path.basename(path)} : reçu incomplet ou différent de celui qui a été essayé ; rien n'est gardé")
        autonomy.replace_file(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)


def install(say: Callable[[str], None] = print, folder: str = "", opener: Callable[..., Any] = urllib.request.urlopen,
            step: Callable[[float], None] = lambda part: None) -> bool:
    """Télécharge ce qui manque chez Hugging Face, à une version figée ;
    `step` : la part déjà arrivée, de 0 à 1. Faux : rien d'inutilisable n'est
    gardé, et ce qui est arrivé entier ne sera pas redemandé."""
    folder = folder or FOLDER
    os.makedirs(folder, exist_ok=True)
    total, before = sum(f.size for f in FILES.values()), 0
    for name, want in FILES.items():
        path, start = os.path.join(folder, name), before
        before += want.size
        if _size(path) == want.size:
            continue
        say(f"{name} : téléchargement ({max(1, want.size // 1_000_000)} Mo)…")
        try:
            _fetch(REPO + want.path, path, want, opener, lambda size, start=start: step((start + size) / total))     # type: ignore[misc]
        except Exception as e:                         # réseau coupé, disque plein, fichier changé : dit, et rien n'est gardé
            say(f"{name} : {e if isinstance(e, ValueError) else mw.site_error(e)}")
            return False
    say(f"{NAME} : installé.")
    return True


# ══════════════════════════════════════════════════════════════════════
# Lire
# ══════════════════════════════════════════════════════════════════════

def unit(rows: np.ndarray) -> np.ndarray:
    """Chaque ligne ramenée à la longueur 1 : la proximité de deux textes est
    alors le produit de leurs nombres."""
    return np.asarray(rows / np.maximum(np.linalg.norm(rows, axis=-1, keepdims=True), 1e-9), dtype=np.float32)


class Reader:
    """Le réseau, chargé à la première lecture (0,3 s) et retiré de la mémoire
    IDLE secondes après la dernière."""

    def __init__(self, folder: str = "", idle: float = IDLE):
        self.folder, self.idle = folder, idle
        self.lock = threading.RLock()
        self._net: Any = None
        self._words: Any = None
        self._timer: Optional[threading.Timer] = None

    def missing(self) -> str:
        """Ce qui manque pour s'en servir ("" : rien)."""
        return missing(self.folder)

    def why(self) -> str:
        """Pourquoi il ne lirait pas maintenant ("" : il est prêt) : pas
        installé, ou la mémoire du PC est presque pleine."""
        if self._net is not None:
            return ""
        free = (systeme.pc_resources() or {}).get("ram_free")
        return self.missing() or ("la mémoire du PC est presque pleine" if free is not None and free < ROOM else "")

    def _load(self) -> None:
        import onnxruntime
        from tokenizers import Tokenizer
        folder = self.folder or FOLDER
        self._words = Tokenizer.from_file(os.path.join(folder, "tokenizer.json"))
        self._words.enable_truncation(LONGEST)
        self._words.no_padding()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = min(THREADS, os.cpu_count() or 1)
        options.log_severity_level = 3
        self._net = onnxruntime.InferenceSession(os.path.join(folder, "model_quantized.onnx"), options,
                                                 providers=["CPUExecutionProvider"])

    def __call__(self, texts: Sequence[str], batch: int = 8) -> np.ndarray:
        """Les nombres de chaque texte, dans leur ordre. Les textes de même
        longueur sont lus ensemble."""
        out = np.zeros((len(texts), DIM), dtype=np.float32)
        with self.lock:
            if self._net is None:
                self._load()
            coded: List[List[int]] = [self._words.encode(t).ids for t in texts]
            order = sorted(range(len(texts)), key=lambda k: len(coded[k]))
            nothing = {i.name: np.zeros([d if isinstance(d, int) else 0 for d in i.shape], dtype=np.float32)
                       for i in self._net.get_inputs() if i.name.endswith("_features")}         # ni image, ni son, ni vidéo
            for at in range(0, len(order), batch):
                some = order[at:at + batch]
                width = max(len(coded[k]) for k in some)
                ids, mask = np.zeros((2, len(some), width), dtype=np.int64)
                for row, k in enumerate(some):
                    ids[row, :len(coded[k])], mask[row, :len(coded[k])] = coded[k], 1
                feed: Dict[str, Any] = {"input_ids": ids, "attention_mask": mask, **nothing}
                out[some] = self._net.run(["sentence_embedding"], feed)[0]
            self._later()
        return unit(out)

    def _later(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
        self._timer = threading.Timer(self.idle, self.release)
        self._timer.daemon = True
        self._timer.start()

    def release(self) -> None:
        """Rend sa mémoire au PC ; la lecture suivante le rechargera."""
        with self.lock:
            self._net = self._words = None


READER = Reader()
