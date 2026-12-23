"""Le modèle local, écouté au fil de sa réponse (trendguard/modele_local.py) :
rien de ce qu'il a écrit n'est perdu, sa réponse est bornée, et la
conversation passe avant les lectures de fond. Aucun modèle n'est appelé."""

import contextlib
import io
import json
import threading
import urllib.error

import pytest

from trendguard import market_watch as mw
from trendguard import modele_local as ml
from trendguard import modeles

URL = "http://127.0.0.1:11434/v1/chat/completions"


def piece(text="", end=None, **more):
    return ("data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": end}], **more}) + "\n").encode()


def server(*rows, sent=None):
    """Un faux serveur : les lignes d'une réponse, une à une."""
    def opener(req, timeout=0):
        if sent is not None:
            sent.append((req.full_url, json.loads(req.data), timeout))
        return contextlib.nullcontext(iter(rows))
    return opener


def ticks(*values):
    left = list(values)
    return lambda: left.pop(0) if len(left) > 1 else left[0]


# ---------- Écouter ----------

def test_a_whole_answer_arrives_word_by_word_with_its_length():
    sent = []
    usage = ("data: " + json.dumps({"choices": [], "usage": {"prompt_tokens": 90, "completion_tokens": 12}}) + "\n").encode()
    got = ml.listen(URL, {"model": "m", "max_tokens": 50}, 30, server(
        b": commentaire\n", b"\n", piece("Bon"), piece("jour"), piece("", "stop"), usage, b"data: [DONE]\n", sent=sent))
    assert got == ("Bonjour", (90, 12), True)
    url, body, timeout = sent[0]
    assert url == URL and timeout == 30 and body["stream"] is True and body["max_tokens"] == 50


def test_past_the_deadline_what_is_written_is_kept():
    text, tokens, whole = ml.listen(URL, {}, 10, server(piece("trois "), piece("règles "), piece("sur quatre")),
                                    clock=ticks(0, 5, 11))
    assert text == "trois règles " and tokens == (None, None) and not whole

    def silent():
        yield piece("début")
        raise TimeoutError("timed out")                                        # plus rien n'arrive
    assert ml.listen(URL, {}, 10, lambda req, timeout: contextlib.nullcontext(silent()))[0] == "début"
    with pytest.raises(TimeoutError):                                          # rien du tout : un vrai délai dépassé
        ml.listen(URL, {}, 10, server(piece("")), clock=ticks(0, 11))


def test_a_refused_request_and_a_server_error_are_said():
    def refuse(req, timeout):
        raise urllib.error.HTTPError(URL, 404, "x", {}, io.BytesIO(b"model not found"))
    with pytest.raises(mw.HttpError, match="model not found"):
        ml.listen(URL, {}, 10, refuse)
    with pytest.raises(RuntimeError, match="plus de mémoire"):
        ml.listen(URL, {}, 10, server(b'data: {"error": "plus de m\\u00e9moire"}\n'))


# ---------- Rachelle d'abord ----------

def test_a_background_reading_gives_way_to_the_conversation_then_starts_again():
    rounds, inside, over = [], threading.Event(), threading.Event()

    def talk():
        with ml.conversation():
            inside.set()
            over.wait(10)

    def opener(req, timeout):
        rounds.append(1)
        if len(rounds) == 1:                                                   # la conversation arrive pendant la lecture
            threading.Thread(target=talk, daemon=True).start()
            inside.wait(10)
            threading.Timer(0.05, over.set).start()
        return contextlib.nullcontext(iter([piece("réponse entière"), piece("", "stop")]))
    assert ml.background(URL, {}, 10, opener) == ("réponse entière", (None, None), True)
    assert len(rounds) == 2 and ml._TALKS == [0]
    with pytest.raises(ml.Interrupted):
        ml.listen(URL, {}, 10, server(piece("x")), leave=lambda: True)


def test_the_conversation_is_over_even_after_an_error():
    with pytest.raises(ValueError):
        with ml.conversation():
            assert ml._TALKS == [1]
            raise ValueError("panne")
    assert ml._TALKS == [0]


# ---------- Se reposer ----------

