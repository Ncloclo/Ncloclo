"""L'enquêteur du bot (docs/RACHELLE.md, docs/RECHERCHE_APPROFONDIE.md) : pour
une question de Rachelle, il interroge toutes ses sources en même temps, se
repose les questions restées sans réponse et les renvoie chercher.

    son cours   ce que l'École du bot sait déjà du sujet (cours.py) répond
                tout de suite, et la recherche le complète
    ses agents  encyclopédie, travaux de recherche, forums, réseaux sociaux,
                recherche web, Google Actualités, vidéos (enquete_sources.py)
    ses thèmes  une question qui met deux sujets en rapport ouvre plusieurs
                enquêtes : la question, et l'essentiel de chaque sujet

Une étape par agent, tous thèmes réunis. Seuls partent des noms de sujets et
quelques mots ; chaque lecture de Wikipédia ou d'arXiv est comptée (plafonds
d'une question et du jour), et une même page n'est lue qu'une fois.
"""

from __future__ import annotations

import re
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from trendguard import cours, cursus
from trendguard.enquete import Dossier, Piece, Theme, inquire
from trendguard.enquete_questions import Facet
from trendguard.enquete_sources import AGENTS, Means, Said, investigate
from trendguard.programme import NONE
from trendguard.youtube import Unavailable

from .demande import FINAL, Job
from .dossier import counted
from .orchestre_textes import listed

WEB_TIMEOUT = 8.0              # secondes par lecture de Wikipédia ou d'arXiv
WEB_CALLS_QUESTION = 14        # leurs lectures par question, au plus
WEB_CALLS_DAY = 300            # … et par jour
DEADLINE = 60.0                # secondes laissées à chacune des deux recherches
AGAIN = ("forums", "recherche", "web", "reseaux")      # la seconde : jamais YouTube (30 recherches par jour pour vos questions)
FRESH = 90 * 86400             # un cours plus ancien est relu en entier
CAP: Said = ("plafond de lectures du web atteint", "web reading cap reached")


class Reads:
    """Les lectures de Wikipédia et d'arXiv que demandent vos questions, dans
    le plafond du jour."""

    def __init__(self, fetch: Callable[[str, float], Any], clock: Callable[[], float]):
        self.fetch, self.clock, self.lock = fetch, clock, threading.Lock()
        self.day, self.n = "", 0

    def reader(self) -> Callable[[str], Any]:
        """La lecture d'une question : une même adresse n'est lue qu'une fois,
        même par deux agents à la fois. Une lecture manquée n'est pas gardée."""
        kept: Dict[str, "Future[Any]"] = {}
        calls = [0]

        def read(url: str) -> Any:
            with self.lock:
                page, mine = kept.get(url), False
                if page is None:
                    day = datetime.fromtimestamp(self.clock(), timezone.utc).strftime("%Y-%m-%d")
                    if self.day != day:
                        self.day, self.n = day, 0
                    if calls[0] >= WEB_CALLS_QUESTION or self.n >= WEB_CALLS_DAY:
                        raise Unavailable("part", CAP[0])
                    calls[0] += 1
                    self.n += 1
                    page = kept[url] = Future()
                    mine = True
            if mine:
                try:
                    page.set_result(self.fetch(url, WEB_TIMEOUT))
                except Exception as e:                 # dite à tous ceux qui l'attendent ; redemandée, elle sera relue
                    with self.lock:
                        kept.pop(url, None)
                    page.set_exception(e)
            return page.result()
        return read


def _once(details: Sequence[str]) -> List[str]:
    """Ce qu'un agent dit de plusieurs thèmes, sans répéter une page qu'il a
    lue pour deux d'entre eux."""
    kept: List[str] = []
    for d in sorted(dict.fromkeys(details), key=len, reverse=True):
        if not any(re.split(r" ?: ", d, maxsplit=1)[-1] in k for k in kept):
            kept.append(d)
    return [d for d in dict.fromkeys(details) if d in kept]


class Route:
    """L'itinéraire des agents, tous thèmes réunis : un agent a fini quand il a
    fini partout ; ce qu'il a trouvé l'emporte sur ce qu'il n'a pas trouvé."""

    def __init__(self, job: Job, agents: Sequence[Sequence[str]]):
        self.job, self.lock = job, threading.Lock()
        self.said: Dict[str, Dict[int, Tuple[str, str]]] = {
            a: {k: ("attente", "") for k, mine in enumerate(agents) if a in mine} for a in AGENTS}

    def tell(self, k: int) -> Callable[[str, str, Said], None]:
        """Ce que dit un agent du thème `k`."""
        def told(agent: str, state: str, detail: Said) -> None:
            with self.lock:
                mine = self.said[agent]
                mine[k] = (state, detail[1 if self.job.speak == "en" else 0])
                over = all(s in FINAL for s, _d in mine.values())
                best = next((s for s in ("ok", "echec", "saute", "vide") if any(x == s for x, _d in mine.values())), "vide")
                details = [d for s, d in mine.values() if s == best]
            self.job.step(agent, best if over else "en_cours", listed(self.job.speak, _once(details)) if over else "", again=True)
        return told


