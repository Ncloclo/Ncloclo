"""Ce que le bot écrit à partir de son dossier : les parties confiées au modèle
local et l'harmonisation des IA en ligne (panel/redacteur.py), la relecture
(panel/relecture.py), la réponse assemblée (panel/composition.py)."""

from dataclasses import replace

import pytest
from commun_rachelle import BOTH, KEY, LOCAL, MODELS, AIs, approved, ctx

from panel import composition, dossier, redacteur, relecture
from panel.consultation import AIHelper
from panel.demande import Job
from panel.dossier import Block, Gathered, number
from panel.orchestre_textes import L
from panel.relecture import Author, Reviewed, audit, review
from panel.repartiteur import plan
from trendguard.enquete import Extract, Theme, inquire, piece

MISTRAL, GEMINI = Author("ia:mistral", "mistral", "Mistral", "CLOUD"), Author("ia:gemini", "gemini", "Gemini", "CLOUD")
HERE = Author("ia_locale", "local", "Modèle local (qwen-essai)", "LOCAL")
RSI = Theme("Relative strength index", "Relative strength index")
WIKI = piece("wikipedia", "encyclopedie", "Wikipédia (fr) : RSI",
             "Le RSI est un indicateur de marché que suivent les investisseurs. Le RSI se calcule en divisant la moyenne des hausses par "
             "celle des baisses de la bourse.",
             "https://fr.wikipedia.org/wiki/RSI", own=True)


def job(question="Qu'est-ce que le RSI ?", lang="fr"):
    j = Job("essai", question, lang, "en" if lang == "en" else "fr", ctx=ctx(), plan=plan(question, ctx(), {}))
    j.route([(a, a) for a in ("ia_locale", "ia:mistral", "ia:gemini", "verificateur", "correcteur", "fusion")])
    return j


def block(bid, n=1, lang="fr"):
    """Une partie de la réponse et ses `n` phrases."""
    return Block(bid, bid, f"{bid} ?", [
        Extract(f"Phrase {k} de la partie {bid}, sur le RSI et la bourse.", piece("web", "web", f"{bid} {k}", "x", f"https://{bid}.example/{k}"),
                lang, 1.0, 0) for k in range(n)])


def said(by, text, part="", ok=True, removed=()):
    return Reviewed(by, ok, text, list(removed), "" if ok else "vide", part=part)


def helper(tmp_path, ai, env=None):
    return AIHelper(dict(BOTH if env is None else env), post=ai, ledger_path=approved(tmp_path, *MODELS, ("gemini", "gemini-2.5-flash")))


# ---------- Ce que rédige le modèle local ----------

def test_one_of_the_models_of_this_pc_writes(tmp_path):
    """Le second, plus rapide, une fois approuvé ; jamais les deux."""
    env = dict(BOTH, TG_LLM_LOCAL_RAPIDE="vif")
    path = approved(tmp_path, *MODELS)
    before = redacteur.authors(AIHelper(env, post=AIs(), ledger_path=path))
    assert [(a.provider, a.kind) for a in before] == [("mistral", "CLOUD"), ("local", "LOCAL")]
    path = approved(tmp_path, ("local_rapide", "vif"))
    ai = AIs(local="Le RSI est un indicateur de marché que suivent les investisseurs [1]. " * 3, mots='{"en": "relative strength"}')
    writers = redacteur.authors(AIHelper(env, post=ai, ledger_path=path))
    assert [(a.provider, a.kind) for a in writers] == [("mistral", "CLOUD"), ("local_rapide", "LOCAL")] and "(vif)" in writers[-1].label
    alone = AIHelper(dict(LOCAL, TG_LLM_LOCAL_RAPIDE="vif"), post=ai, ledger_path=path)
    assert redacteur.translator(alone)("la force relative") == "relative strength" and ai.asked[-1][2]["model"] == "vif"


