"""Ollama, ouvert et chargé quand la personne parle au modèle local
(trendguard/ollama.py). Aucun programme n'est lancé, aucun modèle appelé."""

import http.server
import json
import threading

import pytest

from trendguard import modele_local, modeles, ollama, systeme

HERE = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions", "TG_LLM_LOCAL_MODEL": "essai/modele"}


@pytest.fixture
def daemon(monkeypatch):
    """Un petit serveur qui répond comme Ollama : ses modèles chargés et les
    demandes reçues."""
    seen = {"models": [], "asked": [], "status": 200, "answer": {"done": True}}

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send(self, status, payload):
            data = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._send(200, {"models": [{"name": n} for n in seen["models"]]})

        def do_POST(self):
            seen["asked"].append((self.path, json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
            self._send(seen["status"], seen["answer"])

        def log_message(self, *args):
            pass
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        port = srv.server_address[1]
        monkeypatch.setattr(ollama, "PORT", port)
        yield dict(HERE, TG_LLM_LOCAL_URL=f"http://127.0.0.1:{port}/v1/chat/completions"), seen
        srv.shutdown()


def test_only_the_ollama_of_this_pc_is_opened_by_the_bot(monkeypatch):
    monkeypatch.setattr(ollama, "program", lambda: "C:/Ollama/ollama app.exe")
    assert ollama.base(HERE) == "http://127.0.0.1:11434" and ollama.can_open(HERE)
    for other in ({}, dict(HERE, TG_LLM_LOCAL_URL="http://127.0.0.1:8080/v1/chat/completions"),
                  dict(HERE, TG_LLM_LOCAL_URL="http://192.168.1.20:11434/v1/chat/completions")):
        assert ollama.base(other) == "" and not ollama.can_open(other)
        assert ollama.loaded(other) is None and ollama.load(other) == ""             # rien à demander : ce serveur s'en charge
    monkeypatch.setattr(ollama, "program", lambda: "")
    assert not ollama.can_open(HERE)                                                 # pas installé : à la main


def test_a_closed_ollama_is_opened_without_a_window(monkeypatch):
    opened, open_since = [], [None]
    monkeypatch.setattr(ollama, "program", lambda: "C:/Ollama/ollama app.exe")
    monkeypatch.setattr(systeme, "open_apart", lambda cmd, **extra: bool(opened.append((cmd, extra)) or True))
    monkeypatch.setattr(modele_local, "_listens", lambda url: open_since[0] is not None and open_since[0] >= 2)

    def sleep(_seconds):
        open_since[0] = (open_since[0] or 0) + 1
    command = ["C:/Ollama/ollama app.exe", "--hide", "--fast-startup"]
    monkeypatch.delenv(ollama.RESERVE, raising=False)
    assert ollama.open_app(HERE, sleep) and opened == [(command, {ollama.RESERVE: ollama.ROOM})]
    assert ollama.open_app(HERE, sleep) and len(opened) == 1                         # déjà ouvert : rien à lancer

    monkeypatch.setattr(modele_local, "_listens", lambda url: False)
    monkeypatch.setenv(ollama.RESERVE, "256")
    assert not ollama.open_app(HERE, lambda s: None) and len(opened) == 2            # lancé, mais muet
    assert opened[-1] == (command, {ollama.RESERVE: "256"})                          # la limite choisie par la personne
    monkeypatch.setattr(systeme, "open_apart", lambda cmd, **extra: False)
    assert not ollama.open_app(HERE, lambda s: pytest.fail("rien à attendre"))


def test_the_model_is_loaded_and_kept_for_the_conversation(daemon):
    env, seen = daemon
    assert ollama.loaded(env) is False
    assert ollama.load(env) == ""
    assert seen["asked"] == [("/api/generate", {"model": "essai/modele", "keep_alive": ollama.KEEP})]
    for name in ("essai/modele", "essai/modele:latest"):
        seen["models"] = ["autre:latest", name]
        assert modele_local.kept is not ollama.kept and ollama.kept(env["TG_LLM_LOCAL_URL"]) == {"autre": "", "essai/modele": ""}
        assert ollama.loaded(env) is True


def test_the_second_model_takes_the_place_of_the_first(daemon, monkeypatch):
    env, seen = daemon
    env = dict(env, TG_LLM_LOCAL_RAPIDE="vif")
    monkeypatch.setattr(modele_local, "_LAST", {})
    assert ollama.load(env) == "" and ollama.load(env, modeles.QUICK) == ""
    assert [(body["model"], body["keep_alive"]) for _path, body in seen["asked"]] == [
        ("essai/modele", ollama.KEEP), ("essai/modele", 0), ("vif", ollama.KEEP)]
    seen["models"] = ["vif"]
    assert ollama.loaded(env, modeles.QUICK) is True and ollama.loaded(env) is False
    assert ollama.loaded(HERE, modeles.QUICK) is None and ollama.load(HERE, modeles.QUICK) == ""      # il n'y en a pas


def test_the_model_gives_its_memory_back(daemon, monkeypatch):
    """Retiré de la mémoire du PC, avec les demandes passées qu'il y gardait ;
    un Ollama fermé, ou un autre serveur, n'est pas pris pour vidé."""
    env, seen = daemon
    assert ollama.unload(env) and seen["asked"] == [("/api/generate", {"model": "essai/modele", "keep_alive": 0})]
    seen["status"] = 500
    assert not ollama.unload(env)
    assert not ollama.unload({}) and len(seen["asked"]) == 2


@pytest.mark.parametrize("status, said, why", [
    (500, "model requires more system memory (6.1 GiB) than is available (2.0 GiB)", ollama.FULL),
    (404, "model 'essai/modele' not found", "modèle local absent d'Ollama (son nom est à vérifier dans .env)")])
def test_what_prevents_the_model_from_loading_is_told(daemon, status, said, why):
    env, seen = daemon
    seen["status"], seen["answer"] = status, {"error": said}
    assert ollama.load(env) == why


def test_an_unreachable_ollama_is_unknown_not_empty(monkeypatch):
    """Fermé à l'instant : « je ne sais pas » (None), jamais « pas chargé »,
    et l'échec du chargement est dit."""
    def closed(*args, **kw):
        raise ConnectionRefusedError(10061, "connexion refusée")
    monkeypatch.setattr(ollama.mw, "http_json", closed)
    monkeypatch.setattr(ollama.mw, "http_post_json", closed)
    assert ollama.loaded(HERE) is None
    assert ollama.load(HERE) == modeles.LOCAL_DOWN
