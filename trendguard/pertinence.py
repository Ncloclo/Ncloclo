"""Le sujet d'une question, et ce qui en parle vraiment : une seule règle pour
tout ce que Rachelle cite et tout ce que le bot étudie (passages de la
bibliothèque, pages du web, vidéos, actualités). Sans elle, « Pourquoi le bot attend ? » citait l'album « Satan
attend », et « C'est quoi un ETF ? » la compagnie aérienne ETF Airways.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, List, Optional, Set, Tuple

from . import documents
from .texte import a_plat, plain

# Mots trop généraux pour qu'une question dise quelque chose (« bot », « faire »…).
GENERIC = frozenset(documents.words(
    "bot rachelle peux peut pouvez faire fais dire dis donne donner moi toi quoi aujourd hui moment explique "
    "expliquer parle parler sais savoir veux voudrais aimerais merci bonjour question reponse chose choses "
    "tell explain please know"))

# Mots d'un geste, d'une demande, d'un moment ou d'une quantité : ils disent ce
# que l'on veut savoir, jamais de quoi l'on parle (« attend », « combien »…).
NO_SUBJECT = GENERIC | frozenset(documents.words(
    # gestes
    "acheter achete achetes achetez achetent achetera acheterait vendre vend vends vendez vendent vendra vendu "
    "vendus vendue attendre attend attends attendez attendent perdre perd perds perdez perdent perdu gagner gagne "
    "gagnes gagnez gagnent repondre repond reponds repondez aider aide aides aidez prendre prend prends prenez "
    "passer passe passes mettre met mets mettez vais vas vont allez vient viens dois doit devez doivent devrais "
    "devrait devrions faut faudrait veut voulez peuvent pourrais pourrait sait savez voir vois voit voyez montrer "
    "montre montres montrez regarder regarde lire lis lit chercher cherche trouver trouve utiliser utilise utilisez "
    "fonctionner fonctionne fonctionnent apprendre apprend apprends comprendre comprend comprends resumer resume "
    "analyser analyse analysez comparer compare verifier verifie arreter arrete connecter connecte connectee "
    "monter monte montent inventer invente inventee inventes inventees creer cree creee crees creees fonder fonde "
    "fondee influencer influence influencent influer influe influent affecter affecte affectent impacter impacte "
    "impactent investir investis investit investissez proteger protege eviter evite choisir choisis choisit "
    "commencer commence debuter debute ouvrir ouvre ouvrent fermer ferme ferment "
    "connectees lancer lance servir sert valoir vaut valent couter coute coutent dormir dort penser pense penses "
    "pensez buy buys buying bought sell sells selling sold wait waits waiting lose loses losing lost win wins "
    "winning won work works working worked get gets getting got give show help make makes made take takes does did "
    "done doing should could would may might must let think need mean means invent invented create created invest "
    "affect affects start "
    # demandes
    "definition definir definis signifie signifier exemple exemples detail details complet complete precis precise "
    "avantage avantages inconvenient inconvenients role roles difference differences calcul calcule calculer "
    "calculee fonctionnement advantage advantages drawback drawbacks calculate calculated calculation "
    "approfondi approfondie simplement exactement vraiment seulement besoin plait salut bonsoir coucou avis "
    "actualite actualites nouvelle nouvelles meaning example examples news "
    # moments
    "hier demain maintenant semaine semaines mois jour jours journee nuit matin soir soiree annee annees heure "
    "heures minute minutes prochain prochaine prochains prochaines dernier derniere derniers dernieres depuis debut "
    "longtemps encore toujours jamais deja bientot apres avant pendant temps fois time now today yesterday tomorrow week "
    "month year day night morning evening next last since ago ever never always already soon again "
    # quantités et jugements
    "combien rien beaucoup peu trop moins tres bien mal meilleur meilleure meilleurs meilleures mieux pire seul "
    "seule surs sure sures nothing anything something much many more most less very good bad best better worst only "
    "just "
    # petits mots
    "fait faits faite font ont suis avez avons aurait serait sera seront etait sans entre vers autre autres meme memes "
    "aucun aucune quelque quelques chaque plusieurs cela celui celle ceux lequel laquelle lesquels dont ici also "
    "there here about than then them they their she him her his our who whom whose which when where want"))

# Ceux qui entrent aussi dans le nom d'une notion, quand ils touchent son sujet
# (« analyse technique », « take profit », « proof of work », mais « une analyse
# du pétrole » parle du pétrole) : ils se cherchent alors avec lui.
PARTS = frozenset(documents.words("analyse sure sures day time take work mean buy sell win"))

# Vocabulaire de la finance, des marchés et des cryptos : un texte qui n'en
# parle pas ne répond pas à une question d'un seul mot (« RSI » ramenait un
# livre d'assembleur, où RSI est un registre du processeur). Jamais un mot que
# dit aussi l'informatique (« return », « index », « order », « support »…).
FINANCE = frozenset(documents.words(
    "prix cours marche marches trading trader bourse bourses boursier boursiere boursiers boursieres action actions "
    "actionnaire actionnaires crypto cryptos cryptomonnaie cryptomonnaies bitcoin btc ethereum eth binance usdt "
    "dollar dollars euro euros devise devises monnaie monnaies monetaire monetaires taux inflation banque banques "
    "finance financier financiere financiers financieres economie economique economiques investir investissement "
    "investissements investisseur investisseurs portefeuille portefeuilles risque risques rendement rendements "
    "volatilite moyenne moyennes indicateur indicateurs oscillateur tendance tendances achat "
    "achats vente ventes acheter vendre ordre ordres transaction transactions capital gain "
    "gains perte pertes profit benefice dividende obligation obligations indice indices volume liquidite spread "
    "levier marge futures options petrole matieres premieres forex stablecoin halving blockchain token jeton jetons "
    "minage staking defi exchange courtier broker cotation cotations speculation speculatif speculative surachat "
    "survente momentum chandelier bougie bougies cloture haussier baissier hausse baisse krach "
    "capitalisation dominance strategie backtest drawdown sharpe allocation diversification arbitrage market "
    "price stock stocks trade trend fund asset risk volatility portfolio investment investor "
    "investors investing bond equity rate currency currencies cryptocurrency cryptocurrencies mining financial "
    "economic economics economy monetary securities shareholder shareholders bull bear buy sell loss indicator regime "
    "brvm"))

# Le verbe qui pose la question, jamais un mot de son sujet : « comment marche » (pas « marché »), « how does … work »
# (mais « proof of work »), « how to buy » (mais « buy and hold »), « what does … mean » (mais « mean reversion »).
ITS_VERB = re.compile(r"\bcomment march(?:e|ent)\b|\b(?:[cç]a|cela) marche\b|(?<!of )\bworks?\b|"
                      r"(?<=\bto )(?:buy|sell)\b|(?<=\bi )(?:buy|sell)\b", re.I)
DOES_MEAN = re.compile(r"\b(what do(?:es)?\b.*)\bmean\b", re.I | re.S)
BOT = re.compile(r"\b(?:bot|rachelle|trendguard|tg|panneau|panel)\b")          # « tg » : un réglage, TG_UNIVERSE
YOURS = re.compile(r"\b(?:mon|ma|mes|my|mine)\b(?: (\w+))?")                    # et ce qui est à vous : « mon argent »
# Une question qui demande ce qu'est une chose…
WHAT_IS = (r"c est quoi|c quoi|qu est ce|quest ce|definition|definis|definir|signifie|veut dire|explique\w*|parle moi|"
           r"parlez moi|qui est|c est qui|en quoi consiste|what is|what s|what are|who is|define|what do(?:es)? .*mean|"
           r"meaning|explain|tell me")
DEFINE = re.compile(rf"\b(?:{WHAT_IS})\b")
OTHERWISE = re.compile(r"\b(?:pourquoi|comment|why|how|qu est ce qui|what is happening|what s happening)\b")
# … ou comment s'en servir, ce qu'elle vaut, d'où elle vient.
ASKED = re.compile(
    rf"\b(?:{WHAT_IS}|analyse\w*|connais|sais tu|penses tu|pensez vous|a quoi (?:ca )?sert|que f(?:ait|ont)|comment|"
    r"avantages?|inconvenients?|roles?|differences?|invente\w*|cree\w*|fonde\w*|what do(?:es)? .*do|think of|how|"
    r"advantages?|drawbacks?|meilleure?s?|best|invented|created)\b")
# Le mot de tous les jours pour une cryptomonnaie : « le marché crypto » se lit dans « Cryptomonnaie ».
SAME = dict.fromkeys(("cryptomonnaie", "cryptoactif", "cryptodevise", "cryptocurrency", "cryptocurrencie"), "crypto")
LISTS = re.compile(r"(?:listes?|lists?)\b")     # « Liste des pays par PIB » ne dit pas ce qu'est le PIB
ARTICLES = frozenset("le la les l un une des du de d au aux the a an of".split())
LINKS = ARTICLES | frozenset("et and en in".split())                          # les petits mots, absents d'un sigle
# Un mot des marchés : sans aucun, un sigle peut en cacher un autre (« RSI » est aussi un trouble musculaire).
MARKETS = frozenset(documents.words(
    "trading trader traders trade trades bourse bourses boursier boursiere crypto cryptomonnaie bitcoin forex devise devises marche "
    "marches prix obligation obligations actionnaire investisseur investisseurs investissement portefeuille financier financiers "
    "finance financial market markets stock stocks price prices investor investors investment portfolio currency currencies bond bonds "
    "broker hedge"))
# « Or » : trop court pour compter comme un mot, et une conjonction (« or, le cours… », « stock or bond »).
GOLD = re.compile(r"\b[ld]['’]\s?or\b|\ben or\b", re.I)
SEARCH_WORDS = 5               # mots cherchés sur le web pour une question, au plus
# Ce que dit une phrase qui définit : « est un… », « désigne », « is, in finance, a… » ; et ce qui peut précéder la chose
# définie : ses autres noms entre parenthèses, « En bourse, … », « Le terme… » ; pas une date (« En 2016, les ETF
# représentent… » dit un chiffre, pas ce qu'ils sont).
IS_A = re.compile(r"\b(?:(?:est|sont|is|are)(?:\s*,[^,]{1,60},)?\s+(?:(?:un|une|le|la|l|les|des|du|a|an|the|one|ce)\b|"
                  r"(?:defini|considere|define|considered)\w*)|designe\w*|signifie\w*|consiste\w*|correspond\w*|"
                  r"represente\w*|mesure\w*|means?|refers?|denotes?|describes?|consists?|measures?)\b")
BEFORE_IT = re.compile(r"\([^)]*\)|^\W*(?:en|dans|in|on|sur)\b[^,\d]{0,60},|\b(?:terme|mot|sigle|acronyme|expression|notion|"
                       r"term|word|acronym)\b")


def content(text: str) -> List[str]:
    """Les mots d'une question qui disent quelque chose (mots généraux
    retirés) : sans aucun, elle n'est pas approfondie."""
    return [w for w in documents.words(text) if w not in GENERIC]


