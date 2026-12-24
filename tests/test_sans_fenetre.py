"""Les programmes que lance le bot ou le panneau (trendguard/systeme.py, `quiet`
et `run`) : jamais de fenêtre, jamais de sortie perdue. Le panneau tourne sans
console (pythonw) ; les autres essais, lancés d'un terminal, ne voient pas ce
qu'il vit."""

import json
import os
import subprocess
import sys

import pytest

import trendguard_bot as tg
import v29
from trendguard import autonomy
from trendguard import systeme as sy

SCRIPT = """import json, sys
from trendguard import systeme
r = systeme.run([sys.executable, "-m", "ruff", "--version"], timeout=60)
json.dump({"python": sys.executable, "console": sys.stdout is not None, "code": r.returncode, "sortie": r.stdout},
          open(sys.argv[1], "w", encoding="utf-8"))
"""


@pytest.mark.skipif(os.name != "nt", reason="fenêtres de Windows")
def test_a_program_launched_by_the_panel_gives_its_answer(tmp_path):
    """Comme le vrai panneau, sans console : ce que Ruff écrivait se perdait
    dans une fenêtre noire, et le diagnostic n'en voyait rien (24/12/2026)."""
    script, out = tmp_path / "essai.py", tmp_path / "vu.json"
    script.write_text(SCRIPT, encoding="utf-8")
    alone = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    code = subprocess.run([autonomy.gui_python(sys.executable), str(script), str(out)], cwd=v29.APP_DIR,
                          env=dict(os.environ, PYTHONPATH=v29.APP_DIR), creationflags=alone, timeout=120,
                          stdin=subprocess.DEVNULL, stdout=None, stderr=None).returncode
    seen = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and seen["python"].lower().endswith("pythonw.exe")
    assert seen["code"] == 0 and seen["sortie"].startswith("ruff "), seen


def _pythons(folder):
    """Un dossier où les deux Python de Windows sont côte à côte."""
    for name in ("python.exe", "pythonw.exe"):
        (folder / name).write_text("", encoding="utf-8")
    return str(folder / "python.exe"), str(folder / "pythonw.exe")


def test_a_python_is_launched_by_the_one_that_has_a_console(tmp_path, monkeypatch):
    console, gui = _pythons(tmp_path)
    calls = []
    monkeypatch.setattr(sy.subprocess, "run", lambda cmd, **kw: calls.append((cmd, kw)))
    sy.quiet([gui, "-m", "ruff"], capture_output=True)
    sy.run(["git", "status"], cwd="ici", input="é → ✓")
    (python, raw), (git, text) = calls
    assert python == [console, "-m", "ruff"] and git == ["git", "status"]
    assert text["input"] == "é → ✓" and text["encoding"] == "utf-8" and text["cwd"] == "ici"
    hidden = {"creationflags": autonomy.CREATE_NO_WINDOW} if os.name == "nt" else {}
    assert raw == {"capture_output": True, **hidden} and {k: v for k, v in text.items() if k == "creationflags"} == hidden


def test_a_tool_launched_by_the_panel_has_a_console_too(tmp_path, monkeypatch):
    """Le rapport demandé d'un clic : lancé par pythonw, ses propres commandes
    auraient ouvert leurs fenêtres."""
    console, gui = _pythons(tmp_path)
    started = []
    monkeypatch.setattr(autonomy.sys, "executable", gui)
    monkeypatch.setattr(autonomy.subprocess, "Popen", lambda cmd, **kw: started.append(cmd))
    g = tg.GuardConfig(db_file=":memory:", log_file=os.devnull, lock_file=str(tmp_path / "tg.lock"))
    assert autonomy.launch_tool(g, ["rapport", "faire"], ".rapport.log")
    assert started == [[console, autonomy.BOT_SCRIPT, "rapport", "faire"]]
