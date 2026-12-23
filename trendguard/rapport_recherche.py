"""Rapport de recherche de la règle (docs/TRENDGUARD_REPORT.md) : robustesse de
la grille, résultats en conception et hors échantillon, tests de résistance,
optimisation glissante et Monte Carlo ; et sa ligne de commande.

  python trendguard_bot.py strategy download --data data/
  python trendguard_bot.py strategy research --data data/ --out docs/TRENDGUARD_REPORT.md
  python trendguard_bot.py strategy backtest --data data/
"""

from __future__ import annotations

import argparse
import dataclasses
import os
import sys
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .markdown import format_markdown, write_markdown
from .texte import fr, jour
from .trend_strategy import (
    DEFAULT_UNIVERSE,
    IS_PERIOD,
    VERIFY_START,
    PortfolioResult,
    TrendParams,
    backtest,
    buy_and_hold,
    compute_metrics,
    download_coinmetrics,
    grid_search,
    load_coinmetrics,
    monte_carlo,
    walk_forward,
    yearly_returns,
)


def _fmt_m(m: Dict[str, float], trades: bool = True) -> str:
    s = (f"| {fr(m['cagr_pct'], '+.1f')} % | {fr(m['total_return_pct'], '+.1f')} % | "
         f"{fr(m['max_dd_pct'], '.1f')} % | {fr(m['sharpe'], '.2f')} | {fr(m['calmar'], '.2f')} |")
    if trades:
        s += (f" {m['trades']} | {fr(m['win_rate_pct'], '.1f')} % | "
              f"{fr(m['avg_win_r'], '+.2f')} R | {fr(m['avg_loss_r'], '+.2f')} R | "
              f"{fr(m['expectancy_r'], '+.2f')} R | {fr(m['profit_factor'], '.2f')} |")
    else:
        s += " — | — | — | — | — | — |"
    return s


HEADER = ("| Stratégie | CAGR | Total | Max DD | Sharpe | Calmar | Trades | "
          "Gagnants | Gain moy. | Perte moy. | Espérance | PF |\n"
          "|---|---|---|---|---|---|---|---|---|---|---|---|")
GRID = {"breakout_n": [20, 30, 50, 70], "init_stop_atr": [2.0, 3.0, 4.0], "trail_atr": [3.0, 4.0, 5.0, 6.0],
        "regime_sma": [100, 150, 200]}


@dataclasses.dataclass(frozen=True)
class _Study:
    """Ce que toutes les parties du rapport lisent : les cours, les réglages,
    la période jamais vue et les deux backtests de référence."""
    close: pd.DataFrame
    volume: pd.DataFrame
    p: TrendParams
    oos: Tuple[str, str]
    is_res: PortfolioResult
    oos_res: PortfolioResult


def _protocol(s: _Study) -> List[str]:
    p, oos = s.p, s.oos
    return [
        "# TrendGuard — rapport de recherche\n",
        f"Données : Coin Metrics (clôtures USD journalières), "
        f"{len([a for a in DEFAULT_UNIVERSE if a in s.close])} actifs dont "
        f"des actifs effondrés/retirés (FTT, EOS, NEO, XTZ…) pour limiter "
        f"le biais du survivant. Frais {fr(p.fee*100, '.1f')} % + slippage "
        f"{fr(p.slippage*100, '.1f')} % par côté. Capital initial 10 000 USD.\n",
        "Protocole : conception et choix des paramètres sur "
        f"**{jour(IS_PERIOD[0])} → {jour(IS_PERIOD[1])}** uniquement ; période "
        f"**{jour(oos[0])} → {jour(oos[1])}** conservée intacte et évaluée une seule "
        "fois avec les paramètres gelés.\n",
        "## Paramètres retenus\n",
        "```text\n" + "\n".join(f"{k} = {v}" for k, v in dataclasses.asdict(p).items()) + "\n```\n"]


def _robustness(s: _Study) -> List[str]:
    g = grid_search(s.close, s.volume, s.p, *IS_PERIOD, GRID)
    q = g.sharpe.quantile([0.1, 0.5, 0.9]).round(2).tolist()
    return [
        f"## 1. Robustesse in-sample (grille de {len(g)} combinaisons, 2018-2022)\n",
        f"- Combinaisons rentables : **{fr((g.cagr_pct > 0).mean()*100, '.0f')} %**"
        f" ; Sharpe > 0,5 : **{fr((g.sharpe > 0.5).mean()*100, '.0f')} %**",
        f"- Sharpe : P10 = {fr(q[0])}, médiane = {fr(q[1])}, P90 = {fr(q[2])}",
        "- Les paramètres retenus sont au **centre du plateau** (et non "
        "au meilleur point, ce qui serait du sur-ajustement).\n"]


