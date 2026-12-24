"""
YouTube (docs/VIDEOS.md) : le seul client de l'API officielle (YouTube Data API
v3, avec votre clé YOUTUBE_API_KEY), partagé par la page « Vidéos », Rachelle
et l'Atelier.

- Chercher : des mots → des vidéos (titre, chaîne, date, durée), chacune avec
  les moments clés que son auteur a écrits dans sa description (« 3:15 Où
  placer le stop ») ; `matching` retient ceux qui parlent de la question.
- Lire un lien collé : youtu.be, watch, shorts, embed, live, « ?t=1m30s ».
- Compter : YouTube accorde 100 recherches par jour à une clé. Rachelle et
  l'Atelier ont chacun leur part ; le reste, 30 au moins, est à vous.

Règles de YouTube tenues ici : aucune vidéo téléchargée ; ses données (titres,
descriptions) effacées ou relues au bout de 30 jours. Il ne donne le texte parlé
d'une vidéo qu'à son auteur : on cherche donc dans les titres, les descriptions
et les moments écrits, jamais dans ce qui est dit.

La clé part dans un en-tête, pas dans l'adresse : aucune erreur ne peut la
montrer.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse
from datetime import datetime, timedelta
from datetime import time as at_time
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple
from zoneinfo import ZoneInfo

import v29

from . import autonomy, config, documents, profil
from . import market_watch as mw

DIR = os.path.join(v29.FILES_DIR, "data_videos")
FILE = "youtube.json"
KEY = "YOUTUBE_API_KEY"
API = "https://www.googleapis.com/youtube/v3/"
WATCH = "https://www.youtube.com/watch?v="
SAMPLE = "M7lc1UVf-VE"              # la vidéo d'exemple de la documentation de Google : elle vérifie une clé
PACIFIC = ZoneInfo("America/Los_Angeles")   # le compteur de YouTube repart à minuit, à cette heure-là
SEARCHES_DAY = 100                  # recherches par jour et par clé, accordées par YouTube
SHARES = {"atelier": 40, "rachelle": 30}    # leur part du jour, au plus ; le reste est à vous
SEARCH_KEPT = 86_400                # une même recherche, le même jour, n'en coûte qu'une
FRESH = 7 * 86_400                  # une fiche de vidéo est relue après une semaine…
KEPT = 30 * 86_400                  # … et effacée après 30 jours (règle de YouTube)
VIDEOS_MAX = 2_000                  # fiches gardées, au plus
RESULTS = 24
TIMEOUT = 20
TITLE, TEXT, LABEL, MARKS = 200, 600, 120, 80   # longueurs gardées ; moments d'une vidéo, au plus
ORDERS = ("relevance", "date", "viewCount")
LENGTHS = ("any", "short", "medium", "long")
LANGS = ("", "fr", "en")
VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}")
CHANNEL_ID = re.compile(r"UC[A-Za-z0-9_-]{22}")
LINK = re.compile(r"(?:youtube(?:-nocookie)?\.com/(?:watch/?\?(?:[^\s#]*&)?v=|embed/|shorts/|live/|v/)|youtu\.be/)"
                  r"([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])", re.I)
LINK_TIME = re.compile(r"[?&#](?:t|start)=([0-9hms]+)", re.I)
_CLOCK = r"(?<![\d:])(?:\d{1,2}:)?\d{1,3}:[0-5]\d(?![\d:])"
TIMES = re.compile(_CLOCK)
FIRST = re.compile(rf"^\W*({_CLOCK})(?:\s*(?:-|–|—|→|à|to)\s*{_CLOCK})?(.*)$")      # « • [1:23 – 2:10] Le stop »
LAST = re.compile(rf"^(.*?)\W*({_CLOCK})\W*$")                                      # « Le stop ..... 1:23 »
URLS = re.compile(r"(?:https?://|www\.)\S+")
DURATION = re.compile(r"P(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?")
NO_KEY = ("Pas encore de clé YouTube : la recherche en a besoin. Un lien collé se lit sans clé. Pour la saisir : "
          "python trendguard_bot.py videos cle")
# Ce que YouTube répond quand il refuse une clé → ce que cela veut dire, et quoi faire.
REFUSALS = (
    ("not valid", "YouTube ne reconnaît pas cette clé : elle est incomplète, fausse ou supprimée."),
    ("has not been used|is disabled|not.?configured", "« YouTube Data API v3 » n'est pas activée dans le projet Google "
     "Cloud de cette clé. Activez-la (API et services, Bibliothèque), puis réessayez dans quelques minutes."),
    ("referer|referrer", "Cette clé est réservée à des sites web. Dans Google Cloud, mettez « Aucune » comme restriction "
     "d'application."),
    ("ip address", "Cette clé est réservée à d'autres adresses Internet que celle de ce PC. Dans Google Cloud, corrigez sa "
     "restriction d'application."),
    ("android|ios client", "Cette clé est réservée à une application de téléphone. Dans Google Cloud, mettez « Aucune » comme "
     "restriction d'application."),
    ("are blocked", "Cette clé est limitée à d'autres API. Dans Google Cloud, autorisez-la pour « YouTube Data API v3 »."),
)
_LOCK = threading.RLock()           # un seul compteur pour la page, Rachelle et l'Atelier


class Unavailable(ValueError):
    """Une source en ligne (YouTube, ou une de `toile.py`) ne peut pas
    répondre : le message dit pourquoi et quoi faire. `code` : « cle »
    (aucune), « refusee », « quota », « part » (la part du jour de Rachelle ou
    de l'Atelier), « pause » (demandée par le site, ou lectures du jour
    faites), « mots » (rien à lui demander) ou « panne »."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ══════════════════════════════════════════════════════════════════════
