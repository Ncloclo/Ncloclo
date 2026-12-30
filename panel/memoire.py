"""Ce que le bot retient d'une réponse de Rachelle (docs/RACHELLE.md,
docs/ECOLE.md). La réponse part vers la personne, et, au même moment, vers la
mémoire du bot et vers la conversation du modèle local.

    un sujet            ce que l'enquête a lu entre dans son cours
                        (Learner.taught) ; un sujet inconnu entre au programme
    une question libre  la réponse, si elle est solide, entre dans la
                        bibliothèque : « avis d'une IA », à vérifier
    le reste            l'état du bot, l'actualité et ce qui est à vous ne
                        s'apprennent pas ainsi

Jamais la règle de trading. Une phrase gardée pour un examen n'entre pas dans
la bibliothèque : l'examen ne mesurerait plus rien.
"""

from __future__ import annotations

import contextlib
from datetime import datetime, timezone
from typing import Any, Callable, List, Optional, Sequence, Tuple

from trendguard import cours, cursus
from trendguard import market_watch as mw
from trendguard.enquete import Dossier, Piece
from trendguard.garde_fou import redact
from trendguard.pertinence import FINANCE
from trendguard.texte import jour_heure, plain

from .composition import Page
from .demande import Job
from .relecture import Reviewed
from .repartiteur import taught

WAIT = 2.0                     # secondes laissées au bot pour finir ce qu'il étudie ; au-delà, il apprendra juste après
MONEY = 2                      # mots de la finance d'une notion libre qui mérite une place au programme


def discovered(dossiers: Sequence[Dossier]) -> Optional[cursus.Topic]:
    """La notion libre que nomme une question (« C'est quoi un livret A ? »),
    quand une encyclopédie l'explique et qu'elle parle de finance."""
    if len(dossiers) != 1 or dossiers[0].theme.nature != "notion":
        return None
    theme, parts = dossiers[0].theme, dossiers[0].answered()
    said = " ".join(e.text for p in parts for e in p.extracts)
    explained = any(p.facet.id == "quoi" and e.source["kind"] == "wikipedia" for p in parts for e in p.extracts)
    if not explained or len(FINANCE & set(plain(said).split())) < MONEY:
        return None
    name = theme.fr[:1].upper() + theme.fr[1:]
    return cursus.Topic(cursus.key(name), cursus.OTHER, cursus.DEEPER, name, theme.en)


def learn(page: Page, texts: Sequence[Reviewed], pieces: Sequence[Piece], grade: str, learner: Any, library: Any,
          later: Callable[[Callable[[], Any]], None]) -> Tuple[str, str]:
    """Range ce que cette réponse apprend au bot ; rend l'état de l'étape et
    ce qu'elle en dit. `pieces` : tout ce que l'enquête a lu ; `later(f)` :
    fait `f` après la réponse, quand le bot étudie en ce moment."""
    job = page.job
    if page.g.private:
        return "saute", job.say("learn_private")
    state, said = "vide", ""
    topic = taught(job.plan) or (discovered(page.g.dossiers) if not job.plan.topics else None)
    if topic is not None and learner is not None:
        first = not job.plan.poses()                   # une question précise ne fait pas un cours entier
        try:
            how, course = learner.taught(topic, pieces, first, WAIT)
        except ValueError:                             # il étudie en ce moment
            later(lambda: learner.taught(topic, pieces, first))
            how, course = "plus tard", None
        except Exception as e:                         # cours illisible, disque plein : la réponse reste donnée, l'étape le dit
            return "echec", mw.site_error(e)
        if course is not None:
            state, said = "ok", job.say("learn_course", name=course["fr"], n=len(course["sources"]))
        else:
            state = "ok" if how in ("demande", "plus tard") else "vide"
            said = job.say({"demande": "learn_next", "plus tard": "learn_later", "connu": "learn_known"}.get(how, "learn_none"))
    elif _keep(page, texts, grade, library):
        state, said = "ok", job.say("learn_answer")
    if job.talk:
        state, said = "ok", (said or job.say("learn_none")) + job.say("learn_talk")
    return state, said or job.say("learn_none")


def catch_up(learner: Any, lesson: Callable[[], Any]) -> None:
    """La leçon qui attendait que le bot finisse d'étudier. Une panne s'écrit
    dans le journal de l'Atelier."""
    try:
        lesson()
    except Exception as e:                             # cours illisible, étude trop longue : la réponse est déjà donnée
        with contextlib.suppress(OSError, ValueError), learner.session(wait=5) as st:        # rien ne peut s'écrire non plus
            learner.note(st, f"question à Rachelle : cours non enregistré ({mw.friendly_error(e)})")


def _keep(page: Page, texts: Sequence[Reviewed], grade: str, library: Any) -> bool:
    """La réponse solide à une question générale entre dans la bibliothèque,
    avec le nom des IA qui l'ont écrite et la nature de ses sources. Jamais ce
    qui parle d'une valeur : vrai aujourd'hui, faux demain ; ni une raison que
    le bot connaît déjà."""
    job = page.job
    text = page.main or "\n\n".join(f"{b.title} : {b.text}" for b in page.shown if b.text)
    if (library is None or grade != "high" or not text or job.files or not job.plan.themes or page.g.explained
            or any(t.nature == "valeur" for t in job.plan.topics)):
        return False
    for secret in _secrets(library, job):
        text = text.replace(secret, "")
    cited = [f"[{p['n']}] {p['title']}" + (f" ({p['url']})" if p["url"] and redact(p["url"]) == p["url"] else "")
             for p in page.sources if f"[{p['n']}]" in text]           # une adresse prise pour une clé serait masquée ensuite
    now = datetime.fromtimestamp(job.clock(), timezone.utc).isoformat()
    try:
        library.add_derived("avis_ia", f"Rachelle : {job.question}"[:160], (
            f"Question : {job.question}\n\nRéponse vérifiée de Rachelle ({jour_heure(now)}) :\n{text}"
            + ("\n\nSources : " + " ; ".join(cited) if cited else "")), "rachelle",
            by=sorted({t.by.provider for t in texts if t.ok}), kinds=sorted({p["kind"] for p in page.sources}))
    except Exception:                                  # mémoire illisible ou pleine : la réponse reste donnée
        return False
    return True


def _secrets(library: Any, job: Job) -> List[str]:
    """Les phrases que les cours de ces sujets gardent pour leur examen."""
    courses = (cours.load(library.root, t.key) for t in job.plan.topics)
    return [str(x["t"]) for c in courses if c for x in c.get("exam") or []]
