"""
L'analyste des matières premières (docs/ANALYSTE.md) : la méthode du prompt
système TrendGuard v1.2 (trendguard/prompts/trendguard_v1_2.md) appliquée
par le code, sans IA, aux 17 matières premières suivies (or, argent, platine,
palladium, cuivre, aluminium, Brent, WTI, gaz naturel, essence, fioul, blé,
maïs, soja, café, sucre, coton).

Chaque jour, après la lecture des cours (multi_actifs) :

1. contrôle des données (fraîcheur, trous, valeurs aberrantes) ;
2. régime du marché (tendance haussière ou baissière, range, volatilité
   haute, choc) ;
3. conseil d'experts : technique, quant, macro, fondamental, saisonnier,
   positionnement, géopolitique ; chacun donne un avis de −1 à +1, ses
   arguments et ce qui le ferait changer d'avis ;
4. thèse, alternative et scénario de rupture ;
5. probabilité, niveaux (déclenchement, invalidation, objectifs) ;
6. audit contradictoire : trois raisons d'avoir tort ;
7. harmonisation pondérée par les résultats passés de chaque expert ;
8. statut (rien, surveillance, alerte, suspendu) selon l'échelle du prompt ;
9. journal : chaque analyse devient un épisode, relu à son échéance
   (post-mortem : issue, score de Brier, experts justes ou faux).

S'y ajoutent les prévisions d'entraînement (cinq séances, notées), la courbe
de calibration, les relations mesurées entre marchés (et celles que la
mesure contredit) et les lacunes à combler. Information seulement : aucun
ordre, aucun effet sur la règle du bot. La partie qui demande une IA
(recherche, auto-formation, invention) est dans analyste_ia.py.

    python trendguard_bot.py analyste [etat | lire | <marché>]
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import unicodedata
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, NamedTuple, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import v29

from . import autonomy, cot, enso, evenements, savoir
from . import multi_actifs as ma
from .config import load_guard_config_from_env
from .texte import fr, jour, jour_heure

KEY = "analyste"                                  # méta du noyau de savoir : la dernière vue
CACHE = os.path.join(v29.FILES_DIR, "data_analyste")
MEMORY_FILE = "memoire.json"                      # mémoire de l'analyste : journal, scorecards, prévisions
HORIZON = 20                                      # séances : thèse « moyen terme (1-6 semaines) »
TRAINING = 5                                      # séances : prévisions d'entraînement
KEEP_DAYS = 400                                   # épisodes et prévisions gardés
MIN_CARD = 20                                     # résultats avant de pondérer un expert (prompt, §6)
MIN_CALIBRATION = 30                              # épisodes notés avant de corriger les probabilités
CAP, CAP_FEW = 0.85, 0.75                         # plafonds de probabilité (prompt, §4.1)
REGIMES = ("tendance_haussiere", "tendance_baissiere", "range", "volatilite_haute", "choc")
REGIME_FR = {"tendance_haussiere": "tendance haussière", "tendance_baissiere": "tendance baissière",
             "range": "range (sans direction)", "volatilite_haute": "volatilité haute", "choc": "choc"}
FAMILIES = ("technique", "quant", "macro", "fondamental", "saisonnier", "positionnement", "geopolitique")
DOMAINS = {"metaux_precieux": "métaux précieux", "metaux_industriels": "métaux industriels",
           "energie": "énergie", "agricole": "agriculture"}


class Sheet(NamedTuple):
    """Fiche d'un marché (prompt, §8) : connaissance générale [C], à
    confirmer par la mesure."""
    name: str
    domain: str
    dollar: int                       # −1 : inverse au dollar en général ; 0 : pas de relation retenue
    rates: int                        # −1 : inverse aux taux longs (or, argent)
    season: Tuple[Tuple[Tuple[int, ...], str], ...]     # (mois, ce qui compte alors)
    events: Tuple[str, ...]           # rendez-vous clés
    rupture: str                      # scénario de rupture (faible probabilité, fort impact)
    words: Tuple[str, ...]            # mots des actualités qui le concernent


_PRECIOUS = ("fed", "fomc", "inflation", "banque centrale", "central bank", "réserves d'or", "gold reserves")
_OIL = ("opep", "opec", "ormuz", "hormuz", "mer rouge", "red sea", "bab el", "suez", "sanction", "houthi", "iran",
        "pipeline", "raffinerie", "refinery", "eia")
_GRAIN = ("mer noire", "black sea", "export ban", "interdiction d'export", "taxe à l'export", "sécheresse", "drought",
          "la niña", "el niño", "wasde", "usda", "récolte", "harvest")
MARKETS: Dict[str, Sheet] = {
    "or": Sheet("Or", "metaux_precieux", -1, -1, (), ("FOMC", "inflation CPI", "emploi américain"),
                "crise de liquidité : ventes forcées de tout, relation au dollar rompue", _PRECIOUS + ("gold", "prix de l or", "cours de l or")),
    "argent": Sheet("Argent", "metaux_precieux", -1, -1, (), ("FOMC", "inflation CPI", "PMI"),
                    "chute de la demande industrielle (solaire, électronique) avec un dollar fort",
                    _PRECIOUS + ("argent", "silver", "solaire", "solar")),
    "platine": Sheet("Platine", "metaux_precieux", -1, 0, (), ("production sud-africaine",),
                     "coupures d'électricité ou grèves en Afrique du Sud : offre réduite",
                     ("platine", "platinum", "afrique du sud", "south africa", "eskom", "grève", "strike")),
    "palladium": Sheet("Palladium", "metaux_precieux", -1, 0, (), ("ventes automobiles Chine et États-Unis",),
                       "sanctions sur l'offre russe, ou recul brutal des ventes de voitures à essence",
                       ("palladium", "russie", "russia", "nornickel", "automobile", "car sales")),
    "cuivre": Sheet("Cuivre", "metaux_industriels", -1, 0, (), ("PMI de la Chine", "stocks LME, SHFE, COMEX"),
                    "relance massive en Chine, ou fermeture d'une grande mine (Chili, Pérou, RDC)",
                    ("cuivre", "copper", "chine", "china", "chili", "chile", "pérou", "peru", "congo", "mine")),
    "aluminium": Sheet("Aluminium", "metaux_industriels", -1, 0, (), ("production chinoise", "prix de l'énergie"),
                       "sanctions sur l'aluminium russe, ou plafond de production chinois relevé",
                       ("aluminium", "aluminum", "russie", "russia", "chine", "china", "énergie", "energy")),
    "brent": Sheet("Pétrole Brent", "energie", -1, 0, (), ("stocks EIA (mercredi)", "réunions de l'OPEP+"),
                   "fermeture du détroit d'Ormuz ou décision surprise de l'OPEP+", _OIL + ("brent", "pétrole", "oil")),
    "wti": Sheet("Pétrole WTI", "energie", -1, 0, (), ("stocks EIA (mercredi)", "réunions de l'OPEP+"),
                 "fermeture du détroit d'Ormuz, ouragan dans le golfe du Mexique ou décision surprise de l'OPEP+",
                 _OIL + ("wti", "pétrole", "oil", "cushing", "shale")),
    "gaz": Sheet("Gaz naturel", "energie", 0, 0,
                 (((11, 12, 1, 2, 3), "saison de chauffage : le froid commande les prix"),
                  ((7, 8), "pic de climatisation : la chaleur commande les prix")),
                 ("stockage EIA (jeudi)", "prévisions météo"), "vague de froid ou de chaleur extrême, panne d'un terminal de GNL",
                 ("gaz", "gas", "gnl", "lng", "froid", "cold", "canicule", "heatwave", "terminal")),
    "essence": Sheet("Essence", "energie", -1, 0, (((5, 6, 7, 8), "saison de conduite aux États-Unis"),),
                     ("stocks EIA (mercredi)",), "ouragan sur les raffineries du golfe du Mexique",
                     _OIL + ("essence", "gasoline", "ouragan", "hurricane")),
    "fioul": Sheet("Fioul (diesel)", "energie", -1, 0, (((11, 12, 1, 2, 3), "hiver : chauffage et diesel"),),
                   ("stocks EIA (mercredi)", "météo hivernale"), "hiver très froid ou arrêt de raffineries",
                   _OIL + ("diesel", "fioul", "heating oil", "distillat")),
    "ble": Sheet("Blé", "agricole", -1, 0, (((6, 7, 8), "récolte de l'hémisphère nord"),),
                 ("WASDE (mensuel)", "récoltes"), "blocage des exportations de la mer Noire", _GRAIN + ("blé", "wheat")),
    "mais": Sheet("Maïs", "agricole", -1, 0,
                  (((4, 5), "semis aux États-Unis"), ((6, 7, 8), "pollinisation : risque météo maximal")),
                  ("WASDE (mensuel)", "avancement des cultures (lundi en saison)"),
                  "sécheresse dans la Corn Belt pendant la pollinisation (juillet)",
                  _GRAIN + ("maïs", "corn", "éthanol", "ethanol", "safrinha")),
    "soja": Sheet("Soja", "agricole", -1, 0,
                  (((2, 3, 4), "récolte au Brésil"), ((7, 8), "développement des cultures aux États-Unis")),
                  ("WASDE (mensuel)", "exportations hebdomadaires USDA"),
                  "arrêt des achats de la Chine ou sécheresse en Amérique du Sud", _GRAIN + ("soja", "soy", "chine", "china")),
    "cafe": Sheet("Café", "agricole", 0, 0, (((6, 7, 8), "risque de gel au Brésil"),),
                  ("météo au Brésil", "stocks certifiés ICE"), "gel ou sécheresse au Brésil",
                  ("café", "coffee", "brésil", "brazil", "gel", "frost", "vietnam")),
    "sucre": Sheet("Sucre", "agricole", 0, 0,
                   (((4, 5, 6, 7, 8, 9, 10, 11), "récolte du centre-sud du Brésil"), ((6, 7, 8, 9), "mousson en Inde")),
                   ("rapports UNICA (bimensuels)", "mousson"), "mauvaise mousson en Inde ou arbitrage vers l'éthanol au Brésil",
                   ("sucre", "sugar", "unica", "inde", "india", "mousson", "monsoon", "éthanol", "ethanol")),
    "coton": Sheet("Coton", "agricole", -1, 0, (((6, 7, 8), "météo au Texas"),), ("WASDE (mensuel)", "exportations USDA"),
                   "sécheresse au Texas ou guerre commerciale avec la Chine", ("coton", "cotton", "texas", "chine", "china")),
}
# Relations usuelles entre marchés (prompt, §8) : (de, vers, sens attendu).
EXPECTED: Tuple[Tuple[str, str, str], ...] = (
    ("dxy", "or", "inverse"), ("dxy", "argent", "inverse"), ("us10y", "or", "inverse"), ("or", "argent", "directe"),
    ("dxy", "cuivre", "inverse"), ("brent", "wti", "directe"), ("brent", "essence", "directe"),
    ("brent", "fioul", "directe"), ("brent", "aluminium", "directe"), ("mais", "ble", "directe"),
    ("mais", "soja", "directe"), ("brent", "sucre", "directe"), ("brent", "coton", "directe"),
    ("platine", "palladium", "directe"), ("fx_brl", "cafe", "inverse"), ("fx_brl", "sucre", "inverse"))
SUPPORT = ("dxy", "us10y", "vix", "fx_brl")                # séries d'appui
# Comment on nomme chaque marché dans une question (minuscules, sans accents) ;
# « or », « argent » et « maïs » seuls sont des mots courants : leurs formes sûres.
ALIASES: Dict[str, Tuple[str, ...]] = {
    "or": ("l or", "de l or", "gold"), "argent": ("silver", "argent metal", "cours de l argent", "prix de l argent"),
    "platine": ("platine", "platinum"), "palladium": ("palladium",), "cuivre": ("cuivre", "copper"),
    "aluminium": ("aluminium", "aluminum"), "brent": ("brent", "petrole", "oil", "baril"), "wti": ("wti",),
    "gaz": ("gaz naturel", "natural gas", "gaz"), "essence": ("essence", "gasoline"),
    "fioul": ("fioul", "diesel", "heating oil"), "ble": ("ble", "wheat"), "mais": ("le mais", "du mais", "corn"),
    "soja": ("soja", "soy", "soybean", "soybeans"), "cafe": ("cafe", "coffee"), "sucre": ("sucre", "sugar"),
    "coton": ("coton", "cotton")}


def named(text: str) -> List[str]:
    """Les marchés nommés dans un texte déjà normalisé (« que penses-tu de
    l'or » → or)."""
    t = f" {text} "
    return [code for code, words in ALIASES.items() if any(f" {w} " in t for w in words)]
CODES = tuple(MARKETS)


class Arg(NamedTuple):
    family: str
    text: str
    origin: str                       # D (donnée), M (mémoire), C (connaissance générale), H (hypothèse)


class Opinion(NamedTuple):
    """L'avis d'un expert (prompt, §5)."""
    expert: str
    avis: float                       # −1 très baissier … +1 très haussier
    args: Tuple[Arg, ...]
    would_change: str                 # changerait d'avis si
    abstains: bool = False            # donnée manquante : il ne vote pas
    missing: Tuple[str, ...] = ()


def _num(v: float, d: int = 2) -> str:
    return fr(float(v), f",.{d}f")


def _pct(v: float, d: int = 1) -> str:
    return fr(float(v) * 100, f"+.{d}f") + " %"


# ══════════════════════════════════════════════════════════════════════
# Indicateurs (sur les clôtures des séances réelles)
# ══════════════════════════════════════════════════════════════════════

def _rsi(s: pd.Series, n: int = 14) -> float:
    d = s.diff().dropna()
    if len(d) < n + 1:
        return 50.0
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False).mean()
    u, w = float(up.iloc[-1]), float(down.iloc[-1])
    return 100.0 if w == 0 else 100 - 100 / (1 + u / w)


