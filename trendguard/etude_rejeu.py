"""Tester (docs/ETUDE.md) : une stratégie en briques, rejouée sur les données du
bot, puis jugée.

- le traducteur : les briques deviennent des conditions d'achat et de vente ;
  rien d'autre que la liste fermée n'est évalué ni exécuté ;
- le testeur : la stratégie est rejouée sur les cryptos du bot, en journalier,
  avec ses frais, sa taille de position et ses plafonds ; telle quelle et avec
  le régime du bot ; sur 2018-2022, depuis 2023 et la période jamais vue ;
  face à TrendGuard et à BTC conservé ;
- le juge : règle fixée d'avance, celle des études du bot : « à étudier »
  seulement si elle bat TrendGuard (Calmar) sur 2018-2022 ET depuis 2023,
  encore avec des frais doublés, avec assez de trades. Ses alertes
  (etude_alertes.py) sont à côté du verdict, sans le changer.
"""

from __future__ import annotations

import dataclasses
import math
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

import v29

from . import strategy_lab as lab
from . import trend_strategy as ts
from .etude_briques import BRICKS, DECIMAL_PARAMS, EXCLUSIVE, INITIAL_STOPS, checked, label
from .texte import fr, jour

MAX_ENTRIES = 4                      # conditions d'achat testées ensemble, au plus
MIN_TRADES = 30                      # trades par période pour juger
VERSIONS = (("telle_quelle", "telle quelle"), ("avec_regime", "avec le régime du bot"))


# ══════════════════════════════════════════════════════════════════════
# Le traducteur : la stratégie, en briques
# ══════════════════════════════════════════════════════════════════════

def build_spec(elements: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[Dict[str, str]]]:
    """La stratégie testée : une brique par genre (la plus précise, puis la
    plus répétée, puis la première), une par groupe exclusif, quatre
    conditions d'achat au plus. À un achat sans stop dit, celui du bot (3 ×
    la volatilité) est ajouté : la taille d'une position se calcule jusqu'au
    stop. `reglages` : les règles que la source dit avec plusieurs nombres."""
    def weight(e: Dict[str, Any]) -> Tuple[int, int]:
        return sum(e["dit"].values()), int(e.get("fois") or 1)
    best: Dict[str, Dict[str, Any]] = {}
    dropped: List[Dict[str, str]] = []
    several: Dict[str, List[str]] = {}
    for el in elements:
        if any(el["dit"].values()):
            several.setdefault(el["type"], []).append(label(el))
        old = best.get(el["type"])
        if old is None:
            best[el["type"]] = el
            continue
        win, lose = (el, old) if weight(el) > weight(old) else (old, el)
        best[el["type"]] = win
        dropped.append({"regle": label(lose), "raison": f"autre réglage de « {label(win)} », retenue "
                                                        "(la plus précise, puis la plus répétée, puis la première dite)"})
    keep = sorted(best.values(), key=lambda e: (e["ligne"], e["pos"]))
    for group in EXCLUSIVE:
        mine = [e for e in keep if e["type"] in group]
        for e in mine[1:]:
            keep.remove(e)
            dropped.append({"regle": label(e), "raison": f"même genre que « {label(mine[0])} », dite avant : une "
                                                         "seule règle de ce genre est testée, la première dite"})
    entries = [e for e in keep if BRICKS[e["type"]].role == "entree"]
    for e in entries[MAX_ENTRIES:]:
        keep.remove(e)
        dropped.append({"regle": label(e), "raison": f"plus de {MAX_ENTRIES} conditions d'achat : seules les "
                                                     f"{MAX_ENTRIES} premières dites sont testées ensemble"})
    # Le stop initial d'abord : il fixe la taille de la position.
    exits = sorted((e for e in keep if BRICKS[e["type"]].role == "sortie"), key=lambda e: e["type"] not in INITIAL_STOPS)
    added = bool(entries) and not any(e["type"] in INITIAL_STOPS for e in exits)
    if added:
        vals, ok = checked("stop_volatilite", {}, {})
        exits.insert(0, {"type": "stop_volatilite", "params": vals, "dit": ok, "preuve": "", "ligne": -1, "pos": 0,
                         "par": "bot", "note": "ajouté : aucun stop de la source n'est testable (celui du bot)", "moment": None})
    spec = {"entree": [e for e in keep if BRICKS[e["type"]].role == "entree"], "sortie": exits, "stop_ajoute": added,
            "reglages": [x for x in several.values() if len(x) > 1]}
    for e in spec["entree"] + spec["sortie"]:
        e["texte"] = label(e)
    return spec, dropped


