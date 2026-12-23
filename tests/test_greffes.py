"""Les idées d'une source greffées sur la règle du bot (trendguard/greffes.py) :
liste fermée, huit épreuves écrites avant la mesure, mémoire des idées. La
règle du bot ne change jamais ici."""

import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from commun_etude import brick

from trendguard import etude_briques as briques
from trendguard import evolution
from trendguard import greffes as gr
from trendguard import trend_strategy as ts

SOURCE = {"id": "a" * 12, "nom": "ma vidéo.mp4"}


@pytest.fixture(scope="module")
def bench(market):
    return gr.Bench(market)


# ---------- Les idées ----------

def test_ideas_come_from_the_source_only_and_from_the_closed_list():
    bot = dict(brick("stop_volatilite"), par="bot")
    keys = [idea.key for idea, _el in gr.ideas_of([
        brick("cassure", jours=20), brick("rsi_sous", jours=14, seuil=30), brick("moyenne_au_dessus", jours=200),
        brick("objectif_r", multiple=3), brick("retour_moyenne", jours=5), bot, brick("cassure", jours=20)])]
    assert keys == ["cassure:jours=20:reglage", "rsi_sous:jours=14,seuil=30:porte",
                    "moyenne_au_dessus:jours=200:filtre", "moyenne_au_dessus:jours=200:porte",
                    "objectif_r:multiple=3:vente", "objectif_r:multiple=3:moitie"]
    p = ts.TrendParams()                                                        # le réglage du bot n'est pas une idée
    assert gr.ideas_of([brick("cassure", jours=p.breakout_n), brick("stop_volatilite", multiple=p.init_stop_atr),
                        brick("suiveur_volatilite", multiple=p.trail_atr)]) == []
    assert set(gr.MODES) == set(briques.BRICKS)                                 # chaque brique dit comment se greffer


def test_a_key_gives_back_its_idea_and_nothing_else():
    for idea in gr.classics():
        assert gr.parse(idea.key) == idea and idea.text
    for bad in ("", "cassure", "cassure:jours=20:porte", "inconnue:jours=1:vente", "cassure:jours=9999:reglage",
                "cassure::reglage", "__import__('os'):x=1:vente"):
        with pytest.raises(ValueError):
            gr.parse(bad)


def test_neighbours_move_each_number_and_stay_in_bounds():
    near = [dict(n.params) for n in gr.neighbours(gr.parse("croisement_moyennes:courte=50,longue=200:filtre"))]
    assert near == [{"courte": 40, "longue": 200}, {"courte": 62, "longue": 200}, {"courte": 50, "longue": 160},
                    {"courte": 50, "longue": 250}]
    for idea in gr.classics():
        for n in gr.neighbours(idea):
            vals, ok = briques.checked(n.type, dict(n.params), {k: True for k, _v in n.params})
            assert all(ok.values()) and n.params != idea.params and n.mode == idea.mode


def test_the_margin_grows_with_the_ideas_tried(tmp_path):
    assert [gr.margin(n) for n in (1, 10, 11, 30, 31, 100, 101, 5000)] == [0.05, 0.05, 0.07, 0.07, 0.10, 0.10, 0.12, 0.12]
    assert len(gr.classics()) == 28 and gr.Memory(str(tmp_path)).tried() == 28   # déjà essayées sur ces données
    assert gr.Memory(str(tmp_path)).tried([gr.parse("cassure:jours=20:reglage"), gr.parse("duree:jours=33:vente")]) == 29


# ---------- La greffe, sur la boucle du bot ----------

