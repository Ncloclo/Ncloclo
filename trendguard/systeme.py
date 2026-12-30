"""Accès au système, partagé par le rapport quotidien (report.py) et la
maintenance autonome (maintenance.py) : commandes sans fenêtre, git,
réglages d'alimentation de Windows, état du bot en lecture seule, et forme
commune des constats. Tout accès extérieur passe par `Deps`, remplaçable
dans les tests.
"""

from __future__ import annotations

import contextlib
import json
import os
import pathlib
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

import v29

from . import autonomy
from .markdown import show_report

Check = Dict[str, Any]
GB = 2 ** 30
STATE_KEY = "trendguard"           # l'état du bot dans sa base (table kv)
RESTORE = ("Arrêtez le bot (python trendguard_bot.py stop), puis remettez la dernière sauvegarde : "
           "python trendguard_bot.py restaurer-base.")
RETRY = "Réessayez dans une minute ; si cela dure, redémarrez le PC."
# Ce que SQLite dit d'une base qu'il ne peut pas lire, en français.
DAMAGED, BAD_STATE = "fichier abîmé", "état enregistré abîmé"
REASONS = (("not a database", DAMAGED), ("malformed", DAMAGED), ("locked", "occupée par un autre programme"),
           ("unable to open", "ouverture refusée par le système"), ("disk i/o", "disque en défaut"))


def chk(label: str, ok: Optional[bool], detail: str, reco: str = "", action: str = "") -> Check:
    """Un constat : ok = True (conforme), False (à corriger), None (information) ;
    reco : ce qu'il faut faire ; action : ce que le bot a fait seul."""
    return {"label": label, "ok": ok, "detail": detail, "reco": reco, "action": action}


def on_server() -> bool:
    """Le bot tourne-t-il sur un serveur, sans personne au clavier ?
    (TG_SERVEUR, posé par l'image Docker, docs/SERVEUR.md)"""
    return v29._env_b("TG_SERVEUR", False)


# Une commande du bot, telle qu'on l'écrit sur un PC ; pas celles qui partent d'un PC vers le serveur (distant.py).
TYPED = re.compile(r"(?:\.venv[\\/]{1,2}(?:Scripts|bin)[\\/]{1,2})?python3? trendguard_bot\.py "
                   r"(?!serveur (?:ouvrir|envoyer|sauver)\b)")


def typed(text: str) -> str:
    """Un texte, avec ses commandes comme on les tape sur cette machine : sur un
    serveur, « trendguard status ». Le code et la documentation n'écrivent que
    la forme du PC ; le panneau, les alertes et les commandes passent par ici."""
    return TYPED.sub("trendguard ", text) if on_server() else text


def quiet(cmd: List[str], **kw: Any) -> subprocess.CompletedProcess:
    """`subprocess.run` pour tout programme que lance le bot ou le panneau :
    jamais de fenêtre. Le panneau n'a pas de console (pythonw) ; un programme
    y ouvrait la sienne, noire, à l'écran, et ce que Ruff écrivait s'y
    perdait (24/12/2026). Un Python part par python.exe : sa console, cachée,
    sert aussi aux programmes qu'il lance à son tour."""
    if os.name == "nt":
        kw.setdefault("creationflags", autonomy.CREATE_NO_WINDOW)
    return subprocess.run([autonomy.console_python(cmd[0]), *cmd[1:]], **kw)


def run(cmd: List[str], cwd: Optional[str] = None, env: Optional[Dict[str, str]] = None,
        timeout: int = 60, input: Optional[str] = None) -> subprocess.CompletedProcess:
    """Commande système sans fenêtre : le texte qu'elle reçoit (`input`) et
    celui qu'elle rend sont en UTF-8, jamais dans le codage de Windows."""
    if os.path.basename(cmd[0]).lower() in ("powershell", "powershell.exe"):
        env = autonomy.powershell_env(env)
    return quiet(cmd, cwd=cwd, env=env, input=input, capture_output=True, text=True, timeout=timeout,
                 encoding="utf-8", errors="replace")


def attended(cmd: List[str], **kw: Any) -> int:
    """Un programme qui parle à la personne dans son terminal (ssh lui demande
    son mot de passe) : il garde la console, à l'inverse de `quiet`. Son code de
    sortie."""
    return subprocess.run(cmd, **kw).returncode


