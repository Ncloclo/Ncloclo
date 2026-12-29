"""
Les questions de l'enquête (docs/RECHERCHE_APPROFONDIE.md) : ce que le bot se
demande sur un sujet, et à quoi se reconnaît, en français et en anglais, une
phrase qui y répond (enquete.py). Des mots, aucune IA.

    Facet     une question : son titre, les sections d'un article et les mots
              qui y répondent, les sources qui y répondent par nature
    FACETS    les questions d'un sujet, selon ce qu'il est et ce que l'on
              demande
    PRICES    d'une valeur, on veut savoir ce que fait son cours : les mots qui
              en parlent, section par section
    UP, DOWN, CONTRAST, BECAUSE, TIED    ce qui relie deux sujets
    VARIES    ce qui fait bouger un cours, et non ce qui l'entoure
    DIFFERS   ce qui les distingue : une question qui compare n'attend que cela
    ANNOUNCES une phrase qui promet une explication ne la donne pas ; ni une
              étude qui dit ce qu'elle fait (PLANS) sans dire ce qu'elle trouve
              (FINDS) ; TECHNICAL : les mots que seul un spécialiste comprend
    dated, ancient    un fait daté, d'un autre siècle, raconte l'histoire

Chaque règle vient d'une vraie page citée à tort le 29/12/2026 : la « limite »
de taille d'un bloc parmi les risques du bitcoin, l'introduction du café en
Europe pour dire ce qu'il est, un ordre « stop-loss » pris pour une perte.
"""

from __future__ import annotations

import re
from typing import Dict, NamedTuple, Pattern, Tuple


class Facet(NamedTuple):
    """Une question que le bot se pose sur un sujet."""
    id: str
    title: Tuple[str, str]     # français, anglais
    ask: Tuple[str, str]       # la question ; {x} : le sujet
    heads: Pattern[str]        # les titres de section qui y répondent
    cues: Pattern[str]         # les mots d'une phrase qui y répond
    hints: Pattern[str]        # ceux qui n'y suffisent pas seuls
    kinds: Tuple[str, ...] = ()        # les sources qui y répondent par nature : elles seules y répondent
    again: str = ""            # mots anglais ajoutés au sujet pour la seconde recherche
    where: Tuple[str, ...] = ()        # où la faire (enquete_sources.AGENTS)


def _stems(words: str) -> Pattern[str]:
    """Des débuts de mots (« calcul » : calcule, calculé) ; « _ » : l'espace
    d'une expression ; « $ » : le mot s'arrête là (« perd$ », jamais
    « perdrix »)."""
    return re.compile(r"\b(" + "|".join(w.replace("_", " ").replace("$", r"\b") for w in words.split()) + r")\w*")


NEVER = re.compile(r"(?!)")            # aucun mot
STUDIES = ("arxiv", "etude")           # ce que publient les chercheurs
VOICES = ("forum", "reseau", "video")  # ce que disent ceux qui pratiquent
NEWS = ("actualite",)

# Ce qui relie deux sujets, ou répond à « pourquoi ».
UP = _stems("monte$ montent$ monter$ montant$ hauss augment grimp progress remont appreci renforc eleve$ elevent$ plus_cher plus_chere rise$ rises$ "
            "rising$ rose$ increas higher$ climb gain$ gains$ strengthen stronger$ surg rall")
DOWN = _stems("baiss recul chut diminu perd$ perdent$ perdre$ depreci affaibl moins_cher plus_faible fall$ falls$ falling$ fell$ drop declin decreas "
              "lower$ weak$ weaken weaker$ weakness cheap slump plung")
CONTRAST = _stems("difference differ alors_que tandis_que contrairement_a a_la_difference en_revanche plutot_que tous_deux toutes_deux chacun l_un "
                  "whereas while$ unlike in_contrast rather_than instead_of versus vs$ compared_to compared_with correl inverse")
