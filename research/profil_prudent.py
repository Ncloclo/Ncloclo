#!/usr/bin/env python3
"""
Profil prudent (risque divisé par 2 au-delà de 10 % de baisse) : faut-il
l'activer ? Étude reproductible (docs/PROFIL_PRUDENT.md).

Origine : les pistes de la semaine (trendguard/pistes.py, 15/12/2026) le
marquent « à étudier » : sur l'univers du bot paper (TG_UNIVERSE, 46 paires),
il fait mieux sur 2018-2022 et depuis 2023. L'étude de septembre
(docs/ROBUSTESSE.md), sur les 21 paires par défaut, le trouvait moins bon sur
2018-2022. Le profil existe déjà comme option (TG_DD_THROTTLE), désactivée.

Protocole fixé avant les mesures :
- même règle, mêmes paramètres gelés ; seul le profil change ;
- deux univers : les 21 paires par défaut (data_binance) et les 21 + les
  candidats de l'étude de l'univers (data_univers/candidats.json), celui du
  bot paper ;
- périodes : 2018-2022 (conception), 2023 → fin (vérification),
  24/05/2026 → fin (jamais vue au gel des paramètres) ;
- variantes : sans profil (règle actuelle), 10 % → ×0,5 (l'option), voisins
  8 %, 12 %, 15 % → ×0,5, et deux paliers (10 % → ×0,5, 20 % → ×0,25) ;
- épreuves : frais et glissement doublés ; hasard (trois ans rejoués 1 000
  fois par blocs de 30 jours, pire baisse 1 fois sur 20) ;
- proposition (paper d'abord, votre accord) seulement si 10 % → ×0,5 bat la
  règle actuelle au Calmar sur 2018-2022 ET depuis 2023 dans LES DEUX
  univers, frais doublés compris, et si ses voisins 8 %, 12 % et 15 % font
  au moins aussi bien que la règle actuelle sur les deux périodes de
  l'univers du bot (un plateau, pas un pic). Sinon : pas de proposition.

  python -m research.profil_prudent --cache data_binance --univers data_univers
"""

from __future__ import annotations

import dataclasses
import json
import os
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from research.commun import load_binance, study_args, write_report
from trendguard import evolution
from trendguard import trend_strategy as ts
from trendguard.config import LIVE_UNIVERSE_DEFAULT
from trendguard.texte import fr, jour

DESIGN, VERIFY_START, UNSEEN_START = ts.IS_PERIOD, ts.VERIFY_START, ts.UNSEEN_START
PROFILE = ((0.10, 0.5),)
VARIANTS: Tuple[Tuple[str, Tuple[Tuple[float, float], ...]], ...] = (
    ("règle actuelle (sans profil)", ()),
    ("profil prudent 10 % → ×0,5 (l'option)", PROFILE),
    ("voisin 8 % → ×0,5", ((0.08, 0.5),)),
    ("voisin 12 % → ×0,5", ((0.12, 0.5),)),
    ("voisin 15 % → ×0,5", ((0.15, 0.5),)),
    ("deux paliers 10 % → ×0,5, 20 % → ×0,25", ((0.10, 0.5), (0.20, 0.25))))
NEIGHBOURS = (2, 3, 4)                  # indices des voisins dans VARIANTS


def load_universes(binance: str, univers: str) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, List[str]]]:
    """Clôtures et volumes des 21 paires et des candidats, alignés ; les deux
    univers (21 ; 21 + candidats)."""
    close_c, volume_c = load_binance(binance)
    with open(os.path.join(univers, "candidats.json"), encoding="utf-8") as fh:
        bases = [c["base"] for c in json.load(fh)["candidates"]]
    close_n, volume_n = evolution.load_history(univers, ["btc"] + bases, max_age_days=None)
    close_n, volume_n = close_n.drop(columns=["btc"]), volume_n.drop(columns=["btc"], errors="ignore")
    end = min(close_c.index[-1], close_n.index[-1])
    close = pd.concat([close_c, close_n], axis=1).loc[:end]
    volume = pd.concat([volume_c, volume_n], axis=1).loc[:end]
    old = [a.lower() for a in LIVE_UNIVERSE_DEFAULT]
    wide = old + [b for b in bases if b in close.columns and b not in old]
    return close, volume, {"21 paires (défaut du code)": old, f"{len(wide)} paires (bot paper)": wide}


