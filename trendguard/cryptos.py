"""
Toutes les cryptos que Binance échange contre l'USDT (docs/VALEURS.md).

Demande de l'utilisateur (24/12/2026) : le plus de cryptos possible, le bitcoin
comme les autres. La liste vient de Binance, relue chaque semaine avec les
ordres minimums (acces.read_filters) ; l'étiquette publique de chaque actif dit
ce qui n'est pas une crypto :

  - jetons d'actions, de fonds et de métaux : ils ont leur section ;
  - monnaies et stablecoins : leur cours suit une devise ;
  - doubles d'une crypto déjà là (bitcoin « enveloppé »…) et jetons à levier.

Suivre n'est pas acheter : la règle refuse d'elle-même une crypto cotée depuis
moins de 250 jours, ou échangée pour moins de 5 millions de dollars par jour.
Combien en garder : docs/TOUTES_LES_VALEURS.md.
"""

from __future__ import annotations

import json
import re
from typing import Dict, Iterable

ASSETS_URL = "https://www.binance.com/bapi/asset/v2/public/asset/asset/get-all-asset"
NOT_CRYPTO_TAGS = ("bStocks", "tCommodities")
EXCLUDED = frozenset((
    "USDC FDUSD TUSD USDP DAI BUSD EUR EURI AEUR XUSD USD1 USDE BFUSD RLUSD PYUSD USDS FRAX PAXG XAUT WBTC WBETH "
    "BNSOL WETH STETH TRY BRL GBP JPY ARS MXN ZAR PLN RON UAH NGN COP CZK").split())
_LEVERED = re.compile(r"^(.+?)(?:UP|DOWN|BULL|BEAR)$")          # BTCUP, ETHDOWN… (mais JUP est une crypto)


def is_crypto(symbol: str, tags: Iterable[str]) -> bool:
    """Un actif de Binance est-il une crypto, d'après ses étiquettes ?"""
    return symbol not in EXCLUDED and not any(t in NOT_CRYPTO_TAGS or "stable" in t.lower() for t in tags)


def listed(symbols: Iterable[str], raw: bytes) -> Dict[str, str]:
    """{crypto : nom} parmi les actifs échangés contre l'USDT (`symbols`),
    d'après la liste publique des actifs de Binance (`raw`, ASSETS_URL). Un actif
    qu'elle ne décrit pas est laissé de côté : rien ne dit ce qu'il est.
    ValueError si la réponse n'a pas le format attendu."""
    data = json.loads(raw)
    rows = data.get("data") if isinstance(data, dict) else None
    info = {str(a.get("assetCode")): a for a in rows or [] if isinstance(a, dict)}
    if "BTC" not in info:
        raise ValueError("liste des actifs de Binance illisible")
    known, out = set(symbols), {}
    for symbol in sorted(known & set(info)):
        levered = _LEVERED.match(symbol)
        if is_crypto(symbol, [str(t) for t in info[symbol].get("tags") or []]) and not (levered and levered[1] in known):
            out[symbol.lower()] = str(info[symbol].get("assetName") or symbol).strip()
    return out
