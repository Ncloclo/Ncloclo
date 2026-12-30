"""
« Pourquoi l'or monte quand les taux baissent ? » (docs/MECANISMES.md) : le bot
reconnaît la cause et l'effet que nomme la question, dans quel sens ils vont, et
donne la raison qui les relie.

    ways      ce que nomme la question, et le sens de chacun
    answer    la raison (`Answer`) : directe, par une cause commune, ou par une
              étape entre les deux ; ce qui fait bouger une chose, ou ce que
              l'une change aux autres ; None : aucune raison connue

Une question qui suppose le contraire de l'habitude (« Pourquoi l'or baisse
quand les taux baissent ? ») le dit d'abord : la relation habituelle, puis ce
qui peut la rompre. Aucune IA, aucune lecture : des mots et des liens relus un à
un (mecanismes_mots.py, mecanismes_liens.py) ; ce que les cours en disent est
mesuré à part (mecanismes_mesure.py), et la réponse s'écrit dans
mecanismes_texte.py.
"""

from __future__ import annotations

import re
from typing import Dict, FrozenSet, List, NamedTuple, Optional, Sequence, Tuple

from .extraits import sentences
from .mecanismes_liens import LINKS, Link
from .mecanismes_mots import CONCEPTS, CURRENCIES, KIN, MANY, OF_CODE, OF_SECTION, ONCE, Said
from .pertinence import BOT
from .texte import plain

# Le bot lui-même, sa règle, ses analyses : ses pages en parlent, pas ce module.
OWN = re.compile(r"\b(?:(?:la|ta|votre|notre|sa) (?:regle|strategie)|(?:ton|votre|vos|tes) analyses?|(?:the|your) (?:rule|strategy)|your analysis)\b")
MOST = 4                       # causes ou effets donnés quand la question n'en nomme qu'un, au plus
PAIRS = 2                      # raisons données quand elle en nomme plusieurs, au plus

# Ce qui demande une raison…
WHY = re.compile(r"\b(?:pourquoi|pourkoi|pkoi|pk|pq|pour quelles? raisons?|comment se fait il|comment expliquer|expliqu\w+|qu est ce qui (?:fait|pousse|explique|cause|provoque|"
                 r"influence|determine)|raisons?|causes?|why|how come|explain\w*|what (?:makes|drives|causes|moves|pushes|determines)|reasons?)\b")
# … ou ce qu'une chose change à une autre.
EFFECT = re.compile(r"\b(?:effets?(?! de levier)|impacts?|consequences?|influenc\w*|lien|relation|rapport entre|correl\w+|depend\w*|joue\w* sur|agi\w+ sur|"
                    r"affect\w*|effects?|link|relationship|connection|impact on)\b")
# … ou, de deux choses, ce que fait l'une quand l'autre bouge ; jamais « comment me protéger du piratage ? ».
BETWEEN = re.compile(r"\b(?:reagi\w*|profite\w*|(?<!me )(?<!se )(?<!nous )(?<!vous )proteg\w*|react\w*|hurts?|hedges?|helps?)\b")
# « Que se passe-t-il si… » ; sans condition (« Or : que se passe-t-il en ce moment ? »), c'est de l'actualité.
HAPPEN = re.compile(r"\b(?:que se passe t il|qu arrive t il|que devien(?:t|nent)|que font?|what happens)\b")
_SO = r"si(?! (?:cheres?|chers?|fort|forte|haute?|bas|basse|faible|elevee?|mal|vite|peu)\b)"         # « si cher » n'est pas une condition
WHEN = re.compile(rf"\b(?:quand|lorsque?|lorsqu|{_SO}|des que|en cas de?|when|whenever|if|during|pendant)\b")
# Ce qui sépare deux idées : chacune garde son verbe.
CUT = re.compile(rf"\b(?:quand|lorsque?|lorsqu|des que|alors que|tandis que|pendant que|parce que|puisque|car|malgre|meme si|{_SO}|mais|en cas de?|when|whenever|if|"
                 r"while|whereas|because|although|even though|despite|but|during)\b|\|")

