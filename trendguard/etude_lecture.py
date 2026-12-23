"""Lire (docs/ETUDE.md) : le texte d'une source, remis en phrases, chacune avec
l'endroit d'où elle vient.

L'Atelier range le texte d'un fichier tel que ses outils le rendent : une
transcription coupée toutes les deux secondes, un PDF coupé au bout de chaque
ligne imprimée, un tableau, une page scannée aux mots collés. Une règle lue là-
dedans serait lue de travers. Ici :

- les phrases d'un document sont recollées, puis séparées une à une ; les
  listes et les titres restent à part (« Conditions d'achat : » annonce le sens
  des lignes de sa liste) ;
- un tableau « Indicateur / Achat / Vente » est lu colonne par colonne ;
- le texte lu dans une image (RapidOCR) est remis en mots : « quandleRSl14 »
  veut dire « quand le rsi 14 » ;
- chaque ligne garde son endroit (page, diapositive, feuille, chapitre, minute)
  pour que la preuve d'une règle se retrouve dans la source.

Aucun réseau, aucun fichier : des fonctions pures.
"""

from __future__ import annotations

import dataclasses
import functools
import re
from typing import Callable, Dict, FrozenSet, List, Optional, Sequence, Tuple

MAX_CHARS = 1_500_000                # texte lu d'une source, au plus (un livre de 700 pages)
QUOTE = 220                          # caractères d'une citation, au plus


# ══════════════════════════════════════════════════════════════════════
# Une ligne et son endroit
# ══════════════════════════════════════════════════════════════════════

@dataclasses.dataclass(frozen=True)
class Line:
    """Une ligne de ce que la source dit ou montre."""
    stamp: str                  # HH:MM:SS dans une vidéo ou un audio ("" ailleurs)
    text: str                   # telle quelle
    source: str = "parole"      # parole, texte, scan (page scannée), écran (texte d'une image), vision (image décrite)
    place: str = ""             # « page 12 », « diapositive 4 », « feuille 2 »
    head: str = ""              # titre qui annonce cette ligne d'une liste (« Conditions d'achat »)

    @property
    def where(self) -> str:
        """L'endroit, en toutes lettres (« image 00:12:23, texte à l'écran »)."""
        if self.source in ("écran", "vision"):
            read = self.source == "écran"
            if self.stamp:
                return f"image {self.stamp}, " + ("texte à l'écran" if read else "vu par le modèle de vision")
            if self.place:
                return f"{self.place}, " + ("texte de la figure" if read else "figure vue par le modèle de vision")
            return "texte de l'image" if read else "image vue par le modèle de vision"
        return self.stamp or (f"{self.place}, scannée" if self.source == "scan" and self.place else self.place)

    def proof_at(self, pos: int = 0) -> str:
        """La citation et son endroit ; d'une longue phrase, ce qui entoure la
        position `pos`."""
        text = self.text
        if len(text) > QUOTE:
            a = max(0, min(pos - 80, len(text) - QUOTE + 2)) if pos > QUOTE - 40 else 0
            b = a + QUOTE - 2 if a else QUOTE - 3
            text = ("…" if a else "") + text[a:b].strip() + ("…" if b < len(self.text) else "")
        return f"[{self.where}] « {text} »" if self.where else f"« {text} »"

    @property
    def proof(self) -> str:
        """La citation et son endroit."""
        return self.proof_at(0)


STAMP = re.compile(r"^\[(\d{2}:\d{2}:\d{2})\]\s*(.*)$")
# Les repères que l'Atelier écrit dans le texte d'un fichier (documents.extract).
PLACE = re.compile(r"^\[((?:page|diapositive|feuille|chapitre|figure) \d+|notes de la diapositive \d+"
                   r"|textes hors des cases)(, scannée)?\]$")
SEEN = {"[texte lu dans l'image]": "écran", "[description par le modèle de vision local]": "vision"}
LANGUAGE = re.compile(r"^\[langue reconnue : ([a-z]{2,3})\]", re.M)
# Un sous-titre (.srt, .vtt) : « 00:01:02,000 --> 00:01:05,500 ».
TIMING = re.compile(r"^(?:(\d{1,2}):)?(\d{2}):(\d{2})[.,]\d{3}\s+-->\s")


