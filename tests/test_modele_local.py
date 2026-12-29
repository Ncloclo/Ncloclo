"""Le modèle local, écouté au fil de sa réponse (trendguard/modele_local.py) :
rien de ce qu'il a écrit n'est perdu, sa réponse est bornée, et la
conversation passe avant les lectures de fond. Aucun modèle n'est appelé."""

import contextlib
import http.client
import http.server
import json
import socket
import threading
import time

import pytest

from trendguard import market_watch as mw
from trendguard import modele_local as ml
from trendguard import modeles

URL = "http://127.0.0.1:11434/v1/chat/completions"
LISTENS = ml._listens                          # le vrai : les essais le remplacent (tests/conftest.py)


def piece(text="", end=None, **more):
    return ("data: " + json.dumps({"choices": [{"delta": {"content": text}, "finish_reason": end}], **more}) + "\n").encode()


def server(*rows, sent=None):
    """Un faux serveur : les lignes d'une réponse, une à une."""
    def opener(req, timeout=0):
        if sent is not None:
            sent.append((req.full_url, json.loads(req.data), timeout))
        return contextlib.nullcontext(iter(rows))
    return opener


@contextlib.contextmanager
def ollama(answer):
    """Un vrai petit serveur de ce PC : `answer(envoi)` écrit sa réponse.
    Rend son adresse."""
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.read = self.rfile.read(int(self.headers["Content-Length"]))
            answer(self)

        def log_message(self, *args):
            pass
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{srv.server_address[1]}/v1/chat/completions"
        finally:
            srv.shutdown()


def reply(h, *rows, status=200):
    h.send_response(status)
    h.end_headers()
    for row in rows:
        h.wfile.write(row)
        h.wfile.flush()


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


@pytest.mark.parametrize("broken", [ConnectionResetError(10054, "coupée"), http.client.IncompleteRead(b"")])
def test_a_server_closed_on_the_way_is_not_a_slow_one(broken):
    """Ollama fermé pendant une réponse passait pour « délai dépassé »
    (23/12/2026) : ce qui est écrit est gardé ; rien d'écrit, c'est dit."""
    def dies(*rows):
        def answer():
            yield from rows
            raise broken
        return lambda req, timeout: contextlib.nullcontext(answer())
    assert ml.listen(URL, {}, 10, dies(piece("Une phrase. ")))[0] == "Une phrase. "
    for opener in (dies(), server(), server(piece(""))):                      # coupée, ou finie sans un mot
        with pytest.raises(ConnectionError):
            ml.listen(URL, {}, 10, opener)
    assert mw.friendly_error(broken) == "réseau injoignable"                   # une IA en ligne


def test_ollama_open_is_told_from_ollama_closed(monkeypatch):
    with socket.create_server(("127.0.0.1", 0)) as s:
        url = f"http://127.0.0.1:{s.getsockname()[1]}/v1/chat/completions"
        assert LISTENS(url)
    assert not LISTENS(url)
    asked = []
    monkeypatch.setattr(ml, "_listens", asked.append)
    assert not ml.up({}) and not ml.up({"TG_LLM_LOCAL_URL": "https://api.example.com/v1"}) and not asked     # pas de modèle local
    assert not ml.up({"TG_LLM_LOCAL_URL": URL}) and asked == [URL]


def test_another_machine_has_a_whole_second_to_answer(monkeypatch):
    asked = []
    monkeypatch.setattr(ml.systeme, "listens", lambda host, port, wait=0.3: asked.append((host, port, wait)))
    for url in (URL, "http://localhost:8000/v1", "http://192.168.1.20:8080/v1", "https://192.168.1.20/v1"):
        LISTENS(url)
    assert asked == [("127.0.0.1", 11434, 0.3), ("localhost", 8000, 0.3), ("192.168.1.20", 8080, 1.0), ("192.168.1.20", 443, 1.0)]


