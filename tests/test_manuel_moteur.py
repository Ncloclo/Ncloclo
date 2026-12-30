"""Le moteur des ordres fictifs du trading manuel : chaque cas où une bougie peut
tromper a son essai (trendguard/manuel_moteur.py)."""

import json
import random

import pytest

from trendguard import manuel_moteur as mm
from trendguard.manuel_moteur import Bar, Book, Costs, Order, feed, tick

FREE = Costs(0.0, 0.0)
MINUTE = 60.0


def book(*orders, cash=10_000.0):
    b = Book(cash, cash, 0.0)
    for o in orders:
        b.orders.append(o)
        b.count = max(b.count, o.id)
    return b


def order(kind="marche", amount=1_000.0, since=0.0, n=1, **more):
    return Order(n, "or", kind, amount, since, since, **more)


def bars(*ohlc, start=0.0, step=MINUTE):
    """Des bougies qui se suivent : (ouverture, haut, bas, clôture)."""
    return [Bar(start + k * step, start + (k + 1) * step, *map(float, x)) for k, x in enumerate(ohlc)]


def whats(events):
    return [e.what for e in events]


# ---------- Acheter ----------

def test_a_market_order_is_bought_at_once_at_the_price_of_the_moment():
    b = book(order())
    assert whats(feed(b, "or", [tick(5, 100)], FREE)) == ["achat"]
    p = b.positions[0]
    assert (p.qty, p.entry, p.cost, b.cash, b.free) == (10.0, 100.0, 1_000.0, 9_000.0, 9_000.0) and not b.orders


def test_a_market_order_placed_while_the_market_is_closed_is_bought_at_the_next_opening():
    b = book(order(since=30.0))                                    # posé pendant la dernière bougie de la veille
    assert feed(b, "or", bars((90, 91, 89, 90))[:0], FREE) == []
    feed(b, "or", bars((104, 105, 103, 104.5), start=600), FREE)
    assert b.positions[0].entry == 104.0


def test_fees_and_slippage_are_counted_and_the_order_never_costs_more_than_asked():
    b = book(order())
    feed(b, "or", [tick(5, 100)], Costs(0.001, 0.001))
    p = b.positions[0]
    assert p.entry == pytest.approx(100.1) and b.cash == 9_000.0
    assert p.qty * p.entry * 1.001 == pytest.approx(1_000.0) and p.fees == pytest.approx(p.qty * p.entry * 0.001)


def test_a_limit_order_waits_until_the_price_goes_under_it():
    b = book(order("limite", limit=95.0))
    assert not feed(b, "or", bars((100, 101, 96, 97), (97, 98, 95.0, 96)), Costs(0.0, 0.01))      # touchée : pas encore
    feed(b, "or", bars((96, 96, 94.9, 95.5), start=120), Costs(0.0, 0.01))
    assert b.positions[0].entry == 95.0                                                           # jamais plus que la limite


def test_a_limit_order_opened_lower_pays_the_opening():
    b = book(order("limite", limit=95.0))
    feed(b, "or", bars((92, 93, 91, 92)), FREE)
    assert b.positions[0].entry == 92.0
    b = book(order("limite", limit=95.0))
    feed(b, "or", bars((94.99, 95, 94, 94.5)), Costs(0.0, 0.01))                                  # le glissement ne passe pas la limite
    assert b.positions[0].entry == 95.0


def test_a_breakout_order_is_bought_when_the_price_rises_to_it():
    b = book(order("stop", trigger=110.0))
    assert not feed(b, "or", bars((100, 109.9, 99, 105)), FREE)
    feed(b, "or", bars((105, 112, 104, 111), start=60), Costs(0.0, 0.01))
    assert b.positions[0].entry == pytest.approx(111.1)
    b = book(order("stop", trigger=110.0))
    feed(b, "or", bars((115, 116, 114, 115)), FREE)                                               # saut à l'ouverture
    assert b.positions[0].entry == 115.0


