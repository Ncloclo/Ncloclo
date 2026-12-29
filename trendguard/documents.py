"""Bibliothèque du propriétaire : les fichiers, textes et leçons que vous
chargez dans le panneau (page « Atelier »), lus sur ce PC, sans aucune IA en
ligne.

Ce que le bot en fait :
- il en extrait le texte sur place (textes, PDF, Word, Excel, PowerPoint,
  OpenDocument, livres EPUB, pages web ; images et pages scannées d'un PDF
  par reconnaissance de caractères et, si vous l'avez installé, images par un
  modèle de vision local d'Ollama ; audio et vidéo par Whisper installé sur
  ce PC, FFmpeg pour la piste son) ;
- il le découpe en passages courts (ils tiennent dans le contexte du modèle
  local) et les retrouve par les mots (`search`), ou d'abord par le sens
  (`nearest`, vecteurs.py) ;
- Rachelle cite ces passages dans ses réponses, et une leçon que vous lui
  apprenez (une question, votre réponse) passe avant sa réponse intégrée.

Ce que le bot n'en fait pas : la règle de trading ne change jamais à cause
d'un document. Une idée tirée d'un document passe par une étude reproductible
(`research/`), jugée hors échantillon, comme toute autre (CLAUDE.md,
paramètres gelés). Rien ne quitte le PC : aucun fichier n'est envoyé à un
service extérieur.

Les fichiers vivent dans `data_atelier/` (ignoré par git) : `fichiers/` (les
originaux), `textes/` (le texte extrait), `index.json` (la liste).
"""

from __future__ import annotations

import base64
import collections
import functools
import hashlib
import html
import importlib.util
import logging
import math
import os
import posixpath
import re
import shutil
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
import zipfile
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple, Union
from xml.etree import ElementTree

import v29

from . import autonomy, figures, modele_local, modeles
from . import market_watch as mw
from .systeme import quiet

DIR = os.path.join(v29.FILES_DIR, "data_atelier")
MAX_UPLOAD = 2 * 1024 ** 3          # 2 Go par fichier (une vidéo longue)
MAX_TEXT = 1_000_000                # caractères d'une note tapée dans le panneau
MAX_XML = 50 * 1024 ** 2            # partie d'un document Office lue au plus
PASSAGE = 1200                      # caractères d'un passage : tient dans 4 096 jetons
SENSE = "sens"                      # dossier des passages lus par leur sens (vecteurs.py)
Passage = Tuple[str, Dict[str, int]]     # un passage, et le compte de ses mots
MEDIA_TIMEOUT = 6 * 3600            # transcription d'une vidéo très longue, au plus
SCAN_PAGES = 150                    # pages scannées lues d'un PDF, au plus (environ 20 s chacune sur ce PC)
COLUMN_TEXT = 20                    # caractères d'une ligne : plus court, c'est un tableau, pas une colonne de texte
VISION_PROMPT = ("1. Recopie tout le texte écrit dans l'image, ligne par ligne.\n"
                 "2. Puis décris l'image en français en deux ou trois phrases (graphiques, objets, "
                 "personnes). N'invente rien.")
VISION_ANSWER = 700                 # jetons d'une description, au plus
VISION_TIMEOUT = 900                # secondes : environ trois minutes par image sur ce PC
WHISPER_MODEL = "small"             # multilingue, ~460 Mo, rapide sur processeur

KIND_FR = {"texte": "texte", "document": "document", "tableur": "tableur", "diaporama": "diaporama",
           "pdf": "PDF", "page": "page web", "image": "image", "audio": "audio", "video": "vidéo",
           "lecon": "leçon", "note": "note", "autre": "autre",
           "synthese": "synthèse du bot", "web": "web (à vérifier)", "youtube": "YouTube (à vérifier)",
           "avis_ia": "avis d'une IA (à vérifier)", "cours": "cours du programme (à vérifier)"}
