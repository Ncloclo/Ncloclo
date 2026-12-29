"""Les réglages (trendguard/reglages.py) : une table, le fichier d'exemple et
le code disent la même chose ; une limite d'argent n'est jamais devinée."""
import ast
import dataclasses
import io
import json
import logging
import pathlib
import re
import sys

import pytest
from test_panel import _cfg

import v29
from panel import server as ps
from test_trendguard import make_bot, synthetic_market
from trendguard import alerts, analyste_ia, assimilation, cli, config, documents, modeles, reglages
from trendguard import report_health as rph
from trendguard.assimilation import budget, share_mode

ROOT = pathlib.Path(__file__).resolve().parent.parent
NAMED = re.compile(r"(TG|PANEL|SMTP|TELEGRAM|WHATSAPP|TWILIO|CALLMEBOT|ALERT|MT5|ALPACA|BINANCE_API)_[A-Z0-9_]+"
                   r"|[A-Z]+_API_KEY|BINANCE_TESTNET|RUN_MODE|ENABLE_LIVE_TRADING|LIVE_TRADING_CONFIRMATION")
NOT_SETTINGS = {"TG_TRAIL"}               # motif d'un stop remonté (bot_execution.py)
READERS = {"_env_b": bool, "_env_f": float, "_env_i": int, "_env_s": str, "_limit": float, "_whole_limit": int}


def _trees():
    """Le code qui lit les réglages du bot (v29/utils.py : premier verrou du réel)."""
    for f in (*sorted((ROOT / "trendguard").glob("*.py")), *sorted((ROOT / "panel").glob("*.py")), ROOT / "v29" / "utils.py"):
        if f.name != "reglages.py":
            yield f, ast.parse(f.read_text(encoding="utf-8"))


def _clean(monkeypatch, **env):
    for name in (*reglages.BY_NAME, "TG_MAX_CAPTIAL"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)


def test_the_table_the_code_and_the_example_name_the_same_settings():
    named = {n.value for _f, tree in _trees() for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str) and NAMED.fullmatch(n.value)}
    families = {n for n in reglages.BY_NAME if "<" in n}
    assert named - NOT_SETTINGS == set(reglages.BY_NAME) - families
    source = "".join((ROOT / "trendguard" / f).read_text(encoding="utf-8")
                     for f in ("market_watch.py", "modeles.py", "courtiers.py"))
    assert all(f.split("<")[0] in source for f in families)
    assert len(reglages.BY_NAME) == sum(len(rows) for _family, rows in reglages.SETTINGS)       # aucun nom en double
    lines = re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=(.*)$", (ROOT / ".env.example").read_text(encoding="utf-8"), re.M)
    known = {next((n for n in reglages.BY_NAME if reglages.BY_NAME[n] is reglages.setting(name)), name) for name, _v in lines}
    assert known == set(reglages.BY_NAME)
    # Une ligne dont on retire le « # » donne une valeur juste : pas de commentaire au bout.
    assert [(n, v) for n, v in lines if v.strip() and (" " in v or not reglages.readable(reglages.setting(n), v))] == []


def test_defaults_in_the_table_are_those_of_the_code():
    seen = {}
    for f, tree in _trees():
        for n in ast.walk(tree):
            fn = ast.unparse(n.func).split(".")[-1] if isinstance(n, ast.Call) else ""
            if fn in READERS and len(n.args) > 1 and all(isinstance(a, ast.Constant) for a in n.args[:2]):
                name, default = n.args[0].value, n.args[1].value
                s = reglages.setting(name)
                assert s is not None, (f.name, name)
                if fn != "_env_s" or default != "":     # texte vide : décidé plus loin (dossier du bot, pays, verrou…)
                    assert type(s.default) is READERS[fn] and s.default == default, (f.name, name)
                seen[name] = default
    assert len(seen) > 40
    named = {"TG_LLM_LOCAL_CONTEXT": modeles.LOCAL_CONTEXT, "TG_LLM_LOCAL_MODEL": modeles.LOCAL_MODEL,
             "TG_LLM_JETONS_JOUR": modeles.DAILY_TOKENS, "TG_WHISPER_MODEL": documents.WHISPER_MODEL,
             "PANEL_ASSISTANT_MODEL": modeles.RACHELLE_CLAUDE_MODEL, "TG_ANALYSTE_IA_APPELS": analyste_ia.DAILY_CALLS,
             "TG_ATELIER_BUDGET_USD_JOUR": float(assimilation.BUDGET_USD_DAY)}         # défauts gardés dans une constante
    assert named == {name: reglages.BY_NAME[name].default for name in named}


