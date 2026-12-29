"""Une base du bot qui ne se lit pas (abîmée, occupée, état illisible) : la
panne et la marche à suivre sont dites partout, jamais un bot arrêté sans
position ni trade (23/12/2026)."""

import contextlib
import logging
import pathlib
import socket
import sqlite3
from types import SimpleNamespace

import pytest
from test_cognitif import NOW, _deps

import trendguard_bot as tg
import v29
from panel import rachelle_en, rachelle_fr, rachelle_sujets, repartiteur
from panel import server as ps
from trendguard import (
    chantiers,
    cli,
    expert,
    maintenance,
    replay_animation,
    report,
    report_health,
    sauvegarde,
    systeme,
)

LOG = logging.getLogger("essai.base")
DAMAGED = b"SQLite format 3\x00" + b"\xff" * 9000
TOLD = f"La base du bot ne se lit pas (fichier abîmé). {systeme.RESTORE}"
FROM_STATE = ("status", "positions", "trades", "equity", "assets", "reasoning", "anticipation", "analyse", "watch",
              "interface")


@pytest.fixture
def g(tmp_path):
    return tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                          lock_file=str(tmp_path / "tg.lock"), watch_db=str(tmp_path / "veille.db"),
                          auto_diagnose_days=0)


@pytest.fixture
def panel(g, monkeypatch):
    """Le vrai panneau devant une base abîmée, sans Internet ni agents."""
    def cut(*_a, **_k):
        raise OSError("réseau coupé pour l'essai")
    for name in ("create_connection", "getaddrinfo"):               # l'adresse d'un site se demande aussi à Internet
        monkeypatch.setattr(socket, name, cut)
    monkeypatch.setattr(socket.socket, "connect", cut)
    _base(g, DAMAGED)
    app = ps.build_app(g)
    app.assistant.desk.orchestra = None
    return app


def _base(g, content):
    """La base du bot : des octets (le fichier entier), ou l'état tel qu'il y
    est écrit ; None : le bot n'a encore rien enregistré."""
    if isinstance(content, bytes):
        pathlib.Path(g.db_file).write_bytes(content)
        return
    with contextlib.closing(v29.Store(g.db_file, LOG)) as store:
        if content is not None:
            store.conn.execute("INSERT INTO kv (key, value) VALUES (?, ?)", (systeme.STATE_KEY, content))


def test_a_new_base_is_not_a_failure(g):
    assert systeme.read_state("") == systeme.read_state(":memory:") == systeme.read_state(g.db_file) == {}
    _base(g, b"")
    assert systeme.read_state(g.db_file) == {}
    _base(g, None)
    assert systeme.read_state(g.db_file) == {}
    with contextlib.closing(v29.Store(g.db_file, LOG)) as store:                # le bot la tient ouverte
        store.set_kv(systeme.STATE_KEY, {"halted": False})
        assert systeme.read_state(g.db_file) == {"halted": False}


@pytest.mark.parametrize("content, why", [(DAMAGED, "fichier abîmé"), (b"pas une base" * 200, "fichier abîmé"),
                                          ("{abc", "état enregistré abîmé"), ("[1, 2]", "état enregistré abîmé")],
                         ids=["abîmée", "pas une base", "état coupé", "état d'un autre type"])
def test_an_unreadable_state_is_never_an_empty_one(g, content, why):
    _base(g, content)
    with pytest.raises(systeme.UnreadableState) as e:
        systeme.read_state(g.db_file)
    assert e.value.told == f"La base du bot ne se lit pas ({why}). {systeme.RESTORE}" and e.value.damaged
    known, lost = systeme.known_state(lambda: systeme.read_state(g.db_file))
    assert known is None and lost.why == why
    with pytest.raises(systeme.UnreadableState):
        replay_animation.read_paper_portfolio(g.db_file, None)


def test_a_busy_base_is_not_a_damaged_one(g, monkeypatch, capsys):
    _base(g, '{"halted": false}')
    real = sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **k: real(*a, **dict(k, timeout=0.05)))
    with contextlib.closing(real(g.db_file)) as other:
        other.execute("PRAGMA journal_mode=DELETE")
        other.execute("BEGIN EXCLUSIVE")
        with pytest.raises(systeme.UnreadableState, match="occupée par un autre programme") as e:
            systeme.read_state(g.db_file)
        assert not e.value.damaged and e.value.advice == systeme.RETRY
        assert sauvegarde.check_database(g.db_file)["ok"] is None                # pas vérifiée : pas « abîmée »
        assert sauvegarde.restore(g, NOW) == 1 and "Rien n'a été modifié" in capsys.readouterr().err
    assert systeme.read_state(g.db_file) == {"halted": False}


