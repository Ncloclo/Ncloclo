"""Quelles techniques d'achat et de vente gagnent, section par section ?
(docs/TECHNIQUES.md)

Dix-huit façons d'acheter et sept de vendre, tirées de la littérature, avec les
nombres de leurs sources. On choisit sur une époque (2000-2017), on vérifie une
seule fois sur deux autres (2018-2022, depuis 2023), par neuf épreuves écrites
avant toute mesure (trendguard/labo_epreuves.py).

    python -m research.techniques --telecharger        # une fois : l'historique depuis 1999
    python -m research.techniques
"""

from __future__ import annotations

import argparse
import json
import os
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np

import v29
from trendguard import acces
from trendguard import labo_epreuves as le
from trendguard import labo_moteur as lm
from trendguard import techniques as tq
from trendguard.labo_donnees import ALL_COINS, bench, download, last_day
from trendguard.markdown import format_markdown
from trendguard.texte import fr

from .commun import write_report

RULE = le.Pair("regle")
CHOICES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "trendguard", "techniques_etude.json")


# Écrits le 30/12/2026, après lecture des résultats : à relire si l'étude est refaite sur des données neuves.
SUMMARY: Tuple[str, ...] = (
    "Demande du propriétaire (29/12/2026) : améliorer les techniques d'achat et de vente de toutes les sections, « les plus puissantes, précises et robustes », "
    "après « tous les tests possibles ».",
    "",
    "Étude du 30/12/2026. Dix-huit façons d'acheter et sept de vendre, publiées par des chercheurs et des traders, avec les nombres de leurs sources. Elles sont "
    "rejouées sur les valeurs que l'on peut vraiment acheter, depuis 2000 (les cryptos depuis 2018), avec les frais de chaque marché. Le protocole a été écrit avant "
    "la première mesure : [TECHNIQUES_PROTOCOLE.md](TECHNIQUES_PROTOCOLE.md). Régénérer : `python -m research.techniques`.",
    "",
    "## En bref",
    "",
    "- **La règle du bot tient son rang.** Sur les cryptos, les matières premières et les indices, aucune des techniques vérifiées ne fait mieux qu'elle dans les deux "
    "époques.",
    "- **Sur les actions, une technique la dépasse** : acheter chaque mois celles qui ont le plus monté en un an, vendre sous la moyenne de 50 séances. Elle a donné "
    "+9,7 % par an de 2018 à 2022, puis +43,3 % depuis 2023. Garder toutes ces actions sans rien faire a donné +14,4 % puis +28,5 % : ce sont celles qui ont survécu "
    "jusqu'à aujourd'hui.",
    "- **Sur les devises et les obligations, rien ne gagne après frais.** Mieux vaut ne pas y trader.",
    "- **Aucune technique n'a réussi toutes les épreuves**, pas même la règle du bot. Huit ans de vérification ne suffisent pas à écarter la chance quand on a essayé "
    "dix-neuf couples. Elles sont donc suivies en argent fictif, par l'équipe du [trading auto](TRADING_AUTO.md).",
    "- **Rien ne change dans le bot.**",
    "",
    "Comment lire les tableaux : « par trade » compte le gain en R, en fois ce que le trade risquait. Le rapport de Sharpe compare le gain à l'agitation de la courbe : "
    "au-dessus de 1, c'est bon ; sous 0,5, c'est faible.")
