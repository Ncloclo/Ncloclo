"""
La raison, écrite (docs/MECANISMES.md) : ce qui répond d'abord, pourquoi, quand
cela ne tient pas, ce que les cours en montrent depuis 2018, ce qui s'est passé
ces six dernières semaines, et où le vérifier. En français et en anglais, sans
IA : chaque phrase vient d'un lien relu (mecanismes_liens.py), d'un cours mesuré
(mecanismes_mesure.py) ou d'une source sûre (mecanismes_preuves.py).

    write   la raison, en morceaux (`Told`) : Rachelle les montre à la suite, une
            réponse approfondie s'ouvre dessus

Une raison que les cours ne montrent pas est dite « en théorie » : elle reste
vraie, mais d'autres la couvrent.
"""

from __future__ import annotations

from typing import Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from . import mecanismes_mesure as measure
from .mecanismes import Answer, Reason, Way
from .mecanismes_mesure import Lately, Together
from .mecanismes_mots import APART, CONCEPTS, MEASURED, moves
from .mecanismes_preuves import PROOFS, Proof
from .texte import en, fr, jour

Texts = Dict[str, str]

SAID: Dict[str, Texts] = {
    "fr": {
        "and": " et ", "usual": "En général, quand {cause}, {effect}.", "theory": "En théorie, quand {cause}, {effect}.",
        "steps": "En général, quand {cause}, {effect}, en deux temps.",
        "opposite": "D'habitude, c'est l'inverse : quand {cause}, {effect}.",
        "won": "Si ce n'est pas ce que vous voyez, c'est qu'une autre cause l'emporte.",
        "shared": "L'un ne fait pas bouger l'autre : une même cause agit sur les deux. Quand {cause}, {effects}.",
        "shared_too": "Une même cause peut pourtant les faire bouger comme vous le dites. Quand {cause}, {effects} :",
        "unknown": "Je ne connais aucune raison qui relie {a} et {b}.",
        "causes": "Quand {effect}, c'est le plus souvent pour l'une de ces raisons :", "moves": "Ce qui fait bouger {name}, d'habitude :",
        "effects": "Quand {cause}, d'habitude :", "other_way": " Ici, c'est la même raison, dans l'autre sens.",
        "both_ways": "Chaque raison joue dans les deux sens.",
        "unless": "**Quand cela ne tient pas.** {but}",
        "case": "**{name}** : ce qui vaut pour {many} vaut en général pour {it}, avec plus ou moins de force.",
        "stocks": "cette action", "indices": "cet indice", "crypto": "cette crypto", "forex": "cette monnaie", "commodities": "cette matière première",
        "bonds": "ces obligations",
        "prices": "**Ce que disent les cours.** D'une semaine à l'autre, {a} et {b} {how} (corrélation : {rows} ; 0 : aucun lien, 1 ou −1 : un lien "
                  "parfait).{then}",
        "row": "{r} en {span}", "row_now": "{r} depuis {span}",
        "with": "vont nettement dans le même sens", "against": "vont nettement en sens contraire",
        "with_weak": "vont plutôt dans le même sens, sans régularité", "against_weak": "vont plutôt en sens contraire, sans régularité",
        "loose": "n'ont presque aucun lien", "reverse_with": "vont plutôt dans le même sens, au contraire de cette raison",
        "reverse_against": "vont plutôt en sens contraire, à l'inverse de cette raison",
        "hidden": " La raison est connue, mais d'autres causes la couvrent.", "beaten": " Sur ces années, d'autres causes l'ont emporté.",
        "chance": " S'ils ont bougé ensemble, c'est le plus souvent un hasard, ou chacun pour ses propres raisons.",
        "strange": " Ce lien-là, je ne me l'explique pas : ne vous y fiez pas.",
        "seen_net": "Les cours le montrent nettement depuis 2018.", "seen_faible": "Les cours le montrent un peu, sans régularité.",
        "seen_non": "Les cours ne le montrent presque pas d'une semaine à l'autre.", "seen_inverse": "Les cours montrent plutôt le contraire depuis 2018.",
        "lately": "**Ces six dernières semaines** (au {day}) : {moves}.", "still": "{name} presque inchangé", "points": "{x} point",
        "plays": " Cette raison joue donc en ce moment.", "silent": " Cette raison ne joue donc pas en ce moment : autre chose l'emporte.",
        "flat": " C'est trop peu de mouvement pour dire si cette raison joue.",
        "own": "**Ces six dernières semaines** (au {day}) : {move}.{wrong}", "wrong": " Sur cette durée, c'est donc plutôt l'inverse.",
        "for": " Dans le sens d'une hausse : {them}.", "against_it": " Dans le sens d'une baisse : {them}.",
        "enough": " Cela ne prouve pas que ces causes l'expliquent.",
        "close": "Une habitude n'est pas une prévision : plusieurs causes jouent toujours à la fois.",
        "check_one": "Où le vérifier : « {said} » ({page}, traduit de l'anglais).", "check": "Où le vérifier : {pages}.",
        "check_none": "Aucune page sûre ne le dit assez clairement pour être citée : c'est un raisonnement connu, pas un fait vérifié.",
        "check_some": " Sans source assez claire : {them}."},
    "en": {
        "and": " and ", "usual": "As a rule, when {cause}, {effect}.", "theory": "In theory, when {cause}, {effect}.",
        "steps": "As a rule, when {cause}, {effect}, in two steps.",
        "opposite": "Usually it is the other way round: when {cause}, {effect}.",
        "won": "If that is not what you see, another cause is winning.",
        "shared": "One does not move the other: the same cause acts on both. When {cause}, {effects}.",
        "shared_too": "The same cause can still move them the way you say. When {cause}, {effects}:",
        "unknown": "I know of no reason that links {a} and {b}.",
        "causes": "When {effect}, it is most often for one of these reasons:", "moves": "What usually moves {name}:",
        "effects": "When {cause}, as a rule:", "other_way": " Here the reason is the same, the other way round.",
        "both_ways": "Each reason works both ways.",
        "unless": "**When this does not hold.** {but}",
        "case": "**{name}**: what holds for {many} generally holds for {it}, more or less strongly.",
        "stocks": "this stock", "indices": "this index", "crypto": "this crypto", "forex": "this currency", "commodities": "this commodity",
        "bonds": "these bonds",
        "prices": "**What prices say.** From one week to the next, {a} and {b} {how} (correlation: {rows}; 0: no link, 1 or −1: a perfect link).{then}",
        "row": "{r} in {span}", "row_now": "{r} since {span}",
        "with": "clearly move the same way", "against": "clearly move in opposite directions",
        "with_weak": "tend to move the same way, not regularly", "against_weak": "tend to move in opposite directions, not regularly",
        "loose": "have almost no link", "reverse_with": "tend to move the same way, against this reason",
        "reverse_against": "tend to move in opposite directions, against this reason",
        "hidden": " The reason is well known, but other causes cover it.", "beaten": " Over those years, other causes won.",
        "chance": " If they moved together, it was most often by chance, or each for its own reasons.",
        "strange": " I cannot explain that link: do not rely on it.",
        "seen_net": "Prices have shown it clearly since 2018.", "seen_faible": "Prices show it a little, not regularly.",
        "seen_non": "Prices hardly show it from one week to the next.", "seen_inverse": "Prices have rather shown the opposite since 2018.",
        "lately": "**Over the last six weeks** (to {day}): {moves}.", "still": "{name} almost unchanged", "points": "{x} point",
        "plays": " So this reason is at work right now.", "silent": " So this reason is not at work right now: something else is winning.",
        "flat": " That is too little movement to tell whether this reason is at work.",
        "own": "**Over the last six weeks** (to {day}): {move}.{wrong}", "wrong": " So over that time it is rather the opposite.",
        "for": " Pointing up: {them}.", "against_it": " Pointing down: {them}.",
        "enough": " This does not prove that these causes explain it.",
        "close": "A habit is not a forecast: several causes are always at work at once.",
        "check_one": "Where to check it: “{said}” ({page}).", "check": "Where to check it: {pages}.",
        "check_none": "No reliable page says it clearly enough to be quoted: it is a well-known line of reasoning, not a checked fact.",
        "check_some": " With no source clear enough: {them}."},
}


