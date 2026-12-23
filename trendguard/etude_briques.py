"""La liste fermée des briques (docs/ETUDE.md) : tout ce que l'étude d'une source
sait tester, et rien d'autre. Une brique, c'est une condition d'achat ou de
vente, ses nombres avec leurs bornes et leur valeur usuelle, et les mots qui
doivent paraître dans la source pour qu'elle soit retenue.

Rien de ce que dit une source, ou un modèle, n'est exécuté : on choisit dans
cette liste.
"""

from __future__ import annotations

import dataclasses
import math
import re
from typing import Any, Dict, Tuple

from .etude_lecture import LEAVES, motif
from .texte import fr_plain

# ══════════════════════════════════════════════════════════════════════
# Les mots qui prouvent une brique
# ══════════════════════════════════════════════════════════════════════

MA_PROOF = motif(r"moyennes?\s+mobiles?|moving\s+averages?|\b(?:sma|ema|mme|mms|wma)\b|\b(?:mm|ma)\s?-?\d"
               r"|moyenne\s+(?:de\s+|sur\s+)?\d")
CROSS_PROOF = motif(r"croise\w*|croisement|crossover|\bcross\w*|golden|death|croix")
# Deux moyennes face à face (« la moyenne 50 au-dessus de la 200 ») : la même
# règle qu'un croisement, dite sans le mot.
PAIR_PROOF = motif(r"(?:moyennes?|averages?|\b(?:mm|ma|sma|ema|mme|mms)\s?-?\d)[^.;!?]{0,60}?"
                 r"(?:au[\s-]dessus|en[\s-]dessous|\bsous\b|\babove\b|\bbelow\b|\bover\b|\bunder\b"
                 r"|sup[ée]rieure?|inf[ée]rieure?)[^.;!?]{0,25}?"
                 r"(?:moyennes?|averages?|\b(?:mm|ma|sma|ema|mme|mms)\b|\b\d{2,3}\b)")
RSI_PROOF = motif(r"\brsi\b|surven\w*|surach\w*|oversold|overbought")
STOP_PROOF = motif(r"\bstop|\bsl\b")
# Le « Chandelier Exit » ; « les chandeliers japonais » sont les bougies (essai
# du 22/12/2026 sur une vraie vidéo).
CHANDELIER = r"chandelier[\s-]+(?:exit|stop)"
TRAILS = r"(?:trailing|\btrail\b|suiveur|glissant)"
TRAIL_PROOF = motif(TRAILS + "|" + CHANDELIER)
# Un stop « × la volatilité » se dit avec l'ATR ou la volatilité : « Stop: 5,24
# (0,122 %) » sur un graphique est un écart de prix, pas un multiple (essai du
# 22/12/2026 sur une vraie vidéo).
VOLATILITY = r"(?:(?<![a-z])atr\b|volatilit\w*|average\s+true\s+range)"
STOP_VOL_PROOF = motif(r"(?:\bstop|\bsl\b)[^.;!?]{0,60}?" + VOLATILITY + "|" + VOLATILITY
                     + r"[^.;!?]{0,60}?(?:\bstop|\bsl\b)")
TRAIL_VOL_PROOF = motif(CHANDELIER + rf"|{TRAILS}[^.;!?]{{0,60}}?" + VOLATILITY + "|" + VOLATILITY
                        + rf"[^.;!?]{{0,60}}?{TRAILS}")
# « Je prends mes bénéfices », « lock in your profits ».
CASHES = (r"(?:pren\w*|encaiss\w*|s[ée]curis\w*)\s+(?:mes|tes|ses|nos|vos|les|des|mon|ton|son|le)?\s*"
          r"(?:b[ée]n[ée]fices?|profits?|gains?)|(?:tak\w*|lock\w*(?:\s+in)?|book\w*)\s+(?:my|your|the|some|our)?\s*"
          r"(?:profits?|gains?)")
TARGET_PROOF = motif(CASHES + r"|take[\s-]*profit|objectif|target|\btp\d?\b|prises?\s+de\s+(?:profit|b[ée]n[ée]fice)|cible"
                   r"|risk[\s/-]*(?:to[\s-]*)?reward|risques?[\s/-]*(?:rendement|r[ée]compense)|ratio|\d\s*r\b")


def _with_pct(words: str) -> re.Pattern:
    """Les mots d'une règle et un pourcentage dans la même phrase : un stop
    « à 5,24 » ou un objectif « de 1 pour 3 » ne sont pas des pourcentages."""
    pct = r"\d[\d.,]*\s*(?:%|pour\s*cent|pourcents?|percent)"
    return motif(f"(?:{words})[^.;!?]{{0,60}}?{pct}|{pct}[^.;!?]{{0,60}}?(?:{words})")


