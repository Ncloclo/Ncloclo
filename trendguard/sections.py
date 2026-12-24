"""
Vos sections : les classes d'actifs que vous choisissez de suivre en argent
fictif, toutes au même titre (cryptos, devises, matières premières, indices,
actions, obligations ; docs/SECTIONS.md).

Ce module tient votre choix, écrit par la page « Sections » du panneau et lu
par le suivi quotidien (sections_suivi.py) : les sections ouvertes, les marchés
de chacune et le capital fictif. Trois réglages par section :

  - « auto » : les marchés étudiés (docs/SECTIONS_ETUDE.md ; cryptos : celles du
    bot), le départ conseillé ;
  - « all » : toutes les valeurs suivies qui s'achètent quelque part
    (docs/TOUTES_LES_VALEURS.md dit ce que ça change, section par section) ;
  - « manual » : ceux que vous cochez, parmi toutes.

L'essai principal du bot ne change pas : il reste sur les cryptos de Binance,
seul chemin vers l'argent réel.

Un choix est daté : celui d'un jour vaut à partir de la clôture de ce jour
(minuit UTC), jamais pour les jours d'avant. Changer les sections ouvertes ou le
capital ouvre un nouvel essai, et l'ancien est gardé avec son résultat. Cocher
ou décocher un marché n'en ouvre pas ; un marché décoché déjà détenu reste géré
jusqu'à sa vente.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import acces, autonomy
from . import multi_actifs as ma
from .commun import as_number
from .config import GuardConfig

FILE = ".sections.json"              # à côté du verrou du bot
AUTO, ALL, MANUAL = MODES = ("auto", "all", "manual")
# Capital fictif de départ : assez pour les six sections (docs/SECTIONS_ETUDE.md :
# dès 500 USDT, six poches font comme avec 10 000).
CAPITAL = 1_000.0
LEAST, MOST = 10.0, 10_000_000.0
# Étude docs/TOUTES_LES_VALEURS.md : R moyen par trade de chaque section, seule
# dans sa poche, en 2018-2022 puis de 2023 à STUDY_END, avec ses marchés étudiés
# (cryptos : 46) et avec tous (tests/test_sections.py les compare au rapport).
STUDY_END = "2026-12-23"
STUDY: Dict[str, Dict[str, Tuple[float, float]]] = {
    "crypto": {AUTO: (1.77, 0.75), ALL: (1.00, 0.04)}, "forex": {AUTO: (-0.08, -0.21), ALL: (0.29, 0.51)},
    "commodities": {AUTO: (0.53, 0.27), ALL: (0.49, 0.57)}, "indices": {AUTO: (0.03, 0.21), ALL: (0.10, 0.26)},
    "stocks": {AUTO: (0.49, 0.77), ALL: (0.11, 0.51)}, "bonds": {AUTO: (0.78, -0.20), ALL: (0.03, -0.46)}}
# Combien de cryptos ? Le même rapport : (les N plus échangées de chaque jour, 0 :
# toutes ; total en % en 2018-2022, puis depuis 2023).
STUDY_CRYPTOS: Tuple[Tuple[int, int, int], ...] = ((10, 328, 213), (30, 496, 110), (50, 547, 41), (100, 378, -24), (0, 372, -9))
# Étude docs/SECTIONS_ETUDE.md, jusqu'à TOTAL_END : le tout, sans les actions,
# (rendement par an, pire baisse) en %, aux mêmes périodes, pour une poche égale
# par section, les cryptos seules et BTC conservé.
TOTAL_END = "2026-11-22"
STUDY_TOTAL: Dict[str, List[Tuple[float, float]]] = {
    "pockets": [(16.2, -14.5), (10.8, -10.4)], "crypto": [(41.2, -25.4), (32.0, -33.6)],
    "btc": [(4.3, -81.2), (39.9, -53.0)]}

Choice = Dict[str, Any]              # {day, capital, sections : {section : {on, mode, codes}}}


def default(day: str) -> Choice:
    """Le choix de départ : les six sections, leurs marchés étudiés."""
    return {"day": day, "capital": CAPITAL,
            "sections": {k: {"on": True, "mode": AUTO, "codes": []} for k, _n in acces.SECTIONS}}


def tradable(section: str, followed: Sequence[str]) -> List[str]:
    """Toutes les valeurs d'une section qui s'achètent quelque part (acces.py) ;
    `followed` : les cryptos suivies."""
    if section == acces.CRYPTO:
        return [a.lower() for a in followed]
    return [c for c in acces.codes_of(section) if acces.reference(c).kind]


def studied(section: str, cryptos: Sequence[str]) -> List[str]:
    """Les marchés étudiés d'une section ; `cryptos` : celles du bot."""
    if section == acces.CRYPTO:
        return [a.lower() for a in cryptos]
    return [c for c in tradable(section, ()) if c in ma.STUDIED]


def key_of(section: str, code: str) -> str:
    """La clé d'un marché dans le rejeu et le tableau du capital minimum."""
    return code + acces.QUOTE if section == acces.CRYPTO else code


def _clean(raw: Any) -> Choice:
    """Un choix du fichier remis en ordre ; ValueError s'il n'a pas la forme attendue."""
    if not isinstance(raw, dict) or not isinstance(raw.get("sections"), dict):
        raise ValueError("choix des sections illisible")
    capital = as_number(raw.get("capital"))
    if capital is None or capital <= 0:
        raise ValueError("capital fictif illisible")
    rows = {}
    for section, _name in acces.SECTIONS:
        row = raw["sections"].get(section) or {}
        rows[section] = {"on": row.get("on") is True, "mode": row.get("mode") if row.get("mode") in MODES else AUTO,
                         "codes": [str(c) for c in row.get("codes") or []]}
    return {"day": date.fromisoformat(str(raw.get("day"))).isoformat(), "at": str(raw.get("at") or ""),
            "capital": capital, "sections": rows}