def test_a_stop_limit_order_does_not_chase_the_price():
    b = book(order("stop_limite", trigger=110.0, limit=111.0))
    assert not feed(b, "or", bars((115, 118, 114, 117)), FREE) and b.orders[0].armed               # sauté par-dessus : il attend sa limite
    feed(b, "or", bars((117, 117, 110.5, 112), start=60), FREE)
    assert b.positions[0].entry == 111.0
    b = book(order("stop_limite", trigger=110.0, limit=111.0))
    feed(b, "or", bars((105, 113, 104, 112)), FREE)
    assert b.positions[0].entry == 110.0
    b = book(order("stop_limite", trigger=110.0, limit=111.0))
    feed(b, "or", bars((115, 118, 109, 112)), FREE)                                               # ouvert plus haut, redescendu sous la limite
    assert b.positions[0].entry == 111.0
    b = book(order("stop_limite", trigger=110.0, limit=108.0))                                    # limite sous le déclenchement : dans l'ordre
    assert not feed(b, "or", bars((105, 112, 104, 111)), FREE)                                    # ce plus bas a pu venir avant
    feed(b, "or", bars((111, 111, 107, 109), start=60), FREE)
    assert b.positions[0].entry == 108.0


def test_an_order_expires_and_gives_its_money_back():
    b = book(order("limite", limit=50.0, until=120.0))
    assert b.free == 9_000.0
    assert whats(feed(b, "or", bars((100, 101, 99, 100), (100, 101, 99, 100), (40, 41, 39, 40)), FREE)) == ["expire"]
    assert b.free == 10_000.0 and not b.positions


def test_an_order_whose_stop_is_already_passed_is_dropped():
    b = book(order(stop=95.0))
    assert [(e.what, e.why) for e in feed(b, "or", [tick(5, 94)], FREE)] == [("annule", "sous_stop")]
    b = book(order(stop=95.0, target=105.0))
    assert [(e.what, e.why) for e in feed(b, "or", [tick(5, 106)], FREE)] == [("annule", "sur_objectif")]
    assert b.cash == b.free == 10_000.0


def test_of_two_linked_orders_only_the_first_is_executed():
    b = book(order("limite", limit=95.0, n=1, group=7), order("stop", trigger=105.0, n=2, group=7), order("limite", limit=90.0, n=3))
    events = feed(b, "or", bars((100, 106, 94, 100)), FREE)                                       # la bougie touche les deux
    assert [(e.what, e.id) for e in events] == [("annule", 2), ("achat", 1)] and [o.id for o in b.orders] == [3]


# ---------- Vendre ----------

def held(costs=FREE, price=100.0, **more):
    b = book(order(**more))
    feed(b, "or", [tick(0, price)], costs)
    return b


def test_the_stop_sells_and_the_loss_is_the_risk():
    costs = Costs(0.001, 0.001)
    b = held(costs, stop=95.0)
    risk = b.positions[0].risk
    feed(b, "or", bars((99, 100, 94, 96)), costs)
    t = b.trades[0]
    assert (t.why, t.exit) == ("stop", pytest.approx(95 * 0.999)) and t.r == pytest.approx(-1.0) and t.pnl == pytest.approx(-risk)
    assert b.cash == pytest.approx(10_000 + t.pnl) and not b.positions


def test_a_gap_under_the_stop_costs_more_than_the_risk():
    b = held(stop=95.0)
    feed(b, "or", bars((90, 97, 89, 96)), FREE)
    assert b.trades[0].exit == 90.0 and b.trades[0].r == pytest.approx(-2.0)


def test_when_a_candle_touches_the_stop_and_the_target_the_stop_wins():
    b = held(stop=95.0, target=110.0)
    feed(b, "or", bars((100, 112, 94, 111)), FREE)
    assert b.trades[0].why == "stop"
    b = held(stop=95.0, target=110.0)
    feed(b, "or", bars((111, 112, 94, 95)), FREE)                                                 # ouvert au-dessus de l'objectif : vendu d'abord
    assert (b.trades[0].why, b.trades[0].exit) == ("objectif", 111.0)


def test_a_target_must_be_passed_and_pays_no_slippage():
    costs = Costs(0.0, 0.01)
    b = held(costs, target=110.0)
    feed(b, "or", bars((105, 110.0, 104, 109)), costs)
    assert not b.trades
    feed(b, "or", bars((109, 110.1, 108, 109), start=60), costs)
    assert b.trades[0].exit == pytest.approx(110.0) and b.trades[0].r is None                     # sans stop, pas de compte en R


