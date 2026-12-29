"""
De quelle valeur parle-t-on ? Une question ou une commande nomme une valeur
comme on la dit : « Toyota », « la couronne suédoise », « SHIB », « l'or »,
« EUR/USD », « apple ». `find` la retrouve dans le catalogue, quelle que soit sa
section (docs/VALEURS.md). Rachelle, la commande `valeurs`, celle des sections
et la vérification des réponses s'en servent.

Beaucoup de noms sont aussi des mots de tous les jours (Orange, Target, Test,
Opinion, « or » en anglais…) ou du vocabulaire du bot (momentum, flux, quant).
Ceux-là ne comptent qu'annoncés (« cours d'Orange », « l'action Target »), ou
écrits avec leur majuscule au milieu d'une phrase. Un symbole compte en
capitales (« SOL », « NVDA »), sauf dans un message tout en capitales.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache
from typing import (
    Any,
    Dict,
    FrozenSet,
    Iterator,
    List,
    Mapping,
    NamedTuple,
    Sequence,
    Set,
    Tuple,
)

from . import acces, analyste, market_watch
from . import marches_elargis as me
from .texte import a_plat

# Noms des cryptos que leur nom officiel ne donne pas (celles d'origine : market_watch.ASSET_NAMES).
CRYPTOS: Dict[str, Tuple[str, ...]] = {
    "sol": ("solana",), "near": ("near protocol",), "pepe": ("pepe",), "hype": ("hyperliquid",),
    "ena": ("ethena",), "sui": ("sui",), "wld": ("worldcoin",), "zro": ("layerzero", "layer zero"),
    "inj": ("injective",), "tao": ("bittensor",), "lista": ("lista dao",), "sahara": ("sahara ai",),
    "wlfi": ("world liberty financial", "world liberty"), "fet": ("fetch ai",),
    "pump": ("pump fun", "pumpfun"), "qnt": ("quant network",), "arb": ("arbitrum",), "one": ("harmony one",),
    "hbar": ("hedera",), "mubarak": ("mubarak",), "trump": ("official trump",),
    "atm": ("atletico de madrid", "atletico madrid"), "avax": (), "mmt": (), "prom": ()}
_MORE_CRYPTOS: Dict[str, Tuple[str, ...]] = {
    "shib": ("shiba", "shiba inu"), "pol": ("polygon", "matic"), "wif": ("dogwifhat", "dog wif hat"), "xlm": ("stellar",),
    "ens": ("ethereum name service",), "jup": ("jupiter exchange",), "bttc": ("bittorrent",), "cake": ("pancake swap",),
    "render": ("render token",), "1000sats": ("sats ordinals",), "psg": ("paris saint germain",), "bar": ("fc barcelona",)}
# Les autres marchés, tels qu'on les dit en français et en anglais.
SPOKEN: Dict[str, Tuple[str, ...]] = {
    "eurusd": ("euro", "euro dollar"), "gbpusd": ("livre", "livre sterling", "pound", "pound sterling", "sterling"),
    "usdjpy": ("yen", "yen japonais", "japanese yen"), "usdchf": ("franc suisse", "swiss franc"),
    "audusd": ("dollar australien", "australian dollar"), "usdcad": ("dollar canadien", "canadian dollar", "huard", "loonie"),
    "nzdusd": ("dollar neo zelandais", "new zealand dollar"),
    "dxy": ("dollar", "dollar americain", "dollar index", "us dollar", "indice dollar", "billet vert", "greenback"),
    "fx_xof": ("franc cfa", "cfa", "fcfa", "cfa franc"), "fx_cny": ("yuan", "renminbi"), "fx_inr": ("roupie", "rupee"),
    "sp500": ("sp500", "sp 500", "s p"), "nasdaq100": ("nasdaq",), "cac40": ("cac", "cac40"), "dow": ("dow",),
    "ftse": ("ftse",), "nikkei": ("nikkei",), "stoxx50": ("eurostoxx 50", "eurostoxx", "stoxx 50"),
    "stoxx600": ("stoxx 600",), "russell2000": ("russell",), "nifty": ("nifty",), "ibex": ("ibex",),
    "ca_tsx": ("tsx",), "nl_aex": ("aex",), "be_bel20": ("bel20",), "kr_kospi": ("kospi",), "tw_taiex": ("taiex",),
    "tr_bist100": ("bist",), "mx_ipc": ("indice mexicain",), "monde": ("msci world", "msci monde"),
    "emergents": ("marches emergents", "emerging markets"), "semiconducteurs": ("semi conducteurs", "semiconductors"),
    "googl": ("google", "alphabet inc"), "mstr": ("microstrategy",), "meta": ("facebook",), "tte": ("total", "total energies"),
    "mc": ("louis vuitton",), "coin": ("coinbase",), "socgen": ("socgen",), "bnp": ("bnp",), "samsung": ("samsung",),
    "mercedes": ("mercedes",), "volkswagen": ("vw",), "tcs": ("tata consultancy", "tcs"), "gm": ("gm",), "ko": ("coca cola", "coca"),
    "mcd": ("mcdonald", "mcdonalds"), "jpm": ("jp morgan", "jpmorgan"), "ge": ("general electric",), "disney": ("disney",),
    "brkb": ("berkshire",), "tsm": ("tsmc",), "xyz": ("block inc",), "dis": ("walt disney",), "novartis": ("novartis",),
    "ble": ("ble tendre",), "bledur": ("ble dur",), "riz": ("riz", "rice"), "avoine": ("oats",), "cacao": ("cocoa",),
    "jusorange": ("jus d orange", "orange juice"), "huilesoja": ("soybean oil",), "tourteau": ("tourteau", "soybean meal"),
    "bovins": ("bovins", "betail", "cattle", "live cattle"), "jeunesbovins": ("jeunes bovins", "feeder cattle"),
    "porc": ("porc", "lean hogs", "hogs", "pork"), "lait": ("lait", "milk"), "bois": ("bois", "lumber"),
    "fer": ("minerai de fer", "iron ore"), "charbon": ("charbon", "coal"),
    "gazeurope": ("gaz europeen", "gaz ttf", "ttf", "european gas"), "tlt": ("obligations a 20 ans",),
    "or": ("xaut", "pax gold", "tether gold"),
    "brvm_sgbc": ("sgbci", "sgci"), "brvm_sibc": ("sib",), "brvm_bicc": ("bicici",), "brvm_sdcc": ("sodeci",),
    "brvm_sdsc": ("agl",), "brvm_etit": ("eti", "ecobank togo"), "brvm_cfac": ("cfao",), "brvm_boac": ("boa",),
    "brvm_cbibf": ("coris bank", "coris")}
# Le nom anglais des marchés dont le nom français ne se comprend pas ailleurs.
ENGLISH: Dict[str, str] = dict(x.split(":", 1) for x in (
    "or:Gold|argent:Silver|platine:Platinum|palladium:Palladium|cuivre:Copper|aluminium:Aluminium|brent:Brent crude"
    "|wti:WTI crude|gaz:Natural gas|essence:Gasoline (RBOB)|fioul:Heating oil (diesel)|ble:Wheat|mais:Corn|soja:Soybeans"
    "|cafe:Coffee|sucre:Sugar|coton:Cotton|cacao:Cocoa (London fund)|jusorange:Orange juice|riz:Rough rice|avoine:Oats"
    "|bledur:Kansas hard wheat|huilesoja:Soybean oil|tourteau:Soybean meal|bovins:Live cattle"
    "|jeunesbovins:Feeder cattle|porc:Lean hogs|lait:Milk (class III)|bois:Lumber|fer:Iron ore"
    "|charbon:Coal delivered in Europe|gazeurope:European natural gas (TTF)|uranium:Uranium (Sprott fund)"
    "|dxy:US dollar index (DXY)"
    "|tlt:US Treasuries over 20 years (TLT)|ief:US Treasuries 7-10 years (IEF)|shy:US Treasuries 1-3 years (SHY)"
    "|agg:All US bonds (AGG)|govt:US Treasuries, all maturities (GOVT)|iei:US Treasuries 3-7 years (IEI)"
    "|tlh:US Treasuries 10-20 years (TLH)|vglt:Long US Treasuries (VGLT)|tip:US inflation-linked Treasuries (TIP)"
    "|lqd:Large US company bonds (LQD)|vcit:US company bonds 5-10 years (VCIT)|vcsh:US company bonds 1-5 years (VCSH)"
    "|hyg:US high-yield company bonds (HYG)|mbb:US mortgage bonds (MBB)|muni:US municipal bonds (MUB)"
    "|emb:Emerging-market government bonds (EMB)|igov:Government bonds outside the US (IGOV)"
    "|bndx:World bonds outside the US (BNDX)|euro710:Euro-area government bonds 7-10 years (Amsterdam)"
    "|eurolong:Euro-area government bonds 15-30 years (Amsterdam)|eurocorp:Company bonds in euros (Amsterdam)"
    "|qqq:Nasdaq 100 fund (QQQB)|tsm:TSMC (US certificate)|skhy:SK Hynix (US certificate)"
    "|stoxx50:Euro Stoxx 50 (euro area)|mdax:MDAX (Germany, mid caps)|ftse250:FTSE 250 (United Kingdom, mid caps)"
    "|sp400:S&P 400 (United States, mid caps)|semiconducteurs:Semiconductors (Philadelphia index)"
    "|monde:MSCI World fund (ACWI)|emergents:MSCI Emerging Markets fund (EEM)|puces:Chip makers fund (SMH)"
    "|logiciels:US software fund (IGV)|memoires:Computer memory fund (DRAM)|ia:AI and technology fund (ARTY)"
    "|chinetech:Chinese technology fund (KSTR)|bresilpetites:Brazil small caps fund (EWZS)|gr_athex:Athens general index (Greece)"
    "|sp500:S&P 500 (United States)|nasdaq100:Nasdaq 100 (United States)|dow:Dow Jones (United States)"
    "|russell2000:Russell 2000 (United States)|nasdaqcomp:Nasdaq Composite (United States)|cac40:CAC 40 (France)|dax:DAX (Germany)"
    "|nikkei:Nikkei 225 (Japan)|ftse:FTSE 100 (United Kingdom)|ftsemib:FTSE MIB (Italy)|ibex:IBEX 35 (Spain)"
    "|shanghai:Shanghai Composite (China)|hangseng:Hang Seng (Hong Kong)|hscei:Hang Seng China Enterprises (Hong Kong)"
    "|nifty:Nifty 50 (India)|bovespa:Bovespa (Brazil)|stoxx600:Stoxx Europe 600 (Europe)|euronext100:Euronext 100 (Europe)"
    "|at_atx:ATX (Austria)|be_bel20:BEL 20 (Belgium)|dk_omxc25:OMX Copenhagen 25 (Denmark)|fi_omxh25:OMX Helsinki 25 (Finland)"
    "|ie_iseq:ISEQ (Ireland)|il_ta35:TA-35 (Israel)|nl_aex:AEX (Netherlands)|no_obx:OBX (Norway)|se_omxs30:OMX Stockholm 30 (Sweden)"
    "|ch_smi:SMI (Switzerland)|au_asx200:S&P/ASX 200 (Australia)|nz_nzx50:S&P/NZX 50 (New Zealand)|sg_sti:STI (Singapore)"
    "|cl_ech:MSCI Chile fund (ECH)|co_colcap:COLCAP fund (Colombia)|mx_ipc:IPC (Mexico)|pe_epu:MSCI Peru fund (EPU)"
    "|kw_kwt:MSCI Kuwait fund (KWT)|pl_epol:MSCI Poland fund (EPOL)|qa_qat:MSCI Qatar fund (QAT)|sa_ksa:MSCI Saudi Arabia fund (KSA)"
    "|za_jse:FTSE/JSE All Share (South Africa)|tr_bist100:BIST 100 (Turkey)|ae_uae:MSCI United Arab Emirates fund (UAE)"
    "|id_jci:Jakarta Composite (Indonesia)|kr_kospi:KOSPI (South Korea)|my_klci:FTSE Bursa Malaysia KLCI (Malaysia)"
    "|ph_ephe:MSCI Philippines fund (EPHE)|tw_taiex:TAIEX (Taiwan)|th_thd:MSCI Thailand fund (THD)|ee_omxt:OMX Tallinn (Estonia)"
    "|lv_omxr:OMX Riga (Latvia)|lt_omxv:OMX Vilnius (Lithuania)|vn_vn30:VN30 fund (Vietnam)|ar_argt:MSCI Argentina fund (ARGT)"
    "|us_nya:NYSE Composite (United States)|cn_szse:SZSE Component (China, Shenzhen)|in_sensex:Sensex (India)"
    ).split("|"))
_CURRENCY = dict(x.split(":") for x in (
    "DKK:Danish krone|ILS:Israeli shekel|NOK:Norwegian krone|SEK:Swedish krona|HKD:Hong Kong dollar|SGD:Singapore dollar"
    "|BRL:Brazilian real|CLP:Chilean peso|COP:Colombian peso|MXN:Mexican peso|PEN:Peruvian sol|CZK:Czech koruna"
    "|EGP:Egyptian pound|HUF:Hungarian forint|KWD:Kuwaiti dinar|PLN:Polish zloty|QAR:Qatari riyal|SAR:Saudi riyal"
    "|ZAR:South African rand|TRY:Turkish lira|AED:UAE dirham|CNY:Chinese yuan|INR:Indian rupee|IDR:Indonesian rupiah"
    "|KRW:South Korean won|MYR:Malaysian ringgit|PHP:Philippine peso|TWD:Taiwan dollar|THB:Thai baht|RON:Romanian leu"
    "|BHD:Bahraini dinar|ISK:Icelandic krona|JOD:Jordanian dinar|KZT:Kazakh tenge|KES:Kenyan shilling"
    "|MUR:Mauritian rupee|MAD:Moroccan dirham|OMR:Omani rial|RSD:Serbian dinar|TND:Tunisian dinar"
    "|XOF:West African CFA franc|BDT:Bangladeshi taka|PKR:Pakistani rupee|LKR:Sri Lankan rupee|VND:Vietnamese dong"
    "|ARS:Argentine peso|JMD:Jamaican dollar|TTD:Trinidad and Tobago dollar|LBP:Lebanese pound|NGN:Nigerian naira"
    "|UAH:Ukrainian hryvnia|GHS:Ghanaian cedi|XAF:Central African CFA franc|ZMW:Zambian kwacha|ETB:Ethiopian birr"
    "|TZS:Tanzanian shilling|UGX:Ugandan shilling|DZD:Algerian dinar|MZN:Mozambican metical|UYU:Uruguayan peso"
    "|PYG:Paraguayan guarani|BOB:Bolivian boliviano|CRC:Costa Rican colon|DOP:Dominican peso|GTQ:Guatemalan quetzal"
    ).split("|"))
ENGLISH.update({f"fx_{c.lower()}": f"USD/{c} ({name})" for c, name in _CURRENCY.items()})
# Les monnaies des grandes paires, en toutes lettres : (français, anglais).
_MONEY = {"EUR": ("euro", "euro"), "GBP": ("livre sterling", "pound sterling"), "JPY": ("yen", "Japanese yen"),
          "CHF": ("franc suisse", "Swiss franc"), "AUD": ("dollar australien", "Australian dollar"),
          "CAD": ("dollar canadien", "Canadian dollar"), "NZD": ("dollar néo-zélandais", "New Zealand dollar")}
_PAIRS = ("eurusd gbpusd usdjpy usdchf audusd usdcad nzdusd eurgbp eurjpy eurchf eurcad euraud eurnzd eursek eurnok eurpln eurtry "
          "gbpjpy gbpchf gbpaud gbpcad audjpy audcad audnzd cadjpy chfjpy nzdjpy").split()


def _in_words(pair: str) -> Tuple[str, str]:
    """« eurusd » → « euro » ; « eurgbp » → « euro contre livre sterling »."""
    sides = [_MONEY.get(c) or (me.CURRENCY_NAME[c], _CURRENCY[c]) for c in (pair[:3].upper(), pair[3:].upper()) if c != "USD"]
    return " contre ".join(s[0] for s in sides), " against ".join(s[1] for s in sides)


ENGLISH.update({p: f"{p[:3]}/{p[3:]}".upper() + f" ({_in_words(p)[1]})" for p in _PAIRS})
# Ce qui précise un nom français que ses seules lettres ne disent pas : « EUR/USD (euro) », « CAC 40 (France) ».
PRECISE: Dict[str, str] = {
    **{p: _in_words(p)[0] for p in _PAIRS},
    **dict.fromkeys(("sp500", "nasdaq100", "dow", "russell2000", "nasdaqcomp"), "États-Unis"),
    "cac40": "France", "dax": "Allemagne", "nikkei": "Japon", "ftse": "Royaume-Uni", "ftsemib": "Italie", "ibex": "Espagne",
    "shanghai": "Chine", "hangseng": "Hong Kong", "hscei": "Hong Kong", "nifty": "Inde", "bovespa": "Brésil",
    "stoxx600": "Europe", "euronext100": "Europe"}

# Noms qui sont aussi des mots courants : annoncés, ou avec leur majuscule au milieu d'une phrase.
_EVERYDAY = frozenset(a_plat(w) for w in (
    "3m|affirm|alphabet|amp|argent|arm|auction|band|beam|big time|block|blur|booking|boundless|carrefour|circle|civic|coca"
    "|coherent|compound|cosmos|curve|cyber|dash|dogs|dollar|dow|dusk|espresso|essence|flow|flux|four|gala|gram|gravity"
    "|harmony|hive|holo|iota|iq|joe|jupiter|just|kite|linea|lista|livre|lucid|mais|mantra|mega|memecoin|meta|midnight|mina"
    "|mira|momentum|movement|nano|near|neo|night|numeraire|ontology|opinion|optimism|or|oracle|orange|orca|pepe|pixels|plasma|plume|portal"
    "|predict|pound|quant|re|render|ronin|russell|s p|safran|saga|scroll|sentient|shell|sign|sky|sonic|space and time|spark"
    "|stacks|strategy|succinct|sun|super|sushi|synapse|take two|target|tensor|terra|test|the graph|the sandbox|threshold"
    "|total|treasure|treehouse|turbo|turtle|tutorial|ups|usual|vale|venus|verge|walrus|wax|woo|wormhole|zoom|dex|cow|won"
    "|real|colon|polygon|shiba").split("|"))
# Ceux-là sont surtout des sources ou des services dont le bot parle : jamais sans être annoncés.
_ANNOUNCED = frozenset(("google", "facebook", "reddit", "visa", "xai", "anthropic", "ipc", "enso", "memecoin"))
# Symboles qui sont aussi des mots ou des sigles : jamais sans être annoncés.
_NOT_SYMBOLS = frozenset((
    "act adx ai all an and app api as at auto bank be bot by cat city cost crm de dis do el en enso era et eu fil form ftt g gas "
    "gmt go good gps hd hit home hot ia id if il in ipc is it la le les lite long low ma me mega meme met mo ms my net new no "
    "not now of ok on one op open or og os ou pc people pm re red sc sent shop short so spot stop super team test the to tu tv "
    "uae uk un up us ue vix we wen win yes ksa qat").split())
# Des expressions où le mot n'est pas la valeur : la loi « GENIUS Act », un « meme coin » quelconque.
_EXPRESSIONS = frozenset(("genius act", "euro zone", "euro area", *(
    f"meme {w}" for w in ("coin", "coins", "token", "tokens", "crypto", "cryptos"))))
_POSSESSIVES = frozenset("mon ton son".split())      # « vendre mon or » n'est pas la crypto MON ; « cours de MON », « prix du ton » : si
_BEFORE_GOLD = frozenset("cours prix valeur tendance l acheter vendre mon ton son notre votre leur".split())
_PLACED = frozenset("acheter investir investis placer epargner".split())                     # « investir en or »
_THE = frozenset("le du au the".split())             # « le dollar recule » : la monnaie ; « 90 dollars » : un prix
_QUOTED = frozenset(("dow", "dow jones"))           # aussi une agence de presse : « polled by Dow Jones »
_QUOTES = frozenset("by par to told from selon".split())
_NUMBERS = frozenset(("four",))                      # « Four crypto insiders » : un nombre, pas la crypto Four
_SAFE_LOWER = frozenset((                            # symboles que l'on écrit souvent en minuscules
    "eth ada icp aave avax tao shib doge hbar arb nvda aapl msft amzn googl tsla axs egld gala imx fet inj").split())
# Ce qui annonce une valeur, et les petits mots permis entre les deux.
_ANNOUNCES = frozenset((
    "cours prix valeur valeurs action actions titre titres crypto cryptos jeton jetons token tokens coin devise devises monnaie "
    "indice fonds obligation cote cotation tendance vaut valent signal stop graphique analyse analyser acheter achat vendre "
    "vente infos info avis point fiche evolution price prices value stock stocks share shares currency index fund trend worth "
    "buy buying sell chart quote analysis outlook about info").split())
_SMALL = frozenset("de du des d l la le les un une sur the of a an for on in".split())
_AFTER = frozenset("monte montent baisse baissent grimpe chute progresse recule vaut cote rises falls rising falling".split())
_STOCK = frozenset("action actions titre titres stock stocks share shares".split())
_COIN = frozenset("crypto cryptos jeton jetons token tokens coin".split())
_KIND = frozenset("action titre stock share shares crypto jeton token coin".split())      # « orange action », « home crypto »


class Word(NamedTuple):
    """Un mot de la question : à plat, tel qu'écrit, et s'il ouvre une phrase."""
    flat: str
    raw: str
    first: bool


class Alias(NamedTuple):
    """Une façon de nommer des valeurs : ses mots, si c'est un symbole, et leurs clés."""
    words: Tuple[str, ...]
    symbol: bool
    keys: Tuple[str, ...]


