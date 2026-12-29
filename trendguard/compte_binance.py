"""
Votre compte Binance, lu sans jamais pouvoir passer un ordre (docs/COMPTES.md).

La même lecture sert à `verify`, à `set-keys` et à la page « Comptes » : les
soldes en USDT et les droits de la clé. Toute fonction d'ordre de la connexion
est d'abord remplacée par une erreur (`forbid_orders`) ; la clé ne sort jamais
d'ici, et une panne se dit en mots simples : le texte brut de ccxt contient
l'adresse signée de la requête.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

import ccxt

import v29

from .report_security import key_rights

ORDER_METHODS = ("create_order", "cancel_order", "privatePostOrderListOco", "private_post_orderlist_oco",
                 "privateDeleteOrderList", "private_delete_orderlist", "privatePostOrder", "private_post_order",
                 "privateDeleteOrder", "private_delete_order")
MIN_LIVE_CAPITAL = 100.0                              # USDT : en dessous, la plupart des ordres < minimum de Binance
QUOTE = "USDT"                                        # la monnaie des achats du bot
DOLLARS = (QUOTE, "USDC", "FDUSD", "TUSD", "USD1")    # comptées pour un dollar
SHOWN = 12                                            # monnaies montrées, les plus grosses d'abord

Prices = Callable[[], Mapping[str, float]]


def auth_hint(msg: str) -> str:
    """Traduit un refus d'authentification Binance."""
    ip = re.search(r"request ip:\s*([0-9A-Fa-f.:]+)", msg)
    if "-2015" in msg:
        return ("clé inconnue sur ce compte, adresse IP non autorisée"
                + (f" (votre adresse IP vue par Binance : {ip.group(1)})" if ip else "")
                + " ou lecture du compte non autorisée")
    if "-1022" in msg:
        return "API Key reconnue mais Secret Key incorrecte"
    if "-2014" in msg:
        return "format d'API Key refusé"
    return msg[:160]


def forbid_orders(exchange: Any) -> None:
    """Garde-fou d'une lecture : toute tentative d'ordre lève une erreur."""
    def forbidden(name: str) -> Callable[..., Any]:
        def _raise(*_a: Any, **_k: Any) -> Any:
            raise RuntimeError(f"ordre interdit pendant une lecture du compte ({name})")
        return _raise
    for name in ORDER_METHODS:
        setattr(exchange, name, forbidden(name))


def check_api_keys(key: str, secret: str, testnet: bool,
                   factory: Callable[..., Any] = v29.make_binance) -> Tuple[bool, str, bool]:
    """Lecture du compte (aucun ordre). Retourne (acceptées, raison,
    refus d'authentification) ; une panne réseau n'est pas un refus."""
    ex = factory(key, secret, testnet)
    try:
        v29.sync_exchange_clock(ex, samples=3)
        ex.fetch_balance()
        return True, "", False
    except ccxt.AuthenticationError as e:
        return False, auth_hint(str(e)), True
    except ccxt.NetworkError as e:
        return False, f"Binance injoignable ({type(e).__name__})", False
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:160]}", False


def _placed(asset: str, prices: Mapping[str, float]) -> str:
    """La monnaie placée chez Binance (Earn) que désigne ce solde : « LDUSDT » →
    USDT. "" : un solde ordinaire (LDO est une crypto)."""
    under = asset[2:] if asset.startswith("LD") and asset not in prices else ""
    return under if under in DOLLARS or under in prices else ""


def _worth(asset: str, qty: float, prices: Mapping[str, float]) -> Optional[float]:
    """Ce que vaut un solde en USDT ; None si Binance n'en donne pas le cours.
    Une monnaie placée vaut son propre cours."""
    name = _placed(asset, prices) or asset
    price = 1.0 if name in DOLLARS else prices.get(name)
    return None if price is None else qty * price


def balances(raw: Mapping[str, Any], prices: Mapping[str, float]) -> Dict[str, Any]:
    """Les soldes d'un compte Spot en USDT : total, USDT libres (les seuls que
    le bot peut dépenser), et chaque monnaie, la plus grosse d'abord."""
    rows: List[Dict[str, Any]] = []
    total = free = 0.0
    unpriced = 0
    for b in raw.get("balances") or []:
        asset = str(b.get("asset") or "")
        loose, locked = float(b.get("free") or 0), float(b.get("locked") or 0)
        if not asset or loose + locked <= 0:
            continue
        if asset == QUOTE:
            free = loose
        value = _worth(asset, loose + locked, prices)
        if value is None:
            unpriced += 1
            continue
        total += value
        rows.append({"asset": asset, "placed": _placed(asset, prices), "qty": loose + locked, "value": value})
    rows.sort(key=lambda r: -r["value"])
    return {"total": total, "free": free, "assets": rows[:SHOWN], "more": max(0, len(rows) - SHOWN), "unpriced": unpriced}


def rights(exchange: Any, raw: Mapping[str, Any], testnet: bool) -> Dict[str, Any]:
    """Les droits de la clé : acheter et vendre, retirer, droits superflus,
    restriction d'adresse, âge. `withdraw` à None : Binance ne l'a pas dit, et
    le Live reste fermé. Le testnet (argent fictif de Binance) n'a pas de
    retrait."""
    if testnet:
        return {"trade": bool(raw.get("canTrade")), "withdraw": False, "extra": [], "ip": None, "age": None}
    try:
        r = exchange.sapi_get_account_apirestrictions()
    except Exception:                                 # dit à la page : « droits non lus », jamais « conformes »
        return {"trade": None, "withdraw": None, "extra": [], "ip": None, "age": None}
    extra, age = key_rights(r)
    return {"trade": bool(r.get("enableSpotAndMarginTrading")), "withdraw": bool(r.get("enableWithdrawals")),
            "extra": extra, "ip": bool(r.get("ipRestrict")), "age": age}


def read(key: str, secret: str, testnet: bool, prices: Prices,
         factory: Callable[..., Any] = v29.make_binance) -> Dict[str, Any]:
    """Le compte tel qu'il est maintenant : {"ok", "why", "refused", "testnet",
    "at"} et, s'il s'est laissé lire, ses soldes (`balances`) et les droits de
    la clé (`rights`). Aucun ordre possible, aucune clé dans la réponse."""
    seen: Dict[str, Any] = {"ok": False, "refused": False, "why": "", "testnet": bool(testnet),
                            "at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    exchange = factory(key, secret, testnet)
    forbid_orders(exchange)
    try:
        v29.sync_exchange_clock(exchange, samples=3)
        # La requête du compte seule : fetch_balance relirait d'abord toute la
        # liste des paires (plusieurs Mo) à chaque ouverture de la page.
        raw = exchange.private_get_account({"omitZeroBalances": "true"})
        found = balances(raw, prices())
    except ccxt.AuthenticationError as e:
        return dict(seen, refused=True, why=f"clé refusée par Binance : {auth_hint(str(e))}")
    except ccxt.NetworkError:
        return dict(seen, why="Binance injoignable : réessayez dans un instant")
    except Exception as e:                            # le texte brut contient l'adresse signée : son type suffit
        return dict(seen, why=f"compte illisible ({type(e).__name__})")
    return dict(seen, ok=True, rights=rights(exchange, raw, testnet), **found)
