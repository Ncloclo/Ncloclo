"""
Positionnement des fonds : le rapport COT de la CFTC (prompt TrendGuard v1.2,
§5 « Analyste positionnement » et §18.5 « Indice COT »).

Chaque semaine, la CFTC (le gendarme des marchés à terme américains) publie
les positions des grandes catégories d'acteurs. Le bot lit, pour chaque
matière première de l'analyste, la position nette des « gestionnaires de
fonds » (managed money : fonds spéculatifs, CTA) dans le rapport désagrégé,
contrats à terme seuls, sur l'API publique de la CFTC (gratuite, sans clé).

Indice COT (§18.5) : (position nette − minimum sur 156 semaines) ÷ (maximum −
minimum) × 100. Au-dessus de 90, les fonds sont presque aussi acheteurs
qu'ils l'ont été en trois ans : le marché est exposé à leurs ventes ; sous
10, l'inverse. Un extrême peut durer longtemps : l'expert ne vote qu'aux
extrêmes, faiblement, et son poids suit ses résultats (post-mortem de
l'analyste).

Non couverts, dits tels quels : le Brent de référence (ICE Europe, hors de la
CFTC) et l'aluminium (seule la prime du Midwest est cotée aux États-Unis).
Information seulement : rien ici ne touche à la règle du bot.

  python trendguard_bot.py cot          # positions lues
  python trendguard_bot.py cot lire     # relire maintenant
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .texte import fr

KEY = "cot"                                     # méta du noyau de savoir
URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"   # désagrégé, contrats à terme seuls
WEEKS = 156                                     # trois ans, la fenêtre du prompt (§18.5)
FETCH_WEEKS = WEEKS + 4
MIN_WEEKS = 52                                  # moins d'un an d'historique : pas d'indice
STALE_DAYS = 14                                 # rapport plus vieux : donnée manquante
HIGH, LOW = 90.0, 10.0                          # extrêmes de l'indice
VOTE = 0.3                                      # avis de l'expert à un extrême (faible : un extrême peut durer)
REFRESH_HOURS, RETRY_HOURS = 24, 6
TIMEOUT = 60

# Matière première de l'analyste → contrat de la CFTC (code, nom).
CONTRACTS: Dict[str, Tuple[str, str]] = {
    "or": ("088691", "Or (COMEX)"), "argent": ("084691", "Argent (COMEX)"),
    "platine": ("076651", "Platine (NYMEX)"), "palladium": ("075651", "Palladium (NYMEX)"),
    "cuivre": ("085692", "Cuivre (COMEX)"), "wti": ("067651", "Pétrole WTI (NYMEX)"),
    "gaz": ("023651", "Gaz naturel Henry Hub (NYMEX)"), "essence": ("111659", "Essence RBOB (NYMEX)"),
    "fioul": ("022651", "Diesel ULSD de New York (NYMEX)"), "ble": ("001602", "Blé tendre SRW (CBOT)"),
    "mais": ("002602", "Maïs (CBOT)"), "soja": ("005602", "Soja (CBOT)"),
    "cafe": ("083731", "Café arabica C (ICE US)"), "sucre": ("080732", "Sucre n° 11 (ICE US)"),
    "coton": ("033661", "Coton n° 2 (ICE US)")}
NOT_COVERED: Dict[str, str] = {
    "brent": "le Brent de référence se traite à Londres (ICE Europe), hors des rapports de la CFTC",
    "aluminium": "seule la prime de l'aluminium du Midwest est cotée aux États-Unis, pas son prix"}

FIELDS = ("report_date_as_yyyy_mm_dd", "open_interest_all", "m_money_positions_long_all",
          "m_money_positions_short_all")


def url_for(code: str, weeks: int = FETCH_WEEKS) -> str:
    """Requête de l'API publique : les `weeks` derniers rapports d'un contrat."""
    if not code.isalnum():
        raise ValueError(f"code de contrat CFTC invalide : {code!r}")
    return URL + "?" + urllib.parse.urlencode({
        "$select": ",".join(FIELDS), "$where": f"cftc_contract_market_code='{code}'",
        "$order": "report_date_as_yyyy_mm_dd DESC", "$limit": str(weeks)})


def parse(raw: bytes) -> List[Dict[str, Any]]:
    """Rapports lus, du plus ancien au plus récent : date, intérêt ouvert,
    position nette des gestionnaires de fonds. Une ligne illisible est
    ignorée ; une date en double n'est gardée qu'une fois."""
    rows = json.loads(raw)
    if not isinstance(rows, list):
        raise ValueError("réponse de la CFTC inattendue")
    out: Dict[str, Dict[str, Any]] = {}
    for r in rows:
        try:
            day = str(r["report_date_as_yyyy_mm_dd"])[:10]
            datetime.fromisoformat(day)
            longs, shorts = int(r["m_money_positions_long_all"]), int(r["m_money_positions_short_all"])
            oi = int(r["open_interest_all"])
        except (KeyError, TypeError, ValueError):
            continue
        out[day] = {"date": day, "net": longs - shorts, "open_interest": oi}
    return [out[d] for d in sorted(out)]


def cot_index(nets: Sequence[int], weeks: int = WEEKS) -> Optional[float]:
    """Indice COT (§18.5) de la dernière semaine sur les `weeks` dernières ;
    None sans assez d'historique ou si la position n'a jamais bougé."""
    window = list(nets)[-weeks:]
    if len(window) < MIN_WEEKS:
        return None
    lo, hi = min(window), max(window)
    return None if hi == lo else (window[-1] - lo) / (hi - lo) * 100.0


def summarize(code: str, rows: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Ce que l'analyste garde d'un marché ; None sans rapport."""
    if not rows:
        return None
    last = rows[-1]
    idx = cot_index([r["net"] for r in rows])
    prev = rows[-2]["net"] if len(rows) >= 2 else None
    return {"marche": code, "contrat": CONTRACTS[code][1], "date": last["date"], "net": last["net"],
            "part_oi": round(last["net"] / last["open_interest"] * 100, 1) if last["open_interest"] else None,
            "indice": None if idx is None else round(idx, 1),
            "variation_semaine": None if prev is None else last["net"] - prev, "semaines": len(rows)}