def recalled(job: Job, root: str) -> Tuple[List[Optional[Dossier]], List[bool]]:
    """Le cours du bot sur chaque sujet de la question, et s'il est récent :
    écrit avec une règle d'avant, il est relu."""
    found: List[Optional[Dossier]] = []
    fresh: List[bool] = []
    for topic in job.plan.topics:
        course = cours.load(root, topic.key) if root else None
        found.append(cours.recall(course) if course else None)
        fresh.append(bool(course and course.get("v") == cursus.VERSION and job.clock() - float(course.get("at") or 0) < FRESH))
    names = [t.fr if job.speak == "fr" else t.en or t.fr for t, d in zip(job.plan.topics, found) if d]
    job.step("cours", "ok" if names else "vide", job.say("course_ok", names=", ".join(names)) if names else job.say("course_none"))
    return found, fresh


def _known(theme: Theme, k: int, courses: Sequence[Optional[Dossier]]) -> Optional[Dossier]:
    """Ce que le bot sait déjà d'un thème : le cours de son sujet ; de la
    question qui en rapproche plusieurs, tous leurs cours."""
    mine = [d for d in (courses if k == 0 else courses[k - 1:k]) if d is not None]
    return Dossier(theme, [p for d in mine for p in d.parts], []) if mine else None


def _agents(job: Job, k: int, fresh: Sequence[bool], web: bool) -> Tuple[str, ...]:
    """Qui cherche pour un thème : tous, pour la question ; l'encyclopédie
    seule pour présenter un des sujets qu'elle rapproche. Un cours récent l'a
    déjà lue : elle n'est pas relue."""
    if not web:
        return ()
    learnt = all(fresh) and bool(fresh) if k == 0 else fresh[k - 1]
    if k:
        return () if learnt else ("encyclopedie",)
    return tuple(a for a in AGENTS if a != "encyclopedie" or not learnt)


def _light(theme: Theme, k: int, reader: str) -> Theme:
    """Pour présenter un sujet parmi d'autres, sa page dans votre langue
    suffit."""
    if k == 0:
        return theme
    fr, en = theme.pages
    return theme._replace(pages=(NONE, en) if reader == "en" else (fr, NONE))


def enquire(job: Job, means: Means, pieces: Sequence[Piece], root: str, web: bool,
            draft: Callable[[List[Dossier]], None]) -> Tuple[List[Dossier], List[Piece]]:
    """Les enquêtes d'une question, toutes en même temps : un dossier par
    thème, le principal d'abord, et tout ce que les agents ont lu. `pieces` :
    ce que le panneau et la bibliothèque ont déjà ; `root` : le dossier de
    l'École ; `web` : peut-on lire le web ? ; `draft(dossiers)` : appelé dès
    qu'une enquête avance."""
    themes = [_light(t, k, job.speak) for k, t in enumerate(job.plan.themes)]
    courses, fresh = recalled(job, root)
    agents = [_agents(job, k, fresh, web) for k in range(len(themes))]
    _quiet(job, agents, web)
    route = Route(job, agents)
    job.step("enqueteur", "en_cours", job.say("asks_wait"))
    now = [inquire(t, pieces if k == 0 else (), job.speak, known=_known(t, k, courses)) for k, t in enumerate(themes)]
    lock, asked, read = threading.Lock(), [], []       # type: threading.Lock, List[Facet], List[Piece]

    def advance(k: int, d: Dossier) -> None:
        with lock:
            now[k] = d
            so_far = list(now)
        draft(so_far)

    def asks(facets: Sequence[Facet]) -> None:
        with lock:
            asked.extend(facets)
        if facets:
            titles = ", ".join(f.title[1 if job.speak == "en" else 0] for f in facets)
            job.step("enqueteur", "en_cours", job.say("asks_again", n=len(facets), titles=titles))

    def one(k: int) -> Dossier:
        found, by = investigate(means, themes[k], agents[k], pieces if k == 0 else (), route.tell(k), second=k == 0,
                                known=_known(themes[k], k, courses), draft=lambda d: advance(k, d), again=AGAIN, asks=asks,
                                deadline=DEADLINE)
        with lock:
            read.extend(p for f in by.values() for p in f.pieces)
        advance(k, found)
        return found

    if any(d.answered() for d in now):
        draft(list(now))                               # ce que le bot sait déjà, tout de suite
    if web:
        with ThreadPoolExecutor(max_workers=max(1, len(themes)), thread_name_prefix=f"enquete-{job.id}") as pool:
            now = list(pool.map(one, range(len(themes))))
    ok, n, crossed = counted(now)
    again = job.say("asks_again", n=len(asked), titles=", ".join(f.title[1 if job.speak == "en" else 0] for f in asked)) if asked else ""
    job.step("enqueteur", "ok" if ok else "vide", listed(job.speak, [job.say("asks_done", ok=ok, n=n, crossed=crossed),
                                                                    *([again] if again else [])]))
    return now, read


def _quiet(job: Job, agents: Sequence[Sequence[str]], web: bool) -> None:
    """Les agents qui ne chercheront pas, et pourquoi."""
    for a in AGENTS:
        if not any(a in mine for mine in agents):
            why = "web_off" if not web else "learnt" if job.plan.topics else "no_terms"
            job.step(a, "saute", job.say(why))


def idle(job: Job, web: bool) -> None:
    """Rien à chercher (une question sur le bot, un fichier à lire) : les
    agents le disent."""
    for sid in ("cours", *AGENTS, "enqueteur"):
        job.step(sid, "saute", job.say("no_terms" if web or sid in ("cours", "enqueteur") else "web_off"))
