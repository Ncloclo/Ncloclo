"""Images contenues dans un document (docs/ETUDE.md) : figures et captures
d'écran d'un PDF, d'un Word, d'un PowerPoint, d'un Excel, d'un OpenDocument
ou d'un livre EPUB, et pages scannées d'un PDF.

Elles sont sorties sur ce PC, en PNG, pour que l'œil de l'étude les lise
(RapidOCR, modèle de vision local) : un graphique annoté porte souvent la
règle que le texte ne dit pas. Rien ne quitte le PC.

Laissées de côté, et comptées : les icônes et logos (trop petits), les images
déjà vues (un même logo à chaque page), les dessins vectoriels (EMF, WMF, SVG)
que ce PC ne sait pas convertir.
"""

from __future__ import annotations

import dataclasses
import io
import posixpath
import re
import zipfile
from typing import Any, Callable, Dict, FrozenSet, Iterator, List, Optional, Tuple
from xml.etree import ElementTree

MIN_SIDE = 160                       # pixels : plus petit, c'est une icône ou un logo
MIN_AREA = 60_000
MAX_SIDE = 2000                      # pixels gardés du plus grand côté (lecture plus rapide)
MAX_BYTES = 40 * 1024 ** 2           # image compressée, au plus
MAX_PAGES = 1000                     # pages d'un PDF parcourues à la recherche de figures
PER_PAGE = 8                         # images lues d'une même page
SCAN_TEXT = 40                       # caractères : une page qui en porte moins n'a pas de texte à elle
SCAN_SIDE = 500                      # pixels : une page scannée est au moins de cette taille
MEDIA = re.compile(r"^(?:word|ppt|xl)/media/|^Pictures/|\.(?:png|jpe?g|gif|webp|bmp|tiff?)$", re.I)


@dataclasses.dataclass(frozen=True)
class Figure:
    """Une image d'un document, prête à lire."""
    place: str                       # « page 12 », « diapositive 4 », « figure 2 »
    data: bytes                      # PNG
    width: int
    height: int


# (endroit, empreinte, largeur, hauteur, lecture des octets)
Candidate = Tuple[str, str, int, int, Callable[[], bytes]]


def png(data: bytes) -> Optional[Tuple[bytes, int, int]]:
    """Une image en PNG, trois couleurs, MAX_SIDE pixels au plus ; None si
    Pillow ne sait pas la lire."""
    from PIL import Image
    try:
        with Image.open(io.BytesIO(data)) as raw:
            im = raw.convert("RGBA").convert("RGB") if raw.mode in ("P", "LA", "PA") else raw.convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        out = io.BytesIO()
        im.save(out, "PNG")
    except Exception:                                  # format inconnu, image abîmée ou démesurée : laissée
        return None
    return out.getvalue(), im.width, im.height


def _measure(source: Any) -> Tuple[int, int]:
    """La taille d'une image, sans la décoder ((0, 0) si illisible)."""
    from PIL import Image
    try:
        with Image.open(source) as im:
            return int(im.width), int(im.height)
    except Exception:                                  # dessin vectoriel ou image abîmée : laissée
        return 0, 0


# ---------- PDF ----------

def _xobject(page: Any, key: Any) -> Any:
    """L'objet d'une image de la page (`key` : son nom, ou le chemin d'une
    image rangée dans un formulaire)."""
    node = page
    for name in key if isinstance(key, (list, tuple)) else [key]:
        node = node["/Resources"]["/XObject"][name].get_object()
    return node


def _page_images(page: Any) -> List[Tuple[Any, int, int]]:
    """Les images d'une page de PDF : (nom, largeur, hauteur), sans décoder."""
    out = []
    try:
        keys = list(page.images.keys())
    except Exception:                                  # ressources abîmées : page sans image
        return []
    for key in keys:
        try:
            x = _xobject(page, key)
            out.append((key, int(x["/Width"]), int(x["/Height"])))
        except Exception:                              # image dans le contenu de la page (inline) : ignorée
            continue
    return out


