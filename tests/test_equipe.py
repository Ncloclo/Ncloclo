"""L'équipe du trading auto (trendguard/equipe*.py) : une réunion par jour, en
argent fictif. Cours inventés, IA simulées : rien ne sort d'ici."""

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from trendguard import equipe as eq
from trendguard import equipe_avis as ea
from trendguard import equipe_notes as en
from trendguard import equipe_specialiste as es
from trendguard import labo_moteur as lm
from trendguard import manuel_moteur as mm
from trendguard import techniques as tq
from trendguard.bougies import Quote
from trendguard.equipe_choix import Choice
from trendguard.instruments import BINANCE, YAHOO, Instrument
from trendguard.manuel import Purse

DAY = 86_400
END = datetime(2026, 12, 29, tzinfo=timezone.utc)                                 # dernière clôture : le 29/12/2026
NOON = datetime(2026, 12, 30, 0, 30, tzinfo=timezone.utc).timestamp()


def coin(key, cost=0.001):
    code = key.split("/")[0]
    return Instrument(key, code, "crypto", BINANCE, code.upper(), mm.Costs(cost, 0.0), 5.0, 0.0, "binance", code.upper(), False, True)


def other(key, section="indices", lot=0.0, known=True, pegged=False):
    return Instrument(key, key, section, YAHOO, key.upper(), mm.Costs(0.0002, 0.0002), max(5.0, lot), lot, "fonds" if known else "", key.upper(), pegged, known)


def line(values, end=END, freq="D"):
    return pd.Series(np.asarray(values, float), index=pd.date_range(end=end, periods=len(values), freq=freq, tz="UTC" if end.tzinfo is None else None))


def rising(n=700, step=0.003, seed=0):
    rng = np.random.default_rng(seed)
    return line(100 * np.exp(np.cumsum(rng.normal(step, 0.01, n))))


def breaking(seed):
    """Une hausse qui finit sur un nouveau plus haut : un signal d'achat."""
    s = rising(seed=seed)
    s.iloc[-1] = s.max() * 1.01
    return s


def quiet(n=700, seed=0):
    rng = np.random.default_rng(seed)
    return line(100 + np.sin(np.arange(n) / 7) + rng.normal(0, 0.2, n))


class World:
    """Des marchés, leur horloge, et une équipe qui les regarde."""

    def __init__(self, tmp_path, choices, advisers=None, path=True):
        self.now = NOON
        self.history = {"btc/usdt": breaking(1), "eth/usdt": breaking(2), "ada/usdt": quiet(seed=3)}
        self.instruments = {k: coin(k) for k in self.history}
        self.open = True
        self.purse = Purse(str(tmp_path / "x.auto.json") if path else "", lambda: self.now)
        self.purse.hold()
        self.team = eq.Team(self.purse, str(tmp_path / "x.equipe.json") if path else "", lambda: self.instruments, self.closes,
                            lambda key: self.closes(key) * 0 + 1e8, self.quote, lambda: self.now, advisers, choices=choices)

    def closes(self, key):
        s = self.history[key]
        return s[s.index <= pd.Timestamp(datetime.fromtimestamp(self.now, timezone.utc).date() - timedelta(days=1), tz="UTC")]

    def quote(self, ins):
        price = float(self.closes(ins.key).iloc[-1])
        return Quote(price, self.now) if self.open or ins.source == BINANCE else Quote(price, self.now - 40_000, self.now + 3_600, self.now + 30_000)

    def add(self, key, values):
        """Des clôtures de plus, et autant de jours qui passent."""
        s = self.history[key]
        days = pd.date_range(s.index[-1] + pd.Timedelta(days=1), periods=len(values), freq="D")
        self.history[key] = pd.concat([s, pd.Series(np.asarray(values, float), index=days)])


CRYPTO = {"crypto": Choice("crypto", "retenue", "tortues55", mean_r=0.8, spread_r=2.0)}


@pytest.fixture
def world(tmp_path):
    w = World(tmp_path, CRYPTO)
    w.team.switch(True)
    w.team.choose(["crypto"])
    return w


# ---------- Quand elle se réunit ----------