def test_the_model_rests_after_readings_lost_at_the_deadline_until_it_answers(tmp_path):
    """Une heure après une lecture perdue, deux après deux de suite, six au
    plus ; un échec immédiat ne compte pas, une réponse y met fin."""
    env, now = {"TG_LLM_DB": str(tmp_path / "llm.db")}, 1_000_000.0
    assert ml.resting(env, now) == 0.0                                         # aucune trace encore
    trace = modeles.Ledger(env["TG_LLM_DB"])

    def call(at, ok, seconds, provider="local"):
        trace.record("atelier", provider, "m", ("atelier.comprendre", "1.0.0"), "LOCAL_ONLY", ok, seconds * 1000,
                     "" if ok else "délai dépassé", at=at)
    call(now, False, 300)
    assert ml.resting(env, now + 60) == now + 3600 and ml.resting(env, now + 3601) == 0.0
    call(now + 4000, False, 2)                                                 # Ollama fermé : refus immédiat
    call(now + 4000, False, 300, "claude")                                     # une autre IA
    assert ml.resting(env, now + 4001) == 0.0
    call(now + 5000, False, 300)
    assert ml.resting(env, now + 5001) == now + 5000 + 2 * 3600
    for k in range(4):
        call(now + 9000 + k, False, 300)
    assert ml.resting(env, now + 9010) == now + 9003 + ml.REST_MAX
    call(now + 9020, True, 280)
    assert ml.resting(env, now + 9021) == 0.0
    trace.close()


# ---------- Raccommoder ----------

def test_a_cut_answer_is_closed_after_its_last_whole_element():
    whole = {"entree": [{"type": "cassure", "params": {"jours": 20}}], "sortie": []}
    assert ml.mended("Voici : " + json.dumps(whole) + " fin") == (whole, True)
    cut = '{"entree": [{"type": "cassure", "params": {"jours": 20}}, {"type": "rsi_sous", "params": {"jou'
    assert ml.mended(cut) == ({"entree": [{"type": "cassure", "params": {"jours": 20}}, {"type": "rsi_sous"}]}, False)
    assert ml.mended('{"a": "une } dans \\"le\\" texte", "b": [1, 2') == ({"a": 'une } dans "le" texte', "b": [1]}, False)
    for text in ("", "pas de JSON", "[1, 2]", '{"a', "{}}{"):
        got, ok = ml.mended(text)
        assert not got and (not ok or got == {}), text


def test_a_cut_answer_is_marked_and_an_unreadable_one_is_none(monkeypatch):
    env = {"TG_LLM_LOCAL_URL": URL, "TG_LLM_LOCAL_CONTEXT": "512"}
    seen = []

    def run(purpose, prompt, text, call, env=None, base_privacy="", models=None, verify=None):
        seen.append((purpose, prompt[0], base_privacy, [m.kind for m in models], len(text)))
        text, _tokens = call(models[0])
        return modeles.Execution(not verify(text), text)
    monkeypatch.setattr(modeles, "execute", run)
    answers = iter(['{"a": 1, "b": 2}', '{"a": 1, "b": [1, 2', "je ne sais pas"])
    bodies = []

    def background(url, body, timeout=0):
        bodies.append(body)
        return next(answers), (None, None), True
    monkeypatch.setattr(ml, "background", background)
    assert ml.local_json(env, "essai", "consigne", "x" * 5000, 120) == {"a": 1, "b": 2}
    assert ml.local_json(env, "essai", "consigne", "court") == {"a": 1, "b": [1], ml.CUT: True}
    assert ml.local_json(env, "essai", "consigne", "court") is None
    assert seen[0] == ("atelier", "essai", "LOCAL_ONLY", ["LOCAL"], int(512 * modeles.CHARS_PER_TOKEN * ml.SHARE))
    assert bodies[0]["max_tokens"] == 120 and bodies[1]["max_tokens"] == ml.ANSWER
    assert bodies[0]["reasoning_effort"] == "none" and bodies[0]["response_format"] == {"type": "json_object"}
    assert ml.local_json({}, "essai", "consigne", "x") is None                 # pas de modèle local : rien ne part
    assert ml.local_json({"TG_LLM_LOCAL_URL": "https://api.example.com/v1"}, "essai", "consigne", "x") is None
