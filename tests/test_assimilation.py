"""Apprentissage continu de l'Atelier (trendguard/assimilation.py) : comprendre
un document, chercher des cas semblables (mots-clés seulement), interroger
les IA en ligne sans leur donner le texte, dans le budget du jour, s'exercer
(boîtes de Leitner), et ce que voient le panneau et Rachelle. Aucun accès au
réseau : pages et IA sont simulées."""

import json
import urllib.parse
from decimal import Decimal

import trendguard_bot as tg
from panel import assistant as pa
from panel import rachelle_passages
from panel import server as ps
from panel.bureau import Desk
from panel.demo import DemoControl, DemoData, DemoMarket, DemoNews
from trendguard import assimilation as asm
from trendguard import cadence, modele_local, modeles, recoupement, youtube
from trendguard import documents as doc

SECRET = "Le coffre de la tontine est chez Awa, rue des Jardins."
COURSE = ("La gestion du risque limite chaque perte. Le stop suit la volatilité du marché et protège le "
          "capital. Un pour cent du capital est risqué par achat : la volatilité fixe la distance du stop. "
          "La volatilité mesure l'amplitude moyenne des mouvements du marché. " + SECRET)
ATOM = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        "<id>http://arxiv.org/abs/2612.01234v1</id><title>Volatility targeting and stop losses</title>"
        "<summary>Stops scaled by volatility reduce drawdowns.</summary><published>2026-12-01</published>"
        "</entry></feed>").encode()
NOW = 1_800_000_000.0
LOCAL_ENV = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions"}


