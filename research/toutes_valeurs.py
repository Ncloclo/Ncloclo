#!/usr/bin/env python3
"""
Toutes les valeurs : que donne la règle du bot quand on lui en laisse acheter
beaucoup plus ? Étude reproductible (docs/TOUTES_LES_VALEURS.md).

Demande de l'utilisateur (24/12/2026) : « le maximum de cryptos », et la même
chose pour les devises, matières premières, indices, actions et obligations.
Trois questions, avec la règle et ses paramètres gelés, sans rien régler :

  1. combien de cryptos ? Chaque jour, seules les N plus échangées de Binance
     (volume moyen des 30 derniers jours, connu ce jour-là) sont achetables. Les
     listes du bot (21, puis 46 cryptos) ont été choisies après coup : elles
     sont montrées à côté, et leur passé est flatté ;
  2. section par section, chacune seule dans sa poche : les marchés étudiés
     avant (docs/SECTIONS_ETUDE.md) contre toutes les valeurs qui s'achètent ;
  3. les six poches ensemble : étudiés contre tous.

Honnêteté : les premiers chiffres de la question 1 ont été vus le 24/12/2026
avant l'écriture de ce fichier. L'étude décrit, elle ne choisit pas : aucun
nombre n'est retenu parce qu'il a le meilleur passé, la règle et la liste du bot
ne changent pas d'elles-mêmes. BTC conservé sans rien faire sert de repère.

  python -m research.toutes_valeurs --telecharger     # la première fois : toutes les cryptos de Binance (90 s)
  python -m research.toutes_valeurs                   # l'étude
"""

from __future__ import annotations

import os
import sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

import v29
from research.commun import study_args, write_report
from trendguard import acces, sections
from trendguard import cryptos as cr
from trendguard import diagnostics as dg
from trendguard import multi_actifs as ma
from trendguard import sections_rejeu as sr
from trendguard import trend_strategy as ts
from trendguard.config import LIVE_UNIVERSE_DEFAULT
from trendguard.market_watch import http_get
from trendguard.texte import fr, jour

SIZES = (5, 10, 15, 20, 30, 40, 50, 75, 100, 150, 0)      # 0 : toutes
BOT = tuple(a.lower() for a in LIVE_UNIVERSE_DEFAULT)
# Les 25 autres de docs/UNIVERS_CRYPTO.md (24/11/2026).
MORE = ("sol near pepe hype ena sui mmt prom wld zro inj tao avax lista sahara wlfi fet pump qnt arb one hbar "
        "mubarak trump atm").split()
HOLES = ("vn_vn30",)                 # trois ans sans cours chez Yahoo
CAPITAL = 10_000.0
Cell = Dict[str, float]
Job = Tuple[str, Tuple[str, ...], str, str]               # (« rang:20 », « etudies » ou « tous », sections, début, fin)


def download(cache: str) -> int:
    """Tout l'historique journalier de chaque crypto de Binance, une fois."""
    os.makedirs(cache, exist_ok=True)
    names = cr.listed(acces.read_filters(lambda url: http_get(url, 60)), http_get(cr.ASSETS_URL, 60))
    todo = [a for a in names if not os.path.exists(os.path.join(cache, f"{a}.csv"))]

    def work(chunk: List[str]) -> None:
        exchange = v29.PublicKlines()
        for a in chunk:
            close, volume, _errors = dg.fetch_daily_history(exchange, [a], since="2017-07-01")
            if a in close.columns:
                pd.DataFrame({"time": close.index.strftime("%Y-%m-%d"), "PriceUSD": close[a].values,
                              "volume_reported_spot_usd_1d": volume[a].values}).to_csv(
                    os.path.join(cache, f"{a}.csv"), index=False, lineterminator="\n")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(work, [todo[i::4] for i in range(4)]))
    return len(todo)


