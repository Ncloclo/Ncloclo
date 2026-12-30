"""Les agents du bot, d'un bout à l'autre (panel/orchestre.py) : ils cherchent
et écrivent en même temps, la réponse se lit pendant qu'ils travaillent, ce qui
est à vous reste sur ce PC, une panne se dit, et le bot apprend. Sources et IA
sont simulées, sans réseau."""

import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import commun_ecole
import pytest
from commun_ecole import Net, Web, find, pupil
from commun_rachelle import BOTH, KEY, LOCAL, MODELS, AIs, approved, ask, ctx, demo_server, steps  # noqa: F401

from panel import interface, rachelle_sujets
from panel import orchestre as orc
from panel.assistant import Assistant
from panel.bureau import Desk
from panel.consultation import AIHelper, why_not
from panel.demande import FINAL
from panel.orchestre_textes import L
from panel.redacteur import EXPERT_SYSTEM, WHOLE
from panel.repartiteur import plan
from trendguard import cours, cursus, garde_fou, modele_local, modeles, youtube
from trendguard.enquete_sources import AGENTS as SEEKERS

RSI = "Relative strength index"
PART = "Le RSI compare la moyenne des hausses à celle des baisses [1]. Plus les hausses dominent, plus il monte."
SHORT = ("Le RSI est un repère de marché que suivent les investisseurs [1]. Il se calcule avec les cours de clôture des quatorze "
         "dernières séances [1].")
LONG = "**Le RSI**\n" + "\n".join(
    f"Le RSI est un repère de marché que suivent les investisseurs [1]. Il sert à patienter, exemple numéro {n} compris." for n in range(1, 16))
FORUM = find("Using the relative strength index", "In my experience the relative strength index helps traders wait for a market trend "
                                                  "before they buy a stock.")
SOCIAL = find("RSI", "I use the relative strength index every day, in practice most traders look at it in the stock market.",
              "https://m.example/1", "ana")
DIFFERENCE = find("RSI or MACD?", "The difference between the relative strength index and the MACD is simple, because the first one measures the "
                                  "strength of price moves on the market while the second one compares two averages.")
UNLIKE = find("MACD versus RSI", "Unlike the relative strength index, which stays between two bounds, the MACD has no limit because it shows how fast "
                                 "two moving averages of the market drift apart.", "https://web.example/2")
USED = (find("Which one do you use?", "In my experience the relative strength index helps to wait while the MACD helps to follow a trend of the market.",
             "https://exemple.org/4"),
        find("RSI and MACD", "I use the relative strength index and the MACD together, in practice most traders do so on the stock market.",
             "https://m.example/2", "bob"))
HEADLINE = find(f"Le {RSI} du CAC 40 repasse sous 30 en bourse", "", "https://presse.example/1", "Les Echos", "2026-12-20")
# Une adresse d'actualité comme elles sont presque toutes : elle a l'air d'une clé.
NEWS = "https://news.google.com/rss/articles/CBMi" + "aB3xY" * 12 + "?oc=5"


def bot(tmp_path, ai=None, env=None, web=None, net=None, **kw):
    """Les agents d'un bot qui va à l'École, ses IA approuvées : (eux, lui)."""
    lr, _clock = pupil(tmp_path)
    env = dict(BOTH) if env is None else env
    helper = AIHelper(env, post=ai, ledger_path=approved(tmp_path, *MODELS)) if ai is not None else None
    return orc.Orchestra(helper, lr.lib, lr, env=env, fetch=web or Web(), web=net or Net(), sync=True, **kw), lr


# ---------- Tous en même temps ----------

class Together:
    """Des agents qui s'attendent les uns les autres : si l'un d'eux ne
    cherchait qu'après un autre, la barrière casserait."""

    def __init__(self, n):
        self.gate, self.met, self.lock = threading.Barrier(n), set(), threading.Lock()

    def __call__(self, who):
        with self.lock:
            first = who not in self.met
            self.met.add(who)
        if first:
            self.gate.wait(10)


