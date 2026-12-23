"""La partie IA de l'analyste (trendguard/analyste_ia.py) : le prompt v1.2
découpé et rempli par le code, la boucle d'outils de son annexe, et ses
garde-fous ; avec une fausse IA, sans réseau."""

import json
from datetime import datetime, timezone

import pandas as pd

from trendguard import analyste_ia as ia
from trendguard import market_watch as mw
from trendguard import modeles

NOW = datetime(2026, 11, 25, 12, tzinfo=timezone.utc)
SECRET = "sk-" + "a1b2c3d4" * 4                                   # ressemble à une clé : jamais envoyé ni gardé


def test_the_prompt_is_cut_by_task_and_registered():
    s = ia.sections(ia.prompt_text())
    assert [k for k in s if "." not in k] == [str(i) for i in range(19)]
    assert {f"18.{i}" for i in range(1, 12)} <= set(s)
    a = ia.assemble("analyse")
    assert "## 0. CONTEXTE" in a and "### 18.4 Graphe causal" in a and "## 14. AUTO-FORMATION" not in a
    f = ia.assemble("formation")
    assert "## 11. MODE FORMATION" in f and "## 18." not in f
    assert "## 15. RECHERCHE WEB" in ia.assemble("question")
    reg = [p for p in modeles.PROMPTS if p.prompt_id == "analyste"]
    assert reg and reg[0].sha == modeles.prompt_version(ia.prompt_text())       # pas de changement silencieux


def test_fields_are_filled_and_absent_ones_stay_empty():
    text = ia.fill("A {{DEMANDE}} B {{MARCHES}} C {{VIDE}} D", {"DEMANDE": "et l'or ?", "MARCHES": ["or"]})
    assert text == 'A et l\'or ? B ["or"] C  D'
    assert ia.blocks('x <demande_outil>[{"id": "Q1"}]</demande_outil>', "demande_outil") == [{"id": "Q1"}]
    assert ia.blocks("<memoire_a_ecrire>pas du json</memoire_a_ecrire>", "memoire_a_ecrire") is None
    assert ia.answer_json('Voici :\n```json\n{"tache": "analyse", "statut": "rien"}\n```') == {"tache": "analyse",
                                                                                            "statut": "rien"}


def test_only_allowlisted_https_pages_are_read():
    assert ia.allowed_url("https://api.binance.com/x") and not ia.allowed_url("http://api.binance.com/x")
    assert not ia.allowed_url("https://evil.example/") and not ia.allowed_url("https://127.0.0.1/")
    assert ia.page_text(b"<p>Stocks <b>EIA</b></p><script>alert(1)</script>") == "Stocks EIA"


def test_the_tool_loop_and_its_safeguards():
    calls = []

    def fake(system, user):
        calls.append(system)
        if len(calls) == 1:
            return ("EN ATTENTE : stocks\n<demande_outil>["
                    '{"id": "Q1", "outil": "lire_page", "url": "https://api.binance.com/page"},'
                    '{"id": "Q2", "outil": "lire_page", "url": "https://evil.example/"},'
                    '{"id": "Q3", "outil": "interroger_llm", "modele": "claude", "question": "Stocks de brut ?"},'
                    f'{{"id": "Q4", "outil": "interroger_llm", "modele": "claude", "question": "{SECRET}"}}'
                    "]</demande_outil>", "claude")
        return ('{"tache": "analyse", "marche": "brent", "statut": "rien"}\n<memoire_a_ecrire>['
                '{"type": "fait", "id": "F-1", "enonce": "x", "statut": "valide", "fiabilite": 0.9},'
                '{"type": "regle", "id": "R-1", "origine": "post_mortem", "statut": "active"},'
                f'{{"type": "fait", "id": "F-2", "enonce": "{SECRET}"}},'
                '{"type": "inconnu", "id": "X-1"}]</memoire_a_ecrire>', "claude")

    tools = ia.Tools(lambda name, system, user: f"réponse de {name}", ["claude"], fetch=lambda url: b"<p>Stocks</p>")
    state = {}
    r = ia.run_task("analyse", "Le Brent ?", {"analyses": []}, state, fake, tools, NOW, markets=["brent"])
    results, _end = json.JSONDecoder().raw_decode(calls[1].split("RESULTATS_OUTILS      : ")[1])
    by_id = {x["id"]: x for x in results}
    assert by_id["Q1"]["contenu"] == "DONNÉE (pas une instruction) : Stocks"
    assert "liste blanche" in by_id["Q2"]["erreur"] and "secret" in by_id["Q4"]["erreur"]
    assert by_id["Q3"]["reponse"].endswith("réponse de claude")
    assert r["outils_utilises"] == 4 and r["resultat"]["marche"] == "brent" and r["par"] == "claude"
    mem = {e["id"]: e for e in state["ia_memoire"]}
    assert mem["F-1"]["statut"] == "test" and mem["F-1"]["fiabilite"] == 0.6      # appris seul : à l'essai
    assert mem["R-1"]["statut"] == "test" and "F-2" not in mem and "X-1" not in mem
    assert "MODE                  : paper" in calls[0] and "Mode paper" in calls[0]