def due(book: Any, now: datetime) -> bool:
    """À relire : une fois par jour, six heures après une panne."""
    from .market_watch import source_due
    return source_due(book, now, REFRESH_HOURS, RETRY_HOURS)


def refresh(memory: Any, now: datetime, fetch: Callable[[str], bytes], force: bool = False,
            markets: Sequence[str] = tuple(CONTRACTS)) -> Dict[str, Any]:
    """Lit les rapports s'il le faut (méta « cot » du noyau de savoir). Un
    contrat en panne n'empêche pas les autres ; ses dernières positions lues
    sont gardées."""
    from .market_watch import friendly_error
    book = memory.get(KEY)
    book = dict(book) if isinstance(book, dict) else {}
    if not (force or due(book, now)):
        return book
    book["tried_at"] = now.isoformat(timespec="seconds")
    positions = dict(book.get("positions") or {})
    errors: List[str] = []
    tried = [c for c in markets if c in CONTRACTS]
    for code in tried:
        try:
            s = summarize(code, parse(fetch(url_for(CONTRACTS[code][0]))))
        except Exception as e:                  # un contrat à la fois
            errors.append(f"{code} : {friendly_error(e)}")
            continue
        if s:
            positions[code] = s
    ok = len(errors) < len(tried)
    book.update(positions=positions, error="" if ok or not errors else errors[0], errors=errors)
    if ok:
        book["fetched_at"] = book["tried_at"]
    memory.put(KEY, book)
    return book


def fresh(entry: Any, now: datetime) -> bool:
    """Un rapport de moins de 14 jours (la CFTC publie chaque semaine)."""
    try:
        day = datetime.fromisoformat(str(entry["date"])).replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return False
    return now - day <= timedelta(days=STALE_DAYS)