def test_everyone_is_asked_at_the_same_time(tmp_path):
    """Sept familles de sources à la fois, puis les deux IA à la fois."""
    sources, writers = Together(len(SEEKERS)), Together(2)
    who = {"stackexchange": "forums", "mastodon": "reseaux", "ollama": "web", "google": "google"}

    class Meeting(Net):
        def search(self, sid, terms, asker=""):
            if sid in who:
                sources(who[sid])
            return super().search(sid, terms, asker)

    class Tube:
        def key(self):
            return "cle-d-essai"

        def search(self, words, who, lang, n):
            sources("videos")
            return []

    class Library(Web):
        def __call__(self, url, timeout=0):
            sources("recherche" if "arxiv" in url else "encyclopedie")
            return super().__call__(url, timeout)
    ai = AIs(local=lambda read: writers("local") or PART, ligne=lambda read: writers("ligne") or SHORT)
    net = Meeting(stackexchange=[FORUM], mastodon=[SOCIAL], google=[HEADLINE])
    orch, _lr = bot(tmp_path, ai, web=Library(), net=net, videos=Tube())
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    st = steps(snap)
    assert sources.met == set(SEEKERS) and writers.met == {"local", "ligne"}
    assert snap["state"] == "fini" and all(s["state"] in FINAL for s in snap["steps"])
    assert not [s for s in snap["steps"] if s["state"] == "echec"]
    assert [st[a]["state"] for a in ("encyclopedie", "recherche", "forums", "reseaux", "google", "ia:mistral", "ia_locale")] == ["ok"] * 7
    assert st["web"]["state"] == st["videos"]["state"] == "vide"                    # lus, et rien sur ce sujet
    assert all(x[2] == "rachelle" for x in net.asked)                                 # une question passe avant les études


# ---------- La réponse ----------

def test_the_answer_is_structured_and_its_sources_are_numbered_as_it_is_read(tmp_path):
    orch, _lr = bot(tmp_path, AIs(local=PART), dict(LOCAL), net=Net(stackexchange=[FORUM], google=[HEADLINE]))
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    a = snap["answer"]
    titles = re.findall(r"^\*\*([^*]+)\*\*$", a, re.M)
    assert titles[:3] == ["Ce que c'est", "Comment ça marche", "À quoi ça sert, avec des exemples"] or titles[0] == "L'essentiel"
    after = [L[k][0] for k in ("facts", "next", "sources", "ais", "limits")]
    assert [t for t in titles if t in after] == after                                 # dans cet ordre
    body = a.partition(f"**{L['sources'][0]}**")[0]
    order = list(dict.fromkeys(int(n) for n in re.findall(r"\[(\d+)\]", body)))
    assert order == list(range(1, len(order) + 1)) == [s["n"] for s in snap["sources"]]
    assert all(f"[lire]({s['url']})" in a for s in snap["sources"]) and not any(s["private"] for s in snap["sources"])
    # Chaque question proposée ensuite ouvre une enquête sur ce sujet.
    assert len(snap["next"]) == 4 and RSI not in " ".join(snap["next"])
    for then in snap["next"]:
        name = then.removeprefix("Explique-moi : ")
        assert [t.fr for t in plan(then, ctx(), {}).topics] == [name], then


def test_the_answer_is_read_while_the_agents_still_work(tmp_path):
    """Les sources s'affichent dès qu'elles sont lues, puis chaque partie dès
    qu'elle est écrite ; à la fin, il ne reste que la réponse."""
    drafts = []

    def write(read):
        drafts.append(next(iter(orch.jobs.values())).snapshot())
        return PART
    orch, _lr = bot(tmp_path, AIs(local=write), dict(LOCAL))
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    first, second = drafts[0], drafts[1]
    assert first["state"] == "en_cours" and first["draft"].startswith("**L'essentiel**\n« ") and first["draft"].endswith(L["draft"][0])
    assert "Plus les hausses dominent" not in first["draft"] and "Plus les hausses dominent" in second["draft"]
    assert re.match(r"écrit la partie 1 sur \d : Ce que c'est", steps(first)["ia_locale"]["detail"])
    assert snap["draft"] == "" and "Plus les hausses dominent" in snap["answer"] and L["draft"][0] not in snap["answer"]


