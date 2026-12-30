"""
Les réglages du bot, du panneau, des IA et des alertes : un nom par réglage,
lu dans `.env`, rangé par famille, avec sa valeur par défaut. Montrés par
`python trendguard_bot.py docs` ; le modèle à copier est `.env.example`.

Chaque réglage est lu par le module qu'il concerne (config.py pour le bot).
Un test compare cette table, `.env.example` et tout le code : aucun réglage lu
sans être décrit ici, aucun décrit sans être lu, mêmes valeurs par défaut.

Règles de lecture, partout les mêmes (v29/utils.py) :
- oui, true, vrai, 1, on, yes ; non, false, faux, 0, off, no ;
- un nombre s'écrit avec un point ou une virgule (0.005 ou 0,005) ;
- une limite de votre argent illisible : le bot refuse de démarrer et dit
  laquelle, il ne la devine jamais ; un plafond de dépense des IA illisible :
  0, aucun appel payant ; un accord (IA, web) illisible : pas donné ;
- tout ce que le bot ne lit pas comme vous l'avez écrit (`problems`) est dit
  dans son journal au démarrage et dans le rapport de la nuit.
"""

from __future__ import annotations

import dataclasses
import math
import re
from decimal import Decimal
from typing import Any, Dict, List, Mapping, NamedTuple, Optional, Tuple

import v29

from .config import LIVE_UNIVERSE_DEFAULT, GuardConfig
from .texte import fr


class Setting(NamedTuple):
    """Un réglage : sa valeur par défaut, dont le type dit comment il se lit
    (oui ou non, nombre entier ou non, texte), son rôle et, s'ils sont comptés,
    ses choix."""
    default: Any
    text: str
    choices: Tuple[str, ...] = ()


