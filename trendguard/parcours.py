"""
Le parcours d'un contenu (docs/ECOLE.md) : ce que les cinq agents de l'École ont
fait d'une vidéo, d'un vocal, d'une image ou d'un document que vous avez donné.

    identification   ce que c'est, et qui l'a dit (les signes, le modèle local
                     ou vous) : identification.py
    analyse          qui l'a compris, ses notions, et les règles lues dedans si
                     c'est une technique : assimilation.py, etude.py
    controle         ce que des sources indépendantes confirment ou contredisent :
                     recoupement.py
    validation       les exercices réussis, et l'épreuve de la technique sur les
                     données du bot : assimilation.py, etude.py
    conseil          ce que le bot en fait, et ce qui dépend de vous

Rien ne se décide ici : ce module relit ce que les autres ont écrit. Il rend des
codes et des nombres ; le panneau en fait des phrases (js/ecole.js), pour
qu'elles soient traduites.
"""

from __future__ import annotations

import functools
import os
import re
from typing import Any, Callable, Dict, List, Mapping, Sequence, Tuple

import v29

from . import recoupement
from .identification import COURSE, DATA, NEWS, ORDERS, OTHER, TECHNIQUE, settled

KNOWN = 0.7                    # part d'exercices réussis pour dire qu'un cours est su
HEAD = 700                     # caractères du début d'un document du bot : comme ses titres, il dit l'étape suivie
_STEP = re.compile(r"(?i)\b(?:[ée]tapes?|steps?|prompts?)\s+(\d{1,3})(?:\s+(?:à|a|to|et|and)\s+(\d{1,3}))?\b")      # pas « étapes (§54) »
WHAT_NOW = {NEWS: "vieillit", DATA: "consultable", OTHER: "garde", "": "a_identifier"}


# ══════════════════════════════════════════════════════════════════════
# Les consignes : ce que le bot suit déjà
# ══════════════════════════════════════════════════════════════════════

def steps_named(name: str) -> List[int]:
    """Les étapes que nomme un titre (« ÉTAPES 41 À 50 » : 41 à 50)."""
    m = _STEP.search(name)
    if not m:
        return []
    first, last = int(m.group(1)), int(m.group(2) or m.group(1))
    return list(range(first, last + 1)) if first <= last <= first + 50 else [first]


@functools.lru_cache(maxsize=1)
def followed() -> Dict[int, Tuple[str, ...]]:
    """Les documents du bot (docs/) qui disent suivre une étape de vos
    consignes. Lus une fois : ils ne changent qu'avec le programme."""
    folder, out = os.path.join(v29.APP_DIR, "docs"), {}
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".md") and not n.endswith("_ETAT.md"))
    except OSError:
        return {}
    for name in names:
        with open(os.path.join(folder, name), encoding="utf-8") as f:
            text = f.read()
        told = [text[:HEAD], *(x for x in text.splitlines() if x.startswith(("#", "| Exigence")))]
        for step in sorted({s for part in told for s in steps_named(part)}):
            out.setdefault(step, []).append(name)
    return {step: tuple(docs) for step, docs in out.items()}


def spans(steps: Sequence[int]) -> str:
    """Des étapes en clair (« 33 à 39, 41 à 50 »)."""
    runs: List[List[int]] = []
    for s in steps:
        if runs and s == runs[-1][1] + 1:
            runs[-1][1] = s
        else:
            runs.append([s, s])
    return ", ".join(str(a) if a == b else f"{a} à {b}" for a, b in runs)


def missing(entries: Sequence[Mapping[str, Any]], docs: Mapping[str, Any]) -> List[Tuple[Mapping[str, Any], List[int]]]:
    """Vos consignes numérotées qu'aucun document du bot ne dit suivre : (la
    consigne, ses étapes)."""
    known, out = followed(), []
    for e in entries:
        left = [s for s in steps_named(str(e.get("name") or "")) if s not in known]
        if left and settled(e, docs.get(e["id"]) or {})[0] == ORDERS:
            out.append((e, left))
    return out


