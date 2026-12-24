"""
Où s'achète chaque marché que le bot suit, au prix de quels frais, et à partir
de quel ordre (docs/SECTIONS.md).

Les six sections (cryptos, devises, matières premières, indices, actions,
obligations) ne s'achètent pas au même endroit. Un seul accès est retenu par
marché, celui que les frais ne ruinent pas :

  - « binance » : cryptos, actions en jetons (bStocks) et or (PAXG). Ordre de
    5 USDT au moins ; 0,2 % par côté (frais et glissement), comme pour le bot ;
  - « fonds » : fonds coté à New York qui suit le marché, acheté en fraction
    chez un courtier (indices, obligations, la plupart des matières premières,
    euro, livre, dollar australien). Ordre de 1 à 5 $ selon le courtier : le
    bot compte 5 ; 0,05 % par côté ;
  - « action » : action cotée à New York, achetée en fraction, mêmes conditions ;
  - « lot » : contrat de change chez un courtier MetaTrader 5 (compte
    standard) : 0,01 lot, soit 1 000 unités de la première devise. Coût par
    côté : 0,01 % sur une grande paire, 0,02 % sur un croisement, 0,07 % sur une
    devise moins échangée. Sans levier, il faut avoir la somme entière ;
  - « unité » : un titre entier (LVMH par son certificat américain, le cacao
    par son fonds de Londres) ;
  - aucun accès connu en petite somme : le marché est suivi, jamais acheté,
    même en fictif.

L'euro et sept fonds d'indices existent aussi en jetons sur Binance. Leur stop
est si proche que 0,4 % de frais aller-retour y mange une grande part du
risque (docs/MULTI_ACTIFS.md) : le jeton est signalé, le fonds est retenu.

Vérifié le 24/12/2026 : jetons ouverts et ordre minimum dans les filtres
publics de Binance (relus ensuite chaque semaine par le bot), fonds encore
échangés à New York par leur cours chez Yahoo Finance. Disponibilité dans
votre pays : à vérifier chez la plateforme ou le courtier. Information et
argent fictif : aucun ordre réel ne part d'ici.
"""

from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import marches_elargis as me
from . import multi_actifs as ma
from . import trend_strategy as ts
from .commun import as_number

# (identifiant, nom), dans l'ordre du panneau ; hors cryptos, les identifiants
# des pages de marchés (multi_actifs.CLASSES).
CRYPTO = "crypto"
SECTIONS: Tuple[Tuple[str, str], ...] = (
    (CRYPTO, "Cryptos"), ("forex", "Devises"), ("commodities", "Matières premières"), ("indices", "Indices"),
    ("stocks", "Actions"), ("bonds", "Obligations"))
SECTION_NAME = dict(SECTIONS)
SECTION_OF = {category: tab for tab, category in ma.CLASSES}
QUOTE = "/usdt"                      # clé d'une crypto (« btc/usdt ») : jamais confondue avec un autre marché

# Jetons de Binance, face à l'USDT (hors cryptos).
TOKENS: Dict[str, str] = {
    "or": "PAXG", "eurusd": "EUR", "sp500": "SPYB", "nasdaq100": "QQQB", "russell2000": "IWMB", "nikkei": "EWJB",
    "kr_kospi": "EWYB", "tw_taiex": "EWTB", "bovespa": "EWZB", "nvda": "NVDAB", "aapl": "AAPLB", "msft": "MSFTB",
    "amzn": "AMZNB", "googl": "GOOGLB", "meta": "METAB", "tsla": "TSLAB", "mu": "MUB", "intc": "INTCB",
    "mstr": "MSTRB", "be": "BEB", "tsm": "TSMB", "amd": "AMDB", "ant": "ANTB", "spcx": "SPCXB", **me.TOKENS}
