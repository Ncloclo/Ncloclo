"""
Les agents qui réunissent les sources d'une enquête (enquete.py), tous en même
temps : chacun lit sa famille de sources, ne garde que ce qui parle du sujet,
et dit ce qu'il a trouvé ou pourquoi il n'a rien lu.

    encyclopédie   Wikipédia, l'article entier, en français et en anglais
    recherche      arXiv (finance, économie), OpenAlex, sinon Crossref
    forums         Stack Exchange, Hacker News
    réseaux        Mastodon
    web            la recherche d'Ollama (avec sa clé), sinon Marginalia
    google         Google Actualités : les titres du mois
    vidéos         YouTube (avec votre clé) : titre, description et moments

`investigate` fait l'enquête entière : une première recherche, puis une
seconde, ciblée, pour chaque question restée sans réponse suffisante. Un sujet
que le bot a déjà étudié repart de son cours (`known`).

Seuls partent le nom du sujet et quelques mots de recherche. Ce qui revient
est une DONNÉE, à vérifier. Un site qui ne répond pas est dit : jamais « rien
trouvé » à sa place.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from . import bibliotheque, documents, wikipedia, youtube
from .enquete import EXTRACTS, PRICED, Dossier, Facet, Piece, Theme, bare, inquire, piece, spoken
from .extraits import excerpt
from .pertinence import FINANCE, Named, closeness, speaks_of
from .programme import NONE, WIDER
from .texte import plain
from .toile import BY_ID, Terms, Toile
from .youtube import Unavailable

ARTICLE = 60_000               # caractères lus d'un article de Wikipédia, au plus
SHOWN = 1500                   # caractères montrés d'une source
NAME_WAIT = 25.0               # secondes d'attente du nom anglais que donne l'encyclopédie
SAID_WAIT = 60.0               # … quand le modèle local le traduit
DEADLINE = 90.0                # secondes laissées à une recherche ; l'agent en retard est dit
AGAIN = 3                      # questions reprises dans la seconde recherche, au plus
Said = Tuple[str, str]         # en français, en anglais


# Pourquoi une source se tait (youtube.Unavailable), pour qui lit l'anglais.
SILENT_EN = {"cle": "no key", "refusee": "key refused", "quota": "the day's quota is used up", "part": "today's share is done",
             "pause": "asks for a pause"}


def silence(name: str, e: Unavailable) -> Said:
    """Une source qui n'a pas répondu, et pourquoi."""
    text = str(e).rstrip(".")
    return text if name in text else f"{name} : {text}", f"{name}: {SILENT_EN.get(e.code, 'no answer')}"


class Found(NamedTuple):
    """Ce qu'un agent rapporte : ses sources, son état (ok, vide, saute,
    echec) et ce qu'il en dit."""
    pieces: List[Piece]
    state: str
    detail: Said


class Means:
    """Les moyens d'une enquête. `read(adresse)` : une page de Wikipédia ou
    d'arXiv, comptée par celui qui enquête (`Unavailable` : plafond atteint) ;
    `web` : les autres sources publiques ; `videos` : YouTube ; `who` :
    « rachelle » ou « atelier », pour sa part des recherches de YouTube ;
    `translate(texte)` : les mots anglais à chercher, quand aucune page ne les
    donne ("" : on ne sait pas)."""

    def __init__(self, read: Callable[[str], Any], web: Optional[Toile] = None, videos: Optional[youtube.Client] = None,
                 who: str = "atelier", reader: str = "fr", translate: Optional[Callable[[str], str]] = None):
        self.read, self.web, self.videos, self.who, self.reader = read, web, videos, who, reader
        self.translate = translate


def _same(theme: Theme) -> str:
    """Le nom français, à défaut de l'anglais : « tontine », « yield farming »,
    « livret A » s'écrivent ainsi partout. Des mots libres ne diraient rien."""
    return "" if theme.loose else bare(theme.fr)


