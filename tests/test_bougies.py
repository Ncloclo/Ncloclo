"""Les bougies d'une valeur hors cryptos (trendguard/bougies.py) : des réponses
de la forme exacte de la source, avec ses trous et ses lignes du moment."""

import json
import urllib.parse
from datetime import datetime, timezone

import pytest

from trendguard import bougies as bo

H = 3600


def at(day, hour=0, minute=0, month=12):
    return datetime(2026, month, day, hour, minute, tzinfo=timezone.utc).timestamp()


def answer(times, rows, price=100.0, when=None, session=(None, None), offset=0):
    """Une réponse de Yahoo ; `rows` : (ouverture, haut, bas, clôture, volume)."""
    columns = dict(zip(("open", "high", "low", "close", "volume"), zip(*rows))) if rows else {}
    meta = {"regularMarketPrice": price, "regularMarketTime": when if when is not None else times[-1], "gmtoffset": offset,
            "currentTradingPeriod": {"regular": {"start": session[0], "end": session[1]}}}
    return json.dumps({"chart": {"result": [{"meta": meta, "timestamp": [int(t) for t in times],
                                             "indicators": {"quote": [{k: list(v) for k, v in columns.items()}]}}], "error": None}}).encode()


# ---------- Une réponse ----------

def test_the_row_of_the_moment_is_melted_into_the_candle_in_progress():
    t = at(30, 1)
    got = bo.parse(answer([t - 900, t, t + 611], [(10, 12, 9, 11, 50), (11, 13, 11, 12, 40), (13.5, 13.5, 13.5, 13.5, 0)]), "15m").rows
    assert got == [[t - 900, 10, 12, 9, 11, 50], [t, 11, 13.5, 11, 13.5, 40]]


def test_the_flat_row_written_at_the_close_is_not_a_candle():
    """Apple, le 29/12/2026 à 21:00 : une ligne sans volume, une bougie après la dernière."""
    t = at(29, 20, 45)
    got = bo.parse(answer([t, t + 900], [(10, 12, 9, 11, 50), (11, 11, 11, 11, 0)]), "15m").rows
    assert got == [[t, 10, 12, 9, 11, 50]]


def test_empty_rows_are_skipped_and_impossible_ones_brought_back():
    t = at(30, 1)
    rows = [(10, 11, 9, 10, 5), (None, None, None, None, None), (None, None, None, 12, None), (12, 11, 13, 12.5, 7)]
    got = bo.parse(answer([t + 60 * k for k in range(4)], rows, when=t + 500), "1m").rows
    assert got == [[t, 10, 11, 9, 10, 5], [t + 120, 12, 12, 12, 12, 0], [t + 180, 12, 12.5, 12, 12.5, 7]]


def test_todays_candle_without_its_close_takes_the_last_price():
    """La réponse d'Apple du 30/12/2026 : ouverture, extrêmes et volume du 29, clôture vide."""
    opened = at(29, 14, 30)
    raw = answer([opened - 86_400, opened], [(346.92, 347.99, 342.70, 343.76, 22_996_200), (344.31, 345.17, 341.63, None, 20_554_218)],
                 price=343.4, when=at(29, 21), session=(opened, at(29, 21)), offset=-5 * H)
    got = bo.parse(raw, "1d")
    assert got.rows[-1] == [at(29), 344.31, 345.17, 341.63, 343.4, 20_554_218] and got.rows[0][0] == at(28)
    raw = answer([opened - 86_400, opened], [(1, 1, 1, 1, 1), (2, 2, 2, None, 2)], when=at(28, 21))          # cours d'hier : pas de cette bougie
    assert len(bo.parse(raw, "1d").rows) == 1


def test_a_day_is_the_day_of_the_exchange():
    """La séance de Sydney du 30 s'ouvre le 29 à 23:00 UTC."""
    raw = answer([at(29, 23), at(30, 2)], [(5, 6, 4, 5.5, 9), (5.8, 5.8, 5.8, 5.8, 0)], offset=11 * H)
    assert bo.parse(raw, "1d").rows == [[at(30), 5, 6, 4, 5.8, 9]]


def test_the_change_is_counted_from_the_close_before():
    """Le Nikkei du 30/12/2026, puis Paris avant son ouverture : son cours est encore celui du 29."""
    days = [at(k) for k in (28, 29, 30)]
    raw = answer(days, [(1, 1, 1, c, 0) for c in (59_947.27, 60_755.81, 61_060.46)], price=61_060.46, when=at(30, 6, 45), offset=9 * H)
    quote = bo.parse(raw, "1d").quote
    assert quote.before == 60_755.81 and round(quote.change, 2) == 0.5
    raw = answer([at(24, 8), at(28, 8), at(29, 8)], [(1, 1, 1, c, 0) for c in (8_382.2, 8_401.16, 8_396.09)], price=8_396.09, when=at(29, 17, 5), offset=H)
    assert bo.parse(raw, "1d").quote.before == 8_401.16
    raw = answer([at(28, 8), at(29, 8)], [(1, 1, 1, 90, 0), (1, 1, 1, 80, 0)], when=at(30, 9))          # la bougie du jour n'est pas encore écrite
    assert bo.parse(raw, "1d").quote.before == 80 and round(bo.parse(raw, "1d").quote.change) == 25
    alone = bo.parse(answer([at(30, 8)], [(1, 1, 1, 90, 0)], when=at(30, 9)), "1d").quote
    assert alone.before is None and alone.change is None and bo.parse(raw, "1h").quote.before is None


