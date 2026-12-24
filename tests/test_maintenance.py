"""Maintenance autonome (trendguard/maintenance.py) : corrections sûres et
réversibles appliquées seules (veille du PC sur secteur), mises à jour
installées seulement si le propriétaire les a validées (Pull Request qu'il a
fusionnée) et si les contrôles GitHub sont au vert, avec retour automatique
en arrière ; redémarrage prévu du bot par son superviseur."""

import logging
import os
import shutil
import subprocess
import time
from types import SimpleNamespace

import pytest
from test_autonomy import Clock, _supervisor

import trendguard_bot as tg
import v29
from trendguard import autonomy
from trendguard import maintenance as mt
from trendguard import report as rp
from trendguard import systeme as sy
from trendguard.systeme import CHECKS_WORKFLOW, Deps, chk, ci_status


def proc(stdout="", code=0, stderr=""):
    return SimpleNamespace(returncode=code, stdout=stdout, stderr=stderr)


class Power:
    """powercfg simulé : réglages sur secteur en secondes (veille) ou index (capot)."""

    def __init__(self, stuck=False, **values):
        self.v = dict(values)
        self.stuck = stuck
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        if cmd[:2] == ["powercfg", "/query"]:             # Windows y cache le capot des portables
            return proc("GUID du mode : (Utilisation normale)\n")
        if cmd[:2] == ["powercfg", "/qh"]:
            key = cmd[-1]
            if key not in self.v:
                return proc("GUID du mode : (Utilisation normale)\n")
            return proc(f"Minimum 0x00000000\nMaximum 0xffffffff\nAC 0x{self.v[key]:08x}\nDC 0x00000384")
        if self.stuck:
            return proc("")
        if cmd[:2] == ["powercfg", "/change"]:
            key = {"standby-timeout-ac": "STANDBYIDLE", "hibernate-timeout-ac": "HIBERNATEIDLE"}[cmd[2]]
            self.v[key] = int(cmd[3]) * 60
        if cmd[:2] == ["powercfg", "/setacvalueindex"]:
            self.v[cmd[4]] = int(cmd[5])
        return proc("")


def _g(tmp_path, **kw):
    return tg.GuardConfig(db_file=":memory:", log_file=os.devnull,
                          lock_file=str(tmp_path / "tg.lock"), **kw)


def test_power_is_fixed_on_mains_only_and_can_be_restored(tmp_path):
    g = _g(tmp_path)
    pw = Power(STANDBYIDLE=900, HIBERNATEIDLE=10800, LIDACTION=1)
    c = mt.fix_power(g, Deps(run=pw, platform="win32"))
    assert c["ok"] is True and pw.v == {"STANDBYIDLE": 0, "HIBERNATEIDLE": 0, "LIDACTION": 0}
    assert "mise en veille sur secteur : jamais (avant : après 15 min)" in c["action"]
    assert "capot fermé sur secteur : ne rien faire (avant : veille)" in c["action"]
    assert mt.fix_power(g, Deps(run=pw, platform="win32")) is None          # plus rien à faire
    assert not any(c[1] == "/query" for c in pw.calls)                      # /qh : réglages cachés lus
    changes = [c for c in pw.calls if c[1] != "/qh"]
    assert changes and not any("-dc" in " ".join(c) or "setdcvalueindex" in c for c in changes)  # batterie : jamais touchée
    text = mt.restore_power(g, Deps(run=pw, platform="win32"))
    assert pw.v == {"STANDBYIDLE": 900, "HIBERNATEIDLE": 10800, "LIDACTION": 1}
    assert "d'origine remis" in text
    off = mt.fix_power(g, Deps(run=pw, platform="win32"))
    assert off["ok"] is None and "arrêtée à votre demande" in off["detail"] and pw.v["STANDBYIDLE"] == 900
    mt.resume_fixes(g)
    assert mt.fix_power(g, Deps(run=pw, platform="win32"))["ok"] is True
    assert mt.fix_power(g, Deps(run=pw, platform="linux")) is None


