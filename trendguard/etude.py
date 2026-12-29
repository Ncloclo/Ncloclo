"""Le bureau des études (docs/ETUDE.md) : il lance les treize agents
(etude_agents.py) sur une source de l'Atelier (vidéo, audio, image ou
document), garde leurs rapports et reprend ce qui a été coupé.

- une étude à la fois (le processeur de ce PC), dans un fil ; chaque pas est
  écrit dans data_atelier/strategies/, pour que le panneau le montre ;
- sans qu'on le demande : les fichiers ajoutés qui parlent de trading sont
  étudiés l'un après l'autre, sur secteur seulement et si la mémoire du PC le
  permet (TG_ATELIER_ETUDE=false : jamais sans vous) ;
- une stratégie, ou une idée greffée sur la règle du bot, qui réussit toutes
  les épreuves devient une proposition du Conseiller.

Tout reste sur ce PC : ni la source, ni sa transcription, ni ses images ne
partent vers une IA en ligne. Rien n'est téléchargé : seuls les fichiers que
vous chargez sont étudiés. Rien ne change dans le bot : une étude
reproductible (research/), puis votre accord, restent nécessaires.
"""

from __future__ import annotations

import contextlib
import os
import re
import threading
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import pandas as pd

import v29

from . import autonomy, greffes, identification, modeles, systeme
from . import market_watch as mw
from .commun import strict_json
from .config import LIVE_UNIVERSE_DEFAULT
from .etude_agents import VERSION, Removed, Study, lesson_name, on_battery
from .etude_aiguilleur import NOT_STUDIED, STUDIED, TRIES, Queue
from .etude_carnet import SUFFIX
from .etude_professeur import lesson
from .etude_rejeu import MIN_TRADES, Market, load_market, prepare
from .modele_local import engaged, guest, resting, unasked, up
from .texte import fr

DIR = "strategies"                   # études, dans le dossier de l'Atelier
KEEP = 40                            # études gardées
SHOWN = 8                            # études montrées par le panneau
BEST = 6                             # idées montrées par le panneau, les plus proches de l'exigence
FOLLOWED = "suivi.json"              # suivi en argent fictif des idées « à étudier »
AUTO = "TG_ATELIER_ETUDE"            # .env : false, aucune étude que vous n'avez pas demandée
FREE_GB = 1.0                        # mémoire libre du PC pour commencer une étude tout seul
AGAIN = 6 * 3600.0                   # secondes avant de reprendre une étude incomplète
Prices = Tuple[pd.DataFrame, pd.DataFrame]


def busy_pc() -> str:
    """Pourquoi le PC ne peut pas mener une étude maintenant (vide : il le
    peut)."""
    if on_battery():
        return "le PC est sur batterie"
    free = (systeme.pc_resources() or {}).get("ram_free")
    if free is not None and free < FREE_GB:
        return f"la mémoire du PC est presque pleine ({fr(free, '.1f')} Go libres)"
    return ""


def load_recent() -> Tuple[Optional[pd.DataFrame], Optional[pd.DataFrame]]:
    """L'historique à jour du bot (data_evolution), lu sans être rafraîchi ni
    téléchargé : s'il manque une crypto, (None, None), et le suivi attend."""
    cache = os.path.join(v29.FILES_DIR, "data_evolution")
    if not all(os.path.exists(os.path.join(cache, f"{a.lower()}.csv")) for a in LIVE_UNIVERSE_DEFAULT):
        return None, None
    return load_market(cache)


def passed(rep: Dict[str, Any]) -> bool:
    """La stratégie entière, ou une de ses idées greffée sur la règle du bot,
    a réussi toutes les épreuves."""
    whole, grafts = rep.get("verdict") or {}, (rep.get("greffes") or {}).get("verdict") or {}
    return rep.get("status") == "fini" and "a_etudier" in (whole.get("code"), grafts.get("code"))


def lighter(rep: Dict[str, Any]) -> Dict[str, Any]:
    """Un rapport allégé pour le panneau : textes des images raccourcis,
    greffes sans leurs mesures aux frais doublés (dites par les épreuves)."""
    out = dict(rep, frames=[dict(f, texte=str(f.get("texte", ""))[:400], vision=str(f.get("vision", ""))[:600])
                            for f in rep.get("frames") or []])
    if rep.get("greffes"):
        out["greffes"] = dict(rep["greffes"], essais=[{k: v for k, v in r.items() if k not in ("frais_doubles", "params")}
                                                      for r in rep["greffes"]["essais"]])
    return out


