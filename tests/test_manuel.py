"""La bourse fictive du trading manuel : sa place à part, ses contrôles avant un
ordre, ses fichiers et son bilan (trendguard/manuel*.py, instruments.py)."""

import dataclasses
import json

import pytest

from trendguard import acces, instruments
from trendguard import manuel as ma
from trendguard import manuel_bilan as mb
from trendguard import manuel_controle as mc
from trendguard import manuel_moteur as mm
from trendguard.bougies import Quote
from trendguard.manuel_moteur import Bar, Costs, tick

NOW = 1_798_600_000.0
GOLD = instruments.Instrument("or", "or", "commodities", "yahoo", "GC=F", Costs(0.0, 0.0), 5.0, 0.0, "binance", "PAXG", False, True)
PAID = instruments.Instrument("btc/usdt", "btc", "crypto", "binance", "BTC", Costs(0.001, 0.001), 5.0, 0.0, "binance", "BTC", False, True)
OPEN = Quote(100.0, NOW)
CLOSED = Quote(100.0, NOW - 7_200, NOW - 40_000, NOW - 7_200)


@pytest.fixture
def clock():
    return [NOW]


@pytest.fixture
def purse(clock):
    return ma.Purse("", lambda: clock[0])


def ask(**body):
    return mc.draft({"kind": "marche", "amount": "1000", **body})


def place(purse, ins=GOLD, quote=OPEN, **body):
    return purse.place(ask(**body), ins, quote, {ins.key: quote.price}, {ins.key: ins.costs})


# ---------- Une valeur ----------

def row(key, code, section, **more):
    return {"key": key, "code": code, "section": section, "close": 100.0, "state": "", "symbol": "X", "pegged": False, **more}


def test_every_kind_of_value_can_be_tried_at_its_real_cost():
    eur = instruments.rates([row("eurusd", "eurusd", "forex", close=1.06), row("or", "or", "commodities")])
    assert eur == {"USD": 1.0, "EUR": 1.06}
    btc, gold, spx = (instruments.of(row(*r), eur) for r in (("btc/usdt", "btc", "crypto"), ("or", "or", "commodities"), ("sp500", "sp500", "indices")))
    assert (btc.source, btc.symbol, btc.costs) == ("binance", "BTC", Costs(0.001, 0.001)) and btc.known
    assert (gold.source, gold.symbol, gold.access) == ("yahoo", "GC=F", "PAXG") and gold.costs == btc.costs
    assert (spx.kind, spx.access, spx.costs) == ("fonds", "SPY", Costs(0.0, 0.0005))
    yen = instruments.of(row("usdjpy", "usdjpy", "forex", close=150.0), eur)
    assert (yen.kind, yen.lot, yen.least) == ("lot", 1_000.0, 1_000.0)                  # 0,01 lot : mille dollars, sans levier


def test_a_value_out_of_reach_is_tried_at_a_guessed_cost_and_a_dead_pair_is_not():
    sonatel = instruments.of(row("brvm_snts", "brvm_snts", "stocks", symbol="SNTS", state="sgi"))
    assert (sonatel.source, sonatel.known, sonatel.costs.fee) == ("brvm", False, 0.014)
    nowhere = next(c for c in acces.codes() if not acces.reference(c).kind and c in instruments.ma.SYMBOL)
    got = instruments.of(row(nowhere, nowhere, acces.section_of(nowhere)))
    assert not got.known and got.costs == Costs(0.001, 0.0) and got.least == 5.0
    assert instruments.of(row("luna/usdt", "luna", "crypto", state=instruments.cm.CLOSED)) is None
    lot = next(c for c, (contract, _cost) in acces.LOTS.items() if not contract.endswith("USD") and not contract.startswith("USD"))
    assert instruments.of(row(lot, lot, "forex")) is None                               # sa monnaie n'a pas de cours : un lot ne se compte pas


# ---------- Avant l'ordre ----------

