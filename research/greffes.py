#!/usr/bin/env python3
"""
Les idées classiques du trading, greffées une à une sur la règle du bot : étude
reproductible (docs/GREFFES.md).

Les vidéos, les livres et les cours de trading reviennent toujours aux mêmes
règles : moyennes mobiles, RSI, MACD, bandes de Bollinger, stops en
pourcentage, objectifs. L'étude des sources (docs/ETUDE.md) greffe celles
qu'une source dit vraiment ; cette étude les essaie toutes d'avance, avec leur
valeur usuelle, pour savoir ce que la règle de TrendGuard a à y gagner.

Protocole fixé avant les mesures (trendguard/greffes.py, écrit et enregistré
le 23/12/2026 avant le premier rejeu) :
  - les idées sont les 22 briques de la liste fermée, à leur valeur usuelle,
    dans tous leurs modes de greffe (27 essais, sans le réglage que le bot a
    déjà), aucun choisi après coup ;
  - huit épreuves, dans l'ordre ; la marge exigée sur le Calmar tient compte
    du nombre d'essais (7 %) ;
  - la période jamais vue n'est montrée que pour information ;
  - rien n'est appliqué au bot : une idée qui réussit tout est proposée, puis
    vous décidez.

  python -m research.greffes --cache data_binance
  python -m research.greffes --cache data_binance --idee "rsi_sous:jours=14,seuil=30:porte"

La seconde commande refait l'étude d'une seule idée, celle d'une proposition du
Conseiller, avec la marge des idées déjà essayées (--essayees).
"""

from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional

from research.commun import load_binance, study_args, write_report
from trendguard import etude_briques as briques
from trendguard import etude_rejeu as rejeu
from trendguard import greffes as gr
from trendguard import trend_strategy as ts
from trendguard.texte import fr, jour


def classics() -> List[gr.Idea]:
    """Toutes les greffes de la liste fermée, à la valeur usuelle, sauf le
    réglage que le bot a déjà (stop initial à 3 × la volatilité)."""
    out = []
    for kind, modes in gr.MODES.items():
        vals, _ok = briques.checked(kind, {}, {})
        out += [gr.Idea(kind, tuple(vals.items()), mode) for mode in modes]
    return [idea for idea in out if not gr.same_as_rule(idea)]


def _row(r: Dict[str, Any], first: str, second: str, unseen: Optional[str]) -> str:
    def cell(name: str) -> str:
        x = r["periodes"].get(name) or {}
        return "—" if x.get("calmar") is None else f"{fr(x['calmar'])} ({fr(x['cagr'], '+.0f')} %/an, {x['trades']} trades)"
    last = r["periodes"].get(unseen or "") or {}
    total = "—" if last.get("total") is None else f"{fr(last['total'], '+.1f')} %"
    passed = sum(1 for t in r["epreuves"] if t["ok"])
    end = "**à étudier**" if r["code"] == "a_etudier" else r["raison"]
    return f"| {r['texte']} | {cell(first)} | {cell(second)} | {total} | {passed} | {end} |"


def render(results: List[Dict[str, Any]], b: gr.Bench, tried: int) -> str:
    """Le rapport : la règle, puis chaque idée, de la plus proche à la moins proche."""
    first, second = b.periods[0][0], b.periods[1][0]
    unseen = b.unseen[0] if b.unseen else None
    rule = {"texte": "**Règle du bot**", "code": "", "raison": "référence", "epreuves": [], "periodes": {
        name: rejeu.summary(b.period(None, k), start, end) for k, (name, start, end) in enumerate(b.periods)}}
    if b.unseen:
        name, start, end = b.unseen
        rule["periodes"][name] = rejeu.summary(b.run(None, start, end).metrics, start, end)
    good = [r for r in results if r["code"] == "a_etudier"]
    out = ["# Les idées classiques du trading, greffées sur la règle du bot", "",
           f"Rapport de `python -m research.greffes --cache data_binance` : {len(b.close.columns)} cryptos du bot, données "
           f"jusqu'au {jour(b.end)}, frais et glissement du bot. Protocole : `trendguard/greffes.py`, écrit avant les "
           f"mesures. {tried} idées essayées : marge exigée sur le Calmar de {fr(gr.margin(tried) * 100, '.0f')} %.", "",
           "## Résultat", ""]
    out += ([f"- **{r['texte']}** réussit les huit épreuves : à étudier, puis votre accord." for r in good]
            or ["Aucune idée ne réussit toutes les épreuves : **la règle du bot tient**. Rien ne change dans le bot."])
    out += ["", f"| Idée | {first} : Calmar | {second} : Calmar | Jamais vue (total) | Épreuves réussies | Issue |",
            "| --- | --- | --- | --- | --- | --- |", _row(rule, first, second, unseen).replace("| 0 | référence", "| | référence")]
    out += [_row(r, first, second, unseen) for r in results]
    long = [r for r in results if len(r["epreuves"]) > len(gr.FIRST)]
    if long:
        out += ["", "## Le détail des idées qui passent les deux premières épreuves", ""]
        for r in long:
            out += [f"### {r['texte'][:1].upper()}{r['texte'][1:]}", ""]
            out += [f"- {'✓' if t['ok'] else '✗'} {t['nom']} : {t['detail']}" for t in r["epreuves"]] + [""]
    out += ["", "## Comment lire ce tableau", "",
            "- Calmar : rendement annuel divisé par la pire baisse. Les deux premières épreuves comparent chaque idée à la "
            "règle du bot sur 2018-2022 **et** depuis 2023 ; les six suivantes ne sont passées que par une idée qui les "
            "réussit.",
            f"- La période jamais vue (depuis le {jour(ts.UNSEEN_START)}, après le gel des paramètres du bot) est montrée "
            "pour information, en rendement total : elle ne décide de rien.",
            "- Un résultat passé ne promet rien pour la suite."]
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    def extra(ap: Any) -> None:
        ap.add_argument("--idee", default="", help="une seule idée, par sa clé (proposition du Conseiller)")
        ap.add_argument("--essayees", type=int, default=0, help="idées déjà essayées (marge exigée)")
    args = study_args("Idées greffées sur la règle du bot", "docs/GREFFES.md", argv, extra)
    b = gr.Bench(rejeu.prepare(*load_binance(args.cache)))
    ideas = [gr.parse(args.idee)] if args.idee else classics()
    tried = max(args.essayees, len(ideas))
    results = []
    for k, idea in enumerate(ideas):
        print(f"  {k + 1}/{len(ideas)} {idea.text}", file=sys.stderr, flush=True)
        results.append(gr.examine(b, idea, tried))
    results.sort(key=lambda r: (r["code"] != "a_etudier", -r["proche"]))
    text = render(results, b, tried)
    if args.idee:
        print(text)                                    # une idée seule : à l'écran, sans écraser l'étude
        return 0
    write_report(text, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