def test_without_an_ai_the_answer_quotes_its_sources_and_opens_on_what_defines(tmp_path):
    orch, _lr = bot(tmp_path, env={})
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    a = snap["answer"]
    assert a.startswith(f"**L'essentiel**\n« {RSI} est un repère de marché que suivent les investisseurs depuis des années. » [1]\n")
    assert a.count("est un repère de marché") == 1                                    # rien n'est dit deux fois
    assert "« The formula behind" in a and "(en anglais) [" in a                       # sa langue est dite
    assert steps(snap)["ia_locale"]["detail"] == L["no_ai"][0] and snap["grade"] in ("élevée", "moyenne")
    # Une question sur le bot : ses faits répondent, rien n'est cherché.
    snap = ask(orch, "Pourquoi le bot n'achète pas ?", deep=True)
    assert L["a_facts"][0] in snap["why"] and L["facts"][0] in snap["answer"] and not snap["sources"]
    assert {steps(snap)[a]["detail"] for a in SEEKERS} == {L["no_terms"][0]}


def test_a_long_online_answer_replaces_the_parts_and_a_short_one_opens_them(tmp_path):
    """Une réponse de trois lignes effaçait tout ce que l'enquête avait trouvé
    (29/12/2026)."""
    assert len(LONG) > WHOLE > len(SHORT)
    said = {}
    for name, text in (("court", SHORT), ("long", LONG)):
        ai = AIs(local=PART, ligne=text)
        orch, _lr = bot(tmp_path / name, ai) if (tmp_path / name).mkdir() is None else (None, None)
        said[name] = ask(orch, "Qu'est-ce que le RSI ?")["answer"]
    assert said["court"].startswith(f"**L'essentiel**\n{SHORT}\n\n**Ce que c'est**\n") and "**Comment ça marche**" in said["court"]
    assert "exemple numéro 15" in said["long"] and "**Comment ça marche**" not in said["long"]
    assert said["long"].startswith("**L'essentiel**\nLe RSI est un repère de marché") and said["long"].count("exemple numéro 1 ") == 1


def test_the_gist_of_an_answer_is_said_once(tmp_path):
    lead = "Le RSI mesure la vitesse des variations de prix. Il va de 0 à 100."
    said = lead + " " + "Il compare les hausses et les baisses récentes. " * 40
    orch, _lr = bot(tmp_path, AIs(local=PART, ligne=said))
    a = ask(orch, "Qu'est-ce que le RSI ?")["answer"]
    assert a.startswith(f"**L'essentiel**\n{lead}\n\n**En détail**\nIl compare") and a.count(lead) == 1


# ---------- Ce qui est à vous, les secrets ----------

def test_your_documents_stay_on_this_pc_and_are_not_learnt(tmp_path):
    ai = AIs(local="D'après votre cours, un RSI au-dessus de 70 signale un surachat [1]. Il se lit avec la tendance.", ligne=SHORT)
    orch, lr = bot(tmp_path, ai)
    lr.lib.add_text("Mon cours", "Mon cours : le RSI est un indicateur de marché ; au-dessus de 70, on parle de surachat en bourse, "
                                 "sous 30 de survente. Mon loyer est de 412 euros.")
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    st = steps(snap)
    assert st["memoire"]["state"] == "ok" and st["ia:mistral"]["state"] == st["apprentissage"]["state"] == "saute"
    assert not ai.read("ligne") and ai.read("local")                                   # aucune IA en ligne n'a rien reçu
    assert L["kept_local"][0] in snap["answer"] and "Mon cours" in snap["answer"]
    assert cours.load(lr.lib.root, cursus.key(RSI)) is None


def test_a_secret_and_yesterdays_answers_never_leave(tmp_path):
    """Un secret collé n'est transmis à personne ; une réponse déjà donnée, qui
    peut venir d'un document privé, ne part pas avec la question suivante."""
    ai = AIs(local=PART, ligne=SHORT)
    orch, _lr = bot(tmp_path, ai)
    ask(orch, "Qu'est-ce que le RSI ?", history=[
        {"role": "user", "text": "mon mot de passe est Soleil2024!"}, {"role": "assistant", "text": garde_fou.MASKED},
        {"role": "user", "text": "Que dit mon contrat ?"},
        {"role": "assistant", "text": "D'après votre document, le loyer secret est de 412 euros."}])
    every = [read for _who, read, _payload in ai.asked]
    assert ai.read("ligne") and not any("Soleil2024" in r or "412" in r for r in every)
    assert all("Que dit mon contrat ?" in r for r in ai.read("ligne"))                  # vos questions gardent le fil