class Name:
    """Le nom anglais du sujet. Quand on ne le connaît pas, l'encyclopédie le
    lit dans la page française : les agents qui cherchent en anglais
    l'attendent. `found` : le vrai, ou "" quand personne ne l'a donné."""

    def __init__(self, known: str = "", patience: float = NAME_WAIT):
        self.value = self.found = known
        self._known, self.patience = threading.Event(), patience
        if known:
            self._known.set()

    def give(self, value: str) -> None:
        if value and not self._known.is_set():
            self.value = self.found = value
            self._known.set()

    def give_up(self, theme: Theme) -> None:
        """Personne ne le donnera plus : le nom français en tient lieu."""
        if not self._known.is_set():
            self.value = _same(theme)
            self._known.set()

    def get(self) -> str:
        self._known.wait(self.patience)
        return self.value


# ══════════════════════════════════════════════════════════════════════
# Un agent par famille de sources
# ══════════════════════════════════════════════════════════════════════

def _encyclopedia(m: Means, theme: Theme, name: Name, more: str) -> Found:
    """L'article entier du sujet, en français puis en anglais : celui que le
    programme d'études a vérifié, sinon celui qui porte son nom, sinon le plus
    proche d'une recherche. Un nom que personne n'a vérifié peut en cacher un
    autre : sa page doit parler de finance, ou aucune autre ne pas mieux
    répondre (pour un cours, ou dans l'autre langue : aucune, alors)."""
    pieces: List[Piece] = []
    silent: List[Said] = []
    linked: List[str] = []                             # les titres anglais que donne la page française : le même sujet
    for lang, checked in zip(("fr", "en"), theme.pages):
        if lang == "en" and not name.value and m.translate is not None:
            name.give(m.translate(theme.question or theme.fr))      # aucune page française : le modèle local le traduit
        wanted = checked.lstrip(WIDER) or (theme.fr if lang == "fr" else theme.en or name.value or _same(theme))
        if not wanted or checked == NONE:
            continue
        said = theme.question if theme.question and lang == m.reader else bare(wanted)
        sure = checked or wanted in linked or theme.nature in PRICED
        try:
            page = wikipedia.article(m.read, lang, wanted, lambda title, text, said=said: closeness(said, text, title),
                                     0 if sure else 1 if lang == m.reader and m.who != "atelier" else wikipedia.GOOD)
        except Unavailable as e:                       # plafond du jour atteint
            silent.append((str(e), str(e)))
            continue
        except Exception:                              # injoignable, trop occupé ou illisible : dit, l'autre langue est lue
            silent.append((f"Wikipédia ({lang}) sans réponse", f"no answer from Wikipedia ({lang})"))
            continue
        if page is None:
            continue
        if lang == "fr" and page["english"]:
            linked = page["english"]
            name.give(linked[0])
        elif lang == "en":
            name.give(wanted)
        text = page["extract"][:ARTICLE]
        own = not checked.startswith(WIDER) if checked else _devoted(theme, lang, page)
        pieces.append(piece("wikipedia", "encyclopedie", f"Wikipédia ({lang}) : {page['title']}", excerpt(text, SHOWN),
                            wikipedia.url(lang, page["title"]), full=text, own=own))
    if not pieces:
        return _nothing(silent, ("aucun article sur ce sujet", "no article on this subject"))
    return Found(pieces, "ok", _listed("article", [p["title"].split(" : ", 1)[1] for p in pieces]))


def _devoted(theme: Theme, lang: str, page: wikipedia.Page) -> bool:
    """Un article consacré au sujet : il porte son nom (en français ou en
    anglais), ou le dit dès son début. Sinon (« stop suiveur » mène à « Ordre
    de bourse »), seules comptent ses phrases qui le nomment."""
    names = {plain(bare(n)) for n in (theme.named(lang), theme.en) if n}
    return (not names.isdisjoint(plain(bare(t)) for t in (page["title"], *page["english"]))
            or speaks_of(theme.named(lang), f"{page['title']} {page['extract'][:400]}"))


