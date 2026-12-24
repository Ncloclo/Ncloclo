"""
Vos sections montrées : la page « Sections » du panneau, la commande
`sections` et les réponses de Rachelle disent la même chose, tirée du même
carnet (sections_suivi.py ; docs/SECTIONS.md).

    python trendguard_bot.py sections                                # vos sections, leur portefeuille fictif
    python trendguard_bot.py sections minimum                        # somme minimale, selon le nombre
    python trendguard_bot.py sections minimum crypto=5 devises=2     # … pour ces nombres-là
    python trendguard_bot.py sections avec 200                       # l'inverse : ce que 200 USDT permettent
    python trendguard_bot.py sections lire                           # tout relire maintenant
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import unicodedata
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

import v29

from . import acces, market_watch, savoir, sections
from . import capital_minimum as cm
from . import sections_suivi as su
from .commun import as_number
from .config import load_guard_config_from_env
from .texte import fr, jour

# Comment on nomme une section dans une question ou une commande (sans accent).
WORDS: Dict[str, str] = {
    "crypto": r"cryptos?|cryptomonnaies?|crypto monnaies?|crypto actifs?|coins?",
    "forex": r"devises?|monnaies?|forex|currency|currencies",
    "commodities": r"matieres? premieres?|matieres|commodity|commodities",
    "indices": r"indices?|indexes|index",
    "stocks": r"actions?|stocks?|shares?",
    "bonds": r"obligations?|bonds?"}
NUMBERS = {w: n for n, words in enumerate((
    "zero aucun aucune no", "un une one", "deux two", "trois three", "quatre four", "cinq five", "six", "sept seven",
    "huit eight", "neuf nine", "dix ten"), start=0) for w in words.split()}
ONE = {"crypto": ("crypto", "cryptos"), "forex": ("devise", "devises"),
       "commodities": ("matière première", "matières premières"), "indices": ("indice", "indices"),
       "stocks": ("action", "actions"), "bonds": ("obligation", "obligations")}


def bare(text: str) -> str:
    """Minuscules, sans accent."""
    flat = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in flat if unicodedata.category(c) != "Mn")


def usdt(x: float) -> str:
    """Une somme minimale, arrondie au-dessus : arrondie en dessous, elle ne
    suffirait pas."""
    return fr(float(-(-x // 1)), ",.0f") + " USDT"


def counts_in(text: str) -> Dict[str, int]:
    """Les nombres d'une question : « 5 cryptos, deux devises et un indice » →
    {crypto : 5, forex : 2, indices : 1}."""
    flat = bare(text)
    number = r"(\d{1,3}|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")"
    out = {}
    for section, words in WORDS.items():
        found = re.search(rf"\b{number}\s+(?:{words})\b", flat)
        if found:
            out[section] = int(found[1]) if found[1].isdigit() else NUMBERS[found[1]]
    return out


def _where(r: Dict[str, Any]) -> str:
    """Où ce marché s'achète, en clair."""
    return {"binance": f"Binance ({r['symbol']})", "fonds": f"fonds {r['symbol']}, coté à New York",
            "lot": f"change {r['symbol']}, 0,01 lot", "unité": f"titre {r['symbol']}, coté à New York"}.get(
        r["kind"], "aucun accès connu")


def view(book: Any, told: Dict[str, Any], cryptos: Sequence[str]) -> Dict[str, Any]:
    """La page « Sections » : votre choix, ce que chaque section demande et
    contient, le tableau selon le nombre, le portefeuille fictif et les essais
    terminés. `told` : votre choix (sections.read_choices)."""
    book = book if isinstance(book, dict) else {}
    history = (book.get("choices") or []) if told["unreadable"] else told["history"]
    choice, table = sections.current(history), book.get("table") or []
    seen = (book.get("seen") or {}).get("choice", "")
    out = []
    for section, name in acces.SECTIONS:
        inside = [r for r in table if r["section"] == section]
        out.append(dict(choice["sections"][section], id=section, name=name, followed=len(inside),
                        usable=len(cm.usable(table, section)), up=sum(r["up"] for r in inside),
                        study=list(sections.STUDY[section])))
    return {"day": book.get("day"), "error": book.get("error") or "", "unread": [a.upper() for a in book.get("unread") or []],
            "unreadable": told["unreadable"], "saved": bool(history), "since": choice["day"],
            "pending": bool(table) and str(choice.get("at") or "") != seen,
            "capital": choice["capital"], "bounds": [sections.LEAST, sections.MOST], "sections": out,
            "rows": [dict(r, where=_where(r), why=cm.WHY.get(r["state"], "")) for r in table], "grid": cm.grid(table),
            "trial": book.get("trial"), "archives": book.get("archives") or [], "study_end": sections.STUDY_END,
            "study_total": sections.STUDY_TOTAL,
            "minimum_error": book.get("filters_error") or "", "known": {k: sections.tradable(k, cryptos)
                                                                      for k, _n in acces.SECTIONS}}


