"""Le lanceur d'un serveur (trendguard/service.py) : le bot et son panneau tenus
en marche ensemble, arrêtés proprement, et leur santé."""

import os
import signal
import subprocess
import sys

import pytest

from trendguard import autonomy, service


class Fake:
    """Un programme lancé pour de faux."""

    def __init__(self, pid):
        self.pid, self.code, self.killed = pid, None, False

    def poll(self):
        return self.code

    def kill(self):
        self.killed, self.code = True, -9


class World:
    """L'horloge, les programmes et les signaux d'un serveur d'essai."""

    def __init__(self, tmp_path, alive=()):
        self.now, self.said, self.launched, self.signals, self.alive = 0.0, [], [], [], dict(alive)
        self.env = {"TG_DOSSIER": str(tmp_path)}
        self.service = service.Service(self.said.append, self.popen, lambda: self.now, self.sleep,
                                       lambda pid, sig: self.signals.append((pid, sig)), lambda word: self.alive.get(word, []), self.env)

    def popen(self, cmd, **kw):
        p = Fake(100 + len(self.launched))
        self.launched.append((cmd[2:], kw, p))
        return p

    def sleep(self, seconds):
        self.now += seconds

    def tend(self, seconds=0.0):
        """Le temps passe, puis le serveur regarde ses programmes."""
        self.now += seconds
        for p in (self.service.panel, self.service.bot):
            self.service._tend(p)
        self.service._look()

    def names(self):
        return [args[0] for args, _kw, _p in self.launched]


def test_both_programs_start_and_know_who_holds_them(tmp_path):
    w = World(tmp_path)
    w.tend()
    assert [args for args, _kw, _p in w.launched] == [["panel", "--login"], ["supervise", "--login"]]
    assert all(kw["env"][service.MARK] == "1" and kw["env"]["TG_DOSSIER"] == str(tmp_path) for _a, kw, _p in w.launched)
    assert service.held(w.launched[0][1]["env"]) and not service.held({})


def test_a_fallen_program_comes_back_more_and_more_slowly(tmp_path):
    w = World(tmp_path)
    w.tend()
    for wait in service.WAITS:
        w.launched[-1 if w.names()[-1] == "panel" else 0][2].code = 1
        n = len(w.launched)
        w.tend(1.0)
        w.tend(wait - 0.5)
        assert len(w.launched) == n                                      # pas encore
        w.tend(1.0)
        assert w.names()[n:] == ["panel"], wait
    w.now += service.STEADY + 1                                          # dix minutes sans tomber : on repart de la première attente
    w.launched[-1][2].code = 1
    w.tend()
    assert "relancé dans 2 s" in w.said[-1]


def test_a_program_closed_on_purpose_comes_back_at_once(tmp_path):
    """Le panneau se ferme de lui-même quand vous changez de compte : ce n'est
    pas une chute, même dix fois de suite."""
    w = World(tmp_path)
    w.tend()
    for _ in range(10):
        w.launched[-1 if w.names()[-1] == "panel" else 0][2].code = 0
        w.tend(1.0)
        assert w.said[-1] == "[SERVEUR] panneau : fermé, relancé dans 2 s"
        w.tend(3.0)
    assert w.names().count("panel") == 11


def test_a_bot_you_stopped_stays_stopped(tmp_path):
    w = World(tmp_path)
    w.tend()
    (tmp_path / "trendguard_paper.off").write_text("", encoding="utf-8")      # bouton ARRÊTER
    w.launched[1][2].code = 0
    w.tend(1.0)
    w.tend(service.LOOK + 1)
    assert w.names() == ["panel", "supervise"]
    (tmp_path / "trendguard_paper.off").unlink()                          # AUTO, puis son superviseur disparaît (mémoire pleine)
    w.alive["supervise"] = [555]
    w.tend(service.LOOK + 1)
    assert w.names() == ["panel", "supervise"]                           # celui du panneau est là
    w.alive.clear()
    w.tend(service.LOOK + 1)
    assert w.names() == ["panel", "supervise", "supervise"]