def test_the_bench_runs_the_rule_of_the_bot_with_one_more_idea(bench, market):
    name, a, b = market.periods[0]
    rule = ts.backtest(market.close, market.volume, market.p, a, b)
    assert bench.period(None, 0) == rule.metrics
    trades = lambda key: bench.period(gr.parse(key), 0)["trades"]              # noqa: E731
    base = rule.metrics["trades"]
    assert trades("moyenne_au_dessus:jours=200:filtre") <= base <= trades("momentum_positif:jours=90:porte")
    assert bench.params(gr.parse("cassure:jours=20:reglage")).breakout_n == 20
    assert bench.params(gr.parse("suiveur_volatilite:multiple=4:reglage")).trail_atr == 4
    assert bench.params(gr.parse("duree:jours=10:vente")) == market.p
    short = bench.run(gr.parse("duree:jours=10:vente"), a, b).trades
    held = [(pd.Timestamp(t["exit_date"]) - pd.Timestamp(t["entry_date"])).days for t in short]
    assert max(held) <= 11 and any(t["reason"] == "DURÉE" for t in short)
    out = bench.run(None, a, b, without="btc").trades
    assert out and all(t["asset"] != "btc" for t in out)


def test_a_stop_in_percent_is_placed_where_the_source_says(bench, market):
    _n, a, b = market.periods[0]
    idea = gr.parse("stop_pourcentage:pourcent=8:reglage")
    risk = []
    hooks = gr._hooks(idea, market.p, bench.pos)
    snap = {"btc": {"close": 100.0, "vol": 2.0}, "eth": {"close": 50.0, "vol": float("nan")}}
    got = hooks.choose(0, snap)
    assert got["btc"]["close"] - market.p.init_stop_atr * got["btc"]["vol"] == pytest.approx(92.0)
    assert np.isnan(got["eth"]["vol"]) and snap["btc"]["vol"] == 2.0           # le marché n'est pas modifié
    assert bench.run(idea, a, b).metrics["trades"] > 0 and not risk


def test_half_is_sold_at_the_target_and_the_rest_follows_the_rule(bench, market):
    _n, a, b = market.periods[0]
    half = bench.run(gr.parse("objectif_r:multiple=2:moitie"), a, b)
    whole = bench.run(gr.parse("objectif_r:multiple=2:vente"), a, b)
    assert gr._hooks(gr.parse("objectif_r:multiple=2:moitie"), market.p, bench.pos).take_profit == (2.0, 0.5)
    assert gr._hooks(gr.parse("objectif_r:multiple=2:vente"), market.p, bench.pos).take_profit == (2.0, 1.0)
    assert half.metrics != whole.metrics


# ---------- Les épreuves ----------

def fake(**by):
    """Un banc inventé : `by` : mesures de l'idée et de la règle, par (époque,
    frais doublés, sans une crypto)."""
    def m(calmar, cagr=20.0, trades=60):
        return {"calmar": calmar, "cagr_pct": cagr, "trades": trades, "max_dd_pct": -20.0, "total_return_pct": 50.0,
                "win_rate_pct": 40.0, "expectancy_r": 1.0}
    rule = [m(1.6), m(1.0)]

    def period(idea, k, stress=False, without=""):
        if idea is None:
            return rule[k]
        return m(*by.get("stress" if stress else "without" if without else "idea", ((9,), (9,)))[k])
    return SimpleNamespace(periods=[("2018-2022", "2018-01-01", "2022-12-31"), ("depuis 2023", "2023-01-01", "2026-11-22")],
                           period=period, unseen=None, end="2026-11-22")


def test_both_epochs_are_needed_with_the_margin_and_the_return():
    idea = gr.parse("cassure:jours=20:reglage")
    ok = lambda b, tried=5: gr.trial_epochs(b, idea, tried)[1]                  # noqa: E731
    assert ok(fake(idea=((1.69,), (1.06,)))) and not ok(fake(idea=((1.67,), (1.06,))))     # 5 % de mieux partout
    assert not ok(fake(idea=((1.69,), (1.06,))), 28) and ok(fake(idea=((1.72,), (1.08,))), 28)     # puis 7 %
    assert not ok(fake(idea=((3.0,), (0.99,))))                                 # une seule époque ne suffit pas
    assert not ok(fake(idea=((3.0, 15.0), (3.0,))))                             # plus de 20 % du rendement perdu
    assert gr.trial_trades(fake(idea=((2, 20, 29), (2,))), idea, 5)[1] is False
    assert gr.trial_costs(fake(stress=((1.61,), (1.0,))), idea, 5)[1] is False


