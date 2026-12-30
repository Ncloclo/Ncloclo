"""Le répartiteur du bot (docs/RACHELLE.md) : une question de Rachelle
mérite-t-elle une enquête, et sur quoi ?

    `wanted`    faut-il approfondir ? L'état du bot a déjà sa réponse exacte ;
                une notion, une valeur, une question inconnue, une explication
                passent par les agents
    `themes`    ce que le bot va chercher : le sujet de la question, ou la
                question elle-même et un aperçu de chacun de ses sujets
                (« la différence entre le RSI et le MACD »)

Le bot n'est jamais cherché sur le web, ni ce qui est à vous : ses faits et vos
documents répondent. Seuls partent des noms de sujets et quelques mots.
"""

from __future__ import annotations

import re
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    List,
    Mapping,
    NamedTuple,
    Optional,
    Sequence,
    Set,
    Tuple,
)

from trendguard import acces, anglais, cursus, documents, valeurs, valeurs_noms
from trendguard.enquete import Theme, bare
from trendguard.mecanismes import Answer
from trendguard.pertinence import BOT, YOURS, asks_what, content, to_search
from trendguard.texte import plain

from .dialogue_calculs import calculs
from .rachelle_commun import assets_named, values_named
from .rachelle_fr import GLOSSARY, TOPICS
from .rachelle_pourquoi import asked
from .rachelle_sujets import SOCIAL

# Mots (sans accents) d'une question qui demande une explication…
DEEP = ("pourquoi", "explique", "expliquez", "expliquer", "explication", "analyse", "analyser", "analysez",
        "detail", "details", "compare", "comparer", "comparaison", "difference", "differences", "avantages",
        "inconvenients", "histoire", "fonctionne", "fonctionnement", "qu est ce que", "qu est ce qu", "c est quoi",
        "definition", "methode", "strategie", "strategies", "why", "explain", "analysis", "analyze", "how does",
        "what is", "what are")
# … ou une analyse approfondie, même sur l'état du bot.
STRONG = ("approfondi", "approfondie", "approfondis", "approfondir", "en detail", "en details", "detaille",
          "detaillee", "analyse complete", "analyse approfondie", "toutes les sources", "recherche approfondie",
          "in depth", "detailed", "deep dive")
# Sujets dont la réponse intégrée est déjà exacte (données du bot, mode
# d'emploi du panneau) : approfondis seulement sur demande.
FACT_TOPICS = frozenset({"status", "positions", "trades", "performance", "universe", "anticipation", "conversion",
                         "meteo", "capacites", "rachelle", "account", "keys", "serveur", "phone", "phone_setup", "interface",
                         "alerts", "autonomy", "selection", "sections", "comptes", "manuel", "auto", "paiements", "sante",
                         "sauvegardes"}) | frozenset(SOCIAL)

# … et ceux qui touchent au trading en général : « Comment calculer la taille d'une position ? » ne parle pas du bot.
OF_TRADING = ("positions", "trades", "performance", "universe", "selection", "sections")
HOW = ("comment", "how", "calculer", "calcul", "calculate")
PROTECTION = ("security", "cyber")
# Ce que Rachelle sait du monde, et non du bot ni de son panneau.
WORLD = frozenset(GLOSSARY) | {"asset", "valeurs", "advice", "sell", "analyste", "paiements", "courtiers", "bourses", "news", "conversion",
                               "pourquoi"}
# Le nom entier d'un sujet du bot (« moteur de risque », « comité d'agents ») ; jamais un tour de phrase (« que penses-tu de »).
NAMES: Dict[str, Tuple[str, ...]] = {tid: tuple(k for k in keys if " " in k and not k.startswith(("que pens", "avis", "analyse de", "comment")))
                                     for tid, keys, _fn, _acts in TOPICS}
# « Comment va la bourse ? » : l'état d'un marché, que ses chiffres disent déjà.
STATE = re.compile(r"\bcomment (?:va|vont|se porte\w*)\b|\bhow (?:is|are) .*\bdoing\b")

