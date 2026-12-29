"""Ollama, le programme qui fait parler le modèle local de ce PC
(docs/MODELES.md) : l'ouvrir sans fenêtre quand la personne parle au modèle,
charger celui-ci en mémoire, dire où il en est.

Seul Ollama installé sur ce PC est concerné. Un autre serveur compatible
(llama.cpp, vLLM, une machine du réseau) s'ouvre à la main. Les lectures de
fond n'ouvrent jamais Ollama : fermé, il l'a peut-être été exprès, pour
rendre sa mémoire au PC.
"""

from __future__ import annotations

import os
import time
import urllib.parse
from typing import Callable, Dict, Optional

from . import market_watch as mw
from . import modeles, systeme
from .modele_local import up

PORT = 11434
KEEP = "15m"                         # le modèle reste en mémoire après son dernier mot, comme dure une conversation
OPENS = 20.0                         # secondes laissées à Ollama pour répondre une fois lancé (mesuré : 1,7)
LOADS = 240.0                        # … et au modèle pour se charger (mesuré : 74, mémoire du PC presque pleine)
FULL = "la mémoire du PC est trop pleine pour le modèle local : fermez des programmes"
RESERVE = "LLAMA_ARG_CACHE_RAM"      # Mo gardés pour les demandes passées : 8 192 si rien ne le dit (docs/MODELES.md)
ROOM = "1024"                        # … et bien assez pour une conversation (environ 200 Mo par demande)


def base(env: Optional[Dict[str, str]] = None) -> str:
    """L'adresse d'Ollama sur ce PC, ou "" : pas de modèle local, une autre
    machine, ou un autre serveur."""
    provider = modeles.local_provider(os.environ if env is None else env)
    at = urllib.parse.urlsplit(provider.url if provider else "")
    return f"{at.scheme}://{at.netloc}" if at.hostname in ("localhost", "127.0.0.1", "::1") and at.port == PORT else ""


def program() -> str:
    """Le programme d'Ollama installé pour cette session de Windows, ou ""."""
    path = os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs", "Ollama", "ollama app.exe")
    return path if os.name == "nt" and os.path.isfile(path) else ""


def can_open(env: Optional[Dict[str, str]] = None) -> bool:
    """Le bot peut-il ouvrir Ollama lui-même ?"""
    return bool(base(env) and program())


def open_app(env: Optional[Dict[str, str]] = None, sleep: Callable[[float], None] = time.sleep) -> bool:
    """Ollama est-il ouvert ? Fermé, il l'est ici sans fenêtre, comme au
    démarrage de Windows, et l'on attend qu'il réponde. Faux : il faut
    l'ouvrir à la main."""
    if up(env):
        return True
    limit = {RESERVE: os.environ.get(RESERVE) or ROOM}          # le choix de la personne passe avant
    if not can_open(env) or not systeme.open_apart([program(), "--hide", "--fast-startup"], **limit):
        return False
    for _ in range(int(OPENS / 0.5)):
        sleep(0.5)
        if up(env):
            return True
    return False


def loaded(env: Optional[Dict[str, str]] = None) -> Optional[bool]:
    """Le modèle local est-il dans la mémoire du PC ? None : on ne le sait
    pas (Ollama fermé, ou un autre serveur)."""
    at, provider = base(env), modeles.local_provider(os.environ if env is None else env)
    if not at or provider is None:
        return None
    try:
        there = [str(m.get("name") or "") for m in mw.http_json(at + "/api/ps", 2.0).get("models") or []]
    except Exception:                    # fermé à l'instant, ou réponse d'un autre programme : inconnu
        return None
    return provider.model in there or f"{provider.model}:latest" in there


def load(env: Optional[Dict[str, str]] = None) -> str:
    """Charge le modèle dans la mémoire du PC et l'y garde KEEP après son
    dernier mot. "" : il est prêt (un autre serveur que l'Ollama de ce PC s'en
    occupe seul) ; sinon, ce qui l'en empêche."""
    at, provider = base(env), modeles.local_provider(os.environ if env is None else env)
    if not at or provider is None:
        return ""
    try:
        mw.http_post_json(at + "/api/generate", {"model": provider.model, "keep_alive": KEEP}, {}, timeout=LOADS)
    except Exception as e:
        return FULL if "system memory" in str(e) else modeles.local_error(e)
    return ""


def unload(env: Optional[Dict[str, str]] = None) -> bool:
    """Retire le modèle de la mémoire du PC, avec les demandes passées qu'il y
    gardait ; une réponse en cours se termine d'abord, et la prochaine demande
    le rechargera. Faux : ce n'est pas fait (Ollama fermé, autre serveur)."""
    at, provider = base(env), modeles.local_provider(os.environ if env is None else env)
    if not at or provider is None:
        return False
    try:
        mw.http_post_json(at + "/api/generate", {"model": provider.model, "keep_alive": 0}, {}, timeout=OPENS)
    except Exception:                    # fermé à l'instant : sa mémoire est déjà rendue ; sinon, ce sera pour la suite
        return False
    return True
