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
    assert old["done"]["x"] == {"v": cursus.VERSION, "at": 0.0, "found": 2, "tries": 1}      # un cours déjà fait est gardé


def test_a_course_written_the_old_way_is_done_again_and_a_recent_one_is_not():
    every = [t.key for t in cursus.topics({})]
    state = {"done": {k: {"at": NOW - DAY, "found": 3, "v": cursus.VERSION} for k in every}}
    assert cursus.next_topic(state, NOW) is None                                 # tout est étudié et récent
    for before in (None, cursus.VERSION - 1):                                    # d'avant l'enquête ; d'avant ses phrases bien rangées
        state["done"][every[40]]["v"] = before
        assert cursus.next_topic(state, NOW).key == every[40]
    state["done"][every[40]] = {"at": NOW - 30 * DAY, "found": 3, "v": cursus.VERSION}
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


def test_gold_is_named_by_its_article_only():
    """« Or, le marché baisse » faisait de l'or un sujet de la moitié des
    textes ; « actions » a un autre sens tous les jours."""
    assert cursus.subjects_in("L'or monte quand le dollar baisse. L'or protège de l'inflation.")[0] == ("Matières premières", "Or")
    for text in ("Or, le marché baisse depuis lundi.", "Buy or sell the market.", "Ses actions parlent pour lui.", "Il monte, mais le blé baisse."):
        assert not {name for _matter, name in cursus.subjects_in(text)} & {"Or", "Action (finance)", "Maïs"}, text
    assert ("Matières premières", "Maïs") in cursus.subjects_in("Le maïs monte, mais le blé baisse ; le maïs manque de pluie.")


def test_every_name_of_a_subject_is_known():
    assert cursus.names(cursus.called("RSI")) >= {"rsi", "relative strength index"}
    assert "loi de l offre et de la demande" in cursus.names(cursus.called("offre et demande"))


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


def named(question):
    return [t.fr for t in cursus.topics_named(question, valeurs.unread())]


def test_a_question_names_subjects_of_the_programme_in_its_order():
    assert named("C'est quoi l'arbitrage statistique ?") == ["Arbitrage statistique"]                # et pas « arbitrage » en plus
    assert named("Comment marchent les contrats à terme ?") == ["Contrat à terme"]
    assert named("What is mean reversion?") == ["Retour à la moyenne (finance)"]
    assert named("Comment fonctionne un market maker ?") == ["Teneur de marché"]
    assert named("Quelle est la différence entre le RSI et le MACD ?") == ["Relative strength index", "MACD"]
    assert named("Comment utiliser le RSI sur les actions ?") == ["Relative strength index", "Action (finance)"]
    assert named("c'est quoi un etf") == ["Fonds négocié en bourse"]                # un sigle, même en minuscules
    assert named("Le CDO a-t-il causé la crise ?") == ["Collateralized debt obligation"]        # « Carnet d'ordres », par ses initiales
    assert named("le pib des usa") == ["Produit intérieur brut"]
    assert named("how much per day") == [] == named("il est à sec")                # un mot, pas un sigle
    assert named("c'est quoi le per ?") == ["Price earning ratio"] == named("Le PER du CAC 40 est-il élevé ?")
    assert named("Pourquoi le bot attend ?") == [] == named("")
    # Une valeur suivie n'est pas une notion : « or » et « argent » ont un autre sens tous les jours.
    assert named("Faut-il acheter de l'or ?") == [] == named("Comment gagner de l'argent ?")


def test_everyday_words_have_their_subject():
    """Les mots que le programme ne nomme pas : sous un autre nom, ou avec
    leur page vérifiée."""
    assert named("Qu'est-ce que le staking ?") == ["Staking"] and cursus.called("staking").pages[0] == "~Preuve d'enjeu"
    assert named("Comment investir à la BRVM ?") == ["Bourse régionale des valeurs mobilières"]
    assert named("C'est quoi un breakout ?") == ["Cassure"] == named("Une cassure, c'est quoi ?")
    assert named("Le slippage, c'est quoi ?") == ["Glissement (finance)"]
    assert named("Que fait la BCEAO ?") == ["Banque centrale des États de l'Afrique de l'Ouest"]
    assert named("C'est quoi le mobile money ?") == ["Paiement mobile"] and named("Où ouvrir un livret A ?") == ["Livret A"]
    assert named("Comment diversifier son portefeuille ?") == ["Diversification (finance)"]
    assert cursus.called("ETF").fr == "Fonds négocié en bourse" and cursus.called("mot inconnu") is None
    for name, topic in cursus._usual().items():
        assert name == cursus._bare(name) and topic.fr and topic.en and topic.matter in MATTERS, name      # écrits comme on les cherche


def test_a_followed_value_has_its_subject():
    rows = {r["key"]: r for r in valeurs.unread()}
    gold = cursus.value_topic(rows["or"])
    assert (gold.fr, gold.nature, gold.matter) == ("Or", "valeur", "Matières premières") and gold.level != cursus.SPECIAL   # au programme
    assert cursus.value_topic(ALGO).fr == "Algorand (cryptomonnaie)" and cursus.value_topic(ALGO).level == cursus.SPECIAL
    pair = cursus.value_topic(rows["eurgbp"])                                      # deux monnaies : un nom à elles, une page commune
    assert (pair.fr, pair.pages[0], pair.level) == ("EUR/GBP", "~Marché des changes", cursus.SPECIAL)
    assert all(t.key and t.nature == "valeur" for t in map(cursus.value_topic, valeurs.unread()))
    # Elle emporte ce qui la fait reconnaître dans un texte, et sa section : ses phrases parlent de son marché.
    assert dict(gold.value)["section"] == "commodities" and gold.theme().values == (gold.value,) and cursus.called("RSI").value == ()


def test_what_to_see_next():
    rsi = cursus.called("RSI")
    near = cursus.related(rsi, "On le combine à une moyenne mobile et à la volatilité ; la moyenne mobile lisse les cours.")
    assert near[0].fr == "Moyenne mobile" and len(near) == 4 and rsi not in near and len(set(near)) == 4
    assert {t.matter for t in cursus.related(rsi, "")} == {rsi.matter}               # rien de nommé : ses voisins du programme
    assert cursus.related(None, "") == []
