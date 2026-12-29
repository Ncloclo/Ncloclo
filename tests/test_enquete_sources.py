"""Les agents d'une enquête (trendguard/enquete_sources.py) : chacun lit sa
famille de sources, tous en même temps ; ce qui ne répond pas est dit, jamais
pris pour « rien trouvé »."""

import json
import threading
import time
import urllib.parse

import pytest
from commun_ecole import Net, find
from test_wikipedia import Site, page

from trendguard import enquete_sources as sources
from trendguard.enquete import Theme
from trendguard.enquete_sources import Means, gather, investigate
from trendguard.youtube import Unavailable

STOP = Theme("Stop suiveur", "Trailing stop", pages=("~Ordre de bourse", "~Order (exchange)"))
FR = ("Un ordre de bourse est une instruction donnée à un intermédiaire financier par un investisseur.\n== Types ==\n"
      "Le stop suiveur se calcule à partir du plus haut atteint : il monte avec le cours et ne redescend jamais.\n"
      "Un ordre limité fixe le prix maximal que l'acheteur accepte de payer pour une action donnée.\n")
EN = ("An order is an instruction to buy or sell on a trading venue such as a stock market.\n== Trailing stop ==\n"
      "A trailing stop is calculated from the highest price reached and follows the market when it rises.\n")


def wiki(url, pages=None):
    """Wikipédia : les pages connues, par titre."""
    known = pages if pages is not None else {"Ordre de bourse": FR, "Order (exchange)": EN}
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
    if "arxiv" in url:
        return b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>'
    if q.get("list") == "search":
        return json.dumps({"query": {"search": []}}).encode()
    text = known.get(q["titles"])
    english = {"Ordre de bourse": "Order (exchange)", "Bourse de Tokyo": "Tokyo Stock Exchange"}.get(q["titles"])
    page = {"title": q["titles"], "extract": text, "langlinks": [{"lang": "en", "*": english}] if english else []}
    return json.dumps({"query": {"pages": {"1": page} if text else {}}}).encode()


def test_a_wider_page_counts_where_it_opens_and_where_it_names_the_subject():
    d, found = investigate(Means(wiki), STOP, ("encyclopedie",))
    said = [e.text for p in d.parts for e in p.extracts]
    assert any("ne redescend jamais" in t for t in said) and any("follows the market" in t for t in said)
    assert any(t.startswith("Un ordre de bourse est") for t in said)                    # il dit d'abord de quoi le stop suiveur est une sorte
    assert not any("ordre limité" in t for t in said)                                   # vrai, mais d'un autre sujet
    assert found["encyclopedie"].state == "ok" and found["encyclopedie"].detail[0] == "2 articles : Ordre de bourse ; Order (exchange)"
    # Un article à son nom : chaque phrase en parle, même sans le redire.
    d, _ = investigate(Means(wiki), Theme("Ordre de bourse", "Order (exchange)"), ("encyclopedie",))
    assert any("prix maximal" in e.text for p in d.parts for e in p.extracts)


def test_the_encyclopedia_gives_the_english_name_the_others_wait_for():
    net = Net(stackexchange=[find("Tokyo Stock Exchange hours", "The Tokyo Stock Exchange is used by investors who trade Japanese shares.")])
    pages = {"Bourse de Tokyo": "La Bourse de Tokyo est la première place d'Asie pour les actions."}
    m = Means(lambda url: time.sleep(0.05) or wiki(url, pages), net, who="rachelle")
    found, name = gather(m, Theme("Bourse de Tokyo"), ("forums", "encyclopedie"))
    assert name == "Tokyo Stock Exchange" and ("stackexchange", "Tokyo Stock Exchange", "rachelle") in net.asked
    assert found["forums"].state == "ok" and found["forums"].pieces[0]["kind"] == "forum"
    # Sans encyclopédie, personne ne le donnera : les agents ne l'attendent pas, le nom français en tient lieu…
    began = time.monotonic()
    found, name = gather(Means(wiki, net), Theme("Livret A"), ("forums", "recherche"))
    assert time.monotonic() - began < 2 and name == "" and ("stackexchange", "Livret A", "atelier") in net.asked
    # … sauf des mots libres, qui ne diraient rien en anglais.
    found, _ = gather(Means(wiki, net), Theme("krach banques régionales", nature="question", question="?", loose=True), ("forums", "recherche"))
    assert {f.state for f in found.values()} == {"saute"}


APPLE = page("AirDrop", "AirDrop is a proprietary wireless ad hoc service in Apple's operating systems, which can transfer files among devices.")
COINS = page("Airdrop (cryptocurrency)", "An airdrop is an unsolicited distribution of a cryptocurrency token or coin, usually for free, to wallets.")


