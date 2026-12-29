"""Vos comptes : Démo, Live et capital du bot (trendguard/comptes.py)."""
import dataclasses
import json
import os

import pytest
from dotenv import dotenv_values

import v29
from test_trendguard import make_bot, synthetic_market
from trendguard import (
    audit,
    autonomy,
    chantiers,
    compte_binance,
    comptes,
    config,
    reglages,
    systeme,
)

FULL_KEY = {"BINANCE_API_KEY": "cle-fictive", "BINANCE_API_SECRET": "secret-fictif"}
ARMED = {"ENABLE_LIVE_TRADING": "true", "LIVE_TRADING_CONFIRMATION": "I_UNDERSTAND_RISK"}
OPEN = {"open": True, "items": [("Essai Démo : durée", True, "61 jours")], "missing": []}
SHUT = {"open": False, "items": [("Portes 1 à 7", True, "franchies"), ("Essai Démo : durée", False, "5 jours sur 60")],
        "missing": ["Essai Démo : durée"]}
RIGHTS = {"trade": True, "withdraw": False, "extra": [], "ip": True, "age": 3}


def _real(**kw):
    return {"ok": True, "why": "", "refused": False, "testnet": False, "at": "2026-12-29T15:00:00+00:00", "total": 2_000.0,
            "free": 1_500.0, "assets": [], "more": 0, "unpriced": 0, "rights": RIGHTS, **kw}


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Un dossier du bot à part : son .env, sa base et son verrou."""
    for name in reglages.BY_NAME:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(v29, "FILES_DIR", str(tmp_path))
    monkeypatch.setattr(v29, "DOTENV_KEYS", frozenset())
    monkeypatch.setattr(config, "ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.setattr(os, "environ", dict(os.environ))          # ce que l'essai y écrit ne lui survit pas
    return tmp_path


def _paper(home, **kw):
    return config.GuardConfig(run_mode="paper", db_file=str(home / "trendguard_paper.db"),
                              lock_file=str(home / "trendguard_paper.lock"), log_file=str(home / "trendguard_paper.log"), **kw)


def _live(home, **kw):
    return dataclasses.replace(_paper(home), run_mode="live", enable_live_trading=True, live_confirmation="I_UNDERSTAND_RISK",
                               db_file=str(home / "trendguard_live.db"), lock_file=str(home / "trendguard_live.lock"), **kw)


# ---------- Ce que contient un compte ----------

def test_an_account_in_figures():
    rows = [{"asset": "btc", "qty": 0.01, "entry": 60_000.0, "cost": 600.6, "price": 66_000.0},
            {"asset": "eth", "qty": 1.0, "entry": 2_000.0, "cost": None}]                # sans cours : au prix d'achat
    a = comptes.account(rows, 7_399.4, 10_000.0)
    assert (a["invested"], a["value"], a["positions"]) == (2_660.0, 10_059.4, 2)
    assert a["cost"] == pytest.approx(2_600.6) and a["gain_pct"] == pytest.approx(0.594)
    empty = comptes.account([], 150.0, None)                                             # compte réel : pas de départ connu
    assert (empty["value"], empty["gain"], empty["gain_pct"]) == (150.0, None, None)


def test_the_part_of_the_bot_is_the_one_the_bot_uses(logger):
    """La page et le bot font le même calcul : somme confiée, plus ses gains
    et ses pertes, jamais plus que le compte."""
    close, _volume = synthetic_market()
    for cap, realized, price in ((1_000.0, 0.0, 1.0), (1_000.0, -300.0, 0.5), (5_000.0, 800.0, 1.4), (50_000.0, 0.0, 1.1),
                                 (0.0, 0.0, 1.2)):
        bot, _fb = make_bot("paper", close, logger, max_capital=cap)
        assert bot.boot()
        asset = sorted(close.columns)[0]
        entry = float(close[asset].iloc[-1])
        bot.state["paper"] = {"cash": 9_500.0, "holdings": {asset: {
            "qty": 500.0 / entry, "entry": entry, "stop": entry / 2, "high": entry, "risk_quote": 100.0, "cost": 500.0,
            "entry_date": "2026-12-01T00:00:00+00:00"}}}
        bot.state["realized_pnl_total"] = realized
        rows = [dict(r, price=entry * price) for r in comptes.demo_rows(bot.state)]
        acct = comptes.account(rows, 9_500.0, 10_000.0)
        part = comptes.bot_part(acct, cap, realized)
        equity, cash = bot._equity_and_cash({asset: entry * price})
        assert (part["value"], part["free"]) == (pytest.approx(equity), pytest.approx(cash)), cap
        assert part["value"] + part["outside"] == pytest.approx(acct["value"])


def test_the_account_and_the_part_of_the_bot_have_their_own_start(home, logger):
    close, _volume = synthetic_market()
    bot, _fb = make_bot("paper", close, logger, max_capital=2_500.0)
    assert bot.boot()
    assert (systeme.account_start(bot.state), bot.state["start_equity"]) == (10_000.0, 2_500.0)
    assert systeme.account_start({"start_equity": 150.0}) == 150.0 and systeme.account_start({}) == 0.0


def test_past_trials_are_kept_and_shown_last_first():
    state = {"paper_archive": [{"capital": 100.0, "started_at": "a", "ended_at": "b", "trades": [1, 2], "realized_pnl_total": 3.0},
                               {"capital": 150.0, "started_at": "c", "ended_at": "d", "trades": []}]}
    assert [(t["capital"], t["trades"], t["realized"]) for t in comptes.past_trials(state)] == [(150.0, 0, 0.0), (100.0, 2, 3.0)]


# ---------- Avant le Live ----------

def test_the_live_opens_only_when_everything_is_done():
    now = comptes.now_set({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"})
    assert now.armed and now.cap == 500.0 and not now.testnet
    done = comptes.steps(now, _real(), OPEN)
    assert [s["key"] for s in done] == ["cle", "droits", "capital", "porte", "verrous"] and comptes.ready(done)
    assert all(not s["todo"] and not s["copy"] for s in done)
    for env, real, gate, key in (
            ({**ARMED, "TG_MAX_CAPITAL": "500"}, None, OPEN, "cle"),                     # aucune clé
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, None, OPEN, "droits"),      # compte pas encore lu
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, {"ok": False, "why": "clé refusée"}, OPEN, "droits"),
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, _real(rights={**RIGHTS, "withdraw": True}), OPEN, "droits"),
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, _real(rights={**RIGHTS, "withdraw": None}), OPEN, "droits"),
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, _real(rights={**RIGHTS, "trade": False}), OPEN, "droits"),
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, _real(rights={**RIGHTS, "extra": ["marge"]}), OPEN, "droits"),
            ({**FULL_KEY, **ARMED}, _real(), OPEN, "capital"),                           # aucune somme confiée
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "20"}, _real(), OPEN, "capital"),   # sous le minimum utile
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500 USDT"}, _real(), OPEN, "capital"),
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "3000"}, _real(), OPEN, "capital"),  # plus que le compte
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, _real(free=20.0), OPEN, "capital"),
            ({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}, _real(), SHUT, "porte"),
            ({**FULL_KEY, "TG_MAX_CAPITAL": "500"}, _real(), OPEN, "verrous")):
        found = comptes.steps(comptes.now_set(env), real, gate)
        assert not comptes.ready(found) and key in [s["key"] for s in found if s["ok"] is not True], key
        assert all(s["detail"] for s in found)
    assert not comptes.ready([])


def test_a_key_that_was_shown_never_opens_the_live(monkeypatch):
    env = {**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}
    monkeypatch.setattr(config, "is_exposed", lambda v: v == FULL_KEY["BINANCE_API_KEY"])
    found = comptes.steps(comptes.now_set(env), _real(), OPEN)
    assert not comptes.ready(found) and "déjà été montrée" in found[0]["detail"] and "créez-en une autre" in found[0]["todo"]

    def lost(value):
        raise ValueError("liste abîmée")
    monkeypatch.setattr(config, "is_exposed", lost)                                      # jamais « rien à signaler »
    found = comptes.steps(comptes.now_set(env), _real(), OPEN)
    assert not comptes.ready(found) and "ne se lit pas" in found[0]["detail"]


def test_the_locks_are_read_with_their_own_words():
    for word, ok in (("true", True), ("on", True), ("oui", False), ("", False)):
        env = {"ENABLE_LIVE_TRADING": word, "LIVE_TRADING_CONFIRMATION": "I_UNDERSTAND_RISK"}
        assert comptes.now_set(env).armed is ok
    assert not comptes.now_set({"ENABLE_LIVE_TRADING": "true", "LIVE_TRADING_CONFIRMATION": "oui"}).armed


def test_the_real_gate_closes_the_live_on_an_unreadable_state(home, monkeypatch):
    (home / "trendguard_paper.db").write_bytes(b"abime" * 200)
    gate = comptes.gate_now(_paper(home))
    assert gate["open"] is False and gate["missing"]
    assert not comptes.ready(comptes.steps(comptes.now_set({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"}), _real(), gate))


def test_no_program_writes_the_locks_of_real_money(home):
    for name in config.BY_HAND:
        with pytest.raises(PermissionError):
            config.set_env_vars(str(home / ".env"), {"TG_PAPER_CAPITAL": "10000", name: ARMED[name]})
    assert not (home / ".env").exists() and set(config.BY_HAND) == set(ARMED)


# ---------- Vos réglages ----------

def test_the_demo_account_takes_the_sum_you_give(home):
    g = _paper(home, paper_capital=150.0)
    (home / ".env").write_text("TG_PAPER_CAPITAL=150\nTG_UNIVERSE=BTC,ETH\n", encoding="utf-8")
    told = comptes.set_demo(g, "10 000", {"start_equity": 150.0})
    assert "10 000 USDT" in told and "gardé" in told and "prochain démarrage" in told
    assert dotenv_values(home / ".env") == {"TG_PAPER_CAPITAL": "10000", "TG_UNIVERSE": "BTC,ETH"}
    assert os.environ["TG_PAPER_CAPITAL"] == "10000" and "TG_PAPER_CAPITAL" not in autonomy.child_env()
    for wrong in ("50", "abc", "2 000 000", "", "-5", "1,000"):
        with pytest.raises(ValueError):
            comptes.set_demo(g, wrong, {"start_equity": 150.0})
    assert dotenv_values(home / ".env")["TG_PAPER_CAPITAL"] == "10000"


def test_the_same_sum_restarts_only_when_you_ask(home):
    g = _paper(home, paper_capital=10_000.0)
    with pytest.raises(ValueError, match="Recommencer"):
        comptes.set_demo(g, "10000", {"start_equity": 10_000.0})
    mark = home / ("trendguard_paper" + config.NEW_TRIAL)
    assert not mark.exists()
    comptes.set_demo(g, "10000", {"start_equity": 10_000.0}, again=True)
    assert mark.exists()


def test_the_bot_starts_again_once_at_the_same_sum(home, logger):
    close, _volume = synthetic_market()
    bot, _fb = make_bot("paper", close, logger)
    bot.g = dataclasses.replace(bot.g, lock_file=str(home / "trendguard_paper.lock"))
    assert bot.boot()
    bot.state["trades"] = [{"asset": "btc", "pnl": 5.0}]
    sent = []
    bot.notifier = lambda msg, **kw: sent.append(msg)
    bot._capital_basis()
    assert not sent and "paper_archive" not in bot.state                                # rien de demandé
    mark = home / ("trendguard_paper" + config.NEW_TRIAL)
    mark.write_text("10000", encoding="utf-8")
    bot._capital_basis()
    assert not mark.exists() and bot.state["trades"] == [] and "recommencé" in sent[0]
    assert bot.state["paper_archive"][-1]["trades"][0]["asset"] == "btc"
    bot._capital_basis()
    assert len(sent) == 1 and len(bot.state["paper_archive"]) == 1


def test_a_new_trial_waits_for_the_bot_to_restart(home):
    g = _paper(home, max_capital=2_500.0)
    open_now = {"capital_basis": {"paper_capital": 10_000.0, "max_capital": 2_500.0}}
    assert not comptes.waiting(g, open_now) and not comptes.waiting(g, {})                 # {} : le bot n'a pas encore démarré
    for name, value in (("paper_capital", 5_000.0), ("max_capital", 0.0)):
        assert comptes.waiting(dataclasses.replace(g, **{name: value}), open_now), name
    comptes.set_demo(g, "10000", {"start_equity": 10_000.0}, again=True)                 # la même somme, recommencée
    assert comptes.waiting(g, open_now)


def test_the_bot_keeps_only_what_you_entrust(home):
    g = _paper(home)
    told = comptes.set_bot_capital(g, "paper", "2500")
    assert "2 500 USDT" in told and "nouvel essai" in told
    with pytest.raises(ValueError, match="déjà tout le compte"):
        comptes.set_bot_capital(g, "paper", "0")
    g = comptes.with_sums(g, {"TG_PAPER_MAX_CAPITAL": "2500"})
    assert g.max_capital == 2_500.0 and g.live_capital == 0.0
    with pytest.raises(ValueError, match="déjà de 2 500"):
        comptes.set_bot_capital(g, "paper", "2 500")
    assert "tout le compte" in comptes.set_bot_capital(g, "paper", "0")
    with pytest.raises(ValueError, match="entre"):
        comptes.set_bot_capital(g, "paper", "20 000")                                   # plus que le compte Démo
    assert "en service" in comptes.set_bot_capital(g, "live", "500")
    with pytest.raises(ValueError):
        comptes.set_bot_capital(g, "live", "0")                                         # en Live, jamais « tout le compte »
    assert dotenv_values(home / ".env") == {"TG_PAPER_MAX_CAPITAL": "0", "TG_MAX_CAPITAL": "500"}


def test_in_live_the_capital_of_the_bot_only_goes_down_from_here(home):
    g = _live(home, max_capital=500.0, live_capital=500.0)
    with pytest.raises(ValueError, match="que baisser"):
        comptes.set_bot_capital(g, "live", "800")
    assert "300 USDT" in comptes.set_bot_capital(g, "live", "300")
    assert dotenv_values(home / ".env") == {"TG_MAX_CAPITAL": "300"}


def test_a_demo_smaller_than_the_part_of_the_bot_gives_it_the_whole_account(home):
    g = _paper(home, max_capital=5_000.0)
    assert "tout le compte" in comptes.set_demo(g, "1000", {"start_equity": 10_000.0})
    assert dotenv_values(home / ".env") == {"TG_PAPER_CAPITAL": "1000", "TG_PAPER_MAX_CAPITAL": "0"}


def test_a_setting_given_at_launch_is_not_written_in_vain(home, monkeypatch):
    os.environ["TG_PAPER_CAPITAL"] = "500"                                              # Docker : .env ne le commande pas
    with pytest.raises(ValueError, match="au lancement"):
        comptes.set_demo(_paper(home, paper_capital=500.0), "10000", {"start_equity": 500.0})
    assert not (home / ".env").exists()


def test_each_account_has_its_own_setting(home, monkeypatch):
    os.environ.update({"TG_MAX_CAPITAL": "500", "TG_PAPER_MAX_CAPITAL": "2 000", **ARMED})
    demo, live = comptes.config_for("paper"), comptes.config_for("live")
    assert (demo.max_capital, demo.live_capital, live.max_capital, live.live_capital) == (2_000.0, 500.0, 500.0, 500.0)
    assert "RUN_MODE" not in os.environ and comptes.demo_cap(live) == 2_000.0


# ---------- Changer de compte ----------

def _switch(home, monkeypatch, start, to, held=(), **env):
    """Un changement de compte, sans programme ni attente : (réussi, phrases, panneau rouvert)."""
    os.environ.update({"RUN_MODE": start.run_mode, **env})
    running = {"n": 3 if held else 0}

    def holds(path):
        if path != start.lock_file:
            return False
        running["n"] -= 1
        return running["n"] > 0
    monkeypatch.setattr(autonomy, "lock_held", holds)
    said, opened = [], []
    ok = comptes.change(start, to, said.append, lambda: opened.append(True) or True, lambda s: None, iter(range(9)).__next__)
    return ok, " ".join(said), bool(opened)


def test_going_live_stops_the_bot_writes_the_mode_and_waits_for_you(home, monkeypatch):
    chosen = {"mode": "manual", "manual": ["eth"], "updated": "2026-12-29T00:00:00+00:00"}
    autonomy.write_json(str(home / "trendguard_paper.selection.json"), chosen)
    ok, said, opened = _switch(home, monkeypatch, _paper(home), "live", held=(1,), **ARMED, TG_MAX_CAPITAL="500")
    assert ok and opened and "Live en service" in said and "AUTO" in said
    assert dotenv_values(home / ".env") == {"RUN_MODE": "live"}                         # jamais les verrous
    assert autonomy.automation_off(_paper(home)) and autonomy.automation_off(_live(home))
    row = json.loads((home / "trendguard_paper.audit.jsonl").read_text(encoding="utf-8").splitlines()[-1])
    assert row["event_type"] == audit.EVENT_TYPES["compte.change"]
    assert audit.verify(audit.path_for(_paper(home)))["ok"]
    told = autonomy.read_json(comptes.note_path(_live(home)))
    assert (told["to"], told["ok"]) == ("live", True)
    assert autonomy.read_json(str(home / "trendguard_live.selection.json")) == chosen     # vos choix vous suivent


def test_choices_that_cannot_be_read_keep_the_account(home, monkeypatch):
    (home / "trendguard_paper.selection.json").write_text("{abime", encoding="utf-8")
    ok, said, opened = _switch(home, monkeypatch, _paper(home), "live", **ARMED)
    assert not ok and not opened and "refaites-les" in said and not (home / ".env").exists()


@pytest.mark.parametrize("env, why", [({}, "ENABLE_LIVE_TRADING"), ({"ENABLE_LIVE_TRADING": "true"}, "LIVE_TRADING_CONFIRMATION"),
                                      ({**ARMED, "TG_DB_FILE": "unique.db"}, "TG_DB_FILE")])
def test_the_locks_themselves_refuse_the_live(home, monkeypatch, env, why):
    start = dataclasses.replace(_paper(home), **({"db_file": str(home / "unique.db")} if "TG_DB_FILE" in env else {}))
    if "TG_DB_FILE" in env:
        env = {**env, "TG_DB_FILE": start.db_file}
    ok, said, opened = _switch(home, monkeypatch, start, "live", **env)
    assert not ok and not opened and why in said and "Rien n'a changé" in said
    assert not (home / ".env").exists() and autonomy.read_json(comptes.note_path(start))["ok"] is False


def test_a_bot_that_does_not_stop_keeps_its_account(home, monkeypatch):
    os.environ.update({"RUN_MODE": "paper", **ARMED})
    g = _paper(home)
    monkeypatch.setattr(autonomy, "lock_held", lambda path: path == g.lock_file)
    ticks = iter([0.0, 1.0, comptes.STOP_SEC + 1.0])
    said = []
    assert not comptes.change(g, "live", said.append, lambda: True, lambda s: None, ticks.__next__)
    assert not autonomy.automation_off(g) and not (home / ".env").exists() and "à temps" in " ".join(said)


def test_the_command_checks_everything_again(home, monkeypatch, capsys):
    """Le panneau lance `comptes live --phrase` : la commande ne le croit pas
    sur parole."""
    monkeypatch.setattr(chantiers, "summary", lambda g, s=None: {"live": OPEN})
    monkeypatch.setattr(comptes, "change", lambda g, to, *a, **k: print("changé :", to) or True)
    def run(*argv, read=lambda *a, **k: _real()):
        return comptes.main(list(argv), ask=lambda q: "passer en live", read=read), capsys.readouterr().out
    assert run("live", "--phrase", comptes.PHRASE)[0] == 1                               # rien n'est prêt
    os.environ.update({**FULL_KEY, **ARMED, "TG_MAX_CAPITAL": "500"})
    code, said = run("live", "--phrase", "oui")
    assert code == 1 and "Phrase" in said and "changé" not in said
    code, said = run("live", "--phrase", comptes.PHRASE, read=lambda *a, **k: _real(rights={**RIGHTS, "withdraw": True}))
    assert code == 1 and "jamais ne retire" in said
    assert run("live", "--phrase", comptes.PHRASE) == (0, "changé : live\n")
    assert run("live") == (0, "changé : live\n")                                        # tapée au clavier
    assert run("retour") == (0, "Le compte Démo est déjà en service.\n")
    code, said = run("etat")
    assert code == 0 and "Compte Démo" in said and "2 000 USDT, dont 1 500 USDT libres" in said and "secret" not in said
    code, said = run("demo", "5000")
    assert code == 0 and "5 000 USDT" in said and dotenv_values(home / ".env")["TG_PAPER_CAPITAL"] == "5000"
    assert run("capital", "abc")[0] == 2


def test_the_live_is_not_left_with_open_positions(home, monkeypatch, capsys):
    os.environ.update({"RUN_MODE": "live", **ARMED})
    assert comptes.main(["retour"]) == 2 and "au lancement" in capsys.readouterr().out   # Docker : .env ne le commande pas
    monkeypatch.setattr(v29, "DOTENV_KEYS", frozenset({"RUN_MODE"}))
    monkeypatch.setattr(comptes, "change", lambda g, to, *a, **k: print("changé :", to) or True)
    monkeypatch.setattr(comptes, "real_rows", lambda *a, **k: [{"asset": "btc"}])
    assert comptes.main(["retour"]) == 1 and "position" in capsys.readouterr().out
    monkeypatch.setattr(comptes, "real_rows", lambda *a, **k: [])
    assert comptes.main(["retour"]) == 0 and "changé : paper" in capsys.readouterr().out


def test_real_positions_are_read_in_the_base_of_the_bot(home, logger):
    db = str(home / "trendguard_live.db")
    assert comptes.real_rows(db, ("BTC",)) == []                                         # pas encore de base
    store = v29.Store(db, logger)
    ctx = v29.BotContext()
    p = ctx.position
    p.in_position, p.amount_held, p.buy_price, p.sl_price, p.soft_stop = True, 0.01, 60_000.0, 50_000.0, 55_000.0
    p.cost_basis, p.risk_quote_initial = 60_060.0, 50.0
    store.save_context(ctx, "live", key="ctx:BTC/USDT")
    store.close()
    row, = comptes.real_rows(db, ("BTC", "ETH"))
    assert (row["asset"], row["qty"], row["stop"], row["disaster"], row["risk"]) == ("btc", 0.01, 55_000.0, 50_000.0, 50.0)
    assert row["cost"] == pytest.approx(600.6)


# ---------- Le compte Binance ----------

def test_balances_are_counted_in_dollars():
    raw = {"balances": [{"asset": "USDT", "free": "100.5", "locked": "0"}, {"asset": "LDUSDT", "free": "50", "locked": "0"},
                        {"asset": "BTC", "free": "0.001", "locked": "0.001"}, {"asset": "LDBTC", "free": "0.001", "locked": "0"},
                        {"asset": "INCONNU", "free": "9", "locked": "0"}, {"asset": "ETH", "free": "0", "locked": "0"}]}
    b = compte_binance.balances(raw, {"BTC": 100_000.0})
    assert (b["total"], b["free"], b["unpriced"], b["more"]) == (pytest.approx(450.5), 100.5, 1, 0)
    assert [r["asset"] for r in b["assets"]] == ["BTC", "USDT", "LDBTC", "LDUSDT"]
    assert [r["placed"] for r in b["assets"]] == ["", "", "BTC", "USDT"]                  # placés chez Binance (Earn)
    assert compte_binance._placed("LDO", {"LDO": 1.2}) == "" == compte_binance._placed("LDXYZ", {})   # Lido ; inconnue


def test_reading_an_account_can_never_place_an_order():
    class Exchange:
        def __getattr__(self, name):
            return lambda *a, **k: "ordre passé"
    ex = Exchange()
    compte_binance.forbid_orders(ex)
    for name in compte_binance.ORDER_METHODS:
        with pytest.raises(RuntimeError, match="interdit"):
            getattr(ex, name)("BTC/USDT", "market", "buy", 1)
