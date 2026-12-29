"""Orchestre de Rachelle (panel/orchestre.py) : le répartiteur, le
vérificateur phrase par phrase, les agents de collecte et les IA (simulés,
sans réseau), vos documents gardés sur ce PC, le cerveau du bot et sa
mémoire, la démonstration et la route du panneau qui suit une réponse
approfondie."""

import inspect
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import pytest

import trendguard_bot as tg
from panel import assistant as asst
from panel import interface, rachelle_sujets
from panel import orchestre as orc
from panel import server as ps
from trendguard import garde_fou, modele_local, modeles, wikipedia, youtube
from trendguard import verificateur as ver

KEY = "k" * 20
LOCAL_URL = "http://127.0.0.1:11434/v1/chat/completions"
ENV = {"MISTRAL_API_KEY": KEY, "TG_LLM_LOCAL_URL": LOCAL_URL, "TG_LLM_LOCAL_MODEL": "qwen-essai"}
WIKI = ("Le relative strength index (RSI) est un indicateur technique de momentum créé par J. Welles Wilder "
        "en 1978. Il compare l'ampleur des hausses récentes à celle des baisses sur 14 périodes. "
        "Le RSI varie entre 0 et 100.")
# Une adresse d'actualité comme elles sont presque toutes : elle a l'air d'une clé.
NEWS = "https://news.google.com/rss/articles/CBMi" + "aB3xY" * 12 + "?oc=5"
CLEAN = ("Le RSI est un indicateur de momentum compris entre 0 et 100 [1]. Il compare les hausses et les "
         "baisses récentes sur 14 périodes [1].")


def _ctx():
    return {"status": {"state": "running", "mode": "paper", "equity": 10_120.0, "start_equity": 10_000.0,
                       "positions": 2, "max_positions": 8},
            "news": {"items": []}}


def _ledger(tmp_path, *models):
    """Un journal des IA où ces modèles ont réussi leur banc."""
    path = str(tmp_path / "trendguard_modeles.db")
    led = modeles.Ledger(path)
    for provider, model in models:
        led.bench_record("essai", modeles.bench_version(), {
            "provider": provider, "model": model, "accuracy": 1.0, "categories": {"faits": 1.0}, "p50_ms": 500,
            "cases": len(modeles.BENCH), "errors": 0, "passed": True, "note": ""})
    led.close()
    return path


class Lib:
    """Bibliothèque de l'Atelier simulée : passages trouvés, réponses retenues."""

    def __init__(self, passages=()):
        self.passages = list(passages)
        self.learned = []

    def search(self, query, k):
        return self.passages[:k]

    def entries(self):
        return []

    def lesson_for(self, message):
        return None

    def add_derived(self, kind, name, text, source, url="", **meta):
        self.learned.append({"kind": kind, "name": name, "text": text, "source": source})


def _fetch(url, timeout):
    if "wikipedia.org" in url and "list=search" in url:
        return json.dumps({"query": {"search": [{"pageid": 1, "title": "Relative strength index"}]}}).encode()
    if "wikipedia.org" in url and "prop=extracts" in url:
        return json.dumps({"query": {"pages": {"1": {"title": "Relative strength index", "extract": WIKI}}}}).encode()
    raise OSError("hors ligne")                                  # arXiv et le reste du web : injoignables


def _post(answers, seen):
    """IA simulées : le texte de chaque IA (local, cloud) et de la fusion."""
    def post(url, payload, headers, timeout):
        content = payload["messages"][-1]["content"]
        kind = "local" if "11434" in url else "fusion" if "RÉPONSES DES IA" in content else "cloud"
        seen.append({"kind": kind, "content": content, "payload": payload})
        text = answers[kind]
        if isinstance(text, Exception):
            raise text
        return {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}
    return post


def _run(orch, question, history=(), lang="fr", news=(), **kw):
    ctx = dict(_ctx(), news={"items": list(news)})
    job = orch.start(question, list(history), ctx, rachelle_sujets.local_answer(question, ctx, lang), lang=lang, **kw)
    assert job is not None and job["steps"][0]["id"] == "repartiteur"
    return orch.get(job["id"])


def _steps(snap):
    return {s["id"]: s for s in snap["steps"]}


# ---------- Répartiteur ----------

def test_dispatcher_deepens_notions_cryptos_and_analyses_not_the_bot_state():
    def w(q, **kw):
        return orc.wanted(q, rachelle_sujets.local_answer(q, _ctx()), **kw)
    assert w("Qu'est-ce que le RSI ?") == (True, "w_notion")
    assert w("Le bot est-il en mode réel ou paper ?") == (False, "")   # notion appliquée au bot : déjà exacte
    assert w("Explique le stop suiveur du bot") == (True, "w_notion")
    assert w("Que penses-tu de Solana ?") == (True, "w_asset")
    assert w("Comment va le bot ?") == (False, "")                      # l'état du bot : réponse exacte tout de suite
    assert w("Analyse approfondie de l'état du bot") == (True, "w_strong")
    assert w("Quel temps fait-il à Abidjan ?") == (False, "")           # la météo : jamais
    assert w("Bonjour") == (False, "")
    assert w("Comment va le bot ?", deep=True) == (True, "w_deep")      # bouton « Approfondir »
    assert w("Bonjour", files=["0123456789ab"]) == (True, "w_files")
    assert orc.Orchestra(demo=True).start("Comment va le bot ?", [], _ctx(),
                                          rachelle_sujets.local_answer("Comment va le bot ?", _ctx())) is None


