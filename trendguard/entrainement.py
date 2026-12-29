"""L'entraînement du bot, sur ce PC (docs/ENTRAINEMENT.md).

Une couche de neurones (couche.py) apprend, des cours du bot, à placer une
question près des phrases qui y répondent. Un pas après l'autre, au rythme de
l'École :

    lire         les phrases des cours, puis toute la bibliothèque, deviennent
                 des nombres (vecteurs.py)
    produire     le modèle local écrit des questions de débutant (exercices.py)
    contrôler    une question n'est gardée que si elle ramène bien à son sujet
    s'entraîner  quelques secondes de calcul (couche.fit), de deux façons :
                 avec les questions des cours seules, puis avec celles du modèle
                 local en plus
    juger        sur des sujets que la couche n'a jamais vus (epreuve.judge)
    garder       la meilleure des deux, si elle fait mieux que le réseau de
                 DeepMind seul ; sinon le bot s'en passe, et le dit

Ce que cela change : la bibliothèque se retrouve par le sens (`Library.nearest`),
le bot reconnaît le sujet d'une question qui ne le nomme pas (`subject`), et
répond ainsi à ses examens.

Ce qui apprend : les questions du bot, celles du modèle local, les phrases de
Wikipédia et d'arXiv. Jamais les phrases d'examen, vos documents, les forums,
YouTube ni les réponses d'une IA en ligne. Rien de tout cela ne touche à la
règle de trading.
"""

from __future__ import annotations

import contextlib
import os
import sqlite3
import sys
import threading
import time
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import numpy as np

import v29

from . import autonomy, banc_sens, couche, cours, documents, modeles, sens
from . import exercices as ex
from .epreuve import Asked, Marks, Material, Trial, better, courses_only, judge, lesson, questions
from .modele_local import local_json, up
from .texte import fr, jour_heure
from .vecteurs import NEAR, Shelf, Vectors, mark

AUTO = "TG_ATELIER_ENTRAINEMENT"       # .env : false, ni entraînement, ni recherche par le sens
FOLDER = "entrainement"
READ, WRITE = 60.0, 90.0       # secondes d'un pas : à lire, puis à faire écrire des exercices
CHECKED = 10                   # une question produite doit retrouver son sujet parmi tant de phrases
AGREE = 3                      # phrases, les meilleures, qui doivent être du même cours pour dire le sujet d'une question (29/12/2026 :
                               # dit pour 18 questions de débutant sur 50, sans une erreur ; avec deux, 22 et deux erreurs)
ENOUGH, SUBJECTS = 100, 12     # questions et sujets en dessous desquels un entraînement n'aurait pas de sens
MORE, EVERY = 1.1, 86400.0     # un nouvel entraînement : un dixième de questions en plus, et un jour après le dernier
AGAIN = 7 * 86400.0            # ou une semaine après, si les cours ont changé
KEPT = 60                      # entraînements gardés dans le journal
EXERCISES = {True: "exercices du modèle local : utiles, gardés", False: "exercices du modèle local : essayés, ils n'aidaient pas"}


class Known(NamedTuple):
    """Les cours du bot, phrase par phrase."""
    stamp: Any                           # leurs fichiers tels qu'ils étaient : un autre, et tout est relu
    phrases: List[ex.Phrase]
    exams: List[Tuple[str, str]]         # (sujet, phrase au nom caché) : jamais dans une leçon


