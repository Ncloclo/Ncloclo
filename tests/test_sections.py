"""Vos sections (trendguard/sections*.py, acces.py, capital_minimum.py) : le
choix daté, l'accès retenu pour chaque marché, la somme minimale (l'inverse
exact de la taille d'achat du bot) et le rejeu de la règle, poche par poche."""

import json
import os
import re
from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from trendguard import acces, sections
from trendguard import capital_minimum as cm
from trendguard import marches_elargis as me
from trendguard import multi_actifs as ma
from trendguard import sections_rejeu as sr
from trendguard import trend_strategy as ts

P = ts.TrendParams()
IDS = [k for k, _n in acces.SECTIONS]
CRYPTOS = ["btc", "eth", "xrp"]
NOON = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)


def path(n, drift, seed, start=100.0, noise=0.01):
    rng = np.random.default_rng(seed)
    return start * np.exp(np.cumsum(drift + rng.normal(0, noise, n)))


def markets(n=900, first="2024-01-01"):
    """Trois cryptos (tous les jours) et sept autres marchés (jours ouvrés),
    qui montent, avec leurs repères déjà calculés."""
    idx = pd.date_range(first, periods=n, freq="D", tz="UTC")
    crypto = pd.DataFrame({"btc": path(n, 0.002, 1, 40_000, 0.02), "eth": path(n, 0.002, 2, 2_000, 0.03),
                           "xrp": path(n, 0.002, 3, 0.5, 0.04)}, index=idx)
    work = idx[idx.weekday < 5]
    others = pd.DataFrame({c: path(len(work), 0.0008, 10 + k, start, noise) for k, (c, start, noise) in enumerate((
        ("eurusd", 1.1, 0.004), ("usdjpy", 150.0, 0.005), ("or", 2_000.0, 0.01), ("cac40", 7_000.0, 0.01),
        ("nvda", 100.0, 0.03), ("mc", 600.0, 0.02), ("tlt", 90.0, 0.009)))}, index=work)
    return crypto, pd.DataFrame(1e8, index=idx, columns=crypto.columns), others


@pytest.fixture(scope="module")
def frame():
    return sr.build(*markets())


@pytest.fixture(scope="module")
def table(frame):
    return cm.rows(frame)


@pytest.fixture
def g(tmp_path):
    return SimpleNamespace(lock_file=str(tmp_path / "bot.lock"), universe=[a.upper() for a in CRYPTOS])


# ---------- Où s'achète chaque marché ----------

def test_each_market_has_one_section_and_at_most_one_access():
    codes = acces.codes()
    assert len(codes) == len(set(codes)) and not set(codes) & set(acces.TWICE)
    assert {acces.section_of(c) for c in codes} == set(IDS[1:]) and acces.section_of("btc/usdt") == "crypto"
    for names in (acces.TOKENS, acces.FUNDS, acces.SHARES, acces.LOTS, acces.UNITS):
        assert set(names) <= set(codes) | set(acces.TWICE)              # aucun code inventé ou renommé
    assert {acces.reference(c).kind for c in codes} == {"binance", "fonds", "action", "lot", "unité", ""}
    assert acces.reference("btc/usdt") == acces.Access("binance", "BTC")
    assert acces.reference("or").symbol == "PAXG" and acces.reference("nvda").symbol == "NVDAB"
    # Le jeton de l'euro et ceux des indices sont signalés, le fonds est retenu.
    assert acces.reference("eurusd") == acces.Access("fonds", "FXE", "EUR")
    assert acces.reference("sp500") == acces.Access("fonds", "SPY", "SPYB")
    assert acces.reference("tm") == acces.Access("action", "TM") and acces.reference("loreal") == acces.Access("")
    assert acces.reference("eurgbp") == acces.Access("lot", "EURGBP") and not acces.reference("aluminium").kind


