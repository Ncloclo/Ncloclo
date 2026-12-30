"""
La technique que suit chaque section dans le trading auto (docs/TRADING_AUTO.md),
et ce qu'elle a donné dans l'étude (docs/TECHNIQUES.md). `python -m
research.techniques` écrit `techniques_etude.json` ; rien d'autre ne le change.
Argent fictif : rien d'ici ne touche à la règle du bot.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, Mapping, NamedTuple

from .labo_epreuves import RETAINED, TRIED

RULE, OUT = "regle", "ecart"
STUDY_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "techniques_etude.json")


class Choice(NamedTuple):
    """Ce que suit une section. `status` : une technique « retenue » (elle a
    réussi toutes les épreuves), « essai » (assez pour la suivre en argent
    fictif, pas assez pour y croire), la « regle » gelée du bot quand rien ne
    fait mieux, ou « ecart » : aucune ne gagne, la section reste en dehors."""
    section: str
    status: str
    buy: str = "regle"
    leave: str = "propre"
    numbers: Mapping[str, float] = {}
    mean_r: float = 0.0              # son gain moyen par trade, en R, dans les époques de vérification
    spread_r: float = 0.0            # l'écart-type de ce gain
    trades: int = 0
    day: str = ""                    # quand elle a été choisie

    @property
    def active(self) -> bool:
        return self.status != OUT


def _read(path: str) -> Dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        got = json.load(fh)
    return dict(got)


_STUDY = _read(STUDY_FILE)
BY_SECTION: Dict[str, Choice] = {name: Choice(name, s["status"], s["buy"], s["leave"], mean_r=s["mean_r"], spread_r=s["spread_r"], trades=s["trades"], day=_STUDY["at"])
                                 for name, s in _STUDY["sections"].items()}
# Ce que montre la page : les trois époques de l'étude, les épreuves manquées, et la candidate d'une section restée en dehors.
FIGURES: Dict[str, Dict[str, Any]] = {name: {"epochs": s["epochs"], "missed": s["missed"], "buy": s["buy"]} for name, s in _STUDY["sections"].items()}
__all__ = ["BY_SECTION", "FIGURES", "OUT", "RETAINED", "RULE", "TRIED", "Choice"]
