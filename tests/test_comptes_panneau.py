"""La page « Comptes » du panneau : ce qu'elle montre, ce qu'elle règle, et ce
qu'elle ne fait jamais (écrire une clé ou un verrou, ouvrir le Live sans vous,
dire à Rachelle ce que contient votre compte Binance)."""
import json
import logging
import threading
from datetime import datetime, timedelta, timezone

import pytest
from dotenv import dotenv_values
from test_comptes import (  # noqa: F401  (home : un dossier du bot à part)
    ARMED,
    FULL_KEY,
    OPEN,
    RIGHTS,
    SHUT,
    _live,
    _paper,
    _real,
    home,
)
from test_panel import _cfg, _json, _req, demo_server  # noqa: F401

import v29
from panel import comptes as page_comptes
from panel import server as ps
from panel.control import BotControl
from panel.data import BotData
from trendguard import autonomy, comptes, config, systeme

SWITCH, CAPITAL, DEMO = "/api/accounts/switch", "/api/accounts/capital", "/api/accounts/demo"
# Un compte Démo de 10 000 USDT dont 2 500 sont confiés au bot : 40 USDT gagnés, une position ouverte.
TRIAL = {"started_at": "2026-12-20T00:02:00+00:00", "start_equity": 2_500.0,
         "capital_basis": {"paper_capital": 10_000.0, "max_capital": 2_500.0},
         "trades": [{"asset": "ltc", "pnl": 40.0}], "realized_pnl_total": 40.0,
         "paper": {"cash": 9_439.4, "holdings": {"btc": {
             "qty": 0.01, "entry": 60_000.0, "stop": 54_000.0, "risk_quote": 60.0, "cost": 600.6,
             "entry_date": "2026-12-21T00:02:00+00:00"}}},
         "paper_archive": [{"capital": 150.0, "started_at": "2026-12-01T00:00:00+00:00", "ended_at": "2026-12-20T00:00:00+00:00",
                            "trades": [1], "realized_pnl_total": -1.3}]}


class Quotes:
    """Les cours, sans réseau."""

    def __init__(self, **prices):
        self.prices = prices

    def everything(self):
        return {a: (p, 0.0) for a, p in self.prices.items()}, False

    def tickers(self, bases):
        return {a: {"price": self.prices[a], "change": 0.0} for a in bases if a in self.prices}, False


def _app(g, **prices):
    """Le vrai panneau, sur la vraie base du bot ; ni réseau ni programme lancé.
    `app.clock[0]` : son horloge."""
    market = Quotes(**(prices or {"btc": 66_000.0}))
    app = ps.PanelApp(g, BotData(g, market), market, BotControl(g), None)
    app.clock, app.reads = [1_000.0], []
    app.accounts.clock = lambda: app.clock[0]
    app.accounts.read = lambda *asked: app.reads.append(asked[:3]) or _real()
    app.accounts.measure = lambda: SHUT
    return app


def _keep(g, state):
    store = v29.Store(g.db_file, logging.getLogger("essai"))
    store.set_kv(systeme.STATE_KEY, state)
    store.close()


