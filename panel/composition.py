"""La réponse que lit la personne (docs/RACHELLE.md) : assemblée de ce que les
agents ont réuni et de ce que les IA en ont écrit, d'abord en brouillon,
pendant qu'ils travaillent encore, puis une fois pour toutes.

    lay_out   les parties de la réponse et leurs sources, numérotées : la page
              et les IA citent les mêmes numéros
    draft     la réponse telle qu'elle est jusqu'ici
    final     L'essentiel, une partie par question, les faits du bot, vos
              documents, ce qui reste ouvert, où aller ensuite, les sources
              avec leur lien, l'avis de chaque IA, les limites, la solidité

Une partie que personne n'a rédigée cite ses sources mot pour mot, votre langue
d'abord. L'essentiel est alors la fiche de la valeur demandée, ou la phrase
d'une source sûre qui répond ; quand aucune ne répond, il le dit. D'un
« pourquoi » dont le bot connaît la raison (mecanismes.py), c'est elle, mot pour
mot, quoi qu'en écrive une IA : les sources la vérifient.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Sequence, Tuple

from trendguard import cursus
from trendguard.assimilation import agreement
from trendguard.enquete import Extract, Piece, piece
from trendguard.enquete_questions import ANSWER, NEWS, VOICES
from trendguard.extraits import excerpt, gist
from trendguard.garde_fou import redact
from trendguard.mecanismes import related, said_in
from trendguard.mecanismes_preuves import Proof
from trendguard.texte import fr, langue
from trendguard.verificateur import CONSULTED, reproach

from .demande import Job
from .dossier import PART_BRIEF, Block, Gathered, blocks, links, number, renumbered
from .orchestre_textes import listed
from .redacteur import WHOLE
from .relecture import Author, Reviewed

QUOTES = 4                     # phrases citées pour une partie que personne n'a rédigée, au plus
FOREIGN = 2                    # … dans l'autre langue, quand la vôtre en a déjà
PROVEN = 10.0                  # la note d'une phrase relue à la main : devant toutes celles d'une enquête
UNSURE = frozenset(NEWS) | (frozenset(VOICES) - {"forum"})       # une vidéo, un titre, un message n'ouvrent jamais une réponse
NEXT = 4                       # sujets proposés ensuite
CUT = "\x1e"                   # sépare deux morceaux de la réponse le temps de renuméroter ses sources


@dataclass
class Page:
    """Ce dont la réponse est faite."""
    job: Job
    g: Gathered
    shown: List[Block]
    own: List[Piece]                                        # vos documents, numérotés
    sources: List[Piece]
    main: str = ""                                          # la réponse entière d'une IA en ligne
    extras: List[str] = field(default_factory=list)         # ce que les autres IA ajoutent


def lay_out(job: Job, g: Gathered) -> Page:
    """Les parties de la réponse : vos pièces jointes, puis celles des
    enquêtes ; une question sur le bot n'en a qu'une, que ses faits
    nourrissent."""
    shown = blocks(g.dossiers, job.speak)
    if g.explained:
        shown = _checking(job, g, shown)
    if g.files:
        room = PART_BRIEF // len(g.files)
        shown.insert(0, Block("pieces", job.say("atts"), job.message, [
            Extract(excerpt(p["text"], room), dict(p), langue(p["text"]) or job.speak, 1.0, 0) for p in g.files]))
    own = [dict(p) for p in g.own]
    return Page(job, g, shown or [Block(ANSWER.id, ANSWER.title[1 if job.speak == "en" else 0], job.message, [])], own,
                number(shown, own))


def _proof(job: Job, x: Proof) -> Extract:
    """La phrase d'une source sûre, relue à la main, dans votre langue ; sa
    traduction est dite."""
    wiki, english = "wikipedia.org" in x.url, job.speak == "en"
    source = piece("wikipedia" if wiki else "etude", "encyclopedie" if wiki else "recherche", x.title, x.said[1], x.url)
    return Extract(x.said[1 if english else 0], dict(source, translated=not english), job.speak, PROVEN, 0)


def _checking(job: Job, g: Gathered, shown: Sequence[Block]) -> List[Block]:
    """Les parties d'une réponse dont le bot connaît la raison. La première dit
    où la vérifier : les phrases relues à la main (mecanismes_preuves.py), puis
    celles de l'enquête qui disent la même chose. Sans aucune phrase relue :
    celles qui mettent la cause et l'effet en rapport. Une étude qui nomme l'or
    et les taux sans les relier ne vérifie rien."""
    asked, by = job.plan.reason, {b.id: b for b in shown}
    mine = [_proof(job, x) for x in g.reason.proofs] if g.reason else []
    told = {(e.source["url"], e.source["text"]) for e in mine}
    read = [e for e in by[ANSWER.id].extracts if (e.source["url"], e.text) not in told] if ANSWER.id in by else []
    same = [e for e in read if asked and any(said_in(r, e.whole()) == 1 for r in asked.reasons)]
    first = Block(ANSWER.id, job.say("sources_say"), job.message,
                  mine + (same if mine or same else [e for e in read if asked and related(asked, e.whole())]))
    return [b for b in (first, *(b for b in shown if b.id != ANSWER.id)) if b.extracts]


# ══════════════════════════════════════════════════════════════════════
# Le corps de la réponse
# ══════════════════════════════════════════════════════════════════════

def _quote(job: Job, e: Extract, shown: str = "") -> str:
    """Une phrase d'une source, telle qu'elle est écrite ; sa langue est dite
    quand ce n'est pas celle de la personne. Celle à qui elle renvoie la
    précède, si on ne l'a pas lue plus haut (`shown`), même en entier quand elle
    est ici coupée. Le titre d'un article se donne avec son journal et sa
    date."""
    if e.source["kind"] in NEWS:
        return f"{e.source['title']} [{e.source['n']}]"
    text = e.text if e.lead.rstrip(" …,;:.") in shown else e.whole()
    said = f"“{text}”" if job.speak == "en" else f"« {text} »"
    other = "" if e.lang == job.speak or e.lang not in ("fr", "en") else job.say("in_" + e.lang)
    other = job.say("translated") if e.source.get("translated") else other
    return f"{said}{other} [{e.source['n']}]"


def _told(job: Job, b: Block, but: Sequence[Extract] = (), shown: str = "") -> str:
    """Le texte d'une partie : ce qu'en a rédigé le modèle local, sinon ses
    sources, celles dans votre langue d'abord ; `but` : les phrases déjà citées
    au-dessus ; `shown` : tout ce que l'on a lu jusque-là."""
    if b.text:
        return b.text
    if b.id == "pieces":
        return "\n".join(f"- [{e.source['n']}] {e.source['title']} : {excerpt(e.text, 600)}" for e in b.extracts)
    left = [e for e in b.extracts if not any(e is x for x in but)]
    mine = [e for e in left if e.lang == job.speak][:QUOTES]
    other = [e for e in left if e.lang != job.speak][:min(QUOTES - len(mine), FOREIGN if mine or but else QUOTES - 1)]
    lines: List[str] = []
    for e in [*mine, *other]:
        lines.append(f"- {_quote(job, e, shown + ''.join(lines))}")
    return "\n".join(lines)


