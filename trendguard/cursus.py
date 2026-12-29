"""
L'ordre des études du bot (docs/ECOLE.md) : ce qu'il étudie, et quand.

Huit matières au même titre (programme.py), cinq niveaux chacune :

    Licence, Master, Doctorat    les 285 sujets du programme
    Spécialités                  chaque valeur suivie : cryptos, devises,
                                 matières premières, indices, actions
    Approfondissements           les notions que le bot découvre dans ses
                                 cours, EXTRA_MAX au plus

La matière la moins avancée passe d'abord, à son niveau le plus bas : le
bitcoin n'attend pas plus que le blé, le blé pas plus que le yen. Avant le
28/12/2026, 44 des 100 cours portaient sur le risque et 5 sur les cryptos.

Un cours est relu tous les REFRESH_DAYS jours. Un sujet resté sans source
revient bien plus tôt : Internet coupé pendant une heure en faisait perdre
trois pour 90 jours. Un cours écrit à l'ancienne façon (deux articles et trois
résumés, sans enquête) est refait à son tour.

Un cours ne change jamais une règle du bot ; seule une étude hors échantillon
(research/) le peut. Sources publiques seulement (pas de « dark web »).
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any, Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Set, Tuple

from . import valeurs_noms
from .enquete import Theme, Value
from .pertinence import SPELT, asks_what
from .programme import LEVELS as PROGRAMME_LEVELS
from .programme import MATTERS, SUBJECTS, WIDER

REFRESH_DAYS = 90            # un cours est relu (mis à jour) tous les 90 jours
EXTRA_MAX = 1000             # sujets ajoutés par le bot lui-même, au plus
ASKED_MAX = 20               # sujets demandés à Rachelle qui attendent leur cours, au plus
VERSION = 3                  # façon d'écrire un cours : 2, une enquête (cours.py) ; 3, ses phrases répondent à la question (29/12/2026)
SPECIAL, DEEPER = "Spécialités", "Approfondissements"
DEFAULT_LEVEL = "Master"        # niveau proposé pour un sujet découvert, quand celui de son cours est inconnu
LEVELS: Tuple[str, ...] = (*PROGRAMME_LEVELS, SPECIAL, DEEPER)

# La matière de chaque section, et celle des anciens thèmes du programme.
SECTIONS: Dict[str, str] = {"crypto": "Cryptos", "forex": "Devises", "commodities": "Matières premières",
                            "indices": "Indices", "stocks": "Actions", "bonds": "Obligations"}
OLD_THEMES: Dict[str, str] = {"Marchés": "Trading", "Stratégies": "Trading", "Cryptoactifs": "Cryptos"}
OTHER = "Finance"            # la matière de tout le reste (théorie, risque, statistique, macroéconomie…)
FIELDS: Dict[str, str] = {"Cryptos": "crypto", "Devises": "macro", "Matières premières": "macro",
                          "Obligations": "macro"}                  # où chercher sur la toile (toile.SITES)

class Topic(NamedTuple):
    """Un sujet à étudier. `pages` : ses titres vérifiés chez Wikipédia
    (programme.py ; "" : inconnus) ; `nature` : « notion » ou « valeur »
    (enquete.Theme) ; `value` : la valeur suivie qu'il est (`known_as`)."""
    key: str
    matter: str
    level: str
    fr: str
    en: str = ""
    pages: Tuple[str, str] = ("", "")
    nature: str = "notion"
    value: Value = ()

    def theme(self) -> Theme:
        """Le sujet tel que l'enquête le cherche (enquete.py)."""
        return Theme(self.fr, self.en, FIELDS.get(self.matter, ""), self.nature, pages=self.pages, values=(self.value,))


def known_as(row: Mapping[str, Any]) -> Value:
    """Ce qui fait reconnaître une valeur suivie dans un texte
    (valeurs_noms.find) : ses noms, son symbole, sa section."""
    return tuple((k, str(row.get(k) or "")) for k in ("key", "code", "section", "name", "full", "symbol"))


def key(text: str) -> str:
    """Clé d'un sujet : minuscules, sans accents ni ponctuation."""
    t = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).strip()


def _bare(text: str) -> str:
    """Clé d'un nom sans sa précision entre parenthèses ni ses pluriels
    (« Contrats à terme » : « contrat a terme »)."""
    return " ".join(w.rstrip("s") or w for w in key(re.sub(r"\(.*?\)|–", " ", text)).split())