CLOSING: Tuple[str, ...] = (
    "## Ce que l'étude a appris en chemin", "",
    "- **Le cours affiché ne dit pas tout.** Le fonds qui suit le gaz naturel perd environ 25 % par an face au contrat, celui du blé 10 % : il faut renouveler le contrat, "
    "et cela coûte. Les matières premières sont donc mesurées sur le fonds que l'on achète, et l'équipe n'achète ni gaz ni blé.",
    "- **Sur les cryptos, mieux vaut s'en tenir aux plus échangées.** Avec les 370 cryptos de Binance, rien ne passe, règle comprise. Avec les trente plus échangées de "
    "chaque jour, les quatre couples vérifiés gagnent dans les deux époques.",
    "- **Gagner souvent n'est pas gagner.** Acheter un creux de deux séances sur les indices réussit 64 fois sur 100, et ne rapporte pourtant que 1,7 % par an.",
    "- **Une règle peut dormir longtemps.** Celle du bot perdait 4 % par an sur les actions de 2000 à 2017.",
    "", "## Limites", "",
    "- **Les actions sont des survivantes** : celles d'aujourd'hui, rejouées dans le passé. Tout y paraît meilleur, à commencer par les garder sans rien faire.",
    "- **Ni dividendes, ni intérêts, ni rémunération de l'argent qui attend** ne sont comptés.",
    "- **Une partie des cryptos disparues manque** : Binance ne publie plus leurs cours.",
    "- **Le passé ne garantit rien.** Une technique qui a gagné sur trois époques peut perdre sur la quatrième.")


# ---------- Mesurer ----------

def _plain(f: Dict[str, float]) -> Dict[str, float]:
    return {k: round(float(v), 4) for k, v in f.items()}


def searched(task: Tuple[str, str, str]) -> Dict[str, Any]:
    """Une section, sur son époque de recherche seulement."""
    b = bench(*task)
    pairs, tried = le.search(b)
    e = b.epochs[0]
    return {"section": task[0], "values": len(b.sec.own), "since": str(b.sec.days[0].date()), "until": last_day(b.sec), "pairs": [list(p) for p in pairs],
            "rule": _plain(lm.figures(b.run(RULE, 0))), "held": _plain(lm.figures(lm.held_equal(b.sec, e.start, e.end, e.only))),
            "tried": [{"pair": list(r["pair"]), **_plain({k: v for k, v in r.items() if k != "pair"})} for r in tried]}


def verified(task: Tuple[Tuple[str, str, str], Tuple[str, str], int]) -> Dict[str, Any]:
    """Un couple, une seule fois, sur les époques de vérification."""
    where, pair, count = task
    b, mine = bench(*where), le.Pair(*pair)
    passed = le.trials(b, mine, count)
    proof = b.proof(mine)
    gained: Dict[str, float] = {}
    for x in proof.trades:
        gained[b.sec.own[x.code].code] = gained.get(b.sec.own[x.code].code, 0.0) + x.r
    top = sorted(gained.items(), key=lambda kv: -kv[1])
    return {"section": where[0], "pair": list(pair), "verdict": le.verdict(passed), "trials": [[x.key, bool(x.ok), round(float(x.value), 4), x.bar] for x in passed],
            "epochs": [_plain(lm.figures(b.run(mine, k))) for k in range(3)], "both": _plain(lm.figures(proof)),
            "best": [[c, round(r, 1)] for c, r in top[:5]], "worst": [[c, round(r, 1)] for c, r in top[-3:]]}


def held(task: Tuple[str, str, str]) -> Tuple[str, List[Dict[str, float]]]:
    """La section gardée sans rien faire, époque par époque."""
    b = bench(*task)
    return task[0], [_plain(lm.figures(lm.held_equal(b.sec, e.start, e.end, e.only))) for e in b.epochs]


def grouped(task: Tuple[Tuple[str, str, str], List[Tuple[str, str]]]) -> Dict[str, Any]:
    """L'ensemble d'une section : tous ces couples à la fois, à parts égales."""
    where, pairs = task
    b, mine = bench(*where), [le.Pair(*p) for p in pairs]
    parts = [b.together(mine, k) for k in range(3)]
    return {"section": where[0], "pairs": [list(p) for p in mine], "epochs": [_plain(lm.figures(r)) for r in parts], "both": _plain(lm.figures(lm.joined(parts[1:])))}


def better(mine: Dict[str, Any], other: Dict[str, Any]) -> bool:
    """Un meilleur Calmar dans les deux époques de vérification."""
    return all(a["calmar"] > b["calmar"] for a, b in zip(mine["epochs"][1:], other["epochs"][1:]))