def test_the_six_long_trials_come_only_after_the_first_two(monkeypatch):
    idea = gr.parse("cassure:jours=20:reglage")
    done = []

    def trial(name, ok):
        def run(b, i, tried):
            done.append(name)
            return name, ok, "détail"
        return run
    b = fake(idea=((2.0,), (2.0,)))
    monkeypatch.setattr(gr, "THEN", (trial("long 1", True), trial("long 2", False)))
    monkeypatch.setattr(gr, "FIRST", (trial("court", False),))
    r = gr.examine(b, idea, 5)
    assert done == ["court"] and r["code"] == "trop_peu"
    monkeypatch.setattr(gr, "FIRST", (trial("court 1", True), trial("court 2", False)))
    assert gr.examine(b, idea, 5)["code"] == "ecartee" and done[-1] == "court 2"
    monkeypatch.setattr(gr, "FIRST", (trial("court", True),))
    r = gr.examine(b, idea, 5)
    assert r["code"] == "ecartee" and r["raison"] == "épreuve « long 2 » ratée" and len(r["epreuves"]) == 3
    monkeypatch.setattr(gr, "THEN", (trial("long 1", True),))
    r = gr.examine(b, idea, 5)
    assert r["code"] == "a_etudier" and r["raison"] == "réussit toutes les épreuves"
    json.dumps(r, allow_nan=False)
    same = SimpleNamespace(**dict(vars(b), period=lambda i, k, stress=False, without="": b.period(None, k)))
    assert gr.examine(same, idea, 5)["code"] == "sans_effet"                    # elle ne change aucun trade


def test_paired_draws_compare_the_same_days():
    idx = pd.date_range("2018-01-01", periods=1500, freq="D")
    r = np.random.default_rng(3).normal(0.0005, 0.02, 1500)
    ref = pd.Series(np.cumprod(1 + r), idx)
    assert gr.paired(ref, ref, sims=100) == 0.0                                 # la même courbe n'est pas meilleure
    assert gr.paired(ref, pd.Series(np.cumprod(1 + r + 0.002), idx), sims=200) == 100.0
    assert gr.paired(ref, pd.Series(np.cumprod(1 + r - 0.002), idx), sims=200) == 0.0
    assert gr.paired(ref[:20], ref[:20]) == 0.0                                 # trop court : rien à dire


def test_the_whole_protocol_on_an_invented_market(bench):
    r = gr.examine(bench, gr.parse("cassure:jours=20:reglage"), 28)
    assert [t["nom"] for t in r["epreuves"][:2]] == ["Assez de trades", "Deux époques"] and r["essayees"] == 28
    assert set(r["periodes"]) == {"2018-2022", "depuis 2023", "jamais vue"} and set(r["frais_doubles"]) == {
        "2018-2022", "depuis 2023"}
    for trial in gr.THEN:                                                       # chaque épreuve longue se mesure
        name, ok, detail = trial(bench, gr.parse("cassure:jours=20:reglage"), 28)
        assert name and ok in (True, False) and detail


# ---------- La mémoire ----------

def _improve(monkeypatch, bench, folder, elements, source=SOURCE, code="ecartee", today="2026-12-23"):
    seen = []

    def examine(b, idea, tried):
        seen.append(idea.key)
        row = {"calmar": 1.0, "cagr": 10.0, "baisse_max": -10.0, "trades": 50}
        return {"cle": idea.key, "texte": idea.text, "code": code, "proche": 0.9, "raison": "épreuve « x » ratée",
                "essayees": tried, "epreuves": [{"nom": "x", "ok": False, "detail": ""}], "periodes": {"2018-2022": row}}
    monkeypatch.setattr(gr, "examine", examine)
    return gr.improve(elements, bench, gr.Memory(str(folder)), source, today), seen


