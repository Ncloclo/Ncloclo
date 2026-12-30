"""Les cours de toute valeur pour « Trading manuel » (panel/plateforme_cours.py) :
Binance, Yahoo et la BRVM remplacés, rien ne sort d'ici."""

import json
import urllib.parse

import pandas as pd
import pytest

from panel.market import INTERVALS
from panel.plateforme_cours import LOCAL_CLOSE, Prices
from trendguard import instruments
from trendguard.manuel_moteur import Bar, Costs

DAY = 86_400
NOW = 1_798_640_000.0                # mercredi 30/12/2026, 14:13 UTC
FREE = Costs(0.0, 0.0)


def value(key, section, source, symbol):
    return instruments.Instrument(key, key.split("/")[0], section, source, symbol, FREE, 5.0, 0.0, "", "", False, True)


BTC, GOLD = value("btc/usdt", "crypto", "binance", "BTC"), value("or", "commodities", "yahoo", "GC=F")
SPX, SNTS = value("sp500", "indices", "yahoo", "^GSPC"), value("brvm_snts", "stocks", "brvm", "SNTS")


class Coins:
    """Binance : un cours, et des bougies calculées."""

    def __init__(self):
        self.asked = []

    def tickers(self, bases):
        return {b: {"price": 50_000.0, "change_pct": 25.0} for b in bases}, False

    def klines(self, base, interval, limit):
        return [[NOW - INTERVALS[interval] * k, 1, 2, 0.5, 1.5, 9] for k in range(limit, 0, -1)], False

    def since(self, base, interval, start):
        self.asked.append((interval, start))
        step = INTERVALS[interval]
        return [[t, 10, 11, 9, 10, 1] for t in range(int(start), int(NOW) + 1, step)][:1000]


class Yahoo:
    """Yahoo : une séance de 14:30 à 21:00 (ou sans fin), en retard de `late`."""

    def __init__(self, late=0, opens=NOW - 6_000, closes=NOW + 17_400, down=False):
        self.late, self.opens, self.closes, self.down, self.asked = late, opens, closes, down, []

    def __call__(self, url):
        q = {k: v[0] for k, v in urllib.parse.parse_qs(urllib.parse.urlsplit(url).query).items()}
        self.asked.append(q["interval"])
        if self.down:
            raise OSError("réseau coupé")
        step = {"1m": 60, "5m": 300, "15m": 900, "60m": 3_600, "1d": DAY}[q["interval"]]
        at = int(min(NOW - self.late, self.closes))
        asked = int(q["period1"])
        first = max(asked, int(self.opens)) // step * step if step < DAY else asked + (int(self.opens) - asked) % DAY      # un jour : à l'ouverture
        times = list(range(first, at + 1, step))
        n = len(times)
        return json.dumps({"chart": {"result": [{
            "meta": {"regularMarketPrice": 100.0, "regularMarketTime": at, "gmtoffset": 0,
                     "currentTradingPeriod": {"regular": {"start": int(self.opens), "end": int(self.closes)}}},
            "timestamp": times, "indicators": {"quote": [{"open": [100] * n, "high": [101] * n, "low": [99] * n, "close": [100] * n,
                                                          "volume": [5] * n}]}}]}}).encode()


def prices(fetch=None, closes=None, clock=None):
    now = clock or [NOW]
    return Prices(Coins(), lambda key: closes if closes is not None else pd.Series(dtype=float), fetch or Yahoo(), False, lambda: now[0])


def test_a_crypto_comes_from_binance_and_is_always_open():
    p = prices()
    quote, stale = p.quote(BTC)
    assert (quote.price, quote.at, stale) == (50_000.0, NOW, False) and quote.is_open(NOW + 1e6)
    assert quote.before == 40_000.0 and quote.change == 25.0                     # 24 heures : une crypto n'a pas de séance
    shown = p.candles(BTC, "1w", 20)
    assert len(shown.rows) == 20 and not shown.closes and p.last("btc/usdt") == quote


def test_another_value_comes_with_its_session_and_the_time_of_its_price():
    p = prices(Yahoo(late=600))
    quote, _stale = p.quote(GOLD)
    assert quote.is_open(NOW) and quote.late(NOW) == 600
    shown = p.candles(GOLD, "15m", 50)
    assert len(shown.rows) == 7 and shown.quote[:4] == quote[:4] and p.fetch.asked == ["1d", "15m"]      # la séance a commencé il y a 1 h 40
    assert shown.quote.before is None and p.last("or") == quote and quote.change == 0.0          # la veille, lue avec le cours, reste connue
    p.candles(GOLD, "15m", 50)
    assert len(p.fetch.asked) == 2                                 # gardé : une lecture sert plusieurs fois
    with pytest.raises(ValueError):
        p.candles(GOLD, "3m", 5)


def test_a_closed_market_is_read_less_often_except_at_its_usual_hours():
    clock = [NOW]
    p = prices(Yahoo(opens=NOW - 30_000, closes=NOW - 6_600), clock=clock)
    p.quote(SPX)
    clock[0] += 120
    p.quote(SPX)
    assert len(p.fetch.asked) == 1                                 # fermée : dix minutes
    clock[0] = NOW - 30_000 + DAY + 60                             # l'heure d'ouvrir : la source ne le sait pas encore
    p.quote(SPX)
    clock[0] += 40
    p.quote(SPX)
    assert len(p.fetch.asked) == 3