def test_the_rule_is_untouched_only_the_costs_follow_the_access():
    fund, share, lot, cross, minor = (acces.params_at(acces.reference(c), P) for c in (
        "cac40", "tm", "usdjpy", "eurgbp", "fx_sek"))
    assert acces.params_at(acces.reference("btc/usdt"), P) is P
    assert (fund.fee, fund.slippage, share.slippage) == (0.0, acces.FUND_COST, acces.FUND_COST)
    assert (lot.slippage, cross.slippage, minor.slippage) == (acces.LOT_COST, me.CROSS_COST, me.MINOR_COST)
    same = ("breakout_n", "init_stop_atr", "trail_atr", "risk_pct", "max_positions", "max_total_risk", "max_position_pct")
    assert all(getattr(x, k) == getattr(P, k) for x in (fund, lot) for k in same)


def test_a_lot_or_a_whole_share_sets_the_smallest_purchase():
    rates = acces.dollars({"eurusd": 1.2, "usdjpy": 150.0, "gbpusd": 1.3, "fx_sek": 9.0, "dxy": 99.0, "nzdusd": 0.0})
    assert rates == {"USD": 1.0, "EUR": 1.2, "JPY": 1 / 150, "GBP": 1.3}

    def least(code, close, known=rates):
        return acces.smallest_lot(code, acces.reference(code), close, known)
    assert least("usdjpy", 150.0, None) == 1_000.0 and least("nzdusd", 0.6) == 600.0  # 0,01 lot : 1 000 unités
    assert least("eurgbp", 0.87) == 1_200.0 and least("fx_sek", 9.0) == 1_000.0        # … de la première devise
    assert least("mc", 600.0) == pytest.approx(0.2 * 600 * 1.2) and least("cacao", 3.5) == 3.5     # un titre entier
    assert np.isnan(least("mc", 600.0, None)) and np.isnan(least("audjpy", 100.0))     # monnaie pas lue : jamais acheté
    assert least("cac40", 7_000.0) == least("btc/usdt", 90_000.0) == least("tm", 200.0) == 0.0


def pair(base, status="TRADING", quote="USDT", least="5.0", step="0.001"):
    return {"baseAsset": base, "quoteAsset": quote, "status": status,
            "filters": [{"filterType": "NOTIONAL", "minNotional": least}, {"filterType": "LOT_SIZE", "stepSize": step}]}


def test_the_minimum_order_is_read_from_the_open_pairs():
    pairs = [pair("BTC"), pair("OLD", "BREAK"), pair("ETH", quote="BTC"), pair("PAXG", least="6")]
    assert acces.read_filters(lambda url: json.dumps({"symbols": pairs}).encode()) == {
        "BTC": {"min": 5.0, "step": 0.001}, "PAXG": {"min": 6.0, "step": 0.001}}
    for broken in (b"[]", b'{"symbols": []}'):
        with pytest.raises(ValueError):
            acces.read_filters(lambda url, raw=broken: raw)


# ---------- La somme minimale ----------

@pytest.mark.parametrize("cost", [(0.001, 0.001), (0.0, 0.0005), (0.0, 0.0001)])
def test_the_minimum_is_the_exact_inverse_of_the_bot_size(cost):
    """Avec cette somme, le bot achète ; avec un millième de moins, il refuse."""
    p = ts.TrendParams(fee=cost[0], slippage=cost[1])
    for close, vol in ((90_000.0, 2_000.0), (0.0000045, 0.0000003), (100.0, 0.2), (3.0, 0.3), (50.0, 9.0)):
        need = float(cm.needed(np.array([close]), np.array([vol]), p)[0][0])
        entry, _stop, unit = ts.entry_levels(close, vol, p)
        for money, bought in ((need * 1.001, True), (need * 0.999, False)):
            assert (ts.size_position(entry, unit, p.risk_pct * money, money, money, p) is not None) == bought


def test_a_volatile_market_a_lot_and_a_coarse_step_ask_for_more():
    close = np.array([100.0, 100.0])
    need, share, stop = cm.needed(close, np.array([1.0, 4.0]), P)
    assert need[1] > need[0] and stop[1] > stop[0] and share[1] < share[0]
    assert cm.needed(close, np.array([1.0, 4.0]), P, lot=1_000.0)[0][0] == pytest.approx(1_000 / share[0])
    assert cm.needed(close, np.array([1.0, 4.0]), P, step=1.0)[0][0] > need[0]     # quantité arrondie à l'unité
    assert np.isnan(cm.needed(np.array([100.0]), np.array([40.0]), P)[0][0])         # stop sous zéro : jamais achetable


