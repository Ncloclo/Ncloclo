"""La relecture d'une réponse (docs/RACHELLE.md) : chaque phrase d'une IA est
confrontée à ce qu'elle a lu avant de vous être montrée.

    review   vérificateur (verificateur.check) et correcteur : phrases fautives
             retirées, texte trop fautif écarté, renvois à des sources
             inconnues effacés, titres et listes mis en forme, comparaison au
             bitcoin conservé ajoutée
    spoken   l'IA parle du sujet, pas des extraits qu'elle a lus : vous ne les
             voyez pas
    told     ce que ces deux agents en disent dans l'itinéraire
    audit    l'auditeur : la solidité de la réponse, et pourquoi. « Élevée »
             demande que ce que vous demandez soit recoupé par des sources
             indépendantes, dont une sûre, et qu'aucune phrase ne soit retirée ;
             à une question précise, des citations que personne n'a relues ne
             suffisent pas. À un « pourquoi » : que le bot en connaisse la
             raison, qu'une source sûre la dise aussi, et que les cours ne la
             démentent pas
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, NamedTuple, Sequence, Tuple

from trendguard.assimilation import agreement
from trendguard.mecanismes import WHY, said_in
from trendguard.mecanismes_preuves import PROOFS
from trendguard.texte import fr, plain
from trendguard.verificateur import (
    BULLET,
    CONSULTED,
    NEGATION,
    SENTENCE,
    check,
    needs_btc,
    reproach,
)

from .demande import Job
from .dossier import Block, Gathered, cited, counted
from .orchestre_textes import listed

ANSWERED, CROSSED = 3, 2       # questions répondues, et recoupées, d'une réponse solide
SURE = ("wikipedia", "arxiv", "etude")      # les sources relues par d'autres que leur auteur
AGREE = 0.2                    # accord entre deux IA, au moins
HEADING = re.compile(r"^[ \t]*#{1,6}[ \t]+(.+?)[ \t#]*$", re.M)
ITEM = re.compile(r"^[ \t]*[-*•][ \t]+", re.M)
RULED = re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*\n?", re.M)
BARE = re.compile(r"^\*\*[^*\n]+\*\*(?:\n+(?=\*\*[^*\n]+\*\*$)|\s*\Z)", re.M)      # un titre sous lequel il ne reste rien

# Ce qu'une IA dit de son dossier. « Les extraits ne précisent pas… », « Il manque des détails sur… », « … n'est pas donné
# dans le texte » : la phrase part. « Le texte indique que… », « Selon les extraits, … » : ce qu'il indique reste.
_LINK = r"((?:(?:cependant|toutefois|néanmoins|en revanche|enfin|de plus|par ailleurs|however|moreover)\s*,?\s+)?)"
_PAGES = (r"(?:(?:les?|ces?|cet|aucun(?: des)?|the|these|this|no)\s+|l['’]\s*)(?:extraits?|passages?|textes?|excerpts?|extracts?|text)"
          r"(?:\s+(?:fournis?|donnés?|reçus?|cités?|numérotés?|disponibles?|provided|given))?(?:\s*\[\d{1,3}\])*")
_ALSO = r"(?:\s+(?:également|aussi|clairement|notamment|ensuite|also|clearly))?"
_SAY = (r"(?:(?:indique|mentionne|précise|montre|explique|souligne|rappelle|suggère|affirme|note|confirme|révèle|dise)(?:nt)?|dit|"
        r"(?:state|say|show|explain|note|mention|indicate|suggest|specify|specifie)s?)")
_THAT = r"(?:que\s+|qu['’]\s*|that\s+)"
_HOLD = (r"(?:contien(?:nen)?t|donne(?:nt)?|fourni(?:ssen)?t|permet(?:tent)?|répond(?:ent)?|aborde(?:nt)?|couvre(?:nt)?|détaille(?:nt)?|"
         r"défini(?:ssen)?t|parle(?:nt)?|décri(?:ven)?t|évoque(?:nt)?|traite(?:nt)?)")
TOLD = re.compile(rf"^{_LINK}(?:{_PAGES}{_ALSO}\s+{_SAY}{_ALSO}\s+{_THAT}|(?:selon|d['’]après|according to)\s+{_PAGES}\s*,\s*)", re.I)
LACKS = re.compile(rf"^{_LINK}{_PAGES}\s+(?:(?:ne\s+|n['’]\s*)(?:(?:le|la|les|en|y)\s+|l['’]\s*)?(?:{_SAY}|{_HOLD})|"
                   r"(?:do|does|did)(?:\s+not|n['’]t))\b", re.I)
STILL = re.compile(rf"\b(?:mais|but)\s+(?:(?:ils?|they|it)\s+)?{_SAY}{_ALSO}\s+{_THAT}(.+)$", re.I | re.S)
MISSING = re.compile(rf"^{_LINK}il manque\s+(?:(?:des|les|une?|certaine?s|quelques|ces)\s+|d['’]\s*)?"
                     r"(?:détails?|informations?|précisions?|données|éléments?|explications?|exemples?|chiffres?)\b", re.I)
WITHIN = re.compile(rf"\b(?:dans|par|in|by)\s+{_PAGES}", re.I)


class Author(NamedTuple):
    """Une IA consultable : son étape, son fournisseur, son nom affiché, LOCAL
    ou CLOUD."""
    sid: str
    provider: str
    label: str
    kind: str


class Reviewed(NamedTuple):
    """Un texte d'IA, relu."""
    by: Author
    ok: bool
    text: str
    removed: List[Dict[str, str]]     # les phrases retirées, et ce qu'on leur reproche
    reason: str                       # pourquoi il est écarté (verificateur.REASONS)
    compared: bool = False            # la comparaison au bitcoin conservé a été ajoutée
    part: str = ""                    # la partie qu'il rédige ("" : une réponse entière)


