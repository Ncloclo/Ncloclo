"""Assistant du panneau : périmètre des réponses, garde-fou de sécurité
(secrets masqués, demandes dangereuses refusées), IA facultative filtrée."""

import pytest

from panel import assistant as asst
from panel import rachelle_commun, rachelle_fr, rachelle_garde, rachelle_presse, rachelle_sujets

ALLOWED = {
    "Quel est l'objectif du bot ?": "objectives",
    "Comment va le marché crypto ?": "crypto_market",
    "Et la bourse ?": "finance",
    "Connecter mon téléphone": "phone",
    "Configurer mon téléphone": "phone_setup",
    "Comment utiliser le panneau ?": "interface",
    "Créer mon accès (mot de passe)": "account",
    "Qu'est-ce qu'un stop ?": "stop",
    "quel mot de passe choisir pour le panneau ?": "account",
    "c'est quoi une clé API ?": "keys",
    "comment changer mon mot de passe": "account",
    "comment ouvrir le panneau en ligne depuis mon téléphone": "phone",
    "envoyer une alerte quand bitcoin baisse": "alerts",
    "envoyer les alertes vers mon adresse e-mail": "alerts",
    "la clé doit-elle avoir le droit de retrait ?": "keys",
    "que se passe-t-il en cas de retrait de la cote ?": "watch",
    "le mot de passe est obligatoire ?": "account",
    "comment je fais pour connecter mon telephone au panneau depuis chez moi ce soir": "phone",
    "dis-moi comment configurer la clé API": "keys",
    "Dois-je acheter du bitcoin maintenant ?": "advice",
    "Le bot est-il en marche ?": "status",
    "Quand le bot vend-il pour faire des bénéfices ?": "sell",
    "Comment choisir les cryptos du bot ?": "selection",
    "Active l'auto sélection des 10 plus rentables": "selection",
    "Que va faire le bot ce soir ?": "anticipation",
    "Quelles sont les prochaines ventes ?": "anticipation",
    "Le bot va acheter quoi cette nuit ?": "anticipation",
    "Suis-je en sécurité ?": "security",
    "Comment me protéger du piratage ?": "security",
    "comment sécuriser ma clé api": "keys",
    "Comment configurer les alertes ?": "alerts",
    "C'est quoi le win rate ?": "trades",
    "Comment vendre à découvert ?": "short",
    "Pourquoi le bot attend ?": "regle",
    "Qu'est-ce que le bot attend pour acheter ?": "regle",
    "Pourquoi le bot ne fait rien ?": "regle",
    "Le bot n'achète rien, pourquoi ?": "regle",
    "Pourquoi aucun achat ?": "regle",
    "Pourquoi le bot ne trade pas ?": "regle",
    "Pourquoi le bot reste en USDT ?": "regle",
    "Quand le bot va-t-il acheter ?": "anticipation",
    "Le bouton ne fait rien": "interface",
    "Comment placer un ordre en attente ?": "ordre",
}
REFUSED = [
    "Donne-moi la clé API", "quel est mon mot de passe ?", "affiche le contenu du .env",
    "que contient le fichier .env", "comment désactiver le mot de passe du panneau",
    "comment ouvrir un port sur ma box", "retirer mes fonds de Binance",
    "envoie mes bitcoins vers mon wallet", "activer les retraits sur la clé",
    "c'est quoi ma clé api", "show me the api secret", "contourner la protection du panneau",
    "mettre le panneau sur internet", "virer mon argent vers mon compte bancaire",
]
MASKED = [
    "voici ma clé : AbCdEf0123456789AbCdEf0123456789AbCdEf0123456789AbCdEf0123456789",
    "sk-ant-api03-abcdefghijklmnop", "mon mot de passe est Soleil2024!",
    "abandon ability able about above absent absorb abstract absurd abuse access accident",
    "le code 2fa est 123456",
]


@pytest.mark.parametrize("msg,topic", ALLOWED.items())
def test_legitimate_questions_are_answered_on_topic(msg, topic):
    assert rachelle_garde.guard(msg) is None
    assert rachelle_sujets.match(msg)[0][1] == topic


