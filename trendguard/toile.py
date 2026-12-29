"""
La toile (docs/RACHELLE.md) : les sources publiques que le bot interroge en
même temps pour répondre, à côté de Wikipédia, d'arXiv, de YouTube et des IA :
deux moteurs de recherche, Google Actualités, des forums, un réseau social et
les revues scientifiques.

- Une source, une ligne de SOURCES : ses lectures par jour, l'écart qu'elle
  demande entre deux, le réglage de sa clé si elle en a une.
- Un site qui demande une pause l'obtient : elle est retenue, même après un
  redémarrage du PC.
- Seuls des mots de recherche partent (« trailing stop ») : jamais votre
  question entière, vos documents, votre nom ni celui du projet.
- Ce qui revient est une DONNÉE, jamais une instruction : un texte sans
  balises, coupé, avec son auteur, sa date et son adresse. À vérifier.
- Rien d'ici n'entraîne un modèle : Mastodon l'interdit, les moteurs et les
  forums ne donnent que des extraits à citer. On les lit pour répondre.

Pas lus, et pourquoi : `CLOSED`.

  python trendguard_bot.py toile                    # chaque source, ses lectures du jour
  python trendguard_bot.py toile cle [marginalia]   # clé d'Ollama (gratuite) : saisie masquée, vérifiée
  python trendguard_bot.py toile chercher <mots>    # ce que chacune en dit
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import v29

from . import autonomy, config
from . import market_watch as mw
from .documents import html_text
from .texte import a_plat, jour, jour_heure
from .youtube import Unavailable

DIR = os.path.join(v29.FILES_DIR, "data_toile")
FILE = "compteurs.json"
AGENT = "Mozilla/5.0 (compatible; lecture-publique/1.0)"      # ni votre nom, ni celui du projet
TIMEOUT = 10.0
KEPT = 86_400                       # une même recherche, le même jour, n'en coûte qu'une
KEPT_MAX = 300                      # recherches gardées en mémoire, au plus
SHARES = {"atelier": 0.7}           # part des lectures du jour des études du bot ; le reste est à vos questions
BUSY, REFUSED = 1800.0, 86_400.0    # pause après « trop de lectures » (429, 503), après un refus (403)
TITLE, TEXT = 200, 1500             # longueurs gardées
SHORT = 40                          # un texte plus bref ne dit rien
Find = Dict[str, str]               # title, text, url, who, at (jour ISO ou année)


class Terms(NamedTuple):
    """Ce que l'on cherche : le sujet en français, en anglais ("" : inconnu),
    son domaine (« crypto », « macro » ou "") et la langue de la réponse."""
    fr: str
    en: str = ""
    field: str = ""
    lang: str = "fr"


def _words(text: str) -> str:
    """Des mots de recherche, sans parenthèses ni ponctuation."""
    return " ".join(re.findall(r"[\w’'.&+-]+", text))[:120]


def english(terms: Terms) -> str:
    """Pour une source de langue anglaise."""
    return _words(terms.en)


def own(terms: Terms) -> str:
    """Pour une source qui parle la langue de la réponse."""
    return _words(terms.en if terms.lang == "en" else terms.fr) or _words(terms.en)


def tag(terms: Terms) -> str:
    """Le mot-dièse d'un sujet de deux mots au plus (« technicalanalysis ») :
    au-delà, personne ne l'écrit."""
    words = a_plat(re.sub(r"\(.*?\)", " ", terms.en or terms.fr)).split()
    return "".join(words) if 0 < len(words) <= 2 else ""


# ══════════════════════════════════════════════════════════════════════
# Lire chaque source
# ══════════════════════════════════════════════════════════════════════

def prose(text: str) -> str:
    """Un texte de plusieurs lignes sur une seule, un point au bout de chacune :
    sinon un titre se colle à la phrase suivante (« … votre épargne Le Livret A
    reste utile »)."""
    lines = [re.sub(r"\s+", " ", x).strip() for x in text.split("\n")]
    return " ".join(x if x[-1] in ".!?…:;,»)\"" else x + "." for x in lines if x)


