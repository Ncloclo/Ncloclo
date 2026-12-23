"""Fonctions communes (trendguard/commun.py) : une seule écriture de chacune."""

import json
import math
from datetime import datetime, timezone

import numpy as np
import pytest

from trendguard import commun


def test_a_number_is_a_number_or_nothing():
    assert commun.as_number("1.5") == 1.5 and commun.as_number(0) == 0.0 and commun.as_number(np.float64(2)) == 2.0
    for bad in (None, "", "abc", float("nan"), float("inf"), "-inf", [], {}):
        assert commun.as_number(bad) is None, bad


def test_what_a_page_reads_is_strict_json():
    """NaN et infini n'existent pas en JSON : la page qui les lirait croirait
    ses données absentes."""
    raw = {"facteur": math.inf, "vide": np.nan, "n": np.int64(3), "ok": np.bool_(True), 2: (1.5, np.float32(0.5)),
           ("a", 1): [{"x": -math.inf}]}
    clean = commun.strict_json(raw)
    text = json.dumps(clean, allow_nan=False)
    assert json.loads(text) == {"facteur": None, "vide": None, "n": 3, "ok": True, "2": [1.5, 0.5],
                                "('a', 1)": [{"x": None}]}
    assert raw["facteur"] == math.inf                                     # l'objet lu n'est pas modifié


def test_moments_of_known_series():
    x = np.array([1.0, 2.0, 3.0, 4.0, 10.0])
    m, s, skew, kurt = commun.moments(x)
    assert m == 4.0 and s == pytest.approx(np.std(x, ddof=1))
    z = (x - 4.0) / s
    assert skew == pytest.approx((z ** 3).mean()) and skew > 0 and kurt == pytest.approx((z ** 4).mean())
    rng = np.random.default_rng(1)
    assert commun.moments(rng.normal(size=200_000))[3] == pytest.approx(3.0, abs=0.1)      # loi normale
    assert commun.moments(np.full(5, 2.0)) == (2.0, 0.0, 0.0, 3.0) and commun.moments(np.array([7.0]))[1] == 0.0


@pytest.mark.parametrize("now, expected", [
    ("2026-12-23T17:00", "2026-12-23"),        # mercredi, après la clôture
    ("2026-12-23T16:59", "2026-12-22"),        # avant : la séance de la veille
    ("2026-12-21T10:00", "2026-12-18"),        # lundi matin : vendredi
    ("2026-12-20T23:00", "2026-12-18"),        # dimanche : vendredi
])
def test_the_last_closed_session_is_a_week_day(now, expected):
    at = datetime.fromisoformat(now).replace(tzinfo=timezone.utc)
    assert commun.session_day(at, (17, 0)) == expected


def test_recent_is_counted_in_days_and_never_guesses():
    now = datetime(2026, 12, 23, 12, tzinfo=timezone.utc)
    assert commun.recent("2026-12-13T12:00:00", now, 10) and not commun.recent("2026-12-13T11:59:00", now, 10)
    assert not commun.recent(None, now, 10) and not commun.recent("hier", now, 10)
