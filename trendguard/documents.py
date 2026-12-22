"""Bibliothèque du propriétaire : les fichiers, textes et leçons que vous
chargez dans le panneau (page « Atelier »), lus sur ce PC, sans aucune IA en
ligne.

Ce que le bot en fait :
- il en extrait le texte sur place (textes, PDF, Word, Excel, PowerPoint,
  OpenDocument, pages web ; images par reconnaissance de caractères et, si
  vous l'avez installé, par un modèle de vision local d'Ollama ; audio et
  vidéo par Whisper installé sur ce PC, FFmpeg pour la piste son) ;
- il le découpe en passages courts (ils tiennent dans le contexte du modèle
  local) et les retrouve par mots-clés, sans réseau ;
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
import hashlib
import html
import importlib.util
import math
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unicodedata
import uuid
import zipfile
from html.parser import HTMLParser
from typing import Any, Callable, Dict, List, Optional, Tuple
from xml.etree import ElementTree

import v29

from . import autonomy

DIR = os.path.join(v29.APP_DIR, "data_atelier")
MAX_UPLOAD = 2 * 1024 ** 3          # 2 Go par fichier (une vidéo longue)
MAX_TEXT = 1_000_000                # caractères d'une note tapée dans le panneau
MAX_XML = 50 * 1024 ** 2            # partie d'un document Office lue au plus
PASSAGE = 1200                      # caractères d'un passage : tient dans 4 096 jetons
MEDIA_TIMEOUT = 6 * 3600            # transcription d'une vidéo très longue, au plus
VISION_PROMPT = ("1. Recopie tout le texte écrit dans l'image, ligne par ligne.\n"
                 "2. Puis décris l'image en français en deux ou trois phrases (graphiques, objets, "
                 "personnes). N'invente rien.")
WHISPER_MODEL = "small"             # multilingue, ~460 Mo, rapide sur processeur
VISION_MODEL = "qwen2.5vl:3b"       # modèle de vision d'Ollama, ~3 Go, lit le français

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
    "document": (".docx", ".odt"),
    "tableur": (".xlsx", ".ods"),
    "diaporama": (".pptx", ".odp"),
    "pdf": (".pdf",),
    "image": (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"),
    "audio": (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus", ".wma"),
    "video": (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".mpeg", ".mpg", ".3gp"),
}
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
    chaque paragraphe, ligne ou cellule."""
    root = ElementTree.fromstring(data)
    out: List[str] = []

    def walk(node: Any) -> None:
        tag = node.tag.rsplit("}", 1)[-1]
        if node.text and tag in ("t", "v", "p", "span", "h", "s", "a"):
            out.append(node.text)
        for child in node:
            walk(child)
            if child.tail and tag in ("p", "span", "h"):
                out.append(child.tail)
        if tag in ("p", "h", "row", "table-row", "tr", "br"):
            out.append("\n")
        elif tag in ("c", "tab", "table-cell"):
            out.append("\t")

    walk(root)
    return re.sub(r"[ \t]+\n", "\n", "".join(out))


