"""
L'ordre des études du bot (docs/ECOLE.md) : ce qu'il étudie, et quand.

Huit matières au même titre (programme.py), cinq niveaux chacune :

    Licence, Master, Doctorat    les 285 sujets du programme
    Spécialités                  chaque valeur suivie : cryptos, devises,
                                 matières premières, indices, actions
    Approfondissements           les notions que le bot découvre dans ses
                                 cours, EXTRA_MAX au plus

La matière la moins avancée passe d'abord, à son niveau le plus bas : le
bitcoin n'attend pas plus que le blé, le blé pas plus que le yen. Avant le
28/12/2026, 44 des 100 cours portaient sur le risque et 5 sur les cryptos.

Un cours est relu tous les REFRESH_DAYS jours. Un sujet resté sans source
revient bien plus tôt : Internet coupé pendant une heure en faisait perdre
trois pour 90 jours. Un cours écrit à l'ancienne façon (deux articles et trois
résumés, sans enquête) est refait à son tour.

Un cours ne change jamais une règle du bot ; seule une étude hors échantillon
(research/) le peut. Sources publiques seulement (pas de « dark web »).
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple

from . import valeurs_noms
from .enquete import Theme
from .programme import LEVELS as PROGRAMME_LEVELS
from .programme import MATTERS, NONE, SUBJECTS, WIDER

REFRESH_DAYS = 90            # un cours est relu (mis à jour) tous les 90 jours
EXTRA_MAX = 1000             # sujets ajoutés par le bot lui-même, au plus
VERSION = 2                  # façon d'écrire un cours : une enquête (cours.py)
SPECIAL, DEEPER = "Spécialités", "Approfondissements"
DEFAULT_LEVEL = "Master"        # niveau proposé pour un sujet découvert, quand celui de son cours est inconnu
LEVELS: Tuple[str, ...] = (*PROGRAMME_LEVELS, SPECIAL, DEEPER)

# La matière de chaque section, et celle des anciens thèmes du programme.
SECTIONS: Dict[str, str] = {"crypto": "Cryptos", "forex": "Devises", "commodities": "Matières premières",
                            "indices": "Indices", "stocks": "Actions", "bonds": "Obligations"}
OLD_THEMES: Dict[str, str] = {"Marchés": "Trading", "Stratégies": "Trading", "Cryptoactifs": "Cryptos"}
OTHER = "Finance"            # la matière de tout le reste (théorie, risque, statistique, macroéconomie…)
FIELDS: Dict[str, str] = {"Cryptos": "crypto", "Devises": "macro", "Matières premières": "macro",
                          "Obligations": "macro"}                  # où chercher sur la toile (toile.SITES)

_ELSEWHERE = (NONE, WIDER)      # ni l'un ni l'autre n'est une page à soi

# Mots de tous les jours que Wikipédia range sous un autre nom : ses titres
# français et anglais (vérifiés le 23/12/2026).
_TREND = ("Tendance (économie)", "Market trend")
USUAL: Dict[str, Tuple[str, str]] = {
    "staking": ("Preuve d'enjeu", "Proof of stake"), "take profit": ("Ordre de bourse", "Order (exchange)"),
    "analyse fondamentale": ("Analyse financière", "Fundamental analysis"),
    "brvm": ("Bourse régionale des valeurs mobilières", "BRVM"),
    **dict.fromkeys(("bear market", "bull market", "bull run", "bearish", "bullish", "baissier", "haussier"), _TREND),
}


class Topic(NamedTuple):
    """Un sujet à étudier. `pages` : ses titres vérifiés chez Wikipédia
    (programme.py ; "" : inconnus) ; `nature` : « notion » ou « valeur »
    (enquete.Theme)."""
    key: str
    matter: str
    level: str
    fr: str
    en: str = ""
    pages: Tuple[str, str] = ("", "")
    nature: str = "notion"

    def theme(self) -> Theme:
        """Le sujet tel que l'enquête le cherche (enquete.py)."""
        return Theme(self.fr, self.en, FIELDS.get(self.matter, ""), self.nature, pages=self.pages)


