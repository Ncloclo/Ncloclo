"""
L'identification (docs/ECOLE.md) : ce qu'est un contenu que vous donnez au bot
(vidéo, vocal, image, document, texte), et le chemin qu'il prend.

    technique   une technique de trading. Elle est étudiée (treize agents,
                etude.py), rejouée sur les données du bot, puis proposée si
                elle fait mieux que sa règle
    cours       de quoi apprendre : des notions expliquées. Il va à l'École :
                compris, recoupé, exercé ; ses notions élargissent le programme
    consignes   ce que le bot doit savoir faire (un « prompt », un cahier des
                charges) : comparées à ce qu'il fait déjà ; le code ne change
                qu'avec votre accord
    actualite   ce qui se passe : gardé et cité, mais cela vieillit
    donnees     un tableau de chiffres : gardé et consultable
    autre       rien de tout cela : gardé pour vos questions

Le bot décide par des signes que l'on peut relire (`Identity`), sans IA. Quand
le modèle local lit le contenu, il donne son avis ; il ne l'emporte que si les
signes hésitent. Votre correction passe avant tout le monde. Seul ce qui
s'apprend et parle de finance fait chercher sur le web, par ses mots-clés.

Seuils mesurés le 28/12/2026 sur 87 contenus : mots de consigne, 19 à 107 pour
mille mots dans les consignes, 4 au plus ailleurs ; mots des marchés, 8 à 39
dans les vidéos de trading, 0,5 au plus dans les livres sur autre chose.
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Mapping, NamedTuple, Tuple

from . import cursus, documents
from .etude_aiguilleur import survey
from .etude_lecture import language, lines_of
from .pertinence import MARKETS
from .texte import a_plat

TECHNIQUE, COURSE, ORDERS, NEWS, DATA, OTHER = "technique", "cours", "consignes", "actualite", "donnees", "autre"
NATURES = (TECHNIQUE, COURSE, ORDERS, NEWS, DATA, OTHER)
NAMES = {TECHNIQUE: "technique(s) de trading", COURSE: "cours à apprendre", ORDERS: "consigne(s) de construction",
         NEWS: "actualité(s)", DATA: "tableau(x) de données", OTHER: "autre(s) sujet(s)"}      # pour le journal
LEARNT = (TECHNIQUE, COURSE)           # ce qui s'apprend : recoupé, exercé
VERSION = 1                            # façon de décider : une autre refait les identifications d'avant
READ = 120_000                         # caractères lus pour décider
MONEY = 3.0                            # mots des marchés pour mille mots : le contenu parle de finance
ORDERED, ORDERED_NAMED = 10.0, 5.0     # mots de consigne pour mille mots ; quand son nom le dit déjà
ORDERS_SAID = 3                        # mots de consigne différents, au moins : « tu dois » seul n'en fait pas une
TEACHES, DENSITY = 4, 2.5              # mots d'un cours, et combien pour mille mots
FEW = 3                                # notions de trading : assez pour une technique que son nom annonce
FIGURES, FIGURES_SHEET = 0.3, 0.12     # part de chiffres d'un tableau de données ; d'un classeur
RECENT, SHORT_NEWS = 120, 1500         # une actualité : jours depuis sa date, mots, au plus

_TEACH = re.compile(
    r"\b(?:definitions?|definir|on appelle|s appelle|designe|c est a dire|autrement dit|par exemple|exemples?|chapitres?|lecons?|"
    r"modules?|objectifs?|exercices?|notions?|principes?|etapes?|rappels?|introduction|resume|formules?|cours|formation|tutoriel|"
    r"apprendre|comprendre|debutants?|methodes?|definition|for example|chapter|lesson|exercise|principle|learn|understand|"
    r"beginners?|tutorial|guide|in other words|called|means that|how to)\b")
_ORDER = re.compile(
    r"\b(?:tu es|tu dois|tu ne dois|tu peux|implemente\w*|construis|livrables?|criteres? d acceptation|prompts?|json|schemas?|mission|"
    r"perimetre|responsabilites?|n invente\w*|interdictions?|interdit\w*|obligatoires?|doi(?:t|vent)|engines?|core|raci|mvp|"
    r"contrats? de donnees|etape \d+|step \d+|workflows?|orchestrat\w+|you are|you must)\b")
_ORDER_NAME = re.compile(r"\b(?:prompts?|etapes? \d|steps? \d|consignes?|cahier des charges|specification|instructions?)\b")
_TECHNIQUE_NAME = re.compile(r"\b(?:strateg\w+|setup|scalping|swing|techniques?|methodes?|price action|signal|signaux)\b")
_NEWS = re.compile(
    r"\b(?:a annonce|ont annonce|annoncait|selon (?:reuters|bloomberg|l afp)|afp|reuters|bloomberg|communique|hier|ce (?:lundi|mardi|mercredi|"
    r"jeudi|vendredi|matin)|cette semaine|announced|said on|yesterday|this week|breaking|press release)\b")
_MATTER = {m: re.compile(rf"\b(?:{words})\b") for m, words in {
    "Trading": r"trad(?:ing|es?|ers?)|strategies?|strategy|stops?|setups?",
    "Finance": r"finances?|economies?|economy|macroeconomi\w+|banques?|banks?|portefeuilles?|portfolios?|inflation",
    "Cryptos": r"cryptos?|cryptomonnaies?|cryptocurrenc\w+|cryptoacti\w+|bitcoins?|ethereum|blockchains?|tokens?|altcoins?",
    "Devises": r"devises?|forex|currenc\w+|taux de change|exchange rates?|eur usd",
    "Matières premières": r"matieres? premieres?|commodit\w+|petrole|crude oil|gaz naturel|natural gas|metaux precieux|cacao|cocoa",
    "Indices": r"indices?|indexes|indice boursier|stock index",
    "Actions": r"actions?|actionnaires?|stocks?|shares?|shareholders?|equit(?:y|ies)|dividendes?|dividends?",
    "Obligations": r"obligations?|obligataires?|bonds?|coupons?"}.items()}
_MONTHS = {m: k % 12 + 1 for k, m in enumerate(
    "janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre "
    "january february march april may june july august september october november december".split())}
_DATE = re.compile(r"\b(?:\d{1,2}[ /.-](\d{1,2})[ /.-](20\d\d)|(20\d\d) (\d\d) \d\d|(" + "|".join(_MONTHS) + r")(?: \d{1,2})? (20\d\d))\b")


class Identity(NamedTuple):
    """Ce qu'est un contenu, et les signes qui le disent. `sure` : ils ne
    laissent pas de doute ; `finance` : il parle des marchés ; `study` : il
    vaut une étude des treize agents."""
    code: str
    sure: bool
    finance: bool
    study: bool
    rules: int                             # règles de trading lisibles d'emblée
    notions: Tuple[str, ...]               # notions de trading dites, les plus citées d'abord
    subjects: Tuple[str, ...]              # sujets du programme nommés
    matter: str                            # la matière dont il parle le plus ("" : aucune)

    def kept(self, chars: Any) -> Dict[str, Any]:
        """Telle que l'apprenti la garde (assimilation.json) ; `chars` : la
        longueur du texte lu, qui change quand le fichier est relu."""
        return {**self._asdict(), "chars": chars, "v": VERSION}


def _months(flat: str) -> List[Tuple[int, int]]:
    """Les mois (année, mois) dont parle un texte réduit à ses mots."""
    out = [(int(y or y2 or y3), int(m or m2 or 0) or _MONTHS.get(name, 0)) for m, y, y2, m2, name, y3 in _DATE.findall(flat)]
    return [(y, m) for y, m in out if 1 <= m <= 12]


def _matter(flat: str, subjects: List[Tuple[str, str]]) -> str:
    """La matière dont un texte dit le plus de mots, sujets du programme
    compris ("" : aucune)."""
    said = {m: len(rx.findall(flat)) + sum(1 for x, _name in subjects if x == m) for m, rx in _MATTER.items()}
    best = max(said, key=lambda m: said[m])
    return best if said[best] else ""


def _is_news(flat: str, words: int, now: float) -> bool:
    """Un texte court, daté d'il y a peu, qui rapporte ce qui s'est passé."""
    if words > SHORT_NEWS or not _NEWS.search(flat):
        return False
    since = datetime.fromtimestamp(now, timezone.utc) - timedelta(days=RECENT)
    return any(when >= (since.year, since.month) for when in _months(flat))


def identify(text: str, kind: str, now: float, name: str = "") -> Identity:
    """Ce qu'est un contenu, d'après son texte (parole transcrite et texte des
    images compris), son genre (`documents.KIND_FR`) et son nom."""
    text, title = text[:READ], a_plat(name)
    flat, words = a_plat(text), documents.words(text)
    n = max(1, len(text.split()))
    said = survey(lines_of(text), language(text))
    notions = tuple(sorted(said.notions, key=lambda k: -said.notions[k]))
    finance = 1000 * sum(w in MARKETS for w in words) / n >= MONEY
    subjects = cursus.subjects_in(text) if finance else []
    ordered = _ORDER.findall(flat)
    orders = 1000 * len(ordered) / n if len(set(ordered)) >= ORDERS_SAID else 0.0
    teaches = len(_TEACH.findall(flat))
    lesson = teaches >= TEACHES and 1000 * teaches / n >= DENSITY
    figures = sum(c.isdigit() for c in text) / max(1, sum(not c.isspace() for c in text))

    if kind not in ("audio", "video") and orders >= (ORDERED_NAMED if _ORDER_NAME.search(title) else ORDERED):
        code, sure = ORDERS, True
    elif said.rules >= 2 or (len(notions) >= FEW and (said.rules or (finance and _TECHNIQUE_NAME.search(title)))):
        code, sure = TECHNIQUE, said.worth(alone=True)
    elif figures >= (FIGURES_SHEET if kind == "tableur" else FIGURES):
        code, sure = DATA, True
    elif _is_news(flat, n, now):
        code, sure = NEWS, not lesson
    elif lesson or finance:                # une note de deux lignes sur le stop s'apprend aussi
        code, sure = COURSE, lesson
    else:
        code, sure = OTHER, not teaches
    return Identity(code, sure, finance, code != ORDERS and said.worth(alone=True), said.rules, notions[:8],
                    tuple(name for _m, name in subjects[:8]), _matter(flat, subjects) if finance else "")


# ══════════════════════════════════════════════════════════════════════
# Ce qui en est retenu
# ══════════════════════════════════════════════════════════════════════

def settled(e: Mapping[str, Any], doc: Mapping[str, Any]) -> Tuple[str, str]:
    """La nature retenue d'un contenu, et qui l'a dite : « vous », « signes »,
    « modele » (l'avis du modèle local, quand les signes hésitent) ou "" (pas
    encore identifié). `e` : sa ligne dans la bibliothèque, où est votre
    choix ; `doc` : ce qu'en sait l'apprenti (assimilation.json)."""
    seen, model = doc.get("nature") or {}, str(doc.get("nature_model") or "")
    if e.get("nature") in NATURES:
        return str(e["nature"]), "vous"
    if not seen:
        return "", ""
    if not seen.get("sure") and model in NATURES:
        return model, "modele"
    return str(seen["code"]), "signes"


def learnt(e: Mapping[str, Any], doc: Mapping[str, Any]) -> bool:
    """Ce contenu s'apprend-il (recoupé, exercé) ? Pas encore identifié : non,
    il attend."""
    return settled(e, doc)[0] in LEARNT


def searched(e: Mapping[str, Any], doc: Mapping[str, Any]) -> bool:
    """Ses mots-clés peuvent-ils partir vers le web et les IA ? Seulement s'il
    s'apprend et parle de finance."""
    return learnt(e, doc) and bool((doc.get("nature") or {}).get("finance"))


def wants(e: Mapping[str, Any], text: str, now: float) -> Tuple[bool, str]:
    """La file des études prend-elle ce contenu (etude_aiguilleur.Queue), et
    ce qu'elle en a vu ? Votre choix passe avant les signes ; des consignes
    pour construire le bot n'y entrent pas : les treize agents y ont passé des
    heures pour rien (14 études, 28/12/2026)."""
    seen = identify(text, str(e.get("kind") or ""), now, str(e.get("name") or ""))
    said = f"{seen.code}, {len(seen.notions)} notion(s) de trading, {seen.rules} règle(s) lisible(s) d'emblée"
    if e.get("nature") in NATURES:
        return e["nature"] == TECHNIQUE, f"{e['nature']}, votre choix"
    return seen.study, said


def stale(doc: Mapping[str, Any], chars: Any) -> bool:
    """Faut-il l'identifier (jamais fait, fichier relu, façon de décider
    changée) ?"""
    seen = doc.get("nature") or {}
    return not seen or seen.get("chars") != chars or seen.get("v") != VERSION