# Le sujet du programme d'études (cursus.py) derrière un sujet de Rachelle, quand la question ne le nomme pas.
STUDIED: Dict[str, str] = {
    "stop": "Ordre stop", "breakout": "Cassure", "regime": "Tendance de marché", "risk": "Gestion du risque",
    "r": "Ratio risque/rendement", "drawdown": "Perte maximale (finance)", "paper": "Paper trading", "spread": "Fourchette de prix",
    "fees": "Frais de courtage", "trend": "Suivi de tendance", "fng": "Indice de peur et d'avidité", "dominance": "Dominance du bitcoin",
    "rsi": "Relative strength index", "macd": "MACD", "sma": "Moyenne mobile", "bollinger": "Bandes de Bollinger",
    "atr": "Average true range", "volume": "Volume des échanges", "support": "Support et résistance",
    "chandelier": "Chandeliers japonais", "capitalisation": "Capitalisation boursière", "stablecoin": "Cryptomonnaie stable",
    "halving": "Halving", "dca": "Investissement programmé", "levier": "Effet de levier", "short": "Vente à découvert",
    "liquidite": "Liquidité de marché", "slippage": "Glissement (finance)", "ordre": "Ordre de bourse", "sharpe": "Ratio de Sharpe",
    "backtest": "Test sur données historiques",
}
SUBJECTS = 3                   # sujets d'une question, au plus : au-delà, chacun n'aurait que des miettes
PHRASE = 8                     # mots du nom d'une notion libre, au plus (« loi de l'offre et de la demande »)

# Les mots qui demandent seulement ce qu'est une chose, comment elle marche, à quoi elle sert : ils n'ajoutent rien à
# son nom, et la question se traite comme son sujet entier. Jamais « pourquoi » : il demande autre chose.
NATURAL = frozenset(plain(
    "c'est quoi qu'est-ce est ce que qu un une le la les l des du de d au aux a à en et ou dans sur pour par avec sans "
    "signifie signification veut dire definition definir definis explique expliquer expliquez explication moi me nous parle "
    "parler parlez dis dites plus tout savoir comprendre comprends connaitre comment ca marche marchent fonctionne "
    "fonctionnent fonctionnement utiliser utilise utilisation lire lit interpreter dechiffrer sert servir quoi avantage avantages "
    "inconvenient inconvenients "
    "limite limites risque risques exemple exemples detail details detaille detaillee simplement clairement bien s'il te vous "
    "plait merci analyse analyser analyses point avis penses pensez tu il elle on presentation presente histoire origine role "
    "principe calcul calculer calcule trading bourse finance marche marches crypto cryptos cryptomonnaie cryptomonnaies action "
    "actions entreprise valeur valeurs notion terme mot cours prix actualite actualites nouvelles infos information "
    "informations aujourd hui moment actuellement fiche approfondi approfondie approfondis profondeur complet complete "
    "quel quelle quels quelles sont qui je j ai voudrais veux peux pouvez peut faire fais fait donne donner donnez rapide bref "
    "vaut valent valoir coute coutent disent dit dire etude etudes recherche recherches chercheurs scientifique scientifiques "
    "preuve preuves selon va vont vas "
    "what is are the an of in for to does do mean means meaning work works how explain tell about example examples used use "
    "uses using read reading interpret advantages drawbacks limits risks definition analysis price news think today please can you i want know it "
    "this that and or on stock coin market rate studies study research say says evidence").split()) - {"pourquoi", "why"}
# Ce que demande une question sur un seul sujet : sa réponse commence par là (enquete.Theme.first).
FIRST: Tuple[Tuple[str, "re.Pattern[str]"], ...] = tuple((fid, re.compile(rf"\b(?:{words})\b")) for fid, words in (
    ("limites", r"risques?|limites?|dangers?|dangereu\w+|inconvenients?|pieges?|arnaques?|fiables?|risks?|limits?|drawbacks?|dangerous|"
                r"pitfalls?|reliable|safe"),
    ("preuves", r"etudes?|chercheurs?|scientifiques?|preuves?|studies|study|research|evidence"),
    ("usage", r"a quoi (?:ca )?sert|servir|utilis\w+|avantages?|exemples?|used?|uses|advantages?|benefits?|examples?"),
    ("comment", r"comment (?:ca |cela )?(?:marche|fonctionne|se calcule|calculer|analyser|lire|interpreter|dechiffrer|comprendre)|"
                r"fonctionne\w*|calcul\w*|mecanisme|how (?:does|do) .*work|how .*(?:calculated|measured)|how to (?:read|analy[sz]e|interpret|use)"),
    ("actualite", r"actualites?|nouvelles|infos?|en ce moment|aujourd hui|actuellement|news|today|right now")))
# Des mots d'une question qui n'aident pas à chercher.
IDLE = frozenset("meilleur meilleure meilleurs meilleures mieux best better pire worst dois doit devrais devrait faut faudrait maintenant "
                 "should must now entre contre depuis pendant quand lorsque avant apres vers chez face pourquoi comment vraiment plutot "
                 "toujours jamais souvent tres trop assez encore aussi meme bon bonne bons bonnes est ce que between versus against during "
                 "since before after why how when really always never often very too also good".split())
