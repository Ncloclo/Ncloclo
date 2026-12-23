"""Programme d'études du bot (trendguard/cursus.py) : sans aucun document,
l'apprentissage continu étudie la finance et le trading sur le web public
(Wikipédia, arXiv q-fin), range chaque sujet en cours « à vérifier », le
comprend, et élargit son programme aux notions découvertes ; il relit un
cours après 90 jours. Aucun accès au réseau : les pages sont simulées."""

import json
import urllib.parse

from panel import rachelle_passages
from trendguard import assimilation as asm
from trendguard import cursus
from trendguard import documents as doc

NOW = 1_800_000_000.0
ATOM = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        "<id>http://arxiv.org/abs/2612.04321v1</id><title>Pricing efficiency in crypto markets</title>"
        "<summary>Prices follow a random walk at daily horizons.</summary><published>2026-12-02</published>"
        "</entry></feed>").encode()


class Web:
    """Le web simulé : un article par langue, un résumé d'arXiv."""

    def __init__(self, empty=False):
        self.urls, self.empty = [], empty

    def __call__(self, url):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if "wikipedia.org" in url and q.get("list") == "search":
            hits = [] if self.empty else [{"pageid": 11, "title": "Marché financier"}]
            return json.dumps({"query": {"search": hits}}).encode()
        if "wikipedia.org" in url:
            lang = "fr" if "fr.wikipedia" in url else "en"
            return json.dumps({"query": {"pages": {"11": {
                "title": "Marché financier" if lang == "fr" else "Financial market",
                "extract": "Un marché financier réunit acheteurs et vendeurs d'actifs. " * 3,
                "langlinks": [{"lang": "en", "*": "Financial market"}]}}}}).encode()
        if "arxiv.org" in url:
            assert "cat:q-fin" in q["search_query"]                # la recherche reste en finance
            return b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>' if self.empty else ATOM
        raise AssertionError(url)


def _learner(tmp_path, web=None):
    lib = doc.Library(str(tmp_path / "lib"))
    clock = [NOW]
    lr = asm.Learner(lib, {"TG_LLM_DB": str(tmp_path / "llm.db")}, fetch=web or Web(),
                     clock=lambda: clock[0], pause=0)
    return lr, clock


def test_the_programme_covers_finance_and_trading_without_duplicates():
    keys = [cursus.key(fr) for _th, fr, _en in cursus.PROGRAMME]
    assert len(keys) == len(set(keys)) and len(keys) >= 60
    themes = {th for th, _fr, _en in cursus.PROGRAMME}
    assert {"Marchés", "Stratégies", "Risque", "Cryptoactifs", "Macroéconomie"} <= themes
    assert all(fr and en for _th, fr, en in cursus.PROGRAMME)


def test_with_no_document_the_bot_studies_its_programme(tmp_path):
    web = Web()
    lr, _ = _learner(tmp_path, web)
    out = lr.cycle()
    first = cursus.PROGRAMME[0][1]
    assert any(f"étudié « {first} »" in m for m in out["done"])
    course = [e for e in lr.lib.entries() if e["kind"] == "cours"]
    assert len(course) == 1 and course[0]["name"] == f"Cours : {first}" and course[0]["status"] == "lu"
    text = lr.lib.text_of(course[0]["id"])
    assert "Wikipédia (français)" in text and "Wikipédia (anglais)" in text and "arXiv" in text
    assert "ne change jamais la règle de trading" in text
    # Le nouveau cours est compris dans le même cycle et donne des exercices.
    st = lr.state()
    assert (st["docs"].get(course[0]["id"]) or {}).get("understood_at")
    assert st["quiz"]
    s = lr.status()
    assert s["cursus"]["studied"] == 1 and s["cursus"]["next"] == cursus.PROGRAMME[1][1]
    assert all(("wikipedia.org" in u or "arxiv.org" in u) for u in web.urls)


def test_the_bot_moves_on_and_rereads_a_course_after_ninety_days(tmp_path):
    lr, clock = _learner(tmp_path)
    st = lr.state()
    for _ in cursus.PROGRAMME:
        st["days"] = {}                                            # nouveau jour : quota remis à zéro
        lr.study(st)
    assert len(st["cursus"]["done"]) == len(cursus.PROGRAMME)
    assert cursus.next_topic(st["cursus"], clock[0]) is None       # tout est étudié et récent
    clock[0] += (cursus.REFRESH_DAYS + 1) * 86400
    st["days"] = {}
    assert "étudié" in lr.study(st)
    # Relire un cours le remplace, sans le doubler.
    names = [e["name"] for e in lr.lib.entries() if e["kind"] == "cours"]
    assert len(names) == len(set(names))


def test_the_daily_quota_and_web_budget_are_kept(tmp_path):
    lr, _ = _learner(tmp_path)
    st = lr.state()
    lr.day(st)["studied"] = cursus.STUDY_DAY
    assert lr.study(st) == ""
    lr.day(st).update(studied=0, web=asm.WEB_CALLS_DAY - 1)
    assert lr.study(st) == ""


