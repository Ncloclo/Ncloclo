"""La relecture d'une réponse (docs/RACHELLE.md) : chaque phrase d'une IA est
confrontée à ce qu'elle a lu avant de vous être montrée.

    review   vérificateur (verificateur.check) et correcteur : phrases fautives
             retirées, texte trop fautif écarté, renvois à des sources
             inconnues effacés, titres et listes mis en forme, comparaison au
             bitcoin conservé ajoutée
    told     ce que ces deux agents en disent dans l'itinéraire
    audit    l'auditeur : la solidité de la réponse, et pourquoi. « Élevée »
             demande que ce que vous demandez soit recoupé par des sources
             indépendantes, dont une sûre, et qu'aucune phrase ne soit retirée ;
             à une question précise, des citations que personne n'a relues ne
             suffisent pas
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, NamedTuple, Sequence, Tuple

from trendguard.assimilation import agreement
from trendguard.texte import fr
from trendguard.verificateur import CONSULTED, check, needs_btc, reproach

from .demande import Job
from .dossier import Block, Gathered, cited, counted
from .orchestre_textes import listed

ANSWERED, CROSSED = 3, 2       # questions répondues, et recoupées, d'une réponse solide
SURE = ("wikipedia", "arxiv", "etude")      # les sources relues par d'autres que leur auteur
AGREE = 0.2                    # accord entre deux IA, au moins
HEADING = re.compile(r"^[ \t]*#{1,6}[ \t]+(.+?)[ \t#]*$", re.M)
ITEM = re.compile(r"^[ \t]*[-*•][ \t]+", re.M)
RULED = re.compile(r"^[ \t]*(?:-{3,}|\*{3,}|_{3,})[ \t]*\n?", re.M)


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


def review(job: Job, by: Author, text: str, brief: str, sources: Sequence[Dict[str, Any]], part: str = "") -> Reviewed:
    """Relit un texte d'IA : `brief` est tout ce qu'elle a lu, `sources` ce
    qu'elle peut citer."""
    lang = job.lang.split("-")[0]
    got = check(tidy(text), "\n".join((job.message, job.hint, brief)), [s["url"] for s in sources if s["url"]],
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
    if asked:
        posed = any(d.theme.question for d in g.dossiers)
        first = next((b for b in shown if b.id == ("reponse" if posed else "quoi")), None)
        sure = first is not None and first.crossed and any(e.source["kind"] in SURE for e in first.extracts)
        if posed and first is None:
            why.append(job.say("a_undirect"))
        elif posed and not kept:                         # personne n'a relu ces phrases ensemble : elles sont citées
            why.append(job.say("a_quotes"))
        high = clean and sure and ok >= ANSWERED and crossed >= CROSSED and bool(kept or not posed)
        figures = bool(g.card or g.facts) and any(d.theme.nature == "valeur" for d in g.dossiers)      # ses cours et sa tendance sont exacts
        return ("high" if high else "medium" if ok or figures else "low"), why
    if kept and clean and (g.facts or sources):          # une question sur le bot, ou un fichier : ses faits, exacts, l'appuient
        return "high", why
    return ("medium" if g.facts or sources else "low"), why
