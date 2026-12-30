"""Éditeur du code source, protégé (page « Atelier » du panneau).

Vous pouvez lire et modifier le code du bot depuis le panneau, avec des
garde-fous :
- seulement depuis ce PC (panneau sur 127.0.0.1) et session ouverte ;
- les fichiers qui gardent l'argent réel (verrous du réel, porte
  d'exécution, autorisations, moteur d'exécution v29) et ceux qui protègent
  cet éditeur sont en lecture seule (PROTECTED) ;
- chaque modification est contrôlée AVANT d'être gardée (syntaxe, Ruff, tests
  du module) : en cas d'échec, le fichier reprend son contenu d'avant ;
- chaque modification gardée est un commit git (« Atelier : … »), annulable
  en un clic ;
- le bot ne modifie jamais son code lui-même (CLAUDE.md) : c'est vous qui
  écrivez, ici ;
- sur un serveur, tout se lit et rien ne se modifie : le code est dans une image
  en lecture seule, que « trendguard maj » remplace (docs/SERVEUR.md).

Le bot et le panneau prennent une modification en compte à leur prochain
démarrage.
"""

from __future__ import annotations

import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import threading
import time
import uuid
from typing import Any, Callable, Dict, List, Optional, Tuple

from trendguard import autonomy, systeme

ROOT = pathlib.Path(__file__).resolve().parent.parent
MAX_FILE = 1_000_000
CHECK_TIMEOUT = 900                     # tests d'un module : 15 min au plus
EXTENSIONS = {".py", ".js", ".mjs", ".css", ".html", ".md", ".json", ".toml", ".yml", ".yaml",
              ".txt", ".cfg", ".ini", ".webmanifest", ".svg", ".gitignore", ".editorconfig", ""}
# Lecture seule : ce qui garde l'argent réel, et ce qui protège cet éditeur.
PROTECTED = (
    "v29/", ".github/", ".git/", ".env",
    "trendguard/porte.py", "trendguard/porte_examen.py", "trendguard/bot_execution.py",
    "trendguard/autorisation.py", "trendguard/deploiement.py", "trendguard/controle.py",
    "trendguard/config.py", "trendguard/acceptation.py", "trendguard/contrats.py", "trendguard/contrats_base.py",
    "trendguard/contrats_ordres.py", "trendguard/contrats_ia.py", "trendguard/contrats_analyse.py",
    "trendguard/contrats_rapports.py",
    "trendguard/cyber.py", "trendguard/politique.py", "trendguard/moteur_risque.py",
    # Porte du réel, règle gelée, arrêt d'urgence, garde du jour, évolution,
    # journaux et mises à jour : un clic du Conseiller ne doit pas les changer.
    "trendguard/chantiers.py", "trendguard/trend_strategy.py", "trendguard/bot.py",
    "trendguard/garde.py", "trendguard/evolution.py", "trendguard/audit.py",
    "trendguard/donnees.py", "trendguard/maintenance.py", "trendguard/realisme.py", "trendguard_bot.py",
    "panel/editeur.py", "panel/atelier.py", "panel/server.py", "panel/security.py",
    "panel/interface.py", "trendguard/garde_fou.py",
)
PROTECTED_WHY = ("lecture seule : ce fichier garde l'argent réel ou protège cet éditeur "
                 "(à modifier hors du panneau, avec une étude et une revue)")
SERVER_WHY = ("lecture seule : sur un serveur, le code vient de GitHub. Modifiez-le depuis votre PC, puis lancez "
              "« trendguard maj » sur le serveur")


def sha(text: str) -> str:
    """Empreinte d'un contenu (pour refuser d'écraser un fichier changé entre-temps)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def is_protected(rel: str) -> bool:
    """Vrai si le fichier est en lecture seule dans l'éditeur."""
    rel = rel.replace("\\", "/")
    return any(rel == p or (p.endswith("/") and rel.startswith(p)) or rel.startswith(p + ".")
               for p in PROTECTED)


