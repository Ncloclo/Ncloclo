"""Le vrai connecteur (ccxt), réseau remplacé.

Les autres essais des ordres passent par un faux Binance (`fake_binance.py`) qui
prend la place de ccxt. Ici, rien n'est simulé de ce côté : on regarde les
requêtes exactes qui partiraient vers Binance, puis ce que le bot comprend de
ses réponses, recopiées de sa documentation. Une nouvelle version de ccxt qui
changerait un ordre échoue ici.
"""

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl, urlsplit

import ccxt
import pytest
import requests

import v29
from conftest import build_env, make_cfg
from fake_binance import FakeBinance
from trendguard import compte_binance
from v29.constants import CID_STOP
from v29.utils import make_binance, make_public_binance

SECRET = "secret-fictif"
NOW = 1_766_534_400_000                                 # 24/12/2025 à 00:00 UTC


def _pair(base, step, tick):
    return {"symbol": base + "USDT", "status": "TRADING", "baseAsset": base, "baseAssetPrecision": 8,
            "quoteAsset": "USDT", "quotePrecision": 8, "quoteAssetPrecision": 8, "ocoAllowed": True,
            "isSpotTradingAllowed": True, "isMarginTradingAllowed": True, "permissionSets": [["SPOT", "MARGIN"]],
            "orderTypes": ["LIMIT", "LIMIT_MAKER", "MARKET", "STOP_LOSS", "STOP_LOSS_LIMIT", "TAKE_PROFIT",
                           "TAKE_PROFIT_LIMIT"],
            "filters": [{"filterType": "PRICE_FILTER", "minPrice": tick, "maxPrice": "1000000.0", "tickSize": tick},
                        {"filterType": "LOT_SIZE", "minQty": step, "maxQty": "92141578.0", "stepSize": step},
                        {"filterType": "NOTIONAL", "minNotional": "5.00000000", "applyMinToMarket": True,
                         "maxNotional": "9000000.0", "applyMaxToMarket": False, "avgPriceMins": 5}]}


def _order(**kw):
    """Réponse de Binance à un ordre au marché de 100 TRX, exécuté en deux fois."""
    fill = {"price": "0.10000", "commissionAsset": "TRX"}
    return {"symbol": "TRXUSDT", "orderId": 28, "orderListId": -1, "clientOrderId": "TG-A", "transactTime": NOW,
            "price": "0.00000", "origQty": "100.0", "executedQty": "100.0", "cummulativeQuoteQty": "10.00000000",
            "status": "FILLED", "timeInForce": "GTC", "type": "MARKET", "side": "BUY",
            "fills": [{**fill, "qty": "60.0", "commission": "0.06000000", "tradeId": 56},
                      {**fill, "qty": "40.0", "commission": "0.04000000", "tradeId": 57}], **kw}


STOP = _order(orderId=31, clientOrderId=CID_STOP + "-1", type="STOP_LOSS", side="SELL", status="NEW", origQty="99.9",
              executedQty="0.0", cummulativeQuoteQty="0.0", stopPrice="0.09130", fills=[])
TICKER = {"symbol": "TRXUSDT", "lastPrice": "0.10000", "bidPrice": "0.09999", "askPrice": "0.10001",
          "openTime": NOW - 86_400_000, "closeTime": NOW, "openPrice": "0.099", "highPrice": "0.11", "lowPrice": "0.09",
          "volume": "1000000.0", "quoteVolume": "100000.0", "priceChange": "0.001", "priceChangePercent": "1.0"}
ACCOUNT = {"canTrade": True, "canWithdraw": False, "accountType": "SPOT", "updateTime": NOW,
           "balances": [{"asset": "USDT", "free": "90.0", "locked": "0.0"},
                        {"asset": "TRX", "free": "0.0", "locked": "99.9"}]}
USUAL = {"GET /api/v3/time": {"serverTime": NOW}, "GET /api/v3/ticker/24hr": TICKER, "GET /api/v3/account": ACCOUNT,
         "GET /api/v3/exchangeInfo": {"timezone": "UTC", "serverTime": NOW, "rateLimits": [], "exchangeFilters": [],
                                      "symbols": [_pair("BTC", "0.00001000", "0.01000000"),
                                                  _pair("TRX", "0.10000000", "0.00001000"),
                                                  _pair("PEPE", "1.00000000", "0.00000001")]},
         "GET /sapi/v1/capital/config/getall": [], "GET /sapi/v1/margin/allPairs": [],
         "GET /sapi/v1/margin/isolated/allPairs": []}


