"""La conversation continue avec le modèle local (panel/dialogue.py) : ce qu'il
lit, ce qui s'affiche, l'arrêt, l'oubli, les pannes. Aucun vrai modèle : ses
réponses sont écrites ici, et Ollama n'est jamais appelé."""

import json
import threading
import time
import urllib.request

import pytest
from commun_rachelle import approved, ctx, demo_server  # noqa: F401

from panel import assistant as asst
from panel import dialogue as dlg
from panel import rachelle_sujets
from panel.bureau import Desk
from panel.consultation import AIHelper
from trendguard import modele_local, ollama

ENV = {"TG_LLM_LOCAL_URL": "http://127.0.0.1:11434", "TG_LLM_LOCAL_MODEL": "essai"}


class Model:
    """Un modèle qui dit, dans l'ordre, les réponses qu'on lui a écrites."""

    def __init__(self, *said):
        self.said, self.asked, self.during = list(said), [], None

    def __call__(self, url, payload, headers, timeout=0, leave=lambda: False, hear=None):
        modele_local._READS[0] += 1
        self.asked.append(payload)
        if payload.get("max_tokens") == 1:                       # lecture d'avance
            return {"choices": [{"message": {"content": ""}}], "usage": {}}
        text = self.said.pop(0)
        if isinstance(text, Exception):
            raise text
        words = text.split(" ")
        for n in range(1, len(words) + 1):
            if hear:
                hear(" ".join(words[:n]))
            if self.during:
                self.during(n)
            if leave():
                kept = modele_local.whole_sentences(" ".join(words[:n]))
                if not kept:
                    raise modele_local.Interrupted
                return {"choices": [{"message": {"content": kept}}], "usage": {}}
        return {"choices": [{"message": {"content": text}}], "usage": {}}

    def last(self, k=-1):
        return self.asked[k]["messages"][-1]["content"]


@pytest.fixture
def make(tmp_path, monkeypatch):
    monkeypatch.setattr(ollama, "loaded", lambda env=None, name="": True)
    monkeypatch.setattr(ollama, "load", lambda env=None, name="": "")

    def build(*said, **kw):
        path = approved(tmp_path, ("local", "essai"))
        model = Model(*said)
        ai = AIHelper(dict(ENV), post=model, ledger_path=path)
        d = dlg.Dialogue(ai, dict(ENV), sync=True, **kw)
        return asst.Assistant(Desk(ai, dialogue=d)), d, model
    return build


def ask(a, text, history=(), **kw):
    r = a.reply(text, list(history), ctx, talk=True, **kw)
    return r, r.get("turn")


def test_the_model_reads_the_exact_answer_and_keeps_the_thread(make):
    a, d, m = make("Le bot a 6 positions ouvertes. Il attend la prochaine clôture.", "Il décide après minuit UTC.")
    r, turn = ask(a, "Le bot est-il en marche ?")
    assert r["source"] == "modele" and turn["state"] == "fini" and turn["text"].startswith("Le bot a 6 positions")
    assert "10 120" in turn["facts"] and "FAITS (exacts)" in m.last() and m.last().endswith("Le bot est-il en marche ?")
    ask(a, "et quand décide-t-il ?")
    first, second = (p["messages"] for p in m.asked[-2:])
    assert second[:len(first)] == first                         # rien de déjà lu n'a changé : il ne relit pas
    assert second[len(first)] == {"role": "assistant", "content": turn["text"]}
    assert "ÉTAT DU BOT" not in m.last()                         # inchangé : pas redonné
    assert m.asked[-1]["temperature"] == 0.4 and m.asked[-1]["presence_penalty"] == 0.0


