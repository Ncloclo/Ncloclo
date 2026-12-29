"""Une question que le bot approfondit (docs/RACHELLE.md) : ce qu'elle demande,
l'itinéraire de ses agents, étape par étape, la réponse qui s'écrit et, à la
fin, la réponse vérifiée. Le chat lit `snapshot` toutes les secondes ; tous les
agents y écrivent en même temps.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from trendguard.garde_fou import redact

from .orchestre_textes import say
from .repartiteur import NOTHING, Plan

FINAL = ("ok", "vide", "saute", "echec")       # une étape finie : trouvé, rien trouvé, non consulté, en panne


@dataclass
class Job:
    """Une réponse approfondie en cours, ou finie."""
    id: str
    message: str
    lang: str = "fr"              # langue de l'appareil (fr, en, es…)
    speak: str = "fr"             # langue de Rachelle (fr ou en)
    hint: str = ""                # la question en anglais, traduite par l'appareil
    ctx: Dict[str, Any] = field(default_factory=dict)          # l'état du bot
    local: Dict[str, Any] = field(default_factory=dict)        # la réponse immédiate de Rachelle
    files: List[str] = field(default_factory=list)
    history: List[Dict[str, str]] = field(default_factory=list)
    plan: Plan = NOTHING          # ce que le bot va chercher
    why: str = ""
    done: Callable[[str], None] = lambda answer: None          # la réponse trouvée, dite à qui l'attend
    talk: bool = False            # le modèle local suit la conversation : il en gardera l'essentiel
    clock: Callable[[], float] = time.time
    created: float = 0.0
    order: List[str] = field(default_factory=list)
    steps: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    state: str = "en_cours"       # en_cours, fini, echec
    draft: str = ""               # la réponse en train de s'écrire
    facts: str = ""               # les faits du bot montrés dans la réponse
    answer: str = ""
    sources: List[Dict[str, Any]] = field(default_factory=list)
    next: List[str] = field(default_factory=list)              # les questions à poser ensuite
    grade: str = ""
    audit: List[str] = field(default_factory=list)
    finished: Optional[float] = None
    hidden: bool = False          # « Effacer » : elle ne se retrouve plus, et s'oublie à sa fin
    lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    @property
    def question(self) -> str:
        """La question à comprendre : sa traduction, quand l'appareil la donne."""
        return self.hint or self.message

    def say(self, key: str, **kw: Any) -> str:
        return say(self.speak, key, **kw)

    def route(self, steps: Sequence[Tuple[str, str]]) -> None:
        """L'itinéraire prévu : (étape, nom affiché), dans l'ordre."""
        with self.lock:
            self.order = [sid for sid, _label in steps]
            self.steps = {sid: {"id": sid, "label": label, "state": "attente", "detail": "", "ms": None} for sid, label in steps}

    def step(self, sid: str, state: str, detail: str = "", again: bool = False) -> None:
        """Où en est un agent. Une étape finie ne change plus : un agent qui
        répond après son délai n'est plus écouté ; `again` : il a cherché une
        seconde fois et complète ce qu'il avait trouvé."""
        with self.lock:
            s = self.steps.get(sid)
            if s is None or (s["state"] in FINAL and not again):
                return
            now = self.clock()
            if state == "en_cours" and s["state"] != "en_cours":
                s["t0"] = now
            if state in FINAL and s["ms"] is None:
                s["ms"] = int((now - s.get("t0", now)) * 1000)
            s["state"] = state
            if detail:
                s["detail"] = redact(detail)[:300]

    def write(self, draft: str, sources: Sequence[Dict[str, Any]] = ()) -> None:
        """La réponse telle qu'elle est écrite jusqu'ici, et ses sources."""
        with self.lock:
            self.draft, self.sources = draft, list(sources)

    def fail(self, why: str, core: str) -> None:
        """L'approfondissement s'arrête : l'itinéraire dit pourquoi, et ce qui
        était acquis (`core`) reste."""
        with self.lock:
            for s in self.steps.values():
                if s["state"] not in FINAL:
                    s["state"] = "echec"
                    s["detail"] = s["detail"] or why
            self.answer = (core + "\n\n" if core else "") + self.say("failed_job", why=why)
            self.state, self.draft, self.sources, self.finished = "echec", "", [], self.clock()

    def end(self, answer: str, grade: str, audit: List[str], sources: List[Dict[str, Any]], then: List[str]) -> None:
        """La réponse vérifiée, sa solidité, ses sources et la suite."""
        with self.lock:
            self.answer, self.grade, self.audit, self.sources, self.next = answer, grade, audit, sources, then
            self.state, self.draft, self.finished = "fini", "", self.clock()

    def snapshot(self) -> Dict[str, Any]:
        """Ce que montre le chat : l'itinéraire, la réponse en cours, puis la
        réponse, sa solidité et ses sources."""
        with self.lock:
            return {"id": self.id, "state": self.state, "lang": self.speak, "answer": self.answer, "draft": self.draft,
                    "steps": [{k: v for k, v in self.steps[s].items() if k != "t0"} for s in self.order],
                    "sources": [dict(s) for s in self.sources], "next": list(self.next), "grade": self.grade, "why": list(self.audit),
                    "elapsed": round((self.finished or self.clock()) - self.created, 1)}
