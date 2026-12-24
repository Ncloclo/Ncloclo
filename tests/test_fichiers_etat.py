"""Fichiers d'état du bot (autonomy.read_strict, read_to_rewrite, write_json) :
un fichier que Windows refuse de lire un instant n'est jamais pris pour un
fichier vide, donc jamais effacé par l'écriture suivante ; le choix des
cryptos, les réglages approuvés et le mode sûr échouent du bon côté ; un achat
est enregistré aussitôt, et refusé quand la base ne s'écrit plus."""

import dataclasses
import json
import logging
import os
import pathlib
import socket
import threading
import time
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pandas as pd
import pytest
from test_autonomy import Clock, Proc
from test_maintenance import Power

import conftest
import trendguard_bot as tg
import v29
from panel import conseiller, editeur
from panel import server as ps
from test_trendguard import SIM_FROM, make_bot, run_days, synthetic_market
from trendguard import (
    alerts,
    analyste,
    assimilation,
    autonomy,
    controle,
    documents,
    monde,
    porte,
    registre,
    sre,
)
from trendguard import evolution as ev
from trendguard import maintenance as mt
from trendguard.systeme import Deps

NOW = datetime(2026, 12, 23, 6, 0, tzinfo=timezone.utc)


@pytest.fixture
def logger():
    lg = logging.getLogger("test.fichiers")
    lg.setLevel(logging.INFO)
    return lg


@pytest.fixture
def refuse(monkeypatch):
    """refuse(chemin, fois) : Windows refuse de lire ce fichier (il est tenu
    par un autre programme), autant de fois. Les attentes sont supprimées."""
    real, held = open, {}
    monkeypatch.setattr(autonomy, "time", SimpleNamespace(sleep=lambda s: None, time=autonomy.time.time))

    def locked(path, mode="r", *a, **k):
        name = os.path.normpath(str(path))
        if "r" in mode and held.get(name, 0) > 0:
            held[name] -= 1
            raise PermissionError(13, "utilisé par un autre processus")
        return real(path, mode, *a, **k)
    monkeypatch.setattr("builtins.open", locked)
    return lambda path, times=10**6: held.__setitem__(os.path.normpath(str(path)), times)


def test_a_state_file_is_read_again_then_refused_never_taken_for_empty(tmp_path, refuse):
    path = str(tmp_path / "tg.essai.json")
    assert autonomy.read_strict(path) == {}                              # absent : rien n'a jamais été écrit
    autonomy.write_json(path, {"niveau": 3})
    refuse(path, 4)
    assert autonomy.read_strict(path) == {"niveau": 3}                   # un instant occupé : redemandé
    refuse(path)
    with pytest.raises(PermissionError):
        autonomy.read_strict(path)
    with pytest.raises(PermissionError):
        autonomy.read_to_rewrite(path)
    assert autonomy.read_json(path) == {}                                # pour afficher seulement
    refuse(path, 0)
    for damaged in ('{"niveau": 3', "[1, 2]"):
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(damaged)
        with pytest.raises(ValueError):
            autonomy.read_strict(path)
    assert autonomy.read_to_rewrite(path) == {}
    assert open(path + ".abime", encoding="utf-8").read() == "[1, 2]" and not os.path.exists(path)


def test_two_writers_never_mix_and_a_failed_write_changes_nothing(tmp_path):
    """Deux clics dans le panneau, ou le bot et une commande : le fichier est
    celui de l'un ou de l'autre, entier, et rien ne traîne."""
    path = str(tmp_path / "tg.essai.json")
    whole = {n: {"qui": n, "lignes": [n] * 4000} for n in range(4)}
    seen, stop = [], threading.Event()

    def read():
        while not stop.is_set():
            if os.path.exists(path):
                seen.append(autonomy.read_strict(path))
    reader = threading.Thread(target=read)
    reader.start()
    writers = [threading.Thread(target=lambda n=n: [autonomy.write_json(path, whole[n], attempts=200) for _ in range(8)])
               for n in whole]
    for t in writers:
        t.start()
    for t in writers:
        t.join()
    stop.set()
    reader.join()
    assert seen and all(d == whole[d["qui"]] for d in seen)
    before = autonomy.read_strict(path)
    with pytest.raises(TypeError):
        autonomy.write_json(path, {"impossible": object()})
    assert autonomy.read_strict(path) == before and os.listdir(tmp_path) == ["tg.essai.json"]