SETTINGS: Tuple[Tuple[str, Dict[str, Setting]], ...] = (
    ("Mode et argent réel", {
        "RUN_MODE": Setting("paper", "paper : argent fictif ; live : ordres envoyés à Binance", ("paper", "live")),
        "ENABLE_LIVE_TRADING": Setting(False, "true pour autoriser le live"),
        "LIVE_TRADING_CONFIRMATION": Setting("", "Doit valoir I_UNDERSTAND_RISK"),
        "BINANCE_TESTNET": Setting(False, "true : Binance Spot testnet (live uniquement ; le paper suit le vrai marché)"),
        "TG_PALIER_REEL": Setting("controle", "Palier du réel, changé seulement par vous : controle (2 achats par jour, "
                                  "40 % du capital par jour, TG_MAX_CAPITAL exigé), limite (4 achats, 75 %), production",
                                  ("controle", "limite", "production")),
        "TG_MAX_CAPITAL": Setting(0.0, "Compte Live : capital du bot en USDT, la somme que vous lui confiez "
                                  "(0 = tout le compte)"),
        "BINANCE_API_KEY": Setting("", "Clé API Binance (trading autorisé, retraits INTERDITS)"),
        "BINANCE_API_SECRET": Setting("", "Secret API Binance"),
    }),
    ("Portefeuille et risque", {
        "TG_UNIVERSE": Setting("", "Actifs tradés (CSV de bases, cotées en USDT) ; vide = les 21 du bot"),
        "TG_RISK_PCT": Setting(0.01, "Risque par trade en fraction d'equity (0.01 = 1 % ; 0.02 au plus)"),
        "TG_RISK_MAX_PCT": Setting(0.02, "Palier de risque : risque par achat que le bot peut choisir lui-même si son "
                                   "analyse le justifie (0.02 = 2 % au plus ; 0.01 = jamais plus de 1 %)"),
        "TG_MAX_POSITIONS": Setting(8, "Nombre maximum de positions simultanées"),
        "TG_MAX_TOTAL_RISK": Setting(0.06, "Risque initial cumulé maximum (0.06 = 6 % ; 0.5 au plus)"),
        "TG_KILL_DRAWDOWN": Setting(0.40, "Drawdown depuis le pic qui bloque les entrées (0.40 = 40 %)"),
        "TG_KILL_RESUME_DAYS": Setting(60, "Arrêt d'urgence : reprise automatique prudente après N jours si le marché est "
                                       "redevenu haussier (0 = seulement par la commande resume)"),
        "TG_DD_THROTTLE": Setting("", "Profil prudent : baisse:multiplicateur (ex. 0.10:0.5) ; vide = off"),
        "TG_MAX_SPREAD": Setting(0.005, "Ruse : achat différé si l'écart achat/vente dépasse ce seuil (0.005 = 0,5 %)"),
        "TG_ENTRY_RETRY_HOURS": Setting(6.0, "Ruse : durée des nouveaux essais d'un achat différé (heures)"),
    }),
    ("Argent fictif (paper)", {
        "TG_PAPER_CAPITAL": Setting(10_000.0, "Compte Démo : sa somme de départ, fictive (USDT)"),
        "TG_PAPER_MAX_CAPITAL": Setting(0.0, "Compte Démo : capital du bot, la somme que vous lui confiez (0 = tout le "
                                        "compte)"),
        "TG_PAPER_REEL": Setting(True, "true : achats et ventes au vrai carnet d'ordres de Binance (niveau par niveau), "
                                 "quantités arrondies aux règles de la paire, stops surveillés sur les plus bas de "
                                 "chaque minute"),
        "TG_PAPER_FRAIS": Setting(0.001, "Frais Binance d'un ordre au marché (0.001 = 0,1 %, niveau de base)"),
        "TG_PAPER_FRAIS_BNB": Setting(False, "true : frais payés en BNB (25 % de moins, comme chez Binance)"),
        "TG_BOT_LIBRE": Setting(True, "true : bot libre, second portefeuille fictif qui agit librement sur le noyau de "
                                "savoir et ses propres règles, à côté du bot principal (jamais d'argent réel)"),
    }),
    ("Votre pays et votre monnaie", {
        "TG_PAYS": Setting("CI", "Votre pays, code ISO à deux lettres : heures, accès aux bourses et aux courtiers, "
                           "monnaie par défaut"),
        "TG_FUSEAU": Setting("", "Votre fuseau horaire (ex. Europe/Paris) ; vide = celui de votre pays"),
        "TG_DEVISE": Setting("", "Monnaie d'affichage du capital et d'un retrait complet (FCFA, EUR, NGN, USD… une "
                             "soixantaine), ou USDT ; vide = celle de votre pays"),
        "TG_FRAIS_CHANGE": Setting(0.02, "Frais d'une conversion entre votre monnaie et l'USDT (P2P, mobile money, "
                                   "banque) : 0.02 = 2 % par conversion (estimation à remplacer par vos vrais taux)"),
        "TG_IMPOT_PLUS_VALUES": Setting(0.0, "Impôt sur le gain d'un retrait complet, selon votre pays (0.15 = 15 %)"),
    }),
    ("Autonomie", {
        "TG_EVOLUTION": Setting(True, "true : évolution encadrée, le bot règle lui-même cassure et stops s'il réussit les "
                                "épreuves"),
        "TG_RAPPORT": Setting(True, "true : rapport quotidien à 00:30 UTC (sécurité, diagnostic), gardé et envoyé par "
                              "e-mail et WhatsApp"),
        "TG_AUTOCORRECTION": Setting(True, "true : le rapport applique seul les corrections sûres (veille du PC sur "
                                     "secteur : jamais)"),
        "TG_MISE_A_JOUR": Setting(True, "true : installe seules les Pull Requests fusionnées par le propriétaire "
                                  "(contrôles au vert)"),
        "TG_AUTO_DIAGNOSE_DAYS": Setting(7, "Auto-diagnostic tous les N jours (0 = désactivé)"),
        "TG_ANTICIPATION": Setting(True, "true : alerte quand une vente ou un achat sont probables à la prochaine clôture"),
        "TG_CLASSEMENT": Setting(True, "true : classement quotidien des cryptos par bénéfice (page Cryptos du panneau)"),
        "TG_FINANCE": Setting(True, "true : cœur d'intelligence financière (analyse consultative de chaque crypto à la "
                              "décision, prévisions de fréquence évaluées à 30 jours ; ne change aucune décision)"),
        "TG_KEEP_AWAKE": Setting(True, "true : l'ordinateur ne se met pas en veille tout seul pendant que le bot tourne"),
        "TG_HEARTBEAT_MIN": Setting(15, "Intervalle du battement de cœur dans le journal (minutes, 0 = off)"),
    }),
    ("Veille et noyau de savoir", {
        "TG_VEILLE": Setting(True, "true : annonces officielles Binance lues chaque jour (retrait = achats bloqués)"),
        "TG_VEILLE_IA": Setting(True, "true : rapport quotidien des IA (conseil seulement, clés dans .env)"),
        "TG_SAVOIR": Setting(True, "true : noyau de savoir (presse, moteurs de recherche, forums, réseau social, "
                             "tendances, avis des IA), jugé sur les cours réels"),
        "TG_SAVOIR_MINUTES": Setting(15, "Minutes entre deux lectures d'Internet par le noyau de savoir (15 au moins)"),
    }),
    ("IA en ligne (facultatives, payantes) : python trendguard_bot.py watch set-key claude", {
        "ANTHROPIC_API_KEY": Setting("", "Clé de Claude"),
        "OPENAI_API_KEY": Setting("", "Clé de GPT"),
        "GEMINI_API_KEY": Setting("", "Clé de Gemini"),
        "DEEPSEEK_API_KEY": Setting("", "Clé de DeepSeek"),
        "MISTRAL_API_KEY": Setting("", "Clé de Mistral"),
        "MOONSHOT_API_KEY": Setting("", "Clé de Kimi"),
        "PERPLEXITY_API_KEY": Setting("", "Clé de Perplexity (recherche web en direct)"),
        "XAI_API_KEY": Setting("", "Clé de Grok"),
        "VEILLE_MODEL_<IA>": Setting("", "Modèle d'une IA, si celui du bot n'est plus proposé (VEILLE_MODEL_GROK=grok-4)"),
        "TG_LLM_PRIX_<IA>": Setting("", "Prix d'une IA en USD par million de jetons, entrée/sortie "
                                    "(TG_LLM_PRIX_CLAUDE=4/20) ; sans prix, l'Atelier ne l'appelle jamais"),
        "TG_LLM_JETONS_JOUR": Setting(300_000, "Jetons permis par jour aux IA en ligne, toutes ensemble"),
        "TG_LLM_BUDGET_USD_JOUR": Setting(math.inf, "Dépense permise par jour en USD, pour les IA dont le prix est "
                                          "déclaré ; vide = pas de plafond"),
    }),
    ("IA de ce PC (gratuite, rien ne sort)", {
        "TG_LLM_LOCAL_URL": Setting("", "Adresse du modèle local (Ollama : http://127.0.0.1:11434/v1/chat/completions)"),
        "TG_LLM_LOCAL_MODEL": Setting("llama3.1", "Nom du modèle local"),
        "TG_LLM_LOCAL_RAPIDE": Setting("", "Second modèle local, plus rapide : il écrit les réponses de Rachelle et parle "
                                       "avec vous ; vide = le premier fait tout"),
        "TG_LLM_LOCAL_CONTEXT": Setting(4096, "Jetons qu'il lit (réglage « Context length » d'Ollama)"),
        "TG_VISION_MODEL": Setting("", "Modèle d'Ollama qui décrit les images de l'Atelier ; vide = leur texte seulement"),
        "TG_WHISPER_MODEL": Setting("small", "Modèle Whisper qui transcrit les audios et les vidéos"),
    }),
    ("Rachelle, Atelier et analyste", {
        "PANEL_ASSISTANT_IA": Setting(True, "Rachelle : true = elle consulte les IA (celle de ce PC et celles en ligne "
                                      "approuvées) ; false = réponses intégrées seulement"),
        "PANEL_ASSISTANT_MODEL": Setting("claude-sonnet-5-5", "Rachelle : modèle de Claude"),
        "TG_RACHELLE_WEB": Setting(True, "Rachelle : true = elle lit Wikipédia, arXiv et YouTube"),
        "TG_RACHELLE_IA_WEB": Setting(True, "Rachelle : true = Claude peut chercher sur le web pour elle"),
        "YOUTUBE_API_KEY": Setting("", "Clé YouTube Data v3 : page Vidéos, Rachelle et Atelier (commande « videos cle » ; "
                                   "aucune vidéo téléchargée)"),
        "OLLAMA_API_KEY": Setting("", "Clé gratuite d'un compte ollama.com : recherche web du bot (commande « toile cle »)"),
        "TG_MARGINALIA_KEY": Setting("", "Clé du moteur Marginalia ; vide = sa clé commune, souvent occupée"),
        "TG_ATELIER_ETUDE": Setting(True, "Atelier : true = un fichier ajouté qui parle de trading est étudié tout seul, "
                                    "sur secteur"),
        "TG_ATELIER_ENTRAINEMENT": Setting(True, "Atelier : true = le bot s'entraîne sur ce PC à retrouver ce qui répond à une "
                                           "question, avec un réseau de Google DeepMind (docs/ENTRAINEMENT.md)"),
        "TG_ATELIER_PARTAGE": Setting("sujets", "Atelier : ce qui part vers les IA en ligne, sujets (mots-clés seulement) "
                                      "ou rien", ("sujets", "rien")),
        "TG_ATELIER_BUDGET_USD_JOUR": Setting(1.0, "Atelier : dépense permise par jour pour les IA en ligne, en USD"),
        "TG_ANALYSTE_IA": Setting(False, "Analyste : true = son prompt complet est envoyé à une IA en ligne"),
        "TG_ANALYSTE_IA_APPELS": Setting(4, "Analyste : appels de l'IA par jour, au plus"),
    }),
    ("Courtiers, démonstration seulement : python trendguard_bot.py courtiers set-key mt5", {
        "MT5_LOGIN": Setting("", "MetaTrader 5 : numéro du compte démo"),
        "MT5_SERVER": Setting("", "MetaTrader 5 : serveur du compte démo (ex. MetaQuotes-Demo)"),
        "MT5_PASSWORD": Setting("", "MetaTrader 5 : mot de passe du compte démo"),
        "MT5_PATH": Setting("", "MetaTrader 5 : chemin de terminal64.exe, si plusieurs terminaux sont installés"),
        "ALPACA_API_KEY": Setting("", "Alpaca : clé du compte papier (Paper Trading)"),
        "ALPACA_API_SECRET": Setting("", "Alpaca : secret du compte papier"),
        "CCXT_<PLATEFORME>_KEY": Setting("", "Testnet d'une plateforme crypto : clé (ex. CCXT_BYBIT_KEY)"),
        "CCXT_<PLATEFORME>_SECRET": Setting("", "Testnet d'une plateforme crypto : secret"),
        "CCXT_<PLATEFORME>_PASSWORD": Setting("", "Testnet d'OKX ou de Coinbase Exchange : phrase secrète de la clé"),
    }),
    ("Alertes : python trendguard_bot.py alerts configurer", {
        "TELEGRAM_TOKEN": Setting("", "Token bot Telegram"),
        "TELEGRAM_CHAT_ID": Setting("", "Chat ID destination"),
        "ALERT_LEVEL": Setting("critical", "E-mail et WhatsApp : critical (alertes critiques) ou all (tout)",
                               ("critical", "all")),
        "SMTP_HOST": Setting("", "E-mail : serveur SMTP (ex. smtp.gmail.com)"),
        "SMTP_PORT": Setting(587, "E-mail : port (587 STARTTLS, 465 SSL)"),
        "SMTP_USER": Setting("", "E-mail : identifiant SMTP"),
        "SMTP_PASSWORD": Setting("", "E-mail : mot de passe (Gmail : mot de passe d'application)"),
        "ALERT_EMAIL_TO": Setting("", "E-mail : adresse qui reçoit les alertes"),
        "WHATSAPP_PROVIDER": Setting("callmebot", "WhatsApp : callmebot (gratuit) ou twilio", ("callmebot", "twilio")),
        "WHATSAPP_PHONE": Setting("", "WhatsApp : numéro international (+225…)"),
        "CALLMEBOT_APIKEY": Setting("", "WhatsApp CallMeBot : clé reçue de callmebot.com"),
        "TWILIO_ACCOUNT_SID": Setting("", "WhatsApp Twilio : Account SID"),
        "TWILIO_AUTH_TOKEN": Setting("", "WhatsApp Twilio : Auth Token"),
        "TWILIO_WHATSAPP_FROM": Setting("", "WhatsApp Twilio : numéro expéditeur"),
    }),
    ("Panneau", {
        "PANEL_HOST": Setting("127.0.0.1", "127.0.0.1 (ce PC) ou 0.0.0.0 (téléphone, mot de passe requis)"),
        "PANEL_PORT": Setting(8765, "Port web"),
        "PANEL_PASSWORD": Setting("", "Mot de passe (obligatoire avec PANEL_HOST=0.0.0.0) ; set-panel-password"),
        "PANEL_PUBLIC_URL": Setting("", "Serveur : adresse publique du panneau, chiffrée (https://bot.example.org) ; vide = "
                                    "fermé à Internet ; commande « trendguard internet »"),
        "PANEL_PUBLIC_PORT": Setting(8766, "Serveur : port, ouvert au serveur seul, où Caddy transmet l'adresse publique"),
        "PANEL_PUBLIC_HOST": Setting("127.0.0.1", "Hébergeur de conteneurs qui chiffre lui-même : 0.0.0.0 pour qu'il atteigne "
                                     "ce port ; sinon n'y touchez pas"),
    }),
    ("Serveur distant : posés au lancement par l'image Docker, pas dans .env (docs/SERVEUR.md)", {
        "TG_DOSSIER": Setting("", "Dossier des fichiers du bot (bases, journaux, .env) ; vide = à côté du programme"),
        "TG_SERVEUR": Setting(False, "true : le bot est sur un serveur, sans personne au clavier"),
        "TG_VERSION": Setting("", "Version du programme, écrite dans l'image (elle n'a pas de dépôt git)"),
    }),
    ("Fichiers et reprise", {
        "TG_DB_FILE": Setting("", "Base SQLite du bot ; vide, comme les suivantes = à côté du bot"),
        "TG_LOG_FILE": Setting("", "Fichier de log"),
        "TG_LOCK_FILE": Setting("", "Fichier de verrou (une seule instance)"),
        "TG_VEILLE_DB": Setting("", "Base de la veille (mémoire des IA et des annonces)"),
        "TG_SAVOIR_DB": Setting("", "Base du noyau de savoir (textes lus, avis des sources, reports d'achat)"),
        "TG_LLM_DB": Setting("", "Base des appels aux IA (modèle, jetons, coût ; jamais le texte)"),
        "TG_ALLOW_RECOVERY": Setting(False, "true : adopter les ordres du bot inconnus de la base (base perdue)"),
        "TG_HEALTH_MAX_AGE_SEC": Setting(600, "Âge max du dernier cycle réussi pour `health` (secondes)"),
    }),
)

