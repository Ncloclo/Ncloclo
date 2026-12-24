"""
Vos sections montrées : la page « Sections » du panneau, la commande
`sections` et les réponses de Rachelle disent la même chose, tirée du même
carnet (sections_suivi.py ; docs/SECTIONS.md). Les phrases sont dans
sections_texte.py.

    python trendguard_bot.py sections                                # vos sections, leur portefeuille fictif
    python trendguard_bot.py sections minimum                        # somme minimale, selon le nombre
    python trendguard_bot.py sections minimum crypto=5 devises=2     # … pour ces nombres-là
    python trendguard_bot.py sections minimum devises                # … pour une section, ou une valeur : apple
    python trendguard_bot.py sections avec 200                       # l'inverse : ce que 200 USDT permettent
    python trendguard_bot.py sections lire                           # tout relire maintenant
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

import v29

from . import (
    acces,
    catalogue,
    market_watch,
    reglages,
    savoir,
    sections,
    valeurs_noms,
)
from . import capital_minimum as cm
from . import sections_suivi as su
from . import sections_texte as tx
from .commun import as_number
from .config import load_guard_config_from_env
from .systeme import known_state, read_state
from .texte import fr, jour


def _where(r: Dict[str, Any]) -> str:
    """Où ce marché s'achète, en clair."""
    return str(tx.SAID["fr"]["where"][r["kind"]]).format(s=r["symbol"])


# Ce que la page reçoit de chaque marché ; le reste est dans « Toutes les valeurs ».
SHOWN = ("key", "code", "section", "name", "kind", "symbol", "state", "up", "signal", "stop_pct", "fees_pct", "need", "rough")


def view(book: Any, told: Dict[str, Any], cryptos: Sequence[str]) -> Dict[str, Any]:
    """La page « Sections » : votre choix, ce que chaque section demande et
    contient, le tableau selon le nombre, le portefeuille fictif et les essais
    terminés. `told` : votre choix (sections.read_choices) ; `cryptos` : celles
    du bot. « known » : les valeurs qu'on peut choisir, « studied » : celles de
    l'étude."""
    book = book if isinstance(book, dict) else {}
    history = (book.get("choices") or []) if told["unreadable"] else told["history"]
    choice, table = sections.current(history), book.get("table") or []
    seen, every = (book.get("seen") or {}).get("choice", ""), su.followed(book, cryptos)
    counted = {s["id"]: s for s in catalogue.overview(table)} if table and "full" in table[0] else {}
    out = []
    for section, name in acces.SECTIONS:
        inside, now = [r for r in table if r["section"] == section], counted.get(section) or {}
        out.append(dict(choice["sections"][section], id=section, name=name, followed=len(inside), usable=len(cm.usable(table, section)),
                        **{k: now.get(k) for k in ("rising", "falling", "open")}, signals=len(now.get("signals") or []),
                        study={k: list(v) for k, v in sections.STUDY[section].items()}))
    return {"day": book.get("day"), "error": book.get("error") or "", "unread": [a.upper() for a in book.get("unread") or []],
            "unreadable": told["unreadable"], "saved": bool(history), "since": choice["day"],
            "pending": bool(table) and str(choice.get("at") or "") != seen,
            "capital": choice["capital"], "bounds": [sections.LEAST, sections.MOST], "sections": out,
            "rows": [dict({k: r[k] for k in SHOWN}, full=(full := r.get("full") or r["name"]),
                          en=valeurs_noms.ENGLISH.get(r["code"], full), where=_where(r),
                          why=cm.WHY.get(r["state"], "")) for r in table], "grid": cm.grid(table),
            "trial": catalogue.spoken(book.get("trial"), table), "archives": book.get("archives") or [], "study_end": sections.STUDY_END,
            "study_cryptos": sections.STUDY_CRYPTOS, "study_total": sections.STUDY_TOTAL, "total_end": sections.TOTAL_END,
            "minimum_error": book.get("filters_error") or "",
            "known": {k: sections.tradable(k, every) for k, _n in acces.SECTIONS},
            "studied": {k: sections.studied(k, cryptos) for k, _n in acces.SECTIONS}}


def marked(seen: Dict[str, Any], book: Any, told: Dict[str, Any], cryptos: Sequence[str]) -> Dict[str, Any]:
    """Le catalogue (catalogue.view) avec ce qui est à vous : chaque valeur dit
    si votre choix permet de l'acheter (« mine ») et si le portefeuille fictif
    la tient (« held ») ; chaque section, si elle est ouverte, la poche qu'il
    faut pour un marché de votre choix (« entry ») et où en est la sienne."""
    book = book if isinstance(book, dict) else {}
    choice = sections.current((book.get("choices") or []) if told["unreadable"] else told["history"])
    mine, trial = sections.wanted(choice, cryptos, su.followed(book, cryptos)), book.get("trial") or {}
    held, pockets = {p["key"] for p in trial.get("positions") or []}, {p["section"]: p for p in trial.get("pockets") or []}
    rows = [dict(r, mine=r["key"] in mine, held=r["key"] in held) for r in seen["rows"]]
    needs = {s["id"]: [r["need"] for r in rows if r["section"] == s["id"] and r["mine"] and r["need"] is not None]
             for s in seen["sections"]}
    return dict(seen, rows=rows, sections=[
        dict(s, on=choice["sections"][s["id"]]["on"], chosen=len(needs[s["id"]]), entry=min(needs[s["id"]], default=None),
             pocket=pockets.get(s["id"])) for s in seen["sections"]])