def test_the_most_important_parts_are_written_first():
    """Quatre parties au plus : la réponse d'abord, puis celles qui ont assez à
    dire ou qui ne se lisent qu'en anglais. Les titres de presse se citent."""
    shown = [block("usage", 3), block("actualite", 5), block("limites", 2, "en"), block("quoi", 1), block("comment", 1), block("sujet:1", 4),
             block("preuves", 3), block("reponse", 1)]
    assert [b.id for b in redacteur.to_write(shown, "fr", 4)] == ["reponse", "sujet:1", "limites", "preuves"]
    assert [b.id for b in redacteur.to_write([block("quoi", 1), block("comment", 1)], "fr", 4)] == ["quoi"]      # la première, toujours
    assert redacteur.to_write([block("actualite", 6)], "fr", 4) == []


def test_the_quicker_model_writes_more_and_reads_more(tmp_path):
    """Six parties au lieu de quatre, et des extraits plus longs pour chacune."""
    long = [block(f"sujet:{k}", 6) for k in range(1, 8)]
    for b in long:
        b.extracts = [replace(e, text=" ".join([e.text] * 9)) for e in b.extracts]
    env, sizes = dict(LOCAL, TG_LLM_LOCAL_RAPIDE="vif"), {}
    for name, model in (("local", "essai"), ("local_rapide", "vif")):
        ai = AIs(local="Le RSI est un indicateur de marché que suivent les investisseurs [1]. " * 3)
        by = redacteur.authors(AIHelper(env, post=ai, ledger_path=approved(tmp_path, (name, model))))[-1]
        assert by.provider == name
        reach = redacteur.REACH[name]
        assert len(redacteur.to_write(long, "fr", reach.parts)) == reach.parts
        sizes[name] = len(dossier.part_brief(long[0], "Le RSI ?", "", reach.brief))
    assert redacteur.REACH["local_rapide"].parts == 6 and sizes["local_rapide"] > sizes["local"]


def test_a_part_is_written_reviewed_and_keeps_its_sources(tmp_path):
    """Écartée (un chiffre inventé), la partie garde les phrases de ses sources
    et le modèle passe à la suivante."""
    ai = AIs(local=lambda read: "Le RSI a rapporté 4 321 USDT cette année, un résultat très régulier." if "quoi ?" in read else
             "Le RSI se calcule sur les séances récentes. Il sert surtout à patienter avant un achat.")
    j, shown, seen = job(), [block("quoi", 3), block("comment", 3)], []
    sources = number(shown)
    got = redacteur.parts(j, helper(tmp_path, ai, LOCAL), HERE, Gathered(facts="**RSI** : de 0 à 100."), shown, sources, j.clock() + 900,
                          lambda: seen.append([b.id for b in shown if b.text]))
    assert [(t.part, t.ok) for t in got] == [("quoi", False), ("comment", True)] and seen == [["comment"]]
    assert shown[1].text.endswith("avant un achat. [4] [5] [6]")                    # il ne citait rien : ce qu'il a lu est dit
    assert j.steps["ia_locale"]["state"] == "ok" and "1" in j.steps["ia_locale"]["detail"]
    first, second = ai.read("local")
    assert "de 0 à 100" in first and "de 0 à 100" not in second                    # les faits du bot : une fois suffit
    # Le temps manque, ou une IA en ligne a tout dit : il s'arrête.
    assert redacteur.parts(job(), helper(tmp_path, ai, LOCAL), HERE, Gathered(), shown, sources, j.clock(), lambda: None) == []
    ai.asked.clear()
    redacteur.parts(job(), helper(tmp_path, ai, LOCAL), HERE, Gathered(), shown, sources, j.clock() + 900, lambda: None, lambda: True)
    assert len(ai.asked) == 1


# ---------- Ce qu'écrivent les IA en ligne ----------