# ---------- Les fichiers que le bot relit puis réécrit ----------

def _pause(g, tmp_path):
    p = alerts.Pause(str(tmp_path / "etat.json"))
    return p.path, {"email": {"refusals": 3, "last_try": 1.0}}, lambda: p.note("email", None)


def _registre(g, tmp_path):
    path = registre.registry_path(g)
    return path, {"next": 9, "entries": [{"id": "E0008"}]}, lambda: registre.record(path, {"kind": "essai", "code": "x"}, NOW)


def _sre(g, tmp_path):
    return sre.history_path(g), {"rows": [{"day": "2026-12-22"}]}, lambda: sre.remember(g, {"db_mb": 1.0}, NOW)


def _controle(g, tmp_path):
    return controle.incidents_path(g), {"items": {"INC-1": {"detected_at": "2026-12-01"}}}, lambda: controle.record(g, [], NOW)


def _monde(g, tmp_path):
    snap = {"facts": [{"domain": "marche", "name": "régime", "value": "haussier"}], "fingerprint": "b"}
    return monde.history_path(g), {"snapshots": [dict(snap, fingerprint="a")]}, lambda: monde.remember(g, snap)


def _analyste(g, tmp_path):
    cache = str(tmp_path)
    return os.path.join(cache, analyste.MEMORY_FILE), {"analyses": [1]}, lambda: analyste.save_state(analyste.load_state(cache), cache)


def _learner(tmp_path):
    env = {"TG_LLM_DB": str(tmp_path / "llm.db")}
    return assimilation.Learner(documents.Library(str(tmp_path / "lib")), env, pause=0)


def _assimilation(g, tmp_path):
    lr = _learner(tmp_path)

    def change():
        with lr.session():
            pass
    return lr.path(), {"docs": {"a": {"understood_at": 1.0}}, "quiz": {}, "days": {}, "log": []}, change


def _conseiller(g, tmp_path):
    adv = conseiller.Advisor(_learner(tmp_path))
    return adv.path(), {"answers": [], "questions": {}, "proposals": {"p1": {"id": "p1", "kind": "x", "title": "t"}}}, \
        lambda: adv.dismiss("p1")


def _editeur(g, tmp_path):
    ed = editeur.Editor(tmp_path, journal=str(tmp_path / "journal"))
    return str(tmp_path / "journal" / "journal.json"), {"items": [{"id": "m1"}]}, lambda: ed._log(ed._entries())


def _evolution(g, tmp_path):
    return ev.state_path(g), {"level": 3, "xp": 1, "params": {"trail_atr": 6.0}}, \
        lambda: ev.run_daily(g.params, ev.state_path(g), date(2026, 12, 23), judge_factory=None, storm=True)


def _retour(g, tmp_path):
    return ev.state_path(g), {"level": 3, "params": {"trail_atr": 6.0}}, lambda: ev.reset(ev.state_path(g), date(2026, 12, 23))


@pytest.mark.parametrize("case", [_pause, _registre, _sre, _controle, _monde, _analyste, _assimilation, _conseiller,
                                  _editeur, _evolution, _retour], ids=lambda f: f.__name__.strip("_"))
