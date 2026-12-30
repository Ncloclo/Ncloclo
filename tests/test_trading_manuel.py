"""La page « Trading manuel » vue du panneau (panel/plateforme.py) et son
battement (plateforme_moteur.py) : cours remplacés, rien ne sort d'ici."""

import csv
import io
import os
import threading
from types import SimpleNamespace

import pytest

from panel import plateforme_moteur as pm
from panel import server as ps
from panel.plateforme import Platform
from panel.plateforme_cours import Shown
from trendguard import autorisation, manuel, manuel_texte
from trendguard import bougies as bo
from trendguard import reperes as rp
from trendguard.config import GuardConfig
from trendguard.manuel_moteur import Bar, Event

DAY, NOW = 86_400, 1_798_640_000.0


def row(key, section, close, **more):
    code = key.split("/")[0]
    return {"key": key, "code": code, "section": section, "name": code.upper(), "full": code.title(), "close": close, "state": "", "pegged": False,
            "buying": "", "symbol": "", **more}


ROWS = [row("btc/usdt", "crypto", 50_000.0, buying="achat"), row("or", "commodities", 3_500.0), row("eurusd", "forex", 1.06),
        row("sp500", "indices", 7_000.0), row("brvm_snts", "stocks", 4_000.0)]


class Feed:
    """Les cours, tels que les essais les décident."""

    def __init__(self):
        self.quotes = {"btc/usdt": bo.Quote(50_000.0, NOW), "or": bo.Quote(3_500.0, NOW, NOW - 5_000, NOW + 5_000)}
        self.bars, self.days, self.asked, self.down = {}, {}, [], set()

    def last(self, key):
        return self.quotes.get(key)

    def quote(self, ins):
        self.asked.append(("quote", ins.key))
        if ins.key in self.down:
            raise OSError("réseau coupé")
        return self.quotes.get(ins.key), False

    def follow(self, ins, since):
        self.asked.append(("follow", ins.key, since))
        if ins.key in self.down:
            raise OSError("réseau coupé")
        return self.bars.pop(ins.key, []), self.quotes.get(ins.key)

    def candles(self, ins, interval, limit):
        return Shown([[NOW - DAY * (limit - k), 1.0, 2.0, 0.5, 1.0 + k % 7, 1.0] for k in range(limit)], self.quotes.get(ins.key), False, False)

    def closes(self, ins):
        return self.days.get(ins.key, [])

    def around(self, ins, interval, at):
        return [[at + k * 3_600, 100.0, 101.0, 99.0, 100.0 + k, 1.0] for k in range(-3, 10)]


class Hub:
    enabled = True

    def __init__(self):
        self.said = []

    def __call__(self, msg, dedup_key=None, critical=False, sync=False, asked=False):
        self.said.append((msg, asked))


@pytest.fixture
def desk(tmp_path):
    return build(tmp_path)


def build(tmp_path, name="trendguard_paper.lock", clock=None):
    clock = clock or [NOW]
    app = SimpleNamespace(g=GuardConfig(db_file=":memory:", lock_file=str(tmp_path / name), log_file=os.devnull), hub=Hub(),
                          data=SimpleNamespace(rows=lambda: [dict(r) for r in ROWS]), market=SimpleNamespace(depth=lambda b: ({"bids": [], "asks": []}, False)))
    p = Platform(app, prices=Feed(), clock=lambda: clock[0])
    p.time = clock
    return p


def later(p, seconds):
    p.time[0] += seconds
    return p.time[0]


# ---------- Acheter, suivre, vendre ----------

def test_an_order_is_checked_then_placed_and_shown(desk):
    body = {"key": "btc/usdt", "kind": "marche", "risk_pct": 1, "stop": 45_000}
    seen = desk.check(body)
    assert seen["amount"] == pytest.approx(1_000, rel=0.05) and seen["refused"] == {} and seen["open"] and desk.purse.book.positions == []
    done = desk.order({**body, "do": "place"})
    assert done["ok"] and [e["what"] for e in done["events"]] == ["ordre", "achat"] and done["events"][1]["name"] == "BTC"
    line = done["trading"]["positions"][0]
    assert (line["key"], line["stop"], line["price"], line["rule"], line["section"]) == ("btc/usdt", 45_000.0, 50_000.0, "achat", "crypto")
    assert done["trading"]["account"]["value"] == pytest.approx(9_998, abs=2)
    sold = desk.position({"id": line["id"], "do": "sell", "share": 50})
    assert sold["events"][0]["what"] == "allegement" and desk.position({"id": 1, "do": "sell"})["events"][0]["what"] == "vente"
    with pytest.raises(ValueError, match="n'est plus ouverte"):
        desk.position({"id": 1, "do": "sell"})
    h = desk.history()
    assert h["stats"]["n"] == 1 and h["trades"][0]["name"] == "BTC" and h["by"]["section"][0]["name"] == "crypto" and h["by"]["rule"][0]["name"] == "achat"


