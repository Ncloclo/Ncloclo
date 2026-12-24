"""Toutes les cryptos de Binance (trendguard/cryptos.py), et celles que l'étude
research/univers_crypto.py retient : liquides, hors des 21 du bot."""

import json

import pytest

from research import univers_crypto as uc
from trendguard import cryptos


def test_candidates_are_liquid_cryptos_outside_the_bot_universe():
    tickers = [{"symbol": s, "quoteVolume": str(v)} for s, v in (
        ("SOLUSDT", 2e8), ("BTCUSDT", 9e9),            # BTC : déjà dans les 21
        ("NVDABUSDT", 9e7), ("PAXGUSDT", 1e7),          # action et or tokenisés
        ("RLUSDUSDT", 5e7), ("FDUSDUSDT", 5e8),         # stablecoins
        ("BTCUPUSDT", 6e6), ("NEARUSDT", 8e7),          # jeton à levier ; NEAR
        ("PEPEUSDT", 4e6), ("NEARBTC", 1e9))]           # trop peu échangé ; autre devise de cotation
    info = {"data": [{"assetCode": "SOL", "assetName": "Solana", "tags": ["Layer1_Layer2"]},
                     {"assetCode": "NVDAB", "assetName": "NVIDIA (bStocks)", "tags": ["bStocks"]},
                     {"assetCode": "RLUSD", "assetName": "Ripple USD", "tags": ["Stablecoin"]},
                     {"assetCode": "NEAR", "assetName": "NEAR Protocol", "tags": []}]}

    def fetch(url):
        return json.dumps(info if url == uc.ASSETS_URL else tickers).encode()
    got = uc.candidates(fetch)
    assert [c["base"] for c in got] == ["sol", "near"] and got[0]["name"] == "Solana"


def assets(*rows):
    return json.dumps({"data": [{"assetCode": c, "assetName": n, "tags": tags} for c, n, tags in rows]}).encode()


def test_every_crypto_of_binance_is_followed_and_nothing_else():
    """Le plus de cryptos possible ; actions, or, monnaies, doubles et jetons à levier ont leur section, ou aucune."""
    raw = assets(("BTC", "Bitcoin", ["pow"]), ("JUP", " Jupiter ", ["Solana"]), ("PENGU", "Pudgy Penguins", None),
                 ("NVDAB", "NVIDIA (bStocks)", ["bStocks"]), ("PAXG", "PAX Gold", ["tCommodities"]),
                 ("RLUSD", "Ripple USD", ["Stablecoin"]), ("USD0", "Usual USD", ["stablecoin", "defi"]),
                 ("EUR", "Euro", []), ("WBTC", "Wrapped Bitcoin", []), ("BTCUP", "BTC à levier", []),
                 ("ABSENT", "Pas échangée ici", []))
    traded = ["BTC", "JUP", "PENGU", "NVDAB", "PAXG", "RLUSD", "USD0", "EUR", "WBTC", "BTCUP", "INCONNUE"]
    assert cryptos.listed(traded, raw) == {"btc": "Bitcoin", "jup": "Jupiter", "pengu": "Pudgy Penguins"}
    for broken in (b"[]", b"{}", b'{"data": null}', assets(("ETH", "Ethereum", []))):          # sans le bitcoin : illisible
        with pytest.raises(ValueError):
            cryptos.listed(traded, broken)
