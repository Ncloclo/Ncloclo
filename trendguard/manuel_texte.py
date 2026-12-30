"""
Ce que le trading manuel vous écrit sur vos canaux d'alerte
(docs/TRADING_MANUEL.md) : un ordre exécuté, une position vendue, une alerte de
cours. Seulement si vous l'avez demandé. La page, elle, dit ces mêmes choses avec
ses propres phrases (panel/static/js/trading/mots.js), traduites. Les noms de ce
fichier servent aussi à l'export pour un tableur (manuel_export.py).
"""

from __future__ import annotations

from . import manuel_moteur as mm
from . import reperes as rp
from .texte import fr, fr_plain, prix

HOW = {"stop": "stop touché", "suiveur": "stop suiveur touché", "objectif": "objectif atteint", "manuel": "à votre demande"}
WHY_NOT = {"sous_stop": "le cours était déjà sous votre stop", "sur_objectif": "le cours était déjà au-dessus de votre objectif",
           "lie": "l'ordre lié s'est exécuté"}
# Dans l'export : type d'ordre, sortie, avis de la règle du bot le jour de l'achat (catalogue.buying).
KIND = {"marche": "au marché", "limite": "limite", "stop": "stop d'achat", "stop_limite": "stop-limite"}
SOLD = {"stop": "stop", "suiveur": "stop suiveur", "objectif": "objectif", "manuel": "vendu par vous"}
RULE = {"signal": "achat", "sans_acces": "achat, hors de portée", "proche": "proche d'un achat", "attendre": "en hausse, attendre",
        "baisse": "en baisse", "regime": "attend le bitcoin", "fixe": "parité fixe"}


def event(e: mm.Event, name: str) -> str:
    """Une phrase sur ce qui vient de se passer ; "" si elle ne mérite pas un
    message (un ordre posé, déplacé ou annulé par vous)."""
    at = f" à {prix(e.price)}" if e.price else ""
    gain = f", {fr(e.pnl, '+,.2f')} USDT" if e.pnl is not None else ""
    if e.what == "achat":
        said = f"achat exécuté{at}."
    elif e.what in ("vente", "allegement"):
        said = f"{'position vendue' if e.what == 'vente' else 'une part vendue'}{at}{gain} ({HOW.get(e.why, e.why)})."
    elif e.what == "expire":
        said = "ordre arrivé à la fin de sa validité, sans achat."
    elif e.what == "annule" and e.why in WHY_NOT:
        said = f"ordre annulé, {WHY_NOT[e.why]}."
    else:
        return ""
    return f"Trading manuel, argent fictif. {name} : {said}"


def alert(f: rp.Fired, name: str) -> str:
    """La phrase d'une alerte de cours."""
    level, at = fr_plain(f.level), f" Cours : {prix(f.price)}."
    said = {"au_dessus": f"le cours est passé au-dessus de {prix(f.level)}.", "en_dessous": f"le cours est passé sous {prix(f.level)}.",
            "hausse": f"+{level} % depuis la dernière clôture.", "baisse": f"−{level} % depuis la dernière clôture.",
            "rsi_haut": f"RSI au-dessus de {level} à la clôture.", "rsi_bas": f"RSI sous {level} à la clôture.",
            "moyenne_haut": f"clôture au-dessus de sa moyenne de {level} séances.",
            "moyenne_bas": f"clôture sous sa moyenne de {level} séances.", "plus_haut": f"clôture au plus haut de {level} séances.",
            "plus_bas": f"clôture au plus bas de {level} séances."}[f.kind]
    return f"Alerte. {name} : {said}{at}" + (f" Votre note : {f.text}" if f.text else "")