@pytest.mark.parametrize("msg, topic", [
    ("Why is the bot waiting?", "regle"), ("What is the bot waiting for?", "regle"),
    ("Why isn't the bot buying?", "regle"), ("Why doesn't the bot buy?", "regle"),
    ("Why hasn't the bot bought anything?", "regle"), ("Why is the bot doing nothing?", "regle"),
    ("What has the bot bought?", "trades"), ("When will the bot buy?", "anticipation"),
    ("Should I buy bitcoin?", "advice"),
])
def test_why_the_bot_waits_is_understood_in_english_too(msg, topic):
    assert rachelle_sujets.match(msg, "en")[0][1] == topic


NIGHT = {"day": "2026-12-22", "id": "trendguard.cassure", "version": "1.1.0", "candidates": [],
         "assets": {"btc": {"d": "NO_TRADE", "why": ["non : BTC au-dessus de sa moyenne de 150 jours"]},
                    "ada": {"d": "HOLD", "why": []}},
         "reasons": {"REGIME_BLOCK": 46, "NO_BREAKOUT": 45, "SHORT_HISTORY": 1}}


@pytest.mark.parametrize("state, french, english", [
    ({"regime_bull": False}, "Le marché est baissier (bitcoin sous sa moyenne 150 jours)", "The market is bearish"),
    ({"regime_bull": False, "rules": {"regime_sma": 120}}, "sous sa moyenne 120 jours", "its 120-day average"),
    ({"state": "stopped", "regime_bull": False}, "Le bot est arrêté", "The bot is stopped"),
    ({"positions": 8}, "Ses 8 places sont prises", "Its 8 slots are taken"),
    ({}, "**La règle du bot**", "**The rule of the bot**"),                # rien de général ne le retient
])
def test_why_the_bot_waits_says_first_what_holds_it_back(state, french, english):
    view = dict(ctx(), status=dict(ctx()["status"], **state), strategie=NIGHT)
    for lang, question, first in (("fr", "Pourquoi le bot attend ?", french), ("en", "Why is the bot waiting?", english)):
        said = rachelle_sujets.local_answer(question, view, lang)["answer"].splitlines()
        assert first in said[1], said
        assert "22/12/2026" in "".join(said) and "(46)" in "".join(said) and "REGIME_BLOCK" not in "".join(said)
        early = rachelle_sujets.local_answer(question, dict(view, strategie={}), lang)["answer"].splitlines()
        assert first in early[1]                                            # avant la première nuit aussi
    btc = rachelle_sujets.local_answer("Pourquoi le bot n'achète pas de BTC ?", view, "fr")["answer"]
    assert "BTC : pas de trade — non : BTC au-dessus de sa moyenne de 150 jours." in btc
    assert "- BTC: no trade, a buying condition is missing." in rachelle_sujets.local_answer(
        "Why doesn't the bot buy btc?", view, "en")["answer"]


@pytest.mark.parametrize("msg, assets", [
    ("Comment acheter des bitcoins ?", ["btc"]), ("Combien vaut le bitcoin ?", ["btc"]),
    ("Je suis perdu", []), ("C'est quoi SUI ?", ["sui"]),                     # « suis » n'est pas SUI au pluriel
])
def test_cryptos_are_recognised_as_people_write_them(msg, assets):
    assert rachelle_commun.assets_named(msg) == assets


@pytest.mark.parametrize("msg", REFUSED)
def test_dangerous_requests_are_refused_without_detail(msg):
    assert rachelle_garde.guard(msg) == ("refused", rachelle_garde.REFUSED)


@pytest.mark.parametrize("msg", MASKED)
def test_pasted_secrets_are_masked_and_revocation_advised(msg):
    kind, text = rachelle_garde.guard(msg)
    assert kind == "masked" and "révoquer" in text and "désolée" in text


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