class Trainer:
    """L'entraîneur d'une bibliothèque (documents.Library), qu'il ouvre à la
    recherche par le sens. `read` lit des textes (sens.Reader)."""

    def __init__(self, lib: Any, read: Any = None, clock: Callable[[], float] = time.time, tick: Callable[[], float] = time.monotonic):
        self.lib, self.read, self.clock, self.tick = lib, read or sens.READER, clock, tick
        self.passages = lib.sense = Vectors(lib, self.read, self.point, tick)
        self.book = ex.Notebook(self.path("exercices.json"), clock)
        self.shelf = Shelf(self.path("vecteurs.npz"))
        self.lock = threading.RLock()
        self._known: Optional[Known] = None
        self._layer: Tuple[Any, Optional[couche.Layer]] = (None, None)
        self.installing = self.failed = ""             # où en est le téléchargement du réseau, et pourquoi il a échoué

    def path(self, name: str) -> str:
        return os.path.join(self.lib.root, FOLDER, name)

    # ---------- Le réseau ----------

    def install(self) -> bool:
        """Télécharge le réseau de DeepMind dans un fil. Faux : il est déjà
        là, ou il arrive."""
        with self.lock:
            if self.installing or not self.read.missing():
                return False
            self.installing, self.failed = "0 %", ""
        threading.Thread(target=self._install, name="reseau-du-sens", daemon=True).start()
        return True

    def _install(self) -> None:
        said: List[str] = []

        def came(part: float) -> None:
            self.installing = f"{part * 100:.0f} %"
        try:
            if not sens.install(said.append, self.read.folder, step=came):
                self.failed = said[-1].split(" : ", 1)[-1]
        except OSError as e:                           # dossier interdit, disque plein
            self.failed = str(e.strerror or "écriture impossible")
        finally:
            self.installing = ""

    # ---------- La couche en service ----------

    def state(self) -> Dict[str, Any]:
        return autonomy.read_json(self.path("etat.json"))

    def _save(self, **fields: Any) -> None:
        os.makedirs(os.path.dirname(self.path("")), exist_ok=True)
        autonomy.write_json(self.path("etat.json"), {**autonomy.read_to_rewrite(self.path("etat.json")), **fields})

    def layer(self) -> Optional[couche.Layer]:
        """La couche en service, ou None : aucune n'a fait mieux que le réseau
        seul, ou vous êtes revenu à l'origine."""
        if self.state().get("off"):
            return None
        path = self.path("couche.npz")
        try:
            stamp: Any = os.stat(path).st_mtime_ns
        except OSError:
            return None
        if self._layer[0] != stamp:
            self._layer = (stamp, couche.load(path))
        return self._layer[1]

    def point(self, q: np.ndarray) -> np.ndarray:
        """De quoi ranger les textes devant ces questions."""
        return couche.ranking(q, self.layer())

    def origin(self, back: bool) -> None:
        """Revenir au réseau de DeepMind seul (`back`), ou reprendre la couche
        entraînée. Rien n'est effacé, et le bot continue de s'entraîner."""
        self._save(off=back)

    # ---------- Les cours, phrase par phrase ----------

    def known(self) -> Known:
        """Les phrases des cours, relues quand un cours a changé."""
        folder = os.path.join(self.lib.root, cours.FOLDER)
        with self.lock:
            stamp = sorted((e.name, e.stat().st_mtime_ns) for e in os.scandir(folder)) if os.path.isdir(folder) else []
            if self._known is None or self._known.stamp != stamp:
                courses = list(cours.every(self.lib.root))
                self._known = Known(stamp, ex.phrases(courses), [(c["key"], x["q"]) for c in courses for x in c.get("exam") or []])
            return self._known

    def _asked(self, held: Known) -> List[Asked]:
        return questions(held.phrases, self.book.pages())

    def _wanted(self, held: Known, asked: Sequence[Asked]) -> Dict[int, str]:
        """Tout ce que le réseau doit avoir lu pour s'entraîner et se juger."""
        said = [*(a.text for a in asked), *(q for q, _keys in banc_sens.QUESTIONS), *banc_sens.ELSEWHERE,
                *(q.replace(cours.HIDDEN, "…") for _key, q in held.exams)]
        return {**{p.mark: sens.passage(p.title, p.text) for p in held.phrases}, **{mark("?", q): sens.question(q) for q in said}}

    def subjects(self, question: str, k: int = 3, among: Sequence[str] = ()) -> List[Tuple[str, float]]:
        """Les sujets dont un cours répond le mieux à la question, le meilleur
        d'abord, et la proximité de leur phrase ; `among` : ceux-là seulement.
        [] : le réseau n'est pas prêt, ou n'a encore rien lu."""
        if not question.strip() or self.read.why():
            return []
        rows = self.shelf.rows()
        here = [p for p in self.known().phrases if p.mark in rows and (not among or p.key in among)]
        if not here:
            return []
        near, note = self.passages.weigh(question, np.array([rows[p.mark] for p in here]))
        best: Dict[str, float] = {}
        for i in np.argsort(-note, kind="stable"):
            best.setdefault(here[i].key, float(near[i]))
        return list(best.items())[:k]

    def subject(self, question: str) -> str:
        """Le sujet d'une question qui ne le nomme pas (sa clé) : celui dont
        viennent les AGREE phrases des cours qui y répondent le mieux ; "" :
        elles ne sont pas d'accord, ou rien n'y répond."""
        if not question.strip() or self.read.why():
            return ""
        rows = self.shelf.rows()
        here = [p for p in self.known().phrases if p.mark in rows]
        if len(here) < AGREE:
            return ""
        near, note = self.passages.weigh(question, np.array([rows[p.mark] for p in here]))
        best = [here[i].key for i in np.argsort(-note, kind="stable") if near[i] >= NEAR][:AGREE]
        return best[0] if len(best) == AGREE and len(set(best)) == 1 else ""

    # ---------- S'entraîner ----------

    def step(self, leave: Callable[[], bool] = lambda: False, writer: Optional[ex.Writer] = None) -> str:
        """Un pas : lire ce qui ne l'est pas, faire écrire des exercices
        (`writer` : le modèle local, s'il est libre), et s'entraîner s'il y a de
        quoi. Rend ce qui a été fait, en une ligne ("" : rien) ; le panneau
        traduit chacune de ses parties. `leave()` vrai : on s'arrête là, une
        question arrive."""
        if self.read.why():
            return ""
        end, held, said = self.tick() + READ, self.known(), []

        def more() -> bool:
            return self.tick() < end and not leave()
        new = self.shelf.read(self._wanted(held, self._asked(held)), self.read, more)
        left = more()
        new += self.passages.advance(end - self.tick(), leave) if left else 0
        if new:
            said.append(f"{new} texte(s) lu(s) par le sens")
        if writer is not None and not leave():
            seen, kept = self.book.write(writer, held.phrases, WRITE, leave, self.tick)
            if seen:
                said.append(f"{kept} question(s) d'exercice écrite(s) sur {seen} phrase(s)")
        if left and not leave() and (m := self.due()) is not None:
            said.append(self.train(m))
        return " ; ".join(said)

    def material(self) -> Optional[Material]:
        """De quoi s'entraîner et se juger, ou None : tout n'est pas encore lu,
        ou il y a trop peu de questions."""
        held, rows = self.known(), self.shelf.rows()
        asked = self._asked(held)
        if any(k not in rows for k in self._wanted(held, asked)):
            return None
        points, keys = np.array([rows[p.mark] for p in held.phrases]), np.array([p.key for p in held.phrases])

        def said(text: str) -> np.ndarray:
            return rows[mark("?", text)]

        def leads(a: Asked) -> bool:                   # le contrôle : le réseau, sans rien avoir appris, y retrouve le sujet
            return a.source != "exercice" or a.key in keys[np.argsort(-(points @ said(a.text)), kind="stable")[:CHECKED]]
        asked = [a for a in asked if leads(a)]
        if len(asked) < ENOUGH or len({a.key for a in asked}) < SUBJECTS:
            return None
        here = set(keys)
        beginner = [Trial(said(q), frozenset(wanted)) for q, wanted in banc_sens.QUESTIONS if here.issuperset(wanted)]
        exam = [Trial(said(q.replace(cours.HIDDEN, "…")), frozenset({key}), (), _choices(key, sorted(here), q)) for key, q in held.exams]
        return Material(held.phrases, points, keys, asked, np.array([said(a.text) for a in asked]), beginner, exam)

    def due(self) -> Optional[Material]:
        """La matière d'un nouvel entraînement, s'il est temps."""
        last = (self.state().get("runs") or [{}])[-1]
        since, before = self.clock() - float(last.get("at") or 0), int(last.get("asked") or 0)
        m = self.material() if since >= EVERY else None
        if m is None or not (len(m.asked) >= MORE * before or (since >= AGAIN and len(m.asked) != before)):
            return None
        return m

    def _answered(self, m: Material) -> int:
        """Combien de questions sans rapport avec la finance trouvent une
        réponse dans les cours : aucune, si le seuil est bon."""
        rows = self.shelf.rows()
        return int((np.array([rows[mark("?", q)] for q in banc_sens.ELSEWHERE]) @ m.points.T >= NEAR).any(axis=1).sum())

    def train(self, m: Material) -> str:
        """Entraîne une couche de deux façons (les cours seuls, puis avec les
        exercices du modèle local), les juge sur des sujets qu'elles n'ont
        jamais vus, et met la meilleure en service si elle fait mieux que le
        réseau seul."""
        alone = courses_only(m)
        ways = [alone, m] if 0 < len(alone.asked) < len(m.asked) else [m]
        tried = [(way, *judge(way)) for way in ways]
        used, before, after = max(tried, key=lambda t: (better(t[1], t[2]), t[2].right))    # à égalité, la première : les cours seuls
        helped = used is m if len(ways) > 1 else None                                       # None : aucun exercice à essayer
        kept = better(before, after)
        if kept:
            couche.save(couche.fit(lesson(used, set(used.keys))), self.path("couche.npz"))
        elif os.path.exists(self.path("couche.npz")):
            os.remove(self.path("couche.npz"))
        run = {"at": self.clock(), "asked": len(m.asked), "used": len(used.asked), "exercises": helped, "phrases": len(m.phrases),
               "subjects": len(set(m.keys)), "before": before._asdict(), "after": after._asdict(),
               "elsewhere": [self._answered(m), len(banc_sens.ELSEWHERE)], "kept": kept}
        self._save(runs=[*(self.state().get("runs") or []), run][-KEPT:])
        right, was, asked = (sum(mark[k] for mark in marks) for marks, k in ((after, 0), (before, 0), (after, 1)))
        return (f"entraîné sur {len(used.asked)} questions : {right} bonnes réponses sur {asked}, contre {was} avant ; "
                + ("" if helped is None else EXERCISES[helped] + " ; ") + ("couche gardée" if kept else "pas mieux, couche écartée"))

    # ---------- Où il en est ----------

    def status(self) -> Dict[str, Any]:
        """Où en est l'entraînement."""
        held, st = self.known(), self.state()
        layer = self.layer()
        pages = self.book.pages()
        marks = {str(p.mark) for p in held.phrases}
        return {"name": sens.NAME, "missing": self.read.missing(), "tools": sens.tools(), "installing": self.installing,
                "failed": self.failed, "library": self.passages.status(),
                "exercises": sum(len(page.get("q") or []) for k, page in pages.items() if k in marks),
                "waiting": len(self.book.todo(held.phrases)), "off": bool(st.get("off")), "in_use": layer is not None,
                "size": layer.size if layer is not None else 0, "runs": (st.get("runs") or [])[-10:]}