def _papers(m: Means, theme: Theme, name: Name, more: str) -> Found:
    """Des travaux de recherche : arXiv, puis OpenAlex (sinon Crossref) ; leur
    titre ou leur résumé nomme le sujet."""
    english = name.get()
    if not english:
        return _unnamed()
    pieces: List[Piece] = []
    silent: List[Said] = []
    if not more:
        try:
            pieces += [piece("arxiv", "recherche", "arXiv : " + p["title"][:160], excerpt(p["summary"], SHOWN), p["link"],
                             full=p["summary"], at=p["published"]) for p in bibliotheque.about(m.read, english)]
        except Unavailable as e:
            silent.append((str(e), str(e)))
        except Exception:                              # arXiv injoignable : les autres sources savantes sont lues
            silent.append(("arXiv sans réponse", "no answer from arXiv"))
    got, quiet = _search(m, ("openalex",), theme, english, more)
    if quiet or not got:
        other, quiet = _search(m, ("crossref",), theme, english, more)
        got += other
    pieces += [piece("etude", "recherche", f"{x['title']}{f' ({x['at'][:4]})' if x['at'] else ''}", x["text"], x["url"],
                     full=x["text"], at=x["at"]) for x in got
               if Named((bare(english), *theme.names()), f"{x['title']} {x['text']}", theme.loose).within(f"{x['title']} {x['text']}")]
    if not pieces:
        return _nothing(silent + quiet, ("aucun travail sur ce sujet", "no paper on this subject"))
    return Found(pieces, "ok", _listed("travail", [p["title"].removeprefix("arXiv : ") for p in pieces]))


ALONE = " "                     # à la place des mots d'une question : ses sujets seulement


def _about(names: Sequence[str], x: Dict[str, str]) -> bool:
    """Une trouvaille de la toile parle-t-elle du sujet et de finance, par son
    nom ou par son sigle (« RSI ») ?"""
    whole = f"{x['title']} {x['text']}"
    return any(closeness(n, x["text"], x["title"]) >= 2 for n in names if n) or Named(names, whole).by_initials(whole)


def _public(kind: str, agent: str, sids: Tuple[str, ...], none: Said, enough: int = 6) -> Callable[..., Found]:
    """L'agent d'une famille de la toile (toile.py) : ses sources l'une après
    l'autre, et seulement ce qui parle du sujet et de finance."""
    def look(m: Means, theme: Theme, name: Name, more: str) -> Found:
        english = name.get()
        if not english:
            return _unnamed()
        got, silent = _search(m, sids, theme, english, more)
        good = [x for x in got if _about((bare(english), *theme.names()), x)]
        pieces = [piece(kind, agent, x["title"], x["text"], x["url"], full=x["text"], at=x["at"]) for x in good[:enough]]
        for p, x in zip(pieces, good):
            p["who"] = x["who"]
        return Found(pieces, "ok", _listed("avis", [p["title"] for p in pieces])) if pieces else _nothing(silent, none)
    return look


def _headlines(m: Means, theme: Theme, name: Name, more: str) -> Found:
    """Google Actualités : les titres du mois qui nomment le sujet."""
    name.get() if m.reader == "en" else None
    got, silent = _search(m, ("google",), theme, name.value, more)
    wanted = theme.named(m.reader)
    double = "(" in (theme.en if m.reader == "en" else theme.fr)

    def about(title: str) -> bool:
        """Il nomme le sujet, et parle bien de lui : « Obligation (finance) »,
        pas « obligation de vigilance » ; d'une valeur, il parle d'argent."""
        if not Named((wanted, bare(name.value), *theme.names()), title, theme.loose).within(title):
            return False
        return bool(FINANCE & set(documents.words(title))) if theme.nature in PRICED else not double or closeness(wanted, "", title) >= 2
    good = [x for x in got if about(x["title"])][:6]
    if not good:
        return _nothing(silent, ("aucun titre récent", "no recent headline"))
    return Found([piece("actualite", "google", f"{x['title']} ({x['who']})", x["title"], x["url"], at=x["at"]) for x in good],
                 "ok", _listed("titre", [x["title"] for x in good]))