def _read(text: str) -> List[Word]:
    """Les mots d'une question, avec leur casse."""
    out, first = [], True
    for m in re.finditer(r"[^\W_]+|[.!?:;]+(?=\s|$)|\n", unicodedata.normalize("NFKC", text or "")):
        if not m[0][0].isalnum():
            first = True
            continue
        for flat in (a_plat(m[0]) or m[0].lower()).split():
            out.append(Word(flat, m[0], first))
            first = False
    return out


def _useful(part: str) -> bool:
    """Ce qu'un nom met entre parenthèses est-il un autre nom (« Nubank ») ?"""
    return bool(part) and not re.search(r"[$€,]|certificat|certificate|fonds|fund|ETF|\bans\b|classe|class|valeurs", part)


def _names(code: str, section: str, name: str, full: str) -> Iterator[str]:
    """Les noms d'une valeur, à plat ; ses symboles sont à part."""
    if section == acces.CRYPTO:
        yield a_plat(full) or full.lower()
        yield a_plat(re.sub(r" (?:Fan Token|Token|Network|Protocol|Finance)\b.*| \(.*", "", full)) or full.lower()
        yield from (a_plat(n) for n in (*market_watch.ASSET_NAMES.get(code, ()), *CRYPTOS.get(code, ()),
                                        *_MORE_CRYPTOS.get(code, ())))
        return
    base, _paren, inside = name.partition(" (")
    yield a_plat(base)
    if code.startswith("brvm_") and base.endswith("Côte d'Ivoire"):
        yield a_plat(base.removesuffix("Côte d'Ivoire") + "ci")
    inside = inside.rstrip(")")
    if section == "forex":
        yield a_plat(base.replace("/", ""))
        yield a_plat(_CURRENCY.get(code[3:].upper(), "")) if code.startswith("fx_") else ""
        yield a_plat(inside)
    elif section == "stocks" and _useful(inside):
        yield a_plat(inside)
    yield from SPOKEN.get(code, ())
    yield from analyste.ALIASES.get(code, ())