def told_value(r: Dict[str, Any]) -> Dict[str, Any]:
    """Une valeur pour sa fenêtre de détail : où elle s'achète, ou pourquoi on ne peut pas."""
    return dict(r, where=_where(r) if r["kind"] else "", why=cm.WHY.get(r["state"], ""))


KEPT = {sections.AUTO: "les valeurs étudiées", sections.ALL: "toutes les valeurs"}


def journal(book: Dict[str, Any]) -> str:
    """La ligne du journal après une lecture."""
    trial = book.get("trial") or {}
    return (f"{len(book.get('table') or [])} valeurs au {jour(book.get('day'))}, portefeuille fictif "
            f"{fr(trial.get('equity', 0.0), ',.2f')} USDT")


def render(seen: Dict[str, Any]) -> str:
    """Vos sections, pour la commande (view)."""
    lines = ["Vos sections, en argent fictif (docs/SECTIONS.md)", ""]
    if not seen["rows"]:
        return "\n".join(lines + ["Pas encore de lecture : la première se fait avec le noyau de savoir."])
    for s in seen["sections"]:
        kept, r = KEPT.get(s["mode"]) or f"{len(s['codes'])} valeur(s) cochée(s)", s["study"]["all" if s["mode"] == sections.ALL else "auto"]
        lines.append(f"  [{'x' if s['on'] else ' '}] {s['name']:<20} {s['usable']} achetables sur {s['followed']} suivies, "
                     f"{kept if s['on'] else 'fermée'} ; par trade dans l'étude : {fr(r[0], '+.2f')} R puis {fr(r[1], '+.2f')} R")
    lines += ["", tx.trial_text(seen["trial"])]
    if seen["error"]:
        lines.append(f"Dernière lecture ratée : {seen['error']}.")
    return "\n".join(lines)


def render_grid(seen: Dict[str, Any]) -> str:
    """La somme minimale selon le nombre de valeurs, pour la commande."""
    lines = [f"Somme minimale selon le nombre de valeurs, clôtures du {jour(seen['day'])} (USDT, stops du jour)", "",
             "  " + f"{'Nombre':<8}" + "".join(f"{n[:12]:>14}" for _k, n in acces.SECTIONS) + f"{'Les six':>12}"]
    for r in seen["grid"]:
        cells = [r["cells"].get(k) for k, _n in acces.SECTIONS]
        lines.append("  " + f"{r['n'] or 'toutes':<8}" + "".join(
            f"{tx.FRENCH.usdt(c['need'])[:-5] if c else '–':>14}" for c in cells) + f"{tx.FRENCH.usdt(r['total'])[:-5]:>12}")
    return "\n".join(lines + ["", "Une poche égale par section : la plus exigeante fixe la taille de toutes."])


def main(argv: Optional[List[str]] = None) -> int:
    """Commande `sections` : état (défaut), minimum [section=nombre, section
    ou valeur…], avec montant, lire."""
    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(description="Vos sections, en argent fictif")
    ap.add_argument("action", nargs="?", default="etat", choices=["etat", "minimum", "avec", "lire"])
    ap.add_argument("nombres", nargs="*", help="(minimum) crypto=5 devises=2, une section ou une valeur ; (avec) montant "
                                               "en USDT")
    args = ap.parse_args(argv)
    amount = as_number(args.nombres[0]) if args.action == "avec" and args.nombres else None
    if args.action == "avec" and not amount:
        ap.error("dites avec combien : sections avec 200")
    env = load_guard_config_from_env()
    gcfg = reglages.as_applied(env, known_state(lambda: read_state(env.db_file))[0])     # les cryptos que le bot suit vraiment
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
        print(tx.answer(seen, "", capital=amount))
    elif args.nombres:
        asked = " ".join(re.sub(r"^(.+)=(\d+)$", r"\2 \1", x) for x in args.nombres)
        cryptos = [r["code"] for r in seen["rows"] if r["section"] == acces.CRYPTO and r["code"] in asked.lower().split()]
        print(tx.answer(seen, asked, cryptos=cryptos).replace("**", ""))
    else:
        print(render_grid(seen))
    return 0


if __name__ == "__main__":
    sys.exit(main())