class Wire:
    """Le réseau, remplacé : garde chaque requête (signature vérifiée puis
    retirée) et rend la réponse prévue. Une réponse est un corps, un couple
    (code HTTP, corps), ou l'erreur que lèverait la bibliothèque réseau."""

    def __init__(self):
        self.answers, self.sent, self.hosts = dict(USUAL), [], set()

    def __call__(self, method, url, data=None, headers=None, **_kw):
        u = urlsplit(url)
        raw = u.query or (data or b"").decode()
        params = dict(parse_qsl(raw, keep_blank_values=True))
        if "signature" in params:
            signed = raw.rsplit("&signature=", 1)[0].encode()
            assert params.pop("signature") == hmac.new(SECRET.encode(), signed, hashlib.sha256).hexdigest()
            assert params.pop("timestamp") and int(params.pop("recvWindow")) <= 60_000
            assert headers["X-MBX-APIKEY"] == "cle-fictive"
        self.hosts.add(u.hostname)
        self.sent.append((f"{method} {u.path}", params))
        answer = self.answers[f"{method} {u.path}"]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer if isinstance(answer, tuple) else (200, answer)
        r = requests.Response()
        r.status_code, r.reason, r.url = status, "", url
        r._content = (body if isinstance(body, str) else json.dumps(body)).encode()
        r.headers["Content-Type"] = "application/json"
        return r


def _wired(exchange):
    wire = Wire()
    exchange.session.request = wire
    exchange.enableRateLimit = False                    # aucune attente : rien ne part
    return wire


@pytest.fixture
def real(logger):
    """L'adaptateur du bot sur le vrai ccxt (TRX/USDT, clés fictives) et son réseau remplacé."""
    exchange = make_binance("cle-fictive", SECRET)
    wire = _wired(exchange)
    adapter = v29.ExchangeAdapter(make_cfg("live"), logger, exchange=exchange)
    adapter.sleep = lambda s: None
    adapter.load_markets()
    wire.sent.clear()
    return adapter, wire


FULL = {"symbol": "TRXUSDT", "newOrderRespType": "FULL"}
LIST = {"orderListId": 7, "listOrderStatus": "EXECUTING", "listClientOrderId": "L", "symbol": "TRXUSDT",
        "orders": [{"symbol": "TRXUSDT", "orderId": 12, "clientOrderId": "a"}]}
REQUESTS = {
    "achat au marché": (lambda a: a.market_buy(100.04, "TG-A"), "POST /api/v3/order", _order(),
                        {**FULL, "side": "BUY", "type": "MARKET", "quantity": "100", "newClientOrderId": "TG-A"}),
    "vente au marché": (lambda a: a.market_sell(99.99, "TG-B"), "POST /api/v3/order", _order(side="SELL"),
                        {**FULL, "side": "SELL", "type": "MARKET", "quantity": "99.9", "newClientOrderId": "TG-B"}),
    "achat limite": (lambda a: a.limit_buy(100.0, 0.0999999, "TG-C"), "POST /api/v3/order",
                     _order(type="LIMIT", status="NEW", executedQty="0.0", fills=[]),
                     {**FULL, "side": "BUY", "type": "LIMIT", "quantity": "100", "price": "0.09999",
                      "timeInForce": "GTC", "newClientOrderId": "TG-C"}),
    "stop": (lambda a: a.place_stop_loss(99.94, 0.0913099, "TG-D"), "POST /api/v3/order", STOP,
             {**FULL, "side": "SELL", "type": "STOP_LOSS", "quantity": "99.9", "stopPrice": "0.0913",
              "newClientOrderId": "TG-D"}),
    "ordre relu": (lambda a: a.fetch_order_result(order_id="28"), "GET /api/v3/order", _order(),
                   {"symbol": "TRXUSDT", "orderId": "28"}),
    "ordre relu par son nom": (lambda a: a.fetch_order_result(client_id="TG-A"), "GET /api/v3/order", _order(),
                               {"symbol": "TRXUSDT", "origClientOrderId": "TG-A"}),
    "ordre annulé": (lambda a: a.cancel_order(order_id="31"), "DELETE /api/v3/order", STOP,
                     {"symbol": "TRXUSDT", "orderId": "31"}),
    "ordre annulé par son nom": (lambda a: a.cancel_order(client_id="TG-D"), "DELETE /api/v3/order", STOP,
                                 {"symbol": "TRXUSDT", "origClientOrderId": "TG-D"}),
    "ordres ouverts": (lambda a: a.open_orders(), "GET /api/v3/openOrders", [STOP], {"symbol": "TRXUSDT"}),
    "exécutions": (lambda a: a.fetch_my_trades(NOW), "GET /api/v3/myTrades", [],
                   {"symbol": "TRXUSDT", "startTime": str(NOW), "limit": "500"}),
    "liste relue": (lambda a: a.query_order_list("7"), "GET /api/v3/orderList", LIST, {"orderListId": "7"}),
    "liste annulée": (lambda a: a.cancel_order_list("7"), "DELETE /api/v3/orderList", LIST,
                      {"symbol": "TRXUSDT", "orderListId": "7"}),
    "bougies": (lambda a: a.fetch_ohlcv("1d", 2), "GET /api/v3/klines", [[NOW, "1", "2", "0.5", "1.5", "10"]],
                {"symbol": "TRXUSDT", "interval": "1d", "limit": "2"}),
}


