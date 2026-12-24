"""L'œil (docs/ETUDE.md) : ce qu'une source montre et que ses mots ne disent pas
toujours — le graphique d'une vidéo, la capture d'écran d'un document, une
image seule.

1. les images : d'une vidéo, une par vue différente et aux moments où une
   règle est dite (figures.choose) ; d'un document, ses figures ;
2. leur texte (RapidOCR), sans répéter ce qui est déjà lu ;
3. pour les plus parlantes, le graphique décrit par le modèle de vision local
   (trois minutes par image sur ce PC).

Tout se passe sur ce PC. Ce que l'œil lit n'est pas cru sur parole : le
vérificateur exige qu'un réglage soit écrit ou dit (etude_regles.verify).
"""

from __future__ import annotations

import dataclasses
import re
import subprocess
from typing import Any, Callable, Dict, List, Optional, Sequence, Set

from . import documents, figures, modeles
from .etude_carnet import Notebook
from .etude_lecture import SEEN, Line, lines_of, norm_of, seconds, stamp_of
from .etude_motifs import concepts
from .systeme import quiet

DESCRIBED = 3                        # images décrites par le modèle de vision, au plus
VISION_SIDE = 1280                   # pixels : au-delà, l'image déborde du contexte du modèle local
MAX_FIGURES = 12                     # figures lues d'un document (jusqu'à 20 secondes chacune)
AFTER = 12.0                         # secondes après une règle dite : l'image qui la montre
WITH_FIGURES = ("pdf", "document", "tableur", "diaporama")
VISION_PROMPT = (
    "Image tirée d'une source de trading (vidéo, document ou capture d'écran). 1. Recopie le texte écrit (titres, "
    "indicateurs, chiffres). 2. Si un graphique de cours est visible : nomme les indicateurs affichés et leurs réglages "
    "(moyennes mobiles et leurs périodes, RSI, MACD, bandes de Bollinger…), l'unité de temps, et où sont l'achat, le "
    "stop et l'objectif. Réponds en français, brièvement. N'invente rien : ce qui n'est pas visible, dis-le.")
MARK = {source: mark for mark, source in SEEN.items()}


class NoImages(Exception):
    """Pas d'images à regarder, et pourquoi (dit dans le rapport)."""


@dataclasses.dataclass
class Shot:
    """Une image regardée : ses octets, son endroit, ce qui y est lu et vu."""
    data: bytes
    stamp: str = ""                  # HH:MM:SS dans une vidéo
    place: str = ""                  # « page 12 » dans un document
    text: str = ""
    seen: str = ""

    @property
    def where(self) -> str:
        return f"image {self.stamp}" if self.stamp else self.place or "image"

    def lines(self, source: str, known: Set[str]) -> List[Line]:
        """Ce qui est lu (écran) ou vu (vision), ligne à ligne, sans ce que la
        source a déjà dit ou montré (`known`, complété)."""
        out = []
        for x in lines_of(f"{MARK[source]}\n{self.text if source == 'écran' else self.seen}"):
            line = dataclasses.replace(x, stamp=self.stamp, place=self.place)
            t = norm_of(line).strip()
            if t and t not in known:
                known.add(t)
                out.append(line)
        return out