def test_a_trailing_stop_rises_at_the_end_of_each_candle_only():
    b = held(trail=0.05)
    assert b.positions[0].first_stop == 95.0
    feed(b, "or", bars((100, 120, 113, 119)), FREE)                                               # 113 est sous 120 - 5 % : le stop n'y était pas encore
    assert mm.stop_of(b.positions[0]) == (pytest.approx(114.0), "suiveur")
    feed(b, "or", bars((119, 119, 113, 115), start=60), FREE)
    assert (b.trades[0].why, b.trades[0].exit) == ("suiveur", pytest.approx(114.0))


def test_the_higher_of_the_two_stops_is_the_one_in_force():
    b = held(stop=98.0, trail=0.05)
    assert mm.stop_of(b.positions[0]) == (98.0, "stop")
    feed(b, "or", bars((100, 110, 99, 109)), FREE)
    assert mm.stop_of(b.positions[0]) == (pytest.approx(104.5), "suiveur")


def test_the_price_of_the_moment_does_not_raise_the_trailing_stop():
    """Relevé par le cours de 0:50, il aurait été touché par un plus bas de 0:10
    quand la bougie se ferme."""
    b = held(trail=0.05)
    feed(b, "or", [tick(110, 120)], FREE)
    feed(b, "or", bars((100, 120, 99, 118), start=60), FREE)
    assert not b.trades and b.positions[0].peak == 120.0


def test_a_part_can_be_sold_and_the_rest_goes_on():
    b = held(stop=90.0)
    b.positions[0].leaving = 0.5
    feed(b, "or", [tick(10, 110)], FREE)
    p = b.positions[0]
    assert p.qty == 5.0 and p.back == 550.0 and b.cash == 9_550.0 and b.log[-1].pnl == pytest.approx(50.0)
    feed(b, "or", bars((105, 106, 89, 91), start=60), FREE)
    t = b.trades[0]
    assert (t.parts, t.qty, t.pnl) == (2, 10.0, pytest.approx(0.0)) and t.exit == pytest.approx(100.0)
    assert t.r == pytest.approx(0.0) and b.cash == pytest.approx(10_000.0)


def test_a_sale_asked_while_closed_waits_for_the_opening_and_the_rest_keeps_its_stop():
    b = held(stop=90.0)
    b.positions[0].leaving = 1.0
    feed(b, "or", bars((97, 99, 96, 98), start=600), FREE)
    assert (b.trades[0].why, b.trades[0].exit) == ("manuel", 97.0)
    b = held(stop=90.0)
    b.positions[0].leaving = 0.5
    feed(b, "or", bars((97, 99, 85, 98), start=600), FREE)                                        # la moitié à l'ouverture, puis le stop
    assert b.trades[0].parts == 2 and b.trades[0].exit == pytest.approx((97 + 90) / 2) and not b.positions
    assert [(e.what, e.price) for e in b.log[1:]] == [("allegement", 97.0), ("vente", 90.0)]


# ---------- La bougie où tout arrive ----------

def test_after_a_purchase_the_same_candle_can_still_hit_the_stop():
    b = book(order("limite", limit=95.0, stop=93.0))
    feed(b, "or", bars((100, 101, 92, 96)), FREE)                                                 # descendu à la limite, puis au stop
    assert b.trades[0].why == "stop"
    b = book(order("stop", trigger=105.0, stop=101.0))
    feed(b, "or", bars((100, 107, 99, 106)), FREE)                                                # 99 a pu venir avant le dépassement
    assert not b.trades and b.positions
    b = book(order("stop", trigger=105.0, stop=101.0))
    feed(b, "or", bars((102, 107, 99, 100)), FREE)                                                # clôturée sous le stop : après, à coup sûr
    assert b.trades[0].why == "stop"


def test_a_candle_begun_before_the_order_counts_only_by_its_close():
    b = book(order("limite", limit=95.0, since=90.0))
    assert not feed(b, "or", bars((100, 101, 90, 99), start=60), FREE)                            # 90 a pu venir avant l'ordre
    b = book(order("limite", limit=95.0, since=90.0))
    feed(b, "or", bars((100, 101, 90, 94), start=60), FREE)
    assert b.positions[0].entry == 94.0


