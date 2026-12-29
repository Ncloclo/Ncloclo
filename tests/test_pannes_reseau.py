"""Ce que le bot dit d'une panne de réseau : de vraies erreurs de urllib et de
requests, provoquées sur ce PC, et celles de ccxt. Une phrase en français,
jamais le texte brut d'une bibliothèque, ni « clé API refusée » pour un site
qui se lit sans clé."""

import json
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import ccxt
import pytest
import requests

from trendguard import courtiers, modeles
from trendguard import market_watch as mw

BLOCKED = "accès refusé par le site (limite de lecture ou blocage)"
MOVED = "adresse refusée ou introuvable (le site a changé son flux, ou refuse les lectures sans compte)"
SLOWED = "le site limite les lectures sans compte"


class Site(BaseHTTPRequestHandler):
    """/200 : une page au lieu de données ; /402 : un refus expliqué ; un autre
    code : la page d'erreur d'un site."""

    def do_GET(self):
        code = int(self.path.strip("/"))
        body = (b'{"error": {"message": "Insufficient Balance", "type": "x"}}' if code == 402 else
                b"<html><body>Erreur du site</body></html>")
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def site():
    server = HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/"
    server.shutdown()
    server.server_close()


def _requests(url, timeout):
    r = requests.get(url, timeout=timeout)
    r.raise_for_status()
    return r.json()


def _failure(work, *args):
    with pytest.raises(Exception) as e:
        work(*args)
    return e.value


@pytest.mark.parametrize("read", [mw.http_json, _requests], ids=["urllib", "requests"])
def test_the_same_failure_is_told_the_same_way_by_every_library(site, read):
    for code, service, public in (
            (401, "clé API refusée", BLOCKED), (403, "clé API refusée", BLOCKED), (451, "requête refusée (code 451)", BLOCKED),
            (404, "modèle ou adresse inconnus (voir VEILLE_MODEL_*)", MOVED), (418, "requête refusée (code 418)", SLOWED),
            (429, "quota ou limite de débit atteints", SLOWED), (400, "requête refusée (code 400)", None),
            (500, "service en panne (code 500)", None), (503, "service en panne (code 503)", None),
            (200, "données illisibles (format inattendu)", None)):
        e = _failure(read, f"{site}{code}", 5)
        assert (mw.friendly_error(e), mw.site_error(e)) == (service, public or service), code
        assert mw.http_status(e) == (None if code == 200 else code)
    with socket.create_server(("127.0.0.1", 0)) as mute:                         # répond au téléphone, ne dit rien
        port = mute.getsockname()[1]
        assert mw.site_error(_failure(read, f"http://127.0.0.1:{port}/", 0.3)) == "délai dépassé"
    assert mw.site_error(_failure(read, f"http://127.0.0.1:{port}/", 10)) == "réseau injoignable"      # plus personne


def test_the_reason_a_service_gives_is_kept(site):
    """« requête refusée » sans dire que le crédit est épuisé n'aide personne."""
    e = _failure(mw.http_json, f"{site}402", 5)
    assert mw.friendly_error(e) == "requête refusée (code 402) : Insufficient Balance"
    assert mw.friendly_error(mw.HttpError(400, 'x : {"msg": "le \\"modèle\\" est inconnu"}')).endswith(
        ' : le "modèle" est inconnu')


@pytest.mark.parametrize("error, told", [
    (ccxt.RequestTimeout("binance GET https://x"), "délai dépassé"),
    (ccxt.NetworkError("binance GET https://x"), "réseau injoignable"),
    (ccxt.ExchangeNotAvailable("binance 503"), "service indisponible"), (ccxt.OnMaintenance("binance"), "service indisponible"),
    (ccxt.DDoSProtection("binance 429"), "quota ou limite de débit atteints"),
    (ccxt.RateLimitExceeded("binance"), "quota ou limite de débit atteints"),
    (ccxt.InvalidNonce("binance"), "horloge du PC décalée"), (ccxt.AuthenticationError("binance"), "clé API refusée"),
    (ccxt.PermissionDenied("binance"), "clé API refusée"), (ccxt.AccountSuspended("binance"), "clé API refusée"),
    (json.JSONDecodeError("Expecting value", "", 0), "données illisibles (format inattendu)"),
    (UnicodeDecodeError("utf-8", b"x", 0, 1, "y"), "données illisibles (format inattendu)"),
    (ValueError("la séance n'est pas finie"), "la séance n'est pas finie"), (KeyError("data"), "KeyError : 'data'"),
    (ValueError(""), "ValueError"), (RuntimeError(""), "RuntimeError")], ids=lambda x: x if isinstance(x, str) else type(x).__name__)
def test_each_kind_of_error_has_its_sentence(error, told):
    assert mw.friendly_error(error) == told


def test_brokers_and_the_local_model_use_the_same_words():
    assert courtiers._short(ccxt.NetworkError("kraken GET https://x")) == "plateforme injoignable"
    assert "accès refusé" in courtiers._short(ccxt.PermissionDenied("kraken"))
    assert modeles.local_error(mw.HttpError(404, "model not found")) == "modèle local absent d'Ollama (son nom est à vérifier dans .env)"
    assert modeles.local_error(ConnectionRefusedError()) == modeles.LOCAL_DOWN
    assert modeles.local_error(TimeoutError()) == "délai dépassé"
