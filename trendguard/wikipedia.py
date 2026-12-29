"""
Lire Wikipédia, en français et en anglais : le seul endroit du bot qui le
fasse, pour ses études (assimilation.py), ses enquêtes (enquete_sources.py) et
les réponses de Rachelle.

`read(adresse)` fait chaque lecture : c'est celui qui la demande qui la compte
et la plafonne. Trop occupé, Wikipédia est redemandé une fois ; ensuite, c'est
une panne (`NoAnswer`), jamais « aucune page ». Une page d'homonymie (« ETF peut
désigner… ») ne définit rien : écartée.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
from typing import Any, Callable, Dict, List, Optional

from . import market_watch as mw

API = {"fr": "https://fr.wikipedia.org/w/api.php?", "en": "https://en.wikipedia.org/w/api.php?"}
RETRY_PAUSE = 5.0              # secondes avant de redemander à Wikipédia trop occupé (une seule fois ; sa règle)
INTRO = 2500                   # caractères d'une introduction, pour choisir la page
GOOD = 2                       # ce que vaut une page qui parle du sujet et de finance (pertinence.closeness)
Page = Dict[str, Any]          # title, extract, english (les titres anglais de la même page)
Read = Callable[[str], Any]
Judge = Callable[[str, str], int]        # (titre, texte) : à quel point cette page parle du sujet


class NoAnswer(RuntimeError):
    """Wikipédia répond par une erreur (« recherche trop occupée ») : ce n'est
    pas « aucune page trouvée »."""


def _ask(read: Read, lang: str, again: bool = True, **params: Any) -> Dict[str, Any]:
    """Une réponse de Wikipédia. Trop occupée (une erreur écrite dans une
    réponse normale) ou trop sollicitée : redemandée une fois, un instant
    après ; ensuite, c'est une panne."""
    try:
        got = json.loads(read(API[lang] + urllib.parse.urlencode({"action": "query", "format": "json", **params})))
        if got.get("error"):
            raise NoAnswer("Wikipédia : " + str(got["error"].get("info") or got["error"].get("code"))[:200])
        return got
    except (NoAnswer, mw.HttpError) as x:
        if not again or getattr(x, "status", 429) not in (429, 503):
            raise
    time.sleep(RETRY_PAUSE)
    return _ask(read, lang, again=False, **params)


def _texts(read: Read, lang: str, intro: Optional[int], **which: Any) -> Dict[str, Page]:
    """Le texte de pages désignées par leur numéro ou leur titre, par numéro."""
    short = {"exintro": 1, "exchars": intro} if intro else {}
    got = _ask(read, lang, prop="extracts|langlinks|pageprops", ppprop="disambiguation", explaintext=1, **short,
               lllang="en", **which)
    out: Dict[str, Page] = {}
    for number, p in (got.get("query", {}).get("pages") or {}).items():
        title, text = str(p.get("title") or ""), str(p.get("extract") or "").strip()
        if title and text and "disambiguation" not in (p.get("pageprops") or {}):
            links = [str(x.get("*") or x.get("title") or "") for x in p.get("langlinks") or [] if x.get("lang") == "en"]
            out[str(number)] = {"title": title, "extract": text, "english": [t for t in links if t]}
    return out


def pages(read: Read, lang: str, query: str, limit: int, intro: Optional[int] = None) -> List[Page]:
    """Les premières pages d'une recherche, dans son ordre, en deux lectures :
    l'introduction de chacune, coupée à `intro` caractères ; l'article entier
    sans `intro`, une seule page alors."""
    hits = _ask(read, lang, list="search", srsearch=query, srlimit=limit)
    ids = [str(h["pageid"]) for h in hits.get("query", {}).get("search", []) if "pageid" in h]
    found = _texts(read, lang, intro, pageids="|".join(ids)) if ids else {}
    return [found[i] for i in ids if i in found]


def article(read: Read, lang: str, name: str, judge: Optional[Judge] = None, least: int = 0) -> Optional[Page]:
    """L'article entier d'un sujet : celui qui porte ce titre (une lecture, ses
    redirections suivies) ; sinon, avec `judge(titre, texte)`, le plus proche
    des trois premiers d'une recherche (0 : il ne parle pas du sujet). `least` :
    ce titre n'est pas vérifié ; sa page doit alors valoir au moins cela, et
    une meilleure passe devant (l'« AirDrop » d'Apple n'est pas celui des
    cryptos)."""
    page = next(iter(_texts(read, lang, None, titles=name, redirects=1).values()), None)
    if judge is None or (page is not None and not least):
        return page
    mine = _worth(judge, page) if page is not None else 0
    if mine >= GOOD:
        return page
    near = [(_worth(judge, p), -k, p) for k, p in enumerate(pages(read, lang, re.sub(r"\s*\(.*?\)", "", name), 3, INTRO))]
    best = max(near, key=lambda x: x[:2], default=None)
    if best is None or best[0] <= max(mine, least - 1):
        return page if mine >= max(least, 1) else None
    return next(iter(_texts(read, lang, None, titles=best[2]["title"], redirects=1).values()), None)


def _worth(judge: Judge, page: Page) -> int:
    """Ce que vaut une page, sur son introduction ; un article qui ne nomme le
    sujet que plus loin (« Ordre de bourse » pour un ordre stop) vaut 1."""
    titles = (page["title"], *page["english"])
    return max(judge(t, page["extract"][:INTRO]) for t in titles) or min(1, max(judge(t, page["extract"]) for t in titles))


def url(lang: str, title: str) -> str:
    """L'adresse d'une page, à citer."""
    return f"https://{lang}.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))
