"""
Le bot et son panneau ensemble, sur un serveur (docs/SERVEUR.md) : ce que fait
l'ouverture de session sur un PC, et ce que lance l'image Docker.

    python trendguard_bot.py serveur lancer
    python trendguard_bot.py serveur sante     0 si tout répond

- Le superviseur, qui lance le bot, et le panneau. Celui des deux qui tombe est
  relancé, de moins en moins vite ; si vous avez arrêté le bot (bouton
  ARRÊTER), il reste arrêté.
- Arrêt du serveur ou nouvelle version (SIGTERM) : le bot finit son cycle, son
  état est enregistré, ses stops restent chez Binance ; il repart avec le
  serveur.
- Un programme qui veut repartir à neuf (le panneau, quand vous changez de
  compte) se ferme : il est relancé aussitôt (`renew`).
- Le journal du bot s'affiche ici aussi (`docker compose logs -f`).

Bibliothèque standard seulement, et lancé avant de lire les autres
(trendguard_bot.py) : ce programme reste en mémoire pour tenir les deux autres,
avec une dizaine de mégaoctets au lieu d'une centaine.
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, List, Mapping, Optional, Sequence

from . import suivi

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "trendguard_bot.py")
WAITS = (2.0, 10.0, 30.0, 60.0, 300.0)      # secondes avant de relancer un programme tombé, de plus en plus longues
STEADY = 600.0                              # dix minutes sans tomber : la prochaine attente repart de la première
LOOK = 60.0                                 # le superviseur est-il toujours là ? (AUTO du panneau en lance un autre)
LEAVE = 75.0                                # pour finir proprement ; Docker coupe après 90 secondes
SILENT = 900.0                              # sans signe de vie du bot depuis un quart d'heure : en mauvaise santé
MARK = "TRENDGUARD_SERVICE"                 # posé chez les programmes lancés d'ici, et chez ceux qu'ils lancent
NO_FOLDER = ("TG_DOSSIER : le dossier des fichiers du bot n'existe pas, ou ne s'écrit pas. Rien ne démarre (Docker : le "
             "volume /data doit appartenir au compte du bot, docs/SERVEUR.md).")
Say = Callable[[str], None]


def out_loud(text: str) -> None:
    """Une ligne dans le journal du serveur, tout de suite."""
    print(text, flush=True)


# ══════════════════════════════════════════════════════════════════════
# Les réglages et les fichiers du bot, sans ses bibliothèques
# ══════════════════════════════════════════════════════════════════════

def files_dir(env: Optional[Mapping[str, str]] = None) -> str:
    """Le dossier des fichiers du bot (v29/constants.py, FILES_DIR)."""
    return ((os.environ if env is None else env).get("TG_DOSSIER") or "").strip() or ROOT


def setting(name: str, default: str, env: Optional[Mapping[str, str]] = None) -> str:
    """Un réglage donné au lancement, sinon celui de `.env` tel qu'il est écrit
    maintenant (le mode change quand vous changez de compte)."""
    env = os.environ if env is None else env
    given = (env.get(name) or "").strip()
    if given:
        return given
    try:
        with open(os.path.join(files_dir(env), ".env"), encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except (OSError, ValueError):
        return default
    found = [line.split("=", 1)[1].split(" #", 1)[0].strip().strip("'\"") for line in lines
             if line.split("=", 1)[0].strip() == name and "=" in line]
    return found[-1] if found and found[-1] else default


def beside(ext: str, env: Optional[Mapping[str, str]] = None) -> str:
    """Le fichier posé à côté du verrou du bot, dans le mode en service
    (autonomy.sidecar)."""
    mode = "live" if setting("RUN_MODE", "paper", env).lower() == "live" else "paper"
    lock = setting("TG_LOCK_FILE", "", env) or os.path.join(files_dir(env), f"trendguard_{mode}.lock")
    return os.path.splitext(lock)[0] + ext


def running(word: str, proc: str = "/proc") -> List[int]:
    """Les programmes du bot en marche dont la commande contient `word`
    (« supervise », « panel », sans la démonstration) ; [] hors de Linux."""
    found = []
    try:
        numbers = [int(n) for n in os.listdir(proc) if n.isdigit()]
    except OSError:
        return []
    for pid in numbers:
        try:
            with open(os.path.join(proc, str(pid), "cmdline"), "rb") as fh:
                args = fh.read().decode("utf-8", "replace").split("\0")
        except OSError:                      # terminé entre-temps
            continue
        if word in args and "--demo" not in args and any(a.endswith("trendguard_bot.py") for a in args):
            found.append(pid)
    return found


def held(env: Optional[Mapping[str, str]] = None, find: Callable[[str], List[int]] = running) -> bool:
    """Le bot et son panneau sont-ils tenus en marche par le serveur ? Vrai chez
    les programmes qu'il a lancés, et pour une commande tapée à côté de lui
    (docker exec, un terminal), qui ne porte pas sa marque."""
    return bool((os.environ if env is None else env).get(MARK)) or bool(find("lancer"))


def renew(word: str, find: Callable[[str], List[int]] = running, kill: Callable[[int, int], None] = os.kill) -> bool:
    """Ferme le programme `word` (« panel ») : le serveur le relance aussitôt,
    avec la configuration d'aujourd'hui. Faux s'il n'est pas en marche."""
    done = False
    for pid in find(word):
        try:
            kill(pid, signal.SIGTERM)
            done = True
        except OSError:                      # déjà terminé
            continue
    return done


# ══════════════════════════════════════════════════════════════════════
# Les deux programmes
# ══════════════════════════════════════════════════════════════════════

@dataclass
class Program:
    """Un programme que le serveur tient en marche. `always` : relancé même
    quand il finit sans erreur (le panneau) ; sinon, il finit parce que vous
    l'avez voulu (le superviseur, bouton ARRÊTER)."""
    name: str
    args: List[str]
    always: bool
    child: Any = None
    began: float = 0.0
    falls: int = 0
    due: float = 0.0                         # pas relancé avant cet instant
    ended: bool = False