def test_a_news_item_keeps_its_link_and_does_not_send_online_ais_away(tmp_path):
    """Prise pour une clé, l'adresse d'une actualité était masquée (« ••• »,
    lien mort), et le dossier qui la contenait n'allait à aucune IA en ligne
    (23/12/2026). Une IA cite un numéro : l'adresse n'est plus dans le dossier."""
    said = ("Le bitcoin recule avec les retraits des fonds cotés américains [source 1] [FAITS]. Les acheteurs restent "
            "prudents sur ce marché [77]. Le bot reste à l'écart tant que la tendance est baissière [dossier].")
    ai = AIs(local=said, ligne=said)
    orch, _lr = bot(tmp_path, ai, dict(BOTH, TG_RACHELLE_WEB="false"))
    snap = ask(orch, "Pourquoi le bitcoin baisse ?", news=[{
        "title": "Le bitcoin baisse en bourse après les retraits des fonds cotés américains", "source": "Le Journal",
        "published": "2026-12-23T08:00:00+00:00", "assets": ["btc"],
        "summary": "Le bitcoin baisse : les fonds cotés américains perdent deux milliards.", "url": NEWS}])
    assert ai.read("ligne") and not any("news.google" in read for _w, read, _p in ai.asked)
    a = snap["answer"]
    assert f"[lire]({NEWS})" in a and "•••" not in a and NEWS in [s["url"] for s in snap["sources"]]
    assert re.search(r"américains \[\d+\]\. Les acheteurs", a)       # les raisons connues d'une baisse sont citées avant
    assert not any(x in a for x in ("[FAITS]", "[dossier]", "[77]", "[source"))
    assert {steps(snap)[x]["detail"] for x in SEEKERS} == {L["web_off"][0]}


# ---------- Pannes ----------

def test_an_online_ai_that_fails_or_invents_is_said_and_the_answer_stands(tmp_path):
    env = dict(BOTH, GEMINI_API_KEY=KEY)
    del env["TG_LLM_LOCAL_URL"]
    liar = "Votre gain atteint 4 321 USDT depuis le début du mois, un très bon résultat."
    orch, _lr = bot(tmp_path, AIs(ligne=liar), env)
    snap = ask(orch, "Combien ai-je gagné ?", deep=True)
    st = steps(snap)
    assert st["ia:gemini"]["state"] == "saute"                                         # jamais évaluée au banc
    assert "4 321" not in snap["answer"] and "Mistral : écartée (trop d'affirmations" in snap["answer"]
    assert "10 120" in snap["answer"]                                                  # les faits du bot restent
    (tmp_path / "b").mkdir()
    orch, _lr = bot(tmp_path / "b", AIs(ligne=OSError("réseau coupé")), env)
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    assert steps(snap)["ia:mistral"]["state"] == "echec" and snap["state"] == "fini"
    assert L["no_answer"][0] in snap["answer"] and snap["sources"] and L["facts"][0] in snap["answer"]


def test_ollama_closed_is_said_in_the_route(tmp_path):
    down = urllib.error.URLError(ConnectionRefusedError(10061, "refusée"))
    orch, _lr = bot(tmp_path, AIs(local=down), dict(LOCAL, TG_RACHELLE_WEB="false"))
    for _ in range(modeles.BREAKER_FAILS + 1):                                         # jamais « disjoncteur ouvert »
        step = steps(ask(orch, "Qu'est-ce que le RSI ?"))["ia_locale"]
        assert (step["state"], step["detail"]) == ("echec", modeles.LOCAL_DOWN)


def test_a_web_that_does_not_answer_is_not_an_empty_one(tmp_path):
    def cut(url, timeout=0):
        raise OSError("réseau coupé")
    orch, lr = bot(tmp_path, env={}, web=cut)
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    st = steps(snap)
    assert st["encyclopedie"]["state"] == st["recherche"]["state"] == "echec" and "sans réponse" in st["encyclopedie"]["detail"]
    assert st["enqueteur"]["state"] == "vide" and snap["state"] == "fini" and L["facts"][0] in snap["answer"]
    assert snap["grade"] == "faible" and "RSI" in snap["answer"]                  # aucune source ne l'appuie
    # Ce que le bot avait étudié répond quand même.
    good, _ = bot(tmp_path, env={})
    ask(good, "Qu'est-ce que le RSI ?")
    good.reads.fetch = cut
    snap = ask(good, "Qu'est-ce que le RSI ?")
    assert steps(snap)["cours"]["detail"] == f"cours repris : {RSI}" and "se calcule en divisant" in snap["answer"]


