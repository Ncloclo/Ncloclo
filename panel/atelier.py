"""Page « Atelier » du panneau : apprendre au bot (fichiers, textes, leçons,
trendguard/documents.py) et modifier son code (éditeur protégé,
panel/editeur.py). Tout se passe sur ce PC, sans IA en ligne.

L'éditeur n'est ouvert que si le panneau écoute sur ce PC seulement
(127.0.0.1) : depuis un téléphone, l'Atelier charge des fichiers mais ne
touche pas au code.
"""

from __future__ import annotations

import os
from typing import Any, Dict, Optional, Tuple

from trendguard import documents, identification, parcours
from trendguard.systeme import on_server

DEMO = "Atelier indisponible en démonstration"
SHOWN, LEARNT = 300, 40            # de vos contenus, et de ce que le bot a appris seul, montrés au plus
NOTES = [
    "Les fichiers, textes et leçons restent sur ce PC (dossier data_atelier) : aucun n'est envoyé à un "
    "service extérieur, aucune IA en ligne ne les lit.",
    "Rachelle cite vos documents dans ses réponses ; une leçon que vous lui apprenez passe avant sa "
    "réponse intégrée.",
    "La règle de trading ne change jamais à cause d'un document : une idée passe d'abord par une étude "
    "reproductible, jugée hors échantillon (paramètres gelés).",
    "Apprentissage continu : sans arrêt quand personne ne se sert du PC, plus doucement sinon, le bot résume vos "
    "documents, cherche des cas semblables (Wikipédia, arXiv, YouTube avec une clé) et s'exerce. Seuls les mots du "
    "sujet partent vers le web et les IA en ligne (1 $ par jour au plus) ; ce qu'il en rapporte est marqué « à "
    "vérifier ».",
    "École : huit matières au même titre, de la licence au doctorat, puis chaque valeur suivie. Un cours naît d'une "
    "enquête : le bot se pose ses questions et cite la phrase qui répond à chacune. Chaque semaine, un examen fait de "
    "phrases qu'il n'a jamais lues mesure ce que le bot et le modèle local savent.",
    "Entraînement : le bot apprend de ses cours à retrouver un passage par ce qu'il veut dire, même écrit avec d'autres "
    "mots. Vos documents se cherchent ainsi, sur ce PC ; ils ne servent jamais à l'entraîner.",
    "Code : les fichiers qui gardent l'argent réel sont en lecture seule ; chaque modification est "
    "contrôlée, gardée par un commit et annulable. Le bot la prend en compte à son prochain démarrage.",
    "Études : treize agents lisent, écoutent et regardent sur ce PC les vidéos, audios, images et documents que vous "
    "chargez (aucune vidéo n'est téléchargée sur YouTube ou ailleurs), vérifient chaque règle, puis rejouent la "
    "stratégie et ses idées sur les données du bot. Rien ne change dans le bot sans étude reproductible et sans votre "
    "accord.",
    "Un fichier ajouté qui parle de trading est étudié tout seul, un à la fois, quand le PC est sur secteur "
    "(TG_ATELIER_ETUDE=false dans .env l'arrête).",
]