def test_numbers_are_read_as_people_write_them():
    assert [mc.number(x) for x in ("1 000,50", "1 000", "12.5", 3, "", None)] == [1_000.5, 1_000.0, 12.5, 3.0, None, None]
    for bad in ("abc", "-5", "0", "inf", "nan"):
        with pytest.raises(ValueError):
            mc.number(bad)
    with pytest.raises(ValueError, match="ordre inconnu"):
        mc.draft({"kind": "vente à découvert"})


def test_the_sum_comes_from_the_risk_you_accept(purse):
    """1 % de 10 000 au stop à 95 : 100 USDT de perte, donc 2 000 engagés."""
    seen = purse.review(ask(amount=None, risk_pct="1", stop="95"), GOLD, OPEN, {}, {})
    assert seen.amount == 2_000.0 and seen.figures["risk"] == pytest.approx(100.0) and seen.figures["share"] == 0.2 and not seen.warned
    paid = purse.review(ask(amount=None, risk_pct="1", stop="95"), PAID, OPEN, {}, {})
    assert paid.figures["risk"] == pytest.approx(100.0, abs=0.01) and paid.amount < 2_000         # frais et glissement compris
    _seen, events = place(purse, PAID, amount=None, risk_pct="1", stop="95")
    purse.advance("btc/usdt", [tick(NOW + 5, 95.0)], PAID.costs)
    assert [e.what for e in events] == ["ordre", "achat"] and purse.book.trades[0].pnl == pytest.approx(-100.0, abs=0.02)


@pytest.mark.parametrize("body, code", [
    (dict(amount=None), "somme"), (dict(amount="4"), "minimum"), (dict(amount="10001"), "especes"), (dict(stop="101"), "stop_haut"),
    (dict(target="99"), "objectif_bas"), (dict(kind="limite"), "limite_absente"), (dict(kind="stop"), "declenchement_absent"),
    (dict(trail_pct="80"), "suiveur"), (dict(amount=None, risk_pct="1"), "risque_sans_stop")])
def test_an_impossible_order_is_refused_and_nothing_moves(purse, body, code):
    seen, events = place(purse, **body)
    assert code in seen.refused and not events and not purse.book.orders and not purse.book.log and purse.book.cash == 10_000.0


@pytest.mark.parametrize("body, code", [
    (dict(), "sans_stop"), (dict(stop="99.9"), "stop_serre"), (dict(amount="2000", stop="70"), "risque"), (dict(amount="3000", stop="95"), "gros"),
    (dict(stop="90", target="110"), "ratio"), (dict(kind="limite", limit="105", stop="95"), "aussitot"),
    (dict(kind="stop", trigger="99", stop="95"), "aussitot")])
def test_what_the_bot_would_not_do_is_said_but_stays_your_choice(purse, body, code):
    seen, events = place(purse, PAID, **body)
    assert code in seen.warned and not seen.refused and events[-1].what == "achat"


def test_the_risk_of_everything_you_hold_is_added_up(purse):
    for k in range(3):
        seen, _events = place(purse, amount="2000", stop="90")
        assert ("risque_total" in seen.warned) is (k == 3)
    assert mc.at_risk(purse.book, {}) == pytest.approx(600.0)
    seen, _events = place(purse, amount="500", stop="90")
    assert seen.warned["risque_total"] == {"share": pytest.approx(6.5)}


def test_a_pegged_currency_and_a_guessed_cost_are_said(purse):
    riyal = dataclasses.replace(GOLD, pegged=True, known=False, costs=Costs(0.001, 0.0))
    assert purse.review(ask(stop="95"), riyal, OPEN, {}, {}).warned == {"parite": {}, "estime": {"cost": 0.1}}


def test_lots_are_whole(purse):
    yen = instruments.Instrument("usdjpy", "usdjpy", "forex", "yahoo", "JPY=X", Costs(0.0, 0.0001), 1_000.0, 1_000.0, "lot", "USDJPY", False, True)
    assert purse.review(ask(amount="2 700", stop="95"), yen, OPEN, {}, {}).amount == 2_000.0
    assert "minimum" in purse.review(ask(amount="900"), yen, OPEN, {}, {}).refused
    place(purse, yen, amount="3000", stop="95")
    purse.leave(1, 0.5, yen, OPEN)                                                      # la moitié de trois lots : deux
    assert purse.book.positions[0].qty == pytest.approx(purse.book.positions[0].bought / 3)


