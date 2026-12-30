"""Ce qui change quand le bot est sur un serveur (docs/SERVEUR.md) : ses
commandes, ses mises à jour, ce que disent le panneau, les alertes et Rachelle."""

import getpass
import io
import json
import re
from types import SimpleNamespace

import pytest
from test_alerts import FakeTelegram, Recorder
from test_panel import _cfg

from panel import control, rachelle_en, rachelle_fr, rachelle_serveur, rachelle_sujets
from panel import server as ps
from trendguard import alerts, cli, comptes, maintenance, report_health, service, systeme
from trendguard.config import BadSettings

TOLD = "Lancez « python trendguard_bot.py set-keys », puis .venv\\Scripts\\python trendguard_bot.py rapport failles."
THERE = "Lancez « trendguard set-keys », puis trendguard rapport failles."
COMMAND = r"(?:trendguard|\{bot\}) (?!puis|then)[a-z-]+(?: ouvrir| envoyer| sauver)?"
AWAY = "python trendguard_bot.py serveur ouvrir compte@adresse"          # celle-ci part de votre PC


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setenv("TG_SERVEUR", "true")


# ---------- Les commandes ----------

def test_commands_are_told_as_they_are_typed(monkeypatch):
    assert systeme.typed(TOLD) == TOLD                                   # sur un PC, rien ne change
    monkeypatch.setenv("TG_SERVEUR", "true")
    assert systeme.typed(TOLD) == THERE and systeme.typed(AWAY) == AWAY
    assert json.loads(systeme.typed(json.dumps({"a": TOLD}))) == {"a": THERE}      # tel que le panneau l'envoie


def test_a_command_and_an_alert_tell_them_too(server):
    out = io.StringIO()
    print(TOLD, file=cli.Terminal(out))
    assert out.getvalue() == THERE + "\n" and cli.Terminal(out).getvalue() == out.getvalue()
    tele, mail = FakeTelegram(), Recorder()
    hub = alerts.AlertHub(tele, [mail], level="all", async_mode=False)
    hub(TOLD, critical=True)
    hub.send_report("Rapport", TOLD, TOLD)
    assert all(THERE in text for text, _critical in tele.calls) and all(THERE in text for _subject, text in mail.got)
    assert len(tele.calls) == len(mail.got) == 2


def test_the_password_of_a_server_is_longer_and_asks_nothing_about_the_wifi(server, tmp_path, monkeypatch, capsys):
    typed = iter(["onze-lettre", "onze-lettre", "douze-lettres", "douze-lettres"])
    monkeypatch.setattr(getpass, "getpass", lambda prompt="": next(typed))
    env = tmp_path / ".env"
    env.write_text("RUN_MODE=paper\n", encoding="utf-8")
    ask = lambda q: pytest.fail("un serveur n'a pas de Wi-Fi")  # noqa: E731
    assert cli.cmd_set_panel_password(str(env), ask=ask) == 1 and "12 caractères" in capsys.readouterr().out
    assert cli.cmd_set_panel_password(str(env), ask=ask) == 0
    assert "PANEL_PASSWORD" in env.read_text(encoding="utf-8") and "PANEL_HOST=0.0.0.0" not in env.read_text(encoding="utf-8")


# ---------- La version suivante ----------

def _repo(branch="main", origin="https://github.com/x/y.git"):
    asked = []

    def run(cmd, cwd=None, **kw):
        asked.append(" ".join(cmd[1:]))
        told = {"rev-parse --abbrev-ref HEAD": branch, "rev-parse HEAD": "a" * 40, "remote get-url origin": origin}.get(asked[-1])
        return SimpleNamespace(returncode=1 if told is None else 0, stdout=f"{told}\n", stderr="")
    return systeme.Deps(run=run), asked


def _github(last, *conclusions):
    def gh(url):
        if "/commits/" in url:
            return {"sha": last}
        return {"workflow_runs": [{"name": "Contrôles", "status": "completed" if c else "in_progress", "conclusion": c} for c in conclusions]}
    return gh


@pytest.mark.parametrize("gh, ok, said", [
    (_github("a" * 40), True, "à jour (aaaaaaa)"), (_github("b" * 40, "success"), None, "version bbbbbbb prête"),
    (_github("b" * 40, "failure"), None, "en échec (Contrôles)"), (_github("b" * 40, None), None, "contrôles GitHub en cours"),
    (lambda url: {}[url], None, "GitHub injoignable")])
def test_a_server_announces_the_next_version_and_installs_nothing(server, gh, ok, said):
    deps, asked = _repo()
    found = maintenance.update(None, deps, "/app", gh=gh)
    assert found["ok"] is ok and said in found["detail"]
    assert not [a for a in asked if a.split()[0] in ("fetch", "merge", "reset", "pull")]
    assert ("trendguard maj" in found["reco"]) is ("prête" in said)


def test_without_a_branch_the_next_version_stays_your_choice(server):
    for deps in (_repo(branch="HEAD")[0], _repo(origin="/disque/copie")[0]):
        found = maintenance.update(None, deps, "/app", gh=lambda url: pytest.fail("rien à demander à GitHub"))
        assert found["ok"] is None and "trendguard maj" in found["detail"]


# ---------- Le panneau ----------

def test_the_bot_starts_with_the_server_that_holds_it(tmp_path, monkeypatch):
    ctl = control.BotControl(_cfg(tmp_path), autostart=SimpleNamespace(kind="linux", enabled=lambda: False))
    assert ctl.autonomy()["autostart"] is False
    monkeypatch.setenv(service.MARK, "1")
    assert ctl.autonomy()["autostart"] is True
    ok, why = ctl.set_autostart(False)
    assert not ok and "avec le serveur" in why


