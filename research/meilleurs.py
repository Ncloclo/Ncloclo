#!/usr/bin/env python3
"""
S'inspirer des meilleurs suiveurs de tendance : étude reproductible
(docs/MEILLEURS.md).

Les gérants de suivi de tendance qui durent (Man AHL, Winton, AQR, Dunn, les
Tortues de R. Dennis) et la recherche publiée partagent quelques idées que
TrendGuard n'applique pas. Chacune est posée aux données du bot, avec sa boucle
de backtest, sans toucher aux paramètres gelés :

  A. cible de volatilité du portefeuille, réduction seulement (Moreira et Muir,
     2017 ; Harvey et al., Man Group, 2018) ;
  B. cible de volatilité symétrique, risque entre ×0,5 et ×1,5 ;
  C. ensemble de vitesses à l'achat : vote de trois cassures (20, 30, 55
     jours) et moyenne de trois momentums (60, 90, 180 jours) (Levine et
     Pedersen, 2016 ; Baltas et Kosowski, 2013) ;
  D. momentum de série temporelle à 12 mois : achat seulement si la crypto a
     monté sur 365 jours (Moskowitz, Ooi et Pedersen, 2012 ; Hurst, Ooi et
     Pedersen, 2017) ;
  E. classement transversal : achat seulement dans le tiers des cryptos au
     plus fort momentum ce jour-là (Liu, Tsyvinski et Wu, 2022) ;
  F. renforts façon Tortues : +0,5 % de risque à chaque hausse de 2
     volatilités depuis le dernier achat, 2 renforts au plus (C. Faith, « Way
     of the Turtle », 2007) ;
  G. régime par vote : BTC au-dessus d'au moins deux de ses moyennes de 100,
     150 et 200 jours.

Protocole fixé avant les mesures :
  - variantes déclarées à l'avance (liste VARIANTS), sans en chercher d'autres
    après coup ; la cible de volatilité de A et B est la médiane de la
    volatilité de la règle sur 2018-2022 (période de conception) ;
  - une variante n'est « à étudier » que si son Calmar bat celui de la règle
    sur 2018-2022 ET depuis 2023, et qu'elle les bat encore avec des frais et
    un glissement doublés ;
  - rien n'est appliqué au bot : une variante retenue passe par le paper, le
    testnet et votre accord.

Partie 2, ajoutée le même jour après la partie 1 : la trésorerie. Les fonds de
suivi de tendance placent la plus grande part de leur capital en bons du
Trésor, et leurs rendements publiés comprennent ces intérêts (Hurst, Ooi et
Pedersen, 2017). Le bot garde son cash en USDT, qui ne rapporte rien. Mesure :
le cash inemployé rapporte chaque jour le taux américain à 3 mois connu la
veille (Yahoo ^IRX, gardé dans data_multi/), une référence et non le taux
d'un produit réel. Aucune décision d'achat ou de vente ne change.

  python -m research.meilleurs --cache data_binance --multi data_multi
"""

from __future__ import annotations

import dataclasses
import math
import os
import sys
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from research.commun import load_binance, study_args, write_report
from trendguard import multi_actifs as ma
from trendguard import savoir
from trendguard import trend_strategy as ts
from trendguard.texte import fr, jour

DESIGN, VERIFY_START, UNSEEN_START = ts.IS_PERIOD, ts.VERIFY_START, ts.UNSEEN_START
VOL_WINDOW = 60                     # jours de la volatilité réalisée du portefeuille
RATE = "us3m"                       # taux US à 3 mois (Yahoo ^IRX, en %) : référence du cash
REF = "Règle actuelle (référence)"
CASH = "Règle + cash rémunéré au taux US à 3 mois"
Pre = Tuple[Dict[str, Dict[str, np.ndarray]], np.ndarray]
# (préparation des indicateurs, crochets du jour) : une variante.
Variant = Tuple[Callable[[pd.DataFrame, pd.DataFrame, ts.TrendParams], Pre],
                Callable[[], Optional[ts.BacktestHooks]]]


def _risk_adjusted_mom(c: pd.Series, n: int) -> pd.Series:
    """Momentum ajusté du risque, calculé comme asset_features."""
    ret = np.log(c / c.shift(1))
    return np.log(c / c.shift(n)) / (ret.rolling(n).std() * math.sqrt(n))


