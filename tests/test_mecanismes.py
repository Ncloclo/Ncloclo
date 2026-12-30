"""Pourquoi un marché bouge (trendguard/mecanismes*.py) : le bot reconnaît la
cause et l'effet d'une question, donne une raison relue, dit ce que les cours en
montrent, et où la vérifier. Aucun réseau : des cours inventés."""

import re
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
import pandas as pd
import pytest
from commun_valeurs import everything

import v29
from trendguard import mecanismes as m
from trendguard import mecanismes_mesure as measure
from trendguard import mecanismes_texte as texts
from trendguard import mecanismes_valeurs as named
from trendguard import valeurs
from trendguard.analyste import EXPECTED
from trendguard.cyber import ALLOWLIST
from trendguard.mecanismes_liens import LINKS
from trendguard.mecanismes_mots import APART, CONCEPTS, KIN, MEASURED, OF_SECTION, SERIES
from trendguard.mecanismes_preuves import PROOFS
from trendguard.texte import plain

SIGN = {1: "+", -1: "-"}
ASKED = [tuple(x.strip() for x in line.split("|")) for line in Path(__file__).with_name("pourquoi_questions.txt").read_text("utf-8").splitlines()
         if line and not line.startswith("#")]
ROWS = valeurs.unread()


def read(question):
    """Ce que le bot lit d'une question : (sorte, première raison)."""
    got = m.answer(question, named.values_in(question, ROWS))
    if got is None:
        return "-", ""
    r = got.reasons[0] if got.reasons else None
    return got.kind, f"{r.cause}{SIGN[r.way]} {r.effect}{SIGN[r.then]}" if r else ""


# ---------- Lire la question ----------

@pytest.mark.parametrize("question, kind, reason", ASKED)
def test_a_question_gets_its_reason(question, kind, reason):
    assert read(question) == (kind, reason)


def test_the_bot_itself_is_never_a_market():
    for q in ("Pourquoi le bot vend l'or quand les taux montent ?", "Pourquoi ta stratégie achète quand le dollar baisse ?",
              "Why does your rule sell gold when rates rise?"):
        assert m.answer(q) is None, q


def test_a_value_is_named_and_not_replaced_by_its_kind():
    got = m.answer("Pourquoi Nvidia baisse quand les taux montent ?", named.values_in("Pourquoi Nvidia baisse quand les taux montent ?", ROWS))
    text = texts.write(got).text()
    assert text.startswith("**En général, quand les taux d'intérêt montent, Nvidia baisse.**") and "**Nvidia** : ce qui vaut pour" in text


# ---------- Les raisons ----------

def test_every_reason_is_written_twice_and_links_two_known_things():
    seen = set()
    for x in LINKS:
        at = f"{x.cause} → {x.effect}"
        assert {x.cause, x.effect} <= set(CONCEPTS) and x.cause != x.effect and abs(x.sign) == abs(x.way) == 1, at
        assert (x.cause, x.effect) not in seen, at
        seen.add((x.cause, x.effect))
        for text in (*x.why, *x.but):
            assert text == text.strip() and text.endswith((".", "»", ".”")) and "  " not in text and text[0].isupper(), at
        assert x.why[0] != x.why[1] and x.but[0] != x.but[1], at
    assert set(KIN) | {c for kin in KIN.values() for c in kin} | set(OF_SECTION.values()) | set(SERIES) | set(MEASURED) <= set(CONCEPTS)
    assert set(SERIES) == set(MEASURED) and APART <= seen


def test_reasons_agree_with_what_the_analyst_expects():
    """Deux modules du bot ne se contredisent pas sur un même lien."""
    ids = {"dxy": "dollar", "us10y": "taux", "brent": "petrole", "wti": "petrole", "mais": "cereales", "ble": "cereales"}
    checked = 0
    for a, b, way in EXPECTED:
        a, b = ids.get(a, a), ids.get(b, b)
        link = m.between(a, b) if {a, b} <= set(CONCEPTS) and a != b else None
        if link:
            assert link.sign == (1 if way == "directe" else -1), (a, b)
            checked += 1
    assert checked >= 6


