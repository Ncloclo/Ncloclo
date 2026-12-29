"""Ce que partagent les essais de Rachelle : l'état d'un bot, des IA simulées,
une question posée à ses agents et le panneau de démonstration."""

import threading

import pytest

import trendguard_bot as tg
from panel import rachelle_sujets
from panel import server as ps
from panel.redacteur import WORDS_TOKENS
from trendguard import modeles

KEY = "k" * 20
LOCAL_URL = "http://127.0.0.1:11434/v1/chat/completions"
LOCAL = {"TG_LLM_LOCAL_URL": LOCAL_URL, "TG_LLM_LOCAL_MODEL": "qwen-essai"}       # le modèle local seul
BOTH = {"MISTRAL_API_KEY": KEY, **LOCAL}                                         # … et une IA en ligne
MODELS = (("mistral", "mistral-medium-latest"), ("local", "qwen-essai"))


def ctx():
    return {"status": {"mode": "paper", "state": "running", "equity": 10_120.0,
                       "start_equity": 10_000.0, "positions": 6, "max_positions": 8,
                       "drawdown_pct": -1.2, "regime_bull": True, "password": False,
                       "lan_urls": ["http://192.168.1.20:8765"],
                       "autonomy": {"autostart": True}},
            "news": {"items": [{"title": "Bitcoin monte", "source": "CoinDesk", "category": "crypto"},
                               {"title": "Le CAC recule", "source": "Le Monde", "category": "finance"}],
                     "markets": {"crypto": {"market_cap_usd": 2.9e12, "market_cap_change_24h_pct": 1.2,
                                            "btc_dominance_pct": 58.1},
                                 "fear_greed": {"value": 74, "label": "Avidité"},
                                 "quotes": [{"id": "cac40", "name": "CAC 40", "price": 8077.8,
                                             "change_pct": -0.35, "unit": ""}]},
                     "crypto_prices": {"btc": {"price": 84_000.0, "change_pct": 0.5}}},
            "reasoning": {"current": {"lines": ["Marché haussier.", "Aucun changement."]}}}


def approved(tmp_path, *models):
    """Un journal des IA où ces modèles (fournisseur, modèle) ont réussi leur
    banc : son chemin."""
    path = str(tmp_path / "trendguard_modeles.db")
    led = modeles.Ledger(path)
    for provider, model in models:
        led.bench_record("essai", modeles.bench_version(), {
            "provider": provider, "model": model, "accuracy": 1.0, "categories": {"faits": 1.0}, "p50_ms": 500,
            "cases": len(modeles.BENCH), "errors": 0, "passed": True, "note": ""})
    led.close()
    return path


class AIs:
    """Des IA simulées. Ce qu'écrit chacune : `local` (une partie de la
    réponse), `ligne` (une réponse entière), `fusion`, `mots` (une
    traduction) ; un texte, une panne, ou une fonction de ce qu'elle a lu.
    `asked` : (qui, ce qu'elle a lu, la demande entière)."""

    def __init__(self, **said):
        self.said, self.asked = said, []

    def __call__(self, url, payload, headers, timeout=0, **live):
        read = payload["messages"][-1]["content"]
        words = payload.get("max_tokens") == WORDS_TOKENS
        who = "mots" if words else "local" if "11434" in url else "fusion" if "RÉPONSES DES IA" in read else "ligne"
        self.asked.append((who, read, payload))
        text = self.said.get(who, "")
        text = text(read) if callable(text) else text
        if isinstance(text, Exception):
            raise text
        return {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}}

    def read(self, who):
        """Ce que cette IA a lu, à chaque fois."""
        return [read for name, read, _payload in self.asked if name == who]


def ask(orch, question, lang="fr", news=(), history=(), **kw):
    """Une question posée aux agents du bot : leur itinéraire et leur réponse
    (None : la réponse immédiate suffit)."""
    view = dict(ctx(), news={"items": list(news)})
    job = orch.start(question, list(history), view, rachelle_sujets.local_answer(question, view, lang), lang=lang, **kw)
    return orch.get(job["id"]) if job else None


def steps(snap):
    return {s["id"]: s for s in snap["steps"]}


@pytest.fixture
def demo_server(tmp_path):
    """L'adresse d'un panneau de démonstration qui répond vraiment."""
    cfg = tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                         lock_file=str(tmp_path / "tg.lock"), auto_diagnose_days=0)
    app = ps.build_app(cfg, demo=True)
    app.data.values()                    # les 520 valeurs d'exemple, calculées une fois : avant toute requête à délai
    httpd = ps.serve(app, "127.0.0.1", 0)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()
