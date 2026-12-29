"""Configuration de TrendGuard : variables d'environnement, fichier .env, journal.

Partie du bot TrendGuard (paquet trendguard, point d'entrée : trendguard_bot.py).
"""
from __future__ import annotations

import dataclasses
import hashlib
import logging
import os
import re
import time
from dataclasses import dataclass
from logging.handlers import RotatingFileHandler
from typing import Callable, Dict, Mapping, Optional, Set, Tuple

import v29

from . import autonomy
from . import trend_strategy as ts

DAY_MS = 86_400_000

# Actifs du backtest encore cotés en USDT sur Binance (XMR, FTT, EOS exclus).
LIVE_UNIVERSE_DEFAULT: Tuple[str, ...] = (
    "BTC", "ETH", "BNB", "XRP", "ADA", "DOGE", "TRX", "LINK", "LTC", "BCH",
    "XLM", "ETC", "ZEC", "DASH", "NEO", "XTZ", "ALGO", "DOT", "UNI", "AAVE",
    "ICP")


# Le réglage du capital du bot, un par compte : préparer le Live ne change
# rien à la Démo, et la Démo ne décide jamais d'une somme réelle.
ACCOUNT_NAMES = {"paper": "Démo", "live": "Live"}      # RUN_MODE, avec les mots de la page « Comptes »
BOT_CAPITAL = {"paper": "TG_PAPER_MAX_CAPITAL", "live": "TG_MAX_CAPITAL"}
# À côté du verrou du bot : un nouvel essai Démo est demandé, à la même somme
# (écrit par comptes.py, lu une fois par bot.py à son démarrage).
NEW_TRIAL = ".recommencer"
# Les deux verrous de l'argent réel : votre signature, écrite à la main dans
# `.env`. Aucun programme du bot ne les écrit (set_env_vars le refuse).
BY_HAND = ("ENABLE_LIVE_TRADING", "LIVE_TRADING_CONFIRMATION")


class BadSettings(ValueError):
    """Un réglage du .env illisible ou interdit : rien ne démarre, et le
    message dit lequel, sans répéter sa valeur (ce peut être un secret)."""


