"""Positionnement des fonds (trendguard/cot.py) : rapport COT de la CFTC, indice
COT du prompt v1.2 (§18.5) et avis de l'analyste positionnement (§5), sans
réseau."""

import json
from datetime import datetime, timedelta, timezone

import pytest

from trendguard import analyste as an
from trendguard import cot

NOW = datetime(2026, 12, 20, 3, tzinfo=timezone.utc)


def rows(nets, last="2026-12-15", oi=100_000):
    """Réponse de l'API (du plus récent au plus ancien, comme la CFTC)."""
    end = datetime.fromisoformat(last)
    out = []
    for k, net in enumerate(reversed(nets)):
        day = (end - timedelta(weeks=k)).date().isoformat()
        out.append({"report_date_as_yyyy_mm_dd": f"{day}T00:00:00.000", "open_interest_all": str(oi),
                    "m_money_positions_long_all": str(max(net, 0) + 1000),
                    "m_money_positions_short_all": str(max(-net, 0) + 1000)})
    return json.dumps(out).encode()


class Memory:
    def __init__(self):
        self.meta = {}

    def get(self, key, default=None):
        return self.meta.get(key, default)

    def put(self, key, value):
        self.meta[key] = value


def test_parse_orders_dedups_and_skips_bad_lines():
    raw = json.loads(rows([10, 20, 30]))
    raw.append({"report_date_as_yyyy_mm_dd": "illisible"})
    raw.append(dict(raw[0]))                                   # même date en double
    parsed = cot.parse(json.dumps(raw).encode())
    assert [r["net"] for r in parsed] == [10, 20, 30]
    assert parsed[0]["date"] < parsed[-1]["date"] and parsed[-1]["open_interest"] == 100_000
    with pytest.raises(ValueError):
        cot.parse(b'{"error": true}')


def test_cot_index_follows_the_prompt_formula():
    nets = list(range(0, 200))                                  # dernière valeur = plus haut de 3 ans
    assert cot.cot_index(nets) == pytest.approx(100.0)
    nets = [50] * 100 + [0, 100] + [25]
    assert cot.cot_index(nets) == pytest.approx(25.0)
    assert cot.cot_index([1] * 30) is None                     # moins d'un an
    assert cot.cot_index([7] * 100) is None                    # jamais bougé
    old_peak = [1000] + [0] * 160 + [10, 20]                   # le pic d'il y a plus de 3 ans ne compte plus
    assert cot.cot_index(old_peak) == pytest.approx(100.0)


def test_url_asks_one_contract_and_refuses_injection():
    url = cot.url_for("088691")
    assert url.startswith(cot.URL) and "088691" in url and "m_money_positions_long_all" in url
    with pytest.raises(ValueError):
        cot.url_for("088691' OR '1'='1")


def test_opinion_votes_only_at_extremes():
    def book(nets, last="2026-12-15"):
        return {"positions": {"or": cot.summarize("or", cot.parse(rows(nets, last)))}}
    hi = cot.opinion("or", book(list(range(100))), NOW)
    assert hi["vote"] and hi["avis"] == -cot.VOTE and "acheteurs" in hi["texte"] and hi["changerait"]
    lo = cot.opinion("or", book(list(range(100, 0, -1))), NOW)
    assert lo["vote"] and lo["avis"] == cot.VOTE and "vendeurs" in lo["texte"]
    mid = cot.opinion("or", book([0, 100] * 40 + [50]), NOW)
    assert not mid["vote"] and "non extrême" in mid["texte"] and not mid["manque"]
    stale = cot.opinion("or", book(list(range(100)), last="2026-11-01"), NOW)
    assert not stale["vote"] and "périmé" in stale["manque"]
    assert "Londres" in cot.opinion("brent", book(list(range(100))), NOW)["manque"]
    assert "COT" in cot.opinion("or", {}, NOW)["manque"]


def test_refresh_reads_each_contract_once_a_day_and_survives_a_failure():
    calls = []

    def fetch(url):
        calls.append(url)
        if "084691" in url:
            raise OSError("délai dépassé")
        return rows(list(range(100)))
    mem = Memory()
    book = cot.refresh(mem, NOW, fetch, markets=("or", "argent", "brent"))
    assert len(calls) == 2 and set(book["positions"]) == {"or"} and book["fetched_at"]
    assert book["error"] == "" and "argent" in book["errors"][0]
    assert cot.refresh(mem, NOW + timedelta(hours=2), fetch) == mem.get(cot.KEY)    # déjà lu aujourd'hui
    assert len(calls) == 2
    failed = cot.refresh(Memory(), NOW, lambda url: (_ for _ in ()).throw(OSError("hors ligne")), markets=("or",))
    assert failed["error"] and "fetched_at" not in failed
    assert "Or (COMEX)" in cot.render(book, NOW) and "non couvert" in cot.render(book, NOW)


def test_the_analyst_positioning_expert_uses_the_cot():
    import numpy as np
    import pandas as pd
    days = pd.bdate_range(end="2026-12-18", periods=1500, tz="UTC")
    rng = np.random.default_rng(5)
    close = pd.DataFrame({c: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(days)))) for c in an.CODES + an.SUPPORT},
                         index=days)
    book = {"positions": {"or": cot.summarize("or", cot.parse(rows(list(range(100)))))}}
    a = an.analyse("or", close, NOW, {}, [], cot_book=book)
    assert a["avis_experts"]["positionnement"] == -cot.VOTE
    assert any(x["famille"] == "positionnement" and "indice COT" in x["texte"] for x in a["arguments"])
    assert not any("COT" in m for m in a["donnees_manquantes"])
    b = an.analyse("brent", close, NOW, {}, [], cot_book=book)
    assert b["avis_experts"]["positionnement"] is None and any("Londres" in m for m in b["donnees_manquantes"])
    without = an.analyse("or", close, NOW, {}, [])
    assert without["avis_experts"]["positionnement"] is None
