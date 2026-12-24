"""
Le plus de valeurs possible dans chaque section (docs/VALEURS.md) : les
marchés ajoutés le 24/12/2026 aux listes de multi_actifs.py, et comment chacun
s'achète (acces.py).

Demande de l'utilisateur : que le bot suive toutes les cryptos, devises,
matières premières, indices, actions et obligations, et donne ses informations
sur toutes. Les listes d'avant restent les marchés « étudiés »
(docs/SECTIONS_ETUDE.md) ; ceux d'ici s'y ajoutent pour l'information, et
s'achètent en argent fictif si vous choisissez « Tous » ou les cochez.

Choix, vérifié le 24/12/2026 : cours journaliers lus chez Yahoo Finance ;
jetons d'actions ouverts chez Binance (tous, sauf les fonds à levier ou
inversés, dont le cours ne suit pas un marché, et les jetons d'indices que la
section Indices a déjà) ; grandes sociétés de New York, Paris, Francfort, Zurich,
Madrid, Milan, Tokyo, Séoul, Bombay et Johannesburg. Écartés : contrats sans
échanges réels (zinc, plomb, fromage, acier), séries d'un seul jour (kwanza,
lari, contrat du cacao : remplacé par son fonds de Londres).
"""

from __future__ import annotations

from typing import Dict, List, Tuple

Row = Tuple[str, str, str, str]              # (code, nom, catégorie, symbole Yahoo), comme multi_actifs.UNIVERSE

COMMODITIES: Tuple[Tuple[str, str, str], ...] = (
    ("cacao", "Cacao (fonds de Londres, $)", "COCO.L"), ("jusorange", "Jus d'orange", "OJ=F"),
    ("riz", "Riz brut", "ZR=F"), ("avoine", "Avoine", "ZO=F"), ("bledur", "Blé dur du Kansas", "KE=F"),
    ("huilesoja", "Huile de soja", "ZL=F"), ("tourteau", "Tourteau de soja", "ZM=F"),
    ("bovins", "Bovins vivants", "LE=F"), ("jeunesbovins", "Jeunes bovins à engraisser", "GF=F"),
    ("porc", "Porc maigre", "HE=F"), ("lait", "Lait (classe III)", "DC=F"), ("bois", "Bois de construction", "LBR=F"),
    ("fer", "Minerai de fer (tonne, $)", "TIO=F"), ("charbon", "Charbon livré en Europe (tonne, $)", "MTF=F"),
    ("gazeurope", "Gaz naturel européen (TTF, €)", "TTF=F"), ("uranium", "Uranium (fonds Sprott, $ CA)", "U-UN.TO"))

# Croisements entre grandes devises, sans le dollar américain.
CROSSES: Tuple[Tuple[str, str], ...] = tuple((p.replace("/", "").lower(), p) for p in (
    "EUR/GBP EUR/JPY EUR/CHF EUR/CAD EUR/AUD EUR/NZD EUR/SEK EUR/NOK EUR/PLN EUR/TRY GBP/JPY GBP/CHF GBP/AUD "
    "GBP/CAD AUD/JPY AUD/CAD AUD/NZD CAD/JPY CHF/JPY NZD/JPY").split())
# Cours du dollar dans d'autres devises, en plus de multi_actifs.CURRENCIES.
CURRENCIES: Tuple[str, ...] = tuple("GHS XAF ZMW ETB TZS UGX DZD MZN UYU PYG BOB CRC DOP GTQ".split())
CURRENCY_NAME: Dict[str, str] = dict(x.split(":") for x in (
    "DKK:couronne danoise|ILS:shekel israélien|NOK:couronne norvégienne|SEK:couronne suédoise|HKD:dollar de Hong Kong"
    "|SGD:dollar de Singapour|BRL:réal brésilien|CLP:peso chilien|COP:peso colombien|MXN:peso mexicain"
    "|PEN:sol péruvien|CZK:couronne tchèque|EGP:livre égyptienne|HUF:forint hongrois|KWD:dinar koweïtien"
    "|PLN:zloty polonais|QAR:riyal du Qatar|SAR:riyal saoudien|ZAR:rand sud-africain|TRY:livre turque"
    "|AED:dirham des Émirats|CNY:yuan chinois|INR:roupie indienne|IDR:roupie indonésienne|KRW:won sud-coréen"
    "|MYR:ringgit malaisien|PHP:peso philippin|TWD:dollar de Taïwan|THB:baht thaïlandais|RON:leu roumain"
    "|BHD:dinar de Bahreïn|ISK:couronne islandaise|JOD:dinar jordanien|KZT:tenge kazakh|KES:shilling kényan"
    "|MUR:roupie mauricienne|MAD:dirham marocain|OMR:rial omanais|RSD:dinar serbe|TND:dinar tunisien"
    "|XOF:franc CFA d'Afrique de l'Ouest|BDT:taka du Bangladesh|PKR:roupie pakistanaise|LKR:roupie du Sri Lanka"
    "|VND:dong vietnamien|ARS:peso argentin|JMD:dollar jamaïcain|TTD:dollar de Trinité-et-Tobago"
    "|LBP:livre libanaise|NGN:naira nigérian|UAH:hryvnia ukrainienne|GHS:cedi ghanéen|XAF:franc CFA d'Afrique centrale"
    "|ZMW:kwacha zambien|ETB:birr éthiopien|TZS:shilling tanzanien|UGX:shilling ougandais|DZD:dinar algérien"
    "|MZN:metical du Mozambique|UYU:peso uruguayen|PYG:guarani paraguayen|BOB:boliviano|CRC:colon du Costa Rica"
    "|DOP:peso dominicain|GTQ:quetzal du Guatemala").split("|"))