@pytest.mark.parametrize("who, reader, hits, titles", [
    ("rachelle", "fr", ("AirDrop", "Airdrop (cryptocurrency)"), ["Airdrop (cryptocurrency)"]),
    ("rachelle", "fr", ("AirDrop",), []),                          # l'autre langue n'aide que si elle parle de finance
    ("rachelle", "en", ("AirDrop",), ["AirDrop"]),                 # dans la vôtre, à défaut d'une meilleure page
    ("atelier", "en", ("AirDrop",), []),                           # jamais dans un cours
])
def test_a_name_nobody_checked_may_hide_another(who, reader, hits, titles):
    english = Site([APPLE, COINS], hits, {"airdrop": "AirDrop"})
    found, _ = gather(Means(lambda url: english(url) if "//en." in url else wiki(url, {}), who=who, reader=reader),
                      Theme("airdrop", "airdrop"), ("encyclopedie",))
    assert [p["title"].split(" : ")[1] for p in found["encyclopedie"].pieces] == titles
    # Le titre que donne la page française est bien le même sujet : pris tel quel.
    fr, en = Site([page("Largage", "Un largage se fait par avion.", "Airdrop")]), Site([page("Airdrop", "An airdrop is a delivery by plane.")])
    found, name = gather(Means(lambda url: (en if "//en." in url else fr)(url)), Theme("Largage"), ("encyclopedie",))
    assert found["encyclopedie"].state == "vide" and name == ""                      # pour un cours : hors de la finance
    found, name = gather(Means(lambda url: (en if "//en." in url else fr)(url), who="rachelle"), Theme("Largage"), ("encyclopedie",))
    assert len(found["encyclopedie"].pieces) == 2 and name == "Airdrop"


def test_a_silent_source_is_said_never_taken_for_nothing():
    net = Net(stackexchange=Unavailable("panne", "Stack Exchange ne répond pas"), openalex=Unavailable("pause", "lectures du jour faites"),
              crossref=Unavailable("panne", "délai dépassé"), ollama=Unavailable("cle", "clé à saisir (OLLAMA_API_KEY)"))
    told = []
    found, _ = gather(Means(wiki, net), STOP, ("forums", "recherche", "web", "reseaux"), lambda *x: told.append(x))
    assert found["forums"].state == "echec" and "Stack Exchange ne répond pas" in found["forums"].detail[0]
    assert found["recherche"] == sources.Found([], "echec", ("Crossref : délai dépassé", "Crossref: no answer"))      # il remplace OpenAlex
    assert found["web"].state == "vide" and found["reseaux"].state == "vide"             # sans clé : la suivante l'a remplacée, et n'a rien
    assert ("forums", "en_cours", sources.STARTED) in told and [x for x in told if x[:2] == ("forums", "echec")]
    # La part du jour des études est faite : ce n'est pas une panne.
    done = Net(stackexchange=Unavailable("part", "part du jour faite"), hackernews=Unavailable("part", "part du jour faite"))
    assert gather(Means(wiki, done), STOP, ("forums",))[0]["forums"] == sources.Found([], "saute", sources.SHARE)

    def cut(url):
        raise OSError("réseau coupé")
    found, _ = gather(Means(cut), STOP, ("encyclopedie",))
    assert found["encyclopedie"].state == "echec" and "Wikipédia (fr) sans réponse" in found["encyclopedie"].detail[0]
    found, _ = gather(Means(lambda url: wiki(url, {})), Theme("Mot inconnu", "Unknown word"), ("encyclopedie",))
    assert found["encyclopedie"].state == "vide"


def test_a_silent_source_is_named_once_in_both_languages():
    said = sources.silence("Mastodon", Unavailable("quota", "Mastodon : quota du jour atteint."))
    assert said == ("Mastodon : quota du jour atteint", "Mastodon: the day's quota is used up")
    assert sources.silence("Crossref", Unavailable("panne", "délai dépassé")) == ("Crossref : délai dépassé", "Crossref: no answer")


def test_a_broken_or_late_agent_never_stops_the_others(monkeypatch):
    late = threading.Event()
    monkeypatch.setitem(sources.AGENTS, "forums", lambda *a: 1 / 0)
    monkeypatch.setitem(sources.AGENTS, "web", lambda *a: late.wait(5) and None)
    found, _ = gather(Means(wiki), STOP, ("encyclopedie", "forums", "web"), deadline=0.5)
    late.set()
    assert found["encyclopedie"].state == "ok" and found["forums"].detail[0] == "en panne (ZeroDivisionError)"
    assert found["web"] == sources.Found([], "echec", sources.LATE)


def test_a_question_left_open_is_searched_again_with_its_own_words():
    first = find("Trailing stop basics", "A trailing stop is an order that follows the price of a share on the market.")
    risk = find("Trailing stop trap", "However a trailing stop has a serious risk: when the market opens with a sudden gap, it sells far below "
                                      "its level.", "https://exemple.org/2")

    class Twice(Net):
        def search(self, sid, terms, who=""):
            super().search(sid, terms, who)
            return [risk] if "risk" in terms.en else [first] if sid == "stackexchange" else []
    net, told = Twice(), []
    d, found = investigate(Means(wiki, net), STOP, ("encyclopedie", "forums"), tell=lambda *x: told.append(x))
    assert any(terms.startswith("Trailing stop risk") for _sid, terms, _who in net.asked)
    assert any("sudden gap" in e.text for p in d.parts if p.facet.id == "limites" for e in p.extracts)
    assert len(found["forums"].pieces) == 2 and found["forums"].detail[0].startswith("2 avis")
    once, _ = investigate(Means(wiki, net), STOP, ("encyclopedie", "forums"), second=False)
    assert not any("sudden gap" in e.text for p in once.parts for e in p.extracts)