def open_apart(cmd: List[str], **extra: str) -> bool:
    """Ouvre un programme de ce PC sans fenêtre, et le laisse vivre seul. Il
    ne reçoit rien du .env (`autonomy.child_env`) : ni clé, ni réglage du
    bot, seulement les variables `extra`. Faux si Windows refuse."""
    kw: Dict[str, Any] = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL,
                          "env": autonomy.child_env(**extra), "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = autonomy.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    try:
        subprocess.Popen(cmd, **kw)
    except OSError:
        return False
    return True


@dataclass
class Deps:
    """Accès au monde extérieur, remplaçables dans les tests."""
    run: Callable[..., Any] = run
    http_json: Optional[Callable[[str], Any]] = None
    panel: Optional[Callable[[int, str], Dict[str, Any]]] = None
    binance: Optional[Callable[[Dict[str, str], bool], Check]] = None
    diagnose: Optional[Callable[[Any], Tuple[List[Any], str]]] = None
    platform: str = sys.platform
    now: Optional[datetime] = None
    extra: Dict[str, Any] = field(default_factory=dict)


CHECKS_WORKFLOW = "checks.yml"       # flux « Contrôles » : tests, qualité, sécurité, pages web
EDITOR_DIR = ".vscode/"              # réglages de l'éditeur, pas du code du bot


def git(deps: Deps, root: str, *args: str) -> Optional[str]:
    """Sortie d'une commande git, ou None si elle échoue (git absent…)."""
    try:
        r = deps.run(["git", *args], cwd=root)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout if r.returncode == 0 else None


def public_ip(timeout: float = 10.0) -> Optional[str]:
    """Adresse publique de ce PC sur Internet (celle que voit Binance), ou
    None : à autoriser sur Binance quand la clé est restreinte par adresse."""
    try:
        with urllib.request.urlopen("https://api.ipify.org", timeout=timeout) as r:
            ip = r.read(64).decode("ascii", "replace").strip()
    except (OSError, ValueError):
        return None
    return ip if re.fullmatch(r"[0-9A-Fa-f.:]{3,45}", ip) else None


def listens(host: str, port: int, wait: float = 0.3) -> bool:
    """Un serveur écoute-t-il à cette adresse ? Ouvert, il répond en un
    millième de seconde sur ce PC ; fermé, Windows se tait jusqu'au bout de
    `wait`. « localhost » commence par 127.0.0.1 : Windows essaie d'abord
    l'adresse IPv6, où presque rien n'écoute, et chaque question à Rachelle y
    perdait 0,3 s (24/12/2026)."""
    for address in ("127.0.0.1", "::1") if host == "localhost" else (host,):
        try:
            with socket.create_connection((address, port), timeout=wait):
                return True
        except OSError:
            continue
    return False


def ps_lines(deps: Deps, script: str) -> Optional[List[str]]:
    """Lignes écrites par un script PowerShell, ou None s'il échoue."""
    try:
        r = deps.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script])
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.splitlines() if r.returncode == 0 else None


def power_ac(deps: Deps, sub: str, setting: str) -> Optional[int]:
    """Valeur sur secteur d'un réglage d'alimentation de Windows (secondes ou
    index), ou None si le réglage n'existe pas sur ce PC (capot d'un PC fixe).
    /qh lit aussi les réglages que Windows cache : sur bien des portables,
    l'action du capot n'apparaît pas avec /query."""
    try:
        r = deps.run(["powercfg", "/qh", "SCHEME_CURRENT", sub, setting])
    except (OSError, subprocess.SubprocessError):
        return None
    vals = re.findall(r"0x([0-9a-fA-F]{8})", r.stdout or "")
    return int(vals[-2], 16) if r.returncode == 0 and len(vals) >= 2 else None


def power_source(deps: Optional[Deps] = None) -> Optional[Dict[str, Any]]:
    """Alimentation du PC sous Windows : {"ac": sur secteur ?, "battery_pct":
    charge de la batterie, None sans batterie}. None ailleurs, ou si Windows
    ne le dit pas."""
    if deps is not None:
        if "power" in deps.extra:
            return deps.extra["power"]
        if deps.run is not run or not deps.platform.startswith("win"):
            return None                 # commandes simulées (tests) : rien de réel n'est lu
    elif not sys.platform.startswith("win"):
        return None
    try:
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte),
                        ("saver", ctypes.c_ubyte), ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
        s = Status()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s)):
            return None
    except (OSError, AttributeError):
        return None
    if s.ac not in (0, 1):
        return None
    battery = s.flag not in (128, 255) and s.pct != 255     # 128 : pas de batterie
    return {"ac": s.ac == 1, "battery_pct": int(s.pct) if battery else None}