def test_a_refusal_is_said():
    with pytest.raises(ValueError, match="No data found"):
        bo.parse(json.dumps({"chart": {"result": None, "error": {"code": "Not Found", "description": "No data found"}}}).encode(), "1d")
    with pytest.raises(ValueError, match="aucun cours"):
        bo.parse(b'{"chart": {"result": []}}', "1d")
    assert bo.parse(json.dumps({"chart": {"result": [{"meta": {}}]}}).encode(), "1h") == bo.Read([], None)


# ---------- La séance ----------

def test_a_delayed_market_opens_and_closes_later_for_us():
    opens, closes = at(30, 8), at(30, 16, 30)
    yesterday, first, last = (bo.Quote(1.0, t, opens, closes) for t in (at(29, 16, 35), at(30, 8, 1), at(30, 16, 29)))
    assert not yesterday.is_open(at(30, 8, 10))                    # ouverte là-bas, mais nous ne voyons encore que la veille
    assert first.is_open(at(30, 8, 16)) and first.late(at(30, 8, 16)) == 15 * 60
    assert last.is_open(at(30, 16, 40)) and not last.is_open(at(30, 17, 5))
    assert not bo.Quote(1.0, closes, opens, closes).is_open(at(30, 16, 31))
    assert bo.Quote(1.0, at(30)).is_open(at(30)) and yesterday.late(at(30, 8, 10)) == 0


# ---------- Regrouper ----------

def test_four_hours_are_counted_from_the_opening_of_each_session():
    days = [[at(d, h, 30), 10, 11, 9, 10, 1] for d in (28, 29) for h in range(14, 21)]
    got = bo.grouped(days, "4h")
    assert [r[0] for r in got] == [at(28, 14, 30), at(28, 18, 30), at(29, 14, 30), at(29, 18, 30)] and [r[5] for r in got] == [4, 3, 4, 3]


def test_four_hours_of_a_market_that_never_closes_start_again_every_day():
    hours = [[at(28) + H * k, 1, 1, 1, 1, 1] for k in range(50)]
    assert [(r[0] - at(28)) / H for r in bo.grouped(hours, "4h")] == list(range(0, 50, 4))


def test_a_week_begins_on_monday():
    days = [[at(d), d, d + 1, d - 1, d + 0.5, 1] for d in (24, 28, 29, 30)]                                  # jeudi, puis lundi à mercredi
    assert bo.grouped(days, "1w") == [[at(21), 24, 25, 23, 24.5, 1], [at(28), 28, 31, 27, 30.5, 3]]


# ---------- Demander ----------

def test_enough_days_are_asked_and_never_more_than_the_source_keeps():
    now, seen = at(30), []

    def fetch(url):
        seen.append(url)
        return answer([at(29, k) for k in range(12)], [(1, 2, 1, 2, 3)] * 12)
    got = bo.read("GC=F", "1h", 5, "commodities", fetch, now)
    assert len(got.rows) == 5 and "GC%3DF" in seen[0] and "interval=60m" in seen[0]
    assert len(bo.read("GC=F", "4h", 300, "commodities", fetch, now, since=at(29)).rows) == 3
    days = [bo.lasting("1h", 1_000, s) / bo.DAY for s in ("forex", "stocks")]
    assert 60 < days[0] < 65 and 215 < days[1] < 230                 # une bourse n'ouvre qu'une trentaine d'heures par semaine
    bo.read("GC=F", "15m", 100_000, "stocks", fetch, now)
    asked = {k: int(v[0]) for k, v in urllib.parse.parse_qs(seen[-1].split("?")[1]).items() if k.startswith("period")}
    assert now - asked["period1"] == 58 * bo.DAY and asked["period2"] == now + bo.DAY
    bo.read("GC=F", "15m", 0, "stocks", fetch, now, since=now - 9_000, until=now - 900)
    assert f"period1={int(now) - 9_000}&period2={int(now) - 900}" in seen[-1]


def test_the_finest_unit_that_covers_an_absence():
    most = {"1m": 1_000 * 60, "15m": 1_000 * 900, "1d": 1_000 * bo.DAY}
    assert [bo.finest(g, most) for g in (10, 60_000, 60_001, 900_001, 1e12)] == ["1m", "1m", "15m", "1d", "1d"]