class Told(NamedTuple):
    """Une raison, écrite : ce qui répond (`lead`), ce qui l'explique, ce que
    les cours en disent, ce qui le nuance, et où la vérifier (`check`, d'après
    `proofs`). `known` : une raison relie bien ce que nomme la question ;
    `seen` : ce que les cours en montrent (mecanismes_mesure.Together.seen ;
    "" : rien ne la mesure)."""
    lead: str
    body: Tuple[str, ...]
    prices: Tuple[str, ...]
    close: str
    check: str
    proofs: Tuple[Proof, ...]
    known: bool
    seen: str = ""

    def text(self, check: bool = True) -> str:
        """La réponse entière, en paragraphes ; `check` : avec où la
        vérifier."""
        return "\n".join([f"**{self.lead}**", *self.body, *self.prices, *(x for x in (self.close, self.check if check else "") if x)])


class _Pen:
    """Une langue, et ce que nomme la question."""

    def __init__(self, got: Answer, lang: str):
        self.fr = lang == "fr"
        self.k, self.say = (0, SAID["fr"]) if self.fr else (1, SAID["en"])
        self.got, self.values = got, {w.id: w.value for w in got.ways if w.value}
        self.measured: Dict[Tuple[str, str], Optional[Together]] = {}

    def moves(self, cid: str, way: int) -> str:
        """« les taux d'intérêt baissent », « Nvidia monte »."""
        v = self.values.get(cid)
        return (moves(v.within, v.many, way) if v else CONCEPTS[cid].moves(way))[self.k]

    def name(self, cid: str) -> str:
        v = self.values.get(cid)
        return (v.within if v else CONCEPTS[cid].name)[self.k]

    def number(self, x: float, spec: str) -> str:
        return fr(x, spec) if self.fr else en(x, spec)

    def measured_name(self, cid: str) -> str:
        """Ce que mesure le cours : la valeur nommée, sinon celle qui parle pour
        toutes."""
        v = self.values.get(cid)
        if v and measure.code_of(cid, v)[0] == v.series:
            return v.within[self.k]
        return MEASURED[cid][self.k]

    def together(self, r: Reason) -> Optional[Together]:
        key = (r.cause, r.effect)
        if (r.link.cause, r.link.effect) in APART:
            return None
        if key not in self.measured:
            self.measured[key] = measure.together(r.cause, r.effect, r.link.sign, self.values.get(r.cause), self.values.get(r.effect))
        return self.measured[key]

    def lately(self, cid: str) -> Optional[Lately]:
        return measure.lately(cid, self.values.get(cid))

    # ---------- Une raison ----------

    def seen(self, r: Reason) -> str:
        got = self.together(r)
        return got.seen if got else ""

    def rule(self, r: Reason) -> str:
        """« En général, quand…, … » ; « En théorie » si trop peu de cas, ou les
        cours eux-mêmes, ne le montrent pas."""
        shaky = not r.link.sure or self.seen(r) in ("non", "inverse")
        return self.say["theory" if shaky else "usual"].format(cause=self.moves(r.cause, r.way), effect=self.moves(r.effect, r.then))

    def why(self, r: Reason) -> str:
        return r.link.why[self.k]

    def turned(self, *reasons: Reason) -> bool:
        """L'une de ces raisons est-elle écrite dans l'autre sens que celui de
        la question ?"""
        return any(r.way != r.link.way for r in reasons)

    def unless(self, r: Reason) -> str:
        return self.say["unless"].format(but=r.link.but[self.k])

    def case(self) -> List[str]:
        """La valeur nommée, quand la raison vaut pour toutes ses pareilles."""
        out = []
        for w in self.got.ways:
            if w.value and any(w.id in (r.cause, r.effect) for r in self.got.reasons):
                out.append(self.say["case"].format(name=w.value.name[self.k], many=CONCEPTS[w.id].name[self.k], it=self.say[w.value.section]))
        return out

    # ---------- Les cours ----------

    def rows(self, got: Together) -> str:
        return ", ".join(self.say["row" if b else "row_now"].format(r=self.number(r, "+.2f"), span=f"{a}-{b}" if b else a) for a, b, r, _n in got.rows)

    def prices(self, r: Reason) -> str:
        """Ce que les cours disent d'une raison ("" : rien ne la mesure)."""
        got = self.together(r)
        if got is None:
            return ""
        side = "with" if r.link.sign > 0 else "against"
        how = {"net": side, "faible": side + "_weak", "non": "loose",
               "inverse": "reverse_against" if r.link.sign > 0 else "reverse_with"}[got.seen]
        then = {"non": self.say["hidden"], "inverse": self.say["beaten"]}.get(got.seen, "")
        return self.say["prices"].format(a=self.measured_name(r.cause), b=self.measured_name(r.effect), how=self.say[how], rows=self.rows(got), then=then)

    def moved(self, cid: str, got: Lately) -> str:
        """« l'or +2,6 % », « les taux américains à dix ans +0,12 point »."""
        name = self.measured_name(cid)
        if got.points:
            return f"{name} {self.say['points'].format(x=self.number(got.change, '+.2f'))}"
        return f"{name} {self.number(got.change * 100, '+.1f')}{' ' if self.fr else ''}%"

    def now(self, reasons: Sequence[Reason]) -> str:
        """Ce que la cause et l'effet ont fait ces six dernières semaines, et si
        cette raison y joue."""
        if any((r.link.cause, r.link.effect) in APART for r in reasons):
            return ""
        ids = list(dict.fromkeys(cid for r in reasons for cid in (r.cause, r.effect)))
        got = {cid: x for cid in ids for x in [self.lately(cid)] if x}
        if len(got) < 2:
            return ""
        day = jour(min(x.day for x in got.values()))
        verdict = ""
        if len(reasons) == 1:
            a, b = got[reasons[0].cause].way, got[reasons[0].effect].way
            verdict = self.say["flat" if not (a and b) else "plays" if a * reasons[0].link.sign == b else "silent"]
        return self.say["lately"].format(day=day, moves=", ".join(self.moved(cid, x) for cid, x in got.items())) + verdict