def measure(close: pd.DataFrame, volume: pd.DataFrame, universe: List[str], periods: Sequence[Tuple[str, str]],
            doubled: bool = False) -> List[Dict[str, Any]]:
    """Chaque variante : métriques par période, hasard sur toute la durée."""
    base = ts.TrendParams()
    if doubled:
        base = dataclasses.replace(base, fee=base.fee * 2, slippage=base.slippage * 2)
    pre = ts.precompute(close, volume, base, universe)
    out = []
    for label, throttle in VARIANTS:
        p = dataclasses.replace(base, dd_throttle=throttle)
        res = [ts.backtest(close, volume, p, a, b, universe=universe, pre=pre).metrics for a, b in periods]
        full = ts.backtest(close, volume, p, periods[0][0], periods[1][1], universe=universe, pre=pre).equity
        median, worst = evolution.block_luck(full)
        out.append({"label": label, "periods": res, "luck_median": median, "luck_worst": worst})
    return out


def btc_hold(close: pd.DataFrame, periods: Sequence[Tuple[str, str]]) -> List[Dict[str, float]]:
    """BTC acheté au début de chaque période et conservé : rendement total et
    pire baisse (la comparaison exigée pour tout backtest)."""
    out = []
    for a, b in periods:
        s = close["btc"].loc[a:b].dropna()
        if len(s) < 2:
            out.append({"total": 0.0, "dd": 0.0})
            continue
        out.append({"total": float((s.iloc[-1] / s.iloc[0] - 1) * 100),
                    "dd": float((s / s.cummax() - 1).min() * 100)})
    return out


def _cell(m: Dict[str, Any]) -> str:
    return (f"{fr(m.get('cagr_pct', 0.0), '+.1f')} % | {fr(m.get('max_dd_pct', 0.0), '.1f')} % | "
            f"{fr(m.get('calmar', 0.0), '.2f')} | {m.get('trades', 0)}")


def _beats(rows: List[Dict[str, Any]], k: int, ref: int = 0, strict: bool = True) -> bool:
    """La variante k bat (ou égale, si strict=False) la règle actuelle au
    Calmar sur 2018-2022 et depuis 2023."""
    def cal(i: int, j: int) -> float:
        return float(rows[i]["periods"][j].get("calmar", 0.0))
    return all((cal(k, j) > cal(ref, j)) if strict else (cal(k, j) >= cal(ref, j)) for j in (0, 1))


def verdict(results: Dict[str, Dict[str, List[Dict[str, Any]]]], bot_universe: str) -> Tuple[bool, List[str]]:
    """La règle de décision fixée avant les mesures."""
    checks = []
    for name, r in results.items():
        checks.append((f"{name} : bat la règle actuelle sur 2018-2022 et depuis 2023", _beats(r["normal"], 1)))
        checks.append((f"{name}, frais doublés : bat la règle actuelle sur les deux périodes", _beats(r["doubled"], 1)))
    plateau = all(_beats(results[bot_universe]["normal"], k, strict=False) for k in NEIGHBOURS)
    checks.append((f"{bot_universe} : les voisins 8 %, 12 % et 15 % font au moins aussi bien (plateau)", plateau))
    return all(ok for _, ok in checks), [f"- {'oui' if ok else '**non**'} — {label}" for label, ok in checks]