def test_a_refused_order_says_why_and_changes_nothing(desk):
    said = desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 50_000})
    assert not said["ok"] and "especes" in said["review"]["refused"] and desk.purse.book.orders == []
    for body in ({"key": "lune", "do": "place"}, {"key": "eurusd", "do": "place", "amount": 100}, {"key": "btc/usdt", "do": "danser"}):
        with pytest.raises(ValueError):
            desk.order(body)


def test_an_order_moves_and_is_cancelled_a_position_changes(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "limite", "amount": 500, "limit": 40_000})
    waiting = desk.view()["orders"][0]
    assert waiting["gap_pct"] == pytest.approx(-20.0) and waiting["open"]
    assert desk.order({"key": "btc/usdt", "do": "move", "id": 1, "limit": 45_000})["trading"]["orders"][0]["limit"] == 45_000.0
    assert desk.order({"do": "cancel", "id": 1})["trading"]["orders"] == []
    desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 500})
    changed = desk.position({"id": 2, "do": "change", "stop": 48_000, "target": 60_000, "trail_pct": ""})
    assert changed["trading"]["positions"][0]["target"] == 60_000.0
    desk.note({"id": 2, "tag": "essai", "note": "bien"})
    assert desk.view()["positions"][0]["tag"] == "essai"
    desk.position({"id": 2, "do": "stay"})
    with pytest.raises(ValueError):
        desk.position({"id": 2, "do": "danser"})


def test_a_position_whose_prices_stopped_can_still_be_sold(desk):
    desk.order({"key": "or", "do": "place", "kind": "marche", "amount": 500})
    desk.purse.book.positions[0].last = 3_600.0
    desk._rows = (NOW, {k: v for k, v in desk._rows[1].items() if k != "or"}, {k: v for k, v in desk._rows[2].items() if k != "or"})
    del desk.prices.quotes["or"]
    assert desk.view()["positions"][0]["price"] is None and desk.view()["positions"][0]["name"] == "OR"
    assert desk.position({"id": 1, "do": "sell"})["events"][0]["price"] == 3_600.0


def test_a_new_purse_can_be_opened(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 500})
    assert desk.restart({"capital": "5 000"})["trading"]["account"]["capital"] == 5_000.0 and len(desk.purse.past) == 1


# ---------- Lire une valeur ----------

def test_a_value_says_what_an_order_costs_and_when_it_trades(desk):
    gold = desk.value("or")
    assert gold["open"] and gold["late"] == 0.0 and gold["price"] == 3_500.0 and gold["row"]["section"] == "commodities" and gold["free"] == 10_000.0
    assert gold["access"] == "Binance (PAXG)" and gold["change"] is None                                   # clôture d'avant inconnue : rien d'inventé
    assert desk.value("brvm_snts")["access"] == "BRVM, par une société de gestion (SGI)"
    desk.prices.quotes["or"] = desk.prices.quotes["or"]._replace(before=3_400.0)
    assert desk.value("or")["change"] == pytest.approx(2.94, abs=0.01)
    desk.prices.down.add("or")
    assert desk.value("or")["stale"] and desk.value("or")["price"] == 3_500.0
    shown = desk.candles("or", "1d", 400, rule=True)
    assert len(shown["candles"]) == 400 and shown["strategy"]["days"][-1][2] is None                       # séance en cours : volatilité inconnue
    assert desk.candles("or", "1d", 50)["strategy"] is None
    assert desk.depth("btc/usdt")["bids"] == []
    with pytest.raises(ValueError, match="que pour les cryptos"):
        desk.depth("or")