def test_two_online_answers_become_one(tmp_path):
    env = dict(BOTH, GEMINI_API_KEY=KEY)
    texts = [said(MISTRAL, "Le RSI compare les hausses et les baisses du marché."), said(GEMINI, "Le RSI va de 0 à 100 selon les séances.")]
    merged = "Le RSI compare les hausses et les baisses du marché, sur une échelle de 0 à 100."
    ai, j = AIs(fusion=merged), job()
    main, extras, told = redacteur.fuse(j, helper(tmp_path, ai, env), texts, Gathered(), [], [])
    assert (main, extras) == (merged, []) and "2" in told
    assert "RÉPONSE A, de Mistral" in ai.read("fusion")[0] and "RÉPONSE B, de Gemini" in ai.read("fusion")[0]
    # La fusion échoue : la meilleure réponse, et ce que l'autre ajoute.
    other = "Les traders prudents attendent toujours la confirmation d'une moyenne mobile longue avant d'acheter."
    longer = said(MISTRAL, "Le RSI compare les hausses et les baisses du marché. " * 40)
    main, extras, _told = redacteur.fuse(job(), helper(tmp_path, AIs(fusion=OSError("coupé")), env), [longer, said(GEMINI, other)],
                                         Gathered(), [], [])
    assert main == longer.text and extras == [f"- {other} (Gemini)"]
    assert redacteur.fuse(job(), None, [said(HERE, "Une partie.", part="quoi"), said(MISTRAL, "", ok=False)], Gathered(), [], []) == ("", [], "")


def test_only_what_is_new_is_added():
    best = "Le RSI compare la moyenne des hausses à la moyenne des baisses sur quatorze séances."
    again = said(GEMINI, "Le RSI compare la moyenne des hausses à celle des baisses, sur quatorze séances de bourse.")
    more = said(HERE, "**Ce que cela change pour un débutant en bourse**\nLes traders prudents attendent toujours une confirmation avant d'acheter une action. "
                      "Une forte tendance peut durer plusieurs semaines sans aucun signal contraire. Les frais de courtage grignotent les petits "
                      "gains répétés. Un journal de bord aide à corriger ses erreurs habituelles. Wilder a publié sa méthode dans un livre "
                      "devenu célèbre. Trop court.")
    got = redacteur.novel(best, [again, more])
    assert len(got) == 4 and all(line.endswith(f"({HERE.label})") for line in got)      # quatre au plus, titres et bribes à part
    assert got[0].startswith("- Les traders prudents") and redacteur.novel(more.text, [more]) == []


def test_the_words_to_look_for_in_english(tmp_path):
    """Une traduction, pas une phrase ; sans IA ou en panne, on cherche en
    français. Vos documents servent : seul le modèle local traduit."""
    assert redacteur.translator(None) is None and redacteur.translator(helper(tmp_path, AIs(), {})) is None
    ai = AIs(mots='Voici : {"en": "regulated savings account (France), please do more"}')
    assert redacteur.translator(helper(tmp_path, ai))("livret A") == "regulated savings account France please do"
    assert "11434" not in str(ai.asked[0][2].get("model")) and ai.asked[0][2]["model"].startswith("mistral")
    for broken in (AIs(mots=OSError("coupé")), AIs(mots="je ne sais pas"), AIs(mots='{"en": null}')):
        assert redacteur.translator(helper(tmp_path, broken))("livret A") == ""
    ai = AIs(mots='{"en": "savings account"}')
    assert redacteur.translator(helper(tmp_path, ai), private=True)("livret A") == "savings account"
    assert ai.asked[0][2]["model"] == "qwen-essai"
    assert redacteur.translator(helper(tmp_path, ai, {"MISTRAL_API_KEY": KEY}), private=True) is None


# ---------- La relecture ----------