BY_NAME: Dict[str, Setting] = {name: s for _family, rows in SETTINGS for name, s in rows.items()}
# Noms qui ne peuvent être que des réglages d'ici : un inconnu est une faute de frappe.
OURS = re.compile(r"(TG|PANEL|BINANCE|SMTP|TELEGRAM|WHATSAPP|TWILIO|CALLMEBOT|ALERT|MT5|ALPACA|CCXT|VEILLE)_")
# « VEILLE_MODEL_<IA> » décrit un réglage par IA : VEILLE_MODEL_GROK, VEILLE_MODEL_CLAUDE…
_FAMILIES = [(re.compile(re.sub(r"<\w+>", "[A-Z0-9]+", name)), s) for name, s in BY_NAME.items() if "<" in name]
# Ce que le bot lit à son démarrage, et là seulement (les autres familles servent au panneau et aux commandes). Sans ses
# clés : elles ne quittent jamais le .env.
OF_THE_BOT = tuple(name for family, rows in SETTINGS if family in (
    "Mode et argent réel", "Portefeuille et risque", "Argent fictif (paper)", "Votre pays et votre monnaie", "Autonomie",
    "Veille et noyau de savoir") for name in rows if name not in ("BINANCE_API_KEY", "BINANCE_API_SECRET"))