def key(text: str) -> str:
    """Clé d'un sujet : minuscules, sans accents ni ponctuation."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _bare(text: str) -> str:
    """Clé d'un nom sans sa précision entre parenthèses ni ses pluriels
    (« Contrats à terme » : « contrat a terme »)."""
    return " ".join(w.rstrip("s") or w for w in key(re.sub(r"\(.*?\)|–", " ", text)).split())


def named(question: str, pages: bool = True) -> Optional[Tuple[str, str]]:
    """La notion que nomme une question (programme, ou mot courant de
    `USUAL`), en français et en anglais : ses titres chez Wikipédia ou, sans
    `pages`, son nom, à chercher partout ailleurs (Wikipédia range le
    « teneur de marché » sous « Animateur de marché », qui est un autre métier
    chez YouTube). Rien si elle n'a aucune page à elle : les mots de la
    question la cherchent mieux que le titre d'une page plus large. La plus
    précise l'emporte (« arbitrage statistique » avant « arbitrage »)."""
    text = f" {_bare(question)} "
    names = [(name, (name, titles[1]), titles) for name, titles in USUAL.items()]
    for s in SUBJECTS:
        if any(page[0] not in _ELSEWHERE for page in s.pages):
            fr, en = (own if page[0] in _ELSEWHERE else page for own, page in zip((s.fr, s.en), s.pages))
            names += [(name, (s.fr, s.en), (fr, en)) for name in {_bare(s.fr), _bare(s.en)}]
    found = [(len(name), called, titles) for name, called, titles in names if f" {name} " in text]
    if not found:
        return None
    _, called, titles = max(found)
    return titles if pages else called


def subjects_in(text: str) -> List[Tuple[str, str]]:
    """Les sujets du programme que nomme un texte : (matière, nom), du plus
    cité au moins cité. Un mot que le programme précise entre parenthèses
    (« Or (métal) ») a un autre sens tous les jours : il ne compte pas."""
    said = f" {_bare(text)} "
    times = [(max(said.count(f" {_bare(name)} ") if " " in _bare(name) or "(" not in name else 0 for name in (s.fr, s.en)), s)
             for s in SUBJECTS]
    return [(s.matter, s.fr) for n, s in sorted(times, key=lambda x: -x[0]) if n]


# ══════════════════════════════════════════════════════════════════════
# Ce qu'il y a à étudier
# ══════════════════════════════════════════════════════════════════════

_BASE: Tuple[Topic, ...] = tuple(Topic(key(s.fr), s.matter, s.level, s.fr, s.en, s.pages) for s in SUBJECTS)
_NAMED: Set[str] = {_bare(name) for s in SUBJECTS for name in (s.fr, s.en)}


def specialities(values: Sequence[Mapping[str, Any]]) -> List[Topic]:
    """Un sujet par valeur suivie (`values` : les lignes du catalogue, code,
    section et nom). Celle que le programme étudie déjà (l'or, le CAC 40), ou
    dont l'encyclopédie parle dans une page commune (les obligations, une
    paire de deux monnaies), n'en ajoute pas."""
    out: List[Topic] = []
    seen = set(_NAMED)
    for r in values:
        fr, en = valeurs_noms.article(r)
        name = _bare(fr)
        if not name or name in seen or _bare(en) in seen:
            continue
        seen |= {name, _bare(en)}
        out.append(Topic(key(fr), SECTIONS[r["section"]], SPECIAL, fr, en, nature="valeur"))
    return out


def matter_of(theme: str) -> str:
    """La matière d'un cours ou d'une notion, anciens thèmes compris."""
    return theme if theme in MATTERS else OLD_THEMES.get(theme, OTHER)


def topics(state: Mapping[str, Any], values: Sequence[Mapping[str, Any]] = ()) -> List[Topic]:
    """Le programme, les valeurs suivies, puis les sujets que le bot a ajoutés
    lui-même."""
    base = [*_BASE, *specialities(values)]
    known = {t.key for t in base}
    extra = [Topic(str(t["key"]), matter_of(str(t.get("theme") or "")), DEEPER, str(t["fr"]), str(t.get("en") or ""))
             for t in state.get("extra") or [] if isinstance(t, dict) and t.get("key") and t["key"] not in known]
    return base + extra


# ══════════════════════════════════════════════════════════════════════
# Ce qui est fait, et la suite
# ══════════════════════════════════════════════════════════════════════

def _vain(course: Mapping[str, Any]) -> int:
    """Essais de suite restés sans aucune source (un sujet noté sans source
    ni compte, comme avant le 23/12/2026, en vaut un)."""
    return int(course.get("tries") or (0 if course.get("found") else 1))


def note(state: Dict[str, Any], topic: str, now: float, found: int) -> None:
    """Retient l'étude d'un sujet (sa clé) : quand, et avec combien de
    sources. Sans aucune, le cours d'avant reste et l'essai est compté."""
    done = state.setdefault("done", {})
    before = done.get(topic)
    done[topic] = {"at": now, "found": found, "v": VERSION} if found else {
        **{k: v for k, v in (before or {}).items() if k == "v"},
        "at": now, "found": (before or {}).get("found", 0), "tries": (_vain(before) if before else 0) + 1}