def test_a_text_is_checked_against_what_its_ai_read():
    brief, sources = "Le RSI va de 0 à 100. TrendGuard gagne 32 % par an.", [dict(WIKI, n=1)]
    got = review(job(), MISTRAL, "Le RSI va de 0 à 100 [1] [7]. Il gagne à tous les coups dans 63,7 % des cas. La stratégie de TrendGuard a gagné "
                                 "32 % par an sur le marché [FAITS].", brief, sources)
    assert got.ok and [r["code"] for r in got.removed] == ["percent"]                # un chiffre que rien de ce qu'elle a lu ne dit
    assert "63,7" not in got.text and "[7]" not in got.text and "[FAITS]" not in got.text and "[1]" in got.text
    assert got.compared and L["compare"][0] in got.text                             # un résultat se compare au bitcoin conservé


@pytest.mark.parametrize("wrote, said", [
    # Ce que le vrai modèle local a écrit le 29/12/2026, à trois questions.
    ("Les obligations sont remboursées d'abord [1]. Le texte ne précise pas si l'ordre de paiement varie selon les termes spécifiques "
     "des instruments [2].", "Les obligations sont remboursées d'abord [1]."),
    ("La perte peut être illimitée [4]. Les extraits ne précisent pas les caractéristiques spécifiques d'une obligation pour comparer "
     "directement les deux instruments.", "La perte peut être illimitée [4]."),
    ("L'écart se resserre [6]. Il manque des détails sur la manière exacte dont cette corrélation évolue dans le temps.",
     "L'écart se resserre [6]."),
    ("Le dollar est à 106,4 points. L'extraits mentionne que la hausse du dollar a pesé sur les cours de l'or [2].",
     "Le dollar est à 106,4 points. La hausse du dollar a pesé sur les cours de l'or [2]."),
    ("Les extraits ne précisent pas le mécanisme direct de la baisse du dollar, mais indiquent que l'or agit comme un refuge [4].",
     "L'or agit comme un refuge [4]."),
    ("Les extraits fournis ne contiennent pas d'explication directe sur le lien inverse entre l'or et le dollar, donc il manque ces "
     "éléments pour répondre complètement à votre question.", ""),
    # Les autres tours, et l'anglais.
    ("Selon les extraits, le taux monte. D'après le texte [2], il baisse ensuite. Le texte précise également qu'il remonte.",
     "Le taux monte. Il baisse ensuite. Il remonte."),
    ("Cependant, les extraits [1] [2] montrent que les prix varient. Aucun chiffre n'est donné dans les extraits. [3] Le reste suit.",
     "Cependant, les prix varient. Le reste suit."),
    ("The excerpts do not mention the fee. According to the excerpts, a bond pays a coupon [1].", "A bond pays a coupon [1]."),
    ("**Le prix**\nIl varie [1].\n\n**Les limites**\nLes extraits ne les détaillent pas.", "**Le prix**\nIl varie [1]."),
    ("- Le prix varie [1].\n- Les extraits n'indiquent rien de plus.", "- Le prix varie [1]."),
])
def test_an_ai_speaks_of_the_subject_not_of_its_excerpts(wrote, said):
    assert relecture.spoken(wrote) == said


def test_what_is_about_the_subject_stays():
    """Un texte de loi, une étude, un écart de prix : rien à voir avec les
    extraits que l'IA a lus."""
    for kept in ("Le texte de loi prévoit une amende.", "Les études ne précisent pas l'horizon [3].", "Le passage à l'euro ne permet plus de dévaluer.",
                 "Il manque 0,2 % à la valeur pour dépasser son plus haut.", "Le dossier ne contient pas de pièce d'identité.",
                 "**Un titre**\n\n**Un autre**\nDu texte."):
        assert relecture.spoken(kept) == kept


def test_a_part_that_only_says_what_is_missing_keeps_its_quotes(tmp_path):
    """Elle n'arrête pas les parties suivantes."""
    ai = AIs(local=lambda read: "Les extraits ne répondent pas à cette question." if "quoi ?" in read else
             "Le RSI se calcule sur les séances récentes. Il sert surtout à patienter avant un achat.")
    j, shown = job(), [block("quoi", 3), block("comment", 3)]
    got = redacteur.parts(j, helper(tmp_path, ai, LOCAL), HERE, Gathered(), shown, number(shown), j.clock() + 900, lambda: None)
    assert [(t.part, t.ok, t.reason) for t in got] == [("quoi", False, "short"), ("comment", True, "")]
    assert not shown[0].text and shown[1].text


