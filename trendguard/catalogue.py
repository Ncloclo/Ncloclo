"""
Le catalogue : toutes les valeurs suivies, au même titre (docs/VALEURS.md).

Cryptos, devises, matières premières, indices, actions et obligations ont les
mêmes informations, sans exception : dernier cours et son jour, variations (une
séance, 7 jours, 30 jours, un an), tendance (au-dessus ou au-dessous de sa
moyenne de 150 séances), distance au plus haut de 30 séances que la règle
attend, agitation d'une séance ; et, venus du tableau de capital_minimum.py : le
signal de la règle, l'accès, le stop et la somme minimale. Pour une valeur
proche d'un achat, ou tenue par le portefeuille fictif : la chance que sa
prochaine clôture décide, d'après son agitation (anticipation.py).

Le suivi quotidien (sections_suivi.py) remplit ce catalogue ; la page « Toutes
les valeurs », le tableau de bord, Rachelle et la commande `valeurs` le lisent
(valeurs.py). Information seulement : aucune décision du bot n'en dépend.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

from . import acces, anticipation, brvm, valeurs_noms
from . import capital_minimum as cm
from . import marches_elargis as me
from . import multi_actifs as ma
from . import trend_strategy as ts

P = ts.TrendParams()
CALM_DAYS = 30                       # séances de l'agitation moyenne
NEAR_PCT = 3.0                       # « proche de l'achat » : à moins de 3 % de la cassure
NEAR_SHOWN = 3                       # valeurs proches d'un achat dites pour une section
_PLACES = {"PA": "€", "DE": "€", "MI": "€", "MC": "€", "AS": "€", "SW": "CHF", "HK": "HKD", "T": "JPY", "KS": "KRW",
           "NS": "INR", "JO": "cents ZAR", "VN": "VND", "CL": "COP"}     # monnaie de cotation, par place (Yahoo)
_UNIT_IN_NAME = re.compile(r" \((?:once|tonne|gallon), \$\)$|, (?:en )?(?:\$ CA|\$|€)(?=\)$)")


def label(code: str) -> str:
    """Le nom d'une valeur sans son unité, dite à part (`unit_of`) : « Or »,
    « Fonds MSCI Koweït (KWT) », « EUR/USD (euro) », « CAC 40 (France) »."""
    precise = valeurs_noms.PRECISE.get(code)
    return f"{ma.NAME[code]} ({precise})" if precise else _UNIT_IN_NAME.sub("", ma.NAME[code])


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
    « proche » de la cassure (et achetable), « attendre » (tendance en hausse),
    « baisse », « regime » (cryptos, tant que le bitcoin est sous sa moyenne),
    « fixe » (parité) ; vide : historique trop court."""
    if r["pegged"]:
        return "fixe"
    if r["signal"]:
        return "sans_acces" if r["state"] else "signal"
    if r["trend"] is None:
        return ""
    if r["section"] == acces.CRYPTO and not r["up"]:
        return "regime"
    ready = r["trend"] and not r["state"] and (r["m90"] or 0) > 0 and r["high"] is not None and r["high"] > -NEAR_PCT
    return "proche" if ready else "attendre" if r["trend"] else "baisse"


def names(r: Mapping[str, Any]) -> Dict[str, str]:
    """Le nom court d'une valeur, en français et en anglais : « SHIB », « Or »,
    « USD/SEK »."""
    if r["section"] == acces.CRYPTO:
        return {"name": r["name"], "en": r["name"]}
    full = str(r.get("full") or r["name"])
    return {"name": full.split(" (")[0], "en": valeurs_noms.ENGLISH.get(r["code"], full).split(" (")[0]}


def chance(calm: Optional[float], needed: float) -> Optional[float]:
    """La chance que la prochaine clôture monte d'au moins `needed` % : loi
    normale, d'après l'agitation habituelle d'une séance. Un ordre de grandeur,
    pas une prévision."""
    if not calm:
        return None
    return round(1 - anticipation.prob_below(0.0, needed, anticipation.sigma_to_close(calm, 24)), 3)


def _brief(r: Optional[Mapping[str, Any]], field: str) -> Optional[Dict[str, Any]]:
    return None if r is None else {"key": r["key"], "code": r["code"], **names(r), "pct": r[field]}


def marks(r: Mapping[str, Any]) -> Dict[str, Optional[float]]:
    """Les deux cours que la règle regarde, d'après la dernière clôture : celui
    qu'une clôture doit dépasser pour un achat (plus haut de 30 séances), et le
    stop qu'aurait un achat du jour."""
    level = r["close"] / (1 + r["high"] / 100) if r["close"] and r["high"] is not None else None
    stop = r["close"] * (1 - r["stop_pct"] / 100) if r["close"] and r["stop_pct"] else None
    return {k: None if v is None else float(f"{v:.6g}") for k, v in (("level", level), ("stop", stop))}


def spoken(trial: Any, rows: Sequence[Mapping[str, Any]]) -> Any:
    """Le portefeuille fictif, chaque position et chaque trade clos avec le nom
    court de sa valeur, en français et en anglais (`names`)."""
    if not isinstance(trial, dict):
        return trial
    known = {r["key"]: names(r) for r in rows}
    return dict(trial, **{kind: [dict(p, **known.get(p["key"], {"en": p["name"]})) for p in trial.get(kind) or []]
                          for kind in ("positions", "closed")})


