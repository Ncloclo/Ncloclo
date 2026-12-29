"""Les entrées du panneau (panel/entrees.py) : cette machine ou un tunnel, le
réseau local, l'adresse publique d'un serveur ; ce que chacune permet."""

import http.client
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time

import pytest
from test_panel import _cfg

from panel import entrees
from panel import server as ps
from panel.entrees import HERE, NETWORK, internet
from trendguard.config import BadSettings

PUBLIC = "https://bot.example.org"
SECRET = "secret-du-panneau"


# ---------- Une entrée ----------

@pytest.mark.parametrize("host, extra, ok", [
    ("127.0.0.1:8765", {}, True), ("127.0.0.1:8775", {}, True), ("LOCALHOST:8765", {}, True), ("[::1]:8765", {}, True),
    ("bot.example.org", {}, False), ("127.0.0.1.pirate.example:8765", {}, False), ("", {}, False),
    # Ce qui vient d'Internet n'entre pas par la machine, même transmis par elle.
    ("127.0.0.1:8765", {"X-Forwarded-For": "203.0.113.9"}, False), ("127.0.0.1:8765", {"X-Real-IP": "203.0.113.9"}, False)])
def test_the_machine_door_admits_only_the_machine(host, extra, ok):
    assert HERE.admits({"Host": host, **extra}) is ok


@pytest.mark.parametrize("host, ok", [("bot.example.org", True), ("Bot.Example.org:443", True), ("bot.example.org:8766", False),
                                      ("203.0.113.7", False), ("127.0.0.1:8766", False), ("", False)])
def test_the_public_door_admits_its_exact_address(host, ok):
    assert internet(PUBLIC).admits({"Host": host}) is ok


def test_an_action_comes_from_the_panel_itself():
    mine, h = {"X-TrendGuard": "1"}, {"Host": "127.0.0.1:8775"}
    assert HERE.same_origin({**mine, **h, "Origin": "http://127.0.0.1:8775"}) and HERE.same_origin({**mine, **h})
    assert not HERE.same_origin({**h, "Origin": "http://127.0.0.1:8775"})                    # sans l'en-tête du panneau
    assert not HERE.same_origin({**mine, **h, "Origin": "https://pirate.example"})
    door = internet(PUBLIC)
    assert door.same_origin({**mine, "Host": "bot.example.org", "Origin": PUBLIC})
    assert not door.same_origin({**mine, "Host": "bot.example.org", "Origin": "http://bot.example.org"})      # pas chiffrée


def test_a_visitor_is_counted_by_the_address_caddy_saw():
    door, seen = internet(PUBLIC), "127.0.0.1"
    assert door.visitor({"X-Forwarded-For": "10.0.0.1, 203.0.113.9"}, seen) == "203.0.113.9"      # la première est écrite par lui
    assert door.visitor({"X-Forwarded-For": "2001:db8:1:2:aaaa::1"}, seen) == door.visitor(
        {"X-Forwarded-For": "2001:db8:1:2:bbbb::9"}, seen) == "2001:db8:1:2::/64"
    assert door.visitor({"X-Forwarded-For": "::ffff:203.0.113.9"}, seen) == "203.0.113.9"
    assert door.visitor({"X-Forwarded-For": "n'importe quoi"}, seen) == door.visitor({}, seen) == seen
    assert NETWORK.visitor({"X-Forwarded-For": "203.0.113.9"}, "192.168.1.8") == "192.168.1.8"      # ailleurs, on ne le croit pas


def test_each_door_has_its_own_cookie():
    """Un navigateur ne regarde pas le port : sans cela, ouvrir le panneau du
    serveur déconnectait celui du PC."""
    home, tunnel, public = {"Host": "127.0.0.1:8765"}, {"Host": "127.0.0.1:8775"}, {"Host": "bot.example.org"}
    assert [HERE.cookie_name(home), HERE.cookie_name(tunnel), NETWORK.cookie_name({"Host": "192.168.1.20:8765"})] == [
        "tg_session", "tg_session_8775", "tg_session"]
    sent = internet(PUBLIC).cookie(public, "jeton", 60)
    assert sent.startswith("__Host-tg_session=jeton;") and all(w in sent for w in ("Secure", "HttpOnly", "SameSite=Strict", "Path=/"))
    assert "Secure" not in HERE.cookie(tunnel, "jeton", 60) and "Max-Age=0" in HERE.cookie(tunnel, "", 0)
    both = {"Cookie": "tg_session=du-pc; tg_session_8775=du-serveur"}
    assert HERE.token({**home, **both}) == "du-pc" and HERE.token({**tunnel, **both}) == "du-serveur"
    assert internet(PUBLIC).token({**public, **both}) is None


# ---------- Le panneau ouvert des deux côtés ----------