def test_one_meeting_a_day_once_the_closes_have_arrived(world):
    team = world.team
    world.now = datetime(2026, 12, 30, 0, 5, tzinfo=timezone.utc).timestamp()
    assert not team.due()                                                          # trop tôt : le suivi du jour n'a rien lu
    world.now = NOON
    assert team.due() and not team.due()                                           # un seul essai par quart d'heure
    team.meet()
    world.now += 3_600
    assert not team.due() and team.met == "2026-12-30"
    team.switch(False)
    world.now += DAY
    assert not team.due()                                                          # en pause : rien ne se décide


def test_late_closes_are_waited_for_then_done_without(world):
    world.now = NOON + DAY                                                         # le 31 : la clôture du 30 n'est pas arrivée
    assert not world.team.due()
    world.now += 3 * 3_600
    assert world.team.due()
    row = world.team.meet()["sections"][0]
    assert row["trouble"] == "vieux" and row["ideas"] == 0                         # rien ne s'achète sur un cours d'avant-hier


# ---------- Ce qu'elle décide ----------

def test_the_specialist_buys_what_its_technique_says(world):
    m = world.team.meet()
    bought = {i["key"] for i in m["ideas"] if i["id"]}
    sec = es.read("crypto", world.instruments, world.closes, lambda k: world.closes(k) * 0 + 1e8)
    wanted = {o.code for i, o in enumerate(sec.own) if tq.BY_KEY["tortues55"].on(sec).buy[-es.MISSED:, i].any()}
    assert bought and bought <= wanted and "ada/usdt" not in bought
    for p in world.purse.book.positions:
        b = world.team.bets[p.id]
        assert p.stop < b.stop < p.entry and p.tag.startswith("Tortues")            # le stop catastrophe, sous celui de clôture
        assert b.planned == pytest.approx(100.0, rel=0.05) or p.cost == pytest.approx(2_500, rel=0.02)      # 1 %, ou 25 % de la poche
    assert m["sections"][0]["values"] == 3 and world.team.since == "2026-12-30"


def test_a_position_is_sold_when_its_close_falls_under_its_stop(world):
    world.team.meet()
    (key, bet), = [(b.key, b) for b in world.team.bets.values()][:1]
    last = float(world.history[key].iloc[-1])
    world.add(key, [last * 1.02, last * 1.04, last * 0.7])
    for other_key in set(world.history) - {key}:
        world.add(other_key, [float(world.history[other_key].iloc[-1])] * 3)
    raised = []
    for _ in range(3):
        world.now += DAY
        world.team.meet()
        raised.append(world.team.bets[bet.id].high if bet.id in world.team.bets else None)
    assert raised[1] == pytest.approx(last * 1.04)
    sold = [r for r in world.team.meetings[-1]["sold"] if r["key"] == key]
    assert sold and sold[0]["why"] in ("stop", "propre") and not [p for p in world.purse.book.positions if p.key == key]
    world.team.settle()
    done = [r for r in world.team.results if r["key"] == key]
    assert done and done[0]["r"] < -1 and bet.id not in world.team.bets


def test_days_missed_are_judged_one_by_one(world):
    """Le PC éteint cinq jours : le stop franchi le deuxième jour vend au retour."""
    world.team.meet()
    b = next(iter(world.team.bets.values()))
    last = float(world.history[b.key].iloc[-1])
    for key in world.history:
        world.add(key, [last * 0.8, last * 0.75, last * 0.76, last * 0.78, last * 0.8] if key == b.key else [float(world.history[key].iloc[-1])] * 5)
    world.now += 5 * DAY
    m = world.team.meet()
    assert [r["key"] for r in m["sold"]][0] == b.key


def test_a_closed_market_waits_for_its_opening(tmp_path):
    w = World(tmp_path, {"indices": Choice("indices", "retenue", "tortues55")})
    w.history = {f"i{k}": breaking(k) for k in range(4)}
    w.instruments = {k: other(k) for k in w.history}
    w.history["btc/usdt"] = rising(seed=9)
    w.open = False
    w.team.switch(True)
    w.team.choose(["indices"])
    ideas = [i for i in w.team.meet()["ideas"] if i["id"]]
    assert ideas and all(i["waits"] for i in ideas) and len(w.purse.book.orders) == len(ideas) and not w.purse.book.positions
    again = w.team.meet()                                                           # une seconde réunion ne double rien
    assert not [i for i in again["ideas"] if i["id"]]