def _readable(raw: Any) -> List[Choice]:
    """Ce choix du fichier, ou rien s'il est illisible (réécriture du fichier)."""
    try:
        return [_clean(raw)]
    except (ValueError, TypeError):
        return []


def read_choices(gcfg: GuardConfig) -> Dict[str, Any]:
    """Vos choix datés, du plus ancien au plus récent (« history » ; vide : rien
    d'enregistré, le choix de départ vaut). Fichier tenu par un autre programme
    ou abîmé : « unreadable », et le suivi garde le dernier choix qu'il a lu."""
    path = autonomy.sidecar(gcfg.lock_file, FILE)
    try:
        data = autonomy.read_strict(path) if path else {}
        history = sorted((_clean(r) for r in data.get("history") or []), key=lambda r: r["day"])
    except (OSError, ValueError, TypeError):
        return {"history": [], "unreadable": True}
    return {"history": history, "unreadable": False}


def current(history: Sequence[Choice]) -> Choice:
    """Le dernier choix enregistré ; à défaut, celui de départ."""
    return history[-1] if history else default("")


def asked(sections: Any, capital: Any, base: Choice, followed: Sequence[str], now: datetime) -> Choice:
    """Le choix demandé, vérifié et daté du jour (UTC) ; ce qu'il ne dit pas est
    repris de `base`. `followed` : les cryptos suivies. ValueError si une
    section, un marché ou le capital n'est pas recevable."""
    money = base["capital"] if capital is None else as_number(capital)
    if money is None or not LEAST <= money <= MOST:
        raise ValueError(f"capital fictif : entre {LEAST:.0f} et {MOST:.0f} USDT")
    if not isinstance(sections, dict) or set(sections) - set(acces.SECTION_NAME):
        raise ValueError("section inconnue")
    rows = {k: dict(v) for k, v in base["sections"].items()}
    for section, wanted in sections.items():
        ticked = (wanted.get("codes") or []) if isinstance(wanted, dict) else None
        if not isinstance(ticked, list) or wanted.get("mode", AUTO) not in MODES:
            raise ValueError("choix d'une section illisible")
        known = tradable(section, followed)
        codes = [str(c).lower() for c in ticked]
        unknown = [c for c in codes if c not in known]
        if unknown:
            raise ValueError("marché inconnu ou sans accès : " + ", ".join(unknown)[:80])
        rows[section] = {"on": wanted.get("on") is True, "mode": wanted.get("mode", AUTO),
                         "codes": [c for c in known if c in set(codes)]}
    return {"day": now.date().isoformat(), "at": now.isoformat(timespec="seconds"),
            "capital": round(float(money), 2), "sections": rows}


def write_choice(gcfg: GuardConfig, sections: Any, capital: Any, followed: Sequence[str],
                 now: Optional[datetime] = None) -> Dict[str, Any]:
    """Enregistre votre choix (`asked`) : le dernier d'un même jour l'emporte.
    Rend read_choices."""
    path = autonomy.sidecar(gcfg.lock_file, FILE)
    if not path:
        raise ValueError("choix impossible : fichier de verrou non défini")
    kept = [c for r in autonomy.read_to_rewrite(path).get("history") or [] for c in _readable(r)]
    choice = asked(sections, capital, current(kept), followed, now or datetime.now(timezone.utc))
    autonomy.write_json(path, {"history": [c for c in kept if c["day"] < choice["day"]] + [choice]})
    return read_choices(gcfg)


def opened(choice: Choice) -> Tuple[str, ...]:
    """Les sections ouvertes d'un choix, dans l'ordre du panneau."""
    return tuple(k for k, _n in acces.SECTIONS if choice["sections"][k]["on"])


def wanted(choice: Choice, cryptos: Sequence[str], followed: Sequence[str] = ()) -> Set[str]:
    """Les clés des marchés que ce choix permet d'acheter ; `cryptos` : celles
    que le bot suivait ce jour-là, `followed` : toutes les cryptos suivies."""
    out: Set[str] = set()
    for section in opened(choice):
        row = choice["sections"][section]
        every = studied(section, cryptos) if row["mode"] == AUTO else tradable(section, followed or cryptos)
        out.update(key_of(section, c) for c in every if row["mode"] != MANUAL or c in row["codes"])
    return out


def trials(history: Sequence[Choice], since: str) -> List[Dict[str, Any]]:
    """Les essais successifs, du plus ancien au plus récent : un nouveau s'ouvre
    quand les sections ouvertes ou le capital changent. Chacun : {start, end
    (dernier jour compté ; None : en cours), capital, sections, choices}. Avant
    votre premier choix, le choix de départ vaut depuis `since`, premier jour du
    suivi. Tout fermé : pas d'essai."""
    rows = list(history)
    if since and (not rows or rows[0]["day"] > since):
        rows.insert(0, default(since))
    out: List[Dict[str, Any]] = []
    for row in rows:
        same = out and (out[-1]["capital"], out[-1]["sections"]) == (row["capital"], opened(row))
        if same:
            out[-1]["choices"].append(row)
            continue
        if out:                                      # l'ancien s'arrête la veille : aucun jour compté deux fois
            out[-1]["end"] = (date.fromisoformat(row["day"]) - timedelta(days=1)).isoformat()
        out.append({"start": row["day"], "end": None, "capital": row["capital"], "sections": opened(row),
                    "choices": [row]})
    return [t for t in out if t["sections"]]
