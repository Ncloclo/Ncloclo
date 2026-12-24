"""Un catalogue d'essai, sans Internet : toutes les valeurs du bot par leur
vrai nom, avec des cours inventés (trendguard/catalogue.py)."""

from pathlib import Path
from typing import Any, Dict, List

from trendguard import acces, catalogue
from trendguard import multi_actifs as ma

NAMES: Dict[str, str] = dict(
    line.split(":", 1) for line in Path(__file__).with_name("cryptos_binance.txt").read_text("utf-8").splitlines()
    if not line.startswith("#"))
DAY = "2026-12-23"


def row(key: str, **facts: Any) -> Dict[str, Any]:
    """Une ligne du catalogue : en hausse, à 5 % de son plus haut, achetable ;
    `facts` remplace ce qu'il faut."""
    code, coin = key.removesuffix(acces.QUOTE), key.endswith(acces.QUOTE)
    access = acces.reference(key)
    return {**{"key": key, "code": code, "section": acces.section_of(key), "name": code.upper() if coin else ma.NAME[code],
               "full": NAMES.get(code, code.upper()) if coin else catalogue.label(code), "unit": catalogue.unit_of(key),
               "pegged": not coin and catalogue.pegged(code), "kind": access.kind, "symbol": access.symbol,
               "state": "" if access.kind else "sans_acces", "close": 100.0, "day": DAY, "d1": 1.0, "d7": 2.0, "d30": 3.0,
               "d365": 10.0, "gap": 4.0, "high": -5.0, "m90": 6.0, "calm": 1.2, "trend": True, "volume": 9e6 if coin else None,
               "up": True, "signal": False, "stop_pct": 8.0, "fees_pct": 5.0, "need": 30.0, "rough": 40.0}, **facts}


def everything() -> List[Dict[str, Any]]:
    """Les 860 valeurs et plus : les cryptos de Binance, puis tous les autres marchés."""
    return [row(c + acces.QUOTE) for c in NAMES] + [row(c) for c in acces.codes()]


def book(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {"day": DAY, "table": rows}