# ---------- Poser, déplacer, retirer ----------

def test_an_order_on_a_closed_market_waits_for_the_opening(purse, clock):
    _seen, events = place(purse, quote=CLOSED)
    assert [e.what for e in events] == ["ordre"] and purse.book.free == 9_000.0 and purse.busy() == {"or": CLOSED.at}
    clock[0] += 50_000
    purse.advance("or", [Bar(NOW + 40_000, NOW + 40_060, 103, 104, 102, 103)], GOLD.costs)
    assert purse.book.positions[0].entry == 103.0


def test_a_cancelled_order_gives_its_money_back(purse):
    place(purse, kind="limite", limit="90")
    assert purse.book.free == 9_000.0
    purse.cancel("1")
    assert purse.book.free == 10_000.0 and purse.book.log[-1].why == "vous"
    with pytest.raises(ValueError, match="plus en attente"):
        purse.cancel(1)


def test_an_order_can_be_moved_and_two_orders_linked(purse):
    place(purse, kind="limite", limit="90", stop="85")
    place(purse, kind="stop", trigger="110", stop="104", linked=True)
    assert [o.group for o in purse.book.orders] == [1, 1]
    purse.move(1, {"limit": "92"}, GOLD, OPEN)
    assert purse.book.orders[0].limit == 92.0 and purse.book.orders[0].stop == 85.0
    with pytest.raises(ValueError, match="sous le cours d'achat"):
        purse.move(1, {"stop": "93"}, GOLD, OPEN)
    with pytest.raises(ValueError, match="besoin de son cours"):
        purse.move(1, {"limit": ""}, GOLD, OPEN)
    purse.advance("or", [tick(NOW + 5, 91.0)], GOLD.costs)
    assert not purse.book.orders and [p.entry for p in purse.book.positions] == [91.0]            # l'autre est retiré


def test_an_order_past_its_time_leaves_even_if_the_market_is_closed(purse, clock):
    place(purse, quote=CLOSED, kind="limite", limit="90", life="1j")
    clock[0] += 86_400
    assert not purse.sweep()                                                                      # des cours en retard peuvent encore arriver
    clock[0] += 1_800
    assert [e.what for e in purse.sweep()] == ["expire"] and purse.book.free == 10_000.0


def test_a_stop_is_moved_only_where_it_would_not_sell_at_once(purse):
    place(purse, stop="90", target="120")
    purse.change(1, {"stop": "95"}, OPEN, GOLD.costs)
    assert (purse.book.positions[0].stop, purse.book.positions[0].target, purse.book.positions[0].first_stop) == (95.0, 120.0, 90.0)
    for want in ({"stop": "101"}, {"target": "99"}, {"trail_pct": "90"}, {"stop": "96", "target": "50"}):
        with pytest.raises(ValueError):
            purse.change(1, want, OPEN, GOLD.costs)
    p = purse.book.positions[0]
    assert (p.stop, p.target) == (95.0, 120.0)                                                    # refusé : rien n'a bougé, pas même la moitié
    purse.change(1, {"target": "", "trail_pct": "3"}, Quote(110.0, NOW + 60), GOLD.costs)
    assert p.target is None and mm.stop_of(p) == (pytest.approx(106.7), "suiveur")
    purse.change(1, {"trail_pct": "3"}, Quote(108.0, NOW + 90), GOLD.costs)
    assert p.peak == 110.0                                                                        # le même réglage ne le fait pas redescendre


def test_the_stop_can_be_brought_to_what_was_paid(purse):
    place(purse, PAID, stop="90")
    with pytest.raises(ValueError, match="vente serait immédiate"):
        purse.change(1, {"even": True}, OPEN, PAID.costs)                                         # pas encore assez monté
    purse.change(1, {"even": True}, Quote(110.0, NOW + 60), PAID.costs)
    purse.advance("btc/usdt", [tick(NOW + 90, purse.book.positions[0].stop)], PAID.costs)
    assert purse.book.trades[0].pnl == pytest.approx(0.0, abs=1e-9)