# ---------- Textes ----------

def _listed(counts: Dict[str, int]) -> str:
    """« 5 cryptos, 2 devises et 1 indice »."""
    words = [f"{n} {ONE[k][n > 1]}" for k, _n in acces.SECTIONS if (n := counts.get(k, 0))]
    return " et ".join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def minimum_text(table: Sequence[Dict[str, Any]], counts: Dict[str, int]) -> str:
    """La somme minimale pour ces nombres de marchés, et d'où elle vient."""
    calm, rough = cm.estimate(table, counts), cm.estimate(table, counts, "rough")
    if not calm["sections"]:
        return "Dites combien de marchés vous voulez dans chaque section : « 5 cryptos, 2 devises et 1 indice »."
    got = {k: x["count"] for k, x in calm["parts"].items()}
    lines = [f"Pour {_listed(got)} : **{usdt(calm['total'])}** au moins aujourd'hui, {usdt(rough['total'])} pour tenir "
             "aussi les jours agités."]
    n = calm["sections"]
    if n > 1:
        lines.append(f"- Une poche égale par section : {n} poches de {usdt(calm['pocket'])}. C'est {calm['limit']}, le "
                     "marché le plus exigeant, qui en fixe la taille.")
        lines += [f"- {acces.SECTION_NAME[k]} : {usdt(x['need'])} pour {x['count']} (le plus exigeant : {x['limit']})."
                  for k, x in calm["parts"].items()]
    else:
        lines.append(f"- C'est {calm['limit']}, le marché le plus exigeant, qui fixe la somme.")
    short = [f"{acces.SECTION_NAME[k]} : {x['asked']} demandés, {x['count']} achetables"
             for k, x in calm["parts"].items() if x["asked"] > x["count"]]
    return "\n".join(lines + ([f"- Au-delà, il n'y en a pas assez ({' ; '.join(short)})."] if short else []))


def reach_text(table: Sequence[Dict[str, Any]], capital: float, chosen: Sequence[str]) -> str:
    """La question inverse : avec ce capital, partagé en poches égales entre
    ces sections, combien de marchés sont achetables."""
    got = cm.reach(table, capital, chosen)
    n = len(chosen)
    head = f"Avec {usdt(capital)}" + (f" en {n} poches égales de {usdt(capital // n)}" if n > 1 else "") + " :"
    return "\n".join([head] + [f"- {acces.SECTION_NAME[k]} : {can} achetables sur {every}." for k, (can, every) in got.items()])


def trial_text(trial: Optional[Dict[str, Any]]) -> str:
    """Le portefeuille fictif de vos sections, en une phrase."""
    if not trial:
        return "Aucune section ouverte : pas de portefeuille fictif en cours."
    names = ", ".join(acces.SECTION_NAME[k].lower() for k in trial["sections"])
    if not trial.get("until"):
        return (f"Portefeuille fictif de {usdt(trial['capital'])} ouvert le {jour(trial['start'])} ({names}) : première "
                "décision à la clôture de minuit UTC.")
    btc = "" if trial.get("btc_pct") is None else f" ; BTC conservé : {fr(trial['btc_pct'], '+.1f')} %"
    return (f"Portefeuille fictif ouvert le {jour(trial['start'])} ({names}) : {fr(trial['equity'], ',.2f')} USDT le "
            f"{jour(trial['until'])}, soit {fr(trial['return_pct'], '+.2f')} % sur {usdt(trial['capital'])}{btc} ; "
            f"{len(trial['positions'])} position(s), {trial['trades']} trade(s) clos.")