def setting(name: str) -> Optional[Setting]:
    """Le réglage de ce nom, ou None."""
    return BY_NAME.get(name) or next((s for pattern, s in _FAMILIES if pattern.fullmatch(name)), None)


def readable(s: Setting, raw: str) -> bool:
    """La valeur écrite se lit-elle comme le veut ce réglage ?"""
    if isinstance(s.default, bool):
        return v29.yes_no(raw) is not None
    if isinstance(s.default, (int, float)):
        try:
            (v29.read_whole if isinstance(s.default, int) else v29.read_number)(raw)
        except ValueError:
            return False
        return True
    return not s.choices or raw.strip().lower() in s.choices


def problems(env: Mapping[str, str]) -> List[str]:
    """Ce que le bot ne lit pas comme vous l'avez écrit : un nom inconnu (faute
    de frappe : réglage ignoré), une valeur illisible. Des noms seulement : une
    valeur peut être un secret."""
    out = []
    for name in sorted(env):
        s = setting(name)
        if s is None:
            if OURS.match(name):
                out.append(f"{name} : nom inconnu, réglage ignoré (faute de frappe ?)")
        elif (env[name] or "").strip() and not readable(s, env[name]):
            out.append(f"{name} : valeur illisible" + (f" (choix : {', '.join(s.choices)})" if s.choices else ""))
    return out