@dataclass(frozen=True)
class GuardConfig:
    run_mode: str = "paper"
    quote: str = "USDT"
    universe: Tuple[str, ...] = LIVE_UNIVERSE_DEFAULT
    params: ts.TrendParams = ts.TrendParams()
    catastrophe_atr: float = 1.0        # stop exchange = stop clôture - k × vol
    stop_raise_min_pct: float = 0.01    # seuil de remontée du stop exchange
    decision_delay_sec: int = 120       # attente après 00:00 UTC
    loop_interval_sec: int = 60
    ohlcv_limit: int = 1000
    kill_drawdown: float = 0.40
    # Arrêt d'urgence : reprise automatique et prudente après N jours si le
    # marché est redevenu haussier (0 = seulement par la commande resume).
    kill_resume_days: int = 60
    # Palier de risque (evolution.py) : risque par achat que le bot peut
    # choisir lui-même, au plus le double de TG_RISK_PCT et jamais plus de 2 %.
    risk_max_pct: float = 0.02
    heartbeat_min: int = 15
    clock_resync_min: int = 60          # bot remis à l'heure de Binance
    auto_diagnose_days: int = 7         # 0 = désactivé
    # Veille (market_watch.py) : désactivée par défaut dans le code (tests,
    # rejeu hors ligne), activée par l'environnement (TG_VEILLE=true).
    watch: bool = False                 # annonces officielles → veto d'achat
    watch_ai: bool = False              # rapport quotidien des IA (conseil)
    # Classement des cryptos par bénéfice de la stratégie (affiché dans la
    # page Cryptos du panneau) ; activé par l'environnement.
    rank_cryptos: bool = False
    # Alertes d'anticipation (vente ou achat probables à la prochaine
    # clôture) ; activées par l'environnement.
    anticipation_alerts: bool = False
    # Évolution encadrée (evolution.py) : le bot règle lui-même cassure,
    # stops et lecture du marché s'il réussit les épreuves ; activée par
    # l'environnement.
    evolution: bool = False
    # Rapport quotidien (report.py) : sécurité et diagnostic à 00:30 UTC ;
    # activé par l'environnement.
    daily_report: bool = False
    # Maintenance autonome (maintenance.py), au début du rapport : corrections
    # sûres et mises à jour validées par le propriétaire ; activées par
    # l'environnement.
    auto_fix: bool = False
    auto_update: bool = False
    watch_db: str = ""
    # Noyau de savoir (savoir.py, collecte.py) : une lecture d'Internet toutes
    # les savoir_minutes, sources jugées sur les cours réels ; ne peut que
    # reporter un achat. Activé par l'environnement.
    savoir: bool = False
    savoir_minutes: int = 15
    savoir_db: str = ""
    # Bot libre (libre.py) : second portefeuille fictif, sans épreuves, à côté
    # du bot principal ; activé par l'environnement.
    libre: bool = False
    # Le capital du bot dans le compte en service (0 = tout le compte) : Démo,
    # TG_PAPER_MAX_CAPITAL ; Live, TG_MAX_CAPITAL (comptes.py).
    max_capital: float = 0.0
    live_capital: float = 0.0           # celui du compte Live, connu aussi en Démo (verify)
    # Palier du réel (deploiement.py) : changé seulement par vous ; le bot ne
    # monte jamais seul d'un palier. « production » dans le code (essais),
    # « controle » par défaut dans l'environnement (TG_PALIER_REEL).
    live_stage: str = "production"
    keep_awake: bool = False            # anti-veille (activé par l'environnement)
    max_spread: float = 0.005           # ruse : carnet anormal → achat différé
    entry_retry_hours: float = 6.0      # achat différé : nouveaux essais pendant 6 h
    allow_recovery: bool = False        # adopter les ordres du bot inconnus
    paper_capital: float = 10_000.0
    # Exécution paper au plus près du réel (realisme.py) : carnet d'ordres,
    # frais, règles de la paire, stops à la minute. Désactivée dans le code
    # (essais, rejeu : la parité avec le backtest reste exacte), activée par
    # l'environnement (TG_PAPER_REEL=true).
    paper_reel: bool = False
    paper_fee: float = 0.001
    paper_fee_bnb: bool = False
    # Votre profil (profil.py) : pays et fuseau horaire.
    pays: str = "CI"
    fuseau: str = ""
    # Capital dans votre monnaie (devise.py) : USDT dans le code (aucune
    # conversion) ; dans l'environnement (TG_DEVISE), celle de votre pays.
    devise: str = "USDT"
    frais_change: float = 0.02
    impot_plus_values: float = 0.0
    enable_live_trading: bool = False
    live_confirmation: str = ""
    binance_testnet: bool = False
    db_file: str = ""
    log_file: str = ""
    lock_file: str = ""
    # Cœur d'intelligence financière (finance.py) : analyse consultative de
    # chaque crypto à la décision ; activé par l'environnement.
    finance: bool = False
    # Porte du réel (chantiers.py) : toujours appliquée hors essais (aucune
    # variable ne la désactive) ; fermée, aucun achat réel.
    release_gate: bool = False
    # Moteur de risque (moteur_risque.py) : évaluation avant et après les
    # achats ; sans évaluation valide du jour, aucun achat. Toujours appliqué
    # hors essais (aucune variable ne le désactive).
    risk_engine: bool = False

    def __post_init__(self):
        if self.run_mode not in ("paper", "live"):
            raise ValueError("RUN_MODE doit être paper ou live.")
        if self.run_mode == "live":
            if not self.enable_live_trading:
                raise ValueError("LIVE refusé: ENABLE_LIVE_TRADING=true requis.")
            if self.live_confirmation != "I_UNDERSTAND_RISK":
                raise ValueError("LIVE refusé: LIVE_TRADING_CONFIRMATION requis.")
        if "BTC" not in self.universe:
            raise ValueError("BTC doit faire partie de l'univers (régime).")
        if self.live_capital < 0:
            raise ValueError("TG_MAX_CAPITAL doit être >= 0.")
        if self.max_capital < 0:
            raise ValueError(f"{BOT_CAPITAL[self.run_mode]} doit être >= 0.")
        if self.paper_capital <= 0:
            raise ValueError("TG_PAPER_CAPITAL doit être > 0 (USDT fictifs).")
        if self.live_stage not in ("controle", "limite", "production"):
            raise ValueError("TG_PALIER_REEL doit être controle, limite ou production.")
        if not (0 < self.kill_drawdown < 1):
            raise ValueError("TG_KILL_DRAWDOWN doit être dans ]0, 1[.")
        if self.kill_resume_days < 0:
            raise ValueError("TG_KILL_RESUME_DAYS doit être >= 0.")
        if not (0 < self.risk_max_pct <= 0.02):
            raise ValueError("TG_RISK_MAX_PCT doit être dans ]0, 0.02] (2 % au plus).")
        if self.catastrophe_atr <= 0:
            raise ValueError("catastrophe_atr > 0 requis.")
        if not (0 < self.max_spread < 0.2):
            raise ValueError("TG_MAX_SPREAD doit être dans ]0, 0.2[.")
        if self.entry_retry_hours < 0:
            raise ValueError("TG_ENTRY_RETRY_HOURS doit être >= 0.")
        if self.savoir_minutes < 15:
            raise ValueError("TG_SAVOIR_MINUTES doit être >= 15 (sources publiques ménagées).")
        if not (0 <= self.paper_fee < 0.01):
            raise ValueError("TG_PAPER_FRAIS doit être dans [0, 0.01[ (0.001 = 0,1 %).")
        from . import devise, profil
        if self.devise not in devise.codes():
            raise ValueError("TG_DEVISE : monnaie inconnue ; possibles : " + ", ".join(devise.codes()) + ".")
        if not re.fullmatch(r"[A-Z]{2}", self.pays):
            raise ValueError("TG_PAYS : votre pays en deux lettres (ex. CI, FR, NG, US).")
        if self.fuseau and not profil.valid_tz(self.fuseau):
            raise ValueError("TG_FUSEAU : fuseau horaire inconnu (ex. Africa/Abidjan, Europe/Paris).")
        if not (0 <= self.frais_change < 0.2):
            raise ValueError("TG_FRAIS_CHANGE doit être dans [0, 0.2[ (0.02 = 2 %).")
        if not (0 <= self.impot_plus_values < 1):
            raise ValueError("TG_IMPOT_PLUS_VALUES doit être dans [0, 1[ (0.15 = 15 %).")
        self.params.validate()
        for name, default in (
                ("db_file", os.path.join(v29.FILES_DIR, f"trendguard_{self.run_mode}.db")),
                ("log_file", os.path.join(v29.FILES_DIR, f"trendguard_{self.run_mode}.log")),
                ("lock_file", os.path.join(v29.FILES_DIR, f"trendguard_{self.run_mode}.lock"))):
            if not getattr(self, name):
                object.__setattr__(self, name, default)

    @property
    def stop_file(self) -> str:
        """Demande d'arrêt déposée par le panneau de contrôle, à côté du
        verrou (fonctionne pareil sous Windows, Linux et macOS)."""
        return autonomy.sidecar(self.lock_file, ".stop")

    @property
    def alive_file(self) -> str:
        """Signe de vie du bot, surveillé par le superviseur."""
        return autonomy.sidecar(self.lock_file, ".alive")


