"""YouTube (trendguard/youtube.py, videos.py) : liens, moments clés, compteur du
jour, règle des 30 jours, clé jamais montrée ; sans réseau."""

import json

import pytest

from trendguard import market_watch as mw
from trendguard import videos, youtube

VID, OTHER = "M7lc1UVf-VE", "abcdefghijk"
SECRET = "cle-d-essai-youtube"
TEXT = "Ma vidéo\n0:00 Introduction\n1:20 Où placer le stop\n3:05 Les frais\nEn direct à 18:30"


class Web:
    """YouTube, simulé : retient les adresses et les en-têtes demandés."""

    def __init__(self, ids=(VID,), fail=None):
        self.ids, self.fail, self.calls = list(ids), fail, []

    def __call__(self, url, timeout, headers):
        self.calls.append((url, headers))
        if self.fail:
            raise self.fail
        if "/search?" in url:
            return json.dumps({"items": [{"id": {"videoId": i}} for i in self.ids]}).encode()
        return json.dumps({"items": [
            {"id": i, "snippet": {"title": "T " + i, "channelTitle": "C", "publishedAt": "2026-12-01T00:00:00Z", "description": TEXT},
             "contentDetails": {"duration": "PT5M"}, "status": {"embeddable": i != OTHER}} for i in self.ids if i in url]}).encode()

    def searches(self):
        return sum("/search?" in u for u, _h in self.calls)


def client(tmp_path, web, now=None, key=SECRET):
    return youtube.Client(str(tmp_path / "v"), {youtube.KEY: key}, web, clock=now or (lambda: 1_798_000_000.0))


@pytest.mark.parametrize("text, found", [
    (f"https://youtu.be/{VID}?t=1m30s", (VID, 90)), (f"https://www.youtube.com/watch?v={VID}&t=75", (VID, 75)),
    (f"regarde youtube.com/shorts/{VID}", (VID, 0)), (f"https://www.youtube.com/watch?list=x&v={VID}", (VID, 0)),
    ("obligations", None), ("https://exemple.org/watch?v=" + VID, None), ("", None)])
def test_links(text, found):
    assert youtube.link(text) == found


@pytest.mark.parametrize("text, sec", [("1:02:03", 3723), ("75:30", 4530), ("1h30", 5400), ("2 min", 120), ("90", 90),
                                       ("1:75", None), ("bientôt", None), ("", None)])
def test_times(text, sec):
    assert youtube.seconds(text) == sec


def test_chapters_come_from_the_description():
    assert youtube.chapters(TEXT, 300) == [{"t": 0, "label": "Introduction"}, {"t": 80, "label": "Où placer le stop"},
                                           {"t": 185, "label": "Les frais"}]
    assert youtube.chapters("En direct à 18:30") == []
    assert youtube.matching(youtube.chapters(TEXT), "placer un stop") == [{"t": 80, "label": "Où placer le stop"}]
    assert [youtube.clock(x) for x in (75, 3723)] == ["1:15", "1:02:03"]


def test_a_search_is_counted_once_and_the_key_never_shows(tmp_path):
    web = Web([VID, OTHER])
    c = client(tmp_path, web)
    got = c.search("placer un stop")
    assert [v["id"] for v in got] == [VID, OTHER] and got[0]["seconds"] == 300 and len(got[0]["chapters"]) == 3
    c.search("placer un  stop")                                  # la même : gardée
    assert web.searches() == 1 and c.left() == 99
    assert all(SECRET not in u and h["X-Goog-Api-Key"] == SECRET for u, h in web.calls)
    assert SECRET not in (tmp_path / "v" / youtube.FILE).read_text(encoding="utf-8")
    assert youtube.why_not(got[0], "CI") == "" and "que sur YouTube" in youtube.why_not(got[1], "CI")


def test_each_reader_has_its_share_and_yours_is_kept(tmp_path):
    c = client(tmp_path, Web())
    for n in range(youtube.SHARES["rachelle"]):
        c.search(f"mot {n}", who="rachelle")
    with pytest.raises(youtube.Unavailable) as e:
        c.search("encore", who="rachelle")
    assert e.value.code == "part" and c.left() == 70
    c.search("pour moi")


def test_data_of_youtube_is_gone_after_thirty_days(tmp_path):
    at = [1_798_000_000.0]
    web = Web()
    c = client(tmp_path, web, now=lambda: at[0])
    c.search("stop")
    at[0] += youtube.FRESH + 1
    web.fail = OSError("réseau coupé")
    assert VID in c.videos([VID])                                # en panne : la fiche gardée sert encore…
    at[0] += youtube.KEPT
    with pytest.raises(youtube.Unavailable):
        c.videos([VID])                                          # … jamais au-delà de 30 jours
    c.tidy()
    assert VID not in (tmp_path / "v" / youtube.FILE).read_text(encoding="utf-8")


@pytest.mark.parametrize("status, said, code, words", [
    (400, "API key not valid", "refusee", "ne reconnaît pas"), (403, "has not been used in project", "refusee", "n'est pas activée"),
    (403, "Requests from referer <empty> are blocked.", "refusee", "sites web"), (403, "quotaExceeded", "quota", "quota"),
    (500, "panne", "panne", "ne répond pas")])
def test_refusals_say_what_to_do(tmp_path, status, said, code, words):
    c = client(tmp_path, Web(fail=mw.HttpError(status, said)))
    with pytest.raises(youtube.Unavailable) as e:
        c.search("stop")
    assert e.value.code == code and words in str(e.value) and SECRET not in str(e.value)
    assert code != "quota" or c.left() == 0


def test_without_a_key_nothing_leaves(tmp_path):
    web = Web()
    with pytest.raises(youtube.Unavailable, match="videos cle"):
        client(tmp_path, web, key="").search("stop")
    assert not web.calls


def test_the_key_is_checked_before_it_is_kept(tmp_path):
    env, said = tmp_path / ".env", []
    env.write_text("AUTRE=1\n", encoding="utf-8")
    assert videos.set_key(lambda _t: SECRET, str(env), lambda k: "YouTube ne reconnaît pas cette clé", said.append) == 1
    assert videos.set_key(lambda _t: "", str(env), lambda k: "", said.append) == 1
    assert env.read_text(encoding="utf-8") == "AUTRE=1\n"
    assert videos.set_key(lambda _t: f" {SECRET} ", str(env), lambda k: "", said.append) == 0
    assert f"{youtube.KEY}={SECRET}" in env.read_text(encoding="utf-8") and "AUTRE=1" in env.read_text(encoding="utf-8")
    assert SECRET not in "".join(said)


@pytest.mark.parametrize("root", ["", "v"])
def test_your_own_moments(tmp_path, root):
    m = videos.Moments(str(tmp_path / root) if root else "")
    a = m.add(VID, "3:15", " Où il place  le stop ")
    m.add(OTHER, "10", "Les frais")
    assert (a["t"], a["label"]) == (195, "Où il place le stop") and [x["t"] for x in m.all()] == [10, 195]
    assert [x["id"] for x in m.find("stops")] == [a["id"]]
    for bad in (("x", "1:00", "a"), (VID, "tôt", "a"), (VID, "1:00", " ")):
        with pytest.raises(ValueError):
            m.add(*bad)
    m.remove(a["id"])
    assert [x["label"] for x in m.all()] == ["Les frais"]
