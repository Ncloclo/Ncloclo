"""Le carnet d'une étude (docs/ETUDE.md) : ce que les agents ont déjà lu d'une
source, écrit au fur et à mesure.

Sur ce PC, le modèle local met une minute par passage et trois par image. Un
panneau fermé en pleine étude ne doit pas tout refaire perdre : chaque réponse
est rangée sous l'empreinte de ce qui l'a produite (l'agent, son modèle, son
invite, le passage ou l'image). L'étude relancée reprend là où elle en était ;
une source, une invite ou un modèle qui change est relu, jamais deviné.
"""

from __future__ import annotations

import hashlib
import os
from typing import Any, Callable, Dict, Optional, Union

from . import autonomy

SUFFIX = ".lecture.json"


class Notebook:
    """Le carnet d'une source, dans `path` (créé à la première réponse)."""

    def __init__(self, path: str):
        self.path = path
        self._pages: Optional[Dict[str, Any]] = None
        self.reused = 0                                # réponses reprises du carnet

    def _load(self) -> Dict[str, Any]:
        if self._pages is None:
            pages = autonomy.read_to_rewrite(self.path).get("pages")
            self._pages = pages if isinstance(pages, dict) else {}
        return self._pages

    def once(self, agent: str, content: Union[str, bytes], make: Callable[[], Any]) -> Any:
        """La réponse déjà écrite de cet agent pour ce contenu ; sinon
        `make()`, écrite aussitôt. Une réponse absente (None : modèle
        injoignable) n'est pas gardée : elle sera redemandée."""
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        key = hashlib.sha256(agent.encode("utf-8") + b"\0" + data).hexdigest()[:24]
        pages = self._load()
        if key in pages:
            self.reused += 1
            return pages[key]
        got = make()
        if got is not None:
            pages[key] = got
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            autonomy.write_json(self.path, {"pages": pages})
        return got
