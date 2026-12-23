"""Tester et juger (trendguard/etude_rejeu.py) : les briques d'une source
rejouées sur les données du bot, avec ses frais et ses plafonds, face à
TrendGuard et à BTC conservé, puis jugées par une règle fixée d'avance."""

import dataclasses
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from commun_etude import FR, brick, read, results, row

from trendguard import etude_briques as briques
from trendguard import etude_regles as regles
from trendguard import etude_rejeu as rejeu
from trendguard import strategy_lab as lab
from trendguard import trend_strategy as ts

# ---------- Le traducteur ----------

def test_the_translator_keeps_one_rule_per_group_and_adds_the_bot_stop():
    spec, dropped = rejeu.build_spec([
        brick("rsi_sous", 0, jours=2, seuil=10), brick("rsi_au_dessus", 1, jours=14, seuil=60),
        brick("cassure", 2, jours=20), brick("moyenne_au_dessus", 3, jours=200), brick("momentum_positif", 4, jours=90),
        brick("macd_haussier", 5, rapide=12, lente=26, signal=9), brick("bollinger_haute", 6, jours=20, ecarts=2)])
    assert [e["type"] for e in spec["entree"]] == ["rsi_sous", "cassure", "moyenne_au_dessus", "momentum_positif"]
    reasons = [d["raison"] for d in dropped]
    assert reasons[0].startswith("même genre que « RSI 2 jours sous 10 (survente) »")
    assert sum("plus de 4 conditions d'achat" in r for r in reasons) == 2
    stop = spec["sortie"][0]
    assert spec["stop_ajoute"] and stop["type"] == "stop_volatilite" and stop["params"] == {"multiple": 3.0}
    assert stop["par"] == "bot" and stop["texte"] == "stop initial à 3 × la volatilité sous l'achat"
    assert briques.label(brick("stop_pourcentage", pourcent=2.5)) == "stop initial à 2,5 % sous l'achat"
    spec, _ = rejeu.build_spec([brick("cassure", 0, jours=55), brick("canal_bas", 1, jours=10),
                                brick("stop_pourcentage", 2, pourcent=8)])
    assert not spec["stop_ajoute"]
    assert [e["type"] for e in spec["sortie"]] == ["stop_pourcentage", "canal_bas"]   # le stop, qui fixe la taille, d'abord


# ---------- Le testeur ----------

def test_a_strong_volume_is_measured_against_its_own_average_as_on_a_chart(market):
    """Les volumes du bot sont en dollars : un cours qui double ne fait pas un
    volume fort."""
    days = pd.date_range("2024-01-01", periods=30, tz="UTC")
    close = pd.Series([100.0] * 29 + [200.0], index=days)
    dollars = pd.Series([1000.0] * 29 + [6000.0], index=days)                  # 10 unités par jour, puis 30
    ratio = rejeu.column(close, "volx20", dollars)
    assert ratio.iloc[-2] == pytest.approx(1.0) and ratio.iloc[-1] == pytest.approx(30 / 11)
    assert np.isnan(ratio.iloc[10]) and rejeu.column(close, "volx20").isna().all()     # trop court, ou inconnu
    strong = brick("volume_fort", jours=20, fois=2)
    assert briques.label(strong) == "volume au-dessus de 2 fois sa moyenne 20 jours"
    assert briques.label(brick("volume_fort", jours=20, fois=1)) == "volume au-dessus de sa moyenne 20 jours"
    told = [rejeu.condition(strong, {"close": 1.0, "volx20": x}) for x in (30 / 11, 1.9, float("nan"))]
    assert told == [True, False, False]
    spec, _ = rejeu.build_spec([brick("cassure", 0, jours=20), brick("volume_fort", 1, jours=20, fois=1)])
    assert rejeu.needs(spec) == ["hi20", "volx20"]
    lively = dataclasses.replace(market, volume=market.volume * np.random.default_rng(3).uniform(0.4, 1.6, market.volume.shape))
    alone, _ = rejeu.build_spec([brick("cassure", 0, jours=20)])
    n = [rejeu.replay(s, lively)["telle_quelle"]["periodes"]["2018-2022"]["trades"] for s in (alone, spec)]
    assert 0 < n[1] < n[0]                                                      # un filtre de plus


