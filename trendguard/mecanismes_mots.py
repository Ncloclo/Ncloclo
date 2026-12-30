"""
Ce qui bouge sur les marchés, et comment une question le nomme
(docs/MECANISMES.md) : les causes et les effets des liens de
mecanismes_liens.py. Des mots, aucune IA.

    Concept   son nom ; ce que l'on dit quand il monte et quand il baisse (ou
              quand il arrive et quand il n'arrive pas) ; les mots qui le
              nomment dans une question, à plat (texte.plain)
    KIN       de quoi il est un cas : une compagnie pétrolière est une action,
              une guerre fait peur
    MANY      ce qui réunit plusieurs valeurs : Nvidia est une action parmi
              d'autres
    ONCE      ce qui n'explique rien quand il n'arrive pas : un halving
    APART     les raisons que nos cours ne mesurent pas
    SERIES    le cours qui le mesure, chez le bot (mecanismes_mesure.py), et
              comment l'appeler (MEASURED)
"""

from __future__ import annotations

import re
from typing import Dict, FrozenSet, NamedTuple, Pattern, Tuple

Said = Tuple[str, str]                     # français, anglais


class Concept(NamedTuple):
    """Une cause ou un effet : son nom, ce que l'on dit quand il monte, quand
    il baisse, et les mots qui le nomment."""
    name: Said
    rises: Said
    falls: Said
    words: Pattern[str]

    def moves(self, way: int) -> Said:
        """« les taux d'intérêt montent », « interest rates rise »."""
        return self.rises if way > 0 else self.falls


def _words(text: str) -> Pattern[str]:
    return re.compile(rf"\b(?:{text})\b")


def moves(name: Said, many: Tuple[bool, bool], way: int) -> Said:
    """« la livre turque baisse », « the Turkish lira falls » ; `many` : au
    pluriel, en français et en anglais."""
    fr, en = ("monte", "rise") if way > 0 else ("baisse", "fall")
    return f"{name[0]} {fr}{'nt' if many[0] else ''}", f"{name[1]} {en}{'' if many[1] else 's'}"


def _price(fr: str, en: str, words: str, many: bool = False, many_en: bool = False) -> Concept:
    """Ce qui monte et ce qui baisse : un cours, un taux, un prix."""
    return Concept((fr, en), moves((fr, en), (many, many_en), 1), moves((fr, en), (many, many_en), -1), _words(words))


def _event(name: Said, happens: Said, not_so: Said, words: str) -> Concept:
    """Ce qui arrive ou n'arrive pas : une sécheresse, un rachat d'actions."""
    return Concept(name, happens, not_so, _words(words))


_MOVE = (r"(?:monte|baisse|grimpe|chute|recule|progresse|suit|flambe|s envole|perd|gagne|bondit|decolle|plonge|s effondre|vaut)")