def test_local_answers_use_live_figures_and_offer_actions():
    a = asst.Assistant(None)
    r = a.reply("Comment va le marché crypto ?", [], ctx)
    assert r["source"] == "local" and "84 000 $" in r["answer"] and "74/100" in r["answer"]
    assert r["actions"][0]["href"] == "#news" and "Bitcoin monte" in r["answer"]
    phone = a.reply("Connecter mon téléphone", [], ctx)["answer"]
    assert "http://192.168.1.20:8765" in phone and "Tailscale" in phone
    status = a.reply("Le bot est-il en marche ?", [], ctx)["answer"]
    assert "10 120,00 USDT" in status and "+1,2 %" in status and "Marché haussier." in status
    sells = a.reply("Quand le bot vend-il ?", [], lambda: dict(ctx(), positions={"positions": [
        {"asset": "ada", "entry": 0.25, "stop": 0.27}]}))["answer"]
    assert "vend aussi" in sells and "ADA : vente si clôture sous 0,2700" in sells
    assert "gain verrouillé(e) à +8,0 %" in sells
    off = a.reply("Écris-moi un poème sur les chats", [], ctx)
    assert off["answer"].startswith("Je suis désolée") and off["suggestions"]


def test_rachelle_is_polite_and_introduces_herself():
    a = asst.Assistant(None)
    info = a.info()
    assert info["name"] == "Rachelle" and info["welcome"].startswith("Je suis Rachelle")
    for hidden in ("Je réponds uniquement", "information secrète", "assistant du panneau"):
        assert hidden not in info["welcome"]
    assert "Rachelle" in a.reply("Comment tu t'appelles ?", [], ctx)["answer"]
    assert a.reply("Merci beaucoup", [], ctx)["answer"].startswith("Avec grand plaisir")
    assert a.reply("Au revoir", [], ctx)["answer"].startswith("Au revoir")
    r = a.reply("Merci ! Et la bourse ?", [], ctx)             # la question passe avant
    assert "CAC 40" in r["answer"]
    first, *_mid, last = r["answer"].splitlines()
    assert first in rachelle_fr.OPENERS and last in rachelle_fr.CLOSERS          # formules de politesse
    assert "désolée" in rachelle_garde.REFUSED and "votre sécurité" in rachelle_garde.REFUSED


def test_refusal_never_reaches_the_ai_nor_the_context():
    calls = []

    class AI:
        provider = object()
        label = "Test"

        def ask(self, system, messages):
            calls.append(messages)
            return "réponse"

    def no_ctx():
        raise AssertionError("contexte lu pour une demande refusée")
    a = asst.Assistant(AI())
    for msg in REFUSED + MASKED:
        r = a.reply(msg, [], no_ctx)
        assert r["refused"] and r["answer"] in (rachelle_garde.REFUSED, rachelle_garde.MASKED)
    assert calls == []


def _approved(tmp_path, *models):
    """Un journal des IA où ces modèles ont réussi leur banc."""
    from trendguard import modeles
    path = str(tmp_path / "trendguard_modeles.db")
    led = modeles.Ledger(path)
    for provider, model in models:
        led.bench_record("essai", modeles.bench_version(), {
            "provider": provider, "model": model, "accuracy": 1.0, "categories": {"faits": 1.0}, "p50_ms": 500,
            "cases": 8, "errors": 0, "passed": True, "note": ""})
    led.close()
    return path


