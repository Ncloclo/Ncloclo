"""Un cours de l'École (trendguard/cours.py) : né d'une enquête, chaque phrase
citée avec sa source, quelques phrases mises de côté pour l'examen ; et sa place
dans l'apprentissage continu (trendguard/assimilation.py)."""

import urllib.parse

from commun_ecole import NOW, Web, course, pupil

from panel import rachelle_passages
from trendguard import assimilation as asm
from trendguard import cours, cursus
from trendguard import documents as doc
from trendguard.enquete import inquire, piece

FIRST = "Ordre stop"
RSI = ["Relative strength index", "Moyenne mobile exponentielle"]


def test_the_name_of_the_subject_is_hidden_in_an_exam_sentence():
    said = cours.hidden("Le RSI (relative strength index) et les Relative Strength Indexes montent.", RSI[:1])
    assert said == "Le ____ (____) et les ____ montent."
    assert cours.hidden("La moyenne mobile exponentielle (MME) réagit vite ; les moyennes mobiles exponentielles aussi.", RSI[1:]) == (
        "La ____ réagit vite ; les ____ aussi.")
    assert cours.hidden("Rien à cacher ici.", RSI) == "Rien à cacher ici."
    long = "Le relative strength index compare la force des hausses et des baisses récentes du marché sur quatorze séances."
    assert cours.askable(long, RSI[:1]).startswith("Le ____ compare")
    assert cours.askable(long.replace("Le relative strength index", "Il"), RSI[:1]) == ""       # il ne le nomme pas
    assert cours.askable("Le relative strength index monte.", RSI[:1]) == ""       # trop court
    assert cours.askable(long.replace("la force", "la strength relative index force"), RSI[:1]) == ""      # la réponse y reste


def test_a_course_becomes_a_dossier_again(tmp_path):
    """Une question sur un sujet étudié a tout de suite sa réponse ; les
    phrases gardées pour l'examen n'y sont pas."""
    lr, _ = pupil(tmp_path)
    lr.study(lr.state())
    c = cours.load(lr.lib.root, cursus.key(FIRST))
    d = cours.recall(c)
    assert (d.theme.fr, d.theme.nature) == (FIRST, "notion") and d.sources and all(s["agent"] == "ecole" for s in d.sources)
    said = [e.text for p in d.parts for e in p.extracts]
    assert said == [e["t"] for p in c["parts"] for e in p["extracts"]] and all(e["k"] > 0 for p in c["parts"] for e in p["extracts"])
    assert c["exam"] and not {x["t"] for x in c["exam"]} & set(said)
    assert {e.score for p in cours.recall(course("Ordre stop", ["Un ordre stop vend au marché dès que le cours touche son seuil."])).parts for e in p.extracts} == {cours.KNOWN}      # un cours d'avant


def test_a_course_keeps_what_its_sentences_need():
    """La phrase à qui une autre renvoie, sa place, sa section, et si sa source
    parle du sujet d'un bout à l'autre : l'enquête en rejuge comme le premier
    jour."""
    first = "Le relative strength index est un indicateur de marché qui va de 0 à 100."
    second = "Il se calcule en divisant la moyenne des hausses par la moyenne des baisses de quatorze séances."
    topic = cursus.called("RSI")
    page = piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI", f"{first} {second}", "https://fr.wikipedia.org/wiki/RSI", own=True)
    wide = piece("wikipedia", "encyclopedie", "Wikipédia (en) : Technical analysis", "Technical analysis studies past prices. The relative strength "
                 "index is used by traders to spot an overbought market.", "https://en.wikipedia.org/wiki/x", wide=True)
    c = cours.record(topic, inquire(topic.theme(), [page, wide]), NOW)
    kept = {e["t"]: e for p in c["parts"] for e in p["extracts"]}
    assert kept[second]["c"] == first and kept[second]["at"] == 1 and "c" not in kept[first] and kept[first]["h"] == ""
    assert {(s["own"], s["wide"]) for s in c["sources"]} == {(True, False), (False, True)}
    d = cours.recall(c)
    back = {e.text: e for p in d.parts for e in p.extracts}
    assert back[second].whole() == f"{first} {second}" and back[second].source["own"]
    # Relu par la règle d'aujourd'hui : le même dossier.
    again = inquire(topic.theme(), [], known=d)
    assert {e.text for p in again.parts for e in p.extracts} == set(back)


def test_an_old_course_only_gives_the_sentences_that_still_answer():
    """Rangées par la règle d'avant, des phrases ne répondaient à rien : elles
    restent dans le cours jusqu'à ce qu'il soit refait, pas dans une réponse."""
    good = "Le halving divise par deux la récompense des mineurs de bitcoin, une monnaie du marché des cryptos."
    old = course("Halving", [good, "Cette page a été consultée par des milliers de lecteurs.", "Peu de gens le savent."])
    for s in old["sources"]:
        del s["own"], s["wide"]                                                     # d'avant le 29/12/2026
    topic = cursus.called("Halving")
    assert [e.text for p in inquire(topic.theme(), [], known=cours.recall(old)).parts for e in p.extracts] == [good]