# Le mot qui range une valeur (« l'action Apple ») n'est pas un second sujet.
KINDS = frozenset("action actions cryptomonnaie devise monnaie indice boursier matiere premiere obligation stock share cryptocurrency "
                  "currency market index commodity bond".split())


def _says(text: str, words: Sequence[str]) -> bool:
    return any(f" {w} " in text for w in words)


class Plan(NamedTuple):
    """L'enquête d'une question : ses thèmes, le principal d'abord, et les
    sujets du programme ou les valeurs dont il parle ([] : des mots libres),
    pour repartir de leurs cours et les enrichir. `guessed` : la question ne
    nomme pas son sujet, ses cours l'ont fait reconnaître. `reason` : la raison
    qu'elle demande, quand le bot en a une à dire (mecanismes.answer)."""
    themes: List[Theme]
    topics: List[cursus.Topic]
    guessed: bool = False
    reason: Optional[Answer] = None

    def poses(self) -> bool:
        """Demande-t-elle autre chose que ce qu'est son sujet ?"""
        return len(self.topics) > 1 or any(t.question for t in self.themes)


NOTHING = Plan([], [])


def touches(question: str, tid: str, planned: Plan) -> bool:
    """Un sujet de Rachelle répond-il à cette question ? Un mot-clé ne suffit
    pas quand elle porte sur une notion ou une valeur connue : « se protéger
    de l'inflation » amenait les conseils de sécurité du panneau, « carry
    trade » les trades du bot (29/12/2026)."""
    text = f" {plain(question)} "
    return (not planned.topics or tid in WORLD or bool(BOT.search(text) or YOURS.search(text))
            or any(f" {name} " in text for name in NAMES.get(tid, ())))


def wanted(message: str, local: Dict[str, Any], deep: bool = False, files: Sequence[str] = (),
           planned: Plan = NOTHING) -> Tuple[bool, str]:
    """Faut-il approfondir cette question, et pourquoi (clé de
    orchestre_textes.L) ? Une question sur l'état du bot a déjà sa réponse
    exacte (sauf analyse approfondie demandée) ; une notion, une valeur à
    analyser, une question inconnue ou qui demande une explication passent
    par les agents ; la météo, jamais. Une notion appliquée au bot (« Le bot
    est-il en paper ? ») a sa réponse intégrée, écrite pour lui : elle n'est
    approfondie que si l'on demande une explication. `planned` : ce que le bot
    peut chercher pour elle (`plan`)."""
    if files:
        return True, "w_files"
    if deep:
        return True, "w_deep"
    text = f" {plain(message)} "
    topics = list(local.get("topics") or [])
    best = topics[0] if topics else ""
    if best == "meteo":
        return False, ""
    strong = _says(text, STRONG)
    explain = strong or _says(text, DEEP)
    if best in FACT_TOPICS:
        method = best in OF_TRADING and planned.poses() and (explain or _says(text, HOW))
        return (True, "w_strong") if strong else (True, "w_research") if method else (False, "")
    if not topics:
        return (True, "w_unknown") if planned.themes or content(message) else (False, "")
    if best in PROTECTION and not explain:            # comment se protéger : écrit pour ce bot, le web n'y ajoute que du doute
        return False, ""
    if best in GLOSSARY:
        return (False, "") if " bot " in text and not explain else (True, "w_notion")
    if best == "asset" or (best == "valeurs" and local.get("named")):
        return True, "w_asset"
    if best == "valeurs":                             # une section, les signaux du jour : des faits, déjà exacts
        return (True, "w_strong") if strong else (True, "w_research") if planned.poses() else (False, "")
    if explain:
        return True, "w_analysis"
    return (True, "w_research") if planned.themes else (False, "")


# Une suite de conversation (« et pour l'or ? », « tu es sûre ? ») : le modèle local, qui en a le fil, répond.
FOLLOWS = re.compile(r"^(?:et|mais|donc|alors|ok|oui|non|si|sinon|merci|d accord|ah|bon|and|but|so|yes|no|then|thanks)\b"
                     r"|\b(?:tu es sure?|vous etes sure?|es tu|etes vous|ta reponse|votre reponse|tu as dit|vous avez dit|"
                     r"ce que tu dis|precedent\w*|are you sure|you said)\b")


ASKS = re.compile(r"\?|^(?:que|qu)\b|\b(?:comment|pourquoi|quel\w*|qui|quoi|combien|est ce|explique\w*|analyse\w*|compare\w*|parle\w*|"
                  r"donne\w*|cherche\w*|dis moi|definition|how|why|what|which|who|explain|tell|compare|search|find)\b")


