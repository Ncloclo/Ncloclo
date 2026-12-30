"""
L'historique du laboratoire (docs/TECHNIQUES.md) : ouvertures et clôtures de chaque
marché depuis 1999, clôtures et volumes des cryptos depuis 2017, et ce que coûte
un ordre. L'étude (research/techniques.py) et le laboratoire en service
(laboratoire.py) lisent les mêmes fichiers, de la même façon.
"""

from __future__ import annotations

import csv
import json
import os
import time
import urllib.parse
from datetime import datetime, timezone
from functools import lru_cache
from typing import Callable, Dict, List, Tuple

import numpy as np
import pandas as pd

from . import acces
from . import cryptos as cr
from . import labo_epreuves as le
from . import labo_moteur as lm
from . import multi_actifs as ma
from . import trend_strategy as ts
from .market_watch import http_get

SINCE = 915_148_800                  # 01/01/1999
SEARCH, FIRST, SECOND = ("2000-01-01", "2017-12-31"), ("2018-01-01", "2022-12-31"), "2023-01-01"
SPIKE, BACK = 12.0, 0.25             # clôture isolée : si loin de la veille, et revenue le lendemain
# Des taux bien plus hauts que ceux du dollar : tenir la position coûterait chaque nuit plus que la tendance ne rapporte.
DEAR = frozenset({"fx_try", "eurtry", "fx_zar", "fx_mxn", "fx_huf"})
FUND = "fonds_"                      # l'historique du fonds qui suit une matière première
ALL_COINS = "crypto_toutes"          # premier passage de l'étude : toutes les cryptos, au lieu des plus échangées


def _save(symbol: str, path: str) -> None:
    """L'historique d'un symbole de Yahoo dans un fichier : ouverture, plus haut,
    plus bas, clôture, volume."""
    raw = json.loads(http_get(ma.CHART.format(sym=urllib.parse.quote(symbol), p1=SINCE, p2=int(time.time())), timeout=30))
    res = raw["chart"]["result"][0]
    off, q = int(res["meta"].get("gmtoffset") or 0), res["indicators"]["quote"][0]
    rows = {datetime.fromtimestamp(int(t) + off, timezone.utc).date().isoformat(): (o or "", h or "", low or "", c, v or 0)
            for t, o, h, low, c, v in zip(res["timestamp"], q["open"], q["high"], q["low"], q["close"], q["volume"]) if c and c > 0}
    if len(rows) < 100:
        raise ValueError(f"{len(rows)} séances")
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["date", "open", "high", "low", "close", "volume"])
        w.writerows([day, *row] for day, row in sorted(rows.items()))


def download(folder: str, told: Callable[[int, int], None] = lambda done, total: None) -> List[str]:
    """Chaque marché hors cryptos depuis 1999, et le fonds de chaque matière
    première ; un fichier déjà là n'est pas relu. Rend ce qui manque. `told` :
    combien sont lus, sur combien."""
    os.makedirs(folder, exist_ok=True)
    wanted = {c: ma.SYMBOL[c] for c in acces.codes() if c in ma.SYMBOL}
    wanted.update({FUND + c: acces.reference(c).symbol for c in wanted if acces.section_of(c) == "commodities" and acces.reference(c).kind == "fonds"})
    lost = []
    for n, (name, symbol) in enumerate(wanted.items()):
        told(n, len(wanted))
        path = os.path.join(folder, name + ".csv")
        if os.path.exists(path):
            continue
        try:
            _save(symbol, path)
        except (OSError, ValueError, KeyError, TypeError, IndexError) as e:
            lost.append(f"{name} ({type(e).__name__})")
        time.sleep(1.0)
    return lost


def cleaned(close: pd.Series) -> pd.Series:
    """Sans les clôtures isolées et fausses : très loin de la veille, et revenues
    le lendemain."""
    move, usual = close.pct_change(), close.pct_change().abs().rolling(250, min_periods=20).median().bfill()
    after = close.shift(-1) / close.shift(1) - 1
    bad = (move.abs() > np.maximum(0.05, SPIKE * usual)) & (after.abs() < BACK * move.abs())
    return close[~bad]


def prices(folder: str, code: str) -> Tuple[pd.Series, pd.Series]:
    """Clôtures et ouvertures d'une valeur. Une matière première : son contrat,
    puis, dès qu'il existe, le fonds que l'on achète vraiment (il perd ce que
    coûte de renouveler le contrat : 25 % par an pour le gaz)."""
    def read(name: str) -> pd.DataFrame:
        raw = pd.read_csv(os.path.join(folder, name + ".csv"), parse_dates=["date"], index_col="date").tz_localize("UTC").astype(float)
        close = cleaned(raw["close"].dropna())
        return raw.loc[close.index, ["open", "close"]]
    own = read(code)
    if os.path.exists(os.path.join(folder, FUND + code + ".csv")):
        fund = read(FUND + code)
        before = own[own.index < fund.index[0]]
        if len(before):
            fund = pd.concat([before * (fund["close"].iloc[0] / own["close"].asof(fund.index[0])), fund])
        own = fund
    return own["close"], own["open"]


def others(folder: str) -> Dict[str, Tuple[Dict[str, pd.Series], Dict[str, pd.Series], Dict[str, float]]]:
    """Par section : clôtures, ouvertures, coût d'un ordre. Seulement ce qui
    s'achète quelque part (acces.py)."""
    out: Dict[str, Tuple[Dict[str, pd.Series], Dict[str, pd.Series], Dict[str, float]]] = {}
    for code in acces.codes():
        access = acces.reference(code)
        if not access.kind or code in DEAR or not os.path.exists(os.path.join(folder, code + ".csv")):
            continue
        p = acces.params_at(access, ts.TrendParams())
        closes, opens, costs = out.setdefault(acces.section_of(code), ({}, {}, {}))
        closes[code], opens[code] = prices(folder, code)
        costs[code] = p.fee + p.slippage
    return out


@lru_cache(maxsize=1)
def bench(name: str, ohlc: str, cryptos: str) -> le.Bench:
    """Une section prête à être éprouvée, avec ses trois époques."""
    if name not in (acces.CRYPTO, ALL_COINS):
        c, o, k = others(ohlc)[name]
        sec = lm.build(name, c, k, o)
        return le.Bench(sec, [le.Epoch("recherche", *SEARCH), le.Epoch("2018-2022", *FIRST), le.Epoch("depuis 2023", SECOND, last_day(sec))])
    names = sorted(f[:-4] for f in os.listdir(cryptos) if f.endswith(".csv") and f[:-4].upper() not in cr.EXCLUDED)
    close, volume = ts.load_coinmetrics(cryptos, names)
    closes = {a: close[a].dropna() for a in close.columns if close[a].notna().sum() > 300}
    p = ts.TrendParams()
    sec = lm.build(name, closes, {a: p.fee + p.slippage for a in closes}, volumes={a: volume[a] for a in closes}, leader="btc",
                   most=lm.TRADED if name == acces.CRYPTO else 0)
    even = np.arange(len(closes)) % 2 == 0
    return le.Bench(sec, [le.Epoch("recherche", *FIRST, even), le.Epoch("2018-2022", *FIRST, ~even), le.Epoch("depuis 2023", SECOND, last_day(sec))])


def last_day(sec: lm.Section) -> str:
    return str(sec.days[-1].strftime("%Y-%m-%d"))