# ══════════════════════════════════════════════════════════════════════
# Une réponse par sorte de question
# ══════════════════════════════════════════════════════════════════════

Parts = Tuple[str, List[str], List[str]]               # ce qui répond, ce qui l'explique, ce que disent les cours


def _link(p: _Pen) -> Parts:
    """La raison qui relie ce que nomme la question, ou les deux quand elle
    demande un lien entre les deux."""
    first, *more = p.got.reasons
    body = [p.why(first) + (p.say["other_way"] if p.turned(first) else ""), p.unless(first)]
    for r in more:
        body += [f"**{p.rule(r)}** {p.why(r)}" + (p.say["other_way"] if p.turned(r) else ""), p.unless(r)]
    return p.rule(first), body + p.case(), [p.prices(first), p.now([first])]


def _opposite(p: _Pen) -> Parts:
    """La question suppose le contraire de l'habitude."""
    first, *shared = p.got.reasons
    lead = p.say["opposite"].format(cause=p.moves(first.cause, first.way), effect=p.moves(first.effect, first.then))
    body = [p.why(first), f"{p.say['won']} {first.link.but[p.k]}"]
    if shared:
        body.append(p.say["shared_too"].format(cause=p.moves(shared[0].cause, shared[0].way),
                                               effects=p.say["and"].join(p.moves(r.effect, r.then) for r in shared)))
        body += [f"- {p.why(r)}" for r in shared]
        body += [p.say["both_ways"]] if p.turned(*shared) else []
    return lead, body + p.case(), [p.prices(first), p.now([first])]


