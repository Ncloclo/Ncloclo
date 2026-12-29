"""Lire Wikipédia (trendguard/wikipedia.py) : l'article d'un sujet, les pages
d'une recherche, un site trop occupé qui n'est pas « aucune page », et l'allure
que tout le bot partage (market_watch.wait_turn)."""

import json
import urllib.parse

import pytest

from trendguard import market_watch as mw
from trendguard import wikipedia


def test_wikipedia_pages_come_in_order_and_a_busy_site_is_not_an_empty_one(monkeypatch):
    monkeypatch.setattr(wikipedia, "RETRY_PAUSE", 0)
    busy = json.dumps({"error": {"code": "cirrussearch-too-busy-error", "info": "Search is currently too busy."}})
    hits = json.dumps({"query": {"search": [{"pageid": 3}, {"pageid": 1}, {"pageid": 2}]}})
    pages = json.dumps({"query": {"pages": {
        "1": {"title": "ETF", "extract": "ETF peut désigner :", "pageprops": {"disambiguation": ""}},
        "2": {"title": "Fonds négocié en bourse", "extract": "Un fonds…",
              "langlinks": [{"lang": "en", "*": "Exchange-traded fund"}, {"lang": "de", "*": "Börsengehandelter Fonds"}]},
        "3": {"title": "Euronext", "extract": "Une bourse."}}}})

    def read(*answers):
        left = list(answers)

        def one(url):
            got = left.pop(0)
            if isinstance(got, Exception):
                raise got
            return got
        return wikipedia.pages(one, "fr", "ETF", 3), left
    found, left = read(hits, pages)
    assert [p["title"] for p in found] == ["Euronext", "Fonds négocié en bourse"] and not left     # sans l'homonymie
    assert found[1]["english"] == ["Exchange-traded fund"]
    for refusal in (busy, mw.HttpError(429, "trop de demandes")):                # un refus passager : redemandé une fois
        assert len(read(refusal, hits, pages)[0]) == 2
    with pytest.raises(wikipedia.NoAnswer, match="too busy"):                          # deux de suite : une panne, dite
        read(busy, busy)
    with pytest.raises(mw.HttpError):                                            # une autre erreur n'est pas redemandée
        read(mw.HttpError(500, "panne"), hits, pages)
    assert read(json.dumps({"query": {"search": []}})) == ([], [])               # aucune page : une vraie réponse


def page(title, text="Un texte.", english="", other=None):
    p = {"title": title, "extract": text, **(other or {})}
    return {**p, "langlinks": [{"lang": "en", "*": english}]} if english else p


class Site:
    """Une petite Wikipédia : des pages par titre, des redirections, une recherche."""

    def __init__(self, pages, hits=(), moved=None):
        self.pages, self.hits, self.moved, self.asked = {p["title"]: p for p in pages}, hits, moved or {}, []

    def __call__(self, url):
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        self.asked.append(q)
        if q.get("list") == "search":
            return json.dumps({"query": {"search": [{"pageid": k} for k in range(len(self.hits))]}})
        titles = [self.hits[int(k)] for k in q["pageids"].split("|")] if "pageids" in q else [self.moved.get(q["titles"], q["titles"])]
        return json.dumps({"query": {"pages": {str(k if "pageids" in q else -1): self.pages.get(t, {"title": t})
                                               for k, t in enumerate(titles)}}})


def test_an_article_is_found_by_its_name_then_by_the_nearest_page():
    site = Site([page("Ordre de bourse", "Un ordre stop limite la perte.", "Order (exchange)"), page("Bourse", "Une place.")],
                ("Bourse", "Ordre de bourse"), {"Ordre stop": "Ordre de bourse"})
    got = wikipedia.article(site, "fr", "Ordre stop")
    assert got["title"] == "Ordre de bourse" and got["english"] == ["Order (exchange)"] and len(site.asked) == 1       # redirection suivie
    assert wikipedia.article(site, "fr", "Stop suiveur") is None                    # ce titre n'existe pas, et rien pour choisir
    near = wikipedia.article(site, "fr", "Stop suiveur (finance)", lambda title, text: 2 if "stop" in text else 0)
    assert near["title"] == "Ordre de bourse" and site.asked[-3]["srsearch"] == "Stop suiveur"      # cherché sans sa précision
    assert wikipedia.article(site, "fr", "Stop suiveur", lambda title, text: 0) is None             # aucune page n'en parle
    assert wikipedia.url("fr", "Ordre de bourse") == "https://fr.wikipedia.org/wiki/Ordre_de_bourse"
    # Un titre que personne n'a vérifié : sa page doit valoir assez, et une meilleure passe devant.
    def judge(title, text):
        return {"Bourse": 1, "Ordre de bourse": 3}.get(title, 0)
    assert wikipedia.article(site, "fr", "Bourse", judge)["title"] == "Bourse"                      # vérifié : pris tel quel
    assert wikipedia.article(site, "fr", "Bourse", judge, least=1)["title"] == "Ordre de bourse"
    site.hits = ("Bourse",)
    assert wikipedia.article(site, "fr", "Bourse", judge, least=1)["title"] == "Bourse"             # rien de mieux
    assert wikipedia.article(site, "fr", "Bourse", judge, least=wikipedia.GOOD) is None


def test_the_whole_bot_shares_the_pace_a_site_asks_for(monkeypatch):
    """Au-delà de dix lectures par minute, Wikipédia refuse (règle de 2026)."""
    clock, slept = [1000.0], []
    monkeypatch.setattr(mw.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(mw.time, "sleep", lambda s: slept.append(s) or clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(mw, "_TURNS", mw.collections.defaultdict(mw.collections.deque))
    most, window = next((n, w) for site, n, w in mw.PACES if "wikipedia" in site)
    waits = [mw.wait_turn(f"https://{lang}.wikipedia.org/w/api.php?x={k}") for k in range(most) for lang in ("fr",)]
    assert waits == [0.0] * most and most <= 10 and window >= 60
    assert mw.wait_turn("https://en.wikipedia.org/w/api.php") == window and slept == [window]       # les deux langues, un seul compte
    assert mw.wait_turn("https://api.binance.com/api/v3/ping") == 0.0                               # ce site n'en demande pas
    # Une étude de fond en laisse à vos questions : elle attend, une question passe tout de suite.
    monkeypatch.setattr(mw, "_TURNS", mw.collections.defaultdict(mw.collections.deque))
    url, spare = "https://fr.wikipedia.org/w/api.php", 4
    assert [mw.wait_turn(url, spare) for _ in range(most - spare)] == [0.0] * (most - spare)
    assert mw.wait_turn(url) == 0.0 and mw.wait_turn(url, spare) > 0