# Des phrases qui disent la même chose sans les mots que le bot connaît : « central bank demand », « raise the price of the goods »…
OTHER_WORDS = {("banques_centrales", "or"), ("peur", "actions"), ("droits_douane", "inflation"), ("halving", "bitcoin")}


def test_every_proof_is_about_its_reason():
    links = {(x.cause, x.effect) for x in LINKS}
    assert set(PROOFS) <= links and len(PROOFS) >= 70
    for (cause, effect), proof in PROOFS.items():
        host = urlsplit(proof.url).hostname
        assert proof.url.startswith("https://") and host in ALLOWLIST and proof.title.partition(" : ")[2], proof
        for said in proof.said:
            assert said == said.strip() and said.endswith((".", ".”")) and "\n" not in said, proof
        spoken = {w.id for said in proof.said for w in m.ways(said)}
        near = {c for i in spoken for c in m._line(i)} | spoken
        assert near & {*m._line(cause), *m._line(effect)} or (cause, effect) in OTHER_WORDS, proof
    # Aucune phrase d'une source ne dit nettement le contraire de la raison qu'elle appuie.
    for x in LINKS:
        proof = PROOFS.get((x.cause, x.effect))
        reason = m.Reason(x, x.cause, x.effect, 1)
        assert proof is None or m.said_in(reason, proof.said[1]) != -1 or m.said_in(reason, proof.said[0]) != -1, x


# ---------- Ce qu'en disent les sources ----------

def test_a_source_must_link_the_two_not_just_name_them():
    got = m.answer("Pourquoi l'or monte quand les taux baissent ?")
    reason = got.reasons[0]
    assert m.said_in(reason, "Gold rises when interest rates fall.") == 1 and m.related(got, "Gold rises when interest rates fall.")
    assert m.said_in(reason, "L'or baisse quand les taux d'intérêt baissent.") == -1
    assert m.related(got, "The price of gold depends on interest rates.")
    assert not m.related(got, "We forecast gold and interest rates with a neural network.")          # nommés, pas reliés
    assert not m.related(got, "Gold has been money for centuries.") and m.said_in(reason, "Gold has been money for centuries.") is None
    assert not m.related(got, "Interest rates\nGold depends on its buyers.")                         # un titre n'est pas dans la phrase qui le suit


# ---------- Ce que disent les cours ----------

@pytest.fixture
def prices(tmp_path, monkeypatch):
    """Des cours inventés de 2018 à aujourd'hui : l'or suit à l'envers les
    taux ; le café, son propre hasard."""
    monkeypatch.setattr(v29, "FILES_DIR", str(tmp_path))
    days = pd.bdate_range("2018-01-01", "2026-12-24")
    rng = np.random.default_rng(7)
    shock = rng.normal(0, 1, (3, len(days)))
    series = {"us10y": 3 + np.cumsum(shock[0]) * 0.004, "or": 1500 * np.exp(np.cumsum(-0.006 * shock[0] + 0.003 * shock[1])),
              "cafe": 150 * np.exp(np.cumsum(0.01 * shock[2]))}
    (tmp_path / "data_multi").mkdir()
    for code, values in series.items():
        pd.DataFrame({"date": days.date, "close": values}).to_csv(tmp_path / "data_multi" / f"{code}.csv", index=False)
    measure._file.cache_clear()
    yield series
    measure._file.cache_clear()


def test_prices_show_a_reason_or_do_not(prices):
    assert measure.together("taux", "or", -1).seen == "net" and measure.together("taux", "or", 1).seen == "inverse"
    assert measure.together("taux", "cafe", -1).seen == "non"
    assert measure.together("taux", "petrole", 1) is None                              # aucun cours du pétrole : rien n'est inventé
    text = texts.write(m.answer("Pourquoi l'or monte quand les taux baissent ?")).text()
    assert "**Ce que disent les cours.** D'une semaine à l'autre, les taux américains à dix ans et l'or vont nettement en sens contraire" in text
    assert re.search(r"corrélation : −0,\d\d en 2018-2022, −0,\d\d depuis 2023", text) and "**Ces six dernières semaines** (au 24/12/2026)" in text