class Analyzer:
    """Les études d'une bibliothèque. `ask(système, texte)` interroge le
    modèle local (remplaçable dans les tests) ; `on_pass(rapport)` reçoit une
    étude dont la stratégie ou une idée est « à étudier » (Conseiller)."""

    def __init__(self, lib: Any, env: Optional[Dict[str, str]] = None, loader: Optional[Callable[[], Prices]] = None,
                 run: Callable[..., Any] = systeme.quiet,
                 ask: Optional[Callable[[str, str], Optional[Dict[str, Any]]]] = None,
                 post: Optional[Callable[..., Any]] = None, on_pass: Optional[Callable[[Dict[str, Any]], None]] = None,
                 clock: Callable[[], float] = time.time):
        self.lib = lib
        self._env = env
        self.loader = loader or load_market
        self.run, self.ask, self.post, self.on_pass, self.clock = run, ask, post, on_pass, clock
        self.lock = threading.Lock()
        self.busy: Optional[str] = None
        self.thread: Optional[threading.Thread] = None
        self.paused = ""                               # pourquoi rien n'est étudié tout seul en ce moment
        self._market: Optional[Market] = None
        self._briefs: Dict[str, Tuple[int, Dict[str, Any]]] = {}

    def env(self) -> Dict[str, str]:
        e = self._env if self._env is not None else getattr(self.lib, "env", None)
        return dict(os.environ if e is None else e)

    def market(self) -> Market:
        """Les données du bot et ses repères (chargés une fois)."""
        if self._market is None:
            self._market = prepare(*self.loader())
        return self._market

    # ---------- Rapports ----------

    def folder(self) -> str:
        return os.path.join(self.lib.root, DIR)

    def _path(self, eid: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{12}", eid or ""):
            raise ValueError("élément introuvable")
        return os.path.join(self.folder(), f"{eid}.json")

    def report(self, eid: str) -> Dict[str, Any]:
        """Le rapport d'une source ({} si elle n'a pas été étudiée)."""
        return autonomy.read_json(self._path(eid))

    def save(self, rep: Dict[str, Any]) -> None:
        """Écrit un rapport, à chaque pas d'une étude."""
        os.makedirs(self.folder(), exist_ok=True)
        autonomy.write_json(self._path(rep["id"]), strict_json(rep))

    def memory(self) -> greffes.Memory:
        """La mémoire des idées essayées sur la règle du bot."""
        return greffes.Memory(self.folder())

    def _drop(self, eid: str) -> None:
        for path in (self._path(eid), os.path.join(self.folder(), eid + SUFFIX)):
            try:
                os.remove(path)
            except OSError:
                pass                                   # absent, ou ouvert ailleurs : retiré la prochaine fois

    def forget(self, eid: str) -> None:
        """Une source retirée de la bibliothèque : son étude et ce que les
        agents en avaient lu partent avec elle, son nom aussi."""
        self._drop(eid)
        self.memory().forget(eid)

    def brief(self, eid: str) -> Dict[str, Any]:
        """L'étude d'une source en quelques mots, pour son parcours
        (parcours.py) ; {} si elle n'en a pas. Relue si elle a changé."""
        try:
            at = os.stat(self._path(eid)).st_mtime_ns
        except (OSError, ValueError):
            return {}
        if self._briefs.get(eid, (0, {}))[0] != at:
            rep = self.report(eid)
            spec, grafts = rep.get("spec") or {}, rep.get("greffes") or {}
            self._briefs[eid] = (at, {
                "status": rep.get("status") or "", "verdict": (rep.get("verdict") or {}).get("code") or "", "passed": passed(rep),
                "rules": len(spec.get("entree") or []) + len(spec.get("sortie") or []), "dropped": len(rep.get("ecartees") or []),
                "ideas": len(grafts.get("essais") or [])})
        seen = self._briefs[eid][1]
        return dict(seen, status="interrompue") if seen["status"] == "en cours" and self.busy != eid else seen

    def reports(self, n: int = SHOWN) -> List[Dict[str, Any]]:
        """Les dernières études, de la plus récente à la plus ancienne ; une
        étude « en cours » sans fil est marquée interrompue."""
        try:
            names = [f for f in os.listdir(self.folder()) if re.fullmatch(r"[0-9a-f]{12}\.json", f)]
        except OSError:
            return []
        names.sort(key=lambda f: os.path.getmtime(os.path.join(self.folder(), f)), reverse=True)
        there = {e["id"] for e in self.lib.entries()}
        out: List[Dict[str, Any]] = []
        for k, name in enumerate(names):
            eid = name[:12]
            if eid not in there:
                self.forget(eid)
            elif k >= KEEP:
                self._drop(eid)
            elif len(out) < n:
                rep = self.report(eid)
                if rep:
                    if rep.get("status") == "en cours" and self.busy != eid:
                        rep["status"] = "interrompue"
                    out.append(rep)
        return out

    def view(self) -> Dict[str, Any]:
        """Ce que voit le panneau : les études, celle en cours, la mémoire des
        idées et leur suivi, la file de l'étude automatique."""
        memory = self.memory()
        ideas, tried = memory.items(), memory.tried()
        return {
            "busy": self.busy, "items": [lighter(r) for r in self.reports()], "excluded": list(NOT_STUDIED),
            "min_trades": MIN_TRADES,
            "ideas": {"count": len(ideas), "tried": tried, "margin": greffes.margin(tried) * 100,
                      "when": greffes.when(memory.load()),
                      "best": [{"texte": r["texte"], "code": r["code"], "raison": r["raison"],
                                "sources": [s.get("nom", "") for s in r.get("sources") or []]} for r in ideas[:BEST]]},
            "follow": autonomy.read_json(os.path.join(self.folder(), FOLLOWED)).get("lignes") or [],
            "auto": {"on": self.alone(), "why": self.paused,
                     "waiting": len(Queue(self.folder()).waiting(self.lib.entries(), self.clock()))}}

    # ---------- Lancement ----------

    def start(self, eid: str, alone: bool = False) -> Dict[str, Any]:
        """Lance l'étude d'un élément lu de la bibliothèque, dans un fil.
        `alone` : personne ne l'a demandée."""
        e = self.lib.get(str(eid or ""))
        if e is None:
            raise ValueError("élément introuvable")
        if e.get("kind") in NOT_STUDIED:
            raise ValueError("cet élément ne contient pas de stratégie à étudier")
        if e.get("status") != "lu":
            raise ValueError("lecture pas finie : attendez que le bot ait lu ce fichier (transcription)")
        with self.lock:
            if self.busy:
                other = (self.lib.get(self.busy) or {}).get("name", "")
                raise ValueError(f"une étude est déjà en cours (« {other} ») : attendez qu'elle finisse")
            self.busy = e["id"]
        self.thread = threading.Thread(target=self._work, args=(e["id"], alone), name="atelier-etude", daemon=True)
        self.thread.start()
        return {"ok": True, "message": f"Étude de « {e['name']} » lancée : les agents s'affichent au fur et à mesure."}

    def _work(self, eid: str, alone: bool) -> None:
        try:
            with unasked() if alone else contextlib.nullcontext():
                self.analyze(eid, alone=alone)
        except Exception:                              # déjà écrite dans le rapport : le panneau continue
            pass
        finally:
            self.busy = None

    def analyze(self, eid: str, say: Optional[Callable[[str], None]] = None, alone: bool = False) -> Dict[str, Any]:
        """Les treize agents sur un élément lu de la bibliothèque. Une source
        hors sujet ne laisse pas de leçon ; ce qui réussit toutes les
        épreuves part au Conseiller."""
        e = self.lib.get(eid)
        if e is None:
            raise ValueError("élément introuvable")
        Queue(self.folder()).mark(e, STUDIED)
        try:
            rep = Study(self, e, say, alone).run()
        except Removed:                                # retirée de la bibliothèque pendant l'étude
            self.forget(eid)
            raise
        except Exception as exc:                       # panne d'un agent indispensable : écrite dans le rapport
            rep = self.report(eid)
            if rep:
                rep["status"], rep["error"] = "erreur", mw.friendly_error(exc)
                for s in rep.get("steps") or []:
                    if s["status"] == "en cours":
                        s["status"] = "échec"
                self.save(rep)
            raise
        if rep["verdict"]["code"] == "hors_sujet":     # une leçon d'avant l'aiguilleur
            for x in self.lib.entries():
                if x.get("source") == eid and x.get("name") == lesson_name(rep["name"]):
                    self.lib.remove(x["id"])
        elif passed(rep) and self.on_pass is not None:
            self.on_pass(rep)
        return rep

    # ---------- Sans qu'on le demande ----------

    def alone(self) -> bool:
        """L'étude automatique est-elle permise (TG_ATELIER_ETUDE) ?"""
        return v29._env_b(AUTO, True, self.env(), unknown=False)

    def _tired(self) -> str:
        """Pourquoi le modèle local ne lirait rien en ce moment (vide : il
        est prêt, ou il n'y en a pas)."""
        env = self.env()
        if modeles.local_provider(env) is None:
            return ""
        if engaged():
            return "vous parlez avec le modèle local : l'étude attend la fin de la conversation"
        if guest(env):
            return "un autre programme se sert d'Ollama : l'étude attend qu'il ait fini"
        until = resting(env, self.clock())
        if until:
            return (f"le modèle local se repose jusqu'à {time.strftime('%H:%M', time.localtime(until))} : ses dernières "
                    "lectures, trop lentes, n'ont rien donné")
        return "" if up(env) else modeles.LOCAL_DOWN

    def auto(self) -> Optional[Dict[str, Any]]:
        """La prochaine étude que personne n'a demandée, lancée si le PC s'y
        prête : une étude à reprendre, sinon un fichier ajouté qui parle de
        trading. None : rien à faire, ou pas maintenant (`paused`)."""
        self.paused = "" if self.alone() else "étude automatique arrêtée (TG_ATELIER_ETUDE=false)"
        if self.busy or self.paused:
            return None
        self.paused = busy_pc() or self._tired()
        if self.paused:
            return None
        self.follow()
        now = self.clock()
        e = self._unfinished() or Queue(self.folder()).next(
            self.lib, now, lambda x, text: identification.wants(x, text, now))
        if e is None:
            return None
        try:
            self.start(e["id"], alone=True)
        except ValueError:                             # une étude demandée entre-temps passe d'abord
            return None
        return e

    def _unfinished(self) -> Optional[Dict[str, Any]]:
        """Une étude à reprendre : coupée ou en panne, d'une forme plus
        ancienne, ou à qui il manque des réponses du modèle local. TRIES
        essais au plus ; son carnet lui évite de tout relire."""
        for rep in self.reports(KEEP):
            tries, done = int(rep.get("essais") or 0), rep.get("status") == "fini"
            old = int(rep.get("version") or 1) < VERSION
            if tries >= TRIES or (done and not old and not rep.get("a_completer")):
                continue
            cut = rep.get("status") == "interrompue"
            if old or cut or self.clock() - float(rep.get("at") or 0) >= AGAIN:
                return self.lib.get(rep["id"])
        return None

    def everything(self) -> Dict[str, Any]:
        """Met toute la bibliothèque en file : ce qui parle de trading est
        étudié, un fichier à la fois."""
        Queue(self.folder()).everything()
        if not self.busy:                              # lire tous les textes prend quelques secondes
            threading.Thread(target=self.auto, name="atelier-file", daemon=True).start()
        return {"ok": True, "message": "Toute la bibliothèque est en file : ce qui parle de trading sera étudié, un "
                                       "fichier à la fois, quand le PC est sur secteur."}

    def follow(self) -> List[Dict[str, Any]]:
        """Le suivi en argent fictif des idées « à étudier », une fois par
        jour, sur l'historique à jour du bot."""
        path, today = os.path.join(self.folder(), FOLLOWED), time.strftime("%Y-%m-%d", time.localtime(self.clock()))
        seen = autonomy.read_json(path)
        if seen.get("jour") == today or not any(r.get("code") == "a_etudier" for r in self.memory().items()):
            return seen.get("lignes") or []
        rows = greffes.follow(self.memory(), *load_recent())
        autonomy.write_json(path, {"jour": today, "lignes": rows})
        return rows


# ---------- Terminal ----------

def cli(lib: Any, which: str, say: Callable[[str], None] = print) -> int:
    """`atelier etudier <identifiant ou nom>` : les agents sur un élément de
    la bibliothèque, dans le terminal."""
    which = (which or "").strip().lower()
    items = [e for e in lib.entries() if e.get("kind") not in NOT_STUDIED and e.get("status") == "lu"]
    e = next((x for x in items if x["id"] == which), None) or next(
        (x for x in items if which and which in str(x.get("name", "")).lower()), None)
    if e is None:
        say("Élément introuvable (ou pas encore lu). Éléments que les agents peuvent étudier :")
        for x in items[:20]:
            say(f"  {x['id']}  {x.get('name')}")
        return 1
    say(f"Étude de « {e['name']} »…")
    say("\n" + lesson(Analyzer(lib).analyze(e["id"], say=say)))
    return 0


def show_ideas(lib: Any, say: Callable[[str], None] = print) -> int:
    """`atelier idees` : les idées déjà greffées sur la règle du bot, et ce
    qu'elles ont donné."""
    memory = Analyzer(lib).memory()
    ideas, tried = memory.items(), memory.tried()
    say(f"{len(ideas)} idée(s) de vos sources essayée(s) sur la règle du bot ({tried} avec les idées classiques) : marge "
        f"exigée sur le Calmar de {fr(greffes.margin(tried) * 100, '.0f')} %.")
    for r in ideas:
        said = ", ".join(str(s.get("nom", "")) for s in r.get("sources") or [])
        say(f"- {r['texte']} : {r['raison']}" + (f" ({said})" if said else ""))
    return 0