# ---------- Vérificateur ----------

def test_checker_removes_unverified_claims_sentence_by_sentence():
    sources = ("QUESTION : Qu'est-ce que le RSI ?\nLe RSI varie entre 0 et 100, sur 14 périodes. "
               "Le bot a 10 120 USDT.")
    wiki = "https://fr.wikipedia.org/wiki/Relative_strength_index"
    known, urls = ver.numbers(sources), {ver._url_key(wiki)}
    cases = {
        "Votre capital atteint 10 120 USDT.": "",
        "Votre gain atteindra 4 321 USDT.": "amount",
        "Il donne 87 % de réussite.": "percent",
        "Le RSI varie entre 0 et 100 %.": "",                            # les bornes ne sont jamais inventées
        "Voir https://exemple.com/rsi pour la suite.": "url",
        f"Voir {wiki}.": "",
        "Gains garantis avec cette méthode.": "promise",
        "Achetez quand le RSI passe sous 30.": "advice",
        "N'investissez que ce que vous pouvez vous permettre de perdre.": "",
        "Le bitcoin va monter à la fin du mois.": "forecast",
        "Personne ne sait si le bitcoin va monter.": "",
    }
    for sentence, code in cases.items():
        assert ver.problem(sentence, known, urls)[0] == code, sentence
    for space in (" ", "\u00a0", "\u202f"):                                  # insécable : « 10 120 » se lisait 120
        assert ver.problem(f"Le capital est de 10{space}120 USDT.", [10120.0], ()) == ("", "")
        assert ver.numbers(f"10{space}120,5 USDT") == [10120.5]
    r = ver.check("**Le RSI**\n- Le RSI varie entre 0 et 100 [1].\n- Il se calcule sur 14 périodes [1].\n"
                  "- Achetez quand le RSI passe sous 30.", sources, [wiki], "fr")
    assert r["ok"] and "Achetez" not in r["text"] and "- Il se calcule sur 14 périodes [1]." in r["text"]
    assert [x["code"] for x in r["removed"]] == ["advice"] and r["sentences"] == 4
    assert ver.check("Trop court.", sources)["reason"] == "short"
    assert ver.check("🔒 Je suis désolée, je ne peux pas répondre à cette demande-là.", sources)["reason"] == "refusal"
    english = ("The RSI is a momentum indicator and it is one of the tools that you can use to see the trend "
               "of the market.")
    assert ver.check(english, sources, speak="fr")["reason"] == "language"
    liar = "Votre gain atteindra 4 321 USDT. Il donne 87 % de réussite. Le RSI varie entre 0 et 100."
    assert ver.check(liar, sources)["reason"] == "too_many"
    masked = ver.check("Le RSI varie entre 0 et 100. Votre clé sk-ant-abcdefghijklmnopqrstu fonctionne.", sources)
    assert masked["ok"] and "sk-ant" not in masked["text"]
    assert ver.needs_btc("Le backtest donne +41 % par an.")
    assert not ver.needs_btc("Le backtest donne +41 % par an, contre +24 % pour le bitcoin conservé.")


# ---------- Agents et IA ----------

def test_agents_consult_local_and_online_ais_verify_and_merge(tmp_path):
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"), ("local", "qwen-essai"))
    seen = []
    answers = {
        "local": ("**Le RSI**\nLe RSI (indice de force relative) compare les hausses et les baisses récentes [1]. "
                  "Au-dessus de 70, on parle de surachat. Le bitcoin va monter à 200 000 USDT d'ici mars."),
        "cloud": ("**Définition**\n- Le RSI est un oscillateur de momentum compris entre 0 et 100 [1].\n"
                  "- Créé par J. Welles Wilder en 1978, il se calcule sur 14 périodes [1].\n"
                  "- Achetez quand le RSI passe sous 30.\n"
                  "- TrendGuard n'utilise pas le RSI : sa règle est une cassure avec filtre de régime."),
        "fusion": ("**Le RSI en bref**\n- Le RSI mesure la vitesse des variations de prix sur 14 périodes [1].\n"
                   "- Le bot TrendGuard ne s'en sert pas : il suit la tendance (cassure et moyenne mobile)."),
    }
    ai = asst.AIHelper(ENV, post=_post(answers, seen), ledger_path=path)
    orch = orc.Orchestra(ai, env=ENV, fetch=_fetch, sync=True)
    history = [{"role": "user", "text": "mon mot de passe est Soleil2024!"},
               {"role": "assistant", "text": garde_fou.MASKED},
               {"role": "user", "text": "Et la bourse ?"}, {"role": "assistant", "text": "Le CAC 40 recule."}]
    snap = _run(orch, "Qu'est-ce que le RSI ?", history)
    st = _steps(snap)
    assert snap["state"] == "fini" and all(s["state"] in orc.FINAL for s in snap["steps"])
    assert st["web"]["state"] == "ok" and st["ia:mistral"]["state"] == "ok" and st["ia_locale"]["state"] == "ok"
    assert st["videos"]["state"] == "saute" and st["memoire"]["state"] == "saute"    # ni clé YouTube ni bibliothèque
    assert "Mistral" in st["fusion"]["detail"] and snap["sources"][0]["kind"] == "wikipedia"
    a = snap["answer"]
    assert "Le RSI en bref" in a and "https://fr.wikipedia.org/wiki/Relative_strength_index" in a
    assert "200 000" not in a and "Achetez" not in a                       # chiffre inventé et conseil retirés
    assert snap["grade"] == "moyenne" and "phrase(s) retirée(s)" in " ".join(snap["why"])
    assert all("Soleil2024" not in s["content"] for s in seen)              # un secret collé ne part jamais
    local = next(s for s in seen if s["kind"] == "local")
    assert "Et la bourse ?" in local["content"] and local["payload"]["max_tokens"] == orc.LOCAL_OUT_TOKENS
    assert local["payload"]["reasoning_effort"] == "none"                   # le modèle local répond sans réfléchir
    assert next(s for s in seen if s["kind"] == "cloud")["payload"]["max_tokens"] == orc.CLOUD_OUT_TOKENS
    assert len(local["content"]) <= orc.LOCAL_BRIEF                          # un dossier à la taille du modèle local


