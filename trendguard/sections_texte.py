"""
Vos sections en phrases : ce que répondent Rachelle (en français et en
anglais) et la commande `sections`, tiré de la page « Sections »
(sections_vue.view ; docs/SECTIONS.md).

Une question nomme des nombres (« 5 cryptos, 2 devises et 1 indice »), des
marchés (« BTC, l'or et Apple »), des sections (« minimum pour les devises »),
un montant (« avec 200 USDT ») ou rien : `answer` choisit la réponse. Les deux
langues partagent le même calcul ; seules les phrases (`SAID`) changent.
"""

from __future__ import annotations

import math
import re
import unicodedata
from typing import Any, Dict, List, NamedTuple, Sequence, Tuple

from . import acces, analyste
from . import capital_minimum as cm
from .texte import en, fr, jour

# Comment on nomme une section dans une question ou une commande (sans accent).
WORDS: Dict[str, str] = {
    "crypto": r"cryptos?|cryptomonnaies?|crypto monnaies?|crypto actifs?|coins?",
    "forex": r"devises?|monnaies?|forex|currency|currencies",
    "commodities": r"matieres? premieres?|matieres|commodity|commodities",
    "indices": r"indices?|indexes|index",
    "stocks": r"actions?|stocks?|shares?",
    "bonds": r"obligations?|bonds?"}
NUMBERS = {w: n for n, words in enumerate((
    "zero aucun aucune no", "un une one", "deux two", "trois three", "quatre four", "cinq five", "six", "sept seven",
    "huit eight", "neuf nine", "dix ten"), start=0) for w in words.split()}
# Autres façons de dire un marché que son nom ; les matières premières ont les
# leurs (analyste.ALIASES), les cryptos aussi (panel/rachelle_commun.py).
SPOKEN: Dict[str, Tuple[str, ...]] = {
    "eurusd": ("euro",), "gbpusd": ("livre", "livre sterling", "pound"), "usdjpy": ("yen",),
    "usdchf": ("franc suisse", "swiss franc"), "audusd": ("dollar australien", "australian dollar"),
    "usdcad": ("dollar canadien", "canadian dollar"), "nzdusd": ("dollar neo zelandais", "new zealand dollar"),
    "sp500": ("sp500", "sp 500"), "nasdaq100": ("nasdaq",), "cac40": ("cac",), "googl": ("google",),
    "mstr": ("microstrategy",)}
COMMON = frozenset({"strategy"})                      # une société dont le nom est aussi un mot courant
# Une somme demandée (« combien faut-il », « capital minimum ») ; pas une durée
# ni un compte (« combien faut-il de jours »).
_NOT_COUNTED = (r"(?! (?:de |d )?(?:temps|jours?|heures?|semaines?|mois|annees?|ans|trades?|cycles?|positions?|days?|time"
                r"|weeks?|months?))")
SUM = re.compile("|".join((
    r"\bcombien (?:d argent |de capital |d usdt )?(?:me |nous |te |vous )?faut il\b" + _NOT_COUNTED,
    r"\bcombien (?:d argent |de capital )?il (?:me |nous |te |vous )?faut\b" + _NOT_COUNTED,
    r"\bil (?:me |nous )?faut combien\b" + _NOT_COUNTED,
    r"\bcombien (?:dois je|faut il) (?:mettre|investir|deposer|avoir)\b",
    r"\b(?:sommes?|capital|montants?|mise|budget|depot|investissement) (?:minimum|minimale?|necessaire|requise?|de depart)\b",
    r"\bminimum (?:de capital|a investir|pour|capital|amount|sum|investment|deposit)\b",
    r"\bquel(?:le)? (?:budget|somme|capital) (?:pour|faut)\b", r"\bassez d argent\b",
    r"\bhow much (?:money |capital )?(?:(?:do|would|should) (?:i|we) (?:need|have)|(?:is |are )?(?:needed|required)|to)\b",
    r"\bcapital (?:needed|required)\b", r"\bstarting capital\b", r"\benough (?:money|capital)\b")))