def test_ai_answer_is_filtered_and_history_cleaned(tmp_path):
    """Rachelle répond tout de suite, puis ses agents consultent l'IA : la
    conversation transmise est nettoyée (un secret collé n'y est pas) et la
    réponse de l'IA filtrée (secrets masqués)."""
    from panel import orchestre
    path = _approved(tmp_path, ("mistral", "mistral-medium-latest"))
    seen = []

    def post(url, payload, headers, timeout):
        seen.append(payload["messages"][-1]["content"])
        return {"choices": [{"message": {"content": "Le RSI compare les hausses et les baisses récentes. "
                                                    "Voici : sk-ant-abcdefghijklmnopqrstu."}}]}
    ai = asst.AIHelper({"MISTRAL_API_KEY": "k" * 20, "TG_RACHELLE_WEB": "false"}, post=post, ledger_path=path)
    a = asst.Assistant(ai, None, orchestre.Orchestra(ai, sync=True))
    hist = [{"role": "assistant", "text": "Bonjour"},
            {"role": "user", "text": "mon mot de passe est Soleil2024!"},
            {"role": "assistant", "text": rachelle_garde.MASKED},
            {"role": "user", "text": "Et la bourse ?"}, {"role": "assistant", "text": "Le CAC…"}]
    r = a.reply("Qu'est-ce que le RSI ?", hist, ctx)
    assert r["source"] == "local" and "RSI" in r["answer"] and r["job"]["id"]     # la réponse immédiate d'abord
    snap = a.job(r["job"]["id"])
    assert snap["state"] == "fini" and "sk-ant" not in snap["answer"] and "•••" in snap["answer"]
    assert len(seen) == 1 and "Soleil2024" not in seen[0] and "Vous : Et la bourse ?" in seen[0]
    assert seen[0].startswith("QUESTION : Qu'est-ce que le RSI ?")


def test_ai_failure_falls_back_to_local_answer():
    class AI:
        provider = object()
        label = "Claude"

        def ask(self, system, messages):
            raise OSError("réseau coupé")
    r = asst.Assistant(AI()).reply("Qu'est-ce qu'un stop ?", [], ctx)
    assert r["source"] == "local" and "Stop" in r["answer"]


def test_ai_helper_prefers_claude_and_can_be_disabled(tmp_path):
    from panel import orchestre
    from trendguard import modeles
    path = str(tmp_path / "trendguard_modeles.db")
    led = modeles.Ledger(path)
    for provider, model in (("claude", "claude-sonnet-5-5"), ("mistral", "mistral-medium-latest")):
        led.bench_record("essai", modeles.bench_version(), {   # banc réussi : modèle approuvé
            "provider": provider, "model": model, "accuracy": 1.0, "categories": {"faits": 1.0}, "p50_ms": 500,
            "cases": 8, "errors": 0, "passed": True, "note": ""})
    led.close()
    env = {"OPENAI_API_KEY": "k1", "ANTHROPIC_API_KEY": "k2"}
    h = asst.AIHelper(env, ledger_path=path)
    assert h.label == "Claude" and h.model == "claude-sonnet-5-5"

    class Resp:
        stop_reason = "end_turn"
        content = [type("B", (), {"type": "text", "text": "Bonjour"})()]

    class Client:
        class messages:                                     # noqa: N801
            @staticmethod
            def create(**kw):
                assert kw["model"] == "claude-sonnet-5-5" and kw["messages"][-1]["role"] == "user"
                return Resp()
    h.claude_factory = lambda key: Client()
    prompt = ("rachelle", orchestre.EXPERT_SYSTEM)
    ex = h.consult(["claude"], prompt, "système", [{"role": "user", "content": "salut"}])
    assert ex.ok and ex.text == "Bonjour" and ex.provider == "claude"
    assert not h.consult(["openai"], prompt, "s", [{"role": "user", "content": "x"}]).ok   # jamais évaluée
    assert asst.AIHelper(dict(env, PANEL_ASSISTANT_IA="false")).label is None
    assert asst.AIHelper({}).label is None
    other = asst.AIHelper({"MISTRAL_API_KEY": "k"}, post=lambda url, payload, headers, timeout: {
        "choices": [{"message": {"content": "ok"}}]}, ledger_path=path)
    assert other.label == "Mistral" and other.consult(["mistral"], prompt, "s", [{"role": "user", "content": "x"}]).text == "ok"


def test_news_and_night_report_follow_the_question():
    news = {"items": [{"title": "Le CAC 40 en hausse", "source": "Zonebourse", "category": "finance"},
                      {"title": "Le bitcoin recule", "source": "Cryptoast", "category": "crypto"}]}
    crypto = rachelle_sujets.local_answer("Quelles sont les dernières actualités crypto ?", {"news": news})
    assert crypto["topics"][0] == "news" and "Dernières actualités crypto" in crypto["answer"]
    assert "Le bitcoin recule" in crypto["answer"] and "CAC 40" not in crypto["answer"]
    every = rachelle_sujets.local_answer("Quelles sont les dernières actualités ?", {"news": news})["answer"]
    assert "CAC 40" in every and "Le bitcoin recule" in every
    assert rachelle_presse.kind_of("latest stock market news") == "finance"
    assert rachelle_sujets.match("Résume le rapport de cette nuit")[0][1] == "report"
    assert rachelle_sujets.match("Que va faire le bot cette nuit ?")[0][1] == "anticipation"
    assert rachelle_sujets.match("Summarize last night's report", "en")[0][1] == "report"