def followed(rows: List[Dict[str, Any]], group: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Ce que suit une section à la fin. La règle gelée, si elle réussit les
    épreuves 1 à 4, ne cède sa place qu'à ce qui fait mieux qu'elle dans les deux
    vérifications ; si elle échoue, le meilleur couple ; sinon rien."""
    rule = next(r for r in rows if r["pair"] == list(RULE))
    kept = sorted((r for r in rows if r is not rule and r["verdict"] != le.REFUSED), key=lambda r: -r["both"]["calmar"])
    if not all(ok for _name, ok, _v, _bar in rule["trials"][:4]):
        return {"status": kept[0]["verdict"], "pairs": [kept[0]["pair"]], "row": kept[0]} if kept else {"status": "ecart", "pairs": [], "row": rule}
    rivals = [r for r in kept if better(r, rule)] + ([group] if group is not None and better(group, rule) else [])
    if not rivals:
        return {"status": "regle", "pairs": [list(RULE)], "row": rule}
    best = max(rivals, key=lambda r: r["both"]["calmar"])
    return {"status": best.get("verdict", le.TRIED), "pairs": best["pairs"] if best is group else [best["pair"]], "row": best}


def study(ohlc: str, cryptos: str, workers: int, only: List[str], verify: bool) -> Dict[str, Any]:
    names = only or [*(k for k, _label in acces.SECTIONS), ALL_COINS]
    with ProcessPoolExecutor(workers) as pool:
        found = list(pool.map(searched, [(n, ohlc, cryptos) for n in names]))
        out: Dict[str, Any] = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "sections": {f["section"]: f for f in found}, "verified": []}
        if verify:
            count = sum(len(f["pairs"]) for f in found)
            tasks = [((f["section"], ohlc, cryptos), tuple(p), count) for f in found for p in [*f["pairs"], list(RULE)]]
            out["count"], out["held"] = count, dict(pool.map(held, [(n, ohlc, cryptos) for n in names]))
            for row in pool.map(verified, tasks):
                out["verified"].append(row)
                print(f"{row['section']:14s} {'+'.join(row['pair']):30s} {row['verdict']}", flush=True)
            by = {n: [r for r in out["verified"] if r["section"] == n] for n in names}
            stand = {n: [tuple(r["pair"]) for r in rows if all(ok for _t, ok, _v, _bar in r["trials"][:4])] for n, rows in by.items()}
            groups = {g["section"]: g for g in pool.map(grouped, [((n, ohlc, cryptos), p) for n, p in stand.items() if len(p) > 1])}
            out["groups"], out["followed"] = groups, {n: followed(rows, groups.get(n)) for n, rows in by.items()}
    return out


# ---------- Raconter ----------

EPOCHS = {False: ("2000 à 2017", "2018 à 2022", "depuis 2023"), True: ("2018 à 2022, une moitié", "2018 à 2022, l'autre moitié", "depuis 2023")}
TRIALS = {"trades": "assez de trades", "gain": "un gain au-delà de la marge d'erreur", "frais": "frais doublés", "retard": "un jour de retard",
          "voisins": "réglages voisins", "sans_meilleur": "sans sa meilleure valeur", "moities": "sur des moitiés de valeurs",
          "hasard": "mieux que des achats au hasard", "essais": "malgré le nombre d'essais"}
VERDICTS = {le.RETAINED: "retenue", le.TRIED: "à l'essai", le.REFUSED: "refusée", "regle": "la règle du bot", "ecart": "rien"}
LEAVING = {"propre": "", **{key: said for key, said, _en, _leave in tq.LEAVES}}


def named(pair: Sequence[str]) -> str:
    """« Force relative, vendue sous la moyenne de 50 séances »."""
    return tq.BY_KEY[pair[0]].name + (f", vendue {LEAVING[pair[1]]}" if LEAVING[pair[1]] else "")


def label(section: str) -> str:
    return "Cryptos, toutes" if section == ALL_COINS else acces.SECTION_NAME[section]


def _counted(section: str, values: int) -> str:
    """« 61 valeurs », ou lesquelles des cryptos sont achetées."""
    return f"les {lm.TRADED} plus échangées de chaque jour, parmi {values}" if section == acces.CRYPTO else f"{values} valeurs"


def _pct(v: float, d: int = 1) -> str:
    return fr(v * 100, f"+.{d}f") + " %"


def _missed(row: Dict[str, Any]) -> str:
    return ", ".join(TRIALS[name] for name, ok, _v, _bar in row["trials"] if not ok) or "aucune"


def outcome(data: Dict[str, Any], ohlc: str, cryptos: str) -> Dict[str, Any]:
    """Ce que suit chaque section, avec les chiffres que montre la page
    « Trading auto » et ceux qui servent à juger la suite (equipe_notes)."""
    out: Dict[str, Any] = {"at": data["at"][:10], "sections": {}}
    for name, f in data["followed"].items():
        if name == ALL_COINS:
            continue
        row, coin = f["row"], name == acces.CRYPTO
        shown = row if f["pairs"] else max((r for r in data["verified"] if r["section"] == name and r["pair"] != list(RULE)), key=lambda r: r["both"]["sharpe"])
        rs = [x.r for x in bench(name, ohlc, cryptos).proof(le.Pair(*shown["pair"])).trades]
        out["sections"][name] = {
            "status": f["status"], "buy": shown["pair"][0], "leave": shown["pair"][1], "mean_r": round(float(np.mean(rs)), 3), "spread_r": round(float(np.std(rs, ddof=1)), 3),
            "trades": len(rs), "missed": [t for t, ok, _v, _bar in shown["trials"] if not ok],
            "epochs": [{"name": EPOCHS[coin][k], "growth": e["growth"], "fall": e["fall"], "n": e["n"], "mean_r": round(e["mean_r"], 3), "held": data["held"][name][k]["growth"]}
                       for k, e in enumerate(shown["epochs"])]}
    return out


def _table(head: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(r) + " |" for r in rows), ""]


def report(data: Dict[str, Any]) -> str:
    """Le document : ce que suit chaque section, puis les deux étapes."""
    lines = ["# Techniques d'achat et de vente, section par section", "", *SUMMARY, "", "## Ce que suit chaque section", ""]
    rows = []
    for name, f in data["followed"].items():
        if name == ALL_COINS:
            continue
        a, b = f["row"]["epochs"][1:]
        said = "rien : aucune technique ne gagne" if f["status"] == "ecart" else " + ".join(named(p) for p in f["pairs"])
        rows.append([label(name), said, VERDICTS[f["status"]], *(("–", "–") if f["status"] == "ecart" else (f"{_pct(a['growth'])}, baisse {_pct(a['fall'], 0)}",
                     f"{_pct(b['growth'])}, baisse {_pct(b['fall'], 0)}")), "–" if f["status"] == "ecart" else _missed(f["row"])])
    lines += _table(["Section", "Technique suivie", "Statut", "2018-2022, par an", "Depuis 2023, par an", "Épreuves manquées"], rows)
    lines += ["## La recherche", "", "L'époque où l'on choisit : 2000 à 2017 (une crypto sur deux, 2018 à 2022, pour les cryptos). Les cinq meilleures façons "
              "d'acheter de chaque section, chacune avec sa meilleure vente. En gras : ce qui passe à la vérification.", ""]
    for name, f in data["sections"].items():
        best: Dict[str, Dict[str, Any]] = {}
        for r in sorted(f["tried"], key=lambda r: -r["sharpe"]):
            best.setdefault(r["pair"][0], r)
        rows = []
        for r in list(best.values())[:5]:
            mark = "**" if r["pair"] in f["pairs"] else ""
            rows.append([f"{mark}{named(r['pair'])}{mark}", _pct(r["growth"]), _pct(r["fall"], 0), fr(r["sharpe"], ".2f"), fr(r["n"], ",.0f"), fr(r["mean_r"], "+.2f") + " R"])
        rows += [[who, _pct(x["growth"]), _pct(x["fall"], 0), fr(x["sharpe"], ".2f"), fr(x["n"], ",.0f") if x["n"] else "–", fr(x["mean_r"], "+.2f") + " R" if x["n"] else "–"]
                 for who, x in (("*La règle du bot*", f["rule"]), ("*Tout garder sans rien faire*", f["held"]))]
        lines += [f"### {label(name)} ({_counted(name, f['values'])})", "", *_table(["Achat et vente", "Par an", "Pire baisse", "Sharpe", "Trades", "Par trade"], rows)]
    lines += ["## La vérification", "", f"Une seule fois, sur deux époques qui n'ont servi à rien choisir. {data['count']} couples en tout.", ""]
    for name in data["sections"]:
        rows = [[named(r["pair"]), VERDICTS[r["verdict"]], *(f"{_pct(e['growth'])}, {_pct(e['fall'], 0)}, {fr(e['mean_r'], '+.2f')} R" for e in r["epochs"][1:]), _missed(r)]
                for r in data["verified"] if r["section"] == name]
        g = data["groups"].get(name)
        if g:
            rows.append(["*Tous ceux qui tiennent, à parts égales*", "–", *(f"{_pct(e['growth'])}, {_pct(e['fall'], 0)}, {fr(e['mean_r'], '+.2f')} R" for e in g["epochs"][1:]), "–"])
        rows.append(["*Tout garder sans rien faire*", "–", *(f"{_pct(e['growth'])}, {_pct(e['fall'], 0)}" for e in data["held"][name][1:]), "–"])
        lines += [f"### {label(name)}", "", *_table(["Achat et vente", "Verdict", "2018-2022 : par an, baisse, par trade", "Depuis 2023", "Épreuves manquées"], rows)]
    lines += ["## Les techniques", "", "Chacune est essayée avec sa propre vente. Les trois meilleures de chaque section le sont ensuite avec six autres ventes : "
              + ", ".join(said for _key, said, _en, _leave in tq.LEAVES) + ".", "",
              *_table(["Technique", "Achat", "Sa propre vente", "Source"], [[x.name, x.how, x.sells, x.source] for x in (tq.BOT, *tq.TECHNIQUES)]), *CLOSING]
    return "\n".join(lines).rstrip("\n")


def main(argv: Optional[List[str]] = None) -> int:
    """L'étude entière : télécharger, mesurer, puis écrire le rapport et ce que
    suit chaque section. Une étude partielle s'affiche, sans rien écrire dans le
    dépôt."""
    ap = argparse.ArgumentParser(description="Techniques d'achat et de vente, section par section")
    ap.add_argument("--ohlc", default="data_techniques")
    ap.add_argument("--cryptos", default="data_sections")
    ap.add_argument("--telecharger", action="store_true")
    ap.add_argument("--processus", type=int, default=2)
    ap.add_argument("--sections", nargs="*", default=[])
    ap.add_argument("--recherche", action="store_true", help="l'époque de recherche seulement")
    ap.add_argument("--resultats", default="techniques.json", help="les mesures complètes")
    ap.add_argument("--reprendre", action="store_true", help="réécrire le rapport d'après --resultats, sans rien remesurer")
    ap.add_argument("--out", default="docs/TECHNIQUES.md")
    args = ap.parse_args(argv)
    v29.ensure_utf8_stdio()
    if args.telecharger:
        print("Sans historique :", ", ".join(download(args.ohlc)) or "aucun")
    if args.reprendre:
        with open(args.resultats, encoding="utf-8") as fh:
            data = json.load(fh)
    else:
        data = study(args.ohlc, args.cryptos, args.processus, args.sections, not args.recherche)
        with open(args.resultats, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=1)
    if args.recherche or args.sections:                          # étude partielle : rien n'est écrit dans le dépôt
        for name, f in data["sections"].items():
            print(f"\n== {name}")
            for r in sorted(f["tried"], key=lambda r: -r["sharpe"])[:12]:
                print(f"  {'+'.join(r['pair']):30s} {r['growth']:+7.1%} {r['fall']:6.0%} Sharpe {r['sharpe']:5.2f} n={r['n']:5.0f} R={r['mean_r']:+.2f}{'  <==' if r['pair'] in f['pairs'] else ''}")
        return 0
    with open(CHOICES, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(outcome(data, args.ohlc, args.cryptos), fh, ensure_ascii=False, indent=1)
        fh.write("\n")
    write_report(format_markdown(report(data)), args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