def _said(question: str) -> str:
    """La question sans le verbe qui la pose."""
    return DOES_MEAN.sub(r"\1", ITS_VERB.sub(" ", question))


def subject(question: str) -> List[str]:
    """Les mots qui nomment le sujet d'une question (jamais un nombre) ; aucun
    pour « Pourquoi le bot attend ? »."""
    words = documents.words(_said(question))
    return [w for w in dict.fromkeys(words) if w not in NO_SUBJECT and not w.isdigit()]


def _alone(text: str) -> bool:
    """Un mot seul (« Inflation ») : on demande ce qu'il est."""
    return len([t for t in text.split() if t not in ARTICLES]) == 1


def asks_about(question: str) -> bool:
    """La question porte-t-elle sur une chose (ce qu'elle est, comment s'en
    servir), et non sur ce qui se passe en ce moment ?"""
    text = plain(question)
    return bool(ASKED.search(text)) or _alone(text)


def asks_what(question: str) -> bool:
    """Attend-elle une définition (« C'est quoi… ? », ou le mot seul) ?
    « Comment acheter une action ? » attend autre chose."""
    text = plain(question)
    return (bool(DEFINE.search(text)) or _alone(text)) and not OTHERWISE.search(text)


def _side_by_side(text: str) -> Set[Tuple[str, str]]:
    """Les mots qui se suivent (« proof of work » : « proof work »)."""
    said = [w for w in plain(text).split() if w not in ("of", "and")]
    return set(zip(said, said[1:]))


