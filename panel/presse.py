"""Les actualités et vos valeurs : de quoi parle chaque article (docs/VALEURS.md).

Un article est relié aux valeurs qu'il nomme, quelle que soit leur section
(valeurs_noms.find : le titre, puis le résumé), et rangé dans les sections qu'il
concerne. Il est « à vous » s'il nomme une valeur de votre choix, une position
de vos sections ou une crypto du bot. Un article déjà lu ne l'est pas deux fois.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Sequence, Set, Tuple

from trendguard import acces, catalogue, valeurs_noms

from . import news

MOST = 6                                 # valeurs dites pour un article, au plus : celles de son titre d'abord
SECTIONS = frozenset(k for k, _name in acces.SECTIONS)


def _named(item: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> Tuple[List[str], List[str]]:
    """Les clés des valeurs que nomme cet article : dans son titre, puis dans son seul résumé."""
    title = [r["key"] for r in valeurs_noms.find(item["title"], rows)]
    return title, [r["key"] for r in valeurs_noms.find(item.get("summary") or "", rows) if r["key"] not in title]


class Reader:
    """Relie les articles aux valeurs du catalogue, chacun une seule fois."""

    def __init__(self) -> None:
        self._read: Dict[Tuple[str, str], Tuple[List[str], List[str]]] = {}
        self._known: Set[str] = set()

    def tagged(self, items: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]],
               own: Iterable[str] = (), held: Iterable[str] = ()) -> List[Dict[str, Any]]:
        """Les articles avec leurs valeurs (`values`, `title` : dite dans le
        titre), leurs sections (d'après le titre ; le résumé s'il est muet),
        « à vous » (`mine`) et l'alerte : un sujet sensible sur une valeur à
        vous, dans le titre. `own` : les cryptos du bot ; `held` : celles
        qu'il tient (`held` d'une valeur : dans l'un de vos portefeuilles)."""
        by_key = {r["key"]: r for r in rows}
        if self._known != set(by_key):                        # autre liste de valeurs : tout relire
            self._read, self._known = {}, set(by_key)
        self._read = {(i["url"], i["title"]): self._read.get((i["url"], i["title"])) or _named(i, rows) for i in items}
        kept = {k for k, r in by_key.items() if r.get("held")} | {a + acces.QUOTE for a in held}
        mine = kept | {k for k, r in by_key.items() if r.get("mine")} | {a + acces.QUOTE for a in own}
        out = []
        for i in items:
            title, more = self._read[i["url"], i["title"]]
            keys = [*title, *more][:MOST]
            values = [{"key": k, "code": by_key[k]["code"], "section": by_key[k]["section"], **catalogue.names(by_key[k]),
                       "title": k in title, "mine": k in mine, "held": k in kept} for k in keys]
            sections = dict.fromkeys([*([i["category"]] if i["category"] in SECTIONS else []),
                                      *(v["section"] for v in values if v["title"] or not title)])
            out.append(dict(i, values=values, sections=list(sections), mine=any(k in mine for k in keys),
                            alert=bool(i.get("alert")) or (news.sensitive(i["title"]) and any(k in mine for k in title))))
        return out


def about(items: Sequence[Mapping[str, Any]], kind: str) -> List[Mapping[str, Any]]:
    """Les articles d'une section (« forex »), ou de toute la finance hors
    cryptos (« finance »)."""
    if kind == "finance":
        return [i for i in items if i.get("category") != "crypto"]
    return [i for i in items if kind in (i.get("sections") or [i.get("category")])]


def naming(items: Sequence[Mapping[str, Any]], keys: Iterable[str]) -> List[Mapping[str, Any]]:
    """Les articles qui nomment l'une de ces valeurs, dans leur titre d'abord."""
    wanted = set(keys)
    told = [(i, [v for v in i.get("values") or [] if v["key"] in wanted]) for i in items]
    return [i for i, _v in sorted((x for x in told if x[1]), key=lambda x: not any(v.get("title") for v in x[1]))]
