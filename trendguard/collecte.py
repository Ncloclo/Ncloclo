"""
Collecte : une lecture d'Internet par le noyau de savoir, source par source
(docs/SAVOIR.md).

Le bot lance cette commande toutes les 15 minutes, dans un processus séparé :
les textes d'abord (presse, moteurs de recherche, forums : savoir.collect),
puis les carnets d'information (READINGS), chacun à son rythme : un carnet
encore frais n'est pas relu, donc rien n'est écrit sur lui. Une source en
panne est dite dans le journal et n'empêche jamais les suivantes.

  python trendguard_bot.py savoir              # bilan
  python trendguard_bot.py savoir collecter    # une lecture d'Internet
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterator, List, Optional, Sequence, Tuple

import v29

from . import (
    analyste,
    bibliotheque,
    bourses,
    brvm,
    cot,
    courtiers,
    enso,
    evenements,
    flux,
    multi_actifs,
    pays,
    savoir,
    sections_suivi,
    sections_vue,
)
from .config import load_guard_config_from_env
from .market_watch import http_get
from .texte import fr, jour


def _cache(name: str) -> str:
    """Dossier de données d'une source, à côté du bot."""
    return os.path.join(v29.FILES_DIR, name)


def _just_read(book: Dict[str, Any], now: datetime) -> bool:
    """Carnet relu à l'instant, et non gardé d'une lecture précédente."""
    return book.get("tried_at") == now.isoformat(timespec="seconds")


def _outcome(name: str, book: Dict[str, Any], now: datetime, text: Callable[[Dict[str, Any]], str]) -> Iterator[str]:
    """La ligne d'une lecture faite à l'instant : son résultat, ou sa panne."""
    if _just_read(book, now):
        yield f"{name} : " + (f"lecture ratée ({book['error']})" if book.get("error") else text(book))


# ---------- Les carnets : (noyau de savoir, instant, configuration) -> lignes du journal ----------