def subjects_in(text: str) -> List[Tuple[str, str]]:
    """Les sujets du programme que nomme un texte : (matière, nom), du plus
    cité au moins cité. Un mot que le programme précise entre parenthèses
    (« Action (finance) ») a un autre sens tous les jours : il ne compte pas ;
    « or » et « mais » non plus, deux conjonctions, sauf dans « l'or » et
    « maïs »."""
    said = f" {_bare(text)} "

    def count(name: str) -> int:
        bare = _bare(name)
        if key(name) in SPELT:
            return len(SPELT[key(name)].findall(text))
        return said.count(f" {bare} ") if " " in bare or "(" not in name else 0
    times = [(max(count(name) for name in (s.fr, s.en)), s) for s in SUBJECTS]
    return [(s.matter, s.fr) for n, s in sorted(times, key=lambda x: -x[0]) if n]


# ══════════════════════════════════════════════════════════════════════
# Ce qu'il y a à étudier
# ══════════════════════════════════════════════════════════════════════

_BASE: Tuple[Topic, ...] = tuple(Topic(key(s.fr), s.matter, s.level, s.fr, s.en, s.pages) for s in SUBJECTS)
_NAMED: Dict[str, Topic] = {_bare(name): t for t in reversed(_BASE) for name in (t.en, t.fr)}

