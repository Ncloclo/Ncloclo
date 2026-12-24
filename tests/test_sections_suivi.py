"""Suivi quotidien de vos sections (sections_suivi.py) et ce qu'on en montre
(sections_vue.py) : bougies complétées, portefeuille fictif rejoué, choix daté,
pannes, page et commande. Les phrases : test_sections_texte.py."""

import json
import logging
import types
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from test_panel import _cfg
from test_sections import CRYPTOS, IDS, ask, markets, pair

import v29
from trendguard import cli, cryptos, sections, systeme
from trendguard import multi_actifs as ma
from trendguard import sections_suivi as su
from trendguard import sections_texte as tx
from trendguard import sections_vue as sv

CLOSE, VOLUME, OTHERS = markets(900, "2024-06-01")          # du 01/06/2024 au 17/11/2026
DAY = datetime(2026, 9, 1, 0, 30, tzinfo=timezone.utc)      # la bougie du 31/08 vient de se clore


class Memory(dict):
    def put(self, key, value):
        self[key] = json.loads(json.dumps(value))             # comme la base : du JSON


class World:
    """Le bot, ses fichiers, Binance et Yahoo, dans un dossier à part."""

    def __init__(self, folder):
        self.g = types.SimpleNamespace(lock_file=str(folder / "bot.lock"), universe=("BTC", "ETH", "XRP"))
        self.cache, self.markets = str(folder / "bougies"), str(folder / "marches")
        self.memory, self.asked, self.down, self.minimums = Memory(), [], set(), 0
        (folder / "marches").mkdir()
        self.publish(OTHERS)

    def publish(self, others):
        for code in others.columns:
            others[code].rename("close").to_frame().to_csv(f"{self.markets}/{code}.csv", index_label="date")

    def fetch(self, bases, since, now):
        a = bases[0]
        self.asked.append((a, since))
        if a in self.down:
            return pd.DataFrame(), pd.DataFrame(), {a: "délai dépassé"}
        kept = CLOSE.loc[since:str((now - timedelta(days=1)).date()), [a]]
        return kept, VOLUME.reindex(kept.index)[[a]], {}

    def get(self, url):
        if url == cryptos.ASSETS_URL:
            rows = (("BTC", "Bitcoin", []), ("ETH", "Ethereum", []), ("XRP", "XRP", []), ("PAXG", "PAX Gold", ["tCommodities"]),
                    ("NVDAB", "NVIDIA (bStocks)", ["bStocks"]))
            return json.dumps({"data": [{"assetCode": c, "assetName": n, "tags": tags} for c, n, tags in rows]}).encode()
        self.minimums += 1
        return json.dumps({"symbols": [pair(a) for a in ("BTC", "ETH", "XRP", "PAXG", "NVDAB")]}).encode()

    def read(self, now, **kw):
        return su.refresh(self.memory, now, self.g, self.cache, self.markets, self.get, self.fetch, **kw)


@pytest.fixture
def world(tmp_path):
    return World(tmp_path)


def test_the_first_reading_opens_a_trial_and_the_next_day_values_it(world):
    book = world.read(DAY)
    assert book["error"] == "" and book["day"] == "2026-08-31" and book["since"] == "2026-09-01"
    assert sorted(a for a, _s in world.asked) == ["btc", "eth", "xrp"] and book["names"]["btc"] == "Bitcoin"
    assert {r["key"] for r in book["table"]} == {"btc/usdt", "eth/usdt", "xrp/usdt", *OTHERS.columns}
    trial = book["trial"]
    assert (trial["until"], trial["equity"], trial["positions"]) == ("", sections.CAPITAL, [])     # rien d'antidaté
    assert trial["closed"] == []
    assert "première décision à la clôture" in tx.trial_text(trial)
    world.asked.clear()
    assert world.read(DAY + timedelta(hours=9)) == book and not world.asked                         # une fois par jour
    later = world.read(DAY + timedelta(days=60))
    assert sorted(world.asked) == [(a, "2026-08-31") for a in CRYPTOS]                              # seulement ce qui manque
    trial = later["trial"]
    assert trial["start"] == "2026-09-01" and trial["until"] == later["day"] == "2026-10-30"
    assert [p["section"] for p in trial["pockets"]] == IDS and len(trial["curve"]) == 60
    assert sum(p["equity"] for p in trial["pockets"]) == pytest.approx(trial["equity"])
    held = 1 - sum(p["weight_pct"] for p in trial["positions"]) / 100
    assert trial["positions"] and 0 <= held < 1
    btc = CLOSE["btc"]
    assert trial["btc_pct"] == pytest.approx((btc["2026-10-30"] / btc["2026-09-01"] - 1) * 100)
    assert world.minimums == 2                                                                       # chaque semaine, pas chaque jour


