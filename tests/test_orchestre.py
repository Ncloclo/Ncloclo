"""Orchestre de Rachelle (panel/orchestre.py) : le répartiteur, le
vérificateur phrase par phrase, les agents de collecte et les IA (simulés,
sans réseau), vos documents gardés sur ce PC, le cerveau du bot et sa
mémoire, la démonstration et la route du panneau qui suit une réponse
approfondie."""

import json
import threading
import time
import urllib.error
import urllib.request

import pytest

import trendguard_bot as tg
from panel import assistant as asst
from panel import interface, rachelle_garde, rachelle_sujets
from panel import orchestre as orc
from panel import server as ps
from trendguard import modeles

KEY = "k" * 20
LOCAL_URL = "http://127.0.0.1:11434/v1/chat/completions"
ENV = {"MISTRAL_API_KEY": KEY, "TG_LLM_LOCAL_URL": LOCAL_URL, "TG_LLM_LOCAL_MODEL": "qwen-essai"}
WIKI = ("Le relative strength index (RSI) est un indicateur technique de momentum créé par J. Welles Wilder "
        "en 1978. Il compare l'ampleur des hausses récentes à celle des baisses sur 14 périodes. "
        "Le RSI varie entre 0 et 100.")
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


def _run(orch, question, history=(), **kw):
    ctx = _ctx()
    job = orch.start(question, list(history), ctx, rachelle_sujets.local_answer(question, ctx), **kw)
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
    known, urls = orc._numbers(sources), {orc._url_key(wiki)}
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
        assert orc.problem(sentence, known, urls)[0] == code, sentence
    r = orc.check("**Le RSI**\n- Le RSI varie entre 0 et 100 [1].\n- Il se calcule sur 14 périodes [1].\n"
                  "- Achetez quand le RSI passe sous 30.", sources, [wiki], "fr")
    assert r["ok"] and "Achetez" not in r["text"] and "- Il se calcule sur 14 périodes [1]." in r["text"]
    assert [x["code"] for x in r["removed"]] == ["advice"] and r["sentences"] == 4
    assert orc.check("Trop court.", sources)["reason"] == "short"
    assert orc.check("🔒 Je suis désolée, je ne peux pas répondre à cette demande-là.", sources)["reason"] == "refusal"
    english = ("The RSI is a momentum indicator and it is one of the tools that you can use to see the trend "
               "of the market.")
    assert orc.check(english, sources, speak="fr")["reason"] == "language"
    liar = "Votre gain atteindra 4 321 USDT. Il donne 87 % de réussite. Le RSI varie entre 0 et 100."
    assert orc.check(liar, sources)["reason"] == "too_many"
    masked = orc.check("Le RSI varie entre 0 et 100. Votre clé sk-ant-abcdefghijklmnopqrstu fonctionne.", sources)
    assert masked["ok"] and "sk-ant" not in masked["text"]
    assert orc.needs_btc("Le backtest donne +41 % par an.")
    assert not orc.needs_btc("Le backtest donne +41 % par an, contre +24 % pour le bitcoin conservé.")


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
               {"role": "assistant", "text": rachelle_garde.MASKED},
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
    d = orc.Orchestra(asst.AIHelper(env), env=env).describe([{"provider": "mistral", "p50_ms": 1200}])
    assert d["local"]["model"] == "qwen-essai" and d["cloud"][0]["label"] == "Mistral"
    assert "1,2 s" in d["cloud"][0]["state"] and d["web"] and d["youtube"] and not d["attach"]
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
    httpd = ps.serve(ps.build_app(cfg, demo=True), "127.0.0.1", 0)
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
