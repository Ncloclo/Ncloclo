"""« Pourquoi l'or monte quand les taux baissent ? » (docs/MECANISMES.md) :
Rachelle donne la raison que le bot connaît (trendguard/mecanismes.py) et ce
que les cours en montrent, en français et en anglais. Une réponse approfondie
s'ouvre dessus, et ses sources la vérifient (composition.py).
"""

from __future__ import annotations

from typing import Any, Mapping, Optional

from trendguard import mecanismes_texte, valeurs
from trendguard.mecanismes import Answer, answer
from trendguard.mecanismes_texte import Told
from trendguard.mecanismes_valeurs import values_in

IDEAS = {
    "fr": "Demandez-moi pourquoi un marché bouge : « Pourquoi l'or monte quand les taux baissent ? », « Qu'est-ce qui fait bouger le "
          "pétrole ? », « Quel est l'effet d'un dollar fort ? ».",
    "en": "Ask me why a market moves: “Why does gold rise when rates fall?”, “What drives the price of oil?”, “What is the effect of a "
          "strong dollar?”."}


def asked(message: str, ctx: Optional[Mapping[str, Any]] = None) -> Optional[Answer]:
    """La raison que demande cette question, parmi celles que le bot connaît ;
    None : elle n'en demande pas, ou elle parle du bot. `ctx` : les données du
    panneau, dont toutes les valeurs suivies."""
    rows = ((ctx or {}).get("valeurs") or {}).get("rows") or valeurs.unread()
    return answer(message, values_in(message, rows))


def told(message: str, ctx: Mapping[str, Any], lang: str) -> Optional[Told]:
    """Cette raison, écrite dans la langue des réponses."""
    got = asked(message, ctx)
    return mecanismes_texte.write(got, lang) if got is not None else None


def why_text(ctx: Mapping[str, Any], lang: str) -> str:
    """La réponse de Rachelle, ou des idées de questions."""
    got = told(str(ctx.get("message") or ""), ctx, lang)
    return got.text() if got is not None else IDEAS[lang]