BUSY = json.dumps({"error": {"code": "cirrussearch-too-busy-error",
                             "info": "Search is currently too busy. Please try again later."}}).encode()
ETF = [("ETF", "ETF peut désigner un fonds négocié en bourse, une action ou un marché.", ""),
       ("ETF Airways", "ETF Airways est une compagnie aérienne croate effectuant des vols charters.", "ETF Airways"),
       ("Fonds négocié en bourse", "Un fonds négocié en bourse, en anglais exchange-traded fund (ETF), regroupe des "
                                   "actions et des obligations ; ses parts s'achètent en bourse.",
        "Exchange-traded fund")]
COIN = [("Cryptomonnaie", "Une cryptomonnaie est une monnaie électronique sans banque centrale, comme le bitcoin.",
         "Cryptocurrency"),
        ("Bitcoin", "Le Bitcoin est une cryptomonnaie, présentée en 2008 par Satoshi Nakamoto ; son prix varie "
                    "beaucoup sur le marché.", "Bitcoin")]
COIN_EN = [("Bitcoin Satoshi Vision", "Bitcoin Satoshi Vision is a cryptocurrency, a hard fork of Bitcoin Cash.", ""),
           ("Cryptocurrency wallet", "A cryptocurrency wallet stores the keys of bitcoin transactions, or of another "
                                     "cryptocurrency market.", ""),
           ("Bitcoin", "Bitcoin is the first decentralized cryptocurrency; its price varies a lot on the market.", "")]
ETHER = ("Ethereum", "Ethereum est un protocole d'échanges décentralisés fondé sur une blockchain ; son unité de compte, "
                     "l'ether, est un moyen de paiement.", "Ethereum")
CFD = [("Contrat de différence", "En finance, un CFD est un instrument financier dérivé et spéculatif, indexé sur la hausse "
                                 "ou la baisse du cours d'un sous-jacent.", "Contract for difference"),
       ("Compagnie de chemins de fer départementaux", "La Compagnie de chemins de fer départementaux (CFD) construit du "
                                                      "matériel ferroviaire. Elle est cotée en bourse ; son capital est "
                                                      "français.", "")]
SUPPLY = [("Offre et demande", "L'offre et la demande est un modèle économique de détermination des prix dans un marché.",
           "Supply and demand"),
          ("Loi de Say", "La loi de Say est une loi économique selon laquelle l'offre crée sa propre demande sur un "
                         "marché.", "Say's law")]
APPLE = ("AirDrop", "AirDrop is a proprietary wireless ad hoc service in Apple's operating systems, which can transfer "
                    "files among supported devices.", "")
COINS = ("Airdrop (cryptocurrency)", "An airdrop is an unsolicited distribution of a cryptocurrency token or coin, usually for "
                                     "free, to numerous wallet addresses.", "")
RESALE = [("Revente de billets", "La revente de billets (en anglais, ticket scalping) : les billets sont achetés puis "
                                 "vendus à un prix supérieur, sur un marché secondaire.", "Ticket resale")]
SCALPING = [("Scalping (trading)", "Scalping, in reference to trading in securities, may refer to arbitrage of small "
                                   "price gaps, or to a form of market manipulation.", "")]
CALL = [("Marché à terme", "Un marché à terme est un marché de bourse où se négocient des contrats.", "Futures exchange"),
        ("Appel de marge", "L'appel de marge est la somme demandée par la chambre de compensation quand un compte "
                           "de bourse ne couvre plus son risque.", "Margin call")]
SESSION = [("Journal de trading", "Un journal de trading note chaque transaction d'une séance de day trading en bourse.",
            "Trading journal"),
           ("Spéculation sur séance", "La spéculation sur séance consiste à faire des achats puis des ventes durant la "
                                      "même séance de bourse.", "Day trading")]