@pytest.mark.parametrize("name", REQUESTS)
def test_the_bot_sends_exactly_what_binance_expects(real, name):
    adapter, wire = real
    call, route, answer, params = REQUESTS[name]
    wire.answers[route] = answer
    call(adapter)
    assert wire.sent[-1] == (route, params) and [r for r, _p in wire.sent].count(route) == 1
    assert wire.hosts == {"api.binance.com"}


def test_an_oco_carries_the_names_the_bot_will_look_for(real):
    adapter, wire = real
    wire.answers["POST /api/v3/orderList/oco"] = LIST
    adapter.place_oco(99.94, 0.119991, 0.0913099)
    route, sent = wire.sent[-1]
    names = [sent.pop(k) for k in ("listClientOrderId", "aboveClientOrderId", "belowClientOrderId")]
    assert route == "POST /api/v3/orderList/oco" and sent == {
        **FULL, "side": "SELL", "quantity": "99.9", "aboveType": "LIMIT_MAKER", "abovePrice": "0.12",
        "belowType": "STOP_LOSS", "belowStopPrice": "0.0913"}
    assert [n[:2] for n in names] == ["QO", "QT", "QS"] and len(set(names)) == 3


def test_rules_and_amounts_of_the_market(real):
    adapter, _wire = real
    r = adapter.rules
    assert (r.step_size, r.tick_size, r.min_cost, r.oco_allowed) == (0.1, 0.00001, 5.0, True)
    ex = adapter.exchange
    assert [ex.amount_to_precision("BTC/USDT", 0.123456789), ex.amount_to_precision("PEPE/USDT", 1234567.9)] == [
        "0.12345", "1234567"]                           # une quantité s'arrondit toujours vers le bas
    assert ex.price_to_precision("PEPE/USDT", 0.0000046) == "0.0000046"          # jamais « 4.6e-06 »


def test_an_executed_purchase_is_read_with_its_fees(real):
    adapter, wire = real
    wire.answers["POST /api/v3/order"] = _order()
    r = adapter.market_buy(100.0, "TG-A")
    assert (r.order_id, r.client_id, r.status, r.filled, r.average, r.fee_base, r.fee_known) == (
        "28", "TG-A", "closed", 100.0, 0.1, 0.1, True)


def test_the_simulator_answers_like_the_real_connector(real, logger):
    """Les essais des ordres valent ce que vaut leur faux Binance : relu par
    le bot, un même ordre doit être le même des deux côtés. ccxt appelle
    « market » un ordre stop ; le simulateur disait « stop_loss »."""
    adapter, wire = real
    fake = build_env("live", fb=FakeBinance(base_balance=200.0), logger=logger).ex
    fake.place_stop_loss(99.9, 0.0913, "S")
    fake.limit_buy(100.0, 0.09, "L")
    wire.answers["GET /api/v3/openOrders"] = [
        STOP, _order(type="LIMIT", status="NEW", executedQty="0.0", cummulativeQuoteQty="0.0", price="0.09000", fills=[])]

    def read(orders):
        return [(o.order_type, o.side, o.status, o.amount, o.filled, o.price, o.stop_price, o.list_id) for o in orders]
    assert read(adapter.open_orders()) == read(fake.open_orders()) == [
        ("STOP_LOSS", "sell", "open", 99.9, 0.0, 0.0, 0.0913, None), ("LIMIT", "buy", "open", 100.0, 0.0, 0.09, 0.0, None)]
    raw = [o["type"] for o in adapter.exchange.fetch_open_orders("TRX/USDT")]
    assert raw == [o["type"] for o in fake.exchange.fetch_open_orders("TRX/USDT")] == ["market", "limit"]


