"""La toile (trendguard/toile.py) : chaque source lue comme elle répond vraiment
(réponses relevées le 24/12/2026, raccourcies), ses compteurs, les pauses
qu'elle demande, sa clé jamais montrée ; sans réseau."""

import json
from urllib.parse import parse_qs, urlsplit

import pytest

from trendguard import config, cyber, toile
from trendguard.market_watch import HttpError
from trendguard.toile import Terms

NOON = 1_798_113_600.0                                    # 24/12/2026 12:00 UTC
SECRET = "cle-d-essai-recherche"
STOP = Terms("Trailing stop", "Trailing stop", "crypto")
LONG = "A trailing stop follows the price up and never comes back down."

RSS = """<rss><channel>
<item><title>Bitcoin : le stop suiveur expliqué - Les Echos</title><link>https://news.google.com/rss/articles/abc</link>
<pubDate>Wed, 23 Dec 2026 10:00:00 GMT</pubDate><source url="https://lesechos.fr">Les Echos</source></item>
</channel></rss>"""
ANSWERS = {
    "https://ollama.com/api/web_search": {"results": [{"title": "Trailing stop", "url": "https://exemple.org/stop", "content": LONG}]},
    "https://api2.marginalia-search.com/search": {"results": [
        {"title": "Stops", "url": "https://petit-site.org/stops", "description": LONG}]},
    "https://api.stackexchange.com/2.3/search/advanced": {"items": [{"question_id": 7, "title": "How does a trailing stop work?"}],
                                                         "quota_remaining": 290},
    "https://api.stackexchange.com/2.3/questions/7/answers": {"items": [
        {"question_id": 7, "answer_id": 70, "score": 12, "body": f"<p>{LONG}</p>", "owner": {"display_name": "Ana"},
         "creation_date": 1_700_000_000},
        {"question_id": 7, "answer_id": 71, "score": 3, "body": "<p>Another, less voted answer to the same question here.</p>"},
        {"question_id": 7, "answer_id": 72, "score": 0, "body": "<p>An answer that nobody found useful, whatever its length.</p>"}],
        "quota_remaining": 289},
    "https://hn.algolia.com/api/v1/search": {"hits": [
        {"objectID": "9", "story_title": "Show HN: a bot", "comment_text": f"I use one: <i>{LONG}</i>", "author": "paul",
         "created_at": "2025-03-04T01:02:03Z"}]},
    "https://mastodon.social/api/v1/timelines/tag/trailingstop": [
        {"content": f"<p>{LONG} <a href='#'>#trading</a></p>", "url": "https://mastodon.social/@zoe/1", "created_at": "2026-12-20T08:00:00Z",
         "account": {"acct": "zoe", "bot": False}},
        {"content": f"<p>{LONG} Buy my signals now.</p>", "url": "https://mastodon.social/@robot/2", "account": {"acct": "robot", "bot": True}}],
    "https://api.openalex.org/works": {"results": [
        {"display_name": "Stop-loss rules", "publication_year": 2014, "doi": "https://doi.org/10.1/x", "id": "https://openalex.org/W1",
         "abstract_inverted_index": {"stop": [1, 6], "The": [0], "rule": [2], "adds": [3], "value": [4], "when": [5], "follows": [7],
                                     "momentum": [8]}}]},
    "https://api.crossref.org/works": {"message": {"items": [
        {"title": ["Trailing stops"], "DOI": "10.2/y", "abstract": f"<jats:p>{LONG}</jats:p>", "issued": {"date-parts": [[2019, 5]]}}]}},
}


class Web:
    """Internet, simulé : `answers` par adresse ; retient ce qui a été demandé."""

    def __init__(self, answers=None, fail=None):
        self.answers, self.fail, self.calls = {**ANSWERS, **(answers or {})}, fail, []

    def _answer(self, url, headers, body=None):
        self.calls.append((url, headers, body))
        if self.fail:
            raise self.fail
        return self.answers[url.split("?")[0]]

    def get(self, url, timeout, headers):
        if url.startswith("https://news.google.com/"):
            self.calls.append((url, headers, None))
            return RSS.encode()
        return json.dumps(self._answer(url, headers)).encode()

    def post(self, url, body, headers, timeout):
        return self._answer(url, headers, body)