class Eye:
    """L'œil d'une étude : `book`, son carnet ; `tell`, l'avancement ; `notes`,
    ce qui n'a pas pu être lu."""

    def __init__(self, env: Dict[str, str], book: Notebook, tell: Callable[[str], None], notes: List[str],
                 run: Callable[..., Any] = quiet, post: Optional[Callable[..., Any]] = None):
        self.env, self.book, self.tell, self.notes, self.run, self.post = env, book, tell, notes, run, post
        self.have = documents.tools(env)

    # ---------- Les images d'une source ----------

    def video(self, path: str, moments: Sequence[float]) -> List[Shot]:
        """Les vues différentes d'une vidéo, et celles où une règle est dite."""
        if not self.have["ffmpeg"]:
            raise NoImages("FFmpeg absent : pas d'images (docs/ATELIER.md)")
        self.tell("recherche des vues différentes")
        try:
            at = figures.choose(*figures.views(path, self.run), list(moments))
        except (OSError, subprocess.SubprocessError, ValueError):
            at = []
        if not at:                                     # images clés illisibles : à intervalles réguliers
            at = figures.frame_times(figures.video_duration(path, self.run) or 0.0)
        shots = [Shot(figures.grab(path, t, self.run), stamp=stamp_of(t)) for t in at]
        return self._some([s for s in shots if s.data], "aucune image lisible dans la vidéo")

    def document(self, path: str, kind: str, text: str) -> List[Shot]:
        """Les figures d'un document. Un livre scanné n'est qu'une suite
        d'images, déjà lues comme du texte ; dans un document qui a du texte,
        une page sans texte est une figure : elle est regardée aussi."""
        if not documents.has_module("PIL"):
            raise NoImages("Pillow absent : figures non lues (docs/ATELIER.md)")
        pages = re.findall(r"^\[page (\d+)(, scannée)?\]$", text, re.M)
        scans = frozenset(int(n) for n, scan in pages if scan)
        self.tell("recherche des figures")
        found, left = figures.of(path, kind, MAX_FIGURES, scans if 2 * len(scans) >= len(pages) else frozenset())
        if left:
            self.notes.append(f"{left} figure(s) non regardée(s) : les {MAX_FIGURES} plus grandes seulement.")
        return self._some([Shot(f.data, place=f.place) for f in found], "aucune figure dans le document")

    def picture(self, path: str) -> List[Shot]:
        """Une image seule ; son texte a déjà été lu par l'Atelier."""
        with open(path, "rb") as fh:
            data = fh.read()
        got = figures.png(data, VISION_SIDE) if documents.has_module("PIL") else None
        return [Shot(got[0] if got else data)]

    @staticmethod
    def _some(shots: List[Shot], why: str) -> List[Shot]:
        if not shots:
            raise NoImages(why)
        return shots

    # ---------- Lire et décrire ----------

    def read(self, shots: Sequence[Shot], known: Set[str]) -> List[Line]:
        """Le texte des images (RapidOCR)."""
        if not self.have["ocr"]:
            self.notes.append("RapidOCR absent : le texte des images n'est pas lu (docs/ATELIER.md).")
            return []
        out: List[Line] = []
        for k, shot in enumerate(shots):
            self.tell(f"image {k + 1} sur {len(shots)}")
            try:
                shot.text = str(self.book.once("œil RapidOCR", shot.data, lambda s=shot: documents.ocr_text(s.data)))
            except Exception as exc:                   # image abîmée : les autres sont lues
                self.notes.append(f"{shot.where} illisible : {type(exc).__name__}")
                continue
            out += shot.lines("écran", known)
        return out

    def describe(self, shots: Sequence[Shot], moments: Sequence[float], known: Set[str]) -> List[Line]:
        """Les images les plus parlantes, décrites par le modèle de vision. Une
        image déjà décrite à son arrivée ne l'est pas deux fois (essai réel du
        23/12/2026 : sept minutes de trop)."""
        if not self.have["vision"]:
            return []
        agent = f"œil {self.have['vision_model']} {modeles.prompt_version(VISION_PROMPT)}"
        out: List[Line] = []
        picked = [s for s in telling(shots, moments) if not s.seen]
        for k, shot in enumerate(picked):
            self.tell(f"modèle de vision : image {k + 1} sur {len(picked)} (environ trois minutes chacune)")
            small = figures.png(shot.data, VISION_SIDE) if shot.place else None
            data = small[0] if small else shot.data
            try:
                shot.seen = str(self.book.once(agent, data, lambda d=data: documents.vision_text(
                    d, self.env, self.post, prompt=VISION_PROMPT) or None) or "")
            except Exception as exc:                   # modèle injoignable, réponse vide : le texte reste
                self.notes.append(f"{shot.where} non décrite : {modeles.local_error(exc)}")
                continue
            out += shot.lines("vision", known)
        return out


def telling(shots: Sequence[Shot], moments: Sequence[float], n: int = DESCRIBED) -> List[Shot]:
    """Les images à décrire : celles qui montrent une règle dite, puis celles
    dont le texte parle le plus de trading. Une image de vidéo sans rien à
    lire, loin de toute règle (le présentateur), n'en est pas."""
    ranked = []
    for k, s in enumerate(shots):
        near = bool(s.stamp) and any(0 <= seconds(s.stamp) - int(m) <= AFTER for m in moments)
        if near or s.text or not s.stamp:
            ranked.append((near, len(concepts(s.lines("écran", set()))), len(s.text), -k))
    return [shots[k] for k in sorted(-x[-1] for x in sorted(ranked, reverse=True)[:n])]