class AtelierRoutes:
    """Routes de l'Atelier, mêlées à l'application du panneau (PanelApp)."""

    library: Any
    editor: Any
    runner: Any                                     # apprentissage continu (trendguard/cadence.py)
    advisor: Any                                    # conseiller (panel/conseiller.py)
    studies: Any                                    # agents d'étude (trendguard/etude.py)
    loopback: bool
    demo: bool

    # ---------- État ----------

    def editor_state(self) -> Tuple[bool, str]:
        """(ouvert, raison) de l'éditeur de code."""
        if self.demo or self.editor is None:
            return False, "éditeur fermé en démonstration"
        if not self.loopback:
            return False, ("éditeur fermé par Internet : ouvrez le panneau par votre tunnel SSH" if on_server() else
                           "éditeur fermé : le panneau est ouvert au réseau ; il ne s'ouvre que sur ce PC "
                           "(panneau lancé sans --host)")
        return self.editor.available()

    def _lib(self) -> Any:
        if self.library is None:
            raise ValueError(DEMO)
        return self.library

    def _ed(self) -> Any:
        ok, why = self.editor_state()
        if not ok:
            raise ValueError(why)
        return self.editor

    def atelier_view(self) -> Dict[str, Any]:
        """La bibliothèque, ses outils de lecture et l'état de l'éditeur."""
        ok, why = self.editor_state()
        out: Dict[str, Any] = {"notes": NOTES, "editor": {"enabled": ok, "reason": why, "frozen": ok and self.editor.frozen(),
                                                          "history": []},
                               "library": None, "max_upload": documents.MAX_UPLOAD}
        if ok:
            out["editor"]["history"] = self.editor.history(20)
        if self.library is not None:
            self.library.start()                       # fichiers restés en attente
            items, taught = self.library.entries(), documents.DERIVED + ("cours",)
            yours = [e for e in items if e.get("kind") not in taught]
            out["library"] = {"summary": {**self.library.summary(), "yours": len(yours)}, "kinds": documents.KIND_FR,
                              "items": yours[:SHOWN],
                              "learnt": [e for e in items if e.get("kind") in taught][:LEARNT],      # par le bot : à part des vôtres
                              "tools": documents.tools(getattr(self.library, "env", None))}
        runner = getattr(self, "runner", None)
        out["learning"] = runner.status() if runner is not None else None
        studies = getattr(self, "studies", None)
        out["studies"] = studies.view() if studies is not None and not self.demo else None
        if runner is not None and not self.demo:          # ce que les agents de l'École ont fait de chacun de vos contenus
            learner = runner.learner
            out["routes"] = parcours.every(learner.own()[:SHOWN], learner.state(), studies.brief if studies is not None else lambda eid: {})
        return out

    # ---------- Bibliothèque ----------

    def atelier_upload(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Range un fichier reçu par le panneau, puis lance sa lecture."""
        lib = self._lib()
        src = documents.received(str(body.get("token", "")), lib.root)
        e = lib.add_file(src, str(body.get("name") or "fichier"), str(body.get("note") or ""))
        lib.start()
        msg = ("Ce fichier est déjà dans la bibliothèque." if e.get("duplicate")
               else f"« {e['name']} » est rangé ; sa lecture commence.")
        return {"ok": True, "message": msg, "item": e}

    def atelier_note(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Garde un texte tapé dans le panneau."""
        e = self._lib().add_text(str(body.get("title") or ""), str(body.get("text") or ""))
        return {"ok": True, "message": f"Texte gardé : {e['passages']} passage(s).", "item": e}

    def atelier_lesson(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Apprend une leçon (question, réponse) à Rachelle."""
        e = self._lib().add_lesson(str(body.get("question") or ""), str(body.get("answer") or ""))
        return {"ok": True, "message": "Leçon apprise : Rachelle répondra ainsi à cette question.", "item": e}

    def atelier_remove(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Retire un élément de la bibliothèque, et son étude."""
        eid = str(body.get("id") or "")
        ok = self._lib().remove(eid)
        studies = getattr(self, "studies", None)
        if ok and studies is not None:
            studies.forget(eid)
        return {"ok": ok, "message": "Retiré de la bibliothèque." if ok else "Élément introuvable."}

    def atelier_nature(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Votre choix : ce qu'est un contenu ("" : le bot en juge). Il passe
        avant ses signes et l'avis du modèle local ; une technique part à
        l'étude si elle ne l'a pas été."""
        nature = str(body.get("nature") or "")
        if nature and nature not in identification.NATURES:
            raise ValueError("nature inconnue")
        e = self._lib().set_nature(str(body.get("id") or ""), nature)
        if e is None:
            return {"ok": False, "message": "Élément introuvable."}
        studies = getattr(self, "studies", None)
        msg = "C'est noté : le bot en tient compte dès son prochain cycle."
        if nature == identification.TECHNIQUE and studies is not None and not self.demo and not studies.brief(e["id"]):
            try:
                studies.start(e["id"])
                msg = "C'est noté : son étude par les treize agents commence."
            except ValueError as x:                   # une étude à la fois : celle-ci se lancera ensuite
                msg = f"C'est noté. Son étude n'a pas commencé : {x}."
        return {"ok": True, "message": msg, "item": e}

    def atelier_retry(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Relit un fichier (après l'installation d'un outil)."""
        e = self._lib().retry(str(body.get("id") or ""))
        return {"ok": e is not None, "message": "Lecture relancée." if e else "Élément introuvable."}

    def atelier_cycle(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Un cycle d'apprentissage tout de suite (étudier, comprendre, chercher,
        interroger, s'exercer), sans attendre le prochain."""
        runner = getattr(self, "runner", None)
        if self.demo or runner is None:
            raise ValueError(DEMO)
        started = runner.now()
        return {"ok": started, "message": "Cycle d'apprentissage lancé : le résultat s'affiche dans un moment."
                if started else "Un cycle d'apprentissage est déjà en cours."}

    def atelier_training(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """L'entraînement du bot : installer le réseau qui lit par le sens,
        revenir à l'origine (ce réseau seul) ou reprendre la couche entraînée."""
        runner = getattr(self, "runner", None)
        if self.demo or runner is None:
            raise ValueError(DEMO)
        trainer, action = runner.learner.trainer, str(body.get("action") or "")
        if trainer is None:
            raise ValueError("entraînement arrêté (TG_ATELIER_ENTRAINEMENT=false dans .env)")
        if action == "installer":
            started = trainer.install()
            return {"ok": started, "message": "Téléchargement lancé : le bot lira par le sens dès qu'il sera complet." if started
                    else "Ce réseau est déjà installé, ou il arrive."}
        if action not in ("origine", "reprendre"):
            raise ValueError("action inconnue")
        trainer.origin(action == "origine")
        return {"ok": True, "message": "Revenu à l'origine : le bot se sert du réseau de DeepMind seul. La couche entraînée est gardée."
                if action == "origine" else "La couche entraînée est de nouveau en service."}

    def atelier_study(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Les agents d'étude sur un élément lu de la bibliothèque (dans un
        fil), ou, avec `tout`, sur tout ce qui y parle de trading, un fichier à
        la fois."""
        studies = getattr(self, "studies", None)
        if self.demo or studies is None:
            raise ValueError(DEMO)
        return studies.everything() if body.get("tout") is True else studies.start(str(body.get("id") or ""))

    # ---------- Conseiller ----------

    def _adv(self) -> Any:
        advisor = getattr(self, "advisor", None)
        if self.demo or advisor is None:
            raise ValueError(DEMO)
        return advisor

    def conseiller_view(self) -> Dict[str, Any]:
        """Réponses approfondies, propositions et questions du bot."""
        advisor = getattr(self, "advisor", None)
        return advisor.view() if advisor is not None and not self.demo else {"disabled": DEMO}

    def conseiller_ask(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Une question pour une réponse approfondie (préparée dans un fil)."""
        return self._adv().start(str(body.get("question") or ""), getattr(self, "assistant_context", dict))

    def conseiller_review(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """L'auto-diagnostic, tout de suite."""
        return self._adv().review()

    def conseiller_apply(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Applique une proposition validée (éditeur protégé, sur ce PC seulement)."""
        self._ed()
        return self._adv().apply(str(body.get("id") or ""))

    def conseiller_dismiss(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Écarte une proposition."""
        return self._adv().dismiss(str(body.get("id") or ""))

    def conseiller_reply(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Votre réponse à une question du bot (gardée comme leçon)."""
        return self._adv().reply(str(body.get("id") or ""), str(body.get("answer") or ""))

    def atelier_text(self, eid: str) -> Dict[str, Any]:
        """Le texte que le bot a tiré d'un élément (début seulement)."""
        lib = self._lib()
        e = lib.get(eid)
        if e is None:
            raise ValueError("élément introuvable")
        text = lib.text_of(eid)
        return {"item": e, "text": text[:20000], "truncated": len(text) > 20000, "chars": len(text)}

    def atelier_search(self, query: str) -> Dict[str, Any]:
        """Ce que le bot retrouve dans la bibliothèque pour une question."""
        lib = self._lib()
        lesson = lib.lesson_for(query)
        return {"query": query, "lesson": lesson, "passages": lib.nearest(query, 6)}

    # ---------- Code ----------

    def atelier_files(self) -> Dict[str, Any]:
        """Les fichiers du code, avec leur protection."""
        return {"files": self._ed().files()}

    def atelier_file(self, path: str) -> Dict[str, Any]:
        """Le contenu d'un fichier du code."""
        return self._ed().read(path)

    def atelier_save(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Contrôle et garde une modification du code (un commit)."""
        return self._ed().save(str(body.get("path") or ""), body.get("content"),
                               str(body.get("message") or ""), str(body.get("sha") or ""))

    def atelier_undo(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """Annule une modification du code (un nouveau commit)."""
        return self._ed().undo(str(body.get("id") or ""))


def drop_received(token: str, root: Optional[str]) -> None:
    """Efface un fichier reçu mais refusé (il ne reste pas dans l'arrivée)."""
    if not root:
        return
    try:
        os.remove(documents.received(token, root))
    except (ValueError, OSError):
        pass