def test_power_fix_refused_by_windows_is_reported(tmp_path):
    pw = Power(stuck=True, STANDBYIDLE=900)                                  # droits insuffisants
    c = mt.fix_power(_g(tmp_path), Deps(run=pw, platform="win32"))
    assert c["ok"] is False and "mise en veille" in c["detail"] and "Alimentation" in c["reco"]


class Git:
    """Dépôt git simulé : historique local et publié."""

    def __init__(self, new=("bbb2222", "ccc3333"), dirty="", fetch_ok=True, ff=True):
        self.new, self.dirty, self.fetch_ok, self.ff, self.calls = list(new), dirty, fetch_ok, ff, []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd[1:])
        a = cmd[1:]
        table = {("status",): self.dirty, ("rev-parse", "--abbrev-ref"): "claude/main\n",
                 ("remote", "get-url"): "https://github.com/Ncloclo/Ncloclo.git\n",
                 ("rev-parse", "HEAD"): "aaa1111\n", ("rev-list",): "\n".join(self.new)}
        if a[0] == "fetch":
            return proc("", 0 if self.fetch_ok else 1)
        if a[0] == "merge-base":
            return proc("", 0 if self.ff else 1)
        if a[0] in ("merge", "reset"):
            return proc("")
        for k, v in table.items():
            if tuple(a[:len(k)]) == k:
                return proc(v)
        return proc("", 1)


def gh_factory(ci="success", merger="Ncloclo", merged=True):
    def gh(url):
        if "/actions/workflows/checks.yml/runs?" in url:
            if ci is None:
                return {"workflow_runs": []}
            return {"workflow_runs": [{"name": "Contrôles", "status": "completed", "conclusion": ci}]}
        if "/commits/" in url:
            return [{"number": 7, "merged_at": "2026-09-30T00:10:00Z" if merged else None}]
        if url.endswith("/pulls/7"):
            return {"merged_by": {"login": merger}, "title": "Amélioration quotidienne : contrastes"}
        return []
    return gh


def test_only_the_finished_checks_judge_a_version():
    """La publication de l'animation, en échec depuis le 20/12/2026, mettait
    chaque version au rouge ; et une version dont les tests tournaient encore
    pouvait passer pour « au vert »."""
    asked = []

    def gh(*runs):
        def read(url):
            asked.append(url)
            return {"workflow_runs": [{"name": "Contrôles", "status": s, "conclusion": c} for s, c in runs]}
        return read

    green, red, running = ("completed", "success"), ("completed", "failure"), ("in_progress", None)
    assert ci_status(gh(green), "moi/bot", "abc") == (True, [])
    assert ci_status(gh(green, running), "moi/bot", "abc") == (None, [])
    assert ci_status(gh(red, running), "moi/bot", "abc") == (False, ["Contrôles"])
    assert ci_status(gh(), "moi/bot", "abc") == (None, [])
    assert all(f"/actions/workflows/{CHECKS_WORKFLOW}/runs?head_sha=abc" in u for u in asked)
    with open(os.path.join(v29.APP_DIR, ".github", "workflows", CHECKS_WORKFLOW), encoding="utf-8") as fh:
        assert "name: Contrôles" in fh.read().splitlines()       # le flux demandé est bien celui des tests


def _update(tmp_path, git, gh, mode="paper", check=(True, ""), health=(True, ""), supervised=True):
    restarts = []
    g = _g(tmp_path) if mode == "paper" else _g(tmp_path, run_mode="live", enable_live_trading=True,
                                                   live_confirmation="I_UNDERSTAND_RISK")
    c = mt.update(g, Deps(run=git), str(tmp_path), gh=gh, check=lambda root, deps: check,
                  restart=lambda gc: restarts.append(gc), health=lambda gc, since, port: health,
                  supervised=lambda gc: supervised)
    return c, restarts