_UP = (r"monte(?:nt|r|e|es)?|montait|montaient|grimpe(?:nt|r)?|augmente(?:nt|r)?|progresse(?:nt|r)?|s apprecie(?:nt)?|apprecier|se renforce(?:nt)?|renforcer|"
       r"s envole(?:nt)?|s envoler|flambe(?:nt|r)?|bondi(?:t|ssent|r)|rebondi(?:t|ssent|r)|remonte(?:nt|r)?|explose(?:nt|r)?|accelere(?:nt|r)?|"
       r"gagne(?:nt|r)?(?: de la valeur)?|decolle(?:nt|r)?|sont? relevee?s?|releve(?:nt|r)?|"
       r"rises?|rising|rose|risen|(?:go|goes|going|went|gone) up|climb(?:s|ed|ing)?|increas(?:es?|ed|ing)|gain(?:s|ed|ing)?|surg(?:es?|ed|ing)|"
       r"strengthen(?:s|ed|ing)?|rall(?:y|ies|ied|ying)|jump(?:s|ed|ing)?|soar(?:s|ed|ing)?|grow(?:s|ing)?|speeds? up|raises?|raising|hik(?:es?|ed|ing)")
_DOWN = (r"baisse(?:nt|r|e|es)?|baissait|baissaient|chute(?:nt|r)?|recule(?:nt|r)?|diminue(?:nt|r)?|tombe(?:nt|r)?|per(?:d|dent|dre)(?: de la valeur)?|"
         r"se deprecie(?:nt)?|deprecier|s affaibli(?:t|ssent|r)|s effondre(?:nt)?|effondrer|plonge(?:nt|r)?|ralenti(?:t|ssent|r)|redui(?:t|sent|re)|coupe(?:nt)?|"
         r"degringole(?:nt|r)?|falls?|falling|fell|fallen|drop(?:s|ped|ping)?|declin(?:es?|ed|ing)|decreas(?:es?|ed|ing)|"
         r"(?:go|goes|going|went|gone) down|weaken(?:s|ed|ing)?|crash(?:es|ed|ing)?|slump(?:s|ed|ing)?|sinks?|slow(?:s|ed|ing)?(?: down)?|los(?:es?|ing)(?: value)?|"
         r"cuts?|cutting|lowers?")
_NOUN_UP = (r"hausses?|montees?|remontees?|augmentations?|envolees?|flambees?|rebonds?|appreciations?|relevements?|accelerations?|increases?|rises?|surges?|hikes?|"
            r"rall(?:y|ies)")
_NOUN_DOWN = (r"baisses?|chutes?|reculs?|diminutions?|effondrements?|ralentissements?|depreciations?|affaiblissements?|reductions?|falls?|drops?|declines?|"
              r"decreases?|cuts?|slowdowns?|crash")
_ADJ_UP = r"forte?s?|haute?s?|elevee?s?|cheres?|chers?|positi(?:f|fs|ve|ves)|bons?|bonnes?|strong(?:er)?|high(?:er)?|expensive|good|rising|soaring"
_ADJ_DOWN = r"faibles?|basses?|bas|mauvais|mauvaises?|moins cheres?|moins chers?|weak(?:er)?|low(?:er)?|cheap(?:er)?|bad|poor|falling"
_ARTICLE = r"(?:la|une|cette|sa|leur|des|les|ces|toute|forte|grosse|the|an?|this|of)"
_OF = r"(?= (?:de|du|des|d|de la|in|of|in the|of the)\b)"
_LEADS = r"(?:pousse|force|oblige|amene|condui|incite|push|lead|force)\w* (?:\w+ ){1,3}(?:a|to) "          # « pousse la Fed à relever ses taux »
_MAKES = re.compile(r"(?:fait|font|faire|fera|make|push|send|drive|pousse|force|oblige|amene|condui|incite|lead)")