# ══════════════════════════════════════════════════════════════════════
# Le testeur : la stratégie rejouée sur les données du bot
# ══════════════════════════════════════════════════════════════════════

def needs(spec: Dict[str, Any]) -> List[str]:
    """Les indicateurs à calculer pour cette stratégie."""
    out = []
    for e in spec["entree"] + spec["sortie"]:
        t, q = e["type"], {k: int(v) for k, v in e["params"].items() if k not in DECIMAL_PARAMS}
        if t == "cassure":
            out.append(f"hi{q['jours']}")
        elif t in ("moyenne_au_dessus", "sous_moyenne", "retour_moyenne"):
            out.append(f"sma{q['jours']}")
        elif t in ("croisement_moyennes", "croisement_inverse"):
            out += [f"sma{q['courte']}", f"sma{q['longue']}"]
        elif t in ("rsi_sous", "rsi_au_dessus", "rsi_sortie"):
            out.append(f"rsi{q['jours']}")
        elif t in ("bollinger_haute", "bollinger_basse"):
            out += [f"sma{q['jours']}", f"sd{q['jours']}"]
        elif t in ("macd_haussier", "macd_baissier"):
            out += [f"macd{q['rapide']}_{q['lente']}", f"macds{q['rapide']}_{q['lente']}_{q['signal']}"]
        elif t == "momentum_positif":
            out.append(f"ret{q['jours']}")
        elif t == "volume_fort":
            out.append(f"volx{q['jours']}")
        elif t == "canal_bas":
            out.append(f"lo{q['jours']}")
    return sorted(set(out))


def column(c: pd.Series, name: str, volume_usd: Optional[pd.Series] = None) -> pd.Series:
    """Un indicateur causal (connu à la clôture du jour) d'après son nom. Le
    volume, noté en dollars dans les données du bot, est compté en unités de
    la crypto, comme sur un graphique ; sans volume connu, rien."""
    m = re.fullmatch(r"([a-z]+?)(\d+)(?:_(\d+))?(?:_(\d+))?", name)
    if m is None:
        raise ValueError(name)
    kind, a = m.group(1), int(m.group(2))
    prev = c.shift(1)
    if kind == "hi":
        return prev.rolling(a, min_periods=a).max()
    if kind == "lo":
        return prev.rolling(a, min_periods=a).min()
    if kind == "sma":
        return c.rolling(a, min_periods=a).mean()
    if kind == "sd":
        return c.rolling(a, min_periods=a).std()
    if kind == "rsi":
        return lab.rsi(c, a)
    if kind == "ret":
        return c / c.shift(a) - 1
    if kind == "volx":
        v = (volume_usd.reindex(c.index) if volume_usd is not None else c * np.nan).astype(float) / c
        return v / v.rolling(a, min_periods=a).mean()
    b = int(m.group(3))
    line = c.ewm(span=a, adjust=False, min_periods=a).mean() - c.ewm(span=b, adjust=False, min_periods=b).mean()
    if kind == "macd":
        return line
    g = int(m.group(4))
    return line.ewm(span=g, adjust=False, min_periods=g).mean()


def features(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams,
             spec: Dict[str, Any]) -> Dict[str, Dict[str, np.ndarray]]:
    """Indicateurs du bot (volatilité, momentum, liquidité) et ceux de la stratégie."""
    want = needs(spec)
    out = {}
    for a in close.columns:
        f = ts.asset_features(close[a], p, volume[a] if a in volume.columns else None)
        c = close[a].astype(float)
        for name in want:
            f[name] = column(c, name, volume[a] if a in volume.columns else None)
        out[a] = {k: f[k].values for k in f.columns}
    return out


def _ok(*xs: Any) -> bool:
    return ts._finite(*xs)


