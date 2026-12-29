"""L'ordre des études du bot (trendguard/cursus.py) : huit matières au même
titre, de la licence au doctorat, puis chaque valeur suivie et les notions
découvertes ; un sujet sans source revient vite, un cours est relu après
quatre-vingt-dix jours."""

from collections import Counter

from trendguard import cursus, valeurs
from trendguard.programme import LEVELS, MATTERS, NONE, SUBJECTS, WIDER

NOW = 1_800_000_000.0
DAY = 86400
GOLD = {"code": "GC=F", "key": "GC=F", "section": "commodities", "name": "Or", "symbol": "GC=F", "full": "Or"}
ALGO = {"code": "ALGO", "key": "ALGO/USDT", "section": "crypto", "name": "ALGO", "symbol": "ALGO", "full": "Algorand"}


def study(state, n, now=NOW, values=(), found=3):
    """Les `n` sujets suivants, étudiés l'un après l'autre."""
    out = []
    for _ in range(n):
        t = cursus.next_topic(state, now, values)
        cursus.note(state, t.key, now, found)
        out.append(t)
    return out


def test_the_programme_puts_the_eight_matters_on_the_same_footing():
    assert MATTERS == ("Trading", "Finance", "Cryptos", "Devises", "Matières premières", "Indices", "Actions", "Obligations")
    assert set(cursus.SECTIONS.values()) < set(MATTERS)
    count = Counter((s.matter, s.level) for s in SUBJECTS)
    assert all(count[(m, lv)] >= 8 for m in MATTERS for lv in LEVELS)            # chaque matière a ses trois niveaux
    keys = [cursus.key(s.fr) for s in SUBJECTS]
    assert len(keys) == len(set(keys)) >= 285 and all(s.fr and s.en for s in SUBJECTS)
    for s in SUBJECTS:
        assert all(p == NONE or p.lstrip(WIDER) for p in s.pages), s


def test_no_matter_waits_for_another():
    """Au 28/12/2026, 44 des 100 cours portaient sur le risque, 5 sur les cryptos."""
    state = {}
    first = study(state, 16)
    assert [t.matter for t in first[:8]] == list(MATTERS) == [t.matter for t in first[8:]]
    assert {t.level for t in first} == {"Licence"}                               # le niveau le plus bas d'abord
    seen = Counter(t.matter for t in study(state, 200))
    assert max(seen.values()) - min(seen.values()) <= 1 or min(seen.values()) >= 20
    levels = [t.level for t in first + study(state, 69) if t.matter == "Trading"]
    assert levels == sorted(levels, key=cursus.LEVELS.index)


def test_every_followed_value_is_a_subject_once():
    more = cursus.specialities([GOLD, ALGO, ALGO])
    assert [(t.fr, t.matter, t.level, t.nature) for t in more] == [
        ("Algorand (cryptomonnaie)", "Cryptos", "Spécialités", "valeur")]                # l'or : au programme
    every = cursus.specialities(valeurs.unread())
    keys = [t.key for t in every]
    assert len(keys) == len(set(keys)) > 300 and not set(keys) & {cursus.key(s.fr) for s in SUBJECTS}
    assert {t.matter for t in every} >= {"Cryptos", "Devises", "Matières premières", "Indices", "Actions"}
    assert more[0].theme().field == "crypto" and more[0].theme().nature == "valeur"


def test_a_topic_left_without_source_comes_back_first_and_soon():
    """Internet coupé : le sujet attendait 90 jours (cinq sujets perdus dans la
    nuit du 22/12/2026)."""
    state = {}
    lost = study(state, 1, found=0)[0]
    after = cursus.next_topic(state, NOW)
    assert after.key != lost.key and cursus.progress(state, NOW)["studied"] == 0
    assert cursus.next_topic(state, NOW + DAY).key == lost.key                   # le lendemain : lui d'abord
    old = {"done": {"x": {"at": 0.0, "found": 0}}}                               # noté ainsi avant le 23/12/2026
    waits = [cursus._back(old["done"]["x"]) / DAY]
    for _ in range(8):
        cursus.note(old, "x", 0.0, 0)
        waits.append(cursus._back(old["done"]["x"]) / DAY)
    assert waits == [1, 2, 4, 8, 16, 32, 64, 90, 90]
    cursus.note(old, "x", 0.0, 2)
    cursus.note(old, "x", 0.0, 0)
    assert old["done"]["x"] == {"v": 2, "at": 0.0, "found": 2, "tries": 1}        # un cours déjà fait est gardé


def test_a_course_written_the_old_way_is_done_again_and_a_recent_one_is_not():
    every = [t.key for t in cursus.topics({})]
    state = {"done": {k: {"at": NOW - DAY, "found": 3, "v": 2} for k in every}}
    assert cursus.next_topic(state, NOW) is None                                 # tout est étudié et récent
    del state["done"][every[40]]["v"]                                            # d'avant l'enquête
    assert cursus.next_topic(state, NOW).key == every[40]
    state["done"][every[40]] = {"at": NOW - 30 * DAY, "found": 3, "v": 2}
    assert cursus.next_topic(state, NOW) is None
    assert cursus.next_topic(state, NOW + 61 * DAY).key == every[40]             # quatre-vingt-dix jours : relu


