"""
Suivi quotidien de vos sections, en argent fictif (docs/SECTIONS.md).

Une fois par jour, après la clôture de minuit UTC, avec le noyau de savoir :

  1. les bougies journalières de toutes les cryptos de Binance (cryptos.py,
     cours publics) sont complétées dans `data_sections/` ; les autres marchés
     sont ceux que le suivi quotidien vient de lire (multi_actifs.py) ;
  2. chaque valeur reçoit sa ligne : cours, variations et tendance
     (catalogue.py), où elle s'achète, ce que dit la règle, et le capital
     minimum qu'elle demande (capital_minimum.py) ;
  3. votre portefeuille fictif est rejoué depuis le premier jour de l'essai,
     une poche séparée et égale par section ouverte (sections_rejeu.py).

Rejouer plutôt que tenir des comptes : le résultat est exactement celui de la
règle, et un cours corrigé après coup corrige aussi le passé. Aucun ordre réel
ne part d'ici, et le bot ne lit rien de ce module.
"""

from __future__ import annotations

import os
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

import v29

from . import acces, autonomy, catalogue, sections
from . import capital_minimum as cm
from . import cryptos as cr
from . import diagnostics as dg
from . import multi_actifs as ma
from . import sections_rejeu as sr
from . import trend_strategy as ts
from .market_watch import cadence_due, last_try, refresh_book, site_error

KEY = "sections"                     # méta du noyau de savoir
CACHE = "data_sections"
DAYS = 990                           # première lecture, en une requête : la règle (250 séances) et un an de recul
GAP_DAYS = 7                         # crypto non relue : son dernier cours gardé ces jours-là, pas un retrait
READ_AFTER = (0, 10)                 # heure UTC : la bougie d'hier est close, le bot a déjà décidé
RETRY_HOURS, TRIES = 1, 3            # lecture ratée : après une heure ; cryptos manquantes : trois essais au plus
FILTERS_DAYS = 7                     # minimums d'ordre et liste des cryptos de Binance, relus chaque semaine
READERS = 4                          # cryptos lues en même temps (Binance permet cent fois plus)
CURVE_POINTS = 180
CLOSED = 40                          # trades clos montrés, les plus récents
ARCHIVES = 10                        # essais terminés montrés, les plus récents

Get = Callable[[str], bytes]
Fetch = Callable[[List[str], str, datetime], Tuple[pd.DataFrame, pd.DataFrame, Dict[str, str]]]


# ---------- Lectures ----------

def _public() -> Fetch:
    """Les bougies publiques de Binance, par une seule connexion."""
    exchange = v29.PublicKlines()
    return lambda bases, since, now: dg.fetch_daily_history(exchange, bases, since=since, now=now)


def read_candles(cache: str, cryptos: Sequence[str], now: datetime, fetch: Optional[Fetch] = None) -> Dict[str, str]:
    """Complète le fichier de chaque crypto (clôture et volume du jour, format
    des autres historiques) : 990 jours la première fois, puis ce qui manque.
    La dernière bougie gardée est relue. Rend {crypto : panne}."""
    os.makedirs(cache, exist_ok=True)
    own = threading.local()                          # une connexion par fil

    def one(a: str) -> Dict[str, str]:
        path = os.path.join(cache, f"{a}.csv")
        kept = pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()
        since = str(kept["time"].iloc[-1]) if len(kept) else (now - timedelta(days=DAYS)).date().isoformat()
        if since >= (now - timedelta(days=1)).date().isoformat():
            return {}                                # déjà à jour
        if not hasattr(own, "fetch"):
            own.fetch = fetch or _public()
        close, volume, failed = own.fetch([a], since, now)
        if a in close.columns:
            new = pd.DataFrame({"time": close.index.strftime("%Y-%m-%d"), "PriceUSD": close[a].values,
                                "volume_reported_spot_usd_1d": volume[a].values})
            rows = pd.concat([kept, new]) if len(kept) else new
            autonomy.write_text(path, rows.drop_duplicates("time", keep="last").to_csv(index=False, lineterminator="\n"))
        return dict(failed)
    with ThreadPoolExecutor(READERS) as pool:
        return {a: why for failed in pool.map(one, cryptos) for a, why in failed.items()}