def condition(e: Dict[str, Any], s: Dict[str, Any]) -> bool:
    """La condition d'achat `e` est-elle vraie à la clôture du jour (`s` : les
    indicateurs de la crypto ce jour-là) ? Un indicateur inconnu (historique
    trop court) ne la rend jamais vraie."""
    t, q, c = e["type"], e["params"], s["close"]
    k = {n: int(v) for n, v in q.items() if n not in DECIMAL_PARAMS}
    if t == "cassure":
        v = s[f"hi{k['jours']}"]
        return _ok(v) and c > v
    if t == "moyenne_au_dessus":
        v = s[f"sma{k['jours']}"]
        return _ok(v) and c > v
    if t == "croisement_moyennes":
        a, b = s[f"sma{k['courte']}"], s[f"sma{k['longue']}"]
        return _ok(a, b) and a > b
    if t in ("rsi_sous", "rsi_au_dessus"):
        v = s[f"rsi{k['jours']}"]
        return _ok(v) and (v < q["seuil"] if t == "rsi_sous" else v > q["seuil"])
    if t in ("bollinger_haute", "bollinger_basse"):
        m, sd = s[f"sma{k['jours']}"], s[f"sd{k['jours']}"]
        if not _ok(m, sd):
            return False
        return c > m + q["ecarts"] * sd if t == "bollinger_haute" else c < m - q["ecarts"] * sd
    if t == "macd_haussier":
        line, sig = s[f"macd{k['rapide']}_{k['lente']}"], s[f"macds{k['rapide']}_{k['lente']}_{k['signal']}"]
        return _ok(line, sig) and line > sig
    if t == "momentum_positif":
        v = s[f"ret{k['jours']}"]
        return _ok(v) and v > 0
    if t == "volume_fort":
        v = s[f"volx{k['jours']}"]
        return _ok(v) and v > q["fois"]
    raise KeyError(t)


def exit_reason(e: Dict[str, Any], h: Dict[str, Any], s: Dict[str, Any], i: int) -> Optional[str]:
    """La raison de vendre la position `h` à la clôture du jour `i`, selon la
    règle de vente `e` ; None : rien à vendre. Les stops initiaux et suiveurs
    sont tenus par la boucle du rejeu (translate)."""
    t, q, c = e["type"], e["params"], s["close"]
    k = {n: int(v) for n, v in q.items() if n not in DECIMAL_PARAMS}
    if t == "objectif_r":
        unit = h["risk"] / h["qty"] if h["qty"] else 0.0
        return "OBJECTIF" if unit > 0 and c >= h["entry"] + q["multiple"] * unit else None
    if t == "objectif_pourcentage":
        return "OBJECTIF" if c >= h["entry"] * (1 + q["pourcent"] / 100) else None
    if t in ("sous_moyenne", "retour_moyenne"):
        v = s[f"sma{k['jours']}"]
        if not _ok(v):
            return None
        if t == "sous_moyenne":
            return "MOYENNE" if c < v else None
        return "RETOUR" if c > v and i > h["i0"] else None
    if t == "canal_bas":
        v = s[f"lo{k['jours']}"]
        return "CANAL" if _ok(v) and c < v else None
    if t == "croisement_inverse":
        a, b = s[f"sma{k['courte']}"], s[f"sma{k['longue']}"]
        return "CROISEMENT" if _ok(a, b) and a < b else None
    if t == "rsi_sortie":
        v = s[f"rsi{k['jours']}"]
        return "RSI" if _ok(v) and v > q["seuil"] else None
    if t == "macd_baissier":
        line, sig = s[f"macd{k['rapide']}_{k['lente']}"], s[f"macds{k['rapide']}_{k['lente']}_{k['signal']}"]
        return "MACD" if _ok(line, sig) and line < sig else None
    if t == "duree":
        return "DURÉE" if i - h["i0"] >= k["jours"] else None
    return None