# Ce que le bot apprend lui-même d'un document (trendguard/assimilation.py),
# rangé avec son document d'origine (« source ») et retiré avec lui.
DERIVED = ("synthese", "web", "youtube", "avis_ia")
EXTENSIONS = {
    "texte": (".txt", ".md", ".csv", ".tsv", ".json", ".log", ".py", ".js", ".ts", ".css", ".xml",
              ".yaml", ".yml", ".ini", ".toml", ".cfg", ".srt", ".vtt", ".tex", ".sql", ".rst"),
    "page": (".html", ".htm", ".xhtml"),
    "document": (".docx", ".docm", ".odt", ".epub"),
    "tableur": (".xlsx", ".xlsm", ".ods"),
    "diaporama": (".pptx", ".pptm", ".ppsx", ".odp"),
    "pdf": (".pdf",),
    "image": (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"),
    "audio": (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus", ".wma"),
    "video": (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".mpeg", ".mpg", ".3gp"),
}
# Formats d'avant 2007 (ou sans lecteur ici) : dits clairement, avec quoi faire.
OLD_FORMATS = {".doc": "Word (.docx)", ".rtf": "Word (.docx)", ".xls": "Excel (.xlsx)", ".ppt": "PowerPoint (.pptx)",
               ".heic": "image (.jpg)", ".heif": "image (.jpg)"}
STOPWORDS = frozenset(
    "les des une pour par sur dans avec que qui quoi est sont pas plus mais ses son sa leur leurs "
    "aux ces cette cet ete etre avoir fait comme tout tous toutes elle elles ils nous vous mon "
    "mes ton tes notre votre the and for with that this from are was were have has not you your "
    "its can will what how why quand comment pourquoi quel quelle quels quelles donc alors ainsi".split())


def kind_of(name: str) -> str:
    """La famille d'un fichier d'après son extension (« autre » si inconnue)."""
    ext = os.path.splitext(name or "")[1].lower()
    for kind, exts in EXTENSIONS.items():
        if ext in exts:
            return kind
    return "autre"


def safe_name(name: str) -> str:
    """Nom de fichier sans chemin ni caractère dangereux (gardé lisible)."""
    base = os.path.basename(str(name or "").replace("\\", "/")).strip().strip(".")
    base = re.sub(r"[^\w.\- ()\[\]]+", "_", base, flags=re.UNICODE)[:120]
    return base or "fichier"


def words(text: str) -> List[str]:
    """Mots utiles d'un texte : minuscules, sans accents, mots vides retirés."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return [w for w in re.findall(r"[a-z0-9]{3,}", t) if w not in STOPWORDS]


# ══════════════════════════════════════════════════════════════════════
# Extraction du texte (tout sur ce PC)
# ══════════════════════════════════════════════════════════════════════

def read_text_file(path: str) -> str:
    """Texte brut, dans le premier codage qui convient."""
    with open(path, "rb") as fh:
        raw = fh.read()
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            pass
    try:
        return raw.decode("cp1252")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


class _HTMLText(HTMLParser):
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: List[str] = []
        self.skip = 0

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("script", "style", "noscript", "template"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "noscript", "template") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.out.append(data)


def html_text(source: str) -> str:
    """Le texte lisible d'une page web (sans scripts ni styles)."""
    p = _HTMLText()
    p.feed(source)
    p.close()
    return re.sub(r"\n\s*\n+", "\n\n", html.unescape("".join(p.out))).strip()


def _xml_text(data: bytes) -> str:
    """Texte d'une partie XML d'un document Office : un saut de ligne après
    chaque paragraphe ou ligne de tableau, une tabulation entre deux cellules
    (les paragraphes d'une cellule restent sur sa ligne) ; une diapositive
    OpenDocument annonce son numéro."""
    root = ElementTree.fromstring(data)
    out: List[str] = []
    slides = 0

    def walk(node: Any) -> None:
        nonlocal slides
        tag = node.tag.rsplit("}", 1)[-1]
        start = len(out)
        if tag == "page" and "drawing" in node.tag:
            slides += 1
            out.append(f"\n[diapositive {slides}]\n")
        if node.text and tag in ("t", "v", "p", "span", "h", "s", "a"):
            out.append(node.text)
        for child in node:
            walk(child)
            if child.tail and tag in ("p", "span", "h"):
                out.append(child.tail)
        if tag in ("tc", "table-cell"):
            out[start:] = [re.sub(r"\s*\n\s*", " ", "".join(out[start:])).strip(), "\t"]
        elif tag in ("p", "h", "row", "table-row", "tr", "br"):
            out.append("\n")
        elif tag in ("c", "tab"):
            out.append("\t")

    walk(root)
    return re.sub(r"[ \t]+\n", "\n", "".join(out))


def _shared(z: zipfile.ZipFile) -> List[str]:
    """Les textes partagés d'un classeur Excel, dans l'ordre où ses cellules
    les désignent."""
    if "xl/sharedStrings.xml" not in z.namelist() or z.getinfo("xl/sharedStrings.xml").file_size > MAX_XML:
        return []
    root = ElementTree.fromstring(z.read("xl/sharedStrings.xml"))
    # rPh : la prononciation d'un texte japonais, pas une partie du texte.
    return ["".join(t.text or "" for r in si if not r.tag.endswith("}rPh") for t in r.iter() if t.tag.endswith("}t"))
            for si in root if si.tag.endswith("}si")]


def _sheet_text(data: bytes, shared: Sequence[str], placed: Set[int]) -> str:
    """Une feuille Excel : une ligne par ligne du tableau, une tabulation
    entre deux cellules, chaque texte partagé à sa place (son rang est ajouté
    à `placed`)."""
    rows = []
    for row in ElementTree.fromstring(data).iter():
        if not row.tag.endswith("}row"):
            continue
        cells = []
        for c in row:
            kind = c.get("t")
            text = "".join(x.text or "" for x in c.iter() if x.tag.endswith(("}v", "}t")))
            if kind == "s":
                k = int(text) if text.isdigit() else -1
                text = shared[k] if 0 <= k < len(shared) else ""
                placed.add(k)
            cells.append(re.sub(r"\s+", " ", text).strip())
        if any(cells):
            rows.append("\t".join(cells).rstrip("\t"))
    return "\n".join(rows)


def epub_text(z: zipfile.ZipFile) -> str:
    """Un livre EPUB, chapitre par chapitre dans l'ordre de lecture."""
    names = set(z.namelist())
    box = ElementTree.fromstring(z.read("META-INF/container.xml"))
    opf = next((str(x.get("full-path")) for x in box.iter() if x.tag.endswith("}rootfile")), "")
    if opf not in names:
        return ""
    book = ElementTree.fromstring(z.read(opf))
    files = {x.get("id"): posixpath.normpath(posixpath.join(posixpath.dirname(opf), str(x.get("href") or "")))
             for x in book.iter() if x.tag.endswith("}item")}
    out = []
    for ref in (x for x in book.iter() if x.tag.endswith("}itemref")):
        name = files.get(ref.get("idref"))
        if name not in names or z.getinfo(name).file_size > MAX_XML:
            continue
        text = html_text(z.read(name).decode("utf-8", "replace"))
        if text:
            out.append(f"[chapitre {len(out) + 1}]\n{text}")
    return "\n\n".join(out)


def office_text(path: str) -> str:
    """Texte d'un document Word, Excel, PowerPoint, OpenDocument ou d'un
    livre EPUB, lu dans son archive (aucune bibliothèque à installer).
    Diapositives (et leurs notes), feuilles et chapitres sont numérotés : une
    règle lue plus tard dit d'où elle vient."""
    parts: List[str] = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()

        def add(name: str, title: str = "", read: Callable[[bytes], str] = _xml_text) -> None:
            if z.getinfo(name).file_size > MAX_XML:
                parts.append(f"[partie {name} trop grande : non lue]")
                return
            text = read(z.read(name)).strip()
            if text:
                parts.append(f"{title}\n{text}" if title else text)

        def numbered(pattern: str) -> List[str]:
            return sorted((n for n in names if re.match(pattern, n)), key=figures.number)
        if "META-INF/container.xml" in names and "word/document.xml" not in names:
            return epub_text(z)
        if "word/document.xml" in names:
            for n in ["word/document.xml"] + sorted(n for n in names if re.match(r"word/(footnotes|endnotes)\.xml$", n)):
                add(n)
        elif any(n.startswith("xl/worksheets/") for n in names):
            shared, placed = _shared(z), set()
            for n in numbered(r"xl/worksheets/sheet\d+\.xml$"):
                add(n, f"[feuille {figures.number(n)}]", lambda data: _sheet_text(data, shared, placed))
            rest = [x.strip() for k, x in enumerate(shared) if k not in placed and x.strip()]
            if rest:                                   # feuille trop grande ou abîmée : ses textes ne sont pas perdus
                parts.append("[textes hors des cases]\n" + "\n".join(rest))
        elif any(n.startswith("ppt/slides/") for n in names):
            notes = _slide_notes(z)
            for n in numbered(r"ppt/slides/slide\d+\.xml$"):
                k = figures.number(n)
                add(n, f"[diapositive {k}]")
                if k in notes:
                    add(notes[k], f"[notes de la diapositive {k}]")
        elif "content.xml" in names:
            add("content.xml")
    return "\n\n".join(parts)


def _slide_notes(z: zipfile.ZipFile) -> Dict[int, str]:
    """Les notes du présentateur, diapositive par diapositive : souvent
    l'explication que la diapositive résume."""
    out: Dict[int, str] = {}
    for n in z.namelist():
        m = re.fullmatch(r"ppt/slides/_rels/slide(\d+)\.xml\.rels", n)
        if not m:
            continue
        for r in ElementTree.fromstring(z.read(n)):
            target = posixpath.normpath(posixpath.join("ppt/slides", str(r.get("Target") or "")))
            if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", target) and target in z.namelist():
                out[int(m.group(1))] = target
    return out


def pdf_text(path: str, max_pages: int = 3000, read: Optional[Callable[[bytes], str]] = None,
             tell: Optional[Callable[[str], None]] = None) -> Tuple[str, Dict[str, int]]:
    """Texte d'un PDF, page par page (pypdf) ; une page sans texte à elle
    (scannée) est lue par `read` (reconnaissance de caractères), SCAN_PAGES
    au plus. Rend (texte, pages avec texte / scannées / lues / en tout)."""
    from pypdf import PdfReader

    logging.getLogger("pypdf").setLevel(logging.ERROR)     # police incomplète : la page se lit quand même
    reader = PdfReader(path)
    pages, count = [], {"pages": len(reader.pages), "texte": 0, "scannees": 0, "lues": 0}
    for i, page in enumerate(reader.pages[:max_pages], 1):
        t = (page.extract_text() or "").strip()
        images = figures.scanned(page) if len(t) < figures.SCAN_TEXT and (
            read is None or count["lues"] < SCAN_PAGES) else []
        if images:
            count["scannees"] += 1
            if read is not None:
                if tell is not None:
                    tell(f"page scannée {i} sur {count['pages']}")
                seen = "\n".join(x for x in (read(img).strip() for img in images) if x)
                count["lues"] += 1
                if seen:
                    pages.append(f"[page {i}, scannée]\n{seen}" + (f"\n{t}" if t else ""))
                    continue
        if t:
            count["texte"] += 1
            pages.append(f"[page {i}]\n{t}")
    return "\n\n".join(pages), count


def has_module(name: str) -> bool:
    """Vrai si la bibliothèque Python est installée (sans l'importer)."""
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def tools(env: Optional[Dict[str, str]] = None) -> Dict[str, Any]:
    """Les outils de lecture présents sur ce PC, et ce qu'il manque."""
    env = dict(os.environ if env is None else env)
    vision = (env.get("TG_VISION_MODEL") or "").strip()
    return {
        "pdf": has_module("pypdf"),
        "ocr": has_module("rapidocr_onnxruntime"),
        "vision": bool(vision and (env.get("TG_LLM_LOCAL_URL") or "").strip()),
        "vision_model": vision or None,
        "whisper": has_module("faster_whisper"),
        "whisper_model": (env.get("TG_WHISPER_MODEL") or WHISPER_MODEL).strip(),
        "ffmpeg": bool(shutil.which("ffmpeg")),
    }


_OCR = threading.Lock()              # une lecture d'image à la fois : le moteur est partagé
Piece = Tuple[float, float, float, float, str]   # un texte de l'image : gauche, droite, milieu, hauteur, mots
WIDE_ROWS = 6                        # rangées d'un bord à l'autre (titre, source) autour de deux blocs, au plus


@functools.lru_cache(maxsize=1)
def _ocr_engine() -> Any:
    """Le moteur de reconnaissance de caractères, chargé une fois (6 s sur ce
    PC) puis gardé le temps d'un travail (`ocr_release`)."""
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


def ocr_release() -> None:
    """Rend la mémoire du moteur de reconnaissance, une fois le travail fini."""
    with _OCR:
        _ocr_engine.cache_clear()


def reading_order(found: Sequence[Any]) -> List[str]:
    """Les lignes d'une image dans l'ordre de lecture : les morceaux d'une
    même ligne réunis (une tabulation entre deux cellules éloignées), une page
    à deux colonnes de texte lue colonne par colonne, deux blocs côte à côte
    (la légende d'un graphique, l'encadré voisin) lus l'un après l'autre, une
    ligne vide entre eux. Un élément : [quatre points, texte, confiance]."""
    items = []
    for r in found:
        text = str(r[1]).strip() if len(r) > 1 else ""
        if not text:
            continue
        try:
            xs, ys = [float(p[0]) for p in r[0]], [float(p[1]) for p in r[0]]
        except (TypeError, IndexError, ValueError):
            return [str(x[1]).strip() for x in found if len(x) > 1 and str(x[1]).strip()]   # sans position : tel quel
        items.append((min(xs), max(xs), (min(ys) + max(ys)) / 2, max(1.0, max(ys) - min(ys)), text))
    out: List[str] = []
    for column in _columns(items) if items else []:
        rows: List[List[Piece]] = []
        for x in sorted(column, key=lambda x: x[2]):
            if rows and _same_row(x, rows[-1][0]):
                rows[-1].append(x)
            else:
                rows.append([x])
        for k, block in enumerate(_blocks(rows)):
            if k:
                out.append("")
            for row in block:
                row.sort()
                line = row[0][4]
                for before, x in zip(row, row[1:]):
                    line += (" " if x[0] - before[1] < 1.5 * x[3] else "\t") + x[4]
                out.append(line)
    return out


def _same_row(a: Piece, b: Piece) -> bool:
    return abs(a[2] - b[2]) < 0.5 * min(a[3], b[3])


def _blocks(rows: List[List[Piece]]) -> List[List[List[Piece]]]:
    """Les rangées d'une image en blocs : deux blocs côte à côte sont séparés,
    sous un titre et au-dessus d'une légende qui passent d'un bord à l'autre
    (WIDE_ROWS rangées au plus)."""
    for skip in range(min(WIDE_ROWS, max(0, len(rows) - 2)) + 1):
        for top in range(skip + 1):
            bottom = len(rows) - (skip - top)
            band = rows[top:bottom]
            cut = _gutter([x for row in band for x in row])
            if cut is None:
                continue
            left = _blocks([r for r in ([x for x in row if x[0] < cut] for row in band) if r])
            right = _blocks([r for r in ([x for x in row if x[0] >= cut] for row in band) if r])
            left[0] = rows[:top] + left[0]
            return left + right + ([rows[bottom:]] if rows[bottom:] else [])
    return [rows]


def _gutter(items: List[Piece]) -> Optional[float]:
    """Où séparer deux blocs côte à côte : le plus large vide que rien ne
    traverse, avec au moins deux lignes de chaque côté. Si les lignes d'un
    côté répondent à celles de l'autre (à la même hauteur), c'est un tableau :
    None."""
    if len(items) < 4:
        return None
    high = sorted(x[3] for x in items)[len(items) // 2]
    best: Tuple[float, Optional[float]] = (2 * high, None)
    end = min(x[1] for x in items)
    for x in sorted(items):
        if x[0] - end > best[0]:
            cut = (x[0] + end) / 2
            small, big = sorted(([y for y in items if y[0] < cut], [y for y in items if y[0] >= cut]), key=len)
            if len(small) >= 2 and sum(any(_same_row(a, b) for b in big) for a in small) < 0.6 * len(small):
                best = (x[0] - end, cut)
        end = max(end, x[1])
    return best[1]


def _columns(items: List[Piece]) -> List[List[Piece]]:
    """Une page à deux colonnes de texte, coupée à sa gouttière ; sinon tout
    d'un bloc. Un tableau (cellules courtes) reste lu ligne par ligne."""
    lengths = sorted(len(x[4]) for x in items)
    if len(items) < 8 or lengths[len(lengths) // 2] < COLUMN_TEXT:
        return [items]
    left, right = min(x[0] for x in items), max(x[1] for x in items)

    def across(cut: float) -> List[Piece]:
        return [x for x in items if x[0] < cut < x[1]]
    cuts = [left + (right - left) * k / 100 for k in (50, 47, 53, 44, 56, 41, 59, 38, 62, 35, 65)]
    cut = min(cuts, key=lambda c: len(across(c)))          # la gouttière : là où le moins de lignes passent
    a, b, wide = [x for x in items if x[1] <= cut], [x for x in items if x[0] >= cut], across(cut)
    if min(len(a), len(b)) < max(4, len(items) // 4) or len(wide) > max(2, len(items) // 10):
        return [items]
    top = min(x[2] for x in a + b)                         # titres au-dessus des colonnes, puis le reste
    return [[x for x in wide if x[2] <= top], a, b, [x for x in wide if x[2] > top]]


def ocr_text(source: Union[str, bytes]) -> str:
    """Caractères lus dans une image, fichier ou octets (RapidOCR, sur ce PC)."""
    with _OCR:
        result, _elapsed = _ocr_engine()(source)
    return "\n".join(reading_order(result or []))


def vision_text(source: Union[str, bytes], env: Optional[Dict[str, str]] = None,
                post: Optional[Callable[..., Any]] = None, prompt: str = VISION_PROMPT) -> str:
    """Description d'une image, fichier ou octets, par le modèle de vision
    local (Ollama, adresse TG_LLM_LOCAL_URL de ce PC ; aucune IA en ligne).
    `prompt` : la consigne (celle de l'étude regarde un graphique de trading)."""
    env = dict(os.environ if env is None else env)
    url, model = (env.get("TG_LLM_LOCAL_URL") or "").strip(), (env.get("TG_VISION_MODEL") or "").strip()
    if not url or not model:
        return ""
    host = re.sub(r"^https?://", "", url).split("/", 1)[0].rsplit(":", 1)[0].strip("[]").lower()
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("le modèle de vision doit tourner sur ce PC (adresse locale)")
    if isinstance(source, bytes):
        raw, mime = source, "jpeg" if source[:2] == b"\xff\xd8" else "png"
    else:
        with open(source, "rb") as fh:
            raw = fh.read()
        ext = os.path.splitext(source)[1].lower().lstrip(".") or "png"
        mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    data = base64.b64encode(raw).decode("ascii")
    # Sans phase de réflexion : un modèle de vision qui réfléchit est trop lent
    # sur ce PC (même option que modeles.LOCAL_NO_THINKING).
    body = {"model": model, "temperature": 0.1, "reasoning_effort": "none", "max_tokens": VISION_ANSWER,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{data}"}}]}]}
    if post is None:                                   # reçue mot à mot : Rachelle passe d'abord
        return modele_local.background(url, body, timeout=VISION_TIMEOUT)[0].strip()
    reply = post(url, dict(body, stream=False), {}, timeout=VISION_TIMEOUT)
    return str(reply["choices"][0]["message"]["content"]).strip()


def _stamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def media_text(path: str, kind: str, env: Optional[Dict[str, str]] = None,
               run: Callable[..., Any] = quiet) -> str:
    """Transcription d'un audio ou d'une vidéo, horodatée (Whisper sur ce PC).
    FFmpeg extrait la piste son (mono, 16 kHz) ; Whisper reçoit le son déjà
    décodé, sans autre bibliothèque de décodage."""
    env = dict(os.environ if env is None else env)
    import wave

    import numpy as np
    from faster_whisper import WhisperModel

    fd, tmp = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        run(["ffmpeg", "-nostdin", "-y", "-loglevel", "error", "-i", path, "-vn", "-ac", "1",
             "-ar", "16000", "-acodec", "pcm_s16le", tmp], check=True, timeout=MEDIA_TIMEOUT, capture_output=True)
        with wave.open(tmp, "rb") as w:
            audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
        if not audio.size:
            return ""
        model = WhisperModel((env.get("TG_WHISPER_MODEL") or WHISPER_MODEL).strip(), device="cpu",
                             compute_type="int8")
        segments, info = model.transcribe(audio, vad_filter=True)
        lines = [f"[{_stamp(s.start)}] {s.text.strip()}" for s in segments if s.text.strip()]
        head = f"[langue reconnue : {info.language}]" if getattr(info, "language", None) else ""
        return "\n".join([head] + lines if head else lines)
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass


def _pdf(path: str, have: Dict[str, Any], tell: Optional[Callable[[str], None]]) -> Tuple[str, str]:
    """Un PDF : le texte de ses pages, et ses pages scannées quand RapidOCR
    est là ; dit ce qui n'a pas été lu."""
    if not have["pdf"]:
        raise MissingTool("pypdf n'est pas installé (just install)")
    text, n = pdf_text(path, read=ocr_text if have["ocr"] else None, tell=tell)
    if not n["scannees"]:
        return text, "PDF, texte des pages"
    if not have["ocr"]:
        if not text.strip():
            raise MissingTool("PDF sans texte (pages scannées) : RapidOCR à installer pour les lire (docs/ATELIER.md)")
        return text, (f"PDF, texte de {n['texte']} page(s) ; {n['scannees']} page(s) scannée(s) non lue(s) : "
                      "RapidOCR à installer (docs/ATELIER.md)")
    more = f" (les {SCAN_PAGES} premières seulement)" if n["lues"] >= SCAN_PAGES else ""
    return text, f"PDF, texte de {n['texte']} page(s), {n['lues']} page(s) scannée(s) lue(s) par RapidOCR{more}"


def extract(path: str, kind: str, env: Optional[Dict[str, str]] = None,
            tell: Optional[Callable[[str], None]] = None) -> Tuple[str, str]:
    """(texte, comment il a été lu) d'un fichier. Un outil manquant lève
    MissingTool, avec ce qu'il faut installer. `tell` reçoit l'avancement
    d'une longue lecture."""
    have = tools(env)
    if kind in ("texte", "autre"):
        old = OLD_FORMATS.get(os.path.splitext(path)[1].lower())
        if old:
            raise MissingTool(f"format non lu : enregistrez ce fichier en {old}, puis chargez-le de nouveau")
        text = read_text_file(path)
        if kind == "autre" and text.count("\x00") > len(text) // 100:
            raise MissingTool("format inconnu : fichier gardé, mais son texte n'est pas lisible")
        return text, "lu tel quel"
    if kind == "page":
        return html_text(read_text_file(path)), "page web, texte gardé"
    if kind in ("document", "tableur", "diaporama"):
        return office_text(path), "document lu dans son archive"
    if kind == "pdf":
        return _pdf(path, have, tell)
    if kind == "image":
        parts, how = [], []
        if have["ocr"]:
            t = ocr_text(path)
            if t.strip():
                parts.append("[texte lu dans l'image]\n" + t)
            how.append("caractères reconnus (RapidOCR)")
        if have["vision"]:
            try:
                d = vision_text(path, env)
            except Exception as e:
                why = modeles.local_error(e)
                if why not in modeles.RETRYABLE:
                    raise
                raise MissingTool(f"image pas encore décrite ({why})") from None
            if d:
                parts.append("[description par le modèle de vision local]\n" + d)
            how.append(f"décrite par {have['vision_model']} (Ollama, sur ce PC)")
        if not how:
            raise MissingTool("lecture des images à installer : RapidOCR et/ou un modèle de vision "
                              "d'Ollama (docs/ATELIER.md)")
        return "\n\n".join(parts), " ; ".join(how)
    if kind in ("audio", "video"):
        if not have["whisper"]:
            raise MissingTool("transcription à installer : faster-whisper (docs/ATELIER.md)")
        if not have["ffmpeg"]:
            raise MissingTool("FFmpeg introuvable : il extrait la piste son (docs/ATELIER.md)")
        return media_text(path, kind, env), f"transcrit par Whisper ({have['whisper_model']}, sur ce PC)"
    raise MissingTool("format non pris en charge")


class MissingTool(RuntimeError):
    """Il manque un outil de lecture : le fichier est gardé, à relire plus tard."""


# ══════════════════════════════════════════════════════════════════════
# Passages et recherche
# ══════════════════════════════════════════════════════════════════════

def passages(text: str, size: int = PASSAGE) -> List[str]:
    """Le texte découpé en passages d'environ `size` caractères, coupés entre
    deux paragraphes ou deux phrases quand c'est possible."""
    out: List[str] = []
    buf = ""
    for para in re.split(r"\n\s*\n", text or ""):
        para = para.strip()
        while len(para) > size:
            cut = max(para.rfind(". ", 0, size), para.rfind("\n", 0, size))
            cut = cut + 1 if cut > size // 3 else size
            piece, para = para[:cut].strip(), para[cut:].strip()
            if buf:
                out.append(buf)
                buf = ""
            out.append(piece)
        if not para:
            continue
        if buf and len(buf) + len(para) + 2 > size:
            out.append(buf)
            buf = para
        else:
            buf = f"{buf}\n\n{para}" if buf else para
    if buf:
        out.append(buf)
    return out


class Library:
    """La bibliothèque du propriétaire, rangée dans `root`."""

    def __init__(self, root: str = DIR, env: Optional[Dict[str, str]] = None):
        self.root = root
        self.env = env
        self.lock = threading.RLock()
        self._index: Optional[List[Dict[str, Any]]] = None
        self._seen: Optional[Tuple[int, int]] = None   # l'index lu : date et taille
        self._cache: Optional[Tuple[List[Tuple[Dict[str, Any], str, Dict[str, int]]], Dict[str, int]]] = None
        self._cut: Dict[str, Tuple[Any, List[Passage]]] = {}     # par élément : sa marque, ses passages
        self._worker: Optional[threading.Thread] = None
        self.sense: Any = None                         # sa recherche par le sens (vecteurs.Vectors), si l'entraîneur l'a ouverte

    # ---------- Rangement ----------

    def path(self, *parts: str) -> str:
        """Chemin dans la bibliothèque (dossiers créés au besoin)."""
        p = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def entries(self) -> List[Dict[str, Any]]:
        """Les éléments de la bibliothèque, du plus récent au plus ancien.
        L'index est relu dès qu'un autre programme du bot l'a changé (le
        panneau et une commande `atelier` lancée dans un terminal)."""
        with self.lock:
            now = self._stamp()
            if self._index is None or now != self._seen:
                self._index, self._seen, self._cache = self._read(), now, None
            return [dict(e) for e in self._index]

    def _stamp(self, *parts: str) -> Optional[Tuple[int, int]]:
        """Date et taille d'un fichier de la bibliothèque (l'index sinon)."""
        try:
            st = os.stat(os.path.join(self.root, *(parts or ("index.json",))))
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size

    def _read(self) -> List[Dict[str, Any]]:
        """L'index sur le disque : occupé un instant par un autre programme,
        il n'est jamais pris pour une bibliothèque vide."""
        items = autonomy.read_to_rewrite(os.path.join(self.root, "index.json")).get("items")
        return list(items) if isinstance(items, list) else []

    def _save(self, items: List[Dict[str, Any]]) -> None:
        autonomy.write_json(self.path("index.json"), {"items": items})
        self._index, self._seen, self._cache = items, self._stamp(), None

    def _update(self, eid: str, **fields: Any) -> Optional[Dict[str, Any]]:
        with self.lock:
            items = self.entries()
            for e in items:
                if e["id"] == eid:
                    e.update(fields)
                    self._save(items)
                    return e
            return None

    def get(self, eid: str) -> Optional[Dict[str, Any]]:
        """Un élément par son identifiant."""
        return next((e for e in self.entries() if e["id"] == eid), None)

    def text_of(self, eid: str) -> str:
        """Le texte extrait d'un élément ("" s'il n'a pas encore été lu)."""
        if not re.fullmatch(r"[0-9a-f]{12}", eid or ""):
            return ""
        try:
            with open(os.path.join(self.root, "textes", f"{eid}.txt"), encoding="utf-8") as fh:
                return fh.read()
        except OSError:
            return ""

    def _new(self, **fields: Any) -> Dict[str, Any]:
        e = {"id": uuid.uuid4().hex[:12], "added": time.time(), "status": "en attente", "chars": 0,
             "passages": 0, "how": "", "error": "", "note": ""}
        e.update(fields)
        with self.lock:
            self._save([e] + self.entries())
        return e

    def _write_text(self, eid: str, text: str) -> Dict[str, Any]:
        with open(self.path("textes", f"{eid}.txt"), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        return {"chars": len(text), "passages": len(passages(text))}

    # ---------- Ajouts ----------

    def add_file(self, src: str, name: str, note: str = "") -> Dict[str, Any]:
        """Range un fichier reçu (déplacé depuis `src`) ; son texte sera lu
        par `process`. Un fichier identique déjà rangé n'est pas doublé."""
        name = safe_name(name)
        h = hashlib.sha256()
        with open(src, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        digest = h.hexdigest()
        same = next((e for e in self.entries() if e.get("sha256") == digest), None)
        if same:
            os.remove(src)
            return dict(same, duplicate=True)
        eid = uuid.uuid4().hex[:12]
        stored = f"{eid}-{name}"
        shutil.move(src, self.path("fichiers", stored))
        e = {"id": eid, "added": time.time(), "status": "en attente", "chars": 0, "passages": 0,
             "how": "", "error": "", "note": str(note or "")[:500], "name": name, "kind": kind_of(name),
             "size": os.path.getsize(self.path("fichiers", stored)), "sha256": digest, "file": stored}
        with self.lock:
            self._save([e] + self.entries())
        return e

    def add_text(self, title: str, text: str) -> Dict[str, Any]:
        """Une note tapée dans le panneau : lue aussitôt."""
        text = str(text or "").strip()[:MAX_TEXT]
        if not text:
            raise ValueError("texte vide")
        e = self._new(name=(str(title or "").strip() or text.splitlines()[0])[:120], kind="note",
                      size=len(text.encode("utf-8")))
        return self._update(e["id"], status="lu", how="tapé dans le panneau", **self._write_text(e["id"], text)) or e

    def add_lesson(self, question: str, answer: str) -> Dict[str, Any]:
        """Une leçon : quand on pose cette question (ou une très proche),
        Rachelle répond par votre réponse."""
        q, a = str(question or "").strip()[:1000], str(answer or "").strip()[:8000]
        if not q or not a:
            raise ValueError("il faut une question et une réponse")
        if len(words(q)) < 1:
            raise ValueError("question trop vague : employez quelques mots précis")
        e = self._new(name=q[:120], kind="lecon", question=q, size=len((q + a).encode("utf-8")))
        return self._update(e["id"], status="lu", how="leçon du propriétaire",
                            **self._write_text(e["id"], f"Question : {q}\nRéponse : {a}")) or e

    def add_course(self, title: str, text: str, url: str = "", theme: str = "") -> Dict[str, Any]:
        """Un cours du programme d'études (trendguard/cursus.py), lu sur le web
        public par le bot. Le même sujet remplace l'ancien cours (relecture)."""
        text = str(text or "").strip()[:MAX_TEXT]
        if not text:
            raise ValueError("texte vide")
        name = ("Cours : " + str(title or "").strip())[:160]
        with self.lock:
            old = next((e for e in self.entries() if e.get("kind") == "cours" and e.get("name") == name), None)
            if old is not None:
                return self._update(old["id"], read_at=time.time(), url=url, theme=theme or old.get("theme", ""),
                                    **self._write_text(old["id"], text)) or old
            e = self._new(name=name, kind="cours", url=url, theme=theme, status="lu",
                          how="étudié par le bot (programme)", size=len(text.encode("utf-8")), read_at=time.time())
            return self._update(e["id"], **self._write_text(e["id"], text)) or e

    def add_derived(self, kind: str, name: str, text: str, source: str, url: str = "",
                    **meta: Any) -> Dict[str, Any]:
        """Ce que le bot a appris d'un document `source` : synthèse, page du
        web, vidéo, avis d'une IA. Le même (genre, source, adresse ou nom)
        remplace l'ancien : une nouvelle lecture met à jour, sans doubler."""
        if kind not in DERIVED:
            raise ValueError(f"genre inconnu : {kind}")
        text = str(text or "").strip()[:MAX_TEXT]
        if not text:
            raise ValueError("texte vide")
        name = str(name or "")[:160]
        key = url or name
        with self.lock:
            old = next((e for e in self.entries() if e.get("kind") == kind and e.get("source") == source
                        and (e.get("url") or e.get("name")) == key), None)
            if old is not None:
                return self._update(old["id"], name=name, read_at=time.time(), **meta,
                                    **self._write_text(old["id"], text)) or old
            e = self._new(name=name, kind=kind, source=source, url=url, status="lu", how="appris par le bot",
                          size=len(text.encode("utf-8")), read_at=time.time(), **meta)
            return self._update(e["id"], **self._write_text(e["id"], text)) or e

    def set_nature(self, eid: str, nature: str) -> Optional[Dict[str, Any]]:
        """Votre choix : ce qu'est un contenu (identification.NATURES ; "" :
        le bot en juge)."""
        return self._update(eid, nature=nature)

    def remove(self, eid: str) -> bool:
        """Retire un élément, ses fichiers et ce que le bot en avait appris."""
        with self.lock:
            items = self.entries()
            e = next((x for x in items if x["id"] == eid), None)
            if e is None:
                return False
            gone = {eid} | {x["id"] for x in items if x.get("source") == eid}
            for x in items:
                if x["id"] not in gone:
                    continue
                for p in (os.path.join(self.root, "fichiers", x.get("file") or ""),
                          os.path.join(self.root, "textes", f"{x['id']}.txt"), os.path.join(self.root, SENSE, f"{x['id']}.npz")):
                    if os.path.isfile(p):
                        os.remove(p)
            self._save([x for x in items if x["id"] not in gone])
            return True

    # ---------- Lecture ----------

    def process(self, eid: str) -> Optional[Dict[str, Any]]:
        """Lit le texte d'un fichier rangé (peut être long : audio, vidéo)."""
        e = self.get(eid)
        if e is None or not e.get("file"):
            return e
        self._update(eid, status="lecture en cours", error="", how="", started=time.time())
        try:
            text, how = extract(os.path.join(self.root, "fichiers", e["file"]), e["kind"], self.env,
                                lambda where: self._update(eid, how=where))
        except MissingTool as m:
            return self._update(eid, status="à relire", error=str(m))
        except Exception as x:                                    # fichier abîmé, outil en échec
            return self._update(eid, status="erreur", error=mw.friendly_error(x))
        text = text.strip()
        if not text:
            return self._update(eid, status="vide", how=how, error="aucun texte trouvé")
        return self._update(eid, status="lu", how=how, read_at=time.time(), **self._write_text(eid, text))

    def pending(self) -> List[str]:
        """Les fichiers qui attendent d'être lus (dont ceux interrompus)."""
        return [e["id"] for e in reversed(self.entries())
                if e.get("file") and e["status"] in ("en attente", "lecture en cours")]

    def retry(self, eid: str) -> Optional[Dict[str, Any]]:
        """Remet un fichier en file (après installation d'un outil)."""
        e = self._update(eid, status="en attente", error="")
        self.start()
        return e

    def start(self) -> bool:
        """Lance la lecture des fichiers en attente dans un fil à part (un à
        la fois). Vrai si un fil a démarré."""
        with self.lock:
            if self._worker is not None and self._worker.is_alive():
                return False
            if not self.pending():
                return False
            self._worker = threading.Thread(target=self._work, name="atelier-lecture", daemon=True)
            self._worker.start()
            return True

    def _work(self) -> None:
        try:
            while True:
                todo = self.pending()
                if not todo:
                    return
                self.process(todo[0])
        finally:
            ocr_release()

    # ---------- Recherche ----------

    def _cut_of(self, e: Dict[str, Any]) -> Tuple[Any, List[Passage]]:
        """Les passages d'un élément (d'une leçon, sa question), redécoupés
        seulement si son texte a changé. Sans aucun passage, il est relu à
        chaque fois : Windows a pu refuser la lecture un instant."""
        lesson = e.get("kind") == "lecon"
        mark = str(e.get("question") or "") if lesson else self._stamp("textes", f"{e['id']}.txt")
        known = self._cut.get(e["id"])
        if known is not None and known[0] == mark and known[1]:
            return known
        counted = ((chunk, collections.Counter(map(sys.intern, words(chunk))))          # 85 000 mots, 11 750 passages
                   for chunk in ([mark] if lesson else passages(self.text_of(e["id"]))))
        return mark, [(chunk, tf) for chunk, tf in counted if tf]

    def _corpus(self) -> Tuple[List[Tuple[Dict[str, Any], str, Dict[str, int]]], Dict[str, int]]:
        """Tous les passages, et combien de passages contiennent chaque mot.
        L'apprentissage change l'index toutes les vingt minutes : relire
        alors toute la bibliothèque coûtait plus d'une seconde à la question
        suivante (344 éléments, 10 600 passages, le 24/12/2026)."""
        with self.lock:
            if self._cache is not None and self._seen == self._stamp():
                return self._cache
            read = [e for e in self.entries() if e.get("status") == "lu"]
            self._cut = {e["id"]: self._cut_of(e) for e in read}
            docs = [(e, chunk, tf) for e in read for chunk, tf in self._cut[e["id"]][1]]
            df: collections.Counter[str] = collections.Counter()
            for _e, _chunk, tf in docs:
                df.update(tf.keys())
            self._cache = (docs, df)
            return self._cache

    def search(self, query: str, k: int = 4, kinds: Optional[Tuple[str, ...]] = None) -> List[Dict[str, Any]]:
        """Les passages les plus proches de `query` (mots en commun, pondérés
        par leur rareté), du meilleur au moins bon. `score` : part des mots de
        la question retrouvés (0 à 1), pondérée par leur rareté."""
        q = set(words(query))
        if not q:
            return []
        docs, df = self._corpus()
        n = max(1, len(docs))
        idf = {w: math.log(1 + n / (1 + df.get(w, 0))) for w in q}
        total = sum(idf.values()) or 1.0
        scored = []
        for e, chunk, tf in docs:
            if kinds and e.get("kind") not in kinds:
                continue
            hit = [w for w in q if w in tf]
            if not hit:
                continue
            cover = sum(idf[w] for w in hit) / total
            dense = sum(min(tf[w], 5) for w in hit) / (5 * len(q))
            scored.append((cover + 0.1 * dense, e, chunk))
        scored.sort(key=lambda x: -x[0])
        out, seen = [], set()
        for score, e, chunk in scored:
            key = (e["id"], chunk[:80])
            if key in seen:
                continue
            seen.add(key)
            out.append({"id": e["id"], "name": e.get("name", ""), "kind": e.get("kind", ""),
                        "text": chunk, "score": round(min(1.0, score), 3)})
            if len(out) >= k:
                break
        return out

    def nearest(self, query: str, k: int = 4, kinds: Optional[Tuple[str, ...]] = None, also: str = "") -> List[Dict[str, Any]]:
        """Les passages qui répondent à `query` : ceux que le réseau de
        DeepMind rapproche d'elle (`sense`), même sans un mot en commun, puis
        ceux qui en reprennent les mots (`search`), ou ceux de `also` (la même
        question dans une autre langue). Sans ce réseau, les mots seuls."""
        found: List[Dict[str, Any]] = self.sense.near(query, k, kinds) if self.sense is not None else []
        known = {(p["id"], p["text"][:80]) for p in found}
        return (found + [p for p in self.search(f"{query} {also}".strip(), k, kinds) if (p["id"], p["text"][:80]) not in known])[:k]

    def rarity(self) -> Tuple[Dict[str, int], int]:
        """Pour chaque mot, le nombre de passages qui le contiennent, et le
        nombre de passages : un mot rare dit mieux le sujet d'un texte."""
        docs, df = self._corpus()
        return df, len(docs)

    def lesson_for(self, question: str, threshold: float = 0.75) -> Optional[Dict[str, Any]]:
        """La leçon qui répond à cette question, si elle est assez proche."""
        best = self.search(question, 1, kinds=("lecon",))
        if not best or best[0]["score"] < threshold:
            return None
        text = self.text_of(best[0]["id"])
        answer = text.split("Réponse :", 1)[1].strip() if "Réponse :" in text else text
        e = self.get(best[0]["id"]) or {}
        return {"id": best[0]["id"], "question": e.get("question", ""), "answer": answer,
                "added": e.get("added"), "score": best[0]["score"]}

    def summary(self) -> Dict[str, Any]:
        """Combien d'éléments, par famille et par état, et la place prise."""
        items = self.entries()
        by_kind: Dict[str, int] = {}
        by_status: Dict[str, int] = {}
        for e in items:
            by_kind[e.get("kind", "autre")] = by_kind.get(e.get("kind", "autre"), 0) + 1
            by_status[e["status"]] = by_status.get(e["status"], 0) + 1
        return {"count": len(items), "kinds": by_kind, "statuses": by_status,
                "bytes": sum(int(e.get("size") or 0) for e in items),
                "passages": sum(int(e.get("passages") or 0) for e in items if e["status"] == "lu")}


def inbox(root: str = DIR) -> str:
    """Dossier où le panneau reçoit un fichier avant de le ranger."""
    p = os.path.join(root, "arrivee")
    os.makedirs(p, exist_ok=True)
    return p


def receive(stream: Any, length: int, root: str = DIR, chunk: int = 1 << 20) -> str:
    """Écrit `length` octets lus dans `stream` (un envoi du panneau) dans un
    fichier d'arrivée ; renvoie son jeton. Un envoi incomplet est effacé."""
    token = uuid.uuid4().hex
    path = os.path.join(inbox(root), token)
    left = length
    try:
        with open(path, "wb") as fh:
            while left > 0:
                data = stream.read(min(chunk, left))
                if not data:
                    raise ValueError("envoi interrompu")
                fh.write(data)
                left -= len(data)
    except BaseException:
        if os.path.exists(path):
            os.remove(path)
        raise
    return token


def received(token: str, root: str = DIR) -> str:
    """Chemin d'un fichier d'arrivée d'après son jeton (refusé s'il n'existe
    pas : un jeton ne désigne jamais un autre fichier du PC)."""
    if not re.fullmatch(r"[0-9a-f]{32}", str(token or "")):
        raise ValueError("jeton d'envoi invalide")
    path = os.path.join(inbox(root), token)
    if not os.path.isfile(path):
        raise ValueError("fichier reçu introuvable")
    return path


def _files_in(paths: List[str]) -> List[str]:
    """Les fichiers désignés : un fichier, ou tous ceux d'un dossier (et de
    ses sous-dossiers), fichiers cachés exclus."""
    out: List[str] = []
    for p in paths:
        if os.path.isdir(p):
            for d, dirs, names in os.walk(p):
                dirs[:] = sorted(x for x in dirs if not x.startswith("."))
                out += [os.path.join(d, n) for n in sorted(names) if not n.startswith(".")]
        elif os.path.isfile(p):
            out.append(p)
        else:
            print(f"⚠ introuvable : {p}")
    return out


def add_copies(lib: Library, paths: List[str], note: str = "",
               say: Callable[[str], None] = print) -> List[Dict[str, Any]]:
    """Copie des fichiers du PC dans la bibliothèque (les originaux ne sont
    ni déplacés ni modifiés) et les lit aussitôt, un par un."""
    done = []
    for f in _files_in(paths):
        size = os.path.getsize(f)
        if size > MAX_UPLOAD:
            say(f"✗ {f} : trop volumineux (2 Go au plus)")
            continue
        token = uuid.uuid4().hex
        tmp = os.path.join(inbox(lib.root), token)
        shutil.copyfile(f, tmp)
        e = lib.add_file(tmp, os.path.basename(f), note)
        if e.get("duplicate"):
            say(f"= {e['name']} : déjà dans la bibliothèque")
            done.append(e)
            continue
        say(f"… {e['name']} ({KIND_FR.get(e['kind'], e['kind'])}) : lecture en cours")
        e = lib.process(e["id"]) or e
        mark = "✓" if e["status"] == "lu" else "✗"
        say(f"{mark} {e['name']} : {e['status']}" + (f", {e['passages']} passage(s)" if e["status"] == "lu" else "")
            + (f" — {e['error']}" if e.get("error") else ""))
        done.append(e)
    return done


def main(argv: Optional[List[str]] = None) -> int:
    """`atelier` dans le terminal : [etat] | ajouter <fichiers ou dossiers> |
    lecon <question> <réponse> | texte <titre> <texte> | chercher <mots> |
    relire | apprendre (un cycle) | continu (jusqu'à Ctrl+C) | progres |
    etudier <élément> (treize agents : comprendre, vérifier, rejouer, juger ;
    `strategie` : même commande) | idees (celles déjà essayées sur la règle du
    bot)."""
    import argparse

    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Atelier : bibliothèque du propriétaire, lue sur ce PC sans IA en ligne")
    ap.add_argument("action", nargs="?", default="etat",
                    choices=["etat", "ajouter", "lecon", "texte", "chercher", "relire", "apprendre", "continu",
                             "progres", "etudier", "strategie", "idees"])
    ap.add_argument("args", nargs="*")
    ap.add_argument("--note", default="", help="note jointe aux fichiers ajoutés")
    a = ap.parse_args(argv)
    lib = Library()
    if a.action == "ajouter":
        if not a.args:
            ap.error("indiquez au moins un fichier ou un dossier")
        add_copies(lib, a.args, a.note)
    elif a.action == "lecon":
        if len(a.args) != 2:
            ap.error('lecon "<question>" "<réponse>"')
        lib.add_lesson(*a.args)
        print("✓ Leçon apprise : Rachelle répondra ainsi à cette question.")
    elif a.action == "texte":
        if len(a.args) != 2:
            ap.error('texte "<titre>" "<texte>"')
        e = lib.add_text(*a.args)
        print(f"✓ Texte gardé : {e['passages']} passage(s).")
    elif a.action == "chercher":
        q = " ".join(a.args)
        lesson = lib.lesson_for(q)
        if lesson:
            print(f"🎓 Leçon : {lesson['answer']}\n")
        for p in lib.search(q, 6) or []:
            print(f"— {p['name']} ({round(p['score'] * 100)} %)\n{p['text'][:600]}\n")
        if not lesson and not lib.search(q, 1):
            print("Rien trouvé dans la bibliothèque pour cette question.")
    elif a.action in ("apprendre", "continu", "progres"):
        from . import cadence
        cadence.learn_main(lib, a.action)
    elif a.action in ("etudier", "strategie"):
        from . import etude
        return etude.cli(lib, " ".join(a.args))
    elif a.action == "idees":
        from . import etude
        return etude.show_ideas(lib)
    elif a.action == "relire":
        todo = [e["id"] for e in lib.entries() if e["status"] in ("à relire", "erreur", "vide", "en attente")]
        for eid in reversed(todo):
            e = lib.process(eid) or {}
            print(f"{'✓' if e.get('status') == 'lu' else '✗'} {e.get('name')} : {e.get('status')} {e.get('error') or ''}")
    s, t = lib.summary(), tools()
    print(f"\nBibliothèque : {s['count']} élément(s), {s['passages']} passage(s) retenu(s), dossier {lib.root}")
    print("Lecture sur ce PC : " + ", ".join(f"{'✓' if t[k] else '✗'} {k}" for k in ("pdf", "ocr", "vision", "whisper", "ffmpeg")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