CONCEPTS: Dict[str, Concept] = {
    # ── Les taux, les prix, l'économie ───────────────────────────────────
    "taux": _price("les taux d'intérêt", "interest rates",
                   r"taux(?: d interets?| directeurs?| reels?| longs?| courts?| americains?| us| de la (?:fed|bce)| de base| souverains?)*"
                   r"(?! d(?:e |u )(?:change|chomage|inflation|reussite|croissance))|(?:interest|policy|bond|real|key|us|long term|short term) rates?|"
                   r"rate (?:cuts?|hikes?)|rates|(?:fed|bce|ecb|banque centrale|federal reserve|reserve federale)|politique monetaire|"
                   r"monetary policy|yields?|rendements? (?:obligataires?|des obligations|americains?)", many=True, many_en=True),
    "inflation": _price("l'inflation", "inflation", r"inflation|cout de la vie|cost of living|prix a la consommation|cpi|ipc|hausse des prix|"
                                                    r"consumer prices"),
    "croissance": Concept(("la croissance de l'économie", "economic growth"),
                          ("l'économie accélère", "the economy speeds up"), ("l'économie ralentit", "the economy slows down"),
                          _words(r"croissance(?: economique| mondiale)?|economie(?: mondiale| americaine)?|activite economique|pib|gdp|"
                                 r"(?:economic |world |global )?growth|(?:world |global )?economy")),
    "recession": _event(("une récession", "a recession"), ("une récession approche", "a recession approaches"),
                        ("le risque de récession s'éloigne", "the risk of a recession fades"), r"recessions?|depression economique"),
    "chomage": _price("le chômage", "unemployment", r"chomage|unemployment|jobless(?: claims)?|marche du travail|labou?r market|emploi americain"),
    "masse_monetaire": Concept(("la quantité de monnaie", "the amount of money"),
                               ("la quantité de monnaie augmente vite", "the amount of money grows fast"),
                               ("la quantité de monnaie se réduit", "the amount of money shrinks"),
                               _words(r"masse monetaire|money supply|planche a billets|creation monetaire|imprime(?:nt|r)? de (?:l argent|la monnaie)|"
                                      r"quantite de monnaie|printing money|print money|m2")),
    "dette": Concept(("la dette d'un État", "a state's debt"), ("la dette d'un État grossit", "a state's debt grows"),
                     ("la dette d'un État se réduit", "a state's debt shrinks"),
                     _words(r"dettes? (?:publiques?|de l etat|des etats|americaine|souveraines?|francaise|d un (?:etat|pays))|deficits?(?: publics?)?|"
                            r"(?:government|public|national|us|sovereign) debts?|budget deficits?")),
    "courbe_inversee": _event(("l'inversion de la courbe des taux", "the inversion of the yield curve"),
                              ("la courbe des taux s'inverse", "the yield curve inverts"),
                              ("la courbe des taux se redresse", "the yield curve steepens"),
                              r"courbe des taux(?: inversee?)?|inversion de la courbe(?: des taux)?|(?:inverted )?yield curves?"),
    "achats_bc": _event(("les achats d'obligations des banques centrales", "central banks' bond purchases"),
                        ("une banque centrale achète des obligations", "a central bank buys bonds"),
                        ("une banque centrale revend ses obligations", "a central bank sells its bonds"),
                        r"assouplissement quantitatif|quantitative (?:easing|tightening)|qe|qt|rachats? d obligations|"
                        r"(?:banques? centrales? |central banks? )(?:achete\w*|buy\w*) (?:des |de la )?(?:obligations|dette|bonds|debt)"),
    "immobilier": _price("le prix des maisons", "house prices", r"immobiliers?|maisons?|logements?|appartements?|real estate|hous(?:es?|ing)(?: prices?)?|"
                                                              r"home prices?", many_en=True),
    # ── La peur ──────────────────────────────────────────────────────────
    "peur": Concept(("la peur sur les marchés", "fear in the markets"), ("la peur monte sur les marchés", "fear rises in the markets"),
                    ("la peur retombe", "fear fades"),
                    _words(r"peurs?|paniqu\w*|s affol\w*|crises?(?: (?:financieres?|economiques?|bancaires?))?|incertitudes?|craintes?|krachs?(?! obligataire)|vix|"
                           r"volatilite des marches|"
                           r"aversion au risque|valeurs? refuges?|refuges?|fear|panic|cris[ei]s|uncertainty|crash(?:es)?|risk off|safe havens?")),
    "guerre": _event(("une guerre", "a war"), ("une guerre éclate, ou menace", "a war breaks out, or threatens"),
                     ("la paix revient", "peace returns"),
                     r"guerres?|conflits?(?: armes?)?|geopolitiques?|tensions?(?: geopolitiques?)?|invasion|ormuz|hormuz|embargo|sanctions?|attaques?|war|wars|"
                     r"conflicts?|geopolitical(?: tensions?)?|attacks?"),
    # ── L'or, les métaux, l'énergie, les récoltes ────────────────────────
    "or": _price("l'or", "gold", rf"(?:l|d|cet|en|un|notre|mon|du|le) or|or(?= {_MOVE}\b)|or et (?:l )?argent|gold(?:en)?(?: price)?|once d or|metal jaune|xau\w*|paxg"),
    "argent": _price("l'argent (le métal)", "silver", rf"argent metal|metal argent|silver|once d argent|(?:cours|prix) de l argent|or et (?:l )?argent|"
                                                      rf"l argent(?= {_MOVE}\b)|xag\w*"),
    "banques_centrales": _event(("les achats d'or des banques centrales", "central banks' gold purchases"),
                                ("les banques centrales achètent de l'or", "central banks buy gold"),
                                ("les banques centrales achètent moins d'or", "central banks buy less gold"),
                                r"(?:banques? centrales?|central banks?)(?= (?:\w+ ){0,3}(?:d |de l )?(?:or|gold)\b)|reserves d or|gold reserves|"
                                r"achats? d or (?:des|par les|d une|de la) banques? centrales?|gold (?:purchases|buying) by central banks?"),
    "petrole": _price("le pétrole", "oil", r"petrole|brut|baril|brent|wti|oil(?: prices?)?|crude(?: oil)?|barrel"),
    "offre_petrole": Concept(("la production de pétrole", "oil production"), ("on produit plus de pétrole", "more oil is produced"),
                             ("on produit moins de pétrole", "less oil is produced"),
                             _words(r"opep|opec|production (?:de petrole|petroliere)|offre de petrole|oil (?:production|supply)|"
                                    r"producteurs? de petrole|petrole de schiste|shale")),
    "stocks_petrole": Concept(("les stocks de pétrole", "oil inventories"), ("les stocks de pétrole gonflent", "oil inventories build up"),
                              ("les stocks de pétrole se vident", "oil inventories empty"),
                              _words(r"(?:stocks|reserves) (?:de (?:petrole|brut)|petroliers?|americains?|strategiques?)|oil (?:inventories|stocks|storage)|"
                                     r"crude inventories")),
    "gaz": _price("le gaz naturel", "natural gas", r"gaz(?: naturel| europeen)?|(?:natural )?gas(?! ?oline)(?: prices?)?|gnl|lng"),
    "froid": _event(("le froid", "cold weather"), ("il fait très froid", "it gets very cold"), ("l'hiver est doux", "the winter is mild"),
                    r"froids?|hivers?|vagues? de froid|temperatures?|cold(?: spells?| weather)?|winters?|freeze"),
    "essence": _price("l'essence", "petrol", r"essence|carburants?|gazole|diesel|fioul|a la pompe|gasoline|petrol|fuel(?: prices?)?|heating oil"),
    "energie": _price("l'énergie", "energy", r"energies?|electricite|energy(?: prices?)?|electricity"),
    "cuivre": _price("le cuivre", "copper", r"cuivre|copper"),
    "aluminium": _price("l'aluminium", "aluminium", r"aluminium|aluminum"),
    "chine": Concept(("l'économie chinoise", "the Chinese economy"), ("la Chine construit et achète davantage", "China builds and buys more"),
                     ("la Chine ralentit", "China slows down"), _words(r"(?:la |economie |demande )?chin(?:e|oise?)|china|chinese (?:demand|economy)")),
    "cereales": _price("les céréales", "grains", r"cereales?|ble|mais(?= (?:monte|baisse|grimpe|chute|coute|et )|$)|soja|recoltes?|riz|grains?|wheat|corn|"
                                                 r"soybeans?|crops?|harvests?|sucre|sugar|coton|cotton|denrees? alimentaires?|food prices",
                       many=True, many_en=True),
    "cafe": _price("le café", "coffee", r"cafe|coffee|arabica|robusta"),
    "cacao": _price("le cacao", "cocoa", r"cacao|cocoa|chocolat|chocolate"),
    "secheresse": _event(("le mauvais temps (sécheresse, gel, pluie)", "bad weather (drought, frost, rain)"),
                         ("une sécheresse, un gel ou trop de pluie abîme les récoltes", "a drought, a frost or too much rain damages crops"),
                         ("la pluie revient à temps", "rain comes back in time"),
                         r"secheresses?|mauvaises? recoltes?|canicules?|el nino|la nina|meteo|droughts?|bad (?:harvest|weather)|heat ?waves?|weather"),
    "gel_bresil": _event(("le gel au Brésil", "frost in Brazil"), ("il gèle au Brésil", "frost hits Brazil"),
                         ("le gel épargne le Brésil", "Brazil is spared from frost"),
                         r"gel(?:ees?)?(?: au bresil)?|bresil|frosts?(?: in brazil)?|brazil"),
    "matieres": _price("les matières premières", "commodities", r"matieres? premieres?|commodit(?:y|ies)|raw materials?", many=True, many_en=True),
    # ── Les obligations ──────────────────────────────────────────────────
    "obligations": _price("le prix des obligations", "bond prices",
                          r"(?:prix des )?obligations?(?: d etat| americaines?| souveraines?)?|obligataires?|bonds?(?: prices?)?|treasur(?:y|ies)|bons du tresor|"
                          r"tlt|ief", many_en=True),
    # ── Les monnaies ─────────────────────────────────────────────────────
    "dollar": _price("le dollar", "the dollar", r"dollars?(?: americains?| us| index)?|billet vert|dxy|greenback|usd"),
    "euro": _price("l'euro", "the euro", r"euros?|eur|monnaie unique"),
    "yen": _price("le yen", "the yen", r"yens?|jpy|carry trade"),
    "devise": _price("la monnaie d'un pays", "a country's currency",
                     r"(?:la |une |sa |leur )?(?:monnaie|devise)(?: d un pays| nationale| locale)?|devises|monnaies|taux de change|currenc(?:y|ies)|exchange rates?|"
                     r"livre(?: sterling| turque)?|franc suisse|yuan|real(?: bresilien)?|naira|cedi|roupie|peso|rand|lira|pound(?: sterling)?|sterling|swiss franc"),
    "fcfa": _price("le franc CFA", "the CFA franc", r"francs? cfa|fcfa|f cfa|cfa(?: francs?)?|xof|xaf"),
    "monnaies_petrole": _price("la monnaie d'un pays pétrolier", "the currency of an oil country",
                               r"dollar canadien|canadian dollar|couronne norvegienne|norwegian krone|rouble|ruble|cad|nok|monnaies? petrolieres?"),
    "commerce": Concept(("les ventes d'un pays à l'étranger", "a country's sales abroad"),
                        ("un pays vend plus à l'étranger qu'il n'y achète", "a country sells more abroad than it buys"),
                        ("un pays achète plus à l'étranger qu'il n'y vend", "a country buys more abroad than it sells"),
                        _words(r"balance commerciale|commerce exterieur|exportations?|importations?|exporte\w*|importe\w*|trade (?:balance|surplus|deficit)|"
                               r"exports?|imports?")),
    "droits_douane": Concept(("les droits de douane", "tariffs"), ("les droits de douane montent", "tariffs rise"),
                             ("les droits de douane baissent", "tariffs fall"),
                             _words(r"(?:droits?|taxes?|tarifs?|barrieres?) (?:de douanes?|douaniers?|douanieres?|a l importation|d importation|de trump)|"
                                    r"guerre commerciale|tariffs?|trade war|import (?:tax|duties|duty)")),
    "emergents": _price("les marchés émergents", "emerging markets", r"(?:marches|pays|economies|actions|monnaies) emergent\w*|emergents|emerging (?:markets?|countries|"
                                                                     r"economies|currencies)", many=True, many_en=True),
    # ── Les actions et les indices ───────────────────────────────────────
    "actions": _price("les actions", "stocks",
                      r"actions?|la bourse|bourses?|marches? (?:actions|boursiers?)|indices?(?: boursiers?)?|s p 500|sp500|wall street|cac(?: 40)?|"
                      r"dow(?: jones)?|stocks?(?! of)(?: markets?| prices?)?|shares?|equit(?:y|ies)|index(?:es)?|indices", many=True, many_en=True),
    "nasdaq": _price("le Nasdaq", "the Nasdaq", r"nasdaq(?: 100)?|(?:actions |valeurs )?technologiques?|tech(?:nology)?(?: stocks| shares)?|big tech|gafam"),
    "indice_exportateur": _price("la bourse d'un pays exportateur", "the stock market of an exporting country",
                                 r"nikkei(?: 225)?|bourse (?:de tokyo|japonaise|allemande|de londres)|dax|ftse(?: 100)?|japanese stocks|german stocks|"
                                 r"exportatrices?|exporters?"),
    "benefices": _event(("les bénéfices des entreprises", "company profits"), ("les bénéfices dépassent les attentes", "profits beat expectations"),
                        ("les bénéfices déçoivent", "profits disappoint"),
                        r"benefices?|resultats?(?: (?:trimestriels?|annuels?|financiers?))?|chiffre d affaires|profits?|earnings|results"),
    "rachats": _event(("les rachats d'actions", "share buybacks"), ("une entreprise rachète ses propres actions", "a company buys back its own shares"),
                      ("une entreprise émet de nouvelles actions", "a company issues new shares"),
                      r"rachats? d(?: actions|e (?:ses|leurs) (?:propres )?actions)|rachet\w+ (?:ses|leurs|des) (?:propres )?actions|(?:share |stock )?buybacks?|"
                      r"share repurchases?"),
    "dividende": _event(("le versement du dividende", "the dividend payment"), ("une action se négocie sans son dividende", "a stock trades without its dividend"),
                        ("le dividende est encore à venir", "the dividend is still to come"), r"dividendes?|dividends?|ex dividende?"),
    "actions_petrole": _price("les actions pétrolières", "oil stocks",
                              r"totalenergies|total energies|exxon\w*|chevron|shell|bp|compagnies? petrolieres?|(?:actions |valeurs )petrolieres?|"
                              r"oil (?:compan(?:y|ies)|stocks|majors?)", many=True, many_en=True),
    "banques": _price("les actions des banques", "bank stocks",
                      r"(?:actions (?:des |de la )?|valeurs )?(?<!centrales )banques?(?! centrales?)|bancaires?|bank(?:s|ing)?(?: stocks| shares)?|bnp|jpmorgan|"
                      r"societe generale|credit agricole", many=True, many_en=True),
    # ── Les cryptos ──────────────────────────────────────────────────────
    "bitcoin": _price("le bitcoin", "bitcoin", r"bitcoins?|btc"),
    "altcoins": _price("les autres cryptos", "the other cryptos", r"altcoins?|autres cryptos|petites cryptos|other cryptos|alts", many=True, many_en=True),
    "cryptos": _price("les cryptos", "cryptos", r"cryptos?|cryptomonnaies?|cryptocurrenc(?:y|ies)|crypto (?:market|assets)", many=True, many_en=True),
    "halving": _event(("le halving", "the halving"), ("la récompense des mineurs est divisée par deux", "the miners' reward is cut in half"),
                      ("le halving est encore loin", "the halving is still far away"), r"halvings?|division par deux|recompense des mineurs|miners reward"),
    "flux_etf": Concept(("les achats des fonds cotés (ETF)", "purchases by listed funds (ETFs)"),
                        ("les fonds cotés (ETF) reçoivent de l'argent", "listed funds (ETFs) receive money"),
                        ("les fonds cotés (ETF) perdent de l'argent", "listed funds (ETFs) lose money"), _words(r"etfs?|fonds cotes?|blackrock|listed funds?")),
    "levier": _event(("les ventes forcées des positions à crédit", "forced sales of leveraged positions"),
                     ("des positions à crédit sont vendues de force", "leveraged positions are sold by force"),
                     ("personne n'est forcé de vendre", "nobody is forced to sell"), r"liquidations?|(?:effet de )?levier|leverage|margin calls?|appels? de marge"),
    "faillites": _event(("la faillite d'une plateforme", "the bankruptcy of a platform"), ("une grande plateforme fait faillite", "a large platform goes bankrupt"),
                        ("la confiance revient", "trust returns"), r"faillites?|ftx|terra|luna|celsius|piratages?|hacks?|bankrupt(?:cy|cies)|collapse of ftx"),
}