def _gate(r: Mapping[str, Any]) -> Dict[str, Any]:
    """Une valeur proche d'un achat : le cours que sa clôture doit dépasser, ce
    qui lui manque en %, et la chance d'y arriver à la prochaine séance."""
    level = marks(r)["level"] or r["close"]
    missing = (level / r["close"] - 1) * 100
    return dict(_brief(r, "high") or {}, level=level, missing=round(missing, 2), chance=chance(r["calm"], missing))


def at_stake(positions: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Les positions du portefeuille fictif, de la plus proche de son stop à la
    plus éloignée : ce qu'il lui reste en %, et la chance que la prochaine
    clôture passe dessous (la règle vendrait)."""
    known, out = {r["key"]: r for r in rows}, []
    for p in positions:
        r, left = known.get(p["key"], {}), (p["stop"] / p["price"] - 1) * 100
        risen = chance(r.get("calm"), left)
        out.append({"key": p["key"], "code": p["code"], "section": p["section"], "stop": p["stop"], "left": round(left, 2),
                    **(names(r) if r else {"name": p["name"], "en": p["name"]}),
                    "locked": round((p["stop"] / p["entry"] - 1) * 100, 2), "chance": None if risen is None else round(1 - risen, 3)})
    return sorted(out, key=lambda p: -p["left"])


def _usual_day(rows: Sequence[Mapping[str, Any]]) -> Optional[str]:
    """Le jour de clôture de la plupart de ces valeurs ; le plus récent à égalité
    (la BRVM ferme avant New York : un jour d'avance sur les autres actions)."""
    days = Counter(r["day"] for r in rows if r["day"])
    return max(days, key=lambda d: (days[d], d), default=None)


def overview(rows: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """Les six sections résumées de la même façon : combien de valeurs suivies
    et en hausse, les signaux du jour, les plus proches d'un achat, la plus
    forte hausse et la plus forte baisse de la séance, la somme minimale."""
    out = []
    for section, name in acces.SECTIONS:
        mine = [r for r in rows if r["section"] == section]
        moving = sorted((r for r in mine if r["d1"] is not None and not r["pegged"] and not r["state"]), key=lambda r: r["d1"])
        near = sorted((r for r in mine if buying(r) == "proche"), key=lambda r: -r["high"])
        signals = [r for r in mine if buying(r) == "signal"]
        buyable = [r["need"] for r in mine if r["need"] is not None]
        out.append({
            "id": section, "name": name, "followed": len(mine), "usable": len(buyable), "least": min(buyable, default=None),
            "rising": sum(r["trend"] is True and not r["pegged"] for r in mine),
            "falling": sum(r["trend"] is False and not r["pegged"] for r in mine),
            "open": any(r["up"] for r in mine), "signals": [_brief(r, "high") for r in signals], "near_count": len(near),
            "near": [_gate(r) for r in near[:NEAR_SHOWN]],
            "best": _brief(moving[-1], "d1") if moving and moving[-1]["d1"] > 0 else None,
            "worst": _brief(moving[0], "d1") if moving and moving[0]["d1"] < 0 else None,
            "day": _usual_day(mine)})
    return out


def missing(rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """Les valeurs de la liste dont aucun cours n'a encore été lu."""
    read = {r["code"] for r in rows if r["section"] != acces.CRYPTO}
    return [ma.NAME[c] for c in acces.codes() if c not in read]


# Ce que la page reçoit de chaque ligne (le reste du tableau : page « Sections »).
SHOWN: Tuple[str, ...] = ("key", "code", "section", "name", "full", "unit", "pegged", "kind", "symbol", "state", "close",
                          "day", "d1", "d7", "d30", "d365", "gap", "high", "m90", "calm", "trend", "volume", "up",
                          "signal", "stop_pct", "fees_pct", "need", "rough")


def known_first(rows: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Les plus connues d'abord, section par section : les cryptos les plus
    échangées, puis les autres marchés dans l'ordre de la liste du bot (ceux de
    l'étude en tête), les actions de la BRVM à la fin."""
    sections, place = list(acces.SECTION_NAME), {c: i for i, c in enumerate(acces.codes())}
    return sorted(rows, key=lambda r: (sections.index(r["section"]), -(r["volume"] or 0.0), place.get(r["code"], len(place))))


def view(book: Any, live: Optional[Mapping[str, Tuple[float, Optional[float]]]] = None,
         more: Sequence[Dict[str, Any]] = ()) -> Dict[str, Any]:
    """La page « Toutes les valeurs » et les six cartes du tableau de bord.
    `live` : {crypto : (cours du moment, variation sur 24 heures)} ; `more` : les
    actions de la BRVM (`regional`)."""
    book = book if isinstance(book, dict) else {}
    table = [r for r in book.get("table") or [] if "full" in r]           # carnet d'avant le catalogue : à relire
    table += more if table else []
    rows = []
    for r in known_first(table):
        english = valeurs_noms.ENGLISH.get(r["code"], r["full"]) if r["section"] != acces.CRYPTO else r["full"]
        row = dict({k: r[k] for k in SHOWN}, **marks(r), en=english, buying=buying(r), live=False)
        if live and r["section"] == acces.CRYPTO and r["code"] in live:
            price, change = live[r["code"]]
            row.update(close=price, d1=change if change is not None else r["d1"], live=True)
        rows.append(row)
    return {"day": book.get("day") if table else None, "error": book.get("error") or "", "rows": rows, "sections": overview(table),
            "missing": missing(table) if table else [], "trial": spoken(book.get("trial"), table),
            "stake": at_stake((book.get("trial") or {}).get("positions") or [], table)}