def _videos(m: Means, theme: Theme, name: Name, more: str) -> Found:
    """Des vidéos YouTube : titre, chaîne, description et moments écrits par
    leur auteur ; aucune vidéo téléchargée. Le lien mène au moment qui parle
    du sujet, s'il est écrit."""
    if m.videos is None or not m.videos.key():
        return Found([], "saute", ("clé YouTube à saisir", "YouTube key to be entered"))
    if m.reader == "en":
        name.get()
    terms = _terms(m, theme, name.value or theme.fr, more)
    words = terms.en if m.reader == "en" else terms.fr
    try:
        sheets = m.videos.search(words, who=m.who, lang=m.reader, n=4)
    except Unavailable as e:
        return Found([], "saute" if e.code == "part" else "echec", silence("YouTube", e))
    pieces = []
    for v in sheets:
        if v["title"] and (closeness(words if not more.strip() else bare(theme.fr), v["text"], v["title"])
                           or _about((bare(name.value), *theme.names()), v)):
            moments = " ; ".join(f"{youtube.clock(c['t'])} {c['label']}" for c in v["chapters"][:12])
            text = f"{v['text']}\n{moments}".strip()
            mark = next(iter(youtube.matching(v["chapters"], f"{theme.question} {words}", 1)), None)
            by = v["channel"] + (f", {youtube.clock(mark['t'])}" if mark else "")
            pieces.append(piece("video", "videos", f"YouTube : {v['title'][:140]} ({by})", excerpt(text, SHOWN),
                                youtube.url(v["id"], mark["t"] if mark else 0), full=text))
    if not pieces:
        return Found([], "vide", ("aucune vidéo sur ce sujet", "no video on this subject"))
    return Found(pieces, "ok", _listed("vidéo", [p["title"].removeprefix("YouTube : ") for p in pieces]))


Agent = Callable[[Means, Theme, Name, str], Found]
AGENTS: Dict[str, Agent] = {
    "encyclopedie": _encyclopedia,
    "recherche": _papers,
    "forums": _public("forum", "forums", ("stackexchange", "hackernews"), ("aucun avis de forum", "no forum answer"), 8),
    "reseaux": _public("reseau", "reseaux", ("mastodon",), ("aucun message public", "no public post")),
    "web": _public("web", "web", ("ollama", "marginalia"), ("aucune page du web", "no web page")),
    "google": _headlines,
    "videos": _videos,
}


# ══════════════════════════════════════════════════════════════════════
# Outils des agents
# ══════════════════════════════════════════════════════════════════════

NAMES: Dict[str, Tuple[Said, Said]] = {            # un, plusieurs ; en français, en anglais
    "article": (("article", "articles"), ("article", "articles")),
    "travail": (("travail", "travaux"), ("paper", "papers")),
    "avis": (("avis", "avis"), ("answer", "answers")),
    "titre": (("titre", "titres"), ("headline", "headlines")),
    "vidéo": (("vidéo", "vidéos"), ("video", "videos")),
}


def _listed(what: str, titles: Sequence[str]) -> Said:
    """« 3 travaux : A ; B ; C », en français et en anglais."""
    shown = " ; ".join(excerpt(t, 60) for t in titles[:3])
    (one, many), (one_en, many_en) = NAMES[what]
    n = len(titles)
    return f"{n} {many if n > 1 else one} : {shown}", f"{n} {many_en if n > 1 else one_en}: {shown}"


SHARE: Said = ("part du jour faite, le reste est gardé pour vos questions", "today's share is done, the rest is kept for your questions")