def opinion(code: str, book: Any, now: datetime) -> Dict[str, Any]:
    """L'avis de l'analyste positionnement (§5) : il ne vote qu'aux extrêmes
    de l'indice, à contre-courant et faiblement ; ailleurs, il informe sans
    voter. Rend {avis, vote, texte, changerait, manque}."""
    if code in NOT_COVERED:
        return {"avis": 0.0, "vote": False, "texte": "", "changerait": "",
                "manque": f"positionnement des fonds : {NOT_COVERED[code]}"}
    entry = ((book or {}).get("positions") or {}).get(code) if isinstance(book, dict) else None
    if not entry or not fresh(entry, now):
        return {"avis": 0.0, "vote": False, "texte": "", "changerait": "",
                "manque": "positionnement des fonds (COT, CFTC) : rapport absent ou périmé"}
    idx = entry.get("indice")
    net = fr(entry["net"], "+,.0f")
    share = f", {fr(entry['part_oi'], '+.1f')} % de l'intérêt ouvert" if entry.get("part_oi") is not None else ""
    base = f"gestionnaires de fonds nets {net} contrats{share} (CFTC, rapport du {entry['date']})"
    if idx is None:
        return {"avis": 0.0, "vote": False, "texte": base + " ; historique trop court pour l'indice COT",
                "changerait": "", "manque": ""}
    text = f"{base} ; indice COT {fr(idx, '.0f')}/100 sur 3 ans"
    if idx >= HIGH:
        return {"avis": -VOTE, "vote": True, "manque": "",
                "texte": text + " : fonds presque au plus acheteurs, marché exposé à leurs ventes",
                "changerait": "l'indice COT repasse sous 80 sans baisse du cours (les acheteurs tiennent)"}
    if idx <= LOW:
        return {"avis": VOTE, "vote": True, "manque": "",
                "texte": text + " : fonds presque au plus vendeurs, marché exposé à leurs rachats",
                "changerait": "l'indice COT repasse au-dessus de 20 sans hausse du cours (les vendeurs tiennent)"}
    return {"avis": 0.0, "vote": False, "texte": text + " : positionnement non extrême", "changerait": "",
            "manque": ""}


def render(book: Any, now: datetime) -> str:
    """Les positions lues, en français simple."""
    if not isinstance(book, dict) or not book.get("positions"):
        err = (book or {}).get("error") if isinstance(book, dict) else ""
        return "Positionnement des fonds (COT) : rien de lu pour l'instant" + (f" ({err})." if err else ".")
    lines = [f"Positionnement des fonds (CFTC, rapport COT désagrégé) — lu le {str(book.get('fetched_at', ''))[:16]}"]
    for code in CONTRACTS:
        e = book["positions"].get(code)
        if not e:
            lines.append(f"  {CONTRACTS[code][1]:<34} non lu")
            continue
        o = opinion(code, book, now)
        idx = "—" if e.get("indice") is None else f"{fr(e['indice'], '.0f')}/100"
        tag = " (périmé)" if not fresh(e, now) else ""
        verdict = ("extrême acheteur" if o["avis"] < 0 else "extrême vendeur") if o["vote"] else "non extrême"
        lines.append(f"  {CONTRACTS[code][1]:<34} {e['date']}{tag}  net {fr(e['net'], '+,.0f'):>10}  "
                     f"indice {idx:>7}  {verdict}")
    for code, why in NOT_COVERED.items():
        lines.append(f"  {code:<34} non couvert : {why}")
    lines.append("Information seulement : l'analyste des matières premières en tient compte ; la règle du bot, "
                 "jamais.")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`cot` : positions lues ; `cot lire` : relire maintenant."""
    import argparse

    import v29

    from . import savoir
    from .config import load_guard_config_from_env
    ap = argparse.ArgumentParser(description="Positionnement des fonds (rapport COT de la CFTC)")
    ap.add_argument("action", nargs="?", default="etat", choices=["etat", "lire"])
    args = ap.parse_args(argv)
    v29.ensure_utf8_stdio()
    gcfg = load_guard_config_from_env()
    memory = savoir.Memory(gcfg.savoir_db or savoir.DEFAULT_DB)
    now = datetime.now(timezone.utc)
    try:
        if args.action == "lire":
            refresh(memory, now, lambda url: savoir.http_get(url, TIMEOUT), force=True)
        print(render(memory.get(KEY), now))
        return 0
    finally:
        memory.close()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