def _names(question: str) -> Set[Tuple[str, str]]:
    """Les noms de deux mots que forment le sujet et ce qui le complète
    (`PARTS`) : « take profit »."""
    names = set(subject(question))
    return {pair for pair in _side_by_side(_said(question)) if names & set(pair) and PARTS & set(pair)}


def _full_name(question: str) -> Set[str]:
    """Les mots du sujet et ceux qui complètent son nom."""
    return set(subject(question)) | {w for pair in _names(question) for w in pair if w in PARTS}


def _roots(text: str) -> Set[str]:
    """Les mots d'un texte sans leur pluriel : « action » et « actions » se
    valent, comme « crypto » et « cryptomonnaie » (`SAME`)."""
    return {SAME.get(r, r) for r in (w.rstrip("s") or w for w in documents.words(text))}


def initials(name: str) -> Set[str]:
    """Les sigles possibles d'un nom, de trois lettres au moins, avec et sans
    ses petits mots : « Fear of missing out » : FOMO ; « Offre publique
    d'achat » : OPA."""
    said = re.findall(r"[a-z0-9]+", a_plat(name))
    both = ("".join(w[0] for w in said), "".join(w[0] for w in said if w not in LINKS))
    return {s.upper() for s in both if len(s) > 2}


def to_search(question: str) -> str:
    """Ce que l'on cherche sur le web pour une question : les mots de son
    sujet, tels qu'elle les écrit ; "" quand le web n'a rien à en dire. Le
    bot n'y est jamais cherché (ses faits répondent), ni ce qui est à vous
    (« mon argent est-il en sécurité ? ») ; un sujet d'un seul mot, seulement
    si l'on demande ce qu'il est."""
    text = plain(question)
    names = set(subject(question)) - set(documents.words(" ".join(YOURS.findall(text))))
    if not names or BOT.search(text) or (len(names) == 1 and not asks_about(text)):
        return ""
    wanted = _full_name(question)
    written = [t for t in re.findall(r"\w{3,}", _said(question)) if wanted & set(documents.words(t))]
    return " ".join(list(dict.fromkeys(written))[:SEARCH_WORDS])


