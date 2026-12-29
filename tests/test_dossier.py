"""Le dossier d'une question (panel/dossier.py), ce que réunissent les agents de
ce PC (panel/collecteurs.py) et l'enquêteur (panel/enqueteur.py) : des sources
numérotées comme on les lit, ce qui est à vous qui reste ici, des lectures du
web comptées."""

import threading
import time

import pytest
from commun_ecole import NOW, Net, Web, course
from commun_rachelle import ctx
from commun_valeurs import book, everything, row

from panel import collecteurs, dossier, rachelle_sujets
from panel.demande import Job
from panel.enqueteur import WEB_CALLS_DAY, WEB_CALLS_QUESTION, Reads, Route, enquire
from panel.orchestre_textes import L
from panel.repartiteur import plan
from trendguard import catalogue, cours, cursus
from trendguard.enquete import Theme, inquire, piece
from trendguard.enquete_sources import AGENTS, Means
from trendguard.youtube import Unavailable

RSI = Theme("Relative strength index", "Relative strength index")
WIKI = piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI",
             "Le RSI est un indicateur de marché. Le RSI se calcule en divisant la moyenne des hausses par celle des baisses de la bourse.",
             "https://fr.wikipedia.org/wiki/RSI", own=True)
MINE = piece("document", "memoire", "mes-notes.txt", "Selon mes notes de bourse, le RSI se calcule sur sept séances quand le marché est nerveux.",
             private=True)
FORUM = piece("forum", "forums", "Is RSI useful?", "In practice I use the RSI only as a filter, because most traders lose money with every signal.",
              "https://exemple.org/1")


def job(question="Qu'est-ce que le RSI ?", lang="fr", history=(), view=None, **kw):
    """Une question, telle que la reçoivent les agents ; `view` : ce que montre
    le panneau."""
    view = view or ctx()
    local = rachelle_sujets.local_answer(question, view, lang)
    j = Job("essai", question, lang, lang, ctx=view, local=local, history=dossier.recent(list(history)),
            plan=plan(question, view, local), clock=lambda: NOW, **kw)
    j.route([(a, a) for a in ("faits", "cerveau", "cours", "memoire", "actualites", "pieces", *AGENTS, "enqueteur")])
    return j


def said(j, agent):
    return j.steps[agent]["state"], j.steps[agent]["detail"]


# ---------- Le dossier ----------

def test_sources_are_numbered_as_they_are_read():
    d = inquire(RSI, [dict(WIKI), dict(FORUM)])
    twice = inquire(RSI, [dict(FORUM)])
    shown = dossier.blocks([d])
    sources = dossier.number(shown, [dict(WIKI)])
    assert [p["n"] for p in sources] == [1, 2] and shown[0].extracts[0].source["n"] == 1      # une adresse trouvée deux fois : un seul numéro
    assert {e.source["n"] for b in shown for e in b.extracts} == {1, 2}
    # Numéroter la réponse ne touche pas l'enquête, qui avance encore.
    before = [e.source["n"] for p in twice.parts for e in p.extracts]
    dossier.number(dossier.blocks([d, twice]))
    assert [e.source["n"] for p in twice.parts for e in p.extracts] == before


def test_a_question_about_two_subjects_opens_with_its_answer():
    asked = RSI._replace(nature="question", question="Quelle est la différence entre le RSI et le MACD ?", others=(("MACD", "MACD"),))
    answer = piece("forum", "forums", "RSI or MACD", "The difference between the RSI and the MACD is simple, because the RSI measures the "
                                                     "strength of the market.", "u1")
    macd = Theme("MACD", "MACD", nature="apercu")
    page = piece("wikipedia", "encyclopedie", "MACD", "Le MACD est un indicateur de marché qui compare deux moyennes mobiles.", "u2", own=True)
    shown = dossier.blocks([inquire(asked, [answer, dict(FORUM, title="RSI vs MACD")]), inquire(RSI._replace(nature="apercu"), [dict(WIKI)]),
                            inquire(macd, [page])])
    assert [b.id for b in shown][:3] == ["reponse", "sujet:1", "sujet:2"] and shown[1].title == "Relative strength index"
    assert shown[0].ask == asked.question and "quoi" not in {b.id for b in shown}           # ses sujets le disent déjà


