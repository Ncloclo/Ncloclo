"""Le catalogue : les mêmes informations pour toutes les valeurs
(trendguard/catalogue.py)."""

import re

import numpy as np
import pandas as pd
import pytest

from tests.commun_valeurs import book, everything, row
from trendguard import acces, catalogue, sections, valeurs_noms
from trendguard import multi_actifs as ma
from trendguard import sections_vue as sv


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
    ("cac40", "CAC 40 (France)", "points"), ("dxy", "Indice du dollar (DXY)", "points"), ("fx_sek", "USD/SEK (couronne suédoise)", "SEK"),
    ("eurusd", "EUR/USD (euro)", "USD"), ("eurgbp", "EUR/GBP (euro contre livre sterling)", "GBP"),
    ("eurpln", "EUR/PLN (euro contre zloty polonais)", "PLN"), ("kw_kwt", "Fonds MSCI Koweït (KWT)", "$"), ("vn_vn30", "Fonds VN30 (Viêt Nam)", "VND"),
    ("aapl", "Apple", "$"), ("mc", "LVMH", "€"), ("nestle", "Nestlé", "CHF"), ("mtn", "MTN", "cents ZAR"),
    ("agg", "Toutes les obligations américaines (ETF AGG)", "$"), ("euro710", "Obligations d'État de la zone euro à 7-10 ans (Amsterdam)", "€")))
def test_a_price_says_what_it_counts(code, name, unit):
    assert (catalogue.label(code), catalogue.unit_of(code)) == (name, unit)


def test_every_value_has_an_english_name():
    """« ATX (Autriche) » ou « Fonds MSCI Pérou » n'ont rien à faire dans la version
    anglaise. Une entreprise garde son nom : Nestlé, Société Générale."""
    rows = [(c, acces.section_of(c), catalogue.label(c)) for c in acces.codes()]
    assert [c for c, section, full in rows if section != "stocks" and "(" in full and c not in valeurs_noms.ENGLISH] == ["ca_tsx", "pt_psi"]
    english = " ".join(name for c, name in valeurs_noms.ENGLISH.items() if c in acces.codes())
    assert not re.search(r"[éèêçôîïû]|\b(?:Fonds|Obligations|Pays|contre|Chine|Inde|Corée)\b", english)


def test_no_currency_nor_index_is_only_letters():
    """« EUR/GBP » ou « DAX » ne disent rien à qui débute : la monnaie, le pays suivent."""
    bare = [c for c in acces.codes() if acces.section_of(c) in ("forex", "indices") and "(" not in catalogue.label(c)]
    assert bare == []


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
    assert [r["code"] for r in got["stocks"]["near"]] == ["msft", "aapl"] and got["stocks"]["near_count"] == 2
    assert got["bonds"]["followed"] == 0 and got["bonds"]["day"] is None and got["bonds"]["near"] == []
    assert (got["crypto"]["least"], got["indices"]["least"]) == (30.0, None)                                   # la moins exigeante


def test_the_closest_values_say_what_they_miss_and_their_chance():
    """« 38 % de chance » : la clôture doit dépasser le plus haut de 30 séances, d'après l'agitation de la valeur."""
    rows = [row("or", close=99.0, high=-1.0, calm=2.0), row("cuivre", close=99.0, high=-1.0, calm=0.2),
            row("ble", close=98.0, high=-2.0, calm=None), row("argent", high=-2.9), row("wti", high=-4.0)]
    near = next(s for s in catalogue.overview(rows) if s["id"] == "commodities")
    assert near["near_count"] == 4 and len(near["near"]) == catalogue.NEAR_SHOWN
    gold, copper, wheat = near["near"]
    assert (gold["name"], gold["en"], gold["level"], gold["missing"]) == ("Or", "Gold", 100.0, 1.01)
    assert 0.3 < gold["chance"] < 0.4 and copper["chance"] < 0.01 and wheat["chance"] is None                  # calme inconnu : rien de promis
    assert catalogue.chance(2.0, 0.0) == 0.5 and catalogue.chance(2.0, -1.0) > 0.6


def test_a_held_value_says_how_far_its_stop_is():
    held = [{"key": "or", "code": "or", "section": "commodities", "name": "Or", "entry": 100.0, "stop": 95.0, "price": 110.0},
            {"key": "aapl", "code": "aapl", "section": "stocks", "name": "Apple", "entry": 100.0, "stop": 104.0, "price": 105.0},
            {"key": "zzz", "code": "zzz", "section": "stocks", "name": "Disparue", "entry": 1.0, "stop": 0.5, "price": 1.0}]
    apple, gold, gone = catalogue.at_stake(held, [row("or", calm=1.0), row("aapl", calm=1.0)])
    assert (apple["code"], apple["left"], apple["locked"]) == ("aapl", -0.95, 4.0) and 0.2 < apple["chance"] < 0.25
    assert (gold["en"], gold["left"], gold["locked"], gold["chance"]) == ("Gold", -13.64, -5.0, 0.0)
    assert (gone["name"], gone["en"], gone["chance"]) == ("Disparue", "Disparue", None)                        # plus suivie : rien d'inventé