_MAJORS = {"eurusd": "eur", "gbpusd": "gbp", "usdjpy": "jpy", "usdchf": "chf", "audusd": "aud", "usdcad": "cad", "nzdusd": "nzd"}


def _symbols(code: str, section: str, symbol: str) -> Iterator[str]:
    """Les symboles d'une valeur : celui de la crypto, de l'action, du fonds, de la devise."""
    if section == "forex":
        yield code.removeprefix("fx_") if code.startswith("fx_") else _MAJORS.get(code, "")
    elif section == acces.CRYPTO or (section == "stocks" and code not in me.LONG_CODES):
        yield code
    if section in ("stocks", "bonds") and symbol:
        yield symbol.lower()


_COUNTRY = re.compile(r" (?:(?:Du )?(?:Côte d'Ivoire|Sénégal|Bénin|Burkina Faso|Mali|Niger|Togo))$")
_LONE = {n: c for n, c in (                          # « naira », « rand », « zloty »… : un seul pays, un mot suffit
    (a_plat(name).split()[0], code) for code, name in me.CURRENCY_NAME.items()) if n not in (
    "franc", "dollar", "peso", "couronne", "dinar", "livre", "roupie", "shilling", "dirham", "riyal", "rial", "sol")}


@lru_cache(maxsize=4)
def _index(table: Tuple[Tuple[str, str, str, str, str, str], ...]) -> Dict[str, List[Alias]]:
    """{premier mot : façons de nommer, la plus longue d'abord}."""
    keys: Dict[Tuple[Tuple[str, ...], bool], Set[str]] = {}
    for key, code, section, name, full, symbol in table:
        for n in {*_names(code, section, name, full)} - {""}:
            keys.setdefault((tuple(n.split()), False), set()).add(key)
        for s in {*_symbols(code, section, symbol)} - {""}:
            keys.setdefault(((s,), True), set()).add(key)
        if code.startswith("fx_") and _LONE.get(alone := a_plat(name.partition(" (")[2]).split(" ")[0]) == code[3:].upper():
            keys.setdefault(((alone,), False), set()).add(key)
    taken = {words for words, _symbol in keys}
    for key, code, section, name, _full, symbol in table:        # « PAXG », « SPY » : le jeton ou le fonds d'un marché
        if section in ("commodities", "indices") and symbol and (symbol.lower(),) not in taken:
            keys.setdefault(((symbol.lower(),), True), set()).add(key)
        if code.startswith("brvm_"):                             # « Sonatel » ; « Orange » seul reste celle de Paris
            short = tuple(a_plat(_COUNTRY.sub("", name)).split())
            if short and short not in taken:
                keys.setdefault((short, False), set()).add(key)
    out: Dict[str, List[Alias]] = {}
    for (words, symbol), found in keys.items():
        out.setdefault(words[0], []).append(Alias(words, symbol, tuple(sorted(found))))
    for aliases in out.values():
        aliases.sort(key=lambda a: (-len(a.words), a.symbol))
    return out