class Web:
    """Le web simulé : chaque adresse demandée est notée."""

    def __init__(self):
        self.urls = []

    def __call__(self, url):
        self.urls.append(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if "wikipedia.org" in url and q.get("list") == "search":
            return json.dumps({"query": {"search": [{"pageid": 7, "title": "Volatilité"}]}}).encode()
        if "wikipedia.org" in url:
            return json.dumps({"query": {"pages": {"7": {
                "title": "Volatilité", "extract": "La volatilité mesure l'amplitude des mouvements du marché.",
                "langlinks": [{"lang": "en", "*": "Volatility (finance)"}]}}}}).encode()
        if "arxiv.org" in url:
            return ATOM
        if "googleapis.com" in url:
            return json.dumps({"items": [
                {"id": {"videoId": "dQw4w9WgXcQ"}}, {"id": {"videoId": "../../etc"}}] if "/search?" in url else [
                {"id": "dQw4w9WgXcQ", "snippet": {"title": "Stop et volatilité expliqués", "channelTitle": "Cours",
                                                  "description": "Le stop ATR.\n0:00 Début\n2:10 Le calcul"}}]}).encode()
        raise AssertionError(url)


def _learner(tmp_path, env=None, web=None):
    lib = doc.Library(str(tmp_path / "lib"))
    e = lib.add_text("Cours de risque", COURSE)
    clock = [NOW]
    env = {"TG_LLM_DB": str(tmp_path / "llm.db"), **(env or {})}
    web = web or Web()
    videos = youtube.Client("", env, lambda url, _t, _h: web(url), clock=lambda: clock[0])
    return asm.Learner(lib, env, fetch=web, clock=lambda: clock[0], pause=0, videos=videos, values=lambda: ()), e, clock


def test_the_bot_understands_a_document_without_any_online_ai(tmp_path):
    lr, e, _ = _learner(tmp_path)
    st = lr.state()
    assert "compris" in lr.understand(st, e)
    kw = st["docs"][e["id"]]["keywords"]
    assert "volatilite" in kw and st["docs"][e["id"]]["how"] == "extraits du texte"
    syn = [x for x in lr.lib.entries() if x["kind"] == "synthese"]
    assert len(syn) == 1 and syn[0]["source"] == e["id"]
    assert st["quiz"] and all(q["source"] == e["id"] for q in st["quiz"].values())
    assert any(q["q"].startswith("Complétez") and "____" in q["q"] for q in st["quiz"].values())
    holes = [q for q in st["quiz"].values() if q["r"] == "volatilité"]       # un mot accentué se cache aussi, partout
    assert holes and all("volatilit" not in q["q"].lower() for q in holes)
    # Comprendre deux fois ne double rien.
    lr.understand(st, e)
    assert len([x for x in lr.lib.entries() if x["kind"] == "synthese"]) == 1


def test_research_sends_only_the_topic_and_keeps_what_it_finds_to_check(tmp_path):
    web = Web()
    lr, e, _ = _learner(tmp_path, {"YOUTUBE_API_KEY": "cle-de-test-youtube"}, web)
    st = lr.state()
    lr.understand(st, e)
    assert "trouvaille" in lr.research(st, e)
    hosts = {urllib.parse.urlsplit(u).hostname for u in web.urls}
    assert hosts == {"fr.wikipedia.org", "en.wikipedia.org", "export.arxiv.org", "www.googleapis.com"}
    for u in web.urls:                                   # jamais une phrase du document : les mots-clés
        assert "Awa" not in u and "coffre" not in urllib.parse.unquote_plus(u)
    assert "volatilité" in st["docs"][e["id"]]["terms"]              # écrit comme dans le document
    queries = [dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(u).query)) for u in web.urls]
    assert any(q.get("srsearch", "").startswith("volatilité") for q in queries)
    assert any(q.get("srsearch") == "Volatility" for q in queries)    # titre anglais de la page française
    assert any(q.get("search_query", "").startswith("all:Volatility") for q in queries)
    kinds = [x["kind"] for x in lr.lib.entries()]
    assert kinds.count("web") == 3 and kinds.count("youtube") == 1      # identifiant de vidéo forgé ignoré
    yt = next(x for x in lr.lib.entries() if x["kind"] == "youtube")
    assert yt["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ" and yt["source"] == e["id"]
    assert all("cle-de-test-youtube" not in lr.lib.text_of(x["id"]) for x in lr.lib.entries())
    assert "2:10 Le calcul" in lr.lib.text_of(yt["id"])                 # les moments écrits par l'auteur
    day = lr.day(st)
    assert day["web"] == 5 and day["youtube"] == 1 and lr.videos.left("atelier") == 39
    assert lr.expire() == 0
    lr.clock = lambda: yt["read_at"] + youtube.KEPT + 1                 # la règle de YouTube : 30 jours
    assert lr.expire() == 1 and not [x for x in lr.lib.entries() if x["kind"] == "youtube"]
    assert doc.KIND_FR["web"].endswith("(à vérifier)")


def test_research_keeps_only_what_speaks_of_the_topic_and_prunes_the_rest(tmp_path):
    """Une page qui ne reprend pas les mots du sujet n'est pas gardée ; la
    requête suivante est essayée. Les trouvailles d'avant le filtre sont
    retirées au premier cycle, une seule fois."""
    off = {"title": "Scythes", "extract": "Les Scythes sont un peuple nomade de la steppe eurasienne."}

    class Elsewhere(Web):
        def __call__(self, url):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            if "fr.wikipedia.org" in url and q.get("list") == "search":
                hit = 8 if len([u for u in self.urls if "srsearch" in u]) == 0 else 7
                self.urls.append(url)
                return json.dumps({"query": {"search": [{"pageid": hit, "title": "x"}]}}).encode()
            if "fr.wikipedia.org" in url and q.get("pageids") == "8":
                self.urls.append(url)
                return json.dumps({"query": {"pages": {"8": off}}}).encode()
            return super().__call__(url)

    web = Elsewhere()
    lr, e, _ = _learner(tmp_path, web=web)
    st = lr.state()
    lr.understand(st, e)
    lr.research(st, e)
    names = [x["name"] for x in lr.lib.entries() if x["kind"] == "web"]
    assert not any("Scythes" in n for n in names) and "Wikipédia (fr) : Volatilité" in names
    # Une trouvaille hors sujet d'avant le filtre : retirée au premier cycle, puis plus jamais recomptée.
    lr.lib.add_derived("web", "Wikipédia (en) : Scythians", "Scythians were nomads of the steppe.", e["id"],
                       "https://en.wikipedia.org/wiki/Scythians")
    lr.save(st)
    done = lr.cycle()["done"]
    assert any("hors sujet" in m for m in done)
    assert not any("Scythians" in x["name"] for x in lr.lib.entries())
    assert lr.state()["filter_version"] == asm.FILTER_VERSION
    assert not any("hors sujet" in m for m in lr.cycle()["done"])


def test_a_search_that_could_not_be_made_is_not_noted_as_done(tmp_path):
    """Internet coupé ou plafond du jour atteint : le document garde son tour.
    Il était noté « cherché, 0 trouvaille » et attendait une semaine (23/12/2026)."""
    web = Web()
    lr, e, clock = _learner(tmp_path, web=web)
    other = lr.lib.add_text("Notes", "Le carnet d'ordres montre la liquidité du marché. La liquidité rassure. " * 2)
    st = lr.state()
    lr.understand(st, e)
    lr.understand(st, other)
    doc_ = st["docs"][e["id"]]

    def due():
        return (lr._oldest(st, [e, other], "researched_at", asm.RESEARCH_DAYS) or {}).get("name")

    def cut(url):
        raise OSError("réseau coupé")
    lr.fetch = cut
    said = lr.research(st, e)
    assert "reportée à demain" in said and "Wikipédia (fr) sans réponse" in said and "arXiv sans réponse" in said
    assert "researched_at" not in doc_ and due() == "Notes"                      # un autre document, en attendant
    clock[0] += 86400
    assert due() == "Cours de risque"                                            # le lendemain, son tour revient
    lr.fetch, day = web, lr.day(st)
    day["web"] = asm.WEB_CALLS_DAY - 1
    web.urls.clear()
    assert lr.research(st, e) == "" and not web.urls and "researched_at" not in doc_    # plafond du jour : rien n'est lu
    day["web"] = 0
    assert "trouvaille(s)" in lr.research(st, e) and doc_["found"] == 3 and due() == "Notes"


def test_research_asks_for_the_notions_the_local_model_understood(tmp_path, monkeypatch):
    web = Web()
    lr, e, _ = _learner(tmp_path, LOCAL_ENV, web=web)
    monkeypatch.setattr(asm, "local_json", lambda *a: {
        "resume": "Le stop suit la volatilité.", "notions": ["gestion du risque", "volatilité"],
        "questions": [{"q": "Que fixe la volatilité ?", "r": "la distance du stop"}]})
    st = lr.state()
    assert "modèle local" in lr.understand(st, e)
    assert st["docs"][e["id"]]["notions"][0] == "gestion du risque"
    lr.research(st, e)
    first = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(web.urls[0]).query))
    assert first["srsearch"] == "gestion du risque"
    # Retirer le document retire tout ce que le bot en a appris.
    assert lr.lib.remove(e["id"])
    assert not lr.lib.entries()