# Liens, temps et moments clés
# ══════════════════════════════════════════════════════════════════════

def seconds(text: Any) -> Optional[int]:
    """Un temps en secondes : « 1:02:03 », « 75:30 », « 1h2m3s », « 1h30 »,
    « 2 min », « 90 » ; None si ce n'en est pas un."""
    s = str(text if text is not None else "").strip().lower()
    m = re.fullmatch(r"(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)", s)
    if m:
        hours, minutes = int(m[1] or 0), int(m[2])
        return None if m[1] and minutes > 59 else hours * 3600 + minutes * 60 + int(m[3])
    m = re.fullmatch(r"(\d{1,2})\s*h\s*(\d{1,2})", s)            # « 1h30 » : des minutes
    if m:
        return int(m[1]) * 3600 + int(m[2]) * 60
    m = re.fullmatch(r"(?:(\d{1,2})\s*h)?\s*(?:(\d{1,3})\s*(?:min|mn|m))?\s*(?:(\d{1,6})\s*s?)?", s)
    if not m or not any(m.groups()):
        return None
    return int(m[1] or 0) * 3600 + int(m[2] or 0) * 60 + int(m[3] or 0)


def clock(sec: float) -> str:
    """3723 → « 1:02:03 », 75 → « 1:15 » : comme le lecteur l'affiche."""
    hours, left = divmod(max(0, int(sec)), 3600)
    return f"{hours}:{left // 60:02d}:{left % 60:02d}" if hours else f"{left // 60}:{left % 60:02d}"


def link(text: Any) -> Optional[Tuple[str, int]]:
    """(vidéo, seconde de départ) d'un lien YouTube ; None pour tout autre
    texte. Un identifiant seul n'est pas un lien : « obligations » en a la
    forme."""
    s = str(text or "").strip()
    m = LINK.search(s)
    if m is None:
        return None
    start = LINK_TIME.search(s)
    return m[1], (seconds(start[1]) or 0) if start else 0


def url(video: str, start: int = 0) -> str:
    """L'adresse d'une vidéo sur YouTube, au moment voulu."""
    return WATCH + video + (f"&t={int(start)}s" if start > 0 else "")


def _label(text: str) -> str:
    """Le nom d'un moment, sans lien ni ponctuation de liste."""
    return re.sub(r"\s+", " ", URLS.sub("", text)).strip(" -–—→:;|/·•.,*_~#>)]}([{\t")[:LABEL].strip()


def _marks(line: str) -> List[Tuple[int, str]]:
    """Les moments d'une ligne : le temps devant, derrière, ou plusieurs à la
    suite (« 0:00 Intro 1:20 Le stop 3:05 Fin »)."""
    found = list(TIMES.finditer(line))
    if len(found) > 2:
        ends = [m.start() for m in found[1:]] + [len(line)]
        return [(seconds(m[0]) or 0, _label(line[m.end():end])) for m, end in zip(found, ends)]
    first = FIRST.match(line)
    if first and _label(first[2]):
        return [(seconds(first[1]) or 0, _label(first[2]))]
    last = LAST.match(line) if found else None
    return [(seconds(last[2]) or 0, _label(last[1]))] if last else []