def test_an_idea_is_measured_once_and_remembers_its_sources(monkeypatch, bench, tmp_path):
    ideas = [brick("cassure", jours=33), brick("duree", jours=12)]
    got, seen = _improve(monkeypatch, bench, tmp_path, ideas)
    assert len(seen) == 2 and got["nouvelles"] == 2 and got["laissees"] == 0
    assert got["essayees"] == 30 and got["marge"] == pytest.approx(7)            # les 28 classiques comptent
    assert got["verdict"]["code"] == "regle_tient" and "Aucune" not in got["verdict"]["texte"]
    other = {"id": "b" * 12, "nom": "un livre.pdf"}
    got, seen = _improve(monkeypatch, bench, tmp_path, ideas, other)
    assert seen == [] and got["nouvelles"] == 0                                 # reprise de la mémoire
    assert [s["nom"] for s in got["essais"][0]["sources"]] == ["ma vidéo.mp4", "un livre.pdf"]
    memory = gr.Memory(str(tmp_path))
    memory.forget(SOURCE["id"])
    assert [s["nom"] for s in memory.items()[0]["sources"]] == ["un livre.pdf"] and memory.tried() == 30
    d = memory.load()
    d["mesure"]["donnees"] = "2020-01-01"                                       # d'autres données : tout est remesuré
    memory.save(d)
    assert len(_improve(monkeypatch, bench, tmp_path, ideas)[1]) == 2


def test_an_idea_kept_under_a_smaller_margin_is_judged_again(monkeypatch, bench, tmp_path):
    first = [brick("cassure", jours=33)]
    got, _seen = _improve(monkeypatch, bench, tmp_path, first, code="a_etudier")
    assert got["verdict"]["code"] == "a_etudier" and got["essais"][0]["essayees"] == 29
    many = [brick("duree", jours=n) for n in range(11, 15)]
    _got, seen = _improve(monkeypatch, bench, tmp_path, many)
    assert len(seen) == 4 and _improve(monkeypatch, bench, tmp_path, first)[1] == [gr.parse("cassure:jours=33:reglage").key]


def test_a_book_full_of_ideas_is_bounded_and_says_so(monkeypatch, bench, tmp_path):
    many = [brick("duree", jours=n) for n in range(5, 5 + gr.MOST + 6)]
    got, seen = _improve(monkeypatch, bench, tmp_path, many)
    assert len(seen) == gr.MOST and got["laissees"] == 6
    assert gr.improve([], bench, gr.Memory(str(tmp_path)), SOURCE, "2026-12-23")["verdict"]["code"] == "aucune_idee"
    text = "\n".join(gr.render(got))
    assert "règle du bot : " in text and "marge exigée" in text and "Verdict sur la règle du bot" in text


# ---------- Le suivi en argent fictif ----------

def test_a_kept_idea_is_followed_on_days_nobody_had_seen(market, tmp_path):
    memory = gr.Memory(str(tmp_path))
    assert gr.follow(memory, market.close, market.volume) == []                 # rien « à étudier »
    idea = gr.parse("cassure:jours=20:reglage")
    seen = market.close.index[-100].strftime("%Y-%m-%d")
    memory.save({"mesure": {"donnees": seen}, "idees": {idea.key: {
        "cle": idea.key, "texte": idea.text, "code": "a_etudier", "epreuves": [1]}}})
    rows = gr.follow(memory, market.close, market.volume)
    assert len(rows) == 1 and rows[0]["jours"] == 99 and rows[0]["assez"] is True
    assert rows[0]["tient"] == (rows[0]["idee"] >= rows[0]["regle"] - evolution.PROBATION_TOL)
    assert gr.follow(memory, None, None) == [] and gr.when(memory.load()).startswith("données jusqu'au ")