def _opening(page: Page) -> Tuple[str, List[Extract]]:
    """Ce qui ouvre une réponse que personne n'a rédigée, et les phrases qu'il
    cite : la fiche de la valeur demandée ; à une question posée, la phrase qui
    y répond le mieux, ou l'aveu qu'aucune n'y répond ; d'une notion, ce
    qu'elle est, puis ce que l'on en demande."""
    job, by = page.job, {b.id: b for b in page.shown}
    if page.g.card:
        return page.g.card, []
    posed = any(d.theme.question for d in page.g.dossiers)
    if posed and ANSWER.id not in by:
        return job.say("no_direct"), []
    quoted: List[Extract] = []
    for bid in [ANSWER.id] if posed else dict.fromkeys(("quoi", page.shown[0].id)):
        sure = [e for e in by[bid].extracts if e.source["kind"] not in UNSURE] if bid in by and not by[bid].text else []
        quoted += sorted(sure, key=lambda e: -e.score)[:1]         # votre langue y compte déjà
    return "\n".join(_quote(job, e) for e in quoted), quoted


def _body(page: Page) -> List[str]:
    """L'essentiel, puis le détail : une partie par question, ou la longue
    réponse d'une IA en ligne ; courte, elle ouvre ces parties sans les
    remplacer. Rien n'est dit deux fois. La raison que le bot connaît passe
    devant tout."""
    job, reason = page.job, page.g.reason.text(check=not page.g.reason.proofs) if page.g.reason else ""       # ses preuves suivent, citées
    said, sep, tail = page.main.partition(CONSULTED)
    lead = "\n\n".join(t for t in (reason, said.strip()) if t)
    if len(said) >= WHOLE:
        lead, text = (reason, said.strip()) if reason else gist(said)
        text = text if text.startswith("**") else f"**{job.say('detail')}**\n{text}"
    else:
        quoted: List[Extract] = []
        if not lead and not page.shown[0].text and page.shown[0].id != "pieces":
            lead, quoted = _opening(page)
        text = ""
        for b in page.shown:
            x = _told(job, b, quoted, f"{lead}\n{text}")
            text += (f"\n\n**{b.title}**\n{x}" if text else f"**{b.title}**\n{x}") if x else ""
        if not lead:
            lead, text = gist(text)
        elif page.g.card and page.g.card not in lead:      # rédigée par une IA : la fiche exacte la suit
            lead = f"{lead}\n\n{page.g.card}"
    parts = [f"**{job.say('essentiel')}**\n{lead}"] if lead else []
    parts += [text] if text else []
    parts += [sep.strip() + tail] if tail else []          # les pages que l'IA a consultées elle-même
    parts += [f"**{job.say('others')}**\n" + "\n".join(page.extras)] if page.extras else []
    return parts