def test_a_crash_keeps_the_immediate_answer(tmp_path, monkeypatch):
    orch, _lr = bot(tmp_path, env={})
    monkeypatch.setattr(orc, "lay_out", lambda job, g: 1 / 0)
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    assert snap["state"] == "echec" and "oscillateur" in snap["answer"] and "reste valable" in snap["answer"]
    assert all(s["state"] in FINAL for s in snap["steps"])


def test_the_local_ai_serves_one_question_at_a_time(tmp_path):
    """Deux questions à la suite : la seconde attend son tour (l'itinéraire le
    dit) et reçoit sa réponse. Elle la perdait : son délai s'usait dans la file
    d'Ollama, et cette attente passait pour une panne du modèle (23/12/2026)."""
    alone, waited, jobs = [], [], []

    def write(read):
        alone.append(modele_local._MODEL.locked())
        end = time.time() + 10
        while len(alone) == 1 and time.time() < end:                                   # la première dure, l'autre attend
            if len(jobs) == 2 and any(steps(orch.get(j))["ia_locale"]["detail"] == L["local_turn"][0] for j in jobs):
                waited.append(modele_local._TALKS[0])
                break
            time.sleep(0.01)
        return PART
    path, env = approved(tmp_path, *MODELS), dict(LOCAL, TG_RACHELLE_WEB="false")
    ai = AIHelper(env, post=AIs(local=write), ledger_path=path)
    orch = orc.Orchestra(ai, env=env)
    for q in ("Qu'est-ce que le RSI ?", "Qu'est-ce que le MACD ?"):
        jobs.append(orch.start(q, [], ctx(), rachelle_sujets.local_answer(q, ctx()))["id"])
    end = time.time() + 20
    while any(orch.get(j)["state"] == "en_cours" for j in jobs) and time.time() < end:
        time.sleep(0.02)
    assert [steps(orch.get(j))["ia_locale"]["state"] for j in jobs] == ["ok", "ok"]
    assert alone == [True, True] and waited == [2]
    prompt, asked = ("rachelle", EXPERT_SYSTEM), [{"role": "user", "content": "Bonjour"}]
    both = AIHelper(dict(BOTH), post=AIs(ligne=SHORT), ledger_path=path)
    with modele_local.conversation():                                                  # son tour ne vient pas : c'est dit…
        ex = both.consult(["local"], prompt, EXPERT_SYSTEM, asked, patience=0)
        assert why_not(ex) == ("saute", "le modèle local répond à d'autres questions")
        assert both.consult(["mistral"], prompt, EXPERT_SYSTEM, asked, patience=0).ok     # une IA en ligne n'attend pas
    led = modeles.Ledger(path)
    assert led.conn.execute("SELECT count(*), sum(ok) FROM llm_executions WHERE provider='local'").fetchone() == (2, 2)
    led.close()                                                                        # … et ce n'est pas une panne


# ---------- Ce que le bot en retient ----------

def test_a_question_makes_the_course_of_its_subject_and_the_next_one_starts_from_it(tmp_path):
    orch, lr = bot(tmp_path, env={})
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    course = cours.load(lr.lib.root, cursus.key(RSI))
    assert course and steps(snap)["apprentissage"]["detail"].startswith(f"le bot en a fait un cours : « {RSI} »")
    assert steps(snap)["cours"]["detail"] == L["course_none"][0]
    read = len(orch.reads.fetch.urls)
    snap = ask(orch, "Qu'est-ce que le RSI ?")
    st = steps(snap)
    assert st["cours"]["state"] == "ok" and (st["encyclopedie"]["state"], st["encyclopedie"]["detail"]) == ("saute", L["learnt"][0])
    assert not [u for u in orch.reads.fetch.urls[read:] if "wikipedia" in u] and "se calcule en divisant" in snap["answer"]
    assert st["apprentissage"]["detail"] == L["learn_known"][0]
    # Une question précise ne fait pas un cours : son sujet passe devant, au programme.
    snap = ask(orch, "Pourquoi le MACD donne-t-il de faux signaux ?")
    assert steps(snap)["apprentissage"]["detail"] == L["learn_next"][0] and lr.state()["cursus"]["asked"] == ["macd"]