BROKEN = "('Connection broken: IncompleteRead(12 bytes read, 500 more expected)', IncompleteRead(12 bytes read))"
UNKNOWN = {
    "délai dépassé": requests.Timeout("Read timed out."), "coupure": requests.ConnectionError("Connection aborted."),
    "réponse interrompue": requests.exceptions.ChunkedEncodingError(BROKEN),
    "passerelle en panne": (502, "<html>Bad Gateway</html>"), "service surchargé": (503, {"code": -1008, "msg": "Busy"}),
    "erreur interne": (500, {"code": -1001, "msg": "Internal error; unable to process your request."}),
    "pas de réponse du moteur": (408, {"code": -1007, "msg": "Timeout waiting for response from backend server."}),
    "trop de requêtes": (429, {"code": -1003, "msg": "Too much request weight used."}), "réponse vide": (200, "")}


@pytest.mark.parametrize("why", UNKNOWN)
def test_an_order_without_a_clear_answer_is_looked_for_never_sent_again(real, why):
    """Binance a pu l'exécuter : le bot le cherche par son nom."""
    adapter, wire = real
    wire.answers |= {"POST /api/v3/order": UNKNOWN[why], "GET /api/v3/order": _order(side="SELL", clientOrderId="TG-B")}
    r = adapter.market_sell(100.0, "TG-B", 0.1)
    assert [route for route, _p in wire.sent] == ["POST /api/v3/order", "GET /api/v3/order"]
    assert wire.sent[-1][1]["origClientOrderId"] == "TG-B" and (r.filled, r.average) == (100.0, 0.1)


REFUSED = {
    "solde insuffisant": (-2010, "Account has insufficient balance for requested action.", ccxt.InsufficientFunds),
    "stop trop haut": (-2010, "Stop price would trigger immediately.", ccxt.InvalidOrder),
    "nom déjà pris": (-2010, "Duplicate order sent.", ccxt.InvalidOrder),
    "montant trop petit": (-1013, "Filter failure: NOTIONAL", (ccxt.InvalidOrder, ccxt.BadRequest)),
    "quantité hors du pas": (-1013, "Filter failure: LOT_SIZE", (ccxt.InvalidOrder, ccxt.BadRequest)),
    "trop de stops": (-1013, "Filter failure: MAX_NUM_ALGO_ORDERS", (ccxt.InvalidOrder, ccxt.BadRequest)),
    "paire inconnue": (-1121, "Invalid symbol.", ccxt.BadRequest)}


@pytest.mark.parametrize("why", REFUSED)
def test_a_clear_refusal_is_final(real, why):
    adapter, wire = real
    code, message, expected = REFUSED[why]
    wire.answers["POST /api/v3/order"] = (400, {"code": code, "msg": message})
    with pytest.raises(expected):
        adapter.market_sell(100.0, "TG-B", 0.1)
    assert [route for route, _p in wire.sent] == ["POST /api/v3/order"]


def test_a_clock_refusal_is_corrected_and_the_same_order_sent_once_more(real):
    adapter, wire = real
    late = iter([(400, {"code": -1021, "msg": "Timestamp for this request is outside of the recvWindow."}), _order()])

    class Late(dict):
        def __getitem__(self, route):
            return next(late) if route == "POST /api/v3/order" else super().__getitem__(route)
    wire.answers = Late(wire.answers)
    assert adapter.market_sell(100.0, "TG-B", 0.1).filled == 100.0
    orders = [p for route, p in wire.sent if route == "POST /api/v3/order"]
    assert len(orders) == 2 and orders[0] == orders[1] and ("GET /api/v3/time", {}) in wire.sent


@pytest.mark.parametrize("code, said", [(-2015, "adresse IP non autorisée"), (-2014, "format d'API Key refusé"),
                                        (-1022, "Secret Key incorrecte")])