def closes(path: str) -> pd.Series:
    """Les clôtures gardées d'une crypto (un fichier de `read_candles`) ; vide
    s'il n'existe pas."""
    if not os.path.exists(path):
        return pd.Series(dtype=float)
    kept = pd.read_csv(path, usecols=["time", "PriceUSD"], parse_dates=["time"])
    s = kept.set_index("time")["PriceUSD"].astype(float).tz_localize("UTC")
    return s[s > 0]


def read_lists(book: Dict[str, Any], cryptos: Sequence[str], now: datetime, get: Get) -> None:
    """Relit chaque semaine, ou pour une crypto nouvelle dans les réglages,
    l'ordre minimum de chaque paire utile et la liste de toutes les cryptos de
    Binance (« names » : {crypto : nom}). Une panne garde les derniers lus."""
    asked = sorted({a.upper() for a in cryptos} | set(acces.TOKENS.values()))
    if book.get("names") and set(asked) <= set(book.get("filters_asked") or []) and not cadence_due(
            {"day": book.get("filters_day")}, now.date().isoformat(), FILTERS_DAYS):
        return
    try:
        found = acces.read_filters(get)
        book["names"] = cr.listed(found, get(cr.ASSETS_URL))
    except Exception as e:                           # la règle garde 5 USDT, son minimum d'origine
        book["filters_error"] = site_error(e)
        return
    useful = {*asked, *(a.upper() for a in book["names"])}
    book.update(filters={s: found[s] for s in sorted(useful) if s in found}, filters_asked=asked, filters_error="",
                filters_day=now.date().isoformat())


def followed(book: Any, cryptos: Sequence[str]) -> List[str]:
    """Toutes les cryptos suivies : celles que Binance échange et celles du bot."""
    names = (book.get("names") if isinstance(book, dict) else None) or {}
    return sorted({*names, *(a.lower() for a in cryptos)})


# ---------- Portefeuille fictif ----------

def _at(rows: Sequence[Dict[str, Any]], day: str) -> Dict[str, Any]:
    """La ligne en vigueur ce jour-là (la première avant toute autre)."""
    return next((r for r in reversed(rows) if r["day"] <= day), rows[0])


def _chosen(frame: sr.Frame, trial: Dict[str, Any], universes: Sequence[Dict[str, Any]]) -> sr.Chosen:
    """Les marchés que votre choix permettait d'acheter, jour par jour. Une
    crypto cotée depuis peu n'y change rien : la règle attend 250 jours."""
    days = [d.date().isoformat() for d in frame.index]
    every = [k.removesuffix(acces.QUOTE) for k, m in frame.markets.items() if m.section == acces.CRYPTO]
    memo: Dict[Tuple[str, str], Any] = {}

    def chosen(i: int) -> Any:
        choice, universe = _at(trial["choices"], days[i]), _at(universes, days[i])
        key = (choice["day"], universe["day"])
        if key not in memo:
            memo[key] = sections.wanted(choice, universe["cryptos"], every)
        return memo[key]
    return chosen


def _held(frame: sr.Frame, section: str, r: ts.PortfolioResult, total: float) -> List[Dict[str, Any]]:
    """Les positions d'une poche à la dernière clôture."""
    out = []
    for key, h in sorted(r.holdings.items()):
        price = float(frame.cols[key]["close"][-1])
        code = key.removesuffix(acces.QUOTE)
        out.append({"key": key, "code": code, "section": section, "name": cm.name_of(key), "entry": h.entry,
                    "stop": h.stop, "price": price, "since": str(pd.Timestamp(h.entry_date).date()),
                    "pnl_pct": (price / h.entry - 1) * 100, "r": (price - h.entry) * h.qty / h.risk_quote,
                    "weight_pct": h.qty * price / total * 100 if total > 0 else 0.0})
    return out