# Parité fixe ou tenue par la banque centrale : pas de tendance à suivre.
PEGGED = frozenset("HKD SAR AED QAR BHD OMR JOD KWD DKK XOF XAF BOB".split())

# Ce que compte un cours de matière première : la monnaie, et pour combien
# (monnaies lues chez Yahoo le 24/12/2026 ; quantités des contrats).
_PRICED = {"$ l'once": "or argent platine palladium", "$ le baril": "wti brent", "$ le gallon": "essence fioul",
           "$ la tonne": "aluminium fer charbon", "$ la livre": "cuivre", "$ la part": "cacao", "$ CA la part": "uranium",
           "$ le million de BTU": "gaz", "€ le mégawattheure": "gazeurope", "$ les 100 livres": "riz lait",
           "$ la tonne courte": "tourteau", "$ les 1 000 pieds-planches": "bois",
           "cents le boisseau": "ble bledur mais soja avoine",
           "cents la livre": "cafe sucre coton jusorange huilesoja bovins jeunesbovins porc"}
PRICED: Dict[str, str] = {code: unit for unit, codes in _PRICED.items() for code in codes.split()}

INDICES: Tuple[Tuple[str, str, str], ...] = (
    ("stoxx50", "Euro Stoxx 50 (zone euro)", "^STOXX50E"), ("stoxx600", "Stoxx Europe 600", "^STOXX"),
    ("euronext100", "Euronext 100", "^N100"), ("mdax", "MDAX (Allemagne, valeurs moyennes)", "^MDAXI"),
    ("ftse250", "FTSE 250 (Royaume-Uni, valeurs moyennes)", "^FTMC"), ("sp400", "S&P 400 (États-Unis, valeurs moyennes)", "^MID"),
    ("semiconducteurs", "Semi-conducteurs (indice de Philadelphie)", "^SOX"),
    ("hscei", "Hang Seng China Enterprises", "^HSCE"), ("monde", "Fonds MSCI Monde entier (ACWI, en $)", "ACWI"),
    ("emergents", "Fonds MSCI Marchés émergents (EEM, en $)", "EEM"),
    ("puces", "Fonds des fabricants de puces (SMH)", "SMH"), ("logiciels", "Fonds des logiciels américains (IGV)", "IGV"),
    ("memoires", "Fonds des mémoires informatiques (DRAM)", "DRAM"), ("ia", "Fonds de l'IA et des technologies (ARTY)", "ARTY"),
    ("chinetech", "Fonds des technologies chinoises (KSTR)", "KSTR"),
    ("bresilpetites", "Fonds des petites sociétés du Brésil (EWZS)", "EWZS"))

