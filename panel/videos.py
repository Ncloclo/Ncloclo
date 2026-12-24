"""Page « Vidéos » du panneau (docs/VIDEOS.md) : chercher sur YouTube avec votre
clé, lire une vidéo au bon moment dans son lecteur officiel, garder vos moments
clés. La clé reste sur ce PC : la page ne la reçoit jamais, elle demande au
panneau, qui demande à YouTube."""

from __future__ import annotations

import json
import re
import urllib.parse
from typing import Any, Dict, List, Mapping, Optional

from trendguard import youtube
from trendguard.videos import Moments

COMMAND = ".venv\\Scripts\\python trendguard_bot.py videos cle"
NOTES = [
    "YouTube ne donne le texte parlé d'une vidéo qu'à son auteur : la recherche lit les titres, les descriptions et les "
    "moments écrits par l'auteur, jamais ce qui est dit.",
    "Aucune vidéo n'est téléchargée : elle est lue chez YouTube, dans son lecteur officiel. Titres et descriptions sont "
    "effacés de ce PC au bout de 30 jours, ou relus ; vos moments clés restent.",
    "Une vidéo de trading n'est pas une preuve : aucune ne change la règle du bot.",
]


class VideoDesk:
    """Ce que la page demande : l'état, une recherche ou un lien, un moment à
    garder ou à retirer."""

    def __init__(self, client: Optional[youtube.Client] = None, moments: Optional[Moments] = None):
        self.client, self.moments = client or youtube.Client(), moments or Moments()

    def _card(self, sheet: Mapping[str, Any], query: str = "", start: int = 0) -> Dict[str, Any]:
        """Une vidéo pour la page, avec ses moments qui parlent de `query`."""
        marks = list(sheet["chapters"])
        keep = {k: sheet[k] for k in ("id", "title", "channel", "channel_id", "published", "seconds", "live", "text")}
        return {**keep, "chapters": marks, "matches": youtube.matching(marks, query) if query else [], "start": start,
                "why_not": youtube.why_not(sheet, self.client.country()), "url": youtube.url(sheet["id"], start)}

    def view(self) -> Dict[str, Any]:
        """L'état de la page : clé saisie ou non (jamais la clé), recherches
        restantes, vos moments avec le titre de leur vidéo s'il est connu."""
        self.client.tidy()
        rows = self.moments.all()
        known = self.client.known(m["video"] for m in rows)
        return {"key": bool(self.client.key()), "command": COMMAND, "left": self.client.left(),
                "per_day": youtube.SEARCHES_DAY, "resets_at": self.client.resets_at(), "notes": NOTES,
                "moments": [{**m, "title": (known.get(m["video"]) or {}).get("title", ""),
                             "url": youtube.url(m["video"], m["t"])} for m in rows]}

    def search(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Des mots : une recherche ; un lien YouTube : cette vidéo, prête à
        lire au moment du lien, sans rien compter."""
        q = str(body.get("q") or "").strip()
        target = youtube.link(q)
        if target:
            return {"videos": [self._open(*target)], "left": self.client.left(), "link": True}
        found = self.client.search(q, lang=str(body.get("lang") or ""), order=str(body.get("order") or ""),
                                   length=str(body.get("length") or ""), channel=str(body.get("channel") or ""))
        return {"videos": [self._card(v, q) for v in found], "left": self.client.left(), "link": False}

    def _open(self, video: str, start: int) -> Dict[str, Any]:
        """La fiche d'un lien ; sans clé ou en panne, la vidéo se lit quand
        même, sans titre ni moments."""
        try:
            sheet = self.client.videos([video]).get(video)
        except youtube.Unavailable:
            return {"id": video, "title": "", "channel": "", "channel_id": "", "published": "", "seconds": 0, "live": False,
                    "text": "", "chapters": [], "matches": [], "start": start, "why_not": "", "url": youtube.url(video, start)}
        if sheet is None:
            raise ValueError("YouTube ne trouve plus cette vidéo : elle est privée ou supprimée.")
        return self._card(sheet, start=start)

    def moment(self, body: Mapping[str, Any]) -> Dict[str, Any]:
        """Garde un moment (vidéo, temps, vos mots), ou en retire un."""
        if body.get("remove"):
            self.moments.remove(body["remove"])
        else:
            self.moments.add(body.get("video"), body.get("at"), body.get("label"))
        return self.view()


# ---------- Démonstration ----------

_SAMPLES = (                        # la vidéo d'exemple de Google, puis deux vidéos inventées
    (youtube.SAMPLE, "Exemple : suivre une tendance", "Chaîne d'exemple", "PT21M", "0:00 Introduction\n1:20 Où placer le stop\n"
     "3:05 Le poids des frais\n9:30 Attendre la cassure", True),
    ("demo-video1", "Exemple : le stop suiveur", "Chaîne d'exemple", "PT4M10S", "Sans moment écrit.", True),
    ("demo-video2", "Exemple : lecture réservée à YouTube", "Autre chaîne d'exemple", "PT1H2M", "0:00 Début\n10:00 Le stop",
     False),
)


def _demo_answer(url: str, _timeout: float, _headers: Dict[str, str]) -> bytes:
    """YouTube, imité : aucune requête ne part en démonstration."""
    query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
    if "/search?" in url:
        rows: List[Any] = [{"id": {"videoId": s[0]}} for s in _SAMPLES if "introuvable" not in query["q"][0]]
    else:
        asked = re.split(",", query["id"][0])
        rows = [{"id": i, "snippet": {"title": t, "channelTitle": c, "publishedAt": "2026-12-01T00:00:00Z", "description": d},
                 "contentDetails": {"duration": n}, "status": {"embeddable": ok}} for i, t, c, n, d, ok in _SAMPLES if i in asked]
    return json.dumps({"items": rows}).encode()


def demo_desk() -> VideoDesk:
    """La page en démonstration : rien n'est lu ni écrit hors de la mémoire."""
    moments = Moments("")
    moments.add(youtube.SAMPLE, "1:20", "Où placer le stop")
    return VideoDesk(youtube.Client("", {youtube.KEY: "demonstration"}, _demo_answer), moments)