class Wiki:
    """Wikipédia simulée : `pages[(langue, recherche)]` = (titre, début, titre
    anglais) dans son ordre ; la page « ETF » est une homonymie. `busy` :
    combien de réponses « trop occupée » avant la première vraie. `paper` :
    l'étude (titre, résumé) que rend arXiv."""

    def __init__(self, pages, busy=0, paper=("", "")):
        self.pages, self.busy, self.reads, self.paper = pages, busy, [], paper
        self.every = [p for found in pages.values() for p in found]

    def __call__(self, url, timeout):
        parts = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(parts.query))
        if parts.hostname == "export.arxiv.org":
            return ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2612.01234v1</id>'
                    "<title>%s</title><summary>%s</summary></entry></feed>" % self.paper).encode()
        self.reads.append(q.get("srsearch") or "pages")
        if self.busy:
            self.busy -= 1
            return BUSY
        if q.get("list") == "search":
            found = self.pages.get((parts.hostname[:2], q["srsearch"]), [])[:int(q["srlimit"])]
            return json.dumps({"query": {"search": [{"pageid": self.every.index(p)} for p in found]}}).encode()
        return json.dumps({"query": {"pages": {k: {
            "title": self.every[int(k)][0], "extract": self.every[int(k)][1],
            "langlinks": [{"lang": "en", "*": self.every[int(k)][2]}] if self.every[int(k)][2] else [],
            **({"pageprops": {"disambiguation": ""}} if self.every[int(k)][0] == "ETF" else {})}
            for k in q["pageids"].split("|")}}}).encode()


def _read_web(question, wiki, **usage):
    """Les titres que cite une réponse approfondie, et l'étape du web."""
    orch = orc.Orchestra(env={}, fetch=wiki, sync=True)
    orch._usage.update(usage)
    snap = _run(orch, question, lang="en" if question.startswith("What") else "fr", deep=True)
    return [s["title"].split(" : ", 1)[1] for s in snap["sources"] if s["kind"] == "wikipedia"], _steps(snap)["web"]


@pytest.mark.parametrize("question, pages, titles", [
    # Ni l'homonymie ni la compagnie aérienne : la troisième page.
    ("C'est quoi un ETF ?", {("fr", "ETF"): ETF}, ["Fonds négocié en bourse"]),
    # Une recherche choisie d'avance : la page que nomme la question passe devant.
    ("Qui a inventé le bitcoin ?", {("fr", "Bitcoin (cryptomonnaie)"): COIN}, ["Bitcoin"]),
    ("What is bitcoin?", {("en", "Bitcoin (cryptocurrency)"): COIN_EN}, ["Bitcoin"]),             # la troisième
    # Une crypto sans page à son nom : ni la page générale, ni une plateforme.
    ("C'est quoi ATOM ?", {("fr", "ATOM (cryptomonnaie)"): COIN[:1], ("en", "ATOM (cryptocurrency)"): COIN_EN[:2]}, []),
    # Deux cryptos : la page de chacune, pas la page générale qui parle des deux.
    ("Quelle est la différence entre le Bitcoin et l'Ethereum ?",
     {("fr", "Bitcoin (cryptomonnaie)"): COIN, ("fr", "Ethereum (cryptomonnaie)"): [COIN[0], ETHER]},
     ["Bitcoin", "Ethereum"]),
    # Un sujet d'un seul mot : la page suivante est un homonyme.
    ("Qu'est-ce qu'un CFD ?", {("fr", "CFD"): CFD}, ["Contrat de différence"]),
    # Un sujet de plusieurs mots qu'aucune page ne nomme : les deux plus proches.
    ("C'est quoi la loi de l'offre et de la demande ?", {("fr", "loi offre demande"): SUPPLY},
     ["Offre et demande", "Loi de Say"]),
    # Aucune page française n'est celle du sujet : l'anglaise est lue aussi.
    ("C'est quoi le scalping ?", {("fr", "scalping"): RESALE, ("en", "scalping"): SCALPING}, ["Scalping (trading)"]),
    # Le titre anglais d'une page française dit aussi son sujet.
    ("C'est quoi un margin call ?", {("fr", "margin call"): CALL}, ["Appel de marge"]),
    # Une notion du programme : sa page vérifiée est cherchée sous son titre.
    ("C'est quoi le day trading ?", {("fr", "Spéculation sur séance"): SESSION}, ["Spéculation sur séance"]),
    # Une page anglaise qui porte le nom sans parler de finance n'aide pas une question française.
    ("C'est quoi un airdrop ?", {("en", "airdrop"): [APPLE]}, []),
    ("C'est quoi un airdrop ?", {("en", "airdrop"): [APPLE, COINS]}, ["Airdrop (cryptocurrency)"]),
])
def test_the_web_agent_cites_the_page_of_the_subject(question, pages, titles):
    got, step = _read_web(question, Wiki(pages))
    assert got == titles and step["state"] == ("ok" if titles else "vide")


@pytest.mark.parametrize("paper, cited", [
    (("Volatility clustering in equity markets", "In short, finance needs better models of short horizons."), False),
    (("Short selling and price discovery", "Evidence from the ban on short sales in equity markets."), True),
])
def test_a_paper_must_name_the_notion_in_its_title(paper, cited):
    """« In short » se lit dans bien des résumés d'arXiv, sans rien dire de la
    vente à découvert (« Short (finance) »)."""
    snap = _run(orc.Orchestra(env={}, fetch=Wiki({}, paper=paper), sync=True), "Comment vendre à découvert ?", deep=True)
    assert [s["title"] for s in snap["sources"] if s["kind"] == "arxiv"] == ["arXiv : " + paper[0]] * cited


