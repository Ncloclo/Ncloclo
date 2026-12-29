"""Ce que partagent les essais de l'École et des enquêtes : un web simulé dont
chaque article nomme son sujet, une toile simulée, et de quoi faire un cours
sans enquête."""

import json
import urllib.parse

from trendguard import assimilation as asm
from trendguard import cursus
from trendguard import documents as doc

NOW = 1_800_000_000.0
FR = ("{x} est un repère de marché que suivent les investisseurs depuis des années.\n"
      "Le terme désigne aussi, par extension, les outils construits autour de {x} par les banques.\n"
      "== Fonctionnement ==\n"
      "{x} se calcule en divisant la somme des gains par la somme des pertes de la période étudiée.\n"
      "Le calcul de {x} repose sur les cours de clôture des quatorze dernières séances de bourse.\n"
      "La formule de {x} se construit en deux étapes, lorsque toutes les séances sont connues.\n"
      "Pour mesurer {x}, la moyenne des hausses est divisée par la moyenne des baisses de la semaine.\n"
      "== Utilisation ==\n"
      "Les traders utilisent {x} pour repérer un excès d'achat avant les autres intervenants du marché.\n"
      "== Limites ==\n"
      "Cependant {x} donne beaucoup de faux signaux quand le marché reste sans direction pendant des mois.\n")
EN = ("{x} is a market gauge that investors have followed for many years in every country.\n"
      "== Calculation ==\n"
      "The formula behind {x} is based on the closing prices of the last fourteen trading sessions.\n"
      "== Criticism ==\n"
      "However {x} fails when markets move sideways, a risk that many beginners forget at their own cost.\n")
ATOM = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2612.04321v1</id>'
        "<title>Does {x} predict returns?</title><summary>We show that {x} does not predict stock returns once trading costs "
        "are counted.</summary><published>2026-12-02</published></entry></feed>")


WIDER = {"Ordre de bourse": "Ordre stop", "Order (exchange)": "Stop-loss order"}       # de quoi parle une page plus large


class Web:
    """Wikipédia et arXiv simulés : chaque page demandée existe et parle de
    son titre (ou de ce qu'en dit `WIDER`) ; `empty` : rien sur rien."""

    def __init__(self, empty=False):
        self.urls, self.empty = [], empty

    def __call__(self, url, timeout=0):
        self.urls.append(url)
        at = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(at.query))
        if at.hostname == "export.arxiv.org":
            assert "cat:q-fin" in q["search_query"]                # la recherche reste en finance
            words = q["search_query"].split('"')[1] if '"' in q["search_query"] else "it"
            return (ATOM.replace("{x}", words) if not self.empty else '<feed xmlns="http://www.w3.org/2005/Atom"></feed>').encode()
        assert at.hostname in ("fr.wikipedia.org", "en.wikipedia.org"), url
        if q.get("list") == "search":
            return json.dumps({"query": {"search": []}}).encode()
        pages = {} if self.empty else {"7": {
            "title": q["titles"],
            "extract": (FR if at.hostname.startswith("fr") else EN).replace("{x}", WIDER.get(q["titles"], q["titles"])),
            "langlinks": [{"lang": "en", "*": q["titles"]}]}}
        return json.dumps({"query": {"pages": pages}}).encode()


def find(title, text, url="https://exemple.org/1", who="", at=""):
    """Une trouvaille de la toile."""
    return {"title": title, "text": text, "url": url, "who": who, "at": at}


class Net:
    """La toile (trendguard/toile.py) simulée : ce que répond chaque source, ou
    la panne qu'elle a. `asked` : (source, mots anglais, pour qui)."""

    def __init__(self, **answers):
        self.answers, self.asked = answers, []

    def search(self, sid, terms, who=""):
        self.asked.append((sid, terms.en, who))
        got = self.answers.get(sid, [])
        if isinstance(got, Exception):
            raise got
        return got


def pupil(tmp_path, web=None, values=(), env=None):
    """Un bot qui va à l'École, sans autre source que ce web : (lui, son horloge)."""
    clock = [NOW]
    lr = asm.Learner(doc.Library(str(tmp_path / "lib")), {"TG_LLM_DB": str(tmp_path / "llm.db"), **(env or {})},
                     fetch=web or Web(), clock=lambda: clock[0], pause=0, values=lambda: values)
    return lr, clock


def course(name, says, exam=(), matter="Trading", level="Licence", key=None):
    """Un cours tout fait : une question, ses phrases, et ses questions
    d'examen (la phrase entière ; ____ : le nom caché)."""
    return {"key": key or name.lower(), "fr": name, "en": name, "matter": matter, "level": level, "nature": "notion", "at": NOW,
            "v": cursus.VERSION, "learnt": [], "open": [], "sources": [
                {"n": 1, "kind": "wikipedia", "title": f"Wikipédia (fr) : {name}", "url": f"https://fr.wikipedia.org/wiki/{name}", "at": "", "who": "",
                 "own": True, "wide": False}],
            "parts": [{"id": "quoi", "title": "Ce que c'est", "ask": f"{name} : qu'est-ce que c'est ?", "voices": 1,
                       "extracts": [{"t": s, "s": 1, "lang": "fr"} for s in says]}],
            "exam": [{"q": s.replace(name, "____"), "t": s, "s": 1, "lang": "fr", "of": "quoi"} for s in exam]}