class Clock:
    def __init__(self, now=NOON):
        self.now, self.slept = now, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += seconds


def client(tmp_path, web, clock=None, env=None, root="t"):
    clock = clock or Clock()
    return toile.Toile(str(tmp_path / root) if root else "", {"OLLAMA_API_KEY": SECRET} if env is None else env,
                       web.get, web.post, clock, clock.sleep)


@pytest.mark.parametrize("sid, title, text, url, who, at", [
    ("ollama", "Trailing stop", LONG, "https://exemple.org/stop", "", ""),
    ("marginalia", "Stops", LONG, "https://petit-site.org/stops", "", ""),
    ("google", "Bitcoin : le stop suiveur expliqué", "Bitcoin : le stop suiveur expliqué", "https://news.google.com/rss/articles/abc",
     "Les Echos", "2026-12-23"),
    ("hackernews", "Show HN: a bot", f"I use one: {LONG}", "https://news.ycombinator.com/item?id=9", "paul", "2025-03-04"),
    ("mastodon", "#trailingstop", LONG, "https://mastodon.social/@zoe/1", "@zoe", "2026-12-20"),
    ("openalex", "Stop-loss rules", "The stop rule adds value when stop follows momentum", "https://doi.org/10.1/x", "", "2014"),
    ("crossref", "Trailing stops", LONG, "https://doi.org/10.2/y", "", "2019")])
def test_each_source_is_read_as_it_answers(tmp_path, sid, title, text, url, who, at):
    got = client(tmp_path, Web()).search(sid, STOP)
    assert got == [{"title": title, "text": text, "url": url, "who": who, "at": at}]


def test_a_forum_gives_its_most_voted_answer(tmp_path):
    web = Web()
    got = client(tmp_path, web).search("stackexchange", STOP)
    assert [(x["who"], x["text"], x["url"], x["at"]) for x in got] == [
        ("Ana", LONG, f"https://{site}.stackexchange.com/a/70", "2023-11-14") for site in ("bitcoin", "money")]
    asked = [parse_qs(urlsplit(u).query) for u, _h, _b in web.calls]
    assert [a["site"] for a in asked] == [["bitcoin"], ["bitcoin"], ["money"], ["money"]] and asked[0]["q"] == ["Trailing stop"]
    client(tmp_path, web := Web(), root="autre").search("stackexchange", STOP._replace(field="macro"))
    assert parse_qs(urlsplit(web.calls[0][0]).query)["site"] == ["economics"]


def test_only_search_words_leave_and_the_key_is_never_in_an_address_nor_on_disk(tmp_path):
    web = Web()
    c = client(tmp_path, web)
    for s in toile.SOURCES:
        c.search(s.id, STOP._replace(fr="Stop suiveur (à lire)"))
    for url, headers, body in web.calls:
        sent = url + json.dumps(body or {})
        assert SECRET not in sent and "TrendGuard" not in json.dumps(headers) and headers["User-Agent"] == toile.AGENT
        assert urlsplit(url).hostname in cyber.ALLOWLIST
    assert next(h for u, h, _b in web.calls if "ollama" in u)["Authorization"] == "Bearer " + SECRET
    assert next(b for u, _h, b in web.calls if "ollama" in u)["query"] == "Stop suiveur à lire"          # la langue de la réponse
    kept = (tmp_path / "t" / toile.FILE).read_text(encoding="utf-8")
    assert SECRET not in kept and "suiveur" not in kept                          # des compteurs, pas ce que vous cherchez