# Les mots de tous les jours que le programme ne nomme pas : comment on les
# dit, leur nom français et anglais, leur matière, puis leurs pages chez
# Wikipédia comme dans programme.py (vérifiées le 29/12/2026).
USUAL = """
staking | Staking | Staking | Cryptos | ~Preuve d'enjeu | ~Proof of stake
halving | Halving | Bitcoin halving | Cryptos | ~Protocole Bitcoin | ~Bitcoin protocol
airdrop | Airdrop | Airdrop (cryptocurrency) | Cryptos | - | =
dominance, dominance du bitcoin, bitcoin dominance | Dominance du bitcoin | Bitcoin dominance | Cryptos | - | -
take profit | Take profit | Take-profit order | Trading | ~Ordre de bourse | ~Order (exchange)
breakout, cassure | Cassure | Breakout (technical analysis) | Trading | - | =
volume, volume des echanges, trading volume | Volume des échanges | Trading volume | Trading | - | Volume (finance)
scalping | Scalping | Scalping (trading) | Trading | - | =
swing trading | Swing trading | Swing trading | Trading | - | =
paper trading, trading fictif | Paper trading | Paper trading | Trading | - | Stock market simulator
ratio risque rendement, risk reward, risk reward ratio | Ratio risque/rendement | Risk–reward ratio | Trading | - | ~Risk–return spectrum
frais de courtage, frais de trading, trading fee, brokerage fee | Frais de courtage | Trading fees | Trading | - | -
fear and greed, peur et avidite, indice de peur | Indice de peur et d'avidité | Fear and greed index | Trading | - | -
fomo, fear of missing out | FOMO | Fear of missing out | Trading | - | =
dca, dollar cost averaging, investissement programme | Investissement programmé | Dollar cost averaging | Trading | Achats périodiques par sommes fixes | =
cfd, contrat de difference, contract for difference | Contrat de différence | Contract for difference | Finance | = | =
analyse fondamentale | Analyse fondamentale | Fundamental analysis | Actions | Analyse financière | =
fed, reserve federale, federal reserve | Réserve fédérale des États-Unis | Federal Reserve | Finance | = | =
bce, ecb | Banque centrale européenne | European Central Bank | Finance | = | =
bceao | Banque centrale des États de l'Afrique de l'Ouest | Central Bank of West African States | Finance | = | =
fmi, imf | Fonds monétaire international | International Monetary Fund | Finance | = | =
otc, gre a gre, over the counter | Marché de gré à gré | Over-the-counter (finance) | Finance | De gré à gré | =
recession | Récession (économie) | Recession | Finance | = | =
plus value, capital gain | Plus-value | Capital gain | Finance | = | =
offre et demande, loi de l offre et de la demande, l offre et la demande | Offre et demande | Supply and demand | Finance | = | =
appel de marge, margin call | Appel de marge | Margin call | Trading | = | Margin (finance)
ico, initial coin offering | Initial coin offering | Initial coin offering | Cryptos | = | =
mobile money, argent mobile, paiement mobile, mobile payment | Paiement mobile | Mobile payment | Finance | = | =
fonds commun de placement, fonds commun, fcp, fonds mutuel, sicav, opcvm, mutual fund | Fonds commun de placement | Mutual fund | Finance | = | =
livret a | Livret A | Livret A | Finance | = | =
assurance vie, life insurance | Assurance vie | Life insurance | Finance | = | =
tontine, tontines | Tontine | Rotating savings and credit association | Finance | = | =
epargne, epargner, savings | Épargne | Saving | Finance | = | =
microcredit, micro credit | Microcrédit | Microcredit | Finance | = | =
pouvoir d achat, purchasing power | Pouvoir d'achat | Purchasing power | Finance | = | =
pea, plan d epargne en actions | Plan d'épargne en actions | Plan d'épargne en actions | Actions | = | -
copy trading | Copy trading | Copy trading | Trading | = | =
trading social, social trading | Trading social | Social trading | Trading | = | =
"""
# D'autres noms des sujets du programme.
ALSO: Dict[str, str] = {
    "brvm": "Bourse régionale des valeurs mobilières", "stablecoin": "Cryptomonnaie stable", "defi": "Finance décentralisée",
    "backtest": "Test sur données historiques", "drawdown": "Perte maximale (finance)", "slippage": "Glissement (finance)",
    "spread": "Fourchette de prix", "chandelier": "Chandeliers japonais", "trading de tendance": "Suivi de tendance",
    "short": "Vente à découvert", "levier": "Effet de levier", "p e": "Price earning ratio",
    "un support": "Support et résistance", "une resistance": "Support et résistance", "graphique en chandelier": "Chandeliers japonais",
    "graphique en bougie": "Chandeliers japonais",
    **dict.fromkeys(("diversifier", "diversifie", "diversifiee", "diversify", "diversified"), "Diversification (finance)"),
    # au singulier et sans accents, comme `_bare` les écrit
    **dict.fromkeys(("bear market", "bull market", "bull run", "bearish", "bullish", "baissier", "haussier"), "Tendance de marché"),
}
# Les sigles que l'on emploie vraiment (calculés sur les initiales, « CDO » donnait « Carnet d'ordres »).
SHORT = {
    "Fonds négocié en bourse": "ETF FNB", "Relative strength index": "RSI", "Average true range": "ATR", "Moyenne mobile": "SMA EMA MME",
    "Produit intérieur brut": "PIB GDP", "Valeur à risque": "VAR", "Introduction en bourse": "IPO", "Price earning ratio": "PER PE",
    "Rentabilité des capitaux propres": "ROE", "Bénéfice par action": "BPA EPS", "Coût moyen pondéré du capital": "CMPC WACC",
    "Actualisation des flux de trésorerie": "DCF", "Valeur actuelle nette": "VAN NPV", "Assouplissement quantitatif": "QE",
    "Modèle d'évaluation des actifs financiers": "MEDAF CAPM", "Couverture de défaillance": "CDS",
    "Collateralized debt obligation": "CDO", "Titre adossé à des créances hypothécaires": "MBS", "Jeton non fongible": "NFT",
    "Organisation autonome décentralisée": "DAO", "Monnaie numérique de banque centrale": "CBDC MNBC", "Preuve de travail": "POW",
    "Valeur extractible maximale": "MEV", "Teneur de marché automatisé": "AMM", "Trading à haute fréquence": "HFT", "Preuve d'enjeu": "POS",
    "Preuve à divulgation nulle de connaissance": "ZKP", "Parité de pouvoir d'achat": "PPA PPP", "London Metal Exchange": "LME",
    "Organisation des pays exportateurs de pétrole": "OPEP OPEC", "Rapport Commitments of Traders": "COT",
    "Chicago Mercantile Exchange": "CME", "New York Mercantile Exchange": "NYMEX", "Autorité des marchés financiers": "AMF SEC",
}
WORDS = frozenset("VAR PER PE VAN POS COT SEC MME DAO".split())       # des mots aussi : « à sec », « how much per day »


def _usual() -> Dict[str, Topic]:
    out: Dict[str, Topic] = {name: _NAMED[_bare(of)] for name, of in ALSO.items()}
    for line in filter(None, USUAL.splitlines()):
        said, fr, en, matter, *pages = (x.strip() for x in line.split("|"))
        topic = Topic(key(fr), matter, DEEPER, fr, en, (fr if pages[0] == "=" else pages[0], en if pages[1] == "=" else pages[1]))
        out.update({_bare(name): topic for name in (*said.split(","), fr, en)})
    return out