def test_selling_now_or_at_the_opening(purse, clock):
    place(purse)
    assert purse.leave(1, 0.4, GOLD, Quote(110.0, NOW + 60))[0].what == "allegement"
    assert purse.leave(1, 1.0, GOLD, CLOSED) == [] and purse.book.positions[0].leaving == 1.0
    purse.stay(1)
    assert purse.book.positions[0].leaving == 0.0
    purse.leave(1, 1.0, GOLD, Quote(90.0, NOW + 90))
    t = purse.book.trades[0]
    assert t.parts == 2 and t.pnl == pytest.approx(4 * 10 - 6 * 10)
    place(purse, amount="8")
    purse.leave(2, 0.5, GOLD, OPEN)                                                               # un reste de 4 USDT ne se vendrait plus
    assert not purse.book.positions
    with pytest.raises(ValueError):
        purse.leave(2, 0.0, GOLD, OPEN)


# ---------- Le fichier ----------

def test_the_purse_is_apart_from_the_bot_and_the_same_in_both_accounts(tmp_path):
    paper, live = (ma.path_of(str(tmp_path / f"trendguard_{m}.lock")) for m in ("paper", "live"))
    assert paper == live and paper.endswith("trendguard_paper.manuel.json") and ma.path_of("") == ""


def test_what_was_done_is_still_there_tomorrow(tmp_path, clock):
    path = str(tmp_path / "x.manuel.json")
    one = ma.Purse(path, lambda: clock[0])
    assert one.hold() and one.held
    place(one, stop="90", tag="essai", note="ma note")
    two = ma.Purse(path, lambda: clock[0])
    assert not two.hold() and not two.held and two.book == one.book                               # un second panneau : lecture seule
    two.book.cash = 5.0
    two.save()
    one.release()
    three = ma.Purse(path, lambda: clock[0])
    assert three.hold() and three.book.cash == 9_000.0 and three.book.positions[0].note == "ma note"
    three.release()


def test_a_damaged_file_is_put_aside_never_overwritten(tmp_path, clock):
    path = tmp_path / "x.manuel.json"
    for text in ("{pas du json", json.dumps({"book": {"cash": "?"}})):
        path.write_text(text, encoding="utf-8")
        p = ma.Purse(str(path), lambda: clock[0])
        assert p.book.cash == 10_000.0 and path.read_text(encoding="utf-8") == text                # seulement lu : intact
        assert p.hold()
        place(p)
        p.release()
        assert (tmp_path / "x.manuel.json.abime").read_text(encoding="utf-8") == text


def test_starting_again_keeps_the_old_purse(tmp_path, clock):
    p = ma.Purse(str(tmp_path / "x.manuel.json"), lambda: clock[0])
    p.hold()
    place(p, stop="90")
    p.advance("or", [tick(NOW + 5, 120.0)], GOLD.costs)
    p.leave(1, 1.0, GOLD, Quote(120.0, NOW + 9))
    with pytest.raises(ValueError):
        p.restart(50.0, {})
    p.restart(2_000.0, {})
    assert (p.book.capital, p.book.free, p.book.trades) == (2_000.0, 2_000.0, []) and p.past[0]["n"] == 1 and p.past[0]["value"] == 10_200.0
    kept = [f for f in tmp_path.iterdir() if f.name.startswith("x.manuel-")]
    assert len(kept) == 1 and json.loads(kept[0].read_text(encoding="utf-8"))["book"]["trades"][0]["pnl"] == pytest.approx(200.0)
    place(p)
    assert p.book.positions[0].id == 2                                                            # les numéros ne recommencent pas
    p.release()


def test_the_curve_has_a_point_every_half_hour_then_one_a_day(purse, clock):
    for _k in range(48 * 20):
        purse.snapshot({}, 50_000.0)
        clock[0] += 1_800
    fine = [t for t, _v in purse.book.curve if clock[0] - t <= 14 * 86_400 + 1_800]
    assert purse.book.base == 50_000.0 and len(fine) in range(48 * 14 - 2, 48 * 14 + 3) and len(purse.book.curve) - len(fine) in range(5, 8)


