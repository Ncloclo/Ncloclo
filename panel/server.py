"""Serveur du panneau de contrôle (bibliothèque standard Python : Windows,
Linux, macOS, sans dépendance).

Sécurité :
- par défaut, écoute sur 127.0.0.1 : seul ce PC y accède (sur un serveur, votre
  tunnel SSH) ;
- accès depuis un téléphone (--host 0.0.0.0) ou par l'adresse publique d'un
  serveur (PANEL_PUBLIC_URL) : mot de passe obligatoire (PANEL_PASSWORD),
  session par cookie HttpOnly ; ce que permet chaque entrée : entrees.py ;
- une page web tierce ne peut rien déclencher : les actions (POST) exigent
  un en-tête propre au panneau et une origine identique ; l'en-tête Host est
  contrôlé (attaque par « DNS rebinding ») ;
- fichiers servis uniquement depuis panel/static ; en-têtes de sécurité
  stricts (CSP, nosniff, pas d'intégration dans un cadre).
"""

from __future__ import annotations

import collections
import hmac
import json
import math
import mimetypes
import os
import secrets
import signal
import socket
import sys
import threading
import time
import webbrowser
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple
from urllib.parse import parse_qs, urlparse

import v29
from trendguard import (
    acceptation,
    acces,
    anticipation,
    assimilation,
    autonomy,
    autorisation,
    cadence,
    chantiers,
    controle,
    cyber,
    deploiement,
    documents,
    etude,
    evolution,
    expert,
    learning,
    memoire,
    modeles,
    monde,
    objectifs,
    reglages,
    report,
    serveur,
    systeme,
    uptime,
)
from trendguard import market_watch as mw
from trendguard.commun import strict_json
from trendguard.config import BadSettings
from trendguard.systeme import UnreadableState, known_state
from trendguard.texte import fr

from . import entrees, interface, presse
from .assistant import Assistant
from .atelier import AtelierRoutes, drop_received
from .bureau import Desk
from .comptes import Accounts
from .conseiller import Advisor
from .consultation import AIHelper
from .control import BotControl
from .data import BotData, _ts
from .demo import DemoControl, DemoData, DemoMarket, DemoNews, demo_report
from .demo_comptes import DemoAccounts
from .demo_equipe import DemoAuto
from .demo_plateforme import DemoPlatform
from .dialogue import Dialogue
from .editeur import Editor
from .entrees import LOOPBACK, Door
from .equipe import Auto
from .market import INTERVALS, Market
from .news import NewsHub
from .niveaux import rule_levels
from .orchestre import Orchestra
from .plateforme import Platform
from .security import SecurityCenter
from .videos import VideoDesk, demo_desk

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
CODE = "/api/atelier/file?"           # le contenu d'un fichier du code se montre tel quel
SESSION_DAYS = 30
LOGIN_MAX_FAILS = 5         # essais ratés tolérés par adresse…
LOGIN_WINDOW_SEC = 600      # … sur 10 minutes,
LOGIN_LOCK_SEC = 300        # puis 5 minutes de blocage
CHAT_PER_MINUTE = 20        # questions à l'assistant (coût d'une IA éventuelle)
WARM_SEC = 60               # cours relus d'avance toutes les minutes…
WARM_CANDLES_EVERY = 4      # … et bougies des pages toutes les quatre minutes
MAX_BODY = 32_000           # octets acceptés dans le corps d'une requête
MAX_DISCARD = 1_000_000     # corps démesuré : lu sans être gardé jusqu'à 1 Mo, puis refusé
STRATEGY_DAYS = 500         # bougies journalières de la règle du bot (graphique détaillé)
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
       "img-src 'self' data: https://i.ytimg.com; frame-src https://www.youtube-nocookie.com; connect-src 'self'; manifest-src 'self'; worker-src 'self'; "
       "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".html": "text/html; charset=utf-8", ".svg": "image/svg+xml",
         ".webmanifest": "application/manifest+json", ".json": "application/json"}


def shown_peak(equity: Optional[float], peak: Optional[float]) -> Optional[float]:
    """Plus haut affiché. Celui du bot est relevé aux clôtures, comme son
    arrêt d'urgence : entre deux clôtures, il n'est jamais montré sous le
    capital en direct."""
    top = max(float(peak or 0.0), float(equity or 0.0))
    return round(top, 2) if top else None


def drawdown_pct(equity: Optional[float], peak: Optional[float]) -> Optional[float]:
    """Baisse du capital depuis son plus haut, en %. Au-dessus du dernier plus
    haut relevé (il l'est à chaque décision), c'est le nouveau plus haut : 0."""
    return round(min(0.0, (equity / peak - 1) * 100), 2) if equity and peak else None


def chart_window(entry_date: Any, now: Optional[float] = None) -> Tuple[str, int]:
    """Intervalle et nombre de bougies du graphique d'une position, pour que
    son achat reste visible (même règle que gridInterval, static/js/charts.js)."""
    t = _ts(entry_date)
    age = max(0.0, ((time.time() if now is None else now) - t) / 3600) if t else 0.0
    if age <= 60:
        return "1h", 72
    if age <= 24 * 12:
        return "4h", min(500, math.ceil(age / 4) + 30)
    return "1d", min(500, math.ceil(age / 24) + 20)


def lan_ips() -> List[str]:
    """Adresse du PC sur le réseau local (pour ouvrir le panneau depuis un
    téléphone connecté au même Wi-Fi). Aucun paquet n'est envoyé."""
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    return sorted(ip for ip in ips if not ip.startswith("127."))