def translate(spec: Dict[str, Any], p: ts.TrendParams) -> Tuple[Callable, Callable, Optional[Callable], ts.TrendParams]:
    """Le traducteur : (achat, vente, stop initial, paramètres) pour le
    simulateur du laboratoire. Rien n'est évalué ni exécuté d'autre que les
    briques de la liste fermée."""
    stop = next(e for e in spec["sortie"] if e["type"] in INITIAL_STOPS)
    levels: Optional[Callable] = None
    pct = float(stop["params"].get("pourcent", 0.0)) / 100

    def pct_levels(close: float, vol: float, pp: ts.TrendParams) -> Tuple[float, float, float]:
        entry, stop_px = close * (1 + pp.slippage), close * (1 - pct)
        return entry, stop_px, entry * (1 + pp.fee) - stop_px * (1 - pp.fee - pp.slippage)
    if stop["type"] == "stop_volatilite":
        p = dataclasses.replace(p, init_stop_atr=float(stop["params"]["multiple"]))
    else:
        levels = pct_levels
    entries = spec["entree"]
    exits = [e for e in spec["sortie"] if e["type"] not in INITIAL_STOPS]

    def entry_fn(s: Dict[str, Any], ctx: Dict[str, Any]) -> bool:
        return lab.eligible(s, p) and all(condition(e, s) for e in entries)

    def exit_fn(h: Dict[str, Any], s: Dict[str, Any], ctx: Dict[str, Any]) -> Optional[str]:
        c = s["close"]
        if c <= h["stop"]:
            return "STOP"
        h["high"] = max(h["high"], c)
        for e in exits:
            why = exit_reason(e, h, s, ctx["i"])
            if why:
                return why
        for e in exits:                     # stop suiveur : relevé pour le lendemain
            if e["type"] == "suiveur_volatilite" and _ok(s["vol"]):
                h["stop"] = max(h["stop"], h["high"] - e["params"]["multiple"] * s["vol"])
            elif e["type"] == "suiveur_pourcentage":
                h["stop"] = max(h["stop"], h["high"] * (1 - e["params"]["pourcent"] / 100))
        return None
    return entry_fn, exit_fn, levels, p


@dataclasses.dataclass
class Market:
    """Les données du bot et ses repères, calculés une fois."""
    close: pd.DataFrame
    volume: pd.DataFrame
    p: ts.TrendParams
    regime: np.ndarray
    periods: List[Tuple[str, str, str]]          # (nom, début, fin)
    reference: Dict[str, Dict[str, Dict[str, Any]]]


def stressed(p: ts.TrendParams) -> ts.TrendParams:
    """Les mêmes paramètres, frais et glissement doublés."""
    return dataclasses.replace(p, fee=2 * p.fee, slippage=2 * p.slippage)


def summary(m: Dict[str, Any], start: str, end: str) -> Dict[str, Any]:
    """Les mesures d'une période (nombres finis seulement : JSON strict).
    Sur moins d'un an, le rendement se lit en total (sur_un_an faux) : un
    rythme annuel, et le Calmar qui en dépend, seraient extrapolés."""
    keys = (("cagr", "cagr_pct"), ("baisse_max", "max_dd_pct"), ("calmar", "calmar"), ("trades", "trades"),
            ("total", "total_return_pct"), ("gagnants", "win_rate_pct"), ("esperance_r", "expectancy_r"))
    out: Dict[str, Any] = {}
    for k, src in keys:
        v = m.get(src)
        out[k] = v if isinstance(v, (int, float)) and math.isfinite(v) else None
    out["sur_un_an"] = bool((pd.Timestamp(end) - pd.Timestamp(start)).days >= 365)
    return out


def prepare(close: pd.DataFrame, volume: pd.DataFrame, p: Optional[ts.TrendParams] = None) -> Market:
    """Périodes des études du bot, régime de BTC, et les repères : TrendGuard
    (frais normaux et doublés) et BTC conservé, sur chaque période."""
    p = p or ts.TrendParams()
    volume = volume.reindex(close.index)
    end = close.index[-1].strftime("%Y-%m-%d")
    periods = [("2018-2022", ts.IS_PERIOD[0], ts.IS_PERIOD[1]), ("depuis 2023", ts.VERIFY_START, end)]
    if end > ts.UNSEEN_START:
        periods.append(("jamais vue", ts.UNSEEN_START, end))
    pre = ts.precompute(close, volume, p)
    ref: Dict[str, Dict[str, Dict[str, Any]]] = {"trendguard": {}, "trendguard_frais_doubles": {}, "btc": {}}
    for name, a, b in periods:
        ref["trendguard"][name] = summary(ts.backtest(close, volume, p, a, b, pre=pre).metrics, a, b)
        ref["btc"][name] = dict(summary(ts.buy_and_hold(close, ["btc"], a, b), a, b), trades=None)
    for name, a, b in periods[:2]:
        ref["trendguard_frais_doubles"][name] = summary(ts.backtest(close, volume, stressed(p), a, b,
                                                                   pre=pre).metrics, a, b)
    return Market(close, volume, p, ts.btc_regime(close["btc"], p).values, periods, ref)