def seconds(stamp: str) -> float:
    """« 01:02:05 » en secondes."""
    h, m, s = (int(x) for x in stamp.split(":"))
    return h * 3600.0 + m * 60 + s


def stamp_of(sec: float) -> str:
    """Des secondes en « 01:02:05 »."""
    s = int(sec)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def language(text: str) -> str:
    """La langue que Whisper a reconnue (« fr »), "" pour un document."""
    m = LANGUAGE.search((text or "")[:200])
    return m.group(1) if m else ""


# ══════════════════════════════════════════════════════════════════════
# Le texte normalisé
# ══════════════════════════════════════════════════════════════════════

def motif(pattern: str) -> re.Pattern:
    """Un motif, sans tenir compte des majuscules."""
    return re.compile(pattern, re.I)


NUMBER_WORDS = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "huit": 8, "dix": 10,
                "quatorze": 14, "quinze": 15, "vingt": 20, "trente": 30, "cinquante": 50, "cent": 100,
                "two": 2, "three": 3, "four": 4, "five": 5, "ten": 10, "fourteen": 14, "fifteen": 15,
                "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100}
COMPOUNDS = (("deux cents", "200"), ("deux cent", "200"), ("two hundred", "200"), ("cent cinquante", "150"),
             ("one hundred and fifty", "150"), ("one hundred fifty", "150"), ("a hundred", "100"),
             ("one hundred", "100"), ("cinquante-cinq", "55"), ("cinquante cinq", "55"), ("fifty-five", "55"),
             ("fifty five", "55"), ("vingt et un", "21"), ("twenty-one", "21"), ("twenty one", "21"))
COMPOUND_RX = re.compile(r"\b(" + "|".join(sorted((a for a, _b in COMPOUNDS), key=len, reverse=True)) + r")\b")
NUMBER_RX = re.compile(r"\b(" + "|".join(NUMBER_WORDS) + r")\b")


def normalize(text: str, fix: Optional[Callable[[str], str]] = None) -> str:
    """Minuscules, apostrophes droites, nombres écrits en lettres → chiffres.
    `fix` : ce qui répare d'abord un texte mal lu (ocr_fix, unglue)."""
    t = (text or "").lower().replace("’", "'").replace("|", " ").replace("\u00ad", "")
    if fix is not None:
        t = fix(t)
    t = COMPOUND_RX.sub(lambda m: dict(COMPOUNDS)[m.group(1)], t)
    return NUMBER_RX.sub(lambda m: str(NUMBER_WORDS[m.group(1)]), t)


def norm_of(line: Line) -> str:
    """Le texte d'une ligne, prêt pour les motifs : remis en mots s'il vient
    d'une image, décollé s'il vient d'un PDF (certains perdent leurs espaces)."""
    if line.source in ("écran", "scan"):
        return normalize(line.text, ocr_fix)
    return normalize(line.text, unglue if line.place.startswith("page") else None)