def test_the_chart_shows_your_purchases_and_your_sales(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 500})
    desk.position({"id": 1, "do": "sell", "share": 40})
    kinds = [m["type"] for m in desk.candles("btc/usdt", "1h", 50)["markers"]]
    assert kinds == ["buy", "sell"]
    desk.position({"id": 1, "do": "sell"})
    assert [m["type"] for m in desk.candles("btc/usdt", "1h", 50)["markers"]] == ["buy", "sell"]
    assert desk.candles("or", "1h", 50)["markers"] == []


def test_the_trades_open_in_a_spreadsheet(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 500, "note": "=1+1", "stop": 45_000})
    desk.position({"id": 1, "do": "sell"})
    out = desk.export()
    rows = list(csv.reader(io.StringIO(out["csv"]), delimiter=";"))
    assert out["name"] == "trading-manuel-2026-12-30.csv" and len(rows) == 2 and len(rows[0]) == len(rows[1])
    assert rows[1][0] == "BTC" and rows[1][1] == "Cryptos" and rows[1][-1] == "'=1+1" and rows[1][8] == "500"
    lost = rows[1][rows[0].index("Gain (USDT)")]                                                            # un nombre que le tableur sait additionner
    assert lost.startswith("-") and "." not in lost and -5 < float(lost.replace(",", ".")) < 0
    assert rows[1][rows[0].index("Vendu par")] == "vendu par vous"


def test_rachelle_is_told_figures_never_your_tags_nor_your_notes(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "risk_pct": 1, "stop": 45_000, "tag": "mon secret"})
    desk.order({"key": "or", "do": "place", "kind": "limite", "amount": 500, "limit": 3_000})
    desk.note({"id": 1, "tag": "mon secret", "note": "à ne pas dire"})
    seen = desk.told()
    assert seen["positions"] == [{"name": "BTC", "en": "BTC", "gain_pct": pytest.approx(-0.2, abs=0.1)}] and seen["orders"] == 1
    assert seen["account"]["capital"] == 10_000.0 and seen["account"]["since"].startswith("2026-12-30T") and seen["stats"]["verdict"] == "aucun"
    assert "secret" not in repr(seen) and "ne pas dire" not in repr(seen)


def test_a_replay_uses_the_same_engine(desk):
    past = desk.past("btc/usdt", "1h", NOW - DAY)
    assert past["start"] == 3 and len(past["candles"]) == 13
    at = past["candles"][3][0]
    r = desk.rehearse({"key": "btc/usdt", "interval": "1h", "from": NOW - DAY, "start": at, "shown": at + 5 * 3_600,
                       "actions": [{"at": at, "do": "buy", "kind": "marche", "amount": 1_000}]})
    assert r["positions"][0]["entry"] == pytest.approx(100.0, rel=0.01) and r["price"] == 105.0 and desk.purse.book.positions == []


# ---------- Le battement ----------

def test_the_pulse_reads_what_was_missed_and_sells_at_the_stop(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 500, "stop": 48_000})
    desk.marks.set_fills(True)
    now = later(desk, 9_000)
    desk.prices.bars["btc/usdt"] = [Bar(NOW + 60, NOW + 120, 49_000, 49_500, 47_000, 48_500)]
    desk.prices.quotes["btc/usdt"] = bo.Quote(49_000.0, now)
    desk.pulse.turn()
    trade = desk.purse.book.trades[0]
    assert trade.why == "stop" and trade.left == NOW + 120 and desk.view()["positions"] == []
    assert len(desk.app.hub.said) == 1 and "position vendue à" in desk.app.hub.said[0][0] and "stop touché" in desk.app.hub.said[0][0] and desk.app.hub.said[0][1]


def test_each_value_is_read_at_its_own_pace(desk):
    desk.order({"key": "btc/usdt", "do": "place", "kind": "limite", "amount": 500, "limit": 40_000})
    desk.order({"key": "or", "do": "place", "kind": "limite", "amount": 500, "limit": 3_000})
    asked = lambda: [a[1] for a in desk.prices.asked if a[0] == "follow"]             # noqa: E731
    desk.pulse.turn()
    assert sorted(asked()) == ["btc/usdt", "or"]
    later(desk, 15)
    desk.pulse.turn()
    assert asked()[2:] == ["btc/usdt"]                                                 # l'or, une fois par minute
    later(desk, 50)
    desk.prices.quotes["or"] = bo.Quote(3_500.0, NOW - 40_000, NOW - 50_000, NOW - 40_000)      # fermée
    desk.pulse.turn()
    later(desk, 120)
    desk.pulse.turn()
    assert asked()[3:].count("or") == 1
    desk.pulse.hurry("or")
    desk.pulse.turn()
    assert asked()[3:].count("or") == 2