BONDS: Tuple[Tuple[str, str, str], ...] = (
    ("agg", "Toutes les obligations américaines (ETF AGG)", "AGG"),
    ("govt", "Obligations d'État US, toutes durées (ETF GOVT)", "GOVT"),
    ("iei", "Obligations d'État US à 3-7 ans (ETF IEI)", "IEI"),
    ("tlh", "Obligations d'État US à 10-20 ans (ETF TLH)", "TLH"),
    ("vglt", "Obligations d'État US longues (ETF VGLT)", "VGLT"),
    ("tip", "Obligations d'État US indexées sur l'inflation (ETF TIP)", "TIP"),
    ("lqd", "Obligations de grandes entreprises US (ETF LQD)", "LQD"),
    ("vcit", "Obligations d'entreprises US à 5-10 ans (ETF VCIT)", "VCIT"),
    ("vcsh", "Obligations d'entreprises US à 1-5 ans (ETF VCSH)", "VCSH"),
    ("hyg", "Obligations d'entreprises à haut rendement (ETF HYG)", "HYG"),
    ("mbb", "Prêts immobiliers américains (ETF MBB)", "MBB"),
    ("muni", "Obligations de villes et d'États américains (ETF MUB)", "MUB"),
    ("emb", "Obligations d'État de pays émergents (ETF EMB)", "EMB"),
    ("igov", "Obligations d'État hors États-Unis (ETF IGOV)", "IGOV"),
    ("bndx", "Obligations du monde hors États-Unis (ETF BNDX)", "BNDX"),
    ("euro710", "Obligations d'État de la zone euro à 7-10 ans (Amsterdam)", "IBGM.AS"),
    ("eurolong", "Obligations d'État de la zone euro à 15-30 ans (Amsterdam)", "IBGL.AS"),
    ("eurocorp", "Obligations d'entreprises en euros (Amsterdam)", "IEAC.AS"))

# Actions en jetons chez Binance : « code nom » ; symbole Yahoo = le code en
# capitales, jeton = ce symbole suivi de B. Puis celles de Hong Kong.
_ON_BINANCE = (
    "sndk SanDisk|crcl Circle|nbis Nebius|bnc BNB Standard|coin Coinbase|usar USA Rare Earth|bmnr BitMine"
    "|skhy SK Hynix (certificat américain)|crwv CoreWeave|gpro GoPro|iren IREN|mrvl Marvell|avgo Broadcom|baba Alibaba"
    "|hood Robinhood|lite Lumentum|axti AXT|aaoi Applied Optoelectronics|asts AST SpaceMobile|cbrs Cerebras"
    "|shaz SharonAI|mrna Moderna|fwdi Forward Industries|orcl Oracle|cyph Cypherpunk Technologies|cohr Coherent"
    "|djt Trump Media|nflx Netflix|qnt Quantinuum|bot RoboStrategy|secz Securitize|usde StablecoinX|asml ASML"
    "|pltr Palantir|flnc Fluence Energy|alab Astera Labs|crdo Credo Technology|rklb Rocket Lab|arm Arm"
    "|wdc Western Digital|amat Applied Materials|glw Corning|agpu Axe Compute|crwd CrowdStrike|qcom Qualcomm"
    "|hims Hims & Hers|gev GE Vernova|lly Eli Lilly|ibm IBM|amc AMC Entertainment|hpe Hewlett Packard Enterprise"
    "|gs Goldman Sachs|stx Seagate|dell Dell|app AppLovin|peng Penguin Solutions|smci Super Micro Computer"
    "|ttwo Take-Two (GTA)|bb BlackBerry|vst Vistra|crm Salesforce|bsp Bending Spoons|pdd PDD (Temu)|nok Nokia"
    "|frhc Freedom Holding|nu Nu Holdings (Nubank)|rddt Reddit|gme GameStop|wen Wendy's|mdb MongoDB"
    "|meli MercadoLibre|zm Zoom|cost Costco|adbe Adobe|pypl PayPal|jpm JPMorgan Chase").split("|")
_HONG_KONG: Tuple[Tuple[str, str, str, str], ...] = (        # code, nom, symbole Yahoo, jeton de Binance
    ("tencent", "Tencent", "0700.HK", "TENCENTB"), ("byd", "BYD", "1211.HK", "BYDB"),
    ("xiaomi", "Xiaomi", "1810.HK", "XIAOMIB"), ("meituan", "Meituan", "3690.HK", "MEITUANB"),
    ("kuaishou", "Kuaishou", "1024.HK", "KUAISHOUB"), ("popmart", "Pop Mart", "9992.HK", "POPMARTB"),
    ("minimax", "MiniMax", "0100.HK", "MINIMAXB"), ("zhipu", "Z.AI (Zhipu)", "2513.HK", "ZHIPUB"),
    ("zhongji", "Zhongji Innolight", "3308.HK", "ZHONGJIB"), ("gigadevice", "GigaDevice", "3986.HK", "GIGADEVB"),
    ("brkb", "Berkshire Hathaway", "BRK-B", "BRKBB"))