def parse_dd_throttle(raw: str) -> Tuple[Tuple[float, float], ...]:
    """'0.10:0.5,0.20:0.25' → ((0.10, 0.5), (0.20, 0.25)) ; vide → ()."""
    out = []
    for part in (raw or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            thr, mult = map(float, part.split(":"))
        except ValueError:
            raise ValueError("TG_DD_THROTTLE : format illisible (baisse:multiplicateur, ex. 0.10:0.5).") from None
        if not (0 < thr < 1 and 0 < mult <= 1):
            raise ValueError("TG_DD_THROTTLE : la baisse doit être dans ]0, 1[ et le multiplicateur dans ]0, 1] "
                             "(ex. 0.10:0.5).")
        out.append((thr, mult))
    return tuple(sorted(out))


def _default_currency() -> str:
    """La monnaie de votre pays (TG_PAYS), quand TG_DEVISE n'est pas réglée."""
    from . import profil
    return profil.display_currency(v29._env_s("TG_PAYS", "CI").upper())


def _limit(name: str, default: float, top: Optional[float] = None) -> float:
    """Une limite de votre argent. Illisible, elle n'est jamais remplacée par
    la valeur par défaut, qui peut être bien plus large (TG_MAX_CAPITAL : 0,
    tout le compte) : le bot refuse de démarrer. `top` : le plus haut permis
    pour une part du capital ; « 6 » écrit pour 6 % ne limiterait plus rien."""
    raw = os.environ.get(name, "")
    if not raw.strip():
        return default
    try:
        v = v29.read_number(raw)
    except ValueError:
        raise ValueError(f"{name} : nombre illisible (un nombre seul, ex. {default}).") from None
    if top is not None and not 0 < v <= top:
        raise ValueError(f"{name} doit être dans ]0, {top}] ({default} = {default * 100:g} % du capital).")
    return v


def _whole_limit(name: str, default: int, least: int = 0) -> int:
    """Une limite en nombre entier (positions, jours), `least` au moins."""
    raw = os.environ.get(name, "")
    try:
        v = v29.read_whole(raw) if raw.strip() else default
    except ValueError:
        raise ValueError(f"{name} : un nombre entier est attendu (ex. {default}).") from None
    if v < least:
        raise ValueError(f"{name} doit être >= {least}.")
    return v


def _testnet(run_mode: str) -> bool:
    """Testnet ou vraie plateforme ? En mode réel, un mot inconnu n'est
    jamais deviné : ce serait de l'argent réel par erreur."""
    raw = v29._env_s("BINANCE_TESTNET", "")
    if run_mode == "live" and raw and v29.yes_no(raw) is None:
        raise ValueError("BINANCE_TESTNET : mot illisible ; écrivez true (testnet) ou false (argent réel).")
    return v29._env_b("BINANCE_TESTNET", False)


def load_guard_config_from_env() -> GuardConfig:
    """Configuration du bot lue dans l'environnement (.env) ; chaque variable
    est décrite dans reglages.py. Par défaut : paper, 1 % de risque par achat
    (2 % au plus si l'analyse du bot le justifie), 6 % cumulé, 8 positions,
    arrêt d'urgence à −40 % levé seul après 60 jours si le marché est redevenu
    haussier. Un réglage illisible ou interdit : BadSettings."""
    try:
        return _read_config()
    except ValueError as e:
        raise BadSettings(str(e)) from None


def _read_config() -> GuardConfig:
    uni = tuple(a.strip().upper() for a in
                v29._env_s("TG_UNIVERSE", ",".join(LIVE_UNIVERSE_DEFAULT)).split(",")
                if a.strip())
    params = dataclasses.replace(
        ts.TrendParams(),
        risk_pct=_limit("TG_RISK_PCT", 0.01, 0.02),
        max_positions=_whole_limit("TG_MAX_POSITIONS", 8, 1),
        max_total_risk=_limit("TG_MAX_TOTAL_RISK", 0.06, 0.5),
        dd_throttle=parse_dd_throttle(v29._env_s("TG_DD_THROTTLE", "")))
    if params.max_total_risk < params.risk_pct:
        raise ValueError("TG_MAX_TOTAL_RISK doit valoir au moins TG_RISK_PCT : sinon, aucun achat n'est possible.")
    run_mode = v29._env_s("RUN_MODE", "paper").lower()
    real = _limit("TG_MAX_CAPITAL", 0.0)                  # lu dans les deux modes : illisible, rien ne démarre
    return GuardConfig(
        run_mode=run_mode,
        universe=uni, params=params,
        kill_drawdown=_limit("TG_KILL_DRAWDOWN", 0.40),
        kill_resume_days=_whole_limit("TG_KILL_RESUME_DAYS", 60),
        risk_max_pct=_limit("TG_RISK_MAX_PCT", 0.02),
        heartbeat_min=v29._env_i("TG_HEARTBEAT_MIN", 15),
        auto_diagnose_days=v29._env_i("TG_AUTO_DIAGNOSE_DAYS", 7),
        watch=v29._env_b("TG_VEILLE", True),
        watch_ai=v29._env_b("TG_VEILLE_IA", True),
        rank_cryptos=v29._env_b("TG_CLASSEMENT", True),
        anticipation_alerts=v29._env_b("TG_ANTICIPATION", True),
        evolution=v29._env_b("TG_EVOLUTION", True),
        daily_report=v29._env_b("TG_RAPPORT", True),
        auto_fix=v29._env_b("TG_AUTOCORRECTION", True),
        auto_update=v29._env_b("TG_MISE_A_JOUR", True),
        watch_db=v29._env_s("TG_VEILLE_DB", os.path.join(v29.FILES_DIR, "trendguard_veille.db")),
        savoir=v29._env_b("TG_SAVOIR", True),
        savoir_minutes=v29._env_i("TG_SAVOIR_MINUTES", 15),
        finance=v29._env_b("TG_FINANCE", True),
        libre=v29._env_b("TG_BOT_LIBRE", True),
        savoir_db=v29._env_s("TG_SAVOIR_DB", os.path.join(v29.FILES_DIR, "trendguard_savoir.db")),
        max_capital=real if run_mode == "live" else _limit("TG_PAPER_MAX_CAPITAL", 0.0), live_capital=real,
        live_stage=v29._env_s("TG_PALIER_REEL", "controle").lower(),
        keep_awake=v29._env_b("TG_KEEP_AWAKE", True),
        max_spread=v29._env_f("TG_MAX_SPREAD", 0.005),
        entry_retry_hours=v29._env_f("TG_ENTRY_RETRY_HOURS", 6.0),
        allow_recovery=v29._env_b("TG_ALLOW_RECOVERY", False),
        paper_capital=v29._env_f("TG_PAPER_CAPITAL", 10_000.0),
        paper_reel=v29._env_b("TG_PAPER_REEL", True),
        paper_fee=v29._env_f("TG_PAPER_FRAIS", 0.001),
        paper_fee_bnb=v29._env_b("TG_PAPER_FRAIS_BNB", False),
        pays=v29._env_s("TG_PAYS", "CI").upper(),
        fuseau=v29._env_s("TG_FUSEAU", ""),
        devise=v29._env_s("TG_DEVISE", _default_currency()).upper(),
        frais_change=v29._env_f("TG_FRAIS_CHANGE", 0.02),
        impot_plus_values=v29._env_f("TG_IMPOT_PLUS_VALUES", 0.0),
        enable_live_trading=v29.live_switch(),
        live_confirmation=v29._env_s("LIVE_TRADING_CONFIRMATION", ""),
        binance_testnet=_testnet(run_mode),
        db_file=v29._env_s("TG_DB_FILE", ""),
        log_file=v29._env_s("TG_LOG_FILE", ""),
        lock_file=v29._env_s("TG_LOCK_FILE", ""),
        release_gate=True, risk_engine=True)


class ExchangeTimeFormatter(logging.Formatter):
    """Horodatage des journaux à l'heure de Binance (heure du PC corrigée
    de l'écart mesuré par v29.sync_exchange_clock), millisecondes
    comprises."""

    def formatTime(self, record, datefmt=None):
        t = record.created + v29.clock_offset_ms() / 1000
        s = time.strftime(datefmt or self.default_time_format, time.localtime(t))
        if not datefmt:
            s = self.default_msec_format % (s, int((t % 1) * 1000))
        return s


def build_guard_logger(log_file: str) -> logging.Logger:
    lg = logging.getLogger("trendguard")
    lg.handlers.clear()
    lg.setLevel(logging.INFO)
    fmt = ExchangeTimeFormatter("%(asctime)s [%(levelname)s] %(message)s")
    fh = RotatingFileHandler(log_file, maxBytes=10_000_000, backupCount=5,
                             encoding="utf-8")
    fh.setFormatter(fmt)
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    lg.addHandler(fh)
    lg.addHandler(sh)
    lg.propagate = False
    return lg


# Le .env lu par le bot (v29 : load_dotenv depuis le dossier du projet), et
# non celui du dossier courant : lancé d'ailleurs, set-keys écrirait des
# clés que le bot ne lirait jamais.
ENV_FILE = os.path.join(v29.FILES_DIR, ".env")


def file_settings(path: Optional[str] = None) -> Optional[Dict[str, str]]:
    """Le fichier .env tel qu'il est écrit maintenant : ce programme, lui, garde
    les réglages lus à son lancement. None s'il n'y en a pas (Docker les donne
    au lancement) ou s'il ne se lit pas."""
    try:
        from dotenv import dotenv_values

        with open(path or ENV_FILE, encoding="utf-8") as fh:
            return {k: v or "" for k, v in dotenv_values(stream=fh).items()}
    except (ImportError, OSError, ValueError):
        return None


def setting_now(name: str, env: Optional[Mapping[str, str]] = None) -> str:
    """Un réglage tel qu'il est écrit maintenant dans .env (une clé vient
    peut-être d'y être saisie), sinon celui du lancement ; "" s'il manque.
    `env` : des réglages donnés à part (essais), lus seuls."""
    if env is not None:
        return str(env.get(name) or "").strip()
    return ((file_settings() or {}).get(name) or os.environ.get(name) or "").strip()


# Empreintes SHA-256 (irréversibles) des clés Binance exposées, montrées dans
# une conversation ou une capture : le bot refuse de les enregistrer, et le
# centre de sécurité signale celle qui serait encore en service. Aucune clé
# dans ce fichier, privé tout de même (.gitignore).
EXPOSED_FILE = os.path.join(v29.FILES_DIR, "trendguard.cles_exposees.json")


def exposed_fingerprints(path: Optional[str] = None) -> Set[str]:
    """Empreintes des clés exposées connues (vide si le fichier manque).
    Illisible : OSError ou ValueError, jamais « aucune clé exposée »."""
    data = autonomy.read_strict(path or EXPOSED_FILE)
    return {h for h in data.get("sha256", []) if isinstance(h, str) and len(h) == 64}


def is_exposed(value: str, path: Optional[str] = None) -> bool:
    """Cette clé (ou ce secret) a-t-elle été exposée ? Comparée par empreinte,
    jamais en clair."""
    v = (value or "").strip().strip("'\"")
    return bool(v) and hashlib.sha256(v.encode()).hexdigest() in exposed_fingerprints(path)


def any_exposed(*values: str) -> Optional[bool]:
    """L'une de ces clés a-t-elle été exposée ? None : la liste des clés
    exposées est illisible, on ne peut pas savoir."""
    try:
        return any(is_exposed(v) for v in values)
    except (OSError, ValueError):
        return None


def why_unsafe(*values: str) -> str:
    """Pourquoi refuser une clé que l'on vient de saisir, ou "" : montrée dans
    une conversation, ou impossible de le savoir."""
    seen = any_exposed(*values)
    if seen is None:
        return f"la liste des clés exposées ({os.path.basename(EXPOSED_FILE)}) est illisible, impossible de vérifier"
    return "elle a été montrée dans une conversation, elle n'est plus sûre. Créez-en une neuve" if seen else ""


def set_env_vars(path: str, values: Dict[str, str]) -> None:
    """Écrit chaque NOM=valeur dans le fichier .env (remplace la ligne active
    existante, sinon ajoute), toutes d'un coup : une coupure de courant laisse
    l'ancien fichier entier ou le nouveau, jamais une clé sans son secret ni
    un .env vide. Fichier lisible par son seul propriétaire. Les verrous de
    l'argent réel (`BY_HAND`) sont refusés : vous seul les écrivez."""
    if set(values) & set(BY_HAND):
        raise PermissionError("Les verrous de l'argent réel s'écrivent à la main dans .env, jamais par un programme.")
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    out, left = [], dict(values)
    for line in lines:
        name = line.split("=", 1)[0].strip()
        if name not in values or line.lstrip().startswith("#"):
            out.append(line)
        elif name in left:
            out.append(f"{name}={left.pop(name)}")
    out += [f"{name}={value}" for name, value in left.items()]
    autonomy.write_text(path, "\n".join(out) + "\n", private=True)


def fixed_at_launch(name: str) -> bool:
    """Ce réglage a-t-il été donné au lancement (Docker, terminal), et non par
    `.env` ? L'écrire dans ce fichier ne changerait rien."""
    return bool(os.environ.get(name)) and name not in v29.DOTENV_KEYS


def change_settings(values: Dict[str, str], path: str = "") -> None:
    """Écrit des réglages dans `.env` et les donne aussi à ce programme, comme
    s'il venait de lire le fichier : ceux qu'il lance ensuite le relisent
    (autonomy.child_env), et le rapport ne dit pas qu'il est en retard."""
    set_env_vars(path or ENV_FILE, values)
    os.environ.update(values)
    v29.DOTENV_KEYS = v29.DOTENV_KEYS | frozenset(values)


def enter_key(name: str, asked: str, site: str, check: Callable[[str], str], ask: Optional[Callable[[str], str]] = None,
              env_path: str = "", say: Callable[[str], None] = print) -> bool:
    """Saisie masquée de la clé d'un site : essayée auprès de lui, puis rangée
    dans .env sous `name`. Refusée, rien n'est écrit. `check` rend "" si la clé
    marche, sinon pourquoi. Rend True quand elle est rangée."""
    import getpass
    key = (ask or getpass.getpass)(asked).strip()
    if not key:
        say("Aucune clé saisie : rien n'a changé.")
        return False
    why = why_unsafe(key)
    if why:
        say(f"Clé refusée : {why}. Rien n'a été écrit.")
        return False
    say(f"Vérification auprès de {site}…")
    why = check(key)
    if why:
        say(f"Clé non gardée : {why}")
        return False
    set_env_vars(env_path or os.path.join(v29.FILES_DIR, ".env"), {name: key})
    return True