@pytest.fixture
def two_doors(tmp_path):
    """Le même panneau, ouvert à la machine et à son adresse publique."""
    app = ps.build_app(_cfg(tmp_path), demo=True, password=SECRET)
    door = internet(PUBLIC)
    here, outside = ps.serve(app, "127.0.0.1", 0), ps.serve(app, "127.0.0.1", 0, door)
    app.doors.append(door)
    for s in (here, outside):
        threading.Thread(target=s.serve_forever, daemon=True).start()
    yield app, here.server_address[1], outside.server_address[1]
    for s in (here, outside):
        s.shutdown()
        s.server_close()


def ask(port, method, path, body=None, host="bot.example.org", **headers):
    """Une demande avec l'en-tête Host voulu : (code, en-têtes, réponse)."""
    con = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    sent = {"Host": host, **{k.replace("_", "-"): v for k, v in headers.items()}}
    if method == "POST":
        sent["X-TrendGuard"] = "1"
    con.request(method, path, json.dumps(body or {}) if method == "POST" else None, sent)
    r = con.getresponse()
    data = r.read()
    con.close()
    return r.status, dict(r.getheaders()), json.loads(data) if data[:1] in (b"{", b"[") else data


def _login(port, host="bot.example.org", password=SECRET, **headers):
    return ask(port, "POST", "/api/login", {"password": password}, host, **headers)


def test_the_public_address_wants_the_password_and_the_exact_name(two_doors):
    _app, _here, outside = two_doors
    assert ask(outside, "GET", "/api/status", host="203.0.113.7")[0] == 421                       # un autre nom : refusé
    code, headers, _ = ask(outside, "GET", "/api/status")
    assert code == 401 and "max-age" in headers["Strict-Transport-Security"] and "noindex" in headers["X-Robots-Tag"]
    code, headers, _ = _login(outside, Origin=PUBLIC)
    cookie = headers["Set-Cookie"]
    assert code == 200 and cookie.startswith("__Host-tg_session=") and "Secure" in cookie
    code, _, seen = ask(outside, "GET", "/api/status", Cookie=cookie.split(";")[0])
    assert code == 200 and seen["public_url"] == PUBLIC and seen["password"] is True
    assert _login(outside, Origin="https://pirate.example")[0] == 403


def test_real_money_and_code_are_set_only_from_the_machine(two_doors):
    """La même action, par les deux entrées : refusée depuis Internet, avec le
    bon mot de passe ; admise par le tunnel SSH."""
    app, here, outside = two_doors
    out = _login(outside)[1]["Set-Cookie"].split(";")[0]
    home = _login(here, "127.0.0.1:8775")[1]["Set-Cookie"].split(";")[0]
    assert home.startswith("tg_session_8775=")
    for path in ("/api/accounts/switch", "/api/accounts/capital", "/api/atelier/save"):
        code, _, r = ask(outside, "POST", path, Cookie=out)
        assert code == 403 and "127.0.0.1" in r["error"], path
        code, _, r = ask(here, "POST", path, host="127.0.0.1:8775", Cookie=home)
        assert "action refusée" not in str(r.get("error")), path
    assert ask(outside, "GET", "/api/accounts", Cookie=out)[2]["here"] is False
    assert ask(here, "GET", "/api/accounts", host="127.0.0.1:8775", Cookie=home)[2]["here"] is True
    assert app.loopback is True                                          # hors d'une demande : l'entrée du lancement


def test_too_many_wrong_passwords_close_the_public_address_only(two_doors, monkeypatch):
    app, here, outside = two_doors
    monkeypatch.setattr(ps.time, "sleep", lambda s: None)
    monkeypatch.setattr(entrees, "CROWD_FAILS", 6)
    for i in range(6):                                                   # six visiteurs, un essai raté chacun
        assert _login(outside, password="faux", X_Forwarded_For=f"203.0.113.{i}")[0] == 401
    code, _, r = _login(outside, X_Forwarded_For="198.51.100.1")         # un septième, même avec le bon mot de passe
    assert code == 429 and "réessayez" in r["error"]
    assert _login(here, "127.0.0.1:8775")[0] == 200                      # par le tunnel : toujours ouvert
    rows = {c["label"]: c for c in app.security_view()["checks"]}
    assert "adresse publique fermée un moment" in rows["Essais de mot de passe ratés (24 h)"]["detail"]
    assert PUBLIC in rows["Accès au panneau"]["detail"] and rows["Accès au panneau"]["ok"] is True
    app._login_failed_total = [time.time() - ps.LOGIN_WINDOW_SEC - 1] * 6
    assert app.crowd_wait() == 0 and _login(outside, X_Forwarded_For="198.51.100.1")[0] == 200


