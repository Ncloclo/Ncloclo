"""Les mots de l'orchestre du bot (docs/RACHELLE.md) : le nom de ses agents, ce
que dit chacune de leurs étapes et les titres de la réponse, en français et en
anglais. Les autres langues lisent l'anglais (le navigateur peut traduire),
comme les réponses intégrées de Rachelle.
"""

from __future__ import annotations

from typing import Any, Dict, Sequence, Tuple

from trendguard.texte import accorde

AGENTS: Dict[str, Tuple[str, str]] = {
    "repartiteur": ("Répartiteur", "Dispatcher"),
    "faits": ("Faits du bot", "Bot facts"),
    "cerveau": ("Cerveau du bot", "Bot's brain"),
    "cours": ("L'École du bot", "The bot's School"),
    "memoire": ("Votre bibliothèque", "Your library"),
    "actualites": ("Actualités du panneau", "Panel news"),
    "pieces": ("Pièces jointes", "Attachments"),
    "encyclopedie": ("Encyclopédie", "Encyclopedia"),
    "recherche": ("Travaux de recherche", "Research papers"),
    "forums": ("Forums", "Forums"),
    "reseaux": ("Réseaux sociaux", "Social networks"),
    "web": ("Recherche web", "Web search"),
    "google": ("Google Actualités", "Google News"),
    "videos": ("Vidéos YouTube", "YouTube videos"),
    "enqueteur": ("Questions du bot", "The bot's questions"),
    "ia_locale": ("IA locale", "Local AI"),
    "verificateur": ("Vérificateur", "Checker"),
    "correcteur": ("Correcteur", "Corrector"),
    "fusion": ("Harmonisation", "Merger"),
    "auditeur": ("Auditeur", "Auditor"),
    "apprentissage": ("Apprentissage du bot", "The bot's learning"),
}

