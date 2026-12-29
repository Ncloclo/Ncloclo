"""Le sujet d'une question, et ce qui en parle vraiment : une seule règle pour
tout ce que Rachelle cite et tout ce que le bot étudie (passages de la
bibliothèque, pages du web, vidéos, actualités). Sans elle, « Pourquoi le bot attend ? » citait l'album « Satan
attend », et « C'est quoi un ETF ? » la compagnie aérienne ETF Airways.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import AbstractSet, Iterable, List, Optional, Pattern, Set, Tuple

from . import documents
from .texte import a_plat, a_plat_ponctue, plain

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
# « Or » : trop court pour compter comme un mot, et une conjonction (« or, le cours… », « stock or bond ») ; « maïs » en
# est une aussi, sans son tréma (« Pour aller plus loin : Maïs », proposé à tout propos le 29/12/2026) ; « l'argent déposé
# à la banque » n'est pas le métal.
GOLD = re.compile(r"\b[ld]['’]\s?or\b|\ben or\b", re.I)
SILVER = re.compile(r"\bargent[- ]métal\b|\b(?:cours|prix|onces?|lingots?|mines?|marché) (?:de l['’]|d['’])\s?argent\b|\bor et (?:de |d['’]|l['’])?\s?argent\b|"
                    r"\bargent \(métal\)|\bsilver\b", re.I)
SPELT = {"or": GOLD, "mais": re.compile(r"\bmaïs\b", re.I), "argent": SILVER}
SEARCH_WORDS = 5               # mots cherchés sur le web pour une question, au plus
CORE = 4                       # mots d'une définition à partir desquels elle dit le sens d'un nom
FAR = 5                        # mots entre une chose et le verbe qui la définit, au plus
APPOSED = re.compile(r",[^,]{1,120},")                                        # « le carry trade, sans autre précision, désigne… »
# Des mots de tous les sujets : deux textes qui ne partagent qu'eux ne parlent pas de la même chose.
EVERYWHERE = frozenset(documents.words(
    "above according actual actually additional addition against all allow almost along already alternative although always among amount analysis "
    "another any application applied apply approach around article aspect associated author available away back based basic because become before "
    "behavior being below benefit between beyond both break but call called cannot case cause central certain change characteristic claim clear close "
    "code combination come common compared complete concept condition consider consistent construction context control correct cost current data day "
    "decision default define depending described design despite determine develop different direct discuss does down due during dynamic each early "
    "effect either element empirical end enough entire equal especially estimate even event ever every evidence evolution examine example except "
    "existing expect experience explain extensive external face fact factor feature few final find finding first focus following form found framework "
    "free frequently from full function further future general generate get given giving good great group grow had hand happen hard has having help "
    "here high higher history hold however huge idea impact implement important improve include including increase increasing independent indicate "
    "individual information initial instance instead interesting introduce issue its itself keep key kind know known lack large last later lead least "
    "less let level like likely limit limited line list little local long look low lower made main maintain major make many mean measure meet method "
    "might model modern moment month more most move movement much multiple must nature near necessary need new next non nor not number object observe "
    "obtain occur off offer often old one online only open operation optimal order original other our outcome output over overall own paper part "
    "participant particular past pattern pay people per performance perhaps period person perspective place plan platform play point policy popular "
    "possible potential practice present previous primary problem process produce product project proper propose provide public purpose put quality "
    "question quickly range rather real reason recent reduce refer reference region relation relationship relative remain report require research "
    "resource respect result reveal right role rule run same sample say second section see seem select sense separate series service set several shall "
    "short should show side significant similar simple since single site situation size small social some something source special specific stage "
    "standard start state step still strong structure study subject such sufficient suggest support system take target technique technology term test "
    "than their them then theory there therefore these they thing think third this those though three through thus time together tool top topic total "
    "toward traditional true try turn two type typical under understand understanding unique unit until upon use used useful user using usually "
    "value variable variation various very view want way week well were what when where whether which while who whole wide widely will within without "
    "word work world would wrong year yet "
    "activite ailleurs ajout alors annee apres assez aucun aujourd aussi autant autour autre avant avantage base besoin bien but cadre caractere cas "
    "cause celle celui cependant certain chacun chaque chose circonstance clair combien comme comment concerne condition contexte contre cours courant "
    "date debut deja demande dernier description deux different difficile dire direct dispose divers document domaine donner dont duree effet element "
    "elle encore enfin ensemble ensuite entre equipe espace etape etat etude evolution exemple existe exterieur facile facon faible faire fin fois "
    "fonction fond force forme fort general genre grand groupe habituel haut histoire homme idee important indique information interieur issue jour "
    "jusqu juste ligne limite liste local long lors maintenant maison maniere matiere meilleur meme mesure methode mettre mieux mise mode modele "
    "moins mois moment monde montre moyen nature necessaire niveau nom nombre nombreux nouveau objectif objet obtenir occasion offre operation "
    "organisation origine outil ouvert page parce parfois parmi part particulier partie partir passe pays pendant periode permet personne petit peu "
    "place plan plein plupart plusieurs plutot point position possible pourtant pouvoir pratique premier presence present presque principal principe "
    "probleme processus produit programme projet propos propre public puis qualite question raison rapide rapport reel reference regle relation reponse "
    "reste resultat role sans second selon semble sens sera serie seul seulement simple site situation social soit solution sorte source souvent "
    "suite suivant sujet systeme technique temps tenir terme titre total toujours tout travail tres trois trouver type unique utilise utilisation "
    "valeur vers vie voir vrai zone"))
# Ce que dit une phrase qui définit : « est un… », « désigne », « is, in finance, a… » ; et ce qui peut précéder la chose
# définie : ses autres noms entre parenthèses, « En bourse, … », « Le terme… » ; pas une date (« En 2016, les ETF
# représentent… » dit un chiffre, pas ce qu'ils sont).
# « Beating a stock market index is a zero-sum game », « Acheter une obligation est… » : une action, pas la chose.
DOING = re.compile(r"(\w+(?:ing|er|ir|re)) (?:an?|the|your|my|in|on|with|from|un|une|le|la|les|des|dans|en|sur|avec)\b")
IS_A = re.compile(r"\b(?:(?:est|sont|is|are)(?:\s*,[^,]{1,60},)?\s+(?:(?:un|une|le|la|l|les|des|du|a|an|the|one|ce)\b|"
                  r"(?:defini|considere|define|considered|connue?s? comme|known as|(?:examined|described|understood|viewed|seen|regarded) as)\w*)|"
                  r"designe\w*|signifie\w*|consiste\w*|correspond\w*|"
                  r"(?<!est )(?<!sont )(?<!ete )(?<!etre )represente(?:nt)?|mesure\w*|means?|refers?|denotes?|describes?|consists?|measures?)\b")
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


@lru_cache(maxsize=512)
def _exact(name: str) -> Optional[Pattern[str]]:
    """Un nom que distingue un mot d'une ou deux lettres (« livret A »,
    « S&P 500 », « M2 », « étalon-or ») se lit tel quel, ses capitales
    comprises ; None : les autres noms. « Livret » seul citait un opéra."""
    said = re.findall(r"\w+", name)
    short = [w for w in said if len(w) < 3 and not w.isdigit() and (w.isupper() or (w.lower() == "or" and len(said) > 1))]
    if not short or len(documents.words(name)) > 1:
        return None
    parts = [w if w in short and w.lower() != "or" else f"(?i:{w})s?" for w in said]
    return re.compile(r"\b" + r"[\W_]{0,3}".join(parts) + r"\b(?!['’]\w)")


def _says(name: str, text: str) -> bool:
    """`speaks_of`, et un nom de deux mots s'y lit d'un seul tenant : « carry
    trade », jamais « carry-along trade » ; un nom court, tel quel."""
    exact = SPELT.get(plain(name)) or _exact(name)
    if exact is not None:
        return bool(exact.search(text))
    names = _roots(name)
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
    flat = a_plat_ponctue(sentence)
    verb = IS_A.search(flat)
    if not names or verb is None:
        return False
    head, doing = flat[:verb.start()], DOING.match(flat)
    if doing and not _roots(doing.group(1)) & names:
        return False
    said = documents.words(BEFORE_IT.sub(" ", head))
    if len(set(documents.words(APPOSED.sub(" ", BEFORE_IT.sub(" ", head))))) > len(names) + FAR:
        return False                                     # « Apple a présenté en 2016 un iPhone dont le nom est… »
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


def around(name: str, text: str) -> Set[str]:
    """Les mots qui entourent un sujet dans un texte qui l'explique : ni les
    siens (« stake » pour « staking »), ni ceux de tous les sujets."""
    stems = {r[:4] for r in _roots(name)}
    general = {w.rstrip("s") for w in EVERYWHERE | NO_SUBJECT}
    return {r for r in _roots(text) if r[:4] not in stems and r not in general and not r.isdigit()}


def same_sense(name: str, text: str, known: AbstractSet[str], core: AbstractSet[str] = frozenset()) -> bool:
    """Ce texte emploie-t-il ce nom dans le sens de l'encyclopédie, dont voici
    les mots (`around`) ? Il en partage deux, un seul s'il est court, dont un de
    la finance, et un de ceux qui la définissent (`core` : ses premières
    phrases). Le « staking » des ateliers de rivetage et l'« ordre stop-loss »
    des assureurs, une relation entre deux risques, étaient cités avec ceux des
    marchés (29/12/2026)."""
    mine = around(name, text)
    both = mine & known
    if len(core) >= CORE and not mine & core:
        return False
    return len(both) >= (1 if len(mine) <= 12 else 2) and any(b in FINANCE or f"{b}s" in FINANCE for b in both)