# Chaque mot de mouvement, et à qui il se rapporte : « fait monter l'or » (ce qui suit), « la hausse des taux » (ce qui
# suit), « l'or est en hausse » (ce qui précède), « un dollar fort » (son voisin), « l'or monte » (ce qui précède).
_KINDS: Tuple[Tuple[str, str, str], ...] = (
    ("after", rf"{_LEADS}(?:{_UP})|(?:fait|font|faire|fera|ferait|faisait|pousse\w*|make|makes|making|push\w*|send|sends|drive|drives)"
              rf"(?: (?:elle|t il|il|le|la|les))? (?:a )?(?:{_UP})|soutien\w*|profit\w* (?:a|aux|au)|favoris\w*|aide\w*|support(?:s|ed)?|boost\w*|lift(?:s|ed)?|benefits?|protege\w*|protects?",
     rf"{_LEADS}(?:{_DOWN})|(?:fait|font|faire|fera|ferait|faisait|pousse\w*|make|makes|making|push\w*|send|sends|drive|drives)"
     rf"(?: (?:elle|t il|il|le|la|les))? (?:a )?(?:{_DOWN})|pese\w* sur|plombe\w*|penalise\w*|nui(?:t|sent|re)(?: a| aux| au)?|menace\w*|freine\w*|hurts?|weighs? on|threatens?"),
    ("before", rf"(?:en|a la) (?:{_NOUN_UP})|au plus haut|(?:are|is) up", rf"(?:en|a la) (?:{_NOUN_DOWN})|au plus bas|(?:are|is) down"),
    ("after", rf"(?:{_ARTICLE} )(?:{_NOUN_UP}){_OF}|(?:{_NOUN_UP}){_OF}",
     rf"(?:{_ARTICLE} )(?:{_NOUN_DOWN}){_OF}|(?:{_NOUN_DOWN}){_OF}|krachs?(?= obligataires?)"),
    ("before", rf"(?:ne |n )(?:{_DOWN}) (?:pas|plus|jamais)|(?:not|t|never) (?:{_DOWN})", rf"(?:ne |n )(?:{_UP}) (?:pas|plus|jamais)|(?:not|t|never) (?:{_UP})"),
    ("near", rf"(?:{_ADJ_UP})", rf"(?:{_ADJ_DOWN})"),
    ("before", rf"(?:{_UP})", rf"(?:{_DOWN})"),
)
_MOVES = [(where, way, re.compile(rf"\b(?:{words})\b")) for where, up, down in _KINDS for way, words in ((1, up), (-1, down))]


class Value(NamedTuple):
    """Une valeur suivie que nomme la question (« Nvidia », « la livre
    turque ») : sa section, son code, les mots qui la nomment, comment
    l'appeler, seule puis dans une phrase (et si c'est un pluriel, en français
    et en anglais), le cours qui la mesure et son sens (−1 : USD/TRY monte quand
    la livre baisse)."""
    section: str
    code: str
    words: FrozenSet[str]
    name: Said
    within: Said
    many: Tuple[bool, bool]
    series: str
    sign: int = 1

    @property
    def of(self) -> str:
        """Ce dont elle est un cas."""
        return OF_CODE.get(self.code) or OF_SECTION[self.section]


class Way(NamedTuple):
    """Une chose que nomme la question : laquelle, dans quel sens (0 : non
    dit), et la valeur suivie dont elle parle (Nvidia, pour les actions)."""
    id: str
    way: int
    value: Optional[Value] = None
    caused: bool = False               # « … fait monter l'or » : l'effet


class Reason(NamedTuple):
    """Un lien, et ce que la question en demande : la cause et l'effet tels
    qu'elle les nomme, et le sens de la cause (jamais 0)."""
    link: Link
    cause: str
    effect: str
    way: int

    @property
    def then(self) -> int:
        """Le sens habituel de l'effet."""
        return self.way * self.link.sign


class Answer(NamedTuple):
    """Ce que le bot sait répondre. `kind` : « lien » (la raison qui relie ce
    que nomme la question), « contraire » (d'habitude, c'est l'inverse),
    « commune » (une même cause fait bouger les deux), « etape » (l'une agit
    sur l'autre par une troisième), « causes » (ce qui fait bouger une chose),
    « effets » (ce qu'elle change) ou « rien » (aucune raison connue)."""
    kind: str
    ways: Tuple[Way, ...]
    reasons: Tuple[Reason, ...]


# ══════════════════════════════════════════════════════════════════════
# Lire la question
# ══════════════════════════════════════════════════════════════════════

class _Spot(NamedTuple):
    start: int
    end: int
    id: str
    value: Optional[Value] = None


# Une monnaie qui sert d'unité : « le yen baisse face au dollar », « l'or en euros ». La question ne parle pas d'elle.
_UNIT = re.compile(r"\b(?:(?:face (?:a|au|aux)|contre|par rapport (?:a|au|aux)|against|versus|vs|relative to)(?: (?:le|la|les|l|the))?|en|in) $")