def indicators(s: pd.Series) -> Optional[Dict[str, Any]]:
    """Les mesures d'un marché sur ses séances réelles ; None si l'historique
    est trop court (moins d'un an)."""
    s = ma.sessions(s)
    if len(s) < 260:
        return None
    r = np.log(s).diff().dropna()
    last = float(s.iloc[-1])
    sma50, sma200 = s.rolling(50).mean(), s.rolling(200).mean()
    vol20 = r.rolling(20).std()
    vol_rel = float(vol20.iloc[-1] / vol20.iloc[-252:].median()) if vol20.iloc[-252:].median() > 0 else 1.0
    moves = s.diff().abs()
    er = abs(last - float(s.iloc[-21])) / float(moves.iloc[-20:].sum()) if moves.iloc[-20:].sum() > 0 else 0.0
    ret20 = s.pct_change(20)
    z20 = ((ret20 - ret20.iloc[-1260:].mean()) / ret20.iloc[-1260:].std()).iloc[-1] if ret20.iloc[-1260:].std() > 0 else 0.0
    sigma60 = float(r.iloc[-63:-3].std()) if len(r) > 63 else float(r.std())
    shock = bool(sigma60 > 0 and (r.iloc[-3:].abs() > 4 * sigma60).any())
    hi20, lo20 = float(s.iloc[-20:].max()), float(s.iloc[-20:].min())
    hi_prev, lo_prev = float(s.iloc[-40:-20].max()), float(s.iloc[-40:-20].min())
    return {"close": last, "date": s.index[-1], "n": len(s),
            "sma50": float(sma50.iloc[-1]), "sma200": float(sma200.iloc[-1]),
            "slope50": float(sma50.iloc[-1] / sma50.iloc[-21] - 1),
            "vol20": float(vol20.iloc[-1] * math.sqrt(252)), "vol_rel": vol_rel,
            "amplitude": float(moves.iloc[-14:].mean()),             # écart moyen d'une séance (≈ ATR sur clôtures)
            "er": float(er), "rsi": _rsi(s), "z20": float(z20),
            "mom12": float(s.iloc[-22] / s.iloc[-253] - 1), "ret3m": float(s.iloc[-1] / s.iloc[-64] - 1),
            "high30": float(s.iloc[-31:-1].max()), "low30": float(s.iloc[-31:-1].min()),
            "structure": ("haussière" if hi20 > hi_prev and lo20 > lo_prev else
                          "baissière" if hi20 < hi_prev and lo20 < lo_prev else "mixte"),
            "shock": shock, "series": s}