def test_with_no_document_the_bot_goes_to_school(tmp_path):
    web = Web()
    lr, _ = pupil(tmp_path, web)
    done = lr.cycle()["done"]
    assert done[0].startswith(f"étudié « {FIRST} » (Trading, Licence)") and "question(s) sur 6 répondue(s)" in done[0]
    e = next(x for x in lr.lib.entries() if x["kind"] == "cours")
    assert (e["name"], e["theme"], e["status"]) == (f"Cours : {FIRST}", "Trading", "lu") and "wikipedia.org" in e["url"]
    said, c = lr.lib.text_of(e["id"]), cours.load(lr.lib.root, cursus.key(FIRST))
    assert "ne change jamais la règle de trading" in said and f"## {FIRST} : comment ça marche ?" in said
    assert "[1]" in said and "## Sources" in said and "Wikipédia (fr)" in said
    assert c["matter"] == "Trading" and c["v"] == cursus.VERSION and {s["kind"] for s in c["sources"]} <= {"wikipedia", "arxiv"}
    # La phrase de l'examen n'est nulle part dans ce que le bot garde.
    assert c["exam"] and all(x["t"] not in said for x in c["exam"]) and all("____" in x["q"] for x in c["exam"])
    st = lr.state()
    assert (st["docs"].get(e["id"]) or {}).get("understood_at")                    # compris dans le même cycle
    assert not any(x["t"] in q["r"] for q in st["quiz"].values() for x in c["exam"])
    assert f"{FIRST} : comment ça marche ?" in {q["q"] for q in st["quiz"].values()}       # ses questions sont ses exercices
    assert {urllib.parse.urlsplit(u).hostname for u in web.urls} <= {"fr.wikipedia.org", "en.wikipedia.org", "export.arxiv.org"}
    assert lr.day(st)["web"] == len(web.urls) and lr.status()["cursus"]["studied"] == 1


def test_a_course_is_done_again_without_being_doubled(tmp_path):
    lr, clock = pupil(tmp_path)
    st = lr.state()
    assert lr.study(st).startswith("étudié")
    eid = next(x["id"] for x in lr.lib.entries() if x["kind"] == "cours")
    lr.understand(st, lr.lib.get(eid))
    st["cursus"]["done"] = {t.key: {"at": NOW, "found": 1, "v": 2} for t in cursus.topics({})}
    clock[0] += 91 * 86400
    assert lr.study(st).startswith(f"étudié « {FIRST} »")
    assert [x["id"] for x in lr.lib.entries() if x["kind"] == "cours"] == [eid] and eid not in st["docs"]    # à comprendre de nouveau


def test_the_daily_limits_are_kept(tmp_path):
    lr, _ = pupil(tmp_path)
    st = lr.state()
    lr.day(st)["studied"] = asm.STUDY_DAY
    assert lr.study(st) == ""
    lr.day(st).update(studied=0, web=asm.WEB_CALLS_DAY - 1)
    assert lr.study(st) == "" and not lr.fetch.urls
    m = lr.means(lr.day(st))
    m.read("https://fr.wikipedia.org/w/api.php?titles=Or")                          # la dernière lecture du jour
    try:
        m.read("https://fr.wikipedia.org/w/api.php?titles=Or")
        raise AssertionError("une lecture de trop")
    except asm.youtube.Unavailable as x:
        assert x.code == "part" and "plafond" in str(x)


def test_a_silent_web_is_not_an_empty_one(tmp_path):
    lr, _ = pupil(tmp_path)

    def cut(url):
        raise OSError("réseau coupé")
    lr.fetch, st = cut, lr.state()
    said = lr.study(st)
    assert f"« {FIRST} » sera repris" in said and "sans réponse" in said and lr.day(st)["studied"] == 0
    lr.fetch, st = Web(empty=True), lr.state()
    assert f"rien trouvé sur « {FIRST} »" in lr.study(st) and lr.day(st)["studied"] == 1
    assert not [x for x in lr.lib.entries() if x["kind"] == "cours"]


def test_your_documents_come_before_the_programme(tmp_path):
    lr, _ = pupil(tmp_path)
    mine = lr.lib.add_text("Mes notes", "Le stop suit la volatilité. La volatilité mesure les écarts du marché. " * 2)
    done = lr.cycle()["done"]
    st = lr.state()
    assert any(d.startswith("étudié") for d in done)
    assert (st["docs"].get(mine["id"]) or {}).get("understood_at")                 # vos documents d'abord
    eid = next(e["id"] for e in lr.lib.entries() if e["kind"] == "cours")
    assert not (st["docs"].get(eid) or {}).get("understood_at") and not (st["docs"].get(eid) or {}).get("researched_at")
    assert lr.status()["documents"] == 1                                           # les cours sont comptés à part