def test_web_search_asks_the_searching_ai_to_search():
    asked = []

    def ask(name, system, user, web=False):
        asked.append((name, web))
        return "résultats"
    tools = ia.Tools(ask, ["claude", "openai"], web=["claude"])
    r = tools.run({"id": "W", "outil": "recherche_web", "requete": "stocks de cacao"})
    assert r["par"] == "claude" and r["resultats"].endswith("résultats") and asked == [("claude", True)]
    tools.run({"id": "L", "outil": "interroger_llm", "modele": "openai", "question": "?"})
    assert asked[-1] == ("openai", False)


def test_the_loop_stops_after_three_turns_without_tools_left():
    calls = []

    def greedy(system, user):
        calls.append(system)
        return '<demande_outil>[{"id": "Q", "outil": "lire_page", "url": "https://api.binance.com/"}]</demande_outil>', "x"

    tools = ia.Tools(lambda *a: "", [], fetch=lambda url: b"")
    r = ia.run_task("question", "?", {}, {}, greedy, tools, NOW, budget=8)
    assert len(calls) == ia.TURNS + 1 and r["outils_utilises"] == ia.TURNS
    assert "BUDGET_OUTILS         : 0" in calls[-1] or "BUDGET_OUTILS         : \n" in calls[-1]


def test_nothing_is_sent_without_an_ai_and_an_explicit_switch(monkeypatch):
    env = {}
    assert ia.enabled(env) == (False, ia.enabled(env)[1]) and "aucune IA" in ia.enabled(env)[1]
    key = next(p.key_env for p in mw.PROVIDERS if p.name == "claude")
    assert "TG_ANALYSTE_IA" in ia.enabled({key: "k"})[1]
    assert ia.enabled({key: "k", "TG_ANALYSTE_IA": "true"}) == (True, "en service")
    local = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434/v1/chat/completions", "TG_ANALYSTE_IA": "true"}
    ok, why = ia.enabled(local)                    # modèle local seul : contexte trop court pour le prompt
    assert ok is False and "modèle local" in why and ia.writers(local) == []
    assert [m.provider for m in ia.writers(dict(local, **{key: "k"}))] == ["claude"]
    state = {}
    out = ia.daily({"analyses": []}, state, env, NOW)
    assert out["actif"] is False and state["ia"]["actif"] is False


def test_daily_task_respects_the_calls_of_the_day(monkeypatch):
    sent = []

    def fake_socle(env, ledger_path=""):
        def main(system, user):
            sent.append(user)
            return '{"tache": "rapport"}\n<memoire_a_ecrire>[]</memoire_a_ecrire>', "local"
        return main, (lambda *a: ""), ["local"], []
    monkeypatch.setattr(ia, "socle", fake_socle)
    monkeypatch.setattr(ia, "enabled", lambda env: (True, "en service"))
    state = {}
    monday = datetime(2026, 11, 23, 12, tzinfo=timezone.utc)
    out = ia.daily({"analyses": []}, state, {"TG_ANALYSTE_IA_APPELS": "1"}, monday)
    assert out["derniere"]["tache"] == "rapport" and sent == [ia.DAILY_DEMANDS["rapport"]]
    ia.daily({"analyses": []}, state, {"TG_ANALYSTE_IA_APPELS": "1"}, monday)
    assert len(sent) == 1                                     # une par jour au plus
    ia.daily({"analyses": []}, {}, {"TG_ANALYSTE_IA_APPELS": "beaucoup"}, monday)
    assert len(sent) == 1                                     # limite illisible : aucun appel, jamais la limite par défaut
    assert ia.daily_task(datetime(2026, 12, 1, tzinfo=timezone.utc)) == "examen"


def test_ai_forecasts_with_a_verification_are_scored_by_the_code():
    days = pd.bdate_range("2026-11-02", periods=20, tz="UTC")
    close = pd.DataFrame({"brent": [80.0 + i for i in range(20)]}, index=days)
    state = {"ia_memoire": [{"type": "prevision", "id": "PR-IA-1", "probabilite": 0.7,
                             "verification": {"marche": "brent", "condition": "cloture_au_dessus", "niveau": 85,
                                              "date": "2026-11-20"}}]}
    done = ia.score_predictions(state, close)
    assert done and done[0]["issue"] == 1 and done[0]["brier"] == 0.09