def test_online_ais_get_the_topic_never_the_text_within_one_dollar_a_day(tmp_path, monkeypatch):
    env = {"ANTHROPIC_API_KEY": "k1", "OPENAI_API_KEY": "k2", "TG_LLM_PRIX_CLAUDE": "4/20",
           "TG_LLM_PRIX_OPENAI": "1/4"}
    lr, e, clock = _learner(tmp_path, env)
    sent = []

    def fake(purpose, prompt, user_text, call, env=None, base_privacy="", models=None, **kw):
        sent.append((user_text, base_privacy, models[0].provider))
        return modeles.Execution(True, "La volatilité guide le stop. Exemple : l'ATR.", models[0].provider,
                                 models[0].model, cost_usd=Decimal("0.30"))
    monkeypatch.setattr(modeles, "execute", fake)
    st = lr.state()
    lr.understand(st, e)
    assert "interrogé 2 IA" in lr.ask_models(st, e)
    assert all(t.startswith("Sujets : ") and "Awa" not in t and "coffre" not in t for t, _p, _m in sent)
    assert {m for _t, _p, m in sent} == {"claude", "openai"}
    assert Decimal(lr.day(st)["usd"]) == Decimal("0.65")              # 0,30 × 2 + recherche web de Claude
    assert st["docs"][e["id"]]["agreement"] == 1.0
    assert [x["kind"] for x in lr.lib.entries()].count("avis_ia") == 2
    lr.ask_models(st, e)                                              # 1,30 $ : plafond atteint, plus d'appel
    n = len(sent)
    lr.ask_models(st, e)
    assert len(sent) == n and "budget du jour atteint" in st["log"][-1]["text"]
    clock[0] += 86400                                                 # le lendemain, de nouveau permis
    lr.ask_models(st, e)
    assert len(sent) > n
    # « rien » : aucune IA en ligne ; sans prix déclaré : pas d'appel (dépense invisible).
    sent.clear()
    lr.env = dict(lr.env, TG_ATELIER_PARTAGE="rien")
    assert lr.ask_models(st, e) == "" and not sent
    lr.env = {"ANTHROPIC_API_KEY": "k1", "TG_LLM_DB": env.get("TG_LLM_DB", "")}
    lr.ask_models(st, e)
    assert not sent


