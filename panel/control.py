"""Démarrage et arrêt propre du bot depuis le panneau.

- En marche ? Le verrou d'instance du bot est tenu (v29.ProcessLock) : la
  seule information fiable, même si le bot a été lancé ailleurs (VS Code,
  terminal, tâche planifiée).
- Démarrer (AUTO) : `python trendguard_bot.py supervise` dans un process
  détaché, qui continue si le panneau est fermé. Le superviseur lance le
  bot et le relance s'il plante ou se bloque (autonomy.py). Mode (paper ou
  réel) : celui du .env, avec ses garde-fous habituels. Sous Windows, un
  process détaché reste dans le « job » de qui a lancé le panneau (VS Code,
  un assistant, une tâche) et meurt avec lui : le superviseur sort donc du
  job, ou, si ce job l'interdit, est créé par Windows (WMI) hors de tout job.
  Sous Windows, il tourne avec pythonw.exe : aucune console. Un programme
  console lancé « caché » ouvre quand même une fenêtre vide sous Windows 11
  (Windows Terminal, console par défaut), et la fermer arrêterait le bot.
  Son journal en direct : `python trendguard_bot.py journal`.
- Arrêter : fichiers « .off » et « .stop » à côté du verrou ; le bot les
  voit en moins d'une seconde entre deux cycles et s'arrête proprement
  (état enregistré, stops Binance laissés en place), le superviseur ne le
  relance pas et il ne redémarre pas avec l'ordinateur. Même mécanisme
  sous Windows, Linux, macOS.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import v29
from trendguard import autonomy, service
from trendguard.config import ACCOUNT_NAMES
from trendguard.systeme import power_source, quiet

BOT_SCRIPT = autonomy.BOT_SCRIPT
START_GRACE_SEC = 20        # démarrage en cours : le verrou n'est pas sondé
BREAKAWAY = 0x01000000      # CREATE_BREAKAWAY_FROM_JOB (Windows)
# Création par WMI : la ligne, le dossier et les variables passent par
# l'environnement, sans guillemets à échapper ; rend le numéro du process.
# Les variables données à WMI remplacent tout l'environnement : il reçoit
# donc l'environnement complet (PATH, SYSTEMROOT…), pas seulement l'ajout.
WMI_CREATE = (
    "$vars = [string[]](ConvertFrom-Json $env:TG_VARIABLES); "
    "$si = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly "
    "-Property @{ShowWindow=[uint16]0; EnvironmentVariables=$vars}; "
    "$r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments "
    "@{CommandLine=$env:TG_LIGNE; CurrentDirectory=$env:TG_ENDROIT; ProcessStartupInformation=$si}; "
    "if ($r.ReturnValue -ne 0) { exit [int]$r.ReturnValue }; $r.ProcessId")


def start_outside_job(cmd: List[str], cwd: str, env: Dict[str, str]) -> int:
    """Windows : lance `cmd` par WMI (Win32_Process.Create), hors du job du
    panneau, avec l'environnement du panneau et `env` en plus. Lancé tel
    quel, sans cmd.exe : avec pythonw.exe, aucune console. Rend le numéro du
    process ; OSError si Windows refuse."""
    variables = [f"{k}={v}" for k, v in autonomy.child_env(**env).items() if k and "=" not in k]
    out = quiet(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", WMI_CREATE],
                env=dict(os.environ, TG_LIGNE=subprocess.list2cmdline(cmd), TG_ENDROIT=cwd,
                         TG_VARIABLES=json.dumps(variables)),
                capture_output=True, text=True, timeout=60)
    if out.returncode != 0 or not out.stdout.strip():
        raise OSError(f"création par WMI refusée (code {out.returncode})")
    return int(out.stdout.strip().splitlines()[-1])


class BotControl:
    def __init__(self, gcfg: Any, popen: Callable[..., Any] = subprocess.Popen,
                 python: str = sys.executable, autostart: Any = None,
                 power: Callable[[], Optional[Dict[str, Any]]] = power_source,
                 windows: bool = os.name == "nt",
                 outside_job: Callable[[List[str], str, Dict[str, str]], int] = start_outside_job):
        self.g = gcfg
        self.popen = popen
        self.python = python
        self.power = power
        self.windows = windows
        self.outside_job = outside_job
        self._autostart = autostart
        self._starting_until = 0.0
        self._proc: Optional[Any] = None

    def _lock_held(self) -> bool:
        return autonomy.lock_held(self.g.lock_file)

    def state(self) -> str:
        """running | stopped | starting | stopping | restarting (le
        superviseur relance le bot après une erreur)."""
        if time.time() < self._starting_until:
            if self._proc is not None and self._proc.poll() is not None:
                self._starting_until = 0.0          # le process s'est arrêté tout de suite
            else:
                return "starting"
        if self._lock_held():
            stopping = self.g.stop_file and os.path.exists(self.g.stop_file)
            return "stopping" if stopping else "running"
        sup = autonomy.supervisor_status(self.g)
        if sup.get("running"):
            if sup.get("off"):
                return "stopping"
            return "restarting" if sup.get("state") == "waiting" else "starting"
        return "stopped"

    def start(self) -> Tuple[bool, str]:
        """Bouton AUTO : lance le superviseur, qui lance le bot. Sous
        Windows avec pythonw.exe : aucune fenêtre de console."""
        st = self.state()
        if st in ("running", "starting"):
            return False, "Le bot est déjà en marche."
        if st == "restarting":
            return False, "Relance automatique en cours : le bot redémarre dans quelques instants."
        if st == "stopping":
            return False, "Arrêt en cours : réessayez dans quelques secondes."
        autonomy.allow_start(self.g)                # lève l'arrêt voulu et un .stop périmé
        env = autonomy.child_env(RUN_MODE=self.g.run_mode, PYTHONIOENCODING="utf-8")
        kwargs: Dict[str, Any] = {"cwd": v29.APP_DIR, "env": env,
                                  "stdin": subprocess.DEVNULL,
                                  "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
        if self.windows:
            kwargs["creationflags"] = (getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
                                       | getattr(subprocess, "DETACHED_PROCESS", 0x8))
        else:
            kwargs["start_new_session"] = True
        python = autonomy.gui_python(self.python) if self.windows else self.python
        cmd: List[str] = [python, BOT_SCRIPT, "supervise"]
        self._proc = self._launch(cmd, kwargs)
        self._starting_until = time.time() + START_GRACE_SEC
        return True, (f"Automatisation démarrée (compte {ACCOUNT_NAMES[self.g.run_mode]}) : le bot sera relancé "
                      f"automatiquement en cas de plantage.")

    def _launch(self, cmd: List[str], kwargs: Dict[str, Any]) -> Optional[Any]:
        """Superviseur hors du job du panneau (Windows) : sortie du job, sinon
        création par WMI, sinon simple process détaché (qui vit alors tant
        que le programme ayant lancé le panneau). Rend le process lancé, ou
        None s'il a été créé par WMI (suivi par son verrou)."""
        if not self.windows:
            return self.popen(cmd, **kwargs)
        flags = kwargs["creationflags"]
        try:
            return self.popen(cmd, **dict(kwargs, creationflags=flags | BREAKAWAY))
        except OSError:
            pass                                    # job qui interdit d'en sortir
        try:
            self.outside_job(cmd, kwargs["cwd"],
                             {"RUN_MODE": self.g.run_mode, "PYTHONIOENCODING": "utf-8"})
            return None
        except (OSError, ValueError, subprocess.SubprocessError):
            return self.popen(cmd, **kwargs)

    def stop(self) -> Tuple[bool, str]:
        st = self.state()
        if st == "stopped":
            return False, "Le bot est déjà arrêté."
        if not autonomy.request_stop(self.g, "panneau"):
            return False, "Arrêt impossible : fichier de verrou non défini."
        self._starting_until = 0.0
        return True, ("Arrêt demandé : le bot termine son cycle puis s'arrête, sans relance "
                      "automatique. Les stops posés sur Binance restent actifs.")

    # ---------- Autonomie ----------

    def _auto(self) -> Any:
        if self._autostart is None:
            self._autostart = autonomy.Autostart()
        return self._autostart

    def autonomy(self) -> Dict[str, Any]:
        sup = autonomy.supervisor_status(self.g)
        try:
            auto: Optional[bool] = service.held() or self._auto().enabled()
        except Exception:                           # registre ou dossier illisible
            auto = None
        return {"supervisor": {k: sup.get(k) for k in ("running", "state", "restarts",
                                                        "last_exit", "since", "next_start")},
                "off": bool(sup.get("off")), "autostart": auto, "os": self._auto().kind,
                "keep_awake": bool(getattr(self.g, "keep_awake", False)),
                # Portable sur batterie : il s'endort capot fermé, puis s'éteint.
                "power": self.power()}

    def set_autostart(self, enabled: bool) -> Tuple[bool, str]:
        if service.held():
            return False, "Rien à régler ici : le bot et ce panneau démarrent avec le serveur."
        try:
            return self._auto().enable() if enabled else self._auto().disable()
        except Exception as e:
            return False, f"Réglage impossible : {type(e).__name__} : {str(e)[:160]}"