def test_a_notion_the_bot_did_not_know_enters_its_programme(tmp_path):
    orch, lr = bot(tmp_path, env={})
    snap = ask(orch, "C'est quoi un livret A ?")
    extra = lr.state()["cursus"]["extra"]
    assert [x["fr"] for x in extra] == ["Livret A"] and "« Livret A »" in steps(snap)["apprentissage"]["detail"]


def test_only_a_solid_answer_to_a_general_question_is_kept(tmp_path, monkeypatch):
    """Jamais l'état du bot, jamais ce qui parle d'une valeur : vrai
    aujourd'hui, faux demain."""
    orch, lr = bot(tmp_path, AIs(local=PART, ligne=SHORT), net=Net(stackexchange=[FORUM]))

    def kept():
        return [e for e in lr.lib.entries() if e["kind"] == "avis_ia"]
    snap = ask(orch, "Quelle est la différence entre le RSI et le MACD ?")
    assert snap["grade"] == "moyenne" and not kept() and L["a_undirect"][0] in snap["answer"]      # aucune source ne répond à la question même
    monkeypatch.setattr(commun_ecole, "FR", commun_ecole.FR + (
        "Le relative strength index reste borné entre 0 et 100, alors que le MACD n'a aucune limite sur le marché.\n"))
    orch.web = Net(stackexchange=[DIFFERENCE, USED[0]], ollama=[UNLIKE], mastodon=[USED[1]])
    snap = ask(orch, "Quelle est la différence entre le RSI et le MACD ?")
    assert snap["grade"] == "élevée" and steps(snap)["apprentissage"]["detail"] == L["learn_answer"][0]
    assert L["a_undirect"][0] not in snap["answer"]
    entry = kept()[0]
    text = lr.lib.text_of(entry["id"])
    assert "Réponse vérifiée de Rachelle" in text and "Sources : [1] RSI or MACD? (https://exemple.org/1)" in text
    assert entry["by"] == ["local", "mistral"] and {"forum", "wikipedia"} <= set(entry["kinds"])      # l'entraînement trie d'après cela
    ask(orch, "Quelle est la différence entre le Bitcoin et l'Ethereum ?")
    ask(orch, "Pourquoi le bot attend ?", deep=True)
    assert len(kept()) == 1


def test_the_local_model_hears_the_answer_too(tmp_path):
    """La réponse part au même moment vers la personne, le bot et la
    conversation du modèle local."""
    orch, _lr = bot(tmp_path, env={})
    heard = []
    snap = ask(orch, "Qu'est-ce que le RSI ?", done=heard.append)
    assert heard == [snap["answer"]] and steps(snap)["apprentissage"]["detail"].endswith(L["learn_talk"][0])


def test_the_bot_passes_its_own_analyses(tmp_path):
    ai = AIs(local=PART, ligne=SHORT)
    orch, _lr = bot(tmp_path, ai)
    snap = ask(orch, "Pourquoi le bot a vendu ADA ?", deep=True)
    brain = steps(snap)["cerveau"]
    assert brain["state"] == "ok" and re.match(r"\d+ analyses? du bot transmises? : ", brain["detail"])
    sell = rachelle_sujets.topic_text("sell", dict(ctx(), message="Pourquoi le bot a vendu ADA ?"), "fr").replace("**", "")
    assert sell[:80] in ai.read("ligne")[0] and "FAITS DU BOT" in ai.read("ligne")[0]


# ---------- Ce qu'il sait faire, ses limites ----------

def test_demo_agents_are_simulated_without_ai_nor_web():
    orch = orc.Orchestra(demo=True, sync=True, sleep=lambda s: None)
    for lang, question, sign in (("fr", "Qu'est-ce que le RSI ?", "Démonstration"), ("en", "What is the RSI?", "Demo")):
        snap = ask(orch, question, lang)
        st = steps(snap)
        assert snap["state"] == "fini" and snap["grade"] == L["g_demo"][lang == "en"]
        assert st["web"]["state"] == "ok" and st["ia_locale"]["state"] == "saute" and sign in snap["answer"]
        assert len(snap["sources"]) == 3 and not any(s["url"] for s in snap["sources"])         # aucune adresse inventée
    assert orch.describe()["demo"] is True