def test_yes_no_and_numbers_are_read_the_same_way_everywhere(monkeypatch):
    for word in ("oui", "Oui", "true", "VRAI", "1", "on", "yes"):
        assert v29.yes_no(word) is True
    for word in ("non", "Non", "false", "faux", "0", "off", "no"):
        assert v29.yes_no(word) is False
    assert v29.yes_no("") is None and v29.yes_no(None) is None and v29.yes_no("peut-être") is None
    assert v29.read_number("0,005") == 0.005 and v29.read_number("10 000") == 10000 and v29.read_number("0.5") == 0.5
    for bad in ("500 USDT", "1 %", "abc", "nan", "inf", "1,000", "12,500,000"):          # « 1,000 » : mille, ou un ?
        with pytest.raises(ValueError):
            v29.read_number(bad)
    assert v29.read_whole("30,0") == 30 and v29.read_whole("10 000") == 10000 and isinstance(v29.read_whole("15"), int)
    for bad in ("15,5", "0.5", "quinze", "1,000"):
        with pytest.raises(ValueError):
            v29.read_whole(bad)
    # Un nombre entier se lit pareil partout : boucle du bot, e-mail, modèle local, panneau.
    monkeypatch.setenv("TG_SAVOIR_MINUTES", "30,0")
    assert config.load_guard_config_from_env().savoir_minutes == 30
    assert v29._env_i("A", 15, {"A": "15,5"}) == 15 and v29._env_i("A", 15, {"A": " 20 "}) == 20 and v29._env_i("A", 15, {}) == 15
    mail = alerts.EmailChannel.from_env({"SMTP_PORT": "465", "SMTP_HOST": "h", "ALERT_EMAIL_TO": "a@b.c"})
    assert mail.port == 465 and modeles.local_context({"TG_LLM_LOCAL_CONTEXT": "8 192"}) == 8192
    env = {"A": "peut-être", "B": "off", "C": ""}
    assert v29._env_b("A", True, env) is True and v29._env_b("A", True, env, unknown=False) is False
    assert v29._env_b("B", True, env) is False and v29._env_b("C", True, env) is True


def test_a_money_limit_is_never_guessed(monkeypatch):
    _clean(monkeypatch, TG_RISK_PCT="0,005", TG_MAX_TOTAL_RISK="0,03", TG_KILL_DRAWDOWN="0,25", TG_MAX_CAPITAL="1 000",
           TG_PAPER_MAX_CAPITAL="2 000", TG_SAVOIR="oui", TG_RAPPORT="non")
    g = config.load_guard_config_from_env()
    assert (g.params.risk_pct, g.params.max_total_risk, g.kill_drawdown) == (0.005, 0.03, 0.25)
    assert (g.max_capital, g.live_capital) == (2000.0, 1000.0)         # un capital du bot par compte
    assert g.savoir and not g.daily_report
    for name, value in (("TG_MAX_CAPITAL", "500 USDT"), ("TG_PAPER_MAX_CAPITAL", "500 USDT"), ("TG_RISK_PCT", "1 %"),
                        ("TG_RISK_MAX_PCT", "deux"),
                        ("TG_MAX_POSITIONS", "quatre"), ("TG_MAX_POSITIONS", "4.5"), ("TG_KILL_RESUME_DAYS", "x"),
                        ("TG_MAX_TOTAL_RISK", "6%"), ("TG_KILL_DRAWDOWN", "abc")):
        _clean(monkeypatch, **{name: value})
        with pytest.raises(config.BadSettings, match=name) as e:
            config.load_guard_config_from_env()
        assert "500 USDT" not in str(e.value)                      # une valeur peut être un secret : jamais répétée
    # Hors de ses bornes (« 6 » pour 6 % : 600 %, plus aucun plafond) : refusé aussi, par le nom écrit dans le .env.
    for name, value in (("TG_MAX_TOTAL_RISK", "6"), ("TG_MAX_TOTAL_RISK", "0.005"), ("TG_RISK_PCT", "1"),
                        ("TG_RISK_PCT", "0"), ("TG_RISK_MAX_PCT", "0.03"), ("TG_MAX_POSITIONS", "0"),
                        ("TG_KILL_DRAWDOWN", "25"), ("TG_KILL_RESUME_DAYS", "-1"), ("TG_MAX_CAPITAL", "-1"),
                        ("TG_PAPER_MAX_CAPITAL", "-1"),
                        ("TG_PAPER_CAPITAL", "0"), ("TG_DD_THROTTLE", "10:0.5"), ("TG_DD_THROTTLE", "0,10:0,5")):
        _clean(monkeypatch, **{name: value})
        with pytest.raises(config.BadSettings, match=name):
            config.load_guard_config_from_env()
    _clean(monkeypatch, TG_MAX_TOTAL_RISK="0.5", TG_RISK_PCT="0.02", TG_DD_THROTTLE="0.10:0.5")
    p = config.load_guard_config_from_env().params
    assert (p.max_total_risk, p.risk_pct, p.dd_throttle) == (0.5, 0.02, ((0.10, 0.5),))