# « Le risque d'une obligation est plus faible que celui d'une action » ; deux cours « corrélés » ne diffèrent pas pour autant.
DIFFERS = re.compile(r"\b(?:differ\w*|alors qu\w*|tandis qu\w*|contrairement au?x?|en revanche|plutot que|a l inverse|a l oppose|whereas|while|"
                     r"unlike|in contrast|by contrast|rather than|instead of|compar\w*|versus|vs|"
                     r"(?:plus|moins|autant|aussi)(?: \w+){1,9}? qu(?:e|un|une|en)?|(?:more|less|fewer|better|worse|\w{3,}er)(?: \w+){0,9}? than)\b")
BECAUSE = _stems("parce_que car$ en_effet donc$ puisque grace_a a_cause_de en_raison du_fait entrain provoqu explique_par because since$ therefore due_to "
                 "as_a_result caus lead_to leads_to led_to leading_to results_in$ resulted_in$ resulting_in$ drives$ driven_by makes$")
TIED = _stems("lien$ liens$ lie_a lies_a relation influenc affect impact effet$ effets$ effect connect linked associat depend repercu transmi pass_through")
VARIES = _stems("vari fluctu instab sensib sensitiv influenc affect depend correl determin drive$ drives$ driven$ driver mouvement movement reag react respon "
                "pouss pushed pesent$ pese$ facteur factor")

HOW = _stems("fonctionn calcul formule$ consiste$ consistent_en consistent_a consists$ mecanism procede$ se_mesure se_construit repose_sur determin moyenne_des somme_des divis multipli works$ work_by "
             "calculat comput$ computed$ formula mechanism derived$ defined_as based_on measur constructed$ average_of obtained$")
STEPS = _stems("etape lorsqu quand_le quand_la quand_un step$ steps$ when_the when_a")
USED = _stems("utilis employ sert$ servent$ permet_de permet_d$ permettent_de permettent_d$ par_exemple used_to used_by used_as used_for used_in "
              "use_it uses_it commonly_used allows$ enables$ for_example for_instance to_hedge to_protect proteg diversif couvrir")
APPLIED = _stems("strategi trader investisseur signal avantage application appliqu pratiqu practice advantage benefit traders investors helps$")
RISKY = _stems("risque risques risk danger inconvenient desavantage controvers critiques$ critiqu critici drawback disadvantag pitfall limites$ "
               "limitation limits$ faux_signa fausses_alertes false_signal whipsaw surajust overfit manipul illiquid volatil "
               "defaut_de_paiement en_defaut fait_defaut default_risk default_on defaulted faillite bankrupt arnaque scam fraud piratage hack bulle$ "
               "bubble peu_fiable unreliable misleading trompeu perdre$ perd$ lose$ losses$ pertes$ echoue fails$ underperform caveat warning prudence")
HOWEVER = _stems("cependant toutefois neanmoins however but$ mais$ attention trop$ too$ perte$ loss$")
PROOF = _stems("montre_que montrent_que demontre selon_une$ observe_que we_find we_show we_document we_report evidence results_show results_indicate "
               "results_suggest results_reveal results_imply findings shows_that show_that finds_that suggests_that suggest_that indicates_that "
               "indicate_that concludes conclude_that significantly outperform underperform")
MOVES = _stems("offre$ demande production stock$ stocks$ taux$ dollar inflation influenc depend correle hausse_des baisse_des banque_central "
               "politique_monetaire saison recolte climat secheresse gel$ resultats benefice driv supply demand interest_rate central_bank correlat "
               "inventor weather drought frost harvest earnings sensitive_to affected_by determined_by")
OPINION = _stems("je$ j_ai mon$ ma$ experience selon_moi en_pratique i_use i_would i_ve in_practice my$ most_traders most_people people$ you_should "
                 "you_can personally")
MARKET_NEWS = _stems("cours$ bours cotation marche_du marche_mondial marches$ matieres_premieres prix_du prix_de prix_des recolte producteur export "
                     "tonne$ tonnes$ once$ baril contrat futures hausse baisse grimp chut recul bondi flamb plong record$ action$ titre$ resultats "
                     "benefice dividende analyste investisseur plus_bas$ plus_haut$ offre$ demande$ price prices rally slump surge crop harvest supply demand$ "
                     "shares$ earnings investors analysts")