# Les mots du trading et les petits mots qui les relient, sans accents : de
# quoi décoller « passesous30 » et « quandlersi » (RapidOCR oublie des espaces
# et des accents). Un mot entier de la liste n'est jamais coupé.
GLUE_WORDS: FrozenSet[str] = frozenset("""
a la le les un une des du de au aux en et ou que qui quand si sous sur dans par pour avec sans est sont ne pas plus
moins mais fois je on nous vous mon ma mes votre vos notre nos son sa ses ce cette ces des lors alors puis dessus dessous
achat achats achete acheter achetez vente ventes vend vends vendre vendez entree entrees entrer sortie sorties sortir
mm mms sma ema prix cours cloture clotures ouverture bougie bougies jour jours journalier semaine semaines mois heure heures minutes
periode periodes seance seances moyenne moyennes mobile mobiles simple exponentielle rsi macd atr bollinger bande
bandes haute basse superieure inferieure volatilite momentum tendance tendances haussier haussiere baissier baissiere
signal ligne lignes croise croisent croisement cassure casse cassent haut hauts bas dernier derniers derniere dernieres
precedent precedents stop stops loss suiveur initial take profit profits objectif objectifs risque risques capital
trade trades position positions filtre marche depasse passe repasse franchit monte descend survente surachat niveau
seuil entre regle regles strategie gestion ratio rendement gain gains perte pertes frais fois maximum minimum
the an of to in is are when below above under over than that with my your from buy sell entry exit price close open
day days week weeks month months candle candles period periods moving average averages high highs low lows breakout
break breaks last previous trailing target targets risk reward oversold overbought trend bullish bearish crosses
cross line upper lower band bands strategy volatility stoploss takeprofit
""".split())
# Mots entiers que la liste ci-dessus couperait (« depuis » : « de puis ») :
# relevés sur les 68 000 mots de la bibliothèque du propriétaire (23/12/2026).
WHOLE_WORDS: FrozenSet[str] = frozenset("""
depuis lorsque monde mondes within parce puisque today again parfois basis online across neanmoins parle parles paris
inline highest lowest dedans invente inventes insurance weekday weekdays parcours surplus crossover passion parentheses
demarche demarches takeover sortira monday sunday mythe dessine abandonne positionne positionnes aligne entrera
automobile automobiles surachete surachetee overview trader traders tradera stopper surprix enjour entrain parlons
toupper tolower islower isupper overlay overlap uptrend downtrend overtrade pricing prices closed closes opens
ingestion maison maisons moisson intake abandon initialisa profita infiltre parlors lineto withou
""".split())
LETTERS = re.compile(r"[a-zà-ÿœ]+")
PLAIN = str.maketrans("àâäáãåçéèêëíìîïñóòôöõúùûüýÿ", "aaaaaaceeeeiiiinooooouuuuyy")


@functools.lru_cache(maxsize=50_000)
def split_word(word: str) -> str:
    """Un mot collé, coupé en mots de la liste (le moins de morceaux) ; tel
    quel s'il en est un, s'il est court ou s'il ne se coupe pas en entier."""
    w = word.translate(PLAIN)
    if len(w) < 5 or w in GLUE_WORDS or w in WHOLE_WORDS:
        return word
    best: List[Optional[Tuple[int, int]]] = [None] * (len(w) + 1)   # (morceaux, début du dernier)
    best[0] = (0, 0)
    for end in range(1, len(w) + 1):
        for start in range(max(0, end - 14), end):
            was = best[start]
            if was is not None and w[start:end] in GLUE_WORDS and (best[end] is None or was[0] + 1 < best[end][0]):
                best[end] = (was[0] + 1, start)
    if best[-1] is None:
        return word
    cuts, end = [], len(w)
    while end:
        start = best[end][1]                                         # type: ignore[index]
        cuts.append(word[start:end])
        end = start
    # Des petits mots seulement (« ses si on ») : un vrai mot, pas une phrase collée.
    return " ".join(reversed(cuts)) if any(len(c) >= 4 or c in ("rsi", "atr") for c in cuts) else word


def unglue(t: str) -> str:
    """Un texte (en minuscules) aux mots collés, remis en mots."""
    return LETTERS.sub(lambda m: split_word(m.group(0)), t)


# L'en-tête d'un graphique : « BTCUSDT 1D BINANCE ».
VENUES = (r"(?:binance|bybit|bitstamp|coinbase|kraken|okx|kucoin|bitget|bitfinex|bitmex|gemini|oanda|fxcm|forexcom|tvc"
          r"|capitalcom|pepperstone|nasdaq|nyse|cme)")
CHART_UNIT = re.compile(rf"(?<![\d.,])(\d{{1,3}}(?:min|mn|[mhdw]))(?={VENUES}\b)")