def test_the_panel_never_opens_in_clear_to_the_internet(server, tmp_path, monkeypatch):
    monkeypatch.setenv("PANEL_PASSWORD", "un-mot-de-passe-long")
    with pytest.raises(BadSettings, match="PANEL_HOST.*trendguard internet"):
        ps.main(_cfg(tmp_path), host="0.0.0.0", open_browser=False)


def test_a_container_host_reaches_the_public_door_only_if_you_say_so(monkeypatch):
    asked = []
    door = ps.public_door({"PANEL_PUBLIC_URL": "https://bot.example.org", "PANEL_PASSWORD": "un-mot-de-passe-long"})
    app = SimpleNamespace(doors=[])
    monkeypatch.setattr(ps, "serve", lambda app, host, port, door: asked.append((host, port)) or SimpleNamespace(serve_forever=lambda: None))
    ps.open_public(app, door)
    monkeypatch.setenv("PANEL_PUBLIC_HOST", "0.0.0.0")
    monkeypatch.setenv("PANEL_PUBLIC_PORT", "10000")
    ps.open_public(app, door)
    assert asked == [("127.0.0.1", 8766), ("0.0.0.0", 10000)] and app.doors == [door, door]


def test_the_steps_to_live_are_taken_on_the_server(monkeypatch):
    now, gate = comptes.now_set({}), {"open": False, "items": [], "missing": []}
    there = lambda: [s["todo"] for s in comptes.steps(now, None, gate) if s["key"] in ("cle", "verrous")]  # noqa: E731
    assert "dossier du bot" in there()[0] and "dossier du bot" in there()[1]
    monkeypatch.setenv("TG_SERVEUR", "true")
    assert "terminal du serveur (SSH)" in there()[0] and "trendguard reglages" in there()[1]


def test_the_report_blames_the_server_not_a_sleeping_pc(monkeypatch, tmp_path):
    monkeypatch.setattr(report_health, "decision_time", lambda log, now: "07:31:00")
    g = SimpleNamespace(log_file=str(tmp_path / "tg.log"))
    said = lambda: [report_health.decision_check(g, None), *report_health.running_checks({"uptime": {"week_pct": 60}})]  # noqa: E731
    assert "PC éteint" in said()[0]["detail"] and any("Laissez le PC allumé" in c["reco"] for c in said()[1:])
    monkeypatch.setenv("TG_SERVEUR", "true")
    assert "serveur ou bot arrêté" in said()[0]["detail"] and not [c for c in said() if "PC" in c["detail"] + c["reco"]]


# ---------- Rachelle ----------

@pytest.mark.parametrize("question, lang, topic", [
    ("Comment héberger le bot sur un serveur cloud à distance ?", "fr", "serveur"), ("Je veux que le bot tourne jour et nuit, PC éteint", "fr", "serveur"),
    ("Et si je louais un VPS ?", "fr", "serveur"), ("Connecter mon téléphone à distance", "fr", "phone"),
    ("How do I host the bot on a cloud server?", "en", "serveur"), ("Connect my phone", "en", "phone")])
def test_rachelle_recognises_the_question(question, lang, topic):
    assert rachelle_sujets.match(question, lang)[0][1] == topic


def test_rachelle_says_the_same_in_both_languages():
    fr, en = rachelle_serveur.SAID["fr"], rachelle_serveur.SAID["en"]
    assert fr.keys() == en.keys()
    for name, text in fr.items():
        assert sorted(re.findall(r"\{\w+\}", text)) == sorted(re.findall(r"\{\w+\}", en[name])), name
        assert re.findall(COMMAND, text) == re.findall(COMMAND, en[name]), name


@pytest.mark.parametrize("mod", [rachelle_fr, rachelle_en])
def test_rachelle_explains_the_move_then_the_server(mod):
    pc, shut, url = {}, {"status": {"server": True, "public_url": ""}}, "https://bot.example.org"
    opened = {"status": {"server": True, "public_url": url, "password": True}}
    assert "installer.sh" in mod.a_serveur(pc) and "serveur envoyer" in mod.a_serveur(pc) and "docs/SERVEUR.md" in mod.a_serveur(pc)
    assert "trendguard maj" in mod.a_serveur(opened) and url in mod.a_serveur(opened) and "serveur ouvrir" in mod.a_serveur(shut)
    assert url in mod.a_phone(opened) and "trendguard internet" in mod.a_phone(shut) and "Wi-Fi" in mod.a_phone(pc)
    for told in (mod.a_phone, mod.a_account, mod.a_keys, mod.a_alerts, mod.a_autonomy, mod.a_phone_setup, mod.a_security):
        assert "PC" not in told(opened) and "{" not in told(opened), told.__name__


def test_the_page_knows_where_the_bot_is(server, tmp_path):
    doors = [ps.entrees.HERE]
    app = SimpleNamespace(g=_cfg(tmp_path), demo=False, cryptos=lambda st: [], control=SimpleNamespace(autonomy=dict), lan_urls=[],
                          password="", doors=doors)
    seen = ps.PanelApp.settings_view(app, {})
    assert seen["server"] is True and seen["public_url"] == ""
    doors.append(ps.entrees.internet("https://bot.example.org"))
    assert ps.PanelApp.settings_view(app, {})["public_url"] == "https://bot.example.org"