# ══════════════════════════════════════════════════════════════════════
# Un contenu
# ══════════════════════════════════════════════════════════════════════

def _advice(code: str, name: str, doc: Mapping[str, Any], study: Mapping[str, Any], marks: Tuple[int, int],
            denied: int) -> Dict[str, Any]:
    """Ce que le bot fait de ce contenu : un code, et ce qu'il faut pour le
    dire."""
    right, wrong = marks
    if code == TECHNIQUE:
        if not study:
            return {"code": "etude_a_venir"}
        if study["status"] != "fini":
            return {"code": "etude_en_cours" if study["status"] == "en cours" else "etude_a_reprendre"}
        return {"code": "proposee" if study["passed"] else "rien_de_testable" if not study["ideas"] and
                study["verdict"] in ("non_testable", "hors_sujet") else "regle_tient"}
    if code == ORDERS:
        steps = steps_named(name)
        docs = sorted({d for s in steps for d in followed().get(s, ())})
        return {"code": "suivie" if docs else "a_decider" if steps else "sans_numero", "steps": steps, "docs": docs}
    if code == COURSE:
        return {"code": "a_lire" if not doc.get("understood_at") else "a_verifier" if denied else "a_exercer" if not right + wrong
                else "su" if right >= KNOWN * (right + wrong) else "a_revoir"}
    return {"code": WHAT_NOW.get(code, "garde")}


def route(e: Mapping[str, Any], doc: Mapping[str, Any], marks: Tuple[int, int] = (0, 0),
          study: Mapping[str, Any] = {}) -> Dict[str, Any]:
    """Le parcours d'un contenu. `doc` : ce qu'en sait l'apprenti ; `marks` :
    ses exercices (réussis, ratés) ; `study` : son étude (etude.Analyzer.brief)."""
    code, by = settled(e, doc)
    seen, checked = doc.get("nature") or {}, doc.get("check") or {}
    verdicts = recoupement.count(checked)
    return {
        "nature": code, "by": by, "sure": bool(seen.get("sure")), "finance": bool(seen.get("finance")), "matter": seen.get("matter") or "",
        "model": str(doc.get("nature_model") or ""),
        "analysis": {"how": doc.get("how") or "", "notions": list(doc.get("notions") or [])[:5], "rules": int(study.get("rules") or 0),
                     "dropped": int(study.get("dropped") or 0)},
        "control": {"at": checked.get("at"), **verdicts, "read": bool(checked.get("model")), "pages": int(doc.get("found") or 0),
                    "ais": int(doc.get("answers") or 0), "agreement": doc.get("agreement"),
                    "said": [r for r in checked.get("rows") or [] if r.get("v") != recoupement.ABSENT]},
        "validation": {"right": marks[0], "wrong": marks[1], "study": study.get("verdict") or "", "status": study.get("status") or "",
                       "ideas": int(study.get("ideas") or 0)},
        "advice": _advice(code, str(e.get("name") or ""), doc, study, marks, verdicts[recoupement.DENIED])}


def every(entries: Sequence[Mapping[str, Any]], state: Mapping[str, Any],
          brief: Callable[[str], Mapping[str, Any]] = lambda eid: {}) -> Dict[str, Dict[str, Any]]:
    """Le parcours de chacun de vos contenus, par identifiant. `state` :
    l'apprentissage (assimilation.json) ; `brief` : l'étude d'un contenu."""
    marks: Dict[str, Tuple[int, int]] = {}
    for q in (state.get("quiz") or {}).values():
        a, b = marks.get(str(q.get("source")), (0, 0))
        marks[str(q.get("source"))] = (a + int(q.get("right") or 0), b + int(q.get("wrong") or 0))
    docs = state.get("docs") or {}
    return {e["id"]: route(e, docs.get(e["id"]) or {}, marks.get(e["id"], (0, 0)), brief(e["id"])) for e in entries}
