"""Le professeur (docs/ETUDE.md) : ce que le bot retient d'une source, et ce
qu'elle ne dit pas.

- la fiche : ce qu'une stratégie complète doit dire (achat, stop, sortie,
  risque par trade, marché, unité de temps, frais, résultats mesurés), et ce
  que cette source tait ;
- les notions dites mais hors de la liste fermée (Fibonacci, offre et
  demande, Ichimoku…) : nommées pour ce qu'elles sont, jamais testées ;
- les liens : ce que d'autres sources de la bibliothèque disent aussi, et ce
  que ces idées ont donné, greffées sur la règle du bot ;
- la leçon, rangée dans la bibliothèque avec la source : Rachelle la cite.
  Jamais la règle de trading.
"""

from __future__ import annotations

import re
from typing import Any, Collection, Dict, List, Sequence, Tuple

from . import greffes
from .etude_alertes import unit_name, units_said
from .etude_briques import INITIAL_STOPS
from .etude_lecture import Line, motif, norm_of
from .etude_rejeu import NOTES, VERSIONS, cell
from .texte import fr_plain, jour

# Notions courantes que la liste fermée ne sait pas tester : les nommer évite
# de croire que l'étude a tout jugé.
OUTSIDE: Tuple[Tuple[str, re.Pattern], ...] = (
    ("zones d'offre et de demande", motif(r"\bsupply\b|\bdemand\s+(?:zone|h\d|m\d)|offre\s+et\s+(?:de\s+)?(?:la\s+)?demande"
                                          r"|order\s*blocks?\b")),
    ("structure de marché (BOS, MSS)", motif(r"\b(?:bos|mss|choch)\b|structures?\s+(?:de|du)\s+march[ée]|market\s+structure"
                                             r"|break(?:out)?\s+(?:of\s+)?structure")),
    ("déséquilibres (FVG)", motif(r"\bfvg\b|fair\s+value\s+gaps?|imbalances?\b")),
    ("retracements de Fibonacci", motif(r"\bfibo\w*|\bfib\b")),
    ("profil de volume", motif(r"volume\s+profile|profils?\s+de\s+volumes?")),
    ("volume", motif(r"\bvolumes?\b(?!\s+profile)")),
    ("flux d'ordres", motif(r"order\s*flow|carnets?\s+d'ordres?|footprint")),
    ("VWAP", motif(r"\bvwap\b")),
    ("ADX", motif(r"\badx\b|directional\s+(?:movement|index)")),
    ("stochastique", motif(r"\bstochasti\w*")),
    ("Ichimoku", motif(r"ichimoku|\bkumo\b|\btenkan\b|\bkijun\b")),
    ("SuperTrend", motif(r"\bsuper\s?trend\b")),
    ("divergences", motif(r"\bdivergen\w*")),
    ("figures de chandeliers", motif(r"\bmarteaux?\b|\bhammer\b|engulfing|avalement|\bdojis?\b|pin\s*bars?\b"
                                     r"|[ée]toile\s+(?:du\s+(?:matin|soir)|filante)|shooting\s+star")),
    ("figures chartistes", motif(r"t[êe]te[\s-]+(?:et\s+)?[ée]paules?|head\s+and\s+shoulders|double\s+(?:tops?|bottoms?|creux"
                                 r"|sommets?)|\btriangles?\b|\bwedges?\b|\bbiseaux?\b")),
    ("points pivots", motif(r"points?\s+pivots?|pivot\s+points?")),
)
MARKETS: Tuple[Tuple[str, re.Pattern], ...] = (
    ("cryptos", motif(r"crypto\w*|bitcoin|\bbtc\b|\beth(?:ereum)?\b")),
    ("devises", motif(r"\bforex\b|\bdevises\b|\b(?:eur|gbp|usd|aud|nzd)\s?/?\s?(?:usd|jpy|chf|cad)\b")),
    ("or et matières premières", motif(r"\bxau\s?/?\s?usd\b|mati[eè]res?\s+premi[eè]res?|commodit(?:y|ies)|l'or\b|\bgold\b"
                                       r"|p[ée]trole|crude\s+oil")),
    ("indices", motif(r"\bnasdaq\b|\bs&p\b|\bcac\s?40\b|\bdax\b|dow\s+jones|indices\s+boursiers?|stock\s+ind(?:ex|ices)")),
    ("actions", motif(r"\bstocks?\b|\bactions?\s+(?:cot[ée]es?|am[ée]ricaines?|fran[cç]aises?|en\s+bourse)"
                      r"|\bequit(?:y|ies)\b|\bbourse\b")),
)
FEES = motif(r"\bfrais\b|commissions?\b|\bspreads?\b|\bslippage\b|glissement|\bfees?\b|trading\s+costs?|co[ûu]ts?\s+de\s+transaction")
MEASURED = motif(r"back[\s-]*test\w*|(?:sur|over|pendant|during)\s+(?:les\s+|the\s+)?(?:\w+\s+){0,2}?\d+\s*(?:trades?|ans|ann[ée]es|years)"
                 r"|\bdrawdowns?\b|profit\s+factor|esp[ée]rance|expectancy|baisse\s+max\w*")


