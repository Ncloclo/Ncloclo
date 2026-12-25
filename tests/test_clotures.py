"""La lecture des clôtures gardées (trendguard/clotures.py) : la même série que
pandas pour les trois formats du bot, un fichier absent ou coupé, et la page
des pays refaite seulement quand un cours a changé."""

from __future__ import annotations

import os
import types

import numpy as np
import pandas as pd
import pytest

from panel import data
from trendguard import brvm, clotures, pays, sections_suivi


def test_the_three_formats_read_as_pandas_reads_them(tmp_path):
    days = pd.bdate_range("2024-01-02", periods=300, tz="UTC", name="date")
    close = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, 300))), index=days, name="close")
    close.iloc[40] = np.nan                                                          # une séance vide
    market = str(tmp_path / "or.csv")
    close.to_csv(market, lineterminator="\r\n")                                      # Windows, heure et fuseau écrits
    pd.testing.assert_series_equal(clotures.read(market), close, check_freq=False, check_index_type=False)
    crypto = str(tmp_path / "btc.csv")
    pd.DataFrame({"time": days.strftime("%Y-%m-%d"), "PriceUSD": close.fillna(0).values,
                  "volume_reported_spot_usd_1d": 1e6}).to_csv(crypto, index=False)
    got = sections_suivi.closes(crypto)
    assert len(got) == 299 and got.index.equals(close.dropna().index) and got.iloc[-1] == close.iloc[-1]
    session = tmp_path / "snts.csv"
    session.write_text("date,close,volume\n2026-11-25,2590.0,\n2026-11-24,2585.0,10.0\n", encoding="utf-8")
    assert brvm.closes(str(session)).tolist() == [2585.0, 2590.0]                      # remise dans l'ordre


def test_a_missing_empty_or_cut_file(tmp_path):
    nothing = clotures.read(str(tmp_path / "rien.csv"))
    assert nothing.empty and str(nothing.index.tz) == "UTC"
    only_title = tmp_path / "titre.csv"
    only_title.write_text("date,close\n", encoding="utf-8")
    assert clotures.read(str(only_title)).empty
    cut = tmp_path / "coupe.csv"
    cut.write_text("date,close\n2026-12-22,10.5\n2026-12-23,11\n2026-12-2", encoding="utf-8")       # courant perdu
    assert clotures.read(str(cut)).tolist() == [10.5, 11.0]
    (tmp_path / "vide.csv").write_text("", encoding="utf-8")
    with pytest.raises(ValueError):
        clotures.read(str(tmp_path / "vide.csv"))


def test_the_countries_page_is_only_rebuilt_when_something_changed(tmp_path, monkeypatch):
    folder = tmp_path / "data_multi"
    folder.mkdir()
    code = pays.MARKETS[0]
    path = folder / f"{code}.csv"
    days = pd.bdate_range("2023-01-02", periods=400).strftime("%Y-%m-%d")
    path.write_text("date,close\n" + "".join(f"{d},{100 + k}\n" for k, d in enumerate(days)), encoding="utf-8")
    bot = data.BotData(types.SimpleNamespace(savoir=False), market=None)
    bot.multi_cache = str(folder)
    built = []
    real = pays.countries_view
    monkeypatch.setattr(pays, "countries_view", lambda *a: built.append(a[2]) or real(*a))
    first = bot.countries("1y")
    assert bot.countries("1y") is first and built == ["1y"]                            # gardée
    assert bot.countries("5y") is not first and built == ["1y", "5y"]                  # une autre durée de courbe
    path.write_text(path.read_text(encoding="utf-8") + "2026-12-24,900\n", encoding="utf-8")
    os.utime(path, (1_900_000_000, 1_900_000_000))
    closes = [r["index"]["close"] for r in bot.countries("1y")["rows"] if r["index"] and r["index"]["code"] == code]
    assert closes and set(closes) == {900.0} and built == ["1y", "5y", "1y"]