def test_titles_and_lists_look_the_same_whatever_the_ai():
    """« ### Titre » et « * point » s'affichaient tels quels dans le chat."""
    assert relecture.tidy("### Le calcul ###\nIl se calcule ainsi :\n* une moyenne\n  - une autre\n---\n## **Les limites**\n• un risque\n**Fin**") == (
        "**Le calcul**\nIl se calcule ainsi :\n- une moyenne\n- une autre\n**Les limites**\n- un risque\n**Fin**")
    assert relecture.tidy("Le RSI vaut -3 % ou 5*2.\n**Gras** au début.") == "Le RSI vaut -3 % ou 5*2.\n**Gras** au début."


def test_how_solid_an_answer_is():
    """« Élevée » demande des réponses recoupées et aucune phrase retirée ; une
    question du bot, ses faits seuls."""
    pages = [dict(WIKI)] + [piece("web", "web", "RSI", text, f"https://{site}.example/1") for site, text in (
        ("a", "The RSI is a market indicator that measures the strength of recent price moves of a stock."),
        ("b", "The RSI is calculated from the average of gains and the average of losses over fourteen trading sessions."),
        ("c", "Traders use the RSI to spot an overbought market before the other investors do. However the RSI fails when the market moves "
              "sideways, a risk that many beginners forget."))]
    g = Gathered(facts="Le RSI va de 0 à 100.", dossiers=[inquire(RSI, pages)])
    shown = composition.lay_out(job(), g).shown
    grade, why = audit(job(), g, shown, [], 4)
    assert grade == "high" and L["a_crossed"][0].split("{")[0] in " ".join(why)
    cut = said(MISTRAL, "Le RSI.", removed=[{"code": "chiffre", "text": "x"}])
    assert audit(job(), g, shown, [cut], 4)[0] == "medium"
    nothing = Gathered(facts="Le RSI va de 0 à 100.", dossiers=[inquire(RSI, [])])
    assert audit(job(), nothing, [], [], 0)[0] == "low"                               # aucune source ne l'appuie
    value = Gathered(facts="L'or cote 4 000 $.", dossiers=[inquire(Theme("Or", "Gold", nature="valeur"), [])])
    assert audit(job(), value, [], [], 0)[0] == "medium"                              # ses cours et sa tendance, eux, sont exacts
    assert audit(job("Comment va le bot ?"), Gathered(facts="Tout va bien."), [], [], 0)[0] == "medium"
    assert audit(job("Comment va le bot ?"), Gathered(facts="Tout va bien."), [], [said(MISTRAL, "Tout va bien.")], 0)[0] == "high"
    assert audit(job("Et alors ?"), Gathered(), [], [], 0) == ("low", [L["a_none"][0]])


def test_the_solidity_says_what_nobody_answered_or_wrote_up():
    """À une question précise, des citations rapprochées ne sont pas une réponse
    rédigée ; et une IA qui répond sans qu'aucune source ne le fasse, on le dit
    aussi."""
    asked = "Quelle est la différence entre le RSI et le MACD ?"
    j = job(asked)
    pages = [piece("web", "web", "RSI ou MACD", f"Le RSI est borné entre 0 et 100, alors que le MACD {tail}", f"https://{site}.example/1")
             for site, tail in (("a", "n'a aucune limite."), ("b", "compare deux moyennes mobiles du marché."))]

    def judged(found, texts=()):
        g = Gathered(dossiers=[inquire(t, found) for t in j.plan.themes])
        grade, why = audit(j, g, composition.lay_out(j, g).shown, list(texts), 2)
        return grade, " ".join(why)
    grade, why = judged(pages)
    assert grade == "medium" and L["a_quotes"][0] in why and L["a_undirect"][0] not in why
    grade, why = judged(pages, [said(MISTRAL, "Le RSI est borné, le MACD ne l'est pas.")])
    assert L["a_quotes"][0] not in why and L["a_undirect"][0] not in why              # une IA l'a rédigée d'après ces sources
    for texts in ([], [said(MISTRAL, "Le RSI est borné, le MACD ne l'est pas.")]):
        grade, why = judged([dict(WIKI)], texts)
        assert grade == "medium" and L["a_undirect"][0] in why and L["a_quotes"][0] not in why