def test_the_programme_grows_with_the_notions_it_discovers():
    state = {}
    added = cursus.extend(state, ["Prime de risque obligataire", "prime de risque obligataire", "Momentum (finance)", "x",
                                  "une notion beaucoup trop longue pour être un sujet de cours raisonnable ici"], "Obligations")
    assert added == 1                                              # doublon, sujet du programme, trop court ou trop long
    new = cursus.topics(state)[-1]
    assert (new.fr, new.matter, new.level) == ("Prime de risque obligataire", "Obligations", "Approfondissements")
    assert cursus.extend(state, ["Algorand"], "Cryptos", [ALGO]) == 0               # une valeur suivie est déjà au programme
    assert [cursus.matter_of(x) for x in ("Marchés", "Cryptoactifs", "Risque", "Indices", "")] == [
        "Trading", "Cryptos", "Finance", "Indices", "Finance"]                    # les thèmes d'avant ont leur matière
    state["extra"] = [{"key": f"n{i}", "theme": "", "fr": f"n{i}", "en": ""} for i in range(cursus.EXTRA_MAX)]
    assert cursus.extend(state, ["Nouvelle notion"], "Finance") == 0             # plafond atteint


def test_every_other_turn_goes_to_what_your_contents_name():
    """Vos vidéos parlent de stop suiveur : le bot l'étudie avant de finir la
    licence des huit matières, sans les laisser attendre."""
    state = {}
    cursus.want(state, ["Stop suiveur", "Surapprentissage", "Stop suiveur"])
    assert state["wanted"] == ["stop suiveur", "surapprentissage"]
    first = study(state, 24)
    assert [t.fr for t in first[:4:2]] == ["Stop suiveur", "Surapprentissage"]               # Master, Doctorat : sans attendre
    assert {t.level for t in first[1:2] + first[3:]} == {"Licence"}
    seen = Counter(t.matter for t in first)
    assert max(seen.values()) - min(seen.values()) <= 1                      # les huit matières avancent toujours ensemble
    cursus.want(state, [])
    assert state["wanted"] == []


def test_a_subject_it_discovered_can_enter_the_programme():
    state = {}
    cursus.extend(state, ["Prime de risque obligataire"], "Obligations", level="Doctorat")
    cursus.extend(state, ["Coin toss effect"], "Trading", level="Spécialités")                # pas un niveau du programme
    first, second = state["extra"]
    assert (first["level"], second["level"]) == ("Doctorat", "")
    courses = [{"key": first["key"]}, {"key": second["key"]}, {"key": cursus.key("Moyenne mobile")}, {"key": "inconnu"}]
    assert [(c["key"], level) for c, level in cursus.candidates(state, courses)] == [
        (first["key"], "Doctorat"), (second["key"], cursus.DEFAULT_LEVEL)]


def test_the_progress_is_counted_by_matter_and_level():
    state = {}
    study(state, 9, values=[ALGO])
    p = cursus.progress(state, NOW, [ALGO])
    assert p["total"] == len(SUBJECTS) + 1 and p["studied"] == 9 and p["added"] == 0 and p["next"]
    trading, finance = p["matters"][:2]
    assert trading["matter"] == "Trading" and trading["studied"] == 2 and finance["studied"] == 1
    assert trading["levels"][0] == {"level": "Licence", "studied": 2, "total": trading["levels"][0]["total"]}
    cryptos = next(m for m in p["matters"] if m["matter"] == "Cryptos")
    assert cryptos["levels"][-1] == {"level": "Spécialités", "studied": 0, "total": 1}


def test_a_question_names_a_notion_of_the_programme():
    assert cursus.named("C'est quoi l'arbitrage statistique ?") == ("Arbitrage statistique", "Statistical arbitrage")
    assert cursus.named("Comment marchent les contrats à terme ?")[1] == "Futures contract"
    assert cursus.named("What is mean reversion?")[1] == "Mean reversion (finance)"
    assert cursus.named("Comment fonctionne un market maker ?")[0] == "Animateur de marché"      # la page vérifiée
    assert cursus.named("Comment fonctionne un market maker ?", pages=False) == ("Teneur de marché", "Market maker")
    assert cursus.named("C'est quoi un stop suiveur ?") is None                     # aucune page à lui : les mots suffisent
    assert cursus.named("Qu'est-ce que le staking ?")[0] == "Preuve d'enjeu"        # rangé sous un autre nom
    assert cursus.named("Comment investir à la BRVM ?")[0] == "Bourse régionale des valeurs mobilières"
    assert set(cursus.USUAL) == {cursus._bare(name) for name in cursus.USUAL}       # écrits comme on les cherche
    assert cursus.named("Pourquoi le bot attend ?") is None and cursus.named("") is None
