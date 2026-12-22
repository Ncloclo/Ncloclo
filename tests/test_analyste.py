"""L'analyste des matières premières (trendguard/analyste.py) : la méthode du
prompt système TrendGuard v1.2 appliquée par le code, sur des cours
synthétiques."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from trendguard import analyste as an

DAYS = pd.bdate_range(end="2026-11-24", periods=1500, tz="UTC")
N = len(DAYS)
NOW = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)


def walk(seed, drift=0.0, vol=0.01, start=100.0, n=N):
    rng = np.random.default_rng(seed)
    return start * np.exp(np.cumsum(drift + rng.normal(0, vol, n)))


def market(**over):
    """Toutes les matières premières et les séries d'appui ; `over` remplace
    une série."""
    cols = {c: walk(i + 1) for i, c in enumerate(an.CODES + an.SUPPORT)}
    cols.update(over)
    return pd.DataFrame(cols, index=DAYS[:len(next(iter(cols.values())))])


class Memory:
    """Le noyau de savoir réduit à ce que l'analyste lit et écrit."""

    def __init__(self, titles=()):
        self.meta, self.titles = {}, list(titles)

    def get(self, key, default=None):
        return self.meta.get(key, default)

    def put(self, key, value):
        self.meta[key] = value

    def recent_docs(self, limit=8):
        return [{"ts": NOW.timestamp(), "title": t} for t in self.titles][:limit]


def test_regimes_from_closes():
    up, down = walk(1, 0.004, 0.006), walk(2, -0.004, 0.006)
    flat = 100 + np.random.default_rng(3).normal(0, 0.6, len(DAYS))
    shock = walk(4, 0, 0.008)
    shock[-1] = shock[-2] * 1.25
    regimes = {k: an.regime_of(an.indicators(pd.Series(v, index=DAYS))) for k, v in
               (("up", up), ("down", down), ("flat", flat), ("shock", shock))}
    assert regimes == {"up": "tendance_haussiere", "down": "tendance_baissiere", "flat": "range", "shock": "choc"}
    assert an.indicators(pd.Series(up[:100], index=DAYS[:100])) is None          # moins d'un an : pas d'analyse


def test_an_analysis_follows_the_prompt_format_and_scale():
    close = market(**{"or": walk(11, 0.0015, 0.008)})
    a = an.analyse("or", close, NOW, {}, ["La Fed garde ses taux"])
    for key in ("tache", "marche", "horodatage", "mode", "statut", "regime", "direction", "horizon", "probabilite",
                "confiance", "niveaux", "ratio_gain_risque", "arguments", "contre_arguments", "scenario_alternatif",
                "scenario_rupture", "desaccords", "donnees_manquantes", "a_surveiller", "resume_humain"):
        assert key in a, key
    assert a["mode"] == "paper" and a["direction"] == "haussier" and 0.5 <= a["probabilite"] <= an.CAP
    lv = a["niveaux"]
    assert lv["invalidation"] < lv["declenchement"] < lv["objectifs"][0] < lv["objectifs"][1]
    assert a["ratio_gain_risque"] == pytest.approx(2.0, abs=0.01)
    assert len(a["contre_arguments"]) <= 3 and a["scenario_rupture"]
    assert any(m.startswith("positionnement des fonds (COT, CFTC)") for m in a["donnees_manquantes"])
    assert any(arg["origine"] == "D" for arg in a["arguments"])
    assert any("Fed" in arg["texte"] for arg in a["arguments"])                   # actualité qui le concerne


