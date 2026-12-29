"""Conseiller de l'Atelier (panel/conseiller.py) : réponse approfondie (mémoire,
web, autres IA qui ne reçoivent que la question, harmonisation), questions du
bot gardées comme leçons, auto-diagnostic et propositions appliquées
seulement sur validation, par l'éditeur protégé. Aucun accès au réseau."""

import json
import subprocess
import urllib.parse
from decimal import Decimal
from types import SimpleNamespace

import pytest

import trendguard_bot as tg
from panel import assistant as pa
from panel import conseiller as cs
from panel import server as ps
from panel.bureau import Desk
from panel.demo import DemoControl, DemoData, DemoMarket, DemoNews
from trendguard import assimilation as asm
from trendguard import documents as doc
from trendguard import modeles

PRIVATE = "Le coffre de la tontine est chez Awa, rue des Jardins."
ATOM = ('<?xml version="1.0" encoding="UTF-8"?><feed xmlns="http://www.w3.org/2005/Atom"><entry>'
        "<id>http://arxiv.org/abs/2612.01234v1</id><title>Volatility targeting and stop losses</title>"
        "<summary>Stops scaled by volatility.</summary></entry></feed>").encode()


def Web():
    """Le web simulé (Wikipédia, arXiv) : jamais une phrase privée dans une adresse."""
    def fetch(url):
        assert "Awa" not in urllib.parse.unquote_plus(url)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
        if "wikipedia.org" in url and q.get("list") == "search":
            return json.dumps({"query": {"search": [{"pageid": 8}, {"pageid": 7}]}}).encode()
        if "wikipedia.org" in url:
            return json.dumps({"query": {"pages": {
                "7": {"title": "Volatilité", "extract": "La volatilité mesure la dispersion des rendements d'un actif : "
                                                        "plus le cours varie, plus le risque est grand."},
                "8": {"title": "Stop (film)", "extract": "Stop est un film sorti en 1972."}}}}).encode()
        if "arxiv.org" in url:
            return ATOM
        raise AssertionError(url)
    return fetch


def done(stdout=""):
    """Une commande terminée sans erreur."""
    return SimpleNamespace(stdout=stdout, stderr="", returncode=0)


def _advisor(tmp_path, env=None, run=None, editor=None):
    lib = doc.Library(str(tmp_path / "lib"))
    lib.add_text("Carnet", "La volatilité fixe la distance du stop. " + PRIVATE)
    env = {"TG_LLM_DB": str(tmp_path / "llm.db"), **(env or {})}
    lr = asm.Learner(lib, env, fetch=Web(), pause=0)
    return cs.Advisor(lr, editor, run=run or (lambda *a, **k: done("[]")))


def test_harmonize_keeps_what_the_ais_agree_on():
    out = cs.harmonize({
        "Claude": "La volatilité mesure l'amplitude des mouvements du marché. Les licornes adorent le chocolat noir.",
        "GPT": "La volatilité mesure l'amplitude des mouvements des prix du marché. Le stop suit cette volatilité."})
    assert "volatilité mesure l'amplitude" in out and "licornes" not in out
    assert cs.harmonize({}) == ""


def test_a_deep_answer_uses_memory_web_and_other_ais_but_sends_only_the_question(tmp_path, monkeypatch):
    env = {"ANTHROPIC_API_KEY": "k1", "OPENAI_API_KEY": "k2", "TG_LLM_PRIX_CLAUDE": "4/20",
           "TG_LLM_PRIX_OPENAI": "1/4"}
    adv = _advisor(tmp_path, env)
    sent = []

    def fake(purpose, prompt, user_text, call, env=None, base_privacy="", models=None, **kw):
        sent.append(user_text)
        return modeles.Execution(True, "La volatilité guide la distance du stop. Un stop large évite le bruit.",
                                 models[0].provider, models[0].model, cost_usd=Decimal("0.10"))
    monkeypatch.setattr(modeles, "execute", fake)
    q = "Comment la volatilité fixe-t-elle la distance du stop ?"
    r = adv.answer(q, {})
    assert sent == [q, q]                                    # la question seule, jamais vos documents
    titles = [x["title"] for x in r["sections"]]
    assert titles[0] == "Réponse" and "Ce que dit ma mémoire" in titles and "Sur le web (à vérifier)" in titles
    assert any(t.startswith("Avis des autres IA (à vérifier) · accord") for t in titles)
    assert "volatilité" in r["sections"][0]["text"] and "s'accordent" in r["sections"][0]["note"]
    web = next(x for x in r["sections"] if x["title"].startswith("Sur le web"))
    assert web["items"][0]["url"].startswith("https://")
    assert "Volatilité" in web["items"][0]["text"] and not any("film" in i["text"] for i in web["items"])   # hors sujet
    assert any("Awa" in i["text"] for i in next(x for x in r["sections"] if x["title"] == "Ce que dit ma mémoire")["items"])
    assert r["recommendations"][-1].startswith("Si cette réponse vous convient")
    kinds = [e["kind"] for e in adv.lib.entries()]
    assert "synthese" in kinds and kinds.count("avis_ia") == 2
    assert adv.view()["answers"][0]["id"] == r["id"]
    # Un secret n'est jamais traité.
    assert adv.answer("ma clé API est sk-abcdefghijklmnopqrstuvwxyz123456", {})["refused"]
    with pytest.raises(ValueError):
        adv.answer("  ", {})