# Le titre d'une section qui définit, seul : « Introduction en Europe » raconte l'histoire du café.
DEFINES = re.compile(r"^(?:definitions?|introduction|presentation|generalites|overview|concept|description|what is .*)$|^definitions?\b")
# Les limites d'une chose, pas un « ordre limite » ni « stop-limit order ».
LIMITS = re.compile(r"\b(limites?|limitations?|limits)\b(?! (?:orders?|prices?))|\b(risque|critiqu|inconvenient|controvers|danger|risk|criticism|"
                    r"disadvantage|drawback|pitfall|problem)\w*")

# « À quoi ça sert ? » ne se demande ni d'une entreprise, ni d'une monnaie, ni de ce que l'on subit.
NO_USE = _stems("inflation deflation stagflation hyperinflation recession depression krach crash crise crisis bulle bubble chomage unemployment "
                "faillite bankruptcy penurie shortage defaut_de_paiement default$")
UNUSED = ("stocks", "forex")

NOTION: Tuple[Facet, ...] = (
    Facet("quoi", ("Ce que c'est", "What it is"), ("{x} : qu'est-ce que c'est ?", "{x}: what is it?"), DEFINES,
          _stems("designe signifie refers_to known_as appel called defini"), NEVER),
    Facet("comment", ("Comment ça marche", "How it works"), ("{x} : comment ça marche ?", "{x}: how does it work?"),
          _stems("fonctionnement principe calcul formule mecanism methode construction interpretation mechanic formula how design structure "
                 "process operation determination valuation evaluation mesure measure technique types type"), HOW, STEPS,
          again="how it works calculation", where=("forums", "web")),
    Facet("usage", ("À quoi ça sert, avec des exemples", "What it is for, with examples"), ("{x} : à quoi ça sert ?", "{x}: what is it used for?"),
          _stems("utilis usage application exemple pratiqu strateg avantage atout use uses example practice trading advantage benefit"),
          USED, APPLIED, again="example strategy", where=("forums", "videos")),
    Facet("limites", ("Ses limites et ses risques", "Its limits and risks"), ("{x} : quelles limites, quels risques ?",
                                                                          "{x}: what are the limits and risks?"),
          LIMITS, RISKY, HOWEVER, again="risk limitations", where=("forums", "recherche")),
    Facet("preuves", ("Ce que disent les études", "What studies find"), ("{x} : que disent les études ?", "{x}: what do studies say?"),
          _stems("etude recherche empiriqu evidence research empirical performance result"), PROOF, NEVER, STUDIES,
          again="empirical evidence", where=("recherche",)),
    Facet("terrain", ("Ce qu'en disent ceux qui l'emploient", "What practitioners say"),
          ("{x} : qu'en disent ceux qui s'en servent ?", "{x}: what do practitioners say?"), _stems("experience avis opinion"), OPINION, NEVER,
          VOICES, again="experience", where=("forums", "reseaux")),
)
PRICED: Tuple[Facet, ...] = (
    Facet("moteurs", ("Ce qui fait bouger son cours", "What moves its price"), ("{x} : qu'est-ce qui fait bouger son cours ?",
                                                                                "{x}: what moves its price?"),
          _stems("prix cours marche facteur offre demande price market factor supply demand econom valeur value"), MOVES, NEVER,
          again="price drivers", where=("recherche", "web")),
    Facet("actualite", ("Son actualité", "In the news"), ("{x} : que se passe-t-il en ce moment ?", "{x}: what is happening now?"),
          _stems("actualite news"), MARKET_NEWS, NEVER, NEWS),
)
TODAY = PRICED[1]
VALUE: Tuple[Facet, ...] = (NOTION[0], *PRICED, *NOTION[2:])
ANSWER = Facet("reponse", ("La réponse", "The answer"), ("{x}", "{x}"), _stems("reponse answer"), BECAUSE, NEVER, where=("forums", "web"))
FACETS: Dict[str, Tuple[Facet, ...]] = {
    "notion": NOTION, "valeur": VALUE,
    "apercu": (NOTION[0], NOTION[1], NOTION[3]), "apercu_valeur": (NOTION[0], *PRICED, NOTION[3]),
    "question": (ANSWER, *NOTION), "question_valeur": (ANSWER, *VALUE),
    "rapport": (ANSWER, NOTION[4], NOTION[5]), "rapport_valeur": (ANSWER, TODAY, NOTION[4], NOTION[5]),
}
VALUES = ("valeur", "question_valeur", "apercu_valeur", "rapport_valeur")      # d'une valeur, on veut savoir ce que fait son cours

