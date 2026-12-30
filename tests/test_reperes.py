"""Vos repères (trendguard/reperes.py) : alertes, listes et dessins."""

import json

import pytest

from trendguard import bougies as bo
from trendguard import reperes as rp
from trendguard.manuel_moteur import Bar, tick

DAY, NOW = 86_400, 1_798_640_000.0
D0 = NOW // DAY * DAY                                         # aujourd'hui, 00:00 UTC


def days(*prices, last=D0 - DAY):
    """Des clôtures de séances terminées, la dernière au jour `last`."""
    first = last - (len(prices) - 1) * DAY
    return [bo.Close(first + k * DAY, first + k * DAY + DAY, float(p)) for k, p in enumerate(prices)]


def marks(**more):
    now = [NOW]
    return rp.Marks(clock=lambda: now[0], **more), now


def bar(t, low, high, close, step=60):
    return Bar(t, t + step, (low + high) / 2, high, low, close)


# ---------- Alertes à tout moment ----------

def test_an_alert_rings_once_when_the_price_passes_its_level():
    m, _now = marks()
    m.watch({"kind": "au_dessus", "level": "110", "text": "  à   revoir "}, "or", 100.0, NOW, [])
    assert m.advance("or", [bar(NOW, 99, 109.9, 101)], []) == [] and m.advance("sp500", [bar(NOW, 1, 999, 5)], []) == []
    rung = m.advance("or", [bar(NOW + 60, 100, 112, 101), bar(NOW + 120, 100, 115, 101)], [])
    assert rung == [rp.Fired(NOW + 120, "or", "au_dessus", 110.0, 110.0, "à revoir", False)]
    assert m.alerts == [] and m.fired == rung and m.moving() == {}


def test_a_gap_beyond_the_level_rings_at_the_opening_price():
    m, _now = marks()
    m.watch({"kind": "en_dessous", "level": 90}, "or", 100.0, NOW, [])
    assert m.advance("or", [Bar(NOW + 60, NOW + 120, 85.0, 88.0, 84.0, 86.0)], [])[0].price == 85.0


def test_what_happened_before_the_alert_does_not_ring_it():
    """La bougie en cours quand l'alerte est posée a pu passer le niveau avant."""
    m, _now = marks()
    m.watch({"kind": "au_dessus", "level": 110}, "or", 100.0, NOW, [])
    assert m.advance("or", [bar(NOW - 30, 90, 130, 105)], []) == [] and len(m.alerts) == 1
    assert m.advance("or", [tick(NOW + 31, 111.0)], [])[0].price == 111.0


def test_an_alert_that_comes_back_waits_for_the_other_side_and_an_hour():
    m, _now = marks()
    m.watch({"kind": "au_dessus", "level": 110, "again": True}, "or", 100.0, NOW, [])
    ring = lambda t, *p: len(m.advance("or", [bar(NOW + t, *p)], []))             # noqa: E731
    assert ring(60, 108, 112, 111) == 1 and ring(5_000, 110.5, 114, 112) == 0     # toujours au-dessus
    assert ring(9_000, 105, 111, 108) == 0 and ring(9_100, 108, 112, 111) == 1    # redescendue, puis repassée
    assert ring(9_200, 105, 109, 108) == 0 and ring(9_300, 108, 112, 109) == 0    # moins d'une heure après
    assert ring(13_000, 108, 112, 109) == 1 and len(m.fired) == 3


def test_a_move_is_counted_from_the_last_close_of_that_day():
    """Le PC éteint trois jours : chaque bougie se compare à la clôture qui la
    précédait, pas à celle d'aujourd'hui."""
    m, _now = marks()
    closes = days(100, 100, 200)
    m.watch({"kind": "hausse", "level": "5"}, "or", 100.0, D0 - 2 * DAY, days(100))
    assert rp.threshold(m.alerts[0], closes, D0 - DAY + 5) == 105.0 and rp.threshold(m.alerts[0], closes, D0 + 5) == 210.0
    assert m.advance("or", [bar(D0 + 60, 198, 209, 205)], closes) == []            # +4,5 % seulement
    assert m.advance("or", [bar(D0 + 120, 205, 211, 205)], closes)[0].price == 210.0
    m.watch({"kind": "baisse", "level": 10}, "or", 200.0, D0, closes)
    assert m.closing() == ["or"] and m.advance("or", [bar(D0 + 180, 179, 199, 190)], closes)[0].price == pytest.approx(180.0)


