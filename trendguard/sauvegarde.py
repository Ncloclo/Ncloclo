"""Sauvegardes de la base du bot (docs/RAPPORT.md) : celle de chaque nuit,
relue comme le ferait le bot et gardée 14 jours ; le contrôle d'intégrité de la
base ; et la commande `restaurer-base`, qui remet la dernière sauvegarde en
place quand la base ne se lit plus.

- Une copie ne prend le nom de la sauvegarde du jour, et n'en pousse dehors une
  ancienne, qu'une fois vérifiée : la dernière sauvegarde est toujours saine.
- Copier un fichier à la place de la base ne suffit pas : une coupure de courant
  laisse à côté d'elle ses dernières écritures (-wal, -shm), que SQLite rejoue
  sur la sauvegarde ; elle redevenait la base abîmée (mesuré le 23/12/2026).
  `restaurer-base` les met de côté avec l'ancienne base ; rien n'est supprimé.
"""

from __future__ import annotations

import contextlib
import glob
import os
import pathlib
import shutil
import sqlite3
import sys
from datetime import datetime
from typing import Any, List, Tuple

import v29

from . import autonomy, donnees
from .systeme import RESTORE, Check, UnreadableState, chk, read_state
from .texte import jour

KEEP = 14                       # sauvegardes gardées, une par jour
FAILED = "ÉCHEC de la restauration d'essai : "
WORKING = ("-wal", "-shm")      # fichiers de travail que SQLite tient à côté d'une base
# Réglages et journaux du bot, sauvegardés avec sa base.
BESIDE = (".selection.json", ".sections.json", ".evolution.json", ".registre.json", ".audit.jsonl", ".modesur.json")
# Votre trading manuel et l'équipe du trading auto : à côté de la base Démo, même en Live.
FICTIVE = (".manuel.json", ".manuel-reperes.json", ".equipe.json", ".auto.json")


def folder(gcfg: Any) -> str:
    """Le dossier des sauvegardes, à côté du verrou du bot."""
    base = autonomy.sidecar(getattr(gcfg, "lock_file", "") or "", "")
    return os.path.join(os.path.dirname(base) if base else v29.FILES_DIR, "sauvegardes")


def backups(gcfg: Any) -> List[str]:
    """Sauvegardes de la base du bot, de la plus ancienne à la plus récente."""
    db = getattr(gcfg, "db_file", "") or ""
    stem = os.path.splitext(os.path.basename(db))[0] if db and db != ":memory:" else ""
    return sorted(glob.glob(os.path.join(folder(gcfg), f"{stem}-????-??-??.db"))) if stem else []