# Une notion que la source dit d'une façon testable n'est plus hors de la liste.
TESTED = {"volume": "volume_fort"}


def outside(lines: Sequence[Line], kept: Collection[str] = ()) -> List[Dict[str, Any]]:
    """Les notions dites que la liste fermée ne teste pas, la plus dite
    d'abord : {nom, lignes}. `kept` : les briques retenues de la source."""
    norm = [norm_of(x) for x in lines]
    out = [{"nom": name, "lignes": sum(1 for t in norm if rx.search(t))} for name, rx in OUTSIDE
           if TESTED.get(name) not in kept]
    return sorted((x for x in out if x["lignes"]), key=lambda x: -x["lignes"])


def sheet(spec: Dict[str, Any], sig: Dict[str, Any], lines: Sequence[Line]) -> List[Dict[str, Any]]:
    """La fiche : huit points qu'une stratégie complète doit dire. `dit` :
    vrai, faux, ou « en partie » (dit, mais sans rien de testable)."""
    norm = [norm_of(x) for x in lines]

    def said(rx: re.Pattern) -> bool:
        return any(rx.search(t) for t in norm)
    exits = [e for e in spec["sortie"] if e["type"] not in INITIAL_STOPS]
    stop = next((e for e in spec["sortie"] if e["type"] in INITIAL_STOPS and e["par"] != "bot"), None)
    markets = [name for name, rx in MARKETS if said(rx)]
    units = [unit_name(u) for u in units_said(sig)]
    risk = [x for x in sig["risque"] if x > 0]
    where_stop = (stop["texte"] if stop else "aucun stop testable")
    points = (
        ("Quand acheter", bool(spec["entree"]), " ; ".join(e["texte"] for e in spec["entree"])),
        ("Où placer le stop", True if stop else "en partie" if sig["stop_dit"] or sig["stop_serre"] else False, where_stop),
        ("Quand sortir", bool(exits), " ; ".join(e["texte"] for e in exits)),
        ("Combien risquer par trade", bool(risk), f"{fr_plain(max(risk))} % du capital" if risk else ""),
        ("Sur quel marché", bool(markets), ", ".join(markets)),
        ("Dans quelle unité de temps", bool(units), ", ".join(units[:3])),
        ("Les frais", said(FEES), ""),
        ("Des résultats mesurés", said(MEASURED), ""),
    )
    return [{"nom": name, "dit": ok, "detail": detail if ok else ""} for name, ok, detail in points]


def links(imp: Dict[str, Any], source: str) -> List[Dict[str, Any]]:
    """Ce que d'autres sources disent aussi : pour chaque idée de celle-ci,
    les autres sources qui la portent, et ce qu'elle a donné."""
    out = []
    for r in imp.get("essais") or []:
        others = sorted({str(s.get("nom") or "") for s in r.get("sources") or [] if s.get("id") != source} - {""})
        if others:
            out.append({"texte": r["texte"], "sources": others, "raison": r["raison"]})
    return out