def _flat(question: str) -> str:
    """La question à plat, ses phrases séparées ; « or et argent », dit d'un
    trait, nomme les deux métaux."""
    text = " | ".join(plain(part) for part in re.split(r"[,;:.!?]+", question or "") if plain(part))
    return re.sub(r"\bor et (?:l |d )?argent\b", "l or et silver", re.sub(r"\bargent et (?:l |d )?or\b", "silver et l or", text))


def _spots(text: str, values: Sequence[Value] = ()) -> List[_Spot]:
    """Où la question nomme quelque chose que le bot sait relier, sans deux
    noms au même endroit : le plus long l'emporte (« dollar canadien »). Un nom
    qui réunit plusieurs valeurs (« DAX » : la bourse d'un pays exportateur)
    garde celle dont on parle."""
    found = [_Spot(m.start(), m.end(), cid) for cid, c in CONCEPTS.items() for m in c.words.finditer(text)]
    for v in values:
        own = v if v.of in MANY else None              # « l'or » : la question ne parle d'aucune autre
        found += [_Spot(m.start(), m.end(), v.of, own) for name in v.words for m in re.finditer(rf"\b{re.escape(name)}\b", text)]
    kept: List[_Spot] = []
    for s in sorted(found, key=lambda s: (s.start - s.end, s.value is not None, s.start)):
        over = next((k for k in kept if s.start < k.end and k.start < s.end), None)
        if over is None:
            kept.append(s)
        elif s.value and not over.value and over.id in MANY:
            kept[kept.index(over)] = over._replace(value=s.value)
    spoken = [s for s in kept if s.id not in CURRENCIES or not _UNIT.search(text[:s.start])]
    return sorted(spoken or kept, key=lambda s: s.start)


def _moves(text: str) -> List[Tuple[int, int, str, int]]:
    """Les mots de mouvement : où, à qui ils se rapportent, dans quel sens."""
    found: List[Tuple[int, int, str, int]] = []
    for where, way, words in _MOVES:
        for m in words.finditer(text):
            if not any(m.start() < end and start < m.end() for start, end, _w, _s in found):
                found.append((m.start(), m.end(), where, way))
    return sorted(found)


def _whose(spots: Sequence[_Spot], move: Tuple[int, int, str, int], text: str) -> List[int]:
    """À quelles choses se rapporte un mouvement (leur place dans `spots`),
    dans la même idée ; « l'or et le dollar montent » : aux deux."""
    start, end, where, _way = move
    cuts = [m.start() for m in CUT.finditer(text)]
    left = max([c for c in cuts if c < start], default=0)
    right = min([c for c in cuts if c >= end], default=len(text))
    mine = [k for k, s in enumerate(spots) if left <= s.start < right]
    before, after = [k for k in mine if spots[k].start < start], [k for k in mine if spots[k].start >= end]
    if where == "after" and _MAKES.match(text[start:end]) and not after:
        return []                                      # « … font monter le prix » : rien n'est dit de la cause elle-même
    if where == "near":
        away = {k: text[min(spots[k].end, end):max(spots[k].start, start)].count(" ") for k in mine}
        return [k for k in sorted(mine, key=lambda k: away[k])[:1] if away[k] <= 3]                               # « le café est si cher »
    first = after[:1] or before[-1:] if where == "after" else before[-1:] or after[:1]
    if first and where == "before":                    # « l'or et le dollar montent ensemble »
        k = first[0]
        while k and k - 1 in mine and re.fullmatch(r" (?:et|and|ou)(?: (?:le|la|les|l|the))? ?", text[spots[k - 1].end:spots[k].start]):
            k -= 1
            first.append(k)
    return first


HAPPENS = frozenset(("recession", "courbe_inversee", "achats_bc", "peur", "guerre", "banques_centrales", "froid", "secheresse", "gel_bresil", "rachats",
                     "dividende", "halving", "flux_etf", "levier", "faillites", "droits_douane", "dette", "masse_monetaire"))