def test_the_closed_trades_tell_their_result(world):
    """La page « Positions et ventes » : chaque vente du portefeuille fictif, la plus récente d'abord."""
    world.read(DAY - timedelta(days=300))
    trial = world.read(DAY + timedelta(days=60))["trial"]
    assert 0 < len(trial["closed"]) <= su.CLOSED and trial["trades"] >= len(trial["closed"])
    assert [t["until"] for t in trial["closed"]] == sorted((t["until"] for t in trial["closed"]), reverse=True)
    one = trial["closed"][0]
    assert set(one) == {"key", "code", "section", "name", "since", "until", "entry", "exit", "pnl", "pnl_pct", "r", "reason"}
    assert one["since"] < one["until"] and one["pnl_pct"] == pytest.approx((one["exit"] / one["entry"] - 1) * 100)


def test_the_trial_is_the_replay_of_the_rule_and_heals_with_the_prices(world):
    """Un cours corrigé après coup corrige aussi le passé."""
    world.read(DAY)
    before = world.read(DAY + timedelta(days=30))["trial"]["equity"]
    fixed = OTHERS.copy()
    fixed.loc["2026-09-10":] *= 1.5
    world.publish(fixed)
    world.memory[ma.KEY] = {"tried_at": "2026-10-01T01:40:00+00:00"}        # marchés relus : refait tout de suite
    after = world.read(DAY + timedelta(days=30, hours=2))
    assert after["trial"]["equity"] != before and after["trial"]["start"] == "2026-09-01"


def test_another_choice_archives_the_trial_and_opens_a_new_one(world):
    world.read(DAY)
    world.read(DAY + timedelta(days=30))
    choose = DAY + timedelta(days=30, hours=8)                               # le 01/10 à 08:30
    sections.write_choice(world.g, ask(crypto={"on": True}, bonds={"on": True}), 500, CRYPTOS, choose)
    seen = sv.view(world.memory[su.KEY], sections.read_choices(world.g), CRYPTOS)
    assert seen["pending"] and seen["capital"] == 500 and [s["id"] for s in seen["sections"] if s["on"]] == ["crypto", "bonds"]
    book = world.read(choose + timedelta(minutes=15))                        # sans attendre le lendemain
    assert book["trial"]["sections"] == ["crypto", "bonds"] and book["trial"]["until"] == ""
    old, = book["archives"]
    assert (old["start"], old["end"], old["until"], old["capital"]) == ("2026-09-01", "2026-09-30", "2026-09-30", 1_000.0)
    assert not {"curve", "closed"} & set(old) and not sv.view(book, sections.read_choices(world.g), CRYPTOS)["pending"]
    book = world.read(DAY + timedelta(days=45))
    assert book["trial"]["until"] == "2026-10-15" and [p["section"] for p in book["trial"]["pockets"]] == ["crypto", "bonds"]
    assert book["archives"] == [old]                                          # l'essai terminé ne bouge plus