def _enough(names: Set[str], said: Set[str]) -> bool:
    """Assez de mots du sujet : le sien, s'il n'en a qu'un, sinon la moitié,
    deux au moins."""
    return len(names & said) >= min(len(names), max(2, (len(names) + 1) // 2)) > 0


def covered(question: str, text: str) -> Optional[float]:
    """La part du sujet d'une question dont un texte parle ; None quand elle
    n'en nomme aucun (« Pourquoi le bot n'achète pas ? ») : rien à mesurer."""
    names = _roots(" ".join(subject(question)))
    return len(names & _roots(text)) / len(names) if names else None


def shared(question: str, text: str) -> int:
    """Combien de mots de la question ce texte reprend."""
    return len(_roots(" ".join(content(question))) & _roots(text))


def speaks_of(question: str, text: str) -> bool:
    """Ce texte nomme-t-il le sujet de la question ?"""
    return _enough(_roots(" ".join(_full_name(question))), _roots(text))


def _says(name: str, text: str) -> bool:
    """`speaks_of`, et un nom de deux mots s'y lit d'un seul tenant : « carry
    trade », jamais « carry-along trade »."""
    names = _roots(name)
    if not names and plain(name) == "or":
        return bool(GOLD.search(text))
    if len(names) != 2:
        return speaks_of(name, text)
    said = [SAME.get(r, r) for r in (w.rstrip("s") or w for w in documents.words(text))]
    return any({a, b} == names for a, b in zip(said, said[1:]))


def _spelt(short: str, text: str) -> List[str]:
    """Ce qu'un sigle veut dire dans un texte, là où il l'épelle :
    « repetitive strain injury (RSI) », « RSI (relative strength index) »."""
    out = [said for said in re.findall(rf"\b{short}s?\s*\(([^()]{{5,80}})\)", text) if short in initials(said)]
    for m in re.finditer(rf"\(\s*{short}s?\s*\)", text):
        said = text[max(0, m.start() - 120):m.start()].split()
        out += next(([" ".join(said[-k:])] for k in range(2, min(len(said), 8) + 1) if short in initials(" ".join(said[-k:]))), [])
    return out


class Named:
    """Ce qui nomme un sujet dans une source : son nom, dans chacune de ses
    langues, et son sigle (« RSI »), quand la source parle des marchés et ne
    l'épelle pas autrement (« repetitive strain injury (RSI) »). `loose` : des
    mots libres (« devenir trader »), qui comptent même loin l'un de l'autre."""

    def __init__(self, names: Iterable[str], source: str, loose: bool = False):
        self.names = tuple(n for n in dict.fromkeys(names) if n)
        self._says = speaks_of if loose else _says
        self.short: List[str] = []
        for s in sorted({s for n in self.names for s in initials(n)}) if MARKETS & set(documents.words(source)) else ():
            spelt = _spelt(s, source)
            if not spelt or any(_roots(n) <= _roots(x) for x in spelt for n in self.names):
                self.short.append(s)
        inner = ("".join(c if k in (0, len(s) - 1) else f"[{c}{c.lower()}]" for k, c in enumerate(s)) for s in self.short)
        self._short = re.compile(rf"\b(?:{'|'.join(inner)})s?\b") if self.short else None                          # « VaR », « PoW »

    def by_initials(self, text: str) -> bool:
        """Ce texte de la source dit-il le sigle du sujet ?"""
        return self._short is not None and bool(self._short.search(text))

    def within(self, text: str) -> bool:
        """Ce texte de la source nomme-t-il le sujet ?"""
        return self.by_initials(text) or any(self._says(n, text) for n in self.names)

    def defined_by(self, sentence: str) -> bool:
        """Cette phrase de la source dit-elle ce qu'il est (`defines`) ?"""
        return any(defines(n, sentence) for n in (*self.names, *self.short))


def tells_of(name: str, text: str) -> bool:
    """Ce texte nomme-t-il ce sujet, par son nom ou par son sigle ?"""
    return Named((name,), text).within(text)


def defines(question: str, sentence: str) -> bool:
    """Cette phrase dit-elle ce qu'est le sujet de la question ? « Un fonds
    négocié en bourse (ETF) est un fonds… » pour « ETF », jamais
    « L'inconvénient d'un ETF est le risque… »."""
    names = _roots(" ".join(_full_name(question)))
    flat = "".join(unicodedata.normalize("NFD", c)[0] for c in sentence).lower()       # même longueur, sans accents
    verb = IS_A.search(flat)
    if not names or verb is None:
        return False
    head = flat[:verb.start()]
    said = documents.words(BEFORE_IT.sub(" ", head))
    return names <= _roots(" ".join(re.findall(r"\((.*?)\)", head))) or _enough(names, _roots(" ".join(said[:len(names)])))


def closeness(question: str, text: str, title: str = "") -> int:
    """À quel point un texte parle du sujet d'une question :
    3 : son titre est ce sujet, ou ce que dit son sigle (« Produit intérieur
        brut » : PIB) ; d'un seul mot, s'il parle aussi de finance ;
    2 : il parle de ce sujet et de finance (deux mots du domaine au moins) ;
    1 : il parle de ce sujet hors de la finance ;
    0 : il n'en parle pas.
    Il doit reprendre la moitié des mots du sujet, deux au moins (ou, s'il
    parle de finance, avoir pour titre une partie du sujet : « Volatilité »).
    Pour un sujet d'un seul mot, il lui faut son nom complet (« take profit »
    n'est pas « profit », ni « take » et « profit » loin l'un de l'autre), et
    le mot ne suffit pas (« bugs » ramenait un livre de piratage, « image » un
    contrat d'assurance) : il faut aussi la finance, ou un titre qui soit la
    chose demandée (« Omelette », mais pour « pip » ni la navigatrice « Pip
    Hare » ni « Pip (gestionnaire de paquets) »). Une page qui n'est qu'une
    liste ne répond à rien, sauf si l'on demande une liste."""
    subjects, asked = subject(question), plain(question)
    names, full = _roots(" ".join(subjects)), _roots(" ".join(_full_name(question)))
    alone = len(names) == 1
    if not names or (alone and (BOT.search(asked) or YOURS.search(asked))):
        return 0
    if LISTS.match(plain(title)) and not LISTS.search(asked):
        return 0
    words, said = set(documents.words(f"{title} {text}")), _roots(f"{title} {text}")
    named = _roots(re.sub(r"\(.*?\)", " ", title))
    field = set(documents.words(" ".join(re.findall(r"\((.*?)\)", title))))       # « Action (finance) »
    exact = named == full and (not field or bool(field & FINANCE))               # jamais « Action (enseigne) »
    exact |= alone and any(name.upper() in initials(title) for name in names)
    if alone:
        both = _names(question)
        enough = full <= said and (not both or bool(both & _side_by_side(f"{title} {text}")))
    else:
        enough = _enough(names, said)
    money = len((words & FINANCE) - set(subjects)) >= 2
    if exact and (money or len(full) > 1):                                       # « Win rate » : sans un mot de finance
        return 3
    if money and (enough or (named and named <= names and not alone)):
        return 2
    return int(exact and asks_about(asked) if alone else enough)