def test_what_the_bot_rewrites_survives_a_refused_read(tmp_path, refuse, case):
    """Lecture refusée : rien n'est réécrit, tout est encore là ensuite."""
    g = tg.GuardConfig(lock_file=str(tmp_path / "tg.lock"), evolution=True)
    path, content, change = case(g, tmp_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    autonomy.write_json(path, content)
    refuse(path)
    try:
        change()
    except OSError:
        pass                                                             # l'erreur se voit : c'est voulu
    refuse(path, 0)
    assert autonomy.read_strict(path) == content
    change()                                                             # et l'écriture se fait dès que possible
    if case is _pause:
        assert not os.path.exists(path)                                  # l'essai réussi lève la pause
    else:
        assert autonomy.read_strict(path)


# ---------- Échouer du bon côté ----------

def test_an_unreadable_choice_of_cryptos_never_opens_the_others(tmp_path, logger, refuse, caplog):
    close, volume = synthetic_market()
    bot, fb = make_bot("paper", close, logger)
    bot.g = dataclasses.replace(bot.g, lock_file=str(tmp_path / "tg.lock"))
    assert bot.boot()
    path = autonomy.sidecar(bot.g.lock_file, ".selection.json")
    tg.write_selection(bot.g, "manual", ["btc"])
    refuse(path)
    with caplog.at_level(logging.WARNING, logger=logger.name):
        assert bot.active_now() == set() == bot.active_now()             # jamais lu : rien n'est achetable
    assert sum("choix des cryptos illisible" in r.message for r in caplog.records) == 1
    refuse(path, 0)
    run_days(bot, fb, close, volume, SIM_FROM, SIM_FROM + 1)
    assert bot.state["selection"]["active"] == ["btc"]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('{"mode": "man')                                        # abîmé : le dernier choix appliqué
    assert bot.active_now() == {"btc"}
    req = tg.read_selection(bot.g, {"mode": "auto", "active": list(close.columns), "manual": ["eth"]})
    assert req["unreadable"] and req["mode"] == "auto" and req["manual"] == ["eth"]
    assert tg.write_selection(bot.g, "manual", ["eth"])["unreadable"] is False and bot.active_now() == {"eth"}


def test_the_panel_says_when_the_choice_is_unreadable(tmp_path, refuse):
    cfg = tg.GuardConfig(db_file=str(tmp_path / "tg.db"), log_file=os.devnull, lock_file=str(tmp_path / "tg.lock"))
    app = ps.build_app(cfg)
    tg.write_selection(cfg, "manual", ["eth"])
    assert app.selection_view({})["active"] == ["eth"]
    refuse(autonomy.sidecar(cfg.lock_file, ".selection.json"))
    view = app.selection_view({"selection": {"mode": "manual", "active": ["eth"]}})
    assert view["unreadable"] and view["mode"] == "manual" and view["active"] == ["eth"]
    assert app.selection_view({})["active"] == []


def test_the_bot_keeps_its_settings_when_the_approved_ones_are_unreadable(tmp_path, logger, refuse, caplog):
    g = tg.GuardConfig(run_mode="paper", universe=("BTC",), db_file=":memory:", log_file=os.devnull,
                       lock_file=str(tmp_path / "tg.lock"), auto_diagnose_days=0, evolution=True)
    autonomy.write_json(ev.state_path(g), {"params": {"trail_atr": 6.0}, "risk": {"step": 1.5}})
    bot = tg.TrendGuardBot(g, logger, None, v29.Store(":memory:", logger), lambda *a, **k: True)
    bot._apply_evolution()
    assert bot.p.trail_atr == 6.0 and bot.risk_step == 1.5
    refuse(ev.state_path(g))
    with caplog.at_level(logging.WARNING, logger=logger.name):
        bot._apply_evolution()
    assert bot.p.trail_atr == 6.0 and bot.risk_step == 1.5 and "réglages choisis illisibles" in caplog.text
    refuse(ev.state_path(g), 0)
    with open(ev.state_path(g), "w", encoding="utf-8") as fh:
        fh.write('{"params": ')
    bot._apply_evolution()
    assert bot.p.trail_atr == 6.0 and os.path.exists(ev.state_path(g))   # mis de côté par la routine, pas par le bot


def test_an_unreadable_safe_mode_blocks_and_a_busy_one_is_read_again(tmp_path, refuse):
    g = tg.GuardConfig(lock_file=str(tmp_path / "tg.lock"))
    porte.set_safe_mode(g, False, NOW)
    refuse(porte.safe_mode_path(g), 3)
    assert porte.safe_mode(g).active is False                            # occupé un instant : redemandé
    refuse(porte.safe_mode_path(g))
    st = porte.safe_mode(g)
    assert st.active and "illisible" in st.reason


def test_original_power_settings_are_noted_before_any_change(tmp_path, refuse):
    g = tg.GuardConfig(db_file=":memory:", log_file=os.devnull, lock_file=str(tmp_path / "tg.lock"))
    path = autonomy.sidecar(g.lock_file, ".restauration.json")
    autonomy.write_json(path, {"power": {"STANDBYIDLE": 1800}})
    pw = Power(STANDBYIDLE=900, HIBERNATEIDLE=10800, LIDACTION=1)
    refuse(path)
    c = mt.fix_power(g, Deps(run=pw, platform="win32"))
    assert c["ok"] is False and pw.v == {"STANDBYIDLE": 900, "HIBERNATEIDLE": 10800, "LIDACTION": 1}
    text = mt.restore_power(g, Deps(run=pw, platform="win32"))
    assert "illisibles" in text and os.path.exists(path)                 # gardé : il n'a pas servi
    refuse(path, 0)
    mt.resume_fixes(g)
    assert mt.fix_power(g, Deps(run=pw, platform="win32"))["ok"] is True
    assert autonomy.read_strict(path)["power"] == {"STANDBYIDLE": 1800, "HIBERNATEIDLE": 10800, "LIDACTION": 1}


def test_a_refused_start_is_retried_like_a_crash(tmp_path, logger):
    """Fichier de sortie tenu par un autre programme, mémoire pleine : le
    superviseur attend et recommence, il ne s'arrête pas en silence."""
    g = tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                       lock_file=str(tmp_path / "tg.lock"))
    clock, notes, tries = Clock(), [], []

    def popen(cmd, **kw):
        tries.append(clock())
        if len(tries) < 3:
            raise OSError(1455, "fichier de pagination insuffisant")
        return Proc(clock, 60, 0)
    sup = autonomy.Supervisor(g, logger, lambda msg, **k: notes.append(msg), popen=popen, python="python", clock=clock,
                              sleep=clock.sleep, bot_running=lambda: False)
    assert sup.run() == 0 and len(tries) == 3 and sup.restarts == 2
    assert "lancement refusé par le système : OSError" in notes[0] and "10 s" in notes[0] and "30 s" in notes[1]