def test_the_day_of_a_section_is_the_one_of_most_of_its_values():
    """La BRVM ferme avant New York : son jour d'avance ne date pas toutes les actions."""
    shares = [row("aapl", day="2026-12-23"), row("tm", day="2026-12-23"), dict(row("aapl", day="2026-12-24"), key="brvm_snts")]
    assert next(s for s in catalogue.overview(shares) if s["id"] == "stocks")["day"] == "2026-12-23"
    even = [row("aapl", day="2026-12-22"), row("tm", day="2026-12-23"), row("msft", day=None)]
    assert next(s for s in catalogue.overview(even) if s["id"] == "stocks")["day"] == "2026-12-23"         # à égalité : le plus récent


def test_the_fictional_portfolio_speaks_both_languages():
    held = {"key": "or", "code": "or", "section": "commodities", "name": "Or (once, $)", "entry": 90.0, "stop": 95.0, "price": 100.0}
    gone = {"key": "zzz", "name": "Disparue"}
    said = catalogue.spoken({"capital": 300.0, "positions": [held], "closed": [gone]}, [row("or")])
    assert (said["positions"][0]["name"], said["positions"][0]["en"], said["positions"][0]["entry"]) == ("Or", "Gold", 90.0)
    assert (said["closed"][0]["name"], said["closed"][0]["en"], said["capital"]) == ("Disparue", "Disparue", 300.0)
    assert catalogue.spoken(None, [row("or")]) is None                                                    # aucun portefeuille ouvert


@pytest.mark.parametrize("key, name, english", (("btc/usdt", "BTC", "BTC"), ("or", "Or", "Gold"), ("cac40", "CAC 40", "CAC 40"),
                                                ("fx_sek", "USD/SEK", "USD/SEK"), ("jpm", "JPMorgan Chase", "JPMorgan Chase")))
def test_a_name_is_short_in_both_languages(key, name, english):
    assert catalogue.names(row(key)) == {"name": name, "en": english}


def test_each_value_says_whether_it_is_yours():
    """« Vos marchés » : ce que votre choix permet d'acheter ; « held » : ce que le portefeuille fictif tient."""
    rows = [row("btc/usdt"), row("pepe/usdt"), row("or"), row("cacao"), row("aapl")]
    kept = dict(book(rows), names={"btc": "Bitcoin", "pepe": "Pepe"}, trial={
        "positions": [{"key": "or", "code": "or", "section": "commodities", "name": "Or", "entry": 90.0, "stop": 95.0, "price": 100.0}],
        "pockets": [{"section": "commodities", "equity": 170.0, "return_pct": 2.0, "positions": 1, "trades": 0, "r": 0.0}]})
    closed = {k: {"on": k != "stocks", "mode": sections.AUTO, "keep": []} for k, _n in acces.SECTIONS}
    told = {"history": [{"at": "2026-12-01T00:00:00+00:00", "capital": 1000.0, "sections": closed}], "unreadable": False}
    seen = sv.marked(catalogue.view(kept), kept, told, ["btc"])
    assert {r["key"]: r["mine"] for r in seen["rows"]} == {"btc/usdt": True, "pepe/usdt": False, "or": True, "cacao": False, "aapl": False}
    assert [r["key"] for r in seen["rows"] if r["held"]] == ["or"] and seen["stake"][0]["name"] == "Or"
    got = {s["id"]: s for s in seen["sections"]}
    assert (got["commodities"]["on"], got["commodities"]["chosen"], got["commodities"]["pocket"]["equity"]) == (True, 1, 170.0)
    assert (got["stocks"]["on"], got["stocks"]["chosen"], got["stocks"]["pocket"]) == (False, 0, None)
    assert (got["commodities"]["entry"], got["stocks"]["entry"]) == (30.0, None)                      # la poche d'un marché de votre choix
    empty = sv.marked(catalogue.view(None), None, {"history": [], "unreadable": False}, ["btc"])
    assert empty["rows"] == [] and all(s["on"] and s["pocket"] is None for s in empty["sections"])


def test_the_detail_says_where_a_value_is_bought_or_why_not():
    assert sv.told_value(row("btc/usdt"))["where"] == "Binance (BTC)" and sv.told_value(row("btc/usdt"))["why"] == ""
    far = sv.told_value(row("cac40", kind="", symbol="", state="sans_acces"))
    assert far["where"] == "" and far["why"]


def test_the_page_shows_live_prices_and_names_what_is_missing():
    rows = everything()
    seen = catalogue.view(book(rows[:-1]), {"btc": (90_000.0, -1.5), "eth": (3_000.0, None)})
    btc, eth = (next(r for r in seen["rows"] if r["key"] == k) for k in ("btc/usdt", "eth/usdt"))
    assert (btc["close"], btc["d1"], btc["live"]) == (90_000.0, -1.5, True)
    assert (eth["close"], eth["d1"], eth["live"]) == (3_000.0, 1.0, True)
    assert seen["missing"] == [ma.NAME[rows[-1]["code"]]] and len(seen["rows"]) == len(rows) - 1
    assert set(seen["rows"][0]) == {*catalogue.SHOWN, "en", "buying", "live", "level", "stop"}
    assert (btc["level"], btc["stop"]) == (105.263, 92.0)                     # de la dernière clôture, pas du cours du moment
    assert (btc["en"], next(r["en"] for r in seen["rows"] if r["key"] == "or")) == ("Bitcoin", "Gold")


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
        assert seen["day"] is None                       # « pas encore lues », et non des zéros datés