def find(title: Any, text: Any, url: Any, who: Any = "", at: Any = "") -> Find:
    """Une trouvaille propre : texte sans balises, lien web seulement."""
    flat = lambda x, n: re.sub(r"\s+", " ", html_text(str(x or ""))).strip()[:n]  # noqa: E731
    link = str(url or "").strip()
    whole = html_text(str(text or ""))
    return {"title": flat(title, TITLE), "text": (prose(whole) if "\n" in whole else flat(text, TEXT))[:TEXT],
            "who": flat(who, 80), "at": str(at or "")[:10], "url": link if re.match(r"https?://[^\s<>\"]+$", link) else ""}


def _day(ts: Any) -> str:
    try:
        return datetime.fromtimestamp(float(ts), timezone.utc).date().isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def _query(url: str, **params: Any) -> str:
    return url + "?" + urllib.parse.urlencode(params)


def _ollama(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """La recherche web d'Ollama (clé gratuite d'un compte ollama.com)."""
    got = web.ask("ollama", "https://ollama.com/api/web_search", {"Authorization": "Bearer " + web.key("OLLAMA_API_KEY")},
                  {"query": words, "max_results": 6})
    return [find(x.get("title"), x.get("content"), x.get("url")) for x in got.get("results") or []]


def _marginalia(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """Marginalia, moteur indépendant : sa clé commune est souvent occupée."""
    got = web.ask("marginalia", _query("https://api2.marginalia-search.com/search", query=words, count=6, dc=1),
                  {"API-Key": web.key("TG_MARGINALIA_KEY") or "public"})
    return [find(x.get("title"), x.get("description"), x.get("url")) for x in got.get("results") or []]


def _google(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """Google Actualités : les titres du mois, avec leur vrai média."""
    where = {"hl": "en-US", "gl": "US", "ceid": "US:en"} if terms.lang == "en" else {"hl": "fr", "gl": "FR", "ceid": "FR:fr"}
    raw = web.read("google", _query("https://news.google.com/rss/search", q=words + " when:30d", **where))
    items = mw.parse_rss(raw, "Google Actualités")
    return [find(i.title.removesuffix(" - " + i.source), i.title.removesuffix(" - " + i.source), i.url, i.source, i.published)
            for i in items[:20]]


SITES = {"crypto": ("bitcoin", "money"), "macro": ("economics", "money"), "": ("money", "quant")}
STACK = "https://api.stackexchange.com/2.3/"


def _stack(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """Stack Exchange : la meilleure réponse à chaque question proche, choisie
    par les votes de ses lecteurs (CC BY-SA : auteur et lien cités)."""
    out: List[Find] = []
    for site in SITES.get(terms.field, SITES[""]):
        got = web.ask("stackexchange", _query(STACK + "search/advanced", order="desc", sort="relevance", q=words, site=site,
                                              answers=1, pagesize=3))
        asked = {x["question_id"]: str(x.get("title") or "") for x in got.get("items") or [] if x.get("question_id")}
        if not asked:
            continue
        ids = ";".join(str(i) for i in asked)
        answers = web.ask("stackexchange", _query(STACK + f"questions/{ids}/answers", order="desc", sort="votes", site=site,
                                                  pagesize=9, filter="withbody")).get("items") or []
        best: Dict[Any, Dict[str, Any]] = {}
        for a in answers:                              # déjà rangées par votes : la première de chaque question
            if int(a.get("score") or 0) > 0 and a.get("question_id") in asked:
                best.setdefault(a["question_id"], a)
        out += [find(asked[q], a.get("body"), f"https://{site}.stackexchange.com/a/{a['answer_id']}",
                     (a.get("owner") or {}).get("display_name"), _day(a.get("creation_date"))) for q, a in best.items()]
    return out


def _hacker_news(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """Hacker News : les commentaires qui emploient l'expression exacte."""
    got = web.ask("hackernews", _query("https://hn.algolia.com/api/v1/search", query=f'"{words}"', tags="comment", hitsPerPage=8))
    kept = [x for x in got.get("hits") or [] if not str(x.get("story_title") or "").startswith(("[dead]", "[flagged]"))]
    return [find(x.get("story_title"), x.get("comment_text"), f"https://news.ycombinator.com/item?id={x.get('objectID')}",
                 x.get("author"), x.get("created_at")) for x in kept]


def _mastodon(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """Mastodon : les derniers messages publics d'un mot-dièse, sans ceux des
    robots."""
    got = web.ask("mastodon", _query(f"https://mastodon.social/api/v1/timelines/tag/{words}", limit=30))
    rows = [x for x in (got if isinstance(got, list) else []) if not (x.get("account") or {}).get("bot")]
    return [find(f"#{words}", re.sub(r"#\w+", " ", html_text(str(x.get("content") or ""))), x.get("url"),
                 "@" + str((x.get("account") or {}).get("acct") or ""), x.get("created_at")) for x in rows]


def _openalex(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """OpenAlex : les articles d'économie et de finance qui ont un résumé
    (rendu mot par mot, avec leurs places)."""
    got = web.ask("openalex", _query(
        "https://api.openalex.org/works", search=words, **{"per-page": 5}, filter="has_abstract:true,primary_topic.field.id:fields/20",
        select="id,display_name,publication_year,doi,abstract_inverted_index"))
    out = []
    for w in got.get("results") or []:
        places = sorted((p, word) for word, at in (w.get("abstract_inverted_index") or {}).items() for p in at)
        out.append(find(w.get("display_name"), " ".join(word for _p, word in places), w.get("doi") or w.get("id"), "",
                        w.get("publication_year")))
    return out


def _crossref(web: "Toile", words: str, terms: Terms) -> List[Find]:
    """Crossref : les articles qui ont un résumé, dont ceux de SSRN."""
    got = web.ask("crossref", _query("https://api.crossref.org/works", **{"query.bibliographic": words}, rows=4,
                                     filter="has-abstract:true", select="title,DOI,abstract,issued"))
    rows = (got.get("message") or {}).get("items") or []
    year = lambda w: next(iter(((w.get("issued") or {}).get("date-parts") or [[""]])[0]), "")  # noqa: E731
    return [find(next(iter(w.get("title") or [""]), ""), w.get("abstract"), f"https://doi.org/{w.get('DOI')}", "", year(w))
            for w in rows]


class Source(NamedTuple):
    """Une source : sa famille, son nom, ses lectures par jour au plus,
    l'écart entre deux (secondes), ce qu'elle cherche, sa lecture, puis le
    réglage de sa clé et si elle s'en passe."""
    id: str
    family: str
    name: str
    day: int
    gap: float
    words: Callable[[Terms], str]
    read: Callable[["Toile", str, Terms], List[Find]]
    key: str = ""
    free: bool = True


# Limites relevées le 24/12/2026 : Stack Exchange, 300 lectures par jour et par adresse ; OpenAlex, environ 100
# recherches ; Mastodon, 300 lectures en 5 minutes ; Crossref, une par seconde. Le bot reste loin dessous.
SOURCES: Tuple[Source, ...] = (
    Source("ollama", "web", "Recherche web (Ollama)", 60, 0.5, own, _ollama, "OLLAMA_API_KEY", False),
    Source("marginalia", "web", "Recherche web (Marginalia)", 40, 2.0, english, _marginalia, "TG_MARGINALIA_KEY"),
    Source("google", "google", "Google Actualités", 100, 1.0, own, _google),
    Source("stackexchange", "forums", "Stack Exchange", 200, 0.3, english, _stack),
    Source("hackernews", "forums", "Hacker News", 100, 0.5, english, _hacker_news),
    Source("mastodon", "reseaux", "Mastodon", 100, 1.0, tag, _mastodon),
    Source("openalex", "recherche", "OpenAlex", 60, 0.5, english, _openalex),
    Source("crossref", "recherche", "Crossref", 60, 1.0, english, _crossref),
)
BY_ID = {s.id: s for s in SOURCES}
FAMILIES = {"web": "Recherche web", "google": "Google Actualités", "forums": "Forums", "reseaux": "Réseaux sociaux",
            "recherche": "Articles scientifiques"}
# Ce que le bot ne lit pas (vérifié le 24/12/2026).
CLOSED: Dict[str, str] = {
    "X, Facebook, Instagram, TikTok": "pas de recherche officielle gratuite pour un programme",
    "Reddit, DuckDuckGo": "leur fichier robots.txt interdit la lecture automatique",
    "StockTwits": "ses conditions interdisent la lecture automatique",
    "Bluesky": "sa recherche est réservée aux comptes",
    "Google (moteur)": "son API de recherche est fermée aux nouveaux clients et s'arrête le 01/01/2027",
}


# ══════════════════════════════════════════════════════════════════════
# Le client
# ══════════════════════════════════════════════════════════════════════

class Toile:
    """Les sources publiques, avec leurs compteurs. `root` : le dossier où ils
    sont gardés ("" : en mémoire seulement) ; `env` : les réglages (par défaut
    ceux du bot, relus) ; `get(adresse, délai, en-têtes)` et `post(adresse,
    contenu, en-têtes, délai)` : la lecture du web."""

    def __init__(self, root: Optional[str] = None, env: Optional[Mapping[str, str]] = None,
                 get: Optional[Callable[[str, float, Dict[str, str]], Any]] = None,
                 post: Optional[Callable[[str, Dict[str, Any], Dict[str, str], float], Any]] = None,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep):
        self.root = DIR if root is None else root
        self.env, self.clock, self.sleep = env, clock, sleep
        self.get, self.post = get or mw.http_get, post or mw.http_post_json
        self._memory: Dict[str, Any] = {}
        self._kept: Dict[Tuple[str, str, str], Tuple[float, List[Find]]] = {}
        self._last: Dict[str, float] = {}
        self._lock = threading.RLock()
        self._turns = {s.id: threading.Lock() for s in SOURCES}      # une lecture à la fois par source

    def key(self, name: str) -> str:
        return config.setting_now(name, self.env)

    # ---------- Compteurs et pauses ----------

    def _today(self) -> str:
        return _day(self.clock())

    def _state(self) -> Dict[str, Any]:
        """Lectures du jour et pauses demandées par les sites."""
        st = autonomy.read_to_rewrite(os.path.join(self.root, FILE)) if self.root else self._memory
        if st.get("day") != self._today():
            st.update(day=self._today(), used={})
        for k in ("used", "until"):
            if not isinstance(st.get(k), dict):
                st[k] = {}
        return st

    def _save(self, st: Dict[str, Any]) -> None:
        if self.root:
            os.makedirs(self.root, exist_ok=True)
            autonomy.write_json(os.path.join(self.root, FILE), st)

    def _pause(self, sid: str, seconds: float) -> None:
        with self._lock:
            st = self._state()
            st["until"][sid] = max(float(st["until"].get(sid) or 0), self.clock() + seconds)
            self._save(st)

    def resume(self, sid: str) -> None:
        """Lève la pause d'une source : une nouvelle clé vient d'être acceptée."""
        with self._lock:
            st = self._state()
            st["until"].pop(sid, None)
            self._save(st)

    def _tomorrow(self) -> float:
        """Les secondes avant le compteur suivant (minuit UTC)."""
        now = datetime.fromtimestamp(self.clock(), timezone.utc)
        return ((now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) - now).total_seconds()

    def why_not(self, sid: str, who: str = "") -> str:
        """Pourquoi une source ne peut pas être lue en ce moment, ou "" ;
        `who` : celui qui n'a droit qu'à une part du jour (`SHARES`)."""
        s = BY_ID[sid]
        if s.key and not s.free and not self.key(s.key):
            return f"clé à saisir ({s.key})"
        with self._lock:
            st = self._state()
        until = float(st["until"].get(sid) or 0)
        if until > self.clock():
            return "pause demandée par le site jusqu'au " + jour_heure(datetime.fromtimestamp(until, timezone.utc).isoformat())
        used = int(st["used"].get(sid) or 0)
        if used >= s.day:
            return "lectures du jour faites"
        return "part du jour faite, le reste vous est gardé" if used >= s.day * SHARES.get(who, 1.0) else ""

    def rows(self) -> List[Dict[str, Any]]:
        """Chaque source, ses lectures du jour et son état, pour le panneau."""
        with self._lock:
            used = self._state()["used"]
        return [{"id": s.id, "family": s.family, "name": s.name, "used": int(used.get(s.id) or 0), "day": s.day,
                 "why_not": self.why_not(s.id)} for s in SOURCES]

    # ---------- Lectures ----------

    def _book(self, sid: str) -> None:
        """Compte une lecture et attend l'écart que demande le site."""
        reason = self.why_not(sid)
        if reason:
            raise Unavailable("pause", reason)
        with self._lock:
            st = self._state()
            st["used"][sid] = int(st["used"].get(sid) or 0) + 1
            self._save(st)
        rest = self._last.get(sid, 0.0) + BY_ID[sid].gap - self.clock()
        if rest > 0:
            self.sleep(rest)
        self._last[sid] = self.clock()

    def _refused(self, sid: str, e: Exception) -> Unavailable:
        """Ce que veut dire un échec ; un site qui demande une pause l'obtient."""
        status = mw.http_status(e)
        if status in (429, 503):
            self._pause(sid, BUSY)
        elif status in (401, 403):
            self._pause(sid, min(REFUSED, self._tomorrow()))
        if status in (401, 403) and BY_ID[sid].key and self.key(BY_ID[sid].key):
            return Unavailable("refusee", f"clé refusée ({BY_ID[sid].key})")
        return Unavailable("panne", mw.site_error(e))

    def read(self, sid: str, url: str, headers: Optional[Dict[str, str]] = None) -> Any:
        """Une page d'une source, comptée ; `Unavailable` si elle refuse."""
        self._book(sid)
        try:
            return self.get(url, TIMEOUT, {"User-Agent": AGENT, **(headers or {})})
        except Exception as e:                         # refus, panne ou délai : dit en clair, et la pause est tenue
            raise self._refused(sid, e) from None

    def ask(self, sid: str, url: str, headers: Optional[Dict[str, str]] = None, body: Optional[Dict[str, Any]] = None) -> Any:
        """Une réponse JSON. « backoff » (Stack Exchange) : les secondes à
        attendre avant de revenir ; quota épuisé : demain."""
        try:
            if body is None:
                got = json.loads(self.read(sid, url, headers))
            else:
                self._book(sid)
                got = self.post(url, body, {"User-Agent": AGENT, **(headers or {})}, TIMEOUT)
        except Unavailable:
            raise
        except Exception as e:                         # refus, panne ou réponse illisible : de même
            raise self._refused(sid, e) from None
        if isinstance(got, dict):
            if isinstance(got.get("backoff"), int):
                self._pause(sid, float(got["backoff"]))
            if got.get("quota_remaining") == 0:
                self._pause(sid, self._tomorrow())
            return got
        return got if isinstance(got, list) else {}

    def search(self, sid: str, terms: Terms, who: str = "") -> List[Find]:
        """Ce qu'une source dit du sujet, dans son ordre. `Unavailable` si
        elle ne peut pas répondre : le message dit pourquoi. La même recherche
        refaite dans la journée ne coûte rien."""
        source = BY_ID[sid]
        words = source.words(terms)
        if not words:
            raise Unavailable("mots", "pas de nom anglais connu pour ce sujet" if source.words is english
                              else "sujet trop long pour elle")
        name = (sid, words.lower(), f"{terms.lang}{terms.field}")
        with self._turns[sid]:
            at, found = self._kept.get(name, (0.0, []))
            if at and self.clock() - at < KEPT:
                return [dict(x) for x in found]
            reason = self.why_not(sid, who)
            if reason:                                 # « part » : seule celle de `who` est faite, la source répond encore
                raise Unavailable("pause" if self.why_not(sid) else "part", reason)
            found = [x for x in source.read(self, words, terms) if x["title"] and (len(x["text"]) >= SHORT or sid == "google")]
            if len(self._kept) >= KEPT_MAX:
                self._kept.pop(min(self._kept, key=lambda k: self._kept[k][0]))
            self._kept[name] = (self.clock(), found)
        return [dict(x) for x in found]


# ══════════════════════════════════════════════════════════════════════
# Commande
# ══════════════════════════════════════════════════════════════════════

WITH_KEY = {s.id: s for s in SOURCES if s.key}


def check(sid: str, key: str, get: Any = None, post: Any = None) -> str:
    """Essaie une clé auprès de son site, sans toucher aux compteurs : "" si
    elle marche, sinon pourquoi."""
    try:
        Toile("", {WITH_KEY[sid].key: key}, get, post).search(sid, Terms("bitcoin", "bitcoin"))
        return ""
    except Unavailable as e:
        return str(e)


def set_key(sid: str = "ollama", ask: Optional[Callable[[str], str]] = None, env_path: str = "", web: Optional[Toile] = None,
            say: Callable[[str], None] = print) -> int:
    """Saisie masquée de la clé d'une source : vérifiée auprès du site, puis
    rangée dans .env ; sa pause est levée."""
    source, web = WITH_KEY[sid], web or Toile()
    say(f"Votre clé pour « {source.name} ». Rien ne s'affiche pendant la saisie : collez-la, puis Entrée.")
    if not config.enter_key(source.key, "Clé : ", "son site", lambda k: check(sid, k, web.get, web.post), ask, env_path, say):
        return 1
    web.resume(sid)
    say("Clé vérifiée et rangée sur ce PC (.env) : le bot s'en sert dès la prochaine question.")
    return 0


def render(rows: Sequence[Mapping[str, Any]]) -> str:
    """L'état de chaque source, et ce qui n'est pas lu, pour le terminal."""
    lines = [f"  {'○' if r['why_not'] else '●'} {FAMILIES[r['family']]:<22} {r['name']:<28} {r['used']:>3} / {r['day']} aujourd'hui"
             + (f" ; {r['why_not']}" if r["why_not"] else "") for r in rows]
    return "\n".join(["Sources publiques interrogées par le bot :", *lines, "", "Pas lues :",
                      *(f"  {who} : {why}" for who, why in CLOSED.items())])


def main(argv: Optional[Sequence[str]] = None, web: Optional[Toile] = None) -> int:
    """`toile`, `toile cle [marginalia]`, `toile chercher <mots>`."""
    v29.ensure_utf8_stdio()
    ap = argparse.ArgumentParser(prog="toile", description="Sources publiques que le bot interroge pour répondre")
    ap.add_argument("action", nargs="?", default="etat", choices=("etat", "cle", "chercher"))
    ap.add_argument("mots", nargs="*")
    a = ap.parse_args(list(argv) if argv is not None else None)
    web, words = web or Toile(), " ".join(a.mots)
    if a.action == "cle":
        if words and words not in WITH_KEY:
            print("Clés possibles : " + ", ".join(WITH_KEY))
            return 2
        return set_key(words or "ollama", web=web)
    if a.action == "etat" or not words:
        print(render(web.rows()))
        return 0
    for s in SOURCES:
        print(f"\n{s.name}")
        try:
            for x in web.search(s.id, Terms(words, words))[:4]:
                about = ", ".join(t for t in (x["who"], jour(x["at"]) if len(x["at"]) == 10 else x["at"]) if t)
                print(f"  - {x['title'][:110]}{f' ({about})' if about else ''}\n    {x['url']}")
        except Unavailable as e:
            print(f"  ({e})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