def ways(question: str, values: Sequence[Value] = ()) -> List[Way]:
    """Ce que nomme la question, dans l'ordre, et le sens de chacun.
    `values` : les valeurs suivies qu'elle nomme (« Nvidia », « ethereum »).
    Ce qui arrive ou n'arrive pas (une guerre, un halving) arrive, sauf mot
    contraire."""
    text = _flat(question)
    spots = _spots(text, values)
    said: Dict[int, Tuple[int, bool]] = {}
    for move in _moves(text):
        for k in _whose(spots, move, text):
            if k not in said and not (spots[k].start <= move[0] < spots[k].end):
                said[k] = (move[3], move[2] == "after" and bool(_MAKES.match(text[move[0]:move[1]])))
    for k, s in enumerate(spots):                      # « rate cuts », « hausse des prix » : le sens est dans le nom
        inside = next((way for start, end, _w, way in _moves(text) if s.start < end <= s.end), 0)
        if inside and k not in said and s.id in ("taux", "inflation"):
            said[k] = (inside if s.id == "taux" else 1, False)
    out: Dict[str, Way] = {}
    for k, s in enumerate(spots):
        way, caused = said.get(k, (0, False))
        kept = out.get(s.id)
        if kept is None or (not kept.way and way):
            out[s.id] = Way(s.id, way, s.value or (kept.value if kept else None), caused or bool(kept and kept.caused))
        elif s.value and not kept.value:               # « l'action Nvidia » : le mot, puis le nom
            out[s.id] = kept._replace(value=s.value)
    return [w._replace(way=1) if not w.way and w.id in HAPPENS else w for w in out.values()]


# ══════════════════════════════════════════════════════════════════════
# La raison
# ══════════════════════════════════════════════════════════════════════

def _line(cid: str) -> List[str]:
    """Une chose, puis ce dont elle est un cas, du plus précis au plus
    large."""
    out = [cid]
    for c in out:
        out += [k for k in KIN.get(c, ()) if k not in out]
    return out


def between(cause: str, effect: str) -> Optional[Link]:
    """Le lien le plus précis qui mène de l'une à l'autre."""
    for c in _line(cause):
        for e in _line(effect):
            found = next((x for x in LINKS if x.cause == c and x.effect == e), None)
            if found and c != e:
                return found
    return None


def _direct(cause: Way, effect: Way) -> Optional[Reason]:
    """Le lien de l'une à l'autre, dans le sens que dit la question ; un sens
    non dit se déduit de l'autre, ou de la façon dont la raison est écrite."""
    link = between(cause.id, effect.id)
    if link is None:
        return None
    way = cause.way or effect.way * link.sign or link.way
    return Reason(link, cause.id, effect.id, way)


def _fits(r: Reason, effect: Way) -> bool:
    """L'habitude est-elle celle que suppose la question ?"""
    return not effect.way or r.then == effect.way


def _through(cause: Way, effect: Way) -> Tuple[Reason, ...]:
    """Deux liens qui se suivent : le chômage fait baisser les taux, et des
    taux plus bas font monter l'or. Seulement dans le sens que dit la
    question : une suite de raisons qui la contredit ne prouve rien."""
    for mid in ("taux", "dollar", "inflation", "peur", "croissance", "petrole", "bitcoin", "euro", "cereales", "matieres"):
        if mid in _line(cause.id) or mid in _line(effect.id):
            continue
        one, two = between(cause.id, mid), between(mid, effect.id)
        if one is None or two is None:
            continue
        way = cause.way or effect.way * one.sign * two.sign or 1
        if not effect.way or way * one.sign * two.sign == effect.way:
            return Reason(one, cause.id, mid, way), Reason(two, mid, effect.id, way * one.sign)
    return ()


def _shared(a: Way, b: Way) -> Tuple[Reason, ...]:
    """Une même cause qui fait bouger les deux comme le dit la question (« Que
    fait l'or quand la bourse chute ? » ne dit que le sens de l'une). Chacune
    par un lien écrit pour elle : ce qui vaut pour toutes les matières
    premières n'explique pas que le cacao suive le bitcoin."""
    if not (a.way or b.way):
        return ()
    for cause in dict.fromkeys(("peur", *(x.cause for x in LINKS))):           # ce qui fait vendre l'un et acheter l'autre le même jour
        if cause in _line(a.id) or cause in _line(b.id):
            continue
        one, two = between(cause, a.id), between(cause, b.id)
        if one and two and one.effect == a.id and two.effect == b.id and (not (a.way and b.way) or one.sign * a.way == two.sign * b.way):
            way = one.sign * a.way or two.sign * b.way
            return Reason(one, cause, a.id, way), Reason(two, cause, b.id, way)
    return ()


