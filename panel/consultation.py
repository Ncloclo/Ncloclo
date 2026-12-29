"""Consulter une IA pour Rachelle (docs/RACHELLE.md), par le socle multi-modèles
(trendguard/modeles.py) : invite enregistrée, confidentialité, banc,
disjoncteur, budget et trace. L'orchestre (panel/orchestre.py) lui fait lire un
dossier ; la conversation avec le modèle local (panel/dialogue.py), le fil de
vos messages.
"""

from __future__ import annotations

import contextlib
import functools
import os
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import v29
from trendguard import market_watch as mw
from trendguard import modele_local, modeles, profil
from trendguard.garde_fou import REFUSED

VOICE_LASTS = 30.0             # secondes avant de redemander à la trace lequel des modèles de ce PC parle


def system_for(lang: str, base: str) -> str:
    """La consigne d'une IA : le texte enregistré, plus la langue de la
    réponse quand l'appareil en parle une autre que le français."""
    code = str(lang or "fr").lower().split("-")[0]
    if code == "fr":
        return base
    name = profil.language_name(code, "fr")
    native = profil.language_name(code, code)
    return (base + f"\nLANGUE : réponds uniquement en {name} ({native}), quelle que soit la langue du dossier "
            "ou de la question ; garde les nombres exactement comme ils sont écrits dans le dossier.")


def why_not(ex: Any) -> Tuple[str, str]:
    """Pourquoi une IA n'a pas répondu : écartée par le routeur (« saute » :
    non évaluée au banc, confidentialité, disjoncteur, budget) ou en échec."""
    for a in ex.attempts:
        if a.get("refused"):
            return "saute", str(a["refused"])
    for a in ex.attempts:
        if a.get("error"):
            return "echec", str(a["error"])
    return "echec", "aucune réponse"