def test_replay_with_the_bot_costs_against_trendguard_and_btc(market):
    _by, found, _sig = read(FR)
    spec, _ = rejeu.build_spec(regles.merge(found, []))
    res = rejeu.replay(spec, market)
    assert [n for n, *_r in market.periods] == ["2018-2022", "depuis 2023", "jamais vue"]
    for v, _label in rejeu.VERSIONS:
        assert list(res[v]["periodes"]) == ["2018-2022", "depuis 2023", "jamais vue"]
        assert list(res[v]["frais_doubles"]) == ["2018-2022", "depuis 2023"]
        assert res[v]["periodes"]["2018-2022"]["trades"] > 0
    assert market.reference["btc"]["2018-2022"]["trades"] is None             # BTC conservé : aucun trade
    assert res["telle_quelle"]["periodes"]["2018-2022"]["sur_un_an"]
    assert market.reference["trendguard"]["jamais vue"]["sur_un_an"] is False  # 7 mois : le total, pas un an
    line = rejeu.cell(res["telle_quelle"]["periodes"]["jamais vue"])
    assert "sur la période" in line and "/an" not in line and "Calmar" not in line
    w = res["frais"]
    assert w["poids_median"] == pytest.approx(0.4 / w["distance_mediane"] * 100)
    stressed = rejeu.stressed(market.p)
    assert stressed.fee == 2 * market.p.fee and stressed.slippage == 2 * market.p.slippage
    json.dumps(rejeu.jsonable(res), allow_nan=False)


def test_the_lab_default_stop_is_unchanged_and_a_percent_stop_is_kept(market):
    spec, _ = rejeu.build_spec([brick("cassure", 0, jours=20), brick("canal_bas", 1, jours=10)])
    feats = rejeu.features(market.close, market.volume, market.p, spec)
    entry_fn, exit_fn, levels, p = rejeu.translate(spec, market.p)
    assert levels is None and p.init_stop_atr == 3.0
    a = lab.simulate(market.close, feats, market.regime, p, "2019-01-01", "2020-12-31", entry_fn, exit_fn,
                     rank_fn=lambda s: s["mom"])
    b = lab.simulate(market.close, feats, market.regime, p, "2019-01-01", "2020-12-31", entry_fn, exit_fn,
                     rank_fn=lambda s: s["mom"], levels=ts.entry_levels)
    pd.testing.assert_series_equal(a[0], b[0])
    assert a[1] == b[1] and a[1]
    spec, _ = rejeu.build_spec([brick("cassure", 0, jours=20), brick("stop_pourcentage", 1, pourcent=8)])
    res = rejeu.replay(spec, market)
    assert res["frais"]["distance_mediane"] == pytest.approx(8.0) and res["frais"]["poids_median"] == pytest.approx(5.0)


# ---------- Le juge ----------


def test_the_judge_rule_is_fixed_in_advance():
    m = SimpleNamespace(periods=[("2018-2022", "", ""), ("depuis 2023", "", "")],
                        reference={"trendguard": {"2018-2022": row(1.62), "depuis 2023": row(0.95)},
                                   "trendguard_frais_doubles": {"2018-2022": row(1.4), "depuis 2023": row(0.8)}})
    spec = {"entree": [brick("cassure", jours=20)], "sortie": []}
    assert rejeu.judge({"entree": [], "sortie": []}, None, None)["code"] == "non_testable"
    r = results(1.8, 1.1, 1.5, 0.9)
    verdict = rejeu.judge(spec, r, m)
    assert verdict["code"] == "a_etudier" and "pas une garantie de gain" in verdict["texte"]
    assert r["telle_quelle"]["juge"] == {"assez_de_trades": True, "bat_trendguard": True, "tient_frais_doubles": True}
    assert rejeu.judge(spec, results(1.8, 0.9, 1.5, 0.9), m)["code"] == "ne_bat_pas"     # une période seulement
    assert rejeu.judge(spec, results(1.8, 1.1, 1.3, 0.9), m)["code"] == "ne_bat_pas"     # pas avec frais doublés
    assert rejeu.judge(spec, results(1.8, 1.1, 1.5, 0.9, trades=12), m)["code"] == "trop_peu"
    assert rejeu.judge(spec, results(None, None, None, None), m)["code"] == "ne_bat_pas"


def test_alerts_for_a_tight_stop_and_a_high_risk():
    _by, found, sig = read("[00:00:05] Je risque 5 % de mon capital par trade.\n"
                           "[00:00:09] Mon stop est à 0,5 % sous l'entrée, en UT 4h.")
    spec, _ = rejeu.build_spec(regles.merge(found, []))
    assert spec["sortie"][0]["params"] == {"pourcent": 0.5}
    w = {"distance_mediane": 0.5, "distance_serree": 0.5, "poids_median": 80.0, "poids_serre": 80.0}
    al = {a["code"]: a for a in rejeu.alerts(sig, spec, {"frais": w})}
    assert set(al) == {"risque", "stop_serre", "cadence_4h"}
    assert "mangent 80,0 %" in al["stop_serre"]["detail"] and "risque 5 % du capital" in al["risque"]["detail"]