def _nothing(silent: Sequence[Said], none: Said) -> Found:
    """Rien de gardé : une panne si une source n'a pas répondu, une étape
    sautée si seule la part du jour est faite, sinon rien sur ce sujet."""
    if silent and all(s is SHARE for s in silent):
        return Found([], "saute", SHARE)
    if silent:
        fr, en = " ; ".join(s[0] for s in silent), " ; ".join(s[1] for s in silent)
        return Found([], "echec", (fr, en))
    return Found([], "vide", none)


def _unnamed() -> Found:
    return Found([], "saute", ("pas de nom anglais connu pour ce sujet", "no English name known for this subject"))


def _terms(m: Means, theme: Theme, english: str, more: str) -> Terms:
    """Les mots à chercher, en français et en anglais : les sujets, puis ce
    qui précise la recherche (`more`) ou, d'une question posée, ses mots."""
    fr = [spoken(bare(theme.fr)), *(spoken(bare(o[0])) for o in theme.others), more or theme.words[0]]
    en = [bare(english), *(bare(o[1] or o[0]) for o in theme.others), more or theme.words[1]]
    return Terms(" ".join(x for x in fr if x.strip()), " ".join(x for x in en if x.strip()), theme.field, m.reader)


def _search(m: Means, sids: Sequence[str], theme: Theme, english: str, more: str) -> Tuple[List[Dict[str, str]], List[Said]]:
    """Ce que trouvent des sources de la toile, et celles qui n'ont pas
    répondu. Une source sans sa clé est sautée sans un mot : la suivante la
    remplace."""
    if m.web is None:
        return [], []
    terms = _terms(m, theme, english, more)
    found: List[Dict[str, str]] = []
    silent: List[Said] = []
    for sid in sids:
        try:
            found += m.web.search(sid, terms, m.who)
        except Unavailable as e:
            if e.code == "part":
                silent.append(SHARE)
            elif e.code != "mots" and "clé à saisir" not in str(e):
                silent.append(silence(BY_ID[sid].name, e))
    return found, silent


# ══════════════════════════════════════════════════════════════════════
# L'enquête entière
# ══════════════════════════════════════════════════════════════════════

Tell = Callable[[str, str, Said], None]            # (agent, état, ce qu'il dit)
STARTED: Said = ("recherche en cours", "searching")
LATE: Said = ("pas de réponse à temps", "no answer in time")


def gather(m: Means, theme: Theme, agents: Sequence[str], tell: Optional[Tell] = None, more: str = "",
           deadline: float = DEADLINE) -> Tuple[Dict[str, Found], str]:
    """Une recherche : chaque agent dans son fil, tous en même temps. Rend ce
    que chacun rapporte et le nom anglais du sujet. Un agent en panne n'arrête
    pas les autres ; en retard, il est dit et son résultat est laissé."""
    name = Name(theme.en, NAME_WAIT if m.translate is None else SAID_WAIT)
    if "encyclopedie" not in agents:
        name.give_up(theme)
    say = tell or (lambda agent, state, detail: None)

    def run(agent: str) -> Found:
        say(agent, "en_cours", STARTED)
        try:
            found = AGENTS[agent](m, theme, name, more)
        except Exception as e:                         # un agent en panne n'arrête pas l'enquête : il le dit
            found = Found([], "echec", (f"en panne ({type(e).__name__})", f"failed ({type(e).__name__})"))
        finally:
            if agent == "encyclopedie":                # plus personne ne le donnera : les autres ne l'attendent plus
                name.give_up(theme)
        say(agent, found.state, found.detail)
        return found

    pool = ThreadPoolExecutor(max_workers=max(1, len(agents)), thread_name_prefix="enquete")
    jobs = {a: pool.submit(run, a) for a in dict.fromkeys(agents)}
    wait(jobs.values(), timeout=deadline)
    pool.shutdown(wait=False, cancel_futures=True)
    out = {}
    for a, job in jobs.items():
        out[a] = job.result() if job.done() and not job.cancelled() else Found([], "echec", LATE)
        if out[a].detail is LATE:
            say(a, "echec", LATE)
    return out, name.found


