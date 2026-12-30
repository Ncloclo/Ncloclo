"""Déménager le bot (trendguard/demenagement.py) et parler à son serveur par SSH
(trendguard/distant.py) : ce qui part, ce qui ne part jamais, et rien d'effacé."""

import contextlib
import hashlib
import io
import json
import os
import shutil
import socket
import sqlite3
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

import v29
from trendguard import autonomy, config, demenagement, distant, reglages, systeme
from trendguard.config import GuardConfig
from trendguard.systeme import read_state

NOW = datetime(2026, 12, 29, 20, 0, tzinfo=timezone.utc)
KEY = "CLE-SECRETE-QUI-NE-PART-JAMAIS"


def _base(path, **state):
    """Une base du bot, avec cet état."""
    with contextlib.closing(sqlite3.connect(path)) as con:
        con.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, value TEXT)")
        con.execute("INSERT INTO kv VALUES (?, ?)", (systeme.STATE_KEY, json.dumps(state)))
        con.commit()


class Machine:
    """Une machine et ses fichiers : `on` la met à la place de celle-ci."""

    def __init__(self, root, monkeypatch):
        self.root, self.monkeypatch = root, monkeypatch
        root.mkdir()

    def on(self):
        self.monkeypatch.setattr(v29, "FILES_DIR", str(self.root))
        self.monkeypatch.setattr(config, "ENV_FILE", str(self.root / ".env"))
        return self

    def config(self, **kw):
        at = lambda name: str(self.root / name)      # noqa: E731
        return GuardConfig(**{"run_mode": "paper", "db_file": at("trendguard_paper.db"), "lock_file": at("trendguard_paper.lock"),
                              "log_file": at("x.log"), "watch_db": at("trendguard_veille.db"), "savoir_db": at("trendguard_savoir.db"), **kw})

    def write(self, name, text="x"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def read(self, name):
        return (self.root / name).read_text(encoding="utf-8")

    def state(self):
        return read_state(str(self.root / "trendguard_paper.db"))

    def all(self):
        """Tous les fichiers, sans les verrous ni ce que le déménagement a mis de côté."""
        out = {}
        for folder, _d, names in os.walk(self.root):
            for n in names:
                path = os.path.relpath(os.path.join(folder, n), self.root).replace("\\", "/")
                if not path.endswith(".lock") and not path.startswith((demenagement.ASIDE, ".env")):
                    out[path] = hashlib.sha256((self.root / path).read_bytes()).hexdigest()
        return out


@pytest.fixture
def machines(tmp_path, monkeypatch):
    """Votre PC, avec un essai, et un serveur neuf."""
    environ, keys = dict(os.environ), v29.DOTENV_KEYS
    monkeypatch.setattr(demenagement, "listens", lambda host, port: False)      # aucun panneau n'est ouvert
    pc, server = Machine(tmp_path / "pc", monkeypatch), Machine(tmp_path / "serveur", monkeypatch)
    _base(pc.root / "trendguard_paper.db", trades=[{"r": 1}], started_at="2026-12-01T00:00:00+00:00", paper={"cash": 90, "holdings": {"btc": {}}})
    _base(pc.root / "trendguard_savoir.db", lu=1)
    for name in ("trendguard_paper.selection.json", "trendguard_paper.audit.jsonl", "trendguard_paper.manuel.json",
                 "trendguard_paper.manuel-reperes.json", "trendguard_paper.equipe.json", "trendguard_paper.auto.json",
                 "data_multi/or.csv", "data_atelier/index.json",
                 "data_atelier/textes/a.txt", "data_atelier/fichiers/video.mp4", "data_atelier/arrivee/moitie", "rapports/2026-12-28.json",
                 "data_courtiers/marches.json", "data_sens/reseau.onnx", "data_videos/x.json", "sauvegardes/trendguard_paper-2026-12-28.db",
                 "trendguard_live.db", "trendguard_paper.log", "trendguard_paper.off", "data_multi/or.csv.tmp"):
        pc.write(name, f"du pc : {name}")
    pc.write(".env", "\n".join(["TG_PAPER_CAPITAL=10000", "TG_UNIVERSE=BTC,ETH", f"BINANCE_API_KEY={KEY}", f"YOUTUBE_API_KEY={KEY}",
                                f"PANEL_PASSWORD='{KEY}'", "ENABLE_LIVE_TRADING=true", "LIVE_TRADING_CONFIRMATION=I_UNDERSTAND_RISK",
                                "TG_MAX_CAPITAL=500", "TG_PALIER_REEL=production", "TG_KEEP_AWAKE=true",
                                "TG_LLM_LOCAL_URL=http://127.0.0.1:11434", ""]))
    yield pc, server
    os.environ.clear()
    os.environ.update(environ)
    v29.DOTENV_KEYS = keys


@pytest.fixture
def archive(machines, tmp_path):
    pc, _server = machines
    path = str(tmp_path / "essai.zip")
    demenagement.export(path, gcfg=pc.on().config())
    return path


# ---------- Ce qui part ----------

def test_the_archive_holds_the_trial_and_what_was_learnt(archive):
    with zipfile.ZipFile(archive) as zf:
        names = set(zf.namelist()) - {demenagement.MANIFEST}
        everything = b"".join(zf.read(n) for n in zf.namelist())
        told = json.loads(zf.read(demenagement.MANIFEST))
    assert names == {"trendguard_paper.db", "trendguard_savoir.db", "trendguard_paper.selection.json", "trendguard_paper.audit.jsonl",
                     "trendguard_paper.manuel.json", "trendguard_paper.manuel-reperes.json",
                     "trendguard_paper.equipe.json", "trendguard_paper.auto.json",
                     "data_multi/or.csv", "data_atelier/index.json", "data_atelier/textes/a.txt", "rapports/2026-12-28.json"}
    assert KEY.encode() not in everything and b"I_UNDERSTAND_RISK" not in everything
    assert told["settings"] == {"TG_PAPER_CAPITAL": "10000", "TG_UNIVERSE": "BTC,ETH"}
    assert told["redo"] == ["BINANCE_API_KEY", "PANEL_PASSWORD", "YOUTUBE_API_KEY"]
    if os.name != "nt":
        assert os.stat(archive).st_mode & 0o077 == 0                     # lisible par vous seul


def test_no_secret_and_no_real_money_setting_ever_follows():
    """Chaque réglage du bot, un par un : une clé ajoutée demain ne partira pas
    non plus."""
    follow = {name for _family, rows in reglages.SETTINGS for name in rows if demenagement.follows(name.replace("<IA>", "GROK"))}
    assert {"TG_PAPER_CAPITAL", "TG_UNIVERSE", "TG_RISK_PCT", "TG_PAYS", "VEILLE_MODEL_<IA>", "TG_RACHELLE_WEB"} <= follow
    money = next(rows for family, rows in reglages.SETTINGS if family == "Mode et argent réel")
    assert not follow & set(money) and not {n for n in follow if any(w in n for w in ("KEY", "SECRET", "PASSWORD", "TOKEN"))}
    assert not {n for n in follow if n.startswith(("PANEL_P", "PANEL_H", "TG_LLM_LOCAL", "SMTP", "MT5", "ALPACA", "CCXT", "TG_DB", "TG_DOSSIER"))}
    assert not demenagement.follows("INCONNU") and not demenagement.follows("RUN_MODE")


def test_your_documents_leave_only_if_you_ask(machines, tmp_path):
    pc, _server = machines
    names = {i.name for i in demenagement.contents(pc.on().config(), documents=True)}
    assert "data_atelier/fichiers/video.mp4" in names and "data_atelier/arrivee/moitie" not in names
    told = "\n".join(demenagement.look(False))
    assert "Restent ici : les fichiers de votre Atelier" in told and KEY not in told


def test_the_base_leaves_whole_while_the_bot_writes_in_it(machines, tmp_path):
    pc, _server = machines
    with contextlib.closing(sqlite3.connect(pc.root / "trendguard_paper.db")) as con:
        con.execute("PRAGMA journal_mode=WAL")                           # ses dernières écritures sont à côté de la base
        con.execute("UPDATE kv SET value = ?", (json.dumps({"trades": [1, 2, 3]}),))
        con.commit()
        path = str(tmp_path / "a.zip")
        demenagement.export(path, gcfg=pc.on().config())
    with zipfile.ZipFile(path) as zf:
        zf.extract("trendguard_paper.db", tmp_path / "vu")
        assert not [n for n in zf.namelist() if n.endswith(("-wal", "-shm"))]
    assert read_state(str(tmp_path / "vu" / "trendguard_paper.db")) == {"trades": [1, 2, 3]}


def test_a_live_account_never_moves(machines, archive, tmp_path):
    pc, server = machines
    live = {"run_mode": "live", "enable_live_trading": True, "live_confirmation": "I_UNDERSTAND_RISK"}
    with pytest.raises(demenagement.Refused, match="deux bots"):
        demenagement.export(str(tmp_path / "live.zip"), gcfg=pc.on().config(**live))
    with pytest.raises(demenagement.Refused, match="argent réel"):
        demenagement.install(archive, True, server.on().config(**live), NOW)
    assert not (tmp_path / "live.zip").exists() and server.all() == {}


def test_a_damaged_base_is_not_exported(machines, tmp_path):
    pc, _server = machines
    (pc.root / "trendguard_savoir.db").write_bytes(b"pas une base" * 100)
    with pytest.raises((demenagement.Refused, sqlite3.DatabaseError)):
        demenagement.export(str(tmp_path / "a.zip"), gcfg=pc.on().config())
    assert not (tmp_path / "a.zip").exists() and not list(tmp_path.glob("*.tmp"))


# ---------- Ce qui arrive ----------

def test_a_new_server_goes_on_with_your_trial(machines, archive):
    pc, server = machines
    told = demenagement.install(archive, gcfg=server.on().config(), now=NOW)
    assert server.state() == pc.state() and server.read("data_atelier/textes/a.txt") == pc.read("data_atelier/textes/a.txt")
    assert server.read(".env").splitlines() == ["TG_PAPER_CAPITAL=10000", "TG_UNIVERSE=BTC,ETH"]
    assert told["applied"] == ["TG_PAPER_CAPITAL", "TG_UNIVERSE"] and not list(server.root.glob(".demenagement_*"))


def test_a_trial_already_begun_is_replaced_only_if_you_say_so(machines, archive):
    pc, server = machines
    _base(server.root / "trendguard_paper.db", trades=[{"r": 5}, {"r": 6}], started_at="2026-12-28T00:00:00+00:00")
    for name in ("trendguard_paper.sre.json", "data_atelier/strategies/s.json", "data_atelier/fichiers/le-sien.pdf", "data_brvm/s.csv"):
        server.write(name, "du serveur")
    server.write(".env", "TG_PAPER_CAPITAL=200\nTELEGRAM_TOKEN=le-sien\n")
    before, state = server.all(), server.state()
    with pytest.raises(demenagement.Refused, match="2 trade.*--remplacer"):
        demenagement.install(archive, gcfg=server.on().config(), now=NOW)
    assert server.all() == before
    demenagement.install(archive, True, server.config(), NOW)
    # Tout l'essai d'ici laisse la place, avec ce qui l'accompagnait ; ses propres fichiers de l'Atelier et le reste ne bougent pas.
    assert server.state() == pc.state()
    assert not (server.root / "trendguard_paper.sre.json").exists() and not (server.root / "data_atelier/strategies").exists()
    assert server.read("data_atelier/fichiers/le-sien.pdf") == server.read("data_brvm/s.csv") == "du serveur"
    assert server.read(".env").splitlines() == ["TG_PAPER_CAPITAL=10000", "TELEGRAM_TOKEN=le-sien", "TG_UNIVERSE=BTC,ETH"]
    # Annuler remet tout ; annuler encore, l'inverse : rien n'est jamais effacé.
    after = server.all()
    demenagement.undo(server.config(), NOW + timedelta(hours=1))
    assert server.all() == before and server.state() == state and "TG_PAPER_CAPITAL=200" in server.read(".env")
    demenagement.undo(server.config(), NOW + timedelta(hours=2))
    assert server.all() == after and server.state() == pc.state()
    assert len(list(server.root.glob(f"{demenagement.ASIDE}*"))) == 1


@pytest.mark.parametrize("state, why", [
    ({}, ""), ({"started_at": "2026-12-28T00:00:00+00:00"}, ""),                       # neuf : rien à perdre
    ({"started_at": "2026-12-01T00:00:00+00:00"}, "depuis le 01/12/2026"), ({"paper": {"holdings": {"btc": {}}}}, "1 position"),
    ({"trades": [1]}, "1 trade")])
def test_only_a_trial_with_nothing_to_lose_is_replaced_without_asking(machines, state, why):
    _pc, server = machines
    if state:
        _base(server.root / "trendguard_paper.db", **state)
    found = demenagement.why_keep(server.on().config(), NOW)
    assert (why in found and "--remplacer" in found) if why else found == ""


def test_nothing_moves_while_the_bot_or_its_panel_runs(machines, archive, monkeypatch):
    _pc, server = machines
    gcfg = server.on().config()
    monkeypatch.setattr(demenagement, "listens", lambda host, port: True)
    with pytest.raises(demenagement.Refused, match="Le panneau est ouvert"):
        demenagement.install(archive, gcfg=gcfg, now=NOW)
    monkeypatch.setattr(demenagement, "listens", lambda host, port: False)
    locks = v29.acquire_instance_locks(gcfg.lock_file, gcfg.db_file)
    try:
        with pytest.raises(demenagement.Refused, match="Le bot est en marche"):
            demenagement.install(archive, gcfg=gcfg, now=NOW)
    finally:
        v29.release_locks(locks)
    assert server.all() == {}


def _rewrite(archive, target, change):
    """L'archive, avec des fichiers changés : `change` reçoit et rend {nom: octets}."""
    with zipfile.ZipFile(archive) as zf:
        files = change({n: zf.read(n) for n in zf.namelist()})
    with zipfile.ZipFile(target, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return str(target)


def _announce(files, name, data, **more):
    """Ajoute un fichier, et l'annonce comme il se doit."""
    told = {**json.loads(files[demenagement.MANIFEST]), **more}
    told["files"].append({"name": name, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    return {**files, name: data, demenagement.MANIFEST: json.dumps(told).encode()}


@pytest.mark.parametrize("change, why", [
    (lambda f: {**f, "data_multi/or.csv": b"y" * len(f["data_multi/or.csv"])}, "abîmée"),
    (lambda f: {**f, "data_multi/plus.csv": b"x"}, "abîmée"),
    (lambda f: {n: d for n, d in f.items() if n != "data_multi/or.csv"}, "abîmée"),
    (lambda f: {n: d for n, d in f.items() if n != demenagement.MANIFEST}, "n'est pas une archive du bot"),
    (lambda f: {**f, demenagement.MANIFEST: b"{}"}, "n'est pas une archive du bot"),
    (lambda f: _announce(f, "data_multi/../../ailleurs.txt", b"x"), "abîmée"),
    (lambda f: _announce(f, "/etc/passwd", b"x"), "abîmée"),
    (lambda f: _announce(f, ".env", b"RUN_MODE=live"), "abîmée"),
    (lambda f: _announce(f, "trendguard_bot.py", b"x"), "abîmée"),
    (lambda f: _announce(f, "data_multi/b.csv", b"x", format=99), "version plus récente")])
def test_an_archive_that_is_not_what_it_says_changes_nothing(machines, archive, tmp_path, change, why):
    _pc, server = machines
    bad = _rewrite(archive, tmp_path / "mauvaise.zip", change)
    with pytest.raises(demenagement.Refused, match=why):
        demenagement.install(bad, gcfg=server.on().config(), now=NOW)
    assert server.all() == {} and not (server.root / ".env").exists() and not (tmp_path / "ailleurs.txt").exists()


def test_a_cut_archive_and_a_full_disk_change_nothing(machines, archive, tmp_path, monkeypatch):
    _pc, server = machines
    gcfg = server.on().config()
    half = tmp_path / "moitie.zip"
    half.write_bytes(open(archive, "rb").read()[:900])
    with pytest.raises(demenagement.Refused, match="pas arrivée entière"):
        demenagement.install(str(half), gcfg=gcfg, now=NOW)
    monkeypatch.setattr(shutil, "disk_usage", lambda p: SimpleNamespace(free=1000, total=1000, used=0))
    with pytest.raises(demenagement.Refused, match="Pas assez de place"):
        demenagement.install(archive, gcfg=gcfg, now=NOW)
    assert server.all() == {}


def test_a_failure_halfway_puts_everything_back(machines, archive, monkeypatch):
    _pc, server = machines
    _base(server.root / "trendguard_paper.db", trades=[])
    server.write("data_multi/or.csv", "du serveur")
    before, real, seen = server.all(), autonomy.replace_file, []

    def replace_file(source, target, *attempts):
        seen.append(target)
        if len(seen) == 7:
            raise OSError("disque débranché")
        real(source, target, *attempts)
    monkeypatch.setattr(autonomy, "replace_file", replace_file)
    with pytest.raises(OSError, match="débranché"):
        demenagement.install(archive, gcfg=server.on().config(), now=NOW)
    assert server.all() == before


def test_settings_that_an_archive_may_not_carry_are_ignored(machines, archive, tmp_path, monkeypatch):
    """Une archive retouchée ne pose ni verrou du réel ni clé, et ne change pas
    ce que Docker a donné au lancement."""
    _pc, server = machines
    more = {"ENABLE_LIVE_TRADING": "true", "RUN_MODE": "live", "BINANCE_API_KEY": "x", "PANEL_PASSWORD": "x", "TG_PAYS": "SN", "TG_UNIVERSE": "SOL"}
    forged = _rewrite(archive, tmp_path / "f.zip", lambda f: _announce(f, "data_multi/b.csv", b"x", settings=more))
    monkeypatch.setenv("TG_UNIVERSE", "BTC")
    assert demenagement.install(forged, gcfg=server.on().config(), now=NOW)["applied"] == ["TG_PAYS"]
    assert server.read(".env") == "TG_PAYS=SN\n"


def test_the_command_reads_and_writes_through_a_pipe(machines, monkeypatch, capsys):
    """C'est ainsi que SSH la fait voyager : l'archive d'un côté, les phrases de
    l'autre."""
    pc, server = machines
    out = io.BytesIO()
    pc.on()
    monkeypatch.setattr(demenagement, "load_guard_config_from_env", lambda: pc.config())
    monkeypatch.setattr(sys, "stdout", SimpleNamespace(buffer=out, write=lambda t: 1 / 0, flush=lambda: None))
    assert demenagement.main(["exporter", "-"]) == 0
    monkeypatch.undo()
    monkeypatch.setattr(demenagement, "listens", lambda host, port: False)
    assert "L'essai du compte Démo" in capsys.readouterr().err and out.getvalue()[:2] == b"PK" and not list(pc.root.glob(".demenagement_*"))
    server.monkeypatch = monkeypatch
    server.on()
    monkeypatch.setattr(demenagement, "load_guard_config_from_env", lambda: server.config())
    monkeypatch.setattr(sys, "stdin", SimpleNamespace(buffer=io.BytesIO(out.getvalue())))
    assert demenagement.main(["importer", "-"]) == 0
    said = capsys.readouterr().out
    assert server.state() == pc.state() and "✅ En place" in said and "À saisir de nouveau là-bas" in said and KEY not in said
    assert demenagement.main(["importer", str(server.root / "absent.zip")]) == 1 and "❌" in capsys.readouterr().err
    assert demenagement.main(["annuler"]) == 0 and server.state() == {}


# ---------- Par SSH ----------

@pytest.fixture
def calls(monkeypatch):
    """Les commandes données à ssh, sans qu'aucune ne parte."""
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    seen = []

    def attend(cmd, stdin=None, stdout=None):
        seen.append((cmd, stdin.read() if stdin else b""))
        return 0
    attend.seen = seen
    return attend


@pytest.mark.parametrize("where, ok", [("ubuntu@203.0.113.7", True), ("bot.example.org", True), ("root@2001:db8::1", True),
                                       ("-oProxyCommand=calc", False), ("a@b;rm -rf /", False), ("", False), ("a b", False), ("a@", False)])
def test_the_target_is_an_address_never_an_option(calls, where, ok):
    if ok:
        assert distant.ssh(distant.Trip(where))[-1] == where
    else:
        with pytest.raises(ValueError, match="l'adresse du serveur"):
            distant.ssh(distant.Trip(where))


def test_ssh_and_its_key_must_be_there(calls, tmp_path, monkeypatch, capsys):
    with pytest.raises(ValueError, match="Clé SSH introuvable"):
        distant.ssh(distant.Trip("ubuntu@203.0.113.7", str(tmp_path / "absente")))
    (tmp_path / "cle").write_text("", encoding="utf-8")
    cmd = distant.ssh(distant.Trip("ubuntu@203.0.113.7", str(tmp_path / "cle")), "-t")
    assert cmd[cmd.index("-i") + 1] == str(tmp_path / "cle") and cmd[-2:] == ["-t", "ubuntu@203.0.113.7"]
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert distant.go("ouvrir", distant.Trip("ubuntu@203.0.113.7")) == 1 and "Client OpenSSH" in capsys.readouterr().err


def test_the_tunnel_opens_the_browser_once_the_panel_answers(monkeypatch, capsys):
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(systeme, "listens", lambda host, port, wait=0.3: port == distant.LOCAL_PORT)      # déjà un tunnel ouvert
    shown, ready = [], [False, True]

    def attend(cmd):
        assert "127.0.0.1:8776:127.0.0.1:8765" in cmd and "-N" in cmd and "ExitOnForwardFailure=yes" in cmd
        for _ in range(100):                                             # le tunnel vit, le temps que la page s'ouvre
            if shown:
                break
            distant.threading.Event().wait(0.1)
        raise KeyboardInterrupt                                          # Ctrl+C
    monkeypatch.setattr(distant.threading.Event, "wait", _quick(distant.threading.Event.wait))
    assert distant.open_panel(distant.Trip("ubuntu@203.0.113.7"), attend, shown.append, lambda port, timeout: ready.pop(0)) == 0
    assert shown == ["http://127.0.0.1:8776"] and "le bot continue" in capsys.readouterr().out
    assert distant.open_panel(distant.Trip("ubuntu@203.0.113.7"), lambda cmd: 255, shown.append, lambda *a: False) == 1
    assert "n'a pas pu s'y connecter" in capsys.readouterr().err


def _quick(wait):
    return lambda self, timeout=None: wait(self, min(timeout or 0.05, 0.05))


def test_your_trial_is_sent_then_put_in_place(machines, calls, monkeypatch, capsys):
    pc, _server = machines
    pc.on()
    monkeypatch.setattr(demenagement, "load_guard_config_from_env", lambda: pc.config())
    assert distant.send(distant.Trip("ubuntu@203.0.113.7", replace=True), calls) == 0
    (copy, data), (install, _none) = calls.seen
    assert copy[-1] == f"umask 077 && cat > {distant.SENT}" and data[:2] == b"PK" and KEY.encode() not in data
    assert "-t" in install and install[-1] == f"trendguard demenager importer {distant.SENT} --remplacer && rm -f {distant.SENT}"
    assert "arrêtez-le" in capsys.readouterr().out
    assert distant.send(distant.Trip("ubuntu@203.0.113.7"), lambda *a, **k: 1) == 1


def test_a_copy_of_the_server_counts_only_once_read_again(machines, archive, calls, monkeypatch, capsys):
    pc, _server = machines
    pc.on()
    monkeypatch.setattr(demenagement, "load_guard_config_from_env", lambda: pc.config())
    data = open(archive, "rb").read()

    def attend(cmd, stdout):
        assert cmd[-1] == "trendguard demenager exporter -"
        stdout.write(data)
        return 0
    assert distant.save(distant.Trip("ubuntu@203.0.113.7"), attend) == 0 and "Dans la copie" in capsys.readouterr().out
    kept = list((pc.root / "sauvegardes").glob("serveur-*.zip"))
    assert len(kept) == 1 and kept[0].read_bytes() == data
    data = data[:500]                                                    # coupée en route : l'ancienne copie reste
    with pytest.raises(demenagement.Refused):
        distant.save(distant.Trip("ubuntu@203.0.113.7"), attend)
    assert kept[0].stat().st_size > 500 and not list((pc.root / "sauvegardes").glob("*.tmp"))


def test_a_free_port_is_really_free():
    with socket.create_server(("127.0.0.1", 0)) as busy:
        assert systeme.listens("127.0.0.1", busy.getsockname()[1])