def spending_limit(env: Mapping[str, str], name: str, default: Optional[str]) -> Optional[Decimal]:
    """Un plafond des IA lu dans l'environnement ; illisible : 0 (on n'appelle
    plus, plutôt que d'ignorer un plafond mal écrit)."""
    raw = env.get(name) or default
    if raw is None:
        return None
    try:
        return max(Decimal(f"{v29.read_number(raw):.12g}"), Decimal(0))
    except ValueError:
        return Decimal(0)


def value(name: str, raw: Optional[str]) -> Any:
    """La valeur que ce texte donne à un réglage du bot, la même pour « 0.4 »
    et « 0,40 », « oui » et « true » ; vide : celle par défaut ; illisible : le
    texte lui-même."""
    s, text = BY_NAME[name], (raw or "").strip()
    if name == "TG_UNIVERSE":
        return sorted({x.strip().upper() for x in text.split(",") if x.strip()} or LIVE_UNIVERSE_DEFAULT)
    if not text or not readable(s, text):
        return text or s.default
    if isinstance(s.default, bool):
        return v29.yes_no(text)
    if isinstance(s.default, (int, float)):
        return v29.read_number(text)
    return text.lower() if s.choices else text


def applied(env: Mapping[str, str]) -> Dict[str, Any]:
    """Les réglages du bot, lus dans l'environnement d'un programme ou dans le
    fichier .env. Le bot garde les siens dans son état : lui seul sait ce qu'il
    applique."""
    return {name: value(name, env.get(name)) for name in OF_THE_BOT}