def test_forgotten_visitors_leave_the_memory(tmp_path):
    app = ps.build_app(_cfg(tmp_path), demo=True, password=SECRET)
    app._login_fails = {f"203.0.113.{i}": [time.time() - ps.LOGIN_WINDOW_SEC - 1] for i in range(50)}
    app.login_failed("198.51.100.1")
    assert list(app._login_fails) == ["198.51.100.1"]
    assert app.login_blocked("198.51.100.2") == 0 and "198.51.100.2" not in app._login_fails      # un curieux ne laisse rien


def test_the_public_address_has_a_limited_number_of_seats(two_doors):
    """Trop de demandes à la fois : les suivantes sont refusées tout de suite, et
    les places reviennent. L'entrée de la machine n'est pas limitée."""
    app, here, _outside = two_doors
    srv = ps.serve(app, "127.0.0.1", 0, internet(PUBLIC))
    srv.seats = threading.BoundedSemaphore(2)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        held = [socket.create_connection(("127.0.0.1", port), timeout=5) for _ in range(2)]
        deadline = time.time() + 5
        while srv.seats._value and time.time() < deadline:               # les deux ont pris leur place
            time.sleep(0.01)
        with socket.create_connection(("127.0.0.1", port), timeout=5) as third:
            try:
                assert third.recv(1) == b""                              # fermée sans réponse
            except ConnectionError:                                      # ou coupée net (Windows)
                pass
        for s in held:
            s.close()
        while srv.seats._value < 2 and time.time() < deadline:
            time.sleep(0.01)
        assert ask(port, "GET", "/api/health")[0] == 200
    finally:
        srv.shutdown()
        srv.server_close()
    assert ps.serve(app, "127.0.0.1", 0).server_close() is None


def test_a_silent_visitor_is_sent_away(tmp_path):
    app = ps.build_app(_cfg(tmp_path), demo=True, password=SECRET)
    assert ps.make_handler(app, internet(PUBLIC)).timeout == entrees.PATIENCE
    assert ps.make_handler(app).timeout is None


# ---------- L'ouverture ----------

def test_the_public_address_is_never_open_without_a_password(tmp_path, monkeypatch):
    assert ps.public_door({}) is None and ps.public_door({"PANEL_PUBLIC_URL": " "}) is None
    assert ps.public_door({"PANEL_PUBLIC_URL": "https://bot.example.org/", "PANEL_PASSWORD": SECRET}) == internet(PUBLIC)
    with pytest.raises(BadSettings, match="PANEL_PASSWORD"):
        ps.public_door({"PANEL_PUBLIC_URL": PUBLIC})
    with pytest.raises(BadSettings, match="PANEL_PUBLIC_URL"):
        ps.public_door({"PANEL_PUBLIC_URL": "http://bot.example.org", "PANEL_PASSWORD": SECRET})
    monkeypatch.setenv("PANEL_PUBLIC_URL", PUBLIC)
    monkeypatch.delenv("PANEL_PASSWORD", raising=False)
    with pytest.raises(BadSettings, match="PANEL_PASSWORD"):
        ps.main(_cfg(tmp_path), port=0, open_browser=False)


def test_a_busy_port_leaves_the_rest_of_the_panel_open(tmp_path, monkeypatch, capsys):
    app = ps.build_app(_cfg(tmp_path), demo=True, password=SECRET)
    with socket.create_server(("127.0.0.1", 0)) as busy:
        monkeypatch.setenv("PANEL_PUBLIC_PORT", str(busy.getsockname()[1]))
        assert ps.open_public(app, internet(PUBLIC)) is None
    assert app.doors == [HERE] and "PANEL_PUBLIC_PORT" in capsys.readouterr().err
    monkeypatch.setenv("PANEL_PUBLIC_PORT", "0")
    httpd = ps.open_public(app, internet(PUBLIC))
    try:
        assert app.doors == [HERE, internet(PUBLIC)] and PUBLIC in capsys.readouterr().out
        assert ask(httpd.server_address[1], "GET", "/api/health")[0] == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.skipif(os.name == "nt", reason="Windows ne prévient pas un programme qu'il ferme")
def test_the_server_closes_the_panel_properly(tmp_path):
    """SIGTERM, ce qu'envoient Docker et systemd : le panneau finit et rend 0."""
    env = {**os.environ, "TG_DOSSIER": str(tmp_path), "PYTHONUNBUFFERED": "1", "PYTHON_DOTENV_DISABLED": "1"}
    root = os.path.dirname(os.path.dirname(os.path.abspath(ps.__file__)))
    p = subprocess.Popen([sys.executable, os.path.join(root, "trendguard_bot.py"), "panel", "--demo", "--no-open", "--port", "0"],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=env, cwd=root)
    try:
        for line in p.stdout:
            if "Ctrl+C" in line:
                break
        time.sleep(1.0)                                                  # le temps d'écouter
        p.send_signal(signal.SIGTERM)
        assert p.wait(30) == 0
    finally:
        p.kill()
        p.stdout.close()