def test_a_cut_answer_to_rachelle_keeps_its_whole_sentences():
    """Rachelle attendait la réponse entière : au bout de cinq minutes, tout ce
    que le modèle avait écrit était perdu (une réponse sur six, 23/12/2026)."""
    for text, kept in (
            ("Le RSI mesure l'élan. Il va de 0 à 100. Au-dessus de 7", "Le RSI mesure l'élan. Il va de 0 à 100. […]"),
            ("**Le RSI**\n- Un indicateur d'élan\n- Il var", "**Le RSI**\n- Un indicateur d'élan […]"),
            ("Une phrase.\n\n**Risques**\nLe st", "Une phrase. […]"),            # un titre resté seul
            ("Le capital est de 10 120 USDT. Il gagne 1.", "Le capital est de 10 120 USDT. […]"),     # « 1.5 », coupé ?
            ("Il date de 1978. Il me", "Il date de 1978. […]"),
            ("Il est utile.\n- **Limite. Un RSI", "Il est utile. […]"),            # coupé au milieu du gras
            ("**Le RSI**\nUn indic", ""), ("", "")):
        assert ml.whole_sentences(text) == kept, text

    def content(*rows, clock=time.monotonic):
        return ml.post(URL, {}, {}, 10, server(*rows), clock)["choices"][0]["message"]["content"]
    assert content(piece("Bonjour"), piece("", "stop")) == "Bonjour"                # entière : telle quelle
    assert content(piece("Une phrase. "), piece("Une au"), piece("", "length")) == "Une phrase. […]"
    assert content(piece("Une phrase. "), piece("Une au"), piece("tre"), clock=ticks(0, 5, 11)) == "Une phrase. […]"
    with pytest.raises(TimeoutError):
        content(piece("Une phrase cou"), clock=ticks(0, 11))


def test_a_refused_request_and_a_server_error_are_said():
    with ollama(lambda h: reply(h, b"model not found", status=404)) as url:
        with pytest.raises(mw.HttpError, match="model not found"):
            ml.listen(url, {}, 10)
    with pytest.raises(ConnectionError):                                       # fermé depuis
        ml.listen(url, {}, 10)
    with pytest.raises(RuntimeError, match="plus de mémoire"):
        ml.listen(URL, {}, 10, server(b'data: {"error": "plus de m\\u00e9moire"}\n'))


# ---------- Cesser d'attendre ----------

def test_a_real_answer_is_heard_word_by_word():
    heard = []
    with ollama(lambda h: reply(h, piece("Bon"), piece("jour."), piece("", "stop"), b"data: [DONE]\n")) as url:
        got = ml.listen(url, {"model": "m"}, 10, hear=heard.append)
    assert got == ("Bonjour.", (None, None), True) and heard == ["Bon", "Bonjour."]


def test_only_one_model_stays_in_the_memory_of_the_pc(monkeypatch):
    """Changer de modèle : le premier rend sa mémoire avant que le second ne
    réponde ; redemander au même ne coûte rien. Un serveur qui n'est pas Ollama
    refuse, et répond quand même."""
    monkeypatch.setattr(ml, "_LAST", {})
    told, refused = [], []

    def answer(h):
        body = json.loads(h.read)
        told.append((h.path, body.get("model"), body.get("keep_alive")))
        if h.path == "/api/generate":
            reply(h, b"{}", status=404 if refused else 200)
        else:
            reply(h, piece("Oui."), piece(end="stop"), b"data: [DONE]\n")
    with ollama(answer) as url:
        for model in ("posé", "posé", "vif", "posé"):
            assert ml.listen(url, {"model": model})[0] == "Oui."
        chat = "/v1/chat/completions"
        assert told == [(chat, "posé", None), (chat, "posé", None), ("/api/generate", "posé", 0), (chat, "vif", None),
                        ("/api/generate", "vif", 0), (chat, "posé", None)]
        refused.append(True)
        assert ml.listen(url, {"model": "vif"})[0] == "Oui." and not ml.dismiss(url, "posé")


def test_stop_is_heard_even_while_the_model_reads():
    """Tant que le modèle lisait la demande (jusqu'à une minute), rien
    n'arrivait, et « Arrêter » attendait son premier mot."""
    asked, left, gone = threading.Event(), threading.Event(), threading.Event()

    def reads(h):
        asked.set()
        with contextlib.suppress(OSError):
            h.connection.settimeout(10)
            if not h.connection.recv(1):                                       # la ligne est coupée : le modèle s'arrête
                gone.set()
    with ollama(reads) as url:
        threading.Thread(target=lambda: asked.wait(10) and left.set(), daemon=True).start()
        start = time.monotonic()
        with pytest.raises(ml.Interrupted):
            ml.listen(url, {}, 60, leave=left.is_set)
        assert time.monotonic() - start < 5
        assert gone.wait(5)