def test_online_ais_that_do_not_answer_are_asked_again_tomorrow(tmp_path, monkeypatch):
    """Une panne des IA en ligne ne vaut pas une réponse : le document les
    interroge de nouveau le lendemain, pas une semaine plus tard."""
    lr, e, clock = _learner(tmp_path, {"ANTHROPIC_API_KEY": "k1", "TG_LLM_PRIX_CLAUDE": "4/20"})
    up = []

    def fake(purpose, prompt, user_text, call, env=None, base_privacy="", models=None, **kw):
        return modeles.Execution(bool(up), "La volatilité guide le stop." if up else "", models[0].provider,
                                 models[0].model, code="" if up else "MODEL_UNAVAILABLE")
    monkeypatch.setattr(modeles, "execute", fake)
    st = lr.state()
    lr.understand(st, e)

    def due():
        return lr._oldest(st, lr.sources(), "asked_at", asm.ASK_DAYS)
    assert due() == e and lr.ask_models(st, e) == ""
    assert not st["docs"][e["id"]].get("asked_at") and due() is None             # rien aujourd'hui
    clock[0] += 86400
    up.append(True)
    assert due() == e and "interrogé 1 IA" in lr.ask_models(st, e) and due() is None
    clock[0] += 86400
    assert due() is None                                                       # répondu : pas avant une semaine