def test_each_row_says_what_the_rule_needs_or_why_it_does_not_count(frame):
    crypto, volume, others = markets()
    others["aluminium"], others["coton"] = others["or"], others["or"].where(others.index > "2026-01-01")
    volume["xrp"] = 1e6
    rows = {r["key"]: r for r in cm.rows(sr.build(crypto, volume, others), {"BTC": {"min": 5.0, "step": 0.00001}})}
    assert rows["btc/usdt"]["state"] == "" and rows["btc/usdt"]["need"] <= rows["btc/usdt"]["rough"]
    assert {k: rows[k]["state"] for k in ("eth/usdt", "aluminium", "coton")} == {
        "eth/usdt": cm.CLOSED, "aluminium": cm.NO_ACCESS, "coton": cm.NO_ACCESS}
    assert rows["eth/usdt"]["need"] is None and rows["nvda"]["state"] == cm.CLOSED       # jeton absent de Binance
    free = {r["key"]: r["state"] for r in cm.rows(sr.build(crypto, volume, others))}     # filtres pas encore lus
    assert free["eth/usdt"] == "" and free["xrp/usdt"] == cm.THIN
    young = {r["key"]: r["state"] for r in cm.rows(sr.build(*(x.iloc[:200] for x in markets())))}
    assert set(young.values()) == {cm.YOUNG}
    assert set(cm.WHY) == {cm.NO_ACCESS, cm.CLOSED, cm.YOUNG, cm.THIN, cm.LOCAL}


def test_the_sum_is_one_equal_pocket_per_section(table):
    assert [r["section"] for r in table] == sorted((r["section"] for r in table), key=IDS.index)
    two = cm.estimate(table, {"crypto": 2, "indices": 1})
    needs = {k: [r["need"] for r in cm.usable(table, k)] for k in IDS}
    assert two["sections"] == 2 and two["pocket"] == max(needs["crypto"][1], needs["indices"][0])
    assert two["total"] == 2 * two["pocket"] and two["parts"]["crypto"]["need"] == needs["crypto"][1]
    assert cm.estimate(table, {"crypto": 99})["parts"]["crypto"] == {
        "count": 3, "asked": 99, "need": needs["crypto"][-1], "limit": cm.usable(table, "crypto")[-1]["name"]}
    assert cm.estimate(table, {})["total"] == 0.0 and cm.estimate(table, {"bonds": -2})["sections"] == 0
    # L'autre sens : avec cette somme, ces marchés-là sont achetables, et pas un de plus.
    assert cm.reach(table, two["total"], ["crypto", "indices"])["crypto"][0] >= 2
    assert cm.reach(table, two["total"] * 0.99, ["crypto", "indices"]) != cm.reach(table, two["total"], ["crypto", "indices"])


def test_the_grid_gives_the_sum_for_each_number_of_markets(table):
    grid = cm.grid(table)
    assert [r["n"] for r in grid] == [1, 2, 0]                         # 1, 2, puis tous (3 au plus ici)
    for r in grid:
        same = cm.estimate(table, {k: r["n"] or 99 for k in IDS})
        assert (r["total"], r["limit"]) == (same["total"], same["limit"]) and r["rough"] >= r["total"]
    assert "bonds" in grid[0]["cells"] and "bonds" not in grid[1]["cells"]      # une seule obligation ici
    assert grid[-1]["cells"]["crypto"]["count"] == 3 and cm.grid([]) == []


# ---------- Le rejeu ----------

def everything(frame):
    keys = frozenset(frame.markets)
    return lambda _i: keys


def test_cryptos_alone_give_exactly_the_backtest_of_the_bot():
    """Rien de la règle ne change : réduite aux cryptos, la boucle des sections
    rend le backtest du bot, trade par trade."""
    from test_trendguard import synthetic_market
    close, volume = synthetic_market()
    frame = sr.build(close, volume, pd.DataFrame(index=close.index))
    start, end = str(close.index[260].date()), str(close.index[-1].date())
    ref = ts.backtest(close, volume, P, start, end)
    assert len(ref.trades) > 5
    for mode in (sr.TURNS, sr.STRONGEST):
        got = sr.replay(frame, start, end, 10_000.0, everything(frame), mode)
        assert np.allclose(got.equity, ref.equity, rtol=1e-12)
        assert [t["asset"] for t in got.trades] == [t["asset"] + acces.QUOTE for t in ref.trades]