STOP_PCT_PROOF = _with_pct(r"\bstop|\bsl\b")
TRAIL_PCT_PROOF = _with_pct(TRAILS + "|" + CHANDELIER)
TARGET_PCT_PROOF = _with_pct(r"take[\s-]*profit|objectif|target|\btp\d?\b|prises?\s+de\s+(?:profit|b[ée]n[ée]fice)"
                             r"|cible|profits?|gains?")
# Le milieu d'une bande, pas n'importe quel milieu : « les trois bandes de
# volume, avec celle du milieu » n'est pas une moyenne (essai du 22/12/2026).
MEAN_PROOF = motif(r"retour\s+(?:à|a|sur|vers)\s+(?:la\s+)?moyenne|mean\s+reversion|revert\w*|back\s+(?:above|to)"
                 r"|(?:bandes?|bands?|lignes?|lines?)\s+(?:du\s+|de\s+|of\s+the\s+)?(?:milieu|centrale|m[ée]diane"
                 r"|middle)|middle\s+(?:band|line)|m[ée]diane\s+(?:de\s+|des\s+)(?:bollinger|bandes)"
                 r"|moyennes?\s+mobiles?|moving\s+averages?")
LOW_PROOF = motif(r"plus\s+bas|lowest|\blows?\b|canal|channel|donchian|creux")
# « Un volume supérieur à sa moyenne 20 jours », « twice the average volume » :
# le volume et une moyenne dans la même phrase.
VOLUME = r"(?:\bvolumes?\b|\bvol\b)"
AVERAGE = r"(?:\bmoyennes?\b|\baverages?\b|\bavg\b|\b(?:sma|ema|mme|mms|mm|ma)(?=\b|\d))"
VOLUME_PROOF = motif(rf"{VOLUME}[^.;!?]{{0,80}}?{AVERAGE}|{AVERAGE}[^.;!?]{{0,40}}?{VOLUME}")
# Une cassure se dit avec un mot de franchissement : « observer les sommets et
# les creux » décrit la structure du marché, pas un achat (essai du 22/12/2026).
TOP = r"(?:plus\s+hauts?|sommets?|r[ée]sistances?|\bhighs?\b)"
BREAK_PROOF = motif(r"cassure|cass[ée]|casse|break\w*|highest|donchian|new\s+(?:\d+[\s-]*(?:day|week)s?[\s-]+)?highs?"
                  r"|nouveaux?\s+(?:plus\s+hauts?|sommets?)|(?:au[\s-]dessus|above|over|franchi\w*|d[ée]pass\w*)\s+"
                  r"(?:[\w'-]+\s+){0,3}?" + TOP + r"|plus\s+hauts?\s+(?:des|de\s+la|du|sur\s+les?)\s+(?:[\w'-]+\s+){0,2}?\d")
MOM_PROOF = motif(r"momentum|rate\s+of\s+change|\broc\b|performance|rendement|\breturns?\b|hausse")
# Une sortie au bout d'un temps se dit avec un verbe de sortie ou de garde :
# « 2 à 3 bougies d'indécision » décrit une figure, pas une durée (essai du
# 22/12/2026 sur une vraie vidéo).
_SPAN = r"\d+\s*(?:jours?|days?|bougies?|candles?|semaines?|weeks?|s[ée]ances?|bars?|barres?)"
# « le marché ferme après 5 jours » ne vend rien : c'est une position qu'on ferme.
_LEAVE = rf"\b(?:{LEAVES})"
_AFTER = r"(?:apr[èe]s|after|au\s+bout\s+(?:de|d')|pendant|during|for|within|maximum|max|au\s+plus)"
DUR_PROOF = motif(_LEAVE + r"[^.;!?\d]{0,40}?" + _AFTER + r"\s*" + _SPAN
                + r"|(?:garde\w*|conserve\w*|hold\w*|tiens|tenir|tient)[^.;!?\d]{0,40}?(?:" + _AFTER + r"\s*)?" + _SPAN
                + r"|(?:apr[èe]s|after|au\s+bout\s+(?:de|d'))\s*" + _SPAN + r"[^.;!?\d]{0,30}?" + _LEAVE
                + r"|time[\s-]*stop[^.;!?\d]{0,20}?" + _SPAN + r"|stop\s+(?:temporel|en\s+temps)[^.;!?\d]{0,20}?" + _SPAN)
