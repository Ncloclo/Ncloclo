"""
Climat : l'oscillation ENSO (El Niño / La Niña), lue chez la NOAA (prompt
TrendGuard v1.2, §5 « Spécialiste agricole et softs : météo et ENSO », §8 et
annexe F).

ENSO est l'alternance, tous les deux à sept ans, entre un Pacifique tropical
plus chaud (El Niño) et plus froid (La Niña) que la normale. Elle déplace les
pluies et les sécheresses sur plusieurs continents, donc les récoltes. La
NOAA (l'agence météo américaine, domaine public, sans clé) publie l'indice
ONI : l'écart de température de surface de la mer, en °C, sur trois mois
glissants, dans la région Niño 3.4.

Définition de la NOAA : épisode El Niño quand l'ONI reste à +0,5 ou plus
pendant au moins cinq trimestres glissants consécutifs ; La Niña à −0,5 ou
moins. Force : faible sous 1,0, modéré sous 1,5, fort sous 2,0, très fort
au-delà.

Ce que le bot en fait : l'expert « climat » de l'analyste rappelle, pour les
marchés sensibles (blé, maïs, soja, sucre, café, coton, gaz), la phase en
cours et son effet habituel sur l'offre. Il ne vote pas : l'effet est connu
mais le bot ne l'a pas mesuré, et il peut être déjà dans le prix (« quel
risque météo est déjà dans le prix ? », §5). Information seulement : rien ici
ne touche à la règle du bot.

  python trendguard_bot.py enso          # phase lue
  python trendguard_bot.py enso lire     # relire maintenant
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .texte import fr

KEY = "enso"                                    # méta du noyau de savoir
URL = "https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt"
THRESHOLD = 0.5                                 # °C : seuil d'El Niño (+) et de La Niña (−)
RUN = 5                                         # trimestres consécutifs pour un épisode (NOAA)
STALE_DAYS = 75                                 # après la fin du dernier trimestre : donnée périmée
REFRESH_HOURS, RETRY_HOURS = 24 * 7, 6          # l'ONI paraît une fois par mois
TIMEOUT = 60
KEEP = 12                                       # trimestres gardés pour l'affichage

# Trimestres glissants du fichier, nommés par les initiales anglaises de leurs
# mois ; l'année du fichier est celle du mois du milieu.
SEASONS = ("DJF", "JFM", "FMA", "MAM", "AMJ", "MJJ", "JJA", "JAS", "ASO", "SON", "OND", "NDJ")
MONTHS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")
PHASE_NAMES = {"el_nino": "El Niño", "la_nina": "La Niña", "neutre": "neutre"}

# Effet habituel de chaque phase sur l'offre (connaissance générale [C]) :
# (sens attendu pour les cours, mécanisme). Les marchés absents ne sont pas
# sensibles au premier ordre.
EFFECTS: Dict[str, Dict[str, Tuple[str, str]]] = {
    "ble": {"el_nino": ("soutien", "sécheresse plus probable en Australie (récolte de blé réduite) ; Argentine "
                                   "plutôt arrosée"),
            "la_nina": ("mitigé", "Australie plutôt arrosée ; sécheresse plus probable en Argentine et dans les "
                                  "grandes plaines américaines (blé d'hiver)")},
    "mais": {"el_nino": ("pression", "pluies plutôt favorables en Argentine et au sud du Brésil, été souvent "
                                     "clément dans la Corn Belt"),
             "la_nina": ("soutien", "sécheresse plus probable en Argentine et au sud du Brésil")},
    "soja": {"el_nino": ("pression", "pluies plutôt favorables en Argentine et au sud du Brésil"),
             "la_nina": ("soutien", "sécheresse plus probable en Argentine et au sud du Brésil")},
    "sucre": {"el_nino": ("soutien", "mousson indienne souvent plus faible, sécheresse plus probable en Thaïlande"),
              "la_nina": ("pression", "mousson indienne souvent bonne")},
    "cafe": {"el_nino": ("soutien", "sécheresse plus probable au Vietnam et en Indonésie (robusta)"),
             "la_nina": ("soutien", "temps plus sec au sud du Brésil, risque pour l'arabica")},
    "coton": {"el_nino": ("mitigé", "mousson indienne souvent plus faible, mais Texas plutôt arrosé"),
              "la_nina": ("soutien", "sécheresse plus probable au Texas")},
    "gaz": {"el_nino": ("pression", "hiver souvent doux au nord des États-Unis : moins de chauffage"),
            "la_nina": ("soutien", "hiver souvent froid au nord des États-Unis : plus de chauffage")}}
HEATING = (11, 12, 1, 2, 3)                     # saison de chauffe : l'effet sur le gaz n'existe qu'alors
SENSES = {"soutien": "plutôt un soutien des cours", "pression": "plutôt une pression sur les cours",
          "mitigé": "effets opposés selon les régions"}
OF = {"el_nino": "d'El Niño", "la_nina": "de La Niña"}


def season_label(season: str, year: int) -> str:
    """« sept.-nov. 2026 » pour SON 2026."""
    i = SEASONS.index(season)                   # mois du milieu : i (0 = janvier)
    return f"{MONTHS[(i - 1) % 12]}-{MONTHS[(i + 1) % 12]} {year}"


def season_end(season: str, year: int) -> datetime:
    """Dernier jour du trimestre (le mois après celui du milieu)."""
    i = SEASONS.index(season)
    end_year, end_month = (year + 1, 1) if i == 11 else (year, i + 2)
    first_next = datetime(end_year + (end_month == 12), end_month % 12 + 1, 1, tzinfo=timezone.utc)
    return first_next - timedelta(days=1)


def parse(raw: bytes) -> List[Dict[str, Any]]:
    """Les trimestres du fichier ONI, dans l'ordre : trimestre, année, écart
    (°C). Une ligne illisible est ignorée."""
    out: List[Dict[str, Any]] = []
    for line in raw.decode("ascii", errors="replace").splitlines():
        parts = line.split()
        if len(parts) != 4 or parts[0] not in SEASONS:
            continue
        try:
            year, anom = int(parts[1]), float(parts[3])
        except ValueError:
            continue
        if -9 < anom < 9:                       # garde-fou contre une valeur manquante (-99.9…)
            out.append({"saison": parts[0], "annee": year, "anomalie": anom})
    if not out:
        raise ValueError("fichier ONI de la NOAA illisible")
    return out


def strength(anom: float) -> str:
    """Force selon l'écart absolu (échelle usuelle de la NOAA)."""
    a = abs(anom)
    if a < THRESHOLD:
        return ""
    return "faible" if a < 1.0 else "modéré" if a < 1.5 else "fort" if a < 2.0 else "très fort"