def _announced(words: Sequence[Word], i: int) -> FrozenSet[str]:
    """Les mots qui annoncent une valeur juste avant la place `i`, petits mots
    sautés, ou son genre juste après (« home crypto »)."""
    after = words[i + 1].flat if i + 1 < len(words) else ""
    common = words[i].flat in _NUMBERS or f"{words[i].flat} {after}" in _EXPRESSIONS
    said: Set[str] = {after} if after in _KIND and not common else set()
    for w in reversed(words[max(0, i - 5):i]):
        if w.flat in _ANNOUNCES:
            said.add(w.flat)
        elif w.flat not in _SMALL:
            break
    return frozenset(said)


def _titled(words: Sequence[Word]) -> bool:
    """Un titre de presse à l'anglaise (« Bitcoin Trades Near $47K ») : chaque
    mot y porte une majuscule, elle ne prouve donc rien."""
    long = [w for w in words if len(w.flat) > 3 and w.flat.isalpha()]
    return len(long) > 4 and sum(w.raw[:1].isupper() for w in long) > 0.7 * len(long)


def _counts(alias: Alias, words: Sequence[Word], i: int, loud: bool, section: Mapping[str, str], listed: bool) -> bool:
    """Cet alias, trouvé à la place `i`, désigne-t-il vraiment une valeur ici ?
    `listed` : une liste de valeurs (commande), pas une phrase."""
    n, w = len(alias.words), words[i]
    before = words[i - 1].flat if i else ""
    if len(words) == n:
        return True                                  # la question entière est ce nom : « or », « sun »
    if listed:
        return w.flat not in _SMALL
    if all(section[k] == "forex" for k in alias.keys) and (before.isdigit() or before in ("en", "in", "mille", "million", "millions")):
        return False                                 # « 50 000 FCFA », « le prix de l'or en dollar »
    said, after = _announced(words, i), words[i + n].flat if i + n < len(words) else ""
    if not said and f"{w.flat} {after}" in _EXPRESSIONS:
        return False
    if alias.symbol:
        if w.flat in _SMALL:                         # « prix de Toyota » n'est pas John Deere (DE)
            return bool(said) and w.raw.isupper() and not loud
        if len(w.flat) < 2:
            return bool(said & (_STOCK | _COIN)) and w.raw.isupper()
        shown = w.raw.isupper() and any(c.isalpha() for c in w.raw) and not loud
        if w.flat in _POSSESSIVES and not shown:
            return bool(said) and not after
        if w.flat in _NOT_SYMBOLS:                   # « Dollar Index at 106 » : pas la crypto AT ; « cours de at » : si
            return bool(said) and (shown or len(words) < 5)
        if said or w.flat in _SAFE_LOWER:
            return True
        return shown or (len(w.flat) > 2 and not re.search(r"[aeiouy0-9]", w.flat))
    name = " ".join(alias.words)
    if name == "or":                                 # « L'or recule », « mon or », « investir en or », « Or : la baisse continue »
        return before in _BEFORE_GOLD or (before == "en" and i > 1 and words[i - 2].flat in _PLACED) or (
            w.raw == "Or" and w.first and i + 1 < len(words) and words[i + 1].first)
    if name == "euro" and before == "zone":
        return False
    if name == "mais" and "ï" in w.raw.lower():
        return True
    if name in _ANNOUNCED:
        return bool(said)
    if name in _QUOTED and before in _QUOTES:
        return False
    if name not in _EVERYDAY or (name == "dollar" and before in _THE):
        return True
    return bool(said) or after in _AFTER or (w.raw[:1].isupper() and not w.first and not loud and name != "mais" and not _titled(words))