def test_a_raised_stop_is_not_hit_by_what_came_before():
    b = held(stop=90.0)
    p = b.positions[0]
    p.stop, p.since = 99.0, 90.0                                                                  # relevé à 1 min 30
    feed(b, "or", bars((100, 104, 98, 103), start=60), FREE)                                      # le plus bas à 98 date peut-être de 1 min 10
    assert b.positions and not b.trades
    feed(b, "or", bars((103, 104, 98.5, 102), start=120), FREE)
    assert b.trades[0].exit == 99.0


def test_a_candle_is_read_once_and_an_older_price_changes_nothing():
    b = held(trail=0.05)
    seen = bars((100, 120, 99, 119))
    feed(b, "or", seen, FREE)
    before = b.as_json()
    assert feed(b, "or", seen, FREE) == [] and feed(b, "or", [tick(30, 50)], FREE) == [] and b.as_json() == before


def test_other_values_are_not_touched():
    b = held(stop=95.0)
    b.orders.append(Order(2, "btc/usdt", "limite", 100.0, 0.0, 0.0, limit=200.0))
    feed(b, "btc/usdt", bars((90, 91, 80, 85)), FREE)
    assert len(b.positions) == 2 and not b.trades


# ---------- Des comptes justes ----------

def test_even_gives_back_exactly_what_was_paid():
    costs = Costs(0.001, 0.0005)
    b = held(costs, stop=90.0)
    p = b.positions[0]
    p.stop = mm.even(p.entry, costs)
    feed(b, "or", bars((p.stop + 1, p.stop + 2, p.stop - 1, p.stop)), costs)
    assert b.trades[0].pnl == pytest.approx(0.0, abs=1e-9)


def test_the_book_survives_a_round_trip_and_ignores_unknown_fields():
    b = held(stop=95.0, target=120.0, tag="essai")
    b.orders.append(order("limite", limit=90.0, n=2))
    feed(b, "or", bars((100, 101, 94, 96)), FREE)
    raw = json.loads(json.dumps(b.as_json()))
    raw["orders"][0]["champ_nouveau"] = 1
    again = Book.from_json(raw)
    assert again == b
    with pytest.raises((KeyError, ValueError, TypeError)):
        Book.from_json({"cash": 1})


@pytest.mark.parametrize("seed", range(40))
def test_whatever_happens_the_money_adds_up(seed):
    """Des ordres et des cours au hasard : la valeur de la bourse vaut toujours
    son capital, plus les gains des trades clos et ceux des positions."""
    rng = random.Random(seed)
    costs, price, t, b = Costs(0.001, 0.0007), 100.0, 0.0, book()
    for _ in range(300):
        kind = rng.choice(mm.KINDS)
        if rng.random() < 0.2 and b.free > 200:
            level = price * rng.uniform(0.96, 1.04)
            b.orders.append(order(kind, rng.uniform(50, 200), t, b.next_id(), limit=level, trigger=level * rng.uniform(0.99, 1.01),
                                  stop=rng.choice([None, price * 0.95]), target=rng.choice([None, price * 1.05]),
                                  trail=rng.choice([None, 0.03]), until=rng.choice([None, t + 600]), group=rng.choice([0, 0, 1])))
        if b.positions and rng.random() < 0.1:
            rng.choice(b.positions).leaving = rng.choice([0.3, 0.5, 1.0])
        o = price * rng.uniform(0.99, 1.01)
        c = o * rng.uniform(0.98, 1.02)
        bar = Bar(t, t + 60, o, max(o, c) * rng.uniform(1, 1.01), min(o, c) * rng.uniform(0.99, 1), c)
        if rng.random() < 0.3:
            feed(b, "or", [tick(t + rng.uniform(1, 59), rng.uniform(bar.low, bar.high))], costs)
        feed(b, "or", [bar], costs)
        price, t = c, t + 60
        assert b.free >= -1e-6 and all(p.qty > 0 for p in b.positions)
    closed = sum(x.pnl for x in b.trades)
    running = sum(p.qty * price + p.back - p.cost for p in b.positions)
    assert b.value({"or": price}) == pytest.approx(b.capital + closed + running)
    assert len({x.id for x in b.trades} | {p.id for p in b.positions}) == len(b.trades) + len(b.positions)
    assert all(x.why in ("stop", "suiveur", "objectif", "manuel") for x in b.trades) and b.trades