def test_the_first_dossier_is_shown_without_waiting_for_the_second_search():
    """`draft` reçoit ce que la première recherche a trouvé ; les questions
    trop peu servies partent ensuite toutes ensemble."""
    drafts, running, most, lock = [], [0], [0], threading.Lock()

    class Slow(Net):
        def search(self, sid, terms, who=""):
            if len(terms.en.split()) > 2:                                           # la seconde recherche : « Trailing stop risk… »
                with lock:
                    running[0] += 1
                    most[0] = max(most[0], running[0])
                time.sleep(0.15)
                with lock:
                    running[0] -= 1
            return super().search(sid, terms, who)
    net = Slow()
    d, _ = investigate(Means(wiki, net), STOP, ("encyclopedie",), draft=drafts.append, again=("forums", "recherche"))
    assert len(drafts) == 1 and drafts[0].sources and {s["kind"] for s in drafts[0].sources} == {"wikipedia"}
    assert {sid for sid, _t, _w in net.asked} >= {"stackexchange", "openalex"} and most[0] >= 2
    assert [p.facet.id for p in d.parts] == [p.facet.id for p in drafts[0].parts]


def test_what_the_bot_knows_is_there_even_when_the_web_is_not():
    known, _ = investigate(Means(wiki), STOP, ("encyclopedie",), second=False)

    def cut(url):
        raise OSError("réseau coupé")
    drafts = []
    d, found = investigate(Means(cut), STOP, ("encyclopedie",), known=known, draft=drafts.append, second=False)
    assert found["encyclopedie"].state == "echec" and drafts[0] is d
    assert [e.text for p in d.parts for e in p.extracts] == [e.text for p in known.parts for e in p.extracts]


def test_the_words_of_a_question_are_translated_only_when_no_page_gives_them():
    asked = []

    def translate(text):
        asked.append(text)
        return "central bank gold purchases reason"
    net, question = Net(), "Pourquoi les banques centrales achètent-elles ?"
    theme = Theme("Banques centrales", nature="question", question=question)
    investigate(Means(lambda url: wiki(url, {}), net, translate=translate), theme, ("encyclopedie", "forums"))
    assert asked == [question, question]                                           # pour le nom, puis pour les mots de la question
    assert net.asked[0][1] == "central bank gold purchases reason"
    asked.clear()
    investigate(Means(wiki, Net(), translate=translate), STOP, ("encyclopedie", "forums"))
    assert asked == []                                                             # son nom anglais est connu


def test_headlines_of_a_value_talk_about_money():
    net = Net(google=[find("L'or olympique échappe aux Bleus", "x", who="L'Équipe"),
                      find("Le cours de l'or recule après la hausse du dollar", "x", "https://exemple.org/4", "Les Echos")])
    found, _ = gather(Means(wiki, net), Theme("Or", "Gold", nature="valeur"), ("google",))
    assert [p["title"] for p in found["google"].pieces] == ["Le cours de l'or recule après la hausse du dollar (Les Echos)"]


def test_headlines_must_name_the_subject_and_its_field():
    net = Net(google=[find("Obligation de vigilance : la loi change", "x", who="Le Monde"),
                      find("Obligation : les marchés financiers inquiets", "x", "https://exemple.org/3", "Les Echos", "2026-12-20")])
    found, _ = gather(Means(wiki, net), Theme("Obligation (finance)", "Bond (finance)", "macro"), ("google",))
    assert [p["title"] for p in found["google"].pieces] == ["Obligation : les marchés financiers inquiets (Les Echos)"]
    assert found["google"].pieces[0]["at"] == "2026-12-20"


def test_videos_need_your_key_and_keep_their_share():
    assert gather(Means(wiki), STOP, ("videos",))[0]["videos"].state == "saute"

    class Tube:
        def __init__(self, error=None):
            self.error = error

        def key(self):
            return "cle-d-essai"

        def search(self, words, who, lang, n):
            if self.error:
                raise self.error
            return [{"id": "abcdefghijk", "title": "Stop suiveur : mode d'emploi", "channel": "Cours", "text": "Le stop suiveur expliqué.",
                     "chapters": [{"t": 130, "label": "Le calcul"}]}, {"id": "zzzzzzzzzzz", "title": "Recette de crêpes", "channel": "C",
                                                                        "text": "Farine, lait.", "chapters": []}]
    found = gather(Means(wiki, videos=Tube()), STOP, ("videos",))[0]["videos"]
    assert [p["url"] for p in found.pieces] == ["https://www.youtube.com/watch?v=abcdefghijk"] and "2:10 Le calcul" in found.pieces[0]["full"]
    assert gather(Means(wiki, videos=Tube(Unavailable("part", "part du jour faite"))), STOP, ("videos",))[0]["videos"].state == "saute"
    assert gather(Means(wiki, videos=Tube(Unavailable("panne", "pas de réponse"))), STOP, ("videos",))[0]["videos"].state == "echec"
