"""Le rejeu bougie par bougie (trendguard/manuel_rejeu.py) : le moteur de la
bourse fictive, sur le passé."""

import pytest

from trendguard import instruments, manuel_rejeu
from trendguard.manuel_moteur import Costs

GOLD = instruments.Instrument("or", "or", "commodities", "yahoo", "GC=F", Costs(0.001, 0.0), 5.0, 0.0, "", "", False, True)
T0, STEP = 1_000_000.0, 3_600
# Le cours monte de 1 par bougie, avec un creux à 95 dans la sixième.
ROWS = [[T0 + k * STEP, 99 + k, 101 + k, (95 if k == 5 else 98) + (0 if k == 5 else k), 100 + k, 1] for k in range(20)]


def t(k):
    return T0 + k * STEP


def play(shown, *actions, start=0):
    return manuel_rejeu.rehearse(ROWS, STEP, t(start), t(shown), list(actions), GOLD)


def test_a_purchase_is_made_at_the_close_that_is_shown_and_lives_the_next_candles():
    buy = {"at": t(2), "do": "buy", "kind": "marche", "amount": 1_000}
    r = play(2, buy)
    assert r["positions"][0]["entry"] == 102.0 and r["price"] == 102.0 and r["trades"] == []
    r = play(10, buy)
    assert r["positions"][0]["gain_pct"] == pytest.approx((110 / 102 / 1.001 - 1) * 100) and len(r["curve"]) == 11
    assert r["account"]["bitcoin_pct"] == pytest.approx(10.0)                      # la même valeur, gardée depuis le départ


def test_the_stop_waits_for_its_candle_and_a_sale_closes_the_rest():
    buy = {"at": t(2), "do": "buy", "kind": "marche", "amount": "1 000", "stop": "97"}
    assert play(4, buy)["positions"] and not play(5, buy)["positions"]              # le creux de la sixième bougie
    assert play(5, buy)["trades"][0]["exit"] == 97.0 and play(5, buy)["trades"][0]["why"] == "stop"
    half = play(4, buy, {"at": t(3), "do": "sell", "id": 1, "share": 50}, {"at": t(4), "do": "sell", "id": 1})
    assert half["stats"]["n"] == 1 and half["trades"][0]["parts"] == 2 and half["trades"][0]["pnl"] > 0


def test_an_order_can_wait_move_and_be_cancelled():
    wait = {"at": t(1), "do": "buy", "kind": "limite", "amount": 500, "limit": 96}
    assert play(4, wait)["orders"][0]["limit"] == 96.0 and play(5, wait)["positions"]
    assert play(6, wait, {"at": t(3), "do": "cancel", "id": 1})["positions"] == []
    safer = play(6, {"at": t(6), "do": "buy", "kind": "marche", "amount": 500}, {"at": t(6), "do": "change", "id": 1, "stop": 100})
    assert safer["positions"][0]["stop"] == 100.0


@pytest.mark.parametrize("actions", [
    [{"at": T0, "do": "buy", "kind": "marche", "amount": 99_999}], [{"at": T0, "do": "sell", "id": 9}], [{"at": T0, "do": "voler"}],
    "x", [{}] * (manuel_rejeu.MOST + 1)])
def test_an_impossible_decision_is_refused(actions):
    with pytest.raises(ValueError):
        manuel_rejeu.rehearse(ROWS, STEP, t(0), t(3), actions, GOLD)
    with pytest.raises(ValueError, match="Aucune bougie"):
        play(0, start=50)
