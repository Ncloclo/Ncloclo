"""Le bureau du bot (docs/RACHELLE.md) : la seule porte par laquelle Rachelle
lui parle. Elle ne connaît ni le web, ni les IA, ni votre bibliothèque : elle
demande au bot, qui interroge ses agents et lui rend une réponse.

    lesson, passages    ce que vous avez appris au bot, ce qu'il a lu
    research, follow    une question à approfondir : l'orchestre s'en charge
                        (orchestre.py), et l'on suit ses agents
    talk, converse      la conversation continue avec le modèle local
                        (dialogue.py) ; une vraie question y passe aussi par
                        une recherche
    note                ce que Rachelle a répondu sans lui, pour la suite

Rien ici n'agit : ni ordre, ni réglage, ni règle du bot.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Sequence

from .dialogue import FACTS, answers_alone
from .dossier import written
from .repartiteur import in_talk, plan

PASSAGES = 4                   # passages de la bibliothèque proposés pour une réponse immédiate


class Desk:
    """Ce que le bot fait pour Rachelle. `ai` : les IA consultables ;
    `library` : la bibliothèque de l'Atelier ; `orchestra` : ses agents ;
    `dialogue` : la conversation avec le modèle local. Chacun peut manquer :
    Rachelle répond alors avec ce qu'elle a."""

    def __init__(self, ai: Any = None, library: Any = None, orchestra: Any = None, dialogue: Any = None):
        self.ai, self.library, self.orchestra, self.dialogue = ai, library, orchestra, dialogue

    # ══════════════════════════════════════════════════════════════════
    # Ce que le bot sait déjà
    # ══════════════════════════════════════════════════════════════════

    def abilities(self) -> Dict[str, Any]:
        """Ce que Rachelle peut demander : une IA, des agents (et leurs
        dernières réponses), la lecture de fichiers, la conversation avec le
        modèle local et ses échanges."""
        return {"ai": self.ai.label if self.ai is not None else None, "orchestra": self.orchestra is not None,
                "attach": self.library is not None and self.orchestra is not None,
                "jobs": self.orchestra.recent() if self.orchestra is not None else [],
                "talk": self.dialogue.view(turns=True) if self.dialogue is not None and self.talks() else None}

    def describe(self, rows: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
        """Qui le bot peut consulter, et leur état mesuré, pour qu'elle le
        dise."""
        return self.orchestra.describe(rows) if self.orchestra is not None else {}

    def lesson(self, *said: str) -> Optional[Dict[str, Any]]:
        """La leçon que vous avez apprise au bot pour cette question (dite
        dans une langue ou l'autre), ou None."""
        try:
            return next((found for text in said if text and self.library is not None
                         for found in [self.library.lesson_for(text)] if found), None)
        except Exception:                              # bibliothèque illisible : réponse sans elle
            return None

    def passages(self, question: str) -> List[Dict[str, Any]]:
        """Ce que la bibliothèque dit de la question."""
        try:
            return self.library.search(question, PASSAGES) if self.library is not None else []
        except Exception:                              # bibliothèque illisible : réponse sans elle
            return []

    # ══════════════════════════════════════════════════════════════════
    # Une question à approfondir
    # ══════════════════════════════════════════════════════════════════

    def research(self, message: str, history: Any, ctx: Dict[str, Any], local: Dict[str, Any], lang: str = "fr",
                 files: Sequence[str] = (), deep: bool = False, hint: str = "", talk: bool = False) -> Optional[Dict[str, Any]]:
        """Le bot s'en charge s'il le juge utile : l'identifiant de l'enquête
        et l'itinéraire de ses agents, sinon None. `talk` : la réponse
        trouvée entrera dans la conversation du modèle local."""
        if self.orchestra is None:
            return None

        def noted(answer: str) -> None:
            self.dialogue.note(message, answer, lang, history, keep=FACTS)
        try:
            return self.orchestra.start(message, history, ctx, local, lang=lang, files=files, deep=deep, hint=hint,
                                        done=noted if talk else None)
        except Exception:                              # agents indisponibles : la réponse immédiate suffit
            return None

    def follow(self, jid: str) -> Dict[str, Any]:
        """Où en est une enquête : son itinéraire, la réponse qui s'écrit,
        puis la réponse."""
        snap = self.orchestra.get(jid) if self.orchestra is not None else None
        if snap is None:
            raise ValueError("réponse approfondie inconnue ou expirée")
        return snap

    # ══════════════════════════════════════════════════════════════════
    # La conversation avec le modèle local
    # ══════════════════════════════════════════════════════════════════

    def talks(self) -> bool:
        """Le bot a-t-il un modèle local à qui parler ?"""
        return self.dialogue is not None and self.dialogue.on()

    def talk(self, tid: str = "") -> Dict[str, Any]:
        """Où en est la conversation : un échange (`tid`), ou l'état du
        modèle."""
        turn = (self.dialogue.get(tid) if tid else self.dialogue.view()) if self._heard() else None
        if turn is None:
            raise ValueError("cet échange est oublié : le panneau a redémarré, ou la conversation a été effacée")
        return turn

    def steer(self, action: str, tid: str = "", lang: str = "fr", history: Any = None) -> Dict[str, Any]:
        """« Arrêter » (un échange), « Effacer » (les réponses des agents
        aussi), ou préparer le modèle quand la personne commence à écrire."""
        if action == "forget" and self.orchestra is not None:
            self.orchestra.forget()
            if not self.talks():
                return {"ok": True}
        self._heard()
        todo: Dict[str, Callable[[], Any]] = {"stop": lambda: self.dialogue.stop(tid), "forget": lambda: self.dialogue.forget(),
                                              "warm": lambda: self.dialogue.warm(lang, history)}
        if action not in todo:
            raise ValueError("action inconnue")
        todo[action]()
        return dict(self.talk(), ok=True)

    def _heard(self) -> bool:
        if not self.talks():
            raise ValueError("aucun modèle local à qui parler")
        return True

    def looks_up(self, question: str, ctx: Dict[str, Any], local: Dict[str, Any], hint: str = "") -> bool:
        """Dans une conversation, cette question demande-t-elle une recherche ?
        Une suite, un calcul, un mot en passant restent au modèle local."""
        return self.orchestra is not None and in_talk(question, local, plan(question, ctx, local, hint))

    def converse(self, message: str, question: str, local: Dict[str, Any], ctx: Dict[str, Any], lang: str = "fr",
                 history: Any = None, unread: str = "") -> Optional[Dict[str, Any]]:
        """Le message pour le modèle local : l'échange qui commence ; {} quand
        la réponse écrite de Rachelle dit déjà tout ; None s'il a trop de
        messages en attente."""
        if answers_alone(question, local):
            self.note(message, written(local), lang, history)
            return {}
        return self.dialogue.say(message, local, ctx, lang, history, unread)

    def note(self, message: str, answer: str, lang: str = "fr", history: Any = None) -> None:
        """Une réponse donnée sans le modèle local : il en lira le début."""
        self.dialogue.note(message, answer, lang, history)