# Ce qui ressemble à une règle sans en être une : la raison de l'écart est
# dite plus précisément qu'« aucune trace ».
LOOSE = {
    "stop_volatilite": (STOP_PROOF, "stop dit sans l'ATR ni la volatilité : pas un multiple de la volatilité, écartée"),
    "suiveur_volatilite": (TRAIL_PROOF, "stop suiveur dit sans l'ATR ni la volatilité : pas un multiple de la "
                           "volatilité, écartée"),
    "stop_pourcentage": (STOP_PROOF, "stop dit sans pourcentage du prix : écartée"),
    "suiveur_pourcentage": (TRAIL_PROOF, "stop suiveur dit sans pourcentage du prix : écartée"),
    "objectif_pourcentage": (TARGET_PROOF, "objectif dit sans pourcentage du prix : écartée"),
    "duree": (motif(_SPAN), "jours ou bougies comptés sans sortie au bout de ce temps : écartée"),
    "cassure": (motif(TOP), "sommets ou résistances dits sans cassure : écartée"),
}


# ══════════════════════════════════════════════════════════════════════
# Les briques
# ══════════════════════════════════════════════════════════════════════

@dataclasses.dataclass(frozen=True)
class Brick:
    """Une brique testable : son rôle, ses paramètres (nom, plus petit, plus
    grand, valeur usuelle), les motifs qui doivent paraître dans la vidéo
    pour qu'elle soit retenue, et sa phrase."""
    role: str                                        # entree (ET) ou sortie (OU)
    params: Tuple[Tuple[str, float, float, float], ...]
    proof: Tuple[re.Pattern, ...]
    label: str


MACD_P = (("rapide", 3, 50, 12), ("lente", 10, 100, 26), ("signal", 3, 30, 9))
BRICKS: Dict[str, Brick] = {
    # Achat : toutes les conditions vraies le même jour.
    "cassure": Brick("entree", (("jours", 5, 400, 20),), (BREAK_PROOF,),
                     "clôture au-dessus du plus haut des {jours} jours précédents"),
    "moyenne_au_dessus": Brick("entree", (("jours", 5, 400, 200),), (MA_PROOF,),
                               "clôture au-dessus de la moyenne {jours} jours"),
    "croisement_moyennes": Brick("entree", (("courte", 3, 200, 50), ("longue", 10, 400, 200)),
                                 (CROSS_PROOF, PAIR_PROOF),
                                 "moyenne {courte} jours au-dessus de la moyenne {longue} jours"),
    "rsi_sous": Brick("entree", (("jours", 2, 50, 14), ("seuil", 5, 50, 30)), (RSI_PROOF,),
                      "RSI {jours} jours sous {seuil} (survente)"),
    "rsi_au_dessus": Brick("entree", (("jours", 2, 50, 14), ("seuil", 50, 95, 50)), (RSI_PROOF,),
                           "RSI {jours} jours au-dessus de {seuil}"),
    "bollinger_haute": Brick("entree", (("jours", 5, 100, 20), ("ecarts", 1, 4, 2)), (motif("bollinger"),),
                             "clôture au-dessus de la bande de Bollinger haute ({jours} jours, {ecarts} écarts-types)"),
    "bollinger_basse": Brick("entree", (("jours", 5, 100, 20), ("ecarts", 1, 4, 2)), (motif("bollinger"),),
                             "clôture sous la bande de Bollinger basse ({jours} jours, {ecarts} écarts-types)"),
    "macd_haussier": Brick("entree", MACD_P, (motif(r"\bmacd\b"),),
                           "MACD ({rapide}, {lente}, {signal}) au-dessus de sa ligne de signal"),
    "momentum_positif": Brick("entree", (("jours", 10, 400, 90),), (MOM_PROOF,), "hausse sur {jours} jours"),
    "volume_fort": Brick("entree", (("jours", 5, 200, 20), ("fois", 1, 10, 1)), (VOLUME_PROOF,),
                         "volume au-dessus de {fois} fois sa moyenne {jours} jours"),
    # Vente : la première qui se produit ferme la position ; le stop initial
    # fixe aussi la taille (1 % du capital risqué jusqu'à lui, comme le bot).
    "stop_pourcentage": Brick("sortie", (("pourcent", 0.2, 50, 5),), (STOP_PCT_PROOF,),
                              "stop initial à {pourcent} % sous l'achat"),
    "stop_volatilite": Brick("sortie", (("multiple", 0.5, 10, 3),), (STOP_VOL_PROOF,),
                             "stop initial à {multiple} × la volatilité sous l'achat"),
    "suiveur_pourcentage": Brick("sortie", (("pourcent", 0.5, 50, 10),), (TRAIL_PCT_PROOF,),
                                 "stop suiveur à {pourcent} % sous le plus haut"),
    "suiveur_volatilite": Brick("sortie", (("multiple", 0.5, 10, 3),), (TRAIL_VOL_PROOF,),
                                "stop suiveur à {multiple} × la volatilité sous le plus haut"),
    "objectif_pourcentage": Brick("sortie", (("pourcent", 0.5, 500, 10),), (TARGET_PCT_PROOF,),
                                  "vente à +{pourcent} % (objectif)"),
    "objectif_r": Brick("sortie", (("multiple", 0.5, 20, 2),), (TARGET_PROOF,),
                        "vente à {multiple} fois le risque (objectif)"),
    "sous_moyenne": Brick("sortie", (("jours", 3, 400, 20),), (MA_PROOF,), "vente sous la moyenne {jours} jours"),
    "retour_moyenne": Brick("sortie", (("jours", 3, 400, 20),), (MEAN_PROOF,),
                            "vente au retour au-dessus de la moyenne {jours} jours"),
    "canal_bas": Brick("sortie", (("jours", 3, 200, 10),), (LOW_PROOF,),
                       "vente sous le plus bas des {jours} jours précédents"),
    "croisement_inverse": Brick("sortie", (("courte", 3, 200, 50), ("longue", 10, 400, 200)),
                                (CROSS_PROOF, PAIR_PROOF),
                                "vente quand la moyenne {courte} jours passe sous la moyenne {longue} jours"),
    "rsi_sortie": Brick("sortie", (("jours", 2, 50, 14), ("seuil", 50, 95, 70)), (RSI_PROOF,),
                        "vente quand le RSI {jours} jours dépasse {seuil}"),
    "macd_baissier": Brick("sortie", MACD_P, (motif(r"\bmacd\b"),),
                           "vente quand le MACD ({rapide}, {lente}, {signal}) passe sous sa ligne de signal"),
    "duree": Brick("sortie", (("jours", 1, 365, 10),), (DUR_PROOF,), "vente après {jours} jours"),
}
INITIAL_STOPS = ("stop_pourcentage", "stop_volatilite")
# Une seule brique par groupe : la première dite (deux seuils de RSI opposés
# ne donneraient jamais d'achat).
EXCLUSIVE = (("rsi_sous", "rsi_au_dessus"), ("bollinger_haute", "bollinger_basse"), INITIAL_STOPS,
             ("suiveur_pourcentage", "suiveur_volatilite"), ("objectif_pourcentage", "objectif_r"),
             ("macd_haussier",), ("macd_baissier",))
