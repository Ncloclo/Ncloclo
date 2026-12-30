"""
Une valeur suivie dans une question « pourquoi » (docs/MECANISMES.md) : les mots
qui la nomment, et comment une phrase la dit, en français et en anglais :
« la livre turque baisse », « l'indice CAC 40 monte », « Nvidia ».
"""

from __future__ import annotations

from typing import Any, List, Mapping, Sequence

from . import valeurs_noms
from .mecanismes import Value
from .texte import plain

_LA = frozenset("livre couronne roupie hryvnia".split())                               # les autres monnaies et matières sont du masculin
_LES = frozenset("bovins jeunes obligations prets toutes".split())                     # « les bovins vivants baissent »
_MANY = frozenset("soybeans oats live feeder lean".split())                            # « soybeans fall »
_PROPER = frozenset("wti brent kansas european".split())                               # gardent leur majuscule au milieu d'une phrase


def _first(name: str) -> str:
    """Le premier mot d'un nom, à plat ("" : un nom chinois)."""
    return (plain(name).split() or [""])[0]


def _french(name: str, section: str) -> str:
    """Un nom au milieu d'une phrase française, avec son article."""
    first, low = _first(name), name[:1].lower() + name[1:]
    if section in ("stocks", "crypto"):
        return name
    if section == "indices":
        return f"l'indice {name}" if first not in ("fonds", "indice") else f"le {low}" if first == "fonds" else f"l'{low}"
    if "/" in name:
        return f"la paire {name}"
    if first == "toutes":
        return low
    return ("les " if first in _LES else "la " if first in _LA else "l'" if first[0] in "aeiou" or first == "huile" else "le ") + low


def _english(name: str, section: str) -> str:
    first, low = _first(name), name[:1].lower() + name[1:]
    if section in ("stocks", "crypto"):
        return name
    if section == "indices":
        return f"the {name}"
    if section == "forex":
        return f"the {name} pair" if "/" in name else f"the {low if first == 'euro' else name}"
    return name if first in _PROPER or name[1:2].isupper() else low


def value_of(row: Mapping[str, Any]) -> Value:
    """Une valeur suivie (une ligne du catalogue), telle qu'une question la
    nomme et qu'une phrase la dit."""
    section, code, name = str(row["section"]), str(row["code"]), str(row.get("full") or row["name"])
    page = valeurs_noms.article(row)
    if section == "bonds" or (section == "forex" and page[1] == "Currency pair"):        # une page pour toutes : leur nom de marché
        page = name, valeurs_noms.ENGLISH.get(code, name)
    fr, en = (x.split(" (")[0] for x in page)
    if section == "crypto" and fr.upper() == str(row["name"]):                           # « BNB », jamais « Bnb »
        fr = en = fr.upper()
    words = valeurs_noms.said([row]) | {plain(x) for x in (fr, en, name, str(row["name"]), code)}
    return Value(section, code, frozenset(w for w in words if len(w) > 1), (fr[:1].upper() + fr[1:], en), (_french(fr, section), _english(en, section)),
                 (_first(fr) in _LES, section == "bonds" or _first(en) in _MANY),
                 f"{code.upper()}USDT" if section == "crypto" else str(row["key"]),
                 -1 if section == "forex" and str(row["name"]).startswith("USD/") else 1)


def values_in(question: str, rows: Sequence[Mapping[str, Any]]) -> List[Value]:
    """Les valeurs du catalogue (`rows`) que nomme une question."""
    return [value_of(r) for r in valeurs_noms.find(question, rows)]