def _closed(section: str, r: ts.PortfolioResult) -> List[Dict[str, Any]]:
    """Les trades clos d'une poche : achat, vente, résultat."""
    return [{"key": t["asset"], "code": t["asset"].removesuffix(acces.QUOTE), "section": section, "name": cm.name_of(t["asset"]),
             "since": str(pd.Timestamp(t["entry_date"]).date()), "until": str(pd.Timestamp(t["exit_date"]).date()),
             "entry": t["entry"], "exit": t["exit"], "pnl": t["pnl"], "pnl_pct": (t["exit"] / t["entry"] - 1) * 100,
             "r": t["r"], "reason": t["reason"]} for t in r.trades]


def _thin(equity: pd.Series) -> List[List[Any]]:
    """La courbe du panneau : au plus CURVE_POINTS points, le dernier compris."""
    step = max(1, -(-len(equity) // CURVE_POINTS))
    s = equity.iloc[::-1].iloc[::step].iloc[::-1]
    return [[d.date().isoformat(), round(float(v), 2)] for d, v in s.items()]


def follow(frame: sr.Frame, trial: Dict[str, Any], universes: Sequence[Dict[str, Any]],
           p: Optional[ts.TrendParams] = None) -> Dict[str, Any]:
    """Le résultat d'un essai (sections.trials) à sa dernière clôture : valeur,
    pire baisse, BTC conservé sur les mêmes jours, poche par poche, positions,
    trades clos.
    `until` vide : sa première clôture n'est pas encore venue."""
    last = frame.index[-1].date().isoformat()
    until = min(trial["end"] or last, last)
    capital = float(trial["capital"])
    out: Dict[str, Any] = {"start": trial["start"], "end": trial["end"], "capital": capital,
                           "sections": list(trial["sections"])}
    if until < trial["start"]:
        return dict(out, until="", equity=capital, return_pct=0.0, trades=0, positions=[], closed=[], pockets=[], curve=[])
    parts = sr.pocket_parts(frame, trial["start"], until, capital, _chosen(frame, trial, universes),
                            trial["sections"], p)
    equity = pd.concat([r.equity for r in parts.values()], axis=1).sum(axis=1)
    total = float(equity.iloc[-1])
    btc = pd.Series(frame.cols["btc" + acces.QUOTE]["close"], index=frame.index).loc[equity.index].dropna()
    pockets, positions, closed = [], [], []
    for section, r in parts.items():
        value, start = float(r.equity.iloc[-1]), capital / len(parts)
        held = _held(frame, section, r, total) if until == last else []
        positions += held
        closed += _closed(section, r)
        pockets.append({"section": section, "equity": value, "return_pct": (value / start - 1) * 100,
                        "positions": len(r.holdings), "trades": len(r.trades), "r": sum(t["r"] for t in r.trades)})
    return dict(out, until=until, equity=total, return_pct=(total / capital - 1) * 100,
                drawdown_pct=float((equity / equity.cummax().clip(lower=capital) - 1).min() * 100),
                btc_pct=float(btc.iloc[-1] / btc.iloc[0] - 1) * 100 if len(btc) else None,
                trades=len(closed), positions=positions, pockets=pockets, curve=_thin(equity),
                closed=sorted(closed, key=lambda t: t["until"], reverse=True)[:CLOSED])


def _universes(book: Dict[str, Any], cryptos: List[str], day: str) -> List[Dict[str, Any]]:
    """La liste datée des cryptos du bot : la changer dans les réglages ne
    réécrit pas les jours d'avant."""
    rows = list(book.get("universes") or [])
    if rows and rows[-1]["cryptos"] == cryptos:
        return rows
    return [r for r in rows if r["day"] < day] + [{"day": day, "cryptos": cryptos}]


def compute(book: Dict[str, Any], history: Sequence[sections.Choice], cryptos: List[str], unread: Dict[str, str],
            cache: str, markets: str) -> None:
    """Remplit le carnet : le tableau de toutes les valeurs, l'essai en cours et
    les essais terminés."""
    universes, shown = book["universes"], set(followed(book, cryptos))
    close, volume = ts.load_coinmetrics(cache, book["read"])
    for a in set(unread) & set(close.columns):
        close[a] = close[a].ffill(limit=GAP_DAYS)
    others = ma.load(markets, acces.codes())
    frame = sr.build(close, volume, others)
    table = [r for r in cm.rows(frame, book.get("filters")) if r["section"] != acces.CRYPTO or r["code"] in shown]
    table = catalogue.complete(table, close, volume, others, book.get("names") or {})
    done = [follow(frame, t, universes) for t in sections.trials(history, book["since"])]
    open_now = [t for t in done if t["end"] is None]
    book.update(day=frame.index[-1].date().isoformat(), choices=list(history),
                table=table, trial=open_now[-1] if open_now else None,
                archives=[{k: v for k, v in t.items() if k not in ("curve", "positions", "closed")}
                          for t in done if t["end"] is not None and t["until"]][-ARCHIVES:])


# ---------- Cadence ----------

def due(book: Any, now: datetime, seen: Optional[Dict[str, str]] = None) -> bool:
    """À refaire : une fois par jour, quand la bougie d'hier est close ; tout de
    suite si votre choix a changé ou si les autres marchés ont été relus
    (`seen` : l'heure de chacun) ; une heure après une panne ou des cryptos
    manquantes."""
    when = last_try(book)
    if when is None:
        return True
    hours = (now - when).total_seconds() / 3600
    if book.get("error"):
        return hours >= RETRY_HOURS
    if seen is not None and seen != book.get("seen"):
        return True
    if not book.get("names"):                        # carnet d'avant le catalogue, ou liste de Binance pas encore lue
        return hours >= RETRY_HOURS or not book.get("filters_error")
    if str(book.get("day") or "") < (now - timedelta(days=1)).date().isoformat():
        return (now.hour, now.minute) >= READ_AFTER
    return bool(book.get("unread")) and int(book.get("tries") or 0) < TRIES and hours >= RETRY_HOURS


def refresh(memory: Any, now: datetime, gcfg: Any, cache: str, markets: str, get: Get,
            fetch: Optional[Fetch] = None, force: bool = False) -> Dict[str, Any]:
    """La lecture du jour, dans le carnet du noyau de savoir (KEY). `cache` :
    les bougies des cryptos ; `markets` : l'historique des autres marchés. Une
    panne est notée, jamais bloquante : le dernier résultat reste affiché."""
    told, before = sections.read_choices(gcfg), memory.get(KEY) or {}
    cryptos = [a.lower() for a in gcfg.universe]
    history = (before.get("choices") or []) if told["unreadable"] else told["history"]
    seen = {"choice": str(sections.current(history).get("at") or ""),
            "markets": str((memory.get(ma.KEY) or {}).get("tried_at") or "")}

    def read(book: Dict[str, Any]) -> None:
        yesterday, day = (now - timedelta(days=1)).date().isoformat(), book.get("day")
        book["since"] = book.get("since") or now.date().isoformat()
        book["universes"] = _universes(book, cryptos, yesterday)
        read_lists(book, cryptos, now, get)
        listed = followed(book, cryptos)
        # Une crypto retirée de Binance reste dans le passé des essais : ses bougies gardées servent encore.
        book["read"] = sorted({"btc", *listed, *(book.get("read") or [])}.union(*(u["cryptos"] for u in book["universes"])))
        failed = read_candles(cache, book["read"], now, fetch)
        unread = {a: why for a, why in failed.items() if a in listed}
        if "btc" in unread:
            raise ValueError(f"bougies du bitcoin illisibles ({unread['btc']})")
        compute(book, history, cryptos, unread, cache, markets)
        if book["day"] < yesterday:
            raise ValueError("la bougie d'hier n'est pas encore publiée")
        book.update(error="", seen=seen, unread=sorted(unread),
                    tries=int(book.get("tries") or 0) + 1 if day == book["day"] else 0)
    return refresh_book(memory, KEY, now, lambda book, when: due(book, when, seen), read, force)