def idle_seconds() -> Optional[float]:
    """Les secondes depuis le dernier geste au clavier ou à la souris (Windows) ;
    None ailleurs, ou si Windows ne le dit pas."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes

        class LastInput(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]
        got = LastInput(ctypes.sizeof(LastInput))
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(got)):
            return None
        now = ctypes.windll.kernel32.GetTickCount()
    except (OSError, AttributeError):
        return None
    return ((now - got.tick) & 0xFFFFFFFF) / 1000      # ce compteur repart de zéro tous les 49 jours


def linux_memory(root: str = "/") -> Dict[str, float]:
    """La mémoire d'un serveur Linux, en Go : prise, le plus qu'elle puisse
    l'être (fichier d'échange compris), et vive encore libre. Dans un conteneur,
    sa propre limite compte si elle est la plus proche. Vide si rien ne se lit."""
    def read(path: str) -> str:
        try:
            with open(os.path.join(root, path), encoding="ascii", errors="replace") as fh:
                return fh.read()
        except OSError:
            return ""
    kb = {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+) kB", read("proc/meminfo"), re.M)}
    if not kb.get("MemTotal") or "MemAvailable" not in kb:
        return {}
    swap, free = kb.get("SwapTotal", 0), kb["MemAvailable"] / 2 ** 20
    used = (kb["MemTotal"] - kb["MemAvailable"] + swap - kb.get("SwapFree", swap)) / 2 ** 20
    limit = (kb["MemTotal"] + swap) / 2 ** 20
    most, now = (read(f"sys/fs/cgroup/memory.{name}").strip() for name in ("max", "current"))
    if most.isdigit() and int(most) and now.isdigit():
        # Les fichiers que Linux garde en mémoire se libèrent à la demande : ils ne comptent pas.
        cache = re.search(r"^inactive_file (\d+)", read("sys/fs/cgroup/memory.stat"), re.M)
        own, cap = max(0, int(now) - int(cache[1] if cache else 0)) / GB, int(most) / GB
        free = min(free, max(0.0, cap - own))
        if own / cap > used / limit:
            used, limit = own, cap
    return {"memory_used": used, "memory_limit": limit, "ram_free": free}


def pc_resources(deps: Optional[Deps] = None, root: str = "") -> Optional[Dict[str, Any]]:
    """Place sur le disque du bot et mémoire du PC, en Go comme Windows les
    affiche (1 Go = 2^30 octets) : {"disk_free", "disk_total", "memory_used",
    "memory_limit", "ram_free"} ; la mémoire est celle que Windows a réservée
    aux programmes et le plus qu'il peut leur réserver (Linux : `linux_memory`) ;
    `ram_free`, la mémoire vive encore libre ; None pour ce que la machine ne
    dit pas. None avec des commandes simulées (tests)."""
    if deps is not None:
        if "resources" in deps.extra:
            return deps.extra["resources"]
        if deps.run is not run:
            return None
    disk = shutil.disk_usage(root or v29.FILES_DIR)
    out: Dict[str, Any] = {"disk_free": disk.free / GB, "disk_total": disk.total / GB,
                           "memory_used": None, "memory_limit": None, "ram_free": None}
    if sys.platform.startswith("linux"):
        out.update(linux_memory())
    if not sys.platform.startswith("win"):
        return out
    try:
        import ctypes

        class Memory(ctypes.Structure):
            _fields_ = [("size", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ("phys", "phys_free", "limit", "limit_free",
                                                        "virtual", "virtual_free", "extended")]
        m = Memory()
        m.size = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) and m.limit:
            out["memory_used"], out["memory_limit"] = (m.limit - m.limit_free) / GB, m.limit / GB
            out["ram_free"] = m.phys_free / GB
    except (OSError, AttributeError):
        pass
    return out


def folder_size(path: str) -> int:
    """Taille d'un dossier en octets (sous-dossiers compris, sans suivre les
    raccourcis) ; 0 s'il manque ou se lit mal."""
    total, todo = 0, [path]
    while todo:
        try:
            with os.scandir(todo.pop()) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            todo.append(e.path)
                        elif e.is_file(follow_symlinks=False):
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            continue
    return total