def test_update_installs_only_what_the_owner_validated(tmp_path):
    git = Git()
    c, restarts = _update(tmp_path, git, gh_factory())
    assert c["ok"] is True and "installé(s) et vérifié(s)" in c["detail"]
    assert "aaa1111 → ccc3333" in c["action"] and "#7 Amélioration quotidienne" in c["action"]
    assert ["merge", "--ff-only", "--quiet", "origin/claude/main"] in git.calls and len(restarts) == 1
    git = Git()
    c, restarts = _update(tmp_path, git, gh_factory(merger="claude[bot]"))
    assert c["ok"] is False and "sans votre validation" in c["detail"] and "NON installé" in c["detail"]
    assert not any(a[0] == "merge" for a in git.calls) and restarts == []
    c, _ = _update(tmp_path, Git(), gh_factory(merged=False))
    assert c["ok"] is False                                               # changement sans Pull Request


@pytest.mark.parametrize("kw,expect", [
    ({"git": Git(new=())}, "version à jour"),
    ({"git": Git(dirty=" M .vscode/settings.json\n M trendguard/bot.py\n")}, "modifiés sur ce PC (trendguard/bot.py) :"),
    ({"git": Git(fetch_ok=False)}, "GitHub injoignable"),
    ({"git": Git(ff=False)}, "ne prolonge pas"),
    ({"gh": gh_factory(ci=None)}, "contrôles GitHub en cours"),
    ({"gh": gh_factory(ci="failure")}, "contrôles GitHub en échec"),
    ({"mode": "live"}, "en mode réel"),
    ({"supervised": False}, "relance automatique inactive"),
])
def test_update_waits_or_refuses_with_wisdom(tmp_path, kw, expect):
    git = kw.pop("git", Git())
    c, restarts = _update(tmp_path, git, kw.pop("gh", gh_factory()), **kw)
    assert expect in c["detail"] and not any(a[0] == "merge" for a in git.calls) and restarts == []


def test_update_rolls_back_a_faulty_version(tmp_path):
    git = Git()
    c, restarts = _update(tmp_path, git, gh_factory(), check=(False, "chargement impossible"))
    assert c["ok"] is False and "version précédente gardée" in c["detail"]
    assert ["reset", "--keep", "--quiet", "aaa1111"] in git.calls and restarts == []
    git = Git()
    c, restarts = _update(tmp_path, git, gh_factory(), health=(False, "le bot ne reprend pas ses cycles"))
    assert c["ok"] is False and "retour automatique" in c["detail"]
    assert ["reset", "--keep", "--quiet", "aaa1111"] in git.calls and len(restarts) == 2