def test_decision_rules_of_the_prompt():
    o = lambda e, v, abst=False: an.Opinion(e, v, (), "", abst)                   # noqa: E731
    strong = [o("technique", 1.0), o("quant", 1.0), o("macro", 1.0), o("fondamental", 1.0)]
    w = {x.expert: 0.25 for x in strong}
    d = an.decide(strong, w, 1.0, [], "tendance_haussiere", False)
    assert d["probabilite"] == an.CAP and d["statut"] == "alerte" and d["confiance"] == "forte"
    two = [o("technique", 1.0), o("quant", 1.0)]
    d = an.decide(two, {"technique": 0.5, "quant": 0.5}, 1.0, [], "tendance_haussiere", False)
    assert d["probabilite"] == an.CAP_FEW                     # au-delà de 0,75 : trois familles au moins
    d = an.decide(strong, w, 1.0, ["dernier cours vieux de 9 jours"], "tendance_haussiere", False)
    assert d["statut"] == "surveillance"                      # donnée périmée : surveillance au plus
    split = [o("technique", 0.9), o("quant", 0.8), o("macro", -0.8)]
    d = an.decide(split, {x.expert: 1 / 3 for x in split}, 1.0, [], "range", False)
    assert d["dispute"] and d["confiance"] == "faible"
    d = an.decide([o("technique", 0.02)], {"technique": 1.0}, 1.0, [], "range", False)
    assert d["direction"] == "neutre" and d["statut"] == "rien"


def test_post_mortem_scores_episodes_experts_and_calibration():
    close = market(**{"or": walk(21, 0.0, 0.004)})
    s = close["or"]
    day = s.index[-30].date().isoformat()
    px = float(s.iloc[-30])
    ep = {"type": "episode", "id": "EP-1", "date": day, "marche": "or", "regime": "range", "prix": px,
          "signal": {"statut": "alerte", "direction": "haussier", "horizon": "", "probabilite": 0.7, "confiance": ""},
          "niveaux": {"declenchement": px, "invalidation": px * 0.5, "objectifs": [px * 1.0001, px * 2]},
          "avis_experts": {"technique": 0.8, "quant": -0.6, "macro": None}, "resultat": None}
    state = {"episodes": [ep]}
    done = an.post_mortem(state, close)
    r = ep["resultat"]
    assert done and r["issue"] in (0, 1) and r["brier"] == pytest.approx((0.7 - r["issue"]) ** 2)
    moved_up = float(s[s.index > pd.Timestamp(day, tz="UTC")].iloc[an.HORIZON - 1]) > px
    assert ("technique" in r["experts_justes"]) == moved_up and ("quant" in r["experts_faux"]) == moved_up
    cards = state["scorecards"]
    assert cards["signal:analyste|tous|tous"]["n"] == 1 and cards["expert:technique|or|range"]["n"] == 1
    assert an.post_mortem(state, close) == []                 # déjà noté


def test_expert_weights_follow_their_results():
    o = [an.Opinion("technique", 0.5, (), ""), an.Opinion("quant", -0.5, (), ""),
         an.Opinion("positionnement", 0.0, (), "", True)]
    assert an.weights({}, o, "or", "range") == {"technique": 0.5, "quant": 0.5}   # égaux avant 20 résultats
    state = {"scorecards": {"expert:technique|or|range": {"n": 30, "hits": 24}, "expert:quant|or|range": {"n": 30, "hits": 12}}}
    w = an.weights(state, o, "or", "range")
    assert w["technique"] > 0.8 and "positionnement" not in w                    # qui s'abstient ne vote pas


def test_calibration_factor_shrinks_an_overconfident_analyst():
    eps = [{"signal": {"direction": "haussier", "probabilite": 0.7}, "resultat": {"issue": i % 2}} for i in range(40)]
    assert an.calibration_factor({"episodes": eps}) == pytest.approx(0.2)          # annonce 70 %, vit 50 %
    assert an.calibration_factor({"episodes": eps[:10]}) == 1.0                    # trop peu d'épisodes


def test_relations_and_models_are_measured():
    gold = walk(31, 0.0005, 0.01)
    close = market(dxy=gold * 0.5, us10y=walk(32), wti=walk(33, 0, 0.01, 70), essence=walk(34, 0, 0.01, 2.2),
                   fioul=walk(35, 0, 0.01, 2.5))
    close["or"] = gold
    rel = {f"{r['de']}>{r['vers']}": r for r in an.relations(close, NOW)}
    assert rel["dxy>or"]["contredite"] and rel["dxy>or"]["force"] > 0.9          # « inverse » démenti par la mesure
    m = an.models(close)
    crack = (2 * close["essence"].iloc[-1] * 42 + close["fioul"].iloc[-1] * 42 - 3 * close["wti"].iloc[-1]) / 3
    assert m["crack_321"]["valeur"] == pytest.approx(crack) and "or_argent" in m
    macro = an.expert_macro("or", an.MARKETS["or"], close, ["dxy>or"])
    assert any("contredite" in a.text for a in macro.args)