def ocr_fix(t: str) -> str:
    """Le texte d'une image (en minuscules) remis en mots : « rsl » lu pour
    « rsi », « i'achat » pour « l'achat », lettres lues dans un nombre (« 5o »,
    « l4 »), espaces perdus autour des nombres, des apostrophes et entre les
    mots, unité d'un graphique (« 1dbinance »)."""
    t = re.sub(r"\brs1(?![a-z0-9])", "rsi", t.replace("rsl", "rsi"))
    t = re.sub(r"(?<=[a-zà-ÿœ]{2})(?<!aujour)([dil])'(?=[aeiouyhà-ÿ])", r" \1'", t)
    t = re.sub(r"(?<![a-zà-ÿœ])i'(?=[aeiouyhà-ÿ])", "l'", t)
    t = CHART_UNIT.sub(r" \1 ", t)
    t = re.sub(r"(?<=\d)[x×](?=[a-zà-ÿœ(])", " x ", t)
    t = re.sub(r"(?<=\d)o+(?=[\d%\s]|$)", lambda m: "0" * len(m.group(0)), t)
    t = re.sub(r"(?<![a-zà-ÿœ'\d])l(?=\d)", "1", t)
    t = re.sub(r"(rsi|macd|atr|the|les|des|sur|bas|[a-zà-ÿœ]{4,})(?=\d)", r"\1 ", t)
    t = re.sub(r"(?<=\d)(?=(?!min|day)[a-zà-ÿœ]{3,})", " ", t)
    return unglue(t)


# ══════════════════════════════════════════════════════════════════════
# Achat ou vente : les mots qui le disent
# ══════════════════════════════════════════════════════════════════════

ENTRY_RX = motif(r"\b(?:achats?|ach[eè]te\w*|acheter|j'entre|on\s+entre|entrons|entr(?:er|[ée]e|[ée]es|ez)"
                 r"|position\s+(?:longue|acheteuse)|buy\w*|go\s+long|long\s+entry|enter\w*|entry|entries)\b")
# « vendredi » n'est pas « vendre », et « le prix sort par le haut » n'est pas
# une vente.
LEAVES = (r"vend(?!redi)\w*|ventes?|sorties?|sors|(?<!prix )(?<!cours )(?<!march[ée] )(?<!bougie )(?<!qui )sort|sortir"
          r"|sortez|sortons|exit\w*|sell\w*|close\s+(?:the|my|your|our)\s+(?:trade|position)s?"
          r"|(?:ferm|cl[ôo]tur|coup)\w*\s+(?:la|ma|ta|sa|votre|notre|les|mes)\s+positions?"
          r"|cut\s+(?:the|my|your)\s+(?:trade|loss)")
TAKES = r"prises?\s+de\s+(?:profits?|b[ée]n[ée]fices?)|take[\s-]*profit\w*"
EXIT_RX = motif(rf"\b(?:{LEAVES}|{TAKES})\b")
ROLES = ((ENTRY_RX, "entree"), (EXIT_RX, "sortie"))
END = re.compile(r"[.!?;](?=\s|$)")
GOES_ON = re.compile(r"\s*(?:et|and|ou|or|mais|but|avec|with|aussi|also|plus|sauf|unless|tant\s+que|as\s+long)\b")


def one_role(text: str) -> Optional[str]:
    """Le sens que dit un titre ou l'en-tête d'une colonne : achat ou vente,
    None s'il n'en dit aucun ou les deux."""
    t = normalize(text)
    found = {r for pattern, r in ROLES if pattern.search(t)}
    return found.pop() if len(found) == 1 else None


def context(lines: Sequence[Line], norm: Sequence[str], i: int) -> str:
    """Ce qui précède la ligne i, pour savoir si elle parle d'achat ou de
    vente : la ligne d'avant dans une transcription ; dans un document ou sur
    une image, le titre de la liste (« Conditions d'achat », « VENTE »), ou la
    ligne d'avant si celle-ci la continue (« et que la moyenne 50… », une
    minuscule sur une image)."""
    prev, line = norm[i - 1] if i else "", lines[i]
    if line.source == "parole":
        return prev
    before = lines[i - 1] if i else line
    same = (before.source, before.stamp) == (line.source, line.stamp)
    goes_on = GOES_ON.match(norm[i]) or (line.source in SEEN.values() and line.text[:1].islower())
    if prev and same and goes_on and any(pattern.search(prev) for pattern, _r in ROLES):
        return prev
    return normalize(line.head)


# ══════════════════════════════════════════════════════════════════════
# Les phrases d'un document
# ══════════════════════════════════════════════════════════════════════