def test_the_quickest_model_of_this_pc_is_the_one_that_speaks(tmp_path, monkeypatch):
    """Celui que le banc a approuvé : chargé, nommé dans le chat, interrogé.
    Le principal garde la parole tant que le second n'a pas passé son banc."""
    wanted = []
    monkeypatch.setattr(ollama, "loaded", lambda env=None, name="": False)
    monkeypatch.setattr(ollama, "load", lambda env=None, name="": wanted.append(name) or "")
    env = dict(ENV, TG_LLM_LOCAL_RAPIDE="google/vif")
    for models, name, model in (([("local", "essai")], "local", "essai"),
                                ([("local_rapide", "google/vif")], "local_rapide", "google/vif")):
        m = Model("Bien.")
        ai = AIHelper(env, post=m, ledger_path=approved(tmp_path, *models))
        d = dlg.Dialogue(ai, env, sync=True)
        _r, turn = ask(asst.Assistant(Desk(ai, dialogue=d)), "Le bot est-il en marche ?")
        assert turn["text"] == "Bien." and m.asked[-1]["model"] == model and wanted[-1] == name
        assert d.view()["model"] == model.split("/")[-1]


def test_the_state_of_the_bot_is_given_once_then_when_it_changes(make):
    a, d, m = make("Bien.", "Bien.", "Bien.")
    view = ctx()
    for _ in range(2):
        d.say("Parle-moi de patience", {"answer": ""}, view)
    assert ["ÉTAT DU BOT" in m.last(k) for k in (-2, -1)] == [True, False]
    d.say("Et là ?", {"answer": ""}, dict(view, status=dict(view["status"], positions=7)))
    assert "ÉTAT DU BOT" in m.last()


def test_sums_are_computed_for_the_model_even_across_messages(make):
    a, d, m = make("Un achat risque 5 USDT.", "Il resterait 461,37 USDT.")
    ask(a, "J'ai 500 USDT, combien je perds au plus ?")
    _r, turn = ask(a, "et si ça m'arrive 8 fois de suite ?")
    assert "500 USDT → 461,37 USDT" in m.last() and turn["text"] == "Il resterait 461,37 USDT." and not turn["removed"]


def test_faulty_sentences_are_never_shown(make):
    a, d, m = make("Le bot attend. Vous gagnerez 4 321 USDT. Je vous préviendrai. Il lit les FAITS. Il est prudent.")
    seen = []
    m.during = lambda n: seen.append(d.turns[-1].text)
    _r, turn = ask(a, "Le bot est-il en marche ?")
    assert turn["removed"] == 3 and "promesse d'agir" in turn["reasons"]
    assert "Le bot attend." in turn["text"] and "Il est prudent." in turn["text"]
    assert not any(bad in s for s in seen + [turn["text"]] for bad in ("4 321", "préviendrai", "FAITS"))


def test_when_every_sentence_is_removed_the_written_answer_remains(make):
    a, d, m = make("Vous gagnerez 4 321 USDT.")
    _r, turn = ask(a, "Le bot est-il en marche ?")
    assert turn["state"] == "echec" and "vérificateur" in turn["why"] and turn["facts"]


def test_stop_keeps_whole_sentences_only(make):
    a, d, m = make("Le bot attend. Il achètera plus tard peut-être.", "Rien.")
    m.during = lambda n: n == 5 and a.steer({"action": "stop", "id": d.turns[-1].id})
    _r, turn = ask(a, "Le bot est-il en marche ?")
    assert turn["state"] == "arrete" and turn["text"].startswith("Le bot attend.") and "achètera" not in turn["text"]
    m.during = lambda n: d.stop(d.turns[-1].id)
    _r, turn = ask(a, "Et maintenant ?")
    assert turn["state"] == "arrete"


def test_forgetting_frees_the_model_and_the_page(make):
    a, d, m = make("Bien.")
    _r, turn = ask(a, "Le bot est-il en marche ?")
    assert modele_local.engaged() > 0 and a.info()["talk"]["turns"]
    a.steer({"action": "forget"})
    assert modele_local.engaged() == 0 and a.info()["talk"]["turns"] == []
    with pytest.raises(ValueError, match="oublié"):
        a.talk(turn["id"])
    with pytest.raises(ValueError, match="inconnue"):
        a.steer({"action": "autre"})


def test_warming_reads_ahead_once(make):
    a, d, m = make("Bien.")
    a.steer({"action": "warm", "lang": "fr"})
    a.steer({"action": "warm", "lang": "fr"})
    assert len(m.asked) == 1 and m.asked[0]["max_tokens"] == 1
    ask(a, "Le bot est-il en marche ?")
    assert m.asked[1]["messages"][:2] == m.asked[0]["messages"][:2]