def fee_weight(spec: Dict[str, Any], trades: List[Dict[str, Any]], feats: Dict[str, Dict[str, np.ndarray]],
               index: pd.Index, p: ts.TrendParams) -> Optional[Dict[str, float]]:
    """Poids des frais dans le risque d'un trade : frais et glissement
    aller-retour divisés par la distance du stop initial (en médiane, et
    pour les stops les plus serrés, le 10e centile)."""
    stop = next(e for e in spec["sortie"] if e["type"] in INITIAL_STOPS)
    dist = []
    for t in trades:
        i = index.get_loc(t["entry_date"])
        c, v = feats[t["asset"]]["close"][i], feats[t["asset"]]["vol"][i]
        d = stop["params"]["pourcent"] / 100 if stop["type"] == "stop_pourcentage" \
            else stop["params"]["multiple"] * v / c if _ok(c, v) and c > 0 else float("nan")
        if math.isfinite(d) and d > 0:
            dist.append(d)
    if not dist:
        return None
    rt = 2 * (p.fee + p.slippage)
    med, tight = float(np.median(dist)), float(np.percentile(dist, 10))
    return {"distance_mediane": med * 100, "distance_serree": tight * 100,
            "poids_median": rt / med * 100, "poids_serre": rt / tight * 100}


def replay(spec: Dict[str, Any], market: Market) -> Dict[str, Any]:
    """Le testeur : la stratégie telle quelle (sans filtre de marché) et avec
    le régime du bot, sur chaque période, puis frais doublés ; le poids des
    frais dans le risque d'un trade."""
    feats = features(market.close, market.volume, market.p, spec)
    entry_fn, exit_fn, levels, p = translate(spec, market.p)
    _e2, _x2, _l2, p2 = translate(spec, stressed(market.p))
    out: Dict[str, Any] = {}
    every: List[Dict[str, Any]] = []
    for version, _label in VERSIONS:
        regime = np.ones(len(market.close), dtype=bool) if version == "telle_quelle" else market.regime
        rows, stress = {}, {}
        for name, a, b in market.periods:
            eq, trades = lab.simulate(market.close, feats, regime, p, a, b, entry_fn, exit_fn,
                                      rank_fn=lambda s: s["mom"], levels=levels)
            rows[name] = summary(ts.compute_metrics(eq, trades), a, b)
            if version == "telle_quelle" and name != "jamais vue":
                every += trades
        for name, a, b in market.periods[:2]:
            eq, trades = lab.simulate(market.close, feats, regime, p2, a, b, entry_fn, exit_fn,
                                      rank_fn=lambda s: s["mom"], levels=levels)
            stress[name] = summary(ts.compute_metrics(eq, trades), a, b)
        out[version] = {"periodes": rows, "frais_doubles": stress}
    out["frais"] = fee_weight(spec, every, feats, market.close.index, market.p)
    return out


# ══════════════════════════════════════════════════════════════════════
# Le juge
# ══════════════════════════════════════════════════════════════════════

def _calmar(row: Optional[Dict[str, Any]]) -> float:
    v = (row or {}).get("calmar")
    return float(v) if isinstance(v, (int, float)) else -math.inf