class Service:
    """Le superviseur et le panneau, lancés, relancés et arrêtés ensemble."""

    def __init__(self, say: Say = out_loud, popen: Callable[..., Any] = subprocess.Popen,
                 clock: Callable[[], float] = time.monotonic, sleep: Callable[[float], None] = time.sleep,
                 kill: Callable[[int, int], None] = os.kill, alive: Callable[[str], List[int]] = running,
                 env: Optional[Mapping[str, str]] = None):
        self.say, self.popen, self.clock, self.sleep, self.kill, self.alive = say, popen, clock, sleep, kill, alive
        self.env = env
        self.bot = Program("superviseur du bot", ["supervise", "--login"], always=False)
        self.panel = Program("panneau", ["panel", "--login"], always=True)
        self.leaving = False
        self.looked = clock()

    def leave(self, *_signal: Any) -> None:
        """Demande d'arrêt (SIGTERM de Docker ou de systemd, Ctrl+C)."""
        self.leaving = True

    def run(self) -> int:
        """Tient les deux programmes en marche jusqu'à la demande d'arrêt."""
        self.say("[SERVEUR] le bot et son panneau démarrent")
        while not self.leaving:
            for p in (self.panel, self.bot):
                self._tend(p)
            self._look()
            self.sleep(1.0)
        return self._stop()

    def _launch(self, p: Program) -> None:
        p.began, p.ended = self.clock(), False
        env = {**(os.environ if self.env is None else self.env), MARK: "1"}
        try:
            p.child = self.popen([sys.executable, SCRIPT, *p.args], cwd=ROOT, stdin=subprocess.DEVNULL, env=env)
        except OSError as e:                 # mémoire pleine, trop de programmes : nouvel essai plus tard
            self._fell(p, type(e).__name__)
            return
        self.say(f"[SERVEUR] {p.name} : lancé")

    def _fell(self, p: Program, why: str) -> None:
        """Programme tombé : relancé après une attente, plus longue à chaque
        chute rapprochée. Fermé de lui-même, sans erreur : relancé tout de suite."""
        if not why or self.clock() - p.began >= STEADY:
            p.falls = 0
        wait = WAITS[min(p.falls, len(WAITS) - 1)]
        p.falls, p.child, p.due = p.falls + (1 if why else 0), None, self.clock() + wait
        self.say(f"[SERVEUR] {p.name} : " + (f"tombé ({why})" if why else "fermé") + f", relancé dans {wait:.0f} s")

    def _tend(self, p: Program) -> None:
        if p.child is None:
            if not p.ended and self.clock() >= p.due:
                self._launch(p)
            return
        code = p.child.poll()
        if code is None:
            return
        if code == 0 and not p.always:
            p.child, p.ended = None, True
            self.say(f"[SERVEUR] {p.name} : terminé (le bot est arrêté, ou un autre le tient)")
        else:
            self._fell(p, f"code {code}" if code else "")

    def _look(self) -> None:
        """Le bouton AUTO du panneau lance son propre superviseur. S'il
        disparaît (mémoire pleine : Linux arrête un programme) sans que vous
        ayez arrêté le bot, le serveur reprend la main."""
        if self.clock() - self.looked < LOOK:
            return
        self.looked = self.clock()
        if self.bot.ended and not self.alive("supervise") and not os.path.exists(beside(".off", self.env)):
            self.say("[SERVEUR] le bot devrait tourner et plus personne ne le tient : relancé")
            self._launch(self.bot)

    def _stop(self) -> int:
        """Arrêt propre : le superviseur (le nôtre ou celui du panneau) laisse
        le bot finir son cycle ; ce qui dure trop est coupé."""
        self.say("[SERVEUR] arrêt demandé : le bot finit son cycle, il repartira avec le serveur")
        ours = {p.child.pid: p for p in (self.bot, self.panel) if p.child is not None and p.child.poll() is None}
        for pid in {*ours, *self.alive("supervise")}:
            try:
                self.kill(pid, signal.SIGTERM)
            except OSError:                  # déjà terminé
                pass
        end = self.clock() + LEAVE
        while self.clock() < end and (any(p.child.poll() is None for p in ours.values()) or self.alive("supervise")
                                      or self.alive("run")):
            self.sleep(0.5)
        for p in ours.values():
            if p.child.poll() is None:
                p.child.kill()
        self.say("[SERVEUR] arrêté")
        return 0