def test_every_section_closed_means_no_portfolio(world):
    world.read(DAY)
    sections.write_choice(world.g, ask(), None, CRYPTOS, DAY + timedelta(days=5))
    book = world.read(DAY + timedelta(days=6))
    assert book["trial"] is None and len(book["archives"]) == 1
    assert tx.trial_text(book["trial"]).startswith("Aucune section ouverte")


def test_a_missing_candle_is_neither_a_loss_nor_forgotten(world):
    """Une crypto non relue garde son dernier cours (pas un retrait à −50 %), et elle est redemandée une heure après, trois fois au plus."""
    world.read(DAY)
    good = world.read(DAY + timedelta(days=30))
    world.down = {"xrp"}
    book = world.read(DAY + timedelta(days=31))
    assert book["error"] == "" and book["unread"] == ["xrp"] and book["day"] == "2026-10-01"
    assert book["trial"]["equity"] > 0.9 * good["trial"]["equity"]
    held = {p["key"] for p in good["trial"]["positions"] if p["section"] == "crypto"}
    assert "xrp/usdt" not in held or "xrp/usdt" in {p["key"] for p in book["trial"]["positions"]}
    now, tries = DAY + timedelta(days=31), 0
    for _ in range(8):
        now += timedelta(hours=1)
        tries += su.due(world.memory[su.KEY], now, book["seen"])
        world.read(now)
    assert tries == su.TRIES
    world.down = set()
    assert world.read(DAY + timedelta(days=32))["unread"] == []


def test_without_bitcoin_nothing_is_decided_and_the_last_result_stays(world):
    good = world.read(DAY)
    world.down = {"btc"}
    book = world.read(DAY + timedelta(days=1))
    assert "bitcoin" in book["error"] and book["trial"] == good["trial"] and book["day"] == good["day"]
    assert not su.due(book, DAY + timedelta(days=1, minutes=59)) and su.due(book, DAY + timedelta(days=1, hours=1))
    world.down = set()
    assert world.read(DAY + timedelta(days=1, hours=1))["error"] == ""


def test_other_cryptos_in_the_settings_do_not_rewrite_the_past(world):
    world.g.universe = ("BTC", "ETH")
    world.read(DAY)
    before = world.read(DAY + timedelta(days=30))["trial"]
    world.g.universe = ("BTC", "XRP")
    book = world.read(DAY + timedelta(days=31))
    assert [u["cryptos"] for u in book["universes"]] == [["btc", "eth"], ["btc", "xrp"]]
    assert {r["code"] for r in book["table"] if r["section"] == "crypto"} == {"btc", "eth", "xrp"}      # toutes suivies
    assert dict(map(tuple, book["trial"]["curve"]))["2026-09-30"] == dict(map(tuple, before["curve"]))["2026-09-30"]


def test_an_unreadable_choice_keeps_the_last_one_applied(world):
    sections.write_choice(world.g, ask(bonds={"on": True}), 700, CRYPTOS, DAY)
    world.read(DAY)
    with open(world.g.lock_file.replace(".lock", ".sections.json"), "w", encoding="utf-8") as fh:
        fh.write("{")
    book = world.read(DAY + timedelta(days=2))
    assert book["trial"]["sections"] == ["bonds"] and book["trial"]["capital"] == 700
    seen = sv.view(book, sections.read_choices(world.g), CRYPTOS)
    assert seen["unreadable"] and seen["capital"] == 700 and not seen["pending"]


def test_the_minimums_of_binance_survive_a_failure(world):
    book = world.read(DAY)
    assert set(book["filters"]) == {"BTC", "ETH", "XRP", "PAXG", "NVDAB"}

    def broken(url):
        raise TimeoutError("timed out")
    world.get = broken
    book = world.read(DAY + timedelta(days=8))
    assert book["error"] == "" and book["filters_error"] and set(book["filters"]) >= {"BTC", "ETH"}


# ---------- Ce qu'on en montre ----------

@pytest.fixture(scope="module")
def seen(tmp_path_factory):
    w = World(tmp_path_factory.mktemp("sections"))
    w.read(DAY)
    return sv.view(w.read(DAY + timedelta(days=60)), sections.read_choices(w.g), CRYPTOS)