@pytest.mark.skipif(not shutil.which("git"), reason="git absent")
def test_the_settings_of_the_editor_neither_block_an_update_nor_get_lost(tmp_path):
    """Vrai git. VS Code réécrit .vscode/settings.json tout seul : le rapport
    de la nuit y voyait « une intervention en cours », et rien ne s'installait
    jamais. Un retour en arrière garde ces réglages, sauf si la nouvelle
    version les changeait aussi : le bot d'abord."""
    pub, pc = tmp_path / "publie", tmp_path / "pc"

    def git(root, *args):
        return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True,
                              encoding="utf-8").stdout.strip()

    def write(root, code, editor):
        (root / ".vscode").mkdir(exist_ok=True)
        (root / "bot.py").write_text(code, encoding="utf-8")
        (root / ".vscode" / "settings.json").write_text(editor, encoding="utf-8")

    def here():
        return (pc / "bot.py").read_text(encoding="utf-8"), (pc / ".vscode" / "settings.json").read_text(encoding="utf-8")
    pub.mkdir()
    git(pub, "init", "-q", "-b", "principale")
    for root in (pub, pc):
        if root is pc:
            git(tmp_path, "clone", "-q", str(pub), str(pc))
        for key, value in (("user.email", "essai@example.invalid"), ("user.name", "Essai"), ("core.autocrlf", "false")):
            git(root, "config", key, value)
        if root is pub:
            write(pub, "v1", "publié")
            git(pub, "add", ".")
            git(pub, "commit", "-qm", "v1")
    first = git(pc, "rev-parse", "HEAD")
    write(pc, "v1", "à moi")                                            # ce que VS Code fait seul
    write(pub, "v2", "publié")
    git(pub, "commit", "-qam", "v2")

    def run(cmd, **kw):
        return proc("https://github.com/Ncloclo/Ncloclo.git\n") if cmd[1:3] == ["remote", "get-url"] else sy.run(cmd, **kw)

    def update(check):
        return mt.update(_g(tmp_path), Deps(run=run), str(pc), gh=gh_factory(), check=lambda root, deps: check,
                         restart=lambda gc: None, health=lambda gc, since, port: (True, ""), supervised=lambda gc: True)
    c = update((False, "chargement impossible"))
    assert c["ok"] is False and here() == ("v1", "à moi") and git(pc, "rev-parse", "HEAD") == first
    assert update((True, ""))["ok"] is True and here() == ("v2", "à moi")
    # La nouvelle version change aussi ces réglages, et l'éditeur les réécrit pendant l'installation.
    git(pc, "checkout", "-q", "--", ".vscode")
    second = git(pc, "rev-parse", "HEAD")
    write(pub, "v3", "publié, nouveau")
    git(pub, "commit", "-qam", "v3")

    def rewritten(root, deps):
        write(pc, "v3", "à moi")
        return False, "chargement impossible"
    c = mt.update(_g(tmp_path), Deps(run=run), str(pc), gh=gh_factory(), check=rewritten, supervised=lambda gc: True)
    assert c["ok"] is False and here() == ("v2", "publié") and git(pc, "rev-parse", "HEAD") == second


def test_planned_restart_is_not_a_crash(tmp_path):
    lg = logging.getLogger("test.maintenance")
    g, clock, notes = _g(tmp_path), Clock(), []
    sup, launched = _supervisor(g, lg, clock, [(5, autonomy.RESTART_CODE), (5, 0)], notes)
    assert sup.run() == 0
    assert len(launched) == 2 and sup.restarts == 0 and sup.crashes == 0 and notes == []
    assert sup.last_exit["code"] == 0


def test_bot_leaves_for_a_planned_restart(tmp_path):
    lg = logging.getLogger("test.maintenance")
    g = _g(tmp_path)
    bot = tg.TrendGuardBot(g, lg, None, v29.Store(":memory:", lg), lambda *a, **k: True)
    assert autonomy.request_restart(g)
    assert bot.stop_requested() and bot._restart_flag
    stale = tg.TrendGuardBot(g, lg, None, v29.Store(":memory:", lg), lambda *a, **k: True)
    autonomy.request_restart(g)
    old = time.time() - 3600
    os.utime(autonomy.sidecar(g.lock_file, ".restart"), (old, old))
    assert not stale.stop_requested() and not stale._restart_flag         # demande périmée


def test_report_shows_what_was_applied_first(tmp_path):
    g = _g(tmp_path)
    applied = [chk("Correction de la veille du PC", True, "appliquée",
                   action="mise en veille sur secteur : jamais (avant : après 15 min)")]
    r = rp.build(g, {}, rp.Deps(run=lambda cmd, **kw: proc("", 1), http_json=lambda url: {},
                                panel=lambda port, pw: {}, binance=lambda env, t: chk("Clé", None, "absente"),
                                diagnose=lambda gc: ([], "2026-09-29"), platform="linux",
                                extra={"root": str(tmp_path)}),
                 backups=False, applied=applied)
    assert r["sections"][0]["title"] == "Recommandations appliquées seules"
    assert r["actions"][0] == "mise en veille sur secteur : jamais (avant : après 15 min)"