def test_a_sentence_of_the_answer_is_not_said_again_under_its_subject():
    """« Le RSI mesure… » répond à la question et définit le RSI : une fois."""
    asked = RSI._replace(nature="rapport", question="Quelle est la différence entre le RSI et le MACD ?", others=(("MACD", "MACD"),))
    both = ("Le RSI est un indicateur de marché borné entre 0 et 100, alors que le MACD est un indicateur de tendance qui n'a pas de "
            "limite.")
    pages = [piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI", both, "u1", own=True), dict(WIKI)]
    shown = dossier.blocks([inquire(asked, pages), inquire(RSI._replace(nature="apercu"), pages)])
    every = [e.text for b in shown for e in b.extracts]
    assert shown[0].id == "reponse" and shown[0].extracts[0].text == both and every.count(both) == 1
    assert shown[1].title == RSI.fr and [e.text.split(" en ")[0] for e in shown[1].extracts] == ["Le RSI se calcule"]


def test_what_an_ai_reads(monkeypatch):
    history = [{"role": "user", "text": "Parlons du RSI"}, {"role": "assistant", "text": "Votre capital est de 10 120 USDT."},
               {"role": "user", "text": "voici ma clé sk-ant-api03-abcdefghijklmnop"}]
    j = job(history=history)
    g = dossier.Gathered(facts="**RSI** : oscillateur de 0 à 100.", own=[dict(MINE)], dossiers=[inquire(RSI, [dict(WIKI), dict(MINE), dict(FORUM)])])
    shown = dossier.blocks(g.dossiers)
    dossier.number(shown, g.own)
    brief = dossier.cloud_brief(j, g, shown)
    assert brief.startswith("QUESTION : Qu'est-ce que le RSI ?") and "- Parlons du RSI" in brief and "oscillateur" in brief
    assert "[1] " in brief and "Wikipédia (fr) : RSI" in brief and "QUESTIONS RESTÉES SANS RÉPONSE" in brief
    # Ni vos documents, ni ce que Rachelle avait répondu, ni un secret collé.
    assert not [x for x in ("sept séances", "mes-notes", "10 120", "sk-ant") if x in brief]
    assert len(dossier.cloud_brief(j, g, shown, 900)) <= 900
    how = next(b for b in shown if b.id == "comment")
    part = dossier.part_brief(how, j.message, g.exact())
    assert "sept séances" in part and "LA PERSONNE DEMANDE : " + j.message in part and "**" not in part     # le modèle local, lui, reste sur ce PC
    assert g.private and not dossier.Gathered(known=[dict(WIKI)]).private


@pytest.mark.parametrize("written, kept", [
    ("Le RSI monte [1, 3].", "Le RSI monte [1] [3]."),                         # deux sources
    ("Le RSI monte [source 2].", "Le RSI monte [2]."),
    ("Le RSI monte [9].", "Le RSI monte."),                                     # une source qui n'existe pas
    ("Selon le dossier [FAITS], il monte [question].", "Selon le dossier, il monte."),      # personne d'autre ne le voit
    ("Voir [la page](https://exemple.org).", "Voir [la page](https://exemple.org)."),
])
def test_what_an_ai_cites(written, kept):
    assert dossier.cited(written, [1, 2, 3]) == kept


def test_the_sources_shown_are_the_ones_cited():
    sources = [dict(WIKI, n=1), dict(FORUM, n=2), dict(MINE, n=3)]
    text, kept = dossier.renumbered("Il compare [3]. Il se calcule [1]. Encore [3].", sources)
    assert text == "Il compare [1]. Il se calcule [2]. Encore [1]." and [(p["n"], p["title"]) for p in kept] == [
        (1, "mes-notes.txt"), (2, "Wikipédia (fr) : RSI")]
    assert sources[0]["n"] == 1                                              # les agents gardent leurs numéros


def test_the_conversation_given_as_context():
    got = dossier.recent([{"role": "user", "text": "a"}, "x", {"role": "user", "text": "mon mot de passe est Soleil2024!"},
                          {"role": "assistant", "text": "b  \n c"}, {"role": "user", "text": "d"}])
    assert got == [{"role": "assistant", "text": "b c"}, {"role": "user", "text": "d"}] and dossier.recent("x") == []


# ---------- Ce que le bot a déjà ----------

def test_the_facts_and_the_brain_of_the_bot():
    j, g = job("Que penses-tu de Solana ?"), dossier.Gathered()
    got = collecteurs.facts(j, g)
    assert got.state == "ok" and "SOL" in got.detail and "Solana" in g.facts and "USDT" in g.state
    assert not any(x in g.facts for x in ("Volontiers", "votre disposition"))         # sans ses formules de politesse
    assert collecteurs.brain(job("Bonjour"), dossier.Gathered()).state == "vide"


def test_the_card_of_a_value_opens_the_answer():
    """« Que penses-tu de l'or ? » : ses cours et sa tendance d'abord. À une
    question sur elle, sa fiche accompagne la réponse sans la remplacer."""
    view = dict(ctx(), valeurs=catalogue.view(book([row("or", close=4_295.0) if r["key"] == "or" else r for r in everything()]), None, []))
    j, g = job("Que penses-tu de l'or ?", view=view), dossier.Gathered()
    collecteurs.facts(j, g)
    assert g.card.startswith("**Or") and "4 295" in g.card and g.card.count("\n- ") > 1 and "4 295" not in g.facts
    assert "4 295" in g.exact()                                                       # les IA la lisent aussi
    j, g = job("Pourquoi l'or monte quand le dollar baisse ?", view=view), dossier.Gathered()
    collecteurs.facts(j, g)
    assert not g.card and "4 295" in g.facts


@pytest.mark.parametrize("question, unwanted", [
    ("Comment se protéger de l'inflation ?", "mot de passe"),                   # « protéger » : les conseils de sécurité du panneau
    ("C'est quoi le carry trade ?", "trades"),                                   # « trade » : les trades du bot
])
def test_facts_that_only_share_a_word_are_left_out(question, unwanted):
    j, g = job(question), dossier.Gathered()
    assert unwanted in str(j.local.get("answer")).lower()                           # Rachelle, seule, s'y trompait
    collecteurs.facts(j, g)
    collecteurs.brain(j, g)
    assert not g.facts and unwanted not in " ".join(p["text"] for p in g.brain).lower()


def test_your_documents_are_marked_as_yours(tmp_path):
    class Shelf:
        def nearest(self, query, k, also=""):
            return [{"id": "1", "kind": "document", "name": "mes-notes.txt", "text": MINE["text"], "score": 0.9},
                    {"id": "2", "kind": "web", "name": "Page lue", "text": WIKI["text"], "score": 0.8},
                    {"id": "3", "kind": "cours", "name": "Cours : Relative strength index", "text": WIKI["text"], "score": 1.0}]

        def get(self, eid):
            return {"url": "https://exemple.org/lu"} if eid == "2" else {}
    g = dossier.Gathered()
    got = collecteurs.passages(job(), g, Shelf())
    assert [p["title"] for p in g.own] == ["mes-notes.txt"] and g.own[0]["private"] and g.private
    assert [(p["title"], p["url"], p["private"]) for p in g.known] == [("Page lue", "https://exemple.org/lu", False)]      # son cours : repris entier, ailleurs
    assert got.state == "ok" and "1 à garder sur ce PC" in got.detail
    assert collecteurs.passages(job(), dossier.Gathered(), None) == ([], "saute", L["no_library"][0])


# ---------- L'enquêteur ----------

def test_a_page_is_read_once_and_reads_are_counted():
    """Même demandée par deux agents à la fois ; une lecture manquée n'est pas
    gardée ; au-delà de la part d'une question ou du jour, c'est dit."""
    urls, clock = [], [NOW]

    def fetch(url, timeout):
        urls.append(url)
        time.sleep(0.05)
        if "panne" in url:
            raise OSError("réseau coupé")
        return url.encode()
    reads = Reads(fetch, lambda: clock[0])
    read, got = reads.reader(), []
    threads = [threading.Thread(target=lambda: got.append(read("https://x/1"))) for _ in range(3)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert got == [b"https://x/1"] * 3 and urls == ["https://x/1"]
    for _ in range(2):
        with pytest.raises(OSError):
            read("https://x/panne")
    assert urls.count("https://x/panne") == 2
    for k in range(WEB_CALLS_QUESTION - 3):
        read(f"https://x/a{k}")
    with pytest.raises(Unavailable, match="plafond"):
        read("https://x/de-trop")
    reads.n = WEB_CALLS_DAY
    with pytest.raises(Unavailable):
        reads.reader()("https://x/2")
    clock[0] += 86400                                                             # le lendemain, tout recommence
    assert reads.reader()("https://x/2") == b"https://x/2" and reads.n == 1


def test_an_agent_is_done_when_every_enquiry_is():
    j = job()
    route = Route(j, [("encyclopedie", "forums"), ("encyclopedie",)])
    first, second = route.tell(0), route.tell(1)
    first("encyclopedie", "vide", ("rien", "nothing"))
    assert j.steps["encyclopedie"]["state"] == "en_cours"
    second("encyclopedie", "ok", ("1 article : RSI", "1 article: RSI"))
    assert said(j, "encyclopedie") == ("ok", "1 article : RSI")                    # ce qu'il a trouvé l'emporte
    first("encyclopedie", "ok", ("2 articles : RSI ; MACD", "2 articles: RSI; MACD"))
    assert said(j, "encyclopedie") == ("ok", "2 articles : RSI ; MACD")            # la même page n'est pas dite deux fois
    first("forums", "echec", ("Stack Exchange ne répond pas", "no answer"))
    assert said(j, "forums") == ("echec", "Stack Exchange ne répond pas")


def test_what_the_bot_learnt_answers_first(tmp_path):
    """Un cours récent répond tout de suite ; l'encyclopédie, déjà lue pour
    lui, n'est pas relue. Ancien, il l'est."""
    root, drafts = str(tmp_path), []
    learnt = course("Relative strength index", ["Le RSI est un indicateur de marché que suivent les investisseurs de la bourse."])
    cours.save(root, learnt)
    web = Web()
    j = job()
    found, read = enquire(j, Means(lambda url: web(url), Net()), [], root, True, drafts.append)
    assert "indicateur de marché" in drafts[0][0].parts[0].extracts[0].text and said(j, "cours")[1] == "cours repris : Relative strength index"
    assert said(j, "encyclopedie") == ("saute", L["learnt"][0]) and not [u for u in web.urls if "wikipedia" in u]
    assert found[0].answered() and not [p for p in read if p["agent"] == "encyclopedie"]
    for old in (dict(learnt, at=NOW - 200 * 86400), dict(learnt, v=cursus.VERSION - 1)):      # ancien, ou écrit avec la règle d'avant
        web.urls.clear()
        cours.save(root, old)
        enquire(job(), Means(lambda url: web(url), Net()), [], root, True, drafts.append)
        assert [u for u in web.urls if "wikipedia" in u]
    # Sans web, ce que le bot sait reste sa réponse, et chaque agent dit pourquoi il n'a rien lu.
    j = job()
    found, read = enquire(j, Means(lambda url: web(url), Net()), [], root, False, drafts.append)
    assert found[0].answered() and read == [] and said(j, "forums") == ("saute", L["web_off"][0])


def test_two_subjects_are_looked_up_together(tmp_path):
    """La question par tous les agents ; ses sujets, dans l'encyclopédie."""
    web, net = Web(), Net()
    j = job("Quelle est la différence entre le RSI et le MACD ?")
    found, read = enquire(j, Means(lambda url: web(url), net, who="rachelle"), [], str(tmp_path), True, lambda d: None)
    assert [d.theme.nature for d in found] == ["rapport", "apercu", "apercu"] and found[2].theme.fr == "MACD"
    assert {t for _sid, t, _who in net.asked if "MACD" in t} and all(who == "rachelle" for _s, _t, who in net.asked)
    assert said(j, "encyclopedie")[1].count("MACD") == 1 and {cursus.key(p["title"].split(" : ")[1]) for p in read if p["kind"] == "wikipedia"} == {
        "relative strength index", "macd"}