class AIHelper:
    """Les IA que le bot peut consulter pour Rachelle : les IA en ligne dont
    la clé est dans .env (Claude de préférence) et les modèles de ce PC
    (Ollama), à qui l'orchestre donne un dossier à leur taille ; de ceux-ci, un
    seul répond aux personnes (`voice`). PANEL_ASSISTANT_IA=false : aucune IA.
    `post` remplace l'envoi des demandes à toutes les IA (essais)."""

    def __init__(self, env: Optional[Dict[str, str]] = None, post: Optional[Callable[..., Any]] = None,
                 claude_factory: Optional[Callable[[str], Any]] = None, ledger_path: str = ""):
        env = os.environ if env is None else env
        self.env = env
        self.post = post or mw.http_post_json
        self.local_post = post or modele_local.post     # mot à mot : une réponse coupée garde ses phrases entières
        self.local_glance = post or modele_local.glance
        self.claude_factory = claude_factory
        self.ledger_path = ledger_path
        self.provider = None
        self.model = ""
        self._routes: Dict[str, Tuple[Any, str, str]] = {}
        self._voice: Optional[Tuple[float, str]] = None
        self.enabled = v29._env_b("PANEL_ASSISTANT_IA", True, env, unknown=False)
        if not self.enabled:
            return
        for p, key, model in mw.configured(env):
            if p.name == "claude":
                model = (env.get("PANEL_ASSISTANT_MODEL") or modeles.RACHELLE_CLAUDE_MODEL).strip()
            self._routes[p.name] = (p, key, model)
        for lp in modeles.local_providers(env):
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

    def voice(self) -> str:
        """Le modèle de ce PC qui écrit les réponses et parle avec vous
        (modeles.voice) ; "" : aucun."""
        if self._voice is None or time.monotonic() - self._voice[0] > VOICE_LASTS:
            with contextlib.closing(modeles.Ledger(self.ledger_path)) as led:
                self._voice = (time.monotonic(), modeles.voice(self.env, led) if self.enabled else "")
        return self._voice[1]

    def manifests(self) -> List[Any]:
        """Les modèles du registre que Rachelle peut consulter (le modèle de
        Rachelle pour Claude), ceux de ce PC en dernier."""
        chosen = {n: r[2] for n, r in self._routes.items()}
        models = [m for m in modeles.with_model(modeles.registry(self.env), chosen) if m.provider in self._routes]
        return sorted(models, key=lambda m: (m.kind == "LOCAL", m.provider != "claude"))

    def consult(self, names: Sequence[str], prompt: Tuple[str, str], system: str, messages: List[Dict[str, str]],
                privacy: str = "INTERNAL", verify: Optional[Callable[[str], str]] = None,
                out_tokens: Optional[int] = None, web: bool = False, patience: float = modeles.LOCAL_TIMEOUT,
                ready: Callable[[], None] = lambda: None, hear: Optional[Callable[[str], None]] = None,
                leave: Optional[Callable[[], bool]] = None, insist: bool = False) -> Any:
        """Consulte les IA nommées (dans cet ordre, repli tracé) par le socle
        multi-modèles : invite enregistrée (`prompt` : identifiant et texte
        fixe), confidentialité, banc, disjoncteur et budgets vérifiés par
        modeles.execute ; chaque appel est inscrit dans la trace. Un modèle
        qui ne peut pas lire tout le dossier n'est pas appelé (Ollama le
        couperait sans prévenir). Le modèle local sert une question à la fois :
        son tour s'attend avant l'appel (`patience` secondes au plus), sans
        compter ni dans son délai ni dans sa trace ; `ready()` est appelé
        quand il vient. Dans une conversation avec lui (panel/dialogue.py),
        `hear(texte)` suit ce qu'il écrit, `leave()` l'arrête et `insist`
        passe outre son disjoncteur. Rend une modeles.Execution."""
        user_text = "\n\n".join(str(m.get("content") or "") for m in messages)
        by = {m.provider: m for m in self.manifests()}
        models = [by[n] for n in names if n in by]
        fit = [m for m in models if modeles.fits(m, system + "\n" + user_text, self.env)]
        if not fit:
            why = "dossier trop long pour ce modèle" if models else "IA non configurée"
            return modeles.Execution(False, attempts=[{"provider": n, "refused": why} for n in names],
                                     code=modeles.UNAVAILABLE)
        local = any(m.kind == "LOCAL" for m in fit)
        live = {k: v for k, v in (("hear", hear), ("leave", leave)) if v is not None}
        try:
            with modele_local.conversation(patience) if local else contextlib.nullcontext():
                ready()
                with contextlib.closing(modeles.Ledger(self.ledger_path)) as led:
                    return modeles.execute("rachelle", prompt, user_text,
                                           lambda m: self._chat(m.provider, system, messages, out_tokens, web, live),
                                           env=self.env, ledger=led, base_privacy=privacy, models=fit, verify=verify,
                                           insist=insist)
        except modele_local.Busy as e:
            return modeles.Execution(False, attempts=[{"provider": fit[0].provider, "refused": str(e)}],
                                     code=modeles.UNAVAILABLE)

    def _chat(self, name: str, system: str, messages: List[Dict[str, str]], out_tokens: Optional[int], web: bool,
              live: Dict[str, Callable[..., Any]]) -> Any:
        p, key, model = self._routes[name]
        post = functools.partial(self.local_post, **live) if name in modeles.LOCALS else self.post
        return modeles.chat_call(p, key, model, system, messages, post=post, claude_factory=self.claude_factory,
                                 refusal=REFUSED, web=web, out_tokens=out_tokens)

    def read_ahead(self, system: str, messages: List[Dict[str, str]], leave: Callable[[], bool]) -> None:
        """Fait lire d'avance au modèle local le début d'une conversation, qui
        finit par un message de la personne : la suite n'aura plus qu'à lire
        ce qui s'y ajoute. Aucune réponse n'en sort : rien à vérifier, ni à
        inscrire dans la trace. `leave()` l'arrête."""
        p, key, model = self._routes[self.voice()]
        with modele_local.conversation():
            modeles.chat_call(p, key, model, system, messages, out_tokens=1,
                              post=functools.partial(self.local_glance, leave=leave))