def test_the_section_with_the_fewest_positions_goes_first(frame):
    snap = {k: {"close": 100.0, "vol": 1.0, "prior_high": 90.0, "mom": m, "age": 300.0, "vol30": 1e12} for k, m in (
        ("btc/usdt", 0.9), ("eth/usdt", 0.8), ("cac40", 0.1), ("tlt", 0.05))}
    names = [x["asset"] for x in sr.plan_by_turns({}, snap, 10_000.0, 10_000.0, 1.0, frame.markets, P)]
    assert names == ["btc/usdt", "cac40", "tlt", "eth/usdt"]          # une fois chacune, puis on recommence
    names = [x["asset"] for x in sr.plan_by_turns({}, snap, 10_000.0, 10_000.0, 1.0, frame.markets, P, together=True)]
    assert names == ["btc/usdt", "eth/usdt", "cac40", "tlt"]          # le classement du bot : au plus fort momentum


def test_pockets_are_separate_and_add_up(frame):
    start, end = "2025-06-01", str(frame.index[-1].date())
    parts = sr.pocket_parts(frame, start, end, 6_000.0, everything(frame), IDS)
    total = sr.pockets(frame, start, end, 6_000.0, everything(frame), IDS)
    assert np.allclose(sum(r.equity for r in parts.values()), total.equity)
    assert all(acces.section_of(t["asset"]) == k for k, r in parts.items() for t in r.trades)
    assert all(acces.section_of(a) == k for k, r in parts.items() for a in r.holdings)
    assert abs(float(total.equity.iloc[0]) - 6_000.0) < 60


def test_a_closed_market_is_neither_bought_nor_taken_for_delisted(frame):
    days = frame.index
    weekend = [i for i in range(400, len(days)) if days[i].weekday() >= 5]
    assert all(np.isinf(frame.cols["cac40"]["prior_high"][i]) for i in weekend)      # aucune cassure un jour fermé
    assert all(np.isfinite(frame.cols["cac40"]["close"][i]) for i in weekend)        # dernier cours gardé
    r = sr.replay(frame, "2025-06-01", str(days[-1].date()), 10_000.0, everything(frame))
    assert not any(t["reason"] == "DELISTED" for t in r.trades)


def test_an_unticked_market_is_kept_until_it_is_sold(frame):
    start, end = "2025-06-01", str(frame.index[-1].date())
    whole = sr.replay(frame, start, end, 10_000.0, lambda _i: {"or"})
    first = whole.trades[0] if whole.trades else None
    held_from = pd.Timestamp(first["entry_date"] if first else next(iter(whole.holdings.values())).entry_date)
    cut = frame.index.get_loc(held_from) + 1
    got = sr.replay(frame, start, end, 10_000.0, lambda i: {"or"} if i < cut else set())
    assert len(got.trades) + len(got.holdings) == 1                    # rien de neuf, et pas de vente forcée
    if first:
        assert got.trades[0]["exit_date"] == first["exit_date"]


def test_a_small_pocket_refuses_what_it_cannot_buy(frame):
    """0,01 lot vaut 1 000 dollars : une poche de 1 000 USDT n'achète jamais le yen, une de 10 000 oui."""
    start, end = "2025-06-01", str(frame.index[-1].date())

    def bought(capital):
        r = sr.replay(frame, start, end, capital, lambda _i: {"usdjpy"})
        return len(r.trades) + len(r.holdings)
    assert bought(1_000.0) == 0 < bought(10_000.0)


# ---------- Votre choix ----------

