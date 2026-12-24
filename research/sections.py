#!/usr/bin/env python3
"""
Toutes les sections au même titre : cryptos, devises, matières premières,
indices, actions et obligations dans un même portefeuille. Comment partager le
capital, et que perd-on avec une petite somme ? Étude reproductible
(docs/SECTIONS_ETUDE.md ; règle : trendguard/sections_rejeu.py).

Protocole fixé le 24/12/2026, avant les mesures :
  - règle de TrendGuard, paramètres gelés ; régime BTC pour les cryptos, propre
    tendance de chaque marché pour les autres ; coût de l'accès retenu pour
    chacun (trendguard/acces.py : Binance 0,2 % par côté, fonds coté 0,05 %,
    change 0,01 %) ;
  - marchés : les 21 cryptos du bot et tous les autres marchés suivis qui ont
    un accès connu ; le fonds VN30 est écarté (trois ans sans cours) ;
  - quatre partages (sections_rejeu.SHARES). Le premier, au plus fort momentum,
    n'est là que pour comparaison : il ne traite pas les sections au même titre ;
  - périodes : 2018-2022 (conception), depuis 2023 (vérification), et la période
    jamais vue au gel des paramètres (24/05/2026 →) ;
  - verdict sans les actions (choisies parmi les plus grandes d'aujourd'hui :
    biais du survivant), qui sont montrées à part ;
  - partage retenu pour le portefeuille fictif « vos sections » : parmi les trois
    autres, celui dont le plus mauvais des deux Calmar (2018-2022, depuis 2023)
    est le meilleur ; à moins de 10 % d'écart, celui qui demande le moins de
    capital (tour, puis part égale, puis poches) ;
  - les sections ne sont dites meilleures que les cryptos seules que si leur
    Calmar est supérieur sur les deux périodes. Quel que soit le résultat, le bot
    et son essai ne changent pas : c'est un second portefeuille, fictif.

  python -m research.sections --cache data_multi --binance data_binance
"""

from __future__ import annotations

import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Dict, List, Optional, Sequence, Tuple

from research.commun import load_binance, study_args, write_report
from trendguard import acces
from trendguard import multi_actifs as ma
from trendguard import sections_rejeu as sr
from trendguard import trend_strategy as ts
from trendguard.texte import fr, fr_plain, jour

HOLES = ("vn_vn30",)                 # trois ans sans cours chez Yahoo
CAPITALS = (10_000.0, 1_000.0, 500.0, 200.0, 100.0, 50.0)
MARGIN = 0.10                        # écart de Calmar en dessous duquel le capital demandé départage
ALL = tuple(k for k, _n in acces.SECTIONS)
UNBIASED = tuple(k for k in ALL if k != "stocks")
Cell = Dict[str, Any]


def codes() -> List[str]:
    """Les marchés hors cryptos étudiés : un accès connu, un historique continu."""
    return [c for k in ALL[1:] for c in acces.codes_of(k) if acces.reference(c).kind and c not in HOLES]


def load(cache: str, binance: str) -> Tuple[Any, Any, Any]:
    """Cryptos (clôtures, volumes) et autres marchés, arrêtés au même jour."""
    close, volume = load_binance(binance)
    others = ma.load(cache, codes())
    end = min(close.index[-1], others.index[-1])
    return close.loc[:end], volume.loc[:end], others.loc[:end]


def run(frame: sr.Frame, mode: str, sections: Sequence[str], start: str, end: str, capital: float) -> ts.PortfolioResult:
    """Un partage, sur ces sections, d'un jour à l'autre."""
    inside = frozenset(a for a, m in frame.markets.items() if m.section in sections)
    if mode == sr.POCKETS:
        return sr.pockets(frame, start, end, capital, lambda _i: inside, sections)
    return sr.replay(frame, start, end, capital, lambda _i: inside, mode, len(sections))


def cell(r: ts.PortfolioResult) -> Cell:
    """Ce que le rapport garde d'un rejeu."""
    by: Dict[str, List[float]] = {}
    for t in r.trades:
        by.setdefault(acces.section_of(t["asset"]), []).append(float(t["r"]))
    m = r.metrics
    return {"cagr": m.get("cagr_pct", 0.0), "dd": m.get("max_dd_pct", 0.0), "calmar": m.get("calmar", 0.0),
            "total": m.get("total_return_pct", 0.0), "trades": int(m.get("trades", 0)),
            "invested": float(r.exposure.mean() * 100), "sections": {k: (len(v), sum(v)) for k, v in by.items()}}


_FRAME: Optional[sr.Frame] = None    # un par processus : construit une fois


def _start(cache: str, binance: str) -> None:
    global _FRAME
    _FRAME = sr.build(*load(cache, binance))