# ---------- Le bilan ----------

def trade(pnl, r=None, **more):
    first = None if r is None else 90.0
    risk = None if r is None else pnl / r if r else 10.0
    return mm.Trade(1, "or", "marche", 1.0, 100.0, 100.0 + pnl, 100.0, pnl, 0.0, 3_600.0, "manuel", 0.1, r, risk, first, more.pop("low", 95.0),
                    120.0, **more)


def test_the_figures_of_a_series_of_trades():
    s = mb.stats([trade(30, 3.0), trade(-10, -1.0), trade(-10, -1.0), trade(20, 2.0), trade(0, 0.0)])
    assert (s["n"], s["won"], s["lost"], s["win_pct"], s["pnl"]) == (5, 2, 2, 40.0, 30.0)
    assert (s["mean_won"], s["mean_lost"], s["payoff"], s["factor"]) == (25.0, -10.0, 2.5, 2.5)
    assert s["mean_r"] == pytest.approx(0.6) and s["margin_r"] > 1.0 and s["verdict"] == "peu"
    assert (s["best_run"], s["worst_run"], s["heat"]) == (1, 2, 0.5)                              # descendus de la moitié de leur risque
    empty = mb.stats([])
    assert empty["win_pct"] is None and empty["mean_r"] is None and empty["n"] == 0


def test_a_result_is_proved_only_with_enough_trades_and_a_clear_mean():
    clear = [trade(20, 2.0), trade(-10, -1.0), trade(15, 1.5)] * 12
    assert mb.stats(clear)["verdict"] == "prouve" and mb.stats(clear[:29])["verdict"] == "peu" and mb.stats([])["verdict"] == "aucun"
    assert mb.stats([trade(11, 1.1), trade(-10, -1.0)] * 20)["verdict"] == "hasard"               # une moyenne noyée dans le hasard
    assert mb.stats([trade(5, 0.5), trade(-10, -1.0)] * 20)["verdict"] == "perd"
    assert mb.stats(clear + [trade(10, None)] * 5)["verdict"] == "prouve"                          # sans stop, un trade ne compte pas
    assert mb.stats(clear[:20] + [trade(10, None)] * 20)["verdict"] == "sans_stop"                 # assez de trades, trop peu de R


def test_trades_are_split_and_spread():
    mine = [trade(30, 3.2, tag="cassure"), trade(-10, -1.0, tag="cassure"), trade(5, 0.5, tag="repli"), trade(-90, -9.0), trade(90, 9.0)]
    assert [(g["name"], g["n"], g["pnl"]) for g in mb.split(mine, lambda t: t.tag)] == [("", 2, 0.0), ("cassure", 2, 20.0), ("repli", 1, 5.0)]
    assert {b["from"]: b["n"] for b in mb.spread(mine) if b["n"]} == {-3: 1, -1: 1, 0: 1, 3: 1, 5: 1}


def test_the_purse_is_compared_with_bitcoin_left_alone(purse, clock):
    purse.snapshot({}, 50_000.0)
    place(purse, amount="5000", stop="90")
    s = mb.summary(purse.book, {"or": 110.0}, {}, 60_000.0)
    assert (s["value"], s["gain"], s["running"], s["closed"], s["invested"], s["free"]) == (10_500.0, 500.0, 500.0, 0.0, 5_500.0, 5_000.0)
    assert s["bitcoin_pct"] == pytest.approx(20.0) and s["risk"] == pytest.approx(500.0)
    line = mb.line(purse.book.positions[0], 110.0, GOLD.costs)
    assert line["r"] == pytest.approx(1.0) and line["left_pct"] == pytest.approx((90 / 110 - 1) * 100) and line["gain_pct"] == pytest.approx(10.0)
    assert mb.worst_fall([(0, 100), (1, 120), (2, 90), (3, 130)]) == pytest.approx(-0.25)