def test_what_the_checker_says_in_the_route():
    j = job()
    relecture.told(j, [])
    assert {j.steps[s]["state"] for s in ("verificateur", "correcteur")} == {"vide"}
    j = job()
    relecture.told(j, [said(MISTRAL, "Bien.", removed=[{"code": "chiffre", "text": "x"}]), said(GEMINI, "", ok=False)])
    assert "Gemini" in j.steps["correcteur"]["detail"] and j.steps["verificateur"]["state"] == "ok"


# ---------- La réponse assemblée ----------

def test_the_draft_says_only_what_is_found():
    j = job("Et alors ?")
    assert composition.draft(composition.lay_out(j, Gathered())) == ("", [])         # rien à montrer encore
    j = job()
    page = composition.lay_out(j, Gathered(dossiers=[inquire(RSI, [dict(WIKI)])]))
    text, sources = composition.draft(page)
    assert text.startswith("**L'essentiel**\n« Le RSI est un indicateur de marché que suivent les investisseurs. » [1]")
    assert text.endswith(L["draft"][0])
    assert "[lire](https://fr.wikipedia.org/wiki/RSI)" in text and [p["n"] for p in page.sources] == [1]
    assert [(s["n"], s["url"]) for s in sources] == [(1, "https://fr.wikipedia.org/wiki/RSI")] and "text" not in sources[0]
    j.write(text, sources)
    assert j.snapshot()["sources"] == sources and j.snapshot()["draft"] == text      # la page fait de [1] un lien
    j.fail("panne", "Le RSI va de 0 à 100.")
    assert not j.snapshot()["sources"] and not j.snapshot()["draft"]


def test_an_attached_file_opens_the_answer():
    mine = piece("piece", "pieces", "releve.pdf", "Le solde du compte est de 412 euros.", private=True)
    page = composition.lay_out(job(), Gathered(files=[mine], dossiers=[inquire(RSI, [dict(WIKI)])]))
    assert [b.id for b in page.shown][:2] == ["pieces", "quoi"] and page.g.private
    answer, sources, _then = composition.final(page, [], [], "medium", ["x"])
    assert "[1] releve.pdf : Le solde" in answer and L["kept_local"][0] in answer and sources[0]["private"] and not sources[0]["url"]


def test_the_answer_says_which_ai_wrote_what_and_where_to_go_next():
    j, g = job(), Gathered(facts="Le RSI va de 0 à 100.", dossiers=[inquire(RSI, [dict(WIKI)])])
    j.step("ia:gemini", "saute", "sans prix déclaré")
    j.step("ia:mistral", "ok")
    page = composition.lay_out(j, g)
    page.main = "Le RSI compare les hausses et les baisses du marché [1]. Il se lit avec la tendance."
    answer, sources, then = composition.final(page, [said(MISTRAL, page.main)], [MISTRAL, GEMINI], "medium", ["une source"])
    assert answer.startswith("**L'essentiel**\nLe RSI compare") and "**Ce que c'est**" in answer      # courte, elle ouvre les parties
    assert "- ia:mistral : " in answer and "sans prix déclaré" in answer and L["no_advice"][0] in answer
    assert "RSI" not in " ".join(then) and len(then) == composition.NEXT and sources[0]["n"] == 1
    english = job("What is the RSI?", "en")
    page = composition.lay_out(english, Gathered(dossiers=[inquire(RSI, [dict(WIKI)], "en")]))
    answer, _sources, then = composition.final(page, [], [], "medium", ["one source"])
    assert L["sources"][1] in answer and L["sources"][0] not in answer and all(t.startswith("Explain") for t in then)
    bot = composition.lay_out(job("Pourquoi le bot attend ?"), Gathered(facts="Le bitcoin baisse."))
    assert composition.final(bot, [], [], "medium", ["ses faits"])[2] == []            # une question sur le bot ne mène à aucun cours


