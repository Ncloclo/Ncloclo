"""
Le catalogue : toutes les valeurs suivies, au même titre (docs/VALEURS.md).

Cryptos, devises, matières premières, indices, actions et obligations ont les
mêmes informations, sans exception : dernier cours et son jour, variations (une
séance, 7 jours, 30 jours, un an), tendance (au-dessus ou au-dessous de sa
moyenne de 150 séances), distance au plus haut de 30 séances que la règle
attend, agitation d'une séance ; et, venus du tableau de capital_minimum.py : le
signal de la règle, l'accès, le stop et la somme minimale.

Le suivi quotidien (sections_suivi.py) remplit ce catalogue ; la page « Toutes
les valeurs », le tableau de bord, Rachelle et la commande `valeurs` le lisent
(valeurs.py). Information seulement : aucune décision du bot n'en dépend.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from . import acces, brvm
from . import capital_minimum as cm
from . import marches_elargis as me
from . import multi_actifs as ma
from . import trend_strategy as ts

P = ts.TrendParams()
CALM_DAYS = 30                       # séances de l'agitation moyenne
NEAR_PCT = 3.0                       # « proche de l'achat » : à moins de 3 % de la cassure
_PLACES = {"PA": "€", "DE": "€", "MI": "€", "MC": "€", "AS": "€", "SW": "CHF", "HK": "HKD", "T": "JPY", "KS": "KRW",
           "NS": "INR", "JO": "cents ZAR", "VN": "VND", "CL": "COP"}     # monnaie de cotation, par place (Yahoo)
_UNIT_IN_NAME = re.compile(r" \((?:once|tonne|gallon), \$\)$|, (?:en )?(?:\$ CA|\$|€)(?=\)$)")


def label(code: str) -> str:
    """Le nom d'une valeur sans son unité, dite à part (`unit_of`) : « Or »,
    « Fonds MSCI Koweït (KWT) »."""
    return _UNIT_IN_NAME.sub("", ma.NAME[code])


def unit_of(code: str) -> str:
    """Ce que compte un cours : « $ l'once », « cents le boisseau », « points »,
    « SEK » (pour un dollar), « € »…"""
    section, name = acces.section_of(code), ma.NAME.get(code, "")
    if section == acces.CRYPTO:
        return "USDT"
    if section == "forex" and code != "dxy":
        return name.split(" (")[0].rpartition("/")[2]
    if code in me.PRICED:
        return me.PRICED[code]
    if section == "forex" or (section == "indices" and not name.startswith("Fonds")):
        return "points"
    symbol = ma.SYMBOL.get(code, "")
    return _PLACES.get(symbol.rpartition(".")[2], "$") if "." in symbol else "$"


def pegged(code: str) -> bool:
    """Une devise à parité fixe, ou tenue par sa banque centrale : pas de tendance à suivre."""
    return code.startswith("fx_") and code[3:].upper() in me.PEGGED


def facts(close: pd.Series) -> Dict[str, Any]:
    """Où en est une valeur à sa dernière séance, d'après ses seules clôtures
    (une par séance réelle) ; None quand l'historique est trop court."""
    s = close.dropna()
    keys = ("day", "d1", "d7", "d30", "d365", "gap", "high", "m90", "calm", "trend")
    if s.empty:
        return dict.fromkeys(keys)
    last, day = float(s.iloc[-1]), s.index[-1]

    def change(before: float) -> float:
        return (last / before - 1) * 100

    def since(days: int) -> Optional[float]:
        k = int(s.index.searchsorted(day - pd.Timedelta(days=days), side="right")) - 1
        return change(float(s.iloc[k])) if k >= 0 else None
    gap = change(float(s.iloc[-P.regime_sma:].mean())) if len(s) >= P.regime_sma else None
    return {"day": day.date().isoformat(), "d1": change(float(s.iloc[-2])) if len(s) > 1 else None,
            "d7": since(7), "d30": since(30), "d365": since(365), "gap": gap,
            "high": change(float(s.iloc[-P.breakout_n - 1:-1].max())) if len(s) > P.breakout_n else None,
            "m90": change(float(s.iloc[-1 - P.mom_n])) if len(s) > P.mom_n else None,
            "calm": float(s.iloc[-CALM_DAYS - 1:].pct_change().abs().mean() * 100) if len(s) > CALM_DAYS else None,
            "trend": None if gap is None else gap > 0}


