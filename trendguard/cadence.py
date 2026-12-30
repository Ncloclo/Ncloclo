"""
Quand le bot apprend (docs/ECOLE.md) : sans arrêt, sans gêner.

    sur secteur, personne au clavier   un pas après l'autre, une minute entre deux
    sur secteur, quelqu'un travaille   autant de repos que de travail, cinq minutes au moins
    sur batterie                       un pas toutes les vingt minutes
    sur un serveur                     un pas après l'autre : il n'y a pas de clavier

Un pas : une étude de vos fichiers (etude.py) ou un cycle d'apprentissage
(assimilation.py), chacun son tour, car le modèle local ne répond qu'à une
demande à la fois. Une question à Rachelle passe toujours d'abord
(modele_local.py), et le modèle local dont les lectures n'aboutissent plus se
repose : la mémoire du PC est pleine, insister le ralentirait pour rien. Ce
modèle garde aussi ses demandes passées : `lighten` les vide. Si vous vous
servez d'Ollama vous-même, le bot vous laisse la mémoire du PC.

Le fil tourne avec le panneau ; `atelier continu` fait de même dans un
terminal.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

from . import documents, ollama, systeme
from . import market_watch as mw
from .assimilation import Learner, running
from .modele_local import engaged, guest, reads, unasked

FIRST_DELAY = 120.0            # secondes après l'ouverture du panneau
AWAY = 300.0                   # sans un geste au clavier ou à la souris, personne ne se sert du PC
ALONE = 60.0                   # repos entre deux pas quand personne ne se sert du PC
BESIDE = 300.0                 # repos au moins quand quelqu'un travaille
BATTERY = 1200.0               # repos sur batterie
READS = 10                     # lectures du modèle local entre deux vidages de sa mémoire (environ 2 Go)

Pace = Tuple[float, str]       # secondes de repos, et pourquoi


def pace(spent: float, power: Optional[Mapping[str, Any]], idle: Optional[float]) -> Pace:
    """Le repos avant le prochain pas. `spent` : la durée du dernier ; `power` :
    l'alimentation (systeme.power_source ; None : inconnue, tenue pour le
    secteur) ; `idle` : les secondes sans geste (None : inconnues, quelqu'un
    est peut-être là)."""
    if power is not None and not power["ac"]:
        return BATTERY, "sur batterie : un pas toutes les 20 minutes"
    if idle is not None and idle >= AWAY:
        return ALONE, "sans arrêt : personne ne se sert du PC"
    return max(BESIDE, spent), "au ralenti : quelqu'un se sert du PC"


def measured(spent: float) -> Pace:
    """La cadence de maintenant, sur cette machine."""
    if systeme.on_server():
        return ALONE, "sans arrêt : un serveur n'a personne au clavier"
    return pace(spent, systeme.power_source(), systeme.idle_seconds())


def lighten(since: int) -> int:
    """Rend au PC la mémoire que le modèle local occupe pour rien. Ollama garde
    chaque demande passée, environ 200 Mo, jusqu'à 8 Go : le 29/12/2026, le
    modèle tenait ainsi 15 Go sur un PC qui en a 13,7 (docs/MODELES.md). Toutes
    les READS lectures, il est retiré de la mémoire, et se recharge à la
    suivante (13 à 21 secondes) ; jamais pendant une conversation, dont il garde
    le fil. Dès la première, si quelqu'un d'autre se sert d'Ollama. `since` : le
    compte des lectures au dernier vidage ; rend le nouveau."""
    count = reads()
    due = count - since >= READS or (count > since and guest())
    return count if due and not engaged() and ollama.unload() else since


class Runner:
    """Le fil qui fait apprendre le bot tant que le panneau est ouvert.
    `studies` : le bureau des études (etude.Analyzer) ; `rest(durée)` : la
    cadence (remplaçable dans les essais)."""

    def __init__(self, learner: Learner, first: float = FIRST_DELAY, studies: Any = None,
                 rest: Callable[[float], Pace] = measured):
        self.learner, self.studies, self.rest = learner, studies, rest
        self.first = first
        self.why = ""                                  # la cadence du moment, en mots
        self.studied = False                           # le dernier pas a lancé une étude
        self.failure = ""                              # la dernière panne écrite (une fois, pas à chaque pas)
        self.emptied = reads()                         # lectures du modèle local au dernier vidage de sa mémoire
        self.stop = threading.Event()
        self.thread: Optional[threading.Thread] = None

    def start(self) -> None:
        self.thread = threading.Thread(target=self._loop, name="atelier-apprentissage", daemon=True)
        self.thread.start()

    def now(self) -> bool:
        """Un cycle tout de suite, à part (bouton du panneau). Faux si un
        cycle tourne déjà."""
        if running():
            return False
        threading.Thread(target=self.learner.cycle, name="atelier-cycle", daemon=True).start()
        return True

    def status(self) -> Dict[str, Any]:
        """L'apprentissage en chiffres, et sa cadence."""
        return {**self.learner.status(), "pace": self.why}

    def _loop(self) -> None:
        if self.stop.wait(self.first):
            return
        while True:
            began = time.monotonic()
            try:
                with unasked():                             # une conversation en cours garde le modèle local
                    self.step()
                self.emptied = lighten(self.emptied)
                self.failure = ""
            except Exception as x:                          # le panneau ne s'arrête jamais pour ça
                self.tell(x)
            rest, self.why = self.rest(time.monotonic() - began)
            if self.stop.wait(rest):
                return

    def tell(self, x: Exception) -> None:
        """Une panne du fil s'écrit dans le journal de l'Atelier : sans cela,
        le bot cesserait d'apprendre sans que personne ne le sache."""
        text = f"apprentissage en panne : {mw.friendly_error(x)}"
        if text == self.failure:
            return
        try:
            with self.learner.session(wait=5) as st:
                self.learner.note(st, text)
            self.failure = text
        except (OSError, ValueError):                       # rien ne peut s'écrire (disque plein, cycle en cours) :
            return                                          # nouvel essai au pas suivant

    def step(self) -> str:
        """Un pas : rien pendant une étude ; une étude s'il y en a une à faire
        et que ce n'est pas le tour de l'apprentissage ; sinon un cycle."""
        self.learner.lib.start()                       # fichiers en attente de lecture
        if self.studies is not None and self.studies.busy:
            return "étude en cours"
        self.studied = not self.studied and self.studies is not None and self.studies.auto() is not None
        if self.studied:
            return "étude lancée"
        self.learner.cycle()
        return "cycle"


