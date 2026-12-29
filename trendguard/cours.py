"""
Les cours du bot (docs/ECOLE.md) : ce qu'une enquête (enquete.py) a trouvé sur
un sujet, rangé question par question.

    record   l'enquête devient un cours : les phrases qui répondent à chaque
             question, leurs sources, les questions restées ouvertes, et
             quelques phrases mises de côté pour l'examen (examens.py)
    recall   le cours redevient un dossier : une question sur son sujet a tout
             de suite sa réponse, que de nouvelles lectures complètent
    text     le cours tel que la bibliothèque le garde
    lesson, gist, drills    ce que le modèle local lit, l'essentiel, les
             exercices
    correct  une question d'examen ratée entre dans le cours
    save, load, every       les cours gardés (data_atelier/cours/<clé>.json)

Une phrase est citée telle quelle, avec le numéro de sa source : le bot ne
réécrit pas ce qu'il lit. Tout vient du web public, à vérifier ; une question à
laquelle deux sources indépendantes répondent est dite « recoupée ». Les phrases
de l'examen ne sont ni dans le cours, ni dans la bibliothèque, ni dans les
exercices : sinon, l'examen ne mesurerait que la mémoire. Corrigée, une phrase ne
sert plus jamais à un examen.
"""

from __future__ import annotations

import os
import re
import unicodedata
from typing import Any, Dict, Iterable, Iterator, List, Mapping, Optional, Sequence, Set, Tuple
from urllib.parse import urlsplit

from . import autonomy, documents
from .cursus import VERSION, Topic
from .cursus import key as key_of
from .enquete import Dossier, Extract, Part, Theme, asked, bare, piece
from .enquete_questions import FACETS, NOTION
from .pertinence import LINKS
from .texte import a_plat

Record = Dict[str, Any]
FOLDER = "cours"
AGENTS = ("encyclopedie", "recherche", "forums", "reseaux", "web")     # YouTube à part : ses textes s'effacent après 30 jours
EXTRACTS = 8                   # phrases gardées pour une question d'un cours, au plus
PASSING = ("actualite",)       # une question dont la réponse vieillit en quelques jours : pas dans un cours
EXAMINED = ("quoi", "comment", "usage")      # les questions d'où viennent les phrases d'examen
SPARE = 4                      # à partir de tant de phrases, une question en prête une à l'examen
HIDDEN = "____"                # le nom du sujet, caché dans une phrase d'examen
SOLID, CROSSED = 4, 3          # questions répondues, et recoupées, pour proposer un sujet découvert au programme
ENOUGH_WORDS = 8               # mots qu'une phrase d'examen garde, au moins
KNOWN = 6.0                    # note d'une phrase apprise avant que les cours ne gardent les leurs (29/12/2026)


# ══════════════════════════════════════════════════════════════════════
# Une phrase d'examen
# ══════════════════════════════════════════════════════════════════════

def names_of(record_or_topic: Any) -> List[str]:
    """Les noms d'un sujet, dans ses deux langues, avec et sans précision."""
    get = record_or_topic.get if isinstance(record_or_topic, dict) else lambda k: getattr(record_or_topic, k)
    return list(dict.fromkeys(n for full in (get("fr"), get("en")) if full for n in (full, bare(full))))


def hidden(text: str, names: Iterable[str]) -> str:
    """Une phrase, le nom de son sujet caché : au pluriel, avec ou sans
    accents, son sigle (« RSI »), et celui entre parenthèses qui le suit
    (« moyenne mobile exponentielle (MME) »)."""
    flat = "".join(unicodedata.normalize("NFD", c)[0] for c in text).lower()      # même longueur, sans accents
    cuts: List[Tuple[int, int]] = []
    for name in sorted(names, key=len, reverse=True):
        said = re.findall(r"[a-z0-9]+", a_plat(name))
        if not said:
            continue
        initials = "".join(w[0] for w in said if w not in LINKS).upper()
        if len(initials) > 1:
            cuts += [m.span() for m in re.finditer(rf"\b{re.escape(initials)}s?\b", text)]
        joined = r"[\W_]{1,3}(?:(?:de|du|des|la|le|les|l|d|of|the)[\W_]{1,3})?".join(re.escape(w.rstrip("s") or w) + r"\w{0,3}" for w in said)
        cuts += [m.span() for m in re.finditer(rf"\b{joined}\b(?:\s*\([A-Za-z0-9&/ -]{{2,12}}\))?", flat)]
    out, at = [], 0
    for a, b in sorted(cuts):
        if a >= at:
            out += [text[at:a], HIDDEN]
            at = b
    return "".join([*out, text[at:]])


