"""Le sujet d'une question, et ce qui en parle vraiment : une seule règle pour
tout ce que Rachelle cite (passages de la bibliothèque, pages du web, vidéos,
actualités). Sans elle, « Pourquoi le bot attend ? » citait l'album « Satan
attend », et « C'est quoi un ETF ? » la compagnie aérienne ETF Airways.
"""

from __future__ import annotations

import re
from typing import List, Set, Tuple

from trendguard import documents

from .rachelle_commun import plain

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
# Une question qui demande ce qu'est une chose, ou comment s'en servir.
ASKED = re.compile(
    r"\b(?:c est quoi|c quoi|qu est ce|quest ce|definition|definis|definir|signifie|veut dire|explique\w*|parle moi|"
    r"parlez moi|analyse\w*|qui est|c est qui|connais|sais tu|penses tu|pensez vous|a quoi (?:ca )?sert|que f(?:ait|ont)|"
    r"en quoi consiste|comment|"
    r"avantages?|inconvenients?|roles?|differences?|invente\w*|cree\w*|fonde\w*|what is|what s|what are|who is|define|"
    r"what do(?:es)? .*(?:mean|do)|"
    r"meaning|explain|tell me|think of|how|advantages?|drawbacks?|meilleure?s?|best|invented|created)\b")
# Le mot de tous les jours pour une cryptomonnaie : « le marché crypto » se lit dans « Cryptomonnaie ».
SAME = dict.fromkeys(("cryptomonnaie", "cryptoactif", "cryptodevise", "cryptocurrency", "cryptocurrencie"), "crypto")
LISTS = re.compile(r"(?:listes?|lists?)\b")     # « Liste des pays par PIB » ne dit pas ce qu'est le PIB
ARTICLES = frozenset("le la les l un une des du de d au aux the a an of".split())
SEARCH_WORDS = 5               # mots cherchés sur le web pour une question, au plus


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


def _asked(text: str) -> bool:
    """Demande-t-on ce qu'est la chose (« C'est quoi… ? », ou le mot seul) ?
    `text` : la question ramenée à sa forme simple (`plain`)."""
    return bool(ASKED.search(text)) or len([t for t in text.split() if t not in ARTICLES]) == 1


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


def _spells(title: str, word: str) -> bool:
    """Les initiales d'un titre épellent-elles ce sigle ? « Fear of missing
    out » : FOMO ; « Offre publique d'achat » : OPA (articles retirés)."""
    said = plain(title).split()
    return len(word) > 2 and word in ("".join(w[0] for w in said), "".join(w[0] for w in said if w not in ARTICLES))


def to_search(question: str) -> str:
    """Ce que l'on cherche sur le web pour une question : les mots de son
    sujet, tels qu'elle les écrit ; "" quand le web n'a rien à en dire. Le
    bot n'y est jamais cherché (ses faits répondent), ni ce qui est à vous
    (« mon argent est-il en sécurité ? ») ; un sujet d'un seul mot, seulement
    si l'on demande ce qu'il est."""
    text = plain(question)
    names = set(subject(question)) - set(documents.words(" ".join(YOURS.findall(text))))
    if not names or BOT.search(text) or (len(names) == 1 and not _asked(text)):
        return ""
    wanted = _full_name(question)
    written = [t for t in re.findall(r"\w{3,}", _said(question)) if wanted & set(documents.words(t))]
    return " ".join(list(dict.fromkeys(written))[:SEARCH_WORDS])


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
    exact |= alone and any(_spells(title, name) for name in names)
    if alone:
        both = _names(question)
        enough = full <= said and (not both or bool(both & _side_by_side(f"{title} {text}")))
    else:
        enough = len(names & said) >= max(2, (len(names) + 1) // 2)
    money = len((words & FINANCE) - set(subjects)) >= 2
    if exact and (money or len(full) > 1):                                       # « Win rate » : sans un mot de finance
        return 3
    if money and (enough or (named and named <= names and not alone)):
        return 2
    return int(exact and _asked(asked) if alone else enough)
