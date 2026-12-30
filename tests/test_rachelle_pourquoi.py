"""« Pourquoi l'or monte quand les taux baissent ? » (docs/MECANISMES.md) : le
29/12/2026, la réponse à cette question parlait d'autre chose, sans jamais dire
la raison. Rachelle la donne tout de suite, une réponse approfondie s'ouvre
dessus, ses sources la vérifient, et personne ne la réécrit. Sources et IA sont
simulées, sans réseau."""

import re

import pytest
from commun_ecole import Net, Web, pupil
from commun_rachelle import BOTH, LOCAL, MODELS, AIs, approved, ask, ctx, steps

from panel import orchestre as orc
from panel import rachelle_sujets
from panel.consultation import AIHelper
from panel.orchestre_textes import L
from trendguard import mecanismes_mesure
from trendguard.mecanismes_mesure import Together

GOLD, GOLD_EN = "Pourquoi l'or monte quand les taux baissent ?", "Why does gold rise when interest rates fall?"
REASON, REASON_EN = "En général, quand les taux d'intérêt baissent, l'or monte.", "As a rule, when interest rates fall, gold rises."
PROOF = ("Toutes choses égales par ailleurs, une hausse attendue des taux réels devrait faire baisser le prix de l'or.",
         "A rise in expected real rates, all else being equal, should drive down the price of gold.")
SOURCE = "https://www.chicagofed.org/publications/chicago-fed-letter/2021/464"


def bot(tmp_path, ai=None, env=None):
    """Les agents d'un bot, ses IA approuvées : (eux, lui)."""
    lr, _clock = pupil(tmp_path)
    env = dict(BOTH) if env is None else env
    helper = AIHelper(env, post=ai, ledger_path=approved(tmp_path, *MODELS)) if ai is not None else None
    return orc.Orchestra(helper, lr.lib, lr, env=env, fetch=Web(), web=Net(), sync=True), lr


def part(answer, title):
    """Une partie de la réponse, sous son titre."""
    return answer.partition(f"**{title}**\n")[2].partition("\n\n")[0]


# ---------- Tout de suite ----------

@pytest.mark.parametrize("question, lang, reason, proof", [(GOLD, "fr", REASON, PROOF[0]), (GOLD_EN, "en", REASON_EN, PROOF[1])])
def test_the_reason_comes_at_once(question, lang, reason, proof):
    got = rachelle_sujets.local_answer(question, ctx(), lang)
    assert got["shown"] == ["pourquoi"] and got["actions"] == [{"label": "Toutes les valeurs", "href": "#values"}]
    assert f"**{reason}**" in got["answer"].splitlines()[1]                            # après la politesse
    assert proof in got["answer"] and f"]({SOURCE})" in got["answer"]
    assert ("traduit de l'anglais" in got["answer"]) == (lang == "fr")


def test_a_question_without_a_known_reason_is_answered_honestly():
    text = rachelle_sujets.local_answer("Pourquoi le yen monte quand le café baisse ?", ctx())["answer"]
    assert "**Je ne connais aucune raison qui relie le yen et le café.**" in text and "](https://" not in text


@pytest.mark.parametrize("question", ["Pourquoi le bot attend ?", "Pourquoi ta stratégie n'achète pas l'or ?", "Pourquoi le ciel est bleu ?",
                                      "Or : que se passe-t-il en ce moment ?", "C'est quoi l'effet de levier ?", "Prix de l'or", "Bonjour"])
def test_the_rest_keeps_its_own_answer(question):
    got = rachelle_sujets.local_answer(question, ctx())
    assert "pourquoi" not in [*got["topics"], *got.get("shown", ())]


# ---------- La réponse approfondie ----------