# ══════════════════════════════════════════════════════════════════════
# Dans le terminal
# ══════════════════════════════════════════════════════════════════════

def show(status: Mapping[str, Any], say: Callable[[str], None] = print) -> None:
    """L'apprentissage en clair, dans le terminal."""
    s, school = status, status["cursus"]
    acc = "—" if s["accuracy"] is None else f"{s['accuracy']} %"
    say(f"Documents : {s['documents']} ; compris {s['understood']} (dont {s['read']} par le modèle local), cherchés sur "
        f"le web {s['researched']}, soumis aux IA {s['asked']}")
    say("Appris par le bot : " + (", ".join(f"{documents.KIND_FR.get(k, k)} {n}" for k, n in s["derived"].items())
                                  or "rien encore"))
    say(f"École : {school['studied']} cours sur {school['total']} sujets, dont {school['added']} ajoutés par le bot ; "
        f"prochain : {school['next'] or '—'}")
    for m in school["matters"]:
        marks = " ; ".join(f"{label} {m[who][0]}/{m[who][1]}" for who, label in (
            ("bot", "bot"), ("model", "modèle local"), ("notes", "avec les notes du bot")) if m[who][1])
        say(f"  {m['matter']:<20} {m['studied']:>3} / {m['total']:<3} "
            + (f"niveau {m['degree']} ; " if m["degree"] else "") + (marks or "pas encore d'examen"))
    say(f"Exercices : {s['questions']} question(s), {s['due']} à revoir ; réussite sur 7 jours : {acc}")
    say(f"Aujourd'hui : {s['web_today']} lecture(s) du web, {s['usd_today']} $ dépensé(s) sur {s['budget']} $ "
        f"(partage : {s['share']})")
    local = ("non" if not s["local"] else "arrêté : ouvrez Ollama" if s["down"] else
             "laissé à un autre programme, qui se sert d'Ollama" if s["guest"] else "oui" if not s["rest"] else
             f"au repos jusqu'à {datetime.fromtimestamp(s['rest']).strftime('%H:%M')} (lectures trop lentes)")
    say(f"Modèle local : {local} ; YouTube : {'oui' if s['youtube'] else 'clé absente'} ; "
        f"IA en ligne avec prix déclaré : {', '.join(s['clouds']) or 'aucune'}")
    for x in s["log"][:5]:
        say(f"  · {datetime.fromtimestamp(x['at']).strftime('%d/%m %H:%M')} {x['text']}")


def learn_main(lib: Any, action: str, say: Callable[[str], None] = print) -> None:
    """`atelier apprendre` (un cycle), `atelier continu` (cycle après cycle, à
    la cadence du PC, jusqu'à Ctrl+C) ou `atelier progres`."""
    learner = Learner(lib)
    if action == "progres":
        show(learner.status(), say)
        return
    emptied = reads()
    try:
        while True:
            lib.start()
            began = time.monotonic()
            done = learner.cycle()
            for msg in done["done"] or ["rien à faire pour l'instant (tout est à jour, ou un autre cycle tourne déjà)"]:
                say(f"✓ {msg}")
            if action != "continu":
                break
            emptied = lighten(emptied)
            rest, why = measured(time.monotonic() - began)
            say(f"Prochain cycle dans {max(1, round(rest / 60))} minute(s), {why} (Ctrl+C pour arrêter).")
            time.sleep(rest)
    except KeyboardInterrupt:
        say("Apprentissage arrêté.")
