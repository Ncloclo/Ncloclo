"""Les réponses de Rachelle en français, sujet par sujet, écrites sur l'état du
bot et les marchés du moment (en anglais : rachelle_en.py). `TOPICS` relie
les mots d'une question à la réponse et aux boutons proposés.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Tuple

from trendguard import analyste, courtiers, paiements, profil, report_render
from trendguard.commun import as_number
from trendguard.devise import XOF_PER_EUR
from trendguard.sauvegarde import KEEP
from trendguard.texte import fr, fr_plain, jour, norm, prix

from .rachelle_auto import auto_text
from .rachelle_commun import (
    NAME,
    AssetFacts,
    about_sections,
    amount_asked,
    asset_facts,
    asset_label,
    assets_named,
    every_value,
    followed_cryptos,
    hm,
    nombre,
    rule_settings,
    universe_size,
    wallet_line,
)
from .rachelle_comptes import accounts_text, mode_said
from .rachelle_fr_moteurs import (
    RECO_FR,
    a_acceptation,
    a_analyse,
    a_apprentissage,
    a_autorisation,
    a_causal,
    a_chantiers,
    a_comite,
    a_controle,
    a_cyber,
    a_deploiement,
    a_evolution,
    a_expert,
    a_gouvernance,
    a_ingenierie,
    a_jumeau,
    a_learning,
    a_memoire,
    a_modeles,
    a_monde,
    a_moteur_risque,
    a_objectifs,
    a_perception,
    a_politique,
    a_porte,
    a_portefeuille,
    a_quant,
    a_recherche,
    a_regle,
    a_sre,
    a_validation,
)
from .rachelle_pourquoi import why_text
from .rachelle_presse import headlines, news_text, values_text
from .rachelle_serveur import machine, on_server, phone_text, said, server_text
from .rachelle_trading import trading_text

UNREAD = "⚠️ Une partie de mes données ne se lit pas pour l'instant ({what}) : ma réponse peut être incomplète."
LOST = ("Je ne peux pas vous le dire pour l'instant : une de mes données ne se lit pas ({what}), et je préfère vous "
        "le dire plutôt que de vous donner un chiffre faux.\n{why}")
# Le nom de chaque donnée que le panneau me donne (server.assistant_context).
DATA_NAMES = {
    "state": "état du bot", "status": "état du bot", "news": "actualités et marchés", "bourses": "bourses du monde",
    "assets": "cours des cryptos", "trades": "trades clos", "btc_since": "cours du bitcoin",
    "analyste": "analyste des matières premières", "sections": "vos sections", "comptes": "vos comptes",
    "manuel": "votre trading manuel", "auto": "l'équipe du trading auto",
    "valeurs": "cours de toutes les valeurs",
    "courtiers": "courtiers", "reasoning": "raisonnement du jour",
    "positions": "positions", "anticipation": "anticipation", "security": "centre de sécurité",
    "report": "rapport quotidien", "expert": "diagnostic expert", "modeles": "modèles d'IA", "rachelle": "les agents du bot",
    "chantiers": "feuille de route", "acceptation": "acceptation du paper", "deploiement": "paliers du réel"}
WELCOME = (f"Je suis {NAME}, ravie de vous accueillir. Comment puis-je vous aider "
           f"aujourd'hui ?")

SCOPE = ("Je peux vous aider sur les objectifs du bot, les marchés crypto et financiers, le "
         "trading, la connexion et la configuration de votre téléphone, l'utilisation du "
         "panneau et votre accès.")

OPENERS = ("Avec plaisir !", "Bien sûr !", "Très bonne question !", "Volontiers !")

CLOSERS = ("N'hésitez pas si vous avez une autre question.",
           "Je reste à votre disposition.",
           "Puis-je vous aider sur autre chose ?")

SUGGESTIONS = ["Quel est l'objectif du bot ?", "Que va faire le bot ce soir ?",
               "Comment va le marché crypto ?", "Suis-je en sécurité ?",
               "Quels sont les signaux du jour ?", "Prix de l'or et de Toyota",
               "Pourquoi l'or monte quand les taux baissent ?",
               "Quelle somme minimale pour 5 cryptos et 2 devises ?",
               "Comment trader moi-même ?", "Que fait l'équipe du trading auto ?",
               "Comment payer dans mon pays ?", "Et la bourse ?", "Connecter mon téléphone",
               "Héberger le bot sur un serveur",
               "Configurer mon téléphone",
               "Comment utiliser le panneau ?", "Créer mon accès (mot de passe)",
               "Qu'est-ce qu'un stop ?"]


def _pc(v: Any, d: int = 1) -> str:
    try:
        return fr(float(v), f"+.{d}f") + " %"
    except (TypeError, ValueError):
        return "–"


def a_objectives(ctx: Dict[str, Any]) -> str:
    """L'objectif : tous les marchés au même titre (argent fictif), puis la règle du capital du bot et son
    historique, comparé au bitcoin conservé sans rien faire."""
    st = ctx.get("status") or {}
    r = _rules(ctx)
    return (
        "**Objectif** : capter les grandes tendances de tous les marchés en limitant chaque perte : cryptos, devises, "
        "matières premières, indices, actions et obligations, au même titre.\n"
        + (f"- {every_value(ctx)} valeurs suivies, toutes avec les mêmes informations : cours, tendance, signal de la règle, "
           "somme minimale (page « Toutes les valeurs »).\n" if every_value(ctx) else "")
        + "- Vos sections : un portefeuille en argent fictif, une poche égale par section ouverte, la même règle partout "
        "(page « Sections »).\n"
        f"- Le capital du bot, seul chemin vers l'argent réel : {universe_size(ctx)} cryptos cotées en USDT sur Binance "
        f"Spot ({mode_said(st.get('mode'), 'fr')}). Sa règle :\n"
        f"- Achat quand une crypto casse son plus haut des {r['breakout_n']} derniers jours et "
        "que sa tendance de fond (90 jours) est positive, seulement si le bitcoin est au-dessus "
        f"de sa moyenne {r['regime_sma']} jours (marché haussier).\n"
        "- Chaque achat risque 1 % du capital ; le bot peut monter à 2 % par paliers si son "
        "analyse le justifie, et redescend à 1 % à la première alerte ; "
        f"{int(st.get('max_positions') or 8)} positions au plus.\n"
        "- Vente quand le cours clôture sous un stop qui monte avec le prix ; stop "
        "catastrophe posé chez Binance contre les krachs ; arrêt d'urgence à −40 %.\n"
        "- Historique sur les prix réels de Binance (frais compris), du 01/01/2023 au "
        "22/11/2026 : environ +32 % par an, pire baisse −34 %. BTC conservé sans rien faire "
        "sur la même période : +269 % au total (environ +40 % par an), pire baisse −53 %. "
        "35 à 50 % de trades gagnants : les gains, plus grands que les pertes, font le "
        "résultat. Résultats passés, aucune garantie pour l'avenir.")


BOT_STATES = {"running": "en marche", "stopped": "arrêté", "starting": "en démarrage",
              "stopping": "en cours d'arrêt", "restarting": "en relance automatique"}


def _bot_state(st: Dict[str, Any]) -> str:
    return BOT_STATES.get(st.get("state"), st.get("state") or "inconnu")


def a_status(ctx: Dict[str, Any]) -> str:
    st = ctx.get("status") or {}
    state = _bot_state(st)
    lines = [f"Le bot est **{state}** ({mode_said(st.get('mode'), 'fr')})."]
    if st.get("equity") is not None:
        ch = ""
        if st.get("start_equity"):
            ch = f", {_pc((st['equity'] / st['start_equity'] - 1) * 100)} depuis le départ"
        lines.append(f"- Capital : {nombre(st['equity'])} USDT{ch}.")
    lines.append(f"- Positions : {st.get('positions', 0)} / {st.get('max_positions', 8)}.")
    if st.get("drawdown_pct") is not None:
        lines.append("- Baisse depuis le plus haut : " + (
            f"{_pc(st['drawdown_pct'])}." if st["drawdown_pct"] < 0
            else "aucune, le capital est à son plus haut."))
    if st.get("regime_bull") is not None:
        lines.append("- Marché des cryptos : " + ("haussier, achats autorisés." if st["regime_bull"]
                                                  else "baissier, aucun achat."))
    lines += [w for w in [wallet_line(ctx, "fr")] if w]
    why = ((ctx.get("reasoning") or {}).get("current") or {}).get("lines") or []
    if why:
        lines.append("Son dernier raisonnement : " + " ".join(why[:2]))
    return "\n".join(lines)


def a_crypto_market(ctx: Dict[str, Any]) -> str:
    """Rachelle : le marché crypto du moment (bitcoin, capitalisation,
    dominance, Peur & Avidité…)."""
    news = ctx.get("news") or {}
    m = news.get("markets") or {}
    c, f = m.get("crypto"), m.get("fear_greed")
    lines = ["**Marché crypto en ce moment** :"]
    btc = (news.get("crypto_prices") or {}).get("btc") or {}
    if btc.get("price"):
        lines.append(f"- Bitcoin : {nombre(btc['price'], 0)} $ ({_pc(btc.get('change_pct'))} sur 24 h).")
    if c:
        lines.append(f"- Capitalisation totale : {nombre(c['market_cap_usd'] / 1e9, 0)} milliards $ "
                     f"({_pc(c.get('market_cap_change_24h_pct'))} sur 24 h) ; dominance du "
                     f"bitcoin {nombre(c.get('btc_dominance_pct'), 1)} %.")
    if f:
        lines.append(f"- Peur & Avidité : {f['value']}/100, « {f['label']} » (0 = peur extrême, "
                     f"100 = euphorie).")
    st = ctx.get("status") or {}
    if st.get("regime_bull") is not None:
        sma = _rules(ctx)["regime_sma"]
        lines.append("- Pour le bot : " + (f"BTC au-dessus de sa moyenne {sma} jours, achats "
                                           "autorisés." if st["regime_bull"] else
                                           f"BTC sous sa moyenne {sma} jours, aucun achat."))
    heads = headlines(ctx, "crypto")
    if heads:
        lines += ["À la une :"] + heads
    if len(lines) == 1:
        lines.append("- Données en cours de chargement : réessayez dans une minute.")
    return "\n".join(lines)


def a_finance(ctx: Dict[str, Any]) -> str:
    news = ctx.get("news") or {}
    quotes = {q["id"]: q for q in (news.get("markets") or {}).get("quotes") or []}
    lines = ["**Marchés financiers (variation du jour)** :"]
    for qid in ("sp500", "nasdaq", "cac40", "gold", "oil", "eurusd", "us10y"):
        q = quotes.get(qid)
        if q:
            unit = " %" if q.get("unit") == "%" else ""
            lines.append(f"- {q['name']} : {nombre(q['price'], 2 if q['price'] < 1000 else 0)}{unit} "
                         f"({_pc(q.get('change_pct'), 2)}).")
    heads = headlines(ctx, "finance")
    if heads:
        lines += ["À la une :"] + heads
    if len(lines) == 1:
        lines.append("- Cours en cours de chargement : réessayez dans une minute.")
    lines.append("Le bot suit les devises, matières premières, indices, actions et obligations au même titre que les "
                 "cryptos : demandez-moi « prix de Toyota », « les devises » ou « signaux du jour », ou ouvrez la page "
                 "« Toutes les valeurs ». Avec son capital, le bot n'achète que des cryptos ; vos sections achètent le "
                 "reste en argent fictif.")
    return "\n".join(lines)


def a_news(ctx: Dict[str, Any]) -> str:
    return news_text(ctx, "fr")


def a_pourquoi(ctx: Dict[str, Any]) -> str:
    return why_text(ctx, "fr")


def a_serveur(ctx: Dict[str, Any]) -> str:
    return server_text(ctx, "fr")


def a_phone(ctx: Dict[str, Any]) -> str:
    if on_server(ctx):
        return phone_text(ctx, "fr")
    st = ctx.get("status") or {}
    urls = st.get("lan_urls") or []
    now = (f"Accès Wi-Fi déjà actif : ouvrez {urls[0]} sur le téléphone." if urls else
           "L'accès Wi-Fi n'est pas encore actif sur ce panneau.")
    return (
        "**Se connecter depuis un téléphone** (même Wi-Fi que le PC) :\n"
        "- 1. Sur le PC, créez votre accès : python trendguard_bot.py set-panel-password "
        "(saisie masquée) et répondez « o » à « accès depuis un téléphone ».\n"
        "- 2. Le panneau s'ouvre au Wi-Fi au prochain démarrage de l'ordinateur ; tout de "
        "suite : tâche VS Code « Panneau — accès téléphone (port 8766) ».\n"
        "- 3. Windows demande d'autoriser Python : cochez « Réseaux privés » seulement.\n"
        "- 4. Sur le téléphone, ouvrez l'adresse affichée dans Réglages ▸ Sur votre "
        "téléphone (http://adresse-du-PC:port) et entrez le mot de passe.\n"
        f"{now}\n"
        "Hors de chez vous (4G) : n'ouvrez jamais de port sur votre box ; installez un VPN "
        "gratuit comme Tailscale sur le PC et le téléphone, ou mettez le bot sur un serveur (demandez-moi "
        "« héberger le bot »). Évitez les Wi-Fi publics.")


def a_phone_setup(ctx: Dict[str, Any]) -> str:
    return (
        "**Configurer le téléphone** (le panneau devient une application) :\n"
        "- Android (Chrome) : ouvrez le panneau, menu ⋮ puis « Ajouter à l'écran d'accueil » "
        "ou « Installer l'application ».\n"
        "- iPhone (Safari) : bouton Partager puis « Sur l'écran d'accueil ».\n"
        "- L'icône TrendGuard s'ouvre alors en plein écran, avec la barre d'onglets en bas.\n"
        "- Alertes sur le téléphone : WhatsApp ou e-mail avec python trendguard_bot.py alerts configurer "
        f"(sur {machine(ctx, 'fr')}), puis python trendguard_bot.py alerts tester.\n"
        "Il n'y a pas de fichier APK à télécharger, et il n'en faut pas : l'application s'installe depuis le "
        "panneau lui-même.")


def a_interface(ctx: Dict[str, Any]) -> str:
    """Le mode d'emploi du panneau : les boutons du haut, puis chaque groupe du menu."""
    return (
        "**Utiliser le panneau** :\n"
        "- AUTO (en haut à droite) démarre l'automatisation ; ARRÊTER l'arrête proprement, "
        "sans relance. En Live, une confirmation est demandée.\n"
        "- « Démo » et « Live », à côté, ouvrent la page « Comptes » : ils montrent, ils ne changent rien. "
        "« Trading manuel » ouvre la page où vous passez vos propres ordres, « Trading auto » celle de l'équipe d'agents ; "
        "les deux en argent fictif.\n"
        "- Le menu range les pages en six groupes ; sous le titre de chaque page "
        "s'écrit ce qu'elle contient.\n"
        "- Mon bot : tableau de bord (les six sections, vos deux portefeuilles, « Ce que pense le bot », bandeau "
        "d'actualités qui s'arrête sous la souris), comptes (Démo, Live, capital du bot), vos sections, toutes les valeurs "
        "(recherche, tri, signaux du jour), positions et ventes, graphiques (un clic ouvre le détail : bougies, achats, "
        "ventes, stops, zoom), journal.\n"
        "- Trading : trading manuel (graphiques, ordres, alertes, filtre des marchés, bilan et exercice sur le passé, pour "
        "toutes les valeurs) ; trading auto (l'équipe d'agents, ses réunions, la technique de chaque section).\n"
        "- Les six sections : cryptos, devises, matières premières, indices, actions, obligations, chacune avec les mêmes "
        f"informations ; la page Cryptos montre aussi pourquoi le bot retient ou non ses {universe_size(ctx)} cryptos.\n"
        "- Veille et analyses : actualités (marchés crypto et financiers, articles "
        "filtrables), veille, analyste des matières premières, vidéos.\n"
        "- Bourses et courtiers : pays du monde, bourses du monde, BRVM, courtiers (comptes de "
        "démonstration seulement).\n"
        "- Réglages et outils : réglages (démarrage avec l'ordinateur, alertes, thème, "
        "langue, téléphone), paiement, atelier.\n"
        "- Rachelle (en bas à droite) répond à vos questions ; elle ne peut rien modifier.")