def chapters(description: Any, length: int = 0) -> List[Dict[str, Any]]:
    """Les moments clés que l'auteur a écrits dans la description de sa vidéo,
    [{t, label}]. Une liste qui avance, sous la durée `length` de la vidéo : au
    moins deux lignes si elle part de 0:00, comme les chapitres de YouTube, trois
    sinon ; un horaire isolé (« en direct à 18:30 ») n'en est pas une."""
    runs: List[List[Tuple[int, str]]] = [[]]
    for line in str(description or "").splitlines():
        for t, label in _marks(line.strip()):
            if not label or (length and t >= length):
                continue
            if runs[-1] and t <= runs[-1][-1][0]:            # le temps recule : une autre liste
                runs.append([])
            runs[-1].append((t, label))
    best = max(runs, key=len)
    if len(best) < (2 if best and best[0][0] == 0 else 3):
        return []
    return [{"t": t, "label": label} for t, label in best[:MARKS]]


def _near(a: str, b: str) -> bool:
    """Le même mot, au pluriel près (« stop » et « stops »)."""
    return a == b or (min(len(a), len(b)) >= 4 and abs(len(a) - len(b)) <= 2 and (a.startswith(b) or b.startswith(a)))


def matching(marks: Iterable[Mapping[str, Any]], query: str, n: int = 4) -> List[Dict[str, Any]]:
    """Les moments qui parlent le plus de la question, dans l'ordre de la
    vidéo : ceux dont le nom reprend le plus de ses mots."""
    want = set(documents.words(query))
    scored = []
    for m in marks:
        have = documents.words(str(m.get("label") or ""))
        score = sum(1 for w in want if any(_near(w, h) for h in have))
        if score:
            scored.append((-score, int(m["t"]), dict(m)))
    return [m for _s, _t, m in sorted(sorted(scored, key=lambda x: x[:2])[:n], key=lambda x: x[1])]


# ══════════════════════════════════════════════════════════════════════
# Fiches
# ══════════════════════════════════════════════════════════════════════

def length_of(iso: Any) -> int:
    """« PT1H2M3S » → 3723 ; 0 pour un direct ou une durée illisible."""
    m = DURATION.fullmatch(str(iso or ""))
    return sum(int(v or 0) * k for v, k in zip(m.groups(), (604_800, 86_400, 3600, 60, 1))) if m else 0


def _sheet(item: Any, now: float) -> Optional[Dict[str, Any]]:
    """Ce que le bot garde d'une vidéo ; None si la réponse n'en est pas une."""
    if not isinstance(item, dict) or not VIDEO_ID.fullmatch(str(item.get("id") or "")):
        return None
    sn, details, status = (item.get(k) if isinstance(item.get(k), dict) else {} for k in ("snippet", "contentDetails", "status"))
    region = details.get("regionRestriction") if isinstance(details.get("regionRestriction"), dict) else {}
    text, length = str(sn.get("description") or ""), length_of(details.get("duration"))
    channel = str(sn.get("channelId") or "")
    return {"id": item["id"], "title": str(sn.get("title") or "")[:TITLE], "channel": str(sn.get("channelTitle") or "")[:TITLE],
            "channel_id": channel if CHANNEL_ID.fullmatch(channel) else "", "published": str(sn.get("publishedAt") or "")[:10],
            "seconds": length, "live": str(sn.get("liveBroadcastContent") or "none") != "none",
            "text": text[:TEXT], "chapters": chapters(text, length), "embeddable": status.get("embeddable") is not False,
            "adult": (details.get("contentRating") or {}).get("ytRating") == "ytAgeRestricted",
            "allowed": [str(c) for c in region.get("allowed") or []] if "allowed" in region else None,
            "blocked": [str(c) for c in region.get("blocked") or []], "at": now}


def why_not(sheet: Mapping[str, Any], country: str) -> str:
    """Pourquoi YouTube ne lira pas cette vidéo dans le panneau, ou ""."""
    if sheet.get("embeddable") is False:
        return "Son auteur ne permet la lecture que sur YouTube."
    if sheet.get("adult"):
        return "Réservée aux adultes : YouTube ne la lit que chez lui, avec un compte."
    allowed = sheet.get("allowed")
    if country in (sheet.get("blocked") or []) or (allowed is not None and country not in allowed):
        return "Son auteur ne la montre pas dans votre pays."
    return ""


# ══════════════════════════════════════════════════════════════════════
# Le client
# ══════════════════════════════════════════════════════════════════════