def journal(book: Dict[str, Any]) -> str:
    """La ligne du journal après une lecture."""
    trial = book.get("trial") or {}
    return (f"{len(book.get('table') or [])} marchés au {jour(book.get('day'))}, portefeuille fictif "
            f"{fr(trial.get('equity', 0.0), ',.2f')} USDT")


def render(seen: Dict[str, Any]) -> str:
    """Vos sections, pour la commande (view)."""
    lines = ["Vos sections, en argent fictif (docs/SECTIONS.md)", ""]
    if not seen["rows"]:
        return "\n".join(lines + ["Pas encore de lecture : la première se fait avec le noyau de savoir."])
    for s in seen["sections"]:
        kept = "tous les marchés" if s["mode"] == sections.AUTO else f"{len(s['codes'])} marché(s) coché(s)"
        lines.append(f"  [{'x' if s['on'] else ' '}] {s['name']:<20} {s['usable']} achetables sur {s['followed']} suivis, "
                     f"{kept if s['on'] else 'fermée'} ; par trade dans l'étude : {fr(s['study'][0], '+.2f')} R puis "
                     f"{fr(s['study'][1], '+.2f')} R")
    lines += ["", trial_text(seen["trial"])]
    if seen["error"]:
        lines.append(f"Dernière lecture ratée : {seen['error']}.")
    return "\n".join(lines)


def render_grid(seen: Dict[str, Any]) -> str:
    """La somme minimale selon le nombre de marchés, pour la commande."""
    lines = [f"Somme minimale selon le nombre de marchés, clôtures du {jour(seen['day'])} (USDT, stops du jour)", "",
             "  " + f"{'Nombre':<8}" + "".join(f"{n[:12]:>14}" for _k, n in acces.SECTIONS) + f"{'Les six':>12}"]
    for r in seen["grid"]:
        cells = [r["cells"].get(k) for k, _n in acces.SECTIONS]
        lines.append("  " + f"{r['n'] or 'tous':<8}" + "".join(
            f"{usdt(c['need'])[:-5] if c else '–':>14}" for c in cells) + f"{usdt(r['total'])[:-5]:>12}")
    return "\n".join(lines + ["", "Une poche égale par section : la plus exigeante fixe la taille de toutes."])


def main(argv: Optional[List[str]] = None) -> int:
    """Commande `sections` : état (défaut), minimum [section=nombre…], avec
    montant, lire."""
    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Vos sections, en argent fictif")
    ap.add_argument("action", nargs="?", default="etat", choices=["etat", "minimum", "avec", "lire"])
    ap.add_argument("nombres", nargs="*", help="(minimum) section=nombre : crypto=5 devises=2 ; (avec) montant en USDT")
    args = ap.parse_args(argv)
    amount = as_number(args.nombres[0]) if args.action == "avec" and args.nombres else None
    if args.action == "avec" and not amount:
        ap.error("dites avec combien : sections avec 200")
    gcfg = load_guard_config_from_env()
    memory = savoir.Memory(gcfg.savoir_db or savoir.DEFAULT_DB, readonly=args.action != "lire")
    try:
        if args.action == "lire":
            su.refresh(memory, datetime.now(timezone.utc), gcfg, os.path.join(v29.FILES_DIR, su.CACHE),
                       os.path.join(v29.FILES_DIR, "data_multi"), lambda url: market_watch.http_get(url, 60), force=True)
        seen = view(memory.get(su.KEY), sections.read_choices(gcfg), gcfg.universe)
    finally:
        memory.close()
    if args.action in ("etat", "lire") or not seen["rows"]:
        print(render(seen))
    elif amount:
        print(reach_text(seen["rows"], amount, [s["id"] for s in seen["sections"] if s["on"]] or list(acces.SECTION_NAME)))
    elif args.nombres:
        print(minimum_text(seen["rows"], counts_in(" ".join(re.sub(r"^(.+)=(\d+)$", r"\2 \1", x) for x in args.nombres))))
    else:
        print(render_grid(seen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