def test_by_default_every_section_is_open_with_all_its_markets(g):
    assert sections.read_choices(g) == {"history": [], "unreadable": False}
    choice = sections.current([])
    assert sections.opened(choice) == tuple(IDS) and choice["capital"] == sections.CAPITAL
    keys = sections.wanted(choice, CRYPTOS)
    assert {"btc/usdt", "or", "eurusd", "sp500", "nvda", "tlt"} <= keys
    assert "aluminium" not in keys and "qqq" not in keys               # sans accès, ou déjà compté
    assert not {"tm", "cacao", "eurgbp", "lqd"} & keys                 # suivies, mais hors de l'étude de départ


def test_all_opens_every_value_that_can_be_bought_and_manual_only_yours(g):
    """« Tous » : le plus de cryptos possible, comme de tout le reste."""
    every = [*CRYPTOS, "pepe", "sol"]
    told = sections.write_choice(g, ask(crypto={"on": True, "mode": "all"}, stocks={"on": True, "mode": "all"},
                                        forex={"on": True, "mode": "manual", "codes": ["fx_sek", "eurusd"]}), None, every, NOON)
    keys = sections.wanted(told["history"][-1], CRYPTOS, every)
    assert {k for k in keys if k.endswith("/usdt")} == {f"{a}/usdt" for a in every}
    assert {k for k in keys if acces.section_of(k) == "stocks"} == {c for c in acces.codes_of("stocks") if acces.reference(c).kind}
    assert {k for k in keys if acces.section_of(k) == "forex"} == {"eurusd", "fx_sek"}
    assert told["history"][-1]["sections"]["crypto"]["codes"] == []            # rien à cocher : tout est ouvert
    for section in IDS:
        assert set(sections.studied(section, CRYPTOS)) <= set(sections.tradable(section, every))
    assert len(sections.studied("stocks", ())) == 17 and len(sections.tradable("stocks", ())) > 200


def ask(**kw):
    """Ce que la page envoie : ces sections-là, les autres fermées."""
    return {k: dict({"on": False, "mode": "auto", "codes": []}, **kw.get(k, {})) for k in IDS}


def test_a_choice_is_dated_and_the_last_of_the_day_wins(g):
    first = ask(crypto={"on": True, "mode": "manual", "codes": ["ETH"]}, bonds={"on": True})
    told = sections.write_choice(g, first, 500, CRYPTOS, NOON)
    assert [r["day"] for r in told["history"]] == ["2026-12-24"]
    assert sections.wanted(told["history"][0], CRYPTOS) == {"eth/usdt", "tlt", "ief", "shy"}
    told = sections.write_choice(g, ask(crypto={"on": True}), None, CRYPTOS, NOON.replace(hour=20))
    assert len(told["history"]) == 1 and told["history"][0]["capital"] == 500          # capital non dit : gardé
    told = sections.write_choice(g, ask(forex={"on": True}), 800, CRYPTOS, NOON.replace(day=26))
    assert [(r["day"], sections.opened(r)) for r in told["history"]] == [
        ("2026-12-24", ("crypto",)), ("2026-12-26", ("forex",))]
    assert sections.read_choices(g) == told


@pytest.mark.parametrize("wrong, capital", [
    ({"casino": {"on": True}}, 500), ({"crypto": {"on": True, "mode": "tout"}}, 500), ({"crypto": "oui"}, 500),
    ({"crypto": {"on": True, "mode": "manual", "codes": ["doge"]}}, 500),              # pas suivie par le bot
    ({"commodities": {"on": True, "mode": "manual", "codes": ["aluminium"]}}, 500),    # sans accès
    ([], 500), ({}, 5), ({}, 1e12), ({}, "beaucoup")])
def test_an_unacceptable_choice_is_refused_and_nothing_is_written(g, wrong, capital):
    with pytest.raises(ValueError):
        sections.write_choice(g, wrong, capital, CRYPTOS, NOON)
    assert not os.path.exists(g.lock_file.replace(".lock", ".sections.json"))


def test_an_unreadable_file_is_said_and_a_new_choice_repairs_it(g):
    file = g.lock_file.replace(".lock", ".sections.json")
    for text in ("{pas du json", '{"history": [{"day": "hier"}]}', '{"history": [3]}'):
        with open(file, "w", encoding="utf-8") as fh:
            fh.write(text)
        assert sections.read_choices(g) == {"history": [], "unreadable": True}
    told = sections.write_choice(g, ask(stocks={"on": True}), 300, CRYPTOS, NOON)
    assert not told["unreadable"] and sections.opened(told["history"][-1]) == ("stocks",)
    with pytest.raises(ValueError):
        sections.write_choice(SimpleNamespace(lock_file=os.devnull), {}, 300, CRYPTOS, NOON)