_SAID: Dict[str, Topic] = {**_usual(), **_NAMED}
_SHORT: Dict[str, Topic] = {s: _NAMED[_bare(of)] for of, said in SHORT.items() for s in said.split()}
_SHARED = {"Obligation (finance)", "Marché des changes"}       # l'article commun à bien des valeurs : pas le leur


def called(name: str) -> Optional[Topic]:
    """Le sujet qui porte ce nom ou ce sigle, ou None."""
    return _SAID.get(_bare(name)) or _SHORT.get(name.strip().upper())


def names(topic: Topic) -> Set[str]:
    """Tout ce qui nomme ce sujet dans une question, à plat : ses noms, ceux
    de tous les jours et ses sigles."""
    return ({_bare(n) for n in (topic.fr, topic.en) if n} | {n for n, t in _SAID.items() if t.key == topic.key}
            | {s.lower() for s, t in _SHORT.items() if t.key == topic.key})


def topics_named(question: str, values: Iterable[Mapping[str, Any]] = ()) -> List[Topic]:
    """Les sujets que nomme une question (programme ou mots de tous les
    jours), dans son ordre ; le plus précis l'emporte (« arbitrage
    statistique », jamais « arbitrage » en plus). Un sigle compte aussi en
    minuscules, sauf s'il est également un mot (`WORDS`) : il faut alors
    demander ce qu'il est (« c'est quoi le per ? »). Une valeur suivie
    (`values` : les lignes du catalogue) n'en est pas un : valeurs_noms la
    reconnaît mieux, « or » et « argent » ont un autre sens tous les jours."""
    text = f" {_bare(question)} "
    apart = {_bare(n) for r in values if (names := valeurs_noms.article(r))[0] not in _SHARED for n in names}
    found: List[Tuple[int, Topic]] = []
    for name in sorted(_SAID, key=len, reverse=True):
        at = text.find(f" {name} ") if name not in apart else -1
        if at >= 0:
            text = text.replace(f" {name} ", " " + "·" * len(name) + " ")
            found.append((at, _SAID[name]))
    what = not found and asks_what(question)
    for w in re.findall(r"\w{2,}", question):
        if (s := w.upper()) in _SHORT and (what or s not in WORDS or not w.islower()) and (at := text.find(f" {_bare(w)} ")) >= 0:
            found.append((at, _SHORT[s]))
    return list(dict.fromkeys(t for _at, t in sorted(found, key=lambda x: x[0])))


def value_topic(row: Mapping[str, Any]) -> Topic:
    """Le sujet d'une valeur suivie : celui du programme s'il l'étudie (l'or,
    le bitcoin), sinon le sien ; une paire de monnaies ou un fonds obligataire
    garde son nom, l'article commun n'est qu'une page plus large."""
    fr, en = valeurs_noms.article(row)
    if fr in _SHARED:
        own, code = str(row.get("full") or row["name"]).partition(" (")[0], str(row["code"])
        return Topic(key(own), SECTIONS[row["section"]], SPECIAL, own, valeurs_noms.ENGLISH.get(code, own).partition(" (")[0],
                     (WIDER + fr, WIDER + en), "valeur", known_as(row))
    known = _NAMED.get(_bare(fr)) or _NAMED.get(_bare(en)) or Topic(key(fr), SECTIONS[row["section"]], SPECIAL, fr, en)
    return known._replace(nature="valeur", value=known_as(row))


def related(topic: Optional[Topic], text: str, n: int = 4) -> List[Topic]:
    """Les sujets à voir ensuite : ceux que nomme ce texte (une réponse),
    puis les voisins du sujet dans le programme."""
    place = {t.fr: k for k, t in enumerate(_BASE)}
    near = [_BASE[place[fr]] for _matter, fr in subjects_in(text)]
    if topic and topic.fr in place:
        near += sorted((t for t in _BASE if t.matter == topic.matter), key=lambda t: abs(place[t.fr] - place[topic.fr]))
    return list(dict.fromkeys(t for t in near if not topic or t.key != topic.key))[:n]