def _yours(page: Page, said: str) -> List[str]:
    """Vos documents qui répondent aussi, quand la réponse ne les cite pas
    déjà."""
    rest = [p for p in page.own if f"[{p['n']}]" not in said]
    return [f"**{page.job.say('docs')}**\n" + "\n".join(f"- [{p['n']}] « {excerpt(p['text'], 260)} » ({p['title']})" for p in rest)
            ] if rest else []


def _bot(page: Page) -> List[str]:
    """Les faits du bot et, si aucune IA ne les a lus en entier, ses autres
    analyses."""
    job, g = page.job, page.g
    parts = [f"**{job.say('facts')}**\n{g.facts}"] if g.facts else []
    if g.brain and not page.main:
        parts.append(f"**{job.say('brain')}**\n" + "\n".join(f"- {excerpt(p['text'], 400)}" for p in g.brain))
    return parts


def _numbered(page: Page) -> Tuple[List[str], List[str], List[Piece]]:
    """Le corps de la réponse, vos documents, et les sources qu'ils citent,
    numérotées de 1 à n dans l'ordre de la lecture."""
    body = _body(page)
    text, kept = renumbered(CUT.join([*body, *_yours(page, "\n".join(body))]), page.sources)
    parts = [x for x in text.split(CUT) if x]
    return parts[:len(body)], parts[len(body):], kept


def _listing(job: Job, kept: Sequence[Piece]) -> List[str]:
    """Les sources citées, chacune avec son lien."""
    return [f"**{job.say('sources')}**\n" + "\n".join(
        f"- [{p['n']}] {p['title']}" + (f" [{job.say('read')}]({p['url']})" if p["url"] else "") for p in kept)] if kept else []


def _shared(kept: Sequence[Piece]) -> List[Dict[str, Any]]:
    """Les sources telles que la page les reçoit."""
    return [{k: p[k] for k in ("n", "kind", "title", "url", "private")} for p in kept]


def draft(page: Page) -> Tuple[str, List[Dict[str, Any]]]:
    """La réponse telle qu'elle est jusqu'ici ("" : rien à montrer encore) et
    ses sources."""
    body, yours, kept = _numbered(page)
    if not body and not yours:
        return "", []
    parts = [*body, *yours, *_listing(page.job, kept), page.job.say("draft")]
    return redact("\n\n".join(parts), links(kept, page.main)), _shared(kept)


# ══════════════════════════════════════════════════════════════════════
# La réponse finale
# ══════════════════════════════════════════════════════════════════════