def quality(s: pd.Series, now: datetime) -> List[str]:
    """Contrôle des données (prompt, §4, étape 1) : ce qui ne va pas."""
    out = []
    real = ma.sessions(s)
    if real.empty:
        return ["aucun cours"]
    age = (now - real.index[-1].to_pydatetime()).days
    if age > 5:
        out.append(f"dernier cours vieux de {age} jours")
    r = np.log(real.iloc[-260:]).diff().dropna()
    if len(r) > 20 and (r.abs() > 8 * r.std()).any():
        out.append("variation aberrante dans l'année (changement d'échéance du contrat ?)")
    gaps = real.index.to_series().diff().dt.days.iloc[-260:]
    if (gaps > 10).any():
        out.append("trou de plus de 10 jours dans l'année")
    return out


def regime_of(ind: Dict[str, Any]) -> str:
    """Régime du marché (prompt, §4, étape 2) : pente de la moyenne 50,
    efficacité du mouvement (à la place de l'ADX), volatilité relative,
    choc récent."""
    if ind["shock"]:
        return "choc"
    if ind["vol_rel"] > 1.6:
        return "volatilite_haute"
    if ind["er"] >= 0.25 and ind["slope50"] > 0 and ind["close"] > ind["sma50"]:
        return "tendance_haussiere"
    if ind["er"] >= 0.25 and ind["slope50"] < 0 and ind["close"] < ind["sma50"]:
        return "tendance_baissiere"
    return "range"


# ══════════════════════════════════════════════════════════════════════
# Le conseil d'experts (prompt, §5)
# ══════════════════════════════════════════════════════════════════════

def _clip(v: float) -> float:
    return float(max(-1.0, min(1.0, v)))


def expert_technique(ind: Dict[str, Any], regime: str) -> Opinion:
    v, args = 0.0, []
    if ind["close"] > ind["sma200"]:
        v += 0.3
        args.append(Arg("technique", f"cours au-dessus de sa moyenne 200 séances ({_num(ind['sma200'])})", "D"))
    else:
        v -= 0.3
        args.append(Arg("technique", f"cours sous sa moyenne 200 séances ({_num(ind['sma200'])})", "D"))
    v += 0.3 if ind["slope50"] > 0.01 else -0.3 if ind["slope50"] < -0.01 else 0.0
    if ind["close"] > ind["high30"]:
        v += 0.3
        args.append(Arg("technique", f"cassure du plus haut de 30 séances ({_num(ind['high30'])})", "D"))
    elif ind["close"] < ind["low30"]:
        v -= 0.3
        args.append(Arg("technique", f"cassure du plus bas de 30 séances ({_num(ind['low30'])})", "D"))
    if regime == "range" and ind["rsi"] > 70:
        v -= 0.2
        args.append(Arg("technique", f"RSI {_num(ind['rsi'], 0)} en range : suracheté, repli fréquent", "D"))
    elif regime == "range" and ind["rsi"] < 30:
        v += 0.2
        args.append(Arg("technique", f"RSI {_num(ind['rsi'], 0)} en range : survendu, rebond fréquent", "D"))
    level = ind["sma50"]
    change = (f"clôture sous la moyenne 50 ({_num(level)})" if v > 0 else f"clôture au-dessus de la moyenne 50 ({_num(level)})")
    return Opinion("technique", _clip(v), tuple(args), change)


def expert_quant(ind: Dict[str, Any]) -> Opinion:
    """Momentum de série (Moskowitz, Ooi et Pedersen) rapporté à la
    volatilité ; un excès statistique récent tempère l'avis."""
    vol = max(ind["vol20"], 1e-6)
    v = math.tanh(ind["mom12"] / vol)
    args = [Arg("quant", f"momentum 12-1 mois {_pct(ind['mom12'])} pour une volatilité de "
                         f"{_num(vol * 100, 0)} % par an", "D")]
    if abs(ind["z20"]) > 2.5:
        v -= 0.25 * np.sign(ind["z20"])
        args.append(Arg("quant", f"mouvement de 20 séances inhabituel (z = {_num(ind['z20'], 1)}) : risque d'essoufflement",
                        "D"))
    return Opinion("quant", _clip(v), tuple(args), "momentum de 12 mois qui change de signe")


def _corr(a: pd.Series, b: pd.Series, n: int = 60) -> Optional[float]:
    j = pd.concat([np.log(a).diff(), np.log(b).diff()], axis=1).dropna().iloc[-n:]
    if len(j) < n // 2 or j.iloc[:, 0].std() == 0 or j.iloc[:, 1].std() == 0:
        return None
    return float(j.iloc[:, 0].corr(j.iloc[:, 1]))


def expert_macro(code: str, sheet: Sheet, close: pd.DataFrame, contradicted: Sequence[str]) -> Opinion:
    """Dollar et taux longs américains, selon la fiche du marché, seulement si
    la mesure récente ne contredit pas la fiche."""
    args, v, missing = [], 0.0, []
    for key, sign, label in (("dxy", sheet.dollar, "dollar (DXY)"), ("us10y", sheet.rates, "taux américain à 10 ans")):
        if not sign:
            continue
        if key not in close or close[key].dropna().empty:
            missing.append(label)
            continue
        if f"{key}>{code}" in contradicted:
            args.append(Arg("macro", f"relation au {label} contredite par la mesure récente : ignorée", "D"))
            continue
        s = ma.sessions(close[key])
        if len(s) < 64:
            missing.append(label)
            continue
        ch = float(s.iloc[-1] / s.iloc[-64] - 1)
        v += sign * math.tanh(ch / 0.03) * 0.5
        args.append(Arg("macro", f"{label} {_pct(ch)} sur 3 mois ; relation {'inverse' if sign < 0 else 'directe'} "
                                 "usuelle", "D"))
    if not args:
        return Opinion("macro", 0.0, (), "", abstains=True, missing=tuple(missing))
    return Opinion("macro", _clip(v), tuple(args), "retournement du dollar ou des taux", missing=tuple(missing))


def _z(s: pd.Series, n: int = 252) -> Optional[float]:
    s = s.dropna().iloc[-n:]
    if len(s) < n // 2 or s.std() == 0:
        return None
    return float((s.iloc[-1] - s.mean()) / s.std())


def models(close: pd.DataFrame) -> Dict[str, Dict[str, Any]]:
    """Bibliothèque de modèles d'expert (prompt, §18.5), calculés sur les
    cours : marge de raffinage 3-2-1, écart Brent-WTI, ratios or/argent,
    platine/palladium, cuivre/or (croissance), blé/maïs ; valeur et écart à
    leur moyenne d'un an (z)."""
    out: Dict[str, Dict[str, Any]] = {}
    have = lambda *k: all(c in close and not close[c].dropna().empty for c in k)   # noqa: E731
    if have("wti", "essence", "fioul"):
        crack = (2 * close["essence"] * 42 + close["fioul"] * 42 - 3 * close["wti"]) / 3
        out["crack_321"] = {"nom": "marge de raffinage 3-2-1 ($ par baril)", "valeur": float(crack.dropna().iloc[-1]),
                            "z": _z(crack)}
    pairs = (("brent_wti", "brent", "wti", "écart Brent − WTI ($)", "-"), ("or_argent", "or", "argent", "ratio or/argent", "/"),
             ("platine_palladium", "platine", "palladium", "ratio platine/palladium", "/"),
             ("cuivre_or", "cuivre", "or", "ratio cuivre/or (croissance)", "/"), ("ble_mais", "ble", "mais", "ratio blé/maïs", "/"))
    for key, a, b, name, op in pairs:
        if have(a, b):
            s = close[a] - close[b] if op == "-" else close[a] / close[b]
            out[key] = {"nom": name, "valeur": float(s.dropna().iloc[-1]), "z": _z(s)}
    return out