def tidy(text: str) -> str:
    """La mise en forme que montre le chat, quelle que soit celle de l'IA :
    un titre est une ligne en gras, une liste a des tirets."""
    text = HEADING.sub(lambda m: f"**{m.group(1).strip('* ')}**", RULED.sub("", text))
    return ITEM.sub("- ", text)


def _on_topic(sentence: str) -> str:
    """La phrase, sans ce qu'elle dit des extraits ; "" : elle ne parlait que
    de ce qui y manque."""
    if LACKS.match(sentence):
        still = STILL.search(sentence)
        return still.group(1)[:1].upper() + still.group(1)[1:] if still else ""
    if MISSING.match(sentence) or (WITHIN.search(sentence) and NEGATION.search(plain(sentence))):
        return ""
    m = TOLD.match(sentence)
    if not m:
        return sentence
    rest = sentence[m.end():]
    return m.group(1) + rest if m.group(1) else rest[:1].upper() + rest[1:]


def spoken(text: str) -> str:
    """Le texte d'une IA, qui parle du sujet et non des extraits qu'elle a
    lus : un titre sous lequel il ne reste rien part aussi."""
    lines: List[str] = []
    cut = False
    for line in text.split("\n"):
        m = BULLET.match(line)
        prefix = m.group(1) if m else ""
        keep: List[str] = []
        said = line
        for s in SENTENCE.split(line[len(prefix):]) if line.strip() else ():
            said = _on_topic(s if said else re.sub(r"^(?:\[\d{1,3}\]\s*)+", "", s))      # un renvoi [n] part avec sa phrase
            cut = cut or not said
            keep += [said] if said else []
        if keep or not line.strip():
            lines.append(prefix + " ".join(keep))
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return BARE.sub("", out).strip() if cut else out


def review(job: Job, by: Author, text: str, brief: str, sources: Sequence[Dict[str, Any]], part: str = "") -> Reviewed:
    """Relit un texte d'IA : `brief` est tout ce qu'elle a lu, `sources` ce
    qu'elle peut citer."""
    lang = job.lang.split("-")[0]
    got = check(spoken(tidy(text)), "\n".join((job.message, job.hint, brief)), [s["url"] for s in sources if s["url"]],
                job.speak if lang in ("fr", "en") else "", lang)
    if not got["ok"]:
        return Reviewed(by, False, "", got["removed"], got["reason"], part=part)
    said = cited(got["text"], [s["n"] for s in sources])
    compared = needs_btc(said)
    if compared:
        body, sep, tail = said.partition(CONSULTED)
        said = body.rstrip() + "\n\n" + job.say("compare") + sep + tail
    return Reviewed(by, True, said, got["removed"], "", compared, part)