def _read_only(path: str) -> sqlite3.Connection:
    return sqlite3.connect(pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro", uri=True, timeout=10)


def copy_base(source: str, target: str) -> str:
    """Copie une base par SQLite, ses dernières écritures comprises, en un seul
    fichier ; ce que dit son contrôle d'intégrité (« ok » si elle est saine)."""
    _remove(target)
    with contextlib.closing(_read_only(source)) as src, contextlib.closing(sqlite3.connect(target)) as out:
        src.backup(out)
        out.execute("PRAGMA journal_mode=DELETE")      # sans fichiers de travail : elle se relit telle quelle
        return str(out.execute("PRAGMA quick_check").fetchone()[0])


def _remove(path: str) -> None:
    with contextlib.suppress(OSError):
        os.remove(path)


def backup_database(db_file: str, dest: str, day: str, keep: int = KEEP) -> Check:
    """Sauvegarde du jour de la base du bot (et de ses réglages), en gardant
    les 14 dernières. Une copie abîmée ne remplace rien ; une base qui ne se
    lit pas lève `UnreadableState` avant que rien ne soit écrit."""
    label = "Sauvegarde de la base"
    if not db_file or db_file == ":memory:" or not os.path.exists(db_file):
        return chk(label, None, "aucune base à sauvegarder")
    read_state(db_file)
    os.makedirs(dest, exist_ok=True)
    base, stem = os.path.splitext(db_file)[0], os.path.splitext(os.path.basename(db_file))[0]
    target = os.path.join(dest, f"{stem}-{day}.db")
    draft = target + ".tmp"
    try:
        found = copy_base(db_file, draft)
        restored = restore_test(draft) if found == "ok" else FAILED + found[:120]
        if restored.startswith(FAILED):
            return chk(label, False, f"copie abîmée, la précédente est gardée ({restored})",
                       "Vérifiez l'espace disque et relancez le rapport.")
        for ext in WORKING:
            _remove(target + ext)
        autonomy.replace_file(draft, target)
    finally:
        _remove(draft)
    for ext in (*BESIDE, *FICTIVE):
        source = autonomy.of_mode(base + ext, "paper") if ext in FICTIVE else base + ext
        if os.path.exists(source):
            shutil.copy2(source, os.path.join(dest, f"{stem}-{day}{ext}"))
    kept = sorted(glob.glob(os.path.join(dest, f"{stem}-????-??-??.db")))
    for old in kept[:-keep]:
        for p in glob.glob(old[:-3] + "*"):
            _remove(p)
    size = os.path.getsize(target) // 1024
    return chk(label, True, f"faite ({size} Ko, intégrité vérifiée ; {restored}), {min(len(kept), keep)} jour(s) "
               "gardé(s)", action=f"base sauvegardée ({os.path.basename(target)})")


def restore_test(path: str) -> str:
    """Essai de restauration (étape 3, §59) : la sauvegarde est rouverte
    comme le ferait le bot, son état relu et son journal financier vérifié.
    Une sauvegarde jamais relue ne compte pas."""
    try:
        st = read_state(path)
        held = len(((st.get("paper") or {}).get("holdings")) or {})
        with contextlib.closing(donnees.Journal(path, readonly=True)) as j:
            v = j.verify()
    except (UnreadableState, sqlite3.Error, ValueError, OSError) as e:
        return f"{FAILED}{e}"
    if not v["ok"]:
        return FAILED + " ; ".join(v["problems"])
    return (f"restauration essayée : état du bot relu ({held} position(s) paper, "
            f"{len(st.get('trades') or [])} trade(s)), "
            + (f"journal financier intact ({donnees.describe(v)})" if v["schema"] else "sans journal financier"))


def check_database(db_file: str) -> Check:
    """Intégrité de la base du bot, vérifiée par SQLite : une base abîmée est
    un défaut ; une base occupée n'a pas pu être vérifiée."""
    label = "Intégrité de la base"
    if not db_file or db_file == ":memory:" or not os.path.exists(db_file):
        return chk(label, None, "aucune base")
    try:
        with contextlib.closing(_read_only(db_file)) as con:
            res = con.execute("PRAGMA quick_check").fetchone()[0]
    except sqlite3.Error as e:
        lost = UnreadableState(e)
        if not lost.damaged:
            return chk(label, None, f"vérification impossible ({lost.why})")
        res = str(e)
    return chk(label, res == "ok", "base saine" if res == "ok" else f"base abîmée : {res[:120]}",
               "" if res == "ok" else RESTORE)


def restore(gcfg: Any, now: datetime) -> int:
    """Commande `restaurer-base` : la dernière sauvegarde saine prend la place
    d'une base du bot abîmée, vide ou absente. Refusée si le bot est en marche ;
    rien n'est touché si la base est saine."""
    try:
        locks = v29.acquire_instance_locks(gcfg.lock_file, gcfg.db_file)
    except SystemExit as e:
        print(f"❌ {e}\nArrêtez d'abord le bot (python trendguard_bot.py stop), attendez une minute, puis relancez "
              "cette commande.", file=sys.stderr)
        return 1
    try:
        ok, text = _restore(gcfg, now)
    except (OSError, sqlite3.Error) as e:
        ok, text = False, (f"La sauvegarde n'a pas pu être remise ({e}) : rien n'a été modifié. Fermez le panneau, "
                           "vérifiez l'espace disque, puis relancez cette commande.")
    finally:
        v29.release_locks(locks)
    print(("✅ " if ok else "❌ ") + text, file=sys.stdout if ok else sys.stderr)
    return 0 if ok else 1


def _restore(gcfg: Any, now: datetime) -> Tuple[bool, str]:
    """Remet la dernière sauvegarde saine : (fait ou rien à faire, ce qui est
    dit). La copie est vérifiée avant que l'ancienne base ne bouge."""
    db = gcfg.db_file
    try:
        known = bool(read_state(db))
    except UnreadableState as e:
        if not e.damaged:
            return False, f"{e.told} Rien n'a été modifié."
        known = False
    if known and check_database(db)["ok"]:
        return True, "La base du bot est saine : rien à restaurer."
    source = next((p for p in reversed(backups(gcfg)) if not restore_test(p).startswith(FAILED)), "")
    if not source:
        return False, f"Aucune sauvegarde saine dans {folder(gcfg)} : rien n'a été modifié."
    draft, aside = db + ".tmp", f"{os.path.splitext(db)[0]}.abime-{now:%Y-%m-%d-%H%M%S}.db"
    moved: List[str] = []
    try:
        found = copy_base(source, draft)
        if found != "ok":
            raise sqlite3.DatabaseError(found[:120])
        for ext in ("", *WORKING):
            if os.path.exists(db + ext):
                autonomy.replace_file(db + ext, aside + ext)
                moved.append(ext)
        autonomy.replace_file(draft, db)
    except (OSError, sqlite3.Error):
        for ext in moved:                      # l'ancienne base reprend sa place
            autonomy.replace_file(aside + ext, db + ext)
        raise
    finally:
        _remove(draft)
    return True, (f"Base du bot remise en place : sauvegarde du {jour(source[-13:-3])} ({restore_test(db)}).\n"
                  + (f"L'ancienne base est gardée à côté : {os.path.basename(aside)}.\n" if moved else "")
                  + "Ce que le bot a fait depuis cette sauvegarde n'y est plus."
                  + (" En réel, il compare d'abord ses positions avec celles de Binance." if gcfg.run_mode == "live"
                     else "")
                  + " Relancez-le : bouton AUTO du panneau, ou python trendguard_bot.py supervise.")