def _pair(a: Way, b: Way, both: bool) -> Tuple[str, Tuple[Reason, ...]]:
    """Ce qui relie deux choses : `b` est la cause que suppose la question, et
    `a` son effet (« pourquoi [a] quand [b] ») ; `both` : elle ne dit pas
    laquelle agit, les deux sens comptent."""
    straight, back = _direct(b, a), _direct(a, b)
    if straight and _fits(straight, a):
        more = (back,) if both and back and _fits(back, b) else ()
        return "lien", (straight, *more)
    if back and a.id in HAPPENS and not (b.way or both):
        back = None                                    # « Pourquoi les banques centrales achètent de l'or ? » : pas ce que l'or en fait
    if back and _fits(back, b):                        # « Pourquoi le dollar monte quand l'or baisse ? » : c'est lui qui agit
        return "lien", (back,)
    shared = _shared(a, b)
    if shared:
        return ("commune", shared) if not straight else ("contraire", (straight, *shared))
    if straight or back:
        return "contraire", tuple(r for r in (straight or back,) if r)
    chain = _through(b, a) or _through(a, b)
    return ("etape", chain) if chain else ("rien", ())


def _roles(found: Sequence[Way], text: str) -> List[Tuple[Way, Way]]:
    """Les couples (effet, cause) que la question met en rapport, celui qu'elle
    demande d'abord : « … fait monter l'or » dit l'effet ; sinon, c'est ce
    qu'elle nomme en premier (« Pourquoi l'or monte quand… »), sauf si elle
    part de la cause (« L'effet des taux sur l'or », « Si les taux montent,
    que fait l'or ? »)."""
    caused = [w for w in found if w.caused]
    if caused:
        return [(caused[0], w) for w in found if w is not caused[0]]
    turned = bool(EFFECT.search(text)) and not re.search(r"\bpourquoi\b|\bwhy\b", text) or bool(re.match(r"(?:si|quand|lorsque|when|if)\b", text))
    first = list(found)
    pairs = [(first[0], w) for w in first[1:]] + [(a, b) for i, a in enumerate(first[1:], 1) for b in first[i + 1:]]
    return [(b, a) for a, b in pairs] if turned else pairs


def answer(question: str, values: Sequence[Value] = ()) -> Optional[Answer]:
    """Ce que le bot sait répondre à cette question, ou None : elle ne demande
    aucune raison, elle parle du bot, ou rien de ce qu'elle nomme ne se
    relie."""
    text = _flat(question)
    if BOT.search(text) or OWN.search(text):
        return None
    found = ways(question, values)
    why, effect = bool(WHY.search(text)), bool(EFFECT.search(text) or HAPPEN.search(text) and WHEN.search(text))
    if not found:
        return None
    if len(found) == 1:
        return _alone(found[0], why, effect, text, _spots(text, values)[0].start)
    effect = effect or bool(BETWEEN.search(text))
    if not (why or effect or (WHEN.search(text) and sum(1 for w in found if w.way) > 1)):
        return None
    reasons: List[Reason] = []
    kind = "rien"
    for a, b in _roles(found, text):
        told, got = _pair(a, b, both=effect and not why)
        if not got or (reasons and told in ("contraire", "etape")):
            continue
        kind = kind if reasons else told
        reasons += [r for r in got if r not in reasons]
        if len(reasons) >= PAIRS:
            break
    if not reasons and not all(w.way for w in found[:2]):
        return None                                    # « Pourquoi investir dans l'or et les actions ? » : rien à relier
    return Answer(kind, tuple(found), tuple(reasons))


def causes_of(cid: str) -> List[Link]:
    """Ce qui fait bouger une chose : ses propres causes d'abord, puis celles
    de ce dont elle est un cas."""
    out: Dict[str, Link] = {}
    for e in _line(cid):
        for x in LINKS:
            if x.effect == e and x.cause != cid:
                out.setdefault(x.cause, x)
    return list(out.values())


DRIVES = re.compile(r"\bqu est ce qui|\bde quoi depend|\bwhat (?:makes|drives|moves|causes|pushes|determines|influences|affects)|\bwhat does\b.* depend")
INFLUENCED = re.compile(r"\b(?:influen\w+|affect\w*|determin\w+)")       # « quels facteurs influencent l'or ? » ; « comment les taux influencent… » : l'inverse


