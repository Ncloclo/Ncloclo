"""Le réseau de DeepMind sur ce PC (trendguard/sens.py) : ses fichiers sont
exactement ceux qui ont été essayés, ou rien n'est gardé ; il lit dans l'ordre
demandé et rend sa mémoire. Le vrai réseau n'est jamais ouvert ici."""

import hashlib
import io
import sys
import types

import numpy as np
import pytest

from trendguard import sens, systeme

BODIES = {"tokenizer.json": b"des mots", "model_quantized.onnx": b"un plan", "model_quantized.onnx_data": b"des nombres" * 50}


@pytest.fixture
def small(monkeypatch):
    """Trois petits fichiers à la place des vrais (346 Mo)."""
    monkeypatch.setattr(sens, "FILES", {n: sens.File(f.path, len(BODIES[n]), hashlib.sha256(BODIES[n]).hexdigest())
                                        for n, f in sens.FILES.items()})
    monkeypatch.setattr(sens.importlib.util, "find_spec", lambda name: object())


def site(bodies, asked):
    def opener(request, timeout):
        asked.append(request.full_url)
        body = bodies[request.full_url.rsplit("/", 1)[1]]
        if isinstance(body, Exception):
            raise body
        return io.BytesIO(body)
    return opener


def test_only_the_files_that_were_tried_are_kept(tmp_path, small):
    folder, asked, said = str(tmp_path / "reseau"), [], []
    assert "installer" in sens.missing(folder)
    changed = {**BODIES, "model_quantized.onnx_data": b"autre chose" * 50}      # même taille, autre contenu
    assert sens.install(said.append, folder, site(changed, asked)) is False
    assert "différent" in said[-1] and sens.missing(folder)
    assert sorted(p.name for p in (tmp_path / "reseau").iterdir()) == ["model_quantized.onnx", "tokenizer.json"]     # aucun reste
    asked.clear()
    assert sens.install(said.append, folder, site(BODIES, asked)) is True and sens.missing(folder) == ""
    assert [u.rsplit("/", 1)[1] for u in asked] == ["model_quantized.onnx_data"]          # ce qui était arrivé n'est pas redemandé
    parts = []
    assert sens.install(said.append, str(tmp_path / "autre"), site(BODIES, asked), parts.append) and parts == sorted(parts) and parts[-1] == 1.0
    assert all(u.startswith(sens.REPO) for u in asked)


def test_a_cut_line_is_said_and_leaves_nothing(tmp_path, small):
    said = []
    assert sens.install(said.append, str(tmp_path), site({**BODIES, "tokenizer.json": TimeoutError()}, [])) is False
    assert said[-1].startswith("tokenizer.json : ") and "Error" not in said[-1] and not list(tmp_path.iterdir())
    too_long = {**BODIES, "tokenizer.json": BODIES["tokenizer.json"] + b"x" * 10}
    assert sens.install(said.append, str(tmp_path), site(too_long, [])) is False and not list(tmp_path.iterdir())


def test_the_published_version_is_frozen():
    """Une adresse qui suivrait la dernière version laisserait changer le
    réseau sans que personne ne l'ait essayé."""
    assert sens.REPO.startswith("https://huggingface.co/") and "/resolve/main/" not in sens.REPO
    assert all(len(f.sha256) == 64 and f.size > 0 for f in sens.FILES.values())


@pytest.fixture
def engine(monkeypatch):
    """Un faux moteur : un texte vaut la somme de ses jetons, un jeton par
    lettre. `runs` : la taille de chaque lecture."""
    seen = types.SimpleNamespace(runs=[], loads=0)

    class Words:
        @staticmethod
        def from_file(path):
            return Words()

        def enable_truncation(self, longest):
            self.longest = longest

        def no_padding(self):
            pass

        def encode(self, text):
            return types.SimpleNamespace(ids=[ord(c) for c in text][:self.longest])

    class Net:
        def __init__(self, path, options, providers):
            seen.loads += 1

        def get_inputs(self):
            return [types.SimpleNamespace(name="input_ids", shape=["b", "n"]),
                    types.SimpleNamespace(name="image_features", shape=[0, 512])]

        def run(self, names, feed):
            assert names == ["sentence_embedding"] and feed["image_features"].shape == (0, 512)
            ids, mask = feed["input_ids"], feed["attention_mask"]
            seen.runs.append(ids.shape)
            assert ((ids > 0) == (mask == 1)).all()                               # le remplissage est signalé comme tel
            out = np.zeros((len(ids), sens.DIM), dtype=np.float32)
            out[:, 0], out[:, 1] = ids.sum(axis=1), 1000
            return [out]

    fake = types.SimpleNamespace(SessionOptions=types.SimpleNamespace, InferenceSession=Net)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    monkeypatch.setitem(sys.modules, "tokenizers", types.SimpleNamespace(Tokenizer=Words))
    return seen


def test_texts_come_back_in_their_order_and_the_memory_is_given_back(engine, monkeypatch):
    reader = sens.Reader("ici", idle=600)
    texts = ["a" * 40, "b", "c" * 20, "d" * 3, "e" * 900]
    got = reader(texts, batch=2)
    assert got.shape == (5, sens.DIM) and np.allclose(np.linalg.norm(got, axis=1), 1)
    order = [min(len(t), sens.LONGEST) * ord(t[0]) for t in texts]
    assert np.argsort(got[:, 0] / got[:, 1]).tolist() == np.argsort(order).tolist()
    assert max(n for _rows, n in engine.runs) == sens.LONGEST and engine.runs[0][1] <= 3       # les courts ensemble, un long coupé
    reader(["encore"])
    assert engine.loads == 1
    monkeypatch.setattr(systeme, "pc_resources", lambda: {"ram_free": 0.1})
    assert reader.why() == ""                                                    # déjà chargé : il n'a plus rien à demander au PC
    reader.release()
    assert reader._net is None
    reader(["après"])
    assert engine.loads == 2
    reader._timer.cancel()


def test_a_full_memory_is_a_reason_to_wait(monkeypatch, tmp_path, small):
    for name, body in BODIES.items():
        (tmp_path / name).write_bytes(body)
    reader = sens.Reader(str(tmp_path))
    for free, why in ((0.3, "la mémoire du PC est presque pleine"), (2.0, ""), (None, "")):
        monkeypatch.setattr(systeme, "pc_resources", lambda free=free: {"ram_free": free})
        assert reader.why() == why


def test_without_its_tools_it_says_what_to_install(monkeypatch, tmp_path):
    monkeypatch.setattr(sens.importlib.util, "find_spec", lambda name: None if name == "tokenizers" else object())
    assert sens.missing(str(tmp_path)).startswith("tokenizers à installer")
