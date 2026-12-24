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
ligne, sans clé), avec les chiffres du moment ; puis, quand la question le
mérite, l'orchestre de Rachelle (panel/orchestre.py) : des agents en
parallèle (faits du bot, vos documents, actualités, web, vidéos, pièces
jointes, modèle local, IA en ligne), un vérificateur, un correcteur, la
fusion et un auditeur ; la réponse s'enrichit dans le chat, avec
l'itinéraire de chaque agent. PANEL_ASSISTANT_IA=false : aucune IA.
"""

from __future__ import annotations

import contextlib
import os
import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import v29
from trendguard import market_watch as mw
from trendguard import modele_local, modeles

from . import rachelle_en as en
from .rachelle_commun import NAME, country_of
from .rachelle_fr import SUGGESTIONS, WELCOME
from .rachelle_garde import REFUSED, guard
from .rachelle_passages import from_documents, lesson_answer
from .rachelle_sujets import local_answer, speaks, unread_note

MAX_MESSAGE = 1200


class AIHelper:
    """Les IA que l'orchestre de Rachelle peut consulter, par le socle
    multi-modèles (trendguard/modeles.py) : les IA en ligne dont la clé est
    dans .env (Claude de préférence) et le modèle local (Ollama). Le modèle
    local n'a plus à lire tout le contexte de Rachelle : l'orchestre lui
    donne un dossier à sa taille. PANEL_ASSISTANT_IA=false : aucune IA.
    `post` remplace l'envoi des demandes à toutes les IA (essais)."""

    def __init__(self, env: Optional[Dict[str, str]] = None, post: Optional[Callable[..., Any]] = None,
                 claude_factory: Optional[Callable[[str], Any]] = None, ledger_path: str = ""):
        env = os.environ if env is None else env
        self.env = env
        self.post = post or mw.http_post_json
        self.local_post = post or modele_local.post     # mot à mot : une réponse coupée garde ses phrases entières
        self.claude_factory = claude_factory
        self.ledger_path = ledger_path
        self.provider = None
        self.model = ""
        self._routes: Dict[str, Tuple[Any, str, str]] = {}
        self.enabled = v29._env_b("PANEL_ASSISTANT_IA", True, env, unknown=False)
        if not self.enabled:
            return
        for p, key, model in mw.configured(env):
            if p.name == "claude":
                model = (env.get("PANEL_ASSISTANT_MODEL") or modeles.RACHELLE_CLAUDE_MODEL).strip()
            self._routes[p.name] = (p, key, model)
        lp = modeles.local_provider(env)
        if lp is not None:
            self._routes[lp.name] = (lp, "", lp.model)
        if self._routes:
            first = self._routes.get("claude") or next(iter(self._routes.values()))
            self.provider, self.model = first[0], first[2]

    @property
    def label(self) -> Optional[str]:
        return self.provider.label if self.provider else None

    def routes(self) -> Dict[str, Tuple[Any, str, str]]:
        """(fournisseur, clé, modèle) de chaque IA consultable, par nom."""
        return dict(self._routes)

    def manifests(self) -> List[Any]:
        """Les modèles du registre que Rachelle peut consulter (le modèle de
        Rachelle pour Claude), le modèle local en dernier."""
        chosen = {n: r[2] for n, r in self._routes.items()}
        models = [m for m in modeles.with_model(modeles.registry(self.env), chosen) if m.provider in self._routes]
        return sorted(models, key=lambda m: (m.kind == "LOCAL", m.provider != "claude"))

    def consult(self, names: Sequence[str], prompt: Tuple[str, str], system: str, messages: List[Dict[str, str]],
                privacy: str = "INTERNAL", verify: Optional[Callable[[str], str]] = None,
                out_tokens: Optional[int] = None, web: bool = False, patience: float = modeles.LOCAL_TIMEOUT,
                ready: Callable[[], None] = lambda: None) -> Any:
        """Consulte les IA nommées (dans cet ordre, repli tracé) par le socle
        multi-modèles : invite enregistrée (`prompt` : identifiant et texte
        fixe), confidentialité, banc, disjoncteur et budgets vérifiés par
        modeles.execute ; chaque appel est inscrit dans la trace. Un modèle
        qui ne peut pas lire tout le dossier n'est pas appelé (Ollama le
        couperait sans prévenir). Le modèle local sert une question à la fois :
        son tour s'attend avant l'appel (`patience` secondes au plus), sans
        compter ni dans son délai ni dans sa trace ; `ready()` est appelé
        quand il vient. Rend une modeles.Execution."""
        user_text = "\n\n".join(str(m.get("content") or "") for m in messages)
        by = {m.provider: m for m in self.manifests()}
        models = [by[n] for n in names if n in by]
        fit = [m for m in models if modeles.fits(m, system + "\n" + user_text, self.env)]
        if not fit:
            why = "dossier trop long pour ce modèle" if models else "IA non configurée"
            return modeles.Execution(False, attempts=[{"provider": n, "refused": why} for n in names],
                                     code=modeles.UNAVAILABLE)
        local = any(m.kind == "LOCAL" for m in fit)
        try:
            with modele_local.conversation(patience) if local else contextlib.nullcontext():
                ready()
                with contextlib.closing(modeles.Ledger(self.ledger_path)) as led:
                    return modeles.execute("rachelle", prompt, user_text,
                                           lambda m: self._chat(m.provider, system, messages, out_tokens, web),
                                           env=self.env, ledger=led, base_privacy=privacy, models=fit, verify=verify)
        except modele_local.Busy as e:
            return modeles.Execution(False, attempts=[{"provider": "local", "refused": str(e)}],
                                     code=modeles.UNAVAILABLE)

    def _chat(self, name: str, system: str, messages: List[Dict[str, str]], out_tokens: Optional[int] = None,
              web: bool = False) -> Any:
        p, key, model = self._routes[name]
        return modeles.chat_call(p, key, model, system, messages, post=self.local_post if name == "local" else self.post,
                                 claude_factory=self.claude_factory, refusal=REFUSED, web=web, out_tokens=out_tokens)