# Grandes sociétés cotées à New York, sans jeton : achetées en fraction.
_NEW_YORK = (
    "wmt Walmart|jnj Johnson & Johnson|v Visa|ma Mastercard|pg Procter & Gamble|ko Coca-Cola|pep PepsiCo"
    "|mcd McDonald's|dis Disney|nke Nike|ba Boeing|cat Caterpillar|xom ExxonMobil|cvx Chevron|pfe Pfizer|mrk Merck"
    "|abbv AbbVie|unh UnitedHealth|bac Bank of America|wfc Wells Fargo|ms Morgan Stanley|ge GE Aerospace|hon Honeywell"
    "|ups UPS|t AT&T|vz Verizon|csco Cisco|txn Texas Instruments|intu Intuit|now ServiceNow|uber Uber|abnb Airbnb"
    "|shop Shopify|spot Spotify|sony Sony|tm Toyota|hmc Honda|sap SAP|nvo Novo Nordisk|azn AstraZeneca|shel Shell"
    "|bp BP|hsbc HSBC|ul Unilever|deo Diageo|rio Rio Tinto|bhp BHP|vale Vale|pbr Petrobras|infy Infosys|hdb HDFC Bank"
    "|c Citigroup|blk BlackRock|schw Charles Schwab|axp American Express|tmo Thermo Fisher|abt Abbott|dhr Danaher"
    "|amgn Amgen|gild Gilead|isrg Intuitive Surgical|lmt Lockheed Martin|rtx RTX (Raytheon)|de John Deere|mmm 3M"
    "|low Lowe's|hd Home Depot|tgt Target|sbux Starbucks|bkng Booking|cmcsa Comcast|tmus T-Mobile US|nee NextEra Energy"
    "|duk Duke Energy|so Southern Company|lin Linde|fcx Freeport-McMoRan|nem Newmont|pm Philip Morris|mo Altria"
    "|f Ford|gm General Motors|rivn Rivian|lcid Lucid|snow Snowflake|panw Palo Alto Networks|net Cloudflare"
    "|ddog Datadog|zs Zscaler|team Atlassian|xyz Block|afrm Affirm|sofi SoFi|riot Riot Platforms|mara MARA Holdings"
    "|clsk CleanSpark").split("|")
# Cotées ailleurs : (code, nom, symbole Yahoo, titre de New York s'il existe).
_ELSEWHERE: Tuple[Tuple[str, str, str, str], ...] = (
    ("loreal", "L'Oréal", "OR.PA", ""), ("hermes", "Hermès", "RMS.PA", ""), ("airbus", "Airbus", "AIR.PA", ""),
    ("sanofi", "Sanofi", "SAN.PA", "SNY"), ("bnp", "BNP Paribas", "BNP.PA", ""), ("socgen", "Société Générale", "GLE.PA", ""),
    ("creditagricole", "Crédit Agricole", "ACA.PA", ""), ("axa", "AXA", "CS.PA", ""),
    ("airliquide", "Air Liquide", "AI.PA", ""), ("schneider", "Schneider Electric", "SU.PA", ""),
    ("safran", "Safran", "SAF.PA", ""), ("vinci", "Vinci", "DG.PA", ""), ("danone", "Danone", "BN.PA", ""),
    ("carrefour", "Carrefour", "CA.PA", ""), ("orange", "Orange", "ORA.PA", ""), ("engie", "Engie", "ENGI.PA", ""),
    ("renault", "Renault", "RNO.PA", ""), ("stellantis", "Stellantis", "STLAP.PA", "STLA"),
    ("michelin", "Michelin", "ML.PA", ""), ("kering", "Kering", "KER.PA", ""), ("vivendi", "Vivendi", "VIV.PA", ""),
    ("bollore", "Bolloré", "BOL.PA", ""), ("capgemini", "Capgemini", "CAP.PA", ""),
    ("essilor", "EssilorLuxottica", "EL.PA", ""), ("pernod", "Pernod Ricard", "RI.PA", ""),
    ("dassault", "Dassault Systèmes", "DSY.PA", ""), ("stmicro", "STMicroelectronics", "STMPA.PA", "STM"),
    ("veolia", "Veolia", "VIE.PA", ""), ("saintgobain", "Saint-Gobain", "SGO.PA", ""),
    ("publicis", "Publicis", "PUB.PA", ""), ("thales", "Thales", "HO.PA", ""),
    ("teleperformance", "Teleperformance", "TEP.PA", ""), ("siemens", "Siemens", "SIE.DE", ""),
    ("allianz", "Allianz", "ALV.DE", ""), ("bmw", "BMW", "BMW.DE", ""), ("mercedes", "Mercedes-Benz", "MBG.DE", ""),
    ("volkswagen", "Volkswagen", "VOW3.DE", ""), ("basf", "BASF", "BAS.DE", ""), ("bayer", "Bayer", "BAYN.DE", ""),
    ("telekom", "Deutsche Telekom", "DTE.DE", ""), ("adidas", "Adidas", "ADS.DE", ""),
    ("rheinmetall", "Rheinmetall", "RHM.DE", ""), ("nestle", "Nestlé", "NESN.SW", ""),
    ("novartis", "Novartis", "NOVN.SW", "NVS"), ("ubs", "UBS", "UBSG.SW", "UBS"), ("inditex", "Inditex (Zara)", "ITX.MC", ""),
    ("iberdrola", "Iberdrola", "IBE.MC", ""), ("santander", "Santander", "SAN.MC", "SAN"),
    ("ferrari", "Ferrari", "RACE.MI", "RACE"), ("eni", "Eni", "ENI.MI", "E"), ("intesa", "Intesa Sanpaolo", "ISP.MI", ""),
    ("unicredit", "UniCredit", "UCG.MI", ""), ("nintendo", "Nintendo", "7974.T", ""), ("softbank", "SoftBank", "9984.T", ""),
    ("samsung", "Samsung Electronics", "005930.KS", ""), ("reliance", "Reliance Industries", "RELIANCE.NS", ""),
    ("tcs", "Tata Consultancy Services", "TCS.NS", ""), ("naspers", "Naspers", "NPN.JO", ""), ("mtn", "MTN", "MTN.JO", ""))