L: Dict[str, Tuple[str, str]] = {
    # Le répartiteur
    "queue": ("en attente d'une place : deux réponses approfondies au plus en même temps",
              "waiting for a slot: two in-depth answers at most at once"),
    "plan": ("{why} ; {what}", "{why}; {what}"),
    "plan_themes": ("le bot enquête sur : {names}", "the bot investigates: {names}"),
    "plan_question": ("votre question", "your question"),
    "plan_none": ("les faits du bot suffisent, rien à chercher sur le web", "the bot's facts are enough, nothing to search the web for"),
    "w_files": ("pièces jointes à lire", "attachments to read"),
    "w_deep": ("approfondissement demandé", "in-depth answer requested"),
    "w_strong": ("analyse approfondie demandée", "in-depth analysis requested"),
    "w_unknown": ("question hors de mes réponses toutes prêtes", "question beyond my ready-made answers"),
    "w_notion": ("notion à expliquer en détail", "notion to explain in detail"),
    "w_asset": ("valeur à analyser", "value to analyse"),
    "w_analysis": ("question qui demande une analyse", "question that calls for an analysis"),
    "w_research": ("question à chercher", "question to look into"),
    # Ce que le bot a déjà
    "facts_ok": ("réponse immédiate et état du bot ; valeurs citées : {names}", "instant answer and bot state; values named: {names}"),
    "brain_none": ("aucune autre analyse du bot ne touche la question", "no other analysis of the bot concerns the question"),
    "brain_ok": ("{n} analyse(s) du bot transmise(s) : {titles}", "{n} finding(s) of the bot passed on: {titles}"),
    "course_none": ("le bot n'a pas encore étudié ce sujet", "the bot has not studied this subject yet"),
    "course_ok": ("cours repris : {names}", "courses recalled: {names}"),
    "no_library": ("bibliothèque de l'Atelier absente", "no Workshop library"),
    "mem_none": ("aucun passage ne répond vraiment à la question ({n} lu(s))", "no passage really answers the question ({n} read)"),
    "mem_ok": ("{n} passage(s) retenu(s)", "{n} passage(s) kept"),
    "mem_private": (", dont {n} à garder sur ce PC : la réponse y reste", ", {n} to keep on this PC: the answer stays there"),
    "news_none": ("aucune actualité ne parle de la question", "no news item is about the question"),
    "news_ok": ("{n} actualité(s) liée(s)", "{n} related news item(s)"),
    "att_reading": ("lecture de « {name} » sur ce PC…", "reading “{name}” on this PC…"),
    "att_ok": ("{n} pièce(s) lue(s) sur ce PC", "{n} attachment(s) read on this PC"),
    "att_missing": ("pièce jointe introuvable", "attachment not found"),
    "att_bad": ("« {name} » : {why}", "“{name}”: {why}"),
    # Ce que le bot va chercher
    "web_off": ("lecture du web désactivée (TG_RACHELLE_WEB=false)", "web reading disabled (TG_RACHELLE_WEB=false)"),
    "no_terms": ("rien à chercher sur le web pour cette question", "nothing to search the web for with this question"),
    "learnt": ("déjà lue pour le cours du bot", "already read for the bot's course"),
    "web_cap": ("plafond de lectures du web atteint", "web reading cap reached"),
    "asks_wait": ("le bot se pose ses questions", "the bot is asking itself its questions"),
    "asks_again": ("{n} question(s) à chercher encore : {titles}", "{n} question(s) to search again: {titles}"),
    "asks_done": ("{ok} question(s) répondue(s) sur {n}, {crossed} recoupée(s) par des sources indépendantes",
                  "{ok} of {n} question(s) answered, {crossed} confirmed by independent sources"),
    # Les IA
    "no_ai": ("aucune IA configurée (modèle local : TG_LLM_LOCAL_URL ; IA en ligne : clé dans .env)",
              "no AI configured (local model: TG_LLM_LOCAL_URL; online AI: key in .env)"),
    "ai_off": ("IA désactivées (PANEL_ASSISTANT_IA=false)", "AIs disabled (PANEL_ASSISTANT_IA=false)"),
    "ais_label": ("IA (locale et en ligne)", "AI (local and online)"),
    "private": ("vos documents ou votre bibliothèque servent la réponse : elle reste sur ce PC",
                "your documents or your library serve this answer: it stays on this PC"),
    "local_turn": ("attend son tour : le modèle local répond à une demande à la fois",
                   "waiting for its turn: the local model answers one request at a time"),
    "local_part": ("écrit la partie {k} sur {n} : {title}", "writing part {k} of {n}: {title}"),
    "local_ok": ("{ok} partie(s) écrite(s) sur {n}", "{ok} of {n} part(s) written"),
    "local_known": ("le bot connaît déjà cette raison, relue une à une : rien à réécrire", "the bot already knows this reason, checked one by one: nothing to rewrite"),
    "local_none": ("rien à rédiger : les sources répondent mot pour mot", "nothing to write: the sources answer word for word"),
    "cloud_wait": ("lit le dossier…", "reading the brief…"),
    "ai_ok": ("réponse reçue ({chars} caractères)", "answer received ({chars} characters)"),
    "timeout": ("délai dépassé", "timed out"),
    "demo": ("démonstration : agent simulé, aucune lecture", "demo: simulated agent, nothing read"),
    "demo_ai": ("démonstration : aucune IA appelée", "demo: no AI called"),
    # Relecture, harmonisation, solidité
    "check_none": ("aucun texte d'IA à vérifier", "no AI text to check"),
    "check_ok": ("{ok} texte(s) d'IA retenu(s) sur {n}, {removed} phrase(s) signalée(s)",
                 "{ok} of {n} AI text(s) kept, {removed} sentence(s) flagged"),
    "fix_ok": ("{removed} phrase(s) retirée(s)", "{removed} sentence(s) removed"),
    "fix_btc": ("comparaison avec le bitcoin conservé ajoutée", "comparison with holding bitcoin added"),
    "fix_rejected": ("{label} écartée : {why}", "{label} discarded: {why}"),
    "fuse_quotes": ("réponse assemblée : {n} question(s), {src} source(s)", "answer assembled: {n} question(s), {src} source(s)"),
    "fuse_facts": ("les faits du bot répondent", "the bot's facts answer"),
    "fuse_parts": ("réponse assemblée : {n} question(s), {src} source(s), {w} partie(s) rédigée(s)",
                   "answer assembled: {n} question(s), {src} source(s), {w} part(s) written"),
    "fuse_wait": ("fusion des réponses…", "merging the answers…"),
    "fuse_ai": ("{n} réponses fusionnées par {label}", "{n} answers merged by {label}"),
    "fuse_best": ("réponse principale : {label}, {k} apport(s) des autres IA", "main answer: {label}, {k} addition(s) from the other AIs"),
    "audit": ("solidité {grade} : {why}", "reliability {grade}: {why}"),
    "g_high": ("élevée", "high"),
    "g_medium": ("moyenne", "medium"),
    "g_low": ("faible", "low"),
    "g_demo": ("démonstration", "demo"),
    "a_asks": ("{ok} question(s) répondue(s) sur {n}", "{ok} of {n} question(s) answered"),
    "a_crossed": ("{n} recoupée(s)", "{n} confirmed"),
    "a_ai": ("{ok} texte(s) d'IA retenu(s) sur {n}", "{ok} of {n} AI text(s) kept"),
    "a_agree": ("accord {pct} %", "agreement {pct} %"),
    "a_src": ("{n} source(s) réunie(s)", "{n} source(s) gathered"),
    "a_facts": ("appuyée sur les faits du bot", "based on the bot's facts"),
    "a_none": ("aucune source", "no source"),
    "a_removed": ("{n} phrase(s) retirée(s)", "{n} sentence(s) removed"),
    "a_quotes": ("réponse faite de citations, qu'aucune IA n'a rédigée", "an answer made of quotes that no AI has written up"),
    "a_undirect": ("aucune source n'y répond directement", "no source answers it directly"),
    "a_reason": ("{n} raison(s) relue(s) dans une source sûre, sur {m}", "{n} reason(s) found in a reliable source, out of {m}"),
    "a_prices_yes": ("les cours la montrent", "prices show it"),
    "a_prices_no": ("les cours ne la montrent pas", "prices do not show it"),
    "a_unlinked": ("aucune raison connue ne relie les deux", "no known reason links the two"),
    "a_unknown": ("la raison elle-même n'est pas de celles que le bot a relues", "the reason itself is not one that the bot has checked"),
    # Apprendre
    "learn_course": ("le bot en a fait un cours : « {name} », {n} source(s)", "the bot turned it into a course: “{name}”, {n} source(s)"),
    "learn_later": ("le bot étudie en ce moment : il en fera un cours juste après", "the bot is studying right now: it will make a course of it next"),
    "learn_next": ("sujet jamais étudié : son cours passe en premier au programme du bot",
                   "topic never studied: its course now comes first in the bot's curriculum"),
    "learn_known": ("le cours du bot disait déjà tout cela", "the bot's course already said all of this"),
    "learn_answer": ("réponse retenue dans la mémoire du bot (Atelier)", "answer kept in the bot's memory (Workshop)"),
    "learn_talk": (" ; le modèle local en garde l'essentiel pour la suite", "; the local model keeps the gist for what follows"),
    "learn_private": ("vos documents ne s'apprennent pas ainsi : ils restent dans votre bibliothèque",
                      "your documents are not learnt this way: they stay in your library"),
    "learn_none": ("rien de durable à retenir : l'état du bot et l'actualité changent chaque jour",
                   "nothing lasting to keep: the bot's state and the news change every day"),
    # Les titres de la réponse
    "essentiel": ("L'essentiel", "In short"),
    "detail": ("En détail", "In detail"),
    "sources_say": ("Ce qu'en disent les sources", "What the sources say about it"),
    "others": ("Ce que les autres IA ajoutent", "What the other AIs add"),
    "facts": ("Les faits du bot", "The bot's facts"),
    "brain": ("Ce que le bot sait aussi", "What the bot also knows"),
    "docs": ("Dans votre bibliothèque", "In your library"),
    "atts": ("Vos pièces jointes", "Your attachments"),
    "open": ("Questions restées ouvertes", "Questions left open"),
    "next": ("Pour aller plus loin", "Going further"),
    "explain": ("Explique-moi : {name}", "Explain: {name}"),
    "sources": ("Sources (à vérifier)", "Sources (to check)"),
    "ais": ("Avis des IA", "The AIs' views"),
    "limits": ("À vérifier, limites", "To check, limits"),
    "read": ("lire", "read"),
    "asking": ("Je n'ai pas de réponse toute prête : le bot interroge ses agents (web, forums, vidéos, IA, vos documents)…",
               "I have no ready-made answer: the bot is asking its agents (web, forums, videos, AI, your documents)…"),
    "draft": ("Les agents du bot continuent : cette réponse se complète d'elle-même.",
              "The bot's agents are still working: this answer completes itself."),
    "in_en": (" (en anglais)", " (in English)"),
    "in_fr": (" (en français)", " (in French)"),
    "translated": (" (traduit de l'anglais)", " (translated)"),
    "kept": ("retenue", "kept"),
    "kept_parts": ("{ok} partie(s) retenue(s) sur {n}", "{ok} of {n} part(s) kept"),
    "kept_cut": (" ({n} phrase(s) retirée(s) : {why})", " ({n} sentence(s) removed: {why})"),
    "rejected": ("écartée ({why})", "discarded ({why})"),
    "skipped": ("non consultée ({why})", "not consulted ({why})"),
    "failed": ("sans réponse ({why})", "no answer ({why})"),
    "agree": ("accord entre les IA : {pct} %", "agreement between the AIs: {pct} %"),
    "removed": ("{n} phrase(s) retirée(s) par le vérificateur : {why}.", "{n} sentence(s) removed by the checker: {why}."),
    "no_direct": ("Aucune source lue ne répond directement à cette question : la réponse rapproche ce qu'elles disent de ses sujets.",
                  "No source read answers this question directly: the answer brings together what they say about its subjects."),
    "kept_local": ("Vos documents ou votre bibliothèque servent cette réponse : elle a été rédigée sur ce PC, sans IA en ligne.",
                   "Your documents or your library serve this answer: it was written on this PC, without any online AI."),
    "no_answer": ("Aucune IA n'a donné de texte vérifié : la réponse cite les sources et les faits du bot mot pour mot.",
                  "No AI gave a checked text: the answer quotes the sources and the bot's facts word for word."),
    "no_cloud": ("Aucune IA en ligne : pour en ajouter une, python trendguard_bot.py watch set-key claude (saisie masquée ; le banc "
                 "d'évaluation se lance tout seul).",
                 "No online AI: to add one, python trendguard_bot.py watch set-key claude (masked entry; the benchmark runs by itself)."),
    "demo_note": ("Démonstration : les agents sont simulés ; dans le vrai panneau, ils lisent le web et vos documents et consultent les IA.",
                  "Demo: the agents are simulated; in the real panel they read the web and your documents and consult the AIs."),
    "no_advice": ("Ni conseil d'investissement personnalisé, ni prévision de prix ; ce qui vient du web est à vérifier.",
                  "No personal investment advice and no price forecast; what comes from the web is to be checked."),
    "grade_line": ("Solidité de la réponse : {grade} ({why}).", "Reliability of the answer: {grade} ({why})."),
    "failed_job": ("L'approfondissement n'a pas abouti ({why}) : la réponse ci-dessus reste valable.",
                   "The in-depth answer failed ({why}): the answer above still stands."),
    "busy": ("trop de réponses approfondies en cours", "too many in-depth answers running"),
    "compare": ("Pour comparer : du 01/01/2023 au 22/11/2026, BTC conservé sans rien faire a fait +269 % au total (pire baisse −53 %), "
                "contre environ +32 % par an pour la règle du bot (pire baisse −34 %). Résultats passés, aucune garantie.",
                "For comparison: from 01/01/2023 to 22/11/2026, simply holding BTC returned +269% in total (worst drop −53%), against "
                "about +32% a year for the bot's rule (worst drop −34%). Past results, no guarantee."),
}


def say(speak: str, key: str, **kw: Any) -> str:
    """Un texte de l'orchestre dans la langue de Rachelle (fr ou en), accordé
    avec ses nombres."""
    text = L[key][1 if speak == "en" else 0]
    return accorde(text.format(**kw), speak) if kw else text


def name_of(speak: str, sid: str) -> str:
    """Le nom d'un agent dans la langue de Rachelle."""
    return AGENTS[sid][1 if speak == "en" else 0]


def listed(speak: str, items: Sequence[str]) -> str:
    """Une liste sur une ligne, à la ponctuation de sa langue."""
    return ("; " if speak == "en" else " ; ").join(items)