def askable(text: str, names: Sequence[str]) -> str:
    """La phrase d'examen tirée d'un extrait, ou "" : elle nomme son sujet
    (sinon, elle pourrait parler d'un autre) et, ce nom caché, reste une vraie
    phrase qui ne donne plus la réponse."""
    shown = hidden(text, names)
    if HIDDEN not in shown:
        return ""
    said = set(documents.words(shown.replace(HIDDEN, " ")))
    for name in names:
        words = set(documents.words(name))
        if words and len(words & said) * 2 >= len(words):
            return ""
    return shown if len(said) >= ENOUGH_WORDS else ""


def _spare(part: Part, names: Sequence[str], learnt: Set[str]) -> Optional[Extract]:
    """La phrase qu'une question prête à l'examen : la moins bonne de celles
    qui s'y prêtent, quand elle en a assez ; jamais une phrase déjà apprise
    d'un examen (`learnt`)."""
    if part.facet.id not in EXAMINED or len(part.extracts) < SPARE:
        return None
    return min((e for e in part.extracts if e.text not in learnt and askable(e.text, names)), key=lambda e: e.score, default=None)


# ══════════════════════════════════════════════════════════════════════
# L'enquête devient un cours
# ══════════════════════════════════════════════════════════════════════

def voice(source: Dict[str, Any]) -> str:
    """Qui parle : les deux Wikipédia comptent pour une voix, un site ou un
    article pour la sienne. Deux voix qui répondent se recoupent."""
    if source["kind"] == "wikipedia":
        return "wikipedia"
    return str(source.get("url") or source.get("title")) if source["kind"] in ("arxiv", "etude") else (
        urlsplit(str(source.get("url") or "")).hostname or str(source.get("title")))


def record(topic: Topic, dossier: Dossier, now: float, before: Optional[Record] = None, completes: bool = False) -> Record:
    """Le cours d'un sujet : ses questions répondues, celles restées ouvertes,
    ses sources, et ce qui est gardé pour l'examen. `before` : le cours qu'il
    remplace ; `completes` : il ne fait que le compléter (une question de
    Rachelle l'a fait relire). Son examen reste alors le même, ses phrases
    n'entrent pas dans le cours, et aucune phrase déjà sue n'en devient une."""
    old: Record = before or {}
    names, learnt = names_of(topic), list(old.get("learnt") or [])
    held = list(old.get("exam") or []) if completes else []
    known = {*learnt, *(sentences(old) if completes else ())}
    secret, examined = {x["t"] for x in held}, {x["of"] for x in held}
    sources = [{"n": s["n"], "kind": s["kind"], "title": s["title"], "url": s["url"], "at": s["at"], "who": s.get("who", ""),
                "own": bool(s.get("own")), "wide": bool(s.get("wide"))} for s in dossier.sources]
    parts, exam = [], _moved(held, old.get("sources") or [], sources)
    for p in (Part(p.facet, [e for e in p.extracts if e.text not in secret]) for p in dossier.parts):
        if p.facet.id in PASSING or not p.extracts:
            continue
        spare = _spare(p, names, known) if p.facet.id not in examined else None
        if spare is not None:
            exam.append({"q": askable(spare.text, names), "t": spare.text, "s": spare.source["n"], "lang": spare.lang,
                         "of": p.facet.id})
        kept = [e for e in p.extracts if e is not spare]
        parts.append({"id": p.facet.id, "title": p.facet.title[0], "ask": asked(p.facet, dossier.theme),
                      "voices": len({voice(e.source) for e in kept}),
                      "extracts": [{"t": e.text, "s": e.source["n"], "lang": e.lang, "k": round(e.score, 2), "at": e.at,
                                    **({} if e.head is None else {"h": e.head}), **({"c": e.lead} if e.lead else {})} for e in kept]})
    waiting = {asked(p.facet, dossier.theme) for p in dossier.parts if p.facet.id in PASSING}
    return {"key": topic.key, "fr": topic.fr, "en": topic.en or dossier.theme.en, "matter": topic.matter, "level": topic.level,
            "nature": topic.nature, "at": now, "v": VERSION, "parts": parts, "exam": exam, "learnt": learnt,
            "open": [q for q in dossier.open() if q not in waiting], "sources": sources}