# Les mots d'une phrase qui parle du cours d'une valeur, selon sa section (acces.SECTIONS). Sans eux, « Ses limites »
# parlait du café moulu, et une « perte » de celle de son arôme.
_MARKET = (r"bours\w*|cotation\w*|investisseur\w*|speculat\w*|investor\w*|traders?|trading|traded|futures|exchange traded|"
           r"marches? financiers?|price\w*|market\w*")
_PRICES = {
    "commodities": r"(?:le|les|des|du|son|ses|leurs?|au|aux|un) prix|prix (?:du|de|des|d|mondi\w*|moyens?)|cours (?:du|de|des|d|mondi\w*)|"
                   r"march\w+ (?:du|de|des|d|mondi\w*|international\w*|a terme)|contrats? a terme|matieres? premieres?|commodit\w*|"
                   r"supply (?:and|of|shocks?|disruptions?|cuts?)|(?:world|global|oil|gold) supply|demand|"
                   r"offre|demande|production mondiale|exportations?|exports?|inventories|valeur refuge|safe haven|reserves?",
    "stocks": r"actions?|titres?|actionnaires?|capitalisation|dividendes?|benefices?|chiffre d affaires|resultats? (?:net|annuel|trimestriel|"
              r"financier)s?|ventes|marges?|shares?|shareholders?|stocks?|valuation|earnings|revenues?|profits?|sales|dividends?",
    "crypto": r"prix|cours|marches?|volatil\w*|halving|rendements?|returns?|valeur|value|demande|demand|offre|supply|invest\w*|pertes?|loss\w*|"
              r"pirat\w*|hack\w*|reglement\w*|regulat\w*|arnaques?|scams?|bulle|bubble",
    "forex": r"taux|rates?|changes?|currenc\w*|devises?|monnaies?|monetaires?|monetary|depreci\w*|appreci\w*|banques? centrales?|central banks?|"
             r"parites?|inflation|prix|dollars?|reserves?",
    "indices": r"indices?|index\w*|cours|points?|capitali[sz]ation|companies|entreprises|actions?|stocks?|shares?|performances?|rendements?|returns?",
    "bonds": r"obligations?|bonds?|rendements?|yields?|taux|rates?|coupons?|echeances?|maturit\w*|dettes?|debts?|treasur\w*|prix",
}
PRICES: Dict[str, Pattern[str]] = {k: re.compile(rf"\b(?:{_MARKET}|{words})\b") for k, words in _PRICES.items()}

# Une phrase qui promet une explication, vend une formation ou renvoie ailleurs dans son texte ne répond à rien.
ANNOUNCES = re.compile(
    r"\b(?:(?:cette|dans la|ma) video|(?:cet|dans l) episode|ce (?:guide|tuto\w*|direct|live|podcast)|(?:on|nous|je) (?:vous |t |te )?(?:explique\w*|montre\w*|"
    r"presente\w*|allons (?:voir|parler))|(?:vous allez|tu vas) (?:apprendre|decouvrir|comprendre|voir)|decouvr(?:ez|e|ons)\b.{0,40}(?:comment|dans|notre)|"
    r"rejoin(?:s|dre|dez)|telechargez|ma chaine|mon livre|liens? (?:en|dans)|formation gratuite|this (?:video|episode|guide|tutorial|podcast)|"
    r"(?:i|we)(?: ll| will| am going to| m going to)? (?:show|explain|cover|teach|walk) you|you(?: ll| will) (?:learn|discover)|sign up|my (?:book|channel|"
    r"course)|link (?:in|below)|check out|ci (?:dessus|dessous|contre|apres)|mentioned (?:above|below|earlier)|(?:see|voir) (?:figure|table\w*|below|above)|"
    r"(?:figure|table|tableau) \d+)\b")
