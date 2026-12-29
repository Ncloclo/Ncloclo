"""
Lire une source d'une enquête (docs/RECHERCHE_APPROFONDIE.md) : ses phrases,
prêtes à être jugées (enquete.py). Aucune IA.

    readable    une vraie phrase, qui affirme : ni formule, ni titre, ni
                question, ni promesse d'expliquer
    leans       une phrase qui renvoie à une autre (« Cette méthode… », « Si
                elle est nulle… ») : seule, on ne sait pas de quoi elle parle
    lines_of    les phrases d'une source ; celle qui renvoie à la précédente la
                garde devant elle, celle qui renvoie plus loin n'est pas citée

Chaque règle vient d'une vraie page citée à tort le 29/12/2026 : « Destinés à
des investisseurs professionnels, ils… » parlait d'autres fonds que ceux de la
question, « 1 minute Il est tout à fait possible… » collait une liste à la
phrase suivante.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, NamedTuple, Optional

from .enquete_questions import ANNOUNCES, FINDS, NEWS, PLANS, VOICES
from .extraits import LEANS, excerpt, sections
from .texte import a_plat_ponctue, plain

SHORT, LONG = 45, 420          # longueur d'une phrase citée
OPENS = 4                      # les premières phrases d'un article : ce qu'est son sujet, comment il marche
ROOM = 70                      # place laissée à la phrase d'avant, au moins, quand il faut la couper

# Sections d'un article qui ne disent rien du sujet, et phrases qui n'en sont pas.
_ASIDE = (r"(?:notes?|references?|bibliographie|bibliography|liens? externes?|voir aussi|articles? connexes?|see also|"
          r"external links?|further reading|sources?|annexes?|citations?|footnotes?|works cited|pour approfondir)")
APART = re.compile(rf"{_ASIDE}(?: (?:et |and )?{_ASIDE})*")
NOISE = re.compile(r"displaystyle|\\[a-z]+\{|\bisbn\b|\bdoi\b|https?://|\b(?:cet article|cette section|article detaille|this article|"
                   r"main article|see also|voir aussi|cookies?|subscribe|abonnez|click here|cliquez)\b|"
                   r"(?:\s[*•·]\s.*){2}|"                                               # « * Develop… * Build… » : une offre d'emploi
                   r"\((?:e\.g\.|i\.e\.|p\. ?ex\.)\)\W*$", re.I)                           # « for (e.g.) » : sa formule est partie
FORMULA = re.compile(r"[{}∈∑∏∫√≤≥≈≡∞∂↑↓|]|\)\w*\(|\w\^\w|[=*]\s*\(|(?:\b\w\b\W+){5}"        # « SMMA(U)SMMA(U+D) », « x y z t n »
                     r"|(?<![\w'’.(])[b-hj-oq-ruvwz](?![\w'’.)-])"                 # « that function's gradient g » : une variable
                     r"|(?<![\w'’.&])[B-HJ-Z](?![\w'’.&-]).*(?<![\w'’.&])[B-HJ-Z](?![\w'’.&-])")        # « change U or change D »
STARTS = re.compile(r"[A-ZÀ-ÖØ-Þ0-9«\"“‘'(]")                                # une phrase coupée ne commence pas ainsi
HEADED = re.compile(r"^(?:Design/methodology/approach|Originality/value|Research limitations/implications|Practical implications|"
                    r"Purpose|Findings|Abstract|Background|Introduction|Objectives?|Methods?|Results?|Conclusions?)\s*[:.–-]?\s+(?=[A-Z])|^Abstract(?=[A-Z])")
# Un appel de note, une prononciation (« [ˈæpəl] », « (prononcé …) »), une parenthèse restée devant la phrase.
MARKS = re.compile(r"\s*\[(?:\d{1,3}|note \d+|réf\. ?\w+|citation needed|réf\. nécessaire|[^\]\[]*[ˈˌəɔɛɑʃʒŋɡæʁɪʊθðː][^\]\[]*)\]", re.I)
SPOKEN = re.compile(r"\s*\((?:prononc|pronounced)[^()]*\)", re.I)
ASIDE = re.compile(r"^\([^()]*[.!?]\)\s+(?=[A-ZÀ-Þ])")
AGAIN = re.compile(r"\b(\w+(?: \w+){1,4}) \1\b")                              # « carry trade risks carry trade risks are… » : un texte abîmé
ENDS = re.compile(r"[.!?…][»\")\]]?$")
# Un verbe, ou un mot qui en amène un. Sans lui, un titre : « Bourse BRVM : la différence entre une action et une obligation, avec un exemple réel ».
CLAUSE = re.compile(r"\b(?:est|sont|a|ont|peut|peuvent|doit|doivent|fait|font|va|vont|permet(?:tent)?|represente\w*|designe\w*|consiste\w*|correspond\w*|"
                    r"mesure\w*|indique\w*|montre\w*|signifie\w*|n|se|s|c|il|ils|elle|elles|on|nous|vous|je|tu|qui|que|quand|si|lorsque|is|are|was|were|has|"
                    r"have|had|can|could|may|will|would|should|does|do|it|you|we|they|which|when|if|means?|refers?|\w{3,}(?<!m)ent)\b")

# ── Une phrase qui renvoie à une autre (lue sans accents, avec sa ponctuation) ──
LINK = (r"(?:mais|or|et|donc|ainsi|alors|cependant|toutefois|neanmoins|pourtant|en effet|par ailleurs|de plus|en outre|en consequence|"
        r"par consequent|de ce fait|en revanche|a l'inverse|au contraire|enfin|puis|ensuite|certes|notamment|en particulier|en fait|"
        r"par contre|d'ailleurs|however|but|and|so|thus|therefore|hence|moreover|furthermore|in addition|additionally|also|then|finally|"
        r"first|second|third|firstly|secondly|thirdly|lastly|instead|indeed|similarly|likewise|conversely|nevertheless|nonetheless|yet|"
        r"still|further|besides|meanwhile|together|in particular|in fact|on the other hand|as a result|consequently|evidently|"
        r"specifically|interestingly|notably|again|otherwise|accordingly)")
CONNECTED = re.compile(rf"\A(?:{LINK}\b,? )+")
_HE = (r"(?:ils?|elles?|celui-ci|celle-ci|ceux-ci|celles-ci|ce dernier|cette derniere|ces dernier(?:e)?s|they|it|he|she|the latter|"
       r"the former)\b")
_THIS = (r"(?:cet|cette|ces|cela|ceci|ce|celui|celle|ceux|celles)\b(?! (?:qui|que|dont)\b| qu')|c'(?:est|etait)\b|"
         r"(?:une? |de )?tell?e?s?\b(?! que\b| qu')|this\b|these\b|those\b(?! (?:who|that|with)\b)|such\b(?! as\b)|"
         r"(?:the|le|la|les) (?:remaining|rest|others?|same|following|reste|autres?|memes?)\b|d'autres\b|un(?:e)? autre\b|others\b|"
         r"(?:the (?:arrangement|agreement|deal|decision|ruling|lawsuit|measure|proposal|incident|event)|l'(?:accord|arrangement|incident|evenement)|"
         r"la (?:decision|mesure)) (?!(?:of|to|that|which|between|with|for|on|de|du|des|d'|qui|que|entre|sur)\b)")
# Un renvoi au temps d'une autre phrase.
_THEN = (r"(?:(?:that|the (?:same|following|next)) (?:year|month|day|week)|at (?:that|the) time|(?:cette|la meme) annee|a (?:l'|cette )epoque|"
         r"l'annee suivante|\w+ (?:ans|mois|years|months) (?:plus tard|apres|later))\b")
REFERS = re.compile(rf"{_HE}|{_THIS}|{_THEN}")
# « Il faut », « It is important to », « This paper » : personne, ou l'étude elle-même.
_EASY = (r"(?:possible|impossible|important|necessaire|essentiel|utile|inutile|conseille|recommande|preferable|courant|frequent|rare|difficile|"
         r"facile|indispensable|imperatif|interessant|clair|vrai|probable|admis|evident|d'usage|necessary|essential|useful|crucial|common|worth|"
         r"hard|difficult|easy|easier|harder|clear|true|advisable|recommended|shown|argued|believed|assumed|estimated|noted|better|best|"
         r"unclear|that|known that|likely that|well known)\b")
NOBODY = re.compile(r"(?:il|cela|ce|ca) (?:ne |n')?(?:y (?:a|avait|aura|aurait)|existe|faut|faudra|faudrait|suffit|convient|arrive|semble que|parait|"
                    rf"reste|importe|vaut mieux|(?:(?:est|serait|etait|peut etre|n'est) (?:[\w-]+ ){{0,4}}?{_EASY}))"
                    rf"|it (?:is|was|may be|can be|might be|could be|would be|seems|appears|turns out|has been|follows|remains) (?:\w+ ){{0,3}}?{_EASY}"
                    r"|it (?:takes|depends|makes sense)\b|(?:this|these|those) (?:\w+ )?(?:paper|study|article|research|work|analysis|chapter|thesis|"
                    r"results|findings|estimates)\b|(?:cet?|cette|ces) (?:article|etude|recherche|travail|travaux|these|memoire|resultats)\b")
# Devant la virgule, un complément sans sujet (« Destinés à…, ils… ») ; ou une condition déjà en suspens (« Si elle… »).
_BEFORE = (r"(?:sans|avec|contre|pour|par|dans|en|de|du|selon|malgre|grace a|outre|comme|contrairement|a l'instar|a la difference|destine\w*|compose\w*|"
           r"cree\w*|base\w*|without|with|for|by|in|as|similar|"
           r"on|at|of|from|despite|unlike|like|given|based|created|designed|under|to)\b")
AFTER_ALL = re.compile(rf"{_BEFORE}[^,;:.]{{2,170}}(?:,[^,;:.]{{2,120}})?, {_HE}")
HANGING = re.compile(rf"(?:si|s'|quand|lorsqu'|lorsque|des qu'|comme|puisqu'|bien qu'|quoiqu'|if|when|while|although|though|because|since|as|once) ?{_HE}")
POINTS = re.compile(rf"{_BEFORE}(?: [\w'-]+){{0,2}}? (?:cet|cette|ces|ce|this|these|those|such)\b(?! (?:que|qui|qu|as|paper|study|article|etude|"
                    rf"research|work|analysis)\b)|(?:\w+ing|\w+er) (?:this|these|cela|ceci)\b")


def connected(text: str) -> bool:
    """Commence-t-elle par un mot qui la relie à une autre (« Cependant »,
    « In addition ») ? Seule, elle se lit moins bien."""
    return bool(CONNECTED.match(a_plat_ponctue(text)))


def leans(text: str, named: bool = False) -> bool:
    """Cette phrase renvoie-t-elle à une autre, sans laquelle on ne sait pas de
    quoi elle parle ? `named` : elle nomme son sujet, et « il » peut être
    lui."""
    said = CONNECTED.sub("", a_plat_ponctue(text))
    if NOBODY.match(said):
        return False
    if REFERS.match(said) or POINTS.match(said):
        return True
    late = AFTER_ALL.match(said) or HANGING.match(said)
    if late is None or named:
        return False
    return NOBODY.match(said[late.end() - len(re.split(r"[ ,']", late.group(0))[-1]):]) is None


def _clean(s: str) -> str:
    """Une phrase sans ses appels de note, sa prononciation, l'intitulé d'un
    résumé qui la précède (« Findings This study… ») ni ses espaces en trop."""
    s = re.sub(r"\s+", " ", SPOKEN.sub("", MARKS.sub("", s))).strip(" -–•*")
    return HEADED.sub("", ASIDE.sub("", s))


def readable(s: str, kind: str = "") -> bool:
    """Une vraie phrase, qui affirme : ni formule, ni renvoi, ni titre, ni
    question, ni morceau de phrase, ni étude qui dit ce qu'elle fait sans dire
    ce qu'elle trouve. `kind` : la nature de sa source. Le titre d'un article de
    presse en est une, sans son point ; et « I use it as a filter », dans un
    forum, est un avis, pas le plan d'une étude."""
    flat, headline = plain(s), kind in NEWS
    if (not SHORT <= len(s) <= LONG or not STARTS.match(s) or "?" in s or FORMULA.search(s) or NOISE.search(flat) or AGAIN.search(flat)
            or NOISE.search(s) or -1 < s.find(")") < (s.find("(") + 1 or len(s)) or (not headline and ANNOUNCES.search(flat))
            or (kind not in (*NEWS, *VOICES) and PLANS.search(flat) and not FINDS.search(flat))):
        return False
    letters, words = sum(c.isalpha() or c.isspace() for c in s), s.split()
    titles = sum(w[0].isupper() for w in words[1:])                # « Trend Following Bond Yields And Prices… » : un sommaire
    if headline:
        return letters / len(s) >= 0.6 and len(words) >= 6 and s[-1:] != "…"
    return letters / len(s) >= 0.72 and s[-1:] in ".!…»)\"" and len(words) >= 7 and titles < 0.6 * len(words)