class Client:
    """L'API de YouTube avec votre clé. `root` : le dossier de ce qu'il garde
    ("" : rien sur le disque, pour la démonstration) ; `env` : les réglages (par
    défaut ceux du bot, et une clé saisie pendant qu'il tourne sert aussitôt) ;
    `get(adresse, délai, en-têtes)` : la lecture d'une page."""

    def __init__(self, root: Optional[str] = None, env: Optional[Mapping[str, str]] = None,
                 get: Optional[Callable[[str, float, Dict[str, str]], Any]] = None,
                 clock: Callable[[], float] = time.time):
        self.root = DIR if root is None else root
        self.env, self.clock = env, clock
        self.get = get or mw.http_get
        self._memory: Dict[str, Any] = {}

    # ---------- Clé et pays ----------

    def key(self) -> str:
        """Votre clé, ou "" : celle du fichier .env, relu (elle peut venir
        d'être saisie), sinon celle donnée au lancement."""
        return config.setting_now(KEY, self.env)

    def country(self) -> str:
        return str(profil.profile(self.env)["country"])

    # ---------- Ce qui est gardé ----------

    def _state(self) -> Dict[str, Any]:
        """Compteur du jour, recherches et fiches gardées."""
        st = autonomy.read_to_rewrite(os.path.join(self.root, FILE)) if self.root else self._memory
        for k in ("quota", "searches", "videos"):
            if not isinstance(st.get(k), dict):
                st[k] = {}
        if st["quota"].get("day") != self._day():
            st["quota"] = {"day": self._day()}
        return st

    def _save(self, st: Dict[str, Any]) -> None:
        """Écrit ce qui est gardé, sans les recherches d'hier ni les fiches de
        plus de 30 jours."""
        now = self.clock()
        young = lambda rows, age: {k: v for k, v in rows.items() if now - float(v.get("at") or 0) < age}  # noqa: E731
        st["searches"] = young(st["searches"], SEARCH_KEPT)
        videos = young(st["videos"], KEPT)
        newest = sorted(videos, key=lambda k: float(videos[k]["at"]), reverse=True)[:VIDEOS_MAX]
        st["videos"] = {k: videos[k] for k in newest}
        if self.root:
            os.makedirs(self.root, exist_ok=True)
            autonomy.write_json(os.path.join(self.root, FILE), st)

    def known(self, ids: Iterable[str]) -> Dict[str, Dict[str, Any]]:
        """Les fiches gardées de ces vidéos, sans rien demander à YouTube."""
        with _LOCK:
            rows = self._state()["videos"]
        return {i: rows[i] for i in ids if i in rows and self.clock() - float(rows[i].get("at") or 0) < KEPT}

    def tidy(self) -> None:
        """Efface les fiches de plus de 30 jours, même si plus rien n'est
        cherché ; n'écrit que s'il y en a."""
        with _LOCK:
            st = self._state()
            if any(self.clock() - float(v.get("at") or 0) >= KEPT for v in st["videos"].values()):
                self._save(st)

    # ---------- Compteur ----------

    def _day(self) -> str:
        return datetime.fromtimestamp(self.clock(), PACIFIC).date().isoformat()

    def resets_at(self) -> float:
        """L'instant où YouTube rend les recherches du jour."""
        tomorrow = datetime.fromtimestamp(self.clock(), PACIFIC).date() + timedelta(days=1)
        return datetime.combine(tomorrow, at_time(0), PACIFIC).timestamp()

    def left(self, who: str = "vous") -> int:
        """Recherches encore possibles aujourd'hui pour `who`."""
        with _LOCK:
            q = self._state()["quota"]
        used = {k: int(q.get(k) or 0) for k in ("vous", *SHARES)}
        total = 0 if q.get("full") else max(0, SEARCHES_DAY - sum(used.values()))
        return min(total, max(0, SHARES[who] - used[who])) if who in SHARES else total

    def _take(self, who: str) -> None:
        """Compte une recherche, ou dit qu'il n'en reste plus."""
        with _LOCK:
            if self.left(who) <= 0:
                mine = who in SHARES and self.left() > 0
                raise Unavailable("part" if mine else "quota", "part du jour atteinte, le reste vous est gardé" if mine
                                  else f"Les {SEARCHES_DAY} recherches du jour sont faites. Vos moments clés et les liens "
                                       "collés marchent toujours.")
            st = self._state()
            st["quota"][who] = int(st["quota"].get(who) or 0) + 1
            self._save(st)

    # ---------- Lectures ----------

    def _call(self, method: str, params: Mapping[str, Any]) -> Dict[str, Any]:
        """Une réponse de YouTube ; `Unavailable` s'il refuse ou se tait."""
        key = self.key()
        if not key:
            raise Unavailable("cle", NO_KEY)
        try:
            got = json.loads(self.get(API + method + "?" + urllib.parse.urlencode(params), TIMEOUT, {"X-Goog-Api-Key": key}))
        except Exception as e:                         # refus, panne ou réponse illisible : dit en clair
            raise self._refused(e) from None
        return got if isinstance(got, dict) else {}

    def _refused(self, e: Exception) -> Unavailable:
        """La raison d'un refus, dans vos mots."""
        said, status = str(e), mw.http_status(e)
        if status == 429 or "quota" in said.lower():
            with _LOCK:                                # compté ailleurs aussi : plus aucune recherche aujourd'hui
                st = self._state()
                st["quota"]["full"] = True
                self._save(st)
            return Unavailable("quota", "YouTube dit que le quota du jour de cette clé est épuisé.")
        for words, meaning in REFUSALS if status in (400, 401, 403) else ():
            if re.search(words, said, re.I):
                return Unavailable("refusee", meaning)
        if status in (401, 403):
            return Unavailable("refusee", "YouTube refuse cette clé. Vérifiez ses restrictions dans Google Cloud.")
        return Unavailable("panne", f"YouTube ne répond pas ({mw.site_error(e)}).")

    def videos(self, ids: Iterable[str]) -> Dict[str, Dict[str, Any]]:
        """Les fiches de ces vidéos : gardées tant qu'elles ont moins d'une
        semaine, relues ensuite (hors du compte des recherches). Une vidéo
        retirée de YouTube n'y est plus. Sans clé, ou en panne : les fiches
        gardées."""
        want = list(dict.fromkeys(i for i in ids if VIDEO_ID.fullmatch(str(i))))
        known = self.known(want)
        old = [i for i in want if i not in known or self.clock() - float(known[i]["at"]) > FRESH]
        got: Dict[str, Dict[str, Any]] = {}
        try:
            for k in range(0, len(old), 50):
                answer = self._call("videos", {"part": "snippet,contentDetails,status", "id": ",".join(old[k:k + 50]),
                                               "maxResults": 50})
                sheets = [_sheet(x, self.clock()) for x in answer.get("items") or []]
                got.update({s["id"]: s for s in sheets if s})
        except Unavailable:
            if not any(i in known for i in want):
                raise
            return {i: known[i] for i in want if i in known}
        if old:
            with _LOCK:
                st = self._state()
                st["videos"] = {**{i: v for i, v in st["videos"].items() if i not in old}, **got}
                self._save(st)
        return {i: got[i] if i in old else known[i] for i in want if i in (got if i in old else known)}

    def search(self, query: str, who: str = "vous", lang: str = "", order: str = "relevance", length: str = "any",
               channel: str = "", n: int = RESULTS) -> List[Dict[str, Any]]:
        """Des mots → les fiches des vidéos trouvées, dans l'ordre de YouTube,
        lisibles dans une page. Une recherche refaite le même jour ne coûte
        rien."""
        q = " ".join(str(query or "").split())[:200]
        if not q:
            raise ValueError("Écrivez ce que vous cherchez.")
        params: Dict[str, Any] = {"part": "snippet", "type": "video", "videoEmbeddable": "true", "safeSearch": "moderate",
                                  "maxResults": n, "q": q, "regionCode": self.country(),
                                  "order": order if order in ORDERS else ORDERS[0], "fields": "items/id/videoId"}
        if length in LENGTHS[1:]:
            params["videoDuration"] = length
        if lang in LANGS[1:]:
            params["relevanceLanguage"] = lang
        if CHANNEL_ID.fullmatch(channel):
            params["channelId"] = channel
        name = json.dumps(params, sort_keys=True, ensure_ascii=False)
        with _LOCK:
            kept = self._state()["searches"].get(name) or {}
        if kept and self.clock() - float(kept.get("at") or 0) < SEARCH_KEPT:
            ids = list(kept["ids"])
        else:
            if not self.key():
                raise Unavailable("cle", NO_KEY)
            self._take(who)
            items = self._call("search", params).get("items") or []
            found = [str((x.get("id") or {}).get("videoId") or "") for x in items if isinstance(x, dict)]
            ids = [i for i in dict.fromkeys(found) if VIDEO_ID.fullmatch(i)]
            with _LOCK:
                st = self._state()
                st["searches"][name] = {"at": self.clock(), "ids": ids}
                self._save(st)
        sheets = self.videos(ids) if ids else {}
        return [sheets[i] for i in ids if i in sheets]


def check(key: str, get: Optional[Callable[[str, float, Dict[str, str]], Any]] = None) -> str:
    """Pourquoi YouTube refuse cette clé, ou "" : une lecture de la vidéo
    d'exemple de Google (hors du compte des recherches)."""
    try:
        Client("", {KEY: key}, get)._call("videos", {"part": "id", "id": SAMPLE})
    except Unavailable as e:
        return str(e)
    return ""