# ---------- Achats et ventes enregistrés ----------

def test_every_trade_is_saved_at_once_and_none_without_a_database(tmp_path, logger):
    close, volume = synthetic_market()
    bot, fb = make_bot("paper", close, logger)
    assert bot.boot()
    saved = lambda: bot.store.get_kv(bot.STATE_KEY)                       # noqa: E731
    buy, sell, seen = bot._execute_entry, bot._paper_exit, []

    def entry(plan, *a, **k):
        done = buy(plan, *a, **k)
        if done is not None:
            assert plan["asset"] in saved()["paper"]["holdings"] and saved()["porte"]["keys"]
            seen.append("achat")
        return done

    def leave(a, *x, **k):
        sell(a, *x, **k)
        assert a not in saved()["paper"]["holdings"] and saved()["trades"][-1]["asset"] == a
        seen.append("vente")
    bot._execute_entry, bot._paper_exit = entry, leave
    for k in range(SIM_FROM, SIM_FROM + 150):
        run_days(bot, fb, close, volume, k, k + 1)
        if {"achat", "vente"} <= set(seen):
            break
    assert {"achat", "vente"} <= set(seen)
    day = close.index.get_loc(pd.Timestamp(bot.state["buys"][0]["date"][:10], tz="UTC")) - 1

    other, fb2 = make_bot("paper", close, logger)
    assert other.boot()
    other.store.healthy = False                                          # disque plein, base tenue ailleurs…
    other.store.set_kv = lambda key, value: False
    run_days(other, fb2, close, volume, day, day + 1)
    assert not other.state.get("buys") and any("base du bot" in r for r in other.state["porte"]["reasons"])
    assert not other.state["politique"]["mismatch"]                      # le registre des politiques dit pareil


def test_the_database_is_trusted_again_once_it_writes(logger):
    store = v29.Store(":memory:", logger)
    good = store.conn
    store.conn = SimpleNamespace(execute=lambda *a: (_ for _ in ()).throw(OSError("disque plein")))
    assert store.set_kv("k", {"a": 1}) is False and store.healthy is False
    store.conn = good
    assert store.set_kv("k", {"a": 1}) is True and store.healthy is True


