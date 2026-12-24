"""Suivi quotidien de vos sections (sections_suivi.py) et ce qu'on en montre
(sections_vue.py) : bougies complétées, portefeuille fictif rejoué, choix daté,
pannes, page, commande et phrases."""

import json
import types
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest
from test_sections import CRYPTOS, IDS, ask, markets, pair

from trendguard import capital_minimum as cm
from trendguard import cli, sections
from trendguard import multi_actifs as ma
from trendguard import sections_suivi as su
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
    assert [a for a, _s in world.asked] == ["btc", "eth", "xrp"]
    assert {r["key"] for r in book["table"]} == {"btc/usdt", "eth/usdt", "xrp/usdt", *OTHERS.columns}
    trial = book["trial"]
    assert (trial["until"], trial["equity"], trial["positions"]) == ("", sections.CAPITAL, [])     # rien d'antidaté
    assert "première décision à la clôture" in sv.trial_text(trial)
    world.asked.clear()
    assert world.read(DAY + timedelta(hours=9)) == book and not world.asked                         # une fois par jour
    later = world.read(DAY + timedelta(days=60))
    assert world.asked == [(a, "2026-08-31") for a in CRYPTOS]                                      # seulement ce qui manque
    trial = later["trial"]
    assert trial["start"] == "2026-09-01" and trial["until"] == later["day"] == "2026-10-30"
    assert [p["section"] for p in trial["pockets"]] == IDS and len(trial["curve"]) == 60
    assert sum(p["equity"] for p in trial["pockets"]) == pytest.approx(trial["equity"])
    held = 1 - sum(p["weight_pct"] for p in trial["positions"]) / 100
    assert trial["positions"] and 0 <= held < 1
    btc = CLOSE["btc"]
    assert trial["btc_pct"] == pytest.approx((btc["2026-10-30"] / btc["2026-09-01"] - 1) * 100)
    assert world.minimums == 2                                                                       # chaque semaine, pas chaque jour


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
    assert "curve" not in old and not sv.view(book, sections.read_choices(world.g), CRYPTOS)["pending"]
    book = world.read(DAY + timedelta(days=45))
    assert book["trial"]["until"] == "2026-10-15" and [p["section"] for p in book["trial"]["pockets"]] == ["crypto", "bonds"]
    assert book["archives"] == [old]                                          # l'essai terminé ne bouge plus


def test_every_section_closed_means_no_portfolio(world):
    world.read(DAY)
    sections.write_choice(world.g, ask(), None, CRYPTOS, DAY + timedelta(days=5))
    book = world.read(DAY + timedelta(days=6))
    assert book["trial"] is None and len(book["archives"]) == 1
    assert sv.trial_text(None).startswith("Aucune section ouverte")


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
    assert {r["code"] for r in book["table"] if r["section"] == "crypto"} == {"btc", "xrp"}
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
    assert where["usdjpy"] == "change USDJPY, 0,01 lot" and where["mc"] == "titre LVMUY, coté à New York"
    assert json.loads(json.dumps(seen, allow_nan=False)) == json.loads(json.dumps(seen))
    empty = sv.view(None, {"history": [], "unreadable": False}, CRYPTOS)
    assert empty["rows"] == [] and empty["grid"] == [] and empty["trial"] is None and not empty["pending"]


@pytest.mark.parametrize("question, counts", [
    ("Quel capital pour 5 cryptos, deux devises et un indice ?", {"crypto": 5, "forex": 2, "indices": 1}),
    ("12 matières premières et 3 obligations", {"commodities": 12, "bonds": 3}),
    ("three stocks, one currency and 10 coins", {"stocks": 3, "forex": 1, "crypto": 10}),
    ("combien faut-il pour trader ?", {}), ("le CAC 40 et l'or", {})])
def test_numbers_are_read_in_a_question(question, counts):
    assert sv.counts_in(question) == counts


def test_the_sum_is_explained(seen):
    text = sv.minimum_text(seen["rows"], {"crypto": 9, "indices": 1})
    assert text.startswith("Pour 3 cryptos et 1 indice : **") and "2 poches de" in text and "9 demandés, 3 achetables" in text
    one = sv.minimum_text(seen["rows"], {"bonds": 1})
    assert "poche" not in one and "Obligations d'État US" in one
    assert "Dites combien" in sv.minimum_text(seen["rows"], {})
    assert (sv.usdt(21.01), sv.usdt(1_000.0)) == ("22 USDT", "1 000 USDT")           # jamais arrondie en dessous


def test_the_other_way_round_says_what_a_sum_can_buy(seen):
    total = cm.estimate(seen["rows"], {"crypto": 3, "bonds": 1})["total"]
    text = sv.reach_text(seen["rows"], total, ["crypto", "bonds"])
    assert "en 2 poches égales" in text and "Cryptos : 3 achetables sur 3." in text
    assert "Cryptos : 0 achetables sur 3." in sv.reach_text(seen["rows"], 10, ["crypto"])


def test_the_command_shows_the_sections_and_the_sums(world, monkeypatch, tmp_path, capsys):
    from trendguard import savoir
    path = str(tmp_path / "savoir.db")
    base = savoir.Memory(path)
    base.put(su.KEY, world.read(DAY))
    base.close()
    gcfg = types.SimpleNamespace(savoir_db=path, **vars(world.g))
    monkeypatch.setattr(sv, "load_guard_config_from_env", lambda: gcfg)
    assert cli.TOOLS["sections"][0] == "sections_vue"
    assert sv.main([]) == 0
    out = capsys.readouterr().out
    assert "[x] Cryptos" in out and "ouvert le 01/09/2026" in out
    assert sv.main(["minimum"]) == 0 and "Les six" in capsys.readouterr().out
    assert sv.main(["minimum", "crypto=2", "devises=1"]) == 0
    assert capsys.readouterr().out.startswith("Pour 2 cryptos et 1 devise : ")
    assert sv.main(["avec", "1000"]) == 0
    assert capsys.readouterr().out.startswith("Avec 1 000 USDT en 6 poches égales de 166 USDT :")
    with pytest.raises(SystemExit):
        sv.main(["avec"])


def test_positions_and_values_are_finite(seen):
    trial = seen["trial"]
    numbers = [v for p in trial["positions"] for v in p.values() if isinstance(v, float)]
    assert numbers and np.isfinite(numbers).all()
    assert all(p["stop"] < p["price"] for p in trial["positions"])