WITH = re.compile(r"\b(?:avec|with)\b.*\b(?:acheter|trader|investir|prendre|suivre|marches|buy|trade|invest|afford|markets)\b"
                  r"|\bsuffi(?:t|sent|sant|sante|raient|rait)\b|\benough\b")
TRIAL = re.compile(r"\b(?:portefeuille|essai|resultats?|rapporte|gagne|perdu|performances?|portfolio|trial|results?|returns?"
                   r"|earned|made|lost)\b")

SAID: Dict[str, Dict[str, Any]] = {
    "fr": {
        "sections": acces.SECTION_NAME,
        "one": {"crypto": ("crypto", "cryptos"), "forex": ("devise", "devises"),
                "commodities": ("matière première", "matières premières"), "indices": ("indice", "indices"),
                "stocks": ("action", "actions"), "bonds": ("obligation", "obligations")},
        "and": " et ", "semi": " ; ", "why": cm.WHY,
        "where": {"binance": "Binance ({s})", "fonds": "fonds {s}, coté à New York", "lot": "change {s}, 0,01 lot",
                  "unité": "titre {s}, coté à New York", "": "aucun accès connu"},
        "both": "{usdt} (≈ {own})",
        "ask": "Dites combien de marchés vous voulez dans chaque section : « 5 cryptos, 2 devises et 1 indice ».",
        "total": "Pour {what} : **{total}** au moins aujourd'hui, {days}.",
        "rough": "{rough} pour tenir aussi les jours agités", "calm": "jours agités compris",
        "pockets": "- Une poche égale par section : {n} poches de {pocket}. C'est {limit}, le marché le plus exigeant, "
                   "qui en fixe la taille.",
        "part": "- {section} : {need} pour {count} (le plus exigeant : {limit}).",
        "part1": "- {section} : {need} pour 1 ({limit}).",
        "single": "- C'est {limit}, le marché le plus exigeant, qui fixe la somme.",
        "less": "- Bien moins cher : {n} au lieu de {instead} dans « {section} », et {total} suffisent.",
        "asked": "{section} : {asked} demandés, {count} achetables",
        "short": "- Au-delà, il n'y en a pas assez ({what}).",
        "market": "**{name}** : {need} au moins aujourd'hui, {days}. Où : {where}.",
        "named": "- {name} : {need} à lui seul ; {where}.", "none_of": "- {name} : {why}.",
        "enough": "- Vos {capital} suffisent aujourd'hui.", "missing": "- Il manque {gap} à vos {capital}.",
        "reach": "Avec {capital}, en {n} poches égales de {pocket} :", "reach1": "Avec {capital} :",
        "said": "{said}, soit {usdt}",
        "can": "- {section} : {can} achetables sur {every}.",
        "fewer": "- C'est trop peu pour {n} sections à la fois : il faudrait {total}.",
        "holds": "- Ce montant en tient {k}, en poches de {pocket}. Marchés achetables : {what}.",
        "choose": "- Ce montant en tient {k} au choix, en poches de {pocket}. Marchés achetables : {what}.",
        "only": "- Ce montant n'en tient qu'une. Marchés achetables, selon celle que vous prenez : {what}.",
        "empty": "- Aucun marché de ces sections n'est achetable aujourd'hui.",
        "among": "{section} {can} sur {every}",
        "nothing": "- C'est trop peu pour acheter : une seule section demande {total}.",
        "numbers": "**Somme minimale selon le nombre de marchés** (stops du {day}) :",
        "steps": "- {section} : {steps}.", "step": "{n} : {need}", "every": "les {n}", "to": "{a} à {b}",
        "together": "- Ensemble, une poche égale par section : {steps}.",
        "unread": "**Vos sections** (cryptos, devises, matières premières, indices, actions, obligations) : leurs cours "
                  "ne sont pas encore lus. La première lecture se fait dans le quart d'heure, bot en marche.",
        "head": "**Vos sections** : cryptos, devises, matières premières, indices, actions et obligations, au même "
                "titre, en argent fictif.",
        "six": "- Somme minimale pour les six à la fois, une poche égale chacune : {what} (stops du {day}).",
        "six_n": {1: "{total} avec un marché par section", 2: "{total} avec deux", 3: "{total} avec trois"},
        "alone": "- Une section seule, selon le nombre de marchés : {what}.",
        "range": "{section} de {least} à {most}", "same": "{section} {least}",
        "study": "- Dans l'étude, tout réunir n'a pas rapporté plus que les cryptos seules, mais les baisses ont été "
                 "bien plus petites. Le passé ne garantit rien.",
        "try": "- Choisissez vos sections et vos marchés dans la page Sections, ou demandez-moi « 5 cryptos, 2 devises et "
               "1 indice » ou « que puis-je acheter avec 200 USDT ? ».",
        "note": "Information seulement, aux clôtures du {day} : argent fictif, aucun ordre réel. Les frais fixes d'un "
                "courtier s'ajoutent.",
        "closed": "Aucune section ouverte : pas de portefeuille fictif en cours.",
        "opened": "Portefeuille fictif de {capital} ouvert le {start} ({names}) : première décision à la clôture de "
                  "minuit UTC.",
        "trial": "Portefeuille fictif ouvert le {start} ({names}) : {equity} USDT le {until}, soit {ret} % sur "
                 "{capital}{btc} ; {held} position(s), {trades} trade(s) clos.",
        "btc": " ; BTC conservé : {btc} %",
        "wallet": "- {section} : {equity} USDT ({ret} %), {held} position(s), {trades} trade(s) clos."},
    "en": {
        "sections": {"crypto": "Cryptos", "forex": "Currencies", "commodities": "Commodities", "indices": "Indices",
                     "stocks": "Stocks", "bonds": "Bonds"},
        "one": {"crypto": ("crypto", "cryptos"), "forex": ("currency", "currencies"),
                "commodities": ("commodity", "commodities"), "indices": ("index", "indices"),
                "stocks": ("stock", "stocks"), "bonds": ("bond", "bonds")},
        "and": " and ", "semi": "; ",
        "why": {cm.NO_ACCESS: "no known access for a small amount, followed only", cm.CLOSED: "pair closed at Binance",
                cm.YOUNG: "listed too recently, the rule waits for 250 sessions",
                cm.THIN: "too little traded, the rule requires 5 million dollars a day"},
        "where": {"binance": "Binance ({s})", "fonds": "fund {s}, listed in New York", "lot": "forex {s}, 0.01 lot",
                  "unité": "share {s}, listed in New York", "": "no known access"},
        "both": "{usdt} (≈ {own})",
        "ask": "Say how many markets you want in each section: “5 cryptos, 2 currencies and 1 index”.",
        "total": "For {what}: **{total}** at least today, {days}.",
        "rough": "{rough} to hold on rough days too", "calm": "rough days included",
        "pockets": "- One equal pocket per section: {n} pockets of {pocket}. {limit}, the most demanding market, sets "
                   "their size.",
        "part": "- {section}: {need} for {count} (the most demanding: {limit}).",
        "part1": "- {section}: {need} for 1 ({limit}).",
        "single": "- {limit}, the most demanding market, sets the amount.",
        "less": "- Much cheaper: {n} instead of {instead} in “{section}”, and {total} is enough.",
        "asked": "{section}: {asked} asked, {count} buyable",
        "short": "- Beyond that, there are not enough of them ({what}).",
        "market": "**{name}**: {need} at least today, {days}. Where: {where}.",
        "named": "- {name}: {need} on its own; {where}.", "none_of": "- {name}: {why}.",
        "enough": "- Your {capital} is enough today.", "missing": "- Your {capital} is {gap} short.",
        "reach": "With {capital}, in {n} equal pockets of {pocket}:", "reach1": "With {capital}:",
        "said": "{said}, i.e. {usdt}",
        "can": "- {section}: {can} buyable out of {every}.",
        "fewer": "- This is too little for {n} sections at once: it would take {total}.",
        "holds": "- This amount holds {k} of them, in pockets of {pocket}. Buyable markets: {what}.",
        "choose": "- This amount holds {k} of your choice, in pockets of {pocket}. Buyable markets: {what}.",
        "only": "- This amount holds only one. Buyable markets, depending on the one you take: {what}.",
        "empty": "- No market of these sections is buyable today.",
        "among": "{section} {can} out of {every}",
        "nothing": "- This is too little to buy: a single section needs {total}.",
        "numbers": "**Minimum amount by number of markets** (stops of {day}):",
        "steps": "- {section}: {steps}.", "step": "{n}: {need}", "every": "all {n}", "to": "{a} to {b}",
        "together": "- Together, one equal pocket per section: {steps}.",
        "unread": "**Your sections** (cryptos, currencies, commodities, indices, stocks, bonds): their prices are not "
                  "read yet. The first reading takes place within a quarter of an hour, with the bot running.",
        "head": "**Your sections**: cryptos, currencies, commodities, indices, stocks and bonds, on an equal footing, "
                "with fictitious money.",
        "six": "- Minimum amount for all six at once, one equal pocket each: {what} (stops of {day}).",
        "six_n": {1: "{total} with one market per section", 2: "{total} with two", 3: "{total} with three"},
        "alone": "- One section on its own, by number of markets: {what}.",
        "range": "{section} from {least} to {most}", "same": "{section} {least}",
        "study": "- In the study, bringing everything together did not earn more than cryptos alone, but the drops were "
                 "much smaller. The past guarantees nothing.",
        "try": "- Choose your sections and markets on the Sections page, or ask me “5 cryptos, 2 currencies and 1 index” "
               "or “what can I buy with 200 USDT?”.",
        "note": "Information only, at the closes of {day}: fictitious money, no real order. A broker's fixed fees come "
                "on top.",
        "closed": "No open section: no fictitious portfolio running.",
        "opened": "Fictitious portfolio of {capital} opened on {start} ({names}): first decision at the midnight UTC "
                  "close.",
        "trial": "Fictitious portfolio opened on {start} ({names}): {equity} USDT on {until}, {ret}% on "
                 "{capital}{btc}; {held} position(s), {trades} closed trade(s).",
        "btc": "; BTC held: {btc}%",
        "wallet": "- {section}: {equity} USDT ({ret}%), {held} position(s), {trades} closed trade(s)."}}