def disk_breakdown(deps: Optional[Deps] = None, root: str = "") -> Optional[Dict[str, float]]:
    """Où part la place du disque, en Go : dossier Téléchargements (hors
    dossier du bot), fichier d'échange et hibernation de Windows, fichiers
    temporaires, corbeille. Des tailles, jamais des noms de fichiers. None
    ailleurs que sous Windows ou avec des commandes simulées (tests)."""
    if deps is not None:
        if "breakdown" in deps.extra:
            return deps.extra["breakdown"]
        if deps.run is not run:
            return None
    if not sys.platform.startswith("win"):
        return None
    root = os.path.abspath(root or autonomy.ROOT)
    downloads = os.path.join(os.path.expanduser("~"), "Downloads")
    bot = folder_size(root) if root.lower().startswith(downloads.lower() + os.sep) else 0
    out = {"Téléchargements": max(0, folder_size(downloads) - bot) / GB,
           "Fichiers temporaires": folder_size(os.environ.get("TEMP", "")) / GB if os.environ.get("TEMP") else 0.0,
           "Corbeille": folder_size(os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, "$Recycle.Bin")) / GB}
    for label, name in (("Fichier d'échange de Windows", "pagefile.sys"), ("Hibernation de Windows", "hiberfil.sys")):
        try:
            out[label] = os.stat(os.path.join(os.environ.get("SystemDrive", "C:") + os.sep, name)).st_size / GB
        except OSError:
            continue
    return out


# Noms lisibles des programmes les plus gourmands.
PROGRAM_NAMES = {"chrome": "Chrome", "msedge": "Edge", "msedgewebview2": "fenêtres intégrées d'Edge (WebView2)",
                 "code": "VS Code", "firefox": "Firefox", "python": "Python", "pythonw": "Python (dont le bot)",
                 "msmpeng": "antivirus de Windows", "explorer": "Explorateur Windows", "teams": "Teams",
                 "ms-teams": "Teams", "outlook": "Outlook", "excel": "Excel", "winword": "Word"}


