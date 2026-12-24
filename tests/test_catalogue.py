"""Le catalogue : les mêmes informations pour toutes les valeurs
(trendguard/catalogue.py)."""

import numpy as np
import pandas as pd
import pytest

from tests.commun_valeurs import book, everything, row
from trendguard import acces, catalogue
from trendguard import multi_actifs as ma


def closes(values, start="2025-01-01", freq="D"):
    return pd.Series(np.asarray(values, float), index=pd.date_range(start, periods=len(values), freq=freq, tz="UTC"))


def test_a_value_says_where_it_stands_from_its_closes():
    rising = closes(np.linspace(100, 200, 400))
    seen = catalogue.facts(rising)
    assert seen["trend"] is True and seen["gap"] > 0 and seen["high"] > 0 and seen["m90"] > 0
    assert seen["day"] == "2026-02-04" and seen["d1"] == pytest.approx((200 / rising.iloc[-2] - 1) * 100)
    assert seen["d7"] == pytest.approx((200 / rising.iloc[-8] - 1) * 100) and seen["d365"] > 80
    assert catalogue.facts(rising[::-1].set_axis(rising.index))["trend"] is False
    young = catalogue.facts(rising.iloc[:40])
    assert young["trend"] is None and young["d30"] is not None and young["d365"] is None and young["m90"] is None
    assert set(catalogue.facts(closes([])).values()) == {None}


def test_closed_days_do_not_count_as_sessions():
    """Un marché fermé le week-end garde son cours : ces jours recopiés ne
    comptent pas, sinon l'élan et la tendance ne seraient plus ceux de la règle
    (GE Aerospace, 24/12/2026 : élan +6 % affiché, −4 % pour la règle)."""
    days = pd.bdate_range("2025-01-01", periods=300, tz="UTC")
    weekdays = pd.Series(np.concatenate([np.linspace(100, 150, 200), np.linspace(149, 120, 100)]), index=days)
    index = pd.date_range(days[0], days[-1] + pd.Timedelta(days=2), freq="D")
    coins = pd.DataFrame({"btc": np.linspace(1, 2, len(index))}, index=index)
    others = pd.DataFrame({"cac40": weekdays.reindex(index).ffill()})
    table = [{"key": k, "code": c, "section": s, "name": n} for k, c, s, n in (
        ("btc/usdt", "btc", "crypto", "BTC"), ("cac40", "cac40", "indices", "CAC 40"))]
    btc, cac = catalogue.complete(table, coins, coins * 1e7, others, {"btc": "Bitcoin"})
    expected = catalogue.facts(weekdays)
    assert (cac["m90"], cac["gap"]) == (round(expected["m90"], 2), round(expected["gap"], 2))
    assert cac["day"] == days[-1].date().isoformat() and cac["unit"] == "points" and cac["volume"] is None
    assert btc["full"] == "Bitcoin" and btc["unit"] == "USDT" and btc["volume"] == pytest.approx(1.97e7, rel=0.02)


@pytest.mark.parametrize("code, name, unit", (
    ("or", "Or", "$ l'once"), ("ble", "Blé", "cents le boisseau"), ("wti", "Pétrole WTI", "$ le baril"),
    ("gazeurope", "Gaz naturel européen (TTF)", "€ le mégawattheure"), ("uranium", "Uranium (fonds Sprott)", "$ CA la part"),
    ("cac40", "CAC 40", "points"), ("dxy", "Indice du dollar (DXY)", "points"), ("fx_sek", "USD/SEK (couronne suédoise)", "SEK"),
    ("eurusd", "EUR/USD", "USD"), ("kw_kwt", "Fonds MSCI Koweït (KWT)", "$"), ("vn_vn30", "Fonds VN30 (Viêt Nam)", "VND"),
    ("aapl", "Apple", "$"), ("mc", "LVMH", "€"), ("nestle", "Nestlé", "CHF"), ("mtn", "MTN", "cents ZAR"),
    ("agg", "Toutes les obligations américaines (ETF AGG)", "$"), ("euro710", "Obligations d'État de la zone euro à 7-10 ans (Amsterdam)", "€")))
def test_a_price_says_what_it_counts(code, name, unit):
    assert (catalogue.label(code), catalogue.unit_of(code)) == (name, unit)


def test_no_value_is_without_a_unit():
    """« Toutes les valeurs, sans exception » : un cours sans unité ne dit rien."""
    assert [r["key"] for r in everything() if not r["unit"]] == []
    commodities = {c for c in acces.codes() if acces.section_of(c) == "commodities"}
    assert commodities <= set(catalogue.me.PRICED)


@pytest.mark.parametrize("facts, told", (
    ({"signal": True}, "signal"), ({"signal": True, "state": "sans_acces"}, "sans_acces"), ({"high": -1.0}, "proche"),
    ({}, "attendre"), ({"high": -1.0, "m90": -2.0}, "attendre"), ({"trend": False}, "baisse"),
    ({"trend": None, "gap": None}, ""), ({"signal": True, "pegged": True}, "fixe")))