def test_a_section_without_a_technique_stays_out(tmp_path):
    w = World(tmp_path, {"crypto": Choice("crypto", "ecart")})
    w.team.switch(True)
    m = w.team.meet()
    assert m["ideas"] == [] and {r["section"]: r["status"] for r in m["sections"]}["crypto"] == "ecart" and w.purse.book.positions == []


def test_only_what_one_could_really_hold_is_followed():
    known = {"sp500": other("sp500"), "gaz": other("gaz", "commodities"), "fx_try": other("fx_try", "forex"), "bois": other("bois", "commodities", known=False),
             "fx_hkd": other("fx_hkd", "forex", pegged=True), "or": other("or", "commodities")}
    assert [i.key for i in es.eligible("commodities", known)] == ["or"] and es.eligible("forex", known) == [] and len(es.eligible("indices", known)) == 1


# ---------- Le risque ----------

def test_the_risk_manager_refuses_what_does_not_fit(world):
    idea = es.Idea("crypto", "eth/usdt", 2.0, 100.0, 90.0, 10.0, 3.0, {})
    known = world.instruments
    world.team.judged["crypto"] = "2026-12-29"
    assert world.team._decide(idea, [], [], known, True)["refused"] == "gel"
    assert world.team._decide(idea._replace(qty=0.01), [], [], known, False)["refused"] == "minimum"
    known["eth/usdt"] = other("eth/usdt", "crypto", lot=1_000.0)
    assert world.team._decide(idea, [], [], known, False)["refused"] == "lot"
    known["eth/usdt"] = coin("eth/usdt")
    world.purse.book.cash = 3.0
    assert world.team._decide(idea, [], [], known, False)["refused"] == "especes"
    world.team.switch(False)
    assert world.team._decide(idea, [], [], known, False)["refused"] == "pause"


def test_a_proven_voice_halves_a_purchase_and_nothing_more(world):
    idea = es.Idea("crypto", "eth/usdt", 2.0, float(world.closes("eth/usdt").iloc[-1]), 90.0, 10.0, 3.0, {})
    world.team.judged["crypto"] = "2026-12-29"
    against = [ea.Opinion("local", "contre", "", 70)]
    full, unheard = (world.team._decide(idea, against, voices, world.instruments, False)["amount"] for voices in ([], ["claude"]))
    halved = world.team._decide(idea, against, ["local"], world.instruments, False)
    assert full == unheard and halved["amount"] == pytest.approx(full / 2) and halved["halved"] == ["local"]


def test_a_bad_day_freezes_purchases(world):
    world.purse.book.curve = [(NOON - 2 * DAY, 10_000.0), (NOON - DAY - 60, 10_000.0)]
    assert world.team._frozen(9_100.0) and not world.team._frozen(9_500.0)


# ---------- Les conseillers ----------

def test_the_critic_only_speaks_from_prices():
    calm = es.Idea("indices", "sp500", 1.0, 100.0, 95.0, 5.0, 1.0, {"calm": 1.0, "d21": 2.0, "d252": 12.0})
    assert ea.objections(calm) == ea.Opinion("contradicteur", "pour", "")
    wild = calm._replace(facts={"calm": 8.0, "d21": 80.0, "d252": -30.0})
    said = ea.objections(wild, "or")
    assert said.view == "contre" and said.why.split() == ["precipite", "annee", "agite", "jumeau:or"]