def a_account(ctx: Dict[str, Any]) -> str:
    st = ctx.get("status") or {}
    active = ("Un mot de passe est déjà défini pour ce panneau." if st.get("password") else
              "Aucun mot de passe n'est défini : le panneau n'est ouvert que sur ce PC.")
    head = ("**Votre accès au panneau** : il n'y a pas d'inscription publique, car le panneau "
            "commande un bot qui gère de l'argent. L'accès est réservé au propriétaire :\n")
    if on_server(ctx):
        return head + said("access", "fr") + "Ne tapez jamais ce mot de passe dans cette fenêtre."
    return head + (
        "- Sur le PC lui-même, pas de mot de passe : seul ce PC y accède.\n"
        "- Pour un téléphone, créez ou changez le mot de passe sur le PC : python "
        "trendguard_bot.py set-panel-password (10 caractères minimum, saisie masquée ; "
        "tâche VS Code « Panneau — définir le mot de passe »).\n"
        "- Chaque appareil reste connecté 30 jours ; « Se déconnecter » dans Réglages.\n"
        "- Pour déconnecter tous les appareils : changez le mot de passe puis redémarrez "
        "l'ordinateur.\n"
        f"{active}\n"
        "Ne tapez jamais ce mot de passe dans cette fenêtre.")


def a_keys(ctx: Dict[str, Any]) -> str:
    ip = said("ip", "fr") if on_server(ctx) else "l'adresse IP de votre connexion si possible"
    return (
        "**Clés Binance, en sécurité** :\n"
        "- Créez la clé sur Binance avec la lecture et le trading Spot, JAMAIS le droit de "
        f"retrait, et limitez-la à {ip}.\n"
        f"- Enregistrez-la sur {machine(ctx, 'fr')} avec python trendguard_bot.py set-keys : saisie masquée, "
        "vérifiée auprès de Binance, stockée dans le fichier .env privé.\n"
        "- Ne la collez jamais dans une conversation, un e-mail ou ce panneau. Si c'est "
        "arrivé : supprimez-la sur Binance et créez-en une nouvelle.\n"
        "- Activez la double authentification (2FA) sur votre compte Binance.")


GLOSSARY = {
    "stop": ("**Stop** : niveau de prix où le bot vend pour limiter la perte. Le stop de "
             "clôture monte avec le prix ({trail} × la volatilité sous le plus haut ; {bear}) "
             "et n'est vérifié qu'à la clôture quotidienne, pour ignorer les mèches. "
             "Le stop catastrophe, posé chez Binance un peu plus bas, protège d'un krach entre "
             "deux clôtures."),
    "breakout": ("**Cassure** : la clôture dépasse le plus haut des {breakout_n} derniers jours. "
                 "C'est le signal d'entrée du bot, à condition que la tendance sur 90 jours soit "
                 "positive et le marché haussier."),
    "regime": ("**Régime du marché** : le bot compare le bitcoin à sa moyenne des {regime_sma} "
               "derniers jours. Au-dessus, marché haussier : achats autorisés. En dessous : aucun "
               "achat et stops resserrés pour protéger les gains."),
    "risk": ("**Risque de 1 %** : la taille de chaque achat est calculée pour qu'en touchant son "
             "stop, la perte soit d'environ 1 % du capital. Une crypto agitée reçoit donc une "
             "position plus petite qu'une crypto calme. Le bot peut porter ce risque à 2 % au "
             "plus, un palier de 0,25 % à la fois, seulement si son analyse le justifie, et "
             "revient à 1 % à la première alerte (baisse de 10 %, marché baissier)."),
    "r": ("**R** : multiple du risque pris. +3 R = un gain égal à trois fois la perte prévue au "
          "départ ; −1 R = la perte prévue."),
    "drawdown": ("**Baisse depuis le plus haut (drawdown)** : écart entre le capital actuel et "
                 "son record. Au-delà de −40 %, l'arrêt d'urgence bloque les achats ; il se lève "
                 "seul après 60 jours si le marché est redevenu haussier (une fois par an), avec "
                 "un risque divisé par deux pendant 90 jours."),
    "paper": ("**Démo (mode paper)** : le bot suit les vrais prix de Binance, mais avec de l'argent "
              "fictif. En Live, c'est votre argent : il faut une clé Binance sans droit de retrait, un capital "
              "fixé, un essai Démo réussi, deux verrous écrits de votre main, puis une phrase recopiée."),
    "spread": ("**Écart achat/vente et carnet d'ordres** : si l'écart dépasse 0,5 % ou si trop "
               "peu d'offres existent près du prix, le bot diffère l'achat et réessaie toutes "
               "les 5 minutes pendant 6 heures, pour ne pas acheter à un mauvais prix."),
    "fees": ("**Frais** : 0,1 % par achat et par vente sur Binance Spot (moins avec BNB). Les "
             "résultats historiques affichés les incluent, avec 0,1 % de glissement de prix."),
    "trend": ("**Suivi de tendance** : acheter ce qui monte déjà et le garder tant que la hausse "
              "dure. Beaucoup de petites pertes, quelques grands gains qui font le résultat."),
    "fng": ("**Indice Peur & Avidité** : baromètre de l'humeur du marché crypto, de 0 (peur "
            "extrême) à 100 (euphorie). Le bot ne s'en sert pas pour décider ; il est affiché "
            "à titre d'information."),
    "dominance": ("**Dominance du bitcoin** : part du bitcoin dans la valeur totale des "
                  "cryptos. Quand elle monte, les autres cryptos font souvent moins bien."),
    "rsi": ("**RSI (indice de force relative)** : oscillateur de 0 à 100 qui compare l'ampleur des hausses et "
            "des baisses récentes, le plus souvent sur 14 périodes. Au-dessus de 70, on parle de « surachat » ; "
            "sous 30, de « survente » ; une tendance forte peut pourtant y rester longtemps. Le bot ne s'en sert "
            "pas : il achète la cassure du plus haut des {breakout_n} jours, en marché haussier, et vend sur un "
            "stop suiveur."),
    "macd": ("**MACD** : écart entre deux moyennes mobiles exponentielles (souvent 12 et 26 périodes), comparé à "
             "sa propre moyenne (9 périodes) ; leurs croisements signalent un changement d'élan, souvent en "
             "retard. Le bot ne l'utilise pas : sa règle repose sur la cassure, le régime du bitcoin et un stop "
             "suiveur."),
    "sma": ("**Moyenne mobile** : moyenne des clôtures des N derniers jours, qui lisse les variations (la "
            "moyenne exponentielle donne plus de poids aux jours récents). Le bot en suit une seule : celle des "
            "{regime_sma} jours du bitcoin. Au-dessus, marché haussier : achats permis ; en dessous, aucun "
            "achat."),
    "bollinger": ("**Bandes de Bollinger** : une moyenne mobile (souvent 20 jours) entourée de deux bandes à "
                  "deux écarts types ; elles s'écartent quand la volatilité monte. Le bot ne s'en sert pas : une "
                  "combinaison avec une stratégie de Bollinger, étudiée (research.combinaisons), faisait mieux "
                  "depuis 2023 mais moins bien sur 2018-2022 ; elle n'a pas été retenue."),
    "atr": ("**Volatilité (ATR)** : amplitude moyenne d'une journée (plus haut moins plus bas, écart d'ouverture "
            "compris), sur plusieurs jours. Le bot s'en sert pour ses stops : stop initial à 3 × la volatilité, "
            "stop suiveur à {trail} × la volatilité sous le plus haut ({bear}). Une crypto agitée reçoit donc une "
            "position plus petite, pour le même risque de 1 %."),
    "volume": ("**Volume** : quantité échangée sur une période (en USDT sur Binance). Un mouvement porté par un "
               "gros volume est plus significatif. Le bot vérifie l'écart achat/vente et le carnet d'ordres avant "
               "d'acheter ; une hausse de plus de 60 % avec un volume d'au moins trois fois sa médiane de 30 jours "
               "est tenue pour un vrai mouvement, pas pour une erreur de cotation."),
    "support": ("**Support et résistance** : niveaux où le prix a souvent rebondi (support) ou buté "
                "(résistance). Le bot n'en trace pas : il achète quand la clôture dépasse le plus haut des "
                "{breakout_n} derniers jours, c'est-à-dire le franchissement d'une résistance."),
    "chandelier": ("**Chandelier (bougie)** : chaque bougie d'un graphique montre l'ouverture, le plus haut, le "
                   "plus bas et la clôture d'une période. Le bot décide sur les bougies journalières (clôture de "
                   "00:00 UTC) ; les graphiques du panneau montrent aussi les bougies horaires."),
    "capitalisation": ("**Capitalisation** : cours multiplié par le nombre de jetons en circulation ; elle "
                       "mesure la taille d'une crypto. La capitalisation du marché crypto est affichée dans "
                       "« Marchés et actualités ». Le bot ne s'en sert pas pour choisir."),
    "stablecoin": ("**Stablecoin** : jeton dont le cours suit une monnaie (USDT et USDC suivent le dollar). Le "
                   "capital du bot est compté en USDT. Le risque : qu'un stablecoin perde sa parité ; la veille "
                   "du bot surveille ce genre d'annonce."),
    "halving": ("**Halving du bitcoin** : environ tous les quatre ans, la récompense des mineurs est divisée par "
                "deux ; le dernier a eu lieu en avril 2024. Le bot ne s'en sert pas : sa règle ne suit que les "
                "prix."),
    "dca": ("**DCA (achats réguliers)** : investir la même somme à intervalles fixes, quel que soit le prix. Ce "
            "n'est pas la méthode du bot : il n'achète que sur une cassure, en marché haussier, en risquant 1 % "
            "du capital par achat."),
    "levier": ("**Levier** : emprunter pour acheter plus que son capital ; gains et pertes sont multipliés "
               "d'autant. Le bot trade au comptant, sans levier : son étude du levier (docs/LEVIER.md) n'en "
               "permet aucun ; à 1,25 ×, la pire baisse depuis 2023 passerait de −33,6 % à −40,3 % (arrêt "
               "d'urgence touché)."),
    "short": ("**Vente à découvert (short)** : parier sur la baisse en vendant un actif emprunté. Le bot ne le "
              "fait pas : sur Binance Spot il achète seulement, et reste en USDT en marché baissier."),
    "liquidite": ("**Liquidité** : facilité à acheter ou vendre sans faire bouger le prix. Avant chaque achat, "
                  "le bot vérifie l'écart achat/vente (0,5 % au plus) et les offres proches du prix ; sinon il "
                  "diffère l'achat."),
    "slippage": ("**Glissement (slippage)** : écart entre le prix voulu et le prix obtenu. Les résultats "
                 "historiques du bot comptent 0,1 % de glissement par ordre en plus des frais : un aller-retour "
                 "coûte environ 0,4 % du prix."),
    "ordre": ("**Ordres** : un ordre au marché s'exécute tout de suite au meilleur prix disponible ; un ordre à "
              "cours limité attend un prix donné ; un ordre stop se déclenche à un seuil. Le bot décide une fois "
              "par jour, après la clôture de 00:00 UTC, et pose son stop catastrophe chez Binance. En Démo, "
              "aucun ordre réel n'est envoyé."),
    "sharpe": ("**Ratio de Sharpe** : rendement au-delà du taux sans risque, divisé par la volatilité des "
               "rendements ; plus il est haut, plus le gain est régulier. Le bot juge plutôt ses études au ratio "
               "de Calmar (rendement annuel divisé par la pire baisse) : 1,62 sur 2018-2022 et 0,95 depuis 2023 "
               "pour la règle actuelle (docs/LEVIER.md)."),
    "backtest": ("**Backtest** : rejouer une règle sur l'historique des prix. Celui du bot (prix de Binance, "
                 "frais et glissement compris) : du 01/01/2023 au 22/11/2026, environ +32 % par an, pire baisse "
                 "−34 % ; BTC conservé sans rien faire sur la même période : +269 % au total, pire baisse −53 %. "
                 "Les réglages ont été choisis sur 2018-2022 et gelés le 23/05/2026. Résultats passés, aucune "
                 "garantie."),
}