def expert_fondamental(code: str, sheet: Sheet, close: pd.DataFrame, mdl: Dict[str, Dict[str, Any]],
                       month: int) -> Opinion:
    """Le spécialiste du domaine (énergie, métaux, agriculture) : marges,
    ratios et calendrier."""
    args, v = [], 0.0
    zof = lambda k: (mdl.get(k) or {}).get("z")                      # noqa: E731
    if code in ("wti", "brent") and zof("crack_321") is not None:
        z = zof("crack_321")
        v += 0.3 * math.tanh(z)
        args.append(Arg("fondamental", f"marge de raffinage 3-2-1 à {_num(mdl['crack_321']['valeur'])} $/baril "
                                       f"(z {_num(z, 1)}) : les raffineurs {'achètent' if z > 0 else 'freinent'}", "D"))
    if code == "argent" and zof("or_argent") is not None:
        z = zof("or_argent")
        v += 0.3 * math.tanh(z)
        args.append(Arg("fondamental", f"ratio or/argent {_num(mdl['or_argent']['valeur'], 1)} (z {_num(z, 1)}) : "
                                       f"l'argent est {'bon marché' if z > 0 else 'cher'} face à l'or", "D"))
    if code in ("cuivre", "aluminium") and zof("cuivre_or") is not None:
        z = zof("cuivre_or")
        v += 0.3 * math.tanh(z)
        args.append(Arg("fondamental", f"ratio cuivre/or (z {_num(z, 1)}) : croissance mondiale "
                                       f"{'en accélération' if z > 0 else 'en ralentissement'}", "D"))
    if code in ("sucre", "coton", "aluminium") and "brent" in close:
        s = ma.sessions(close["brent"])
        if len(s) > 64:
            ch = float(s.iloc[-1] / s.iloc[-64] - 1)
            why = {"sucre": "éthanol au Brésil", "coton": "concurrence du polyester", "aluminium": "coût de l'énergie"}[code]
            v += 0.2 * math.tanh(ch / 0.1)
            args.append(Arg("fondamental", f"Brent {_pct(ch)} sur 3 mois ({why})", "D"))
    if code in ("cafe", "sucre") and "fx_brl" in close:
        s = ma.sessions(close["fx_brl"])
        if len(s) > 64:
            ch = float(s.iloc[-1] / s.iloc[-64] - 1)          # reais pour un dollar : en baisse = real plus fort
            v += -0.3 * math.tanh(ch / 0.05)
            args.append(Arg("fondamental", f"real brésilien {'plus fort' if ch < 0 else 'plus faible'} ({_pct(-ch)} sur "
                                           "3 mois) : les producteurs brésiliens vendent "
                                           f"{'moins' if ch < 0 else 'plus'}", "D"))
    for months, what in sheet.season:
        if month in months:
            args.append(Arg("fondamental", f"calendrier : {what}", "C"))
    votes = [a for a in args if a.origin == "D"]
    if not votes:
        return Opinion("fondamental", 0.0, tuple(args), "", abstains=True,
                       missing=("données physiques (stocks, bilans offre-demande)",))
    return Opinion("fondamental", _clip(v), tuple(args), "retournement des marges ou des ratios",
                   missing=("stocks et bilans offre-demande (EIA, USDA)",))


def expert_saisonnier(s: pd.Series, now: datetime) -> Opinion:
    """Rendement des 20 séances suivantes, à la même date, les années passées ;
    retenu seulement s'il est net (au moins 7 années sur 10 dans le même sens)."""
    s = ma.sessions(s)
    rets = []
    for years in range(1, 13):
        start = now - pd.DateOffset(years=years)
        after = s[s.index >= start]
        if len(after) > HORIZON:
            rets.append(float(after.iloc[HORIZON] / after.iloc[0] - 1))
    if len(rets) < 8:
        return Opinion("saisonnier", 0.0, (), "", abstains=True, missing=("historique de 8 ans",))
    a = np.array(rets)
    up = float((a > 0).mean())
    t = float(a.mean() / (a.std(ddof=1) / math.sqrt(len(a)))) if a.std(ddof=1) > 0 else 0.0
    text = (f"à cette date, {_num(up * 100, 0)} % de hausses sur {len(a)} ans (moyenne {_pct(float(a.mean()))} en 20 "
            "séances)")
    if (up >= 0.7 or up <= 0.3) and abs(t) >= 1.5:
        return Opinion("saisonnier", _clip(np.sign(t) * min(0.6, 0.2 * abs(t))), (Arg("saisonnier", text, "D"),),
                       "année atypique (météo, politique)")
    return Opinion("saisonnier", 0.0, (Arg("saisonnier", text + " : pas de saisonnalité nette", "D"),), "")


def _words(text: str) -> str:
    """Minuscules, sans accents, ponctuation → espaces : pour chercher des mots
    entiers (« mine » ne doit pas trouver « miners »)."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", t).split())


def expert_geopolitique(sheet: Sheet, headlines: Optional[Sequence[str]]) -> Opinion:
    """Les actualités des trois derniers jours qui touchent ce marché. Elles
    ne disent pas le sens : elles baissent la confiance et nourrissent le
    scénario de rupture."""
    if headlines is None:
        return Opinion("geopolitique", 0.0, (), "", abstains=True, missing=("actualités",))
    words = [_words(w) for w in sheet.words]
    hits = [h for h in headlines if any(f" {w} " in f" {_words(h)} " for w in words)]
    if not hits:
        return Opinion("geopolitique", 0.0, (Arg("geopolitique", "aucune actualité sensible repérée en 3 jours", "D"),),
                       "", abstains=True)
    return Opinion("geopolitique", 0.0, tuple(Arg("geopolitique", f"actualité : {h[:140]}", "D") for h in hits[:3]),
                   "", abstains=True)


# ══════════════════════════════════════════════════════════════════════
# Harmonisation et décision (prompt, §4.1 et §6)
# ══════════════════════════════════════════════════════════════════════

def _card(state: Dict[str, Any], subject: str, market: str, regime: str) -> Dict[str, Any]:
    return (state.get("scorecards") or {}).get(f"{subject}|{market}|{regime}") or {}


def weights(state: Dict[str, Any], opinions: Sequence[Opinion], market: str, regime: str) -> Dict[str, float]:
    """Poids de chaque expert : égaux tant qu'il a moins de 20 résultats dans
    ce régime ; ensuite selon son taux de réussite (sur ce marché, sinon sur
    tous)."""
    raw = {}
    for o in opinions:
        if o.abstains:
            continue
        card = _card(state, f"expert:{o.expert}", market, regime)
        if card.get("n", 0) < MIN_CARD:
            card = _card(state, f"expert:{o.expert}", "tous", regime)
        raw[o.expert] = max(0.05, card["hits"] / card["n"] - 0.3) if card.get("n", 0) >= MIN_CARD else 0.2
    total = sum(raw.values()) or 1.0
    return {k: v / total for k, v in raw.items()}


def calibration_factor(state: Dict[str, Any]) -> float:
    """Correction des probabilités par l'expérience : quand l'analyste annonce
    65 % et que cela arrive 58 % du temps, ses probabilités sont rapprochées
    de 50 % d'autant (au moins 30 épisodes notés)."""
    done = [e for e in state.get("episodes") or [] if e.get("resultat") and e["signal"]["direction"] != "neutre"]
    if len(done) < MIN_CALIBRATION:
        return 1.0
    predicted = float(np.mean([e["signal"]["probabilite"] for e in done])) - 0.5
    observed = float(np.mean([e["resultat"]["issue"] for e in done])) - 0.5
    return 1.0 if predicted <= 0 else max(0.2, min(1.2, observed / predicted))


CONFIDENCE = ("faible", "moyenne", "forte")


def decide(opinions: Sequence[Opinion], w: Dict[str, float], factor: float, problems: Sequence[str], regime: str,
           geo_hits: bool, min_alert: float = 0.65) -> Dict[str, Any]:
    """Score pondéré, désaccord, probabilité, statut et confiance."""
    voters = [o for o in opinions if not o.abstains]
    score = sum(o.avis * w.get(o.expert, 0.0) for o in voters)
    strong = [o.avis for o in voters if abs(o.avis) >= 0.3]
    disputed = bool(strong) and max(strong) - min(strong) > 1.0
    direction = "haussier" if score > 0.05 else "baissier" if score < -0.05 else "neutre"
    sign = 1 if score > 0 else -1
    concordant = sorted({o.expert for o in voters if o.avis * sign >= 0.2}) if direction != "neutre" else []
    p = 0.5 + 0.4 * abs(score)
    p = 0.5 + (p - 0.5) * factor
    p = min(p, CAP if len(concordant) >= 3 else CAP_FEW)
    status = "rien" if p < 0.55 else "surveillance" if p < min_alert else "alerte"
    if (problems or regime == "choc") and status == "alerte":
        status = "surveillance"
    level = 2 if p >= 0.75 else 1 if p >= 0.62 else 0
    level -= int(disputed) + int(regime in ("volatilite_haute", "choc")) + int(geo_hits) + int(bool(problems))
    return {"score": round(score, 3), "direction": direction, "probabilite": round(p, 3), "statut": status,
            "confiance": CONFIDENCE[max(0, min(2, level))], "dispute": disputed, "familles_concordantes": concordant}