def test_other_sections_or_another_capital_open_a_new_trial():
    def on(day, names, capital=1_000.0, codes=()):
        rows = {k: {"on": k in names, "mode": "manual" if codes else "auto", "codes": list(codes)} for k in IDS}
        return {"day": day, "capital": capital, "sections": rows}
    history = [on("2026-12-26", ["crypto"]), on("2026-12-28", ["crypto"], codes=["btc"]),
               on("2027-01-02", ["crypto"], 2_000.0), on("2027-01-05", []), on("2027-01-09", ["bonds"])]
    got = sections.trials(history, "2026-12-24")
    assert [(t["start"], t["end"], t["capital"], t["sections"]) for t in got] == [
        ("2026-12-24", "2026-12-25", 1_000.0, tuple(IDS)),              # le choix de départ, avant le vôtre
        ("2026-12-26", "2027-01-01", 1_000.0, ("crypto",)),             # cocher un marché n'ouvre pas d'essai
        ("2027-01-02", "2027-01-04", 2_000.0, ("crypto",)),
        ("2027-01-09", None, 1_000.0, ("bonds",))]                      # tout fermé du 5 au 8 : aucun essai
    assert len(got[1]["choices"]) == 2
    assert [t["start"] for t in sections.trials(history[:1], "2026-12-26")] == ["2026-12-26"]
    assert sections.trials([], "") == []


def _read(name):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(root, "docs", name), encoding="utf-8") as fh:
        return fh.read()


def _numbers(row):
    return [float(x.replace("−", "-").replace(",", ".")) for x in row]


def test_the_figures_of_each_section_come_from_the_study():
    """R par trade avec les marchés étudiés puis avec tous, et le résultat selon
    le nombre de cryptos : ceux de docs/TOUTES_LES_VALEURS.md."""
    text, number = _read("TOUTES_LES_VALEURS.md"), r"([+−]\d+,\d\d) R"
    for section, name in acces.SECTIONS:
        row = re.search(rf"^\| {name} \| {number} \| {number} \| {number} \| {number} \|$", text, re.M)
        assert row, name
        a, b, c, d = _numbers(row.groups())
        assert {"auto": (a, b), "all": (c, d)} == sections.STUDY[section]
    for n, first, then in sections.STUDY_CRYPTOS:
        name = f"Les {n} plus échangées" if n else "Toutes"
        row = re.search(rf"^\| {name} \| ([+−]\d+) %(?: \|[^|]*){{3}}\| ([+−]\d+) % \|", text, re.M)
        assert row and _numbers(row.groups()) == [first, then], name
    assert f"jusqu'au {'/'.join(reversed(sections.STUDY_END.split('-')))}" in text
    assert set(sections.STUDY) == set(IDS) == {k for k, _n in ma.CLASSES} | {"crypto"}


def test_the_figures_of_the_whole_come_from_the_study():
    """Tout réunir, sans les actions : ceux de docs/SECTIONS_ETUDE.md."""
    text = _read("SECTIONS_ETUDE.md")
    verdict = text[text.index("## Cinq sections, sans les actions"):text.index("## Six sections")]
    figure = r"([+−]\d+,\d) %"
    for key, name in (("pockets", "Une poche séparée et égale par section"), ("crypto", "Cryptos seules"),
                      ("btc", "BTC conservé sans rien faire")):
        row = re.search(rf"^\| {name}[^|]*\| {figure} \| {figure} \|[^|]*\|[^|]*\| {figure} \| {figure} \|", verdict, re.M)
        assert row, name
        a, b, c, d = _numbers(row.groups())
        assert [(a, b), (c, d)] == sections.STUDY_TOTAL[key]
    assert f"jusqu'au {'/'.join(reversed(sections.TOTAL_END.split('-')))}" in text
