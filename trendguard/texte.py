"""Nombres et dates écrits à la française, partagés par le bot, le panneau,
les rapports et les études : virgule décimale, espace des milliers, vrai
signe moins, jamais de « −0 », dates jour/mois/année, prix minuscules avec
leurs chiffres significatifs."""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Tuple

# Des petits mots propres à chaque langue : ni « on », ni « a », ni « or », ni « an », qui sont des deux.
FR_WORDS = frozenset("le la les des est et une pour que qui dans sur pas vous du au avec ce cette sont en par il elle ils son sa ses aux ou "
                     "ces leur je nous mais où donc été être sans entre comme quand".split())
EN_WORDS = frozenset("the and is are of to for that with this you not it be in by from as was were has have their they which when but can "
                     "at we my before after how would should will than then its into".split())


# Ceux d'autres langues (allemand, espagnol, italien, portugais), qui ne sont ni français ni anglais.
OTHER_WORDS = frozenset("der das und ist nicht eine einen einem einer ein von mit auf dem auch wird werden sich für zum "
                        "el los las una por como más pero está cuando también muy según della delle dei degli che gli sono più nel nella questo "
                        "questa não uma dos das pela pelo são também".split())

LONG_ENOUGH = 14               # mots à partir desquels un texte sans nos petits mots est d'une autre langue
OURS = 0.06                    # leur part, en dessous de laquelle il l'est


def en(x: float, spec: str = ".2f") -> str:
    """Un nombre écrit à l'anglaise, avec un vrai signe moins : 1234.5 avec
    ',.1f' → « 1,234.5 » ; -0.5 → « −0.50 ». Arrondi à zéro, il n'a pas de
    signe (voir fr)."""
    out = format(x, spec)
    head = out.lower().split("e")[0]                 # sans l'exposant éventuel
    if "-" in head and any(c.isdigit() for c in head) and not any(c in "123456789" for c in head):
        out = format(abs(x), spec)                   # même largeur, même « + »
    return out.replace("-", "−")


def fr(x: float, spec: str = ".2f") -> str:
    """1234.5 avec ',.1f' → « 1 234,5 » ; -0.5 → « −0,50 ». Un nombre arrondi
    à zéro n'a pas de signe : -0.001 avec '.1f' → « 0,0 » (« +0,0 » avec
    '+.1f'), en gardant la largeur demandée ('6.1f' → « ␣␣␣0,0 »)."""
    return en(x, spec).replace(",", " ").replace(".", ",")


def accorde(text: str, lang: str = "fr") -> str:
    """« 3 source(s) réunie(s) » → « 3 sources réunies », « 1 source(s) » →
    « 1 source » : le nombre écrit avant décide. En français, zéro et un sont
    au singulier ; en anglais, seul un l'est."""
    many = True

    def one(m: "re.Match[str]") -> str:
        nonlocal many
        if m.group(1):
            many = int(m.group(1)) != 1 if lang == "en" else int(m.group(1)) > 1
            return m.group(1)
        return "s" if many else ""
    return re.sub(r"(\d+)|(?<=\w\w)\(s\)", one, text)


def a_plat(text: object) -> str:
    """Un texte réduit à ses mots, pour les comparer : minuscules, sans accent
    ni ponctuation. « L'or, 2 matières premières » → « l or 2 matieres
    premieres »."""
    plain = str(text or "").lower().replace("œ", "oe").replace("æ", "ae").replace("ß", "ss")
    kept = "".join(c for c in unicodedata.normalize("NFKD", plain) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", kept).strip()


def a_plat_ponctue(text: str) -> str:
    """En minuscules, sans accents, avec sa ponctuation : de la même longueur,
    pour y chercher un renvoi, un verbe ou ce qui suit un nom."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in str(text or "")).lower().replace("’", "'")


def norm(text: str) -> str:
    """Minuscules, sans accents, ponctuation → espaces."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9.$@]+", " ", t).strip()


def plain(text: str) -> str:
    """Comme `norm`, sans les points de fin de phrase (« un stop. » → « un
    stop ») ; un nombre décimal garde le sien (« 0.5 »)."""
    return re.sub(r"\s+", " ", re.sub(r"(?<!\d)\.|\.(?!\d)", " ", norm(text))).strip()


