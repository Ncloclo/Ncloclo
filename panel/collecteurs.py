"""Les agents qui réunissent ce que le bot a déjà, sur ce PC, sans rien lire du
web (docs/RACHELLE.md) :

    facts        la réponse immédiate, l'état du bot et la fiche des valeurs
                 citées, quand ils touchent à la question
    brain        ses autres analyses proches de la question (comité, veille,
                 régime, diagnostic…)
    passages     vos documents, et ce que le bot a appris hors de ses cours
    news         les actualités chargées par le panneau
    attachments  vos pièces jointes, lues sur ce PC

Chacun rend ses sources, son état et ce qu'il en dit (demande.Job.step). Ce
qui vient de vos documents est marqué `private` : jamais envoyé.
"""

from __future__ import annotations

import re
from typing import Any, Callable, List, NamedTuple, Optional, Tuple

from trendguard import acces, documents, valeurs
from trendguard import assimilation as asm
from trendguard.enquete import Piece, piece
from trendguard.extraits import excerpt, extract
from trendguard.mecanismes import related
from trendguard.pertinence import closeness, subject
from trendguard.texte import jour_heure

from . import presse
from .demande import Job
from .dossier import Gathered, shortened, written
from .orchestre_textes import listed
from .rachelle_commun import assets_named, values_named
from .rachelle_passages import PUBLIC_KINDS, best_passages
from .rachelle_pourquoi import told as told_why
from .rachelle_sujets import SOCIAL, match, topic_text
from .repartiteur import touches

ATTACH_WAIT = 600              # attente de la lecture d'une pièce jointe (audio, vidéo : Whisper)
NEWS = 6                       # actualités retenues, au plus


class Got(NamedTuple):
    """Ce que rapporte un agent."""
    pieces: List[Piece]
    state: str
    detail: str


def facts(job: Job, g: Gathered) -> Got:
    """Les faits du bot : la réponse immédiate et la fiche des valeurs citées,
    qui se montrent (`g.facts`) ; d'une question sur une valeur elle-même
    (« Que penses-tu du café ? »), sa fiche ouvre la réponse (`g.card`) ; d'un
    « pourquoi », la raison que le bot connaît (`g.reason`) ; l'état du bot,
    pour les IA (`g.state`)."""
    ctx = dict(job.ctx, message=job.question)
    topics = list(job.local.get("topics") or [])
    named, others = assets_named(job.question, ctx), values_named(job.question, ctx)
    told = list(job.local.get("shown") or topics[:1])
    g.reason = told_why(job.question, ctx, job.speak)
    mine = [tid for tid in told if touches(job.question, tid, job.plan) and tid != "pourquoi"]
    shown = [written(job.local)] if topics and mine == told else [topic_text(tid, ctx, job.speak) for tid in mine]
    for tid, asked in (("asset", named), ("valeurs", others)):
        card = topic_text(tid, ctx, job.speak) if asked else ""
        if card and card.split("\n", 1)[0] not in "\n".join(shown):    # la fiche, si la réponse ne l'a pas montrée
            shown.append(card)
    g.facts = "\n\n".join(p for p in shown if p)
    if job.plan.themes and job.plan.themes[0].nature == "valeur":
        g.card, g.facts = _card(g.facts)
    g.state = "" if "status" in topics else topic_text("status", ctx, job.speak)
    names = [a.upper() for a in named] + [valeurs.short_name(r) for r in others]
    return Got([], "ok", job.say("facts_ok", names=", ".join(names) or "–"))


def _card(facts: str) -> Tuple[str, str]:
    """La fiche d'une valeur (son premier paragraphe, quand il a ses cours) et
    le reste des faits."""
    first, _cut, rest = facts.partition("\n\n")
    return (first, rest) if first.count("\n- ") > 1 else ("", facts)


def brain(job: Job, g: Gathered) -> Got:
    """Le cerveau du bot transmet ses analyses proches de la question (les
    autres sujets qu'elle touche : comité, veille, régime, sélection,
    diagnostic, risque…), tirées de son état du moment."""
    ctx = dict(job.ctx, message=job.question)
    topics = list(job.local.get("topics") or [])
    shown = set(job.local.get("shown") or topics[:1]) | set(SOCIAL) | {"asset", "valeurs", "meteo"}
    related = [tid for score, tid in match(job.question, job.speak, job.ctx)
               if score >= 2 and tid not in shown and touches(job.question, tid, job.plan)][:3]
    for tid in related:
        text = topic_text(tid, ctx, job.speak).strip()
        if text:
            m = re.match(r"\*\*([^*]{2,60})\*\*", text)
            g.brain.append(piece("cerveau", "cerveau", m.group(1) if m else tid, shortened(text.replace("**", ""), 1500)))
    if not g.brain:
        return Got([], "vide", job.say("brain_none"))
    return Got(g.brain, "ok", job.say("brain_ok", n=len(g.brain), titles=", ".join(p["title"] for p in g.brain)))