def ensemble_pre(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams) -> Pre:
    """C. Indicateurs du bot, avec l'achat décidé par un ensemble de vitesses :
    au moins deux cassures sur trois (20, 30, 55 jours) et moyenne des
    momentums de 60, 90 et 180 jours positive (elle sert aussi au classement)."""
    cols, reg = ts.precompute(close, volume, p)
    for a, col in cols.items():
        c = close[a].astype(float)
        votes = sum((c > c.shift(1).rolling(n, min_periods=n).max()).astype(int)
                    for n in (20, 30, 55))
        known = c.shift(1).rolling(55, min_periods=55).max().notna()
        mom = pd.concat([_risk_adjusted_mom(c, n) for n in (60, 90, 180)], axis=1).mean(
            axis=1, skipna=False)
        # entry_signal compare la clôture au plus haut : un niveau sous la clôture
        # quand le vote passe, au-dessus sinon, inconnu tant que 55 jours manquent.
        level = np.where(votes >= 2, c * 0.5, c * 2.0)
        col["prior_high"] = np.where(known & c.notna(), level, np.nan)
        col["mom"] = mom.values
    return cols, reg


def regime_vote_pre(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams) -> Pre:
    """G. Régime haussier si BTC est au-dessus d'au moins deux de ses moyennes
    de 100, 150 et 200 jours."""
    cols, _reg = ts.precompute(close, volume, p)
    btc = close["btc"]
    votes = sum((btc > btc.rolling(n, min_periods=n).mean()).astype(int) for n in (100, 150, 200))
    return cols, (votes >= 2).values


def year_up(close: pd.DataFrame) -> Callable[[int, Dict[str, Dict[str, float]]],
                                              Dict[str, Dict[str, float]]]:
    """D. Achats permis seulement sur une crypto en hausse sur 365 jours."""
    up = (close > close.shift(365)).values
    names = list(close.columns)
    where = {a: k for k, a in enumerate(names)}
    return lambda i, snap: {a: s for a, s in snap.items() if a in where and up[i, where[a]]}


def top_third(i: int, snap: Dict[str, Dict[str, float]]) -> Dict[str, Dict[str, float]]:
    """E. Achats permis dans le tiers des cryptos au plus fort momentum ce
    jour-là, parmi celles qui ont un momentum connu."""
    known = sorted(((s["mom"], a) for a, s in snap.items()
                    if isinstance(s.get("mom"), float) and np.isfinite(s["mom"])), reverse=True)
    keep = {a for _m, a in known[:max(1, math.ceil(len(known) / 3))]}
    return {a: s for a, s in snap.items() if a in keep}


def vol_target(target: float, lo: float, hi: float) -> Callable[[], ts.BacktestHooks]:
    """A et B. Risque du jour multiplié par cible / volatilité réalisée du
    portefeuille sur 60 jours, borné à [lo, hi] (1 tant qu'elle est inconnue)."""
    def make() -> ts.BacktestHooks:
        seen: List[float] = []

        def scale(_i: int, equity: float, _peak: float) -> float:
            seen.append(equity)
            if len(seen) <= VOL_WINDOW:
                return 1.0
            r = np.diff(np.log(seen[-VOL_WINDOW - 1:]))
            vol = float(np.std(r, ddof=1)) * math.sqrt(365)
            return 1.0 if vol <= 0 else float(min(hi, max(lo, target / vol)))
        return ts.BacktestHooks(risk_scale=scale)
    return make


def design_vol(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams) -> float:
    """Cible de A et B : médiane de la volatilité annualisée sur 60 jours de
    la règle, sur la seule période de conception."""
    eq = ts.backtest(close, volume, p, *DESIGN).equity
    vol = np.log(eq).diff().rolling(VOL_WINDOW).std() * math.sqrt(365)
    return float(vol.median())