# Une étude qui dit ce qu'elle fait (« This paper analyses the relationship between… ») ne dit pas ce qu'elle trouve.
_BY = (r"(?:(?:this|the|our|present|current|cet|cette|ce) (?:\w+ )?(?:paper|study|article|research|work|chapter|thesis|note|analysis|section|etude|recherche|"
       r"travail|memoire)|section \d+|we|i|(?:the )?authors?|nous|les auteurs?)")
_DOES = _stems("study$ studies$ studied$ examin analy investigat explor compar consider propos introduc present develop extend describ discuss review aim$ "
               "aims$ focus address attempt employ use$ uses$ used$ apply applies applied test$ tests$ tested$ model$ models$ estimat contribut formulat "
               "construct deriv collect ask$ asks$ revisit survey evaluat assess execut implement etudi appliqu")
PLANS = re.compile(rf"\b{_BY} (?:(?:then|first|also|further|next|thus|here|will|aims? to|seeks? to|tr(?:y|ies) to|attempts? to) )*{_DOES.pattern}"
                   r"|\b(?:proof|model|method|approach|framework|methodology) (?:is|are|was|were) (?:presented|proposed|introduced|developed|described|"
                   r"derived|given|used|applied)\b|\b(?:developed|proposed|suggested) (?:model|method|approach|framework)\b"
                   r"|\b(?:results|findings|contributions?) (?:yield|are as follows|can be summari[sz]ed)\b|\bmodels? predicts?\b"
                   r"|\b(?:primary |main )?(?:object|objective|purpose|aim|goal)s? of (?:this|the|our|present) (?:present |current )?(?:research|study|paper|article|"
                   r"work|analysis)\b|\b(?:l objectif|le but|l objet) de (?:cette|cet|ce|notre|la presente) (?:etude|article|recherche|travail|memoire)\b"
                   r"|\bwe (?:show|report|present|provide) (?:\w+ ){0,2}statistics\b"
                   r"|\b(?:moving on|turning|we (?:then )?turn) to\b|\bhypothes[ie]s (?:states?|is|are)\b|\bwe hypothesi[sz]e\b"
                   r"|\bwe (?:explain|rationali[sz]e|interpret) (?:these|this|our|the) (?:findings?|results?|facts?|patterns?)\b")
# Les mots d'un modèle, que seul un économètre comprend : une autre phrase dit mieux ce que l'étude a trouvé.
TECHNICAL = re.compile(r"\b(?:\w*garch\w*|(?:vector )?autoregressi\w*|vecm|ardl|dsge|general equilibrium|lstm|neural networks?|markov|regressions?|"
                       r"cointegrat\w*|t distributions?|gmm|feedback controller|affine|stochastic|quantiles?|wavelets?|standard deviations?)\b")
FINDS = re.compile(r"\b(?:(?:find|finds|found|show|shows|showed|shown|demonstrates?|documents?|reports?|concludes?|suggests?|indicates?|reveals?|imply|"
                   r"implies|proves?|argues?|provides?|montre\w*|demontre\w*|conclu\w*|indique\w*|suggere\w*|revele\w*|constat\w*) (?:\w+ )?(?:that|que|qu|"
                   r"evidence)|evidence (?:that|to suggest)|findings? (?!(?:by|of|in|with|from|for|about|on)\b)\w+)\b")