def test_the_local_model_reads_the_answers_not_the_sources(tmp_path, monkeypatch):
    lr, _ = pupil(tmp_path, env={"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions"})
    read = []
    monkeypatch.setattr(asm, "local_json", lambda env, prompt, system, text, *a: read.append(text) or {
        "resume": "Un ordre qui limite la perte.", "notions": ["Saut de cours", "Volatilité (finance)"], "questions": []})
    lr.cycle()
    assert "comment ça marche ?" in read[0] and "Sources" not in read[0] and "[1]" not in read[0]
    st = lr.state()
    assert [x["fr"] for x in st["cursus"]["extra"]] == ["Saut de cours"]            # l'autre est déjà au programme
    assert st["cursus"]["extra"][0]["theme"] == "Trading"


def test_an_online_ai_is_asked_what_the_course_left_open(tmp_path, monkeypatch):
    lr, _ = pupil(tmp_path)
    c = {**course("Carnet d'ordres", ["Le carnet d'ordres liste les achats et les ventes en attente."]), "open": ["Qui le tient ?"]}
    e = lr.lib.get(lr._file(c))
    st, asked = lr.state(), []
    lr.understand(st, e)
    monkeypatch.setattr(lr, "consult", lambda st, question, *a: asked.append((question, a[-1])) or ({"Claude": "La bourse."}, 1))
    assert "interrogé 1 IA sur « Carnet d'ordres »" in lr.ask_models(st, e)
    assert asked == [("Sujet : Carnet d'ordres (Trading). Questions restées sans réponse : Qui le tient ?", "Carnet d'ordres")]


def test_a_missed_exam_sentence_enters_the_course_for_good():
    c = course("Halving", ["Le halving divise la récompense."], ["Le Halving revient tous les 210 000 blocs, soit quatre ans environ.",
                                                                "Le Halving réduit l'offre nouvelle de bitcoins mis en vente chaque jour."])
    fixed = cours.correct(c, [c["exam"][0]["q"]])
    assert len(fixed["exam"]) == 1 and fixed["learnt"] == [c["exam"][0]["t"]]
    assert "210 000 blocs" in cours.text(fixed) and "210 000 blocs" not in cours.text(c)
    assert cours.gist(fixed) == cours.gist(c) and cours.drills(c) == [{"q": "Halving : qu'est-ce que c'est ?",
                                                                    "r": "Le halving divise la récompense."}]


def test_two_encyclopedias_are_one_voice_and_two_sites_are_two():
    wiki = [{"kind": "wikipedia", "title": f"Wikipédia ({x}) : Or", "url": f"https://{x}.wikipedia.org/wiki/Or"} for x in ("fr", "en")]
    forum = {"kind": "forum", "title": "Gold?", "url": "https://money.stackexchange.com/q/1"}
    paper = {"kind": "arxiv", "title": "Gold", "url": "http://arxiv.org/abs/1"}
    assert len({cours.voice(s) for s in wiki}) == 1 and len({cours.voice(s) for s in [*wiki, forum, paper]}) == 3


def test_only_a_well_crossed_course_is_worth_a_place_in_the_programme():
    c = course("Prime de terme", ["La prime de terme rémunère la durée."])
    assert not cours.solid(c) and cours.titles(c) == ("Prime de terme", "")
    part = c["parts"][0]
    c["parts"] = [dict(part, id=f"p{k}", voices=2) for k in range(cours.SOLID)]
    assert cours.solid(c)
    c["parts"][0]["voices"] = c["parts"][1]["voices"] = 1
    assert not cours.solid(c)                                       # une seule voix sur deux questions : pas encore sûr
    c["parts"][1]["voices"] = 2
    c["sources"].append({"n": 2, "kind": "wikipedia", "title": "Wikipédia (en) : Term premium", "url": "https://x", "at": "", "who": ""})
    assert cours.solid(c) and cours.titles(c) == ("Prime de terme", "Term premium")
    c["sources"] = [dict(s, kind="stackexchange") for s in c["sources"]]
    assert not cours.solid(c)                                       # aucune encyclopédie n'en parle


def test_courses_are_public_passages_to_check(tmp_path):
    assert "cours" in rachelle_passages.PUBLIC_KINDS and "cours" in doc.KIND_FR and "cours" not in doc.DERIVED
    root = str(tmp_path)
    assert list(cours.every(root)) == [] and cours.load(root, "../../secret") is None
    c = course("Or", ["L'or est un métal."], key="or metal")
    cours.save(root, c)
    assert cours.load(root, "or metal") == c and list(cours.every(root)) == [c]
    assert cours.path(root, "../../x").endswith("x.json") and ".." not in cours.path("r", "../../x")
    assert cours.subject({"name": "Synthèse : Cours : Or (métal)"}) == cours.subject({"name": "Cours : Or (métal)"}) == "or metal"