def test_a_program_that_cannot_start_is_tried_again(tmp_path):
    w = World(tmp_path)
    real, w.service.popen = w.service.popen, lambda *a, **k: (_ for _ in ()).throw(OSError("plein"))
    w.tend()
    assert "tombé (OSError)" in w.said[0] and not w.launched
    w.service.popen = real
    w.tend(3.0)
    assert w.names() == ["panel", "supervise"]


def test_the_bot_finishes_its_cycle_before_the_server_stops(tmp_path):
    w = World(tmp_path, {"supervise": [101, 555], "run": [556]})          # 101 : le nôtre ; 555 : celui du panneau
    w.tend()
    panel, bot = w.launched[0][2], w.launched[1][2]

    def sleep(seconds):
        w.now += seconds
        if w.now > 10:                                                   # le bot a fini
            w.alive.clear()
            panel.code = bot.code = 0
    w.service.sleep = sleep
    w.service.leave()
    assert w.service.run() == 0
    assert {pid for pid, sig in w.signals if sig == signal.SIGTERM} == {100, 101, 555}
    assert not panel.killed and 10 < w.now < service.LEAVE and w.said[-1] == "[SERVEUR] arrêté"


def test_a_program_that_never_ends_is_cut(tmp_path):
    w = World(tmp_path)
    w.tend()
    w.service.leave()
    w.service.run()
    assert all(p.killed for _a, _k, p in w.launched) and w.now >= service.LEAVE


# ---------- Ses réglages, ses fichiers, ses programmes ----------

def test_settings_come_from_the_launch_then_from_the_file(tmp_path):
    env = {"TG_DOSSIER": str(tmp_path)}
    assert service.setting("RUN_MODE", "paper", env) == "paper"
    (tmp_path / ".env").write_text("# RUN_MODE=live\nRUN_MODE=paper\nPANEL_PORT = '9000'  # le mien\nRUN_MODE=live\nVIDE=\n", encoding="utf-8")
    assert service.setting("RUN_MODE", "paper", env) == "live" and service.setting("PANEL_PORT", "8765", env) == "9000"
    assert service.setting("VIDE", "rien", env) == "rien" and service.setting("RUN_MODE", "", {**env, "RUN_MODE": "paper"}) == "paper"
    assert service.beside(".off", env) == os.path.join(str(tmp_path), "trendguard_live.off")
    assert service.beside(".off", {**env, "TG_LOCK_FILE": "/x/bot.lock"}) == "/x/bot.off"


def test_programs_are_found_by_their_command(tmp_path):
    for pid, args in {"12": ["python", "/app/trendguard_bot.py", "panel", "--login"], "13": ["python", "/app/trendguard_bot.py", "supervise"],
                      "14": ["python", "trendguard_bot.py", "panel", "--demo"], "15": ["nano", "panel"], "abc": []}.items():
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "cmdline").write_bytes("\0".join(args).encode() + b"\0")
    (tmp_path / "16").mkdir()                                            # terminé entre-temps
    assert service.running("panel", str(tmp_path)) == [12] and service.running("supervise", str(tmp_path)) == [13]
    assert service.running("panel", str(tmp_path / "absent")) == []


def test_the_panel_is_renewed_by_the_one_who_holds_it(monkeypatch):
    sent = []
    assert service.renew("panel", lambda word: [7, 8], lambda pid, sig: sent.append((pid, sig)))
    assert sent == [(7, signal.SIGTERM), (8, signal.SIGTERM)] and not service.renew("panel", lambda word: [], None)
    # Sur un serveur tenu par le lanceur, changer de compte passe par lui ; sinon par systemd.
    monkeypatch.setenv(service.MARK, "1")
    asked = []
    assert autonomy.restart_panel(run=None, platform="linux", renew=lambda word: asked.append(word) or True) and asked == ["panel"]
    monkeypatch.delenv(service.MARK)
    # Une commande tapée à côté du lanceur (docker exec) ne porte pas sa marque : elle le reconnaît à ce qui tourne.
    looked = []
    assert service.held({}, lambda word: looked.append(word) or [7]) and looked == ["lancer"] and not service.held({}, lambda word: [])
    ran = []
    assert autonomy.restart_panel(run=lambda cmd, **kw: ran.append(cmd) or subprocess.CompletedProcess(cmd, 0), platform="linux")
    assert ran == [["systemctl", "--user", "restart", "trendguard-panneau.service"]]