def _job(job: Tuple[str, Tuple[str, ...], str, str, float]) -> Cell:
    assert _FRAME is not None
    return cell(run(_FRAME, *job))


def chosen_share(rows: Dict[str, List[Cell]]) -> str:
    """Le partage retenu par la règle du protocole (deux premières périodes)."""
    worst = {k: min(rows[k][0]["calmar"], rows[k][1]["calmar"]) for k in (sr.TURNS, sr.EQUAL, sr.POCKETS)}
    best = max(worst.values())
    return next(k for k in worst if worst[k] >= best - MARGIN * abs(best))


def _line(label: str, cells: List[Cell]) -> str:
    parts = [f"{fr(c['cagr'], '+.1f')} % | {fr(c['dd'], '.1f')} % | {fr(c['calmar'], '.2f')} | {c['trades']}"
             for c in cells]
    return f"| {label} | " + " | ".join(parts) + " |"


def _shares_part(data: Dict[str, Any], end: str) -> List[str]:
    """Tableaux des partages, sans puis avec les actions."""
    head = " | ".join(f"{n} : par an | baisse | Calmar | trades" for n in (
        "2018-2022", f"2023 → {jour(end)}", f"24/05/2026 → {jour(end)}"))
    lines = []
    for title, key in (("Cinq sections, sans les actions (le verdict)", "unbiased"),
                       ("Six sections, actions comprises (biais du survivant)", "all")):
        lines += [f"## {title}", "", f"| Partage | {head} |", "|---|" + "---|" * 12,
                  _line("Cryptos seules (la règle du bot)", data["crypto"])]
        lines += [_line(name.capitalize(), data[key][mode]) for mode, name in sr.SHARES]
        lines += [_line("BTC conservé sans rien faire", data["btc"]), ""]
    return lines


def _verdict_part(data: Dict[str, Any], kept: str) -> List[str]:
    ref, got = data["crypto"], data["unbiased"][kept]
    better = all(got[k]["calmar"] > ref[k]["calmar"] for k in (0, 1))
    return ["## Verdict", "",
            f"- **Partage retenu : {dict(sr.SHARES)[kept]}** (règle fixée d'avance : le meilleur de ses plus "
            "mauvais Calmar ; à moins de 10 % d'écart, le moins de capital).",
            f"- **Mieux que les cryptos seules sur les deux périodes : {'oui' if better else 'non'}** (Calmar "
            f"{fr(got[0]['calmar'], '.2f')} puis {fr(got[1]['calmar'], '.2f')}, contre "
            f"{fr(ref[0]['calmar'], '.2f')} puis {fr(ref[1]['calmar'], '.2f')}).",
            f"- Part du capital investie en moyenne : {fr(got[0]['invested'], '.0f')} % puis "
            f"{fr(got[1]['invested'], '.0f')} %, contre {fr(ref[0]['invested'], '.0f')} % puis "
            f"{fr(ref[1]['invested'], '.0f')} % pour les cryptos seules.",
            "- Le bot et son essai ne changent pas : les sections vivent dans un second portefeuille, en "
            "argent fictif.", ""]


def _sections_part(data: Dict[str, Any], kept: str) -> List[str]:
    lines = ["## Ce que chaque section apporte", "",
             "Partage retenu, six sections, trades clos : nombre, et somme des R (1 R : ce que l'achat risquait).", "",
             "| Section | 2018-2022 : trades | somme | par trade | depuis 2023 : trades | somme | par trade |",
             "|---|---|---|---|---|---|---|"]
    for key, name in acces.SECTIONS:
        parts = []
        for c in data["all"][kept][:2]:
            n, total = c["sections"].get(key, (0, 0.0))
            parts.append(f"{n} | {fr(total, '+.1f')} R | " + (f"{fr(total / n, '+.2f')} R" if n else "—"))
        lines.append(f"| {name}{' (biais du survivant)' if key == 'stocks' else ''} | " + " | ".join(parts) + " |")
    return lines + [""]


def beside(kept: str) -> str:
    """Le partage montré à côté du retenu dans le tableau des petites sommes :
    un seul capital pour toutes les sections, ou les poches s'il est retenu."""
    return sr.TURNS if kept == sr.POCKETS else sr.POCKETS