def test_what_the_rule_would_do(facts, told):
    assert catalogue.buying(row("aapl", **facts)) == told


def test_no_crypto_is_called_close_to_a_purchase_while_bitcoin_is_down():
    """Le régime BTC ferme tous les achats de cryptos : le dire « proche » tromperait."""
    assert catalogue.buying(row("eth/usdt", high=-0.5, up=False)) == "regime"
    assert catalogue.buying(row("eth/usdt", high=-0.5)) == "proche"


def test_the_six_sections_are_summed_up_the_same_way():
    rows = [row("btc/usdt", d1=-2.0, trend=False), row("eth/usdt", d1=3.0), row("fx_xof", d1=9.0), row("eurusd", signal=True, high=0.4),
            row("or", high=-1.0), row("cac40", state="sans_acces", need=None, d1=50.0), row("aapl", high=-0.2), row("msft", high=-0.1)]
    got = {s["id"]: s for s in catalogue.overview(rows)}
    assert list(got) == [k for k, _n in acces.SECTIONS]
    assert got["crypto"]["best"]["key"] == "eth/usdt" and got["crypto"]["worst"]["key"] == "btc/usdt"
    assert (got["crypto"]["rising"], got["crypto"]["falling"], got["crypto"]["followed"]) == (1, 1, 2)
    assert got["forex"]["best"]["key"] == "eurusd" and [s["code"] for s in got["forex"]["signals"]] == ["eurusd"]    # parité fixe à part
    assert got["indices"]["best"] is None and got["indices"]["usable"] == 0                                    # sans accès : pas en vitrine
    assert got["stocks"]["near"]["code"] == "msft" and got["stocks"]["near_count"] == 2
    assert got["bonds"]["followed"] == 0 and got["bonds"]["day"] is None


def test_the_page_shows_live_prices_and_names_what_is_missing():
    rows = everything()
    seen = catalogue.view(book(rows[:-1]), {"btc": (90_000.0, -1.5), "eth": (3_000.0, None)})
    btc, eth = (next(r for r in seen["rows"] if r["key"] == k) for k in ("btc/usdt", "eth/usdt"))
    assert (btc["close"], btc["d1"], btc["live"]) == (90_000.0, -1.5, True)
    assert (eth["close"], eth["d1"], eth["live"]) == (3_000.0, 1.0, True)
    assert seen["missing"] == [ma.NAME[rows[-1]["code"]]] and len(seen["rows"]) == len(rows) - 1
    assert set(seen["rows"][0]) == {*catalogue.SHOWN, "buying", "live"}


def test_the_regional_shares_are_told_like_the_others(tmp_path):
    """La BRVM ne publie pas d'historique : le cours et sa variation d'abord, le reste au fil des séances gardées."""
    book_ = {"session": "2026-12-23", "stocks": [{"symbol": "ORAC", "name": "Orange Cote D'Ivoire", "close": 18900.0, "change": -1.6},
                                                 {"symbol": "SNTS", "name": "Sonatel Senegal", "close": 28500.0, "change": 0.0}]}
    kept = closes(np.linspace(20000, 18900, 40), "2026-11-01").tz_localize(None).rename("close")
    kept.to_frame().to_csv(tmp_path / "orac.csv", index_label="date")
    orange, sonatel = catalogue.regional(book_, str(tmp_path))
    assert (orange["name"], orange["unit"], orange["section"], orange["day"]) == ("Orange Côte d'Ivoire", "FCFA", "stocks", "2026-12-10")
    assert orange["d30"] < 0 and orange["trend"] is None and catalogue.buying(orange) == ""          # moins de 150 séances
    assert (sonatel["name"], sonatel["day"], sonatel["d30"], sonatel["d1"]) == ("Sonatel Sénégal", "2026-12-23", None, 0.0)
    seen = catalogue.view(book([row("aapl")]), None, [orange, sonatel])
    assert [r["key"] for r in seen["rows"]] == ["aapl", "brvm_orac", "brvm_snts"]
    stocks = next(s for s in seen["sections"] if s["id"] == "stocks")
    assert (stocks["followed"], stocks["usable"]) == (3, 1) and stocks["best"]["key"] == "aapl"
    for nothing in (None, {}, {"stocks": None}):
        assert catalogue.regional(nothing, str(tmp_path)) == []


def test_an_older_book_or_none_shows_an_empty_page():
    """Le carnet d'avant le catalogue n'a pas ces informations : la page attend la prochaine lecture."""
    for old in (None, {}, {"day": "2026-12-23", "table": [{"key": "btc/usdt", "code": "btc"}]}):
        seen = catalogue.view(old)
        assert seen["rows"] == [] and seen["missing"] == [] and len(seen["sections"]) == 6