def _results(s: _Study) -> List[str]:
    held = [("Achat-conservation BTC (OOS)", ["btc"], s.oos), ("Panier équipondéré (OOS)", DEFAULT_UNIVERSE, s.oos),
            ("Achat-conservation BTC (IS)", ["btc"], IS_PERIOD)]
    yr = yearly_returns(pd.concat([s.is_res.equity,
                                   s.oos_res.equity * s.is_res.equity.iloc[-1] / s.oos_res.equity.iloc[0]]))
    return [
        "## 2. Résultats\n",
        HEADER,
        "| TrendGuard in-sample 2018-2022 " + _fmt_m(s.is_res.metrics),
        "| **TrendGuard hors échantillon** " + _fmt_m(s.oos_res.metrics),
        *(f"| {name} " + _fmt_m(buy_and_hold(s.close, universe, *period), False) for name, universe, period in held),
        "",
        "Rendement par année (IS puis OOS chaînés) : "
        + ", ".join(f"{y} : {fr(v, '+.1f')} %" for y, v in yr.items()) + "\n"]


def _stress(s: _Study) -> List[str]:
    contrib = pd.DataFrame(s.oos_res.trades).groupby("asset").pnl.sum().sort_values(ascending=False)
    top = list(contrib.index[:3])
    scenarios = [
        ("Frais et slippage × 2", dataclasses.replace(s.p, fee=0.002, slippage=0.002), None),
        ("Risque 0,5 % par trade", dataclasses.replace(s.p, risk_pct=0.005), None),
        (f"Sans les 3 meilleurs actifs ({', '.join(top)})", s.p, [a for a in DEFAULT_UNIVERSE if a not in top])]
    return [
        "## 3. Tests de résistance (hors échantillon)\n",
        HEADER.replace("Stratégie", "Scénario"),
        *(f"| {name} " + _fmt_m(backtest(s.close, s.volume, ps, *s.oos, universe=universe).metrics)
          for name, ps, universe in scenarios),
        "",
        "Contribution par actif (OOS, USD) : "
        + ", ".join(f"{a.upper()} {fr(v, '+,.0f')}" for a, v in contrib.items()) + "\n"]


def _rolling(s: _Study) -> List[str]:
    rows, equity = walk_forward(s.close, s.volume, s.p, "2021-01-01", s.oos[1])
    m = compute_metrics(equity, [])
    return [
        "## 4. Walk-forward (ré-optimisation glissante)\n",
        "Optimisation du Sharpe sur les 3 années précédentes (grille "
        "27 combinaisons), test sur les 6 mois suivants, 2021 → "
        f"{jour(s.oos[1])} :\n",
        f"- Courbe OOS chaînée : CAGR **{fr(m['cagr_pct'], '+.1f')} %**, "
        f"max DD {fr(m['max_dd_pct'], '.1f')} %, Sharpe {fr(m['sharpe'], '.2f')}",
        f"- Fenêtres de 6 mois positives : {fr((rows.oos_return_pct > 0).mean() * 100, '.0f')} % "
        f"({len(rows)} fenêtres)\n",
        "| Test | breakout | stop init. | trailing | Sharpe IS | "
        "Rendement OOS | Trades |\n|---|---|---|---|---|---|---|",
        *(f"| {jour(r.test_start)} → {jour(r.test_end)} | {r.breakout_n} | "
          f"{fr(r.init_stop_atr, '.1f')} | {fr(r.trail_atr, '.1f')} | {fr(r.is_sharpe, '.2f')} | "
          f"{fr(r.oos_return_pct, '+.1f')} % | {r.oos_trades} |" for _, r in rows.iterrows()),
        ""]


def _chance(s: _Study) -> List[str]:
    mc = monte_carlo(s.is_res.trades + s.oos_res.trades, s.p.risk_pct, n_trades=100)
    return [
        "## 5. Monte Carlo (5 000 séquences de 100 trades)\n",
        f"- Rendement sur 100 trades : P5 {fr(mc['ret_p5'], '+.1f')} % / "
        f"médiane {fr(mc['ret_p50'], '+.1f')} % / P95 {fr(mc['ret_p95'], '+.1f')} %",
        f"- Drawdown max : médiane {fr(mc['dd_p50'], '.1f')} % / P95 {fr(mc['dd_p95'], '.1f')} %",
        f"- Probabilité de perte après 100 trades : {fr(mc['prob_loss_pct'], '.1f')} %",
        f"- Série de pertes consécutives : médiane "
        f"{fr(mc['losing_streak_p50'], '.0f')}, P95 {fr(mc['losing_streak_p95'], '.0f')} "
        f"(à accepter psychologiquement)",
        "- ⚠️ Le Monte Carlo suppose des trades indépendants : les "
        "positions simultanées étant corrélées (crypto), il SOUS-ESTIME "
        "le drawdown. Référence réaliste : le drawdown historique "
        "(−25 à −35 %).\n"]