def _matches(alias: Alias, words: Sequence[Word], i: int) -> bool:
    """Les mots de cet alias sont-ils à la place `i` (« bitcoins » compte pour « bitcoin ») ?"""
    n = len(alias.words)
    if i + n > len(words):
        return False
    said = [w.flat for w in words[i:i + n]]
    if said[-1] != alias.words[-1] and alias.words[-1].endswith(("coin", "ether")) and said[-1] == alias.words[-1] + "s":
        said[-1] = alias.words[-1]
    return tuple(said) == alias.words


def _table(rows: Sequence[Mapping[str, Any]]) -> Tuple[Tuple[str, str, str, str, str, str], ...]:
    return tuple((r["key"], r["code"], r["section"], r["name"], r.get("full") or r["name"], r.get("symbol") or "") for r in rows)


def said(rows: Sequence[Mapping[str, Any]]) -> Set[str]:
    """Les noms de ces valeurs, à plat, sans ceux qui sont aussi des mots de
    tous les jours ; et les symboles des cryptos."""
    names = {" ".join(a.words) for aliases in _index(_table(rows)).values() for a in aliases if not a.symbol}
    coins = {str(r["code"]) for r in rows if r["section"] == acces.CRYPTO} - _NOT_SYMBOLS
    return {n for n in names | coins if len(n) > 2 and not n.isdigit()} - _EVERYDAY - _ANNOUNCED