def passages(job: Job, g: Gathered, library: Any) -> Got:
    """Vos documents (`g.own`) et ce que le bot a appris du web ou d'une IA
    (`g.known`) : seulement les passages qui répondent vraiment à la question.
    Les cours de ses sujets sont repris entiers, ailleurs (enqueteur.py). D'un
    « pourquoi », ceux qui rapprochent la cause et l'effet : « l'or monte quand
    les taux baissent » ramenait une vidéo de scalping (29/12/2026)."""
    if library is None:
        return Got([], "saute", job.say("no_library"))
    courses = {f"Cours : {t.fr}"[:160] for t in job.plan.topics}
    found = [p for p in library.nearest(job.message, 8, also=job.hint)
             if p.get("id") not in job.files and str(p.get("name") or "").removeprefix("Synthèse : ") not in courses]
    good = best_passages(job.question, found, 4)
    if job.plan.reason is not None:
        good = [p for p in good if related(job.plan.reason, str(p.get("text") or ""))]
    if not good:
        return Got([], "vide", job.say("mem_none", n=len(found)))
    for p in good:
        public = p.get("kind") in PUBLIC_KINDS
        url = str((library.get(p.get("id")) or {}).get("url") or "") if public else ""
        (g.known if public else g.own).append(piece(
            "appris" if public else "document", "memoire", str(p.get("name") or ""), extract(job.question, p.get("text", ""), 900), url,
            private=not public))
    mine = len(g.own)
    return Got(g.known + g.own, "ok", job.say("mem_ok", n=len(good)) + (job.say("mem_private", n=mine) if mine else ""))


def news(job: Job, g: Gathered) -> Got:
    """Les actualités chargées par le panneau qui parlent de la question :
    celles qui nomment sa valeur d'abord, puis celles du même sujet."""
    items = (job.ctx.get("news") or {}).get("items") or []
    cryptos = set(assets_named(job.question, job.ctx))
    naming = presse.naming(items, [*(r["key"] for r in values_named(job.question, job.ctx)), *(a + acces.QUOTE for a in cryptos)])
    keep = naming + [i for i in items if i not in naming and (cryptos & set(i.get("assets") or []) or closeness(
        job.question, str(i.get("summary") or ""), str(i.get("title") or "")))]
    g.news += [piece("actualite", "actualites", f"{i.get('title', '')} ({i.get('source', '')}, {jour_heure(i.get('published'))})",
                     str(i.get("title") or ""), str(i.get("url") or ""), at=str(i.get("published") or "")) for i in keep[:NEWS]]
    if not g.news:
        return Got([], "vide", job.say("news_none"))
    return Got(g.news, "ok", job.say("news_ok", n=len(g.news)))


def attachments(job: Job, g: Gathered, library: Any, sleep: Callable[[float], None]) -> Got:
    """Vos pièces jointes, lues sur ce PC par la bibliothèque de l'Atelier
    (texte, OCR, vision locale, Whisper) : le passage qui répond à la question,
    ou le résumé du fichier."""
    if library is None:
        return Got([], "saute", job.say("no_library"))
    notes: List[str] = []
    deadline = job.clock() + ATTACH_WAIT
    library.start()
    for fid in job.files:
        e = library.get(fid)
        while e is not None and e.get("status") in ("en attente", "lecture en cours") and job.clock() < deadline:
            job.step("pieces", "en_cours", job.say("att_reading", name=e.get("name", "")))
            sleep(1.0)
            library.start()
            e = library.get(fid)
        got, why = _read(job, library, fid, e)
        if got is None:
            notes.append(why)
        else:
            g.files.append(got)
    return Got(g.files, "ok" if g.files else "echec", listed(job.speak, [job.say("att_ok", n=len(g.files)), *notes]))


def _read(job: Job, library: Any, fid: str, e: Any) -> Tuple[Optional[Piece], str]:
    """Ce que dit un fichier lu de la question, ou pourquoi il ne se lit pas."""
    if e is None:
        return None, job.say("att_missing")
    if e.get("status") != "lu":
        return None, job.say("att_bad", name=e.get("name", ""), why=e.get("error") or e.get("status") or "?")
    text = library.text_of(fid)
    mine = set(documents.words(text))
    kw = [w for w in subject(job.question) if w in mine]
    if len(kw) < 2:
        df, n = library.rarity()
        kw = kw + [w for w in asm.keywords(text, df, n, 8) if w not in kw]
    summary = asm.extract_summary(text, kw, 6) or excerpt(text, 1500)
    return piece("piece", "pieces", str(e.get("name") or ""), summary[:1800], private=True, full=text), ""