# ---------- Alertes à la clôture ----------

def test_an_alert_at_the_close_judges_each_session_once():
    m, now = marks()
    m.watch({"kind": "plus_haut", "level": 5}, "or", 100.0, NOW, days(1, 2, 3, 4, 5, 6, 5))
    assert m.moving() == {} and m.closing() == ["or"]
    assert m.advance("or", [], days(1, 2, 3, 4, 5, 6, 5)) == []                    # rien de nouveau
    more = days(1, 2, 3, 4, 5, 6, 5, 7, last=D0)
    assert m.advance("or", [], more) == [rp.Fired(D0 + DAY, "or", "plus_haut", 5.0, 7.0, "", False)]
    m.watch({"kind": "plus_haut", "level": 5, "again": True}, "or", 5.0, NOW, days(1, 2, 3, 4, 5, 6, 5))
    assert len(m.advance("or", [], more)) == 1 and m.advance("or", [], more) == []


@pytest.mark.parametrize("kind, level, last, true", [
    ("rsi_haut", 70, 130, True), ("rsi_haut", 70, 90, False), ("rsi_bas", 30, 60, True), ("moyenne_haut", 10, 130, True),
    ("moyenne_bas", 10, 60, True), ("moyenne_bas", 10, 130, False), ("plus_haut", 20, 105, True), ("plus_bas", 20, 95, True)])
def test_the_conditions_at_the_close(kind, level, last, true):
    flat = [100 + (k % 2) for k in range(40)]
    assert rp.at_close(kind, level, [*flat, last]) is true
    assert rp.at_close(kind, level, [100.0, 101.0]) is None


def test_the_rsi_is_the_usual_one():
    """L'exemple publié par Wilder : 14 séances, RSI de 70,5 puis 66,3."""
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00]
    assert rp.rsi(closes[:15]) == pytest.approx(70.46, abs=0.05) and rp.rsi(closes) == pytest.approx(66.25, abs=0.05)
    assert rp.rsi([1.0] * 14) is None and rp.rsi([float(k) for k in range(20)]) == 100.0


@pytest.mark.parametrize("body, said", [
    ({"kind": "au_dessus", "level": 99}, "déjà remplie"), ({"kind": "en_dessous", "level": 101}, "déjà remplie"),
    ({"kind": "plus_haut", "level": 5}, "déjà remplie"), ({"kind": "rsi_haut", "level": 120}, "de 1 à 99"),
    ({"kind": "hausse", "level": "0,01"}, "de 0,1 à 100"), ({"kind": "au_dessus"}, "Choisissez"), ({"kind": "lune", "level": 3}, "Choisissez"),
    ({"kind": "au_dessus", "level": "abc"}, "ne se lit pas")])
def test_an_alert_that_makes_no_sense_is_refused(body, said):
    m, _now = marks()
    with pytest.raises(ValueError, match=said):
        m.watch(body, "or", 100.0, NOW, days(1, 2, 3, 4, 5, 6, 100))
    assert m.alerts == [] and m.count == 0
    with pytest.raises(ValueError, match="clôtures"):
        m.watch({"kind": "plus_haut", "level": 5}, "or", 100.0, NOW, [])