def test_a_long_conversation_loses_its_oldest_exchanges(make):
    a, d, m = make(*["Une phrase assez longue pour remplir la mémoire. " * 12] * 14)
    for n in range(14):
        d.say(f"Message {'x' * 300} {n}", {"answer": ""}, ctx())
        assert d.talk.size() <= d._room()
        assert d.turns[-1].state == "fini"
    assert len(d.talk.said) < 14


def test_written_answers_need_no_model_but_stay_in_the_thread(make):
    a, d, m = make("Bien.")
    r, turn = ask(a, "merci")
    assert turn is None and r["source"] == "local" and not m.asked
    ask(a, "Le bot est-il en marche ?")
    assert "merci" in [x["content"] for x in m.asked[-1]["messages"]]


def test_a_restarted_panel_takes_the_thread_from_the_page(make):
    a, d, m = make("Bien.")
    ask(a, "et demain ?", [{"role": "user", "text": "Parlons du sucre"}, {"role": "assistant", "text": "D'accord."}])
    assert "Parlons du sucre" in [x["content"] for x in m.asked[-1]["messages"]]


def test_failures_are_said(make, monkeypatch):
    a, d, m = make(TimeoutError("timed out"), "Bien.")
    _r, turn = ask(a, "Le bot est-il en marche ?")
    assert turn["state"] == "echec" and turn["why"] and turn["facts"]
    _r, turn = ask(a, "Et maintenant ?")                         # il n'est pas mis à l'écart pour autant
    assert turn["state"] == "fini"
    monkeypatch.setattr(modele_local, "_listens", lambda url: False)
    monkeypatch.setattr(ollama, "open_app", lambda env=None: False)
    _r, turn = ask(a, "Allô ?")
    assert turn["state"] == "echec" and "menu Démarrer" in turn["why"]


def test_too_many_messages_at_once_are_refused(make):
    a, d, m = make()
    d.sync, d.thread = False, threading.current_thread()          # personne ne travaille : la file se remplit
    for _ in range(dlg.WAITING):
        assert ask(a, "Le bot est-il en marche ?")[1]["state"] == "attente"
    r, turn = ask(a, "Le bot est-il en marche ?")
    assert turn is None and "messages précédents" in r["answer"]


def test_secrets_never_reach_the_model(make):
    a, d, m = make()
    r, turn = ask(a, "mon mot de passe est Soleil2024!")
    assert r["masked"] and turn is None and not m.asked and not d.turns


def test_the_demo_panel_talks_without_a_model(demo_server):  # noqa: F811
    at = demo_server + "/api/assistant"

    def call(path="", body=None):
        req = urllib.request.Request(at + path, data=json.dumps(body).encode() if body else None,
                                     headers={"X-TrendGuard": "1", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read())
    assert call("?lang=fr")["talk"]["auto"] is False              # la démonstration garde ses réponses d'avant
    assert "turn" not in call(body={"message": "Comment va le bot ?", "lang": "fr"})
    r = call(body={"message": "Comment va le bot ?", "lang": "fr", "talk": True})
    assert "modèle local" in r["why"][0]
    for _ in range(100):
        turn = call("/talk?id=" + r["turn"]["id"])
        if turn["state"] in dlg.FINAL:
            break
        time.sleep(0.1)
    assert turn["state"] == "fini" and "démonstration" in turn["text"]
    assert call("/talk", {"action": "forget"})["ok"]


def test_a_request_for_alerts_gets_the_exact_answer_and_no_promise():
    for q in ("Tu peux me prévenir quand il achète ?", "avertis-moi des achats"):
        assert [t for _s, t in rachelle_sujets.match(q)][:1] == ["alerts"] and "alerts" in dlg.WRITTEN
    promise = "Il ne vous enverra pas de notification, mais je pourrai vous le dire si vous me donnez un ordre."
    assert dlg.unsaid(promise, [], "fr")[0] == "acts" == dlg.unsaid("Je vous le dirai demain.", [], "fr")[0]
    for fine in ("Je peux vous dire que le stop monte avec le prix.", "Je ne pourrai pas vous prévenir."):
        assert dlg.unsaid(fine, [], "fr") == ("", "")
