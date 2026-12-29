"""La commande du serveur (trendguard/serveur.py) : ce qu'il permet, et
l'ouverture du panneau à Internet."""

import json
import os

import pytest

import v29
from trendguard import config, distant, modeles, serveur, service, systeme
from trendguard.config import BadSettings
from trendguard.market_watch import HttpError

GOOD = "un-mot-de-passe-long"


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Les fichiers d'un serveur d'essai ; les réglages qu'il écrit s'en vont
    avec lui."""
    environ, keys = dict(os.environ), v29.DOTENV_KEYS
    monkeypatch.setattr(v29, "FILES_DIR", str(tmp_path))
    monkeypatch.setattr(config, "ENV_FILE", str(tmp_path / ".env"))
    monkeypatch.setattr(serveur, "ENV_FILE", str(tmp_path / ".env"))
    yield tmp_path
    os.environ.clear()
    os.environ.update(environ)
    v29.DOTENV_KEYS = keys


def _env(home):
    path = home / ".env"
    return path.read_text(encoding="utf-8").splitlines() if path.exists() else []


# ---------- L'adresse et le mot de passe ----------

@pytest.mark.parametrize("text, seen", [
    ("https://bot.example.org", "https://bot.example.org"), (" https://Bot.Example.org/ ", "https://bot.example.org"),
    ("https://bot.example.org:443", "https://bot.example.org"), ("https://bot.example.org:8443", "https://bot.example.org:8443"),
    ("https://203.0.113.7", "https://203.0.113.7"), ("https://[2001:db8::1]", "https://[2001:db8::1]"),
    ("https://bébé.example", "https://xn--bb-bjab.example")])
def test_a_public_address_is_written_as_browsers_do(text, seen):
    assert serveur.public_address(text) == seen


@pytest.mark.parametrize("text", ["", "bot.example.org", "http://bot.example.org", "https://localhost", "https://moi@bot.example.org",
                                  "https://bot.example.org/panneau", "https://bot.example.org?x=1", "https://-bot.example.org",
                                  "https://bot..org", "https://bot.example.org:99999", "https://a_b.example.org"])
def test_anything_else_is_refused(text):
    with pytest.raises(BadSettings, match="PANEL_PUBLIC_URL"):
        serveur.public_address(text)


@pytest.mark.parametrize("pw, why", [("court", "12 caractères"), (" espace-devant", "espace"), ("avec'apostrophe", "apostrophe"),
                                     ("aaaaaaaaaaaaaa", "trop simple"), ("motdepasse12", "trop simple"), (GOOD, None)])
def test_a_weak_password_is_refused(pw, why):
    found = serveur.password_problem(pw, serveur.LEAST)
    assert found is None if why is None else why in found
    assert serveur.password_problem("dix-lettre") is None                # sur le Wi-Fi de la maison, dix suffisent


# ---------- Ouvrir et fermer le panneau à Internet ----------

def test_opening_asks_for_a_password_and_never_shows_it(home, capsys):
    asked, restarted = [], []
    assert serveur.set_address("https://bot.example.org", lambda q: asked.append(q) or GOOD, lambda: restarted.append(1) or True) == 0
    assert _env(home) == ["PANEL_PUBLIC_URL=https://bot.example.org", f"PANEL_PASSWORD='{GOOD}'"]
    said = capsys.readouterr().out
    assert len(asked) == 2 and restarted == [1] and GOOD not in said and "tunnel SSH" in said
    # Un bon mot de passe déjà en place est gardé ; l'adresse s'écrit aussi sans https://.
    assert serveur.set_address("autre.example.org", None, lambda: False) == 0
    assert _env(home) == ["PANEL_PUBLIC_URL=https://autre.example.org", f"PANEL_PASSWORD='{GOOD}'"]
    assert "Relancez le panneau" in capsys.readouterr().out
    assert serveur.set_address("non", None, lambda: True) == 0 and _env(home)[0] == "PANEL_PUBLIC_URL="


@pytest.mark.parametrize("answers, why", [(["court", "court"], "12 caractères"), ([GOOD, GOOD + "x"], "diffèrent"), ([], "annulée")])
def test_nothing_opens_without_a_good_password(home, capsys, answers, why):
    left = list(answers)

    def ask(_q):
        if not left:
            raise EOFError
        return left.pop(0)
    assert serveur.set_address("https://bot.example.org", ask, None) == 1
    assert _env(home) == [] and why in capsys.readouterr().out
    assert serveur.set_address("http://bot.example.org", ask, None) == 2 and _env(home) == []


# ---------- Ce que le serveur permet ----------

def _clock(*times):
    left = list(times)
    return lambda: left.pop(0)


def test_binance_must_serve_the_place(home):
    def refuse(code):
        def get(url, timeout):
            raise HttpError(code, "refusé")
        return get
    ok = lambda url, timeout: json.dumps({"serverTime": 1000_500}).encode()      # noqa: E731
    first, second = serveur.binance_checks(ok, _clock(1000.0, 1001.0))
    assert first["ok"] and "en 1000 ms" in first["detail"] and second["ok"]
    late = serveur.binance_checks(ok, _clock(1012.4, 1012.6))[1]
    assert late["ok"] is False and "décalée de 12 s" in late["detail"] and "timedatectl" in late["reco"]
    for code in (451, 403):
        (seen,) = serveur.binance_checks(refuse(code), _clock(1.0, 2.0))
        assert seen["ok"] is False and "ne sert pas l'endroit" in seen["detail"] and "États-Unis" in seen["reco"]
    (seen,) = serveur.binance_checks(refuse(500), _clock(1.0, 2.0))
    assert seen["ok"] is False and "pas de réponse" in seen["detail"]


def test_who_can_open_the_panel_is_said(home):
    tell = lambda: {c["label"]: c for c in serveur.access_checks()}      # noqa: E731
    assert tell()["Panneau par Internet"]["ok"] is None and "fermé" in tell()["Panneau par Internet"]["detail"]
    config.set_env_vars(config.ENV_FILE, {"PANEL_PUBLIC_URL": "https://bot.example.org", "PANEL_PASSWORD": "court"})
    assert tell()["Panneau par Internet"]["ok"] is False
    config.set_env_vars(config.ENV_FILE, {"PANEL_PASSWORD": f"'{GOOD}'"})
    seen = tell()["Panneau par Internet"]
    assert seen["ok"] is True and "https://bot.example.org" in seen["detail"] and GOOD not in str(seen)
    config.set_env_vars(config.ENV_FILE, {"PANEL_PUBLIC_URL": "http://bot.example.org"})
    assert tell()["Panneau par Internet"]["ok"] is False


@pytest.mark.skipif(os.name == "nt", reason="droits des fichiers : Linux")
def test_a_secret_file_that_others_can_read_is_said(home):
    (home / ".env").write_text("X=1\n", encoding="utf-8")
    os.chmod(home / ".env", 0o644)
    assert serveur.file_checks()[0]["ok"] is False
    os.chmod(home / ".env", 0o600)
    assert serveur.file_checks()[0]["ok"] is True


def test_the_whole_state_is_shown(home, monkeypatch, capsys):
    monkeypatch.setattr(serveur, "public_ip", lambda: "203.0.113.7")
    monkeypatch.setattr(serveur, "binance_checks", lambda: [systeme.chk("Binance, depuis ce serveur", True, "il répond, en 20 ms")])
    monkeypatch.setattr(service, "health", lambda say: say("KO : le panneau ne répond pas") or 1)
    monkeypatch.setenv("TG_SERVEUR", "true")
    assert serveur.main(["etat"]) == 1                                   # il reste à corriger
    said = capsys.readouterr().out
    assert "Le bot est sur un serveur." in said and "203.0.113.7" in said and "✗ Bot et panneau : le panneau ne répond pas" in said
    monkeypatch.setattr(service, "health", lambda say: say("OK : le panneau répond ; bot arrêté à votre demande") or 0)
    serveur.main([])
    assert "✓ Bot et panneau : le panneau répond" in capsys.readouterr().out


def test_the_command_hands_over_to_the_right_module(monkeypatch):
    seen = []
    monkeypatch.setattr(distant, "go", lambda action, trip: seen.append((action, trip)) or 0)
    monkeypatch.setattr(serveur, "set_address", lambda word: seen.append(word) or 0)
    monkeypatch.setattr(service, "main", lambda argv: seen.append(argv) or 0)
    assert serveur.main(["envoyer", "ubuntu@203.0.113.7", "--remplacer"]) == serveur.main(["adresse", "non"]) == serveur.main(["sante"]) == 0
    assert seen == [("envoyer", distant.Trip("ubuntu@203.0.113.7", "", False, True)), "non", ["serveur", "sante"]]
    for action in ("modele", "controles"):
        with pytest.raises(SystemExit):
            serveur.main([action])


def test_the_address_in_service_is_told_alone(home, capsys):
    """serveur/trendguard lit cette ligne : rien d'autre n'y est écrit."""
    assert serveur.main(["adresse"]) == 0 and capsys.readouterr().out == "\n"
    serveur.set_address("https://bot.example.org", lambda q: GOOD, lambda: True)
    capsys.readouterr()
    assert serveur.main(["adresse"]) == 0 and capsys.readouterr().out == "https://bot.example.org\n"


# ---------- Le modèle local, et la version suivante ----------

def test_a_local_model_serves_only_after_its_exam(home, capsys):
    sat, again = [], lambda: True
    assert serveur.set_model("gemma4:e4b-it-qat", lambda m: True, lambda argv: sat.append(argv) or 0, again) == 0
    env = dict(line.split("=", 1) for line in _env(home))
    assert sat == [["banc", modeles.LOCAL]] and "sert le bot, images comprises" in capsys.readouterr().out
    assert env["TG_LLM_LOCAL_MODEL"] == env["TG_VISION_MODEL"] == "gemma4:e4b-it-qat" and env["TG_LLM_LOCAL_URL"].startswith(serveur.OLLAMA)
    assert serveur.set_model("user/petit:1b", lambda m: False, lambda argv: 1, again) == 1
    assert "n'a pas réussi son banc" in capsys.readouterr().out
    assert "TG_LLM_LOCAL_MODEL=user/petit:1b" in _env(home) and "TG_VISION_MODEL=" in _env(home)
    assert serveur.set_model("non", restart=again) == 0 and "TG_LLM_LOCAL_MODEL=" in _env(home)


def test_an_unknown_model_changes_nothing(home, capsys):
    def absent(model):
        raise HttpError(404, "/api/show")
    assert serveur.set_model("inconnu:1b", absent) == 1 and serveur.set_model("un nom ; rm", absent) == 2
    assert _env(home) == [] and "Rien n'a été modifié" in capsys.readouterr().out


def test_seeing_is_what_ollama_says_of_the_model():
    asked = []
    says = lambda *what: lambda url, body, headers, timeout: asked.append((url, body)) or dict(what)  # noqa: E731
    assert serveur.sees("m", says(("capabilities", ["completion", "vision"]))) is True
    assert serveur.sees("m", says(("capabilities", ["completion"]))) is serveur.sees("m", says()) is False
    assert asked[0] == ("http://127.0.0.1:11434/api/show", {"model": "m"})


@pytest.mark.parametrize("ends, code, said", [(["success"], 0, "au vert"), (["failure"], 1, "en échec (Contrôles)"), ([None], 3, "pas encore finis"),
                                              ([], 3, "absents"), (None, 4, "injoignable")])
def test_the_verdict_of_github_is_also_an_exit_code(monkeypatch, capsys, ends, code, said):
    def github(url):
        assert "head_sha=abc" in url and "/x/y/" in url
        if ends is None:
            raise TimeoutError
        return {"workflow_runs": [{"name": "Contrôles", "status": "completed" if e else "queued", "conclusion": e} for e in ends]}
    monkeypatch.setattr(serveur, "repo_slug", lambda deps, root: "x/y")
    assert serveur.verdict("abc", github) == code and said in capsys.readouterr().out
    monkeypatch.setattr(serveur, "repo_slug", lambda deps, root: "")     # hors de GitHub : rien n'est sûr, rien ne s'installe
    assert serveur.verdict("abc", github) == serveur.RUNNING