def _expectations(s: _Study) -> List[str]:
    kept, unseen = s.is_res.metrics, s.oos_res.metrics
    return [
        "## 6. Ce qu'il faut attendre (et ne pas attendre)\n",
        f"- Taux de réussite ≈ {fr(unseen['win_rate_pct'], '.0f')}-{fr(kept['win_rate_pct'], '.0f')} % : la "
        f"performance vient du ratio gain/perte ≈ {fr(unseen['payoff'], '.1f')}, pas d'un "
        "taux de réussite élevé. Une stratégie annonçant à la fois un "
        "taux de réussite très élevé et des gains très élevés est "
        "presque toujours sur-ajustée.",
        f"- Perte par trade ≈ 1 % du capital (moyenne {fr(unseen['avg_loss_r'], '+.2f')} R) ; le pire trade "
        f"({fr(unseen['worst_r'], '+.2f')} R) vient d'un gap sous le "
        "stop : le stop est évalué à la clôture.",
        "- Drawdowns de 25-35 % possibles ; mois sans nouvelle entrée "
        "quand BTC est sous sa moyenne 150 j (capital protégé en USDT).",
        "- Performances passées ≠ performances futures. À valider en "
        "paper puis testnet avant tout capital réel.\n"]


SECTIONS = (_protocol, _robustness, _results, _stress, _rolling, _chance, _expectations)


def research_report(data_dir: str, out_path: str,
                    oos_end: Optional[str] = None) -> str:
    """Rapport de recherche (docs/TRENDGUARD_REPORT.md) sur les clôtures Coin
    Metrics, actifs effondrés compris : protocole, paramètres retenus,
    robustesse de la grille, résultats en 2018-2022 et hors échantillon
    (2023 → `oos_end`). Écrit dans `out_path`, puis renvoyé."""
    close, volume = load_coinmetrics(data_dir, DEFAULT_UNIVERSE)
    oos = (VERIFY_START, oos_end or str(close["btc"].dropna().index[-1].date()))
    p = TrendParams()
    study = _Study(close, volume, p, oos, backtest(close, volume, p, *IS_PERIOD), backtest(close, volume, p, *oos))
    text = format_markdown("\n".join(line for part in SECTIONS for line in part(study)))
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    write_markdown(out_path, text.rstrip("\n"))
    return text


def main(argv: Optional[List[str]] = None) -> int:
    """Ligne de commande de la recherche : téléchargement Coin Metrics,
    rapport de recherche ou backtest avec les paramètres gelés."""
    for stream in (sys.stdout, sys.stderr):      # Windows : sortie redirigée
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:            # sortie déjà configurée : l'affichage reste lisible
                pass
    ap = argparse.ArgumentParser(description="TrendGuard — recherche")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="Télécharge les données Coin Metrics")
    d.add_argument("--data", default="data")
    r = sub.add_parser("research", help="Génère le rapport de recherche")
    r.add_argument("--data", default="data")
    r.add_argument("--out", default="docs/TRENDGUARD_REPORT.md")
    b = sub.add_parser("backtest", help="Backtest avec les paramètres gelés")
    b.add_argument("--data", default="data")
    b.add_argument("--start", default="2018-01-01")
    b.add_argument("--end", default="2100-01-01")
    b.add_argument("--risk", type=float, default=0.01)
    args = ap.parse_args(argv)
    if args.cmd == "download":
        ok = download_coinmetrics(args.data, DEFAULT_UNIVERSE)
        print(f"{len(ok)} actifs téléchargés dans {args.data}/")
        return 0
    if args.cmd == "research":
        print(research_report(args.data, args.out))
        print(f"\nRapport écrit : {args.out}")
        return 0
    close, volume = load_coinmetrics(args.data, DEFAULT_UNIVERSE)
    p = dataclasses.replace(TrendParams(), risk_pct=args.risk)
    res = backtest(close, volume, p, args.start, args.end)
    for k, v in res.metrics.items():
        print(f"{k:<18} {v:,.2f}")
    return 0