def office_text(path: str) -> str:
    """Texte d'un document Word, Excel, PowerPoint ou OpenDocument, lu dans
    son archive (aucune bibliothèque à installer)."""
    parts: List[str] = []
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if "word/document.xml" in names:
            wanted = ["word/document.xml"] + sorted(n for n in names if re.match(r"word/(footnotes|endnotes)\.xml$", n))
        elif "xl/sharedStrings.xml" in names or any(n.startswith("xl/worksheets/") for n in names):
            wanted = [n for n in names if n == "xl/sharedStrings.xml"]
            wanted += sorted((n for n in names if re.match(r"xl/worksheets/sheet\d+\.xml$", n)),
                             key=lambda n: int(re.findall(r"\d+", n)[-1]))
        elif any(n.startswith("ppt/slides/") for n in names):
            wanted = sorted((n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                            key=lambda n: int(re.findall(r"\d+", n)[-1]))
        else:
            wanted = [n for n in names if n == "content.xml"]
        for n in wanted:
            if z.getinfo(n).file_size > MAX_XML:
                parts.append(f"[partie {n} trop grande : non lue]")
                continue
            parts.append(_xml_text(z.read(n)))
    return "\n\n".join(p.strip() for p in parts if p.strip())


def pdf_text(path: str, max_pages: int = 3000) -> str:
    """Texte d'un PDF, page par page (pypdf)."""
    from pypdf import PdfReader

    reader = PdfReader(path)
    pages = []
    for i, page in enumerate(reader.pages[:max_pages], 1):
        t = (page.extract_text() or "").strip()
        if t:
            pages.append(f"[page {i}]\n{t}")
    return "\n\n".join(pages)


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


def ocr_text(path: str) -> str:
    """Caractères lus dans une image (RapidOCR, sur ce PC)."""
    from rapidocr_onnxruntime import RapidOCR

    result, _elapsed = RapidOCR()(path)
    return "\n".join(str(r[1]) for r in (result or []) if len(r) > 1 and str(r[1]).strip())


def vision_text(path: str, env: Optional[Dict[str, str]] = None,
                post: Optional[Callable[..., Any]] = None, prompt: str = VISION_PROMPT) -> str:
    """Description d'une image par le modèle de vision local (Ollama, adresse
    TG_LLM_LOCAL_URL de ce PC ; aucune IA en ligne). `prompt` : la consigne
    (celle des agents vidéo regarde un graphique de trading)."""
    env = dict(os.environ if env is None else env)
    url, model = (env.get("TG_LLM_LOCAL_URL") or "").strip(), (env.get("TG_VISION_MODEL") or "").strip()
    if not url or not model:
        return ""
    host = re.sub(r"^https?://", "", url).split("/", 1)[0].rsplit(":", 1)[0].strip("[]").lower()
    if host not in ("127.0.0.1", "localhost", "::1"):
        raise ValueError("le modèle de vision doit tourner sur ce PC (adresse locale)")
    with open(path, "rb") as fh:
        data = base64.b64encode(fh.read()).decode("ascii")
    ext = os.path.splitext(path)[1].lower().lstrip(".") or "png"
    mime = "jpeg" if ext in ("jpg", "jpeg") else ext
    # Sans phase de réflexion : un modèle de vision qui réfléchit est trop lent
    # sur ce PC (même option que modeles.LOCAL_NO_THINKING).
    body = {"model": model, "stream": False, "temperature": 0.1, "reasoning_effort": "none",
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/{mime};base64,{data}"}}]}]}
    if post is None:
        from .market_watch import http_post_json as post
    reply = post(url, body, {}, timeout=900)
    return str(reply["choices"][0]["message"]["content"]).strip()


def _stamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def media_text(path: str, kind: str, env: Optional[Dict[str, str]] = None,
               run: Callable[..., Any] = subprocess.run) -> str:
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


def extract(path: str, kind: str, env: Optional[Dict[str, str]] = None) -> Tuple[str, str]:
    """(texte, comment il a été lu) d'un fichier. Un outil manquant lève
    MissingTool, avec ce qu'il faut installer."""
    have = tools(env)
    if kind in ("texte", "autre"):
        text = read_text_file(path)
        if kind == "autre" and text.count("\x00") > len(text) // 100:
            raise MissingTool("format inconnu : fichier gardé, mais son texte n'est pas lisible")
        return text, "lu tel quel"
    if kind == "page":
        return html_text(read_text_file(path)), "page web, texte gardé"
    if kind in ("document", "tableur", "diaporama"):
        return office_text(path), "document lu dans son archive"
    if kind == "pdf":
        if not have["pdf"]:
            raise MissingTool("pypdf n'est pas installé (just install)")
        text = pdf_text(path)
        if text.strip():
            return text, "PDF, texte des pages"
        raise MissingTool("PDF sans texte (pages scannées) : enregistrez les pages en images pour les lire")
    if kind == "image":
        parts, how = [], []
        if have["ocr"]:
            t = ocr_text(path)
            if t.strip():
                parts.append("[texte lu dans l'image]\n" + t)
            how.append("caractères reconnus (RapidOCR)")
        if have["vision"]:
            d = vision_text(path, env)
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
        self._cache: Optional[Tuple[float, List[Tuple[Dict[str, Any], str, Dict[str, int]]], Dict[str, int]]] = None
        self._worker: Optional[threading.Thread] = None

    # ---------- Rangement ----------

    def path(self, *parts: str) -> str:
        """Chemin dans la bibliothèque (dossiers créés au besoin)."""
        p = os.path.join(self.root, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        return p

    def entries(self) -> List[Dict[str, Any]]:
        """Les éléments de la bibliothèque, du plus récent au plus ancien."""
        with self.lock:
            if self._index is None:
                items = autonomy.read_json(os.path.join(self.root, "index.json")).get("items")
                self._index = list(items) if isinstance(items, list) else []
            return [dict(e) for e in self._index]

    def _save(self, items: List[Dict[str, Any]]) -> None:
        autonomy.write_json(self.path("index.json"), {"items": items})
        self._index = items
        self._cache = None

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
                return self._update(old["id"], read_at=time.time(), url=url,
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
                          os.path.join(self.root, "textes", f"{x['id']}.txt")):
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
        self._update(eid, status="lecture en cours", error="", started=time.time())
        try:
            text, how = extract(os.path.join(self.root, "fichiers", e["file"]), e["kind"], self.env)
        except MissingTool as m:
            return self._update(eid, status="à relire", error=str(m))
        except Exception as x:                                    # fichier abîmé, outil en échec
            return self._update(eid, status="erreur", error=f"{type(x).__name__} : {str(x)[:300]}")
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
        while True:
            todo = self.pending()
            if not todo:
                return
            self.process(todo[0])

    # ---------- Recherche ----------

    def _corpus(self) -> Tuple[List[Tuple[Dict[str, Any], str, Dict[str, int]]], Dict[str, int]]:
        with self.lock:
            if self._cache is not None:
                return self._cache[1], self._cache[2]
            docs: List[Tuple[Dict[str, Any], str, Dict[str, int]]] = []
            df: Dict[str, int] = {}
            for e in self.entries():
                if e.get("status") != "lu":
                    continue
                if e.get("kind") == "lecon":
                    chunks = [str(e.get("question") or "")]
                else:
                    chunks = passages(self.text_of(e["id"]))
                for chunk in chunks:
                    tf: Dict[str, int] = {}
                    for w in words(chunk):
                        tf[w] = tf.get(w, 0) + 1
                    if not tf:
                        continue
                    for w in tf:
                        df[w] = df.get(w, 0) + 1
                    docs.append((e, chunk, tf))
            self._cache = (time.time(), docs, df)
            return docs, df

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
    strategie <élément> (agents vidéo : comprendre, rejouer, juger)."""
    import argparse

    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Atelier : bibliothèque du propriétaire, lue sur ce PC sans IA en ligne")
    ap.add_argument("action", nargs="?", default="etat",
                    choices=["etat", "ajouter", "lecon", "texte", "chercher", "relire", "apprendre", "continu",
                             "progres", "strategie"])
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
        from . import assimilation
        assimilation.learn_main(lib, a.action)
    elif a.action == "strategie":
        from . import video_strategie
        return video_strategie.cli(lib, " ".join(a.args))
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
    import sys

    sys.exit(main(sys.argv[1:]))