def lesson(rep: Dict[str, Any]) -> str:
    """Le rapport en texte : la leçon que le bot garde (bibliothèque,
    terminal)."""
    out = [f"Stratégie vue dans « {rep.get('name', '')} » (étudiée le {jour(rep.get('date', ''))})"]
    spec = rep.get("spec") or {"entree": [], "sortie": []}
    for role, title in (("entree", "Achat (toutes ensemble)"), ("sortie", "Vente (la première qui se produit)")):
        if spec[role]:
            out.append(f"{title} :")
        for e in spec[role]:
            usual = [k for k, ok in e["dit"].items() if not ok]
            extra = f" [valeur usuelle : {', '.join(usual)}]" if usual and e["par"] != "bot" else ""
            note = f" ({e['note']})" if e.get("note") else ""
            out.append(f"- {e['texte']}{extra}{note}" + (f" — {e['preuve']}" if e.get("preuve") else ""))
            view = e.get("contre") or {}
            if view.get("avis") == "contestée":
                out.append(f"  ⚠ contestée par le contradicteur : {view['raison']} (« {view['citation']} »)")
            out += [f"  condition que la source ajoute, non testée : {c}" for c in view.get("conditions") or []]
    points = rep.get("fiche") or []
    if points:
        done = [p for p in points if p["dit"] is True]
        missing = [p["nom"] + (" (dit sans rien de testable)" if p["dit"] == "en partie" else "") for p in points
                   if p["dit"] is not True]
        out.append(f"Fiche : {len(done)} point(s) sur {len(points)} dits par la source"
                   + (f" ; il manque : {', '.join(missing)}" if missing else ""))
    if rep.get("hors_liste"):
        out.append("Notions dites, non testées (hors de la liste fermée) : "
                   + ", ".join(x["nom"] for x in rep["hors_liste"]))
    for d in rep.get("ecartees") or []:
        out.append(f"Écartée : {d['regle']} — {d['raison']}" + (f" {d['preuve']}" if d.get("preuve") else ""))
    for a in rep.get("alertes") or []:
        out.append(f"⚠ {a['titre']} : {a['detail']}" + (f" {a['preuve']}" if a.get("preuve") else ""))
    res, ref = rep.get("resultats"), rep.get("reference")
    if res and ref:
        out.append("Résultats :")
        for name in res["telle_quelle"]["periodes"]:
            parts = [f"{lbl} {cell(res[v]['periodes'].get(name))}" for v, lbl in VERSIONS]
            parts += [f"TrendGuard {cell(ref['trendguard'].get(name))}", f"BTC conservé {cell(ref['btc'].get(name))}"]
            out.append(f"- {name} : " + " ; ".join(parts))
    verdict = rep.get("verdict") or {}
    if verdict:
        out.append("Verdict sur la stratégie entière : " + verdict.get("texte", ""))
    if rep.get("greffes"):
        out += greffes.render(rep["greffes"])
    for x in rep.get("liens") or []:
        out.append(f"Dite aussi par {', '.join(f'« {s} »' for s in x['sources'])} : {x['texte']} ({x['raison']})")
    if res:
        out += list(NOTES)
    return "\n".join(out)


def summary(rep: Dict[str, Any]) -> str:
    """Le bilan du professeur en une phrase (parcours des agents)."""
    points = rep.get("fiche") or []
    said = sum(1 for p in points if p["dit"] is True)
    parts = [f"leçon gardée ; {said} point(s) sur {len(points)} dits par la source"]
    if rep.get("hors_liste"):
        parts.append(f"{len(rep['hors_liste'])} notion(s) hors de la liste fermée")
    if rep.get("liens"):
        parts.append(f"{len(rep['liens'])} idée(s) partagée(s) avec d'autres sources")
    return " ; ".join(parts)