def test_a_silent_source_is_said_and_read_again(desk):
    desk.order({"key": "or", "do": "place", "kind": "limite", "amount": 500, "limit": 3_000})
    desk.prices.down.add("or")
    desk.pulse.turn()
    assert list(desk.view()["pulse"]["troubles"]) == ["or"] and desk.pulse.troubles["or"]
    desk.prices.down.clear()
    later(desk, 61)
    desk.pulse.turn()
    assert desk.view()["pulse"]["troubles"] == {}


def test_an_alert_rings_in_the_page_and_on_your_channels(desk):
    desk.mark({"do": "alert", "key": "or", "kind": "au_dessus", "level": 3_600, "send": True, "text": "sommet"})
    desk.mark({"do": "alert", "key": "or", "kind": "en_dessous", "level": 3_000})
    now = later(desk, 100)
    desk.prices.quotes["or"] = bo.Quote(3_610.0, now, NOW - 5_000, NOW + 5_000)
    desk.pulse.turn()
    marks = desk.view()["marks"]
    assert [f["kind"] for f in marks["fired"]] == ["au_dessus"] and marks["fired"][0]["name"] == "Or" and len(marks["alerts"]) == 1
    assert desk.app.hub.said == [("Alerte. Or : le cours est passé au-dessus de 3 600. Cours : 3 610. Votre note : sommet", True)]


def test_an_alert_at_the_close_only_reads_the_closes(desk):
    desk.prices.days["or"] = [bo.Close(NOW - k * DAY, NOW - k * DAY + 80_000, 3_400.0 + k) for k in range(30, 0, -1)]
    desk.mark({"do": "alert", "key": "or", "kind": "plus_haut", "level": 20})
    desk.prices.days["or"].append(bo.Close(NOW, NOW + 80_000, 3_700.0))
    later(desk, 80_100)
    desk.pulse.turn()
    assert desk.marks.fired[0].price == 3_700.0 and not [a for a in desk.prices.asked if a[0] == "follow"]


def test_the_curve_waits_for_every_price(desk):
    desk.order({"key": "or", "do": "place", "kind": "marche", "amount": 500})
    kept = desk.prices.quotes.pop("or")
    later(desk, 4_000)
    desk.pulse.turn()
    assert desk.purse.book.curve == []
    desk.prices.quotes["or"] = kept
    desk.pulse.turn()
    assert len(desk.purse.book.curve) == 1 and desk.purse.book.base == 50_000.0
    desk.prices.down.add("btc/usdt")
    later(desk, 4_000)
    desk.pulse.turn()
    assert len(desk.purse.book.curve) == 1                                             # Binance muet : le point suivant


def test_a_second_panel_only_watches(tmp_path):
    first = build(tmp_path)
    first.pulse.turn()
    first.order({"key": "btc/usdt", "do": "place", "kind": "marche", "amount": 500, "stop": 48_000})
    second = build(tmp_path)
    second.prices.quotes["btc/usdt"] = bo.Quote(10.0, NOW + 60)
    second.pulse.turn()
    assert not second.purse.held and len(second.view()["positions"]) == 1 and second.purse.book.trades == []
    for ask in (lambda: second.order({"key": "btc/usdt", "do": "cancel", "id": 1}), lambda: second.mark({"do": "fills", "on": True}),
                lambda: second.restart({}), lambda: second.note({"id": 1})):
        with pytest.raises(ValueError, match="autre panneau"):
            ask()
    first.purse.release()
    assert second.purse.hold() and second.position({"id": 1, "do": "sell"})["ok"]
    second.purse.release()


def test_a_breakdown_is_said_and_the_next_turn_tries_again(desk, monkeypatch):
    stop, turns = threading.Event(), []

    def turn():
        turns.append(1)
        if len(turns) == 1:
            raise RuntimeError("imprévu")
        assert desk.pulse.stopped == "RuntimeError"
        stop.set()
    monkeypatch.setattr(desk.pulse, "turn", turn)
    monkeypatch.setattr(pm, "EVERY", 0.01)
    desk.pulse.run(stop)
    assert len(turns) == 2 and desk.pulse.stopped == "" and desk.purse._mine is None


# ---------- Vos repères ----------

