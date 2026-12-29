"""Rachelle, l'assistante du panneau : fenêtre de dialogue, polie et
chaleureuse, sur les objectifs du bot, les marchés crypto et financiers, le
trading, la connexion et la configuration d'un téléphone, l'utilisation de
l'interface et l'accès au panneau.

Sécurité d'abord (garde-fou appliqué AVANT toute réponse) :
- une information secrète collée (clé API, secret, mot de passe, code, phrase
  de récupération) est masquée : jamais envoyée à une IA, jamais enregistrée,
  et l'utilisateur est invité à la révoquer ;
- toute demande qui mettrait sa sécurité en jeu (révéler une clé ou le
  fichier .env, contourner une protection, exposer le panneau sur Internet,
  activer les retraits, déplacer des fonds) est refusée en une phrase, sans
  autre détail ;
- l'assistant ne voit que des données publiques (état du bot, marchés) et
  ne peut rien modifier : il n'a aucun accès aux clés ni aux ordres.

Réponses : d'abord, tout de suite, la base de connaissances intégrée (hors
ligne, sans clé), avec les chiffres du moment. Pour tout le reste, Rachelle ne
s'adresse qu'au bot (panel/bureau.py) : ses agents consultent en même temps
votre bibliothèque, le web, les forums, les vidéos, le modèle local et les IA
en ligne, puis lui rendent une seule réponse, vérifiée, avec l'itinéraire de
chacun. La conversation continue avec le modèle local passe par la même porte.
PANEL_ASSISTANT_IA=false : aucune IA.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional

from trendguard.garde_fou import guard

from . import rachelle_en as en
from .bureau import Desk
from .rachelle_commun import NAME, country_of
from .rachelle_fr import SUGGESTIONS, WELCOME
from .rachelle_passages import from_documents, lesson_answer
from .rachelle_sujets import local_answer, speaks, unread_note

MAX_MESSAGE = 1200


def _code(lang: Any) -> str:
    """La langue de l'appareil (« pt » de « pt-BR »), le français si elle ne
    se lit pas."""
    code = str(lang or "fr").lower().split("-")[0]
    return code if re.fullmatch(r"[a-z]{2,3}", code) else "fr"


class Assistant:
    """Rachelle : le garde-fou, puis la réponse immédiate (règles écrites et
    données du bot) ; le reste, elle le demande au bot (`desk`,
    panel/bureau.py), sa seule porte vers ses agents et le modèle local."""

    def __init__(self, desk: Optional[Desk] = None):
        self.desk = desk or Desk()

    def info(self, lang: str = "fr") -> Dict[str, Any]:
        """L'accueil de Rachelle, ce qu'elle peut demander au bot, et la
        conversation en cours avec le modèle local."""
        extra = self.desk.abilities()
        if speaks(lang) == "fr":
            return {"name": NAME, "suggestions": SUGGESTIONS, "welcome": WELCOME, "lang": "fr", **extra}
        return {"name": NAME, "suggestions": en.SUGGESTIONS, "welcome": en.WELCOME, "lang": "en", **extra}

    def job(self, jid: Any) -> Dict[str, Any]:
        """Où en est une réponse approfondie (itinéraire, puis réponse)."""
        return self.desk.follow(str(jid or ""))

    def talk(self, tid: str = "") -> Dict[str, Any]:
        """Où en est la conversation avec le modèle local."""
        return self.desk.talk(tid)

    def steer(self, body: Dict[str, Any]) -> Dict[str, Any]:
        """« Arrêter », « Effacer », ou préparer le modèle local."""
        return self.desk.steer(str(body.get("action") or ""), str(body.get("id") or ""), _code(body.get("lang")), body.get("history"))

    def _converse(self, message: str, question: str, history: Any, ctx: Dict[str, Any], local: Dict[str, Any],
                  lang: str, unread: str) -> Dict[str, Any]:
        """La suite d'un message dans une conversation : le modèle local
        reprend la réponse écrite (`turn` : son échange), sauf si elle dit
        déjà tout. `unread` : les données qui ne se lisent pas, à dire."""
        turn = self.desk.converse(message, question, local, ctx, lang, history, unread)
        if turn is None:
            busy = "Je réponds encore à vos messages précédents : laissez-moi finir, ou arrêtez-moi."
            return dict(local, answer=busy if local["lang"] == "fr" else en.BUSY, actions=[])
        if not turn:
            return dict(local, answer=local["answer"] + (unread and "\n" + unread))
        return dict(local, turn=turn, source="modele")

    def reply(self, message: Any, history: Any, ctx_fn: Callable[[], Dict[str, Any]],
              lang: str = "fr", country: str = "", message_en: Any = None, files: Any = None,
              deep: bool = False, talk: bool = False) -> Dict[str, Any]:
        """Réponse de Rachelle : garde-fou des secrets d'abord, puis leçon
        apprise, puis réponse intégrée tirée de l'état du bot (et de vos
        documents s'ils répondent vraiment à la question), donnée tout de
        suite ; le bot l'approfondit ensuite quand la question le mérite
        (`job` : l'itinéraire de ses agents), ou le modèle local prend la
        suite de la conversation (`talk` ; `turn` : son échange). `lang` : la
        langue de l'appareil (le français, l'anglais pour les autres en
        réponse intégrée ; les IA répondent dans la langue demandée) ;
        `country` : le pays de l'appareil ; `message_en` : la question
        traduite en anglais par l'appareil (elle sert à reconnaître le sujet) ;
        `files` : pièces jointes déjà rangées dans la bibliothèque ; `deep` :
        approfondir même une question simple (bouton « Approfondir »)."""
        message = str(message or "").strip()[:MAX_MESSAGE]
        code = _code(lang)
        local_lang = speaks(code)
        attached = [str(f) for f in (files if isinstance(files, list) else [])
                    if re.fullmatch(r"[0-9a-f]{12}", str(f))][:5]
        if not message and attached:
            message = "Que contient ce fichier ?" if local_lang == "fr" else "What does this file contain?"
        if not message:
            return {"answer": "Je vous écoute : que souhaitez-vous savoir ?" if local_lang == "fr" else en.LISTENING,
                    "actions": [], "suggestions": (SUGGESTIONS if local_lang == "fr" else en.SUGGESTIONS)[:4],
                    "source": "local", "lang": local_lang}
        g = guard(message)
        hint = "" if local_lang == "fr" else message if code == "en" else str(message_en or "").strip()[:MAX_MESSAGE]
        if g is None and hint:
            g = guard(hint)                                # la traduction passe aussi le garde-fou
        if g:
            kind, text = g
            if local_lang != "fr":
                text = en.MASKED if kind == "masked" else en.REFUSED
            return {"answer": text, "actions": [], "suggestions": [], "source": "garde-fou",
                    "refused": True, "masked": kind == "masked", "lang": local_lang}
        ctx = dict(ctx_fn())
        ctx["country"] = country_of(ctx, country)
        talk = talk and self.desk.talks()
        lesson = None if attached else self.desk.lesson(message, hint)
        if lesson:
            said = lesson_answer(lesson, local_lang)
            if talk:
                self.desk.note(message, said["answer"], code, history)
            return said
        question = hint or message
        found = [] if attached else self.desk.passages(message if hint == message else f"{message} {hint}")
        local = from_documents(local_answer(question, ctx, local_lang), found, local_lang, question)
        local["source"] = "local"
        note = unread_note(local.get("shown") or [], ctx, local_lang)
        asked = bool(deep or attached)
        chat = talk and not asked                          # le modèle local répond, sauf si la question se cherche
        job = None if chat and not self.desk.looks_up(question, ctx, local, hint) else self.desk.research(
            message, history, ctx, local, code, attached, bool(deep), hint, talk)
        if job is None and chat:
            return self._converse(message, question, history, ctx, local, code, note)
        if job:
            local["job"] = job
            if not local.get("topics") and not local.get("documents"):
                local["answer"] = (("Je n'ai pas de réponse toute prête : le bot interroge ses agents (web, IA, vos "
                                    "documents)…") if local_lang == "fr" else
                                   "I have no ready-made answer: the bot is asking its agents (web, AI, your documents)…")
        if note:
            local["answer"] += "\n" + note
        return local