def test_the_last_price_stays_shown_when_the_source_is_silent():
    fetch, clock = Yahoo(), [NOW]
    p = prices(fetch, clock=clock)
    p.candles(GOLD, "1h", 10)
    fetch.down, clock[0] = True, NOW + 3_600
    shown = p.candles(GOLD, "1h", 10)
    assert shown.stale and shown.rows and p.last("or").price == 100.0
    with pytest.raises(OSError):
        prices(Yahoo(down=True)).quote(SPX)


def test_the_brvm_has_one_close_a_session():
    days = pd.date_range("2026-12-28", periods=3, tz="UTC")
    p = prices(closes=pd.Series([10.0, float("nan"), 12.0], index=days))
    shown = p.candles(SNTS, "1h", 50)
    assert shown.closes and [r[4] for r in shown.rows] == [10.0, 12.0]
    quote, _stale = p.quote(SNTS)
    assert quote.price == 12.0 and quote.before == 10.0 and not quote.is_open(NOW)
    bars, _quote = p.follow(SNTS, days[0].timestamp() + LOCAL_CLOSE)
    assert bars == [Bar(days[2].timestamp(), days[2].timestamp() + LOCAL_CLOSE, 12.0, 12.0, 12.0, 12.0)]
    assert prices().quote(SNTS) == (None, False)


# ---------- Les clôtures, pour une alerte ; le passé, pour un rejeu ----------

def test_only_finished_sessions_have_a_close():
    day = NOW // DAY * DAY
    coins = prices().closes(BTC)
    assert all(c.end == c.day + DAY <= NOW for c in coins)
    clock = [NOW]
    p = prices(Yahoo(), clock=clock)
    running = p.closes(SPX)
    assert running[-1].day == day - DAY and running[-1].end == NOW + 17_400 - DAY        # la séance d'hier a fini à la même heure
    over = prices(Yahoo(opens=NOW - 30_000, closes=NOW - 6_600)).closes(SPX)
    assert over[-1].day == day and over[-1].end == NOW - 6_600
    local = prices(closes=pd.Series([10.0], index=pd.date_range("2026-12-28", periods=1, tz="UTC")))
    assert [c.price for c in local.closes(SNTS)] == [10.0] and prices().closes(SNTS) == []


def test_a_replay_gets_candles_on_both_sides_of_its_start():
    p = prices()
    at = NOW - 400 * 3_600
    rows = p.around(BTC, "1h", at)
    assert p.market.asked == [("1h", at - 300 * 3_600)] and sum(r[0] < at for r in rows) == 300 and rows[-1][0] + 3_600 <= NOW
    p.around(BTC, "1h", at)
    assert len(p.market.asked) == 1                                # le passé ne se relit pas
    gold = prices(Yahoo(opens=NOW - 40 * DAY, closes=NOW + 1))
    assert gold.around(GOLD, "1d", NOW - 10 * DAY) and gold.fetch.asked == ["1d"]
    with pytest.raises(ValueError, match="plus large"):
        gold.around(GOLD, "1m", NOW - 30 * DAY)
    with pytest.raises(ValueError):
        gold.around(GOLD, "2h", NOW)
    local = prices(closes=pd.Series([10.0, 11.0], index=pd.date_range("2026-12-20", periods=2, tz="UTC")))
    assert len(local.around(SNTS, "1d", NOW)) == 2


# ---------- Ce qu'un ordre n'a pas encore vu ----------

def test_only_closed_candles_are_given_and_none_is_asked_before_a_minute():
    p = prices()
    bars, quote = p.follow(BTC, NOW - 30)
    assert bars == [] and quote.price == 50_000.0 and p.market.asked == []
    bars, _quote = p.follow(BTC, NOW - 300)
    assert p.market.asked[0][0] == "1m" and all(b.end <= NOW and b.end - b.t == 60 for b in bars) and bars[0].t <= NOW - 300 < bars[0].end


@pytest.mark.parametrize("absence, unit", [(10 * 3_600, "1m"), (2 * DAY, "5m"), (9 * DAY, "15m"), (30 * DAY, "1h"), (160 * DAY, "4h"), (900 * DAY, "1d")])
def test_after_an_absence_the_finest_unit_that_still_covers_it_is_read(absence, unit):
    p = prices()
    bars, _quote = p.follow(BTC, NOW - absence)
    assert p.market.asked[0][0] == unit and bars[-1].end > NOW - INTERVALS[unit] - 1


def test_a_delayed_price_closes_its_candles_later():
    bars, quote = prices(Yahoo(late=600)).follow(GOLD, NOW - 1_200)
    assert bars and all(b.end <= NOW - 600 for b in bars) and quote.at == NOW - 600


def test_the_last_candle_of_a_finished_session_is_closed_with_it():
    """Une bougie d'une heure ouverte à 20:30 ne se ferme jamais d'elle-même : la
    séance finit à 21:00."""
    closes = NOW - 1_000
    fetch = Yahoo(opens=closes - 23_400, closes=closes)
    bars, _quote = prices(fetch).follow(SPX, NOW - 60 * DAY)
    assert fetch.asked == ["60m"] and bars[-1].t < closes < bars[-1].end