class Voice(NamedTuple):
    """La langue d'une réponse, et la monnaie du profil (combien pour un USDT,
    son nom, ses décimales) quand son cours est connu."""
    lang: str = "fr"
    rate: float = 0.0
    label: str = ""
    decimals: int = 0

    def say(self, key: str, **facts: Any) -> str:
        return str(SAID[self.lang][key]).format(**facts)

    def number(self, x: float, spec: str) -> str:
        return fr(x, spec) if self.lang == "fr" else en(x, spec)

    def usdt(self, x: float) -> str:
        """Une somme minimale, arrondie au-dessus : arrondie en dessous, elle
        ne suffirait pas."""
        return self.number(math.ceil(x - 1e-6), ",.0f") + " USDT"

    def held(self, x: float) -> str:
        """Un montant déjà en main (capital, poche), à l'unité la plus proche."""
        return self.number(round(x), ",.0f") + " USDT"

    def both(self, x: float) -> str:
        """Une somme minimale en USDT et dans la monnaie du profil."""
        if not self.rate:
            return self.usdt(x)
        k = 10 ** self.decimals
        own = self.number(math.ceil(x * self.rate * k - 1e-6) / k, f",.{self.decimals}f") + " " + self.label
        return self.say("both", usdt=self.usdt(x), own=own)

    def days(self, calm: float, rough: float) -> str:
        """Ce que demandent aussi les jours agités, s'ils demandent plus."""
        amount = self.usdt(max(calm, rough))
        return self.say("calm") if amount == self.usdt(calm) else self.say("rough", rough=amount)

    def section(self, key: str) -> str:
        return str(SAID[self.lang]["sections"][key])