def specialities(values: Sequence[Mapping[str, Any]]) -> List[Topic]:
    """Un sujet par valeur suivie (`values` : les lignes du catalogue, code,
    section et nom). Celle que le programme étudie déjà (l'or, le CAC 40), ou
    dont l'encyclopédie parle dans une page commune (les obligations, une
    paire de deux monnaies), n'en ajoute pas."""
    out: List[Topic] = []
    seen: Set[str] = set(_NAMED)
    for r in values:
        fr, en = valeurs_noms.article(r)
        name = _bare(fr)
        if not name or name in seen or _bare(en) in seen:
            continue
        seen |= {name, _bare(en)}
        out.append(Topic(key(fr), SECTIONS[r["section"]], SPECIAL, fr, en, nature="valeur", value=known_as(r)))
    return out


def matter_of(theme: str) -> str:
    """La matière d'un cours ou d'une notion, anciens thèmes compris."""
    return theme if theme in MATTERS else OLD_THEMES.get(theme, OTHER)


def topics(state: Mapping[str, Any], values: Sequence[Mapping[str, Any]] = ()) -> List[Topic]:
    """Le programme, les valeurs suivies, puis les sujets que le bot a ajoutés
    lui-même."""
    base = [*_BASE, *specialities(values)]
    known = {t.key for t in base}
    extra = [Topic(str(t["key"]), matter_of(str(t.get("theme") or "")), DEEPER, str(t["fr"]), str(t.get("en") or ""),
                   (str(p[0]), str(p[1])) if len(p := t.get("pages") or ()) == 2 else ("", ""))
             for t in state.get("extra") or [] if isinstance(t, dict) and t.get("key") and t["key"] not in known]
    return base + extra


def adopt(state: Dict[str, Any], topic: Topic, values: Sequence[Mapping[str, Any]] = ()) -> bool:
    """Un sujet qu'une question a fait découvrir entre au programme, avec ses
    noms et ses pages ; False s'il y est déjà, ou s'il n'y a plus de place."""
    extra, known = state.setdefault("extra", []), {_bare(n) for t in topics(state, values) for n in (t.fr, t.en) if n}
    if len(extra) >= EXTRA_MAX or not topic.key or known & {_bare(n) for n in (topic.fr, topic.en) if n}:
        return False
    extra.append({"key": topic.key, "theme": topic.matter, "fr": topic.fr, "en": topic.en, "level": "", "pages": list(topic.pages)})
    return True


def ask(state: Dict[str, Any], topic: Topic) -> None:
    """Un sujet dont on a parlé à Rachelle et que le bot n'a pas encore
    étudié : son cours passe avant les autres."""
    state["asked"] = [*(k for k in state.get("asked") or [] if k != topic.key), topic.key][-ASKED_MAX:]


# ══════════════════════════════════════════════════════════════════════
# Ce qui est fait, et la suite
# ══════════════════════════════════════════════════════════════════════

def _vain(course: Mapping[str, Any]) -> int:
    """Essais de suite restés sans aucune source (un sujet noté sans source
    ni compte, comme avant le 23/12/2026, en vaut un)."""
    return int(course.get("tries") or (0 if course.get("found") else 1))


def note(state: Dict[str, Any], topic: str, now: float, found: int) -> None:
    """Retient l'étude d'un sujet (sa clé) : quand, et avec combien de
    sources. Sans aucune, le cours d'avant reste et l'essai est compté."""
    done = state.setdefault("done", {})
    before = done.get(topic)
    done[topic] = {"at": now, "found": found, "v": VERSION} if found else {
        **{k: v for k, v in (before or {}).items() if k == "v"},
        "at": now, "found": (before or {}).get("found", 0), "tries": (_vain(before) if before else 0) + 1}


def _back(course: Mapping[str, Any]) -> float:
    """Quand un sujet revient : REFRESH_DAYS jours après son cours ; resté
    sans source (web coupé, page introuvable), dès le lendemain, puis deux
    fois plus tard à chaque essai vain."""
    vain = _vain(course)
    days = min(2 ** (vain - 1), REFRESH_DAYS) if vain else REFRESH_DAYS
    return float(course.get("at") or 0) + days * 86400


def want(state: Dict[str, Any], names: Iterable[str]) -> None:
    """Retient les sujets que nomment vos contenus : un tour sur deux est
    pour eux, pour que le bot ait de quoi les contrôler."""
    state["wanted"] = sorted({key(name) for name in names})