def test_lists_and_drawings_are_kept(desk):
    desk.mark({"do": "list", "name": "Favoris", "keys": ["or"]})
    assert desk.mark({"do": "draw", "key": "or", "drawn": [{"tool": "horizontale", "points": [[1, 2]]}]})["drawn"][0]["tool"] == "horizontale"
    assert desk.value("or")["drawn"] and desk.view()["marks"]["lists"] == [{"name": "Favoris", "keys": ["or"]}]
    assert desk.mark({"do": "unlist", "name": "Favoris"})["trading"]["marks"]["lists"] == []
    desk.mark({"do": "alert", "key": "or", "kind": "au_dessus", "level": 9_999})
    assert desk.mark({"do": "unalert", "id": 1})["trading"]["marks"]["alerts"] == []
    with pytest.raises(ValueError):
        desk.mark({"do": "danser"})
    assert os.path.basename(desk.marks.path) == "trendguard_paper.manuel-reperes.json" and os.path.exists(desk.marks.path)


@pytest.mark.parametrize("kind", rp.MOVING + rp.DAILY)
def test_every_alert_has_its_sentence(kind):
    said = manuel_texte.alert(rp.Fired(NOW, "or", kind, 20.0, 3_500.0, ""), "Or")
    assert said.startswith("Alerte. Or : ") and "20" in said and "3 500" in said


def test_a_message_only_says_what_happened_without_you():
    say = lambda *e: manuel_texte.event(Event(NOW, *e), "Or")                          # noqa: E731
    assert say("ordre", "or", 1) == say("annule", "or", 1, None, None, "vous") == say("change", "or", 1) == ""
    assert "achat exécuté à 3 500" in say("achat", "or", 1, 3_500.0) and "déjà sous votre stop" in say("annule", "or", 1, None, None, "sous_stop")
    assert "−12,50 USDT (stop touché)" in say("vente", "or", 1, 3_400.0, -12.5, "stop") and "validité" in say("expire", "or", 1)


# ---------- Les adresses du panneau ----------

@pytest.fixture(scope="module")
def demo():
    return ps.build_app(GuardConfig(db_file=":memory:", lock_file=os.devnull, log_file=os.devnull), demo=True)


def test_the_demonstration_shows_a_purse_already_filled(demo):
    code, seen = demo.api("GET", "/api/trading", {}, {})
    assert code == 200 and seen["example"] and len(seen["positions"]) == 3 and len(seen["orders"]) == 2 and seen["trades"] == 12
    assert seen["account"]["value"] == pytest.approx(10_000 + demo.api("GET", "/api/trading/history", {}, {})[1]["stats"]["pnl"] + seen["account"]["running"], abs=30)
    for path, q in (("value", {"key": ["or"]}), ("candles", {"key": ["nvda"], "interval": ["1h"]}), ("depth", {"key": ["btc/usdt"]}), ("export", {}),
                    ("past", {"key": ["or"], "interval": ["1d"], "at": [str(NOW - 100 * DAY)]})):
        assert demo.api("GET", f"/api/trading/{path}", q, {})[0] == 200, path
    demo.trading.pulse.turn()
    assert demo.api("GET", "/api/trading/value", {"key": ["lune"]}, {})[0] == 400


def test_the_page_only_trades_fictional_money(demo):
    order = {"key": "or", "do": "place", "kind": "marche", "amount": 200}
    code, done = demo.api("POST", "/api/trading/order", {}, order)
    assert code == 200 and done["ok"]
    assert demo.api("POST", "/api/trading/check", {}, order)[0] == 200
    for path, action in ps.POST_ACTIONS.items():
        if path.startswith("/api/trading/"):
            assert action in ("ANALYZE", "TRADE_MANUAL")
    assert autorisation.decide("panneau", "TRADE_MANUAL", context={"session_ok": True}).allowed
    assert not autorisation.decide("rachelle", "TRADE_MANUAL", context={"session_ok": True}).allowed
    assert not autorisation.decide("bot", "TRADE_MANUAL").allowed and autorisation.separation_of_duties() == []


def test_the_purse_stands_beside_the_paper_database(tmp_path):
    """Même quand le bot est en Live, la bourse fictive reste celle du compte
    Démo."""
    p = build(tmp_path, "trendguard_live.lock")
    assert p.purse.path == str(tmp_path / "trendguard_paper.manuel.json") == manuel.path_of(str(tmp_path / "trendguard_live.lock"))
