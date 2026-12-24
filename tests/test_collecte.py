"""Collecte (collecte.py) : une lecture d'Internet, source par source."""

import types
from datetime import datetime, timezone

import pytest

from trendguard import cli, collecte, savoir

NOW = datetime(2026, 12, 23, 15, 0, 0, tzinfo=timezone.utc)
STAMP = NOW.isoformat(timespec="seconds")
GCFG = types.SimpleNamespace(universe=("BTC", "ETH"), watch_db="", paper_capital=10_000.0)


@pytest.fixture()
def quiet_texts(monkeypatch):
    """Les textes (presse, forums) ne sont pas lus : seuls les carnets comptent ici."""
    seen = {}

    def texts(memory, universe, held, now, watch_db=""):
        seen.update(universe=universe, held=held)
        return {"read": {"presse": 4, "forum": 1}, "errors": seen.get("errors", []), "partial": seen.get("partial", [])}
    monkeypatch.setattr(savoir, "collect", texts)
    return seen


def test_a_broken_source_is_said_and_never_stops_the_next_ones(quiet_texts):
    def works(memory, now, gcfg):
        yield "source A : 3 lignes"

    def breaks(memory, now, gcfg):
        yield "source B : début"
        raise OSError("page introuvable")
    quiet_texts.update(errors=["Hacker News"], partial=["StockTwits"])
    said = []
    collecte.collect(None, GCFG, ["btc"], NOW, said.append,
                     ((breaks, "source B illisible"), (works, "source A illisible")))
    assert said == ["2026-12-23 15:00:00 UTC source B : début",
                    "2026-12-23 15:00:00 UTC source B illisible : page introuvable",
                    "2026-12-23 15:00:00 UTC source A : 3 lignes",
                    "2026-12-23 15:00:00 UTC lecture : 5 texte(s) ; en panne : Hacker News ; en partie : StockTwits"]
    assert quiet_texts["universe"] == ["btc", "eth"] and quiet_texts["held"] == ["btc"]


def test_only_a_book_read_just_now_is_written_in_the_log():
    def lines(book):
        return list(collecte._outcome("BRVM", book, NOW, lambda b: f"{b['n']} actions"))
    assert lines({"tried_at": STAMP, "n": 46}) == ["BRVM : 46 actions"]
    assert lines({"tried_at": STAMP, "error": "délai dépassé"}) == ["BRVM : lecture ratée (délai dépassé)"]
    assert lines({"tried_at": "2026-12-23T09:00:00+00:00", "n": 46}) == [] and lines({}) == []


def test_every_source_is_read_once_and_its_failure_has_its_own_words(quiet_texts, monkeypatch):
    """Toutes les sources en panne à la fois : une ligne chacune, et la lecture se termine."""
    def down(*_a, **_k):
        raise OSError("hors ligne")
    names = ("evenements", "bibliotheque", "flux", "multi_actifs", "sections_suivi", "cot", "enso", "analyste", "brvm",
             "bourses", "courtiers", "pays")
    for name in names:
        monkeypatch.setattr(getattr(collecte, name), "refresh", down)
    said = []
    collecte.collect(None, GCFG, [], NOW, said.append)
    assert len(collecte.READINGS) == len(names) == len({text for _read, text in collecte.READINGS})
    assert [s for s in said if s.endswith(" : hors ligne")] == said[:-1] and len(said) == len(names) + 1


def test_the_command_shows_the_assessment_or_reads(quiet_texts, monkeypatch, tmp_path, capsys):
    gcfg = types.SimpleNamespace(savoir_db=str(tmp_path / "savoir.db"), **vars(GCFG))
    monkeypatch.setattr(collecte, "load_guard_config_from_env", lambda: gcfg)
    monkeypatch.setattr(collecte, "READINGS", ())
    assert cli.TOOLS["savoir"][0] == "collecte"
    assert collecte.main([]) == 0 and capsys.readouterr().out.strip() == savoir.render(
        savoir.summary(savoir.Memory(":memory:"), "2026-12-23")).strip()
    monkeypatch.setattr(collecte.collect, "__defaults__", (print, ()))
    assert collecte.main(["collecter", "--detenues", "btc,"]) == 0
    assert "lecture : 5 texte(s) ; toutes les sources lues" in capsys.readouterr().out
    assert quiet_texts["held"] == ["btc"]