def test_a_refused_key_is_told_apart_from_a_network_failure(code, said):
    exchange = make_binance("cle-fictive", SECRET)
    wire = _wired(exchange)
    wire.answers["GET /api/v3/account"] = (401, {"code": code, "msg": "Refusé."})
    ok, why, refused = compte_binance.check_api_keys("cle-fictive", SECRET, False, factory=lambda *a: exchange)
    assert (ok, refused) == (False, True) and said in why


def test_the_account_is_read_with_the_smallest_request():
    """La page « Comptes » : le compte et les droits de la clé, sans relire
    toutes les paires ; aucune erreur ne montre l'adresse signée."""
    exchange = make_binance("cle-fictive", SECRET)
    wire = _wired(exchange)
    wire.answers["GET /sapi/v1/account/apiRestrictions"] = {
        "ipRestrict": True, "createTime": int(time.time() * 1000), "enableReading": True, "enableWithdrawals": False,
        "enableSpotAndMarginTrading": True, "enableMargin": False, "enableFutures": False}

    def look(factory=lambda *a: exchange):
        return compte_binance.read("cle-fictive", SECRET, False, lambda: {"TRX": 0.1}, factory)
    seen = look()
    assert seen["ok"] and (seen["total"], seen["free"]) == (pytest.approx(99.99), 90.0) and seen["rights"]["withdraw"] is False
    assert {route for route, _p in wire.sent} == {"GET /api/v3/time", "GET /api/v3/account", "GET /sapi/v1/account/apiRestrictions"}
    assert ("GET /api/v3/account", {"omitZeroBalances": "true"}) in wire.sent
    with pytest.raises(RuntimeError, match="interdit"):
        exchange.create_order("TRX/USDT", "market", "sell", 1)
    assert not any(route.startswith(("POST", "DELETE")) for route, _p in wire.sent)
    for answer in ((401, {"code": -2015, "msg": "Invalid API-key, IP, or permissions."}), requests.ConnectionError("signature=x"),
                   (500, "signature=x"), (200, "pas du JSON signature=x")):
        wire.answers["GET /api/v3/account"] = answer
        lost = look()
        assert not lost["ok"] and lost["why"] and "signature" not in str(lost) and SECRET not in str(lost), answer
    wire.answers["GET /api/v3/account"] = ACCOUNT
    wire.answers["GET /sapi/v1/account/apiRestrictions"] = (500, "")
    assert look()["rights"]["withdraw"] is None                      # pas lu : jamais « conforme »


def test_testnet_and_public_data_never_reach_the_real_exchange(logger):
    for exchange, host in ((make_binance("cle-fictive", SECRET, True), "testnet.binance.vision"),
                           (make_public_binance(), "data-api.binance.vision")):
        wire = _wired(exchange)
        wire.answers["POST /api/v3/order"] = _order(side="SELL")
        adapter = v29.ExchangeAdapter(make_cfg("live"), logger, exchange=exchange)
        adapter.load_markets()
        if exchange.apiKey:
            adapter.market_sell(100.0, "TG-B", 0.1)
        assert wire.hosts == {host}


def test_a_lost_base_finds_the_stop_left_on_binance(real, logger):
    """Base perdue en réel, reprise demandée (TG_ALLOW_RECOVERY) : le stop posé
    est reconnu, avec son vrai prix. Avant, le bot en inventait un autre,
    croyait les jetons vendus à la main et oubliait la position."""
    adapter, wire = real
    bought = {"symbol": "TRXUSDT", "id": 56, "orderId": 28, "price": "0.10000", "qty": "100.0", "quoteQty": "10.0",
              "commission": "0.1", "commissionAsset": "TRX", "time": int(time.time() * 1000), "isBuyer": True}
    wire.answers |= {"GET /api/v3/openOrders": [STOP], "GET /api/v3/myTrades": [bought], "GET /api/v3/order": STOP}
    env = build_env("live", logger=logger, recovery_adopt_orders=True, use_oco=False, stop_only_protection=True)
    adapter.cfg = env.eng.cfg = env.cfg
    env.eng.ex = adapter
    v29.reconcile(env.ctx, env.cfg, adapter, logger, env.eng)
    p = env.ctx.position
    assert (p.in_position, p.amount_held, p.sl_price, p.standalone_stop_order_id) == (True, 99.9, 0.0913, "31")
    assert not [route for route, _p in wire.sent if route.startswith(("POST", "DELETE"))]    # rien d'envoyé
