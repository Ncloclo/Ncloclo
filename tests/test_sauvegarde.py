"""Sauvegardes de la base du bot : une copie abîmée ne remplace jamais une
bonne, et `restaurer-base` remet la dernière sans que les restes de l'ancienne
base (-wal, -shm) ne la réécrivent."""

import logging
import os
import shutil
import sqlite3
from datetime import datetime, timezone

import pytest

import trendguard_bot as tg
import v29
from trendguard import autonomy, controle, equipe, manuel, reperes, sauvegarde, systeme

NOW = datetime(2026, 12, 23, 21, 10, tzinfo=timezone.utc)
STATE = {"paper": {"cash": 90.0, "holdings": {"aave": {"qty": 1.0}}}, "trades": [{"r": 1.0}]}


@pytest.fixture
def bot(tmp_path):
    """Un bot dont la base a été sauvegardée la veille ; `store` : sa base
    ouverte, comme il la tient en marche."""
    g = tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "trendguard_paper.db"),
                       log_file=str(tmp_path / "trendguard_paper.log"), lock_file=str(tmp_path / "trendguard_paper.lock"))
    store = v29.Store(g.db_file, logging.getLogger("essai"))
    store.set_kv(systeme.STATE_KEY, STATE)
    for i in range(200):
        store.set_kv(f"k{i}", {"v": "a" * 500})
    assert sauvegarde.backup_database(g.db_file, sauvegarde.folder(g), "2026-12-22")["ok"] is True
    yield g, store
    store.close()


def _power_cut(g, store, writes, state='"{abc"'):
    """Le PC s'éteint pendant que le bot écrit : la base reste avec ses
    dernières écritures à côté d'elle, dont un état illisible."""
    for i in range(writes):
        store.set_kv(f"k{i % 200}", {"v": "b" * 700, "i": i})
    store.conn.execute("UPDATE kv SET value=? WHERE key=?", (state, systeme.STATE_KEY))
    kept = {ext: g.db_file + ".vu" + ext for ext in ("", "-wal", "-shm")}
    for ext, path in kept.items():
        shutil.copyfile(g.db_file + ext, path)
    store.close()
    for ext, path in kept.items():
        os.replace(path, g.db_file + ext)


def _sound(path):
    con = sqlite3.connect(path)
    try:
        return con.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    except sqlite3.DatabaseError:                               # trop abîmée pour être contrôlée
        return False
    finally:
        con.close()


@pytest.mark.parametrize("writes, sound", [(3, True), (400, False)])
def test_the_last_backup_really_takes_its_place(bot, tmp_path, capsys, writes, sound):
    g, store = bot
    _power_cut(g, store, writes)
    # À la main (un fichier copié sur l'autre), la sauvegarde est réécrite par
    # les restes de l'ancienne base : l'état illisible revient, ou pire.
    hand = tmp_path / "main"
    hand.mkdir()
    for ext in ("-wal", "-shm"):
        shutil.copyfile(g.db_file + ext, hand / ("b.db" + ext))
    shutil.copyfile(sauvegarde.backups(g)[-1], hand / "b.db")
    assert _sound(hand / "b.db") is sound
    with pytest.raises(systeme.UnreadableState):
        systeme.read_state(str(hand / "b.db"))
    # Par la commande : la sauvegarde, saine, et l'ancienne base gardée à côté.
    with pytest.raises(systeme.UnreadableState, match="état enregistré abîmé"):
        systeme.read_state(g.db_file)
    assert sauvegarde.restore(g, NOW) == 0
    said = capsys.readouterr().out
    assert "sauvegarde du 22/12/2026" in said and "1 position(s) paper" in said and "AUTO" in said
    assert systeme.read_state(g.db_file) == STATE and _sound(g.db_file)
    aside = tmp_path / "trendguard_paper.abime-2026-12-23-211000.db"
    assert aside.name in said and aside.exists() and (tmp_path / (aside.name + "-wal")).exists()
    with pytest.raises(systeme.UnreadableState):
        systeme.read_state(str(aside))
    assert not list(tmp_path.glob("*.tmp"))


def test_a_sound_base_or_a_running_bot_is_left_alone(bot, capsys):
    g, store = bot
    before = dict(STATE, last_equity=101.0)
    store.set_kv(systeme.STATE_KEY, before)                     # le bot a continué depuis la sauvegarde
    assert sauvegarde.restore(g, NOW) == 0 and "rien à restaurer" in capsys.readouterr().out
    locks = v29.acquire_instance_locks(g.lock_file, g.db_file)
    try:
        assert sauvegarde.restore(g, NOW) == 1 and "trendguard_bot.py stop" in capsys.readouterr().err
    finally:
        v29.release_locks(locks)
    assert systeme.read_state(g.db_file) == before