def test_leftovers_of_a_cut_write_are_swept_and_nothing_else(tmp_path):
    """Une coupure de courant au milieu d'une écriture laisse son fichier
    provisoire : le ménage de la nuit le retire, et seulement lui."""
    old, data = time.time() - 2 * 86400, tmp_path / "data_atelier" / "texte"
    data.mkdir(parents=True)
    (tmp_path / "autre").mkdir()
    gone = [tmp_path / "tg.sante.json.4242-17.tmp", data / "index.json.4242-9.tmp"]
    kept = [tmp_path / "tg.sante.json", tmp_path / "essai.tmp", tmp_path / "autre" / "x.json.1-2.tmp",
            data / "index.json", tmp_path / "tg.json.77-3.tmp"]
    for p in gone + kept:
        p.write_text("{}", encoding="utf-8")
        if p.name != "tg.json.77-3.tmp":                                   # celui-ci s'écrit en ce moment
            os.utime(p, (old, old))
    g = tg.GuardConfig(db_file=":memory:", log_file=os.devnull, lock_file=str(tmp_path / "tg.lock"))
    [c] = mt.run_all(g, Deps(), str(tmp_path))
    assert c["ok"] is True and c["action"] == "2 fichiers provisoires retirés"
    assert not any(p.exists() for p in gone) and all(p.exists() for p in kept)
    assert mt.run_all(g, Deps(), str(tmp_path)) == []                       # rien à dire la nuit suivante


def test_the_log_of_a_tool_does_not_grow_forever(tmp_path, monkeypatch):
    g = tg.GuardConfig(db_file=":memory:", log_file=os.devnull, lock_file=str(tmp_path / "tg.lock"))
    log, started = tmp_path / "tg.essai.log", []
    monkeypatch.setattr(autonomy.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    log.write_text("x" * 100, encoding="utf-8")
    assert autonomy.launch_tool(g, ["essai"], ".essai.log") and log.stat().st_size == 100
    monkeypatch.setattr(autonomy, "TOOL_LOG_MAX", 50)
    assert autonomy.launch_tool(g, ["essai"], ".essai.log") and len(started) == 2
    assert log.read_text(encoding="utf-8") == "" and (tmp_path / "tg.essai.log.1").stat().st_size == 100


def test_state_files_are_json_objects_the_owner_can_read(tmp_path):
    path = str(tmp_path / "tg.essai.json")
    autonomy.write_json(path, {"texte": "réglage à l'essai"})
    assert "réglage à l'essai" in open(path, encoding="utf-8").read() and json.load(open(path, encoding="utf-8"))


def test_no_test_touches_the_files_of_the_bot():
    """Le verrou de conftest.py reconnaît un fichier du bot sous toutes ses
    écritures, et lui seul."""
    root = v29.APP_DIR
    for name in (".env", "trendguard_paper.db", "trendguard.cles_exposees.json", os.path.join("data_multi", "or.csv")):
        assert conftest.bot_file(os.path.join(root, name)) == name
        assert conftest.bot_file(pathlib.Path(root, name).as_uri() + "?mode=ro") == name
    for name in ("trendguard_bot.py", ".env.example", os.path.join("trendguard", "bot.py")):
        assert conftest.bot_file(os.path.join(root, name)) == ""
    assert not any(map(conftest.bot_file, (":memory:", 3, os.path.join(v29.FILES_DIR, "trendguard_paper.db"))))
    with pytest.raises(RuntimeError, match="fichier du bot"):
        open(os.path.join(root, ".env"), encoding="utf-8")
    conftest._refused.clear()                       # ce refus-là était voulu


def test_no_test_goes_on_the_internet():
    """Le 24/12/2026, un essai de l'Atelier téléchargeait 21 historiques chez
    Binance : il échouait sans réseau, et personne ne le voyait."""
    with pytest.raises(OSError, match="va sur Internet : data-api.binance.vision"):
        socket.create_connection(("data-api.binance.vision", 443), timeout=1)
    assert conftest._refused == ["data-api.binance.vision"]
    conftest._refused.clear()                       # ce refus-là était voulu
    assert conftest.outside("socket.connect", (None, ("203.0.113.7", 443))) == "203.0.113.7"
    for here in (("127.0.0.1", 80), ("::1", 80, 0, 0), ("localhost", 80), "/tmp/prise"):
        assert conftest.outside("socket.connect", (None, here)) == ""