# De quoi chacun est un cas : ce qui vaut pour les actions vaut pour le Nasdaq, sauf lien plus précis.
KIN: Dict[str, Tuple[str, ...]] = {
    "nasdaq": ("actions",), "indice_exportateur": ("actions",), "actions_petrole": ("actions",), "banques": ("actions",),
    "guerre": ("peur",), "cafe": ("matieres",), "cacao": ("matieres",), "cereales": ("matieres",), "cuivre": ("matieres",), "aluminium": ("matieres",),
    "petrole": ("matieres", "energie"), "gaz": ("matieres", "energie"), "gel_bresil": ("secheresse",),
    "altcoins": ("cryptos",), "bitcoin": ("cryptos",), "cryptos": ("bitcoin",), "chine": ("croissance",),
    "dollar": ("devise",), "euro": ("devise",), "yen": ("devise",), "monnaies_petrole": ("devise",), "fcfa": ("devise",),
}
# D'une valeur suivie que la question nomme (« Nvidia », « ethereum », « la livre »), ce qu'elle est, selon sa section.
OF_SECTION: Dict[str, str] = {"crypto": "altcoins", "stocks": "actions", "indices": "actions", "forex": "devise", "bonds": "obligations",
                              "commodities": "matieres"}
# … ou, plus précisément, d'après son code.
OF_CODE: Dict[str, str] = {code: cid for cid, codes in {
    "or": "or", "argent": "argent", "petrole": "brent wti", "gaz": "gaz", "essence": "essence fioul", "cuivre": "cuivre", "aluminium": "aluminium",
    "cafe": "cafe", "cacao": "cacao", "cereales": "ble mais soja riz avoine sucre coton", "bitcoin": "btc", "dollar": "dxy", "euro": "eurusd", "yen": "usdjpy",
    "monnaies_petrole": "usdcad fx_nok", "fcfa": "fx_xof fx_xaf", "nasdaq": "nasdaq100 nasdaqcomp", "indice_exportateur": "nikkei dax ftse",
    "actions_petrole": "tte xom cvx shel bp eni pbr", "banques": "bnp socgen creditagricole santander hsbc jpm bac gs ms c hdb",
}.items() for code in codes.split()}
MANY: FrozenSet[str] = frozenset((*OF_SECTION.values(), "cryptos", "nasdaq", "indice_exportateur", "actions_petrole", "banques", "cereales", "monnaies_petrole"))
ONCE: FrozenSet[str] = frozenset(("halving", "dividende", "levier", "faillites"))
CURRENCIES: FrozenSet[str] = frozenset(("dollar", "euro", "yen", "devise", "fcfa", "monnaies_petrole"))
# Une raison que nos cours ne mesurent pas : les taux du pays dont on parle, quand le bot ne suit que ceux des États-Unis.
APART: FrozenSet[Tuple[str, str]] = frozenset((("taux", "devise"),))