def top_programs(deps: Optional[Deps] = None, n: int = 3) -> Optional[List[Tuple[str, int, float]]]:
    """Les `n` programmes qui occupent le plus de mémoire : (nom, nombre de
    processus, Go), d'après la liste des tâches de Windows. None ailleurs que
    sous Windows ou avec des commandes simulées (tests)."""
    if deps is not None:
        if "programs" in deps.extra:
            return deps.extra["programs"]
        if deps.run is not run:
            return None
    if not sys.platform.startswith("win"):
        return None
    try:
        out = quiet(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, encoding="oem", errors="replace",
                    timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    acc: Dict[str, List[float]] = {}
    for line in out.splitlines():
        cols = [c.strip('"') for c in line.split('","')]
        if len(cols) < 5:
            continue
        name = re.sub(r"\.exe$", "", cols[0].strip('"'), flags=re.I)
        kb = re.sub(r"\D", "", cols[-1])
        if kb:
            acc.setdefault(name, []).append(int(kb) / 2 ** 20)
    ranked = sorted(acc.items(), key=lambda kv: -sum(kv[1]))[:n]
    return [(PROGRAM_NAMES.get(k.lower(), k), len(v), sum(v)) for k, v in ranked]


def installed_versions(deps: Deps, names: List[str]) -> Optional[Dict[str, Optional[str]]]:
    """Version installée de chaque bibliothèque (None : absente) dans le
    Python qui fait tourner le bot. None avec des commandes simulées (tests) :
    rien de réel n'est lu."""
    if "installed" in deps.extra:
        return {n: deps.extra["installed"].get(n) for n in names}
    if deps.run is not run:
        return None
    from importlib import metadata
    out: Dict[str, Optional[str]] = {}
    for n in names:
        try:
            out[n] = metadata.version(n)
        except metadata.PackageNotFoundError:
            out[n] = None
    return out


def requirements_of(deps: Deps) -> Optional[Dict[str, Tuple[str, List[str]]]]:
    """Bibliothèques installées dans le Python du bot : nom → (version,
    exigences déclarées). None avec des commandes simulées (tests)."""
    if "requirements" in deps.extra:
        return deps.extra["requirements"]
    if deps.run is not run:
        return None
    from importlib import metadata
    out: Dict[str, Tuple[str, List[str]]] = {}
    for d in metadata.distributions():
        name = (d.metadata["Name"] or "").lower()
        if name:
            out[name] = (d.version, list(d.requires or []))
    return out


def pypi_json(name: str) -> Any:
    """Dernière version publiée d'une bibliothèque sur PyPI (lecture seule)."""
    req = urllib.request.Request(f"https://pypi.org/pypi/{name}/json",
                                 headers={"User-Agent": "TrendGuard"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def github_json(url: str) -> Any:
    """API publique de GitHub (lecture seule, sans jeton)."""
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "TrendGuard"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8"))


def repo_slug(deps: Deps, root: str) -> str:
    """« propriétaire/dépôt » d'origine sur GitHub, ou "" s'il est inconnu."""
    remote = (git(deps, root, "remote", "get-url", "origin") or "").strip()
    if "github.com/" not in remote and "github.com:" not in remote:
        return ""
    return re.sub(r"(\.git)?/?$", "", re.split(r"github\.com[/:]", remote)[-1])


def ci_status(gh: Callable[[str], Any], slug: str, sha: str) -> Tuple[Optional[bool], List[str]]:
    """Contrôles GitHub d'une version : True (tous au vert), False (au moins
    un en échec, noms), None (en cours ou absents). Seul le flux des contrôles
    juge le code : une publication ratée (animation du rejeu) ne met pas une
    version au rouge, et rien n'est au vert avant la fin des tests."""
    runs = (gh(f"https://api.github.com/repos/{slug}/actions/workflows/{CHECKS_WORKFLOW}/runs"
               f"?head_sha={sha}&per_page=20") or {}).get("workflow_runs", [])
    done = [r for r in runs if r.get("status") == "completed"]
    bad = [r.get("name", "?") for r in done if r.get("conclusion") not in ("success", "skipped")]
    if bad:
        return False, bad
    return (True if runs and len(done) == len(runs) else None), []


def changed_files(deps: Deps, root: str) -> Optional[List[str]]:
    """Fichiers suivis par git et modifiés sur ce PC, sans les réglages de
    l'éditeur : VS Code les réécrit seul, le bot ne les lit pas. None si git
    ne répond pas."""
    status = git(deps, root, "status", "--porcelain", "--untracked-files=no")
    if status is None:
        return None
    names = [line[3:].strip() for line in status.splitlines() if line.strip()]
    return [n for n in names if not n.startswith(EDITOR_DIR)]


def current(evaluate: Callable[..., Dict[str, Any]], cache: Optional[str] = None) -> Tuple[Any, Dict[str, Any]]:
    """Départ commun des commandes d'examen : sorties en UTF-8, réglages de
    l'environnement (.env), puis `evaluate` sur l'état enregistré du bot.
    Avec `cache`, les réglages de la règle du moment (evolution.params_for) et
    l'historique déjà gardé (evolution.cached_history) sont passés aussi.
    Rend (réglages, rapport)."""
    import dataclasses

    import v29

    from .config import load_guard_config_from_env
    v29.ensure_utf8_stdio()
    g = load_guard_config_from_env()
    if cache is None:
        return g, evaluate(g, read_state(g.db_file) or {})
    from .evolution import cached_history, params_for
    g = dataclasses.replace(g, params=params_for(g))
    close, volume = cached_history(cache, list(g.universe))
    return g, evaluate(g, read_state(g.db_file) or {}, close=close, volume=volume)


def exam_main(argv: Optional[Sequence[str]], description: str, evaluate: Callable[..., Dict[str, Any]],
              report_of: Callable[[Dict[str, Any]], Any], render: Callable[[Dict[str, Any]], str],
              ready: Callable[[Dict[str, Any]], bool], cache: Optional[str] = None,
              what: str = "Rapport") -> int:
    """Commande d'examen ordinaire : options --out (et --cache si l'examen
    rejoue l'historique, `cache` étant le dossier par défaut), rapport
    vérifié par son contrat (sinon « `what` non conforme », 1), affiché et
    écrit ; 0 si `ready`, sinon 1."""
    import argparse

    from .contrats_base import ContractError
    ap = argparse.ArgumentParser(description=description)
    if cache is not None:
        ap.add_argument("--cache", default=cache)
    ap.add_argument("--out", default="")
    args = ap.parse_args(list(argv) if argv is not None else None)
    _g, r = current(evaluate, args.cache if cache is not None else None)
    try:
        report_of(r)
    except ContractError as e:
        print(f"{what} non conforme à son contrat : {e}")
        return 1
    show_report(render(r), args.out)
    return 0 if ready(r) else 1


class UnreadableState(RuntimeError):
    """La base du bot existe, mais son état ne se lit pas : une panne à dire
    (`why` : la cause ; `advice` : quoi faire), jamais un bot sans position ni
    trade. `cause` : l'erreur de SQLite, ou celle de l'état enregistré."""

    def __init__(self, cause: BaseException):
        text = str(cause)
        self.why = (next((why for said, why in REASONS if said in text.lower()), text)
                    if isinstance(cause, sqlite3.Error) else BAD_STATE)
        self.damaged = self.why in (DAMAGED, BAD_STATE)
        self.advice = RESTORE if self.damaged else RETRY
        super().__init__(f"la base du bot ne se lit pas ({self.why})")

    @property
    def told(self) -> str:
        """La panne et la marche à suivre, en deux phrases."""
        text = str(self)
        return f"{text[0].upper()}{text[1:]}. {self.advice}"


@contextlib.contextmanager
def own_base() -> Iterator[None]:
    """La base du bot ouverte par une commande : abîmée, occupée ou illisible,
    elle est dite en clair (`UnreadableState`), pas par une erreur Python."""
    try:
        yield
    except (sqlite3.Error, json.JSONDecodeError) as e:
        raise UnreadableState(e) from e


def read_state(db_file: str) -> Dict[str, Any]:
    """L'état du bot, en lecture seule (le bot garde la main sur sa base) ; {}
    s'il n'a encore rien enregistré. Une base abîmée ou occupée, un état
    illisible : `UnreadableState`, jamais un état vide, qui passerait pour un
    bot arrêté sans position (23/12/2026). Seule lecture de cet état hors du
    bot lui-même : ne pas la recopier."""
    if not db_file or db_file == ":memory:" or not os.path.exists(db_file):
        return {}
    uri = pathlib.Path(os.path.abspath(db_file)).as_uri() + "?mode=ro"
    try:
        with contextlib.closing(sqlite3.connect(uri, uri=True, timeout=5)) as con:
            row = con.execute("SELECT value FROM kv WHERE key=?", (STATE_KEY,)).fetchone()
        state = json.loads(row[0]) if row else {}
    except (sqlite3.Error, ValueError, TypeError) as e:
        if "no such table" in str(e):          # base neuve : le bot n'y a encore rien écrit
            return {}
        raise UnreadableState(e) from e
    if state and not isinstance(state, dict):
        raise UnreadableState(TypeError("état au mauvais format"))
    return state or {}


def account_start(state: Mapping[str, Any]) -> float:
    """La somme du compte Démo à l'ouverture de l'essai en cours (0 : aucun essai
    encore). `start_equity`, lui, est le départ du bot : ce que vous lui confiez
    de ce compte."""
    basis = state.get("capital_basis")
    kept = basis.get("paper_capital") if isinstance(basis, dict) else None
    return float(kept or state.get("start_equity") or 0)


def realized_since(state: Mapping[str, Any]) -> float:
    """Les gains et pertes encaissés depuis que vous avez confié sa somme au bot.
    En Live, une nouvelle somme repart d'elle-même : les gains d'avant
    (`realized_before`) restent à vous, sur le compte."""
    return float(state.get("realized_pnl_total") or 0) - float(state.get("realized_before") or 0)


def known_state(read: Callable[[], Dict[str, Any]]) -> Tuple[Optional[Dict[str, Any]], Optional[UnreadableState]]:
    """L'état du bot rendu par `read`, pour ce qui se montre aussi sans lui :
    (état, None), ou (None, la panne à dire)."""
    try:
        return read(), None
    except UnreadableState as e:
        return None, e