def test_the_real_money_locks_keep_their_words(monkeypatch):
    live = {"RUN_MODE": "live", "LIVE_TRADING_CONFIRMATION": "I_UNDERSTAND_RISK", "TG_MAX_CAPITAL": "100"}
    _clean(monkeypatch, **live, ENABLE_LIVE_TRADING="oui")                               # « oui » n'ouvre pas le réel
    with pytest.raises(config.BadSettings, match="ENABLE_LIVE_TRADING=true"):
        config.load_guard_config_from_env()
    for word, testnet in (("oui", True), ("true", True), ("non", False), ("", False)):
        _clean(monkeypatch, **live, ENABLE_LIVE_TRADING="true", BINANCE_TESTNET=word)
        assert config.load_guard_config_from_env().binance_testnet is testnet
    _clean(monkeypatch, **live, ENABLE_LIVE_TRADING="true", BINANCE_TESTNET="testnet")   # jamais deviné : ce serait du réel
    with pytest.raises(config.BadSettings, match="BINANCE_TESTNET"):
        config.load_guard_config_from_env()


def test_what_the_bot_cannot_read_is_told(monkeypatch, tmp_path, capsys):
    env = {"TG_MAX_CAPTIAL": "500", "TG_RISK_PCT": "0,005", "ALERT_LEVEL": "tout", "VEILLE_MODEL_GROK": "grok-4",
           "CCXT_BYBIT_KEY": "k", "TG_SAVOIR": "peut-être", "PATH": "x", "SMTP_PASSWORD": "abc def",
           "TG_SAVOIR_MINUTES": "15,5", "TG_ATELIER_BUDGET_USD_JOUR": "0,5"}
    found = reglages.problems(env)
    assert [p.split(" :")[0] for p in found] == ["ALERT_LEVEL", "TG_MAX_CAPTIAL", "TG_SAVOIR", "TG_SAVOIR_MINUTES"]
    assert "faute de frappe" in found[1] and "critical, all" in found[0]
    row = rph.settings_check(env)
    assert row["ok"] is False and "TG_MAX_CAPTIAL" in row["detail"] and "docs" in row["reco"]
    assert rph.settings_check({"TG_RISK_PCT": "0,005"})["ok"] is True
    # Commande lancée avec un réglage illisible : dit dans la console…
    _clean(monkeypatch, TG_MAX_CAPITAL="500 USDT")
    assert cli.main(["status"]) == 2 and "TG_MAX_CAPITAL" in capsys.readouterr().err
    # … ou, sans console, dans le journal du bot et, pour le panneau, dans une fenêtre.
    shown = []
    monkeypatch.setattr(v29, "FILES_DIR", str(tmp_path))
    monkeypatch.setattr(cli.os, "name", "nt")
    monkeypatch.setattr(cli, "ctypes", type("C", (), {"windll": type("W", (), {"user32": type("U", (), {
        "MessageBoxW": staticmethod(lambda *a: shown.append(a))})})}))
    monkeypatch.setattr(sys, "stderr", None)
    try:
        told = ("RÉGLAGES", "Corrigez-le dans le fichier .env.")
        assert cli._refuse("Configuration invalide : TG_X", "run", *told) == 2 and not shown
        assert cli._refuse("Configuration invalide : TG_X", "panel", *told) == 2
    finally:
        monkeypatch.undo()
    assert "TG_X" in shown[0][1] and ".env" in shown[0][1]
    log = (tmp_path / "trendguard_paper.log").read_text(encoding="utf-8")
    assert log.count("[CRITICAL] [RÉGLAGES] Configuration invalide : TG_X") == 2


