"""Ce que Rachelle dit des moteurs du bot (comité, risque, portefeuille, porte
d'exécution, évolution…) et de ses examens : une réponse par moteur, lue dans
l'état du bot. Partie de rachelle_fr.py.
"""

from __future__ import annotations

import os
import re
from typing import Any, Dict, List

from trendguard import (
    acceptation,
    autorisation,
    chantiers,
    expert,
    modeles,
    moteur_portefeuille,
    moteur_risque,
    politique,
    porte_examen,
)
from trendguard.texte import fr, jour, jour_heure, norm

from .rachelle_commun import held_back, nombre, rule_settings

HELD_BACK = {"stopped": "Le bot est arrêté : il n'achète rien tant qu'il n'est pas relancé.",
             "bear": "Le marché est baissier (bitcoin sous sa moyenne {sma} jours) : la règle n'achète rien tant "
                     "que ça dure.",
             "full": "Ses {most} places sont prises : il lui faut une vente avant tout nouvel achat."}
REASONS_FR = {"NO_BREAKOUT": "pas de cassure", "LOW_LIQUIDITY": "volume trop faible",
              "REGIME_BLOCK": "BTC sous sa moyenne", "NO_MOMENTUM": "momentum négatif",
              "SHORT_HISTORY": "historique trop court", "NO_VOLATILITY": "volatilité non mesurée",
              "DATA_INVALID": "données inutilisables"}


def _today(ctx: Dict[str, Any], datum: Any, text: str) -> str:
    """La phrase du jour d'un moteur, tirée de `datum`. L'état du bot ne se
    lit pas : elle le dit, au lieu d'un faux « aucun achat évalué »."""
    if not datum and "state" in (ctx.get("illisible") or {}):
        text = "non vérifié, l'état du bot ne se lit pas"
    return "Aujourd'hui : " + re.sub(r",? aujourd'hui\b", "", text) + "."


def a_expert(ctx: Dict[str, Any]) -> str:
    text = expert.summary(ctx.get("expert"))
    if not text:
        return ("**Diagnostic expert** : le bot peut faire lui-même l'analyse et le diagnostic "
                "expert (état, décision, audit, journal financier, PC, Wi-Fi, stratégie), en lecture "
                "seule : python trendguard_bot.py expert (ou --rapide, sans réseau). Je vous en "
                "résumerai ensuite le résultat.")
    return ("**" + text.replace(" : ", "** : ", 1) + "\nLe diagnostic propose ; il n'agit jamais "
            "seul. Pour le refaire : python trendguard_bot.py expert.")


def a_comite(ctx: Dict[str, Any]) -> str:
    cm = ctx.get("comite") or {}
    views = cm.get("views") or {}
    words = set(norm(ctx.get("message", "")).split())
    named = [v for a, v in views.items() if a in words]
    if named:
        lines = [f"**Avis du comité d'agents** (bougie du {jour(cm.get('day'))}) :"]
        for v in named:
            lines.append(f"- {v['text']}")
            lines += [f"  - {r}" for r in v.get("reasons", [])[1:3]]
    elif views:
        lines = [f"**Comité d'agents** (bougie du {jour(cm.get('day'))}), sur les cryptos que la règle proposait :"]
        lines += [f"- {v['text'].split(' — ')[0]}" for v in views.values()]
    else:
        lines = ["**Comité d'agents** : chaque nuit, quinze agents donnent leur avis sur les cryptos que la "
                 "règle propose d'acheter : onze jugent (données, technique, quant, régime, sentiment, risque, "
                 "portefeuille, « pas de trade », critique, équipe rouge, vérificateur) et quatre informent sans "
                 "voter (chercheur, macro, dérivés, flux). Aucune n'était proposée à la dernière décision. "
                 "Pour une crypto précise : python trendguard_bot.py comite aave."]
    lines.append("Leur avis est consultatif : la règle du bot et la porte d'exécution décident, jamais un agent.")
    return "\n".join(lines)