class Assistant:
    """Rachelle : le garde-fou, puis la réponse immédiate (règles écrites et
    données du bot), puis, quand la question le mérite, l'orchestre
    (`orchestra`, panel/orchestre.py) qui l'approfondit en arrière-plan."""

    def __init__(self, ai: Optional[AIHelper] = None, library: Any = None, orchestra: Any = None):
        self.ai = ai
        self.library = library          # bibliothèque de l'Atelier (trendguard/documents.py)
        self.orchestra = orchestra      # agents de Rachelle (panel/orchestre.py)

    def info(self, lang: str = "fr") -> Dict[str, Any]:
        label = self.ai.label if self.ai else None
        extra = {"ai": label, "orchestra": self.orchestra is not None,
                 "attach": self.library is not None and self.orchestra is not None}
        if speaks(lang) == "fr":
            return {"name": NAME, "suggestions": SUGGESTIONS, "welcome": WELCOME, "lang": "fr", **extra}
        return {"name": NAME, "suggestions": en.SUGGESTIONS, "welcome": en.WELCOME, "lang": "en", **extra}

    def job(self, jid: Any) -> Dict[str, Any]:
        """Où en est une réponse approfondie (itinéraire, puis réponse)."""
        snap = self.orchestra.get(str(jid or "")) if self.orchestra is not None else None
        if snap is None:
            raise ValueError("réponse approfondie inconnue ou expirée")
        return snap

    def reply(self, message: Any, history: Any, ctx_fn: Callable[[], Dict[str, Any]],
              lang: str = "fr", country: str = "", message_en: Any = None, files: Any = None,
              deep: bool = False) -> Dict[str, Any]:
        """Réponse de Rachelle : garde-fou des secrets d'abord, puis leçon
        apprise, puis réponse intégrée tirée de l'état du bot (et de vos
        documents s'ils répondent vraiment à la question), donnée tout de
        suite ; l'orchestre l'approfondit ensuite quand la question le
        mérite (`job` : son itinéraire). `lang` : la langue de l'appareil
        (le français, l'anglais pour les autres en réponse intégrée ; les
        IA répondent dans la langue demandée) ; `country` : le pays de
        l'appareil ; `message_en` : la question traduite en anglais par
        l'appareil (elle sert à reconnaître le sujet) ; `files` : pièces
        jointes déjà rangées dans la bibliothèque ; `deep` : approfondir
        même une question simple (bouton « Approfondir »)."""
        message = str(message or "").strip()[:MAX_MESSAGE]
        code = str(lang or "fr").lower().split("-")[0]
        if not re.fullmatch(r"[a-z]{2,3}", code):
            code = "fr"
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
        hint = str(message_en or "").strip()[:MAX_MESSAGE] if local_lang != "fr" else ""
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
        found: List[Dict[str, Any]] = []
        if self.library is not None and not attached:
            try:
                lesson = self.library.lesson_for(message) or (hint and self.library.lesson_for(hint))
                if lesson:
                    return lesson_answer(lesson, local_lang)
                found = self.library.search(f"{message} {hint}", 4)
            except Exception:                              # bibliothèque illisible : réponse sans elle
                found = []
        question = hint or message
        local = from_documents(local_answer(question, ctx, local_lang), found, local_lang, question)
        local["source"] = "local"
        try:
            job = self.orchestra and self.orchestra.start(message, history, ctx, local, lang=code, files=attached,
                                                          deep=bool(deep), hint=hint)
        except Exception:                                  # orchestre indisponible : la réponse immédiate suffit
            job = None
        if job:
            local["job"] = job
            if not local.get("topics") and not local.get("documents"):
                local["answer"] = (("Je n'ai pas de réponse toute prête : mes agents cherchent pour vous (web, IA, "
                                    "vos documents)…") if local_lang == "fr" else
                                   "I have no ready-made answer: my agents are searching for you (web, AI, your "
                                   "documents)…")
        note = unread_note(local.get("shown") or [], ctx, local_lang)
        if note:
            local["answer"] += "\n" + note
        return local