def _write(home, **settings):                                                             # noqa: F811
    """Vous, dans le fichier .env."""
    (home / ".env").write_text("".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf-8")


@pytest.fixture
def launched(monkeypatch):
    """Les programmes que le panneau aurait lancés."""
    seen = []
    monkeypatch.setattr(autonomy, "launch_tool", lambda g, args, log: seen.append(args) or True)
    return seen


# ---------- Ce que la page montre ----------

def test_the_page_shows_the_three_accounts(home):                                         # noqa: F811
    g = _paper(home, max_capital=2_500.0)
    _keep(g, TRIAL)
    page = _app(g).accounts.view()
    demo, live = page["demo"], page["live"]
    assert page["mode"] == "paper" and page["here"] and not page["example"] and page["last"] is None
    assert (demo["value"], demo["invested"], demo["free"]) == (pytest.approx(10_099.4), pytest.approx(660.0), 9_439.4)
    assert (demo["capital"], demo["trades"], demo["positions"], demo["waiting"]) == (10_000.0, 1, 1, False)
    assert (demo["bot"]["value"], demo["bot"]["free"]) == (pytest.approx(2_599.4), pytest.approx(1_939.4))
    assert demo["bot"]["outside"] == pytest.approx(7_500.0) and demo["past"][0]["capital"] == 150.0
    assert not live["linked"] and live["account"] is None and not live["ready"] and live["bot"] is None
    assert [s["key"] for s in live["steps"]] == ["cle", "droits", "capital", "porte", "verrous"]
    assert "NaN" not in json.dumps(page)
    g = _paper(home, max_capital=2_500.0, paper_capital=5_000.0)                          # une autre somme, écrite depuis
    asked = _app(g, eth=2_000.0).accounts.view()["demo"]
    assert asked["waiting"] and asked["asked"] == 5_000.0 and asked["value"] == pytest.approx(10_039.4)      # sans cours : au prix d'achat


def test_an_unreadable_base_is_said_never_shown_as_an_empty_account(home):                # noqa: F811
    g = _paper(home)
    (home / "trendguard_paper.db").write_bytes(b"abime" * 400)
    app = _app(g)
    page = app.accounts.view()
    assert page["demo"]["unread"] and "value" not in page["demo"] and page["live"]["steps"]
    code, answer = app.api("POST", DEMO, {}, {"sum": "5000"})
    assert code == 503 and answer["error"] and not (home / ".env").exists()               # un essai illisible ne s'efface pas


def test_binance_is_read_when_asked_and_once_a_minute(home):                              # noqa: F811
    app = _app(_paper(home))
    assert app.api("GET", "/api/accounts", {"real": ["1"]}, {})[1]["live"]["account"] is None and not app.reads      # aucune clé
    _write(home, **FULL_KEY)
    assert app.accounts.view()["live"]["account"] is None and not app.reads               # rien demandé : rien lu
    seen = app.api("GET", "/api/accounts", {"real": ["1"]}, {})[1]
    assert seen["live"]["account"]["total"] == 2_000.0 and app.reads == [("cle-fictive", "secret-fictif", False)]
    assert "secret-fictif" not in json.dumps(seen) and "cle-fictive" not in json.dumps(seen)
    app.clock[0] += 30
    assert app.accounts.view(True)["live"]["account"]["total"] == 2_000.0 and len(app.reads) == 1
    app.clock[0] += 31
    app.accounts.view(True)
    assert len(app.reads) == 2
    _write(home, **{**FULL_KEY, "BINANCE_API_KEY": "une-autre"})                          # une autre clé, un autre compte
    assert app.accounts.view()["live"]["account"] is None
    app.accounts.view(True)
    assert app.reads[-1][0] == "une-autre"


def test_rachelle_is_never_told_what_your_binance_account_holds(home):                    # noqa: F811
    """Une réponse écrite avec « Approfondir » peut passer par une IA en ligne."""
    _write(home, **FULL_KEY)
    app = _app(_paper(home))
    app.accounts.read = lambda *a: _real(total=4_321.98, free=1_234.56,
                                         assets=[{"asset": "BTC", "qty": 0.0468, "value": 3_087.42}])
    assert app.accounts.view(True)["live"]["account"]["free"] == 1_234.56                 # la page, elle, le montre
    told = json.dumps(app.accounts.told())
    assert not any(x in told for x in ("4321.98", "1234.56", "3087.42", "0.0468", "cle-fictive", "secret-fictif"))
    assert "jamais ne retire" in app.accounts.told()["live"]["steps"][1]["label"]
    assert set(app.accounts.told()["live"]["steps"][0]) == {"key", "label", "ok", "todo"}
    assert app.accounts._seen[2] is not None and len(app.reads) == 0


def test_in_live_the_page_counts_what_the_bot_manages(home):                              # noqa: F811
    _write(home, **FULL_KEY, **ARMED)
    g = _live(home, max_capital=500.0, live_capital=500.0)
    _keep(g, {"realized_pnl_total": 130.0, "realized_before": 100.0})                     # 100 gagnés avant la somme d'aujourd'hui
    app = _app(g)
    assert app.accounts.view()["live"]["bot"] is None                                     # le compte n'est pas encore lu
    page = app.accounts.view(True)
    assert page["mode"] == "live" and page["live"]["bot"]["value"] == pytest.approx(530.0)
    assert page["live"]["bot"]["outside"] == pytest.approx(970.0) and page["demo"]["asked"] == 10_000.0
    (home / "trendguard_live.db").write_bytes(b"abime" * 400)
    assert app.accounts.view(True)["live"]["unread"]


# ---------- Ce qu'elle règle ----------

def test_a_sum_is_written_and_the_whole_panel_follows(home):                              # noqa: F811
    _write(home, TG_PAPER_CAPITAL="150", TG_UNIVERSE="BTC")
    g = _paper(home, paper_capital=150.0)
    _keep(g, {**TRIAL, "capital_basis": {"paper_capital": 150.0, "max_capital": 0.0}})
    app = _app(g)
    code, done = app.api("POST", DEMO, {}, {"sum": "10 000"})
    assert code == 200 and "10 000 USDT" in done["message"] and done["accounts"]["demo"]["waiting"]
    assert app.g.paper_capital == app.data.g.paper_capital == app.control.g.paper_capital == 10_000.0
    assert app.api("POST", DEMO, {}, {"capital": "3000"})[0] == 200 and app.g.max_capital == 3_000.0
    assert app.api("POST", CAPITAL, {}, {"sum": "500"})[0] == 200 and app.g.live_capital == 500.0
    assert dotenv_values(home / ".env") == {"TG_PAPER_CAPITAL": "10000", "TG_UNIVERSE": "BTC", "TG_PAPER_MAX_CAPITAL": "3000",
                                            "TG_MAX_CAPITAL": "500"}
    for path, body, why in ((DEMO, {"sum": "12"}, "entre 100 USDT"), (DEMO, {}, "un nombre seul"), (DEMO, {"capital": "99999"}, "entre"),
                            (CAPITAL, {"sum": "10"}, "entre 100 USDT"), (CAPITAL, {}, "un nombre seul"),
                            (CAPITAL, {"sum": "500"}, "déjà de 500")):
        code, answer = app.api("POST", path, {}, body)
        assert code == 400 and why in answer["error"], (path, body, answer)


def test_the_live_asks_for_every_step_and_the_phrase(home, launched):                     # noqa: F811
    """AC-017 : la seule action critique du panneau. Tant qu'une étape manque,
    rien n'est lancé, même la phrase recopiée ; et rien n'est jamais écrit pour
    vous dans `.env`."""
    app = _app(_paper(home, live_capital=500.0))

    def ask(phrase=comptes.PHRASE):
        app.clock[0] += page_comptes.KEPT_SEC + 1                                         # tout est mesuré de nouveau
        code, answer = app.api("POST", SWITCH, {}, {"to": "live", "phrase": phrase})
        assert code == 200 or not launched
        return code, answer.get("error", "")
    written = {}
    for missing, more in (("est relié", FULL_KEY), ("Le capital du bot est fixé", {"TG_MAX_CAPITAL": "500"}), ("preuves en Démo", {}),
                          ("de votre main", ARMED)):
        code, why = ask()
        assert code == 400 and missing in why and "Le Live reste fermé" in why
        written.update(more)
        _write(home, **written)
        if "preuves" in missing:
            app.accounts.measure = lambda: OPEN
    app.accounts.read = lambda *a: _real(rights={**RIGHTS, "withdraw": True})             # la clé pourrait retirer votre argent
    assert "jamais ne retire" in ask()[1]
    app.accounts.read = lambda *a: {"ok": False, "why": "Binance ne répond pas."}         # non vérifié n'est pas fait
    assert "jamais ne retire" in ask()[1]
    app.accounts.read = lambda *a: _real()
    for wrong in ("", "oui", "passer en", None, True):
        assert ask(wrong) == (400, f"Recopiez « {comptes.PHRASE} » pour confirmer.")
    assert dotenv_values(home / ".env") == written and not launched
    code, _why = ask("passer en live")
    assert code == 200 and launched == [["comptes", "live", "--phrase", comptes.PHRASE]]
    assert dotenv_values(home / ".env") == written                                        # la suite revient à la commande, qui revérifie tout


def test_a_change_is_started_once_and_its_end_is_told(home, launched, monkeypatch):       # noqa: F811
    _write(home, **FULL_KEY, **ARMED, TG_MAX_CAPITAL="500")
    app = _app(_paper(home))
    app.accounts.measure = lambda: OPEN
    go = {"to": "live", "phrase": comptes.PHRASE}
    done = app.accounts.switch(go)
    assert done["accounts"]["last"]["ok"] is None and "AUTO" in done["message"]
    with pytest.raises(ValueError, match="déjà en cours"):
        app.accounts.switch(go)
    path, old = comptes.note_path(app.g), datetime.now(timezone.utc) - timedelta(seconds=page_comptes.PATIENCE_SEC + 60)
    autonomy.write_json(path, {**autonomy.read_json(path), "at": old.isoformat()})
    assert app.accounts.view()["last"] == {"at": old.isoformat(), "to": "live", "ok": False, "why": page_comptes.UNFINISHED}
    monkeypatch.setattr(autonomy, "launch_tool", lambda *a: False)
    with pytest.raises(ValueError, match="n'a pas pu démarrer"):
        app.accounts.switch(go)
    assert app.accounts.view()["last"]["ok"] is False and len(launched) == 1
    with pytest.raises(ValueError, match="déjà en service"):
        app.accounts.switch({"to": "paper"})


def test_the_return_waits_until_the_real_positions_are_sold(home, launched, monkeypatch):       # noqa: F811
    monkeypatch.setattr(v29, "DOTENV_KEYS", frozenset({"RUN_MODE"}))
    g = _live(home, max_capital=500.0, live_capital=500.0)
    store = v29.Store(g.db_file, logging.getLogger("essai"))
    ctx = v29.BotContext()
    p = ctx.position
    p.in_position, p.amount_held, p.buy_price, p.sl_price, p.cost_basis = True, 0.001, 60_000.0, 50_000.0, 60_060.0
    store.save_context(ctx, "live", key="ctx:BTC/USDT")
    app = _app(g)
    code, answer = app.api("POST", SWITCH, {}, {"to": "paper"})
    assert code == 400 and "position" in answer["error"] and not launched
    p.in_position = False
    store.save_context(ctx, "live", key="ctx:BTC/USDT")
    store.close()
    assert app.api("POST", SWITCH, {}, {"to": "paper"})[0] == 200 and launched[0][:2] == ["comptes", "retour"]


def test_a_mode_given_at_launch_is_not_changed_here(home, launched, monkeypatch):         # noqa: F811
    monkeypatch.setenv("RUN_MODE", "paper")                                               # Docker : .env ne le commande pas
    _write(home, **FULL_KEY, **ARMED, TG_MAX_CAPITAL="500")
    app = _app(_paper(home))
    app.accounts.measure = lambda: OPEN
    code, answer = app.api("POST", SWITCH, {}, {"to": "live", "phrase": comptes.PHRASE})
    assert code == 400 and "au lancement" in answer["error"] and not launched


# ---------- De loin, et en démonstration ----------

def test_real_money_is_set_only_on_the_computer_of_the_bot(tmp_path):
    """Panneau ouvert au réseau : on voit ses comptes et on règle la Démo ;
    l'argent réel attend que vous soyez devant l'ordinateur du bot."""
    app = ps.build_app(_cfg(tmp_path), demo=True, password="secret-du-panneau", loopback=False)
    httpd = ps.serve(app, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        assert _json(base + "/api/accounts")[0] == 401
        _code, headers, _b = _req(base + "/api/login", method="POST", body={"password": "secret-du-panneau"})
        mine = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        code, page = _json(base + "/api/accounts", headers=mine)
        assert code == 200 and page["here"] is False
        for path, body in ((CAPITAL, {"sum": 300}), (SWITCH, {"to": "live", "phrase": comptes.PHRASE})):
            code, answer = _json(base + path, method="POST", body=body, headers=mine)
            assert code == 403 and "ce PC" in answer["error"], path
        assert _json(base + DEMO, method="POST", body={"sum": 5_000}, headers=mine)[0] == 200
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_demonstration_touches_nothing(demo_server, monkeypatch):                     # noqa: F811
    base, _app_ = demo_server
    monkeypatch.setattr(config, "set_env_vars", lambda *a, **k: 1 / 0)
    monkeypatch.setattr(autonomy, "launch_tool", lambda *a, **k: 1 / 0)
    code, page = _json(base + "/api/accounts?real=1")
    demo, live = page["demo"], page["live"]
    assert code == 200 and page["example"] and live["account"]["total"] > 0 and not live["ready"]
    assert demo["capital"] == 10_000 and demo["bot"]["whole"] and len(demo["past"]) == 1
    assert demo["value"] == pytest.approx(_json(base + "/api/status")[1]["equity"], rel=0.01)       # la même somme que le tableau de bord
    code, done = _json(base + DEMO, method="POST", body={"sum": "5 000"})
    after = done["accounts"]["demo"]
    assert code == 200 and (after["capital"], after["value"], after["positions"]) == (5_000, 5_000, 0) and len(after["past"]) == 2
    code, done = _json(base + DEMO, method="POST", body={"capital": 1_000})
    assert code == 200 and done["accounts"]["demo"]["bot"]["outside"] == 4_000
    code, done = _json(base + CAPITAL, method="POST", body={"sum": 300})
    assert code == 200 and next(s for s in done["accounts"]["live"]["steps"] if s["key"] == "capital")["ok"]
    code, answer = _json(base + SWITCH, method="POST", body={"to": "live", "phrase": comptes.PHRASE})
    assert code == 400 and "démonstration" in answer["error"]