class Again(NamedTuple):
    """Une question à reprendre : chez qui, et les mots ajoutés au sujet."""
    facet: Facet
    where: List[str]
    more: str


def _more(m: Means, theme: Theme, f: Facet) -> str:
    """Les mots qui précisent une question dans la seconde recherche. La
    question posée a déjà été cherchée avec les siens : ses sujets seuls,
    alors ; sinon ses mots, traduits, sans ceux du sujet."""
    if f.again or not theme.question:
        return f.again
    if theme.words[1]:
        return ALONE
    if m.translate is None:
        return ""
    known = set(documents.words(theme.en))
    return " ".join([w for w in m.translate(theme.question).split() if documents.words(w) and not known & set(documents.words(w))][:5])


def _targets(m: Means, dossier: Dossier, agents: Sequence[str]) -> List[Again]:
    """Les questions trop peu servies, à reprendre chez ces agents."""
    todo = [(f, [a for a in f.where if a in agents]) for f in dossier.missing()]
    return [Again(f, where, more) for f, where in [x for x in todo if x[1]][:AGAIN] for more in [_more(m, dossier.theme, f)] if more]


def investigate(m: Means, theme: Theme, agents: Sequence[str] = tuple(AGENTS), pieces: Sequence[Piece] = (),
                tell: Optional[Tell] = None, second: bool = True, limit: int = EXTRACTS, known: Optional[Dossier] = None,
                draft: Optional[Callable[[Dossier], None]] = None, again: Optional[Sequence[str]] = None,
                asks: Optional[Callable[[Sequence[Facet]], None]] = None, deadline: float = DEADLINE) -> Tuple[Dossier, Dict[str, Found]]:
    """L'enquête entière sur un sujet : première recherche, dossier, puis
    seconde recherche ciblée, toutes les questions trop peu servies en même
    temps. `pieces` : des sources déjà réunies (vos documents) ; `known` : ce
    que le bot sait déjà du sujet (son cours) ; `limit` : phrases gardées par
    question ; `draft(dossier)` : appelé dès la première recherche finie ;
    `again` : les agents de la seconde (par défaut, les mêmes) ;
    `asks(questions)` : celles que le bot se repose ; `deadline` : les
    secondes laissées à chacune. Rend le dossier et ce que chaque agent a
    rapporté."""
    found, english = gather(m, theme, agents, tell, deadline=deadline)
    theme = theme._replace(en=theme.en or bare(english))
    every = [*pieces, *(p for f in found.values() for p in f.pieces)]
    dossier = inquire(theme, every, m.reader, limit, known)
    if draft is not None:
        draft(dossier)
    todo = _targets(m, dossier, agents if again is None else again) if second else []
    if asks is not None:
        asks([t.facet for t in todo])
    if not todo:
        return dossier, found
    with ThreadPoolExecutor(max_workers=len(todo), thread_name_prefix="enquete-bis") as pool:
        rounds = list(pool.map(lambda t: gather(m, theme, t.where, None, t.more, deadline)[0], todo))
    seen = {p["url"] for p in every if p["url"]}
    for new in rounds:
        for a, got in new.items():
            fresh = [p for k, p in enumerate(got.pieces) if p["url"] not in seen | {q["url"] for q in got.pieces[:k] if q["url"]}]
            seen |= {p["url"] for p in fresh if p["url"]}
            every += fresh
            if fresh:
                both = [*(found[a].pieces if a in found else []), *fresh]
                found[a] = Found(both, "ok", _listed(_WHAT[a], [p["title"] for p in both]))
                if tell:
                    tell(a, "ok", found[a].detail)
    return inquire(theme, every, m.reader, limit, known), found


_WHAT = {"encyclopedie": "article", "recherche": "travail", "google": "titre", "videos": "vidéo",
         "forums": "avis", "reseaux": "avis", "web": "avis"}