def a_modeles(ctx: Dict[str, Any]) -> str:
    rows = ctx.get("modeles") or []
    lines = ["**Modèles d'IA** : " + (modeles.describe(rows) if rows else "état inconnu pour l'instant") + "."]
    lines += [
        "- Le bot connaît huit fournisseurs (Claude, GPT, Gemini, DeepSeek, Mistral, Kimi, Perplexity, Grok) "
        "et un modèle local facultatif ; seuls ceux dont vous avez mis la clé, et qui ont réussi leur banc "
        "d'évaluation (lancé à la saisie de la clé), sont employés.",
        "- Pour chaque question, le modèle le mieux noté sur ses mesures réelles répond ; s'il échoue, le suivant "
        "prend le relais, et sans IA je réponds moi-même à partir de l'état du bot.",
        "- Chaque réponse est vérifiée : un montant absent des données du bot est rejeté.",
        "- Chaque appel est noté (durée, erreur, version de la consigne) ; après trois échecs de suite, un "
        "modèle est mis de côté 15 minutes (disjoncteur).",
        "- Un texte qui ressemble à une clé ou un mot de passe n'est jamais envoyé à une IA extérieure.",
        "- Une IA conseille ou explique ; elle ne passe jamais d'ordre. État : python trendguard_bot.py modeles."]
    return "\n".join(lines)


RECO_FR = {"BUY_SIGNAL": "signal d'achat de la règle", "WATCH": "à surveiller", "NO_TRADE": "pas de trade"}


def a_analyse(ctx: Dict[str, Any]) -> str:
    fi = ctx.get("finance") or {}
    assets = fi.get("assets") or {}
    words = set(norm(ctx.get("message", "")).split())
    named = [a for a in assets if a in words]
    names = RECO_FR
    if not assets:
        return ("**Analyse financière** : chaque nuit, le bot analyse chaque crypto (qualité des données, "
                "indicateurs, régime, liens entre cryptos, prévisions de fréquence, scénarios) et dit « signal », "
                "« à surveiller » ou « pas de trade », avec ses raisons. Pour une crypto : "
                "python trendguard_bot.py finance aave.")
    lines = [f"**Analyse financière** (bougie du {jour(fi.get('day'))}) :"]
    for a in named or fi.get("top") or []:
        x = assets[a]
        p = (f" ; dans le passé comparable, hausse à 30 jours {fr(x['p_up'] * 100, '.0f')} % des fois "
             f"({x.get('cases')} cas)" if x.get("p_up") is not None else "")
        lines.append(f"- {a.upper()} : {names.get(x['reco'], x['reco'])}"
                     + (f" ({' ; '.join(x['reasons'][:2])})" if x.get("reasons") else "") + p + ".")
    lines.append("Une analyse aide à comprendre ; elle ne décide pas : la règle du bot et la porte d'exécution "
                 "décident. Une fréquence passée n'est pas une promesse.")
    return "\n".join(lines)


def a_regle(ctx: Dict[str, Any]) -> str:
    """La règle du bot vue par sa fiche (moteur de stratégie) : ce qui retient
    le bot en ce moment, les candidates du jour et, pour une crypto nommée, la
    condition d'achat qui manque."""
    sg = ctx.get("strategie") or {}
    assets = sg.get("assets") or {}
    why = held_back(ctx)
    lines = [HELD_BACK[why].format(sma=int(rule_settings(ctx)["regime_sma"]),
                                   most=int((ctx.get("status") or {}).get("max_positions") or 8))] if why else []
    if not assets:
        return "\n".join(lines + [
            "**La règle du bot** est décrite dans une fiche (moteur de stratégie) : régime de BTC, cassure du "
            "plus haut de 30 jours, momentum de 90 jours, historique, volume. Chaque nuit, chaque crypto est "
            "dite « candidate » ou « pas de trade » avec la condition qui manque. Pour la voir : "
            "python trendguard_bot.py regle."])
    words = set(norm(ctx.get("message", "")).split())
    named = [a for a in assets if a in words]
    lines.append(f"**La règle du bot** (bougie du {jour(sg.get('day'))}, fiche {sg.get('id')} v{sg.get('version')}) : "
                 + (f"candidates : {', '.join(a.upper() for a in sg.get('candidates') or [])}"
                    if sg.get("candidates") else "aucune crypto ne remplit toutes les conditions d'achat") + ".")
    for a in named or []:
        x = assets[a]
        if x["d"] == "NO_TRADE":
            lines.append(f"- {a.upper()} : pas de trade — " + " ; ".join(x.get("why") or []) + ".")
        else:
            lines.append(f"- {a.upper()} : " + {"TRADE_CANDIDATE": "toutes les conditions d'achat remplies",
                                                 "HOLD": "détenue, gardée tant que la clôture reste au-dessus du stop",
                                                 "EXIT": "vendue, clôture sous le stop"}.get(x["d"], x["d"]) + ".")
    if not named:
        top = sorted((sg.get("reasons") or {}).items(), key=lambda kv: -kv[1])[:2]
        if top:
            lines.append("Raisons les plus fréquentes de ne pas acheter : "
                         + ", ".join(f"{REASONS_FR.get(k, k)} ({v})" for k, v in top) + ".")
    lines.append("La fiche décrit la règle exécutée, vérifiée chaque nuit" + (
        "" if not sg.get("mismatch") else " : ÉCART signalé, fiche à corriger") + " ; la porte d'exécution décide.")
    return "\n".join(lines)