def test_the_same_search_costs_nothing_twice_a_day_and_the_counter_survives_a_restart(tmp_path):
    web, clock = Web(), Clock()
    c = client(tmp_path, web, clock)
    c.search("hackernews", STOP)[0]["title"] = "abîmé"
    assert c.search("hackernews", STOP._replace(en="TRAILING stop"))[0]["title"] == "Show HN: a bot" and len(web.calls) == 1
    again = client(tmp_path, web, clock)
    assert next(r for r in again.rows() if r["id"] == "hackernews")["used"] == 1
    clock.now += 86_400
    again.search("hackernews", STOP)
    assert len(web.calls) == 2 and next(r for r in again.rows() if r["id"] == "hackernews")["used"] == 1      # nouveau jour


def test_studies_leave_part_of_the_day_to_your_questions(tmp_path, monkeypatch):
    monkeypatch.setitem(toile.BY_ID, "crossref", toile.BY_ID["crossref"]._replace(day=3))
    monkeypatch.setitem(toile.SHARES, "atelier", 0.5)
    c = client(tmp_path, Web())
    for words in ("Trailing stop", "Moving average"):
        c.search("crossref", STOP._replace(en=words), "atelier")
    with pytest.raises(toile.Unavailable, match="part du jour faite") as e:
        c.search("crossref", STOP._replace(en="Bond yield"), "atelier")
    assert e.value.code == "part" and c.search("crossref", STOP._replace(en="Bond yield"), "rachelle")


def test_a_thread_its_moderators_closed_is_not_read(tmp_path):
    hit = {"objectID": "9", "comment_text": LONG, "author": "x", "created_at": "2025-03-04T01:02:03Z"}
    hits = {"https://hn.algolia.com/api/v1/search": {"hits": [
        {**hit, "story_title": "[dead] Make money fast"}, {**hit, "story_title": "[flagged] My signals"}, {**hit, "story_title": "Trailing stops"}]}}
    assert [x["title"] for x in client(tmp_path, Web(hits)).search("hackernews", STOP)] == ["Trailing stops"]


def test_a_source_is_never_read_more_than_its_share_nor_too_fast(tmp_path, monkeypatch):
    web, clock = Web(), Clock()
    monkeypatch.setitem(toile.BY_ID, "crossref", toile.BY_ID["crossref"]._replace(day=2))
    c = client(tmp_path, web, clock)
    c.search("crossref", STOP)
    c.search("crossref", STOP._replace(en="Moving average"))
    assert clock.slept == [1.0]                                                   # une par seconde
    with pytest.raises(toile.Unavailable, match="lectures du jour faites"):
        c.search("crossref", STOP._replace(en="Bond yield"))
    assert len(web.calls) == 2


@pytest.mark.parametrize("fail, minutes, told", [
    (HttpError(429, "Too Many Requests"), 30, "pause demandée par le site"), (HttpError(503, "Busy"), 30, "pause demandée par le site"),
    (HttpError(403, "Forbidden"), 12 * 60, "pause demandée par le site"), (TimeoutError("timed out"), 0, "")])
def test_a_site_that_asks_for_a_break_gets_it(tmp_path, fail, minutes, told):
    clock = Clock()
    c = client(tmp_path, Web(fail=fail), clock)
    with pytest.raises(toile.Unavailable) as e:
        c.search("openalex", STOP)
    assert e.value.code == "panne" and "Traceback" not in str(e.value)
    back = client(tmp_path, web := Web(), clock)                                  # PC redémarré : la pause tient toujours
    assert back.why_not("openalex").startswith(told) and bool(back.why_not("openalex")) == bool(minutes)
    if minutes:
        with pytest.raises(toile.Unavailable) as e:
            back.search("openalex", STOP)
        assert e.value.code == "pause" and web.calls == []
        clock.now += minutes * 60 + 1
    assert back.search("openalex", STOP)


def test_backoff_and_an_empty_quota_are_honoured(tmp_path):
    clock, base = Clock(), "https://api.stackexchange.com/2.3/search/advanced"
    c = client(tmp_path, Web({base: {"items": [], "backoff": 10}}), clock)
    with pytest.raises(toile.Unavailable, match="pause"):                         # le deuxième site attend aussi
        c.search("stackexchange", STOP)
    clock.now += 11
    assert c.why_not("stackexchange") == ""
    empty = client(tmp_path, Web({base: {"items": [], "quota_remaining": 0}}), clock)
    with pytest.raises(toile.Unavailable, match="pause"):
        empty.search("stackexchange", STOP)
    assert "25/12/2026" in empty.why_not("stackexchange")                         # demain


