"""Les extraits que Rachelle cite : sans marques de mise en page, et en
commençant par la phrase qui répond. « C'est quoi un ETF ? » citait
« == Historique et vue d'ensemble… » ; la définition était deux phrases plus
bas (23/12/2026).
"""

from __future__ import annotations

import re
from typing import List, NamedTuple, Tuple

from .etude_lecture import split_sentences
from .pertinence import asks_what, defines, shared, speaks_of

TITLE = re.compile(r"\s*(?:#{1,6}\s+|={2,6}\s*)(.+?)[\s=]*")             # « ## Titre », « == Titre == », seul sur sa ligne
INLINE = re.compile(r"={2,6}\s*([^=\n]{1,120}?)\s*={2,6}")               # le même, resté au milieu d'une ligne
MARKS = re.compile(r"\*\*|`|(?<!\S)#{1,6}(?=\s)|={2,}|^\s*[-*•]\s+|\s?\[\d{1,3}\](?!\()")      # « [3] » : un appel de note, jamais un lien
# « J. Welles Wilder », « e.g. gold », « vs. le dollar » : le point ne finit pas la phrase.
INITIAL = re.compile(r"\b(?:[A-Z]|e\.g|i\.e|p\. ?ex|cf|vs|approx|env|resp|Mr|Mrs|Dr|Prof|St|No|Fig|fig|Eq|al)\.$")
BOLD = re.compile(r"\*\*[^*]+\*\*\s*:?")                                 # une ligne en gras : un titre de réponse
LISTED = re.compile(r"\s*(?:[-*•]|\d+[.)])\s")
LEANS = re.compile(r"(?:ils?|elles?|cel(?:a|ui|les?)|ce(?:t|tte|s|ux)?|c['’]|it|its|they|this|these|those|he|she)(?:\b|(?<=['’]))",
                   re.I)                                                 # une phrase qui renvoie à celle d'avant
LINKED = re.compile(r"^(?:de plus|en outre|par ailleurs|également|de même|enfin|d['’]autre part|moreover|furthermore|in addition|also|besides|"
                    r"finally)\s*,\s*", re.I)
GIST = 400                     # caractères de « L'essentiel », au plus
LONG_ANSWER = 600              # une réponse plus courte n'a pas besoin de lui


class Said(NamedTuple):
    """Une phrase, et le titre qui la précède ("" : aucun)."""
    title: str
    text: str


def excerpt(text: str, n: int = GIST) -> str:
    """Un texte sur une ligne, coupé entre deux mots."""
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + "…"


def sentences(paragraph: str) -> List[str]:
    """Les phrases d'un paragraphe, une initiale ou une abréviation recollée à
    sa suite."""
    out: List[str] = []
    for s in split_sentences(paragraph):
        if out and INITIAL.search(out[-1]):
            out[-1] += " " + s
        else:
            out.append(s)
    return out


def _read(text: str) -> List[Said]:
    """Les phrases d'un passage. Un titre sans texte ne dit rien : seul reste
    le dernier avant une phrase."""
    out: List[Said] = []
    title = ""
    for line in str(text or "").split("\n"):
        m = TITLE.fullmatch(line)
        if m:
            title = MARKS.sub("", m.group(1)).strip(" :")
            continue
        for s in sentences(MARKS.sub("", INLINE.sub(r"\1 : ", line)).strip()):
            out.append(Said(title, s))
            title = ""
    return out


def sections(text: str) -> List[Said]:
    """Chaque phrase d'un texte, avec le titre de la section où elle est."""
    out: List[Said] = []
    title = ""
    for s in _read(text):
        title = s.title or title
        out.append(Said(title, s.text))
    return out


def _flat(said: List[Said]) -> str:
    return " ".join(s.title + (" " if s.title[-1:] in "?!…" else " : ") * bool(s.title) + s.text for s in said)


def _start(question: str, said: List[Said]) -> int:
    """La phrase par où citer un passage. « C'est quoi… ? » : celle qui
    définit le sujet, sinon la première qui en parle ; une autre question :
    celle qui reprend le plus de ses mots. Et celle d'avant, si elle y renvoie
    (« Il… »)."""
    if asks_what(question):
        for says in (defines, speaks_of):
            start = next((k for k, s in enumerate(said) if says(question, s.text)), 0)
            if start:
                break
    else:
        start = max(range(len(said)), key=lambda k: (shared(question, said[k].text), -k), default=0)
    while start and LEANS.match(said[start].text):
        start -= 1
    return start


def extract(question: str, text: str, n: int = GIST) -> str:
    """Ce qu'un passage répond à une question, en `n` caractères au plus ; un
    passage assez court est donné entier."""
    said = _read(text)
    whole = _flat(said)
    start = _start(question, said) if len(whole) > n else 0
    return excerpt("[…] " + _flat([Said("", said[start].text), *said[start + 1:]]) if start else whole, n)


def definition(question: str, text: str) -> str:
    """La phrase d'un texte qui dit ce qu'est le sujet de la question ("" :
    aucune)."""
    return next((s.text for s in _read(text) if defines(question, s.text)), "")


def opened(text: str) -> str:
    """Un texte qui ouvre une partie, sans le mot de liaison (« De plus, »)
    qui le rattachait à la phrase d'avant."""
    rest = LINKED.sub("", text)
    return text if rest == text else rest[:1].upper() + rest[1:]


def gist(answer: str) -> Tuple[str, str]:
    """L'essentiel d'une longue réponse (ses deux premières phrases) et la
    réponse sans elles : rien n'est dit deux fois. ("", réponse) si elle est
    courte, ou s'ouvre sur une liste ou une phrase trop longue."""
    lines = answer.strip().split("\n")
    at = next((k for k, x in enumerate(lines) if x.strip() and not BOLD.fullmatch(x.strip())), -1)
    if len(answer) <= LONG_ANSWER or at < 0 or LISTED.match(lines[at]):
        return "", answer.strip()
    said = sentences(lines[at])
    lead = next((said[:k] for k in (2, 1) if len(" ".join(said[:k])) <= GIST), [])
    if not lead:
        return "", answer.strip()
    lines[at] = opened(" ".join(said[len(lead):]))
    if not lines[at]:                                                    # le paragraphe entier est parti : son titre aussi
        after = next((x.strip() for x in lines[at + 1:] if x.strip()), "**")
        del lines[at - 1 if at and BOLD.fullmatch(lines[at - 1].strip()) and after.startswith("**") else at:at + 1]
    return " ".join(lead), re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