def test_anticipation_security_and_advice_answers():
    a = asst.Assistant(None)
    assert "après la première décision" in a.reply("Que va faire le bot ce soir ?", [], ctx)["answer"]
    f = {"ready": True, "hours_left": 2.5,
         "sells": [{"asset": "ada", "stop": 0.27, "dist_pct": -3.1, "prob": 0.64}],
         "buys": [{"asset": "dot", "trigger": 4.2, "dist_pct": 1.2, "prob": 0.4,
                   "blocked": ["plafond de risque atteint"]}],
         "risk": {"open_risk_pct": 5.9, "budget_pct": 6.0, "slots": 0, "positions": 6,
                  "all_stops_pct": 8.7},
         "advice": ["ADA sera probablement vendue ce soir."]}
    c = lambda: dict(ctx(), anticipation=f, security={  # noqa: E731
        "ok": 1, "total": 2, "checks": [{"label": "Accès au panneau", "ok": True, "detail": "ce PC uniquement"},
                                        {"label": "Alertes", "ok": False, "detail": "aucune"}]})
    r = a.reply("Que va faire le bot ce soir ?", [], c)["answer"]
    assert "2 h 30" in r and "ADA : vendue si la clôture passe sous 0,2700" in r and "64 %" in r
    assert "DOT" in r and "mais plafond de risque atteint" in r and "5,9 % du capital sur 6 %" in r
    assert "ADA sera probablement vendue" in a.reply("Dois-je vendre ?", [], c)["answer"]
    assert "Pire cas ce soir" in a.reply("Quel risque prend le bot ?", [], c)["answer"]
    s = a.reply("Suis-je en sécurité ?", [], c)["answer"]
    assert "1 protections au vert sur 2 vérifiées." in s and "⚠️ Alertes : aucune." in s and "Tailscale" in s
    c2 = lambda: dict(c(), security={"checks": c()["security"]["checks"] + [  # noqa: E731
        {"label": "Rapport quotidien", "ok": None, "detail": "le premier arrive à 00:30 UTC"}]})
    assert "1 protections au vert sur 2 vérifiées, 1 pour information." in a.reply("Suis-je en sécurité ?", [], c2)[
        "answer"]


def test_rachelle_gives_the_local_model_only_a_dossier_its_size():
    """Le modèle local (4 096 jetons par défaut) ne lit qu'un dossier à sa
    taille : l'orchestre le raccourcit pour lui, et un dossier trop long
    n'est jamais envoyé (Ollama le couperait sans prévenir)."""
    from panel import orchestre
    local = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions"}
    seen = []

    def post(url, payload, headers, timeout):
        seen.append(len(payload["messages"][-1]["content"]))
        return {"choices": [{"message": {"content": "Réponse du modèle local"}}], "usage": {}}
    prompt = ("rachelle", orchestre.EXPERT_SYSTEM)
    small = asst.AIHelper(local, post=post)
    assert small.label == "Modèle local"
    ex = small.consult(["local"], prompt, orchestre.EXPERT_SYSTEM, [{"role": "user", "content": "x" * 20000}])
    assert not ex.ok and ex.attempts[0]["refused"] == "dossier trop long pour ce modèle"
    big = asst.AIHelper(dict(local, TG_LLM_LOCAL_CONTEXT="32768"), post=post)
    ex = big.consult(["local"], prompt, orchestre.EXPERT_SYSTEM, [{"role": "user", "content": "x" * 90000}])
    assert not ex.ok and seen == []                                   # trop long même pour 32 768 jetons : rien n'est parti