# Fonds cotés à New York : le même marché, ou le même pays (indice MSCI) ; leur
# cours peut s'écarter de l'indice (monnaie, frais de gestion, contrats).
FUNDS: Dict[str, str] = {
    "argent": "SLV", "wti": "USO", "brent": "BNO", "gaz": "UNG", "cuivre": "CPER", "platine": "PPLT",
    "palladium": "PALL", "ble": "WEAT", "mais": "CORN", "soja": "SOYB", "sucre": "CANE", "essence": "UGA",
    "eurusd": "FXE", "gbpusd": "FXB", "audusd": "FXA", "dxy": "UUP",
    "sp500": "SPY", "nasdaq100": "QQQ", "dow": "DIA", "russell2000": "IWM", "nasdaqcomp": "ONEQ", "cac40": "EWQ",
    "dax": "EWG", "ftse": "EWU", "ftsemib": "EWI", "ibex": "EWP", "nikkei": "EWJ", "shanghai": "ASHR",
    "hangseng": "EWH", "nifty": "INDY", "bovespa": "EWZ", "ca_tsx": "EWC", "at_atx": "EWO", "be_bel20": "EWK",
    "dk_omxc25": "EDEN", "fi_omxh25": "EFNL", "ie_iseq": "EIRL", "il_ta35": "EIS", "nl_aex": "EWN",
    "no_obx": "ENOR", "se_omxs30": "EWD", "ch_smi": "EWL", "au_asx200": "EWA", "nz_nzx50": "ENZL", "sg_sti": "EWS",
    "cl_ech": "ECH", "co_colcap": "COLO", "mx_ipc": "EWW", "pe_epu": "EPU", "gr_athex": "GREK", "kw_kwt": "KWT",
    "pl_epol": "EPOL", "qa_qat": "QAT", "sa_ksa": "KSA", "za_jse": "EZA", "tr_bist100": "TUR", "ae_uae": "UAE",
    "id_jci": "EIDO", "kr_kospi": "EWY", "my_klci": "EWM", "ph_ephe": "EPHE", "tw_taiex": "EWT", "th_thd": "THD",
    "vn_vn30": "VNM", "ar_argt": "ARGT", "in_sensex": "INDA",
    "tlt": "TLT", "ief": "IEF", "shy": "SHY", **me.FUNDS}
SHARES: Dict[str, str] = {"tte": "TTE", **me.SHARES}              # titres de New York, sans jeton chez Binance
FUND_COST, LOT_COST = 0.0005, 0.0001                              # par côté : frais et écart
LOTS: Dict[str, Tuple[str, float]] = {                            # (contrat de change, coût par côté)
    **{c: (c.upper(), LOT_COST) for c in ("usdjpy", "usdchf", "usdcad", "nzdusd")}, **me.LOTS}
LOT_UNITS = 1_000.0                  # 0,01 lot de 100 000 unités (compte standard)
# (titre, part du cours suivi qu'il vaut, monnaie de ce cours)
UNITS: Dict[str, Tuple[str, float, str]] = {"mc": ("LVMUY", 0.2, "EUR"), "cacao": ("COCO", 1.0, "USD")}
# Deux fois le même marché : un seul compte (le fonds Nasdaq 100 de la manche
# Binance, et le second indice de Johannesburg).
TWICE = ("qqq", "za_top40")
ORDER = ts.MIN_NOTIONAL              # plus petit ordre retenu partout, en USDT

_LOT_COST = dict(LOTS.values())      # contrat de change -> coût par côté
FILTERS_URL = ("https://data-api.binance.vision/api/v3/exchangeInfo"
               "?symbolStatus=TRADING&permissions=SPOT&showPermissionSets=false")


@dataclass(frozen=True)
class Access:
    """L'accès retenu d'un marché."""
    kind: str                        # « binance », « fonds », « action », « lot », « unité » ou « » (aucun)
    symbol: str = ""                 # ce qui s'achète là : PAXG, EWQ, USDJPY…
    also: str = ""                   # jeton Binance écarté à cause de ses frais