def test_a_sentence_is_quoted_with_the_one_it_refers_to():
    """« Il se calcule… » : de qui parle-t-on ? La phrase d'avant le dit, une
    seule fois, même quand elle est ici coupée."""
    before, text = "Le RSI est un indicateur de marché que suivent les investisseurs.", "Il se calcule en divisant deux moyennes."
    e = Extract(text, dict(WIKI, n=2), "fr", 3.0, 1, "", before)
    assert composition._quote(job(), e) == f"« {before} {text} » [2]"
    assert composition._quote(job(), e, f"Ce qu'on a lu : {before}") == f"« {text} » [2]"
    cut = replace(e, lead=before[:40] + " …")
    assert composition._quote(job(), cut) == f"« {before[:40]} … {text} » [2]"
    assert composition._quote(job(), cut, f"« {before} » [2]") == f"« {text} » [2]"
    other = replace(e, text="It is computed from two averages.", lang="en", lead="")
    assert composition._quote(job(), other) == f"« {other.text} »{L['in_en'][0]} [2]"      # sa langue est dite
    title = Extract("L'or monte", dict(piece("actualite", "google", "L'or monte (Les Echos, 20/12/2026)", "L'or monte", "u"), n=3), "fr", 3.0, 0)
    assert composition._quote(job(), title) == "L'or monte (Les Echos, 20/12/2026) [3]"      # un titre, avec son journal et sa date


def test_what_opens_an_answer_nobody_wrote():
    """La fiche de la valeur demandée ; sinon la meilleure phrase d'une source
    sûre, jamais une vidéo ni un message."""
    card = "**Or**\n- Cours : 4 295 $\n- Tendance : haussière"
    j = job("Que penses-tu de l'or ?")
    page = composition.lay_out(j, Gathered(card=card, dossiers=[inquire(Theme("Or", "Gold", nature="valeur"), [])]))
    assert composition._opening(page) == (card, [])
    page.main = "L'or suit surtout les taux et le dollar."                             # une IA l'a rédigée : la fiche exacte la suit
    assert composition._body(page)[0] == f"**L'essentiel**\n{page.main}\n\n{card}"
    video = Extract("Le RSI est l'indicateur que je préfère.", dict(piece("video", "videos", "RSI", "x", "v"), n=1), "fr", 9.0, 0)
    weak = Extract("Le RSI est un indicateur.", dict(WIKI, n=2), "fr", 3.0, 0)
    best = Extract("Le RSI est un indicateur de marché borné entre 0 et 100.", dict(WIKI, n=2), "fr", 5.0, 1)
    page = composition.lay_out(job(), Gathered(dossiers=[inquire(RSI, [dict(WIKI)])]))
    page.shown = [Block("quoi", "Ce que c'est", "quoi ?", [video, weak, best])]
    assert composition._opening(page) == (f"« {best.text} » [2]", [best])
    text = "\n".join(composition._body(page))
    assert text.count(best.text) == 1 and video.text in text                            # la suite cite le reste, sans la redire


@pytest.mark.parametrize("question, line", [("Quelle est la différence entre le RSI et le MACD ?", True), ("Qu'est-ce que le RSI ?", False)])
def test_a_question_without_a_direct_answer_is_said(question, line):
    j = job(question)
    page = composition.lay_out(j, Gathered(dossiers=[inquire(t, [dict(WIKI)] if t.fr == RSI.fr else []) for t in j.plan.themes]))
    assert (L["no_direct"][0] in composition.final(page, [], [], "medium", ["x"])[0]) is line