def test_a_source_without_its_key_or_its_words_says_so(tmp_path):
    c = client(tmp_path, web := Web(), env={})
    with pytest.raises(toile.Unavailable, match=r"clé à saisir \(OLLAMA_API_KEY\)"):
        c.search("ollama", STOP)
    assert c.why_not("marginalia") == "" and c.search("marginalia", STOP)         # la sienne est commune
    assert web.calls[0][1]["API-Key"] == "public"
    with pytest.raises(toile.Unavailable, match="pas de nom anglais"):
        c.search("openalex", Terms("Stop suiveur"))
    with pytest.raises(toile.Unavailable, match="sujet trop long"):
        c.search("mastodon", Terms("Indice de force relative", "Relative strength index"))
    assert len(web.calls) == 1


def test_what_comes_back_is_a_clean_text_with_a_web_link_only():
    got = toile.find("<b>Titre</b>\n deux ", "<script>alert(1)</script><p>Un   texte</p>", "javascript:alert(1)", "<i>moi</i>")
    assert got == {"title": "Titre deux", "text": "Un texte", "url": "", "who": "moi", "at": ""}
    assert len(toile.find("t", "mot " * 5000, "https://exemple.org")["text"]) == toile.TEXT


def test_a_title_does_not_stick_to_the_sentence_below_it():
    """« … votre épargne Le Livret A reste utile » (Mastodon, 29/12/2026)."""
    said = "<p>Où placer votre épargne</p><p>Le Livret A reste utile,<br>même quand son taux baisse.</p>"
    assert toile.find("x", said, "https://a.b/1")["text"] == "Où placer votre épargne. Le Livret A reste utile, même quand son taux baisse."


def test_the_key_is_checked_before_it_is_kept_and_lifts_the_break(tmp_path):
    env, said, clock = tmp_path / ".env", [], Clock()
    refused = client(tmp_path, Web(fail=HttpError(401, "Unauthorized")), clock)
    with pytest.raises(toile.Unavailable) as e:
        refused.search("ollama", STOP)
    assert e.value.code == "refusee" and "OLLAMA_API_KEY" in str(e.value) and SECRET not in str(e.value)
    assert toile.set_key("ollama", lambda _t: SECRET, str(env), refused, said.append) == 1 and not env.exists()
    assert "clé refusée" in said[-1] and "pause" in refused.why_not("ollama")
    good = client(tmp_path, Web(), clock)
    assert toile.set_key("ollama", lambda _t: "", str(env), good, said.append) == 1 and not env.exists()
    assert toile.set_key("ollama", lambda _t: SECRET, str(env), good, said.append) == 0
    assert env.read_text(encoding="utf-8") == f"OLLAMA_API_KEY={SECRET}\n" and good.why_not("ollama") == ""
    assert SECRET not in "".join(said)


def test_the_command_shows_each_source_and_what_is_never_read(tmp_path, capsys):
    c = client(tmp_path, Web())
    assert toile.main([], c) == 0
    out = capsys.readouterr().out
    assert all(s.name in out for s in toile.SOURCES) and all(who in out for who in toile.CLOSED)
    assert toile.main(["chercher", "trailing", "stop"], c) == 0
    out = capsys.readouterr().out
    assert "https://doi.org/10.2/y" in out and "Les Echos, 23/12/2026" in out
    assert toile.main(["cle", "reddit"], c) == 2 and "ollama, marginalia" in capsys.readouterr().out


def test_every_source_is_declared():
    names = {s.key for s in toile.SOURCES if s.key}
    from trendguard import reglages
    known = {name for _title, group in reglages.SETTINGS for name in group}
    assert names <= known and {s.family for s in toile.SOURCES} == set(toile.FAMILIES)
    assert config.setting_now("OLLAMA_API_KEY", {"OLLAMA_API_KEY": " x "}) == "x"