def _shared(p: _Pen) -> Parts:
    """Une même cause fait bouger les deux."""
    rs = p.got.reasons
    lead = p.say["shared"].format(cause=p.moves(rs[0].cause, rs[0].way), effects=p.say["and"].join(p.moves(r.effect, r.then) for r in rs))
    body = [_bullet(p, r, _capital(p.moves(r.effect, r.then))) for r in rs]
    return lead, [*body, *([p.say["both_ways"]] if p.turned(*rs) else []), *p.case()], [p.now(rs)]


def _steps(p: _Pen) -> Parts:
    """Une cause agit par une autre."""
    one, two = p.got.reasons
    lead = p.say["steps"].format(cause=p.moves(one.cause, one.way), effect=p.moves(two.effect, two.then))
    body = [f"- {n}. **{p.rule(r)}** {p.why(r)}" for n, r in enumerate((one, two), 1)]
    body += [p.say["both_ways"]] if p.turned(one, two) else []
    return lead, [*body, p.unless(two), *p.case()], [p.now([one, two])]


def _causes(p: _Pen) -> Parts:
    """Ce qui fait bouger une chose, puis ce que ces causes ont fait ces six
    dernières semaines."""
    w, rs = p.got.ways[0], p.got.reasons
    lead = p.say["causes"].format(effect=p.moves(w.id, w.way)) if w.way else p.say["moves"].format(name=p.name(w.id))
    body = [_bullet(p, r, _capital(p.moves(r.cause, r.way) if w.way else p.name(r.cause))) for r in rs]
    body += [p.say["both_ways"]] if w.way and p.turned(*rs) else []
    return lead, body + p.case(), [_pushes(p, w)]