DECIMAL_PARAMS = ("pourcent", "multiple", "ecarts", "fois")
# Familles d'indicateurs (vérificateur) : une phrase que les motifs lisent
# comme une brique de la famille n'est pas relue par le modèle comme une
# autre (« la moyenne 50 au-dessus de la 200 » n'est pas « le prix au-dessus
# de la moyenne 200 »).
FAMILIES = (("cassure", "canal_bas"),
            ("moyenne_au_dessus", "croisement_moyennes", "sous_moyenne", "retour_moyenne", "croisement_inverse",
             "volume_fort"),
            ("rsi_sous", "rsi_au_dessus", "rsi_sortie"), ("bollinger_haute", "bollinger_basse"),
            ("macd_haussier", "macd_baissier"),
            ("stop_pourcentage", "stop_volatilite", "suiveur_pourcentage", "suiveur_volatilite"),
            ("objectif_pourcentage", "objectif_r"))
FAMILY = {k: n for n, group in enumerate(FAMILIES) for k in group}
# Briques qui disent leur sens elles-mêmes : un stop, un objectif, une durée
# sont toujours une vente (« sous mon entrée » n'en fait pas un achat).
OWN_ROLE = INITIAL_STOPS + ("suiveur_pourcentage", "suiveur_volatilite", "objectif_pourcentage", "objectif_r",
                           "duree")


def label(el: Dict[str, Any]) -> str:
    """La phrase d'une brique, ses nombres écrits à la française."""
    q = {k: fr_plain(v, 2) for k, v in el["params"].items()}
    return BRICKS[el["type"]].label.format(**q).replace(" de 1 fois sa ", " de sa ")


def checked(kind: str, params: Dict[str, float], said: Dict[str, bool]) -> Tuple[Dict[str, float], Dict[str, bool]]:
    """Paramètres d'une brique dans leurs bornes : un nombre absent ou hors
    bornes prend la valeur usuelle (et n'est pas « dit »)."""
    vals: Dict[str, float] = {}
    ok: Dict[str, bool] = {}
    for name, lo, hi, usual in BRICKS[kind].params:
        v = params.get(name)
        good = isinstance(v, (int, float)) and math.isfinite(v) and lo <= v <= hi
        x = float(v) if good else float(usual)                         # type: ignore[arg-type]
        vals[name] = x if name in DECIMAL_PARAMS else float(int(round(x)))
        ok[name] = bool(good and said.get(name))
    for a, b in (("courte", "longue"), ("rapide", "lente")):
        if a in vals and vals[a] >= vals[b]:
            vals[a], vals[b] = sorted((vals[a], vals[b]))
            if vals[a] == vals[b]:
                vals[a], vals[b] = BRICKS[kind].params[0][3], BRICKS[kind].params[1][3]
                ok[a] = ok[b] = False
    return vals, ok