# Actions dont le code est un nom (« airbus »), pas un symbole de bourse.
LONG_CODES = frozenset(r[0] for r in _HONG_KONG + _ELSEWHERE)


def _pairs(rows: List[str]) -> List[Tuple[str, str]]:
    return [(code, name) for code, _space, name in (r.partition(" ") for r in rows)]


def _of(category: str, rows: Tuple[Tuple[str, str, str], ...]) -> List[Row]:
    return [(code, name, category, symbol) for code, name, symbol in rows]


MORE: Tuple[Row, ...] = tuple(
    _of("Matières premières", COMMODITIES)
    + [(code, pair, "Devises", pair.replace("/", "") + "=X") for code, pair in CROSSES]
    + _of("Indices", INDICES) + _of("Obligations", BONDS)
    + [(code, name, "Actions", code.upper()) for code, name in _pairs(_ON_BINANCE)]
    + [(code, name, "Actions", symbol) for code, name, symbol, _token in _HONG_KONG]
    + [(code, name, "Actions", code.upper()) for code, name in _pairs(_NEW_YORK)]
    + [(code, name, "Actions", symbol) for code, name, symbol, _us in _ELSEWHERE])

# ---------- Où ils s'achètent (acces.py) ----------
TOKENS: Dict[str, str] = {
    **{code: code.upper() + "B" for code, _name in _pairs(_ON_BINANCE)},
    **{code: token for code, _name, _symbol, token in _HONG_KONG},
    "semiconducteurs": "SOXXB", "puces": "SMHB", "logiciels": "IGVB", "memoires": "DRAMB", "ia": "ARTYB",
    "chinetech": "KSTRB", "bresilpetites": "EWZSB"}
FUNDS: Dict[str, str] = {
    "stoxx50": "FEZ", "sp400": "MDY", "semiconducteurs": "SOXX", "monde": "ACWI", "emergents": "EEM", "puces": "SMH",
    "logiciels": "IGV", "memoires": "DRAM", "ia": "ARTY", "chinetech": "KSTR", "bresilpetites": "EWZS",
    **{code: symbol for code, _name, symbol in BONDS if "." not in symbol}}
SHARES: Dict[str, str] = {                   # titres de New York, achetés en fraction
    **{code: code.upper() for code, _name in _pairs(_NEW_YORK)},
    **{code: us for code, _name, _symbol, us in _ELSEWHERE if us}}
# Contrats de change (0,01 lot) : croisements, puis devises moins échangées, au
# coût supposé par côté (écart typique d'un compte de particulier).
CROSS_COST, MINOR_COST = 0.0002, 0.0007
LOTS: Dict[str, Tuple[str, float]] = {
    **{code: (code.upper(), CROSS_COST) for code, _pair in CROSSES},
    **{f"fx_{c.lower()}": (f"USD{c}", MINOR_COST) for c in "NOK SEK SGD MXN ZAR PLN HUF CZK TRY ILS THB".split()},
    "fx_cny": ("USDCNH", MINOR_COST)}