def test_the_web_agent_says_what_it_could_not_read(monkeypatch):
    """« Rien de pertinent » est réservé à ce qui a été lu : Wikipédia trop
    occupée, un plafond atteint ou une question sur le bot se disent
    autrement. Avant le 23/12/2026, l'étape affichait une erreur Python."""
    monkeypatch.setattr(wikipedia, "RETRY_PAUSE", 0)
    ask, pages = "C'est quoi un ETF ?", {("fr", "ETF"): ETF}
    wiki = Wiki({})
    assert _read_web("Pourquoi le bot attend ?", wiki)[1]["detail"] == orc.L["no_terms"][0] and not wiki.reads
    _got, step = _read_web(ask, Wiki({}))
    assert step["state"] == "vide" and step["detail"].startswith("rien de pertinent")
    _got, step = _read_web(ask, Wiki(pages), day=time.strftime("%Y-%m-%d", time.gmtime()), web=orc.WEB_CALLS_DAY)
    assert (step["state"], step["detail"]) == ("saute", orc.L["web_cap"][0])
    wiki = Wiki(pages, busy=1)                                                 # un refus passager : redemandé une fois
    assert _read_web(ask, wiki)[0] == ["Fonds négocié en bourse"] and wiki.reads[:3] == ["ETF", "ETF", "pages"]
    wiki = Wiki(pages, busy=99)
    _got, step = _read_web(ask, wiki)
    assert (step["state"], step["detail"]) == ("echec", orc.L["web_fail"][0])
    assert len(wiki.reads) <= orc.WEB_CALLS_QUESTION


def test_the_local_ai_serves_one_question_at_a_time(tmp_path):
    """Deux questions à la suite : la seconde attend son tour (l'itinéraire le
    dit) et reçoit sa réponse. Elle la perdait : son délai s'usait dans la file
    d'Ollama, et cette attente passait pour une panne du modèle (23/12/2026)."""
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"), ("local", "qwen-essai"))
    env = dict(ENV, TG_RACHELLE_WEB="false")
    talks, seen, jobs = [], [], []

    def step(k):
        return _steps(orch.get(jobs[k]))["ia_locale"]

    def post(url, payload, headers, timeout):
        if url != LOCAL_URL:
            return {"choices": [{"message": {"content": "Non."}}], "usage": {}}    # trop court : écarté
        seen.append(modele_local._MODEL.locked())
        end = time.time() + 10
        while len(seen) == 1 and time.time() < end and not (
                len(jobs) == 2 and "attend son tour" in {step(0)["detail"][:15], step(1)["detail"][:15]}):
            time.sleep(0.01)                                                   # la première dure, l'autre attend
        talks.append(modele_local._TALKS[0])
        return {"choices": [{"message": {"content": CLEAN}}], "usage": {}}
    ai = asst.AIHelper(env, post=post, ledger_path=path)
    orch = orc.Orchestra(ai, env=env)
    for q in ("Qu'est-ce que le RSI ?", "Qu'est-ce que le MACD ?"):
        jobs.append(orch.start(q, [], _ctx(), rachelle_sujets.local_answer(q, _ctx()))["id"])
    end = time.time() + 20
    while any(orch.get(j)["state"] == "en_cours" for j in jobs) and time.time() < end:
        time.sleep(0.02)
    assert [step(k)["state"] for k in (0, 1)] == ["ok", "ok"]
    assert seen == [True, True] and talks == [2, 1]                            # l'une puis l'autre
    prompt = ("rachelle", orc.EXPERT_SYSTEM)
    asked = [{"role": "user", "content": "Bonjour"}]
    with modele_local.conversation():                                          # son tour ne vient pas : c'est dit…
        ex = ai.consult(["local"], prompt, orc.EXPERT_SYSTEM, asked, patience=0)
        assert orc.why_not(ex) == ("saute", "le modèle local répond à d'autres questions")
        assert ai.consult(["mistral"], prompt, orc.EXPERT_SYSTEM, asked, patience=0).ok     # une IA en ligne n'attend pas
    led = modeles.Ledger(path)
    assert led.conn.execute("SELECT count(*), sum(ok) FROM llm_executions WHERE provider='local'").fetchone() == (2, 2)
    led.close()                                                                # … et ce n'est pas une panne


def test_online_ai_failures_are_traced_and_invented_figures_rejected(tmp_path):
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"))
    env = {"MISTRAL_API_KEY": KEY, "GEMINI_API_KEY": KEY, "TG_RACHELLE_WEB": "false"}
    liar = "Votre gain atteint 4 321 USDT depuis le début du mois, un très bon résultat."
    ai = asst.AIHelper(env, post=_post({"cloud": liar}, []), ledger_path=path)
    snap = _run(orc.Orchestra(ai, env=env, sync=True), "Combien ai-je gagné ?", deep=True)
    st = _steps(snap)
    assert st["ia:gemini"]["state"] == "saute"                              # jamais évaluée au banc
    assert "4 321" not in snap["answer"] and "Mistral : écartée (trop d'affirmations" in snap["answer"]
    assert "10 120" in snap["answer"]                                       # les faits du bot restent
    broken = asst.AIHelper(env, post=_post({"cloud": OSError("réseau coupé")}, []), ledger_path=path)
    snap = _run(orc.Orchestra(broken, env=env, sync=True), "Qu'est-ce que le RSI ?")
    assert _steps(snap)["ia:mistral"]["state"] == "echec" and snap["state"] == "fini"
    assert snap["grade"] == "faible" and "Aucune IA n'a donné de réponse vérifiée" in snap["answer"]
    assert "Les faits du bot" in snap["answer"]                             # la réponse immédiate reste