def load(cache: str, cryptos: str) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Toutes les cryptos (clôtures, volumes) et les autres valeurs qui
    s'achètent quelque part, arrêtées au même jour."""
    names = sorted(f[:-4] for f in os.listdir(cryptos) if f.endswith(".csv") and f[:-4].upper() not in cr.EXCLUDED)
    close, volume = ts.load_coinmetrics(cryptos, names)
    others = ma.load(cache, [c for c in acces.codes() if acces.reference(c).kind and c not in HOLES])
    end = min(close.index[-1], others.index[-1])
    return close.loc[:end], volume.loc[:end], others.loc[:end]


def ranks(frame: sr.Frame) -> Tuple[List[str], np.ndarray]:
    """(cryptos, rang de chacune chaque jour) par volume moyen sur 30 jours."""
    keys = [k for k, m in frame.markets.items() if m.section == acces.CRYPTO]
    traded = np.array([frame.cols[k]["vol30"] for k in keys])
    traded = np.where(np.isfinite(traded), traded, -1.0)
    rank = (-traded).argsort(axis=0).argsort(axis=0)
    return keys, np.where(traded > 0, rank, len(keys))


_FRAME: Optional[sr.Frame] = None    # un par processus : construit une fois
_RANKS: Any = None


def _start(cache: str, cryptos: str) -> None:
    global _FRAME, _RANKS
    _FRAME = sr.build(*load(cache, cryptos))
    _RANKS = ranks(_FRAME)


def allowed(frame: sr.Frame, ranked: Tuple[List[str], np.ndarray], name: str) -> sr.Chosen:
    """Les marchés achetables chaque jour : « rang:N » (les N cryptos les plus
    échangées), « bot21 », « bot46 », « etudies » ou « tous »."""
    if name.startswith("rang:"):
        keys, rank = ranked
        n = int(name[5:]) or len(keys)
        return lambda i: frozenset(keys[k] for k in np.flatnonzero(rank[:, i] < n))
    if name in ("bot21", "bot46"):
        some = frozenset(a + acces.QUOTE for a in (BOT if name == "bot21" else (*BOT, *MORE)))
    else:
        some = _members(frame, name == "etudies")
    return lambda _i: some


def _members(frame: sr.Frame, studied: bool) -> FrozenSet[str]:
    known = {sections.key_of(k, c) for k, _n in acces.SECTIONS for c in sections.studied(k, (*BOT, *MORE))}
    return frozenset(k for k in frame.markets if not studied or k in known)


def _job(job: Job) -> Cell:
    assert _FRAME is not None
    name, names, start, end = job
    chosen = allowed(_FRAME, _RANKS, name)
    r = sr.pockets(_FRAME, start, end, CAPITAL, chosen, names)
    m = r.metrics
    trades = int(m.get("trades", 0))
    return {"total": m.get("total_return_pct", 0.0), "cagr": m.get("cagr_pct", 0.0), "dd": m.get("max_dd_pct", 0.0),
            "calmar": m.get("calmar", 0.0), "trades": trades, "r": sum(t["r"] for t in r.trades) / trades if trades else 0.0}


def _cells(cells: Sequence[Cell]) -> str:
    return " | ".join(f"{fr(c['total'], '+,.0f')} % | {fr(c['dd'], '.0f')} % | {fr(c['calmar'], '.2f')} | {int(c['trades'])}"
                      for c in cells)


def _size(n: int) -> str:
    return "Toutes" if not n else f"Les {n} plus échangées"


def _count_part(data: Dict[str, Any], head: str) -> List[str]:
    lines = ["## Combien de cryptos ?", "",
             "Cryptos seules. Chaque jour, seules les plus échangées de Binance ce jour-là sont achetables (régime du "
             "bitcoin, 250 jours d'historique et 5 M$ échangés par jour, comme pour le bot).", "",
             f"| Cryptos achetables | {head} |", "|---|" + "---|" * 12]
    lines += [f"| {_size(n)} | {_cells(data['rank'][n])} |" for n in SIZES]
    return lines + [f"| Les 21 du bot (choisies après coup) | {_cells(data['bot21'])} |",
                    f"| Les 46 étudiées (choisies après coup) | {_cells(data['bot46'])} |", ""]