# ---------- Panneau et Rachelle ----------

def test_the_panel_says_the_failure_instead_of_an_empty_bot(panel):
    for route in FROM_STATE:
        assert panel.api("GET", f"/api/{route}", {}, {}) == (503, {"error": TOLD}), route
    rows = {c["label"]: c for c in panel.api("GET", "/api/security", {}, {})[1]["checks"]}
    assert rows["État du bot"]["ok"] is False and "restaurer-base" in rows["État du bot"]["detail"]
    for label in ("Arrêt d'urgence", "Disponibilité du bot (7 j)", "Garde avant achat", "Alertes", "Réglages appliqués"):
        assert (rows[label]["ok"], rows[label]["detail"]) == (None, report_health.NOT_CHECKED), label


@pytest.mark.parametrize("lang, lost, note", [
    ("fr", "Je ne peux pas vous le dire pour l'instant", "ne se lit pas pour l'instant (état du bot)"),
    ("en", "I can't tell you right now", "cannot be read right now (bot state)")])
def test_rachelle_never_says_a_false_zero(panel, lang, lost, note):
    ctx = panel.assistant_context()
    assert ctx["illisible"]["state"] == TOLD
    for tid in ("status", "sante", "universe", "evolution", "positions", "trades", "asset", "performance",
                "anticipation"):
        assert rachelle_sujets.topic_text(tid, dict(ctx, message=""), lang).startswith(lost), tid
    for tid in ("porte", "autorisation", "politique", "portefeuille", "deploiement", "controle", "cyber", "memoire",
                "monde", "objectifs") if lang == "fr" else ():
        assert ("Aujourd'hui : non vérifié, l'état du bot ne se lit pas."
                in rachelle_sujets.topic_text(tid, dict(ctx, message=""), lang)), tid
    # Ce que disent les réglages reste vrai : le mode, le nombre de cryptos.
    assert ctx["status"]["mode"] == "paper" and len(ctx["status"]["universe"]) == 21

    def ask(message):
        return panel.api("POST", "/api/assistant", {}, {"message": message, "lang": lang})[1]["answer"]
    fact, notion = (("Quelles sont mes positions ?", "Qu'est-ce qu'un stop ?") if lang == "fr" else
                    ("Do I have open positions?", "What is a stop?"))
    assert ask(fact).startswith(lost) and note not in ask(fact)                  # dit une seule fois
    assert lost not in ask(notion) and ask(notion).rstrip().endswith(".") and note in ask(notion)


def test_every_datum_rachelle_reads_has_a_name(tmp_path, g):
    """Le nom de la donnée qui manque est dit dans la langue de la réponse."""
    app = ps.build_app(g, demo=True)
    whole = set(app.assistant_context()) - {"illisible", "porte", *app.TOLD_AS_IS, *app.TOLD_BY_REPORT}
    engines = {"controle", "cyber", "memoire", "monde", "objectifs"}
    assert engines <= whole
    for names in (rachelle_fr.DATA_NAMES, rachelle_en.DATA_NAMES):
        assert whole - engines == set(names) - {"state"}
    assert {k for keys in rachelle_sujets.NEEDS.values() for k in keys} <= set(rachelle_fr.DATA_NAMES)
    assert set(rachelle_sujets.NEEDS) <= set(rachelle_sujets.TOPIC_BY_ID)


def test_rachelle_says_how_to_put_a_backup_back():
    """La question du jour où la base s'abîme a sa réponse exacte, dans les
    deux langues ; aucune IA n'improvise cette marche à suivre."""
    asked = {"fr": ("Comment restaurer la sauvegarde ?", "La base du bot est abîmée, que faire ?",
                    "Mes données sont-elles sauvegardées ?", "Où sont les sauvegardes ?",
                    "Le panneau dit « État illisible »"),
             "en": ("How do I restore the backup?", "The bot's database is damaged, what should I do?",
                    "Is my data backed up?")}
    for lang, questions in asked.items():
        for q in questions:
            r = rachelle_sujets.local_answer(q, {}, lang)
            assert r["topics"][0] == "sauvegardes", q
            assert "trendguard_bot.py stop" in r["answer"] and "trendguard_bot.py restaurer-base" in r["answer"], q
            assert repartiteur.wanted(q, r) == (False, ""), q
    assert rachelle_sujets.local_answer("Le rapport de cette nuit", {})["topics"][0] == "report"


