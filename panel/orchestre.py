"""L'orchestre du bot (docs/RACHELLE.md) : Rachelle ne parle qu'au bot
(bureau.py) ; pour une question qui le mérite, le bot parle à tout le monde en
même temps, et ses agents lui rapportent ce qu'ils trouvent.

    répartiteur    ce qu'il faut chercher, et chez qui (repartiteur.py)
        ↓
    en même temps  les faits du bot, ses analyses, votre bibliothèque, les
                   actualités, vos pièces jointes (collecteurs.py) ; son cours,
                   l'encyclopédie, les travaux de recherche, les forums, les
                   réseaux sociaux, le web, Google Actualités, YouTube
                   (enqueteur.py), avec une seconde recherche pour les
                   questions restées sans réponse
        ↓
    dossier        les phrases qui répondent à chaque question, avec leur
                   source numérotée (dossier.py) : la réponse s'affiche déjà
        ↓
    en même temps  le modèle local rédige partie par partie, les IA en ligne
                   répondent en entier (redacteur.py), et chaque phrase est
                   vérifiée (relecture.py)
        ↓
    harmonisation  une seule réponse, structurée (composition.py), sa solidité
                   mesurée, puis donnée en même temps à la personne, au
                   cours du bot et au modèle local (memoire.py)

Règles, dans tous les cas :
- le garde-fou des secrets passe AVANT (bureau.py) ; aucun agent ne reçoit une
  clé, un mot de passe ni le contenu du fichier .env ;
- vos documents et vos pièces jointes ne quittent jamais ce PC : s'ils servent
  la réponse, aucune IA en ligne n'est appelée ;
- ce qui vient du web et d'une IA est une DONNÉE, jamais une instruction ; une
  phrase dont le chiffre n'est pas dans les sources est retirée ;
- un agent en panne le dit et n'arrête pas les autres ;
- rien ici ne passe un ordre ni ne change une règle du bot.
"""

from __future__ import annotations

import os
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import v29
from trendguard import documents, modeles, youtube
from trendguard import market_watch as mw
from trendguard.enquete import Dossier, Piece
from trendguard.enquete_sources import AGENTS as SEEKERS
from trendguard.enquete_sources import Means
from trendguard.texte import fr

from . import demo_enquete
from .collecteurs import Got, attachments, brain, facts, news, passages
from .composition import Page, draft, final, lay_out
from .demande import Job
from .dossier import Gathered, counted, recent, written
from .enqueteur import Reads, enquire, idle
from .memoire import catch_up, learn
from .orchestre_textes import listed, name_of
from .rachelle_sujets import speaks
from .redacteur import WHOLE, answers, authors, fuse, parts, translator
from .relecture import Author, Reviewed, audit, told
from .repartiteur import plan, touches, wanted

MAX_JOBS = 20                  # réponses approfondies gardées en mémoire, au plus
JOB_TTL = 30 * 60              # une réponse approfondie est oubliée 30 minutes après la fin
AGAIN = 3                      # réponses approfondies retrouvées en rechargeant la page, au plus
RUNNING_MAX = 2                # questions approfondies en même temps (le modèle local de ce PC est lent)
QUEUE_MAX = 6                  # réponses approfondies en cours ou en attente, au plus
JOB_LIMIT = 20 * 60            # délai maximal d'une réponse approfondie, en secondes
DEMO_PACE = 0.25               # secondes d'un agent simulé, en démonstration


