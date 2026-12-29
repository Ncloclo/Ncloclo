"""Le bureau du bot (panel/bureau.py) : la seule porte par laquelle Rachelle lui
parle. Elle ne connaît ni le web, ni les IA, ni la bibliothèque ; ce qui manque
ou tombe en panne laisse sa réponse intégrée."""

import ast
import pathlib

import pytest
from commun_rachelle import LOCAL, MODELS, AIs, approved, ctx

from panel import rachelle_sujets
from panel.bureau import Desk
from panel.consultation import AIHelper
from panel.dialogue import WAITING, Dialogue

ROOT = pathlib.Path(__file__).resolve().parent.parent
ANSWER = "Le RSI compare les hausses et les baisses récentes. Il se lit avec la tendance du marché."


def answered(question):
    return rachelle_sujets.local_answer(question, ctx())


def talking(tmp_path, **kw):
    """Un bureau dont le modèle local répond."""
    ai = AIHelper(dict(LOCAL), post=AIs(local=ANSWER), ledger_path=approved(tmp_path, *MODELS))
    return Desk(ai, dialogue=Dialogue(ai, sync=True), **kw)


class Agents:
    """Des agents qui répondent tout de suite. `asked` : ce qu'on leur demande."""

    def __init__(self, broken=False):
        self.asked, self.broken = [], broken

    def recent(self):
        return [{"id": "abc", "message": m} for m, _how in self.asked]

    def forget(self):
        self.asked = []

    def start(self, message, history, ctx, local, **kw):
        if self.broken:
            raise RuntimeError("agents indisponibles")
        self.asked.append((message, kw))
        if kw["done"]:
            kw["done"](ANSWER)
        return {"id": "abc", "steps": []}

    def get(self, jid):
        return {"id": jid, "state": "fini"} if jid == "abc" else None


# ---------- Une seule porte ----------

def test_rachelle_knows_nobody_but_the_bot():
    """« Rachelle doit échanger uniquement avec le bot » (24/12/2026) : ses
    modules n'atteignent ni une IA, ni le web, ni la bibliothèque, ni les
    agents. `modeles` et `market_watch` ne leur donnent que des mots."""
    mine = {"orchestre", "enqueteur", "collecteurs", "redacteur", "relecture", "composition", "memoire", "dossier", "demande", "repartiteur",
            "dialogue", "consultation", "conseiller", "demo_enquete"}
    others = {"assimilation", "bibliotheque", "documents", "enquete", "enquete_sources", "modele_local", "ollama", "savoir", "toile", "videos",
              "watch_claude", "wikipedia", "youtube", "requests", "urllib", "http", "socket"}
    calls = {"http_get", "http_post_json", "execute", "chat_call", "Ledger", "urlopen"}
    wrong, seen = [], 0
    for path in [ROOT / "panel" / "assistant.py", *sorted((ROOT / "panel").glob("rachelle*.py"))]:
        seen += 1
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                names = {*(node.module or "").split("."), *(a.name for a in node.names)}
            elif isinstance(node, ast.Import):
                names = {a.name.split(".")[0] for a in node.names}
            else:
                names = {node.attr} & calls if isinstance(node, ast.Attribute) else set()
            wrong += [f"{path.name}:{node.lineno} {n}" for n in names & (mine | others | calls)]
    assert not wrong and seen >= 8, wrong


# ---------- Ce qui manque ----------

def test_an_empty_desk_leaves_rachelle_her_own_answer():
    desk = Desk()
    assert desk.abilities() == {"ai": None, "orchestra": False, "attach": False, "jobs": [], "talk": None}
    assert desk.lesson("Qu'est-ce que le RSI ?", "") is None and desk.passages("Qu'est-ce que le RSI ?") == [] and desk.describe() == {}
    assert desk.research("Qu'est-ce que le RSI ?", [], ctx(), answered("Qu'est-ce que le RSI ?")) is None
    assert not desk.talks() and not desk.looks_up("Qu'est-ce que le RSI ?", ctx(), {})
    for call in (lambda: desk.follow("abc"), lambda: desk.talk(), lambda: desk.steer("warm")):
        with pytest.raises(ValueError):
            call()