def test_a_stopped_answer_keeps_its_whole_sentences():
    said = []

    def ask(*rows, stop):
        """Arrêtée dès que `stop` est écrit."""
        return ml.post(URL, {}, {}, 10, server(*rows), leave=lambda: any(stop in t for t in said),
                       hear=said.append)["choices"][0]["message"]["content"]
    assert ask(piece("Une phrase. "), piece("Une au"), piece("tre"), stop="Une au") == "Une phrase. […]"
    assert said == ["Une phrase. ", "Une phrase. Une au"]
    said.clear()
    with pytest.raises(ml.Interrupted):                                        # rien d'entier : rien à garder
        ask(piece("Une phr"), piece("ase."), stop="Une phr")
    said.clear()
    assert ask(piece("Fini."), piece("", "stop"), b"data: [DONE]\n", stop="Fini.") == "Fini. […]"
    assert ml.whole_part("Une phrase. Une au") == "Une phrase." and ml.whole_part("Une au") == ""


# ---------- Rachelle d'abord ----------

def until(ready):
    end = time.monotonic() + 10
    while not ready() and time.monotonic() < end:
        time.sleep(0.005)


def test_a_background_reading_gives_way_to_the_conversation_then_starts_again():
    served = []

    def talk():
        with ml.conversation():
            served.append("question")

    def opener(req, timeout):
        served.append("lecture")
        if len(served) == 1:                                                   # la question arrive pendant la lecture
            threading.Thread(target=talk, daemon=True).start()
            until(lambda: ml._TALKS[0])
        return contextlib.nullcontext(iter([piece("réponse entière"), piece("", "stop")]))
    assert ml.background(URL, {}, 10, opener) == ("réponse entière", (None, None), True)
    assert served == ["lecture", "question", "lecture"] and ml._TALKS == [0]    # jamais les deux en même temps
    with pytest.raises(ml.Interrupted):
        ml.listen(URL, {}, 10, server(piece("x")), leave=lambda: True)


def test_two_questions_in_a_row_take_turns_and_waiting_has_an_end():
    """La seconde attendait dans la file d'Ollama, où son délai s'usait : elle
    perdait sa réponse. Elle attend ici, et l'on dit quand son tour ne vient pas."""
    served, answered = [], threading.Event()

    def first():
        with ml.conversation():
            served.append("première")
            answered.wait(10)
            served.append("servie")
    asked = threading.Thread(target=first, daemon=True)
    asked.start()
    until(lambda: served)
    for patience in (-5, 0, 0.02):
        with pytest.raises(ml.Busy, match="d'autres questions"):
            with ml.conversation(patience):
                served.append("jamais")
    assert ml._TALKS == [1]                                                    # seule la première parle encore
    threading.Timer(0.05, answered.set).start()
    with ml.conversation(10):
        served.append("seconde")
    asked.join(10)
    assert served == ["première", "servie", "seconde"] and ml._TALKS == [0] and not ml._MODEL.locked()


def test_what_nobody_asked_for_waits_until_the_talk_is_over(monkeypatch):
    """Une lecture de fond entre deux messages ferait perdre au modèle le fil
    de la conversation ; ce qui est demandé passe entre deux messages."""
    whole = server(piece("lue"), piece("", "stop"))
    done = []

    def alone():
        with ml.unasked():
            done.append(ml.gives_way())
            done.append(ml.background(URL, {}, 10, whole)[0])
    assert ml.engaged() == 0 and not ml.gives_way()
    ml.engage()
    assert ml.TALK_LASTS - 5 < ml.engaged() <= ml.TALK_LASTS and not ml.gives_way()
    assert ml.background(URL, {}, 10, whole)[0] == "lue"                       # une image jointe, « Étudier » : tout de suite
    reading = threading.Thread(target=alone, daemon=True)
    reading.start()
    until(lambda: done)
    time.sleep(0.05)
    assert done == [True] and reading.is_alive()
    ml.disengage()                                                             # « Effacer »
    reading.join(10)
    assert done == [True, "lue"] and not getattr(ml._MINE, "unasked", False)
    monkeypatch.setattr(ml, "TALK_LASTS", 0.05)                                # quinze minutes sans un mot : de même
    monkeypatch.setattr(ml, "GLANCE", 0.01)
    done.clear()
    ml.engage()
    alone()
    assert done == [True, "lue"] and ml.engaged() == 0