def test_a_deep_answer_opens_on_the_reason_and_its_sources_check_it(tmp_path):
    orch, lr = bot(tmp_path, env={})
    snap = ask(orch, GOLD)
    a = snap["answer"]
    assert part(a, "L'essentiel").splitlines()[0] == f"**{REASON}**"
    first = part(a, L["sources_say"][0]).splitlines()[0]
    assert first == f"- « {PROOF[0]} »{L['translated'][0]} [1]"
    assert snap["sources"][0]["url"] == SOURCE and f"[lire]({SOURCE})" in a
    assert a.count(PROOF[0]) == 1                                                      # ni au-dessus, ni deux fois
    assert re.search(r"Solidité de la réponse : élevée \(.*1 raison relue dans une source sûre, sur 1\)", a)
    assert not [e for e in lr.lib.entries() if REASON in lr.lib.text_of(e["id"])]       # le bot la sait déjà : rien à retenir


def test_a_deep_answer_in_english(tmp_path):
    orch, _lr = bot(tmp_path, env={})
    a = ask(orch, GOLD_EN, "en")["answer"]
    assert part(a, "In short").splitlines()[0] == f"**{REASON_EN}**"
    assert part(a, L["sources_say"][1]).splitlines()[0] == f"- “{PROOF[1]}” [1]"
    assert "(translated)" not in a and "Reliability of the answer: high" in a


def test_the_local_model_does_not_rewrite_a_known_reason(tmp_path):
    """Il rédigeait à côté ce que sont l'or et les taux : 221 secondes au lieu
    de 13, et la raison se perdait (30/12/2026)."""
    ai = AIs(local="L'or est un métal que les investisseurs suivent [1].")
    orch, _lr = bot(tmp_path, ai, dict(LOCAL))
    snap = ask(orch, GOLD)
    step = steps(snap)["ia_locale"]
    assert ai.read("local") == [] and (step["state"], step["detail"]) == ("saute", L["local_known"][0])
    assert REASON in snap["answer"] and "que les investisseurs suivent [1]" not in snap["answer"]


def test_an_online_ai_adds_to_the_reason_and_never_replaces_it(tmp_path):
    ai = AIs(ligne="L'or ne verse aucun intérêt [1]. Quand les taux baissent, le garder coûte donc moins cher [1].")
    orch, lr = bot(tmp_path, ai)
    snap = ask(orch, GOLD)
    assert "Solidité de la réponse : élevée" in snap["answer"] and not [e for e in lr.lib.entries() if e["kind"] == "avis_ia"]
    opening = part(snap["answer"], "L'essentiel")
    assert opening.splitlines()[0] == f"**{REASON}**"
    assert any(REASON in read for read in ai.read("ligne"))                            # elle a lu la raison du bot
    assert snap["answer"].index(REASON) < snap["answer"].index("le garder coûte donc moins cher")


def test_prices_that_deny_the_reason_lower_its_grade(tmp_path, monkeypatch):
    rows = (("2018", "2022", 0.31, 250), ("2023", "", 0.28, 180))                      # ensemble, quand la raison annonce le contraire
    monkeypatch.setattr(mecanismes_mesure, "together", lambda _a, _b, sign, *_v: Together(sign, rows))
    orch, _lr = bot(tmp_path, env={})
    a = ask(orch, GOLD)["answer"]
    assert "**En théorie, quand les taux d'intérêt baissent, l'or monte.**" in a
    assert "Solidité de la réponse : moyenne" in a and L["a_prices_no"][0] in a


def test_no_known_reason_is_never_a_solid_answer(tmp_path):
    orch, _lr = bot(tmp_path, env={})
    a = ask(orch, "Pourquoi le yen monte quand le café baisse ?")["answer"]
    assert part(a, "L'essentiel") == "**Je ne connais aucune raison qui relie le yen et le café.**"
    assert "Solidité de la réponse : faible" in a and L["a_unlinked"][0] in a


def test_another_why_is_never_solid_for_agreeing_sentences_alone(tmp_path):
    """Des phrases qui se recoupent disent ce qu'est le RSI, pas pourquoi il
    trompe : la solidité s'arrête à « moyenne »."""
    ai = AIs(ligne="Le RSI trompe quand le marché n'a pas de direction [1]. Il donne alors de faux signaux [1].")
    orch, _lr = bot(tmp_path, ai)
    a = ask(orch, "Pourquoi le RSI donne de faux signaux ?")["answer"]
    assert "élevée" not in re.findall(r"Solidité de la réponse : (\w+)", a) and L["a_unknown"][0] in a