def test_the_adviser_quotes_only_what_answers(tmp_path):
    """La même règle que Rachelle (trendguard/pertinence.py)."""
    adv = _advisor(tmp_path)
    adv.lib.add_text("Satan attend", "Satan attend est un dessin animé. Le bot attend un bus dans un film.")
    r = adv.answer("Pourquoi le bot attend ?", {})
    assert "Satan" not in json.dumps(r["sections"], ensure_ascii=False) and "mémoire : 0 passage(s)" in r["steps"]
    adv.lib.add_text("Cours", "== Histoire ==\nLes marchés sont anciens. " + "Ils changent. " * 30
                     + "\n== Définition ==\nLe spread est un écart entre deux prix. " + "Il varie. " * 40)
    r = adv.answer("C'est quoi le spread ?", {})
    assert "« […] Le spread est un écart" in json.dumps(r["sections"], ensure_ascii=False)


def test_the_adviser_says_when_the_web_does_not_answer(tmp_path):
    adv = _advisor(tmp_path)

    def cut(url):
        raise OSError("réseau coupé")
    adv.learner.fetch = cut
    r = adv.answer("Comment la volatilité fixe-t-elle la distance du stop ?", {})
    assert "web : 0 page(s) (Wikipédia (fr) sans réponse ; Wikipédia (en) sans réponse ; arXiv sans réponse)" in r["steps"]
    assert "Sur le web (à vérifier)" not in [x["title"] for x in r["sections"]]


def test_the_local_model_merges_everything_and_asks_its_questions(tmp_path, monkeypatch):
    adv = _advisor(tmp_path)
    seen = {}

    def local(env, prompt_id, system, text):
        seen["text"] = text
        return {"reponse": "Réponse fondue sur ce PC.", "questions": ["Quel est votre horizon ?"],
                "recommandations": ["Gardez un stop large."]}
    monkeypatch.setattr(asm, "local_json", local)
    r = adv.answer("Comment la volatilité fixe-t-elle la distance du stop ?", {})
    assert r["sections"][0]["text"] == "Réponse fondue sur ce PC." and "modèle local" in r["sections"][0]["note"]
    assert PRIVATE[:20] in seen["text"]                       # la mémoire privée ne va qu'au modèle local
    assert "Quel est votre horizon ?" in r["questions"] and "Gardez un stop large." in r["recommendations"]
    q = next(x for x in adv.view()["questions"] if x["text"] == "Quel est votre horizon ?")
    assert adv.reply(q["id"], "Cinq ans.")["ok"]
    assert adv.lib.lesson_for("Quel est votre horizon ?")["answer"] == "Cinq ans."
    assert all(x["id"] != q["id"] for x in adv.view()["questions"])


RUFF = [{"filename": str(cs.ROOT / "trendguard" / "outil.py"), "code": "F401",
         "fix": {"applicability": "safe"}},
        {"filename": str(cs.ROOT / "panel" / "autre.py"), "code": "E501", "fix": None}]


class FakeEditor:
    def __init__(self, protected=False):
        self.saved, self.protected = [], protected

    def read(self, path):
        return {"path": path, "content": "import os\nx = 1\n", "sha": "abc", "protected": self.protected}

    def save(self, path, content, message, base):
        self.saved.append((path, content, message, base))
        return {"ok": True, "message": "Gardé", "entry": {"id": "e1"}}


def _run(cmd, **kw):
    if "--output-format=json" in cmd:
        return done(json.dumps(RUFF))
    if "--stdin-filename" in cmd:
        return done("x = 1\n")
    if cmd[:2] == ["git", "status"]:
        return done(" M trendguard/outil.py\n M .vscode/settings.json\n")
    raise AssertionError(cmd)