def test_a_reason_that_prices_do_not_show_is_a_theory(prices, tmp_path):
    days = pd.bdate_range("2018-01-01", "2026-12-24")
    noise = 90 * np.exp(np.cumsum(np.random.default_rng(3).normal(0, 0.01, len(days))))
    pd.DataFrame({"date": days.date, "close": noise}).to_csv(tmp_path / "data_multi" / "dxy.csv", index=False)
    told = texts.write(m.answer("Pourquoi l'or baisse quand le dollar monte ?"))
    assert told.seen == "non" and told.lead == "En théorie, quand le dollar monte, l'or baisse."
    assert "n'ont presque aucun lien" in told.text() and "d'autres causes la couvrent" in told.text()


# ---------- Le texte ----------

def test_both_languages_say_the_same_things():
    assert set(texts.SAID["fr"]) == set(texts.SAID["en"])
    for key, text in texts.SAID["fr"].items():
        assert set(re.findall(r"\{(\w+)\}", text)) == set(re.findall(r"\{(\w+)\}", texts.SAID["en"][key])), key


@pytest.mark.parametrize("lang", ["fr", "en"])
def test_every_reason_can_be_told(lang):
    """Chaque lien, dans les deux sens : une phrase finie, sans trou."""
    for x in LINKS:
        for way in (1, -1):
            ways = (m.Way(x.effect, way * x.sign), m.Way(x.cause, way))
            for kind in ("lien", "contraire", "causes", "effets"):
                told = texts.write(m.Answer(kind, ways, (m.Reason(x, x.cause, x.effect, way),)), lang)
                text = told.text()
                assert told.known and told.lead and not re.search(r"\{\w*\}|  |None|\bnan\b| \.|\.\.", text.replace("…", "")), text
                assert ("](https://" in text) == ((x.cause, x.effect) in PROOFS), text
                assert "](https://" not in told.text(check=False)


def test_a_reason_without_a_source_says_so():
    text = texts.write(m.answer("Pourquoi le café monte quand il gèle au Brésil ?")).text()
    assert text.endswith("Aucune page sûre ne le dit assez clairement pour être citée : c'est un raisonnement connu, pas un fait vérifié.")
    text = texts.write(m.answer("What drives the price of copper?"), "en").text()
    assert text.endswith("With no source clear enough: economic growth.")
    text = texts.write(m.answer("Pourquoi l'or monte quand les taux baissent ?")).text()
    assert "« Toutes choses égales par ailleurs, une hausse attendue des taux réels devrait faire baisser le prix de l'or. » ([Federal Reserve" in text


# ---------- Les valeurs suivies ----------

def test_every_followed_value_can_be_named():
    for row in everything():
        v = named.value_of(row)
        assert v.name[0] and v.name[1] and v.of in CONCEPTS and v.sign in (1, -1), row["key"]
        assert v.words or not plain(row["name"]), row["key"]                            # « 牛来 » : aucune lettre latine
        assert "  " not in " ".join(v.within) and "(" not in v.name[0], row["key"]


@pytest.mark.parametrize("question, french, english", [
    ("livre turque", "la livre turque", "the Turkish lira"), ("CAC 40", "l'indice CAC 40", "the CAC 40"), ("Nvidia", "Nvidia", "Nvidia"),
    ("ethereum", "Ethereum", "Ethereum")])
def test_a_value_is_said_as_people_say_it(question, french, english):
    got = [v for v in named.values_in(f"Pourquoi {question} monte ?", ROWS)]
    assert got and (got[0].within[0], got[0].within[1]) == (french, english)