def in_talk(message: str, local: Dict[str, Any], planned: Plan) -> bool:
    """Dans une conversation avec le modèle local, cette question demande-
    t-elle une enquête ? Oui quand elle a un sujet à chercher et qu'elle est
    une question ; une suite, un calcul ou un mot en passant restent à la
    conversation."""
    text = plain(message)
    if not planned.themes or FOLLOWS.search(text) or not (ASKS.search(text) or "?" in message or asks_what(message)):
        return False
    return wanted(message, local, planned=planned)[0] and not calculs(message, "fr")


# ══════════════════════════════════════════════════════════════════════
# Ce que le bot va chercher
# ══════════════════════════════════════════════════════════════════════

def _rows(question: str, ctx: Mapping[str, Any]) -> List[Mapping[str, Any]]:
    """Les valeurs suivies que nomme la question, cryptos du bot comprises."""
    known = {r["key"]: r for r in valeurs.unread()}
    named = [known[a + acces.QUOTE] for a in assets_named(question, dict(ctx)) if a + acces.QUOTE in known]
    named += [r for r in values_named(question, dict(ctx)) if r["key"] not in {n["key"] for n in named}]
    said = plain(question).split()

    def place(r: Mapping[str, Any]) -> int:            # dans l'ordre de la question
        return min((k for k, w in enumerate(said) if w.rstrip("s") in _flat(_called(r))), default=len(said))
    return sorted(named, key=place)


def _called(row: Mapping[str, Any]) -> List[str]:
    """Tout ce qui nomme une valeur suivie dans une question."""
    return [*(str(row[k]) for k in ("name", "full", "code", "symbol") if row.get(k)), *valeurs_noms.article(row), *valeurs_noms.said([row])]


def _flat(names: Iterable[str]) -> Set[str]:
    return {w.rstrip("s") for n in names for w in plain(n).split()}


def _left(question: str, topics: Sequence[cursus.Topic], rows: Sequence[Mapping[str, Any]]) -> List[str]:
    """Ce que la question dit de plus que ses sujets : [] pour « C'est quoi le
    RSI ? », « monte », « dollar » pour « Pourquoi l'or monte quand le dollar
    baisse ? »."""
    mine = _flat([*(n for t in topics for n in cursus.names(t)), *(n for r in rows for n in _called(r))])
    return [w for w in plain(question).split() if w not in NATURAL and w.rstrip("s") not in mine and (len(w) > 2 or w.isdigit())]


def _phrase(question: str) -> str:
    """Ce que nomme « C'est quoi un livret A ? » : ses mots, tels qu'ils sont
    écrits, sans ceux qui posent la question ni son article."""
    words = re.findall(r"[\w'’.&/-]+", question)

    def frame(w: str) -> bool:                         # « Explique-moi » : deux mots qui posent la question
        return all(x in NATURAL for x in plain(w).split())
    while words and frame(words[0]):
        words.pop(0)
    while words and frame(words[-1]) and len(words[-1]) > 1:
        words.pop()
    return re.sub(r"^(?:[ldcsjmtn]|qu)['’]", "", " ".join(words[:PHRASE]), flags=re.I)


def _first(question: str) -> str:
    """La question du bot à laquelle celle-ci demande de répondre d'abord ("" :
    aucune en particulier)."""
    text = plain(question)
    return next((fid for fid, asked in FIRST if asked.search(text)), "")


def _subjects(question: str, rows: Sequence[Mapping[str, Any]]) -> List[cursus.Topic]:
    """Les sujets que nomme une question : les valeurs suivies, puis les
    notions du programme. Une valeur que l'on appelle comme un sujet du
    programme (« le pétrole » : le Brent) en prend la page, plus large."""
    named = cursus.topics_named(question, valeurs.unread())
    said, asked = _flat(n for r in rows for n in _called(r)) | (KINDS if rows else frozenset()), _flat([question])
    topics = []
    for r in rows:
        own = cursus.value_topic(r)
        wider = next((t for t in named if _flat([bare(t.fr)]) <= _flat(_called(r))), None) if not _flat([bare(own.fr)]) <= asked else None
        topics.append(wider._replace(nature="valeur", value=own.value) if wider else own)
    topics += [t for t in named if not _flat([bare(t.fr)]) <= said]
    return list({t.key: t for t in topics}.values())


def _words(left: Sequence[str], english: bool = False) -> Tuple[str, str]:
    """Les mots d'une question à chercher avec ses sujets : en français, en
    anglais (ceux que l'on sait traduire) ; `english` : elle est en anglais."""
    kept = [w for w in left if documents.words(w) and w not in IDLE]
    return ("", " ".join(kept[:4])) if english else (" ".join(kept[:3]), " ".join(anglais.english(" ".join(kept))))