def _capital_part(data: Dict[str, Any], kept: str) -> List[str]:
    names = dict(sr.SHARES)
    lines = ["## Avec une petite somme", "",
             f"Six sections, rendement total de chaque période, pour deux partages : {names[kept]} (retenu), et "
             f"{names[beside(kept)]}. Un achat trop petit pour être passé (5 USDT à la revente, un lot de change, un "
             "titre entier) est refusé.", "",
             "| Capital | Retenu : 2018-2022 | trades | depuis 2023 | trades | L'autre : 2018-2022 | trades | depuis "
             "2023 | trades |", "|---|---|---|---|---|---|---|---|---|"]
    for capital, got, other in data["capital"]:
        lines.append(f"| {fr_plain(capital)} USDT | " + " | ".join(
            f"{fr(c['total'], '+.0f')} % | {c['trades']}" for c in (*got, *other)) + " |")
    return lines + [""]


def render(data: Dict[str, Any], end: str) -> str:
    """Rapport Markdown : partages, verdict, apport de chaque section, petites
    sommes et limites."""
    kept = data["kept"]
    n = len(codes())
    lines = ["# Toutes les sections au même titre : que donnent-elles ensemble ?", "",
             f"Étude des 21 cryptos du bot et de {n} autres marchés (devises, matières premières, indices, actions, "
             f"obligations) jusqu'au {jour(end)}, avec la règle du bot inchangée. Protocole écrit avant les mesures : en "
             "tête de `research/sections.py`. Régénérer : `python -m research.sections --cache data_multi --binance "
             "data_binance`. Mode d'emploi : `docs/SECTIONS.md`.", "",
             "Les quatre façons de partager le capital :", "",
             *[f"- {name} ;" for _k, name in sr.SHARES[:-1]], f"- {sr.SHARES[-1][1]}.", ""]
    lines += _shares_part(data, end) + _verdict_part(data, kept) + _sections_part(data, kept)
    lines += _capital_part(data, kept)
    lines += ["## Limites", "",
              "- Un backtest n'est pas une garantie de gain, et le passé ne se répète pas.",
              "- Actions : choisies parmi les plus grandes d'aujourd'hui, leur passé est flatté. Elles ne comptent pas "
              "dans le verdict.",
              "- Les cours sont ceux des indices et des contrats à terme (Yahoo), en monnaie locale ; le fonds coté qui "
              "les suit peut s'en écarter (change, frais de gestion, renouvellement des contrats).",
              "- Les jetons d'actions de Binance n'existent que depuis 2026 : le passé suppose les mêmes frais.",
              "- Frais supposés par accès, à confirmer chez la plateforme ou le courtier ; un minimum fixe par ordre "
              "n'est pas compté ici (voir `docs/SECTIONS.md`)."]
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    """Rejoue chaque partage, applique la règle du protocole, écrit le rapport."""
    def extra(ap: Any) -> None:
        ap.add_argument("--binance", default="data_binance", help="historique des cryptos du bot")
        ap.add_argument("--processus", type=int, default=3, help="rejeux menés en même temps")
        ap.set_defaults(cache="data_multi")
    args = study_args("Toutes les sections au même titre", "docs/SECTIONS_ETUDE.md", argv, extra)
    close, volume, others = load(args.cache, args.binance)
    end = str(close.index[-1].date())
    periods = [("2018-01-01", "2022-12-31"), ("2023-01-01", end), ("2026-05-24", end)]
    jobs = [(mode, group, a, b, 10_000.0) for group in (UNBIASED, ALL) for mode, _n in sr.SHARES for a, b in periods]
    jobs += [(sr.TURNS, (acces.CRYPTO,), a, b, 10_000.0) for a, b in periods]
    with ProcessPoolExecutor(args.processus, initializer=_start, initargs=(args.cache, args.binance)) as pool:
        got = dict(zip(jobs, pool.map(_job, jobs)))

        def rows(group: Tuple[str, ...]) -> Dict[str, List[Cell]]:
            return {m: [got[(m, group, a, b, 10_000.0)] for a, b in periods] for m, _n in sr.SHARES}
        data: Dict[str, Any] = {"unbiased": rows(UNBIASED), "all": rows(ALL),
                                "crypto": [got[(sr.TURNS, (acces.CRYPTO,), a, b, 10_000.0)] for a, b in periods]}
        data["kept"] = kept = chosen_share(data["unbiased"])
        pair = (kept, beside(kept))
        small = [(m, ALL, a, b, c) for c in CAPITALS for m in pair for a, b in periods[:2]]
        more = dict(zip(small, pool.map(_job, small)))
    data["capital"] = [(c, *([more[(m, ALL, a, b, c)] for a, b in periods[:2]] for m in pair)) for c in CAPITALS]
    held = [ts.buy_and_hold(close, ["btc"], a, b) for a, b in periods]
    data["btc"] = [{"cagr": m["cagr_pct"], "dd": m["max_dd_pct"], "calmar": m["calmar"], "trades": "—"} for m in held]
    write_report(render(data, end), args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