def summarize(rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Phase en cours : El Niño ou La Niña installé (5 trimestres au-delà du
    seuil), en formation (moins de 5), ou neutre ; force, tendance sur trois
    trimestres, et les derniers trimestres lus."""
    last = rows[-1]
    sign = 1 if last["anomalie"] >= THRESHOLD else -1 if last["anomalie"] <= -THRESHOLD else 0
    run = 0
    if sign:
        for r in reversed(rows):
            if r["anomalie"] * sign >= THRESHOLD:
                run += 1
            else:
                break
    phase = "neutre" if not sign else "el_nino" if sign > 0 else "la_nina"
    prev = rows[-4]["anomalie"] if len(rows) >= 4 else None
    return {"saison": last["saison"], "annee": last["annee"], "libelle": season_label(last["saison"], last["annee"]),
            "fin": season_end(last["saison"], last["annee"]).date().isoformat(), "anomalie": last["anomalie"],
            "phase": phase, "installe": run >= RUN, "trimestres": run, "force": strength(last["anomalie"]),
            "tendance": None if prev is None else round(last["anomalie"] - prev, 2),
            "historique": [{"libelle": season_label(r["saison"], r["annee"]), "anomalie": r["anomalie"]}
                           for r in rows[-KEEP:]]}


def due(book: Any, now: datetime) -> bool:
    """À relire : une fois par semaine, six heures après une panne."""
    from .market_watch import source_due
    return source_due(book, now, REFRESH_HOURS, RETRY_HOURS)


def refresh(memory: Any, now: datetime, fetch: Callable[[str], bytes], force: bool = False) -> Dict[str, Any]:
    """Lit l'indice s'il le faut (méta « enso » du noyau de savoir). En panne,
    la dernière phase lue est gardée."""
    from .market_watch import friendly_error
    book = memory.get(KEY)
    book = dict(book) if isinstance(book, dict) else {}
    if not (force or due(book, now)):
        return book
    book["tried_at"] = now.isoformat(timespec="seconds")
    try:
        book["etat"] = summarize(parse(fetch(URL)))
        book["error"] = ""
        book["fetched_at"] = book["tried_at"]
    except Exception as e:
        book["error"] = friendly_error(e)
    memory.put(KEY, book)
    return book


def fresh(state: Any, now: datetime) -> bool:
    """Le dernier trimestre s'est achevé il y a moins de 75 jours (la NOAA
    publie chaque mois)."""
    try:
        end = datetime.fromisoformat(str(state["fin"])).replace(tzinfo=timezone.utc)
    except (KeyError, TypeError, ValueError):
        return False
    return now - end <= timedelta(days=STALE_DAYS)


def phase_text(state: Dict[str, Any]) -> str:
    """« El Niño fort installé (ONI +2,73 °C, sept.-nov. 2026, 7 trimestres
    au-delà de +0,5) »."""
    oni = f"ONI {fr(state['anomalie'], '+.2f')} °C, {state['libelle']}"
    if state["phase"] == "neutre":
        return f"ENSO neutre ({oni})"
    name = PHASE_NAMES[state["phase"]]
    how = "installé" if state["installe"] else "en formation"
    seuil = fr(THRESHOLD if state["phase"] == "el_nino" else -THRESHOLD, "+.1f")
    trend = ""
    if state.get("tendance") is not None and abs(state["tendance"]) >= 0.2:
        grows = state["tendance"] * (1 if state["phase"] == "el_nino" else -1) > 0
        trend = ", en renforcement" if grows else ", en affaiblissement"
    return (f"{name} {state['force']} {how} ({oni}, {state['trimestres']} trimestre(s) au-delà de "
            f"{seuil}{trend})")


def opinion(code: str, book: Any, now: datetime) -> Dict[str, Any]:
    """L'avis de l'expert climat : la phase et son effet habituel sur ce
    marché, sans vote. Rend {avis, vote, donnee, effet, manque} ; tout vide
    pour un marché peu sensible à ENSO."""
    empty = {"avis": 0.0, "vote": False, "donnee": "", "effet": "", "manque": ""}
    if code not in EFFECTS:
        return empty
    state = book.get("etat") if isinstance(book, dict) else None
    if not state or not fresh(state, now):
        return dict(empty, manque="climat (ENSO, NOAA) : indice absent ou périmé")
    data = phase_text(state)
    if state["phase"] == "neutre":
        return dict(empty, donnee=data, effet="pas d'effet climatique notable attendu de ce côté")
    sense, why = EFFECTS[code][state["phase"]]
    if code == "gaz" and now.month not in HEATING:
        return dict(empty, donnee=data, effet="hors saison de chauffe : effet faible sur la demande de gaz")
    caveat = "" if state["installe"] else " si l'épisode s'installe"
    return dict(empty, donnee=data,
                effet=f"effet habituel{caveat} : {why} ; {SENSES[sense]} (à moins que le marché ne l'ait déjà "
                      f"intégré ; effet non mesuré par le bot)")


def render(book: Any, now: datetime) -> str:
    """La phase lue et son effet habituel par marché, en français simple."""
    state = book.get("etat") if isinstance(book, dict) else None
    if not state:
        err = book.get("error") if isinstance(book, dict) else ""
        return "Climat (ENSO) : rien de lu pour l'instant" + (f" ({err})." if err else ".")
    tag = "" if fresh(state, now) else " — PÉRIMÉ"
    lines = [f"Climat : ENSO (NOAA, indice ONI) — lu le {str(book.get('fetched_at', ''))[:16]}{tag}",
             f"  {phase_text(state)}", "  Derniers trimestres :"]
    lines += [f"    {h['libelle']:<18} {fr(h['anomalie'], '+.2f'):>6} °C" for h in state["historique"][-6:]]
    if state["phase"] != "neutre":
        lines.append(f"  Effet habituel {OF[state['phase']]} :")
        for code, fx in EFFECTS.items():
            sense, why = fx[state["phase"]]
            lines.append(f"    {code:<6} {sense:<9} {why}")
    lines.append("Information seulement : l'analyste des matières premières le rappelle sans voter ; la règle "
                 "du bot, jamais.")
    return "\n".join(lines)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`enso` : phase lue ; `enso lire` : relire maintenant."""
    import argparse

    import v29

    from . import savoir
    from .config import load_guard_config_from_env
    ap = argparse.ArgumentParser(description="Climat : oscillation ENSO (El Niño / La Niña), indice ONI de la NOAA")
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