def _sections_part(data: Dict[str, Any], head: str) -> List[str]:
    lines = ["## Section par section", "",
             "Chaque section seule, avec sa poche. « Étudiés » : les marchés de `docs/SECTIONS_ETUDE.md` (cryptos : les 46) ; "
             "« Tous » : toutes les valeurs suivies qui s'achètent quelque part.", "",
             f"| Section | Marchés | {head} |", "|---|---|" + "---|" * 12]
    for key, name in acces.SECTIONS:
        for word, which in (("Étudiés", "etudies"), ("Tous", "tous")):
            lines.append(f"| {name} | {word} ({data['count'][which][key]}) | {_cells(data['section'][which][key])} |")
    lines += ["", "Par trade, en R (1 R : ce que l'achat risquait) :", "",
              "| Section | Étudiés : 2018-2022 | depuis 2023 | Tous : 2018-2022 | depuis 2023 |", "|---|---|---|---|---|"]
    for key, name in acces.SECTIONS:
        cells = [data["section"][w][key][k]["r"] for w in ("etudies", "tous") for k in (0, 1)]
        lines.append(f"| {name} | " + " | ".join(f"{fr(x, '+.2f')} R" for x in cells) + " |")
    return lines + [""]


def _pockets_part(data: Dict[str, Any], head: str) -> List[str]:
    lines = ["## Les poches ensemble", "", "Une poche égale par section, jamais rééquilibrée.", "",
             f"| Portefeuille | {head} |", "|---|" + "---|" * 12]
    for label, key in (("Cinq sections, sans les actions : étudiés", ("etudies", 5)), ("Cinq sections, sans les actions : tous", ("tous", 5)),
                       ("Six sections : étudiés", ("etudies", 6)), ("Six sections : tous", ("tous", 6))):
        lines.append(f"| {label} | {_cells(data['pockets'][key])} |")
    return lines + [f"| BTC conservé sans rien faire | {data['btc']} |", ""]


def _reading(data: Dict[str, Any]) -> List[str]:
    """Ce que disent les tableaux, en phrases tirées des chiffres."""
    since = {n: data["rank"][n][1] for n in SIZES}
    wide = [n for n in SIZES if since[n]["total"] <= 0]
    best = data["section"]
    better = [name for key, name in acces.SECTIONS
              if all(best["tous"][key][k]["calmar"] > best["etudies"][key][k]["calmar"] for k in (0, 1))]
    worse = [name for key, name in acces.SECTIONS
             if all(best["tous"][key][k]["calmar"] < best["etudies"][key][k]["calmar"] for k in (0, 1))]
    return ["## Ce qu'il faut en retenir", "",
            "- Cryptos : la règle a perdu de l'argent depuis 2023 avec " + ", ".join(_size(n).lower() for n in wide)
            + "." if wide else "- Cryptos : la règle a gagné depuis 2023 à toutes les tailles.",
            f"- « Tous » fait mieux que « Étudiés » sur les deux périodes dans : {', '.join(better) or 'aucune section'}.",
            f"- « Tous » fait moins bien sur les deux périodes dans : {', '.join(worse) or 'aucune section'}.",
            "- Le bot garde sa règle et sa liste. « Tous » se choisit dans la page Sections, en argent fictif.", ""]


