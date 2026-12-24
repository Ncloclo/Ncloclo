"""Page « Vidéos » du panneau (panel/videos.py) : recherche, lien collé, moments
clés, et la clé qui ne sort jamais du PC ; sans réseau."""

import json

import pytest

from panel import server as ps
from panel import videos as pv
from trendguard import youtube


def test_a_search_shows_the_moments_that_answer():
    desk = pv.demo_desk()
    got = desk.search({"q": "placer un stop"})
    first, _second, elsewhere = got["videos"]
    assert first["matches"] == [{"t": 80, "label": "Où placer le stop"}] and first["why_not"] == ""
    assert "que sur YouTube" in elsewhere["why_not"] and got["left"] == 99
    assert desk.search({"q": "introuvable"})["videos"] == []
    with pytest.raises(ValueError, match="Écrivez"):
        desk.search({"q": " "})


def test_a_link_opens_at_its_moment_and_costs_nothing():
    desk = pv.demo_desk()
    got = desk.search({"q": f"https://youtu.be/{youtube.SAMPLE}?t=75"})
    assert got["link"] and got["left"] == 100 and got["videos"][0]["start"] == 75
    with pytest.raises(ValueError, match="privée ou supprimée"):
        desk.search({"q": "https://youtu.be/abcdefghijk"})
    without = pv.VideoDesk(youtube.Client("", {}), pv.Moments(""))        # sans clé : elle se lit quand même
    assert without.search({"q": f"https://youtu.be/{youtube.SAMPLE}"})["videos"][0]["id"] == youtube.SAMPLE
    assert without.view()["key"] is False


def test_moments_carry_the_title_of_their_video():
    desk = pv.demo_desk()
    assert desk.view()["moments"][0]["title"] == ""                        # pas encore lue : rien n'est demandé
    desk.search({"q": "stop"})
    view = desk.moment({"video": youtube.SAMPLE, "at": "3:05", "label": "Les frais"})
    assert [m["t"] for m in view["moments"]] == [185, 80] and view["moments"][0]["title"].startswith("Exemple")
    assert len(desk.moment({"remove": view["moments"][0]["id"]})["moments"]) == 1


def test_the_page_never_receives_the_key(tmp_path):
    client = youtube.Client(str(tmp_path / "v"), {youtube.KEY: "cle-d-essai-youtube"}, pv._demo_answer)
    desk = pv.VideoDesk(client, pv.Moments(str(tmp_path / "v")))
    seen = json.dumps([desk.search({"q": "stop"}), desk.view()])
    assert "cle-d-essai-youtube" not in seen and desk.view()["key"] is True


def test_the_player_is_the_only_foreign_frame():
    assert "frame-src https://www.youtube-nocookie.com;" in ps.CSP and "script-src 'self';" in ps.CSP
    assert "img-src 'self' data: https://i.ytimg.com;" in ps.CSP
    assert ps.POST_ACTIONS["/api/videos/search"] == "ANALYZE" and ps.POST_ACTIONS["/api/videos/moment"] == "TEACH_BOT"