def _effects(p: _Pen) -> Parts:
    """Ce qu'une chose change aux autres."""
    rs = p.got.reasons
    body = [_bullet(p, r, _capital(p.moves(r.effect, r.then))) for r in rs]
    body += [p.say["both_ways"]] if p.turned(*rs) else []
    return p.say["effects"].format(cause=p.moves(rs[0].cause, rs[0].way)), body + p.case(), []


def _nothing(p: _Pen) -> Parts:
    """Aucune raison connue : le dire, et ce qu'en montrent les cours."""
    a, b = p.got.ways[:2]
    got = measure.together(a.id, b.id, 1, a.value, b.value)
    if got is None:
        prices = ""
    else:
        linked = got.seen in ("net", "faible", "inverse")
        how = p.say["loose"] if not linked else p.say["against_weak" if got.seen == "inverse" else "with" if got.seen == "net" else "with_weak"]
        prices = p.say["prices"].format(a=p.measured_name(a.id), b=p.measured_name(b.id), how=how, rows=p.rows(got),
                                        then=p.say["strange" if linked else "chance"])
    return p.say["unknown"].format(a=p.name(a.id), b=p.name(b.id)), [], [prices]


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _bullet(p: _Pen, r: Reason, title: str) -> str:
    """Une raison parmi d'autres, et si les cours la montrent."""
    seen = p.seen(r)
    return f"- **{title}.** {r.link.why[p.k]}" + (f" {p.say['seen_' + seen]}" if seen else "")


def _pushes(p: _Pen, w: Way) -> str:
    """Ce que la chose a fait ces six dernières semaines, et ses causes, selon
    le sens où elles poussent."""
    own = p.lately(w.id)
    if own is None:
        return ""
    sides: Dict[int, List[str]] = {1: [], -1: []}
    for r in p.got.reasons:
        got = p.lately(r.cause) if (r.link.cause, r.link.effect) not in APART else None
        if got and got.way:
            sides[got.way * r.link.sign].append(p.moved(r.cause, got))
    text = p.say["own"].format(day=jour(own.day), move=p.moved(w.id, own), wrong=p.say["wrong"] if w.way and own.way == -w.way else "")
    text += p.say["for"].format(them=", ".join(sides[1])) if sides[1] else ""
    text += p.say["against_it"].format(them=", ".join(sides[-1])) if sides[-1] else ""
    return text + (p.say["enough"] if sides[1] or sides[-1] else "")


def _check(p: _Pen, proofs: Sequence[Proof]) -> str:
    """Où vérifier ce que dit la réponse : d'une seule raison, la phrase même
    d'une source sûre ; de plusieurs, leurs pages. Ce qui n'en a pas est dit."""
    rs = p.got.reasons
    pages = [f"[{x.title}]({x.url})" for x in dict.fromkeys(proofs)]
    if not pages:
        return p.say["check_none"] if rs else ""
    if len(rs) == 1:
        return p.say["check_one"].format(said=proofs[0].said[p.k], page=pages[0])
    bare = [p.name(r.cause) if p.got.kind != "effets" else p.name(r.effect) for r in rs if (r.link.cause, r.link.effect) not in PROOFS]
    return p.say["check"].format(pages=", ".join(dict.fromkeys(pages))) + (p.say["check_some"].format(them=", ".join(bare)) if bare else "")


_WRITE: Dict[str, Callable[[_Pen], Parts]] = {"lien": _link, "contraire": _opposite, "commune": _shared, "etape": _steps, "causes": _causes,
                                               "effets": _effects, "rien": _nothing}


def write(got: Answer, lang: str = "fr") -> Told:
    """La raison que le bot connaît, écrite dans la langue des réponses."""
    p = _Pen(got, lang)
    lead, body, prices = _WRITE[got.kind](p)
    proofs = tuple(PROOFS[k] for k in dict.fromkeys((r.link.cause, r.link.effect) for r in got.reasons) if k in PROOFS)
    seen = p.seen(got.reasons[0]) if got.kind in ("lien", "contraire") else ""
    return Told(lead, tuple(body), tuple(x for x in prices if x), p.say["close"] if got.reasons else "", _check(p, proofs), proofs,
                bool(got.reasons), seen)