def scanned(page: Any) -> List[bytes]:
    """Les images d'une page sans texte à elle : la page scannée, ou ses
    bandes, de haut en bas dans l'ordre du fichier. Vide si la page n'en
    porte pas d'assez grandes (page blanche)."""
    out = []
    for key, w, h in _page_images(page)[:PER_PAGE]:
        if w < SCAN_SIDE or w * h < SCAN_SIDE * MIN_SIDE:
            continue
        try:
            got = png(page.images[key].data)
        except Exception:                              # compression que ce PC ne lit pas (JBIG2 sans outil…)
            continue
        if got:
            out.append(got[0])
    return out


def _pdf(path: str, skip: FrozenSet[int]) -> Iterator[Candidate]:
    from pypdf import PdfReader
    reader = PdfReader(path)
    for n, page in enumerate(reader.pages[:MAX_PAGES], 1):
        if n in skip:                                  # page scannée, déjà lue comme du texte
            continue
        for key, w, h in _page_images(page)[:PER_PAGE]:
            x = _xobject(page, key)
            ref = getattr(x, "indirect_reference", None)
            mark = f"{ref.idnum} {ref.generation}" if ref is not None else f"{n} {key}"
            yield f"page {n}", mark, w, h, lambda page=page, key=key: page.images[key].data


# ---------- Documents Office, OpenDocument et EPUB (archives) ----------

def number(name: str) -> int:
    """Le dernier nombre d'un nom (« slide12.xml » : 12), 0 sans nombre."""
    return int((re.findall(r"\d+", name) or ["0"])[-1])


def _slides(z: zipfile.ZipFile) -> Dict[str, int]:
    """Pour chaque image d'un PowerPoint, la première diapositive qui la montre."""
    where: Dict[str, int] = {}
    names = [n for n in z.namelist() if re.fullmatch(r"ppt/slides/_rels/slide\d+\.xml\.rels", n)]
    for name in sorted(names, key=number):
        try:
            rels = ElementTree.fromstring(z.read(name))
        except ElementTree.ParseError:
            continue
        for r in rels:
            target = str(r.get("Target") or "")
            if "/media/" in target:
                where.setdefault(posixpath.normpath(posixpath.join("ppt/slides", target)), number(name))
    return where


def _read(path: str, name: str) -> bytes:
    with zipfile.ZipFile(path) as z:
        return z.read(name)


def _archive(path: str) -> Iterator[Candidate]:
    with zipfile.ZipFile(path) as z:
        where = _slides(z)
        deck = any(n.startswith("ppt/slides/") for n in z.namelist())
        # Dans un PowerPoint, une image qu'aucune diapositive ne montre est un
        # fond de modèle ; ailleurs, l'aperçu du document n'est pas une figure.
        found = [i for i in z.infolist() if MEDIA.search(i.filename) and 0 < i.file_size <= MAX_BYTES
                 and (i.filename in where if deck else not i.filename.startswith("docProps/"))]
        found.sort(key=lambda i: (where.get(i.filename, 0), number(posixpath.basename(i.filename)), i.filename))
        for k, info in enumerate(found, 1):
            with z.open(info) as fh:
                w, h = _measure(fh)
            yield (f"diapositive {where[info.filename]}" if deck else f"figure {k}",
                   f"{info.CRC:08x} {info.file_size}", w, h, lambda name=info.filename: _read(path, name))


def of(path: str, kind: str, limit: int, skip: FrozenSet[int] = frozenset()) -> Tuple[List[Figure], int]:
    """Les figures d'un document : les `limit` plus grandes, dans l'ordre du
    document, et le nombre de figures laissées faute de place. `skip` : les
    pages déjà lues comme du texte (scannées)."""
    seen = set()
    good: List[Tuple[int, int, Candidate]] = []         # (rang, surface, image)
    for rank, c in enumerate(_pdf(path, skip) if kind == "pdf" else _archive(path)):
        _place, mark, w, h, _read = c
        if mark in seen or min(w, h) < MIN_SIDE or w * h < MIN_AREA:
            continue
        seen.add(mark)
        good.append((rank, w * h, c))
    keep = sorted(sorted(good, key=lambda g: -g[1])[:limit], key=lambda g: g[0])
    out: List[Figure] = []
    for _rank, _area, (place, _mark, _w, _h, read) in keep:
        try:
            data = read()
        except Exception:                              # compression que ce PC ne lit pas : figure laissée
            continue
        got = png(data) if len(data) <= MAX_BYTES else None
        if got:
            out.append(Figure(place, *got))
    return out, len(good) - len(out)