BULLET = re.compile(r"^(?:[•●▪◦‣►▶✓✔➤→*·–—-]\s+|[•●▪◦‣►▶✓✔➤→]|\(?(?P<n>\d{1,2})[.)]\s+|\(?[a-z][.)]\s+)(?=\S)")
ENDED = re.compile(r"[.!?;:…]['\"»”’)\]]*$")
# Un mot qui en appelle un autre : la ligne d'après continue la phrase.
LINKS = motif(r"(?:,|\b(?:le|la|les|un|une|des|du|de|au|aux|à|en|et|ou|que|qui|quand|si|sous|sur|dans|par|pour"
              r"|avec|sans|est|sont|son|sa|ses|mon|ma|mes|votre|vos|notre|nos|the|a|an|of|to|in|on|at|by|and|or|is|are|when"
              r"|if|with|below|above|under|over|than|that|my|your)|\b[ldjnmtsq]')$")
KEEP_HYPHEN = motif(r"\b(?:au|en|par|là|ci|peut|stop|take|risk|trailing|back|mean|break|sur|sous|non|multi|demi|day"
                    r"|swing|long|court|moyen|e)-$")
ABBREVIATION = motif(r"(?:\b(?:ex|vs|fig|p|pp|max|min|env|approx|cf|etc|no|nb|vol|chap|e\.g|i\.e|m|dr|st))\.$")
NEXT = re.compile(r"(?<=[.!?;…])\s+(?=[\"'«“(\[]?\s?[A-ZÀ-ÖØ-Þ0-9])")
MARKDOWN = re.compile(r"^#{1,6}\s+(?=\S)")
MARKUP = re.compile(r"^(?:#{1,6}|[-•*])\s+|\*\*|__|`")        # ce qu'un modèle met autour d'un titre
TITLE_WORDS, TITLE_CHARS = 9, 70
LONG = 2000                          # caractères d'une phrase ou d'un paragraphe, au plus (texte sans ponctuation)


def split_sentences(text: str) -> List[str]:
    """Les phrases d'un paragraphe (« ex. », « max. » ne finissent rien). Un
    texte sans ponctuation est coupé tous les LONG caractères."""
    out: List[str] = []
    for part in NEXT.split(text):
        if out and ABBREVIATION.search(out[-1]):
            out[-1] += " " + part
        elif part.strip():
            out.append(part.strip())
    return [x for s in out for x in ([s] if len(s) <= LONG else re.findall(rf"\S(?:.{{0,{LONG - 1}}}(?=\s|$)|\S{{0,{LONG - 1}}})", s))]


def _goes_on(last: str, x: str, width: int, small: bool) -> bool:
    """La ligne `x` continue-t-elle la ligne imprimée `last` ? `small` : un
    texte tapé tout en minuscules, où une minuscule ne dit rien."""
    if last.endswith("-") and x[:1].islower():
        return True
    if ENDED.search(last):
        return False
    return (x[:1].islower() and not small) or bool(LINKS.search(last)) or (width >= 45 and len(last) >= 0.75 * width)


def _join(a: str, b: str) -> str:
    """Deux lignes imprimées recollées ; un mot coupé retrouve son entier."""
    if a.endswith("-") and b[:1].islower():
        return a + b if KEEP_HYPHEN.search(a) else a[:-1] + b
    return f"{a} {b}"


def table(rows: Sequence[Sequence[str]]) -> List[str]:
    """Les lignes d'un tableau. Sous un en-tête qui dit l'achat ou la vente
    (« Indicateur / Réglage / Achat / Vente »), chaque case est lue avec son
    sens : « Achat : RSI 14 sous 30 »."""
    head = [c.strip() for c in rows[0]]
    if len(rows) > 1 and len(head) == max(len(r) for r in rows[1:]) - 1:
        head.insert(0, "")                             # la première case de l'en-tête, vide, s'est perdue
    sided = [k for k, c in enumerate(head) if k and len(c) <= 40 and one_role(c)]
    if len(rows) < 2 or not sided or re.search(r"\d", " ".join(head)):
        return [" | ".join(c.strip() for c in r if c.strip()) for r in rows if any(c.strip() for c in r)]
    out = [" | ".join(c for c in head if c)]
    for r in rows[1:]:
        what = " ".join(c.strip() for k, c in enumerate(r) if k not in sided and c.strip())
        told = [(k, r[k].strip()) for k in sided if k < len(r) and re.search(r"\w", r[k])]
        out += [f"{head[k]} : {what} {c}".replace("  ", " ") for k, c in told]
        if not told and what:
            out.append(what)
    return out