class Editor:
    """L'éditeur protégé du dépôt `root` ; `run` lance les commandes (git,
    contrôles), `journal` est le dossier de son historique."""

    def __init__(self, root: pathlib.Path = ROOT, journal: Optional[str] = None,
                 run: Callable[..., Any] = systeme.run, python: str = sys.executable):
        self.root = pathlib.Path(root).resolve()
        self.journal = pathlib.Path(journal or (self.root / "data_atelier" / "editions"))
        self.run = run
        self.python = python
        self.lock = threading.Lock()
        self._found = False                  # git et le dépôt, vus une fois

    # ---------- Commandes ----------

    def _cmd(self, args: List[str], timeout: int = 120) -> Tuple[int, str]:
        try:
            r = self.run(args, cwd=str(self.root), timeout=timeout)
        except subprocess.TimeoutExpired:
            return 1, f"arrêté sans avoir fini, au bout de {timeout} secondes"
        except (OSError, subprocess.SubprocessError) as e:
            return 1, f"lancement impossible ({type(e).__name__})"
        return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()

    def _git(self, *args: str) -> Tuple[int, str]:
        return self._cmd(["git", *args])

    def available(self) -> Tuple[bool, str]:
        """(possible, raison) : il faut git et un dépôt. Vus une fois, c'est
        acquis : la page le redemande toutes les 15 secondes, et chaque git
        lancé ouvrait une fenêtre noire (24/12/2026)."""
        if self._found:
            return True, ""
        if not shutil.which("git"):
            return False, "git est introuvable sur ce PC"
        code, out = self._git("rev-parse", "--is-inside-work-tree")
        if code or out.strip() != "true":
            return False, "le dossier du bot n'est pas un dépôt git"
        self._found = True
        return True, ""

    # ---------- Fichiers ----------

    def _resolve(self, rel: str) -> Tuple[str, pathlib.Path]:
        rel = str(rel or "").replace("\\", "/").strip().lstrip("/")
        if not rel or ".." in rel.split("/") or ":" in rel:
            raise ValueError("chemin invalide")
        full = (self.root / rel).resolve()
        if self.root not in full.parents:
            raise ValueError("chemin hors du dossier du bot")
        if rel not in set(self.tracked()):
            raise ValueError("fichier inconnu : seuls les fichiers du dépôt sont modifiables ici")
        if full.suffix.lower() not in EXTENSIONS:
            raise ValueError("ce type de fichier ne s'édite pas en texte")
        return rel, full

    def tracked(self) -> List[str]:
        """Les fichiers suivis par git (le code du bot, sans .env ni données)."""
        code, out = self._git("ls-files", "-z")
        if code:
            return []
        return sorted(p for p in out.split("\0") if p and not p.startswith(".git/"))

    def frozen(self) -> bool:
        """Le code est-il dans une image en lecture seule (un serveur) ?"""
        return not os.access(self.root, os.W_OK)

    def why_not(self, rel: str) -> str:
        """Pourquoi ce fichier ne se modifie pas ici ; « » s'il se modifie."""
        if self.frozen():
            return SERVER_WHY
        return PROTECTED_WHY if is_protected(rel) else ""

    def files(self) -> List[Dict[str, Any]]:
        """Les fichiers texte du dépôt, avec leur protection."""
        out = []
        for rel in self.tracked():
            if pathlib.PurePosixPath(rel).suffix.lower() not in EXTENSIONS:
                continue
            out.append({"path": rel, "protected": bool(self.why_not(rel))})
        return out

    def read(self, rel: str) -> Dict[str, Any]:
        """Le contenu d'un fichier, son empreinte et sa protection."""
        rel, full = self._resolve(rel)
        if full.stat().st_size > MAX_FILE:
            raise ValueError("fichier trop grand pour l'éditeur (1 Mo au plus)")
        text = full.read_text(encoding="utf-8", errors="replace")
        why = self.why_not(rel)
        return {"path": rel, "content": text, "sha": sha(text), "protected": bool(why), "why": why}

    # ---------- Contrôles ----------

    def checks(self, rel: str, text: str) -> Tuple[bool, List[str]]:
        """Contrôles d'un contenu déjà écrit : (réussis, comptes rendus)."""
        notes: List[str] = []
        ext = pathlib.PurePosixPath(rel).suffix.lower()
        if ext in (".json", ".webmanifest"):
            try:
                json.loads(text)
            except ValueError as e:
                return False, [f"JSON invalide : {e}"]
            notes.append("JSON valide")
        if ext == ".py":
            code, out = self._cmd([self.python, "-m", "py_compile", rel])
            if code:
                return False, ["Python : erreur de syntaxe\n" + out[-2000:]]
            notes.append("syntaxe Python correcte")
            code, out = self._cmd([self.python, "-m", "ruff", "check", rel])
            if code:
                return False, ["Ruff : le code ne respecte pas les règles du projet\n" + out[-3000:]]
            notes.append("Ruff : conforme")
            stem = pathlib.PurePosixPath(rel).stem
            test = f"tests/test_{stem}.py"
            if rel.startswith("tests/") and stem.startswith("test_"):
                test = rel
            if (self.root / test).is_file():
                code, out = self._cmd([self.python, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider",
                                       test], timeout=CHECK_TIMEOUT)
                if code:
                    return False, [f"tests {test} : en échec\n" + out[-3000:]]
                notes.append(f"tests {test} : réussis")
            else:
                notes.append("pas de fichier de tests propre à ce module (lancez just check)")
        if ext in (".js", ".mjs") and shutil.which("node"):
            code, out = self._cmd(["node", "--check", rel])
            if code:
                return False, ["JavaScript : erreur de syntaxe\n" + out[-2000:]]
            notes.append("syntaxe JavaScript correcte")
        return True, notes

    # ---------- Modifier, annuler ----------

    def _entries(self) -> List[Dict[str, Any]]:
        items = autonomy.read_to_rewrite(str(self.journal / "journal.json")).get("items")
        return [x for x in items if isinstance(x, dict)] if isinstance(items, list) else []

    def _log(self, items: List[Dict[str, Any]]) -> None:
        self.journal.mkdir(parents=True, exist_ok=True)
        autonomy.write_json(str(self.journal / "journal.json"), {"items": items[:500]})

    def history(self, n: int = 30) -> List[Dict[str, Any]]:
        """Les dernières modifications, de la plus récente à la plus ancienne."""
        return self._entries()[:n]

    def _apply(self, rel: str, full: pathlib.Path, old: str, new: str, message: str,
               undoes: Optional[str] = None) -> Dict[str, Any]:
        full.write_text(new, encoding="utf-8", newline="")
        ok, notes = self.checks(rel, new)
        if not ok:
            full.write_text(old, encoding="utf-8", newline="")
            return {"ok": False, "message": "Contrôle en échec : rien n'a été gardé, le fichier a repris "
                                            "son contenu d'avant.", "checks": notes}
        title = f"Atelier : {message.strip() or 'modification de ' + rel}"[:200]
        code, out = self._git("add", "--", rel)
        if not code:
            code, out = self._git("commit", "--only", "-m", title, "--", rel)
        if code:
            self._git("reset", "-q", "--", rel)
            full.write_text(old, encoding="utf-8", newline="")
            return {"ok": False, "message": "git a refusé le commit : rien n'a été gardé.",
                    "checks": notes + [out[-2000:]]}
        _c, commit = self._git("rev-parse", "--short", "HEAD")
        eid = uuid.uuid4().hex[:10]
        self.journal.mkdir(parents=True, exist_ok=True)
        (self.journal / f"{eid}.avant").write_text(old, encoding="utf-8", newline="")
        entry = {"id": eid, "at": time.time(), "path": rel, "message": title, "commit": commit.strip(),
                 "before": sha(old), "after": sha(new), "undoes": undoes, "undone": False}
        items = self._entries()
        if undoes:
            for e in items:
                if e["id"] == undoes:
                    e["undone"] = True
        self._log([entry] + items)
        return {"ok": True, "message": f"Gardé (commit {entry['commit']}). Le bot et le panneau le "
                                       "prendront en compte à leur prochain démarrage.",
                "checks": notes, "entry": entry, "sha": sha(new)}

    def save(self, rel: str, content: str, message: str, base: str) -> Dict[str, Any]:
        """Contrôle puis garde une modification (un commit). `base` : empreinte
        du contenu lu, pour ne pas écraser un changement fait entre-temps."""
        with self.lock:
            rel, full = self._resolve(rel)
            why = self.why_not(rel)
            if why:
                raise ValueError(why)
            content = str(content if content is not None else "")
            if len(content.encode("utf-8")) > MAX_FILE:
                raise ValueError("contenu trop grand (1 Mo au plus)")
            old = full.read_text(encoding="utf-8", errors="replace")
            if sha(old) != base:
                raise ValueError("le fichier a changé depuis votre lecture : rouvrez-le avant de modifier")
            if content == old:
                return {"ok": True, "message": "Aucun changement.", "checks": [], "sha": base}
            return self._apply(rel, full, old, content, str(message or ""))

    def undo(self, eid: str) -> Dict[str, Any]:
        """Annule une modification gardée (un nouveau commit, contrôlé lui aussi)."""
        with self.lock:
            e = next((x for x in self._entries() if x["id"] == eid), None)
            if e is None:
                raise ValueError("modification inconnue")
            if e.get("undone"):
                raise ValueError("modification déjà annulée")
            rel, full = self._resolve(e["path"])
            if self.frozen():
                raise ValueError(SERVER_WHY)
            current = full.read_text(encoding="utf-8", errors="replace")
            if sha(current) != e["after"]:
                raise ValueError("le fichier a changé depuis : annulez d'abord les modifications plus récentes")
            try:
                old = (self.journal / f"{eid}.avant").read_text(encoding="utf-8")
            except OSError:
                raise ValueError("contenu d'avant introuvable : annulez par git (git revert)")
            return self._apply(rel, full, current, old, f"annulation de « {e['message'][10:]} »", undoes=eid)