@pytest.mark.parametrize("lost", ["absente", "vide"])
def test_a_lost_base_comes_back(bot, lost, capsys):
    g, store = bot
    store.close()
    os.remove(g.db_file)
    if lost == "vide":
        open(g.db_file, "wb").close()
    assert sauvegarde.restore(g, NOW) == 0 and systeme.read_state(g.db_file) == STATE


def test_nothing_moves_without_a_sound_backup(bot, monkeypatch, capsys):
    g, store = bot
    store.close()
    with open(g.db_file, "wb") as fh:
        fh.write(b"pas une base" * 500)
    good = sauvegarde.backups(g)[-1]
    # Un autre programme garde la base ouverte (Windows) : l'ancienne reste à sa place.
    real = autonomy.replace_file

    def held(source, target, attempts=0):
        if target == g.db_file and source.endswith(".tmp"):
            raise PermissionError("accès refusé")
        real(source, target, 1)
    monkeypatch.setattr(autonomy, "replace_file", held)
    assert sauvegarde.restore(g, NOW) == 1 and "rien n'a été modifié" in capsys.readouterr().err
    monkeypatch.setattr(autonomy, "replace_file", real)
    assert open(g.db_file, "rb").read(12) == b"pas une base" and not [f for f in os.listdir(os.path.dirname(g.db_file))
                                                                     if "abime" in f or f.endswith(".tmp")]
    with open(good, "wb") as fh:                                # la seule sauvegarde est abîmée aussi
        fh.write(b"pas une base")
    assert sauvegarde.restore(g, NOW) == 1 and "Aucune sauvegarde saine" in capsys.readouterr().err
    assert open(g.db_file, "rb").read(12) == b"pas une base"


def test_a_bad_copy_never_takes_the_place_of_a_good_one(bot, monkeypatch):
    """Elle portait le nom du jour, passait pour « la dernière sauvegarde », et
    poussait dehors la plus ancienne, qui était bonne."""
    g, _store = bot
    dest = sauvegarde.folder(g)
    monkeypatch.setattr(sauvegarde, "copy_base", lambda source, target: (open(target, "wb").close(), "page 3 abîmée")[1])
    row = sauvegarde.backup_database(g.db_file, dest, "2026-12-23", keep=1)
    assert row["ok"] is False and "la précédente est gardée" in row["detail"] and "page 3 abîmée" in row["detail"]
    assert os.listdir(dest) == ["trendguard_paper-2026-12-22.db"]          # un seul fichier, sans -wal ni -shm
    assert controle.recovery(g, NOW.timestamp())["last"] == "trendguard_paper-2026-12-22.db"
    monkeypatch.undo()
    assert sauvegarde.backup_database(g.db_file, dest, "2026-12-23", keep=1)["ok"] is True
    assert os.listdir(dest) == ["trendguard_paper-2026-12-23.db"]


def test_your_fictitious_purses_are_copied_with_the_base(bot, tmp_path):
    """Votre trading manuel et l'équipe du trading auto sont à côté de la base
    Démo, même quand le bot est en Live : leur copie suit celle de la base en
    service."""
    g, _store = bot
    assert set(sauvegarde.FICTIVE) == {manuel.EXT, reperes.EXT, equipe.EXT, equipe.PURSE_EXT}
    for ext in sauvegarde.FICTIVE:
        (tmp_path / f"trendguard_paper{ext}").write_text(f"à vous : {ext}", encoding="utf-8")
    live, dest = tmp_path / "trendguard_live.db", tmp_path / "copies"
    assert sauvegarde.copy_base(g.db_file, str(live)) == "ok"
    for base, stem in ((g.db_file, "trendguard_paper"), (str(live), "trendguard_live")):
        assert sauvegarde.backup_database(base, str(dest), "2026-12-23")["ok"] is True
        for ext in sauvegarde.FICTIVE:
            assert (dest / f"{stem}-2026-12-23{ext}").read_text(encoding="utf-8") == f"à vous : {ext}"


def test_an_unreadable_base_is_told_before_anything_is_written(bot):
    g, store = bot
    store.conn.execute("UPDATE kv SET value='{abc' WHERE key=?", (systeme.STATE_KEY,))
    with pytest.raises(systeme.UnreadableState):
        sauvegarde.backup_database(g.db_file, sauvegarde.folder(g), "2026-12-23")
    assert os.listdir(sauvegarde.folder(g)) == ["trendguard_paper-2026-12-22.db"]
    assert "restaurer-base" in systeme.RESTORE and controle.SERVICE_RUNBOOK["base"] == "RB-BASE"
    assert "restaurer-base" in " ".join(controle.RUNBOOKS["RB-BASE"]["steps"])