def test_the_page_shows_the_six_sections_side_by_side(seen):
    assert [s["id"] for s in seen["sections"]] == IDS and all(s["on"] for s in seen["sections"])
    assert {s["id"]: (s["usable"], s["followed"]) for s in seen["sections"]} == {
        "crypto": (3, 3), "forex": (2, 2), "commodities": (1, 1), "indices": (1, 1), "stocks": (2, 2), "bonds": (1, 1)}
    assert seen["grid"][0]["n"] == 1 and set(seen["grid"][0]["cells"]) == set(IDS)
    where = {r["key"]: r["where"] for r in seen["rows"]}
    assert where["btc/usdt"] == "Binance (BTC)" and where["cac40"] == "fonds EWQ, coté à New York"
    assert where["usdjpy"] == "change USDJPY, 0,01 lot" and where["mc"] == "titre entier LVMUY"
    assert seen["known"]["crypto"] == CRYPTOS and {"or", "cacao"} <= set(seen["known"]["commodities"])
    assert "or" in seen["studied"]["commodities"] and "cacao" not in seen["studied"]["commodities"]
    assert seen["sections"][0]["study"] == {"auto": [1.77, 0.75], "all": [1.0, 0.04]}
    assert json.loads(json.dumps(seen, allow_nan=False)) == json.loads(json.dumps(seen))
    empty = sv.view(None, {"history": [], "unreadable": False}, CRYPTOS)
    assert empty["rows"] == [] and empty["grid"] == [] and empty["trial"] is None and not empty["pending"]


def test_the_command_shows_the_sections_and_the_sums(world, monkeypatch, tmp_path, capsys):
    from trendguard import savoir
    path = str(tmp_path / "savoir.db")
    base = savoir.Memory(path)
    base.put(su.KEY, world.read(DAY))
    base.close()
    gcfg = _cfg(tmp_path, savoir_db=path, **vars(world.g))
    monkeypatch.setattr(sv, "load_guard_config_from_env", lambda: gcfg)
    assert cli.TOOLS["sections"][0] == "sections_vue"
    assert sv.main([]) == 0
    out = capsys.readouterr().out
    assert "[x] Cryptos" in out and "ouvert le 01/09/2026" in out
    assert sv.main(["minimum"]) == 0 and "Les six" in capsys.readouterr().out
    assert sv.main(["minimum", "crypto=2", "devises=1"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Pour 2 cryptos et 1 devise : ") and "**" not in out and "argent fictif" in out
    assert sv.main(["minimum", "devises"]) == 0 and "- Devises : 1 : " in capsys.readouterr().out
    assert sv.main(["minimum", "btc", "nvidia"]) == 0 and "- Nvidia : " in capsys.readouterr().out
    assert sv.main(["avec", "5000"]) == 0
    assert capsys.readouterr().out.startswith("Avec 5 000 USDT, en 6 poches égales de 833 USDT :")
    with pytest.raises(SystemExit):
        sv.main(["avec"])
    # Une relecture suit les cryptos du bot, pas celles d'un fichier .env qu'il n'applique pas encore.
    store = v29.Store(gcfg.db_file, logging.getLogger("essai"))
    store.set_kv(systeme.STATE_KEY, {"reglages": {"TG_UNIVERSE": ["BTC", "SOL"]}})
    store.close()
    read = []
    monkeypatch.setattr(su, "refresh", lambda memory, now, g, *_paths, **_kw: read.append(g.universe))
    assert sv.main(["lire"]) == 0 and read == [("BTC", "SOL")]


def test_positions_and_values_are_finite(seen):
    trial = seen["trial"]
    numbers = [v for p in trial["positions"] for v in p.values() if isinstance(v, float)]
    assert numbers and np.isfinite(numbers).all()
    assert all(p["stop"] < p["price"] for p in trial["positions"])