def test_an_ai_only_receives_public_facts_and_its_reason_is_checked():
    idea = es.Idea("indices", "sp500", 7.123, 7_000.0, 6_800.0, 210.0, 70.0, {"d1": 0.4, "d21": 3.25, "d252": 18.0, "high": -0.2, "mean200": 9.0, "calm": 0.8})
    facts = ea.facts_text(idea, "S&P 500", "indices", "Tortues (cassure)", "2026-12-29", ["La Fed baisse ses taux"])
    assert "29/12/2026" in facts and "+3,2 %" in facts and "La Fed baisse ses taux" in facts and "7,123" not in facts and "USDT" not in facts
    good = ea.understood("local", {"avis": "Contre", "confiance": "72", "raison": "Le cours est déjà 9,0 % au-dessus de sa moyenne."}, facts)
    assert good == ea.Opinion("local", "contre", "Le cours est déjà 9,0 % au-dessus de sa moyenne.", 72)
    assert ea.understood("local", {"avis": "pour", "raison": "Il va prendre 25 %."}, facts) == ea.Opinion("local", "pour", "", 50)
    assert ea.understood("local", {"avis": "sans_avis", "confiance": 80}, facts).sure == 0
    for bad in (None, {}, {"avis": "acheter vite"}):
        assert ea.understood("local", bad, facts) is None
    asked = []
    got = ea.ask_local(facts, {}, lambda env, pid, system, text, limit: asked.append((pid, text)) or {"avis": "pour", "confiance": 60, "raison": ""})
    assert got.view == "pour" and asked == [("equipe.avis", facts)]


def test_online_ais_are_asked_only_with_a_key_a_price_and_a_budget(tmp_path):
    env = {"TG_LLM_DB": str(tmp_path / "m.db")}
    assert ea.ask_online("FAITS", env) == []
    env.update(MISTRAL_API_KEY="k" * 20, TG_ATELIER_PARTAGE="non")
    assert ea.ask_online("FAITS", env, chat=lambda *a, **k: pytest.fail("rien ne doit partir")) == []


def test_every_ai_opinion_is_heard_and_kept(tmp_path):
    heard = []

    def advisers(facts):
        heard.append(facts)
        return [ea.Opinion("local", "contre", "", 60)]
    w = World(tmp_path, CRYPTO, advisers)
    w.team.switch(True)
    w.team.choose(["crypto"])
    m = w.team.meet()
    assert len(heard) == len(m["ideas"]) and {c.by for c in w.team.notes.calls} == {"contradicteur", "local"}
    assert all(i["id"] for i in m["ideas"])                                        # sans preuve, sa voix ne change rien


# ---------- L'auditeur ----------

def calls(by, n, hit, view="contre", start=0):
    """`n` avis, dont `hit` tombent juste."""
    return [en.Call(f"2025-{1 + k // 28:02d}-{1 + k % 28:02d}", "crypto", f"{by}{start + k}", 100.0, by, view, 60, -5.0 if (k < hit) == (view == "contre") else 5.0)
            for k in range(n)]


def test_a_voice_is_earned_and_can_be_lost():
    book = en.Notebook()
    book.calls = calls("fort", 40, 34) + calls("moyen", 40, 21) + calls("neuf", 10, 10)
    board = {r["by"]: r for r in book.board()}
    assert book.voices() == ["fort"] and board["neuf"]["voice"] is False and board["moyen"]["against_right"] == pytest.approx(21 / 40)
    book.calls += calls("fort", 60, 10, start=100)
    assert book.voices() == []


def test_an_opinion_is_graded_twenty_sessions_later():
    s = line(np.arange(100.0, 160.0))
    day = str(s.index[30].date())
    book = en.Notebook()
    book.add(day, "crypto", "x", 130.0, [ea.Opinion("local", "pour", "", 55)])
    book.add(day, "crypto", "x", 130.0, [ea.Opinion("local", "contre", "", 55)])       # une seconde fois le même soir : ignoré
    assert book.grade(lambda k: s.iloc[:45]) == 0 and len(book.calls) == 1
    assert book.grade(lambda k: s) == 1 and book.calls[0].result == pytest.approx((150 / 130 - 1) * 100) and book.calls[0].right
    assert en.Notebook(book.plain()).calls == book.calls


def test_a_technique_that_disappoints_is_watched_then_stopped():
    ch = Choice("crypto", "retenue", "tortues55", mean_r=0.8, spread_r=1.5)
    assert en.health(ch, [-1.0] * 19) == "" and en.health(ch, [0.8] * 30) == ""
    assert en.health(ch, [0.3, 0.1] * 20) == "surveillee" and en.health(ch, [-1.0, -0.9] * 15) == "suspendue"