def test_the_number_of_alerts_is_bounded_and_they_can_be_removed(monkeypatch):
    monkeypatch.setattr(rp, "ALERTS_MOST", 2)
    m, _now = marks()
    for level in (110, 120):
        m.watch({"kind": "au_dessus", "level": level}, "or", 100.0, NOW, [])
    with pytest.raises(ValueError, match="2 alertes au plus"):
        m.watch({"kind": "au_dessus", "level": 130}, "or", 100.0, NOW, [])
    m.unwatch("1")
    assert [a.level for a in m.alerts] == [120.0]
    with pytest.raises(ValueError, match="n'existe plus"):
        m.unwatch(1)
    m.advance("or", [tick(NOW + 5, 125.0)], [])
    m.unwatch("sonnees")
    assert m.fired == []


# ---------- Listes ----------

def test_lists_are_made_renamed_and_removed(monkeypatch):
    m, _now = marks()
    m.put_list(" Mes   métaux ", ["or", "argent", "or"])
    m.put_list("Suivies", [])
    m.put_list("Métaux", ["or"], was="Mes métaux")
    assert m.view()["lists"] == [{"name": "Métaux", "keys": ["or"]}, {"name": "Suivies", "keys": []}]
    with pytest.raises(ValueError, match="déjà ce nom"):
        m.put_list("Suivies", [], was="Métaux")
    monkeypatch.setattr(rp, "LISTS_MOST", 2)
    for name, keys in (("", []), ("X", "or"), ("Une de trop", [])):
        with pytest.raises(ValueError):
            m.put_list(name, keys)
    m.drop_list("Suivies")
    with pytest.raises(ValueError):
        m.drop_list("Suivies")


# ---------- Dessins ----------

def test_drawings_are_checked_and_bounded(monkeypatch):
    m, _now = marks()
    line = {"tool": "tendance", "points": [[1, 2.5], [3, 4]], "color": "up", "text": "canal\nhaut", "extra": "x"}
    assert m.draw("or", [line]) == [{"tool": "tendance", "points": [[1.0, 2.5], [3.0, 4.0]], "color": "up", "text": "canal haut"}] == m.of("or")
    for wrong in ({"tool": "tendance", "points": [[1, 2]]}, {"tool": "fusée", "points": []}, {"tool": "horizontale", "points": [[1, "x"]]},
                  {"tool": "horizontale", "points": [[1, float("inf")]]}, "x", {"tool": "horizontale", "points": [5]}):
        with pytest.raises(ValueError):
            m.draw("or", [wrong])
    monkeypatch.setattr(rp, "DRAWN_ALL", 1)
    with pytest.raises(ValueError, match="en tout"):
        m.draw("sp500", [line])
    m.draw("or", [])
    assert m.of("or") == [] and m.drawn == {}


# ---------- Le fichier ----------

def test_the_file_is_kept_and_only_its_holder_writes_it(tmp_path):
    path = str(tmp_path / "x.reperes.json")
    m, now = marks(path=path)
    m.watch({"kind": "au_dessus", "level": 110}, "or", 100.0, NOW, [])
    m.put_list("Métaux", ["or"])
    m.draw("or", [{"tool": "horizontale", "points": [[1, 2]]}])
    m.advance("or", [bar(NOW + 60, 99, 101, 100)], [])
    m.settle()
    assert rp.Marks(path).alerts[0].since == NOW                                   # pas à chaque lecture
    now[0] += rp.SAVE_EVERY
    m.settle()
    again = rp.Marks(path)
    assert again.alerts[0].since == NOW + 120 and again.view() == m.view() and again.of("or") == m.of("or") and again.count == 1
    other = rp.Marks(path, mine=lambda: False)
    other.put_list("Autre", [])
    assert "Autre" not in rp.Marks(path).lists


def test_a_damaged_file_is_set_aside(tmp_path):
    path = tmp_path / "x.reperes.json"
    path.write_text(json.dumps({"alerts": [{"id": 1}], "drawn": {}}), encoding="utf-8")
    assert rp.Marks(str(path), mine=lambda: False).alerts == [] and path.exists()
    assert rp.Marks(str(path)).alerts == [] and not path.exists() and (tmp_path / "x.reperes.json.abime").exists()