# ---------- La santé ----------

def test_health_needs_the_panel_and_the_bot(tmp_path):
    env, said = {"TG_DOSSIER": str(tmp_path)}, []
    check = lambda panel=True, now=1000.0: service.health(said.append, lambda port: panel, lambda: now, env)      # noqa: E731
    assert check(panel=False) == 1 and "panneau ne répond pas" in said[-1]
    assert check() == 1 and "pas encore donné signe de vie" in said[-1]
    alive = tmp_path / "trendguard_paper.alive"
    alive.write_text("", encoding="utf-8")
    os.utime(alive, (900, 900))
    assert check() == 0 and "il y a 100 s" in said[-1]
    assert check(now=900 + service.SILENT + 1) == 1
    (tmp_path / "trendguard_paper.off").write_text("", encoding="utf-8")
    assert check(now=1e9) == 0 and "arrêté à votre demande" in said[-1]
    assert service.answers(1, 0.2) is False                              # rien n'écoute là


def test_the_launcher_says_when_its_folder_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TG_DOSSIER", str(tmp_path / "absent"))
    assert service.main(["serveur", "sante"]) == 2 and "TG_DOSSIER" in capsys.readouterr().err
    assert service.main(["serveur"]) is service.main(["serveur", "etat"]) is service.main(["run"]) is None      # au programme entier


def test_the_launcher_reads_no_heavy_library(tmp_path):
    """Il reste en mémoire tant que le serveur tourne : une dizaine de
    mégaoctets, pas les bibliothèques du bot."""
    code = "import sys; from trendguard import service; print(sorted({'numpy', 'pandas', 'ccxt', 'v29', 'dotenv'} & set(sys.modules)))"
    root = os.path.dirname(os.path.dirname(os.path.abspath(service.__file__)))
    out = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=60)
    assert out.stdout.strip() == "[]", out.stderr


@pytest.mark.skipif(sys.platform.startswith("win"), reason="/proc : Linux seulement")
def test_a_real_program_is_found_and_closed():
    p = subprocess.Popen([sys.executable, "-c", "print('ici', flush=True); import time; time.sleep(60)", "trendguard_bot.py", "essai-du-lanceur"],
                         stdout=subprocess.PIPE)
    try:
        assert p.stdout.readline()                   # avant qu'il parle, Linux peut montrer une ligne de commande vide
        assert service.running("essai-du-lanceur") == [p.pid]
        assert service.renew("essai-du-lanceur") and p.wait(10) == -signal.SIGTERM
    finally:
        p.kill()


def test_files_in_passing_are_cleared_only_from_their_own_folder(tmp_path):
    """Une coupure peut laisser des centaines de mégaoctets dans TMPDIR ; mais un
    dossier qui n'est pas celui du bot n'est jamais vidé."""
    home, own = tmp_path / "data", tmp_path / "data" / ".temporaire"
    own.mkdir(parents=True)
    (own / "son.wav").write_text("reste d'une coupure", encoding="utf-8")
    env = {"TG_DOSSIER": str(home), "TMPDIR": str(own)}
    assert service.fresh_temp(env) == str(own) and own.is_dir() and not list(own.iterdir())
    kept = [home / "data_atelier", tmp_path / ".ailleurs", home]
    for folder in kept:
        folder.mkdir(exist_ok=True)
        (folder / "a-garder.txt").write_text("x", encoding="utf-8")
        assert service.fresh_temp({**env, "TMPDIR": str(folder)}) == "" and (folder / "a-garder.txt").exists()
    assert service.fresh_temp({"TG_DOSSIER": str(home)}) == ""