def test_a_broken_agent_never_costs_the_answer():
    class Broken:
        def __getattr__(self, name):
            raise OSError("bibliothèque illisible")
    desk = Desk(library=Broken(), orchestra=Agents(broken=True))
    assert desk.lesson("RSI") is None and desk.passages("RSI") == []
    assert desk.research("RSI ?", [], ctx(), {}) is None


# ---------- Une question à approfondir, une conversation ----------

def test_a_question_goes_to_the_agents_and_is_followed(tmp_path):
    agents = Agents()
    desk = talking(tmp_path, orchestra=agents)
    assert desk.research("Qu'est-ce que le RSI ?", [], ctx(), {}, files=["f1"], deep=True, hint="What is the RSI?") == {"id": "abc", "steps": []}
    message, how = agents.asked[0]
    assert message == "Qu'est-ce que le RSI ?" and (how["files"], how["deep"], how["hint"], how["done"]) == (["f1"], True, "What is the RSI?", None)
    assert desk.follow("abc")["state"] == "fini"
    with pytest.raises(ValueError, match="inconnue"):
        desk.follow("autre")
    # Demandée dans la conversation, la réponse trouvée y entre : le modèle local la garde en tête.
    before = len(desk.dialogue.turns)
    desk.research("Qu'est-ce que le RSI ?", [], ctx(), {}, talk=True)
    assert len(desk.dialogue.turns) == before + 1 and "compare les hausses" in str(vars(desk.dialogue.turns[-1]))


@pytest.mark.parametrize("question, searched", [
    ("Qu'est-ce que le RSI ?", True), ("Pourquoi l'or monte quand le dollar baisse ?", True), ("C'est quoi un livret A ?", True),
    # Une suite, un calcul, un mot en passant : la conversation continue.
    ("et pour le MACD ?", False), ("Tu es sûre ?", False), ("Combien font 17 × 23 ?", False), ("Merci", False), ("Comment va le bot ?", False),
])
def test_in_a_conversation_only_a_real_question_is_looked_up(tmp_path, question, searched):
    desk = talking(tmp_path, orchestra=Agents())
    assert desk.looks_up(question, ctx(), answered(question)) is searched


def test_what_the_conversation_does_with_a_message(tmp_path):
    desk = talking(tmp_path)
    said = "Le stop suiveur, je comprends mal"
    turn = desk.converse(said, said, answered(said), ctx())
    assert turn["id"] and desk.talk(turn["id"])["id"] == turn["id"]
    assert desk.converse("Bonjour", "Bonjour", answered("Bonjour"), ctx()) == {}       # sa réponse écrite dit déjà tout
    for t in desk.dialogue.turns[-1:]:
        t.state = "en_cours"
    desk.dialogue.turns += [t] * WAITING
    assert desk.converse(said, said, answered(said), ctx()) is None                    # trop de messages en attente
    with pytest.raises(ValueError, match="action inconnue"):
        desk.steer("effacer tout")
    with pytest.raises(ValueError, match="oublié"):
        desk.talk("un-autre")


def test_what_rachelle_can_ask_for(tmp_path):
    class Shelf:
        root = ""
    desk = talking(tmp_path, orchestra=Agents(), library=Shelf())
    can = desk.abilities()
    assert can["orchestra"] and can["attach"] and can["ai"] and can["talk"]["turns"] == [] and can["jobs"] == []


def test_clearing_the_conversation_clears_the_long_answers_too(tmp_path):
    for desk in (talking(tmp_path, orchestra=Agents()), Desk(orchestra=Agents())):       # avec, puis sans modèle local
        desk.research("Qu'est-ce que le RSI ?", [], ctx(), {})
        assert [j["message"] for j in desk.abilities()["jobs"]] == ["Qu'est-ce que le RSI ?"]
        assert desk.steer("forget")["ok"] and desk.abilities()["jobs"] == []