def _calendar(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    evenements.refresh(memory, now, http_get)
    yield from ()                        # affiché ailleurs : rien à écrire dans le journal


def _research(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = bibliotheque.refresh(memory, now, lambda url: http_get(url, bibliotheque.TIMEOUT))
    yield from _outcome("bibliothèque de recherche", book, now, lambda b: (
        f"{len(b.get('new') or [])} nouveau(x) travail(aux) pertinent(s), {len(b.get('papers') or [])} gardés"))


def _stablecoins(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    flux.refresh(memory, now, http_get)
    yield from ()                        # affiché ailleurs : rien à écrire dans le journal


def _markets(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = multi_actifs.refresh(memory, now, lambda url: http_get(url, 60), _cache("data_multi"), gcfg.paper_capital)
    yield from _outcome("marchés hors cryptos", book, now, lambda b: (
        f"{len(b.get('rows') or [])} marchés lus, portefeuille fictif {fr(b['portfolio']['equity'], ',.2f')} USDT"))


def _sections(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = sections_suivi.refresh(memory, now, gcfg, _cache(sections_suivi.CACHE), _cache("data_multi"),
                                  lambda url: http_get(url, 60))
    yield from _outcome("vos sections", book, now, sections_vue.journal)


def _funds(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = cot.refresh(memory, now, lambda url: http_get(url, cot.TIMEOUT))
    yield from _outcome("rapport COT", book, now, lambda b: (
        f"{len(b.get('positions') or {})} marchés lus" + (f", {len(b['errors'])} en panne" if b.get("errors") else "")))


def _climate(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = enso.refresh(memory, now, lambda url: http_get(url, enso.TIMEOUT))
    yield from _outcome("climat (ENSO)", book, now, lambda b: enso.phase_text(b["etat"]))


def _commodities(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = analyste.refresh(memory, now, _cache("data_multi"))
    if _just_read(book, now):
        yield (f"analyste : {len(book.get('analyses') or [])} marchés, {len(book.get('alertes') or [])} alerte(s), "
               f"{len(book.get('surveillance') or [])} en surveillance ; IA : "
               f"{(book.get('ia') or {}).get('etat', 'aucune')}")


def _brvm(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = brvm.refresh(memory, now, lambda url: http_get(url, 60), _cache("data_brvm"))
    yield from _outcome("BRVM", book, now, lambda b: (
        f"séance du {jour(b.get('session'))}, {len(b.get('stocks') or [])} actions, "
        f"historique de {b.get('sessions', 0)} séance(s)"))


def _exchanges(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = bourses.refresh(memory, now, lambda url: http_get(url, 120), _cache("data_bourses"), _cache("data_multi"))
    for source, part in (book.get("official") or {}).items():
        name = bourses.BY_ID.get(source, {}).get("name", source)
        yield from _outcome(name, part, now, lambda p: (
            f"séance du {jour(p.get('session'))}, {len(p.get('stocks') or [])} titres"))


def _brokers(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = courtiers.refresh(memory, now, [a.lower() for a in gcfg.universe])
    yield from _outcome("cours comparés", book.get("prices") or {}, now, lambda p: (
        f"{sum(1 for x in p.get('platforms') or [] if x['ok'])} plateformes lues, écart médian de Binance "
        f"{fr(p.get('median_gap_pct') or 0.0, '.2f')} %, écarts notables : "
        f"{', '.join(a.upper() for a in p.get('notable') or []) or 'aucun'}"))


def _countries(memory: savoir.Memory, now: datetime, gcfg: Any) -> Iterator[str]:
    book = pays.refresh(memory, now, lambda url: http_get(url, 60))
    yield from _outcome("pays du monde", book, now, lambda b: (
        f"{len(b.get('countries') or {})} pays lus à la Banque mondiale"))


Reading = Callable[[savoir.Memory, datetime, Any], Iterator[str]]
READINGS: Tuple[Tuple[Reading, str], ...] = (                       # lecture, ce que le journal dit d'une panne
    (_calendar, "calendrier économique illisible"),                 # au plus toutes les 6 heures
    (_research, "bibliothèque de recherche illisible"),             # arXiv : des pistes, une fois par jour
    (_stablecoins, "flux de stablecoins illisibles"),               # DefiLlama, une fois par jour
    (_markets, "marchés hors cryptos illisibles"),                  # Yahoo et portefeuille fictif, une fois par jour
    (_sections, "sections illisibles"),                             # bougies de Binance, une fois par jour, après minuit UTC
    (_funds, "rapport COT illisible"),                              # CFTC, une fois par jour
    (_climate, "climat (ENSO) illisible"),                          # NOAA, une fois par semaine
    (_commodities, "analyste en panne"),                            # une analyse par nouvelle séance
    (_brvm, "BRVM illisible"),                                      # une lecture par séance, après la clôture
    (_exchanges, "bourses du monde illisibles"),                    # Nigeria, Kenya, Maroc, BVMAC : après la séance
    (_brokers, "courtiers illisibles"),                             # cours : 6 heures ; comptes de démonstration : 1 heure
    (_countries, "pays du monde illisibles"),                       # Banque mondiale, une fois par semaine
)


def collect(memory: savoir.Memory, gcfg: Any, held: Sequence[str], now: datetime,
            say: Callable[[str], None] = print, readings: Sequence[Tuple[Reading, str]] = READINGS) -> None:
    """Une lecture complète : les textes, puis chaque carnet dont l'heure est
    venue. Chaque ligne du journal porte l'instant de la lecture."""
    stamp = f"{now:%Y-%m-%d %H:%M:%S} UTC"
    run = savoir.collect(memory, [a.lower() for a in gcfg.universe], held, now, watch_db=gcfg.watch_db)
    for read, failure in readings:
        try:
            for line in read(memory, now, gcfg):
                say(f"{stamp} {line}")
        except Exception as e:           # une source en panne n'arrête pas les suivantes
            say(f"{stamp} {failure} : {e}")
    told = [f"{word} : {', '.join(run[kind])}" for kind, word in (("errors", "en panne"), ("partial", "en partie"))
            if run[kind]]
    say(f"{stamp} lecture : {sum(run['read'].values())} texte(s) ; {' ; '.join(told) or 'toutes les sources lues'}")


def main(argv: Optional[List[str]] = None) -> int:
    """Commande `savoir` : bilan (défaut), ou une lecture d'Internet
    (collecter), calendrier économique et carnets compris."""
    ap = argparse.ArgumentParser(description="Noyau de savoir de TrendGuard")
    ap.add_argument("action", nargs="?", default="bilan", choices=["bilan", "collecter"])
    ap.add_argument("--detenues", default="", help="(collecter) cryptos détenues, séparées par des virgules")
    args = ap.parse_args(argv)
    v29.ensure_utf8_stdio()
    gcfg = load_guard_config_from_env()
    now = datetime.now(timezone.utc)
    memory = savoir.Memory(gcfg.savoir_db or savoir.DEFAULT_DB)
    try:
        if args.action == "collecter":
            collect(memory, gcfg, [a for a in args.detenues.split(",") if a], now)
        else:
            print(savoir.render(savoir.summary(memory, now.date().isoformat())))
        return 0
    finally:
        memory.close()


if __name__ == "__main__":
    sys.exit(main())