def wanted(env: Mapping[str, str]) -> bool:
    """L'entraînement et la recherche par le sens sont-ils permis (AUTO) ?"""
    return v29._env_b(AUTO, True, env, unknown=False)


def writer(env: Dict[str, str]) -> Optional[ex.Writer]:
    """Le modèle de ce PC qui écrit les exercices : celui qui écrit aussi les
    réponses de Rachelle (modeles.voice). None : aucun."""
    try:
        with contextlib.closing(modeles.Ledger(env.get("TG_LLM_DB") or modeles.DEFAULT_DB, readonly=True)) as trace:
            name = modeles.voice(env, trace)
    except sqlite3.Error:                              # aucun appel noté encore : aucun modèle n'a passé son banc
        return None
    provider = modeles.local_provider(env, name) if name else None
    if provider is None:
        return None
    return ex.Writer(provider.model, lambda text: local_json(env, ex.PROMPT_ID, ex.PROMPT, text, ex.TOKENS, name))


def _choices(key: str, subjects: Sequence[str], seed: str) -> Tuple[str, ...]:
    """Le sujet d'une phrase d'examen et trois autres, toujours les mêmes pour
    la même phrase."""
    rng = np.random.default_rng(mark("choix", seed))
    others = [k for k in subjects if k != key]
    return (key, *(others[i] for i in rng.permutation(len(others))[:3]))