# La page d'encyclopédie d'une devise que son nom de marché ne donne pas : (français, anglais).
_PAGES = {"eurusd": ("Euro", "Euro"), "gbpusd": ("Livre sterling", "Pound sterling"), "usdjpy": ("Yen", "Japanese yen"),
          "usdchf": ("Franc suisse", "Swiss franc"), "audusd": ("Dollar australien", "Australian dollar"),
          "usdcad": ("Dollar canadien", "Canadian dollar"), "nzdusd": ("Dollar néo-zélandais", "New Zealand dollar"),
          "dxy": ("Dollar américain", "U.S. Dollar Index")}


def article(r: Mapping[str, Any]) -> Tuple[str, str]:
    """Le titre d'encyclopédie qui parle de cette valeur (français, anglais) :
    « Toyota (entreprise) », « couronne suédoise », « SHIBA INU (cryptomonnaie) »."""
    code, section, full = str(r["code"]), r["section"], str(r.get("full") or r["name"])
    english = ENGLISH.get(code, full)
    if section == "bonds":
        return "Obligation (finance)", "Bond (finance)"
    if section == "forex":
        if code in _PAIRS and code not in _PAGES:            # deux monnaies face à face : aucune page à elles
            return "Marché des changes", "Currency pair"
        return _PAGES.get(code) or (full.partition(" (")[2].rstrip(")") or full, english.partition(" (")[2].rstrip(")") or english)
    kind = {acces.CRYPTO: ("cryptomonnaie", "cryptocurrency"), "stocks": ("entreprise", "company"),
            "commodities": ("matière première", "commodity"), "indices": ("indice boursier", "stock index")}[section]
    return f"{full.partition(' (')[0]} ({kind[0]})", f"{english.partition(' (')[0]} ({kind[1]})"