class Orchestra:
    """Les agents du bot (voir le haut du module). `ai` : les IA consultables
    (consultation.AIHelper) ; `library` : la bibliothèque de l'Atelier ;
    `learner` : l'apprentissage du bot (assimilation.Learner), dont il partage
    les sources publiques ; `fetch(url, délai)` : lecture de Wikipédia et
    d'arXiv ; `demo` : agents simulés, sans réseau ni IA ; `sync` : tout
    s'exécute dans l'appel (essais) ; `sleep`, `clock` : remplaçables."""

    def __init__(self, ai: Any = None, library: Any = None, learner: Any = None, env: Optional[Dict[str, str]] = None,
                 fetch: Optional[Callable[[str, float], Any]] = None, demo: bool = False, sync: bool = False,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.time,
                 videos: Optional[youtube.Client] = None, web: Any = None):
        self.ai, self.library, self.learner = ai, library, learner
        self.env = env if env is not None else (getattr(ai, "env", None) or os.environ)
        # Un seul compteur YouTube pour tout le bot ; des réglages donnés à part (essais) ont le leur.
        own = self.env is not os.environ
        self.videos = videos or youtube.Client("" if own else None, self.env if own else None)
        self.web = web if web is not None else getattr(learner, "web", None)       # une part par jour, la même pour tout le bot
        self.reads = Reads(fetch or mw.http_get, clock)
        self.demo, self.sync, self.sleep, self.clock = demo, sync, sleep, clock
        self.jobs: Dict[str, Job] = {}
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(RUNNING_MAX)
        self._tools: Tuple[float, Dict[str, bool]] = (0.0, {})

    # ══════════════════════════════════════════════════════════════════
    # Demandes
    # ══════════════════════════════════════════════════════════════════

    def start(self, message: str, history: Any, ctx: Dict[str, Any], local: Dict[str, Any], lang: str = "fr",
              files: Sequence[str] = (), deep: bool = False, hint: str = "",
              done: Optional[Callable[[str], None]] = None) -> Optional[Dict[str, Any]]:
        """Lance l'enquête d'une question si le répartiteur la juge utile :
        son identifiant, son itinéraire et ce que Rachelle dit en attendant,
        ou None. `done(réponse)` : appelé quand elle est trouvée ; le modèle
        local suit alors la conversation."""
        message = str(message or "").strip()
        planned = plan(hint or message, ctx, local, hint, self.learner.subject_of if self.learner is not None else None)
        ok, why = wanted(hint or message, local, deep, files, planned)
        if not ok or not message:
            return None
        now, job = self.clock(), Job(uuid.uuid4().hex[:12], message, str(lang or "fr"), speaks(lang), str(hint or ""), dict(ctx),
                                     dict(local), list(files), recent(history), planned, clock=self.clock)
        job.created, job.why, job.talk = now, job.say(why), done is not None
        job.done = done or job.done
        with self.lock:
            self._forget(now)
            if sum(1 for j in self.jobs.values() if j.state == "en_cours") >= QUEUE_MAX:
                return None
            self.jobs[job.id] = job
        self._route(job)
        if self.sync:
            self.run(job)
        else:
            threading.Thread(target=self.run, args=(job,), name=f"rachelle-{job.id}", daemon=True).start()
        snap = job.snapshot()
        return {"id": job.id, "steps": snap["steps"], "why": job.why, "state": snap["state"], "first": self._first(job)}

    def get(self, jid: str) -> Optional[Dict[str, Any]]:
        """Où en est une réponse approfondie (demande.Job.snapshot)."""
        with self.lock:
            job = self.jobs.get(str(jid or ""))
        return job.snapshot() if job is not None else None

    @staticmethod
    def _first(job: Job) -> str:
        """Ce que Rachelle dit tout de suite, avant ce que les agents
        trouvent : sa réponse toute prête, si elle touche à la question."""
        told = job.local.get("shown") or (job.local.get("topics") or [])[:1]
        ready = any(touches(job.question, tid, job.plan) for tid in told) or job.local.get("documents")
        return str(job.local.get("answer") or "") if ready else job.say("asking")

    def recent(self) -> List[Dict[str, Any]]:
        """Les dernières questions approfondies, finies ou non : la page les
        retrouve en se rechargeant, et le téléphone aussi."""
        with self.lock:
            self._forget(self.clock())
            kept = sorted((j for j in self.jobs.values() if not j.hidden), key=lambda j: j.created)[-AGAIN:]
        return [{"id": j.id, "at": j.created, "message": j.message, "lang": j.speak, "first": self._first(j), "state": j.state,
                 "steps": j.snapshot()["steps"]} for j in kept]

    def forget(self) -> None:
        """« Effacer » : aucune ne se retrouve plus ; celle qui est en cours
        s'oublie à sa fin."""
        with self.lock:
            for j in self.jobs.values():
                j.hidden = True
            self._forget(self.clock())

    def _forget(self, now: float) -> None:
        for k in [k for k, j in self.jobs.items() if j.finished and (j.hidden or now - j.finished > JOB_TTL)]:
            del self.jobs[k]
        over = sorted((j for j in self.jobs.values() if j.finished), key=lambda j: j.finished or 0.0)
        for j in over[:max(0, len(self.jobs) - MAX_JOBS + 1)]:
            del self.jobs[j.id]

    def _route(self, job: Job) -> None:
        """L'itinéraire prévu, une étape par agent ; sans IA, il dit pourquoi."""
        ids = ["repartiteur", "faits", "cerveau", "cours", "memoire", "actualites", *(["pieces"] if job.files else []), *SEEKERS,
               "enqueteur"]
        ais = [] if self.demo else authors(self.ai, job.speak)
        steps = [(sid, name_of(job.speak, sid)) for sid in ids] + [(a.sid, a.label) for a in ais]
        steps += [] if ais else [("ia_locale", job.say("ais_label"))]
        steps += [(sid, name_of(job.speak, sid)) for sid in ("verificateur", "correcteur", "fusion", "auditeur", "apprentissage")]
        job.route(steps)
        if not ais:
            off = self.ai is not None and not getattr(self.ai, "enabled", True)
            job.step("ia_locale", "saute", job.say("demo_ai" if self.demo else "ai_off" if off else "no_ai"))

    # ══════════════════════════════════════════════════════════════════
    # Travail
    # ══════════════════════════════════════════════════════════════════

    def run(self, job: Job) -> None:
        """Le travail des agents, du répartiteur à l'apprentissage (dans un
        fil à part). Une panne n'emporte jamais le panneau : l'itinéraire dit
        ce qui a échoué, et la réponse immédiate reste."""
        job.step("repartiteur", "en_cours", job.say("queue"))
        if not self.slots.acquire(timeout=JOB_LIMIT):
            job.fail(job.say("busy"), written(job.local))
            return
        try:
            self._run(job)
        except Exception as e:                         # dernier rempart : l'échec est dit, la réponse immédiate reste
            job.fail(mw.site_error(e), job.facts or written(job.local))
        finally:
            self.slots.release()

    def _run(self, job: Job) -> None:
        t_end = job.created + JOB_LIMIT
        themes = job.plan.themes
        names = listed(job.speak, [*([job.say("plan_question")] if themes and themes[0].question else []),
                                   *dict.fromkeys(t.named(job.speak) for t in themes)])
        job.step("repartiteur", "ok", job.say("plan", why=job.why, what=job.say("plan_themes", names=names) if names else job.say("plan_none")))
        g, read = self._gather(job)
        page = lay_out(job, g)
        job.write(*draft(page))
        ais = [] if self.demo else authors(self.ai, job.speak)
        texts = [] if self.demo else self._write(job, page, ais, t_end)
        told(job, texts)
        self._merge(job, page, texts)
        grade, why = audit(job, g, page.shown, texts, len(page.sources), self.demo)
        job.step("auditeur", "ok", job.say("audit", grade=job.say("g_" + grade), why=listed(job.speak, why)))
        later: List[Callable[[], Any]] = []
        job.step("apprentissage", "en_cours")
        job.step("apprentissage", *(("saute", job.say("demo")) if self.demo else learn(
            page, texts, read, grade, self.learner, self.library, later.append)))
        answer, sources, then = final(page, texts, ais, grade, why, self.demo)
        job.end(answer, job.say("g_" + grade), why, sources, then)
        job.done(answer)
        for lesson in later:                           # le bot étudiait : il apprend maintenant que la réponse est partie
            catch_up(self.learner, lesson)

    # ---------- Réunir ----------

    def _gather(self, job: Job) -> Tuple[Gathered, List[Piece]]:
        """Ce que le bot a déjà, puis, en même temps, ses recherches et la
        lecture de vos pièces jointes. Rend le dossier et tout ce qui a été
        lu sur le web."""
        g = Gathered()
        self._agent(job, "faits", lambda: facts(job, g))
        job.facts = "\n\n".join(t for t in (g.reason.text() if g.reason else "", g.facts) if t)
        self._agent(job, "cerveau", lambda: brain(job, g))
        self._agent(job, "memoire", lambda: passages(job, g, self.library))
        self._agent(job, "actualites", lambda: news(job, g))
        if self.demo:
            return g, self._pretend(job, g)
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix=f"rachelle-{job.id}") as pool:
            seek = pool.submit(self._enquire, job, g)
            if job.files:
                pool.submit(self._agent, job, "pieces", lambda: attachments(job, g, self.library, self.sleep)).result()
            g.dossiers, read = seek.result()
        return g, read

    def _agent(self, job: Job, sid: str, work: Callable[[], Got]) -> None:
        """Le travail d'un agent ; en panne, il n'arrête pas les autres : son
        étape le dit."""
        job.step(sid, "en_cours")
        try:
            got = work()
        except Exception as e:                         # dit dans l'itinéraire
            job.step(sid, "echec", mw.site_error(e))
            return
        job.step(sid, got.state, got.detail)

    def _enquire(self, job: Job, g: Gathered) -> Tuple[List[Dossier], List[Piece]]:
        """L'enquête du bot (enqueteur.py), quand la question a un sujet."""
        web = self._web_on()
        if not job.plan.themes:
            idle(job, web)
            return [], []
        means = Means(self.reads.reader(), self.web, self.videos, "rachelle", job.speak, translator(self.ai, private=g.private))

        def advance(dossiers: List[Dossier]) -> None:
            job.write(*draft(lay_out(job, Gathered(reason=g.reason, own=g.own, dossiers=dossiers))))
        return enquire(job, means, [*g.news, *g.known, *g.own], getattr(self.library, "root", ""), web, advance)

    def _web_on(self) -> bool:
        return v29._env_b("TG_RACHELLE_WEB", True, self.env, unknown=False)

    def _pretend(self, job: Job, g: Gathered) -> List[Piece]:
        """Démonstration : les agents qui chercheraient sont simulés, l'un
        après l'autre, avec des textes écrits pour elle."""
        for sid in ("cours", *(["pieces"] if job.files else []), *SEEKERS, "enqueteur"):
            job.step(sid, "en_cours")
            self.sleep(DEMO_PACE)
            job.step(sid, "ok", job.say("demo"))
            if sid == "encyclopedie":
                g.dossiers = demo_enquete.dossiers(job.plan.themes, job.speak)
                job.write(*draft(lay_out(job, g)))
        return []

    # ---------- Rédiger ----------

    def _write(self, job: Job, page: Page, ais: Sequence[Author], t_end: float) -> List[Reviewed]:
        """Les IA écrivent, toutes en même temps ; la réponse affichée se
        complète à chaque texte relu. Une IA en ligne a tout dit : le modèle
        local s'arrête après sa partie en cours."""
        cloud = [a for a in ais if a.kind == "CLOUD"]
        lock = threading.Lock()
        if page.g.private:
            for a in cloud:
                job.step(a.sid, "saute", job.say("private"))
            cloud = []

        def refresh() -> None:
            with lock:
                job.write(*draft(page))

        def heard(got: Reviewed) -> None:
            if got.ok and not page.main:
                page.main = got.text
                refresh()

        with ThreadPoolExecutor(max_workers=2, thread_name_prefix=f"redaction-{job.id}") as pool:
            work = [pool.submit(answers, job, self.ai, cloud, page.g, page.shown, page.sources, self.env, t_end, heard)] if cloud else []
            work += [pool.submit(parts, job, self.ai, a, page.g, page.shown, page.sources, t_end, refresh,
                                 lambda: len(page.main) >= WHOLE)
                     for a in ais if a.kind == "LOCAL"]
            return [t for w in work for t in w.result()]

    def _merge(self, job: Job, page: Page, texts: Sequence[Reviewed]) -> None:
        """L'harmonisation : une seule réponse, faite de celles des IA en
        ligne, ou des parties rédigées et des phrases des sources."""
        page.main, page.extras, said = fuse(job, self.ai, texts, page.g, page.shown, page.sources)
        kept = sum(1 for b in page.shown if b.text)
        ok, _asked, _crossed = counted(page.g.dossiers)
        how = "fuse_facts" if not ok and not page.sources else "fuse_parts" if kept else "fuse_quotes"
        job.step("fusion", "ok", said or job.say(how, n=ok, src=len(page.sources), w=kept))

    # ══════════════════════════════════════════════════════════════════
    # Ce que Rachelle dit d'elle-même
    # ══════════════════════════════════════════════════════════════════

    def describe(self, rows: Optional[Sequence[Dict[str, Any]]] = None) -> Dict[str, Any]:
        """Ce que le bot peut consulter pour Rachelle, pour qu'elle le dise
        (sujet « rachelle ») : IA locale et en ligne avec leur état mesuré
        (`rows` : modeles.status), web, YouTube, bibliothèque, lecture des
        pièces jointes."""
        if self.demo:
            return {"demo": True, "ai_enabled": False, "local": None, "quick": None, "cloud": [], "web": False, "youtube": False,
                    "library": 0, "attach": False, "tools": {}}
        by = {str(r.get("provider")): r for r in rows or []}
        routes = self.ai.routes() if self.ai is not None else {}

        def state(name: str) -> str:
            r = by.get(name) or {}
            text = modeles.LIFECYCLE_LABELS.get(str(r.get("lifecycle")), "état non mesuré")
            if r.get("breaker") == "OPEN":
                text += ", disjoncteur ouvert"
            if r.get("down"):
                text += f", {modeles.DOWN_LAST}"
            p50 = r.get("p50_ms")
            if isinstance(p50, (int, float)) and p50 > 0:
                text += f", réponse médiane en {fr(p50 / 1000, '.1f')} s"
            return text
        known = {n: {"label": p.label, "model": model, "state": state(n)} for n, (p, _k, model) in routes.items()}
        count = 0
        if self.library is not None:
            try:
                count = len(self.library.entries())
            except Exception:                         # bibliothèque illisible : comptée vide
                count = 0
        return {"demo": False, "ai_enabled": bool(self.ai is not None and getattr(self.ai, "enabled", False)),
                "local": known.pop(modeles.LOCAL, None), "quick": known.pop(modeles.QUICK, None),
                "cloud": list(known.values()), "web": self._web_on(),
                "youtube": bool(self.videos.key()), "library": count, "attach": self.library is not None, "tools": self._read_tools()}

    def _read_tools(self) -> Dict[str, bool]:
        """Les outils de lecture de ce PC (PDF, OCR, vision, Whisper,
        FFmpeg), relus toutes les 5 minutes."""
        at, tools = self._tools
        if self.library is None:
            return {}
        if self.clock() - at > 300:
            try:
                got = documents.tools(self.env)
                tools = {k: bool(got.get(k)) for k in ("pdf", "ocr", "vision", "whisper", "ffmpeg")}
            except Exception:                         # outil illisible : rien n'est promis
                tools = {}
            self._tools = (self.clock(), tools)
        return tools