# Une prévision de cours, même lue dans une encyclopédie : le bot n'en répète aucune.
EXPECTS = re.compile(r"\b(?:devrai(?:t|ent) (?:\w+ )?(?:continuer|monter|baisser|atteindre|rester|remonter|reculer|progresser|s affaiblir|se renforcer|"
                     r"depasser|augmenter|diminuer)|a l avenir|d ici (?:la fin|20\d\d)|(?:is|are) (?:expected|likely|set) to|will (?:likely|probably)|by the end "
                     r"of 20\d\d|price target|objectif de cours)\b")
# Le sujet n'est cité qu'en exemple : « des indicateurs tels que le RSI » parle des indicateurs.
MENTIONED = re.compile(r"\b(?:such as|including|e g|tel(?:le)?s? qu\w*|comme|notamment|along with|as well as)(?: \w+){0,6}? *$")
# Un fait daté raconte l'histoire : il explique rarement ce qu'est une chose aujourd'hui.
DATED = re.compile(r"\b(?:en|in|depuis|since|by|des|vers|fin|debut|de|du|annees?|ete|hiver|automne|printemps|summer|winter|spring|fall|autumn) "
                   r"(?:the )?(?:1[5-9]|20)\d\ds?\b|\b(?:x[iv]+x?|1[5-9]|2[01]) ?(?:e|eme|th|st) (?:siecle|century)\b|\b\d{1,2}(?:er)? (?:janvier|fevrier|mars|avril|mai|juin|juillet|"
                   r"aout|septembre|octobre|novembre|decembre)\b|\b(?:january|february|march|april|may|june|july|august|september|october|november|"
                   r"december) (?:\d{1,2} )?(?:1[5-9]|20)\d\d\b")
# Ce qui parle du titre d'une entreprise, et non de ses produits.
SHARES = _stems("action$ actions$ titre$ titres$ bours dividend capitalis valoris actionnaire share$ shares$ shareholder stock$ stocks$ valuation buyback "
                "investisseur investor earnings market_cap portefeuille portfolio")
# Une phrase sur le mot, pas sur la chose : « l'acronyme ETF est également utilisé en français » ne dit pas à quoi il sert.
WORDING = re.compile(r"\b(?:acronyme?|sigle|abreviation|abbreviation|initialism|termes?|terms?(?! of\b)|expression|appellation|denomination|orthographe|"
                     r"spelling|s ecrit|on l ecrit|prononc\w*|"
                     r"pronounced|code iso|iso code|symboles?|symbols?|caractere unicode|divisee? en|divided into|subdivis\w*)\b")
# « Café est un des rares termes « universels » » : le mot encore, sous l'allure d'une définition.
WORD_ITSELF = re.compile(r"\b(?:un|une|one) (?:des|of the)(?: \w+){0,3}? (?:termes?|mots?|expressions?|words?|terms?)\b")
PAST = _stems("histoire historique history etymologie etymology origine origin chronologie timeline")
_CENTURY = re.compile(r"\b(?:x[iv]+x?|1[5-9]) ?(?:e|eme|th) (?:siecle|century)\b")
_YEAR = re.compile(r"\b(1[5-9]\d\d|20\d\d)s?\b")
RECENT = 1990                  # avant, un fait daté n'explique plus un marché d'aujourd'hui


def dated(said: str) -> bool:
    """Raconte-t-elle un fait daté ? La date ouvre alors la phrase ; à la fin,
    elle n'en est que l'exemple (« … quand les taux montent, il baisse ; en
    mars 2023, une banque… »)."""
    m = DATED.search(said)
    return m is not None and m.start() < len(said) // 2


def past(question: str) -> bool:
    """Demande-t-on de l'histoire (« le krach de 1929 ») ?"""
    return bool(PAST.search(question) or _YEAR.search(question) or _CENTURY.search(question))


def ancient(said: str) -> bool:
    """Un fait d'un autre siècle (« Au cours du XVIIIe siècle, la boisson
    connaît un grand succès ») ? Une phrase qui en rapproche un plus récent n'en
    est pas un."""
    years = [int(y) for y in _YEAR.findall(said)]
    return max(years) < RECENT if years else bool(_CENTURY.search(said))