def _pieces(rows: Sequence[str], cells: bool) -> List[Tuple[str, bool, bool]]:
    """Les morceaux d'un bloc de texte : (texte, ligne de liste ou de tableau,
    sur une seule ligne imprimée)."""
    lengths = sorted(len(x) for x in rows if x)
    width = lengths[(len(lengths) - 1) * 4 // 5] if lengths else 0
    small = width < 60 and all(x[:1].islower() for x in rows if x)
    out: List[Tuple[str, bool, bool]] = []
    grid: List[List[str]] = []
    last = ""
    for x in list(rows) + [""]:
        if cells and "\t" in x:
            grid.append(x.split("\t"))
            last = ""
            continue
        if grid:
            out += [(t, True, True) for t in table(grid)]
            grid = []
        if not x:
            last = ""
            continue
        m = BULLET.match(x)
        if MARKDOWN.match(x):
            out.append((MARKDOWN.sub("", x), False, True))
            last = ""
            continue
        if m:
            # « 1. Conditions d'achat » : un titre numéroté, pas une ligne de liste.
            out.append((x[m.end():].strip(), m.group("n") is None, True))
        elif last and len(out[-1][0]) < LONG and _goes_on(last, x, width, small):
            out[-1] = (_join(out[-1][0], x), out[-1][1], False)
        else:
            out.append((x, False, True))
        last = x
    return out


def _is_title(text: str) -> bool:
    return (len(text) <= TITLE_CHARS and len(text.split()) <= TITLE_WORDS and not re.search(r"\d", text)
            and (text.endswith(":") or not ENDED.search(text)))


# Une condition sans nombre (« prix au-dessus de la moyenne ») n'est pas un titre.
TALKS = motif(r"au[\s-]dessus|en[\s-]dessous|\bsous\b|above|below|[<>]|\brsi\b|\bmacd\b|moyenne|average|bollinger"
              r"|cassure|breakout|\bstops?\b|volume|tendance|trend|momentum")


def _heading(text: str, head: str) -> str:
    """Le titre qui annonce les lignes suivantes d'une image (« VENTE ») : un
    autre titre le remplace, ou l'efface s'il ne dit ni achat ni vente."""
    if not _is_title(text) or (TALKS.search(text) and not one_role(text)):
        return head
    return text if one_role(text) else ""


# « STOP », puis « 2 x ATR sous l'achat » à la ligne : le titre dit de quoi
# parle le nombre qui le suit.
SUBJECT = motif(r"\W*(?:(?:le|mon|votre|notre|the|my|your)\s+)?(?:(?:trailing\s+)?stops?(?:[\s-]*loss)?(?:\s+(?:initial"
                r"|suiveur))?|sl|tp|take[\s-]*profits?|objectifs?|(?:price\s+|profit\s+)?targets?"
                r"|prises?\s+de\s+(?:profits?|b[ée]n[ée]fices?))\W*$")
SAYS_IT = motif(r"\bstops?|\bsl\b|\btp\b|take[\s-]*profit|objectif|target|b[ée]n[ée]fice|\bpar\s+(?:jour|semaine|mois|an)\b"
                r"|\bper\s+(?:day|week|month|year)\b")


def _announced(text: str, subject: str) -> str:
    """La ligne qui suit un titre « STOP » ou « Objectif », avec lui, si elle
    donne un nombre sans dire elle-même de quoi elle parle."""
    if not subject or len(text) > 120 or not re.search(r"\d", text) or SAYS_IT.search(text):
        return text
    return f"{subject.strip(' :-')} : {text}"


def _document(rows: Sequence[str], source: str, place: str) -> List[Line]:
    """Un bloc de texte (une page, une diapositive, un document) en phrases."""
    # Dans le texte d'un PDF, une tabulation n'est qu'un espace ; ailleurs, elle
    # sépare deux cases d'un tableau.
    cells = source == "scan" or not place.startswith("page")
    rows = [re.sub(r"\*\*|__|`", "", x if cells else re.sub(r"\s*\t\s*", " ", x)) for x in rows]
    out: List[Line] = []
    head = subject = ""
    for text, item, single in _pieces(rows, cells):
        if single and (not item or text.endswith(":")) and _is_title(text):
            head, subject = text if one_role(text) else "", text if SUBJECT.match(text) else ""
            out.append(Line("", text, source, place))
            continue
        text, subject = _announced(text, subject), ""
        # Un titre n'annonce que les lignes de sa liste, pas les phrases d'un
        # paragraphe : « Entrée » n'en fait pas toutes des achats.
        listed = item or (single and not ENDED.search(text) and len(text) <= 120)
        out += [Line("", s, source, place, head if listed else "") for s in split_sentences(text)]
    return out


def lines_of(text: str) -> List[Line]:
    """Les lignes d'une source, d'après le texte rangé par l'Atelier :
    transcription horodatée, sous-titres, document, page scannée, texte et
    description d'une image."""
    out: List[Line] = []
    block: List[str] = []
    source, place, stamp, head, subject = "texte", "", "", "", ""

    def close() -> None:
        out.extend(_document(block, source, place))
        block.clear()
    for raw in (text or "")[:MAX_CHARS].splitlines():
        x = raw.strip()
        spoken, spot, timed = STAMP.match(x), PLACE.match(x), TIMING.match(x)
        if spoken:
            close()
            if spoken.group(2):
                out.append(Line(spoken.group(1), spoken.group(2)))
        elif LANGUAGE.match(x):
            continue
        elif spot:
            close()
            place, source, stamp = spot.group(1), "scan" if spot.group(2) else "texte", ""
        elif x in SEEN:
            close()
            place, source, stamp, head, subject = "", SEEN[x], "", "", ""
        elif timed:
            if block and block[-1].isdigit():
                block.pop()                            # le numéro du sous-titre
            close()
            stamp = f"{int(timed.group(1) or 0):02d}:{timed.group(2)}:{timed.group(3)}"
        elif stamp:
            if x:
                out.append(Line(stamp, re.sub(r"<[^>]{1,40}>", "", x)))
            else:
                stamp = ""
        elif source in ("écran", "vision"):
            if x:
                shown = re.sub(r"\s*\t\s*", " | ", x)
                title = MARKUP.sub("", shown)
                out.append(Line("", _announced(shown, subject), source, place,
                                "" if _is_title(title) and one_role(title) else head))
                head, subject = _heading(title, head), title if SUBJECT.match(title) else ""
            elif source == "écran":
                head = subject = ""                    # un autre bloc de l'image (documents.reading_order)
        else:
            block.append(raw.strip(" \r\u00a0") if x else "")   # une case vide en tête de ligne reste une case
    close()
    return out


def speech(lines: Sequence[Line]) -> Tuple[List[Line], Dict[str, int]]:
    """Ce que l'oreille a entendu : les lignes sans la phrase que Whisper
    répète en boucle dans un silence (la ponctuation peut changer), et leur
    mesure (lignes, minutes, mots par minute, répétitions retirées)."""
    kept: List[Line] = []
    again = 0
    last: List[str] = []
    for x in lines:
        words = re.findall(r"\w+", normalize(x.text)) if x.source == "parole" else []
        if words and words == last:
            again += 1
            continue
        last = words
        kept.append(x)
    said = [x for x in kept if x.source == "parole"]
    span = seconds(said[-1].stamp) - seconds(said[0].stamp) if said else 0.0
    minutes = max(1, round(span / 60)) if said else 0
    count = sum(len(x.text.split()) for x in said)
    return kept, {"lignes": len(said), "minutes": minutes, "mots_minute": round(count / max(1.0, span / 60)),
                  "repetees": again}


def places(lines: Sequence[Line]) -> Dict[str, int]:
    """Combien de lignes viennent de chaque genre de source."""
    out: Dict[str, int] = {}
    for x in lines:
        out[x.source] = out.get(x.source, 0) + 1
    return out