def sentences(course: Record) -> Set[str]:
    """Les phrases d'un cours, celles de son examen à part."""
    return {e["t"] for p in course.get("parts") or [] for e in p["extracts"]}


def _moved(held: Sequence[Dict[str, Any]], before: Sequence[Dict[str, Any]], sources: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Les phrases d'examen d'un cours complété, au numéro que porte
    maintenant leur source ; une source qui n'y est plus y revient."""
    out = []
    for x in held:
        s = next((s for s in before if s["n"] == x["s"]), None)
        if s is None:
            continue
        now = next((t for t in sources if (t["url"], t["title"]) == (s["url"], s["title"])), None)
        if now is None:
            now = {**s, "n": max((t["n"] for t in sources), default=0) + 1}
            sources.append(now)
        out.append({**x, "s": now["n"]})
    return out


def recall(course: Record) -> Dossier:
    """Le cours redevenu un dossier (enquete.py) : l'enquête en jugera les
    phrases comme celles qu'elle vient de lire. Celles que garde son examen n'y
    sont pas : elles ne se disent pas avant lui."""
    theme = Theme(str(course["fr"]), str(course.get("en") or ""), nature=str(course.get("nature") or "notion"))
    sources = {s["n"]: {**piece(s["kind"], "ecole", s["title"], "", s["url"], at=s["at"], wide=bool(s.get("wide"))),
                        "who": s.get("who", ""), "n": s["n"], "own": s.get("own")} for s in course["sources"]}
    facets = {f.id: f for f in FACETS.get(theme.nature, NOTION)}
    parts = [Part(facets[p["id"]], [Extract(e["t"], sources[e["s"]], e["lang"], float(e.get("k") or KNOWN), int(e.get("at") or at), e.get("h"),
                                            str(e.get("c") or "")) for at, e in enumerate(p["extracts"]) if e["s"] in sources])
             for p in course["parts"] if p["id"] in facets]
    cited = {e.source["n"] for p in parts for e in p.extracts}
    return Dossier(theme, parts, [s for n, s in sources.items() if n in cited])


def text(course: Record) -> str:
    """Le cours en texte : une question par partie, chaque phrase avec le
    numéro de sa source, puis ce qui reste ouvert et les sources."""
    out = [f"Cours : {course['fr']} (matière : {course['matter']} ; niveau : {course['level']}). Lu sur le web public, à "
           "vérifier ; ne change jamais la règle de trading."]
    for p in course["parts"]:
        said = "recoupé par plusieurs sources" if p["voices"] > 1 else "une seule source"
        out += ["", f"## {p['ask']} ({said})", "", *(f"- {e['t']} [{e['s']}]" for e in p["extracts"])]
    if course["open"]:
        out += ["", "## Questions restées ouvertes", "", *(f"- {q}" for q in course["open"])]
    out += ["", "## Sources", ""]
    cited = {e["s"] for p in course["parts"] for e in p["extracts"]}
    for s in (s for s in course["sources"] if s["n"] in cited):
        by = f", par {s['who']}" if s["who"] and s["kind"] in ("forum", "web") else ""
        out.append(f"[{s['n']}] {s['title']}{by}{' : ' + s['url'] if s['url'] else ''}")
    return "\n".join(out)


def lesson(course: Record) -> str:
    """Ce que le modèle local lit d'un cours : ses questions et leurs réponses,
    sans les sources ni les questions ouvertes, qui ne s'apprennent pas."""
    return "\n\n".join([f"Cours : {course['fr']} ({course['matter']})",
                        *(p["ask"] + "\n" + " ".join(e["t"] for e in p["extracts"]) for p in course["parts"])])


def gist(course: Record) -> str:
    """L'essentiel d'un cours : la première réponse à chacune de ses questions."""
    return " ".join(p["extracts"][0]["t"] for p in course["parts"])


def drills(course: Record) -> List[Dict[str, str]]:
    """Les exercices d'un cours : ses questions, chacune avec la phrase qui y
    répond le mieux."""
    return [{"q": p["ask"], "r": p["extracts"][0]["t"]} for p in course["parts"]]


def asks(course: Record) -> str:
    """Ce que le bot demande à une autre IA après son cours : le sujet, et
    d'abord les questions auxquelles il n'a pas trouvé de réponse."""
    return f"Sujet : {course['fr']} ({course['matter']})." + (
        f" Questions restées sans réponse : {' '.join(course['open'])}" if course["open"] else "")


def correct(course: Record, missed: Sequence[str]) -> Record:
    """Le cours corrigé après un examen : les phrases ratées (`missed` : telles
    qu'elles étaient posées) entrent dans la réponse à leur question, et ne
    serviront plus à un examen."""
    wrong = [x for x in course["exam"] if x["q"] in missed]
    parts = [{**p, "extracts": [*p["extracts"], *({"t": x["t"], "s": x["s"], "lang": x["lang"]} for x in wrong if x["of"] == p["id"])]}
             for p in course["parts"]]
    return {**course, "parts": parts, "exam": [x for x in course["exam"] if x not in wrong],
            "learnt": [*course.get("learnt", []), *(x["t"] for x in wrong)]}


def solid(course: Record) -> bool:
    """Un cours assez sûr pour que son sujet entre au programme : assez de
    questions répondues, dont la plupart recoupées, et une encyclopédie."""
    return (len(course["parts"]) >= SOLID and sum(p["voices"] > 1 for p in course["parts"]) >= CROSSED
            and any(titles(course)))


def titles(course: Record) -> Tuple[str, str]:
    """Les pages de Wikipédia d'un cours, en français et en anglais ("" :
    aucune)."""
    found = {m.group(1): m.group(2) for s in course["sources"] if s["kind"] == "wikipedia"
             for m in [re.match(r"Wikipédia \((fr|en)\) : (.+)", str(s["title"]))] if m}
    return found.get("fr", ""), found.get("en", "")


def page(course: Record) -> str:
    """L'adresse à montrer pour un cours : son article d'encyclopédie, sinon
    sa première source."""
    first = sorted(course["sources"], key=lambda s: (s["kind"] != "wikipedia", s["n"]))
    return str(first[0]["url"]) if first else ""


def said(course: Record) -> str:
    """Le cours en une ligne, pour le journal."""
    solid = sum(1 for p in course["parts"] if p["voices"] > 1)
    asked_ = len(course["parts"]) + len(course["open"])
    return (f"étudié « {course['fr']} » ({course['matter']}, {course['level']}) : {len(course['sources'])} source(s), "
            f"{len(course['parts'])} question(s) sur {asked_} répondue(s), dont {solid} recoupée(s)")


# ══════════════════════════════════════════════════════════════════════
# Les cours gardés
# ══════════════════════════════════════════════════════════════════════

def path(root: str, key: str) -> str:
    """Le fichier d'un cours (sa clé n'a que des lettres, des chiffres et des espaces)."""
    return os.path.join(root, FOLDER, re.sub(r"[^a-z0-9]+", "-", key).strip("-")[:120] + ".json")


def save(root: str, course: Record) -> None:
    os.makedirs(os.path.join(root, FOLDER), exist_ok=True)
    autonomy.write_json(path(root, course["key"]), course)


def load(root: str, key: str) -> Optional[Record]:
    """Un cours gardé, ou None (jamais fait, ou fichier illisible)."""
    got = autonomy.read_json(path(root, key))
    return got if got.get("parts") else None


def subject(entry: Mapping[str, Any]) -> str:
    """La clé du sujet d'un cours ou de sa synthèse, d'après son nom dans la
    bibliothèque (« Synthèse : Cours : RSI »)."""
    return key_of(str(entry.get("name") or "").removeprefix("Synthèse : ").removeprefix("Cours : "))


def every(root: str) -> Iterator[Record]:
    """Tous les cours gardés, par ordre de nom."""
    folder = os.path.join(root, FOLDER)
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        got = autonomy.read_json(os.path.join(folder, name)) if name.endswith(".json") else {}
        if got.get("parts"):
            yield got
