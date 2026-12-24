"""L'œil de l'étude (trendguard/etude_oeil.py, figures.py) et son carnet
(etude_carnet.py) : les images d'une vidéo, les figures d'un document, une
image seule ; ce qui est déjà lu n'est jamais relu. FFmpeg, RapidOCR et le
modèle de vision sont remplacés : rien ne part sur le réseau."""

import io
import json
import re
import subprocess
import zipfile
from types import SimpleNamespace

import numpy as np
import pytest

from trendguard import documents as doc
from trendguard import etude_carnet, etude_oeil, figures
from trendguard import etude_lecture as lecture

W, H = figures.VIEW
ALL = {"ffmpeg": True, "ocr": True, "vision": True, "vision_model": "oeil-essai"}


def view(kind, noise=0):
    """Une petite image grise : un motif par genre de vue."""
    rng = np.random.default_rng(kind)
    base = rng.integers(0, 255, (H, W)).astype(np.float32)
    return np.clip(base + noise, 0, 255)


PLAIN = np.zeros((H, W), np.float32)


# ---------- Les images d'une vidéo ----------

def test_each_view_is_taken_once_starting_where_a_rule_is_said():
    times = [float(10 * k) for k in range(12)]
    kinds = [1, 1, 2, 2, 2, 3, 1, 1, 4, 4, 2, 1]                                # le présentateur (1) revient
    small = np.stack([view(k, noise=j % 2) for j, k in enumerate(kinds)])
    got = figures.choose(times, small, [])
    assert len(got) == 4 and {kinds[int(t // 10)] for t in got} == {1, 2, 3, 4}  # chaque vue, une seule fois
    said = figures.choose(times, small, [33.0])
    assert 40.0 in said and len(said) == 4                                      # l'image qui suit les mots de la règle
    assert figures.choose(times, np.stack([PLAIN] * 12), [33.0]) == []           # écran noir : rien à lire
    assert figures.choose([], np.zeros((0, H, W), np.float32), []) == []
    assert figures.choose(times, small, [500.0])[-1] == 110.0                   # règle dite à la toute fin
    many = np.stack([view(k) for k in range(60)])
    assert len(figures.choose([float(k) for k in range(60)], many, [float(k) for k in range(60)])) == figures.MAX_FRAMES


def test_the_ffmpeg_commands_stay_on_this_pc():
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        if "-skip_frame" in cmd:
            raw = b"".join(view(k).astype(np.uint8).tobytes() for k in (1, 2, 3))
            err = "\n".join(f"[Parsed_showinfo] n:{k} pts:{k} pts_time:{t} pos:1" for k, t in enumerate((0, 4.5, 61.25)))
            return SimpleNamespace(stdout=raw + b"reste", stderr=err.encode())
        if "-ss" in cmd:
            return SimpleNamespace(stdout=b"\xff\xd8jpeg", stderr=b"")
        return SimpleNamespace(stdout="", stderr="  Duration: 00:12:34.56, start: 0.000000, bitrate: 1 kb/s")
    times, small = figures.views("v.mp4", run)
    assert times == [0.0, 4.5, 61.25] and small.shape == (3, H, W) and np.array_equal(small[1], view(2).astype(np.uint8))
    assert figures.video_duration("v.mp4", run) == pytest.approx(754.56)
    assert figures.grab("v.mp4", 61.3, run) == b"\xff\xd8jpeg"
    cmd = calls[-1]
    assert cmd[0] == "ffmpeg" and cmd[cmd.index("-ss") + 1] == "61.300" and cmd[cmd.index("-frames:v") + 1] == "1"
    assert not any("://" in part for c in calls for part in c)                  # rien ne part sur le réseau
    silent = lambda *a, **k: SimpleNamespace(stdout=None, stderr=None)          # noqa: E731
    assert figures.video_duration("v.mp4", silent) is None and figures.grab("v.mp4", 1.0, silent) == b""
    assert figures.views("v.mp4", silent)[0] == []


def test_a_video_without_key_frames_is_read_at_regular_times():
    assert figures.frame_times(0.0) == [] and figures.frame_times(5.0) == [2.5]
    at = figures.frame_times(600.0)
    assert len(at) == 30 and at[0] == 10.0 and at[1] - at[0] == figures.FRAME_GAP
    assert len(figures.frame_times(36000.0)) == figures.MAX_FRAMES
    assert lecture.stamp_of(3725.9) == "01:02:05" and lecture.seconds("01:02:05") == 3725.0


# ---------- L'œil ----------

def make(tmp_path, monkeypatch, have=None, ocr=None, vision=None, run=None):
    """Un œil d'essai : `ocr(octets)`, `vision(octets)` et FFmpeg simulés."""
    monkeypatch.setattr(etude_oeil.documents, "tools", lambda env=None: dict(ALL, **(have or {})))
    monkeypatch.setattr(etude_oeil.documents, "ocr_text", lambda source: (ocr or (lambda b: ""))(source))
    monkeypatch.setattr(etude_oeil.documents, "vision_text",
                        lambda source, env, post, prompt: (vision or (lambda b: ""))(source))
    said, notes = [], []
    eye = etude_oeil.Eye({}, etude_carnet.Notebook(str(tmp_path / "etude" / "x.lecture.json")), said.append, notes,
                         run or (lambda *a, **k: SimpleNamespace(stdout=b"", stderr=b"")))
    return eye, said, notes


def test_the_frames_of_a_video_or_why_there_are_none(tmp_path, monkeypatch):
    def run(cmd, **kw):
        if "-skip_frame" in cmd:
            raise subprocess.TimeoutExpired(cmd, 1)                             # images clés illisibles
        if "-ss" in cmd:
            t = float(cmd[cmd.index("-ss") + 1])
            return SimpleNamespace(stdout=b"" if t < 20 else f"image {t}".encode(), stderr=b"")
        return SimpleNamespace(stdout="", stderr="Duration: 00:01:00.00")
    eye, said, _notes = make(tmp_path, monkeypatch, run=run)
    shots = eye.video("v.mp4", [])
    assert [s.stamp for s in shots] == ["00:00:30", "00:00:50"] and shots[0].where == "image 00:00:30"
    assert said == ["recherche des vues différentes"]
    eye.run = lambda *a, **k: SimpleNamespace(stdout=b"", stderr=b"")
    with pytest.raises(etude_oeil.NoImages, match="aucune image lisible"):
        eye.video("v.mp4", [])
    eye, _said, _notes = make(tmp_path, monkeypatch, have={"ffmpeg": False})
    with pytest.raises(etude_oeil.NoImages, match="FFmpeg absent"):
        eye.video("v.mp4", [])


def test_the_text_on_screen_is_read_once_and_a_broken_image_stops_nothing(tmp_path, monkeypatch):
    texts = {b"a": "Buy above EMA 200\nStop: 2 ATR", b"b": "Buy above EMA 200\nTake profit 3R", b"d": ""}
    read = []

    def ocr(data):
        read.append(data)
        if data == b"c":
            raise OSError("image abîmée")
        return texts[data]
    eye, said, notes = make(tmp_path, monkeypatch, ocr=ocr)
    shots = [etude_oeil.Shot(d, stamp=f"00:00:{10 * k:02d}") for k, d in enumerate((b"a", b"b", b"c", b"d"), 1)]
    known = {"buy above ema 200"}                                               # déjà dit à voix haute
    lines = eye.read(shots, known)
    assert [(x.text, x.source, x.stamp) for x in lines] == [("Stop: 2 ATR", "écran", "00:00:10"),
                                                            ("Take profit 3R", "écran", "00:00:20")]
    assert notes == ["image 00:00:30 illisible : OSError"] and said[-1] == "image 4 sur 4"
    again, _s, _n = make(tmp_path, monkeypatch, ocr=lambda b: read.append(b"relu") or "")
    again.read([etude_oeil.Shot(d) for d in (b"a", b"b")], set())
    assert b"relu" not in read and again.book.reused == 2                       # le carnet évite de relire
    eye, _said, notes = make(tmp_path, monkeypatch, have={"ocr": False})
    assert eye.read(shots, set()) == [] and "RapidOCR absent" in notes[0]


def test_the_vision_model_describes_only_the_most_telling_images(tmp_path, monkeypatch):
    seen = []

    def vision(data):
        seen.append(data)
        if data == b"3":
            raise TimeoutError("trop lent")
        return "" if data == b"4" else "Moyenne mobile 200 en rouge, RSI 14 en bas."
    shots = [etude_oeil.Shot(str(k).encode(), stamp=lecture.stamp_of(60.0 * k), text=t) for k, t in enumerate(
        ("", "Bonjour", "RSI 14 stop loss moyenne mobile 200", "", "RSI"))]
    picked = etude_oeil.telling(shots, [175.0])                                 # une règle dite juste avant l'image 3
    assert [s.data for s in picked] == [b"2", b"3", b"4"]                       # dans l'ordre de la vidéo
    assert etude_oeil.telling([etude_oeil.Shot(b"x", stamp="00:00:01")], []) == []     # le présentateur : rien à lire
    eye, said, notes = make(tmp_path, monkeypatch, vision=vision)
    lines = eye.describe(shots, [175.0], set())
    assert seen == [b"2", b"3", b"4"] and all(x.source == "vision" for x in lines)
    assert [x.stamp for x in lines] == ["00:02:00"] * len(lines) and "RSI 14" in lines[-1].text
    assert notes == ["image 00:03:00 non décrite : délai dépassé"] and "environ trois minutes" in said[0]
    eye.describe(shots, [175.0], set())
    assert seen == [b"2", b"3", b"4", b"3", b"4"]                               # réponses gardées ; les autres redemandées
    eye, _said, _notes = make(tmp_path, monkeypatch, have={"vision": False})
    assert eye.describe(shots, [], set()) == []


def test_a_picture_and_the_figures_of_a_document(tmp_path, monkeypatch):
    image = pytest.importorskip("PIL.Image", reason="Pillow n'est pas installé")
    rng = np.random.default_rng(1)

    def png(w, h):
        out = io.BytesIO()
        image.fromarray(rng.integers(0, 255, (h, w, 3), np.uint8)).save(out, "PNG")
        return out.getvalue()
    eye, said, notes = make(tmp_path, monkeypatch)
    path = tmp_path / "capture.png"
    path.write_bytes(png(1600, 900))
    shot = eye.picture(str(path))[0]
    assert shot.where == "image" and image.open(io.BytesIO(shot.data)).size == (etude_oeil.VISION_SIDE, 720)
    path.write_bytes(b"pas une image")
    assert eye.picture(str(path))[0].data == b"pas une image"
    word = tmp_path / "cours.docx"
    with zipfile.ZipFile(word, "w") as z:
        z.writestr("word/document.xml", "<x/>")
        z.writestr("word/media/image1.png", png(40, 40))                        # un logo
        same = png(700, 400)
        z.writestr("word/media/image2.png", same)
        z.writestr("word/media/image3.png", same)                               # la même image, deux fois
        for k in range(4, 4 + etude_oeil.MAX_FIGURES):
            z.writestr(f"word/media/image{k}.png", png(600 + 10 * k, 420))
    shots = eye.document(str(word), "document", "texte")
    assert len(shots) == etude_oeil.MAX_FIGURES and shots[0].place.startswith("figure ") and shots[0].stamp == ""
    assert notes == ["1 figure(s) non regardée(s) : les 12 plus grandes seulement."] and said[-1] == "recherche des figures"
    empty = tmp_path / "vide.docx"
    with zipfile.ZipFile(empty, "w") as z:
        z.writestr("word/document.xml", "<x/>")
    with pytest.raises(etude_oeil.NoImages, match="aucune figure"):
        eye.document(str(empty), "document", "texte")
    monkeypatch.setattr(etude_oeil.documents, "has_module", lambda name: False)
    with pytest.raises(etude_oeil.NoImages, match="Pillow absent"):
        eye.document(str(word), "document", "texte")


def test_a_scanned_book_is_not_read_twice(tmp_path, monkeypatch):
    asked = []
    monkeypatch.setattr(etude_oeil.documents, "has_module", lambda name: True)
    monkeypatch.setattr(etude_oeil.figures, "of", lambda path, kind, limit, skip: asked.append(skip) or (
        [figures.Figure("page 9", b"png", 800, 600)], 0))
    eye, _said, _notes = make(tmp_path, monkeypatch)
    book = "\n".join(f"[page {n}, scannée]\nmots" for n in range(1, 9)) + "\n[page 9]\nmots"
    assert eye.document("livre.pdf", "pdf", book)[0].place == "page 9" and asked[-1] == frozenset(range(1, 9))
    mixed = "\n".join(f"[page {n}]\nmots" for n in range(1, 9)) + "\n[page 9, scannée]\nmots"
    eye.document("cours.pdf", "pdf", mixed)
    assert asked[-1] == frozenset()                                             # une page sans texte est une figure


# ---------- Le carnet ----------

def test_the_notebook_resumes_a_study_and_never_keeps_a_silence(tmp_path):
    path = str(tmp_path / "strategies" / ("a" * 12 + etude_carnet.SUFFIX))
    book, calls = etude_carnet.Notebook(path), []

    def answer(value):
        def run():
            calls.append(value)
            return value
        return run
    assert book.once("analyste v1", "passage", answer({"entree": []})) == {"entree": []}
    assert book.once("analyste v1", "passage", answer({"autre": 1})) == {"entree": []} and book.reused == 1
    assert book.once("analyste v2", "passage", answer({"autre": 1})) == {"autre": 1}      # autre invite : relu
    assert book.once("analyste v1", "autre passage", answer(None)) is None
    assert book.once("analyste v1", "autre passage", answer({"b": 2})) == {"b": 2}        # un silence est redemandé
    later = etude_carnet.Notebook(path)                                                    # panneau relancé
    assert later.once("analyste v1", "passage", answer({"c": 3})) == {"entree": []}
    assert calls == [{"entree": []}, {"autre": 1}, None, {"b": 2}]
    raw = (tmp_path / "strategies" / ("a" * 12 + etude_carnet.SUFFIX)).read_text(encoding="utf-8")
    assert "passage" not in raw and len(json.loads(raw)["pages"]) == 3                     # des empreintes, pas le texte
    broken = etude_carnet.Notebook(str(tmp_path / "b.json"))
    (tmp_path / "b.json").write_text('{"pages": 3}', encoding="utf-8")
    assert broken.once("x", b"octets", answer("lu")) == "lu"


def test_the_vision_model_is_told_not_to_invent():
    assert "N'invente rien" in etude_oeil.VISION_PROMPT and not re.search(r"https?://", etude_oeil.VISION_PROMPT)
    assert doc.VISION_ANSWER >= 300                                             # une description entière tient