def variants(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams
             ) -> List[Tuple[str, Variant]]:
    """Les variantes, déclarées avant toute mesure (référence d'abord)."""
    base = ts.precompute
    target = design_vol(close, volume, p)
    up = year_up(close)
    return [
        (REF, (base, lambda: None)),
        ("A. Cible de volatilité, réduction seulement", (base, vol_target(target, 0.25, 1.0))),
        ("B. Cible de volatilité, ×0,5 à ×1,5", (base, vol_target(target, 0.5, 1.5))),
        ("C. Ensemble de vitesses à l'achat", (ensemble_pre, lambda: None)),
        ("D. Hausse sur 12 mois exigée", (base, lambda: ts.BacktestHooks(choose=up))),
        ("E. Tiers au plus fort momentum", (base, lambda: ts.BacktestHooks(choose=top_third))),
        ("F. Renforts façon Tortues", (base, lambda: ts.BacktestHooks(add_on=(2.0, 2, 0.5)))),
        ("G. Régime par vote de trois moyennes", (regime_vote_pre, lambda: None)),
    ]


def measure(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams,
            periods: List[Tuple[str, str]], todo: List[Tuple[str, Variant]]
            ) -> Dict[str, List[Dict[str, float]]]:
    """Mesures de chaque variante sur chaque période (paramètres p)."""
    out: Dict[str, List[Dict[str, float]]] = {}
    for label, (prep, hooks) in todo:
        pre = prep(close, volume, p)
        out[label] = [dict(ts.backtest(close, volume, p, a, b, pre=pre, hooks=hooks()).metrics)
                      for a, b in periods]
    return out


def cash_rates(close: pd.DataFrame, multi: str) -> np.ndarray:
    """Taux annuel du cash, jour par jour du calendrier des cryptos : celui
    connu à la clôture de la veille (le week-end, celui du vendredi), 0 avant
    le premier cours connu et jamais négatif."""
    rate = ma.load(multi, [RATE])
    if rate.empty:
        return np.zeros(len(close.index))
    s = rate[RATE].reindex(close.index, method="ffill").shift(1)
    return (s.fillna(0.0) / 100).clip(lower=0.0).to_numpy()


def treasury(close: pd.DataFrame, volume: pd.DataFrame, p: ts.TrendParams,
             periods: List[Tuple[str, str]], rates: np.ndarray
             ) -> Dict[str, List[Dict[str, float]]]:
    """Partie 2 : la règle sans puis avec le cash rémunéré, sur chaque
    période, avec la part investie et le taux moyens."""
    pre = ts.precompute(close, volume, p)
    out: Dict[str, List[Dict[str, float]]] = {}
    for label, hooks in ((REF, None), (CASH, ts.BacktestHooks(cash_yield=lambda i: float(rates[i])))):
        rows = []
        for a, b in periods:
            r = ts.backtest(close, volume, p, a, b, pre=pre, hooks=hooks)
            i0 = int(close.index.searchsorted(r.equity.index[0]))
            rows.append(dict(r.metrics, expo_pct=float(r.exposure.mean() * 100),
                             rate_pct=float(rates[i0:i0 + len(r.equity)].mean() * 100)))
        out[label] = rows
    return out


def passing(stats: Dict[str, List[Dict[str, float]]]) -> List[str]:
    """Variantes dont le Calmar bat la référence sur les deux périodes."""
    ref = next(iter(stats.values()))
    return [k for k, v in list(stats.items())[1:]
            if v[0]["calmar"] > ref[0]["calmar"] and v[1]["calmar"] > ref[1]["calmar"]]


def _cells(m: Dict[str, float]) -> str:
    return (f"{fr(m['cagr_pct'], '+.1f')} % | {fr(m['max_dd_pct'], '.1f')} % | "
            f"{fr(m['calmar'], '.2f')} | {int(m['trades'])}")