class Line(NamedTuple):
    """Une phrase d'une source, prête à être jugée."""
    head: str                  # le titre de sa section, réduit à ses mots
    text: str                  # la phrase, précédée de celle à qui elle renvoie
    said: str                  # réduite à ses mots
    at: int                    # sa place
    intro: bool                # dans l'introduction
    lead: str = ""             # celle à qui elle renvoie ("" : aucune)


class _Before(NamedTuple):
    """La phrase d'avant : son texte, le même avec celle à qui elle renvoie ; si
    elle renvoie elle-même à une autre, et si celle-là manque."""
    text: str
    whole: str
    leaning: bool
    lost: bool


def _lead(before: Optional[_Before], text: str) -> str:
    """Ce qu'il faut citer devant une phrase qui renvoie à la précédente : elle
    entière, sinon son début, qui dit de quoi l'on parle ("" : elle ne tient
    pas, ou renvoie elle-même trop loin)."""
    if before is None or before.lost:
        return ""
    if len(before.whole) + len(text) < LONG:
        return before.whole
    room = LONG - len(text) - 2
    return excerpt(before.text, room) if not before.leaning and room >= ROOM else ""


def lines_of(p: Dict[str, Any], names: Callable[[str], bool] = lambda text: False) -> List[Line]:
    """Les phrases d'une source ; `names(phrase)` : nomme-t-elle le sujet ? Les
    premières phrases d'un article disent ce qu'est le sien : trop longues,
    elles sont coupées, pas perdues. Un titre de presse n'en est qu'une."""
    if p["kind"] in NEWS:
        text = _clean(p["text"])
        return [Line("", text, plain(text), 0, True)] if readable(text, p["kind"]) else []
    out: List[Line] = []
    before: Optional[_Before] = None
    section = ""
    for at, s in enumerate(sections(p.get("full") or p["text"])):
        head, text = plain(s.title), _clean(s.text)
        if head and APART.fullmatch(head):
            before = None
            continue
        if s.title != section:
            before, section = None, s.title
        must = leans(text, names(text))
        lead = _lead(before, text) if must or LEANS.match(text) else ""
        whole = f"{lead} {text}" if lead else text
        if at < OPENS and (p.get("own") or p.get("wide")):
            whole = excerpt(whole, LONG - 1)
        if (lead or not must) and readable(whole, p["kind"]) and (p["kind"] != "video" or CLAUSE.search(plain(whole))):
            out.append(Line(head, whole, plain(whole), at, not s.title, lead))
        real = bool(ENDS.search(text)) and len(text.split()) > 3         # « 1 minute » n'est pas une phrase
        before = _Before(text, whole, must, must and not lead) if real else None
    return out