def final(page: Page, texts: Sequence[Reviewed], ais: Sequence[Author], grade: str, why: Sequence[str],
          demo: bool = False) -> Tuple[str, List[Dict[str, Any]], List[str]]:
    """La réponse entière, ses sources et les questions à poser ensuite.
    `texts` : ce que les IA ont écrit, relu ; `ais` : les IA consultables."""
    job = page.job
    body, yours, kept = _numbered(page)
    left = [q for d in page.g.dossiers if not d.theme.question for q in d.open(job.speak)]
    near = _near(job, "\n".join(body))
    parts = [*body, *_bot(page), *yours]
    parts += [f"**{job.say('open')}**\n" + "\n".join(f"- {q}" for q in left)] if left else []
    parts += [f"**{job.say('next')}**\n" + ", ".join(near) + "."] if near else []
    parts += _listing(job, kept)
    rows = _views(job, texts)
    parts += [f"**{job.say('ais')}**\n" + "\n".join(rows)] if rows else []
    parts.append(f"**{job.say('limits')}**\n" + "\n".join(f"- {x}" for x in _limits(page, texts, ais, grade, why, demo)))
    return redact("\n\n".join(parts), links(kept, page.main)), _shared(kept), [job.say("explain", name=n) for n in near]


def _near(job: Job, said: str) -> List[str]:
    """Où aller ensuite : les sujets que la réponse nomme, puis les voisins de
    celui de la question dans le programme du bot."""
    if not job.plan.themes:
        return []
    mine = {t.key for t in job.plan.topics}
    near = [t for t in cursus.related(next(iter(job.plan.topics), None), said, NEXT + len(mine)) if t.key not in mine]
    return [(t.en or t.fr) if job.speak == "en" else t.fr for t in near[:NEXT]]


def _views(job: Job, texts: Sequence[Reviewed]) -> List[str]:
    """L'avis de chaque IA : retenue (et ce que le vérificateur a retiré),
    écartée, non consultée ou sans réponse ; leur accord."""
    with job.lock:
        steps = [(sid, dict(job.steps[sid])) for sid in job.order if sid.startswith("ia")]
    rows = []
    for sid, s in steps:
        mine = [t for t in texts if t.by.sid == sid]
        ok = [t for t in mine if t.ok]
        cut = [r for t in ok for r in t.removed]
        if ok:
            said = job.say("kept_parts", ok=len(ok), n=len(mine)) if ok[0].part else job.say("kept")
            said += job.say("kept_cut", n=len(cut), why=_reasons(job, [r["code"] for r in cut])) if cut else ""
        elif mine:
            said = job.say("rejected", why=_reasons(job, [t.reason for t in mine]))
        elif s["state"] in ("saute", "echec"):
            said = job.say("skipped" if s["state"] == "saute" else "failed", why=s["detail"] or "–")
        else:
            continue
        rows.append(f"- {s['label']} : {said}")
    agree = agreement([t.text for t in texts if t.ok and not t.part])
    return rows + ([f"- {job.say('agree', pct=fr(agree * 100, '.0f'))}"] if agree is not None else [])


def _reasons(job: Job, codes: Sequence[str]) -> str:
    return ", ".join(dict.fromkeys(reproach(job.speak, c) for c in codes))


def _limits(page: Page, texts: Sequence[Reviewed], ais: Sequence[Author], grade: str, why: Sequence[str], demo: bool) -> List[str]:
    """Ce qu'il faut savoir avant de se fier à cette réponse."""
    job = page.job
    cut = [r["code"] for t in texts if t.ok for r in t.removed]
    out = [job.say("removed", n=len(cut), why=_reasons(job, cut))] if cut else []
    out += [job.say("kept_local")] if page.g.private else []
    if demo:
        out.append(job.say("demo_note"))
    else:
        out += [job.say("no_answer")] if ais and not any(t.ok for t in texts) else []
        out += [job.say("no_cloud")] if not any(a.kind == "CLOUD" for a in ais) else []
    return [*out, job.say("no_advice"), job.say("grade_line", grade=job.say("g_" + grade), why=listed(job.speak, why))]