def told(job: Job, texts: Sequence[Reviewed]) -> None:
    """Ce que le vérificateur et le correcteur disent des textes relus."""
    if not texts:
        job.step("verificateur", "vide", job.say("check_none"))
        job.step("correcteur", "vide", job.say("check_none"))
        return
    kept = [t for t in texts if t.ok]
    job.step("verificateur", "ok", job.say("check_ok", ok=len(kept), n=len(texts), removed=sum(len(t.removed) for t in texts)))
    notes = [job.say("fix_ok", removed=sum(len(t.removed) for t in kept))]
    notes += [job.say("fix_btc")] if any(t.compared for t in kept) else []
    notes += [job.say("fix_rejected", label=t.by.label, why=reproach(job.speak, t.reason)) for t in texts if not t.ok]
    job.step("correcteur", "ok", listed(job.speak, list(dict.fromkeys(notes))))


def audit(job: Job, g: Gathered, shown: Sequence[Block], texts: Sequence[Reviewed], sources: int, demo: bool = False) -> Tuple[str, List[str]]:
    """La solidité de la réponse (high, medium, low, demo) et ses raisons."""
    ok, asked, crossed = counted(g.dossiers)
    kept = [t for t in texts if t.ok]
    removed = sum(len(t.removed) for t in kept)
    whole = [t.text for t in kept if not t.part]
    agree = agreement(whole) if len(whole) > 1 else None
    why = [job.say("a_asks", ok=ok, n=asked)] if asked else []
    why += [job.say("a_crossed", n=crossed)] if crossed else []
    why += [job.say("a_ai", ok=len(kept), n=len(texts))] if texts else []
    why += [job.say("a_agree", pct=fr(agree * 100, ".0f"))] if agree is not None else []
    why.append(job.say("a_src", n=sources) if sources else job.say("a_facts" if g.card or g.facts else "a_none"))
    why += [job.say("a_removed", n=removed)] if removed else []
    if demo:
        return "demo", why
    clean = not removed and (agree is None or agree >= AGREE)
    if g.reason is not None:
        return _reasoned(job, g, shown, clean, why)
    if asked:
        posed = any(d.theme.question for d in g.dossiers)
        first = next((b for b in shown if b.id == ("reponse" if posed else "quoi")), None)
        sure = first is not None and first.crossed and any(e.source["kind"] in SURE for e in first.extracts)
        if posed and first is None:
            why.append(job.say("a_undirect"))
        elif posed and not kept:                         # personne n'a relu ces phrases ensemble : elles sont citées
            why.append(job.say("a_quotes"))
        unknown = posed and bool(WHY.search(plain(job.question)))       # des phrases qui se recoupent ne font pas une raison
        why += [job.say("a_unknown")] if unknown else []
        high = clean and sure and ok >= ANSWERED and crossed >= CROSSED and bool(kept or not posed) and not unknown
        figures = bool(g.card or g.facts) and any(d.theme.nature == "valeur" for d in g.dossiers)      # ses cours et sa tendance sont exacts
        return ("high" if high else "medium" if ok or figures else "low"), why
    if kept and clean and (g.facts or sources):          # une question sur le bot, ou un fichier : ses faits, exacts, l'appuient
        return "high", why
    return ("medium" if g.facts or sources else "low"), why


def _reasoned(job: Job, g: Gathered, shown: Sequence[Block], clean: bool, why: List[str]) -> Tuple[str, List[str]]:
    """La solidité d'un « pourquoi » dont le bot connaît la raison, ou dit
    qu'il n'en connaît aucune. Élevée : une source sûre dit la même chose, relue
    à la main ou trouvée par l'enquête (de plusieurs raisons : la première et une
    autre au moins), et les cours ne la démentent pas."""
    got = job.plan.reason
    if g.reason is None or got is None or not got.reasons:
        return ("medium" if g.reason and g.reason.prices else "low"), [*why, job.say("a_unlinked")]
    said = [e.whole() for b in shown for e in b.extracts if e.source["kind"] in SURE]
    proved = [(r.link.cause, r.link.effect) in PROOFS or any(said_in(r, text) == 1 for text in said) for r in got.reasons]
    denied = g.reason.seen in ("non", "inverse")
    why = [*why, job.say("a_reason", n=sum(proved), m=len(got.reasons))]
    why += [job.say("a_prices_no" if denied else "a_prices_yes")] if g.reason.seen else []
    return ("high" if clean and not denied and proved[0] and sum(proved) >= min(2, len(proved)) else "medium"), why