def test_someone_else_using_ollama_is_seen(monkeypatch):
    """Un modèle que le bot n'a pas demandé (`ollama run …`) : ses lectures de
    fond attendent. Les siens, ou un modèle oublié là depuis une demi-heure, ne
    comptent pas ; Ollama n'est interrogé que toutes les vingt secondes."""
    monkeypatch.setattr(ml, "_LOOKED", [float("-inf")])
    monkeypatch.setattr(ml, "_OTHERS", {})
    env = {"TG_LLM_LOCAL_URL": URL, "TG_LLM_LOCAL_MODEL": "Essai/Modele", "TG_LLM_LOCAL_RAPIDE": "vif:latest", "TG_VISION_MODEL": "oeil"}
    there, looks, now = {}, [], [0.0]
    monkeypatch.setattr(ml, "kept", lambda url: looks.append(url) or dict(there))

    def seen(after=ml.LOOK, **models):
        there.clear()
        there.update({name.replace("_", "/"): leaves for name, leaves in models.items()})
        now[0] += after
        return ml.guest(env, lambda: now[0])
    assert not seen() and not seen(essai_modele="12:05", vif="12:05", oeil="12:05")
    assert not seen(5, autre="12:05") and len(looks) == 2                      # pas encore regardé de nouveau
    assert seen(15, autre="12:05", vif="12:05") and len(looks) == 3
    assert seen(ml.GUEST - 1, autre="12:05") and not seen(ml.LOOK, autre="12:05")        # plus rien ne lui est demandé
    assert seen(autre="12:55") and not seen()                                  # il a servi de nouveau, puis il est parti
    with ml.unasked():
        assert not ml.gives_way(env)
        there["autre"] = "13:10"
        monkeypatch.setattr(ml, "_LOOKED", [float("-inf")])
        assert ml.gives_way(env)
    assert not ml.gives_way(env)                                               # ce que vous demandez n'attend pas

    def closed(url):
        raise mw.HttpError(404, "page not found")
    for cut, value in (("kept", closed), ("_listens", lambda url: False)):     # un autre serveur ; Ollama fermé
        monkeypatch.setattr(ml, "_LOOKED", [float("-inf")])
        monkeypatch.setattr(ml, cut, value)
        assert not ml.guest(env)
    assert not ml.guest({})                                                    # sans modèle local, personne à ménager


def test_a_reading_nobody_asked_for_leaves_the_memory_to_someone_else(monkeypatch):
    """Quelqu'un ouvre un autre modèle pendant une lecture de fond : elle
    s'arrête, rend la mémoire, attend qu'il ait fini, puis recommence. Une
    image jointe ou « Étudier » vont au bout."""
    here, looks, calls, left = [False], [], [], []
    monkeypatch.setattr(ml, "guest", lambda env=None: bool(looks.append(1)) or here[0])
    monkeypatch.setattr(ml, "dismiss", lambda url, model: left.append(model) or True)
    monkeypatch.setattr(ml, "LOOK", 0.005)

    def opener(req, timeout=0):
        def rows():
            yield piece("pre")
            here[0] = here[0] or not calls
            calls.append(1)
            yield piece("mier")
            yield piece("", "stop")
        return contextlib.nullcontext(rows())
    assert ml.background(URL, {"model": "posé"}, 10, opener)[0] == "premier" and len(calls) == 1 and not looks
    calls.clear()
    here[0] = False
    done = []

    def alone():
        with ml.unasked():
            done.append(ml.background(URL, {"model": "posé"}, 10, opener)[0])
    reading = threading.Thread(target=alone, daemon=True)
    reading.start()
    until(lambda: left)
    waited = len(looks) + 3
    until(lambda: len(looks) >= waited)
    assert reading.is_alive() and not done and left == ["posé"] and len(calls) == 1
    here[0] = False
    reading.join(10)
    assert done == ["premier"] and len(calls) == 2 and left == ["posé"]


def test_the_conversation_is_over_even_after_an_error():
    with pytest.raises(ValueError):
        with ml.conversation():
            assert ml._TALKS == [1] and ml._MODEL.locked()
            raise ValueError("panne")
    assert ml._TALKS == [0] and not ml._MODEL.locked()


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