def render_cash(cash: Dict[str, List[Dict[str, float]]],
                cash_stress: Dict[str, List[Dict[str, float]]]) -> List[str]:
    """Partie 2 du rapport : la trésorerie."""
    ref, paid = cash[REF], cash[CASH]
    lines = [
        "## Partie 2 : faire travailler la trésorerie", "",
        "Les fonds de suivi de tendance placent la plus grande part de leur capital en bons du "
        "Trésor : leurs rendements publiés comprennent ces intérêts (Hurst, Ooi et Pedersen, "
        "2017). Le bot garde son cash en USDT, qui ne rapporte rien. Mesure : le cash inemployé "
        "rapporte chaque jour le taux américain à 3 mois connu la veille (^IRX). C'est une "
        "référence, pas une promesse : le taux d'un produit d'épargne crypto diffère et change. "
        "Partie ajoutée après la partie 1 ; aucune décision d'achat ou de vente ne change.", "",
        "| | 2018-2022 : CAGR | baisse | Calmar | investi en moyenne | taux moyen | 2023 → : "
        "CAGR | baisse | Calmar | investi en moyenne | taux moyen | 24/05/2026 → : rendement |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, rows in cash.items():
        cells = [f"{fr(m['cagr_pct'], '+.1f')} % | {fr(m['max_dd_pct'], '.1f')} % | "
                 f"{fr(m['calmar'], '.2f')} | {fr(m['expo_pct'], '.0f')} % | "
                 f"{fr(m['rate_pct'], '.1f')} %" for m in rows[:2]]
        lines.append(f"| {label} | {' | '.join(cells)} | {fr(rows[2]['total_return_pct'], '+.1f')} % |")
    better = all(paid[k]["calmar"] > ref[k]["calmar"] for k in (0, 1))
    still = all(cash_stress[CASH][k]["calmar"] > cash_stress[REF][k]["calmar"] for k in (0, 1))
    gain = paid[1]["cagr_pct"] - ref[1]["cagr_pct"]
    lines += [
        "",
        f"- Calmar : {fr(ref[0]['calmar'], '.2f')} → {fr(paid[0]['calmar'], '.2f')} sur 2018-2022, "
        f"{fr(ref[1]['calmar'], '.2f')} → {fr(paid[1]['calmar'], '.2f')} depuis 2023 ; "
        + ("meilleur sur les deux périodes" if better else "pas meilleur sur les deux périodes")
        + (", et encore avec des frais doublés." if still else " ; pas avec des frais doublés."),
        f"- Sur 100 USDT, environ {fr(gain, '.1f')} USDT de plus par an aux taux de 2023-2026 : "
        "le bot est le plus souvent en cash, et ce cash ne rapporte rien aujourd'hui.",
        "- Ce n'est pas un gain de stratégie : c'est l'intérêt du cash, connu d'avance. Son risque "
        "est celui de la plateforme qui garde l'argent : un produit d'épargne crypto n'est pas un "
        "bon du Trésor (faillites de Celsius et de BlockFi en 2022), ses conditions changent, et "
        "le bot devrait récupérer son cash avant chaque achat.",
        "- **Proposition, non appliquée** : rien n'est branché sur le bot ni sur votre compte. "
        "D'abord une simulation en paper, puis votre accord ; jamais sur le compte réel sans "
        "demande expresse.", ""]
    return lines


def render(stats: Dict[str, List[Dict[str, float]]], stress: Dict[str, List[Dict[str, float]]],
           btc: List[Dict[str, float]], target: float, end: str,
           cash_part: Optional[List[str]] = None) -> str:
    """Rapport Markdown : tableau, BTC conservé, verdict, trésorerie et
    limites."""
    lines = [
        "# S'inspirer des meilleurs suiveurs de tendance", "",
        f"Données Binance des 21 paires du bot jusqu'au {jour(end)}, frais et glissement de 0,1 % par "
        "côté, 1 % de risque par achat, paramètres gelés inchangés. Régénérer : `python -m "
        "research.meilleurs --cache data_binance --multi data_multi`.", "",
        "## Partie 1 : sept idées sur la règle", "",
        "Protocole fixé avant les mesures : sept variantes déclarées à l'avance ; une variante "
        "n'est « à étudier » que si son Calmar bat celui de la règle sur 2018-2022 ET depuis "
        "2023, puis encore avec des frais et un glissement doublés. Cible de volatilité des "
        f"variantes A et B : {fr(target * 100, '.0f')} % par an (médiane de la règle sur "
        "2018-2022).", "",
        "| Variante | 2018-2022 : CAGR | baisse | Calmar | trades | 2023 → : CAGR | baisse | "
        "Calmar | trades | 24/05/2026 → : rendement | baisse |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for label, (d, v, u) in stats.items():
        lines.append(f"| {label} | {_cells(d)} | {_cells(v)} | "
                     f"{fr(u['total_return_pct'], '+.1f')} % | {fr(u['max_dd_pct'], '.1f')} % |")
    lines.append(f"| BTC conservé sans rien faire | {fr(btc[0]['cagr_pct'], '+.1f')} % | "
                 f"{fr(btc[0]['max_dd_pct'], '.1f')} % | {fr(btc[0]['calmar'], '.2f')} | — | "
                 f"{fr(btc[1]['cagr_pct'], '+.1f')} % | {fr(btc[1]['max_dd_pct'], '.1f')} % | "
                 f"{fr(btc[1]['calmar'], '.2f')} | — | {fr(btc[2]['total_return_pct'], '+.1f')} % "
                 f"| {fr(btc[2]['max_dd_pct'], '.1f')} % |")
    ref = next(iter(stats.values()))
    lines += ["", "## Lecture", "", "Calmar de chaque variante contre celui de la règle "
              f"({fr(ref[0]['calmar'], '.2f')} sur 2018-2022, {fr(ref[1]['calmar'], '.2f')} depuis "
              "2023) :", ""]
    for label, (d, v, _u) in list(stats.items())[1:]:
        verdicts = ["égal" if abs(x["calmar"] - r["calmar"]) < 0.005
                    else "mieux" if x["calmar"] > r["calmar"] else "moins bien"
                    for x, r in ((d, ref[0]), (v, ref[1]))]
        lines.append(f"- {label} : {fr(d['calmar'], '.2f')} ({verdicts[0]}), puis "
                     f"{fr(v['calmar'], '.2f')} ({verdicts[1]}).")
    both = passing(stats)
    kept = [k for k in both if k in passing(stress)]
    lines += ["", "## Verdict", "",
              "- Battent la règle sur les deux périodes : "
              + (", ".join(f"**{k}**" for k in both) if both else "**aucune**") + "."]
    if both:
        lines.append("- Le font encore avec des frais et un glissement doublés : "
                     + (", ".join(f"**{k}**" for k in kept) if kept else "**aucune**") + ".")
    if kept:
        lines.append("- Ces variantes sont **à étudier**, pas appliquées : sept variantes "
                     "essayées, une peut gagner par hasard. Étape suivante : paper, testnet et "
                     "votre accord.")
    else:
        lines.append("- **La règle actuelle tient** : aucune variante ne passe la règle fixée "
                     "d'avance. Rien ne change dans le bot.")
    lines += [""] + (cash_part or [])
    lines += ["## Limites", "",
              "- Un backtest n'est pas une garantie de gain ; comparer toujours à BTC conservé "
              "sur la même période.",
              "- Sept variantes essayées : plus on en essaie, plus l'une peut battre la règle "
              "par chance sur deux périodes.",
              "- Période jamais vue : portefeuilles partis de zéro le 24/05/2026 (positions "
              "de 2018 non comprises) ; trop peu de trades pour conclure.",
              "- Les 21 paires actuelles du bot : biais du survivant (cryptos encore cotées "
              "aujourd'hui)."]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    """Mesure les variantes et écrit docs/MEILLEURS.md."""
    def extra(ap: Any) -> None:
        ap.add_argument("--multi", default="data_multi", help="taux US à 3 mois (Yahoo)")
    args = study_args("Idées des meilleurs suiveurs de tendance", "docs/MEILLEURS.md", argv, extra)
    if not os.path.exists(os.path.join(args.multi, f"{RATE}.csv")):
        ma.download(args.multi, lambda url: savoir.http_get(url, timeout=60), codes=[RATE],
                    symbols=ma.SYMBOL)
    close, volume = load_binance(args.cache)
    end = str(close.index[-1].date())
    p = ts.TrendParams()
    periods = [DESIGN, (VERIFY_START, end), (UNSEEN_START, end)]
    todo = variants(close, volume, p)
    stats = measure(close, volume, p, periods, todo)
    costly = dataclasses.replace(p, fee=2 * p.fee, slippage=2 * p.slippage)
    stress = measure(close, volume, costly, periods[:2], todo)
    btc = [ts.buy_and_hold(close, ["btc"], a, b) for a, b in periods]
    rates = cash_rates(close, args.multi)
    cash_part = render_cash(treasury(close, volume, p, periods, rates),
                            treasury(close, volume, costly, periods[:2], rates))
    write_report(render(stats, stress, btc, design_vol(close, volume, p), end, cash_part), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
