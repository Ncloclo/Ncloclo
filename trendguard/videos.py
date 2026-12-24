"""
Vos vidéos YouTube (docs/VIDEOS.md) : la commande qui saisit votre clé, la
recherche, et vos propres moments clés (« à 3:15, il place le stop »).

    python trendguard_bot.py videos cle                   # saisie masquée, vérifiée avant d'être gardée
    python trendguard_bot.py videos chercher trailing stop
    python trendguard_bot.py videos moments [mots]

Un moment à vous, c'est l'identifiant de la vidéo, la seconde et vos mots, dans
data_videos/moments.json, sur ce PC : rien qui vienne de YouTube, et donc rien
à effacer au bout de 30 jours.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

import v29

from . import autonomy, config, youtube
from .texte import jour, jour_heure

FILE = "moments.json"
MOST = 500                           # moments gardés, au plus
_LOCK = threading.Lock()


class Moments:
    """Vos moments clés, gardés dans le dossier `root` ("" : en mémoire, pour
    la démonstration)."""

    def __init__(self, root: Optional[str] = None, clock: Callable[[], float] = time.time):
        self.root, self.clock = youtube.DIR if root is None else root, clock
        self._memory: Dict[str, Any] = {}

    def _path(self) -> str:
        return os.path.join(self.root, FILE)

    def all(self) -> List[Dict[str, Any]]:
        """Tous vos moments, les derniers ajoutés d'abord."""
        got = autonomy.read_json(self._path()) if self.root else self._memory
        rows = got.get("moments") if isinstance(got, dict) else None
        return list(reversed(rows)) if isinstance(rows, list) else []

    def find(self, words: str) -> List[Dict[str, Any]]:
        """Ceux qui parlent de `words` ; tous, sans mots."""
        return youtube.matching(self.all(), words, MOST) if words.strip() else self.all()

    def _rewrite(self, change: Callable[[List[Dict[str, Any]]], List[Dict[str, Any]]]) -> None:
        with _LOCK:
            got = autonomy.read_to_rewrite(self._path()) if self.root else self._memory
            rows = change(got["moments"] if isinstance(got.get("moments"), list) else [])
            if self.root:
                os.makedirs(self.root, exist_ok=True)
                autonomy.write_json(self._path(), {"moments": rows})
            else:
                self._memory = {"moments": rows}

    def add(self, video: Any, at: Any, label: Any) -> Dict[str, Any]:
        """Garde un moment d'une vidéo (identifiant, « 3:15 », vos mots)."""
        start, text = youtube.seconds(at), " ".join(str(label or "").split())[:youtube.LABEL]
        if not youtube.VIDEO_ID.fullmatch(str(video or "")):
            raise ValueError("Choisissez d'abord une vidéo.")
        if start is None:
            raise ValueError("Écrivez le moment comme 3:15 ou 1:02:03.")
        if not text:
            raise ValueError("Dites en quelques mots ce qui se passe à ce moment.")
        row = {"id": uuid.uuid4().hex[:12], "video": str(video), "t": start, "label": text, "at": self.clock()}

        def change(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            if len(rows) >= MOST:
                raise ValueError(f"Vous avez déjà {MOST} moments : retirez-en un d'abord.")
            return [*rows, row]
        self._rewrite(change)
        return row

    def remove(self, mid: Any) -> None:
        """Retire un moment ; déjà retiré : rien à faire."""
        self._rewrite(lambda rows: [r for r in rows if r.get("id") != str(mid)])


def set_key(ask: Optional[Callable[[str], str]] = None, env_path: str = "", check: Callable[[str], str] = youtube.check,
            say: Callable[[str], None] = print) -> int:
    """Saisie masquée de votre clé YouTube : vérifiée auprès de YouTube, puis
    rangée dans .env. Refusée, rien n'est écrit."""
    import getpass
    say("Votre clé YouTube (YouTube Data API v3). Rien ne s'affiche pendant la saisie : collez-la, puis Entrée.")
    key = (ask or getpass.getpass)("Clé YouTube : ").strip()
    if not key:
        say("Aucune clé saisie : rien n'a changé.")
        return 1
    why = config.why_unsafe(key)
    if why:
        say(f"Clé refusée : {why}. Rien n'a été écrit.")
        return 1
    say("Vérification auprès de YouTube…")
    why = check(key)
    if why:
        say(f"Clé non gardée : {why}")
        return 1
    config.set_env_vars(env_path or os.path.join(v29.FILES_DIR, ".env"), {youtube.KEY: key})
    say("Clé vérifiée et rangée sur ce PC (.env). La recherche marche tout de suite dans la page « Vidéos ».")
    return 0


def _show(client: youtube.Client, words: str) -> str:
    """Le résultat d'une recherche, pour le terminal."""
    lines = []
    for v in client.search(words):
        lines.append(f"{v['title']} — {v['channel']}, {jour(v['published'])}, {youtube.clock(v['seconds'])}")
        lines.append("  " + youtube.url(v["id"]))
        lines += [f"  {youtube.clock(m['t'])} {m['label']}" for m in youtube.matching(v["chapters"], words)]
    left = client.left()
    return "\n".join([*(lines or ["Aucune vidéo trouvée."]), "", f"Recherches restantes aujourd'hui : {left} ; de nouveau "
                      f"{youtube.SEARCHES_DAY} le {jour_heure(client.resets_at())} UTC."])


def main(argv: Optional[Sequence[str]] = None, env: Optional[Mapping[str, str]] = None) -> int:
    """`videos cle`, `videos chercher <mots>`, `videos moments [mots]`."""
    ap = argparse.ArgumentParser(prog="videos", description="Vidéos YouTube : clé, recherche, vos moments clés")
    ap.add_argument("action", choices=("cle", "chercher", "moments"))
    ap.add_argument("mots", nargs="*")
    a = ap.parse_args(list(argv) if argv is not None else None)
    words = " ".join(a.mots)
    if a.action == "cle":
        return set_key()
    if a.action == "moments":
        rows = Moments().find(words)
        print("\n".join(f"{youtube.clock(m['t'])} {m['label']} — {youtube.url(m['video'], m['t'])}" for m in rows)
              or "Aucun moment gardé.")
        return 0
    try:
        print(_show(youtube.Client(env=env), words))
    except ValueError as e:
        print(e)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