def test_a_setting_has_one_value_however_it_is_written():
    v = reglages.value
    assert v("TG_KILL_DRAWDOWN", "0.4") == v("TG_KILL_DRAWDOWN", " 0,40 ") == v("TG_KILL_DRAWDOWN", None) == 0.4
    assert v("TG_EVOLUTION", "oui") is v("TG_EVOLUTION", "TRUE") is True and v("TG_EVOLUTION", "non") is False
    assert v("TG_UNIVERSE", "eth, BTC,,btc") == ["BTC", "ETH"] and v("TG_UNIVERSE", "") == sorted(config.LIVE_UNIVERSE_DEFAULT)
    assert v("TG_RISK_PCT", "beaucoup") == "beaucoup" and v("RUN_MODE", "LIVE") == "live"
    # Gardés dans l'état du bot, qui sort du PC avec les sauvegardes : aucune clé, aucun mot de passe.
    kept = reglages.applied({**{n: "valeur-secrete" for n in reglages.BY_NAME}, "TG_RISK_PCT": "0,005"})
    assert kept["TG_RISK_PCT"] == 0.005 and json.loads(json.dumps(kept)) == kept
    assert not [n for n in kept if re.search("KEY|SECRET|PASSWORD|TOKEN|SID|PHONE|EMAIL|CHAT", n)]


def test_a_setting_changed_since_the_start_of_the_bot_is_told(monkeypatch, tmp_path):
    """24/12/2026 : le fichier .env demandait 21 cryptos depuis un jour, le
    bot en suivait 46, et rien ne le disait."""
    env = tmp_path / ".env"
    monkeypatch.setattr(config, "ENV_FILE", str(env))
    old = {"TG_PAPER_CAPITAL": "200", "TG_UNIVERSE": "BTC,ETH,SOL", "TG_EVOLUTION": "true", "TG_RISK_PCT": "0.010"}
    started = {"reglages": reglages.applied(old)}
    assert rph.applied_check(started)["ok"] is None                             # Docker : réglages donnés au lancement
    env.write_text("TG_PAPER_CAPITAL=500\nTG_UNIVERSE=ETH,BTC  # deux cryptos\nTG_EVOLUTION=non\nTG_RISK_PCT=0,01\n",
                   encoding="utf-8")
    row = rph.applied_check(started)
    assert row["ok"] is False and "ARRÊTER, puis sur AUTO" in row["reco"]
    assert "un nouvel essai commencera, et le compte de ses 60 jours repartira de zéro" in row["reco"]
    assert row["detail"] == ("le bot n'applique pas encore le fichier .env : TG_UNIVERSE (3 cryptos au lieu de 2 cryptos), "
                             "TG_PAPER_CAPITAL (200 au lieu de 500), TG_EVOLUTION (oui au lieu de non)")
    assert rph.applied_check(None)["detail"] == rph.NOT_CHECKED                   # état illisible : pas « conforme »
    assert rph.applied_check({})["ok"] is None                                    # bot lancé avant cette version
    started = {"reglages": reglages.applied(config.file_settings())}
    assert rph.applied_check(started)["ok"] is True
    # Même nombre de cryptos, pas les mêmes ; une ligne effacée revient à la valeur par défaut.
    env.write_text("TG_PAPER_CAPITAL=500\nTG_UNIVERSE=BTC,SOL\nTG_EVOLUTION=non\n", encoding="utf-8")
    row = rph.applied_check(started)
    assert row["detail"].endswith(": TG_UNIVERSE") and "nouvel essai" not in row["reco"]      # même capital : l'essai continue
    env.write_text("TG_UNIVERSE=BTC,ETH\nTG_EVOLUTION=non\n", encoding="utf-8")
    assert "TG_PAPER_CAPITAL (500 au lieu de 10 000)" in rph.applied_check(started)["detail"]
    # Le panneau, lui aussi, ne lit ce fichier qu'à son ouverture.
    env.write_text("TG_PAPER_CAPITAL=500\nTG_UNIVERSE=BTC,ETH\nTG_EVOLUTION=non\n", encoding="utf-8")
    row = rph.applied_check(started, dict(old, TG_UNIVERSE="BTC,ETH", TG_EVOLUTION="non"))
    assert row["ok"] is False and "session Windows" in row["reco"] and "nouvel essai" not in row["reco"]
    assert row["detail"] == "le panneau n'applique pas encore le fichier .env : TG_PAPER_CAPITAL (200 au lieu de 500)"