def levels(ind: Dict[str, Any], direction: str) -> Dict[str, Any]:
    """Déclenchement (le cours), invalidation à 2,5 écarts moyens d'une séance,
    objectifs à 2 et 3 fois le risque."""
    c, risk = ind["close"], 2.5 * ind["amplitude"]
    if direction == "neutre" or risk <= 0:
        return {"declenchement": None, "invalidation": None, "objectifs": []}
    k = 1 if direction == "haussier" else -1
    r = lambda v: float(f"{v:.6g}")                                           # noqa: E731
    return {"declenchement": r(c), "invalidation": r(c - k * risk), "objectifs": [r(c + k * 2 * risk), r(c + k * 3 * risk)]}


def expert_positionnement(code: str, cot_book: Any, now: datetime) -> Opinion:
    """L'analyste positionnement (prompt, §5) : le rapport COT de la CFTC
    (`cot.py`). Il ne vote qu'aux extrêmes de l'indice COT ; ailleurs il
    informe sans voter, et s'abstient sans rapport frais."""
    o = cot.opinion(code, cot_book, now)
    args = (Arg("positionnement", o["texte"], "D"),) if o["texte"] else ()
    return Opinion("positionnement", float(o["avis"]), args, o["changerait"], abstains=not o["vote"],
                   missing=(o["manque"],) if o["manque"] else ())


def expert_climat(code: str, enso_book: Any, now: datetime) -> Opinion:
    """Le climat (prompt, §5 « météo et ENSO ») : la phase d'El Niño ou de La
    Niña lue chez la NOAA (`enso.py`) et son effet habituel sur ce marché. Il
    informe sans voter : l'effet n'est pas mesuré par le bot et peut être déjà
    dans le prix."""
    o = enso.opinion(code, enso_book, now)
    args = tuple(a for a in (Arg("meteo", o["donnee"], "D") if o["donnee"] else None,
                             Arg("meteo", o["effet"], "C") if o["effet"] else None) if a)
    return Opinion("climat", 0.0, args, "", abstains=True, missing=(o["manque"],) if o["manque"] else ())


def audit(ind: Dict[str, Any], regime: str, opinions: Sequence[Opinion], direction: str) -> List[str]:
    """L'auditeur (prompt, §4, étape 6) : trois raisons concrètes d'avoir tort."""
    out = []
    k = 1 if direction == "haussier" else -1
    for o in opinions:
        if not o.abstains and o.avis * k <= -0.2:
            why = " ; ".join(a.text for a in o.args[-2:])
            out.append(f"l'expert {o.expert} est d'avis contraire ({_num(o.avis, 2)})" + (f" : {why}" if why else ""))
    if regime == "range":
        out.append("marché en range : les cassures y échouent souvent")
    if regime in ("volatilite_haute", "choc"):
        out.append("volatilité élevée : l'invalidation peut être touchée par le seul bruit")
    if (k > 0 and ind["rsi"] > 70) or (k < 0 and ind["rsi"] < 30):
        out.append(f"RSI {_num(ind['rsi'], 0)} : mouvement déjà étendu, risque de récence")
    if abs(ind["z20"]) > 2:
        out.append("mouvement récent statistiquement rare : le prolonger serait un récit trop beau")
    pos = next((o for o in opinions if o.expert == "positionnement"), None)
    if pos is None or pos.missing:
        out.append("aucune donnée physique (stocks, bilans) ni de positionnement (COT) dans cette analyse")
    else:
        out.append("aucune donnée physique (stocks, bilans) dans cette analyse")
    return out[:3]


def scenarios(code: str, ind: Dict[str, Any], regime: str, direction: str) -> Tuple[str, str]:
    """Scénario alternatif et scénario de rupture (prompt, §4, étape 4)."""
    if regime.startswith("tendance"):
        alt = f"pause de la tendance et retour vers la moyenne 50 ({_num(ind['sma50'])})"
    else:
        alt = (f"sortie du range par le haut (au-dessus de {_num(ind['high30'])}) ou par le bas "
               f"(sous {_num(ind['low30'])})")
    if direction == "neutre":
        alt = f"un mouvement net : au-dessus de {_num(ind['high30'])} haussier, sous {_num(ind['low30'])} baissier"
    return alt, MARKETS[code].rupture


def watch_list(code: str, sheet: Sheet, now: datetime, events_book: Any, month: int) -> List[Dict[str, str]]:
    """À surveiller : rendez-vous du marché, annonces américaines des 7 jours,
    saison."""
    out = [{"quoi": e, "quand": "rendez-vous habituel"} for e in sheet.events]
    if sheet.domain in ("metaux_precieux", "metaux_industriels", "energie"):
        for x in evenements.window(events_book, now, now + timedelta(days=7))[:3]:
            out.append({"quoi": str(x.get("label") or x.get("title") or ""), "quand": str(x.get("at") or "")[:16]})
    for months, what in sheet.season:
        if month in months:
            out.append({"quoi": what, "quand": "en ce moment"})
    return out


def summary_text(code: str, d: Dict[str, Any], lv: Dict[str, Any]) -> str:
    """Résumé humain (deux phrases au plus, sans jargon)."""
    name = MARKETS[code].name
    if d["direction"] == "neutre":
        return f"{name} : pas de direction nette en ce moment ; rien à faire, on surveille."
    sens = "hausse" if d["direction"] == "haussier" else "baisse"
    return (f"{name} : penche vers la {sens} sur 1 à 6 semaines (probabilité {_num(d['probabilite'] * 100, 0)} %). "
            f"L'idée tombe si le cours clôture {'sous' if sens == 'hausse' else 'au-dessus de'} "
            f"{_num(lv['invalidation'])}.")


def analyse(code: str, close: pd.DataFrame, now: datetime, state: Dict[str, Any], headlines: Optional[Sequence[str]],
            events_book: Any = None, contradicted: Sequence[str] = (), min_alert: float = 0.65,
            cot_book: Any = None, enso_book: Any = None) -> Optional[Dict[str, Any]]:
    """L'analyse d'un marché, au format du prompt (§9.1), avec l'avis de
    chaque expert ; None sans historique suffisant."""
    if code not in close:
        return None
    ind = indicators(close[code])
    if ind is None:
        return None
    sheet, month = MARKETS[code], now.month
    problems = quality(close[code], now)
    regime = regime_of(ind)
    mdl = models(close)
    opinions = [expert_technique(ind, regime), expert_quant(ind), expert_macro(code, sheet, close, contradicted),
                expert_fondamental(code, sheet, close, mdl, month), expert_saisonnier(close[code], now),
                expert_positionnement(code, cot_book, now), expert_climat(code, enso_book, now),
                expert_geopolitique(sheet, headlines)]                 # le géopolitologue reste le dernier
    geo_hits = any(a.text.startswith("actualité") for a in opinions[-1].args)
    watch = watch_list(code, sheet, now, events_book, month)
    climate = [a.text for o in opinions if o.expert == "climat" for a in o.args]
    if any(x.startswith("effet habituel") for x in climate):   # El Niño ou La Niña, marché sensible
        watch.insert(len(sheet.events), {"quoi": "climat : " + " — ".join(climate),
                                         "quand": "indice ONI de la NOAA, chaque mois"})
    w = weights(state, opinions, code, regime)
    d = decide(opinions, w, calibration_factor(state), problems, regime, geo_hits, min_alert)
    lv = levels(ind, d["direction"])
    alt, rupture = scenarios(code, ind, regime, d["direction"])
    args = [a for o in opinions if not o.abstains for a in o.args] + \
           [a for o in opinions if o.abstains for a in o.args]
    missing = sorted({m for o in opinions for m in o.missing})
    risk = abs(lv["declenchement"] - lv["invalidation"]) if lv["invalidation"] is not None else None
    reward = abs(lv["objectifs"][0] - lv["declenchement"]) if lv["objectifs"] else None
    return {"tache": "analyse", "marche": code, "nom": sheet.name, "domaine": sheet.domain,
            "horodatage": now.isoformat(timespec="seconds"), "mode": "paper", "statut": d["statut"],
            "regime": regime, "direction": d["direction"], "horizon": "moyen (1-6 sem)",
            "probabilite": d["probabilite"], "confiance": d["confiance"], "niveaux": lv,
            "ratio_gain_risque": round(reward / risk, 2) if risk and reward else None,
            "arguments": [{"famille": a.family, "texte": a.text, "origine": a.origin} for a in args],
            "contre_arguments": audit(ind, regime, opinions, d["direction"]) if d["direction"] != "neutre" else [],
            "scenario_alternatif": alt, "scenario_rupture": rupture,
            "desaccords": ("MARCHÉ DISPUTÉ : " + " ; ".join(f"{o.expert} {_num(o.avis, 2)}" for o in opinions
                                                            if not o.abstains and abs(o.avis) >= 0.3)) if d["dispute"] else None,
            "donnees_manquantes": missing + [f"qualité : {p}" for p in problems],
            "a_surveiller": watch,
            "resume_humain": summary_text(code, d, lv),
            "prix": ind["close"], "date_cours": ind["date"].date().isoformat(),
            "avis_experts": {o.expert: (None if o.abstains else round(o.avis, 2)) for o in opinions},
            "changerait_d_avis": {o.expert: o.would_change for o in opinions if o.would_change},
            "poids": {k: round(v, 3) for k, v in w.items()}, "familles_concordantes": d["familles_concordantes"],
            "indicateurs": {"rsi": round(ind["rsi"], 1), "volatilite_annuelle": round(ind["vol20"], 4),
                            "volatilite_relative": round(ind["vol_rel"], 2), "efficacite": round(ind["er"], 2),
                            "moyenne50": round(ind["sma50"], 6), "moyenne200": round(ind["sma200"], 6),
                            "structure": ind["structure"]}}