# ---------- Commandes, rapport, diagnostic ----------

def test_commands_say_it_without_a_python_error(g, monkeypatch, capsys):
    _base(g, DAMAGED)
    monkeypatch.setattr(cli, "load_guard_config_from_env", lambda: g)
    assert cli.main(["status"]) == 2 and capsys.readouterr().err.strip() == TOLD
    assert cli.main(["health"]) == 1 and "base illisible (fichier abîmé)" in capsys.readouterr().out
    assert cli.main(["restaurer-base"]) == 1 and "Aucune sauvegarde saine" in capsys.readouterr().err


def test_the_bot_does_not_start_on_it_and_its_log_says_why(g, monkeypatch, caplog, capsys):
    _base(g, "{abc")
    store = v29.Store(g.db_file, LOG)
    bot = SimpleNamespace(logger=LOG, store=store, notifier=SimpleNamespace(close=lambda: None),
                          boot=lambda: store.get_kv(systeme.STATE_KEY))
    monkeypatch.setattr(cli, "load_guard_config_from_env", lambda: g)
    monkeypatch.setattr(cli, "_build", lambda gcfg: bot)
    monkeypatch.setattr(cli.signal, "signal", lambda *a: None)
    with caplog.at_level(logging.INFO, LOG.name):
        assert cli.main(["once"]) == 2
    assert "[BASE] La base du bot ne se lit pas (état enregistré abîmé)" in caplog.text
    assert "restaurer-base" in capsys.readouterr().err
    v29.release_locks(v29.acquire_instance_locks(g.lock_file, g.db_file))         # verrous rendus


def test_the_report_tells_the_same_failure(g, tmp_path):
    _base(g, DAMAGED)
    row = report_health.state_check(systeme.known_state(lambda: systeme.read_state(g.db_file))[1])
    assert [(c["label"], c["ok"], c["reco"]) for c in row] == [("État du bot", False, systeme.RESTORE)]
    assert report_health.state_check(None) == []
    whole = sauvegarde.check_database(g.db_file)
    assert whole["ok"] is False and whole["reco"] == systeme.RESTORE
    assert {c["label"]: c["ok"] for c in report_health.bot_checks(g, None, None, NOW)}["Arrêt d'urgence"] is None
    for checks in (report_health.analysis_checks(g, None), report_health.skills_checks(g, None)):
        assert [(c["ok"], c["detail"]) for c in checks] == [(None, report_health.NOT_CHECKED)]
    assert {"État du bot", "Réglages appliqués"} <= report.PANEL_DUPLICATES        # dits une fois dans le rapport


def test_the_door_to_real_money_stays_shut_on_it(g):
    _base(g, DAMAGED)
    live = chantiers.summary(g)["live"]
    assert live["open"] is False and live["missing"] == [
        "évaluation impossible : la base du bot ne se lit pas (fichier abîmé)"]


def test_the_expert_diagnostic_names_it(g, tmp_path):
    _base(g, DAMAGED)
    t = expert.run(g, quick=True, deps=_deps(), now=NOW, root=str(tmp_path))
    found = [f for f in t["findings"] if f["subject"] == "État du bot"]
    assert [(f["severity"], f["action"]) for f in found] == [("critique", systeme.RESTORE)]
    assert "fichier abîmé" in found[0]["detail"]


def test_an_update_is_not_a_success_on_it(g, monkeypatch):
    """Après une mise à jour : base illisible, le bot n'est pas « revenu »."""
    _base(g, DAMAGED)
    monkeypatch.setattr(maintenance, "HEALTH_WAIT_SEC", 0.05)
    monkeypatch.setattr(maintenance, "HEALTH_POLL_SEC", 0.01)
    monkeypatch.setattr(maintenance.urllib.request, "urlopen",
                        lambda *a, **k: contextlib.nullcontext(SimpleNamespace(status=200)))
    assert maintenance.running_again(g, 0.0, 8765) == (False, "le bot ne reprend pas ses cycles")