def test_a_topic_with_nothing_found_is_noted_and_skipped(tmp_path):
    lr, _ = _learner(tmp_path, Web(empty=True))
    st = lr.state()
    assert "rien trouvé" in lr.study(st)
    assert not [e for e in lr.lib.entries() if e["kind"] == "cours"]
    assert cursus.next_topic(st["cursus"], NOW)["fr"] == cursus.PROGRAMME[1][1]


def test_a_topic_left_without_source_comes_back_first_and_soon(tmp_path):
    """Internet coupé : le sujet n'est ni étudié ni compté, et revient dès le
    lendemain, avant les nouveaux. Il attendait 90 jours (cinq sujets perdus
    dans la nuit du 22/12/2026)."""
    lr, clock = _learner(tmp_path)
    web = lr.fetch

    def cut(url):
        raise OSError("réseau coupé")
    first, second = (cursus.PROGRAMME[k][1] for k in (0, 1))
    lr.fetch, st = cut, lr.state()
    said = lr.study(st)
    assert f"« {first} » sera repris" in said and "Wikipédia (fr) sans réponse" in said
    assert lr.day(st)["studied"] == 0 and lr.status()["cursus"]["studied"] == 0
    assert cursus.next_topic(st["cursus"], clock[0])["fr"] == second             # aujourd'hui : le suivant
    clock[0] += 86400
    lr.fetch = web
    assert f"étudié « {first} »" in lr.study(st)                                 # le lendemain : lui d'abord
    assert cursus.progress(st["cursus"], clock[0])["studied"] == 1
    # Jamais trouvé : deux fois plus tard à chaque essai, 90 jours au plus ; un cours déjà fait est gardé.
    state = {"done": {"x": {"at": 0.0, "found": 0}}}                             # noté ainsi avant le 23/12/2026
    waits = [cursus._back(state["done"]["x"]) / 86400]
    for _ in range(8):
        cursus.note(state, "x", 0.0, 0)
        waits.append(cursus._back(state["done"]["x"]) / 86400)
    assert waits == [1, 2, 4, 8, 16, 32, 64, 90, 90]
    cursus.note(state, "x", 0.0, 2)
    cursus.note(state, "x", 0.0, 0)
    assert state["done"]["x"] == {"at": 0.0, "found": 2, "tries": 1}


def test_a_question_names_a_notion_of_the_programme():
    assert cursus.named("C'est quoi l'arbitrage statistique ?") == ("Arbitrage statistique", "Statistical arbitrage")
    assert cursus.named("Comment marchent les contrats à terme ?") == ("Contrat à terme", "Futures contract")
    assert cursus.named("What is mean reversion?")[1] == "Mean reversion (finance)"
    assert cursus.named("Comment fonctionne un market maker ?")[0] == "Teneur de marché"
    assert cursus.named("Qu'est-ce que le staking ?")[0] == "Preuve d'enjeu"        # rangé sous un autre nom
    assert cursus.named("Comment investir à la BRVM ?")[0] == "Bourse régionale des valeurs mobilières"
    assert set(cursus.USUAL) == {cursus._bare(name) for name in cursus.USUAL}       # écrits comme on les cherche
    assert cursus.named("Pourquoi le bot attend ?") is None and cursus.named("") is None


def test_the_programme_grows_with_the_notions_it_discovers():
    state = {}
    added = cursus.extend(state, ["Prime de risque", "prime de risque", "Momentum (finance)", "x",
                                  "une notion beaucoup trop longue pour être un sujet de cours raisonnable ici"],
                          "Théorie")
    assert added == 1                                              # doublon, sujet du programme, trop court/long
    assert cursus.topics(state)[-1] == {"key": "prime de risque", "theme": "Théorie", "fr": "Prime de risque",
                                        "en": ""}
    state["extra"] = [{"key": f"n{i}", "theme": "", "fr": f"n{i}", "en": ""} for i in range(cursus.EXTRA_MAX)]
    assert cursus.extend(state, ["Nouvelle notion"], "Théorie") == 0  # plafond atteint


def test_courses_are_public_passages_to_check():
    assert "cours" in rachelle_passages.PUBLIC_KINDS and "cours" in doc.KIND_FR and "cours" not in doc.DERIVED


def test_your_documents_come_before_the_programme(tmp_path):
    web = Web()
    lr, _ = _learner(tmp_path, web)
    mine = lr.lib.add_text("Mes notes", "Le stop suit la volatilité. La volatilité mesure les écarts du marché. " * 2)
    done = lr.cycle()["done"]
    st = lr.state()
    assert any(d.startswith("étudié") for d in done)
    assert (st["docs"].get(mine["id"]) or {}).get("understood_at")     # vos documents d'abord
    course = next(e for e in lr.lib.entries() if e["kind"] == "cours")
    assert not (st["docs"].get(course["id"]) or {}).get("understood_at")
    assert not (st["docs"].get(course["id"]) or {}).get("researched_at")   # un cours n'est pas recherché
    assert lr.status()["documents"] == 1                                   # les cours sont comptés à part