def judge(spec: Dict[str, Any], results: Optional[Dict[str, Any]], market: Optional[Market]) -> Dict[str, Any]:
    """Règle fixée d'avance (celle des études du bot) : « à étudier »
    seulement si une version bat TrendGuard (Calmar) sur 2018-2022 ET depuis
    2023, encore avec des frais doublés, avec au moins MIN_TRADES trades sur
    chacune de ces périodes. Ce n'est jamais un changement du bot."""
    if not spec["entree"] or results is None or market is None:
        return {"code": "non_testable", "texte": "Aucune règle d'achat testable n'a été trouvée : rien à tester. "
                "Les règles reconnues sont dans la liste fermée des briques (docs/ETUDE.md)."}
    first, second = market.periods[0][0], market.periods[1][0]
    tg, tgs = market.reference["trendguard"], market.reference["trendguard_frais_doubles"]
    passing, enough_any = [], False
    for version, name in VERSIONS:
        r = results[version]
        enough = all((r["periodes"][x]["trades"] or 0) >= MIN_TRADES for x in (first, second))
        beats = all(_calmar(r["periodes"][x]) > _calmar(tg[x]) for x in (first, second))
        holds = all(_calmar(r["frais_doubles"][x]) > _calmar(tgs[x]) for x in (first, second))
        r["juge"] = {"assez_de_trades": enough, "bat_trendguard": beats, "tient_frais_doubles": holds}
        enough_any = enough_any or enough
        if enough and beats and holds:
            passing.append(name)
    if passing:
        return {"code": "a_etudier", "texte": f"À étudier : la version « {passing[0]} » bat TrendGuard (Calmar) sur "
                f"{first} et {second}, encore avec des frais doublés. Ce n'est pas une garantie de gain : une étude "
                "reproductible (research/), jugée hors échantillon, puis votre accord restent nécessaires avant "
                "tout changement du bot."}
    if not enough_any:
        return {"code": "trop_peu", "texte": f"Trop peu de trades pour juger (moins de {MIN_TRADES} sur une période) : "
                "la source décrit peut-être plusieurs stratégies, ou des conditions trop strictes réunies ensemble. "
                "La règle du bot ne change pas."}
    return {"code": "ne_bat_pas", "texte": f"La règle du bot tient : cette stratégie ne bat pas TrendGuard (Calmar) "
            f"sur {first} et {second} à la fois, ou pas avec des frais doublés. Rien ne change dans le bot."}


NOTES = (
    "Testée en journalier, achats seulement (Binance au comptant), sur les cryptos du bot, avec ses frais (0,1 % "
    "par ordre et 0,1 % de glissement), sa taille de position (1 % du capital risqué jusqu'au stop) et ses plafonds "
    "(8 positions, 6 % de risque ouvert, 25 % par position).",
    "Règles évaluées à la clôture, comme le bot ; une condition d'achat vaut tant que son état dure. Quand plus "
    "d'actifs se qualifient que de places, ils sont classés par momentum 90 jours, comme le bot.",
    "Un test passé ne promet rien : comparé à TrendGuard et à BTC conservé sans rien faire, sur les mêmes périodes.",
    f"La période « jamais vue » (depuis le {jour(ts.UNSEEN_START)}, après le gel des paramètres du bot) n'est "
    "montrée que pour information, en rendement total : sur moins d'un an, un rythme annuel serait extrapolé ; "
    "le juge ne s'en sert pas.",
)


def load_market(cache: Optional[str] = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Clôtures et volumes Binance des paires du bot (data_binance, figés :
    jamais rafraîchis, comme pour les études)."""
    from . import evolution
    from .config import LIVE_UNIVERSE_DEFAULT
    return evolution.load_history(cache or os.path.join(v29.APP_DIR, "data_binance"), list(LIVE_UNIVERSE_DEFAULT),
                                  max_age_days=None)


def cell(row: Optional[Dict[str, Any]]) -> str:
    """Les mesures d'une période en quelques mots (rapport, leçon, terminal)."""
    if not row or row.get("cagr") is None:
        return "—"
    trades = "" if row.get("trades") is None else f", {row['trades']} trades"
    if row.get("sur_un_an") is False and row.get("total") is not None:
        return f"{fr(row['total'], '+.1f')} % sur la période, baisse max {fr(row['baisse_max'], '.1f')} %{trades}"
    calmar = "—" if row.get("calmar") is None else fr(row["calmar"], ".2f")
    return f"{fr(row['cagr'], '+.1f')} %/an, baisse max {fr(row['baisse_max'], '.1f')} %, Calmar {calmar}{trades}"


def jsonable(x: Any) -> Any:
    """Le même objet en JSON strict : nombres de numpy convertis, NaN et
    infinis remplacés par null."""
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return float(x) if math.isfinite(float(x)) else None
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    return x