_PERCENTS = frozenset({"d1", "d7", "d30", "d365", "gap", "high", "m90", "calm", "stop_pct", "share_pct", "fees_pct"})


def _short(key: str, v: Any) -> Any:
    """Deux décimales pour un pourcentage, six chiffres significatifs pour le
    reste : assez pour l'affichage, et un carnet léger."""
    if not isinstance(v, float) or not math.isfinite(v):
        return v
    return round(v, 2) if key in _PERCENTS else float(f"{v:.6g}")


def complete(table: Sequence[Dict[str, Any]], crypto: pd.DataFrame, volume: pd.DataFrame, others: pd.DataFrame,
             names: Mapping[str, str]) -> List[Dict[str, Any]]:
    """Chaque ligne du tableau (capital_minimum.rows) avec ses informations de
    marché. `names` : {crypto : nom complet}. Les marchés sont lus jusqu'au
    dernier jour des cryptos, celui du tableau : la séance d'aujourd'hui, encore
    ouverte, ne compte pas. Leurs jours de fermeture non plus, comme pour la
    règle (multi_actifs.sessions)."""
    out, others = [], others.loc[:crypto.index[-1]]
    for r in table:
        code, coin = r["code"], r["section"] == acces.CRYPTO
        traded = volume[code].dropna() if coin and code in volume else pd.Series(dtype=float)
        row = {**r, "full": names.get(code, r["name"]) if coin else label(code), "unit": unit_of(r["key"]),
               "pegged": not coin and pegged(code), **facts(crypto[code] if coin else ma.sessions(others[code])),
               "volume": float(traded.iloc[-30:].mean()) if len(traded) else None}
        out.append({k: _short(k, v) for k, v in row.items()})
    return out


_REGIONAL = {"Cote D'Ivoire": "Côte d'Ivoire", "Cote D’Ivoire": "Côte d'Ivoire", "Senegal": "Sénégal", "Benin": "Bénin"}


def regional(book: Any, cache: str) -> List[Dict[str, Any]]:
    """Les actions de la BRVM (brvm.py ; `cache` : leurs séances gardées), avec
    les informations de toutes les valeurs. La règle ne s'y applique pas encore :
    le bot construit leur historique séance après séance, depuis le 24/11/2026."""
    out = []
    for s in (book.get("stocks") if isinstance(book, dict) else None) or []:
        code, name = str(s["symbol"]).lower(), str(s["name"])
        for plain_, accented in _REGIONAL.items():
            name = name.replace(plain_, accented)
        known = facts(brvm.history(cache, code))
        row = {"key": f"brvm_{code}", "code": f"brvm_{code}", "section": "stocks", "name": name, "full": name, "unit": "FCFA",
               "pegged": False, "kind": "", "symbol": s["symbol"], "state": cm.LOCAL, **known,
               "close": s["close"], "day": known["day"] or book.get("session"), "d1": s["change"], "volume": None, "up": False,
               "signal": False, "stop_pct": None, "fees_pct": None, "need": None, "rough": None}
        out.append({k: _short(k, v) for k, v in row.items()})
    return out