def find(text: str, rows: Sequence[Mapping[str, Any]], listed: bool = False) -> List[Mapping[str, Any]]:
    """Les valeurs du catalogue (`rows`) nommées dans ce texte, dans l'ordre où
    elles sont dites. `listed` : le texte est une liste de valeurs (« toyota or
    shib »), chaque mot en désigne une."""
    index, words, by_key = _index(_table(rows)), _read(text), {r["key"]: r for r in rows}
    of = {k: r["section"] for k, r in by_key.items()}
    letters = [c for c in (text or "") if c.isalpha()]
    loud = len(letters) >= 12 and sum(c.isupper() for c in letters) / len(letters) > 0.6
    found: Dict[str, Mapping[str, Any]] = {}
    i = 0
    while i < len(words):
        # « bitcoin » a son entrée ; « bitcoins » se cherche aussi au singulier.
        near = index.get(words[i].flat, []) + (index.get(words[i].flat[:-1], []) if words[i].flat.endswith("s") else [])
        hits = [a for a in near if _matches(a, words, i) and _counts(a, words, i, loud, of, listed)]
        if not hits:
            i += 1
            continue
        size = max(len(a.words) for a in hits)
        keys = [k for a in hits if len(a.words) == size for k in a.keys]
        said = _announced(words, i)
        if said & _STOCK and any(of[k] == "stocks" for k in keys):
            keys = [k for k in keys if of[k] == "stocks"]
        elif said & _COIN and any(of[k] == acces.CRYPTO for k in keys):
            keys = [k for k in keys if of[k] == acces.CRYPTO]
        found.update({k: by_key[k] for k in keys})
        i += size
    return list(found.values())