def as_applied(gcfg: GuardConfig, state: Optional[Mapping[str, Any]]) -> GuardConfig:
    """La configuration, avec les cryptos que le bot suit vraiment : celles
    gardées dans son état (`applied`), dans l'ordre du fichier .env puis les
    autres. Il ne relit ce fichier qu'après ARRÊTER puis AUTO : d'ici là, un
    programme qui s'y fierait montrerait 21 cryptos quand le bot en suit 46
    (24/12/2026). État illisible ou qui n'en dit rien : celles du fichier."""
    kept = ((state or {}).get("reglages") or {}).get("TG_UNIVERSE")
    if not isinstance(kept, list) or not kept:
        return gcfg
    used = [str(a).upper() for a in kept]
    known = [a for a in gcfg.universe if a.upper() in used]
    return dataclasses.replace(gcfg, universe=(*known, *(a for a in used if a not in {k.upper() for k in known})))


def late(used: Mapping[str, Any], wanted: Mapping[str, Any]) -> List[str]:
    """Les réglages appliqués qui ne sont pas ceux demandés :
    « TG_PAPER_CAPITAL (200 au lieu de 500) »."""
    def told(v: Any) -> str:
        if isinstance(v, bool):
            return "oui" if v else "non"
        if isinstance(v, (int, float)):
            return fr(v, ",.10g")
        return f"{len(v)} cryptos" if isinstance(v, list) else str(v) or "vide"

    out = []
    for name in OF_THE_BOT:
        if name in used and used[name] != wanted[name]:
            now, then = told(used[name]), told(wanted[name])
            out.append(f"{name} ({now} au lieu de {then})" if now != then else name)
    return out


def show() -> int:
    """Commande `docs` : les réglages, famille par famille, avec leur valeur
    par défaut telle qu'elle s'écrit dans `.env`."""
    for family, rows in SETTINGS:
        print(f"\n{family}")
        for name, s in rows.items():
            d = (str(s.default).lower() if isinstance(s.default, bool)
                 else f"{s.default:g}" if isinstance(s.default, float) else str(s.default))
            print(f"  {name:<28} {s.text}" + ("" if d in ("", "inf") else f" [{d}]"))
    return 0