def test_the_cryptos_shown_are_those_the_bot_applies():
    g = config.GuardConfig(universe=("BTC", "ETH", "XRP"))
    shown = reglages.as_applied(g, {"reglages": {"TG_UNIVERSE": ["ADA", "BTC", "SOL", "XRP"]}})
    assert shown.universe == ("BTC", "XRP", "ADA", "SOL")                       # l'ordre du fichier, puis les autres
    assert dataclasses.replace(shown, universe=g.universe) == g                 # et rien d'autre ne change
    for nothing in (None, {}, {"reglages": None}, {"reglages": {}}, {"reglages": {"TG_UNIVERSE": []}}):
        assert reglages.as_applied(g, nothing) is g                             # état illisible, ou bot d'avant cette version


def test_the_bot_notes_what_it_applies_and_the_panel_compares(monkeypatch, tmp_path):
    (tmp_path / ".env").write_text("TG_PAPER_CAPITAL=500\nTG_SAVOIR=non\n", encoding="utf-8")
    monkeypatch.setattr(config, "ENV_FILE", str(tmp_path / ".env"))
    _clean(monkeypatch, TG_PAPER_CAPITAL="200", TG_SAVOIR="false")
    bot, _fb = make_bot("paper", synthetic_market()[0], logging.getLogger("essai.reglages"))
    assert bot.boot()
    state = bot.store.get_kv(bot.STATE_KEY)
    app = ps.build_app(_cfg(tmp_path), demo=True)
    assert app._applied_check(state) == []                                      # démonstration : aucun vrai bot
    app.demo = False
    row, = app._applied_check(state)
    late = "n'applique pas encore le fichier .env : TG_PAPER_CAPITAL (200 au lieu de 500)"
    assert row["ok"] is False and row["detail"].startswith(f"le bot {late} ; le panneau {late} ; le bot relit ce fichier")


def test_caps_and_consents_fall_on_the_safe_side():
    assert budget({"TG_ATELIER_BUDGET_USD_JOUR": "0,5"}) == reglages.Decimal("0.5") and budget({}) == 1
    assert budget({"TG_ATELIER_BUDGET_USD_JOUR": "50 centimes"}) == 0                     # illisible : aucun appel payant
    assert reglages.spending_limit({"X": "-3"}, "X", None) == 0 and reglages.spending_limit({}, "X", None) is None
    assert str(reglages.spending_limit({"X": "300 000"}, "X", None)) == "300000" and str(budget({})) == "1"      # tel qu'affiché
    assert share_mode({}) == "sujets" and share_mode({"TG_ATELIER_PARTAGE": "tout"}) == "sujets"
    assert share_mode({"TG_ATELIER_PARTAGE": "non"}) == "rien" and share_mode({"TG_ATELIER_PARTAGE": "aucun"}) == "rien"


def test_the_docs_command_shows_every_setting(monkeypatch):
    out = io.StringIO()
    monkeypatch.setattr(sys, "stdout", out)
    assert reglages.show() == 0
    text = out.getvalue()
    assert all(re.search(rf"^  {re.escape(n)} ", text, re.M) for n in reglages.BY_NAME)
    assert "[false]" in text and "[0.01]" in text and "[10000]" in text and "[1]" in text and "[inf]" not in text