def a_moteur_risque(ctx: Dict[str, Any]) -> str:
    """Le moteur de risque : état et décision du jour, VaR, pire stress,
    budget, premier contributeur ; ce qu'il applique et ce qu'il ne fait que
    dire."""
    mr = ctx.get("moteur_risque") or {}
    view = mr.get("post") or mr.get("pre")
    head = ("**Moteur de risque** : à chaque décision, avant et après les achats, il mesure la VaR et la perte "
            "moyenne au-delà (quatre méthodes), la volatilité, la queue des pertes, les corrélations, la "
            "concentration, la liquidité, la baisse depuis le plus haut, le budget de risque, la part de chaque "
            "crypto, les tests de résistance et le choc qui déclencherait l'arrêt d'urgence.")
    if not view:
        return head + " Pas encore d'évaluation : la prochaine décision en fera une. Commande : python trendguard_bot.py risque."
    bear = ((ctx.get("reasoning") or {}).get("current") or {}).get("bull") is False
    lines = [head, f"Bougie du {jour(mr.get('day'))} : " + (view.get("error") and f"évaluation impossible ({view['error']})"
                                                            or moteur_risque.describe(view, bear=bear))]
    lines.append("Il n'applique qu'une chose : sans évaluation valide du jour, aucun achat (les ventes restent "
                 "permises). Le reste informe : les limites de la règle (1 % par achat, plafonds, arrêt d'urgence à "
                 "−40 %) restent celles de la porte d'exécution. Une confiance n'est pas une probabilité de gain.")
    return "\n".join(lines)


DOCS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "docs")