def _rules(ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Réglages en vigueur (l'évolution encadrée peut les avoir changés),
    prêts à être cités."""
    r = rule_settings(ctx)

    def num(v: Any) -> str:
        return fr(float(v), "g")
    bear = (f"{num(r['bear_trail_atr'])} × en marché baissier" if float(r["bear_trail_atr"]) > 0
            else "le même en marché baissier")
    return {"breakout_n": int(r["breakout_n"]), "regime_sma": int(r["regime_sma"]),
            "trail": num(r["trail_atr"]), "bear": bear}


def _gloss(key: str) -> Callable[[Dict[str, Any]], str]:
    return lambda ctx: GLOSSARY[key].format(**_rules(ctx))


# Autour des faits du jour (rachelle_sujets.advised) : jamais un conseil, ni une prévision.
ADVICE = {"open": "Je ne peux pas décider à votre place : personne ne connaît le prix de demain.",
          "facts": "Voici les faits du jour, et ce que dit la règle du bot.",
          "sell": "Pour vendre, cette règle n'attend aucune prévision : elle vend quand la clôture passe sous son stop, qui monte "
                  "avec le prix et ne redescend jamais.",
          "trial": "Ce que le bot peut faire de son capital, sur ses cryptos, d'ici la prochaine clôture :",
          "close": "N'investissez que ce que vous pouvez perdre."}


def a_advice(ctx: Dict[str, Any]) -> str:
    return f"{ADVICE['open']} {ADVICE['close']}"


def a_anticipation(ctx: Dict[str, Any]) -> str:
    """Rachelle : ventes et achats probables à la prochaine clôture, avec les
    cours du moment."""
    f = ctx.get("anticipation") or {}
    if not f.get("ready"):
        nxt = (ctx.get("status") or {}).get("next_decision_s")
        when = (f"La prochaine décision a lieu dans {hm(nxt / 3600)}, juste après la clôture quotidienne de "
                "00:00 UTC. " if isinstance(nxt, (int, float)) and nxt >= 0 else "")
        return (when + "L'anticipation sera disponible après la première décision du bot (clôture "
                "quotidienne de 00:00 UTC) : je pourrai alors vous dire ce qu'il fera probablement.")
    lines = [f"**Prochaine décision dans {hm(f.get('hours_left'))}** (clôture de 00:00 UTC). "
             "Avec les cours du moment :"]
    sells = [s for s in f.get("sells") or [] if s["prob"] >= 0.05][:4]
    for s in sells:
        lines.append(f"- 📉 {s['asset'].upper()} : vendue si la clôture passe sous {_px(s['stop'])} "
                     f"({_pc(s['dist_pct'])} du cours), probabilité {round(s['prob'] * 100)} %.")
    if f.get("sells") and not sells:
        lines.append("- 📉 Aucune vente probable : toutes les positions sont loin de leur stop.")
    buys = [b for b in f.get("buys") or [] if b["prob"] >= 0.05][:4]
    for b in buys:
        why = f", mais {', '.join(b['blocked'])}" if b["blocked"] else ""
        lines.append(f"- 📈 {b['asset'].upper()} : achat si la clôture dépasse {_px(b['trigger'])} "
                     f"({_pc(b['dist_pct'])} du cours), probabilité {round(b['prob'] * 100)} %{why}.")
    if not buys:
        lines.append("- 📈 Aucun achat probable d'ici la clôture.")
    r = f.get("risk") or {}
    if r:
        lines.append(f"- Risque engagé : {nombre(r.get('open_risk_pct'), 1)} % du capital sur "
                     f"{nombre(r.get('budget_pct'), 0)} % permis, {r.get('slots', 0)} place(s) libre(s).")
    tips = f.get("advice") or []
    if tips:
        lines += ["Conseils :"] + [f"- {t}" for t in tips[:4]]
    lines.append("Ce sont des probabilités indicatives, pas des certitudes : le bot décide seul "
                 "à la clôture, avec ses règles habituelles.")
    return "\n".join(lines)


def a_risk(ctx: Dict[str, Any]) -> str:
    text = GLOSSARY["risk"]
    pal = ((ctx.get("status") or {}).get("evolution") or {}).get("risk")
    if pal:
        text += (f"\nPalier actuel : {nombre(pal['pct'], 2)} % par achat ({nombre(pal['max_pct'], 2)} % au "
                 f"plus)." + (f" Dernière analyse : {pal['last_text']}" if pal.get("last_text") else ""))
    f = ctx.get("anticipation") or {}
    r = f.get("risk") or {}
    if f.get("ready") and r:
        text += (f"\nEn ce moment : {r.get('positions', 0)} position(s), risque engagé "
                 f"{nombre(r.get('open_risk_pct'), 1)} % sur {nombre(r.get('budget_pct'), 0)} % permis, "
                 f"{r.get('slots', 0)} place(s) libre(s) pour de nouveaux achats.")
        if r.get("positions") and r.get("all_stops_pct") is not None:
            text += (f" Pire cas ce soir si tous les stops étaient touchés : "
                     f"−{nombre(r['all_stops_pct'], 1)} % du capital.")
    return text


def a_security(ctx: Dict[str, Any]) -> str:
    sec = ctx.get("security") or {}
    checks = sec.get("checks") or []
    # Conformes sur vérifiés, comme le panneau et le rapport : une simple
    # information n'est ni un succès ni un échec.
    ok = sum(1 for c in checks if c.get("ok") is True)
    warn = sum(1 for c in checks if c.get("ok") is False)
    info = len(checks) - ok - warn
    lines = ["**Votre sécurité**" + (f" : {ok} protections au vert sur {ok + warn} vérifiées"
                                     + (f", {info} pour information" if info else "") + "."
                                     if checks else ".")]
    icon = {True: "✅", False: "⚠️", None: "ℹ️"}
    for c in checks:
        lines.append(f"- {icon.get(c.get('ok'), 'ℹ️')} {c['label']} : {c['detail']}.")
    lines += ["Mes conseils :",
              "- Ne tapez jamais de clé, de mot de passe ni de code dans un message, même ici.",
              "- Clé Binance sans droit de retrait, limitée à votre adresse IP ; double "
              "authentification (2FA) sur le compte.",
              said("ports", "fr") if on_server(ctx) else
              "- Hors de chez vous, passez par un VPN (Tailscale), jamais par un port ouvert sur "
              "la box.",
              "- Méfiez-vous des messages qui promettent des gains ou demandent vos codes : "
              "Binance ne vous les demandera jamais."]
    return "\n".join(lines)


def a_alerts(ctx: Dict[str, Any]) -> str:
    return (f"**Alertes** : Telegram, e-mail et WhatsApp. Sur {machine(ctx, 'fr')} : python trendguard_bot.py alerts "
            "configurer (saisie masquée), puis python trendguard_bot.py alerts tester, ou le bouton « Tester » "
            "dans Réglages. Par défaut, seules les alertes critiques partent par e-mail et "
            "WhatsApp (ALERT_LEVEL=all pour tout recevoir).")


def a_autonomy(ctx: Dict[str, Any]) -> str:
    if on_server(ctx):
        return said("autonomy", "fr")
    au = (ctx.get("status") or {}).get("autonomy") or {}
    auto = (f"Le démarrage avec l'ordinateur est {'activé' if au['autostart'] else 'désactivé'} "
            "(Réglages ▸ Autonomie). " if "autostart" in au else "")
    return ("**Autonomie** : AUTO lance un superviseur qui relance le bot s'il plante ou se "
            "bloque. " + auto + "Le PC ne se met pas en veille tout seul pendant que le bot tourne. ARRÊTER est "
            "respecté : aucune relance, même au redémarrage, jusqu'au prochain AUTO.")


def a_report(ctx: Dict[str, Any]) -> str:
    r = ctx.get("report") or {}
    if not r.get("ready"):
        return ("**Rapport quotidien** : chaque jour à 00:30 UTC, le bot fait une analyse "
                "profonde (sécurité, santé, stratégie, compétences, code) et vous l'envoie par "
                "e-mail et WhatsApp. Le premier n'est pas encore prêt : Réglages ▸ Rapport "
                "quotidien ▸ Générer maintenant.")
    ok, n = report_render.judged(r.get("score"))
    lines = [f"**Rapport quotidien du {jour(r.get('day'))}** : {r.get('verdict', '').lower()} "
             f"({ok} contrôles conformes sur {n} vérifiés)."]
    if r.get("actions"):
        lines.append("- Fait seul : " + " ; ".join(r["actions"][:3]) + ".")
    for k, reco in enumerate((r.get("recommendations") or [])[:3], 1):
        lines.append(f"- À faire {k} : {reco}")
    lines.append("- Rapport complet : Réglages ▸ Rapport quotidien ▸ Rapport complet.")
    return "\n".join(lines)


def a_sauvegardes(ctx: Dict[str, Any]) -> str:
    """Les sauvegardes, et quoi faire le jour où la base s'abîme : cette
    réponse ne lit rien, elle doit marcher ce jour-là."""
    return (f"**Sauvegardes** : chaque nuit, le bot copie sa base (positions, trades, réglages) dans son dossier "
            f"« sauvegardes », relit la copie et garde les {KEEP} dernières. Une copie abîmée ne remplace jamais une "
            "bonne ; le rapport du jour dit si tout s'est bien passé.\n"
            "**Si la base s'abîme**, le panneau le dit en haut de chaque page. Dans le dossier du bot :\n"
            "- 1. Arrêtez le bot : python trendguard_bot.py stop\n"
            "- 2. Remettez la dernière sauvegarde : python trendguard_bot.py restaurer-base (l'ancienne base est "
            "gardée à côté)\n"
            "- 3. Relancez-le avec le bouton AUTO.\n"
            "Ne copiez pas une sauvegarde à la main : après une coupure de courant, les restes de l'ancienne base "
            "l'abîmeraient à son tour.")


def _px(v: Any) -> str:
    """Un prix avec ses chiffres utiles (PEPE : 0,000004600, pas 0,00000)."""
    a = as_number(v)
    return "–" if a is None else prix(a)


def a_sell(ctx: Dict[str, Any]) -> str:
    lines = ["**Le bot vend aussi, automatiquement** : chaque achat est revendu quand la "
             "clôture du jour passe sous son stop suiveur. Ce stop monte avec le prix et ne "
             "redescend jamais : le gain est verrouillé au fur et à mesure, et la vente a lieu "
             "quand la tendance s'essouffle. Un stop catastrophe posé chez Binance protège "
             "d'un krach entre deux clôtures."]
    for p in ((ctx.get("positions") or {}).get("positions") or [])[:8]:
        if not p.get("entry") or not p.get("stop"):
            continue
        locked = p["stop"] / p["entry"] - 1
        lines.append(f"- {p['asset'].upper()} : vente si clôture sous {_px(p['stop'])} ; "
                     f"{'gain' if locked >= 0 else 'perte'} verrouillé(e) à {_pc(locked * 100)}.")
    lines.append("Vendre plus tôt, à un gain fixe, a fait moins bien dans le passé : +0,45 à "
                 "+0,54 R par trade contre +0,70 R en laissant courir le gain "
                 "(docs/SELECTION.md). Les ventes apparaissent en ▼ rouge sur les graphiques.")
    return "\n".join(lines)


def a_selection(ctx: Dict[str, Any]) -> str:
    sel = (ctx.get("status") or {}).get("selection") or {}
    n, total = len(sel.get("active") or []), universe_size(ctx)
    mode = "sélection auto" if sel.get("mode") == "auto" else "sélection manuelle"
    now = f"Actuellement : {mode}, {n} crypto(s) achetable(s) sur {total}.\n" if sel else ""
    return ("**Choisir les cryptos du bot** (page Cryptos) :\n"
            f"- Sélection auto : les {total} cryptos suivies sont toutes cochées ; le bot n'en "
            "achète une que sur son signal, en marché haussier. C'est le réglage par défaut, "
            "recommandé.\n"
            "- Sélection manuelle : au départ, les 10 cryptos les plus rentables sur 2 ans "
            "(bénéfice des achats et des ventes) sont cochées ; cochez ou décochez les autres "
            "(tant qu'aucune n'est cochée, le bot n'achète rien).\n"
            "- Une crypto détenue qui sort de la sélection reste gérée jusqu'à sa vente.\n"
            f"{now}Pourquoi toutes : sur les 21 cryptos d'origine, de 2023 au 27/09/2026, les garder "
            "toutes a rapporté +37,2 % par an (baisse max −33,6 %), contre +15,5 % avec "
            "seulement les 10 plus rentables ; BTC conservé sans rien faire : +54,5 % par an "
            "(baisse max −53 %). Résultats passés, sans garantie. La prochaine grande tendance "
            "vient souvent d'une crypto délaissée : la sélection auto, recommandée, les garde "
            "toutes.")


def a_sections(ctx: Dict[str, Any]) -> str:
    return about_sections(ctx, "fr")


def a_valeurs(ctx: Dict[str, Any]) -> str:
    return values_text(ctx, "fr") + ("" if every_value(ctx) else "\n\n" + a_finance(ctx))      # en attendant : ses cours


def a_watch(ctx: Dict[str, Any]) -> str:
    return ("**Veille** : toutes les heures, et juste avant chaque décision, le bot lit les annonces "
            "officielles de Binance (une crypto que Binance retire n'est plus achetée) et, si des IA sont "
            "configurées, leur avis sur l'actualité, à titre de conseil seulement. Le détail est dans "
            "l'onglet Veille.")


def a_hello(ctx: Dict[str, Any]) -> str:
    return ("Bonjour, ravie de vous retrouver ! Que puis-je faire pour vous ? Vous pouvez "
            "choisir une question ci-dessous ou m'écrire la vôtre.")


def a_who(ctx: Dict[str, Any]) -> str:
    return (f"Je m'appelle {NAME}, l'assistante de votre panneau TrendGuard. " + SCOPE
            + " Je ne peux rien modifier moi-même : je vous explique, vous décidez.")


def a_thanks(ctx: Dict[str, Any]) -> str:
    return "Avec grand plaisir ! Je reste à votre disposition si vous avez une autre question."


def a_bye(ctx: Dict[str, Any]) -> str:
    return "Au revoir, et merci pour votre visite ! Belle journée à vous, à bientôt."


INVEST_WORDS = ("investir", "acheter des actions", "w 8ben", "ouvrir un compte", "virement", "impot", "impots",
                "fiscal", "fiscalite", "dividende", "dividendes")

NOT_EXCHANGES = {"six"}                            # le nombre « six », pas la bourse suisse


def _exchanges_named(message: str, rows: List[Dict[str, Any]], home: str = "") -> List[Dict[str, Any]]:
    """Les bourses nommées dans la question : sigle, nom, ville ou pays (pas
    le pays de l'utilisateur, `home`, cité pour dire d'où il investit)."""
    text = f" {norm(message)} "
    skip = NOT_EXCHANGES | {norm(home)}
    found = []
    for r in rows:
        words = {norm(r["id"].split("_")[0]),
                 *(norm(w) for w in re.split(r"[(),]", r["name"]) if len(w.strip()) > 2),
                 *(norm(w) for w in re.split(r"[,:]| et ", r["city"] + "," + r.get("zone", "")) if len(w.strip()) > 3)}
        if any(w and w not in skip and f" {w} " in text for w in words):
            found.append(r)
    return found


def _exchange_card(r: Dict[str, Any]) -> str:
    st = r.get("status") or {}
    state = "en séance" if st.get("open") else "fermée" if st.get("open") is False else "heures non lues"
    idx = [i for i in r.get("indices") or [] if i.get("close") is not None]
    lines = [f"**{r['name']}** ({r.get('zone', '')} ; {r['city']} ; {r['currency']}) :",
             f"- Séance : {r.get('hours') or 'heures non lues'} (heure locale, {r.get('days_text', '')}) ; "
             f"{state}" + (f", {st['next']}" if st.get("next") else "") + ".",
             "- Indices : " + (", ".join(f"{i['name']} {nombre(i['close'], 2)}"
                                         + (f" ({_pc(i['change'], 2)})" if i.get("change") is not None else "")
                                         for i in idx) if idx else "pas encore lus") + ".",
             f"- Régulateur : {r['regulator']}.", f"- Depuis votre pays : {r['access']}.",
             f"- Le bot lit : {r.get('reads', 'rien')}."]
    s = r.get("study")
    if s:
        lines.append(f"- La règle du bot sur son indice principal {'tient' if s.get('holds') else 'ne tient pas'} "
                     "face à l'achat-conservation (2018-2022 puis depuis 2023).")
    return "\n".join(lines)


def a_bourses(ctx: Dict[str, Any]) -> str:
    b = ctx.get("bourses") or {}
    rows = b.get("rows") or []
    if not rows:
        return "Les bourses du monde sont décrites dans la page « Bourses du monde » du panneau."
    message, prof = ctx.get("message", ""), b.get("profile") or {}
    named = _exchanges_named(message, rows, prof.get("name", ""))
    if any(f" {w} " in f" {norm(message)} " for w in INVEST_WORDS):
        lines = [f"**Investir depuis votre pays ({prof.get('name', '?')})** (à vérifier avant d'agir) :"]
        lines += [f"- {g['topic']} : {g['text']}" for g in b.get("guide") or []]
        lines += [f"- {r['name']} : {r['access']}." for r in named[:2]]
        return "\n".join(lines)
    if named:
        return "\n\n".join(_exchange_card(r) for r in named[:2])
    opened = [r["name"].split(" (")[0] for r in rows if (r.get("status") or {}).get("open")]
    lines = [f"**Bourses du monde** : {len(rows)} places suivies, {len(opened)} en séance en ce moment"
             + (f" ({', '.join(opened[:5])})" if opened else "") + "."]
    for region in b.get("regions") or []:
        names = [r["name"].split(" (")[0] for r in rows if r["region"] == region]
        lines.append(f"- {region} : {', '.join(names)}.")
    lines.append("Pour investir depuis votre pays : un intermédiaire agréé pour la bourse de votre pays ; "
                 "ailleurs, un courtier international régulé qui accepte les résidents de votre pays (à vérifier).")
    lines.append("Le bot lit ces bourses pour son savoir ; il n'y passe aucun ordre.")
    return "\n".join(lines)


def a_courtiers(ctx: Dict[str, Any]) -> str:
    c = ctx.get("courtiers") or {}
    acc = c.get("accounts") or {}
    lines = ["**Courtiers et comptes de démonstration** (jamais de compte réel, aucun ordre envoyé) :"]
    for key, label in (("mt5", "MetaTrader 5 (devises, or, indices)"),
                       ("alpaca", "Alpaca (actions américaines, compte papier)")):
        s = acc.get(key) or {}
        lines.append(f"- {label} : {courtiers.STATES.get(s.get('state'), 'non branché')}"
                     + (f" ({s['message']})" if s.get("message") else "") + ".")
    tn = [t for t in acc.get("testnets") or [] if isinstance(t, dict)]
    lines.append("- Testnets crypto : " + (", ".join(f"{t.get('name')} ({courtiers.STATES.get(t.get('state'), '')})"
                                                     for t in tn) if tn else "aucun branché") + ".")
    p = c.get("prices") or {}
    if p.get("rows"):
        ok = sum(1 for x in p.get("platforms") or [] if x.get("ok") and x.get("id") != "binance")
        lines.append(f"- Cours des cryptos du bot sur {ok} autres plateformes : Binance à "
                     f"{_pc(p.get('median_gap_pct'), 2)} de leur médiane ; écarts notables : "
                     f"{', '.join(a.upper() for a in p.get('notable') or []) or 'aucun'}.")
    lines.append("Brancher un compte de démonstration : python trendguard_bot.py courtiers set-key mt5 "
                 "(ou alpaca, bybit…), saisie masquée, compte vérifié avant d'être gardé.")
    return "\n".join(lines)


def a_analyste(ctx: Dict[str, Any]) -> str:
    """Rachelle : l'analyste des matières premières, pour le marché nommé
    (rapport du prompt v1.2, §9.2) ou pour tous (alertes et surveillance)."""
    v = ctx.get("analyste") or {}
    rows = v.get("analyses") or []
    if not rows:
        return ("L'analyste des matières premières n'a pas encore travaillé : il suit la lecture quotidienne des "
                "cours (page « Analyste » du menu).")
    wanted = analyste.named(norm(ctx.get("message", "")))
    picked = [a for a in rows if a["marche"] in wanted][:2]
    if picked:
        return "\n\n".join(analyste.report(a) for a in picked) + \
            "\nInformation seulement : aucun ordre ; la règle du bot ne change pas."
    lines = [f"**Analyste des matières premières** (séance du {jour(v.get('last_close') or v.get('day'))}) :"]
    for a in sorted(rows, key=lambda x: -x["probabilite"])[:5]:
        lines.append(f"- {a['nom']} : {analyste.STATUS_FR[a['statut']]}, {a['direction']} "
                     f"({fr(a['probabilite'] * 100, '.0f')} %), {analyste.REGIME_FR[a['regime']]}.")
    b = v.get("bilan") or {}
    if b.get("reussite") is not None:
        lines.append(f"Bilan : {b['episodes_notes']} analyses notées, réussite {fr(b['reussite'] * 100, '.0f')} %.")
    lines.append("Demandez-moi un marché (« et le café ? ») pour son rapport complet. Information seulement : aucun "
                 "ordre.")
    return "\n".join(lines)


def a_paiements(ctx: Dict[str, Any]) -> str:
    """Rachelle : payer et être payé dans le pays de l'appareil (celui du
    profil sinon), famille par famille (trendguard/paiements.py)."""
    v = paiements.methods(str(ctx.get("country") or profil.DEFAULT_COUNTRY))
    lines = [f"**Payer et être payé : {v['name']}** (information, à vérifier auprès de chaque service) :"]
    for k in v["kinds"]:
        names = [m["name"] for m in v["methods"] if m["kind"] == k["code"]]
        if names:
            lines.append(f"- {k['fr']} : {', '.join(names[:6])}.")
    lines.append("Pour le bot : les USDT s'achètent sur Binance (P2P avec vos moyens locaux, ou par carte) ; ne "
                 "libérez jamais des USDT avant d'avoir vu l'argent arriver.")
    lines.append(v["safety"][0]["fr"])
    lines.append("Le détail est dans la page « Paiement » du menu.")
    return "\n".join(lines)


REASONS = {"STOP": "stop de clôture touché", "EXCHANGE_STOP": "stop catastrophe (posé chez Binance) touché",
           "DELISTED": "retrait de la cote par Binance", "STOP_LATE": "stop de clôture (rattrapage)",
           "TP": "prise de bénéfice"}


def _asset_card(f: AssetFacts) -> str:
    """La fiche d'une crypto : cours, position, raison du jour, analyse
    financière, avis du comité, actualités."""
    a, r, p, fa, view = f.asset, f.row, f.position, f.analysis, f.committee
    lines = [f"**{asset_label(a)}**"]
    if r.get("price") is not None:
        ch = f", {_pc(r['change_pct'])} sur 24 h" if r.get("change_pct") is not None else ""
        span = (f" (plus haut {_px(r['high'])}, plus bas {_px(r['low'])})"
                if r.get("high") is not None and r.get("low") is not None else "")
        lines.append(f"- Cours : {_px(r['price'])} USDT{ch}{span}.")
    else:
        lines.append("- Cours indisponible pour l'instant (Binance injoignable ou crypto hors de l'univers).")
    if r.get("volume_quote"):
        lines.append(f"- Volume échangé sur 24 h : {nombre(float(r['volume_quote']) / 1e6, 1)} millions d'USDT.")
    if p:
        gain = f", {_pc(p['pnl_pct'])}" if p.get("pnl_pct") is not None else ""
        dist = f" ({_pc(p['stop_dist_pct'])} du cours)" if p.get("stop_dist_pct") is not None else ""
        lines.append(f"- Détenue par le bot : achat à {_px(p.get('entry'))}{gain}, stop à {_px(p.get('stop'))}{dist}.")
    elif r:
        lines.append("- Le bot ne la détient pas en ce moment.")
    if r.get("vetoed"):
        lines.append(f"- Bloquée par la veille : {r.get('veto_reason') or 'annonce officielle de Binance'}.")
    if r.get("why"):
        lines.append(f"- Raison du jour : {r['why']}")
    if fa.get("reco"):
        why = f" ({' ; '.join(fa['reasons'][:2])})" if fa.get("reasons") else ""
        past = (f" ; dans le passé comparable, hausse à 30 jours {fr(fa['p_up'] * 100, '.0f')} % des fois "
                f"({fa.get('cases')} cas)" if fa.get("p_up") is not None else "")
        lines.append(f"- Analyse financière (bougie du {jour(f.analysis_day)}) — {a.upper()} : "
                     f"{RECO_FR.get(fa['reco'], fa['reco'])}{why}{past}. Elle aide à comprendre ; elle ne "
                     "décide pas.")
    if view.get("text"):
        lines.append(f"- Comité d'agents (avis consultatif) : {view['text']}")
        lines += [f"  - {r}" for r in view.get("reasons", [])[1:3]]
    lines += [f"- Actualité : {i['title']} ({i.get('source', '')})" for i in f.news]
    return "\n".join(lines)


def a_asset(ctx: Dict[str, Any]) -> str:
    """Rachelle : tout ce que le bot sait des cryptos citées, sans prévision de prix."""
    cards = [_asset_card(f) for f in asset_facts(ctx)]
    if not cards:
        return a_crypto_market(ctx)
    cards.append("Je ne donne ni conseil d'investissement personnalisé ni prévision de prix : le bot n'achète une "
                 f"crypto que si sa clôture casse son plus haut des {_rules(ctx)['breakout_n']} jours, en marché "
                 "haussier.")
    return "\n\n".join(cards)


def a_positions(ctx: Dict[str, Any]) -> str:
    """Rachelle : les positions ouvertes, leur résultat et leur stop."""
    st = ctx.get("status") or {}
    view = ctx.get("positions") or {}
    pos = view.get("positions") or []
    most = int(st.get("max_positions") or 8)
    if not pos:
        bear = (f" Le marché est baissier (bitcoin sous sa moyenne {_rules(ctx)['regime_sma']} jours) : aucun achat "
                "tant que ça dure." if st.get("regime_bull") is False else "")
        cash = f" ({nombre(st['equity'])} USDT)" if st.get("equity") is not None else ""
        return (f"**Aucune position ouverte** : le bot est entièrement en USDT{cash}.{bear} Il peut tenir {most} "
                "positions au plus.")
    lines = [f"**{len(pos)} position(s) ouverte(s)** sur {most} au plus :"]
    for p in pos[:8]:
        parts = [f"achat à {_px(p.get('entry'))}"]
        if p.get("price") is not None:
            parts.append(f"cours {_px(p['price'])}")
        if p.get("pnl_pct") is not None:
            parts.append(_pc(p["pnl_pct"]))
        if p.get("r") is not None:
            parts.append(f"{fr(float(p['r']), '+.2f')} R")
        if p.get("stop") is not None:
            dist = f" ({_pc(p['stop_dist_pct'])} du cours)" if p.get("stop_dist_pct") is not None else ""
            parts.append(f"stop {_px(p['stop'])}{dist}")
        since = f", depuis le {jour(p['entry_date'])}" if p.get("entry_date") else ""
        lines.append(f"- {str(p.get('asset', '')).upper()} : " + ", ".join(parts) + since + ".")
    if view.get("stale"):
        lines.append("(Cours du moment indisponibles : les résultats peuvent manquer.)")
    lines.append("Chaque position est vendue si la clôture du jour passe sous son stop ; un stop catastrophe posé "
                 "chez Binance la protège entre deux clôtures.")
    return "\n".join(lines)


def _trade_line(t: Dict[str, Any]) -> str:
    parts = []
    if t.get("entry") and t.get("exit"):
        parts.append(f"achat {_px(t['entry'])} → vente {_px(t['exit'])}")
    if t.get("r") is not None:
        parts.append(f"{fr(float(t['r']), '+.2f')} R")
    if t.get("pnl") is not None:
        parts.append(f"{fr(float(t['pnl']), '+,.2f')} USDT")
    if t.get("days") is not None:
        parts.append(f"{t['days']} j")
    code = str(t.get("reason") or "")
    why = REASONS.get(code, code.lower() or "raison non notée")
    return f"- {str(t.get('asset', '')).upper()} le {jour(t.get('date'))} : " + ", ".join(parts) + f" ({why})."


def a_trades(ctx: Dict[str, Any]) -> str:
    """Rachelle : les trades clos (nombre, réussite, derniers), et pourquoi
    une crypto citée a été vendue."""
    st = ctx.get("status") or {}
    trades = list(ctx.get("trades") or [])
    since = f" depuis le départ du {jour(st['started_at'])}" if st.get("started_at") else ""
    named = assets_named(ctx.get("message", ""), ctx)
    rule = (f"Le bot vend quand la clôture du jour passe sous son stop suiveur, qui monte avec le prix "
            f"({_rules(ctx)['trail']} × la volatilité sous le plus haut) : c'est sa règle, appliquée sans exception.")
    if named:
        mine = [t for t in trades if t.get("asset") in named]
        names = ", ".join(a.upper() for a in named)
        if not mine:
            total = (f"Il a fait {len(trades)} trade(s) au total." if trades
                     else "Il n'a encore fait aucun trade.")
            return f"Le bot n'a vendu aucune position {names}{since} : il n'en a pas acheté. {total}\n{rule}"
        return "\n".join([f"**Trades sur {names}**{since} :"] + [_trade_line(t) for t in mine[:5]] + [rule])
    if not trades:
        bear = (f" Le marché est baissier (bitcoin sous sa moyenne {_rules(ctx)['regime_sma']} jours) : la règle "
                "n'achète pas tant que ça dure." if st.get("regime_bull") is False else "")
        return (f"**Aucun trade clos{since}** : le bot n'a encore rien acheté ni vendu.{bear} À terme, il faut "
                "s'attendre à 35 à 50 % de trades gagnants : quelques grands gains font le résultat.")
    wins = [t for t in trades if float(t.get("pnl") or 0) > 0]
    pnl = sum(float(t.get("pnl") or 0) for t in trades)
    total_r = sum(float(t.get("r") or 0) for t in trades)
    return "\n".join([f"**{len(trades)} trade(s) clos{since}** : {len(wins)} gagnant(s) "
                      f"({fr(len(wins) / len(trades) * 100, '.0f')} %), résultat {fr(pnl, '+,.2f')} USDT, soit "
                      f"{fr(total_r, '+.2f')} R.", "Derniers trades :"]
                     + [_trade_line(t) for t in trades[:5]] + ["Détail : page Positions et ventes."])


def a_performance(ctx: Dict[str, Any]) -> str:
    """Rachelle : le résultat du bot depuis son départ, face au bitcoin
    conservé sans rien faire sur la même période, puis l'historique."""
    st = ctx.get("status") or {}
    since = f" depuis le départ du {jour(st['started_at'])}" if st.get("started_at") else ""
    lines = [f"**Performance du bot**{since} :"]
    eq, start = st.get("equity"), st.get("start_equity")
    if eq is not None and start:
        lines.append(f"- Le bot : {nombre(start)} → {nombre(eq)} USDT, soit {_pc((eq / start - 1) * 100)}.")
    btc = ctx.get("btc_since") or {}
    if btc.get("start") and btc.get("now"):
        lines.append(f"- BTC conservé sans rien faire sur la même période : {_px(btc['start'])} → "
                     f"{_px(btc['now'])} USDT, soit {_pc((btc['now'] / btc['start'] - 1) * 100)}.")
    else:
        lines.append("- BTC conservé sur la même période : cours de départ indisponible pour l'instant.")
    if not ctx.get("trades"):
        lines.append("- Aucun trade clos : le capital n'a pas encore bougé"
                     + (" (marché baissier : la règle n'achète pas)." if st.get("regime_bull") is False else "."))
    lines.append("Historique sur les prix réels de Binance (frais compris) : du 01/01/2023 au 22/11/2026, environ "
                 "+32 % par an (pire baisse −34 %) contre +269 % au total pour BTC conservé (pire baisse −53 %) ; "
                 "sur 2018-2022, +41 % par an (pire baisse −25 %) contre +24 % au total pour BTC. Résultats "
                 "passés, aucune garantie : en forte hausse, garder du bitcoin a souvent fait mieux ; l'intérêt "
                 "du bot est de limiter les baisses.")
    return "\n".join(lines)


def a_universe(ctx: Dict[str, Any]) -> str:
    """Rachelle : combien de cryptos le bot suit, et lesquelles."""
    st = ctx.get("status") or {}
    uni = [str(a).upper() for a in st.get("universe") or []]
    n = len(uni) or universe_size(ctx)
    sel = st.get("selection") or {}
    lines = [f"**Le bot achète parmi {n} cryptos** cotées en USDT sur Binance Spot" + (f" : {', '.join(uni)}." if uni else ".")]
    lines.append("- " + ("Sélection auto : toutes achetables" if sel.get("mode") != "manual"
                         else f"Sélection manuelle : {len(sel.get('active') or [])} achetable(s)")
                 + " ; le bot n'en achète une que sur son signal, en marché haussier.")
    if n > 21:
        lines.append("- Les 21 d'origine, plus celles ajoutées par TG_UNIVERSE (étude research.univers_crypto, "
                     "en Démo seulement).")
    every = followed_cryptos(ctx)
    if every > n:
        lines.append(f"- Au total, {every} cryptos de Binance sont suivies avec les mêmes informations (page « Toutes les "
                     "valeurs ») ; vos sections peuvent les acheter en argent fictif.")
    lines.append("Pour choisir : page Cryptos ▸ sélection.")
    return "\n".join(lines)


def a_sante(ctx: Dict[str, Any]) -> str:
    """Rachelle : le bot va-t-il bien ? État, rapport, incidents, fiabilité."""
    st = ctx.get("status") or {}
    lines = [f"**Santé du bot** : il est {_bot_state(st)} ({mode_said(st.get('mode'), 'fr')})."]
    r = ctx.get("report") or {}
    if r.get("ready"):
        ok, n = report_render.judged(r.get("score"))
        lines.append(f"- Rapport du {jour(r.get('day'))} : {str(r.get('verdict') or '').lower()} ({ok} contrôles "
                     f"conformes sur {n} vérifiés).")
        lines += [f"- À faire : {reco}" for reco in (r.get("recommendations") or [])[:2]]
    view = ctx.get("controle") or {}
    if view.get("text"):
        lines.append(f"- Plan de contrôle : {view['text']}.")
    incidents = view.get("incidents") or []
    lines += [f"- Incident {i.get('severity', '')} : {i.get('what', '')} ({i.get('detail', '')})."
              for i in incidents[:3]]
    if view and not incidents:
        lines.append("- Aucun incident ouvert.")
    if (ctx.get("sre") or {}).get("text"):
        lines.append(f"- Fiabilité : {ctx['sre']['text']}.")
    lines.append("Chaque modification du code passe d'abord ses contrôles automatiques (tests, Ruff, pages web dans "
                 "Chrome). Diagnostic complet : python trendguard_bot.py expert. Si un chiffre vous semble faux, "
                 "dites-moi lequel : le bouton « Pourquoi ? » montre d'où il vient.")
    return "\n".join(lines)


def a_rachelle(ctx: Dict[str, Any]) -> str:
    """Rachelle parle d'elle : elle ne s'adresse qu'au bot ; qui il interroge
    pour elle (état mesuré), et comment ajouter une IA."""
    r = ctx.get("rachelle") or {}
    lines = ["**Comment je réponds** : tout de suite, avec mes règles écrites et les données du bot. Pour le reste, je ne "
             "parle qu'au bot : quand une question le mérite, il interroge tous ses agents en même temps, et la réponse "
             "s'écrit sous vos yeux, avec l'itinéraire de chacun :",
             "- ce qu'il a déjà : ses chiffres, ses analyses, le cours de son École sur le sujet, votre bibliothèque, les "
             "actualités, vos pièces jointes ;",
             "- ce qu'il va chercher : encyclopédie (Wikipédia), travaux de recherche (arXiv, OpenAlex), forums (Stack "
             "Exchange, Hacker News), réseaux sociaux (Mastodon), pages du web, Google Actualités, vidéos (YouTube) ; il se "
             "pose ses propres questions (ce que c'est, comment ça marche, les limites, ce que disent les études…) et "
             "relance une recherche pour celles restées sans réponse ;"]
    if r.get("demo"):
        lines.append("- en démonstration, les agents sont simulés : aucune IA ni lecture du web.")
    else:
        loc, quick = r.get("local"), r.get("quick")
        if loc and quick:
            lines.append(f"- deux IA de ce PC, une seule en mémoire à la fois : {quick['model']}, {quick['state']}, écrit mes "
                         f"réponses et parle avec vous (interrupteur « Modèle local » du chat) ; {loc['model']}, {loc['state']}, "
                         "lit et étudie vos contenus. Elles seules lisent vos documents et vos pièces jointes ;")
        else:
            lines.append(f"- IA locale : {loc['label']} ({loc['model']}), {loc['state']} ; elle seule lit vos documents "
                         "et vos pièces jointes ; pour lui parler en continu : l'interrupteur « Modèle local » du chat ;" if loc else
                         "- IA locale : aucune (TG_LLM_LOCAL_URL et TG_LLM_LOCAL_MODEL dans .env, avec Ollama) ;")
        cloud = r.get("cloud") or []
        lines.append("- IA en ligne : " + ", ".join(f"{c['label']} ({c['state']})" for c in cloud)
                     + " ; elles reçoivent la question, les faits du bot et les sources publiques, jamais vos "
                     "documents ;" if cloud else
                     "- IA en ligne : aucune clé pour l'instant ; pour en ajouter une : python trendguard_bot.py "
                     "watch set-key claude (saisie masquée, banc d'évaluation lancé tout seul) ;")
        if r.get("ai_enabled") is False:
            lines.append("- PANEL_ASSISTANT_IA=false : aucune IA n'est consultée.")
    lines.append("- puis un vérificateur (montants, pourcentages et liens absents des sources, promesses de gain, "
                 "conseil personnalisé), un correcteur, l'harmonisation en une seule réponse et un auditeur qui note sa "
                 "solidité ;")
    lines.append("- la réponse part en même temps vers vous, vers le cours du bot sur ce sujet et vers le modèle local : "
                 "chaque question que vous posez leur apprend quelque chose.")
    lines.append("Si une réponse vous semble fausse, dites-moi laquelle : « Pourquoi ? » montre d'où elle vient, et "
                 "vous pouvez m'apprendre la bonne réponse dans l'Atelier (leçon).")
    return "\n".join(lines)


def a_capacites(ctx: Dict[str, Any]) -> str:
    """Rachelle : ce qu'elle sait lire (documents, images, audio, vidéo)."""
    r = ctx.get("rachelle") or {}
    tools = r.get("tools") or {}
    if r.get("attach") is False:
        return ("Je lis vos fichiers sur ce PC (documents, images, audio, vidéo), mais pas en démonstration : "
                "ouvrez le vrai panneau, puis le trombone 📎 du chat ou l'Atelier.")
    lines = ["**Oui, je lis vos fichiers, sur ce PC** : joignez-les avec le trombone 📎 du chat (ou dans l'Atelier), "
             "puis posez votre question :",
             "- documents : PDF, Word, Excel, PowerPoint, textes, pages web"
             + ("" if tools.get("pdf", True) else " (PDF : pypdf à installer)") + " ;",
             "- images : texte lu par OCR" + (" et description par le modèle de vision local" if tools.get("vision")
                                              else "") + " ;",
             "- audio et vidéo : transcription de la parole par Whisper"
             + ("" if tools.get("whisper", True) and tools.get("ffmpeg", True) else
                " (faster-whisper et FFmpeg à installer)") + " ; les images d'une vidéo de trading sont regardées par "
             "les agents d'étude (Atelier, bouton « Étudier »), pas dans ce chat ;",
             "- tout est lu sur ce PC : le contenu de vos fichiers ne va qu'au modèle local, jamais à une IA en ligne."]
    return "\n".join(lines)


def a_conversion(ctx: Dict[str, Any]) -> str:
    """Rachelle : euro, dollar, USDT et franc CFA, au cours du moment."""
    st = ctx.get("status") or {}
    d = st.get("devise") or {}
    eurusd = d.get("eurusdt")
    lines = ["**Conversions** (cours du moment, à titre indicatif) :",
             "- 1 euro = 655,957 francs CFA (parité fixe de la BCEAO et de la BEAC)."]
    if eurusd:
        lines.append(f"- 1 dollar ≈ {fr(XOF_PER_EUR / eurusd, ',.1f')} francs CFA (1 euro ≈ {fr(eurusd, '.4f')} "
                     f"dollar, cours de Binance du {jour(d.get('at'))}).")
    if d.get("rate") and d.get("code") not in (None, "USDT", "USD", "FCFA", "XOF"):
        lines.append(f"- 1 USDT ≈ {fr(float(d['rate']), ',.2f')} {d.get('label') or d['code']}.")
    v, unit = amount_asked(ctx.get("message", ""))
    if v and eurusd:
        if unit == "USD":
            lines.append(f"- {fr_plain(v)} dollars ≈ {fr(v * XOF_PER_EUR / eurusd, ',.0f')} francs CFA ≈ "
                         f"{fr(v / eurusd, ',.2f')} euros.")
        elif unit == "EUR":
            lines.append(f"- {fr_plain(v)} euros = {fr(v * XOF_PER_EUR, ',.0f')} francs CFA ≈ "
                         f"{fr(v * eurusd, ',.2f')} dollars.")
        else:
            lines.append(f"- {fr_plain(v)} francs CFA ≈ {fr(v / XOF_PER_EUR, ',.2f')} euros ≈ "
                         f"{fr(v / XOF_PER_EUR * eurusd, ',.2f')} dollars.")
    if not eurusd:
        lines.append("- Le cours du dollar n'est pas encore connu du bot (lu chez Binance à chaque cycle).")
    lines.append("Le cours réel d'une opération dépend de votre banque ou de votre service de paiement (frais de "
                 "change en plus).")
    return "\n".join(lines)


def a_comptes(ctx: Dict[str, Any]) -> str:
    return accounts_text(ctx, "fr")


def a_auto(ctx: Dict[str, Any]) -> str:
    return auto_text(ctx, "fr")


def a_manuel(ctx: Dict[str, Any]) -> str:
    return trading_text(ctx, "fr")


def a_meteo(ctx: Dict[str, Any]) -> str:
    return "Je ne consulte pas la météo : ce n'est pas dans mon domaine. " + SCOPE


# (identifiant, mots-clés, réponse, actions)
Action = Dict[str, str]

TOPICS: Tuple[Tuple[str, Tuple[str, ...], Callable[[Dict[str, Any]], str], List[Action]], ...] = (
    ("hello", ("bonjour", "salut", "hello", "coucou", "bonsoir", "aide", "help"), a_hello, []),
    ("who", ("qui es tu", "tu es qui", "qui etes vous", "ton nom", "votre nom", "t appelles",
             "vous appelez", "rachelle", "presente toi", "presentez vous", "que peux tu",
             "que pouvez vous"), a_who, []),
    ("thanks", ("merci", "super", "genial", "parfait", "top", "bravo"), a_thanks, []),
    ("bye", ("au revoir", "bonne journee", "bonne soiree", "bonne nuit", "a bientot", "bye"),
     a_bye, []),
    ("objectives", ("objectif", "objectifs", "but", "strategie", "que fait le bot",
                    "a quoi sert", "fonctionne le bot", "fonctionnement du bot", "comment marche",
                    "rendement", "performance attendue", "gagner", "principe"), a_objectives,
     [{"label": "Ce que pense le bot", "href": "#dash"}]),
    ("anticipation", ("anticiper", "anticipe", "anticipation", "anticipations",
                      "previsions du bot", "prevoir", "prevoit", "probabilite", "probable",
                      "probables", "prochaine cloture", "cloture", "cette nuit", "demain",
                      "~ce soir", "que va faire le bot", "va faire le bot", "va faire",
                      "va vendre", "va acheter", "va t il vendre", "va t il acheter",
                      "vendre ce soir", "acheter ce soir",
                      "prochaine vente", "prochain achat", "prochaines ventes",
                      "prochains achats", "pire cas", "que va t il se passer", "prochaine decision",
                      "prochaine decision du bot", "quand decide", "a quelle heure decide"),
     a_anticipation, [{"label": "Anticipation", "href": "#dash"}]),
    ("status", ("etat", "etat du bot", "capital", "mon capital", "gagne", "perdu", "resultat", "en marche",
                "tourne", "solde", "portefeuille du bot", "comment va le bot", "le bot va bien", "ou en est le bot",
                "combien ai je", "combien j ai"), a_status,
     [{"label": "Tableau de bord", "href": "#dash"}, {"label": "Positions", "href": "#positions"}]),
    ("auto", ("trading auto", "trading automatique", "trading automatise", "mode auto", "equipe d agents", "equipe du trading", "l equipe",
              "equipe de trading", "agents de trading", "agents du trading auto", "reunion de l equipe", "derniere reunion", "compte rendu",
              "bourse de l equipe", "bouton trading auto", "technique suivie", "techniques suivies", "quelle technique", "quelles techniques",
              "meilleure technique", "meilleures techniques", "techniques d achat", "technique d achat", "techniques de vente",
              "technique de vente", "techniques de trading", "meilleure strategie", "meilleures strategies", "strategies de trading"), a_auto,
     [{"label": "Trading auto", "href": "#auto"}]),
    ("manuel", ("trading manuel", "~manuel", "manuellement", "trader manuellement", "acheter manuellement", "vendre manuellement",
                "ordre manuel", "ordres manuels", "mode manuel", "moi meme", "trader moi meme", "acheter moi meme", "vendre moi meme",
                "passer mes ordres", "passer mes propres ordres", "mes propres ordres", "mes ordres", "mon ordre", "passer un ordre", "poser un ordre",
                "placer un ordre", "annuler un ordre", "annuler mon ordre", "ordre en attente", "ordres en attente", "bourse fictive",
                "ma bourse fictive", "plateforme de trading", "carte de chaleur", "filtre de marche", "filtrer les marches",
                "dessiner sur le graphique", "tracer une ligne", "mon bilan", "bilan de mes trades", "mes trades manuels", "m exercer",
                "m entrainer", "m exercer sur le passe", "rejouer le passe", "bouton trading manuel"), a_manuel,
     [{"label": "Trading manuel", "href": "#trading"}]),
    ("comptes", ("mes comptes", "vos comptes", "les comptes", "compte demo", "comptes demo", "compte live", "compte reel",
                 "compte fictif", "compte binance", "mon compte binance", "mon compte demo", "mon compte live", "solde binance", "argent reel", "capital du bot", "bot capital",
                 "somme confiee", "argent confie", "confie au bot", "confier au bot", "confier de l argent au bot",
                 "bouton demo", "bouton live", "le bouton demo", "le bouton live", "mode demo", "mode live", "mode reel", "en mode reel", "mode paper", "en mode paper",
                 "en live", "passer en live", "passer en reel", "passer au live", "revenir en demo", "changer de compte",
                 "recommencer l essai", "recommencer la demo", "nouvel essai"), a_comptes,
     [{"label": "Vos comptes", "href": "#accounts"}]),
    ("positions", ("positions ouvertes", "position ouverte", "mes positions", "les positions", "~positions",
                   "~position", "possede", "possede t il", "detient", "detenues", "cryptos detenues",
                   "quelles cryptos le bot possede", "en portefeuille", "leurs stops", "stops actuels"),
     a_positions, [{"label": "Positions et ventes", "href": "#positions"}]),
    ("trades", ("trades", "trade", "trades clos", "nombre de trades", "combien de trades", "~historique",
                "historique des trades", "pourquoi le bot a vendu", "pourquoi a t il vendu", "a vendu", "a achete",
                "dernier trade", "derniers trades", "taux de reussite", "trades gagnants", "win rate", "winrate"),
     a_trades,
     [{"label": "Positions et ventes", "href": "#positions"}]),
    ("performance", ("performance", "performances", "comparee au bitcoin", "compare au bitcoin",
                     "par rapport au bitcoin", "face au bitcoin", "contre le bitcoin", "bat le bitcoin",
                     "battre le bitcoin", "mieux que le bitcoin", "mieux que bitcoin", "moins bien que le bitcoin",
                     "rendement du bot", "rentabilite", "depuis le depart", "btc conserve",
                     "bitcoin conserve"), a_performance, [{"label": "Tableau de bord", "href": "#dash"}]),
    ("asset", (), a_asset, [{"label": "Graphiques", "href": "#charts"}, {"label": "Cryptos", "href": "#assets"}]),
    ("pourquoi", (), a_pourquoi, [{"label": "Toutes les valeurs", "href": "#values"}]),           # reconnu par sa raison (match)
    ("valeurs", ("toutes les valeurs", "valeurs suivies", "quelles valeurs", "signaux", "signaux du jour", "signaux d achat",
                 "signal d achat", "plus fortes hausses", "plus fortes baisses", "plus forte hausse", "plus forte baisse",
                 "devises", "les devises", "quelle devise", "quelles devises", "les actions", "quelle action", "quelles actions",
                 "les indices", "quel indice", "quels indices", "obligations", "les obligations", "quelles obligations",
                 "matieres premieres"), a_valeurs, [{"label": "Toutes les valeurs", "href": "#values"}]),
    ("universe", ("combien de cryptos", "cryptos suivies", "cryptos surveillees", "liste des cryptos",
                  "nombre de cryptos", "quelles cryptos suit", "quelles cryptos sont suivies", "univers",
                  "toutes les cryptos"), a_universe, [{"label": "Cryptos", "href": "#assets"}]),
    ("sante", ("bugs", "bug", "des bugs", "bugue", "erreurs", "erreur", "panne", "pannes", "plante", "plantage du bot",
               "dysfonctionnement", "anomalie", "anomalies", "sante du bot", "le bot va t il bien", "fonctionne bien",
               "marche bien", "~probleme", "~problemes"), a_sante, [{"label": "Réglages ▸ rapport", "href": "#settings"}]),
    ("rachelle", ("rachelle ne repond", "tu reponds mal", "reponds mal", "mauvaise reponse", "mauvaises reponses",
                  "reponses erronees", "reponse erronee", "reponses fausses", "tu te trompes", "pourquoi rachelle",
                  "communiquer avec les llm", "llm", "llms", "ia locale", "modele local", "ollama", "ia en ligne",
                  "ia connectees", "agents de rachelle", "orchestre", "comment tu reponds", "comment reponds tu",
                  "tes sources", "tes agents", "agents du bot"), a_rachelle, [{"label": "Veille", "href": "#watch"}]),
    ("capacites", ("lire une image", "lire une video", "lire un document", "lire un fichier", "~image", "~images",
                   "~photo", "~photos", "~video", "~videos", "~audio", "vocal", "fichier", "fichiers", "pdf",
                   "multimedia", "pieces jointes", "piece jointe", "joindre", "envoyer un fichier",
                   "analyser une image", "capture d ecran"), a_capacites, [{"label": "Atelier", "href": "#atelier"}]),
    ("conversion", ("franc cfa", "francs cfa", "fcfa", "xof", "cfa", "convertir", "conversion", "taux de change",
                    "valeur du dollar", "combien font", "dollar en", "euro en", "usdt en", "en francs"),
     a_conversion, []),
    ("meteo", ("meteo", "quel temps", "temps fait il", "temps qu il fait", "il pleut", "pluie", "temperature"),
     a_meteo, []),
    ("crypto_market", ("marche crypto", "~crypto", "~cryptos", "~bitcoin", "~btc", "~ethereum",
                       "comment va le marche", "~marche", "tendance du marche", "altcoin"),
     a_crypto_market, [{"label": "Marchés et actualités", "href": "#news"}]),
    ("finance", ("bourse", "action", "actions", "taux", "fed", "bce", "inflation", "finance", "wall street"), a_finance, [{"label": "Marchés financiers", "href": "#news"}]),
    ("bourses", ("bourses", "bourses du monde", "place boursiere", "places boursieres", "bourse du", "bourse de",
                 "bourse d", "bourse des", "regulateur", "gendarme de la bourse", "w 8ben", "investir aux etats unis",
                 "investir en bourse", "acheter des actions", "actions americaines", "investir depuis",
                 "nyse", "euronext", "london stock exchange", "xetra", "tokyo", "shanghai", "shenzhen", "hong kong",
                 "hkex", "sensex", "kospi", "tadawul", "jse", "johannesburg", "ngx", "nigeria", "lagos", "casablanca",
                 "masi", "nairobi", "kenya", "ghana", "accra", "bvmac", "douala", "cemac", "egx", "le caire",
                 "toronto", "tsx", "bovespa", "mexique", "asx", "sydney", "brvm", "uemoa", "sgi"), a_bourses,
     [{"label": "Bourses du monde", "href": "#exchanges"}]),
    ("courtiers", ("courtier", "courtiers", "broker", "brokers", "metatrader", "mt5", "alpaca", "~compte demo",
                   "~comptes demo", "compte de demonstration", "compte demo metatrader", "plan miroir", "cours compares", "exness",
                   "plateformes crypto", "testnets"), a_courtiers, [{"label": "Courtiers", "href": "#brokers"}]),
    ("analyste", ("analyste", "matieres premieres", "matiere premiere", "commodities", "commodity")
     + tuple(w for words in analyste.ALIASES.values() for w in words), a_analyste,
     [{"label": "Analyste", "href": "#analyst"}]),
    ("paiements", ("paiement", "paiements", "payer", "comment payer", "moyen de paiement", "moyens de paiement",
                   "mobile money", "orange money", "mtn momo", "momo", "moov money", "wave", "m pesa", "mpesa",
                   "carte bancaire", "cartes bancaires", "carte prepayee", "cartes prepayees", "carte de debit",
                   "carte visa", "visa", "mastercard", "banque", "bancarisation", "compte bancaire", "virement",
                   "virements", "transfert d argent", "envoyer de l argent", "recevoir de l argent",
                   "western union", "paypal", "recharger", "deposer de l argent", "retirer de l argent",
                   "passerelle de paiement", "peage"), a_paiements, [{"label": "Paiement", "href": "#payments"}]),
    ("news", ("actualite", "actualites", "news", "nouvelles", "infos", "information du jour"),
     a_news, [{"label": "Toutes les actualités", "href": "#news"}]),
    ("serveur", ("serveur", "serveurs", "serveur cloud", "serveur distant", "sur un serveur", "le cloud", "cloud", "vps", "heberger",
                 "heberge", "hebergee", "hebergement", "hebergeur", "docker", "conteneur", "tunnel ssh", "ssh", "demenager",
                 "demenagement", "heberger le bot", "heberger a distance", "hebergement a distance",
                 "tourner jour et nuit", "tourner sans mon pc", "pc eteint", "nom de domaine", "adresse publique"),
     a_serveur, [{"label": "Réglages ▸ téléphone", "href": "#settings"}]),
    ("phone", ("telephone", "smartphone", "mobile", "portable", "a distance", "distance", "wifi",
               "wi fi", "connecter", "connexion", "4g", "exterieur", "vpn", "android", "iphone"),
     a_phone, [{"label": "Réglages ▸ téléphone", "href": "#settings"}]),
    ("phone_setup", ("configurer le telephone", "configurer mon telephone", "configurer",
                     "installer", "ecran d accueil", "application", "apk", "appli", "pwa"),
     a_phone_setup, [{"label": "Réglages", "href": "#settings"}]),
    ("interface", ("interface", "~panneau", "utiliser", "bouton", "onglet", "menu", "~auto",
                   "arreter", "graphique", "tableau de bord", "comment ca marche", "mode d emploi"),
     a_interface, [{"label": "Graphiques", "href": "#charts"}, {"label": "Cryptos", "href": "#assets"}]),
    ("account", ("compte", "inscription", "inscrire", "enregistrer", "enregistrement",
                 "utilisateur", "mot de passe", "identifiant", "login", "se connecter",
                 "deconnecter", "acces", "creer mon acces"), a_account,
     [{"label": "Réglages", "href": "#settings"}]),
    ("keys", ("cle api", "cles api", "api", "binance", "2fa", "double authentification",
              "droit de retrait", "securiser ma cle", "securiser la cle"),
     a_keys, []),
    ("sre", ("fiabilite", "sre", "le pc s arrete", "arrets imprevus", "prevision de panne", "autoreparation",
             "capacite du disque"), a_sre, []),
    ("ingenierie", ("ingenierie", "devops", "code du bot change", "comment le code", "versions des bibliotheques",
                    "tests du bot", "auto modification"), a_ingenierie, []),
    ("gouvernance", ("gouvernance de l architecture", "gouvernance", "raci", "qui est responsable",
                     "portes de qualite", "source de verite", "frontieres entre modules"), a_gouvernance, []),
    ("perception", ("perception", "percoit", "multimodal", "multi-sources", "recoupement des sources",
                    "sources de donnees"), a_perception, []),
    ("jumeau", ("jumeau numerique", "jumeau", "monte carlo", "monte-carlo", "simulateur", "copie du bot"),
     a_jumeau, []),
    ("objectifs", ("mission et objectifs", "quand le bot pourra", "passer au reel", "chemin critique", "objectifs",
                   "date du reel", "combien de temps avant le reel"), a_objectifs, []),
    ("causal", ("intelligence causale", "qu est ce qui cause", "cause racine", "pourquoi le bot perd"), a_causal, []),
    ("monde", ("modele du monde", "etat du monde", "et si le marche", "scenarios", "ce qui a change",
               "et si tout baissait"), a_monde, []),
    ("memoire", ("memoire du bot", "graphe de connaissances", "que sait", "memoire", "souvenirs"), a_memoire, []),
    ("recherche", ("recherche et connaissances", "quelles sources", "verification des faits", "contradictions",
                   "confiance des sources", "le bot croit"), a_recherche, []),
    ("cyber", ("cybersecurite", "cyber", "liste blanche", "integrite du code", "sorties internet", "autodefense",
               "piratage"), a_cyber, []),
    ("security", ("securite", "securiser", "securise", "securisee", "protege", "protegee",
                  "proteger", "protection", "protections", "piratage", "pirate", "pirater",
                  "hacker", "hacke", "arnaque", "arnaques", "phishing", "hameconnage",
                  "en securite", "centre de securite", "suis je protege"),
     a_security, [{"label": "Réglages ▸ sécurité", "href": "#settings"}]),
    ("alerts", ("alerte", "alertes", "whatsapp", "mail", "e mail", "email", "notification",
                "telegram", "sms", "configurer les alertes", "configurer mes alertes", "me prevenir", "previens moi",
                "prevenez moi", "m avertir", "avertis moi", "avertissez moi", "me notifier", "notifie moi"), a_alerts, [{"label": "Réglages ▸ alertes", "href": "#settings"}]),
    ("autonomy", ("autonome", "autonomie", "redemarrage", "redemarrer", "demarrer avec",
                  "ordinateur", "veille du pc", "plantage", "superviseur", "eteint"), a_autonomy,
     [{"label": "Réglages ▸ autonomie", "href": "#settings"}]),
    ("comite", ("comite", "comite d agents", "agents", "avis des agents", "que penses tu de",
                "que pensez vous de", "que pense le bot de", "avis sur"), a_comite,
     [{"label": "Ce que pense le bot", "href": "#dash"}]),
    ("expert", ("diagnostic expert", "diagnostique expert", "analyse et diagnostic",
                "analyse et diagnostique", "diagnostic", "diagnostique", "expert"), a_expert,
     [{"label": "Réglages ▸ rapport", "href": "#settings"}]),
    ("report", ("rapport", "rapport quotidien", "rapport de securite", "rapport du jour",
                "rapport de cette nuit", "rapport de la nuit", "rapport de nuit", "rapport de ce matin",
                "resume le rapport", "resume du rapport",
                "analyse du jour", "diagnostic du jour", "analyse profonde"),
     a_report, [{"label": "Réglages ▸ rapport", "href": "#settings"}]),
    ("sauvegardes", ("sauvegarde", "sauvegardes", "sauvegardee", "sauvegardees", "sauvegarder", "restaurer",
                     "restauration", "restaurer la base", "restaurer la sauvegarde", "base abimee",
                     "base est abimee", "base du bot est abimee", "base illisible", "base est illisible",
                     "base corrompue", "base est corrompue", "base du bot ne se lit pas", "etat illisible"),
     a_sauvegardes, [{"label": "Réglages ▸ rapport", "href": "#settings"}]),
    ("learning", ("apprend", "apprendre de", "apprentissage", "apprentissage libre", "s adapter",
                  "s adapte", "adaptation", "experience", "lecons", "precision", "precis",
                  "rapide", "libre"),
     a_learning, [{"label": "Réglages ▸ autonomie", "href": "#settings"}]),
    ("evolution", ("evolution", "evolution encadree", "evoluer", "evolue", "epreuve", "epreuves",
                   "enigme", "enigmes", "sagesse", "independant", "independance", "niveau du bot",
                   "ses propres reglages", "modifier ses reglages", "change ses reglages",
                   "changer les regles", "change ses regles"),
     a_evolution, [{"label": "Réglages ▸ autonomie", "href": "#settings"}]),
    ("analyse", ("analyse financiere", "analyse de", "analyser", "opportunite", "opportunites", "scenario",
                 "scenarios", "probabilite de hausse", "prevision a 30 jours", "pas de trade"), a_analyse,
     [{"label": "Ce que pense le bot", "href": "#dash"}]),
    ("regle", ("pourquoi pas d achat", "pourquoi n achete", "pourquoi le bot n achete", "conditions d achat",
               "conditions d entree", "fiche de la regle", "moteur de strategie", "regle du bot", "candidates",
               "le bot attend", "il attend", "attend le bot", "attend pour acheter", "bot en attente",
               "bot est en attente", "bot inactif", "bot est inactif", "bot ne fait rien", "n achete pas",
               "n achete rien", "n achete plus", "n a rien achete", "pas achete", "aucun achat", "pas d achat",
               "ne trade pas", "ne trade plus", "ne prend pas de position", "ne prend aucune position",
               "reste en usdt"),
     a_regle, [{"label": "Ce que pense le bot", "href": "#dash"}]),
    ("moteur_risque", ("moteur de risque", "var", "valeur a risque", "perte extreme", "expected shortfall",
                       "stress test", "tests de resistance", "stress inverse", "budget de risque",
                       "risque du portefeuille", "contribution au risque", "correlation"),
     a_moteur_risque, [{"label": "Ce que pense le bot", "href": "#dash"}]),
    ("validation", ("validation du backtest", "backtest valide", "moteur de backtest", "sur ajustement",
                    "surapprentissage", "overfitting", "sharpe degonfle", "probabilite de sur ajustement"),
     a_validation, []),
    ("apprentissage", ("gouvernance des modeles", "apprentissage continu", "modeles", "derive", "challenger",
                       "champion", "fiche du modele", "ce que le bot apprend"), a_apprentissage, []),
    ("controle", ("plan de controle", "sante des services", "incident", "incidents", "procedure", "supervision",
                  "superviseur", "budget d erreur"), a_controle, []),
    ("deploiement", ("paliers du reel", "palier", "paliers", "deploiement", "reel controle", "production limitee",
                     "promotion"), a_deploiement, []),
    ("porte", ("porte d execution", "validation finale", "execution gate", "juste avant l ordre",
               "derniere verification", "chaos"), a_porte, []),
    ("autorisation", ("moteur d autorisation", "autorisation", "qui peut", "droits", "permissions",
                      "separation des taches", "quatre yeux", "armer le reel", "qui decide"), a_autorisation, []),
    ("politique", ("moteur de politiques", "politiques", "politique", "regles de securite", "registre des regles",
                   "qu est ce qui bloque un achat", "est ce autorise", "derogation"), a_politique, []),
    ("acceptation", ("acceptation", "criteres d acceptation", "paper accepte", "paper valide",
                     "pret pour la politique", "periode d observation"), a_acceptation, []),
    ("portefeuille", ("moteur de portefeuille", "portefeuille", "allocation", "repartition", "reequilibrage",
                      "reequilibrer", "diversification", "concentration", "taille des achats", "poids des positions",
                      "parite de risque", "variance minimale"), a_portefeuille, [{"label": "Positions et ventes",
                                                                                 "href": "#positions"}]),
    ("quant", ("laboratoire quantitatif", "moteur quantitatif", "quant", "loi normale", "lois des rendements",
               "queues epaisses", "stationnarite", "garch", "volatilite prevue", "pouvoir predictif",
               "composantes principales", "cointegration", "regimes caches"), a_quant, []),
    ("chantiers", ("feuille de route", "chantiers", "priorites", "porte du reel",
                   "pret pour le reel", "quand passer en reel", "portes"), a_chantiers,
     [{"label": "Réglages ▸ rapport", "href": "#settings"}]),
    ("modeles", ("modeles d ia", "modele d ia", "quelles ia", "quelle ia", "fournisseurs d ia",
                 "multi modeles", "plusieurs ia", "routage", "disjoncteur", "sante des ia"), a_modeles, [{"label": "Veille", "href": "#watch"}]),
    ("watch", ("veille", "ia", "intelligence", "claude", "gpt", "annonce", "annonces",
               "retrait de la cote", "delisting", "bloquee", "bloquees"), a_watch,
     [{"label": "Veille", "href": "#watch"}]),
    ("advice", ("dois je", "acheter", "vendre", "investir", "conseil", "conseilles", "conseillez", "recommandes", "recommandez",
                "prediction", "prevision", "va monter", "va baisser", "meilleure crypto", "quoi acheter", "meilleur investissement",
                "meilleurs investissements", "meilleur placement", "meilleurs placements"), a_advice, []),
    ("sell", ("vend", "vendre", "vente", "ventes", "vendu", "benefice", "benefices", "profit",
              "profits", "prise de benefice", "prendre des benefices", "gain", "gains",
              "encaisser", "take profit", "quand vend"), a_sell,
     [{"label": "Positions et ventes", "href": "#positions"}]),
    ("selection", ("selection", "selectionner", "cocher", "decocher", "auto selection",
                   "choisir les cryptos", "10 cryptos", "plus rentables", "rentable", "rentables",
                   "cryptos du bot"), a_selection, [{"label": "Cryptos ▸ sélection", "href": "#assets"}]),
    ("sections", ("section", "sections", "mes sections", "choix de section", "choix des sections", "classe d actifs",
                  "classes d actifs", "toutes les classes d actifs", "au meme titre", "somme minimale",
                  "sommes minimales", "capital minimum", "capital minimal", "capital necessaire", "montant minimum",
                  "montant minimal", "mise minimale", "avec combien commencer", "combien pour commencer",
                  "combien de marches"), a_sections, [{"label": "Vos sections", "href": "#sections"}]),
    ("stop", ("stop", "stop loss", "stop suiveur", "stop catastrophe", "trailing"), _gloss("stop"), []),
    ("breakout", ("cassure", "breakout", "plus haut"), _gloss("breakout"), []),
    ("regime", ("regime", "moyenne 150", "haussier", "baissier", "marche haussier", "marche baissier"),
     _gloss("regime"), []),
    ("risk", ("risque", "risques", "1 pour cent", "taille de position", "combien il mise",
              "risque engage", "plafond de risque", "combien je perds", "combien je peux perdre", "combien puis je perdre",
              "perte maximale", "perds au plus", "perdre au plus", "perds au maximum", "perdre au maximum"),
     a_risk, []),
    ("r", ("en r", "multiple", "r multiple", "que veut dire r"), _gloss("r"), []),
    ("drawdown", ("drawdown", "baisse depuis", "arret d urgence", "kill"), _gloss("drawdown"), []),
    ("paper", ("paper", "paper trading", "argent fictif", "reel", "live", "testnet"),
     _gloss("paper"), []),
    ("spread", ("ecart", "spread", "carnet", "differe", "ruse"), _gloss("spread"), []),
    ("fees", ("frais", "commission", "fees", "combien coute une transaction", "coute une transaction",
              "cout d une transaction", "frais de transaction", "frais binance", "commission binance"),
     _gloss("fees"), []),
    ("trend", ("suivi de tendance", "trend following", "tendance"), _gloss("trend"), []),
    ("fng", ("peur", "avidite", "fear", "greed"), _gloss("fng"), []),
    ("dominance", ("dominance",), _gloss("dominance"), []),
    ("rsi", ("rsi", "indice de force relative", "force relative", "surachat", "survente"), _gloss("rsi"), []),
    ("macd", ("macd",), _gloss("macd"), []),
    ("sma", ("moyenne mobile", "moyennes mobiles", "sma", "ema", "mm200", "moyenne 200"), _gloss("sma"), []),
    ("bollinger", ("bollinger", "bandes de bollinger"), _gloss("bollinger"), []),
    ("atr", ("atr", "volatilite", "average true range"), _gloss("atr"), []),
    ("volume", ("volume", "volumes"), _gloss("volume"), []),
    ("support", ("~support", "~supports", "support et resistance", "resistance", "resistances"), _gloss("support"),
     []),
    ("chandelier", ("chandelier", "chandeliers", "chandelier japonais", "bougie", "bougies"), _gloss("chandelier"),
     []),
    ("capitalisation", ("capitalisation", "market cap", "capitalisation boursiere"), _gloss("capitalisation"), []),
    ("stablecoin", ("stablecoin", "stablecoins", "usdc", "~usdt", "depeg"), _gloss("stablecoin"), []),
    ("halving", ("halving", "halvening"), _gloss("halving"), []),
    ("dca", ("dca", "dollar cost averaging", "achats reguliers", "investissement programme"), _gloss("dca"), []),
    ("levier", ("levier", "effet de levier", "leverage", "futures", "contrats a terme"), _gloss("levier"), []),
    ("short", ("short", "vente a decouvert", "vendre a decouvert", "shorter", "parier sur la baisse"), _gloss("short"),
     []),
    ("liquidite", ("liquidite", "liquidity"), _gloss("liquidite"), []),
    ("slippage", ("slippage", "glissement"), _gloss("slippage"), []),
    ("ordre", ("~ordre", "~ordres", "ordre au marche", "ordre limite", "ordre a cours limite", "types d ordres",
               "ordre stop"), _gloss("ordre"), []),
    ("sharpe", ("sharpe", "ratio de sharpe", "calmar", "sortino"), _gloss("sharpe"), []),
    ("backtest", ("backtest", "backtests", "test historique", "resultats passes", "historique de la strategie"),
     _gloss("backtest"), []),
)

TOPIC_BY_ID = {t[0]: t for t in TOPICS}