# ══════════════════════════════════════════════════════════════════════
# Journal, post-mortem, prévisions d'entraînement (prompt, §3.2, §10, §18.3)
# ══════════════════════════════════════════════════════════════════════

def episode_of(a: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    """L'épisode à garder (prompt, §3.2)."""
    return {"type": "episode", "id": f"EP-{a['date_cours'].replace('-', '')}-{a['marche']}", "date": a["date_cours"],
            "marche": a["marche"], "tache": "analyse", "regime": a["regime"],
            "signal": {"statut": a["statut"], "direction": a["direction"], "horizon": a["horizon"],
                       "probabilite": a["probabilite"], "confiance": a["confiance"]},
            "these": a["resume_humain"], "invalidation": a["niveaux"]["invalidation"], "niveaux": a["niveaux"],
            "avis_experts": a["avis_experts"], "modeles_ia_consultes": [], "prix": a["prix"],
            "a_reevaluer_le": (now + timedelta(days=int(HORIZON * 7 / 5))).date().isoformat(), "resultat": None}


def _after(s: pd.Series, day: str, n: int) -> Optional[pd.Series]:
    """Les n séances qui suivent `day` ; None si elles ne sont pas encore là."""
    s = ma.sessions(s)
    after = s[s.index > pd.Timestamp(day, tz="UTC") + pd.Timedelta(hours=23)]
    return after.iloc[:n] if len(after) >= n else None


def _bump(cards: Dict[str, Dict[str, Any]], key: str, hit: bool, brier: Optional[float] = None,
          r: Optional[float] = None) -> None:
    c = cards.setdefault(key, {"n": 0, "hits": 0, "brier_sum": 0.0, "brier_n": 0, "r_sum": 0.0})
    c["n"] += 1
    c["hits"] += int(hit)
    if brier is not None:
        c["brier_sum"] += brier
        c["brier_n"] += 1
    if r is not None:
        c["r_sum"] += r


def post_mortem(state: Dict[str, Any], close: pd.DataFrame) -> List[Dict[str, Any]]:
    """Post-mortem des épisodes arrivés à échéance (prompt, §10.1) : la thèse
    s'est-elle réalisée (objectif touché avant l'invalidation, ou clôture
    finale du bon côté) ? Score de Brier, experts justes ou faux, scorecards."""
    cards = state.setdefault("scorecards", {})
    done = []
    for e in state.get("episodes") or []:
        if e.get("resultat") is not None or e["marche"] not in close:
            continue
        path = _after(close[e["marche"]], e["date"], HORIZON)
        if path is None:
            continue
        c0, final = float(e["prix"]), float(path.iloc[-1])
        move = final - c0
        sig, lv = e["signal"], e.get("niveaux") or {}
        issue, how, r = None, "", None
        if sig["direction"] != "neutre" and lv.get("invalidation") is not None:
            k = 1 if sig["direction"] == "haussier" else -1
            risk = abs(c0 - lv["invalidation"])
            first = None
            for v in path:
                if (v - lv["invalidation"]) * k <= 0:
                    first = "invalidation"
                    break
                if (v - lv["objectifs"][0]) * k >= 0:
                    first = "objectif"
                    break
            issue = 1 if first == "objectif" else 0 if first == "invalidation" else int(move * k > 0)
            how = {"objectif": "objectif touché d'abord", "invalidation": "invalidation touchée d'abord"}.get(
                first, "ni objectif ni invalidation : clôture finale " + ("du bon côté" if issue else "du mauvais côté"))
            exit_px = (lv["objectifs"][0] if first == "objectif" else lv["invalidation"] if first == "invalidation" else final)
            r = round((exit_px - c0) * k / risk, 2) if risk else None
        brier = round((sig["probabilite"] - issue) ** 2, 4) if issue is not None else None
        right = [x for x, v in (e.get("avis_experts") or {}).items() if v is not None and abs(v) >= 0.2 and v * move > 0]
        wrong = [x for x, v in (e.get("avis_experts") or {}).items() if v is not None and abs(v) >= 0.2 and v * move < 0]
        e["resultat"] = {"issue": issue, "comment": how, "brier": brier, "r": r, "variation": round(move / c0, 4),
                         "experts_justes": right, "experts_faux": wrong}
        for x in right + wrong:
            for market in (e["marche"], "tous"):
                _bump(cards, f"expert:{x}|{market}|{e['regime']}", x in right)
        if issue is not None:
            for market in (e["marche"], "tous"):
                _bump(cards, f"signal:analyste|{market}|tous", bool(issue), brier, r)
        done.append({"type": "post_mortem", "episode": e["id"], "issue": issue, "brier": brier, "r": r,
                     "experts_justes": right, "experts_faux": wrong})
    return done


def base_rate(s: pd.Series, n: int = TRAINING, years: int = 5) -> float:
    """Taux de base : part des périodes de n séances en hausse, sur 5 ans."""
    s = ma.sessions(s).iloc[-252 * years:]
    ch = (s.shift(-n) / s - 1).dropna()
    return float((ch > 0).mean()) if len(ch) else 0.5


def training(state: Dict[str, Any], analyses: Sequence[Dict[str, Any]], close: pd.DataFrame,
             now: datetime) -> Dict[str, Any]:
    """Prévisions d'entraînement (prompt, §18.3) : chaque jour, pour chaque
    marché, « clôture plus haute dans 5 séances ? », avec sa probabilité et son
    taux de base ; notées à l'échéance. Elles ne déclenchent jamais d'alerte."""
    preds = state.setdefault("previsions", [])
    for p in preds:
        if p.get("issue") is not None or p["marche"] not in close:
            continue
        path = _after(close[p["marche"]], p["date"], TRAINING)
        if path is not None:
            p["issue"] = int(float(path.iloc[-1]) > float(p["prix"]))
            p["brier"] = round((p["probabilite"] - p["issue"]) ** 2, 4)
            p["brier_base"] = round((p["taux_de_base"] - p["issue"]) ** 2, 4)
    known = {p["id"] for p in preds}
    for a in analyses:
        pid = f"PR-{a['date_cours'].replace('-', '')}-{a['marche']}"
        if pid in known:
            continue
        base = base_rate(close[a["marche"]])
        edge = (a["probabilite"] - 0.5) * 0.6 * (1 if a["direction"] == "haussier" else -1 if a["direction"] == "baissier" else 0)
        prob = round(min(0.9, max(0.1, base + edge)), 3)
        preds.append({"type": "prevision", "id": pid, "date": a["date_cours"], "marche": a["marche"],
                      "domaine": a["domaine"], "prix": a["prix"],
                      "enonce": f"{a['nom']} clôturera au-dessus de {_num(a['prix'])} dans {TRAINING} séances",
                      "probabilite": prob, "taux_de_base": round(base, 3),
                      "echeance": f"{TRAINING} séances après le {jour(a['date_cours'])}",
                      "critere_de_verification": f"clôture Yahoo Finance de la {TRAINING}e séance suivante", "issue": None,
                      "brier": None})
    return calibration(preds)


BUCKETS = ((0.0, 0.4), (0.4, 0.47), (0.47, 0.53), (0.53, 0.6), (0.6, 1.01))


def calibration(preds: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Score de Brier par domaine (et face au taux de base), courbe de
    calibration : quand l'analyste annonce 60 %, est-ce que cela arrive ?"""
    done = [p for p in preds if p.get("issue") is not None]
    out: Dict[str, Any] = {"notees": len(done), "en_attente": sum(1 for p in preds if p.get("issue") is None)}
    if not done:
        return out
    out["brier"] = round(float(np.mean([p["brier"] for p in done])), 4)
    out["brier_base"] = round(float(np.mean([p["brier_base"] for p in done])), 4)
    out["domaines"] = {}
    for dom in DOMAINS:
        ds = [p for p in done if p["domaine"] == dom]
        if ds:
            out["domaines"][dom] = {"n": len(ds), "brier": round(float(np.mean([p["brier"] for p in ds])), 4),
                                    "brier_base": round(float(np.mean([p["brier_base"] for p in ds])), 4)}
    out["courbe"] = []
    for lo, hi in BUCKETS:
        b = [p for p in done if lo <= p["probabilite"] < hi]
        if b:
            out["courbe"].append({"annonce": round(float(np.mean([p["probabilite"] for p in b])), 3),
                                  "observe": round(float(np.mean([p["issue"] for p in b])), 3), "n": len(b)})
    return out


def relations(close: pd.DataFrame, now: datetime) -> List[Dict[str, Any]]:
    """Relations usuelles (fiches, §8) mesurées sur 60 séances : une relation
    que la mesure contredit est signalée, et le macro-économiste l'ignore."""
    out = []
    for i, (a, b, sens) in enumerate(EXPECTED, 1):
        if a not in close or b not in close:
            continue
        c = _corr(ma.sessions(close[a]), ma.sessions(close[b]))
        if c is None:
            continue
        contradicted = (sens == "inverse" and c > 0.15) or (sens == "directe" and c < -0.15)
        out.append({"type": "relation", "id": f"RL-{i:03d}", "de": a, "vers": b, "sens": sens, "force": round(c, 2),
                    "fenetre_mesure": "60 séances", "derniere_mesure": now.date().isoformat(),
                    "contredite": contradicted})
    return out


def gaps(state: Dict[str, Any], analyses: Sequence[Dict[str, Any]], rel: Sequence[Dict[str, Any]],
         now: datetime) -> List[Dict[str, Any]]:
    """Lacunes (prompt, §14.2) : données qui manquent souvent, relations
    contredites, experts en échec dans un régime. Elles guident
    l'auto-formation (avec une IA) et la synthèse hebdomadaire."""
    out: Dict[str, Dict[str, Any]] = {}

    def add(sujet: str, origine: str, impact: int, urgence: int) -> None:
        lid = "LAC-" + "".join(ch for ch in sujet.lower() if ch.isalnum())[:40]
        out[lid] = {"type": "lacune", "id": lid, "sujet": sujet, "origine": origine, "impact": impact,
                    "urgence": urgence, "priorite": impact * urgence, "statut": "ouverte",
                    "cree_le": now.date().isoformat()}

    counts: Dict[str, int] = {}
    for a in analyses:
        for m in a["donnees_manquantes"]:
            counts[m] = counts.get(m, 0) + 1
    for m, n in counts.items():
        if n >= 3:
            add(f"donnée manquante : {m}", "donnee_manquante", 4, 3)
    for r in rel:
        if r["contredite"]:
            add(f"relation {r['de']} → {r['vers']} contredite par la mesure", "scorecard", 3, 3)
    for key, c in (state.get("scorecards") or {}).items():
        if key.startswith("expert:") and "|tous|" in key and c["n"] >= MIN_CARD and c["hits"] / c["n"] < 0.45:
            subject, _m, regime = key.split("|")
            add(f"{subject[7:]} en échec en régime {regime}", "scorecard", 4, 4)
    return sorted(out.values(), key=lambda x: -x["priorite"])


# ══════════════════════════════════════════════════════════════════════
# Le cycle quotidien
# ══════════════════════════════════════════════════════════════════════

def load_state(cache: str = CACHE) -> Dict[str, Any]:
    """La mémoire de l'analyste, que ses appelants réécrivent ensuite."""
    return autonomy.read_to_rewrite(os.path.join(cache, MEMORY_FILE))


def save_state(state: Dict[str, Any], cache: str = CACHE) -> None:
    os.makedirs(cache, exist_ok=True)
    autonomy.write_json(os.path.join(cache, MEMORY_FILE), state)


def _prune(state: Dict[str, Any], now: datetime) -> None:
    limit = (now - timedelta(days=KEEP_DAYS)).date().isoformat()
    for key in ("episodes", "previsions"):
        state[key] = [x for x in state.get(key) or [] if str(x.get("date", "")) >= limit]


def run(close: pd.DataFrame, now: datetime, state: Dict[str, Any], headlines: Optional[Sequence[str]] = None,
        events_book: Any = None, markets: Sequence[str] = CODES, min_alert: float = 0.65,
        cot_book: Any = None, enso_book: Any = None) -> Dict[str, Any]:
    """Une journée de l'analyste : post-mortem des épisodes échus, relations,
    analyses, épisodes, prévisions d'entraînement, lacunes ; rend la vue."""
    pm = post_mortem(state, close)
    rel = relations(close, now)
    contradicted = [f"{r['de']}>{r['vers']}" for r in rel if r["contredite"]]
    analyses = [a for a in (analyse(c, close, now, state, headlines, events_book, contradicted, min_alert,
                                    cot_book, enso_book)
                            for c in markets if c in MARKETS) if a]
    known = {e["id"] for e in state.get("episodes") or []}
    state.setdefault("episodes", []).extend(episode_of(a, now) for a in analyses
                                            if episode_of(a, now)["id"] not in known)
    calib = training(state, analyses, close, now)
    state["relations"] = rel
    state["lacunes"] = gaps(state, analyses, rel, now)
    _prune(state, now)
    return view_of(state, analyses, pm, calib, now)


def view_of(state: Dict[str, Any], analyses: Sequence[Dict[str, Any]], pm: Sequence[Dict[str, Any]],
            calib: Dict[str, Any], now: datetime) -> Dict[str, Any]:
    """Ce que montrent le panneau et Rachelle."""
    cards = state.get("scorecards") or {}
    overall = cards.get("signal:analyste|tous|tous") or {}
    experts = []
    for fam in FAMILIES:
        n = h = 0
        for key, c in cards.items():
            if key.startswith(f"expert:{fam}|tous|"):
                n += c["n"]
                h += c["hits"]
        if n:
            experts.append({"expert": fam, "n": n, "reussite": round(h / n, 3)})
    return {"day": now.date().isoformat(), "fetched_at": now.isoformat(timespec="seconds"),
            "analyses": list(analyses),
            "alertes": [a["marche"] for a in analyses if a["statut"] == "alerte"],
            "surveillance": [a["marche"] for a in analyses if a["statut"] == "surveillance"],
            "post_mortem": list(pm)[-30:], "calibration": calib,
            "bilan": {"episodes_notes": overall.get("n", 0),
                      "reussite": round(overall["hits"] / overall["n"], 3) if overall.get("n") else None,
                      "brier": round(overall["brier_sum"] / overall["brier_n"], 4) if overall.get("brier_n") else None,
                      "gain_moyen_R": round(overall["r_sum"] / overall["n"], 2) if overall.get("n") else None,
                      "facteur_calibration": round(calibration_factor(state), 2)},
            "experts": experts, "relations": state.get("relations") or [],
            "lacunes": (state.get("lacunes") or [])[:8], "ia": state.get("ia") or {"etat": "aucune IA configurée"}}


def headlines_of(memory: Any, now: datetime, days: int = 3) -> Optional[List[str]]:
    """Titres d'actualité des derniers jours, gardés par le noyau de savoir."""
    try:
        rows = memory.recent_docs(300)
    except Exception:
        return None                                     # noyau de savoir sans actualités : l'expert s'abstient
    since = (now - timedelta(days=days)).timestamp()
    return [str(r.get("title") or "") for r in rows if (r.get("ts") or 0) >= since and r.get("title")]


def books_of(memory: Any, now: datetime) -> Dict[str, Any]:
    """Ce que le noyau de savoir garde pour l'analyste : actualités des trois
    derniers jours, calendrier, positionnement des fonds (COT), climat (ENSO).
    Le cycle quotidien et la commande lisent les mêmes."""
    return {"headlines": headlines_of(memory, now), "events_book": memory.get(evenements.KEY),
            "cot_book": memory.get(cot.KEY), "enso_book": memory.get(enso.KEY)}


def due(book: Any, last_close: str) -> bool:
    """Une analyse par nouvelle séance des matières premières."""
    return not isinstance(book, dict) or book.get("last_close") != last_close


def refresh(memory: Any, now: datetime, multi_cache: str, cache: str = CACHE, markets: Sequence[str] = CODES,
            min_alert: float = 0.65) -> Dict[str, Any]:
    """Le cycle quotidien, appelé par le noyau de savoir après la lecture des
    cours : une fois par nouvelle séance. La vue est gardée sous « analyste »."""
    book = memory.get(KEY)
    close = ma.load(multi_cache, list(CODES) + list(SUPPORT))
    if close.empty or "or" not in close:
        return book if isinstance(book, dict) else {}
    last_close = str(ma.sessions(close["or"]).index[-1].date())
    if not due(book, last_close):
        return book
    state = load_state(cache)
    b = books_of(memory, now)
    heads = b["headlines"]
    v = run(close, now, state, heads, b["events_book"], markets, min_alert, b["cot_book"], b["enso_book"])
    # La partie IA : rien ne part sans IA configurée et activée (TG_ANALYSTE_IA).
    from . import analyste_ia
    v["ia"] = analyste_ia.daily(v, state, dict(os.environ), now, heads or [], close, cache, min_alert, markets)
    v["last_close"] = last_close
    v["tried_at"] = now.isoformat(timespec="seconds")
    save_state(state, cache)
    memory.put(KEY, v)
    return v


# ══════════════════════════════════════════════════════════════════════
# Rapport et commande
# ══════════════════════════════════════════════════════════════════════

STATUS_FR = {"alerte": "ALERTE", "surveillance": "surveillance", "rien": "rien", "suspendu": "suspendu"}


def _quand(q: str) -> str:
    """Heure d'une annonce (« 2026-12-23T13:30 », en UTC) écrite pour
    l'utilisateur : « 23/12/2026 à 13:30 UTC » ; un texte reste tel quel."""
    w = jour_heure(q)
    return f"{w} UTC" if w != q and " à " in w else w


def report(a: Dict[str, Any]) -> str:
    """Le rapport pour Rachelle (prompt, §9.2), en français simple."""
    main = a["resume_humain"]
    lines = [f"{a['nom'].upper()} — {jour(a['date_cours'])}", f"EN UNE PHRASE : {main}",
             f"RÉGIME : {REGIME_FR[a['regime']]} ; statut {STATUS_FR[a['statut']]}",
             f"SCÉNARIOS : principal ({_num(a['probabilite'] * 100, 0)} %) / alternatif : {a['scenario_alternatif']} / "
             f"rupture : {a['scenario_rupture']}",
             "À SURVEILLER : " + "; ".join(f"{x['quoi']} ({_quand(x['quand'])})" for x in a["a_surveiller"][:4]),
             f"CONFIANCE : {a['confiance']}" + (f", {a['desaccords']}" if a["desaccords"] else ""),
             "CE QUI ME FERAIT CHANGER D'AVIS : " + "; ".join(f"{k} : {v}" for k, v in a["changerait_d_avis"].items())]
    if a["contre_arguments"]:
        lines.append("RAISONS D'AVOIR TORT : " + "; ".join(a["contre_arguments"]))
    return "\n".join(lines)


def render(v: Dict[str, Any]) -> str:
    """Texte de la commande : chaque marché, puis le bilan."""
    if not v.get("analyses"):
        return "Analyste : pas encore d'analyse (elle suit la lecture quotidienne des cours)."
    lines = ["Analyste des matières premières — " + (f"séance du {jour(v['last_close'])}" if v.get("last_close")
                                                       else f"analyse du {jour(v['day'])}")]
    for a in sorted(v["analyses"], key=lambda x: -x["probabilite"]):
        lines.append(f"  {a['nom']:<16} {STATUS_FR[a['statut']]:<13} {a['direction']:<9} "
                     f"{_num(a['probabilite'] * 100, 0):>3} %  {REGIME_FR[a['regime']]}")
    b, c = v.get("bilan") or {}, v.get("calibration") or {}
    lines.append(f"Bilan : {b.get('episodes_notes', 0)} épisodes notés"
                 + (f", réussite {_num(b['reussite'] * 100, 0)} %, Brier {_num(b['brier'], 3)}" if b.get("reussite") is not None
                    else ""))
    lines.append(f"Entraînement : {c.get('notees', 0)} prévisions notées, {c.get('en_attente', 0)} en attente"
                 + (f", Brier {_num(c['brier'], 3)} (taux de base {_num(c['brier_base'], 3)})" if c.get("brier") is not None
                    else ""))
    contra = [r for r in v.get("relations") or [] if r["contredite"]]
    if contra:
        lines.append("Relations contredites par la mesure : " + ", ".join(f"{r['de']}→{r['vers']} ({_num(r['force'], 2)})"
                                                                          for r in contra))
    lines.append("Information seulement : aucun ordre ; la règle du bot ne change pas.")
    return "\n".join(lines)


def _saved_books(now: datetime) -> Dict[str, Any]:
    """Les carnets du noyau de savoir de ce PC, pour la commande ; rien s'il
    est illisible (l'analyse se fait alors sans eux, comme avant)."""
    try:
        memory = savoir.Memory(load_guard_config_from_env().savoir_db or savoir.DEFAULT_DB)
    except Exception:                        # base absente ou illisible : analyse sans ces carnets
        return {}
    try:
        return books_of(memory, now)
    finally:
        memory.close()


def main(argv: Optional[Sequence[str]] = None) -> int:
    """La commande : l'analyse du moment (rien n'est gardé), « lire » (gardée
    dans la mémoire), le rapport d'un marché, ou la partie IA (« ia »)."""
    ap = argparse.ArgumentParser(prog="trendguard_bot.py analyste", description=__doc__.split("\n\n")[0])
    ap.add_argument("action", nargs="?", default="etat",
                    help="etat (défaut), lire (analyse maintenant), un marché, ou ia [etat | <tâche> <demande>]")
    ap.add_argument("--data", default=os.path.join(v29.FILES_DIR, "data_multi"))
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["ia"]:
        from . import analyste_ia
        return analyste_ia.main(raw[1:])
    args = ap.parse_args(raw)
    now = datetime.now(timezone.utc)
    close = ma.load(args.data, list(CODES) + list(SUPPORT))
    if close.empty:
        print("Aucun cours des matières premières : lancez d'abord la lecture des marchés (noyau de savoir).")
        return 1
    state = load_state()
    b = _saved_books(now)
    if args.action in MARKETS:
        a = analyse(args.action, close, now, state, b.get("headlines"), b.get("events_book"),
                    cot_book=b.get("cot_book"), enso_book=b.get("enso_book"))
        print(report(a) if a else f"{args.action} : historique trop court")
        return 0
    v = run(close, now, state if args.action == "lire" else json.loads(json.dumps(state)), b.get("headlines"),
            b.get("events_book"), cot_book=b.get("cot_book"), enso_book=b.get("enso_book"))
    if args.action == "lire":
        save_state(state)
    print(render(v))
    return 0
