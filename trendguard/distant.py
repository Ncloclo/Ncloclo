"""
De votre PC à votre serveur, par SSH (docs/SERVEUR.md) : ouvrir son panneau, lui
envoyer votre essai, en garder une copie ici.

    python trendguard_bot.py serveur ouvrir   compte@adresse
    python trendguard_bot.py serveur envoyer  compte@adresse [--documents] [--remplacer]
    python trendguard_bot.py serveur sauver   compte@adresse [--documents]

SSH chiffre tout et reconnaît le serveur ; Windows, Linux et macOS l'ont déjà.
C'est lui qui demande votre mot de passe ou votre clé, jamais le bot. Aucune clé
de Binance ou d'une IA ne part d'ici : vous les saisissez sur le serveur.
"""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, NamedTuple

import v29

from . import autonomy, demenagement, service, systeme
from .texte import fr

LOCAL_PORT = 8775                              # celui du panneau de ce PC est 8765 : les deux restent ouverts
THERE = 8765                                   # le port du panneau, sur le serveur
SENT = "trendguard_envoi.zip"                  # dans votre dossier personnel, sur le serveur, le temps de l'importer
WHERE = re.compile(r"([A-Za-z_][A-Za-z0-9_.-]{0,31}@)?([A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?|[0-9A-Fa-f:]{2,45})")
ALIVE = ("-o", "ServerAliveInterval=30", "-o", "ServerAliveCountMax=3")
Attend = Callable[..., int]


class Trip(NamedTuple):
    """Ce que vous demandez : le serveur, votre clé SSH, avec ou sans vos
    documents, à la place d'un essai déjà commencé ou non."""
    where: str
    key: str = ""
    documents: bool = False
    replace: bool = False


def ssh(trip: Trip, *options: str) -> List[str]:
    """La commande `ssh` vers ce serveur ; ce qu'il doit exécuter s'ajoute au
    bout. ValueError si l'adresse n'en est pas une (jamais une option de ssh)."""
    program = shutil.which("ssh")
    if not program:
        raise ValueError("SSH manque sur ce PC. Windows : Paramètres ▸ Système ▸ Fonctionnalités facultatives ▸ Client OpenSSH.")
    if not WHERE.fullmatch(trip.where):
        raise ValueError("Écrivez le compte et l'adresse du serveur, comme votre hébergeur les donne : ubuntu@203.0.113.7")
    if trip.key and not os.path.isfile(trip.key):
        raise ValueError(f"Clé SSH introuvable : {trip.key}")
    return [program, *ALIVE, *(["-i", trip.key] if trip.key else []), *options, trip.where]


def _failed(code: int) -> int:
    print("❌ Le serveur n'a pas répondu comme prévu" + (" : SSH n'a pas pu s'y connecter (adresse, compte, clé ?)." if code == 255
                                                       else f" (code {code}) : la cause est écrite ci-dessus."), file=sys.stderr)
    return 1


def open_panel(trip: Trip, attend: Attend = systeme.attended, show: Callable[[str], Any] = webbrowser.open,
               answers: Callable[..., bool] = service.answers) -> int:
    """`ouvrir` : un tunnel chiffré jusqu'au panneau du serveur, puis votre
    navigateur. Ctrl+C le referme ; le bot du serveur, lui, continue."""
    port = next((p for p in range(LOCAL_PORT, LOCAL_PORT + 10) if not systeme.listens("127.0.0.1", p)), 0)
    if not port:
        raise ValueError("Dix tunnels sont déjà ouverts sur ce PC : fermez-en un.")
    command = ssh(trip, "-N", "-L", f"127.0.0.1:{port}:127.0.0.1:{THERE}", "-o", "ExitOnForwardFailure=yes")
    over, url = threading.Event(), f"http://127.0.0.1:{port}"

    def watch() -> None:
        while not over.wait(1.0):
            if answers(port, 5.0):
                print(f"Panneau du serveur : {url} (Ctrl+C pour le fermer ; le bot continue).")
                show(url)
                return
    threading.Thread(target=watch, daemon=True, name="tunnel").start()
    print(f"Tunnel vers {trip.where}…")
    try:
        code = attend(command)
    except KeyboardInterrupt:
        code = 0
    finally:
        over.set()
    return _failed(code) if code == 255 else 0


def send(trip: Trip, attend: Attend = systeme.attended, pack: Callable[..., Any] = demenagement.export) -> int:
    """`envoyer` : votre essai et ce que le bot a appris, en deux temps :
    l'archive d'abord, puis le serveur la met en place (il peut vous demander
    votre mot de passe). Refusée là-bas, elle y reste, et rien n'a changé."""
    copy, install = ssh(trip), ssh(trip, "-t")
    with tempfile.TemporaryDirectory(prefix="trendguard_") as folder:
        path = os.path.join(folder, SENT)
        pack(path, trip.documents)
        print(f"Envoi de {fr(os.path.getsize(path) / 1e6, ',.1f')} Mo à {trip.where} (aucune clé, aucun mot de passe)…")
        with open(path, "rb") as fh:
            code = attend([*copy, f"umask 077 && cat > {SENT}"], stdin=fh)
    if code:
        return _failed(code)
    code = attend([*install, f"trendguard demenager importer {SENT}{' --remplacer' if trip.replace else ''} && rm -f {SENT}"])
    if code:
        return _failed(code)
    print("✅ Le bot du serveur reprend votre essai. Celui de ce PC tourne toujours : arrêtez-le (python trendguard_bot.py "
          "stop, puis autostart off) pour qu'il n'y en ait qu'un.")
    return 0


def save(trip: Trip, attend: Attend = systeme.attended) -> int:
    """`sauver` : une copie du serveur, relue avant de compter, gardée dans les
    sauvegardes de ce PC."""
    folder = os.path.join(v29.FILES_DIR, "sauvegardes")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, f"serveur-{datetime.now(timezone.utc):%Y-%m-%d}.zip")
    draft = target + ".tmp"
    try:
        with open(draft, "wb") as out:
            code = attend([*ssh(trip), f"trendguard demenager exporter -{' --documents' if trip.documents else ''}"], stdout=out)
        if code:
            return _failed(code)
        told = demenagement.check(draft)
        autonomy.replace_file(draft, target)
    finally:
        if os.path.exists(draft):
            os.remove(draft)
    print("\n".join(["Dans la copie :", *demenagement.summary([(f["name"], f["size"]) for f in told["files"]]),
                     f"✅ {target}. La remettre ailleurs : demenager importer."]))
    return 0


ACTIONS: Dict[str, Callable[[Trip], int]] = {"ouvrir": open_panel, "envoyer": send, "sauver": save}


def go(action: str, trip: Trip) -> int:
    """Une de ces actions ; ce qui l'empêche est dit."""
    try:
        return ACTIONS[action](trip)
    except (ValueError, OSError) as e:           # adresse, clé, ssh absent, archive refusée ou abîmée, disque plein
        print(f"❌ {e}", file=sys.stderr)
        return 1