def test_rachelle_says_what_the_bot_can_consult(tmp_path):
    env = dict(BOTH, YOUTUBE_API_KEY="y" * 39)
    d = orc.Orchestra(AIHelper(env), env=env).describe([{"provider": "mistral", "p50_ms": 1200}, {"provider": "local", "down": True}])
    assert d["local"]["model"] == "qwen-essai" and d["cloud"][0]["label"] == "Mistral"
    assert "1,2 s" in d["cloud"][0]["state"] and d["web"] and d["youtube"] and not d["attach"]
    assert modeles.DOWN_LAST in d["local"]["state"] and d["quick"] is None
    two = dict(env, TG_LLM_LOCAL_RAPIDE="vif")
    d = orc.Orchestra(AIHelper(two), env=two).describe([{"provider": "local_rapide", "p50_ms": 9000}])
    assert d["quick"]["model"] == "vif" and "9,0 s" in d["quick"]["state"] and [c["label"] for c in d["cloud"]] == ["Mistral"]
    for speak, words in (("fr", "deux IA de ce PC"), ("en", "two AIs of this PC")):
        text = rachelle_sujets.topic_text("rachelle", {"rachelle": d}, speak)
        assert words in text and "vif, " in text and "qwen-essai, " in text
    off = dict(env, PANEL_ASSISTANT_IA="false", TG_RACHELLE_WEB="false")
    d = orc.Orchestra(AIHelper(off), env=off).describe([])
    assert not d["ai_enabled"] and not d["web"] and d["local"] is None and d["cloud"] == []
    snap = ask(orc.Orchestra(AIHelper(off), env=off, sync=True), "Qu'est-ce que le RSI ?")
    assert steps(snap)["ia_locale"]["detail"] == L["ai_off"][0] and L["facts"][0] in snap["answer"]


def test_jobs_are_bounded_and_forgotten():
    clock = [1000.0]
    orch = orc.Orchestra(demo=True, sync=True, sleep=lambda s: None, clock=lambda: clock[0])
    first = ask(orch, "Qu'est-ce que le RSI ?")["id"]
    clock[0] += orc.JOB_TTL + 1
    ask(orch, "Qu'est-ce que le MACD ?")
    assert orch.get(first) is None and len(orch.jobs) == 1                             # oubliée 30 minutes après la fin
    with pytest.raises(ValueError, match="expirée"):
        Assistant(Desk(orchestra=orch)).job(first)
    for job in list(orch.jobs.values()) * orc.QUEUE_MAX:                               # trop de questions en cours : on n'en ajoute pas
        orch.jobs[str(len(orch.jobs))] = type(job)(str(len(orch.jobs)), "?")
    assert ask(orch, "Qu'est-ce que le RSI ?") is None


def test_a_long_answer_is_found_again_until_the_conversation_is_cleared():
    """La page se recharge, ou le téléphone prend la suite : les dernières
    questions reviennent dans l'ordre, avec ce que Rachelle en disait d'abord."""
    clock = [1000.0]
    orch = orc.Orchestra(demo=True, sync=True, sleep=lambda s: None, clock=lambda: clock[0])
    for question in ("Qu'est-ce que le RSI ?", "C'est quoi un livret A ?", "Qu'est-ce que le MACD ?", "Qu'est-ce que la volatilité ?"):
        clock[0] += 60
        ask(orch, question)
    again = orch.recent()
    assert [j["message"] for j in again] == ["C'est quoi un livret A ?", "Qu'est-ce que le MACD ?", "Qu'est-ce que la volatilité ?"]
    assert again[0]["first"] == L["asking"][0] and "MACD" in again[1]["first"] and again[0]["at"] < again[1]["at"]
    assert all(j["state"] == "fini" and orch.get(j["id"])["answer"] for j in again)
    running = orch.jobs[again[2]["id"]]
    running.state, running.finished = "en_cours", None
    orch.forget()
    assert orch.recent() == [] and list(orch.jobs) == [running.id]                     # celle qui est en cours s'oublie à sa fin
    running.finished = clock[0]
    assert orch.recent() == [] and orch.jobs == {}
    clock[0] += 60
    ask(orch, "Qu'est-ce que le RSI ?")
    clock[0] += orc.JOB_TTL + 1
    assert orch.recent() == []