def plan(question: str, ctx: Mapping[str, Any], local: Mapping[str, Any], hint: str = "",
         guess: Optional[Callable[[str], Optional[cursus.Topic]]] = None) -> Plan:
    """Ce que le bot va chercher pour cette question (`_sought`), et la raison
    qu'il connaît déjà si elle en demande une."""
    return _sought(question, ctx, local, hint, guess)._replace(reason=asked(question, ctx))


def _sought(question: str, ctx: Mapping[str, Any], local: Mapping[str, Any], hint: str,
            guess: Optional[Callable[[str], Optional[cursus.Topic]]]) -> Plan:
    """Les thèmes et les sujets d'une question. Rien pour « Pourquoi le
    bot attend ? » ; un sujet entier pour « C'est quoi le RSI ? » ; sinon la
    question elle-même, puis l'essentiel de chaque sujet qu'elle met en
    rapport. `hint` : la question en anglais, quand l'appareil la donne.
    `guess` : le sujet d'une question qui ne le nomme pas (« Comment limiter
    ma perte si le cours chute pendant que je dors ? »), d'après les cours du
    bot, ou None. Ce que vous dites de vous reste alors sur ce PC : seul le nom
    du sujet est cherché."""
    text = plain(question)
    ours = bool(BOT.search(text) or YOURS.search(text))
    rows = [] if ours else _rows(question, ctx)
    topics = _subjects(question, rows)[:1 if ours else SUBJECTS]
    if not topics:
        name = next((STUDIED[t] for t in list(local.get("topics") or [])[:2] if t in STUDIED), "")
        known = cursus.called(name) if name and not ours else None
        topics = [known] if known else []
    if not rows and STATE.search(text):
        return NOTHING
    if not topics:
        best = (list(local.get("topics") or []) or [""])[0]
        told = bool(BOT.search(text)) or asks_what(question) or (best in FACT_TOPICS and (ours or best not in OF_TRADING))
        meant = guess(question) if guess is not None and not told else None
        if meant is None:
            return Plan([] if ours else _free(question, hint), [])
        if ours:
            return Plan([meant.theme()], [meant], guessed=True)
        words = _words(_left(question, [meant], []), bool(hint))
        return Plan([meant.theme()._replace(nature="question", question=question, words=words)], [meant], guessed=True)
    left = [] if ours else _left(question, topics, rows)
    main = topics[0].theme()
    if len(topics) == 1 and not [w for w in left if not _first(w)]:        # « Le RSI est-il fiable ? » : ses limites d'abord
        return Plan([main._replace(first=_first(question))], topics)
    kind = ("rapport" if len(topics) > 1 else "question") + ("_valeur" if any(t.nature == "valeur" for t in topics) else "")
    asked = main._replace(nature=kind, question=question, words=_words(left, bool(hint)), others=tuple((t.fr, t.en) for t in topics[1:]),
                          values=tuple(t.value for t in topics))
    if len(topics) == 1:
        return Plan([asked], topics)
    looks = [t.theme()._replace(nature="apercu_valeur" if t.nature == "valeur" else "apercu") for t in topics]
    return Plan([asked, *looks], topics)


def _free(question: str, hint: str) -> List[Theme]:
    """Une question dont aucun sujet n'est connu : ce qu'elle nomme (« C'est
    quoi un livret A ? »), sinon ses mots."""
    name = _phrase(question) if asks_what(question) else ""
    if name and content(name):
        return [Theme(name, _phrase(hint) or _english(name))]
    name = to_search(question)
    if len(name.split()) < 2:
        return [Theme(name, to_search(hint) or _english(name))] if name else []
    mine = _flat([name])
    words = _words([w for w in _left(question, [], []) if w.rstrip("s") not in mine], bool(hint))
    return [Theme(name, to_search(hint) or _english(name), nature="question", question=question, words=words, loose=True)]


def _english(words: str) -> str:
    """Des mots libres en anglais quand la table les connaît tous, sinon ""
    (l'encyclopédie ou le modèle local donneront leur nom)."""
    said, unknown = anglais.sentence(words)
    return "" if unknown else " ".join(said)


def taught(planned: Plan) -> Optional[cursus.Topic]:
    """Le sujet que cette enquête peut enseigner au bot : le sien, quand elle
    porte sur lui seul et le nomme ; None sinon."""
    return planned.topics[0] if len(planned.topics) == 1 and not planned.guessed else None