# Le cours qui mesure chacun chez le bot (multi_actifs.SYMBOL, ou une paire de Binance), et son sens : −1, il baisse quand
# la chose monte (USD/JPY baisse quand le yen monte).
SERIES: Dict[str, Tuple[str, int]] = {
    "taux": ("us10y", 1), "dollar": ("dxy", 1), "peur": ("vix", 1), "or": ("or", 1), "argent": ("argent", 1), "petrole": ("brent", 1), "gaz": ("gaz", 1),
    "essence": ("essence", 1), "cuivre": ("cuivre", 1), "aluminium": ("aluminium", 1), "cereales": ("ble", 1), "cafe": ("cafe", 1), "cacao": ("cacao", 1),
    "obligations": ("tlt", 1), "euro": ("eurusd", 1), "yen": ("usdjpy", -1), "monnaies_petrole": ("usdcad", -1), "actions": ("sp500", 1),
    "nasdaq": ("nasdaq100", 1), "indice_exportateur": ("nikkei", 1), "emergents": ("emergents", 1), "bitcoin": ("BTCUSDT", 1),
    "altcoins": ("ETHUSDT", 1),
}
MEASURED: Dict[str, Said] = {
    "taux": ("les taux américains à dix ans", "US ten-year rates"), "dollar": ("l'indice du dollar", "the dollar index"),
    "peur": ("l'indice de la peur (VIX)", "the fear index (VIX)"), "or": ("l'or", "gold"), "argent": ("l'argent (le métal)", "silver"),
    "petrole": ("le pétrole (Brent)", "oil (Brent)"), "gaz": ("le gaz américain", "US natural gas"), "essence": ("l'essence américaine", "US petrol"),
    "cuivre": ("le cuivre", "copper"), "aluminium": ("l'aluminium", "aluminium"), "cereales": ("le blé", "wheat"), "cafe": ("le café", "coffee"),
    "cacao": ("le cacao", "cocoa"), "obligations": ("les obligations américaines à plus de 20 ans", "US bonds of over 20 years"),
    "euro": ("l'euro en dollars", "the euro in dollars"), "yen": ("le yen en dollars", "the yen in dollars"),
    "monnaies_petrole": ("le dollar canadien", "the Canadian dollar"), "actions": ("le S&P 500", "the S&P 500"),
    "nasdaq": ("le Nasdaq 100", "the Nasdaq 100"), "indice_exportateur": ("le Nikkei 225", "the Nikkei 225"),
    "emergents": ("les actions des pays émergents", "emerging-market stocks"), "bitcoin": ("le bitcoin", "bitcoin"),
    "altcoins": ("l'ethereum", "ethereum"),
}