def test_a_call_that_could_exceed_the_day_budget_is_not_made(tmp_path, monkeypatch):
    """Ce qui reste du budget limite la longueur de la réponse : même la plus
    longue possible, recherches web comprises, ne le dépasse pas."""
    env = {"ANTHROPIC_API_KEY": "k1", "MISTRAL_API_KEY": "k2", "TG_LLM_PRIX_CLAUDE": "4/20",
           "TG_LLM_PRIX_MISTRAL": "0.4/2", "TG_ATELIER_BUDGET_USD_JOUR": "0,3"}
    lr, e, _clock = _learner(tmp_path, env)
    asked = {}

    def chat(p, key, model, system, messages, out_tokens=None, ceiling=None, web=False):
        asked[p.name] = (ceiling, system + messages[0]["content"])
        return "Une réponse.", (10, 10)

    def run(purpose, prompt, user_text, call, env=None, base_privacy="", models=None, **kw):
        text, _tokens = call(models[0])
        return modeles.Execution(True, text, models[0].provider, models[0].model, cost_usd=Decimal("0.02"))
    monkeypatch.setattr(modeles, "chat_call", chat)
    monkeypatch.setattr(modeles, "execute", run)
    st = lr.state()
    prices = modeles.prices(env)
    answers, tried = lr.consult(st, "Qu'est-ce que l'ATR ?", asm.ASK, e["id"], "ATR")
    assert tried == 2 and len(answers) == 2
    ceiling, text = asked["claude"]
    worst = modeles.cost_of((len(text) // 3 + 1 + asm.WEB_READ_TOKENS, ceiling), prices["claude"]) + asm.WEB_SEARCH_USD
    assert asm.ANSWER_MIN <= ceiling < 16_000 and worst <= Decimal("0.3")
    lr.day(st)["usd"] = "0.2"                                         # il reste 0,10 $ : trop peu pour Claude seul
    asked.clear()
    answers, tried = lr.consult(st, "Qu'est-ce que l'ATR ?", asm.ASK, e["id"], "ATR")
    assert set(asked) == {"mistral"} and tried == 1
    assert "budget du jour atteint (0,30 $) : Claude" in st["log"][-1]["text"]


def q_of(st, question):
    return st["quiz"][asm.mw_key(question)]


def test_the_bot_practises_and_spaces_its_reviews(tmp_path):
    lr, e, clock = _learner(tmp_path)
    st = lr.state()
    lr.understand(st, e)
    lr._add_question(st, "Qui garde le coffre de la tontine ?", "Awa", e["id"])
    lr._add_question(st, "Quelle est la capitale de la Mongolie ?", "Oulan-Bator", e["id"])
    lr.lib.add_lesson("Combien je risque par achat ?", "Un pour cent du capital, jamais plus.")
    lr.exercise(st)
    assert q_of(st, "Combien je risque par achat ?")["box"] == 2           # vos leçons sont des exercices
    q = st["quiz"]
    good, bad = q[asm.mw_key("Qui garde le coffre de la tontine ?")], q[asm.mw_key("Quelle est la capitale de la Mongolie ?")]
    assert good["box"] == 2 and good["due"] == NOW + 2 * 86400
    assert bad["box"] == 1 and bad["wrong"] == 1 and bad["due"] == NOW + 86400
    assert st["docs"][e["id"]]["researched_at"] == 0                 # ratée : le sujet sera recherché de nouveau
    assert asm.recall("Oulan-Bator", "La capitale est Oulan-Bator.") and not asm.recall("", "x")
    assert asm.agreement(["stop volatilite capital", "stop volatilite risque"]) == 0.5 and asm.agreement(["seul"]) is None


def test_a_cycle_does_each_step_and_the_panel_shows_it(tmp_path, monkeypatch):
    monkeypatch.setattr(asm, "STUDY_DAY", 0)               # l'École à part (tests/test_cours.py)
    lr, e, clock = _learner(tmp_path)
    done = lr.cycle()["done"]
    assert done[0] == "identifié 1 contenu(s) : 1 cours à apprendre" and done[1].startswith("compris")
    assert any(d.startswith("cherché") for d in done) and any(d.startswith("contrôlé « Cours de risque »") for d in done)
    s = lr.status()
    assert s["documents"] == 1 and s["understood"] == 1 and s["researched"] == 1 and s["asked"] == 0
    assert s["share"] == "sujets" and s["budget"] == "1" and not s["youtube"] and s["log"]
    # Rien à refaire avant une semaine, sauf les exercices dus.
    assert not any(d.startswith(("compris", "cherché")) for d in lr.cycle()["done"])
    clock[0] += 8 * 86400
    assert any(d.startswith("cherché") for d in lr.cycle()["done"])
    lines = []
    cadence.show(lr.status(), lines.append)
    assert lines[0].startswith("Documents : 1") and any("sujets" in x for x in lines)
    assert asm.share_mode({"TG_ATELIER_PARTAGE": "tout"}) == "sujets"
    assert asm.budget({"TG_ATELIER_BUDGET_USD_JOUR": "abc"}) == 0             # plafond illisible : aucun appel payant
    assert asm.budget({"TG_ATELIER_BUDGET_USD_JOUR": "0,5"}) == Decimal("0.5")


ORDERS = ("PROMPT ÉTAPE 71 : tu dois créer le module de risque du marché. Construis les tests, implémente la stratégie, puis génère "
          "les contrats de données. Le code doit être typé. Interdiction de modifier la règle de trading. Livrables : fichiers "
          "à créer, critères d'acceptation, workflow de la volatilité et du stop. ")


def test_building_instructions_are_kept_but_neither_searched_nor_practised(tmp_path, monkeypatch):
    """Soixante consignes de construction occupaient la recherche, les IA et
    les exercices (28/12/2026)."""
    monkeypatch.setattr(asm, "STUDY_DAY", 0)
    web = Web()
    lr, e, clock = _learner(tmp_path, web=web)
    lr.lib.remove(e["id"])
    order = lr.lib.add_text("PROMPT ÉTAPE 71 _ RISQUE", ORDERS * 3)
    done = lr.cycle()["done"]
    assert done[0] == "identifié 1 contenu(s) : 1 consigne(s) de construction" and done[1].startswith("compris « PROMPT ÉTAPE 71")
    assert not web.urls and len(done) == 2                             # rien de plus : ni web, ni contrôle, ni exercice
    s = lr.status()
    assert s["questions"] and not s["due"] and not s["checked"]
    lr.lib.set_nature(order["id"], "cours")                            # votre choix passe avant
    clock[0] += 1500
    again = lr.cycle()["done"]
    assert web.urls and any(d.startswith("exercices") for d in again) and lr.status()["checked"] == 1
    lr.lib.set_nature(order["id"], "")
    assert not lr.due(lr.state(), lr.own())


def test_a_control_without_the_local_model_is_done_again_tomorrow(tmp_path, monkeypatch):
    monkeypatch.setattr(asm, "STUDY_DAY", 0)
    asked, ready = [], [False]
    monkeypatch.setattr(asm.Learner, "ready", lambda self: ready[0])
    monkeypatch.setattr(asm, "local_json", lambda *a, **k: None)
    monkeypatch.setattr(recoupement, "local_json", lambda env, pid, *a, **k: asked.append(pid) or {"verdicts": []})
    lr, e, clock = _learner(tmp_path, LOCAL_ENV)
    lr.lib.add_derived("web", "Wikipédia (fr) : Stop", "Un stop fixe ne suit pas la volatilité du marché. Les investisseurs s'en "
                       "servent en bourse pour vendre une action.", "ailleurs",
                       "https://fr.wikipedia.org/wiki/Stop")               # proche, mais il dit le contraire : à faire lire
    lr.cycle()
    doc_ = lr.state()["docs"][e["id"]]
    assert doc_["check"]["at"] == NOW and not doc_["check"]["model"] and not doc_.get("checked_at")
    assert doc_["later"]["checked_at"] == NOW + 86400 and not asked
    clock[0] += 3600
    assert not any(d.startswith("contrôlé") for d in lr.cycle()["done"])     # pas avant demain
    ready[0] = True
    clock[0] += 86400
    lr.cycle()
    assert asked == ["controle"] and lr.state()["docs"][e["id"]]["checked_at"] == clock[0]
    clock[0] += 86400
    lr.cycle()
    assert len(asked) == 1                                             # puis chaque semaine : l'École a appris depuis
    clock[0] += asm.CHECK_DAYS * 86400
    lr.cycle()
    assert len(asked) == 2


def test_what_the_local_model_could_not_read_is_given_to_it_again(tmp_path, monkeypatch):
    """Compris par des extraits faute de modèle local, un document lui est
    redonné quand il est prêt : les vôtres d'abord, READS fois au plus."""
    monkeypatch.setattr(asm, "STUDY_DAY", 0)
    answers, rest, open_ = [None], [0.0], [True]
    monkeypatch.setattr(asm, "local_json", lambda *a, **k: answers[0])
    monkeypatch.setattr(asm, "resting", lambda env, now: rest[0])
    monkeypatch.setattr(asm, "up", lambda env: open_[0])
    lr, e, clock = _learner(tmp_path, LOCAL_ENV)
    other = lr.lib.add_text("Notes de stop", "Le stop suit la volatilité. La volatilité mesure les écarts du marché. " * 2)

    def done():
        clock[0] += 1500
        return next(d for d in lr.cycle()["done"] if not d.startswith("identifié"))
    assert done().startswith("compris « Notes de stop » : extraits") and done().startswith("compris « Cours de risque » : extraits")
    assert lr.status()["understood"] == 2 and lr.status()["read"] == 0
    rest[0] = NOW + 9e6                                                        # il se repose : rien ne lui est demandé
    assert not any("modèle local" in d for d in lr.cycle()["done"]) and lr.status()["rest"] == rest[0]
    lines = []
    cadence.show(lr.status(), lines.append)
    assert any("au repos jusqu'à" in x for x in lines)
    rest[0], open_[0] = 0.0, False                                             # Ollama fermé : aucune lecture n'est usée
    for _ in range(asm.READS):
        clock[0] += 1500
        assert not any("modèle local" in d for d in lr.cycle()["done"])
    assert [d["reads"] for d in lr.state()["docs"].values()] == [1, 1] and lr.status()["down"]
    cadence.show(lr.status(), lines.append)
    assert any("Modèle local : arrêté : ouvrez Ollama" in x for x in lines)
    open_[0] = True
    with monkeypatch.context() as other_program:                               # quelqu'un d'autre se sert d'Ollama : de même
        other_program.setattr(modele_local, "guest", lambda env=None: True)
        other_program.setattr(asm, "guest", lambda env: True)
        with modele_local.unasked():
            assert not lr.ready() and not any("modèle local" in d for d in lr.cycle()["done"]) and lr.status()["guest"]
        cadence.show(lr.status(), lines.append)
    assert any("Modèle local : laissé à un autre programme" in x for x in lines) and not lr.status()["guest"]
    answers[0] = {"resume": "Un stop à trois fois la volatilité.", "notions": ["Stop suiveur"],
                  "questions": [{"q": "Où placer le stop ?", "r": "À trois fois la volatilité"}]}
    modele_local.engage()                                                      # vous lui parlez : le fil de fond attend,
    with modele_local.unasked():
        assert not lr.ready() and not any("modèle local" in d for d in lr.cycle()["done"])
    assert lr.ready()                                                          # mais pas « Apprendre maintenant »
    assert done().startswith("relu « Notes de stop » : modèle local") and done().startswith("relu « Cours de risque » : modèle local")
    st = lr.state()
    assert st["docs"][e["id"]]["notions"] == ["Stop suiveur"] and lr.status()["read"] == 2
    assert len([x for x in lr.lib.entries() if x["kind"] == "synthese"]) == 2  # la synthèse remplacée, pas doublée
    assert lr.to_read(st, lr.sources()) is None
    # Il ne répond toujours pas : les extraits restent, et il n'insiste pas sans fin.
    st["docs"][other["id"]].update(how=asm.EXTRACTS, reads=1)
    lr.save(st)
    answers[0] = None
    assert [done()[:12] for _ in range(asm.READS - 1)] == ["pas encore l"] * (asm.READS - 1)
    st = lr.state()
    assert st["docs"][other["id"]]["reads"] == asm.READS and lr.to_read(st, lr.sources()) is None
    assert "trois fois la volatilité" in lr.lib.text_of(next(
        x["id"] for x in lr.lib.entries() if x["kind"] == "synthese" and x["source"] == other["id"]))
    # Une version d'avant comptait aussi les lectures tentées Ollama fermé : rendues, une seule fois.
    del st["reads_version"]
    lr.save(st)
    assert done().startswith("pas encore lu") and lr.state()["docs"][other["id"]]["reads"] == 1
    assert done().startswith("pas encore lu") and lr.state()["docs"][other["id"]]["reads"] == 2
    assert lr.state()["docs"][e["id"]]["reads"] == 2                                # lu par le modèle : inchangé


def test_the_panel_route_learns_now_but_never_in_demo(tmp_path):
    cfg = tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                         lock_file=str(tmp_path / "tg.lock"), auto_diagnose_days=0)
    market = DemoMarket()
    lib = doc.Library(str(tmp_path / "panel-lib"))
    app = ps.PanelApp(cfg, DemoData(market), market, DemoControl(), None, False, "", True, [], news=DemoNews(),
                      assistant=pa.Assistant(Desk(library=lib)), library=lib)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert code == 200 and view["learning"] is None                  # pas de fil d'apprentissage ici
    lr, _e, _c = _learner(tmp_path)
    app.runner = cadence.Runner(lr)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert view["learning"]["documents"] == 1
    demo = ps.build_app(cfg, demo=True)
    assert demo.api("POST", "/api/atelier/cycle", {}, {})[0] == 400


class _CloudAI:
    provider = "claude"
    label = "Claude"

    def ask(self, system, msgs):
        raise AssertionError("vos documents ne partent jamais vers une IA en ligne")


def test_rachelle_keeps_your_documents_on_this_pc_and_marks_the_web_to_check(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"))
    lib.add_text("Carnet", "La tontine du quartier se réunit le premier samedi du mois.")
    r = pa.Assistant(Desk(_CloudAI(), lib)).reply("Quand se réunit la tontine du quartier ?", [], lambda: {})
    assert r["source"] == "local" and "premier samedi" in r["answer"]
    lib.add_derived("web", "Wikipédia (fr) : Tontine", "Une tontine est une épargne collective rotative.", "x",
                    "https://fr.wikipedia.org/wiki/Tontine")
    ask = "C'est quoi une épargne collective rotative ?"
    shown = rachelle_passages.from_documents({"answer": "", "topics": []}, lib.search(ask, 3), "fr", ask)["answer"]
    assert "rotative" in shown and "à vérifier" in shown


def test_the_local_model_reads_the_text_and_only_it(tmp_path, monkeypatch):
    lr, e, _ = _learner(tmp_path, LOCAL_ENV)
    seen = {}
    local = modeles.ModelManifest("local", "Llama", "LOCAL", "llama3.1", "127.0.0.1", ("texte",), "LOCAL_ONLY", True)
    cloud = modeles.ModelManifest("claude", "Claude", "CLOUD", "claude-opus-5-5", "api.anthropic.com", ("texte",),
                                  "PUBLIC", True)

    def fake(purpose, prompt, user_text, call, env=None, base_privacy="", models=None, verify=None, **kw):
        seen.update(privacy=base_privacy, kinds={m.kind for m in models}, text=user_text)
        out = json.dumps({"resume": "Le stop dépend de la volatilité.", "notions": ["volatilité", "stop"],
                          "questions": [{"q": "De quoi dépend la distance du stop ?", "r": "de la volatilité"}]})
        assert verify(out) == "" and verify("pas du JSON")
        return modeles.Execution(True, out, "local", "llama3.1")
    monkeypatch.setattr(modeles, "registry", lambda env=None: [cloud, local])
    monkeypatch.setattr(modeles, "execute", fake)
    st = lr.state()
    assert "modèle local" in lr.understand(st, e)
    assert seen["privacy"] == "LOCAL_ONLY" and seen["kinds"] == {"LOCAL"} and SECRET in seen["text"]
    assert "De quoi dépend la distance du stop ?" in {q["q"] for q in st["quiz"].values()}
    syn = next(x for x in lr.lib.entries() if x["kind"] == "synthese")
    assert "Le stop dépend de la volatilité." in lr.lib.text_of(syn["id"])