def test_training_forecasts_are_scored_after_five_sessions():
    close = market()
    state = {}
    early = close.iloc[:-6]
    view = an.run(early, NOW, state)
    assert view["calibration"]["en_attente"] == len(an.CODES) and len(state["previsions"]) == len(an.CODES)
    p = state["previsions"][0]
    assert 0.1 <= p["probabilite"] <= 0.9 and 0 < p["taux_de_base"] < 1
    view = an.run(close, NOW, state)
    cal = view["calibration"]
    assert cal["notees"] == len(an.CODES) and cal["brier"] is not None and cal["courbe"]
    assert {d for d in cal["domaines"]} <= set(an.DOMAINS)


def test_daily_refresh_once_per_session_and_ai_off(tmp_path, monkeypatch):
    from trendguard import market_watch as mw
    for name in ["TG_ANALYSTE_IA", "TG_LLM_LOCAL_URL"] + [p.key_env for p in mw.PROVIDERS]:
        monkeypatch.delenv(name, raising=False)
    data = tmp_path / "multi"
    data.mkdir()
    close = market()
    for code in close.columns:
        close[[code]].rename(columns={code: "close"}).rename_axis("date").to_csv(data / f"{code}.csv")
    mem = Memory()
    v = an.refresh(mem, NOW, str(data), str(tmp_path / "cache"), min_alert=0.65)
    assert len(v["analyses"]) == len(an.CODES) and mem.get(an.KEY) is v
    assert v["ia"]["actif"] is False and "configurée" in v["ia"]["etat"]
    assert an.refresh(mem, NOW, str(data), str(tmp_path / "cache")) is v          # même séance : rien à refaire
    state = an.load_state(str(tmp_path / "cache"))
    assert len(state["episodes"]) == len(an.CODES) and state["previsions"]


def test_markets_named_in_a_question():
    assert an.named("que penses tu de l or") == ["or"]
    assert an.named("et le cafe et le sucre") == ["cafe", "sucre"]
    assert an.named("investir mon argent") == [] and an.named("mais pourquoi") == []
    assert an.named("le prix du mais") == ["mais"] and an.named("what about natural gas") == ["gaz"]


def test_report_and_command_line(tmp_path, capsys):
    close = market(cafe=walk(41, -0.0015, 0.009))
    a = an.analyse("cafe", close, NOW, {}, None)
    text = an.report(a)
    assert text.startswith("CAFÉ — ") and "EN UNE PHRASE" in text and "CE QUI ME FERAIT CHANGER D'AVIS" in text
    assert text.split("\n", 1)[0] == f"CAFÉ — {a['date_cours'][8:10]}/{a['date_cours'][5:7]}/{a['date_cours'][:4]}"
    a["a_surveiller"] = [{"quoi": "Inflation PCE", "quand": "2026-12-23T13:30"},
                         {"quoi": "Récolte", "quand": "en ce moment"}]
    assert "Inflation PCE (23/12/2026 à 13:30 UTC); Récolte (en ce moment)" in an.report(a)
    data = tmp_path / "multi"
    data.mkdir()
    for code in close.columns:
        close[[code]].rename(columns={code: "close"}).rename_axis("date").to_csv(data / f"{code}.csv")
    assert an.main(["cafe", "--data", str(data)]) == 0
    assert "CAFÉ" in capsys.readouterr().out


def test_news_are_matched_on_whole_words():
    heads = ["Bitcoin miners sell more", "Chili : grève dans une mine de cuivre", "Buy or sell bitcoin now"]
    copper = an.expert_geopolitique(an.MARKETS["cuivre"], heads)
    assert [a.text for a in copper.args] == ["actualité : Chili : grève dans une mine de cuivre"]
    gold = an.expert_geopolitique(an.MARKETS["or"], heads)
    assert not any(a.text.startswith("actualité") for a in gold.args)     # « or » anglais, « miners »
    assert an.expert_geopolitique(an.MARKETS["or"], None).abstains
