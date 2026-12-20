"""Climat (trendguard/enso.py) : oscillation ENSO lue dans l'indice ONI de la
NOAA (prompt v1.2, §5 « météo et ENSO »), et l'expert climat de l'analyste,
qui informe sans voter ; sans réseau."""

from datetime import datetime, timedelta, timezone

from trendguard import analyste as an
from trendguard import enso

NOW = datetime(2026, 12, 20, 3, tzinfo=timezone.utc)


def oni(values, last=("SON", 2026)):
    """Fichier ONI de la NOAA : en-tête, puis un trimestre par ligne, le
    dernier étant `last`."""
    season, year = last
    i = enso.SEASONS.index(season) + 12 * year
    lines = [" SEAS  YR   TOTAL   ANOM"]
    for k, v in enumerate(values):
        j = i - (len(values) - 1 - k)
        lines.append(f"  {enso.SEASONS[j % 12]} {j // 12}  27.00  {v:5.2f}")
    return "\n".join(lines).encode("ascii")


class Memory:
    def __init__(self):
        self.meta = {}

    def get(self, key, default=None):
        return self.meta.get(key, default)

    def put(self, key, value):
        self.meta[key] = value


def test_parse_keeps_order_and_skips_bad_lines():
    raw = oni([0.1, -0.2]) + b"\n  XYZ 2026  27.0  0.3\n  SON 20x6  27.0 0.3\n  OND 2026  27.0 -99.9\n"
    rows = enso.parse(raw)
    assert [(r["saison"], r["annee"], r["anomalie"]) for r in rows] == [("ASO", 2026, 0.1), ("SON", 2026, -0.2)]


def test_seasons_are_dated_and_named_in_french():
    assert enso.season_label("SON", 2026) == "sept.-nov. 2026"
    assert enso.season_label("DJF", 2027) == "déc.-févr. 2027"
    assert enso.season_end("SON", 2026).date().isoformat() == "2026-11-30"
    assert enso.season_end("OND", 2026).date().isoformat() == "2026-12-31"
    assert enso.season_end("NDJ", 2026).date().isoformat() == "2027-01-31"
    assert enso.season_end("DJF", 2028).date().isoformat() == "2028-02-29"


def test_phase_follows_the_noaa_definition():
    el = enso.summarize(enso.parse(oni([0.0, 0.6, 0.9, 1.2, 1.6, 2.1])))
    assert el["phase"] == "el_nino" and el["installe"] and el["trimestres"] == 5 and el["force"] == "très fort"
    assert el["tendance"] == 1.2                                                 # 2,1 − 0,9 (trois trimestres plus tôt)
    forming = enso.summarize(enso.parse(oni([0.0, 0.0, 0.6, 0.7])))
    assert forming["phase"] == "el_nino" and not forming["installe"] and forming["force"] == "faible"
    la = enso.summarize(enso.parse(oni([-0.5, -0.8, -1.1, -1.2, -1.0])))
    assert la["phase"] == "la_nina" and la["installe"] and la["force"] == "modéré"
    neutral = enso.summarize(enso.parse(oni([1.0, 0.4])))
    assert neutral["phase"] == "neutre" and neutral["force"] == "" and neutral["trimestres"] == 0
    assert "installé" in enso.phase_text(el) and "en formation" in enso.phase_text(forming)
    assert enso.phase_text(neutral).startswith("ENSO neutre")


def test_opinion_informs_without_voting():
    book = {"etat": enso.summarize(enso.parse(oni([0.6, 0.9, 1.2, 1.6, 2.1])))}
    ble = enso.opinion("ble", book, NOW)
    assert ble["vote"] is False and ble["avis"] == 0.0 and "Australie" in ble["effet"] and "soutien" in ble["effet"]
    assert "non mesuré" in ble["effet"] and "El Niño" in ble["donnee"]
    assert enso.opinion("or", book, NOW) == {"avis": 0.0, "vote": False, "donnee": "", "effet": "", "manque": ""}
    assert "chauffage" in enso.opinion("gaz", book, NOW)["effet"]                    # décembre : saison de chauffe
    assert "chauffage" in enso.opinion("gaz", book, datetime(2027, 1, 20, tzinfo=timezone.utc))["effet"]
    assert "hors saison" in enso.opinion("gaz", book, NOW.replace(month=7))["effet"]
    assert "périmé" in enso.opinion("ble", book, NOW + timedelta(days=120))["manque"]
    assert "périmé" in enso.opinion("ble", {}, NOW)["manque"]


def test_refresh_once_a_week_and_keeps_the_last_phase_on_failure():
    calls = []

    def fetch(url):
        calls.append(url)
        return oni([0.6, 0.9, 1.2, 1.6, 2.1])
    mem = Memory()
    book = enso.refresh(mem, NOW, fetch)
    assert calls == [enso.URL] and book["etat"]["phase"] == "el_nino" and book["fetched_at"] and not book["error"]
    assert enso.refresh(mem, NOW + timedelta(days=2), fetch) == mem.get(enso.KEY) and len(calls) == 1
    failed = enso.refresh(mem, NOW + timedelta(days=8), lambda url: (_ for _ in ()).throw(OSError("hors ligne")))
    assert failed["error"] and failed["etat"]["phase"] == "el_nino"                  # la dernière phase est gardée
    text = enso.render(failed, NOW)
    assert "El Niño" in text and "Effet habituel d'El Niño" in text and "Information seulement" in text
    assert "rien de lu" in enso.render({}, NOW)


def test_the_analyst_climate_expert_reports_enso_without_voting():
    import numpy as np
    import pandas as pd
    days = pd.bdate_range(end="2026-12-18", periods=1500, tz="UTC")
    rng = np.random.default_rng(5)
    close = pd.DataFrame({c: 100 * np.exp(np.cumsum(rng.normal(0, 0.01, len(days)))) for c in an.CODES + an.SUPPORT},
                         index=days)
    book = {"etat": enso.summarize(enso.parse(oni([0.6, 0.9, 1.2, 1.6, 2.1])))}
    a = an.analyse("sucre", close, NOW, {}, [], enso_book=book)
    assert a["avis_experts"]["climat"] is None and "climat" not in a["poids"]           # n'entre pas dans le vote
    meteo = [x for x in a["arguments"] if x["famille"] == "meteo"]
    assert [x["origine"] for x in meteo] == ["D", "C"] and "mousson" in meteo[1]["texte"]
    assert any(x["quoi"].startswith("climat : El Niño") for x in a["a_surveiller"][:4])    # visible dans le rapport
    assert "geopolitique" == list(a["avis_experts"])[-1]                              # le géopolitologue reste dernier
    gold = an.analyse("or", close, NOW, {}, [], enso_book=book)
    assert not any(x["famille"] == "meteo" for x in gold["arguments"])
    assert not any(x["quoi"].startswith("climat") for x in gold["a_surveiller"])
    assert not any("ENSO" in m for m in gold["donnees_manquantes"])
    without = an.analyse("sucre", close, NOW, {}, [])
    assert any("ENSO" in m for m in without["donnees_manquantes"])