def test_a_news_item_keeps_its_link_and_does_not_send_online_ais_away(tmp_path):
    """Prise pour une clé, l'adresse d'une actualité était masquée (« ••• »,
    lien mort), et le dossier qui la contenait n'allait à aucune IA en ligne
    (23/12/2026). Une IA cite un numéro : l'adresse n'est plus dans le dossier."""
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"), ("local", "qwen-essai"))
    seen, env = [], dict(ENV, TG_RACHELLE_WEB="false")
    said = ("Le bitcoin recule avec les retraits des fonds cotés américains [source 1] [FAITS]. Les acheteurs restent "
            "prudents sur ce marché [7]. Le bot reste à l'écart tant que la tendance est baissière [dossier].")
    ai = asst.AIHelper(env, post=_post({"local": said, "cloud": said, "fusion": said}, seen), ledger_path=path)
    snap = _run(orc.Orchestra(ai, env=env, sync=True), "Pourquoi le bitcoin baisse ?", news=[{
        "title": "Le bitcoin baisse", "source": "Le Journal", "published": "2026-12-23T08:00:00+00:00", "assets": ["BTC"],
        "summary": "Le bitcoin baisse : les fonds cotés américains perdent deux milliards.", "url": NEWS}])
    assert {s["kind"] for s in seen} == {"local", "cloud", "fusion"} and not any("news.google" in s["content"] for s in seen)
    a = snap["answer"]
    assert f"[lire]({NEWS})" in a and "•••" not in a and snap["sources"][0]["url"] == NEWS
    assert "américains [1]. Les acheteurs" in a and not any(x in a for x in ("[FAITS]", "[dossier]", "[7]", "[source"))


def test_a_key_is_masked_and_the_address_of_a_source_is_not():
    key = "aB3xY" * 8
    said = garde_fou.redact(f"Voir {NEWS} ; clé {key} ; https://exemple.com/{key}", [NEWS, ""])
    assert NEWS in said and key not in said.replace(NEWS, "") and said.count("•••") == 2


def test_sources_are_read_in_the_order_they_answer():
    pieces = [orc._piece(kind, "x", kind, "t", private=kind == "document")
              for kind in ("actualite", "document", "faits", "arxiv", "wikipedia")]

    def order(question):
        return [p["kind"] for p in orc._ordered(question, pieces)]
    assert order("C'est quoi un ETF ?") == ["wikipedia", "arxiv", "actualite", "document"]
    assert order("Pourquoi le bitcoin baisse ?") == ["actualite", "wikipedia", "arxiv", "document"]
    written = set(re.findall(r'_piece\(\s*"(\w+)"', inspect.getsource(orc)))
    assert {"wikipedia", "video"} <= written <= {*orc.SOURCE_ORDER, *orc.BOT_KINDS}


def test_without_an_ai_the_answer_opens_on_what_the_sources_define():
    page = ("Fonds négocié en bourse", "Les parts s'achètent en bourse. Un fonds négocié en bourse, en anglais "
                                       "exchange-traded fund (ETF), est un fonds de placement.", "Exchange-traded fund")
    orch = orc.Orchestra(env={}, fetch=Wiki({("fr", "ETF"): [page]}), sync=True)
    snap = _run(orch, "C'est quoi un ETF ?", deep=True)
    assert snap["answer"].startswith("**L'essentiel**\nUn fonds négocié en bourse, en anglais exchange-traded fund (ETF), "
                                     "est un fonds de placement. [1]\n")
    assert "question couverte à 100 %" in snap["why"] and "[lire](https://fr.wikipedia.org/wiki/Fonds_n" in snap["answer"]
    # Une question sur le bot : ses faits répondent, et aucun sujet n'est « couvert à 0 % ».
    snap = _run(orch, "Pourquoi le bot n'achète pas ?", deep=True)
    assert "appuyée sur les faits du bot" in snap["why"] and "couverte" not in snap["answer"]


def test_the_gist_of_an_answer_is_said_once(tmp_path):
    env = {"TG_LLM_LOCAL_URL": LOCAL_URL, "TG_LLM_LOCAL_MODEL": "qwen-essai", "TG_RACHELLE_WEB": "false"}
    lead = "Le RSI mesure la vitesse des variations de prix. Il va de 0 à 100."
    said = lead + " " + "Il compare les hausses et les baisses récentes. " * 14
    ai = asst.AIHelper(env, post=_post({"local": said}, []), ledger_path=_ledger(tmp_path, ("local", "qwen-essai")))
    a = _run(orc.Orchestra(ai, env=env, sync=True), "Qu'est-ce que le RSI ?")["answer"]
    assert a.startswith(f"**L'essentiel**\n{lead}\n\n**En détail**\nIl compare") and a.count(lead) == 1