def fresh_temp(env: Optional[Mapping[str, str]] = None) -> str:
    """Le dossier des fichiers de passage (le son tiré d'une vidéo peut peser
    des centaines de mégaoctets), vidé de ce qu'une coupure y a laissé. Seulement
    s'il est à part, chez les fichiers du bot (l'image Docker : TMPDIR) ; « » :
    celui du système, auquel on ne touche pas."""
    folder = ((os.environ if env is None else env).get("TMPDIR") or "").strip()
    home = os.path.realpath(files_dir(env))
    if not folder or os.path.dirname(os.path.realpath(folder)) != home or not os.path.basename(folder).startswith("."):
        return ""
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder, exist_ok=True)
    return folder


def launch() -> int:
    """`serveur lancer`."""
    fresh_temp()
    service = Service()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, service.leave)
    for mode in ("paper", "live"):           # le compte en service change : les deux journaux sont suivis
        suivi.in_background(setting("TG_LOG_FILE", "") or os.path.join(files_dir(), f"trendguard_{mode}.log"), lines=0)
        if setting("TG_LOG_FILE", ""):
            break
    return service.run()


# ══════════════════════════════════════════════════════════════════════
# La santé
# ══════════════════════════════════════════════════════════════════════

def answers(port: int, timeout: float = 10.0) -> bool:
    """Le panneau répond-il ?"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health", timeout=timeout) as r:
            return bool(r.status == 200)
    except (OSError, ValueError):
        return False


def health(say: Say = out_loud, panel: Callable[[int], bool] = answers, now: Callable[[], float] = time.time,
           env: Optional[Mapping[str, str]] = None) -> int:
    """`serveur sante` : 0 si le panneau répond et si le bot vit (ou est arrêté
    parce que vous l'avez voulu), sinon 1 (contrôle de Docker)."""
    try:
        port = int(setting("PANEL_PORT", "8765", env))
    except ValueError:
        port = 8765
    if not panel(port):
        say("KO : le panneau ne répond pas")
        return 1
    if os.path.exists(beside(".off", env)):
        say("OK : le panneau répond ; bot arrêté à votre demande")
        return 0
    try:
        age = now() - os.path.getmtime(beside(".alive", env))
    except OSError:
        say("KO : le bot n'a pas encore donné signe de vie")
        return 1
    ok = age <= SILENT
    say(f"{'OK' if ok else 'KO'} : le panneau répond ; dernier signe de vie du bot il y a {age:.0f} s")
    return 0 if ok else 1


def ready(env: Optional[Mapping[str, str]] = None) -> bool:
    """Le dossier des fichiers du bot est-il là, et s'y écrit-il ?"""
    folder = files_dir(env)
    return os.path.isdir(folder) and os.access(folder, os.W_OK)


ACTIONS = {"lancer": launch, "sante": health}


def main(argv: Sequence[str]) -> Optional[int]:
    """`serveur lancer` ou `serveur sante` : leur code de sortie. None : une
    autre commande, que le programme entier traite (cli.py)."""
    if len(argv) != 2 or argv[0] != "serveur" or argv[1] not in ACTIONS:
        return None
    if not ready():
        print(NO_FOLDER, file=sys.stderr, flush=True)
        return 2
    return ACTIONS[argv[1]]()