FRENCH = Voice()


# ---------- Lire une question ----------

def _flat(text: str) -> str:
    """Minuscules, sans accent ni ponctuation : « L'or, 2 matières premières »
    → « l or 2 matieres premieres »."""
    plain = unicodedata.normalize("NFD", (text or "").lower())
    kept = "".join(c for c in plain if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", kept).strip()


def counts_in(text: str) -> Dict[str, int]:
    """Les nombres d'une question : « 5 cryptos, deux devises et un indice » →
    {crypto : 5, forex : 2, indices : 1}."""
    flat, number = _flat(text), r"(\d{1,3}|" + "|".join(sorted(NUMBERS, key=len, reverse=True)) + r")"
    out = {}
    for section, words in WORDS.items():
        found = re.search(rf"\b{number}\s+(?:{words})\b", flat)
        if found:
            out[section] = int(found[1]) if found[1].isdigit() else NUMBERS[found[1]]
    return out


def sections_in(text: str) -> List[str]:
    """Les sections nommées, avec ou sans nombre (« minimum pour les devises »)."""
    return [k for k, _n in acces.SECTIONS if re.search(rf"\b(?:{WORDS[k]})\b", _flat(text))]


def markets_in(text: str, table: Sequence[Dict[str, Any]], cryptos: Sequence[str] = ()) -> List[Dict[str, Any]]:
    """Les marchés du tableau nommés dans une question (« BTC, l'or et
    Apple ») ; `cryptos` : celles que l'assistante y a reconnues."""
    flat = _flat(text)
    said = set(cryptos) | set(analyste.named(flat))
    for r in table:
        names = {_flat(r["name"].split(" (")[0]), *SPOKEN.get(r["code"], ())} - COMMON
        if r["section"] not in (acces.CRYPTO, "commodities") and any(f" {n} " in f" {flat} " for n in names):
            said.add(r["code"])
    return [r for r in table if r["code"] in said]


def asks_sum(text: str) -> bool:
    """La question demande-t-elle une somme (« combien faut-il pour… ») ?"""
    return bool(SUM.search(_flat(text)))


def asks_reach(text: str) -> bool:
    """La question part-elle d'un montant qu'on a (« que puis-je acheter
    avec… », « est-ce que … suffisent ») ?"""
    return bool(WITH.search(_flat(text)))


# ---------- Répondre ----------

def _listed(counts: Dict[str, int], v: Voice) -> str:
    """« 5 cryptos, 2 devises et 1 indice »."""
    words = [f"{n} {SAID[v.lang]['one'][k][n > 1]}" for k, _n in acces.SECTIONS if (n := counts.get(k, 0))]
    return str(SAID[v.lang]["and"]).join([", ".join(words[:-1]), words[-1]] if len(words) > 1 else words)


def minimum_text(table: Sequence[Dict[str, Any]], counts: Dict[str, int], v: Voice = FRENCH) -> str:
    """La somme minimale pour ces nombres de marchés, et d'où elle vient."""
    calm, rough = cm.estimate(table, counts), cm.estimate(table, counts, "rough")
    if not calm["sections"]:
        return v.say("ask")
    lines = [v.say("total", what=_listed({k: x["count"] for k, x in calm["parts"].items()}, v),
                   total=v.both(calm["total"]), days=v.days(calm["total"], rough["total"]))]
    if calm["sections"] > 1:
        lines.append(v.say("pockets", n=calm["sections"], pocket=v.usdt(calm["pocket"]), limit=calm["limit"]))
        lines += [v.say("part" if x["count"] > 1 else "part1", section=v.section(k), need=v.usdt(x["need"]),
                        count=x["count"], limit=x["limit"]) for k, x in calm["parts"].items()]
    else:
        lines.append(v.say("single", limit=calm["limit"]))
    less = cm.cheaper(table, calm)
    if less:
        lines.append(v.say("less", n=less["n"], instead=less["instead"], section=v.section(less["section"]),
                           total=v.usdt(less["total"])))
    short = [v.say("asked", section=v.section(k), asked=x["asked"], count=x["count"])
             for k, x in calm["parts"].items() if x["asked"] > x["count"]]
    return "\n".join(lines + ([v.say("short", what=SAID[v.lang]["semi"].join(short))] if short else []))


def markets_text(picked: Sequence[Dict[str, Any]], v: Voice = FRENCH) -> str:
    """La somme minimale pour ces marchés-là, et où chacun s'achète."""
    place = {r["key"]: str(SAID[v.lang]["where"][r["kind"]]).format(s=r["symbol"]) for r in picked}
    known = [r for r in picked if r["need"] is not None]
    if len(picked) == 1 and known:
        r = known[0]
        return v.say("market", name=r["name"], need=v.both(r["need"]), days=v.days(r["need"], r["rough"]),
                     where=place[r["key"]])
    counts = {k: sum(r["section"] == k for r in known) for k in acces.SECTION_NAME}
    n = cm.estimate(known, counts)["sections"]
    head = minimum_text(known, counts, v).split("\n")[:2 if n > 1 else 1] if known else []
    return "\n".join(head + [
        v.say("named", name=r["name"], need=v.usdt(r["need"]), where=place[r["key"]]) if r["need"] is not None
        else v.say("none_of", name=r["name"], why=SAID[v.lang]["why"].get(r["state"], "")) for r in picked])


def _steps(needs: Sequence[Tuple[int, float]], v: Voice, every: int) -> str:
    """« 1 à 3 : 22 USDT ; 5 : 2 152 USDT ; les 8 : 4 000 USDT » : les nombres
    qui demandent la même somme sont dits ensemble."""
    groups: List[List[Any]] = []
    for n, need in needs:
        amount = v.usdt(need)
        if groups and groups[-1][2] == amount:
            groups[-1][1] = n
        else:
            groups.append([n, n, amount])
    return str(SAID[v.lang]["semi"]).join(v.say(
        "step", n=v.say("to", a=a, b=b) if a != b else v.say("every", n=b) if b == every and b > 1 else b, need=amount)
        for a, b, amount in groups)


def numbers_text(seen: Dict[str, Any], chosen: Sequence[str], v: Voice = FRENCH) -> str:
    """La somme minimale de ces sections selon le nombre de marchés : chacune
    seule, puis toutes ensemble."""
    lines, sizes = [v.say("numbers", day=jour(seen["day"]))], []
    for k in chosen:
        mine = cm.usable(seen["rows"], k)
        if mine:
            sizes.append(len(mine))
            steps = [n for n in cm.STEPS if n < len(mine)] + [len(mine)]
            lines.append(v.say("steps", section=v.section(k), steps=_steps([(n, mine[n - 1]["need"]) for n in steps], v, len(mine))))
    if len(sizes) > 1:
        steps = [n for n in cm.STEPS if n < max(sizes)] + [max(sizes)]
        totals = [(n, cm.estimate(seen["rows"], dict.fromkeys(chosen, n))["total"]) for n in steps]
        lines.append(v.say("together", steps=_steps(totals, v, 0)))
    return "\n".join(lines)


def reach_text(table: Sequence[Dict[str, Any]], capital: float, chosen: Sequence[str], v: Voice = FRENCH,
               said: str = "") -> str:
    """La question inverse : avec ce capital, partagé en poches égales entre
    ces sections, combien de marchés sont achetables. Trop petit pour toutes :
    combien de sections il tient, et lesquelles. `said` : le montant tel que
    la question l'écrit, s'il n'est pas en USDT."""
    amount = v.say("said", said=said, usdt=v.held(capital)) if said else v.held(capital)
    alone = v.say("reach1", capital=amount)
    first = {k: mine[0]["need"] for k in chosen if (mine := cm.usable(table, k))}      # le marché le moins exigeant
    if not first:
        return alone + "\n" + v.say("empty")
    n, needs = len(first), sorted(first.values())
    fits = max((i for i, need in enumerate(needs, 1) if need * i <= capital), default=0)
    if not fits:
        return alone + "\n" + v.say("nothing", total=v.both(needs[0]))
    pocket = capital / fits
    kept = [k for k, need in first.items() if need <= pocket]
    got = cm.reach(table, pocket * len(kept), kept)
    if fits == n:
        head = v.say("reach", capital=amount, n=n, pocket=v.held(pocket)) if n > 1 else alone
        return "\n".join([head] + [v.say("can", section=v.section(k), can=can, every=every) for k, (can, every) in got.items()])
    held = ", ".join(v.say("among", section=v.section(k).lower(), can=can, every=every) for k, (can, every) in got.items())
    return "\n".join([alone, v.say("fewer", n=n, total=v.both(needs[-1] * n)),
                      v.say("only" if fits == 1 else "choose" if len(kept) > fits else "holds", k=fits,
                            pocket=v.held(pocket), what=held)])


def trial_text(trial: Any, v: Voice = FRENCH) -> str:
    """Le portefeuille fictif de vos sections, en une phrase."""
    if not trial:
        return v.say("closed")
    facts = {"capital": v.held(trial["capital"]), "start": jour(trial["start"]),
             "names": ", ".join(v.section(k).lower() for k in trial["sections"])}
    if not trial.get("until"):
        return v.say("opened", **facts)
    btc = "" if trial.get("btc_pct") is None else v.say("btc", btc=v.number(trial["btc_pct"], "+.1f"))
    return v.say("trial", **facts, equity=v.number(trial["equity"], ",.2f"), until=jour(trial["until"]), btc=btc,
                 ret=v.number(trial["return_pct"], "+.2f"), held=len(trial["positions"]), trades=trial["trades"])


def wallet_text(trial: Any, v: Voice = FRENCH) -> str:
    """Le portefeuille fictif, poche par poche."""
    pockets = (trial or {}).get("pockets") or []
    return "\n".join([trial_text(trial, v)] + [
        v.say("wallet", section=v.section(p["section"]), equity=v.number(p["equity"], ",.2f"),
              ret=v.number(p["return_pct"], "+.2f"), held=p["positions"], trades=p["trades"]) for p in pockets])


def summary_text(seen: Dict[str, Any], v: Voice = FRENCH) -> str:
    """L'essentiel de la page « Sections » : somme minimale pour les six, puis
    pour chacune, portefeuille fictif, étude."""
    alone, more = [], SAID[v.lang]["six_n"]
    for section, _name in acces.SECTIONS:
        mine = cm.usable(seen["rows"], section)
        if mine:
            least, most = v.usdt(mine[0]["need"]), v.usdt(mine[-1]["need"])
            alone.append(v.say("range" if least != most else "same", section=v.section(section).lower(), least=least, most=most))
    six = [more[g["n"]].format(total=v.both(g["total"]) if g["n"] == 1 else v.usdt(g["total"]))
           for g in seen["grid"] if g["n"] in more]
    return "\n".join([v.say("head"), v.say("six", what=", ".join(six), day=jour(seen["day"])),
                      v.say("alone", what=SAID[v.lang]["semi"].join(alone)), "- " + trial_text(seen.get("trial"), v),
                      v.say("study"), v.say("try")])


def answer(seen: Dict[str, Any], question: str, v: Voice = FRENCH, cryptos: Sequence[str] = (), capital: float = 0.0,
           said: str = "") -> str:
    """La réponse à une question sur vos sections. `seen` : la page
    (sections_vue.view) ; `cryptos` : celles que nomme la question ;
    `capital` : le montant qu'elle cite, en USDT (0 : aucun), écrit `said`
    dans la question s'il est dans une autre monnaie."""
    rows = seen.get("rows") or []
    if not rows:
        return v.say("unread")
    counts, picked = counts_in(question), markets_in(question, rows, cryptos)
    if picked and sum(counts.values()) > len(picked):     # « 5 cryptos et l'or » : l'or, pas une matière première au choix
        rows = [r for r in rows if r["section"] in counts or r in picked]
        mine = [r["section"] for r in picked]
        counts.update({k: mine.count(k) for k in mine if k not in counts})
        picked = []
    named = sections_in(question)
    if picked or counts:
        text = markets_text(picked, v) if picked else minimum_text(rows, counts, v)
        need = cm.estimate(picked or rows, {k: len(picked) for k in acces.SECTION_NAME} if picked else counts)["total"]
        if capital and need:
            text += "\n" + (v.say("enough", capital=v.held(capital)) if capital >= need
                            else v.say("missing", capital=v.held(capital), gap=v.usdt(need - capital)))
    elif capital:
        text = reach_text(rows, capital, named or [s["id"] for s in seen["sections"] if s["on"]] or list(acces.SECTION_NAME), v, said)
    elif TRIAL.search(_flat(question)):
        return wallet_text(seen.get("trial"), v)
    elif named:
        text = numbers_text(seen, named, v)
    else:
        return summary_text(seen, v)
    return text + "\n" + v.say("note", day=jour(seen["day"]))