def buying(r: Mapping[str, Any]) -> str:
    """Ce que la règle ferait d'une valeur : « signal » (achat possible
    aujourd'hui), « sans_acces » (elle l'achèterait, mais on ne peut pas),
    « proche » de la cassure, « attendre » (tendance en hausse), « baisse »,
    « regime » (cryptos, tant que le bitcoin est sous sa moyenne), « fixe »
    (parité) ; vide : historique trop court."""
    if r["pegged"]:
        return "fixe"
    if r["signal"]:
        return "sans_acces" if r["state"] else "signal"
    if r["trend"] is None:
        return ""
    if r["section"] == acces.CRYPTO and not r["up"]:
        return "regime"
    ready = r["trend"] and (r["m90"] or 0) > 0 and r["high"] is not None and r["high"] > -NEAR_PCT
    return "proche" if ready else "attendre" if r["trend"] else "baisse"


def _mover(r: Optional[Mapping[str, Any]], field: str) -> Optional[Dict[str, Any]]:
    return None if r is None else {"key": r["key"], "code": r["code"], "name": r["name"], "pct": r[field]}


def overview(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Les six sections résumées de la même façon : combien de valeurs suivies
    et en hausse, les signaux du jour, la plus proche d'un achat, la plus forte
    hausse et la plus forte baisse de la séance."""
    out = []
    for section, name in acces.SECTIONS:
        mine = [r for r in rows if r["section"] == section]
        moving = sorted((r for r in mine if r["d1"] is not None and not r["pegged"] and not r["state"]), key=lambda r: r["d1"])
        near = sorted((r for r in mine if buying(r) == "proche" and not r["state"]), key=lambda r: -r["high"])
        signals = [r for r in mine if buying(r) == "signal"]
        out.append({
            "id": section, "name": name, "followed": len(mine), "usable": sum(r["need"] is not None for r in mine),
            "rising": sum(r["trend"] is True and not r["pegged"] for r in mine),
            "falling": sum(r["trend"] is False and not r["pegged"] for r in mine),
            "open": any(r["up"] for r in mine), "signals": [_mover(r, "high") for r in signals], "near_count": len(near),
            "near": _mover(near[0], "high") if near else None,
            "best": _mover(moving[-1], "d1") if moving and moving[-1]["d1"] > 0 else None,
            "worst": _mover(moving[0], "d1") if moving and moving[0]["d1"] < 0 else None,
            "day": max((r["day"] for r in mine if r["day"]), default=None)})
    return out


def missing(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """Les valeurs de la liste dont aucun cours n'a encore été lu."""
    read = {r["code"] for r in rows if r["section"] != acces.CRYPTO}
    return [ma.NAME[c] for c in acces.codes() if c not in read]


# Ce que la page reçoit de chaque ligne (le reste du tableau : page « Sections »).
SHOWN: Tuple[str, ...] = ("key", "code", "section", "name", "full", "unit", "pegged", "kind", "symbol", "state", "close",
                          "day", "d1", "d7", "d30", "d365", "gap", "high", "m90", "calm", "trend", "volume", "up",
                          "signal", "stop_pct", "fees_pct", "need", "rough")


def view(book: Any, live: Optional[Mapping[str, Tuple[float, Optional[float]]]] = None,
         more: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    """La page « Toutes les valeurs » et les six cartes du tableau de bord.
    `live` : {crypto : (cours du moment, variation sur 24 heures)} ; `more` : les
    actions de la BRVM (`regional`)."""
    book = book if isinstance(book, dict) else {}
    table = [r for r in book.get("table") or [] if "full" in r]           # carnet d'avant le catalogue : à relire
    table += more if table else []
    rows = []
    for r in table:
        row = dict({k: r[k] for k in SHOWN}, buying=buying(r), live=False)
        if live and r["section"] == acces.CRYPTO and r["code"] in live:
            price, change = live[r["code"]]
            row.update(close=price, d1=change if change is not None else r["d1"], live=True)
        rows.append(row)
    return {"day": book.get("day"), "error": book.get("error") or "", "rows": rows, "sections": overview(table),
            "missing": missing(table) if table else [], "trial": book.get("trial")}