def doc_points(name: str, heading: str = "## Conclusions", limit: int = 6) -> List[str]:
    """Les points d'une section d'un rapport tiré du code (docs/<name>),
    pour répondre avec les chiffres mesurés ; vide si le rapport manque."""
    try:
        with open(os.path.join(DOCS, name), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return []
    if heading not in text:
        return []
    body = text.split(heading, 1)[1].split("\n## ", 1)[0]
    points, cur = [], ""
    for line in body.splitlines():
        if line.startswith("- "):
            if cur:
                points.append(cur)
            cur = line[2:].strip()
        elif cur and line.strip():
            cur += " " + line.strip()
        elif cur:
            points.append(cur)
            cur = ""
    if cur:
        points.append(cur)
    return points[:limit]


def a_sre(ctx: Dict[str, Any]) -> str:
    """La fiabilité du PC et du bot : anomalies, prévisions, remédiations."""
    view = ctx.get("sre") or {}
    return "\n".join([
        "**Fiabilité (SRE)** : au-dessus du plan de contrôle, je cherche les anomalies (arrêts imprévus du PC, "
        "écart d'horloge, place sur le disque, âge de la sauvegarde, note des données), chacune comparée à sa "
        "référence ; je fais des prévisions (disque plein, arrêts aux mêmes heures) — une prévision n'est jamais "
        "une certitude.",
        "Pour chaque service en panne, une remédiation classée LOW à CRITICAL avec son rayon d'impact : seule la "
        "relance du bot par son superviseur se fait seule ; le reste attend vous, et une remédiation critique ne "
        "s'autorise jamais elle-même.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "Détail : python trendguard_bot.py sre. Je lis et j'explique, je n'agis pas."])


def a_ingenierie(ctx: Dict[str, Any]) -> str:
    """Comment le code du bot change et arrive sur ce PC."""
    view = ctx.get("ingenierie") or {}
    return "\n".join([
        "**Ingénierie et exploitation** : chaque changement du code est tracé (git : quoi, pourquoi, quand, écrit "
        "ou non avec une IA) ; les tests tournent sur GitHub à chaque envoi (style, tests, audit des bibliothèques) ; "
        "les versions des bibliothèques sont figées et comparées à celles installées sur ce PC.",
        "Le bot n'écrit jamais son propre code : la seule mise à jour qu'il installe est une Pull Request que vous "
        "avez fusionnée, aux contrôles au vert, avec retour automatique à la version précédente en cas d'échec, et "
        "jamais en réel sans votre commande.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "Détail : python trendguard_bot.py ingenierie. Je lis et j'explique, je n'agis pas."])


def a_gouvernance(ctx: Dict[str, Any]) -> str:
    """La gouvernance : qui possède quoi, qui peut quoi, les portes de qualité."""
    view = ctx.get("gouvernance") or {}
    return "\n".join([
        "**Gouvernance de l'architecture** : chaque responsabilité critique a un seul responsable (le risque, les "
        "politiques, l'autorisation, la validation finale, l'exécution : cinq modules différents) ; chaque donnée "
        "critique a une seule source de vérité ; les modules d'intelligence ne touchent jamais aux ordres ; un "
        "seul endroit du code peut acheter, après la porte et la validation finale. Armer le réel, changer le "
        "risque, lever le mode sûr : vous seul.",
        "Dix portes de qualité (fonctionnel, contrats, sécurité, performance, fiabilité, intégrité des données, "
        "observabilité, reprise après panne, reproductibilité, gouvernance) : conforme, non conforme ou non jugée ; "
        "un échec sur une porte critique bloque.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "Détail : python trendguard_bot.py gouvernance. Je lis et j'explique, je n'agis pas."])


def a_perception(ctx: Dict[str, Any]) -> str:
    """La perception : ce que le bot voit du marché, source par source."""
    view = ctx.get("perception") or {}
    return "\n".join([
        "**Perception** : ce que le bot voit du marché, source par source — ses bougies de Binance, les deux caches "
        "de bougies, la note des données, les carnets d'ordres, l'horloge, le calendrier. Chaque observation a sa "
        "source, sa date et sa provenance ; une bougie pas encore close est refusée ; une donnée sans date n'est "
        "jamais comparée.",
        "Quand deux sources parlent du même jour, elles sont recoupées : d'accord à 0,5 % près (confirmé), ou en "
        "conflit — la source de plus haut rang l'emporte, jamais une moyenne. Ce qui manque est dit INCONNU, jamais "
        "deviné.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "La perception observe, elle ne décide pas : aucun lien direct vers la politique, l'autorisation, la porte "
        "ou les ordres. Détail : python trendguard_bot.py perception. Je lis et j'explique, je n'agis pas."])


def a_jumeau(ctx: Dict[str, Any]) -> str:
    """Le jumeau numérique : le paper rejoué, le Monte-Carlo, les crises."""
    view = ctx.get("jumeau") or {}
    return "\n".join([
        "**Jumeau numérique** : une copie du bot qui tourne dans le simulateur. Elle rejoue l'essai paper avec la "
        "même boucle que le backtest et vérifie que les achats sont les mêmes ; un Monte-Carlo (trois ans tirés au "
        "hasard par blocs de 30 jours) donne la pire baisse atteinte une fois sur vingt, et il n'est cru que s'il a "
        "convergé (moins de 1 % d'écart en doublant les tirages) ; les crises passées sont rejouées, une panne de "
        "données est injectée, chaque réglage est bougé de 10 %.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "Une simulation n'est jamais une observation : le jumeau n'écrit rien dans le bot et ne parle pas à Binance.",
        "Détail : python trendguard_bot.py jumeau. Je lis et j'explique, je n'agis pas."])


def a_objectifs(ctx: Dict[str, Any]) -> str:
    """La mission et le chemin jusqu'au réel."""
    view = ctx.get("objectifs") or {}
    return "\n".join([
        "**Mission et objectifs** : aller au réel en sécurité, quand les preuves le permettent. La mission est "
        "découpée en objectifs mesurables — chaque point de la porte du réel (60 jours de paper, 10 trades clos, "
        "vérification sans ordre, alertes, sécurité du rapport…), l'acceptation du paper, puis les paliers du réel "
        "— chacun avec qui doit agir : vous, le bot, le temps ou le marché.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "L'estimation est une fourchette, pas une promesse ; armer le réel, changer le risque et lever le mode sûr "
        "restent à vous seul.",
        "Détail : python trendguard_bot.py objectifs. Je lis et j'explique, je n'agis pas."])


def a_causal(ctx: Dict[str, Any]) -> str:
    """Ce qui cause quoi dans la règle, et ce qui est prouvé."""
    return "\n".join([
        "**Intelligence causale** : une corrélation n'est pas une cause. Le graphe causal de la règle est écrit "
        "(la tendance de BTC permet d'acheter, la cassure donne le signal, la volatilité et le risque font la "
        "taille, le stop suiveur fait le résultat, les frais le réduisent), et chaque lien est éprouvé par une "
        "intervention dans le simulateur : mêmes données, une seule cause changée, sur chaque époque séparément, "
        "avec un témoin qui ne change rien.",
        "Une simulation n'est pas une expérience réelle : aucun lien ne dépasse le niveau 4 sur 6. Les incidents "
        "remontent à leur cause racine.",
        "Détail : python trendguard_bot.py causal. Je lis et j'explique, je n'agis pas."])


def a_monde(ctx: Dict[str, Any]) -> str:
    """Le modèle du monde : ce que le bot voit, et les « et si »."""
    view = ctx.get("monde") or {}
    return "\n".join([
        "**Modèle du monde** : ce que le bot voit à cet instant (marché, données, portefeuille, stratégie, sûreté), "
        "chaque élément daté, sourcé et classé — observé, interprété, déduit — et jamais une hypothèse présentée "
        "comme un fait ; ce qui a changé jour après jour ; le raisonnement de la décision du jour, étape par étape.",
        "Et si le marché perdait 10, 20 ou 30 % ? Les stops touchés, le capital, l'arrêt d'urgence — des scénarios "
        "sans probabilité inventée, pas des prévisions.",
        _today(ctx, view, view.get("text") or "non mesuré"),
        "Détail : python trendguard_bot.py monde. Je lis et j'explique, je n'agis pas."])


def a_memoire(ctx: Dict[str, Any]) -> str:
    """La mémoire du bot : ce qu'il sait, relié et daté."""
    view = ctx.get("memoire") or {}
    return "\n".join([
        "**Mémoire et graphe de connaissances** : ce que le bot sait — cryptos, positions, trades, ordres, "
        "décisions, retraits annoncés, modèles, services, contrats, procédures — relié et daté, reconstruit à la "
        "demande depuis ses sources de vérité (état du bot, journal financier, registres), jamais stocké à part.",
        "Chaque fait a sa source et ses dates ; une déduction est marquée comme telle ; ce qu'une source "
        "extérieure dit reste « rapporté », jamais un fait.",
        _today(ctx, view, view.get("text") or "non mesurée"),
        "Tout sur une crypto : python trendguard_bot.py memoire ETH. Je lis et j'explique, je n'agis pas."])


def a_recherche(ctx: Dict[str, Any]) -> str:
    """Ce que le bot lit et ce qu'il en croit."""
    return "\n".join([
        "**Recherche et connaissances** : une information lue sur Internet n'est jamais tenue pour vraie d'office. "
        "Chaque source a son rang (officielle : Binance ; professionnelle : calendrier, Fear & Greed, CoinGecko ; "
        "presse ; communauté : Hacker News, Mastodon, les IA), sa confiance (rang, fiabilité mesurée "
        "sur les vrais cours, fraîcheur) et sa durée de validité. Un agrégateur qui reprend la presse n'est pas une "
        "confirmation de plus.",
        "Seule une annonce officielle de Binance peut empêcher un achat ; le savoir ne peut que reporter un achat, "
        "et seulement sur des sources prouvées ; une IA n'agit jamais. Les contradictions du jour sont relevées.",
        "Détail : python trendguard_bot.py recherche. Je lis et j'explique, je n'agis pas."])


def a_cyber(ctx: Dict[str, Any]) -> str:
    """La cybersécurité : ce qui est défendu, où le bot peut se connecter."""
    view = ctx.get("cyber") or {}
    return "\n".join([
        "**Cybersécurité** : l'inventaire de ce qui est à défendre (code, bases, journaux, fichier des secrets, clé "
        "Binance — présence seulement, jamais la valeur), chaque adresse Internet du code comparée à une liste "
        "blanche, l'intégrité du code (aucun fichier modifié hors Pull Request), les bibliothèques à la version "
        "testée, les événements de sécurité et la réponse prévue à chacun.",
        _today(ctx, view, view.get("text") or "état non mesuré"),
        "C'est une défense, jamais offensif : rien n'est scanné ni attaqué ; les seules réactions automatiques "
        "réduisent (clé exposée refusée, ordre inconnu : arrêt, mode sûr).",
        "Détail : python trendguard_bot.py cyber. Je lis et j'explique, je n'agis pas."])


def a_apprentissage(ctx: Dict[str, Any]) -> str:
    """La gouvernance des modèles : ce qui apprend, ce qui ne peut changer
    que par vous."""
    return "\n".join([
        "**Gouvernance des modèles** : tout ce qui apprend ou décide à partir des données (la règle, l'évolution "
        "encadrée, le palier de risque, le moteur de risque, la note des données, le carnet d'ordres, le savoir, "
        "l'analyse financière, le comité, les IA) a sa fiche, son niveau de risque et son état.",
        "Seul : la normale du carnet, le calibrage des prévisions, le choix de l'IA par ses mesures. Après épreuves "
        "et 30 jours d'essai : les réglages de la règle ; le risque par achat, un cran à la fois, jusqu'au plafond "
        "que vous avez fixé. Vous seul : les plafonds de risque, la porte, l'autorisation, le réel, les clés, le code.",
        "En réel contrôlé et en production limitée, l'évolution est gelée : rien n'est appris avec de l'argent réel "
        "avant la production.",
        "Détail, dérive et 70 critères : python trendguard_bot.py apprentissage. Je lis et j'explique, je n'agis pas."])


def a_controle(ctx: Dict[str, Any]) -> str:
    """Le plan de contrôle : la santé de tout TrendGuard et les incidents."""
    view = ctx.get("controle") or {}
    lines = ["**Plan de contrôle** : la santé de chaque service (le bot, Binance, les données, la porte "
             "d'exécution, le moteur de risque, les journaux, les sauvegardes, les alertes, le panneau…), les "
             "incidents du moment regroupés par cause, chacun avec sa procédure, les objectifs de service et les "
             "sauvegardes (âge, restauration d'essai).",
             _today(ctx, view, view.get("text") or "état non mesuré")]
    lines += [f"- {i['severity']} : {i['what']} ({i['detail']})" for i in (view.get("incidents") or [])[:4]]
    lines.append("Il voit, il n'agit pas : le superviseur relance le bot après un plantage et peut poser le mode "
                 "sûr, rien d'autre. Détail : python trendguard_bot.py controle. Je lis et j'explique, je n'agis pas.")
    return "\n".join(lines)


def a_deploiement(ctx: Dict[str, Any]) -> str:
    """Les paliers du réel : où en est le bot, ce qui fait monter d'un palier."""
    view = ctx.get("deploiement") or {}
    return "\n".join([
        "**Paliers du réel** : paper → réel simulé (testnet de Binance) → réel contrôlé → production limitée → "
        "production, un palier à la fois. Seul un réglage que vous changez fait monter d'un palier ; le bot ne "
        "s'en donne jamais un, même avec d'excellents résultats.",
        _today(ctx, view, view.get("text") or "palier inconnu"),
        "Réel contrôlé : 2 achats par jour au plus, 40 % du capital acheté par jour, capital confié au bot fixé par "
        "vous (TG_MAX_CAPITAL) ; production limitée : 4 achats, 75 %. Ces plafonds ne font que réduire.",
        "Exécutions : " + (view.get("quality") or ("aucune exécution mesurée" if view else "non vérifiées")) + ".",
        "Détail des portes et des 60 critères : python trendguard_bot.py deploiement. Je lis et j'explique, je "
        "n'agis pas."])


def a_porte(ctx: Dict[str, Any]) -> str:
    """La porte d'exécution : le dernier contrôle avant un ordre."""
    view = ctx.get("porte") or {}
    lines = ["**Porte d'exécution** : aucun achat sans elle, en paper comme en réel. Elle contrôle le risque, "
             "l'arrêt d'urgence, le mode sûr, les limites et, en réel, les règles de Binance ; elle autorise pour 5 "
             "minutes ; puis, juste avant l'ordre, une validation finale vérifie que rien n'a changé (autorisation "
             "encore valable et non utilisée, mode sûr toujours levé, risque inchangé, sinon nouveau contrôle). "
             "Une panne ou un doute : pas d'achat. Les ventes n'y passent pas : réduire le risque reste toujours "
             "possible.",
             _today(ctx, view, porte_examen.describe(view))]
    lines += [f"- {x}" for x in (view.get("reasons") or [])[-3:]]
    lines.append("Examen complet (50 critères, essai de 10 000 demandes) : python trendguard_bot.py porte. "
                 "Je lis et j'explique, je n'agis pas : je n'ai aucune route vers Binance.")
    return "\n".join(lines)


def a_autorisation(ctx: Dict[str, Any]) -> str:
    """Le moteur d'autorisation : qui peut faire quoi."""
    return "\n".join([
        "**Moteur d'autorisation** : qui peut faire quoi, à quelles conditions. Refus par défaut. Vous seul pouvez "
        "armer le réel (deux réglages explicites), changer les plafonds de risque, lever le mode sûr, reprendre "
        "après l'arrêt d'urgence, saisir des clés et fusionner du code. La règle propose un achat, la porte "
        "l'autorise, le bot l'exécute ; aucune IA, aucun agent (moi comprise) n'a de droit critique : je lis et "
        "j'explique, je n'agis pas.",
        _today(ctx, ctx.get("autorisation"), autorisation.describe(ctx.get("autorisation"))),
        "Chaque action du panneau passe par cette matrice. Détail : python trendguard_bot.py autorisation."])


def a_politique(ctx: Dict[str, Any]) -> str:
    """Le moteur de politiques : le registre et le jour."""
    return "\n".join([
        "**Moteur de politiques** : les règles qui disent quand un achat est permis, limité, soumis à votre accord, "
        f"reporté ou interdit, écrites en registre versionné ({len(politique.REGISTRY)} politiques, "
        f"{politique.REGISTRY_VERSION}), chacune avec sa raison et son seuil ; une politique illisible bloque ; "
        "la plus grave l'emporte.",
        _today(ctx, ctx.get("politique"), politique.describe(ctx.get("politique"))),
        "La porte d'exécution reste la seule à appliquer ; le registre en est la description, vérifiée à chaque "
        "achat. Aucune dérogation silencieuse : une règle change dans le code, versionnée et testée. Registre : "
        "python trendguard_bot.py politique."])


def a_acceptation(ctx: Dict[str, Any]) -> str:
    """Les critères d'acceptation du paper : verdict, note, ce qui manque."""
    ac = ctx.get("acceptation") or {}
    lines = ["**Acceptation du paper** (critères AC-001 à AC-044) : chaque critère mesuré sur le bot ou prouvé par "
             "un test du dépôt ; un seul critère P0 raté suffit à bloquer ; il faut aussi au moins 30 jours et 30 "
             "événements d'observation, et un paper identique au backtest de la même période."]
    if ac.get("rows"):
        lines.append(_today(ctx, ac, acceptation.describe(ac)))
        lines += [f"- {m}" for m in ac.get("missing", [])[1:3]]
    lines.append("Le paper valide la préparation ; il n'autorise jamais le réel (politique, autorisation et porte "
                 "d'exécution restent à franchir). Détail : python trendguard_bot.py acceptation.")
    return "\n".join(lines)


def a_portefeuille(ctx: Dict[str, Any]) -> str:
    """Le moteur de portefeuille : l'état du jour et ce que dit l'étude de la
    taille des achats."""
    lines = ["**Moteur de portefeuille** : à chaque décision, poids, exposition, liquidités, concentration, risque "
             "engagé contre le plafond, volatilité et part de chaque crypto dans le risque ; d'autres répartitions "
             "(parts égales, variance minimale, parité de risque…) sont calculées pour comparer.",
             _today(ctx, ctx.get("portefeuille"), moteur_portefeuille.describe(ctx.get("portefeuille")))]
    lines += [f"- {p}" for p in doc_points("PORTEFEUILLE.md", "## Verdict", 3)]
    lines.append("La règle donne à chaque achat le même risque jusqu'à son stop (une parité de risque) et ne "
                 "rééquilibre jamais : vendre une partie des gagnants couperait les meilleurs trades. Étude : "
                 "python trendguard_bot.py portefeuille etude.")
    return "\n".join(lines)


def a_quant(_ctx: Dict[str, Any]) -> str:
    """Le laboratoire quantitatif : ses conclusions mesurées (docs/QUANT.md)."""
    lines = ["**Laboratoire quantitatif** (moteur quantitatif) : lois des rendements, stationnarité, persistance, "
             "volatilité (EWMA, GARCH), liens entre cryptos, pouvoir prédictif de la règle, anomalies, ruptures et "
             "régimes cachés, mesurés sur les cours de Binance. Consultatif : rien ne change la règle."]
    lines += [f"- {p}" for p in doc_points("QUANT.md")]
    lines.append("Rapport : docs/QUANT.md ; pour le refaire : python trendguard_bot.py quant. Une mesure du passé "
                 "n'est ni une certitude ni une promesse.")
    return "\n".join(lines)


def a_validation(_ctx: Dict[str, Any]) -> str:
    return ("**Validation du backtest** (moteur de backtest) : la règle rejouée sur l'historique Binance avec un "
            "manifeste (refaite, elle donne exactement le même résultat), des données contrôlées avant de simuler, "
            "des coûts, un glissement et des achats en retard éprouvés, la capacité, les régimes, des achats au "
            "hasard pour comparer, et une statistique qui tient compte des essais (Sharpe dégonflé, probabilité de "
            "sur-ajustement). Verdict : valide, avec réserves, invalide ou rejeté ; prête pour le moteur de risque "
            "ou recherche seulement. Rapport : docs/VALIDATION.md ; pour le refaire : "
            "python trendguard_bot.py validation. Un backtest n'est jamais une garantie de performance future.")


def a_chantiers(ctx: Dict[str, Any]) -> str:
    cs = ctx.get("chantiers") or {}
    lines = ["**Feuille de route** : " + (f"{cs.get('components', 0)} composants suivis, chacun avec sa priorité, "
                                          "ses dépendances et ses preuves." if cs else "état inconnu pour l'instant.")]
    for g in cs.get("gates") or []:
        lines.append(f"- Porte {g['gate']} ({g['name']}) : {'franchie' if g['ok'] else 'fermée'}.")
    if cs.get("live"):
        lines.append(f"- Porte 8 (réel) : {chantiers.describe_live(cs['live'])}.")
    lines.append("Tant que la porte du réel est fermée, aucun achat réel n'est possible, même si le compte Live est en "
                 "service. Détail : python trendguard_bot.py chantiers portes.")
    return "\n".join(lines)


def a_learning(ctx: Dict[str, Any]) -> str:
    lr = (ctx.get("status") or {}).get("learning") or {}
    lines = [
        "**Apprentissage libre** : le bot apprend en continu, sans attendre ni demander, "
        "et s'en sert aussitôt.",
        "- Carnets d'ordres : il apprend l'écart achat/vente et la profondeur normaux de chaque "
        "crypto (relevés toutes les 10 minutes le temps de les apprendre, puis toutes les "
        "heures) ; sa ruse diffère un achat dès qu'un carnet "
        "s'écarte de SA normale, jamais avec un seuil plus large que 0,5 %.",
        "- Prévisions : chaque probabilité annoncée est comparée à la clôture ; les suivantes "
        "sont corrigées par cette expérience.",
        "- Veille : annonces officielles de Binance relues toutes les heures.",
        "- Les règles (cassure, stops, lecture du marché) et le palier de risque (1 à 2 % par "
        "achat) ne changent que par l'évolution encadrée, avec épreuves et essai de 30 jours.",
    ]
    if lr.get("text"):
        lines.append(f"- Ce qu'il sait déjà : {lr['text']}.")
    return "\n".join(lines)


def a_evolution(ctx: Dict[str, Any]) -> str:
    """Évolution encadrée : niveau, épreuves, palier de risque (1 à 2 % par
    achat) et ce qui reste hors de sa portée."""
    ev = (ctx.get("status") or {}).get("evolution") or {}
    if not ev.get("enabled"):
        return ("**Évolution encadrée** : désactivée (TG_EVOLUTION=false). Le bot garde ses "
                "réglages fixes ; il mesure chaque semaine si sa stratégie marche toujours.")
    changes = ", ".join(f"{c['param']} {c['from']} → {c['to']}" for c in ev.get("changes") or [])
    lines = [
        f"**Évolution encadrée** : le bot est au niveau {ev['level']} sur {ev['levels']}, "
        f"« {ev['name']} ».",
        "- Chaque jour après la décision, il cherche un meilleur réglage (cassure, stops, "
        "lecture du marché) et le soumet à 5 épreuves : deux époques, frais doublés, énigmes "
        "des crises passées, plateau et hasard.",
        "- Le plus simple qui les réussit toutes est adopté, puis mis à l'essai 30 jours. "
        "Réussi : il monte de niveau (plus de liberté, épreuves plus dures). Raté : retour aux "
        "anciens réglages et un niveau de moins.",
        "- Palier de risque : il peut porter son risque par achat de 1 % à 2 %, un cran de "
        "0,25 % à la fois, si son analyse le justifie (meilleur sur les deux époques, pire "
        "baisse loin de l'arrêt d'urgence), le capital près de son plus haut et le marché "
        "haussier ; retour à 1 % à la première alerte.",
        "- Hors de sa portée : nombre de positions, arrêt d'urgence et passage en réel.",
        f"- Réglages changés : {changes or 'aucun, réglages d’origine'}.",
    ]
    pal = ev.get("risk")
    if pal:
        lines.append(f"- Palier actuel : {nombre(pal['pct'], 2)} % par achat ({nombre(pal['max_pct'], 2)} % "
                     f"au plus)." + (f" {pal['last_text']}" if pal.get("last_text") else ""))
    if ev.get("probation"):
        lines.append(f"- En essai depuis le {jour_heure(ev['probation']['since'])} : {ev['probation']['text']}.")
    if ev.get("last_text"):
        lines.append(f"- Dernier examen : {ev['last_text']}")
    return "\n".join(lines)
