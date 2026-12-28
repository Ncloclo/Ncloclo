"""L'aiguilleur (docs/ETUDE.md) : de quoi parle une source, et mérite-t-elle une
étude ? Une étude prend de quelques secondes à une heure sur ce PC : un cours
de réseau ou une facture n'y passent pas.

- le sujet : les notions de trading dites (etude_motifs.CONCEPTS), sur combien
  de lignes, et les règles déjà lisibles ;
- la file : les fichiers ajoutés sont étudiés tout seuls, un à la fois, sur
  secteur seulement, si le sujet s'y prête ; un fichier relu (un outil de
  lecture installé depuis) y revient. Les cours, les leçons et ce que le bot a
  lui-même appris n'y entrent pas.
"""

from __future__ import annotations

import dataclasses
import os
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from . import autonomy, documents
from .etude_lecture import Line, language, lines_of
from .etude_motifs import concepts
from .etude_regles import extract

ENOUGH = 3                           # notions pour une étude demandée (ou une seule règle lisible)
ALONE, ALONE_WITH_RULE = 5, 4        # notions pour une étude que personne n'a demandée
CLEAR = 2                            # règles lisibles d'emblée : une note de trois lignes peut tout dire
READ = ("fr", "en")                  # langues que lisent les motifs
QUEUE = "auto.json"                  # ce que la file a déjà vu, à côté des études
STUDIED = "étudiée"
TRIES = 3                            # reprises d'une étude interrompue, au plus
# Ce que l'étude ne prend pas : ce que le bot a lui-même appris (synthèses,
# web, IA), les leçons, les fichiers illisibles ; la file, pas non plus les
# cours de son programme.
NOT_STUDIED = documents.DERIVED + ("lecon", "autre")
NOT_ALONE = NOT_STUDIED + ("cours",)


@dataclasses.dataclass(frozen=True)
class Survey:
    """De quoi parle une source."""
    language: str                    # reconnue par Whisper, "" pour un document
    notions: Dict[str, int]          # notion : nombre de lignes
    rules: int                       # règles lues par motifs

    def worth(self, alone: bool = False) -> bool:
        """Mérite-t-elle une étude ? `alone` : personne ne l'a demandée."""
        n = len(self.notions)
        if alone:
            return n >= ALONE or self.rules >= CLEAR or (n >= ALONE_WITH_RULE and self.rules > 0)
        return n >= ENOUGH or self.rules > 0

    @property
    def text(self) -> str:
        said = ", ".join(sorted(self.notions, key=lambda k: -self.notions[k])[:6])
        return (f"{len(self.notions)} notion(s) de trading" + (f" ({said})" if said else "")
                + f", {self.rules} règle(s) lisible(s) d'emblée")


def survey(lines: Sequence[Line], tongue: str = "") -> Survey:
    """L'aiguilleur sur les lignes d'une source."""
    found, _sig = extract(list(lines))
    return Survey(tongue, concepts(lines), len({f["type"] for f in found}))


def worthy(e: Dict[str, Any], text: str) -> Tuple[bool, str]:
    """Un contenu mérite-t-il une étude que personne n'a demandée, d'après ses
    seules notions, et ce qui en a été vu ?"""
    s = survey(lines_of(text), language(text))
    return s.worth(alone=True), s.text


class Queue:
    """La file des études que personne n'a demandées (`folder` : le dossier
    des études). À la première ouverture, seuls les fichiers ajoutés ensuite
    y entrent ; `everything` y met aussi ceux qui y étaient déjà."""

    def __init__(self, folder: str):
        self.path = os.path.join(folder, QUEUE)

    def load(self) -> Dict[str, Any]:
        d = autonomy.read_to_rewrite(self.path)
        return {"depuis": d.get("depuis"), "vus": d["vus"] if isinstance(d.get("vus"), dict) else {}}

    def _save(self, d: Dict[str, Any]) -> None:
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        autonomy.write_json(self.path, d)

    def everything(self) -> None:
        """Toute la bibliothèque, à la demande du propriétaire ; ce qui a déjà
        son étude n'est pas refait."""
        d = self.load()
        self._save({"depuis": 0.0, "vus": {k: v for k, v in d["vus"].items() if v.get("quoi") == STUDIED}})

    def mark(self, e: Dict[str, Any], what: str) -> None:
        """Une source regardée, et ce qui en a été décidé."""
        d = self.load()
        d["vus"][e["id"]] = {"signes": e.get("chars"), "quoi": what}
        self._save(d)

    def waiting(self, entries: Sequence[Dict[str, Any]], now: float) -> List[Dict[str, Any]]:
        """Les sources que la file n'a pas encore regardées (ou dont le texte
        a changé depuis), de la plus ancienne à la plus récente."""
        d = self.load()
        if d["depuis"] is None:
            d["depuis"] = now
            self._save(d)
        return [e for e in reversed(list(entries))
                if e.get("status") == "lu" and e.get("kind") not in NOT_ALONE
                and float(e.get("added") or 0) >= float(d["depuis"])
                and (d["vus"].get(e["id"]) or {"signes": -1})["signes"] != e.get("chars")]

    def next(self, lib: Any, now: float,
             wants: Callable[[Dict[str, Any], str], Tuple[bool, str]] = worthy) -> Optional[Dict[str, Any]]:
        """La prochaine source à étudier ; celles que `wants` laisse sont
        notées, pour n'être regardées qu'une fois."""
        for e in self.waiting(lib.entries(), now):
            good, seen = wants(e, lib.text_of(e["id"]))
            if good:
                return e
            self.mark(e, f"laissée : {seen}")
        return None