def test_the_bot_diagnoses_itself_and_applies_only_what_you_approve(tmp_path):
    ed = FakeEditor()
    adv = _advisor(tmp_path, run=_run, editor=ed)
    assert adv.review()["count"] == 3
    v = adv.view()
    props = {p["title"]: p for p in v["proposals"]}
    fixable = props["Ruff : 1 remarque(s) dans trendguard/outil.py"]
    manual = props["Ruff : 1 remarque(s) dans panel/autre.py"]
    assert fixable["fix"] == "ruff" and not manual["fix"] and fixable["status"] == "nouvelle"
    assert "1 fichier(s) modifié(s) hors commit" in props
    assert not ed.saved                                       # rien n'est appliqué sans vous
    assert any("Ollama" in q["text"] for q in v["questions"])  # le bot vous pose ses questions
    r = adv.apply(fixable["id"])
    assert r["ok"] and ed.saved == [("trendguard/outil.py", "x = 1\n",
                                     "Conseiller : Ruff : 1 remarque(s) dans trendguard/outil.py", "abc")]
    assert {p["id"]: p for p in adv.view()["proposals"]}[fixable["id"]]["status"] == "appliquée"
    with pytest.raises(ValueError):
        adv.apply(manual["id"])                               # rien de préparé : à la main
    assert adv.dismiss(manual["id"])["ok"]
    adv.review()                                              # un nouveau diagnostic garde vos choix
    assert {p["id"]: p for p in adv.view()["proposals"]}[manual["id"]]["status"] == "écartée"
    locked = _advisor(tmp_path / "b", run=_run, editor=FakeEditor(protected=True))
    waiting = locked.lib.entries()[0]["id"]                   # une image chargée pendant qu'Ollama est fermé
    locked.lib._update(waiting, status="à relire", error="image pas encore décrite (modèle local arrêté : ouvrez Ollama)")
    locked.review()
    reread = {p["title"]: p for p in locked.view()["proposals"]}["1 fichier(s) à relire"]
    assert reread["why"] == "Carnet : image pas encore décrite (modèle local arrêté : ouvrez Ollama)"
    assert "« Relire »" in reread["advice"]                   # sa raison à lui, pas une liste d'outils à installer
    pid = next(p["id"] for p in locked.view()["proposals"] if p["fix"])
    with pytest.raises(ValueError, match="lecture seule"):
        locked.apply(pid)


def test_a_check_that_could_not_run_is_said_not_passed(tmp_path):
    """Lancé du vrai panneau, Ruff ne rendait rien : le diagnostic comptait
    « aucune remarque ». Un contrôle impossible se dit."""
    def titles(name, run):
        adv = _advisor(tmp_path / name, run=run, editor=FakeEditor())
        adv.review()
        return {p["title"] for p in adv.view()["proposals"]}
    unread = {"Qualité du code non vérifiée", "État du dépôt non vérifié"}
    assert not unread & titles("sain", lambda cmd, **kw: done("" if cmd[0] == "git" else "[]"))
    assert unread <= titles("muet", lambda cmd, **kw: SimpleNamespace(stdout="", stderr="", returncode=1))

    def absent(cmd, **kw):
        raise FileNotFoundError(cmd[0])
    assert unread <= titles("absent", absent)

    def stuck(cmd, **kw):
        if "--stdin-filename" in cmd:
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        return _run(cmd, **kw)
    ed = FakeEditor()
    adv = _advisor(tmp_path / "bloque", run=stuck, editor=ed)
    adv.review()
    pid = next(p["id"] for p in adv.view()["proposals"] if p["fix"])
    with pytest.raises(ValueError, match="Ruff n'a pas répondu"):
        adv.apply(pid)
    adv.run = lambda cmd, **kw: SimpleNamespace(stdout="", stderr="stream did not contain valid UTF-8", returncode=2)
    with pytest.raises(ValueError, match="pas pu lire ce fichier"):       # pas « déjà appliquée »
        adv.apply(pid)
    assert not ed.saved


def _cfg(tmp_path):
    return tg.GuardConfig(run_mode="paper", db_file=str(tmp_path / "tg.db"), log_file=str(tmp_path / "tg.log"),
                          lock_file=str(tmp_path / "tg.lock"), auto_diagnose_days=0)


def test_the_panel_routes_and_their_rights(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    market = DemoMarket()

    def app(loopback):
        return ps.PanelApp(_cfg(tmp_path), DemoData(market), market, DemoControl(), None, False, "", loopback, [],
                           news=DemoNews(), assistant=pa.Assistant(Desk(library=adv.lib)), library=adv.lib, advisor=adv)
    local = app(True)
    assert local.api("GET", "/api/conseiller", {}, {})[0] == 200
    assert local.api("POST", "/api/conseiller/review", {}, {})[1]["count"] == 3
    pid = next(p["id"] for p in adv.view()["proposals"] if p["fix"])
    # Sans éditeur ouvert, rien ne s'applique ; depuis le réseau, le droit EDIT_CODE est refusé.
    assert local.api("POST", "/api/conseiller/apply", {}, {"id": pid})[0] == 400
    assert app(False).api("POST", "/api/conseiller/apply", {}, {"id": pid})[0] == 403
    assert app(False).api("POST", "/api/conseiller/dismiss", {}, {"id": pid})[0] == 200
    demo = ps.build_app(_cfg(tmp_path), demo=True)
    assert demo.api("GET", "/api/conseiller", {}, {})[1] == {"disabled": "Atelier indisponible en démonstration"}
    assert demo.api("POST", "/api/conseiller/ask", {}, {"question": "x"})[0] == 400