def _back(course: Mapping[str, Any]) -> float:
    """Quand un sujet revient : REFRESH_DAYS jours après son cours ; resté
    sans source (web coupé, page introuvable), dès le lendemain, puis deux
    fois plus tard à chaque essai vain."""
    vain = _vain(course)
    days = min(2 ** (vain - 1), REFRESH_DAYS) if vain else REFRESH_DAYS
    return float(course.get("at") or 0) + days * 86400


def want(state: Dict[str, Any], names: Iterable[str]) -> None:
    """Retient les sujets que nomment vos contenus : un tour sur deux est
    pour eux, pour que le bot ait de quoi les contrôler."""
    state["wanted"] = sorted({key(name) for name in names})


def next_topic(state: Mapping[str, Any], now: float, values: Sequence[Mapping[str, Any]] = ()) -> Optional[Topic]:
    """Le prochain sujet : d'abord ceux restés sans source dont l'attente est
    finie ; puis un sujet jamais étudié (ou à l'ancienne façon) de la matière
    la moins avancée, à son niveau le plus bas (un tour sur deux, un sujet que
    nomment vos contenus passe devant) ; enfin le cours à relire depuis le
    plus longtemps."""
    done = state.get("done") or {}
    every = topics(state, values)
    seen = [(t, done[t.key]) for t in every if done.get(t.key)]
    late = [(_back(c), k) for k, (_t, c) in enumerate(seen) if _vain(c) and _back(c) <= now]
    if late:
        return seen[min(late)[1]][0]
    learnt = Counter(t.matter for t, c in seen if c.get("v") == VERSION)
    yours = set(state.get("wanted") or ()) if sum(learnt.values()) % 2 == 0 else set()
    fresh = [(t.key not in yours, learnt[t.matter], MATTERS.index(t.matter), LEVELS.index(t.level), k)
             for k, t in enumerate(every) if not (c := done.get(t.key) or {}) or (c.get("v") != VERSION and not _vain(c))]
    if fresh:
        return every[min(fresh)[4]]
    due = [(_back(c), k) for k, (_t, c) in enumerate(seen) if _back(c) <= now]
    return seen[min(due)[1]][0] if due else None


def extend(state: Dict[str, Any], notions: Sequence[str], theme: str, values: Sequence[Mapping[str, Any]] = (),
           level: str = "") -> int:
    """Les notions découvertes dans un cours (ou un de vos contenus)
    deviennent des sujets de sa matière (au plus EXTRA_MAX en tout). `level` :
    le niveau de ce cours. Rend le nombre de sujets ajoutés."""
    extra = state.setdefault("extra", [])
    known = {_bare(name) for t in topics(state, values) for name in (t.fr, t.en) if name}
    added = 0
    for n in notions:
        n = re.sub(r"\s+", " ", str(n)).strip(" .;:,-")
        k = key(n)
        if len(extra) >= EXTRA_MAX or not k or _bare(n) in known or not 3 <= len(n) <= 80 or len(k.split()) > 6:
            continue
        extra.append({"key": k, "theme": matter_of(theme), "fr": n, "en": "", "level": level if level in PROGRAMME_LEVELS else ""})
        known.add(_bare(n))
        added += 1
    return added


def candidates(state: Mapping[str, Any], courses: Iterable[Mapping[str, Any]]) -> List[Tuple[Mapping[str, Any], str]]:
    """Les sujets que le bot a découverts et dont le cours est assez sûr pour
    entrer au programme (`courses` : les cours sûrs) : (cours, niveau)."""
    level = {str(t["key"]): str(t.get("level") or "") or DEFAULT_LEVEL for t in state.get("extra") or [] if t.get("key")}
    known = {t.key for t in _BASE}
    return [(c, level[c["key"]]) for c in courses if c["key"] in level and c["key"] not in known]


def progress(state: Mapping[str, Any], now: float, values: Sequence[Mapping[str, Any]] = ()) -> Dict[str, Any]:
    """Les études en chiffres, matière par matière et niveau par niveau : un
    sujet resté sans source n'est pas étudié."""
    done = state.get("done") or {}
    every = topics(state, values)
    all_, learnt = Counter((t.matter, t.level) for t in every), Counter(
        (t.matter, t.level) for t in every if (done.get(t.key) or {}).get("found"))
    nxt = next_topic(state, now, values)
    matters = [{"matter": m, "studied": sum(learnt[(m, lv)] for lv in LEVELS), "total": sum(all_[(m, lv)] for lv in LEVELS),
                "levels": [{"level": lv, "studied": learnt[(m, lv)], "total": all_[(m, lv)]} for lv in LEVELS if all_[(m, lv)]]}
               for m in MATTERS]
    return {"total": len(every), "studied": sum(learnt.values()), "added": len(state.get("extra") or []),
            "next": nxt.fr if nxt else None, "next_en": (nxt.en or nxt.fr) if nxt else None, "matters": matters}