def test_a_video_is_cited_at_the_moment_that_answers(tmp_path):
    """Le lien mène au moment écrit par l'auteur ; la part du jour faite, le
    reste des recherches est gardé au propriétaire."""
    asked = []

    def get(url, _timeout, _headers):
        if "/search?" in url:
            asked.append(dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))["q"])
            return json.dumps({"items": [{"id": {"videoId": "dQw4w9WgXcQ"}}]}).encode()
        return json.dumps({"items": [{"id": "dQw4w9WgXcQ", "snippet": {
            "title": "Le stop suiveur en bourse", "channelTitle": "Cours",
            "description": "En pratique, mon expérience est que le stop suiveur protège les gains du marché quand la tendance se "
                           "retourne.\n0:00 Début\n2:10 Le stop suiveur\n5:00 Fin"}}]}).encode()
    videos = youtube.Client("", {youtube.KEY: "cle-d-essai"}, get)
    orch, _lr = bot(tmp_path, env={}, web=Web(empty=True), videos=videos)
    snap = ask(orch, "C'est quoi un stop suiveur ?", deep=True)
    assert steps(snap)["videos"]["state"] == "ok" and videos.left("rachelle") == 29
    assert snap["sources"][0]["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=130s" and "(Cours, 2:10)" in snap["answer"]
    ask(orch, "C'est quoi un market maker ?", deep=True)
    assert asked[1:] == ["Teneur de marché"]                 # le nom de la notion, jamais le titre de Wikipédia
    videos._memory["quota"]["rachelle"] = youtube.SHARES["rachelle"]
    snap = ask(orch, "C'est quoi un ETF ?", deep=True)
    assert steps(snap)["videos"]["state"] == "saute" and videos.left() == 70


def test_your_attachments_are_read_on_this_pc(tmp_path):
    ai = AIs(local="Votre fichier dit que la tontine se réunit le premier samedi du mois [1].", ligne=SHORT)
    orch, lr = bot(tmp_path, ai)
    e = lr.lib.add_text("Carnet", "La tontine du quartier se réunit le premier samedi du mois. Chacun apporte sa part avant midi.")
    snap = ask(orch, "Que contient ce fichier ?", files=[e["id"], "0123456789ab"])
    st = steps(snap)
    assert st["pieces"]["state"] == "ok" and L["att_missing"][0] in st["pieces"]["detail"]
    assert "premier samedi du mois [1]" in snap["answer"] and snap["sources"][0]["private"] and not ai.read("ligne")
    assert steps(ask(orch, "Et celui-ci ?", files=["0123456789ab"]))["pieces"]["state"] == "echec"


# ---------- Route du panneau ----------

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


def test_the_panel_follows_a_deep_answer(demo_server):  # noqa: F811
    info = _get(demo_server + "/api/assistant?lang=fr")[1]
    assert info["orchestra"] is True and info["attach"] is False                       # la démo ne lit aucun fichier
    r = _send(demo_server + "/api/assistant", {"message": "Qu'est-ce que le RSI ?", "lang": "fr"})
    assert r["source"] == "local" and "RSI" in r["answer"] and r["job"]["id"]
    drafts = []
    for _ in range(200):
        code, snap = _get(demo_server + "/api/assistant/job?id=" + r["job"]["id"])
        drafts.append(snap["draft"])
        if snap["state"] != "en_cours":
            break
        time.sleep(0.05)
    assert code == 200 and snap["state"] == "fini" and snap["grade"] == "démonstration" and snap["next"]
    assert any(d.startswith("**L'essentiel**") for d in drafts) and drafts[-1] == ""
    code, err = _get(demo_server + "/api/assistant/job?id=inconnu")
    assert code == 400 and "inconnue" in err["error"]
    assert "job" not in _send(demo_server + "/api/assistant", {"message": "Comment va le bot ?", "lang": "fr"})
    assert interface.command_class("GET", "/api/assistant/job") == "READ"