def test_ollama_closed_is_said_in_the_route(tmp_path):
    env = {"TG_LLM_LOCAL_URL": LOCAL_URL, "TG_LLM_LOCAL_MODEL": "qwen-essai", "TG_RACHELLE_WEB": "false"}
    down = urllib.error.URLError(ConnectionRefusedError(10061, "refusée"))
    ai = asst.AIHelper(env, post=_post({"local": down}, []), ledger_path=_ledger(tmp_path, ("local", "qwen-essai")))
    orch = orc.Orchestra(ai, env=env, sync=True)
    for _ in range(modeles.BREAKER_FAILS + 1):                                 # jamais « disjoncteur ouvert »
        step = _steps(_run(orch, "Qu'est-ce que le RSI ?"))["ia_locale"]
        assert (step["state"], step["detail"]) == ("echec", modeles.LOCAL_DOWN)


def test_your_documents_stay_on_this_pc(tmp_path):
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"), ("local", "qwen-essai"))
    seen = []
    lib = Lib([{"id": "0123456789ab", "kind": "pdf", "name": "mon_cours.pdf", "score": 0.9,
                "text": "Mon cours : le RSI mesure le momentum ; au-dessus de 70, on parle de surachat, "
                        "sous 30 de survente."}])
    env = dict(ENV, TG_RACHELLE_WEB="false")
    answers = {"local": "D'après votre cours, le RSI au-dessus de 70 signale un surachat [1].", "cloud": CLEAN}
    ai = asst.AIHelper(env, post=_post(answers, seen), ledger_path=path)
    snap = _run(orc.Orchestra(ai, lib, env=env, sync=True), "Qu'est-ce que le RSI ?")
    st = _steps(snap)
    assert st["memoire"]["state"] == "ok" and st["ia:mistral"]["state"] == "saute"
    assert [s["kind"] for s in seen] == ["local"] and "mon_cours.pdf" in seen[0]["content"]
    assert "rédigée sur ce PC, sans IA en ligne" in snap["answer"] and lib.learned == []


def test_a_private_answer_does_not_leak_through_the_next_question(tmp_path):
    """La réponse tirée d'un document privé reste dans la conversation : à la
    question suivante, sans document, elle partait vers l'IA en ligne."""
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"), ("local", "qwen-essai"))
    seen = []
    env = dict(ENV, TG_RACHELLE_WEB="false")
    ai = asst.AIHelper(env, post=_post({"local": CLEAN, "cloud": CLEAN, "fusion": CLEAN}, seen), ledger_path=path)
    talk = [{"role": "user", "text": "Que dit mon contrat ?"},
            {"role": "assistant", "text": "D'après votre document, le loyer secret est de 412 euros."}]
    _run(orc.Orchestra(ai, Lib(), env=env, sync=True), "Qu'est-ce que le RSI ?", history=talk)
    online = [s["content"] for s in seen if s["kind"] != "local"]
    local = [s["content"] for s in seen if s["kind"] == "local"]
    assert online and local
    assert not any("412" in c for c in online) and all("412" in c for c in local)
    assert all("Que dit mon contrat ?" in c for c in online)       # vos questions gardent le fil


def test_the_bot_brain_passes_its_analyses_and_learns_solid_answers(tmp_path):
    path = _ledger(tmp_path, ("mistral", "mistral-medium-latest"))
    env = {"MISTRAL_API_KEY": KEY}
    seen = []
    lib = Lib()
    ai = asst.AIHelper(env, post=_post({"cloud": CLEAN}, seen), ledger_path=path)
    orch = orc.Orchestra(ai, lib, env=env, fetch=_fetch, sync=True)
    snap = _run(orch, "Qu'est-ce que le RSI ?")
    assert snap["grade"] == "élevée" and "mémoire du bot" in _steps(snap)["auditeur"]["detail"]
    learned = lib.learned[0]
    assert learned["kind"] == "avis_ia" and learned["source"] == "rachelle"
    assert "Réponse vérifiée de Rachelle" in learned["text"] and "wikipedia.org" in learned["text"]
    _run(orch, "Qu'est-ce que le RSI du bitcoin ?")                        # une crypto : des chiffres qui changent
    _run(orch, "Pourquoi le bot attend ?", deep=True)                      # l'état du bot : vrai aujourd'hui seulement
    assert len(lib.learned) == 1
    # Le cerveau du bot transmet ses analyses que la réponse immédiate n'a pas montrées.
    seen.clear()
    snap = _run(orch, "Pourquoi le bot a vendu ADA ?", deep=True)
    brain = _steps(snap)["cerveau"]
    assert brain["state"] == "ok" and "analyse(s) du bot transmise(s)" in brain["detail"]
    sell = rachelle_sujets.topic_text("sell", dict(_ctx(), message="Pourquoi le bot a vendu ADA ?"), "fr").replace("**", "")
    assert sell[:80] in seen[0]["content"] and "FAITS DU BOT" in seen[0]["content"]