def _alone(w: Way, why: bool, effect: bool, text: str, at: int) -> Optional[Answer]:
    """La question ne nomme qu'une chose, à la place `at` : ce qui la fait
    bouger (« Pourquoi l'or monte ? »), ou ce qu'elle change (« L'effet d'une
    hausse des taux ? »)."""
    causes = causes_of(w.id)
    effects = [x for x in LINKS if x.cause == w.id]
    said = INFLUENCED.search(text)
    drives = bool(DRIVES.search(text) or said and said.start() < at)
    asks_effects = effect and not re.search(r"\b(?:sur|on) (?:le |la |les |l |the )?(?:cours|prix|price)\b", text) and not why and not drives
    if asks_effects and effects:
        return Answer("effets", (w,), tuple(Reason(x, x.cause, x.effect, w.way or 1) for x in effects[:MOST]))
    pushes = next((way for start, end, where, way in _moves(text) if where == "after" and _MAKES.match(text[start:end])), 0)
    if pushes and why and not w.caused:                # « Pourquoi les achats des banques centrales font monter le prix ? »
        told = tuple(Reason(x, x.cause, x.effect, w.way or 1) for x in effects if (w.way or 1) * x.sign == pushes)[:MOST]
        return Answer("lien" if len(told) == 1 else "effets", (w,), told) if told else None
    if (why and w.way or drives) and causes:
        if w.value and w.value.section == "stocks":    # une entreprise : ses propres nouvelles d'abord
            causes.sort(key=lambda x: x.cause not in ("benefices", "rachats"))
        told = tuple(Reason(x, x.cause, w.id, (w.way or 1) * x.sign) for x in causes)
        return Answer("causes", (w,), tuple(r for r in told if r.way > 0 or r.cause not in ONCE)[:MOST])
    return None


# ══════════════════════════════════════════════════════════════════════
# Une source dit-elle la même chose ?
# ══════════════════════════════════════════════════════════════════════

# Ce qui met deux choses en rapport, même sans dire dans quel sens.
LINKED = re.compile(r"\b(?:depend\w*|influenc\w*|affect\w*|impact\w*|effets?|effects?|correl\w*|lien|liee?s?|link(?:s|ed)?|relation\w*|sensib\w*|sensitiv\w*|refuges?|"
                    r"havens?|couvertures?|hedg\w*|proteg\w*|protects?|driv\w*|determin\w*|caus\w*|reagi\w*|react\w*|respon[ds]\w*|parce que|because|due to|en raison)\b")


def _both(text: str, cause: str, effect: str) -> List[Tuple[int, bool]]:
    """Chaque phrase d'un texte qui nomme la cause et l'effet : vont-ils dans
    le même sens (1), en sens contraire (−1), ou ne le dit-elle pas (0) ; les
    met-elle en rapport ?"""
    def case(cid: str, of: str) -> bool:
        return cid in _line(of) or of in _line(cid)
    out = []
    for sentence in (s for line in text.split("\n") for s in sentences(line)):        # un titre n'est pas le début de la phrase qui le suit
        found = ways(sentence)
        causes = [w for w in found if case(w.id, cause)]
        effects = [w for w in found if case(w.id, effect) and w not in causes]
        if causes and effects:
            way = causes[0].way * effects[0].way
            out.append((way, bool(way or LINKED.search(plain(sentence)))))
    return out


def said_in(r: Reason, text: str) -> Optional[int]:
    """Ce qu'un texte dit de cette raison : 1, une de ses phrases dit la même
    chose ; −1, le contraire ; 0, il nomme la cause et l'effet dans une même
    phrase sans dire leur sens ; None : il ne les rapproche pas."""
    same = [way * r.link.sign for way, _linked in _both(text, r.link.cause, r.link.effect)]
    return None if not same else 1 if max(same) > 0 else min(same)


def related(got: Answer, text: str) -> bool:
    """Une phrase de ce texte met-elle en rapport la cause et l'effet d'une de
    ces raisons ? Quand le bot n'en connaît aucune : les deux choses que nomme
    la question. Les nommer ensemble ne suffit pas : « une prévision du prix de
    l'or et des taux » ne dit rien de leur lien."""
    pairs = [(r.link.cause, r.link.effect) for r in got.reasons] or [(got.ways[0].id, got.ways[1].id)]
    return any(linked for pair in pairs for _way, linked in _both(text, *pair))