def _said(text: str) -> Tuple[int, int]:
    """Combien de petits mots français, puis anglais, dans un texte."""
    toks = re.findall(r"[a-zà-ÿ]+", str(text or "").lower())
    return sum(t in FR_WORDS for t in toks), sum(t in EN_WORDS for t in toks)


def langue(text: str) -> str:
    """La langue d'un texte (« fr » ou « en »), d'après ses petits mots ; ""
    s'il est trop court, ou écrit dans une autre."""
    f, e = _said(text)
    return "fr" if f >= 3 and f > 2 * e else "en" if e >= 3 and e > 2 * f else ""


def etrangere(text: str) -> bool:
    """Ce texte est-il écrit dans une langue que le bot ne lit pas ? Par ses
    petits mots, sinon parce qu'il n'en a presque aucun des nôtres : une étude
    autrichienne était citée en allemand, une autre en turc (29/12/2026)."""
    toks = re.findall(r"[^\W\d_]+", str(text or "").lower())
    others, ours = sum(t in OTHER_WORDS for t in toks), _said(text)
    return (others >= 3 and others > max(ours)) or (len(toks) >= LONG_ENOUGH and sum(ours) < OURS * len(toks))


def autre_langue(text: str, speak: str) -> bool:
    """Ce texte est-il nettement écrit en anglais quand on attend du
    français, ou l'inverse ?"""
    f, e = _said(text)
    return (e >= 8 and e > 2 * f) if speak == "fr" else (f >= 8 and f > 2 * e) if speak == "en" else False


def fr_plain(x: float, digits: int = 8) -> str:
    """Nombre écrit en entier, sans décimale inutile ni puissance de dix :
    0.00001 → « 0,00001 » ; 84000.10 → « 84 000,1 » ; 5.0 → « 5 »."""
    out = fr(x, f",.{digits}f")
    if "," in out:
        out = out.rstrip("0").rstrip(",")
    return "0" if out == "−0" else out


def tableur(v: float, digits: int = 8) -> str:
    """Un nombre pour un tableur français : virgule décimale, signe « - » du
    clavier (« − » en ferait un texte), ni espace des milliers ni zéro inutile."""
    return fr_plain(v, digits).replace(" ", "").replace("−", "-")


def decimales_prix(v: float) -> int:
    """Décimales d'un cours, environ quatre chiffres significatifs, comme fpx
    dans le panneau : aucune dès 1 000, une dès 100, trois dès 1, quatre dès
    0,1 ; en dessous, quatre chiffres significatifs (PEPE : 0,000004600,
    jamais « 0,00000 »)."""
    a = abs(float(v))
    if a >= 1000:
        return 0
    if a >= 100:
        return 1
    if a >= 1:
        return 3
    if a >= 0.1 or not (a > 0 and math.isfinite(a)):
        return 4
    return min(12, math.ceil(-math.log10(a)) + 3)


def prix(v: float) -> str:
    """Un cours avec ses chiffres utiles, jamais en puissance de dix :
    « 84 000 », « 150,3 », « 2,512 », « 0,000004600 » (« 4,6e−06 » avec
    le format '.6g')."""
    return fr(v, f",.{decimales_prix(v)}f")


def quantite(q: float) -> str:
    """Une quantité de crypto à huit chiffres significatifs, écrite en
    entier : « 217 391 300 », « 0,00012 » (« 2,173913e+08 » avec '.8g')."""
    return fr_plain(float(f"{float(q):.8g}"))


def jour(iso: object) -> str:
    """Date ISO (« 2026-11-24 », avec ou sans heure) écrite à la française :
    « 24/11/2026 ». Toute autre valeur est rendue telle quelle (vide pour
    None)."""
    s = "" if iso is None else str(iso)
    if len(s) >= 10 and s[4] == "-" and s[7] == "-" and (s[:4] + s[5:7] + s[8:10]).isdigit():
        return f"{s[8:10]}/{s[5:7]}/{s[:4]}"
    return s


def jour_heure(iso: object) -> str:
    """Instant ISO (« 2026-11-24T17:20:05+00:00 ») écrit à la française :
    « 24/11/2026 à 17:20 ». Sans heure : la date seule ; toute autre valeur
    est rendue telle quelle (vide pour None)."""
    s = "" if iso is None else str(iso)
    d = jour(s)
    if d != s and len(s) >= 16 and s[10] in "T " and s[13] == ":":
        return f"{d} à {s[11:16]}"
    return d