def test_demo_agents_are_simulated_without_ai_nor_web():
    orch = orc.Orchestra(demo=True, sync=True, sleep=lambda s: None)
    snap = _run(orch, "Qu'est-ce que le RSI ?")
    st = _steps(snap)
    assert snap["state"] == "fini" and snap["grade"] == "démonstration"
    assert st["web"]["state"] == "ok" and st["ia_locale"]["state"] == "saute"
    assert "Démonstration" in snap["answer"] and orch.describe()["demo"] is True


def test_rachelle_says_what_she_can_consult():
    env = dict(ENV, YOUTUBE_API_KEY="y" * 39)
    d = orc.Orchestra(asst.AIHelper(env), env=env).describe([{"provider": "mistral", "p50_ms": 1200},
                                                             {"provider": "local", "down": True}])
    assert d["local"]["model"] == "qwen-essai" and d["cloud"][0]["label"] == "Mistral"
    assert "1,2 s" in d["cloud"][0]["state"] and d["web"] and d["youtube"] and not d["attach"]
    assert modeles.DOWN_LAST in d["local"]["state"]
    off = orc.Orchestra(asst.AIHelper(dict(env, PANEL_ASSISTANT_IA="false", TG_RACHELLE_WEB="false")))
    d = off.describe([])
    assert not d["ai_enabled"] and not d["web"] and d["local"] is None and d["cloud"] == []
    snap = _run(orc.Orchestra(asst.AIHelper({"PANEL_ASSISTANT_IA": "false"}), sync=True,
                              env={"TG_RACHELLE_WEB": "false"}), "Qu'est-ce que le RSI ?")
    assert _steps(snap)["ia_locale"]["state"] == "saute" and "Les faits du bot" in snap["answer"]


def test_jobs_are_bounded_and_forgotten():
    clock = [1000.0]
    orch = orc.Orchestra(demo=True, sync=True, sleep=lambda s: None, clock=lambda: clock[0])
    first = _run(orch, "Qu'est-ce que le RSI ?")["id"]
    clock[0] += orc.JOB_TTL + 1
    _run(orch, "Qu'est-ce que le MACD ?")
    assert orch.get(first) is None and len(orch.jobs) == 1                 # oubliée 30 minutes après la fin
    with pytest.raises(ValueError):
        asst.Assistant(None, None, orch).job(first)


# ---------- Route du panneau ----------

@pytest.fixture
def demo_server(tmp_path):
    cfg = tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                         lock_file=str(tmp_path / "tg.lock"), auto_diagnose_days=0)
    app = ps.build_app(cfg, demo=True)
    app.data.values()                    # les 520 valeurs d'exemple, calculées une fois : avant toute requête à délai
    httpd = ps.serve(app, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _get(url):
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _send(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"X-TrendGuard": "1", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read())


def test_the_panel_follows_a_deep_answer(demo_server):
    info = _get(demo_server + "/api/assistant?lang=fr")[1]
    assert info["orchestra"] is True and info["attach"] is False           # la démo ne lit aucun fichier
    r = _send(demo_server + "/api/assistant", {"message": "Qu'est-ce que le RSI ?", "lang": "fr"})
    assert r["source"] == "local" and "RSI" in r["answer"] and r["job"]["id"]
    for _ in range(100):
        code, snap = _get(demo_server + "/api/assistant/job?id=" + r["job"]["id"])
        if snap["state"] != "en_cours":
            break
        time.sleep(0.1)
    assert code == 200 and snap["state"] == "fini" and snap["grade"] == "démonstration"
    code, err = _get(demo_server + "/api/assistant/job?id=inconnu")
    assert code == 400 and "inconnue" in err["error"]
    assert "job" not in _send(demo_server + "/api/assistant", {"message": "Comment va le bot ?", "lang": "fr"})
    assert interface.command_class("GET", "/api/assistant/job") == "READ"


def test_a_video_is_cited_at_the_moment_that_answers():
    """Le lien mène au moment écrit par l'auteur ; la part du jour faite, le
    reste des recherches est gardé au propriétaire."""
    asked = []

    def get(url, _timeout, _headers):
        if "/search?" in url:
            asked.append(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["q"])
            return json.dumps({"items": [{"id": {"videoId": "dQw4w9WgXcQ"}}]}).encode()
        return json.dumps({"items": [{"id": "dQw4w9WgXcQ", "snippet": {
            "title": "Le stop suiveur en bourse", "channelTitle": "Cours",
            "description": "Le stop suiveur expliqué.\n0:00 Début\n2:10 Le stop suiveur\n5:00 Fin"}}]}).encode()
    videos = youtube.Client("", {youtube.KEY: "cle-d-essai"}, get)
    orch = orc.Orchestra(env={}, fetch=Wiki({}), sync=True, videos=videos)
    snap = _run(orch, "C'est quoi un stop suiveur ?", deep=True)
    assert _steps(snap)["videos"]["state"] == "ok" and videos.left("rachelle") == 29
    assert "watch?v=dQw4w9WgXcQ&t=130s" in json.dumps(snap)
    _run(orch, "C'est quoi un market maker ?", deep=True)
    assert asked[1:] == ["Teneur de marché"]                 # le nom de la notion, jamais le titre de Wikipédia
    videos._memory["quota"]["rachelle"] = youtube.SHARES["rachelle"]
    snap = _run(orch, "C'est quoi un ETF ?", deep=True)
    assert _steps(snap)["videos"]["state"] == "saute" and videos.left() == 70