def render(data: Dict[str, Any], end: str) -> str:
    """Rapport Markdown."""
    head = " | ".join(f"{n} : total | baisse | Calmar | trades" for n in (
        "2018-2022", f"2023 → {jour(end)}", f"24/05/2026 → {jour(end)}"))
    lines = ["# Toutes les valeurs : que donne la règle avec beaucoup plus de marchés ?", "",
             f"Étude jusqu'au {jour(end)} : {data['followed']} cryptos de Binance et {data['others']} autres valeurs qui "
             "s'achètent quelque part. Règle, paramètres et coûts du bot inchangés. Ce qui était connu avant l'étude est dit "
             "en tête de `research/toutes_valeurs.py`. Régénérer : `python -m research.toutes_valeurs`.", ""]
    lines += _count_part(data, head) + _sections_part(data, head) + _pockets_part(data, head) + _reading(data)
    lines += ["## Limites", "",
              "- Un backtest n'est pas une garantie de gain, et le passé ne se répète pas.",
              "- Cryptos retirées de Binance depuis : elles manquent, ce qui flatte toutes les lignes de cryptos.",
              "- Actions, jetons et fonds : choisis parmi ceux d'aujourd'hui, leur passé est flatté (biais du survivant).",
              "- Cours d'indices, de contrats et de devises (Yahoo) en monnaie locale ; coûts supposés par accès "
              "(`trendguard/acces.py`), à confirmer chez la plateforme ou le courtier."]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    """Télécharge les cryptos (--telecharger) ou mesure et écrit le rapport."""
    def extra(ap: Any) -> None:
        ap.add_argument("--cryptos", default="data_cryptos", help="historique complet de toutes les cryptos")
        ap.add_argument("--processus", type=int, default=3, help="rejeux menés en même temps")
        ap.add_argument("--telecharger", action="store_true", help="lire les cryptos qui manquent, puis s'arrêter")
        ap.set_defaults(cache="data_multi")
    args = study_args("Toutes les valeurs", "docs/TOUTES_LES_VALEURS.md", argv, extra)
    if args.telecharger:
        print(f"{download(args.cryptos)} crypto(s) lue(s) dans {args.cryptos}")
        return 0
    close, volume, others = load(args.cache, args.cryptos)
    end = str(close.index[-1].date())
    periods = [ts.IS_PERIOD, (ts.VERIFY_START, end), (ts.UNSEEN_START, end)]
    six = tuple(k for k, _n in acces.SECTIONS)
    five, coin = tuple(k for k in six if k != "stocks"), (acces.CRYPTO,)
    asked: List[Tuple[Any, str, Tuple[str, ...]]] = [(("rank", n), f"rang:{n}", coin) for n in SIZES]
    asked += [("bot21", "bot21", coin), ("bot46", "bot46", coin)]
    asked += [(("section", w, k), w, (k,)) for w in ("etudies", "tous") for k in six]
    asked += [(("pockets", w, len(g)), w, g) for w in ("etudies", "tous") for g in (five, six)]
    jobs: List[Job] = [(name, group, a, b) for _key, name, group in asked for a, b in periods]
    with ProcessPoolExecutor(args.processus, initializer=_start, initargs=(args.cache, args.cryptos)) as pool:
        got = list(pool.map(_job, jobs, chunksize=2))
    by = {key: got[3 * i:3 * i + 3] for i, (key, _name, _group) in enumerate(asked)}
    shell = sr.Frame(close.index, {}, {}, np.array([]), {k: sr.market_of(k, ts.TrendParams()) for k in (
        *(a + acces.QUOTE for a in close.columns), *others.columns)})
    count = {w: {k: sum(shell.markets[x].section == k for x in _members(shell, w == "etudies")) for k in six}
             for w in ("etudies", "tous")}
    held = [ts.buy_and_hold(close, ["btc"], a, b) for a, b in periods]
    data = {"rank": {n: by[("rank", n)] for n in SIZES}, "bot21": by["bot21"], "bot46": by["bot46"], "count": count,
            "section": {w: {k: by[("section", w, k)] for k in six} for w in ("etudies", "tous")},
            "pockets": {(w, n): by[("pockets", w, n)] for w in ("etudies", "tous") for n in (5, 6)},
            "btc": " | ".join(f"{fr(m['total_return_pct'], '+,.0f')} % | {fr(m['max_dd_pct'], '.0f')} % | "
                              f"{fr(m['calmar'], '.2f')} | —" for m in held),
            "followed": len(close.columns), "others": len(others.columns)}
    write_report(render(data, end), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