# ---------- La mémoire ----------

def test_the_team_remembers_after_a_restart(world, tmp_path):
    world.team.meet()
    again = eq.Team(world.purse, world.team.path, lambda: world.instruments, world.closes, world.closes, world.quote, lambda: world.now, choices=CRYPTO)
    assert again.on and again.sections == ["crypto"] and again.met == "2026-12-30" and again.bets == world.team.bets
    assert again.judged == world.team.judged and len(again.meetings) == 1 and again.notes.calls == world.team.notes.calls


def test_starting_over_keeps_what_was_learnt(world):
    world.team.meet()
    world.team.restart(5_000.0)
    assert world.purse.book.capital == 5_000.0 and world.team.bets == {} and world.team.meetings == [] and world.team.on
    assert world.team.notes.calls and world.team.due()


def test_a_setting_never_changes_during_a_meeting(world, monkeypatch):
    monkeypatch.setattr(eq, "WAIT", 0.05)
    world.team._meeting.acquire()
    with pytest.raises(ValueError, match="en réunion"):
        world.team.choose(["crypto"])
    world.team._meeting.release()
    with pytest.raises(ValueError, match="au moins une section"):
        world.team.choose([])


def test_the_rivals_are_the_technique_alone_and_the_rule_of_the_bot(world):
    world.team.meet()
    for key in world.history:
        world.add(key, float(world.history[key].iloc[-1]) * (1 + np.arange(1, 31) * 0.01))
    world.now += 30 * DAY
    world.team.meet()
    first, last = world.team.rivals[0], world.team.rivals[-1]
    assert first == {"day": "2026-12-30", "alone": 1.0, "rule": 1.0} and last["day"] == "2027-01-29" and last["alone"] > 1.0


def test_the_specialist_decides_like_the_bench():
    """Rejouée jour après jour par l'équipe, une section prend les mêmes
    positions que le banc d'un seul trait."""
    history = {f"v{k}": rising(520, 0.002 * (1 if k % 2 else -0.5), seed=20 + k) for k in range(5)}
    known = {k: other(k) for k in history}
    ch = Choice("indices", "retenue", "tortues20")
    whole = es.read("indices", known, lambda k: history[k], lambda k: history[k])
    start = str(whole.days[400].date())
    sig = tq.BY_KEY["tortues20"].on(whole)
    till = lm.Till(whole, tq.BY_KEY["tortues20"].leave, sig.sell, lm.PURSE, whole.cost, 0)
    bets, tenures, judged, count = {}, {}, str(whole.days[399].date()), 0
    for t in range(400, 520):
        day = whole.days[t]
        till.morning(t)
        till.evening(t)
        till.order(t, np.flatnonzero(sig.buy[t] & whole.ready[t]), np.nan_to_num(whole.mom[t], nan=-1e18), 10_000.0)
        sec = es.read("indices", known, lambda k, d=day: history[k].loc[:d], lambda k: history[k])
        for ident, b in bets.items():                                             # l'ouverture du jour : les ordres d'hier sont exécutés
            if ident not in tenures:
                i = [o.code for o in sec.own].index(b.key)
                price = sec.open[t, i] * (1 + sec.cost[i])
                tenures[ident] = es.Tenure(b.planned / b.unit, b.planned / b.unit * price, price, day.timestamp())
        j = es.judge(sec, ch, list(bets.values()), tenures, 10_000.0, day.to_pydatetime(), judged)
        for ident in j.sells:
            bets.pop(ident)
            tenures.pop(ident)
        for idea in j.ideas:
            count += 1
            bets[count] = es.Bet(count, "indices", idea.key, "tortues20", "propre", j.day, idea.stop, idea.unit, planned=idea.qty * idea.unit, judged=j.day)
        judged = j.day
        waiting = {whole.own[i].code for i in till.buys} | {whole.own[i].code for i in till.held if i not in till.sells}
        assert {b.key for b in bets.values()} == waiting, (day, start)
    assert count >= 8