def render(results: Dict[str, Dict[str, List[Dict[str, Any]]]], bot_universe: str, end: str,
           btc: Sequence[Dict[str, float]] = ()) -> str:
    """Rapport Markdown : tableaux par univers et par niveau de frais, BTC
    conservé, verdict de la règle fixée d'avance, limites."""
    names =["2018-2022", f"2023 → {jour(end)}", f"24/05/2026 → {jour(end)}"]
    head = "| Variante | " + " | ".join(f"{n} : rendement/an | baisse max | Calmar | trades" for n in names) + \
           " | hasard : pire baisse 1 fois sur 20 | hasard : résultat médian sur 3 ans |"
    sep = "|---|" + "---|---|---|---|" * len(names) + "---|---|"
    lines = ["# Profil prudent : faut-il l'activer ?", "",
             f"Historique Binance jusqu'au {jour(end)}. Régénérer : "
             "`python -m research.profil_prudent --cache data_binance --univers data_univers`.", "",
             "Le profil prudent divise le risque de chaque nouvel achat par 2 quand le capital est à plus de "
             "10 % sous son plus haut (option `TG_DD_THROTTLE=0.10:0.5`, désactivée). Les pistes de la semaine "
             "(15/12/2026) le marquaient « à étudier » ; l'étude de septembre, sur les 21 paires, le trouvait "
             "moins bon sur 2018-2022 (`docs/ROBUSTESSE.md`).", "",
             "Protocole et règle de décision fixés avant les mesures : voir l'en-tête de "
             "`research/profil_prudent.py`.", ""]
    if btc:
        lines += ["BTC acheté au début de chaque période et conservé, sans rien faire : " + " ; ".join(
            f"{n} : {fr(x['total'], '+.0f')} % au total, pire baisse {fr(x['dd'], '.1f')} %"
            for n, x in zip(names, btc)) + ".", ""]
    for name, r in results.items():
        for kind, title in (("normal", "frais et glissement du bot (0,1 % + 0,1 % par côté)"),
                            ("doubled", "frais et glissement doublés")):
            lines += [f"## {name} — {title}", "", head, sep]
            for row in r[kind]:
                lines.append(f"| {row['label']} | " + " | ".join(_cell(m) for m in row["periods"]) +
                             f" | −{fr(row['luck_worst'], '.1f')} % | {fr(row['luck_median'], '+.0f')} % |")
            lines.append("")
    ok, checks = verdict(results, bot_universe)
    lines += ["## Verdict (règle fixée avant les mesures)", ""] + checks + [""]
    lines.append("**Proposition** : activer le profil prudent sur le bot paper (`TG_DD_THROTTLE=0.10:0.5` dans "
                 ".env), avec votre accord, puis le suivre ; la règle du code ne change pas sans nouvel examen."
                 if ok else
                 "**Pas de proposition** : le profil prudent reste une option désactivée. Il réduit la baisse "
                 "maximale, mais ne remplit pas toutes les conditions fixées d'avance.")
    lines += ["", "## Limites", "",
              "- Un backtest n'est pas une garantie de gain ; comparer toujours à BTC conservé sur la même "
              "période (`docs/STRATEGIES.md`).",
              "- Le Calmar avantage mécaniquement un profil qui réduit la baisse : le rendement par an se lit à "
              "côté.",
              "- Univers du bot paper : biais du survivant (cryptos liquides aujourd'hui, `docs/UNIVERS_CRYPTO.md`).",
              "- La période jamais vue est courte : elle informe, elle ne décide pas."]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    """Charge les deux univers, mesure, écrit le rapport."""
    def extra(ap: Any) -> None:
        ap.add_argument("--univers", default="data_univers", help="historique et liste des candidats")
    args = study_args("Profil prudent de TrendGuard", "docs/PROFIL_PRUDENT.md", argv, extra)
    close, volume, universes = load_universes(args.cache, args.univers)
    end = str(close.index[-1].date())
    periods = [DESIGN, (VERIFY_START, end), (UNSEEN_START, end)]
    results = {name: {"normal": measure(close, volume, u, periods),
                      "doubled": measure(close, volume, u, periods, doubled=True)}
               for name, u in universes.items()}
    bot_universe = list(universes)[-1]
    write_report(render(results, bot_universe, end, btc_hold(close, periods)), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