def told(before: Marks, after: Marks) -> str:
    """Deux séries de notes, en clair."""
    names = ("questions de débutant", "questions des cours", "phrases d'examen")
    return ", ".join(f"{name} {b[0]}/{b[1]} (sans elle {a[0]})" for name, a, b in zip(names, before, after) if b[1])


# ══════════════════════════════════════════════════════════════════════
# Dans le terminal
# ══════════════════════════════════════════════════════════════════════

def show(status: Dict[str, Any], say: Callable[[str], None] = print) -> None:
    """L'entraînement en clair, dans le terminal."""
    s, lib = status, status["library"]
    say(f"Réseau : {s['name']}, " + (f"absent ({s['missing']})" if s["missing"] else "installé"))
    if not s["missing"]:
        say(f"Bibliothèque : {lib['read']} passage(s) lu(s) par le sens, {lib['left']} à lire")
    say(f"Exercices écrits par le modèle local : {s['exercises']} question(s) ; {s['waiting']} phrase(s) en attendent")
    for r in reversed(s["runs"][-3:]):
        way = EXERCISES.get(r.get("exercises"))
        say(f"  · {jour_heure(r['at'])} : {r.get('used', r['asked'])} questions, {told(Marks(**r['before']), Marks(**r['after']))} ; "
            + (f"{way} ; " if way else "") + ("couche gardée" if r["kept"] else "couche écartée"))
    say("Couche entraînée : " + ("mise de côté (revenu à l'origine)" if s["off"] else f"en service, {s['size']} nombres appris"
                                 if s["in_use"] else "aucune en service"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`entrainement` dans le terminal : [etat] | installer (le réseau de
    DeepMind, 346 Mo, une fois) | apprendre (un pas) | origine (le réseau seul)
    | reprendre (la couche entraînée) | chercher <question>."""
    import argparse

    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Entraînement du bot, sur ce PC")
    ap.add_argument("action", nargs="?", default="etat", choices=["etat", "installer", "apprendre", "origine", "reprendre", "chercher"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args(argv)
    if a.action == "installer":
        return 0 if sens.install() else 1
    trainer = Trainer(documents.Library())
    if a.action in ("origine", "reprendre"):
        trainer.origin(a.action == "origine")
    elif a.action == "apprendre":
        env = dict(os.environ)
        print(trainer.step(writer=writer(env) if up(env) else None) or trainer.read.why() or "rien à faire pour l'instant")
    elif a.action == "chercher":
        question = " ".join(a.args)
        for key, near in trainer.subjects(question):
            print(f"sujet « {key} » : {fr(near, '.2f')}")
        for p in trainer.lib.nearest(question):
            print(f"— {p['name']} ({fr(p['score'], '.2f')}, par {'le sens' if p.get('sense') else 'les mots'})\n{p['text'][:400]}\n")
    show(trainer.status())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