class PanelApp(SecurityCenter, AtelierRoutes):
    def __init__(self, gcfg: Any, data: Any, market: Any, control: Any, hub: Any = None,
                 demo: bool = False, password: str = "", loopback: bool = True,
                 lan_urls: Optional[List[str]] = None, news: Any = None,
                 assistant: Any = None, library: Any = None, editor: Any = None, runner: Any = None,
                 advisor: Any = None, studies: Any = None, videos: Any = None):
        self.g = gcfg
        self.data, self.market, self.control, self.hub = data, market, control, hub
        self.news, self.press = news, presse.Reader()
        self.assistant = assistant or Assistant()
        self.library, self.editor = library, editor          # Atelier (absent en démonstration)
        self.runner = runner                                  # apprentissage continu, lancé par main()
        self.advisor = advisor                                # conseiller de l'Atelier
        self.studies = studies                                # agents d'étude de l'Atelier (trendguard/etude.py)
        self.videos = videos or (demo_desk() if demo else VideoDesk())      # page « Vidéos » (YouTube, avec votre clé)
        self.accounts = DemoAccounts(self) if demo else Accounts(self)      # page « Comptes » : Démo, Live, capital du bot
        self.trading = DemoPlatform(self) if demo else Platform(self)       # page « Trading manuel » (argent fictif)
        self.auto = DemoAuto(self) if demo else Auto(self, self.trading)    # page « Trading auto » (argent fictif)
        self._chat_times: collections.deque = collections.deque()
        self._login_fails: Dict[str, List[float]] = {}
        self._login_failed_total: List[float] = []
        self.demo = demo
        self.password = password
        self.doors: List[Door] = [entrees.HERE if loopback else entrees.NETWORK]
        self.lan_urls = lan_urls or []
        self._sessions: Dict[str, float] = {}
        self._lock = threading.Lock()

    @property
    def loopback(self) -> bool:
        """La page est-elle ouverte sur cette machine ? Hors d'une demande : par
        l'entrée du lancement."""
        return (entrees.CURRENT.get() or self.doors[0]).here

    @loopback.setter
    def loopback(self, here: bool) -> None:
        self.doors[0] = entrees.HERE if here else entrees.NETWORK

    # ---------- Sessions ----------

    def new_session(self) -> str:
        token = secrets.token_urlsafe(32)
        now = time.time()
        with self._lock:
            # Sessions expirées oubliées : la mémoire ne grossit pas avec le temps.
            for old in [k for k, exp in self._sessions.items() if exp <= now]:
                del self._sessions[old]
            self._sessions[token] = now + SESSION_DAYS * 86400
        return token

    def session_ok(self, token: Optional[str]) -> bool:
        if not self.password:
            return True
        with self._lock:
            exp = self._sessions.get(token or "")
        return bool(exp and exp > time.time())

    def login_blocked(self, ip: str) -> int:
        """Secondes de blocage restantes pour cette adresse (0 = libre)."""
        now = time.time()
        with self._lock:
            fails = [t for t in self._login_fails.pop(ip, []) if now - t < LOGIN_WINDOW_SEC]
            if fails:
                self._login_fails[ip] = fails
            if len(fails) >= LOGIN_MAX_FAILS:
                return max(0, int(fails[-1] + LOGIN_LOCK_SEC - now) + 1)
        return 0

    def crowd_wait(self) -> int:
        """Secondes avant que l'adresse publique reprenne de nouvelles connexions,
        après trop d'essais ratés venus de partout (0 : elle en prend). Les pages
        déjà ouvertes et le tunnel SSH, eux, marchent toujours."""
        now = time.time()
        with self._lock:
            recent = [t for t in self._login_failed_total if now - t < LOGIN_WINDOW_SEC]
        if len(recent) < entrees.CROWD_FAILS:
            return 0
        return max(1, int(recent[-entrees.CROWD_FAILS] + LOGIN_WINDOW_SEC - now) + 1)

    def login_failed(self, ip: str) -> int:
        """Note un essai raté ; renvoie le nombre d'essais restants."""
        now = time.time()
        with self._lock:
            for old in [k for k, seen in self._login_fails.items() if now - seen[-1] >= LOGIN_WINDOW_SEC]:
                del self._login_fails[old]           # un visiteur oublié : la mémoire ne grossit pas avec Internet
            fails = self._login_fails.setdefault(ip, [])
            fails.append(now)
            self._login_failed_total = [t for t in self._login_failed_total if now - t < 86400] + [now]
            return max(0, LOGIN_MAX_FAILS - len(fails))

    def login_ok(self, ip: str) -> None:
        with self._lock:
            self._login_fails.pop(ip, None)

    def drop_session(self, token: Optional[str]) -> None:
        with self._lock:
            self._sessions.pop(token or "", None)

    # ---------- Données ----------

    def cryptos(self, st: Optional[Dict[str, Any]] = None) -> List[str]:
        """Les cryptos que le bot suit vraiment (reglages.as_applied), en
        minuscules, dans l'ordre des pages ; `st` : son état, s'il est déjà lu."""
        st = known_state(self.data.state)[0] if st is None else st
        return [b.lower() for b in reglages.as_applied(self.g, st).universe]

    def settings_view(self, st: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Ce que les réglages disent du bot (mode, univers, limites, règle en
        vigueur, autonomie) : connu même quand son état `st` ne se lit pas."""
        p, in_force = self.g.params, evolution.params_for(self.g)
        return {
            "mode": self.g.run_mode, "demo": self.demo,
            "testnet": bool(self.g.binance_testnet and self.g.run_mode == "live"),
            "kill_resume_days": getattr(self.g, "kill_resume_days", 0), "max_positions": p.max_positions,
            "risk_pct": p.risk_pct * 100, "max_total_risk_pct": p.max_total_risk * 100,
            "dd_throttle": [list(x) for x in p.dd_throttle], "kill_drawdown_pct": self.g.kill_drawdown * 100,
            "universe": self.cryptos(st),
            # Réglages de la stratégie en vigueur (l'évolution a pu les changer).
            "rules": {k: getattr(in_force, k) for k in evolution.SPACE},
            "autonomy": self.control.autonomy(), "lan_urls": self.lan_urls, "password": bool(self.password),
            "server": systeme.on_server(), "public_url": next((d.origin for d in self.doors if d.origin), "")}

    def status(self) -> Dict[str, Any]:
        """État du bot pour le panneau (relu toutes les 5 s) : ses réglages,
        capital et baisse, régime, prochaine décision, risque, positions,
        vetos, alertes, disponibilité, évolution et apprentissage."""
        st = self.data.state()
        now = datetime.now(timezone.utc)
        nxt = datetime.combine(now.date(), datetime.min.time(), tzinfo=timezone.utc) \
            + timedelta(seconds=self.g.decision_delay_sec)
        if nxt <= now:
            nxt += timedelta(days=1)
        eq, start, peak = st.get("last_equity"), st.get("start_equity"), st.get("peak_equity")
        pts = self.data.equity(days=2)
        if pts:
            eq = pts[-1]["v"]
        last_cycle = st.get("last_cycle_ts")
        return {
            **self.settings_view(st), "state": self.control.state(),
            "equity": eq, "start_equity": start, "peak": shown_peak(eq, peak), "started_at": st.get("started_at"),
            # Capital dans votre monnaie et retrait complet (trendguard/devise.py).
            "devise": st.get("devise"),
            "drawdown_pct": drawdown_pct(eq, peak),
            "halted": bool(st.get("halted")), "halt_reason": st.get("halt_reason"),
            "resume_note": st.get("resume_note") if st.get("halted") else None,
            "regime_bull": st.get("last_regime_bull"), "risk_mult": st.get("risk_mult", 1.0),
            "regime_detail": st.get("regime_detail") or {}, "garde": st.get("garde") or {},
            "risque_jour": st.get("risque_jour") or {},
            "safe_mode": st.get("mode_sur") or {}, "porte": {k: v for k, v in (st.get("porte") or {}).items()
                                                            if k != "keys"},
            "last_decision_day": st.get("last_decision_day"),
            "freshness": interface.freshness_view(st, now, self.g.decision_delay_sec),
            "last_buy": self._last_buy(st),
            "selection": {k: v for k, v in self.selection_view(st).items()
                          if k in ("mode", "active", "universe")},
            "next_decision_s": int((nxt - now).total_seconds()),
            "last_cycle_age_s": int(time.time() - float(last_cycle)) if last_cycle else None,
            "positions": len(self.data.holdings(st)),
            # Risque par achat de la dernière décision : palier de risque,
            # profil prudent et reprise en douceur compris.
            "risk_now_pct": self.g.params.risk_pct * float(st.get("risk_mult", 1.0) or 1.0) * 100,
            "vetoes": [dict(v, asset=a) for a, v in sorted((st.get("vetoes") or {}).items())],
            "watch": st.get("last_watch"),
            "alerts": self._alert_channels(st),
            "uptime": uptime.summary(st.get("uptime"), last_cycle, st.get("stopped_at")),
            "evolution": evolution.summary(self.g),
            "learning": learning.summary(st.get("learning")),
            "server_time": now.isoformat(),
        }

    # Étude docs/SELECTION.md (sur les 21 cryptos d'origine), toujours comparée à
    # BTC conservé sur la même période (règle du projet) ; jamais une promesse.
    SELECTION_NOTE = ("Historique (docs/SELECTION.md, sur les 21 cryptos d'origine) : de 2023 au "
                      "27/09/2026, +37,2 % par an en les gardant toutes (baisse max −33,6 %), "
                      "contre +15,5 % avec seulement les 10 plus rentables ; BTC conservé sans rien "
                      "faire : +54,5 % par an (baisse max −53 %). Résultats passés, sans garantie.")

    MANUAL_TOP_N = 10       # sélection manuelle : les 10 plus rentables cochées au départ

    def selection_view(self, st: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Cryptos que le bot peut acheter : sélection auto (toutes les cryptos
        suivies, réglage recommandé) ou sélection manuelle (cases cochées ; au
        départ, les 10 plus rentables sur 2 ans, bénéfice des achats ET des
        ventes)."""
        st = self.data.state() if st is None else st
        req = self.data.selection_request(st)
        sel = st.get("selection") or {}
        universe = self.cryptos(st)
        active = universe if req["mode"] == "auto" else req["manual"]
        ranking = sorted(sel.get("ranking") or [], key=lambda r: r["rank"])
        # Achetables seulement : assez échangées, assez anciennes, sans veto.
        top = [r["asset"] for r in ranking
               if r.get("eligible", True) and r["asset"] in universe][:self.MANUAL_TOP_N]
        return {"mode": req["mode"], "manual": req["manual"], "active": active,
                "unreadable": req["unreadable"], "ranking": ranking, "day": sel.get("day"),
                "universe": len(universe), "note": self.SELECTION_NOTE,
                "ranked": bool(ranking), "top": top, "n_top": self.MANUAL_TOP_N}

    def _last_buy(self, st: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Dernier achat du bot : le panneau l'annonce dès qu'il change."""
        buys = self.data.buys(st)
        if not buys:
            return None
        b = buys[-1]
        return {"asset": b["asset"], "date": b["date"], "price": b["price"],
                "cost": b.get("cost"), "note": b.get("note"), "count": len(buys)}

    def assets(self) -> Dict[str, Any]:
        """Onglet Cryptos : pour chaque crypto de l'univers, cours, position
        détenue, veto, sélection et raison du jour."""
        st = self.data.state()
        universe = self.cryptos(st)
        held = {h["asset"] for h in self.data.holdings(st)}
        vetoes = st.get("vetoes") or {}
        why = (st.get("reasoning") or {}).get("assets") or {}
        sel = self.selection_view(st)
        active = set(sel["active"])
        ranks = {r["asset"]: r for r in sel["ranking"]}
        try:
            tick, stale = self.market.tickers(universe)
        except Exception:
            tick, stale = {}, True
        rows = []
        for a in universe:
            t = tick.get(a) or {}
            names = [n for n in mw.ASSET_NAMES.get(a, ()) if n != a]
            rows.append({"asset": a, "name": names[0].title() if names else a.upper(),
                         "price": t.get("price"), "change_pct": t.get("change_pct"),
                         "high": t.get("high"), "low": t.get("low"),
                         "volume_quote": t.get("volume_quote"), "held": a in held,
                         "vetoed": a in vetoes, "veto_reason": (vetoes.get(a) or {}).get("reason"),
                         "status": (why.get(a) or {}).get("status"),
                         "why": (why.get(a) or {}).get("text"),
                         "breakout_gap_pct": (why.get(a) or {}).get("breakout_gap_pct"),
                         "selected": a in active, "rank": ranks.get(a)})
        return {"assets": rows, "stale": stale, "selection": sel}

    def news_view(self) -> Dict[str, Any]:
        """Actualités et marchés, chaque article relié aux valeurs qu'il nomme
        dans les six sections (presse.py), et les cryptos que tient le bot."""
        snap = self.news.snapshot() if self.news is not None else {
            "items": [], "sources": [], "markets": {}, "loading": False, "updated": None}
        st, _lost = known_state(self.data.state)       # les actualités se lisent aussi sans lui
        held = sorted(h["asset"] for h in self.data.holdings(st)) if st is not None else []
        universe = self.cryptos(st)
        try:
            tick, _stale = self.market.tickers(universe)
        except Exception:
            tick = {}
        snap["items"] = self.press.tagged(snap["items"], self.data.rows(), universe, held)
        snap["crypto_prices"] = {a: tick[a] for a in ("btc", "eth", "bnb") if a in tick}
        snap["held"] = held
        return snap

    def assistant_context(self) -> Dict[str, Any]:
        """Données PUBLIQUES transmises à l'assistant : aucune clé, aucun
        mot de passe, rien du fichier .env. `rachelle` : les IA que le bot
        peut consulter pour elle, avec leur état mesuré. Une donnée qui ne se
        lit pas manque seule, avec sa cause (`illisible` ; « state » : l'état
        du bot, dont FROM_STATE dépend) ; elle rendait Rachelle muette sur
        tout (23/12/2026)."""
        known, lost = known_state(self.data.state)
        st, unread = known or {}, {"state": lost.told} if lost else {}
        desk = getattr(self.assistant, "desk", None)
        out: Dict[str, Any] = {k: st.get(k) or {} for k in self.TOLD_AS_IS}
        out["porte"] = {k: v for k, v in (st.get("porte") or {}).items() if k != "keys"}
        if known is not None:
            out.update(self.sentences(st))
        reads: Dict[str, Callable[[], Any]] = {
            "status": self.status if known is not None else self.settings_view,
            "news": self.news_view, "bourses": self.data.exchanges,
            "assets": lambda: self.assets()["assets"], "trades": lambda: self.data.trades(st)[:200],
            "btc_since": lambda: self.btc_since(st), "analyste": self.data.analyste, "sections": self.data.sections,
            "valeurs": self.data.values, "comptes": self.accounts.told, "manuel": self.trading.told, "auto": self.auto.told,
            "courtiers": lambda: {k: v for k, v in self.data.brokers().items() if k in ("accounts", "prices")},
            "reasoning": self.data.reasoning, "positions": self.data.positions,
            "anticipation": self.anticipation_view, "security": self.security_view, "report": self.report_view,
            "expert": lambda: autonomy.read_json(expert.path_for(self.g)) if expert.path_for(self.g) else {},
            "modeles": lambda: modeles.status(path=modeles.ledger_path(getattr(self.g, "watch_db", ""))),
            "rachelle": lambda: desk.describe(out.get("modeles") or []) if desk is not None else {},
            "chantiers": lambda: chantiers.summary(self.g, st),
            "acceptation": lambda: acceptation.evaluate(self.g, st),
            "deploiement": lambda: {"text": deploiement.describe(self.g), "stage": deploiement.current(self.g),
                                    "quality": deploiement.describe_quality(st.get("qualite_execution"))}}
        for key, read in reads.items():
            if known is None and key in self.FROM_STATE:
                continue
            try:
                out[key] = read()
            except Exception as e:                    # Rachelle le dit dans sa réponse
                unread[key] = mw.site_error(e)
        rep = out.get("report") or {}
        out.update({key: self.report_line(label, rep) for key, label in self.TOLD_BY_REPORT.items()})
        return dict(out, illisible=unread)

    # Ce qui se tire de l'état du bot : illisible, rien de cela n'est donné.
    FROM_STATE = {"assets", "trades", "btc_since", "reasoning", "positions", "anticipation", "chantiers",
                  "acceptation", "deploiement"}
    # Ce que l'assistante reçoit de l'état du bot tel quel, puis ce qu'elle
    # lit dans le dernier rapport (le panneau ne relance ni simulation ni
    # lecture des caches).
    TOLD_AS_IS = ("comite", "finance", "strategie", "moteur_risque", "portefeuille", "politique", "autorisation")
    TOLD_BY_REPORT = {"jumeau": "Jumeau numérique", "perception": "Perception", "gouvernance": "Gouvernance",
                      "ingenierie": "Ingénierie et exploitation", "sre": "Fiabilité (SRE)"}

    def btc_since(self, st: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Le bitcoin conservé sans rien faire depuis le départ du bot (règle
        du projet : tout résultat se compare à lui) : sa clôture du jour du
        départ et son cours du moment ; {} si l'un manque."""
        st = self.data.state() if st is None else st
        born = _ts(st.get("started_at"))
        if not born:
            return {}
        try:
            rows, _stale = self.market.klines("btc", "1d", min(1000, int((time.time() - born) // 86400) + 3))
            tick, _stale = self.market.tickers(["btc"])
        except Exception:                             # Binance injoignable : Rachelle dit que le cours manque
            return {}
        day0 = born // 86400 * 86400
        if not rows or int(rows[0][0]) > day0:        # départ plus ancien que l'historique lu
            return {}
        start = next((float(r[4]) for r in rows if int(r[0]) >= day0), None)
        now = (tick.get("btc") or {}).get("price")
        return {"start": start, "now": float(now), "since": st.get("started_at")} if start and now else {}

    def interface_view(self) -> Dict[str, Any]:
        """Commandes du panneau et leur classe, état global (dix domaines),
        fraîcheur des données (étape 21)."""
        st = self.data.state()
        now = datetime.now(timezone.utc)
        return {"commands": [{"method": m, "path": p, "class": c, "what": w}
                             for (m, p), (c, w) in sorted(interface.COMMANDS.items())],
                "status": interface.global_status(self.g, st, now),
                "freshness": interface.freshness_view(st, now, self.g.decision_delay_sec)}

    @staticmethod
    def report_line(label: str, rep: Dict[str, Any]) -> Dict[str, Any]:
        """Une ligne du dernier rapport, telle quelle."""
        for s in rep.get("sections") or []:
            for c in s.get("checks") or []:
                if c.get("label") == label:
                    return {"text": c.get("detail") or "non mesuré"}
        return {"text": "pas encore dans le rapport"}

    def sentences(self, st: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
        """Une phrase par moteur (lecture légère), et les incidents du plan de
        contrôle ; une mesure impossible ne bloque jamais l'assistante."""
        out: Dict[str, Dict[str, Any]] = {"controle": {"incidents": []}}
        for key, module, light in (("controle", controle, {"light": True}), ("cyber", cyber, {"light": True, "report": {}}),
                                   ("memoire", memoire, {}), ("monde", monde, {}), ("objectifs", objectifs, {})):
            told = out.setdefault(key, {})
            try:
                r = module.evaluate(self.g, st, **light)
                told["text"] = module.describe(r)
                if key == "controle":
                    told["incidents"] = r["incidents"]
            except Exception as e:
                told["text"] = f"état non mesuré ({type(e).__name__})"
        return out

    def anticipation_view(self) -> Dict[str, Any]:
        """Ce que le bot fera probablement à la prochaine clôture, avec les
        cours du moment (anticipation.py : mêmes règles que le bot)."""
        st = self.data.state()
        basis = st.get("anticipation")
        if not basis:
            return {"ready": False}
        universe = self.cryptos(st)
        try:
            tick, stale = self.market.tickers(universe)
        except Exception:
            tick, stale = {}, True
        prices = {a: t["price"] for a, t in tick.items() if t.get("price")}
        equity = st.get("last_equity")
        pts = self.data.equity(days=2)
        if pts:
            equity = pts[-1]["v"]
        sel = self.selection_view(st)
        f = anticipation.forecast(
            basis, prices, self.data.holdings(st), datetime.now(timezone.utc), evolution.params_for(self.g),
            float(equity or getattr(self.g, "paper_capital", 10_000.0)),
            float(st.get("risk_mult", 1.0) or 1.0), sel["active"],
            (st.get("vetoes") or {}).keys(), bool(st.get("halted")),
            calibrate=learning.calibrator(st.get("learning")))
        return dict(f, ready=True, stale=stale)

    def report_view(self) -> Dict[str, Any]:
        """Dernier rapport quotidien (sécurité et diagnostic), sans secret."""
        if self.demo:
            return demo_report()
        r = report.load_latest(self.g) or {"ready": False}
        return dict(r, running=report.is_running(self.g))

    def _run_report(self) -> Dict[str, Any]:
        if self.demo:
            return {"ok": False, "message": "Indisponible en démonstration."}
        if not report.launch(self.g, "maintenant"):
            return {"ok": False, "message": "Un rapport est déjà en cours : il apparaîtra ici dans "
                                            "quelques minutes."}
        return {"ok": True, "message": "Analyse lancée : le rapport sera prêt dans 2 à 3 minutes, "
                                       "puis envoyé par e-mail et WhatsApp."}

    def _send_report(self) -> Dict[str, Any]:
        """Renvoie le dernier rapport par e-mail (complet) et WhatsApp (résumé)."""
        if self.demo:
            return {"ok": False, "message": "Indisponible en démonstration."}
        if not report.load_latest(self.g):
            return {"ok": False, "message": "Aucun rapport encore : « Générer maintenant » d'abord."}
        if not report.launch(self.g, "envoyer"):
            return {"ok": False, "message": "Un rapport est en cours : il sera envoyé à la fin."}
        return {"ok": True, "message": "Envoi lancé par e-mail et WhatsApp : le résultat s'affiche "
                                       "ici dans une minute."}

    def chat(self, body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        now = time.time()
        with self._lock:
            while self._chat_times and now - self._chat_times[0] > 60:
                self._chat_times.popleft()
            if len(self._chat_times) >= CHAT_PER_MINUTE:
                return 429, {"error": "Trop de questions d'un coup : réessayez dans une minute."}
            self._chat_times.append(now)
        lang = str(body.get("lang") or "fr")[:12]
        files = body.get("files") if isinstance(body.get("files"), list) else []
        r = self.assistant.reply(body.get("message"), body.get("history"), self.assistant_context,
                                 lang=lang, country=str(body.get("country") or "")[:2],
                                 message_en=body.get("message_en"), files=[str(f)[:40] for f in files[:5]],
                                 deep=body.get("deep") is True, talk=body.get("talk") is True)
        if isinstance(r, dict) and r.get("answer") and not r.get("refused"):
            st, _lost = known_state(self.data.state)
            r["why"] = interface.why(r, st or {}, lang=lang)   # « Pourquoi ? » : d'où vient la réponse
        return 200, r

    def candles(self, asset: str, interval: str, limit: int, levels: bool = False) -> Dict[str, Any]:
        """Bougies d'une crypto suivie pour les graphiques, avec la position
        en cours et les achats et ventes placés sur leur bougie. `levels` :
        niveaux journaliers de la règle du bot en plus (graphique détaillé)."""
        asset = asset.lower()
        if asset not in self.cryptos() and asset not in self.data.followed():
            raise ValueError("crypto inconnue")
        if interval not in INTERVALS:
            raise ValueError("intervalle inconnu")
        rows, stale = self.market.klines(asset, interval, limit)
        step = INTERVALS[interval]
        t0, t1 = (rows[0][0], rows[-1][0]) if rows else (0, 0)

        def snap(iso: Any) -> Optional[int]:
            t = _ts(iso)
            if t is None:
                return None
            t = t // step * step
            return t if t0 <= t <= t1 else None

        st = self.data.state()
        position = None
        for h in self.data.holdings(st):
            if h["asset"] == asset:
                position = {k: h.get(k) for k in ("entry", "stop", "disaster", "qty", "risk", "entry_date")}
        current = _ts((position or {}).get("entry_date"))
        # Tous les achats du bot sur cette crypto (journal en temps réel), puis
        # ses ventes (trades clos).
        markers = []
        for b in self.data.buys(st):
            t = snap(b["date"]) if b["asset"] == asset else None
            if t is not None:
                live = current is not None and abs(b["t"] - current) < 1800
                markers.append({"t": t, "type": "buy", "price": b["price"], "qty": b.get("qty"),
                                "cost": b.get("cost"), "date": b["date"],
                                "text": "Achat en cours" if live else "Achat"})
        for tr in self.data.trades(st):
            t = snap(tr.get("date")) if tr.get("asset") == asset else None
            if t is not None:
                r = fr(float(tr.get("r") or 0), "+.2f")
                markers.append({"t": t, "type": "sell", "price": tr.get("exit"),
                                "date": tr.get("date"), "text": f"Vente {r} R"})
        markers.sort(key=lambda m: (m["t"], m["type"] != "buy"))
        out = {"asset": asset, "interval": interval, "candles": rows, "stale": stale,
               "position": position, "markers": markers}
        if levels:
            out["value"] = self.data.value(asset + acces.QUOTE)
            out["strategy"] = self._strategy_levels(asset)
        return out

    def _strategy_levels(self, asset: str) -> Optional[Dict[str, Any]]:
        """La règle du bot jour par jour sur cette crypto (niveaux.py) ; None si
        les cours manquent : le graphique s'affiche sans."""
        try:
            rows, stale = self.market.klines(asset, "1d", STRATEGY_DAYS)
        except Exception:            # réseau : les bougies, déjà lues, suffisent
            return None
        return rule_levels(rows, evolution.params_for(self.g), bool(rows) and rows[-1][0] + 86400 > time.time(), stale)

    # ---------- Routage ----------

    def _equity_view(self, days: int) -> Dict[str, Any]:
        """Courbe du capital avec les achats et les ventes du bot. Elle part du
        capital de départ, au démarrage du bot, même si les relevés commencent
        plus tard : les premiers achats restent visibles."""
        pts = self.data.equity(days=days)
        st = self.data.state()
        born, start = None if st.get("capital_since") else _ts(st.get("started_at")), st.get("start_equity")
        if pts and born and start and time.time() - days * 86400 <= born < pts[0]["t"]:
            # Court palier avant le départ (le capital était intact, en USDT) :
            # le repère des premiers achats a la place de s'afficher.
            n = max(3, round(len(pts) * 0.06))
            lead = max(3600, int((pts[-1]["t"] - born) * 0.06))
            flat = round(float(start), 2)
            pts = [{"t": born - lead + i * lead // n, "v": flat} for i in range(n + 1)] + pts
        since = pts[0]["t"] if pts else 0
        buys = [{"t": b["t"], "asset": b["asset"], "price": b["price"]}
                for b in self.data.buys(st) if b["t"] >= since]
        sells = [{"t": t, "asset": tr["asset"], "price": tr.get("exit"), "r": tr.get("r")}
                 for tr in self.data.trades(st)
                 if (t := _ts(tr.get("date"))) is not None and t >= since]
        sells.sort(key=lambda x: x["t"])
        return {"points": pts, "buys": buys, "sells": sells}

    def warm(self, full: bool = True) -> None:
        """Lit d'avance ce que les pages afficheront : les cours, et si `full`
        les bougies des cartes, des positions et du régime. La première page
        s'ouvre ainsi sans attendre Binance."""
        universe = self.cryptos()
        charts: List[Tuple[str, str, int]] = []
        if full:
            charts.append(("btc", "1d", evolution.params_for(self.g).regime_sma + 365))
            charts += [(h["asset"], *chart_window(h.get("entry_date")))
                       for h in self.data.holdings()]
        self.market.warm(universe, charts, sparks=full)

    def _regime_view(self) -> Dict[str, Any]:
        reg, stale = self.market.regime(evolution.params_for(self.g).regime_sma)
        marks = []
        if reg.get("points"):
            # Achats et ventes de BTC par le bot, sur la bougie du jour.
            c = self.candles("btc", "1d", len(reg["points"]))
            t0 = reg["points"][0]["t"]
            marks = [m for m in c["markers"] if m["t"] >= t0]
        return dict(reg, stale=stale, markers=marks)

    def _save_selection(self, body: Dict[str, Any]) -> Dict[str, Any]:
        manual = body.get("manual")
        if body.get("preset") == "top":          # les 10 plus rentables
            manual = self.selection_view()["top"]
        elif not isinstance(manual, list):
            manual = self.data.selection_request()["manual"]
        self.data.save_selection(str(body.get("mode", "")), [str(a) for a in manual][:100])
        return dict(self.selection_view(), ok=True)

    def _test_alerts(self, body: Dict[str, Any]) -> Dict[str, Any]:
        if self.hub is None:
            return {"ok": False, "message": "Alertes indisponibles en démonstration."}
        ok, err = self.hub.test(str(body.get("channel", "")))
        return {"ok": ok, "message": "Message de test envoyé." if ok else err}

    def _readings(self, query: Dict[str, List[str]]) -> Dict[str, Callable[[], Any]]:
        """Les adresses qui se lisent (GET), et ce que chacune renvoie."""
        q = lambda k, d="": (query.get(k) or [d])[0]          # noqa: E731
        get = {
            "/api/health": lambda: {"ok": True},
            "/api/status": self.status,
            "/api/equity": lambda: self._equity_view(int(q("days", "90"))),
            "/api/positions": self.data.positions,
            "/api/trades": lambda: {"trades": self.data.trades()},
            "/api/analyse": self.data.analyse,
            "/api/assets": self.assets,
            "/api/candles": lambda: self.candles(q("asset", "btc"), q("interval", "1h"),
                                                 int(q("limit", "300")), q("levels", "") == "1"),
            "/api/regime": self._regime_view,
            "/api/sparks": lambda: self.data.sparks(q("keys"), q("window", "1y")),
            "/api/market": lambda: self.data.market_info(q("code", "or"), int(q("days", "0") or 0)),
            "/api/countries": lambda: self.data.countries(q("window", "1y")),
            "/api/brvm": self.data.brvm,
            "/api/brokers": self.data.brokers,
            "/api/exchanges": self.data.exchanges,
            "/api/analyste": self.data.analyste,
            "/api/sections": self.data.sections,
            "/api/values": lambda: self.data.values(q("section")),
            "/api/overview": self.data.overview,
            "/api/accounts": lambda: self.accounts.view(q("real") == "1"),
            "/api/auto": self.auto.view,
            "/api/trading": self.trading.view,
            "/api/trading/value": lambda: self.trading.value(q("key")),
            "/api/trading/candles": lambda: self.trading.candles(q("key"), q("interval", "1d"), int(q("limit", "500")), q("rule") == "1"),
            "/api/trading/depth": lambda: self.trading.depth(q("key")),
            "/api/trading/history": self.trading.history,
            "/api/trading/export": self.trading.export,
            "/api/trading/past": lambda: self.trading.past(q("key"), q("interval", "1d"), float(q("at", "0"))),
            "/api/videos": self.videos.view,
            "/api/geo": self.data.geo,
            "/api/geo/locate": lambda: self.data.locate(q("lat"), q("lon")),
            "/api/payments": lambda: self.data.payments(q("country", "")),
            "/api/watch": self.data.watch,
            "/api/reasoning": self.data.reasoning,
            "/api/news": self.news_view,
            "/api/assistant": lambda: self.assistant.info(q("lang", "fr")),
            "/api/assistant/job": lambda: self.assistant.job(q("id")),
            "/api/assistant/talk": lambda: self.assistant.talk(q("id")),
            "/api/anticipation": self.anticipation_view,
            "/api/security": self.security_view,
            "/api/report": self.report_view,
            "/api/log": lambda: {"lines": self.data.log_tail(int(q("lines", "300")))},
            "/api/interface": self.interface_view,
            "/api/atelier": self.atelier_view,
            "/api/atelier/text": lambda: self.atelier_text(q("id")),
            "/api/atelier/search": lambda: self.atelier_search(q("q")),
            "/api/atelier/files": self.atelier_files,
            "/api/atelier/file": lambda: self.atelier_file(q("path")),
            "/api/conseiller": self.conseiller_view,
        }
        return get

    def _acts(self, body: Dict[str, Any]) -> Dict[str, Callable[[], Any]]:
        """Les adresses qui agissent (POST) ; leur droit est dans POST_ACTIONS."""
        reply = lambda res: {"ok": res[0], "message": res[1]}  # noqa: E731
        post = {
            "/api/bot/start": lambda: reply(self.control.start()),
            "/api/bot/stop": lambda: reply(self.control.stop()),
            "/api/selection": lambda: self._save_selection(body),
            "/api/sections": lambda: self.data.save_sections(body.get("sections"), body.get("capital")),
            "/api/accounts/demo": lambda: self.accounts.set_demo(body),
            "/api/accounts/capital": lambda: self.accounts.set_live(body),
            "/api/accounts/switch": lambda: self.accounts.switch(body),
            "/api/auto/switch": lambda: self.auto.switch(body),
            "/api/auto/choose": lambda: self.auto.choose(body),
            "/api/auto/restart": lambda: self.auto.restart(body),
            "/api/trading/check": lambda: self.trading.check(body),
            "/api/trading/order": lambda: self.trading.order(body),
            "/api/trading/position": lambda: self.trading.position(body),
            "/api/trading/note": lambda: self.trading.note(body),
            "/api/trading/restart": lambda: self.trading.restart(body),
            "/api/trading/mark": lambda: self.trading.mark(body),
            "/api/trading/rehearse": lambda: self.trading.rehearse(body),
            "/api/autostart": lambda: reply(self.control.set_autostart(body.get("enabled") is True)),
            "/api/alerts/test": lambda: self._test_alerts(body),
            "/api/assistant/talk": lambda: self.assistant.steer(body),
            "/api/report/run": self._run_report,
            "/api/report/send": self._send_report,
            "/api/videos/search": lambda: self.videos.search(body),
            "/api/videos/moment": lambda: self.videos.moment(body),
            "/api/atelier/upload": lambda: self.atelier_upload(body),
            "/api/atelier/note": lambda: self.atelier_note(body),
            "/api/atelier/lesson": lambda: self.atelier_lesson(body),
            "/api/atelier/remove": lambda: self.atelier_remove(body),
            "/api/atelier/retry": lambda: self.atelier_retry(body),
            "/api/atelier/nature": lambda: self.atelier_nature(body),
            "/api/atelier/cycle": lambda: self.atelier_cycle(body),
            "/api/atelier/entrainement": lambda: self.atelier_training(body),
            "/api/atelier/etudier": lambda: self.atelier_study(body),
            "/api/atelier/save": lambda: self.atelier_save(body),
            "/api/atelier/undo": lambda: self.atelier_undo(body),
            "/api/conseiller/ask": lambda: self.conseiller_ask(body),
            "/api/conseiller/review": lambda: self.conseiller_review(body),
            "/api/conseiller/apply": lambda: self.conseiller_apply(body),
            "/api/conseiller/dismiss": lambda: self.conseiller_dismiss(body),
            "/api/conseiller/reply": lambda: self.conseiller_reply(body),
        }
        return post

    def api(self, method: str, path: str, query: Dict[str, List[str]],
            body: Dict[str, Any]) -> Tuple[int, Dict[str, Any]]:
        """Routes de l'API : GET pour lire, POST pour agir (protégé par
        l'en-tête du panneau). Chaque route renvoie (code HTTP, données)."""
        try:
            if method == "POST" and path == "/api/assistant":
                return self.chat(body)                   # (code, réponse) : limite de débit
            routes = self._readings(query) if method == "GET" else self._acts(body) if method == "POST" else {}
            route = routes.get(path)
            if route is None:
                return 404, {"error": "adresse inconnue"}
            if interface.command_class(method, path) == "EXECUTE":
                return 403, {"error": "le panneau n'exécute jamais un ordre (porte d'exécution seulement)"}
            if method == "POST":                         # session déjà vérifiée par PanelHandler
                d = autorisation.decide("panneau", POST_ACTIONS.get(path, "INCONNUE"), path,
                                        {"session_ok": True, "loopback": self.loopback})
                if not d.allowed:
                    return 403, {"error": "action refusée : " + " ; ".join(d.reasons)}
            return 200, route()
        except UnreadableState as e:                     # la base du bot : la panne, et quoi faire
            return 503, {"error": e.told}
        except ValueError as e:
            return 400, {"error": str(e)}
        except Exception as e:
            return 502, {"error": mw.site_error(e)}


# Chaque action du panneau et son droit (autorisation.py) : une route sans
# droit déclaré est refusée.
POST_ACTIONS = {"/api/bot/start": "START_STOP_BOT", "/api/bot/stop": "START_STOP_BOT",
                "/api/selection": "SELECT_CRYPTOS", "/api/sections": "SELECT_SECTIONS",
                "/api/autostart": "START_STOP_BOT",
                "/api/accounts/demo": "SET_DEMO", "/api/accounts/capital": "SET_LIVE_CAPITAL",
                "/api/accounts/switch": "SWITCH_ACCOUNT",
                "/api/auto/switch": "RUN_TEAM", "/api/auto/choose": "RUN_TEAM", "/api/auto/restart": "RUN_TEAM",
                "/api/trading/check": "ANALYZE", "/api/trading/rehearse": "ANALYZE",
                "/api/trading/order": "TRADE_MANUAL", "/api/trading/position": "TRADE_MANUAL",
                "/api/trading/note": "TRADE_MANUAL", "/api/trading/restart": "TRADE_MANUAL", "/api/trading/mark": "TRADE_MANUAL",
                "/api/alerts/test": "TEST_ALERTS", "/api/report/run": "RUN_REPORT", "/api/report/send": "RUN_REPORT",
                "/api/assistant/talk": "ANALYZE",
                "/api/videos/search": "ANALYZE", "/api/videos/moment": "TEACH_BOT",
                "/api/atelier/upload": "TEACH_BOT", "/api/atelier/note": "TEACH_BOT",
                "/api/atelier/lesson": "TEACH_BOT", "/api/atelier/remove": "TEACH_BOT",
                "/api/atelier/retry": "TEACH_BOT", "/api/atelier/cycle": "TEACH_BOT", "/api/atelier/nature": "TEACH_BOT",
                "/api/atelier/etudier": "TEACH_BOT", "/api/atelier/entrainement": "TEACH_BOT",
                "/api/atelier/save": "EDIT_CODE",
                "/api/atelier/undo": "EDIT_CODE",
                "/api/conseiller/ask": "TEACH_BOT", "/api/conseiller/review": "TEACH_BOT",
                "/api/conseiller/dismiss": "TEACH_BOT", "/api/conseiller/reply": "TEACH_BOT",
                "/api/conseiller/apply": "EDIT_CODE"}
UPLOAD = "/api/atelier/upload"     # fichier envoyé à l'Atelier : lu par morceaux, hors de MAX_BODY


class PanelHandler(BaseHTTPRequestHandler):
    """Requêtes HTTP du panneau : en-têtes de sécurité, contrôles d'accès
    (hôte, origine, session), API et fichiers de l'interface. L'application
    servie (`app`) et son entrée (`entry`) sont fixées par `make_handler`."""

    app: PanelApp
    entry: Optional[Door] = None
    server_version = "TrendGuard-panneau"
    sys_version = ""

    def log_message(self, fmt: str, *args: Any) -> None:     # journal silencieux
        pass

    @property
    def door(self) -> Door:
        """L'entrée par laquelle arrive cette demande."""
        return self.entry or self.app.doors[0]

    def setup(self) -> None:
        """Chaque demande a son fil (ThreadingHTTPServer) : tout ce qu'elle fait
        sait par où elle est entrée."""
        super().setup()
        entrees.CURRENT.set(self.door)

    # ---------- Réponses ----------

    def _headers(self, code: int, ctype: str, length: int, extra: Optional[Dict[str, str]] = None,
                 cache: str = "no-store") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", cache)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        # Aucune fenêtre d'un autre site ne peut piloter ou lire le panneau,
        # et aucune fonction sensible du navigateur ne lui est ouverte, sauf
        # la position, au panneau lui-même et sur demande (« Me localiser » :
        # ville la plus proche, rien n'est gardé).
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy",
                         "camera=(), microphone=(), geolocation=(self), payment=(), usb=()")
        for k, v in {**self.door.extra(), **(extra or {})}.items():
            self.send_header(k, v)
        self.end_headers()

    def _json(self, code: int, payload: Dict[str, Any], extra: Optional[Dict[str, str]] = None) -> None:
        text = json.dumps(strict_json(payload), ensure_ascii=False, allow_nan=False)
        data = (text if self.path.startswith(CODE) else systeme.typed(text)).encode("utf-8")
        self._headers(code, "application/json; charset=utf-8", len(data), extra)
        if self.command != "HEAD":
            self.wfile.write(data)

    # ---------- Contrôles d'accès ----------

    def _host_ok(self) -> bool:
        return self.door.admits(self.headers)

    def _token(self) -> Optional[str]:
        return self.door.token(self.headers)

    def _same_origin(self) -> bool:
        return self.door.same_origin(self.headers)

    # ---------- Méthodes ----------

    def do_GET(self) -> None:
        if not self._host_ok():
            return self._json(421, {"error": "hôte refusé"})
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            if url.path != "/api/health" and not self.app.session_ok(self._token()):
                return self._json(401, {"error": "connexion requise"})
            code, payload = self.app.api("GET", url.path, parse_qs(url.query), {})
            return self._json(code, payload)
        self._static(url.path)

    do_HEAD = do_GET

    def do_POST(self) -> None:
        """Actions du panneau : un fichier de l'Atelier est lu à part, par
        morceaux ; sinon corps JSON (32 ko au plus), hôte, origine et session
        vérifiés avant d'agir."""
        if urlparse(self.path).path == UPLOAD:
            return self._upload()
        raw = self._read_body()
        if raw is None:
            return self._json(413, {"error": "requête trop volumineuse"})
        if not self._host_ok():
            return self._json(421, {"error": "hôte refusé"})
        if not self._same_origin():
            return self._json(403, {"error": "requête refusée (origine)"})
        try:
            body = json.loads(raw or b"{}")
        except ValueError:                   # JSON illisible (ou pas en UTF-8)
            return self._json(400, {"error": "JSON invalide"})
        body = body if isinstance(body, dict) else {}
        path = urlparse(self.path).path
        if path == "/api/login":
            return self._login(body)
        if path == "/api/logout":
            self.app.drop_session(self._token())
            return self._json(200, {"ok": True}, {"Set-Cookie": self.door.cookie(self.headers, "", 0)})
        if not self.app.session_ok(self._token()):
            return self._json(401, {"error": "connexion requise"})
        code, payload = self.app.api("POST", path, {}, body)
        self._json(code, payload)

    def _read_body(self) -> Optional[bytes]:
        """Corps lu AVANT toute réponse, même un refus : un corps non lu fait
        couper la connexion par Windows (le navigateur ne verrait pas la
        réponse). Un corps démesuré est lu sans être gardé, jusqu'à 1 Mo,
        puis refusé (None) et la connexion fermée."""
        try:
            length = max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            length = 0
        if length <= MAX_BODY:
            return self.rfile.read(length) if length else b""
        self._discard(length)
        return None

    def _discard(self, length: int) -> None:
        """Corps refusé : lu sans être gardé, jusqu'à 1 Mo, puis la connexion
        est fermée (Windows la couperait avant la réponse sinon)."""
        self.close_connection = True
        left = min(max(0, length), MAX_DISCARD)
        while left > 0:
            chunk = self.rfile.read(min(65_536, left))
            if not chunk:
                break
            left -= len(chunk)

    def _upload(self) -> None:
        """Fichier envoyé à l'Atelier (corps brut, nom dans l'adresse) : accès
        contrôlé AVANT de lire le corps (un envoi refusé n'est jamais écrit),
        puis écrit par morceaux dans l'arrivée de la bibliothèque."""
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        lib = self.app.library
        refuse = (421, "hôte refusé") if not self._host_ok() else \
            (403, "requête refusée (origine)") if not self._same_origin() else \
            (401, "connexion requise") if not self.app.session_ok(self._token()) else \
            (403, "Atelier indisponible en démonstration") if lib is None else \
            (400, "fichier vide") if length <= 0 else \
            (413, "fichier trop volumineux (2 Go au plus)") if length > documents.MAX_UPLOAD else None
        if refuse:
            self._discard(length)
            return self._json(refuse[0], {"error": refuse[1]})
        query = parse_qs(urlparse(self.path).query)
        try:
            token = documents.receive(self.rfile, length, lib.root)
        except (ValueError, OSError) as e:
            self.close_connection = True
            return self._json(400, {"error": f"envoi interrompu : {e}"})
        body = {"token": token, "name": (query.get("name") or ["fichier"])[0],
                "note": (query.get("note") or [""])[0]}
        code, payload = self.app.api("POST", UPLOAD, {}, body)
        if code != 200:
            drop_received(token, lib.root)
        self._json(code, payload)

    def _login(self, body: Dict[str, Any]) -> None:
        """Connexion par mot de passe : cookie de session HttpOnly si le mot
        de passe est bon ; après plusieurs essais ratés, l'adresse est
        bloquée 5 minutes. Par Internet, trop d'essais venus de partout
        ferment l'adresse publique aux nouvelles connexions."""
        if not self.app.password:
            return self._json(200, {"ok": True})
        ip = self.door.visitor(self.headers, self.client_address[0])
        wait = self.app.login_blocked(ip) or (self.app.crowd_wait() if self.door.origin else 0)
        if wait:
            return self._json(429, {"ok": False, "error": (
                f"trop d'essais ratés : réessayez dans {max(1, round(wait / 60))} min")})
        if hmac.compare_digest(str(body.get("password", "")).encode(), self.app.password.encode()):
            self.app.login_ok(ip)
            cookie = self.door.cookie(self.headers, self.app.new_session(), SESSION_DAYS * 86400)
            return self._json(200, {"ok": True}, {"Set-Cookie": cookie})
        left = self.app.login_failed(ip)
        time.sleep(1.0)                          # freine les essais en rafale
        warn = ("" if left > 2 else " : accès bloqué 5 min" if not left else
                f" ({left} essai{'s' if left > 1 else ''} avant blocage de 5 min)")
        return self._json(401, {"ok": False, "error": "mot de passe incorrect" + warn})

    def _static(self, path: str) -> None:
        rel = {"/": "index.html", "": "index.html"}.get(path, path.lstrip("/"))
        full = os.path.realpath(os.path.join(STATIC_DIR, rel))
        if not full.startswith(os.path.realpath(STATIC_DIR) + os.sep) or not os.path.isfile(full):
            return self._json(404, {"error": "introuvable"})
        ext = os.path.splitext(full)[1].lower()
        ctype = TYPES.get(ext) or mimetypes.guess_type(full)[0] or "application/octet-stream"
        with open(full, "rb") as fh:
            data = fh.read()
        if ext in (".js", ".html") and systeme.on_server():      # les textes et leurs traductions, pareillement
            data = systeme.typed(data.decode("utf-8")).encode("utf-8")
        cache = "no-cache" if ext in (".html", ".js", ".css", ".webmanifest") else "max-age=86400"
        extra = {"Service-Worker-Allowed": "/"} if rel == "sw.js" else None
        self._headers(200, ctype, len(data), extra, cache)
        if self.command != "HEAD":
            self.wfile.write(data)


def make_handler(app: PanelApp, door: Optional[Door] = None) -> type:
    """Classe de requêtes liée à `app` et à une entrée : une par serveur. Un
    visiteur d'Internet qui n'envoie plus rien est congédié."""
    return type("Handler", (PanelHandler,), {"app": app, "entry": door,
                                             "timeout": entrees.PATIENCE if door and door.origin else None})


def build_app(gcfg: Any, demo: bool = False, password: str = "", loopback: bool = True,
              lan_urls: Optional[List[str]] = None) -> PanelApp:
    if demo:
        market = DemoMarket()
        return PanelApp(gcfg, DemoData(market), market, DemoControl(), None, True,
                        password, loopback, lan_urls, news=DemoNews(),
                        assistant=Assistant(Desk(orchestra=Orchestra(demo=True), dialogue=Dialogue(demo=True))))
    from trendguard import alerts
    market = Market(quote=gcfg.quote)
    library = documents.Library()
    editor = Editor(journal=os.path.join(library.root, "editions"))
    learner = assimilation.Learner(library)
    ai = AIHelper(ledger_path=modeles.ledger_path(gcfg.watch_db))
    advisor = Advisor(learner, editor)
    studies = etude.Analyzer(library, on_pass=advisor.propose_study)
    data = BotData(gcfg, market)
    followed = reglages.as_applied(gcfg, known_state(data.state)[0]).universe
    return PanelApp(gcfg, data, market, BotControl(gcfg),
                    alerts.build_notifier(), False, password, loopback, lan_urls,
                    news=NewsHub(universe=followed),
                    assistant=Assistant(Desk(ai, library, Orchestra(ai, library, learner), Dialogue(ai))),
                    library=library, editor=editor, runner=cadence.Runner(learner, studies=studies),
                    advisor=advisor, studies=studies)


class PanelServer(ThreadingHTTPServer):
    daemon_threads = True
    # Connexions en attente d'être servies. À 5, la valeur de Python, Windows
    # refusait les suivantes : deux appareils qui ouvraient le panneau en même
    # temps (une quarantaine de fichiers chacun) voyaient une page vide.
    request_queue_size = 128
    # Windows : avec SO_REUSEADDR, un second panneau écouterait sur le même
    # port sans erreur (requêtes réparties au hasard entre les deux). Port
    # réservé en exclusivité : le second panneau s'arrête en le signalant.
    allow_reuse_address = os.name != "nt"
    # Places de l'adresse publique : au-delà, une demande est refusée au lieu
    # de prendre la mémoire du serveur. Ailleurs, pas de limite (None).
    seats: Optional[threading.BoundedSemaphore] = None

    def process_request(self, request: Any, client_address: Any) -> None:
        if self.seats is not None and not self.seats.acquire(blocking=False):
            return self.shutdown_request(request)
        super().process_request(request, client_address)

    def process_request_thread(self, request: Any, client_address: Any) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            if self.seats is not None:
                self.seats.release()

    def server_bind(self) -> None:
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request: Any, client_address: Any) -> None:
        """Page fermée ou quittée avant la fin d'une réponse : rien d'anormal,
        rien à afficher. Toute autre erreur reste visible."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)


def serve(app: PanelApp, host: str, port: int, door: Optional[Door] = None) -> PanelServer:
    """Le panneau à l'écoute d'un port ; `door` : l'adresse publique, qui a ses
    places comptées."""
    httpd = PanelServer((host, port), make_handler(app, door))
    if door is not None and door.origin:
        httpd.seats = threading.BoundedSemaphore(entrees.SEATS)
    return httpd


def public_door(env: Mapping[str, str]) -> Optional[Door]:
    """L'adresse publique que vous avez choisie (commande « serveur adresse »),
    ou None. Jamais sans mot de passe."""
    url = (env.get("PANEL_PUBLIC_URL") or "").strip()
    if not url:
        return None
    origin = serveur.public_address(url)
    if not env.get("PANEL_PASSWORD"):
        raise BadSettings("PANEL_PASSWORD : mot de passe obligatoire pour ouvrir le panneau à Internet "
                          "(PANEL_PUBLIC_URL) ; commande « serveur adresse ».")
    return entrees.internet(origin)


def open_public(app: PanelApp, door: Door) -> Optional[PanelServer]:
    """Ouvre l'adresse publique : un second port, sur cette machine seule, que
    Caddy appelle (chez un hébergeur qui chiffre lui-même, PANEL_PUBLIC_HOST le
    lui ouvre). S'il est pris, c'est dit, et le reste du panneau s'ouvre."""
    port = v29._env_i("PANEL_PUBLIC_PORT", 8766)
    try:
        httpd = serve(app, os.environ.get("PANEL_PUBLIC_HOST", "").strip() or "127.0.0.1", port, door)
    except (OSError, OverflowError) as e:
        print(f"❌ Port {port} indisponible ({e}) : {door.origin} reste fermée (PANEL_PUBLIC_PORT).", file=sys.stderr)
        return None
    app.doors.append(door)
    threading.Thread(target=httpd.serve_forever, daemon=True, name="adresse-publique").start()
    print(f"Panneau par Internet, avec votre mot de passe : {door.origin}")
    return httpd


def _close(*_signal: Any) -> None:
    """Le serveur ferme le panneau (SIGTERM) : comme Ctrl+C, proprement."""
    raise KeyboardInterrupt


def keep_warm(app: PanelApp, stop: threading.Event) -> None:
    """Tant que le panneau tourne : cours relus d'avance chaque minute,
    bougies des pages toutes les quatre minutes. Une panne est ignorée."""
    n = 0
    while True:
        try:
            app.warm(full=n % WARM_CANDLES_EVERY == 0)
        except Exception:                # lecture d'avance : la page relira à la demande
            pass
        n += 1
        if stop.wait(WARM_SEC):
            return


def main(gcfg: Any, host: str = "127.0.0.1", port: int = 8765, demo: bool = False,
         open_browser: bool = True) -> int:
    """Lance le panneau : accès réseau refusé sans mot de passe (BadSettings,
    comme un port impossible), adresses affichées, navigateur ouvert ; Ctrl+C
    (ou SIGTERM, sur un serveur) ferme le panneau sans arrêter le bot."""
    password = os.environ.get("PANEL_PASSWORD", "")
    loopback = host in LOOPBACK
    if not loopback and not password:
        raise BadSettings("PANEL_PASSWORD : mot de passe obligatoire pour ouvrir le panneau au réseau (--host ou "
                          "PANEL_HOST=0.0.0.0) ; commande set-panel-password.")
    if not loopback and systeme.on_server():
        raise BadSettings("PANEL_HOST : sur un serveur, le panneau s'ouvrirait en clair à tout Internet. Retirez ce "
                          "réglage ; pour l'ouvrir, chiffré : trendguard internet https://votre-adresse.")
    if not 0 <= port < 65536:
        raise BadSettings("PANEL_PORT : un numéro de port va de 1 à 65535 (8765 par défaut).")
    public = None if demo else public_door(os.environ)
    lan = [f"http://{ip}:{port}" for ip in lan_ips()] if not loopback else []
    app = build_app(gcfg, demo, password, loopback, lan)
    if demo:
        app.data.overview()          # les centaines de valeurs d'exemple, calculées avant d'ouvrir la page
    try:
        httpd = serve(app, host, port)
    except OSError as e:
        print(f"❌ Port {port} indisponible ({e}). Essayez --port 8766.", file=sys.stderr)
        return 1
    local = f"http://127.0.0.1:{port}"
    print(f"Panneau TrendGuard{' (démonstration)' if demo else ''} : {local}")
    for u in lan:
        print(f"Depuis un téléphone sur le même Wi-Fi : {u}")
    outside = open_public(app, public) if public is not None else None
    print("Ctrl+C pour fermer le panneau (le bot continue de tourner).")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(local)).start()
    stop = threading.Event()
    threading.Thread(target=app.trading.pulse.run, args=(stop,), daemon=True, name="trading-manuel").start()
    threading.Thread(target=app.auto.run, args=(stop,), daemon=True, name="trading-auto").start()
    if not demo:
        threading.Thread(target=keep_warm, args=(app, stop), daemon=True,
                         name="cours-binance-avance").start()
        if app.runner is not None:                   # apprentissage continu de l'Atelier
            app.runner.start()
        if app.advisor is not None:                  # auto-diagnostic du conseiller, une fois par jour
            app.advisor.auto = True
    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGTERM, _close)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        if app.runner is not None:
            app.runner.stop.set()
        httpd.server_close()
        if outside is not None:
            outside.shutdown()
            outside.server_close()
        if app.hub is not None:
            app.hub.close()
    return 0