def section_of(code: str) -> str:
    """Section d'un marché : celle de sa catégorie, ou les cryptos."""
    return CRYPTO if code.endswith(QUOTE) else SECTION_OF.get(ma.CATEGORY.get(code, ""), "")


def codes_of(section: str) -> Tuple[str, ...]:
    """Les marchés hors cryptos d'une section, chacun une seule fois."""
    category = next((c for tab, c in ma.CLASSES if tab == section), "")
    return tuple(c for c in ma.codes_of(category) if c not in TWICE)


def codes() -> List[str]:
    """Les marchés hors cryptos de toutes les sections."""
    return [c for section, _name in SECTIONS for c in codes_of(section)]


def reference(code: str) -> Access:
    """L'accès retenu pour ce marché (voir l'en-tête du module)."""
    if code.endswith(QUOTE):
        return Access("binance", code[:-len(QUOTE)].upper())
    token = TOKENS.get(code, "")
    if token and (section_of(code) == "stocks" or code == "or"):
        return Access("binance", token)
    if code in FUNDS:
        return Access("fonds", FUNDS[code], token)
    if code in SHARES:
        return Access("action", SHARES[code])
    if code in UNITS:
        return Access("unité", UNITS[code][0])
    return Access("lot", LOTS[code][0]) if code in LOTS else Access("")


def params_at(access: Access, p: ts.TrendParams) -> ts.TrendParams:
    """Les paramètres du bot, inchangés, aux coûts de cet accès."""
    if access.kind == "binance":
        return p                     # frais et glissement du bot
    return dataclasses.replace(p, fee=0.0, slippage=_LOT_COST.get(access.symbol, FUND_COST))


def dollars(closes: Dict[str, float]) -> Dict[str, float]:
    """Ce que vaut une unité de chaque grande monnaie, en dollars, d'après les
    derniers cours lus (« eurusd » : 1,16) : la première devise des lots de
    change et la monnaie des titres entiers."""
    out = {"USD": 1.0}
    for code, close in closes.items():
        if len(code) == 6 and close > 0 and "usd" in (code[:3], code[3:]):
            out[(code[:3] if code.endswith("usd") else code[3:]).upper()] = close if code.endswith("usd") else 1 / close
    return out


def smallest_lot(code: str, access: Access, close: float, rates: Optional[Dict[str, float]] = None) -> float:
    """Valeur en dollars du plus petit achat quand il se compte en lots ou en
    titres entiers ; 0 quand il ne dépend que d'un montant. `rates` : voir
    `dollars` ; monnaie dont le cours n'est pas lu : NaN, jamais acheté."""
    rates = {"USD": 1.0, **(rates or {})}
    if access.kind == "lot":
        base = access.symbol[:3]
        return LOT_UNITS * (close if access.symbol.endswith("USD") else rates.get(base, float("nan")))
    if access.kind == "unité":
        _title, part, currency = UNITS[code]
        return part * close * rates.get(currency, float("nan"))
    return 0.0


def read_filters(get: Callable[[str], bytes]) -> Dict[str, Dict[str, float]]:
    """Ordre minimum et pas de quantité de chaque paire USDT ouverte de
    Binance : {crypto ou jeton : {min, step}}. Lève ValueError si la réponse
    n'a pas le format attendu."""
    data = json.loads(get(FILTERS_URL))
    out: Dict[str, Dict[str, float]] = {}
    for s in (data.get("symbols") if isinstance(data, dict) else None) or []:
        if s.get("quoteAsset") != "USDT" or s.get("status") != "TRADING":
            continue
        by_type: Dict[str, Any] = {f.get("filterType"): f for f in s.get("filters") or []}
        least = as_number((by_type.get("NOTIONAL") or by_type.get("MIN_NOTIONAL") or {}).get("minNotional"))
        step = as_number((by_type.get("LOT_SIZE") or {}).get("stepSize"))
        if least is not None:
            out[str(s.get("baseAsset"))] = {"min": least, "step": step or 0.0}
    if "BTC" not in out:
        raise ValueError("liste des paires de Binance illisible")
    return out