def next_topic(state: Mapping[str, Any], now: float, values: Sequence[Mapping[str, Any]] = ()) -> Optional[Topic]:
    """Le prochain sujet : d'abord ceux restés sans source dont l'attente est
    finie ; puis un sujet jamais étudié (ou à l'ancienne façon) : celui qu'on
    a demandé à Rachelle, sinon celui de la matière la moins avancée, à son
    niveau le plus bas (un tour sur deux, un sujet que nomment vos contenus
    passe devant) ; enfin le cours à relire depuis le plus longtemps."""
    done = state.get("done") or {}
    every = topics(state, values)
    seen = [(t, done[t.key]) for t in every if done.get(t.key)]
    late = [(_back(c), k) for k, (_t, c) in enumerate(seen) if _vain(c) and _back(c) <= now]
    if late:
        return seen[min(late)[1]][0]
    learnt = Counter(t.matter for t, c in seen if c.get("v") == VERSION)
    yours = set(state.get("wanted") or ()) if sum(learnt.values()) % 2 == 0 else set()
    asked = set(state.get("asked") or ())
    fresh = [(t.key not in asked, t.key not in yours, learnt[t.matter], MATTERS.index(t.matter), LEVELS.index(t.level), k)
             for k, t in enumerate(every) if not (c := done.get(t.key) or {}) or (c.get("v") != VERSION and not _vain(c))]
    if fresh:
        return every[min(fresh)[5]]
    due = [(_back(c), k) for k, (_t, c) in enumerate(seen) if _back(c) <= now]
    return seen[min(due)[1]][0] if due else None


def extend(state: Dict[str, Any], notions: Sequence[str], theme: str, values: Sequence[Mapping[str, Any]] = (),
           level: str = "") -> int:
    """Les notions découvertes dans un cours (ou un de vos contenus)
    deviennent des sujets de sa matière (au plus EXTRA_MAX en tout). `level` :
    le niveau de ce cours. Rend le nombre de sujets ajoutés."""
    extra = state.setdefault("extra", [])
    known = {_bare(name) for t in topics(state, values) for name in (t.fr, t.en) if name}
    added = 0
    for n in notions:
        n = re.sub(r"\s+", " ", str(n)).strip(" .;:,-")
        k = key(n)
        if len(extra) >= EXTRA_MAX or not k or _bare(n) in known or not 3 <= len(n) <= 80 or len(k.split()) > 6:
            continue
        extra.append({"key": k, "theme": matter_of(theme), "fr": n, "en": "", "level": level if level in PROGRAMME_LEVELS else ""})
        known.add(_bare(n))
        added += 1
    return added


def candidates(state: Mapping[str, Any], courses: Iterable[Mapping[str, Any]]) -> List[Tuple[Mapping[str, Any], str]]:
    """Les sujets que le bot a découverts et dont le cours est assez sûr pour
    entrer au programme (`courses` : les cours sûrs) : (cours, niveau)."""
    level = {str(t["key"]): str(t.get("level") or "") or DEFAULT_LEVEL for t in state.get("extra") or [] if t.get("key")}
    known = {t.key for t in _BASE}
    return [(c, level[c["key"]]) for c in courses if c["key"] in level and c["key"] not in known]


def progress(state: Mapping[str, Any], now: float, values: Sequence[Mapping[str, Any]] = ()) -> Dict[str, Any]:
    """Les études en chiffres, matière par matière et niveau par niveau : un
    sujet resté sans source n'est pas étudié."""
    done = state.get("done") or {}
    every = topics(state, values)
    all_, learnt = Counter((t.matter, t.level) for t in every), Counter(
        (t.matter, t.level) for t in every if (done.get(t.key) or {}).get("found"))
    nxt = next_topic(state, now, values)
    matters = [{"matter": m, "studied": sum(learnt[(m, lv)] for lv in LEVELS), "total": sum(all_[(m, lv)] for lv in LEVELS),
                "levels": [{"level": lv, "studied": learnt[(m, lv)], "total": all_[(m, lv)]} for lv in LEVELS if all_[(m, lv)]]}
               for m in MATTERS]
    return {"total": len(every), "studied": sum(learnt.values()), "added": len(state.get("extra") or []),
            "next": nxt.fr if nxt else None, "next_en": (nxt.en or nxt.fr) if nxt else None, "matters": matters}
