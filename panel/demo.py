"""Mode démonstration du panneau : données fictives mais vivantes (les cours
bougent), sans réseau ni bot. Sert d'aperçu et aux tests du navigateur.
Rien n'est lu ni écrit sur le disque, aucun ordre n'est possible."""

from __future__ import annotations

import math
import random
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

from trendguard import (
    acces,
    analyste,
    attribution,
    bourses,
    brvm,
    capital_minimum,
    catalogue,
    courtiers,
    devise,
    evenements,
    levier,
    multi_actifs,
    paiements,
    pays,
    profil,
    sections,
    sections_rejeu,
    sections_suivi,
    sections_vue,
    stress,
)
from trendguard.market_watch import ASSET_NAMES
from trendguard.texte import fr

from .data import (
    brief,
    geo_locate,
    market_view,
    merge_buys,
    one_section,
    one_value,
    reasoning_view,
    sparks_view,
)
from .market import INTERVALS

BASE_PRICES = {"btc": 84400.0, "eth": 2690.0, "bnb": 780.0, "xrp": 0.58, "ada": 0.254,
               "doge": 0.118, "trx": 0.27, "link": 14.1, "ltc": 72.5, "bch": 410.0,
               "xlm": 0.216, "etc": 19.2, "zec": 48.0, "dash": 31.0, "neo": 9.4, "xtz": 0.71,
               "algo": 0.19, "dot": 4.2, "uni": 8.9, "aave": 155.0, "icp": 3.2}
# D'autres cryptos de Binance, suivies sans être achetées par le bot : (cours, nom).
FOLLOWED = {"sol": (120.0, "Solana"), "shib": (0.0000071, "SHIBA INU"), "pepe": (0.0000043, "Pepe"), "near": (1.62, "NEAR Protocol"),
            "sui": (1.48, "Sui"), "hype": (31.0, "Hyperliquid"), "tao": (285.0, "Bittensor"), "ena": (0.21, "Ethena"),
            "arb": (0.19, "Arbitrum"), "wif": (0.38, "dogwifhat"), "jup": (0.2, "Jupiter"), "inj": (4.6, "Injective"),
            "hbar": (0.11, "Hedera"), "fet": (0.2, "Artificial Superintelligence Alliance"), "wld": (0.5, "Worldcoin")}
SHOWN = {**BASE_PRICES, **{a: px for a, (px, _name) in FOLLOWED.items()}}       # cours de toutes les cryptos d'exemple
HELD = ("aave", "ada", "icp", "link", "ltc", "xlm")
# Raisonnement d'exemple : pourquoi le bot n'achète pas les autres cryptos.
WHY = {"btc": ("wait", "Pas de cassure : il lui faut +3,8 % pour dépasser son plus haut de 30 jours", 3.8),
       "eth": ("watch", "Sous surveillance : encore +1,9 % pour casser son plus haut de 30 jours", 1.9),
       "bnb": ("full", "Signal d'achat, mais plafond atteint (positions, risque total ou liquidités)", None),
       "xrp": ("weak", "Tendance de fond (90 jours) négative", 9.4),
       "doge": ("wait", "Pas de cassure : il lui faut +12,6 % pour dépasser son plus haut de 30 jours", 12.6),
       "trx": ("watch", "Sous surveillance : encore +4,2 % pour casser son plus haut de 30 jours", 4.2),
       "bch": ("deferred", "Achat différé : écart achat/vente anormal (0,74 %, limite 0,50 %). "
                           "Nouvel essai toutes les 5 min", None),
       "etc": ("illiquid", "Pas assez échangée sur Binance (3,1 M$ par jour, minimum 5 M$)", 6.5),
       "zec": ("wait", "Pas de cassure : il lui faut +8,1 % pour dépasser son plus haut de 30 jours", 8.1),
       "dash": ("weak", "Tendance de fond (90 jours) négative", 15.0),
       "neo": ("illiquid", "Pas assez échangée sur Binance (2,4 M$ par jour, minimum 5 M$)", 7.7),
       "xtz": ("veto", "Achats bloqués par la veille : Binance retire XTZ (exemple)", None),
       "algo": ("illiquid", "Pas assez échangée sur Binance (4,2 M$ par jour, minimum 5 M$)", 5.4),
       "dot": ("watch", "Sous surveillance : encore +2,7 % pour casser son plus haut de 30 jours", 2.7),
       "uni": ("wait", "Pas de cassure : il lui faut +6,3 % pour dépasser son plus haut de 30 jours", 6.3)}


def _walk(asset: str, interval_s: int, n: int, end: int) -> List[List[float]]:
    rnd = random.Random(f"{asset}:{interval_s}")
    vol = 0.004 * math.sqrt(interval_s / 3600)
    px = SHOWN.get(asset, 10.0) * 0.9
    rows = []
    for i in range(n):
        t = end - (n - 1 - i) * interval_s
        o = px
        px *= max(0.01, 1 + rnd.gauss(0.00003 * interval_s / 3600, vol))
        hi, lo = max(o, px) * (1 + abs(rnd.gauss(0, vol / 2))), min(o, px) * (1 - abs(rnd.gauss(0, vol / 2)))
        rows.append([t, o, hi, lo, px, rnd.uniform(500, 5000)])
    # Dernière bougie « en cours » : bouge avec l'horloge.
    wiggle = 1 + 0.003 * math.sin(time.time() / 20 + len(asset))
    last = rows[-1]
    last[4] = last[1] * wiggle
    last[2], last[3] = max(last[2], last[4]), min(last[3], last[4])
    # Raccord au prix de référence de l'actif.
    k = SHOWN.get(asset, 10.0) / rows[-1][4] * wiggle
    return [[r[0]] + [v * k for v in r[1:5]] + [r[5]] for r in rows]


class DemoMarket:
    def tickers(self, bases: List[str]) -> Tuple[Dict[str, Dict[str, float]], bool]:
        out = {}
        for b in bases:
            rows = _walk(b, 3600, 30, int(time.time()) // 3600 * 3600)
            p0, p1 = rows[-25][4], rows[-1][4]
            out[b] = {"price": p1, "change_pct": round((p1 / p0 - 1) * 100, 2),
                      "high": max(r[2] for r in rows[-24:]), "low": min(r[3] for r in rows[-24:]),
                      "volume_quote": 5e6 + 1e8 * random.Random(b).random()}
        return out, False

    def everything(self) -> Tuple[Dict[str, Tuple[float, Optional[float]]], bool]:
        return {b: (r["price"], r["change_pct"]) for b, r in self.tickers(list(SHOWN))[0].items()}, False

    def klines(self, base: str, interval: str = "1h", limit: int = 300) -> Tuple[List[List[float]], bool]:
        step = INTERVALS[interval]
        return _walk(base, step, max(10, min(1000, int(limit))), int(time.time()) // step * step), False

    def depth(self, base: str) -> Tuple[Dict[str, List[List[float]]], bool]:
        """Un carnet d'ordres d'exemple, autour du cours du moment."""
        price, rnd = self.tickers([base])[0][base]["price"], random.Random(f"{base}:{int(time.time()) // 3}")
        side = lambda way: [[price * (1 + way * 0.0002 * (k + 1)), round(rnd.uniform(0.05, 3), 4)] for k in range(20)]       # noqa: E731
        return {"bids": side(-1), "asks": side(1)}, False

    def regime(self, sma: int = 150, show: int = 365) -> Tuple[Dict[str, Any], bool]:
        rows, _ = self.klines("btc", "1d", sma + show)
        closes = [r[4] for r in rows]
        pts = [{"t": r[0], "close": r[4], "sma": sum(closes[i - sma + 1:i + 1]) / sma}
               for i, r in enumerate(rows) if i >= sma - 1][-show:]
        return {"points": pts, "bull": pts[-1]["close"] > pts[-1]["sma"], "sma": sma}, False


class DemoPlatform:
    """Une plateforme d'exemple pour la comparaison des cours (la vraie
    courtiers.compare), sans réseau : les cours de démonstration, décalés de
    quelques centièmes de pour cent ; Binance un peu sous les autres pour ZEC
    (un écart notable d'exemple)."""

    has = {"fetchTickers": True}

    def __init__(self, pid: str, _config: Any = None):
        ids = [p for p, _n in courtiers.COMPARE]
        self.id, self.k = pid, (0 if pid == "binance" else 1 + ids.index(pid))
        self.markets = {f"{a.upper()}/USDT": {"spot": True, "active": True}
                        for j, a in enumerate(BASE_PRICES) if self.k == 0 or (j + self.k) % 4 != 3}

    def fetch(self, *_a: Any) -> None:              # jamais appelée : aucune requête
        return None

    def load_markets(self) -> None:
        return None

    def fetch_tickers(self, symbols: Optional[List[str]] = None) -> Dict[str, Dict[str, float]]:
        out = {}
        for s in symbols or list(self.markets):
            a = s.split("/")[0].lower()
            j = list(BASE_PRICES).index(a)
            gap = -0.015 if (self.k == 0 and a == "zec") else 0.0 if self.k == 0 else 0.0004 * math.sin(j * 1.7 + self.k * 2.3)
            px = BASE_PRICES[a] * (1 + gap)
            out[s] = {"bid": px * 0.9998, "ask": px * 1.0002, "last": px,
                      "quoteVolume": 2e6 * (1 + (j * (self.k + 1)) % 9) * (3 if self.k == 0 else 1)}
        return out


# Classement d'exemple (bénéfice de la stratégie sur 2 ans, en R).
DEMO_RANK = (("aave", 14.2, 9), ("link", 11.8, 8), ("ada", 10.4, 10), ("icp", 9.1, 7),
             ("eth", 8.3, 9), ("xlm", 7.6, 8), ("ltc", 6.9, 9), ("bnb", 6.1, 7), ("dot", 5.2, 8),
             ("btc", 4.8, 6), ("trx", 3.9, 7), ("doge", 2.7, 9), ("uni", 1.8, 8), ("bch", 0.9, 7),
             ("xrp", -0.4, 8), ("zec", -1.1, 6), ("dash", -1.9, 7), ("etc", -2.3, 6),
             ("xtz", -2.8, 5), ("neo", -3.4, 6), ("algo", -4.0, 7))


class DemoData:
    def __init__(self, market: DemoMarket):
        self.market = market
        self._sel = {"mode": "auto", "manual": []}     # sélection auto : les 21
        self._chosen: List[Dict[str, Any]] = []        # sections : aucun choix enregistré
        now = datetime.now(timezone.utc)
        self._entry = {a: (now - timedelta(days=2 + i)).isoformat() for i, a in enumerate(HELD)}

    @staticmethod
    def _uptime() -> Dict[str, Any]:
        """Disponibilité d'exemple : une veille du PC ce matin, un arrêt demandé."""
        now = time.time()
        return {"since": now - 10 * 86400,
                "events": [{"start": now - 3 * 86400, "end": now - 3 * 86400 + 7200, "cause": "user"},
                           {"start": now - 9 * 3600, "end": now - 7.5 * 3600, "cause": "asleep"}]}

    def state(self) -> Dict[str, Any]:
        """État fictif du bot pour la démonstration, au format de la base."""
        eq = 10_000 + 180 * math.sin(time.time() / 600) + 420
        return {"last_decision_day": (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat(),
                "last_equity": round(eq, 2), "start_equity": 10_000.0, "peak_equity": 10_650.0,
                "devise": devise.view("XOF", eq, 10_000.0, devise.XOF_PER_EUR / 1.16, None, 0.02, 0.0),
                "halted": False, "last_regime_bull": self.market.regime()[0]["bull"], "risk_mult": 1.0,
                "last_cycle_ts": time.time() - 20,
                "uptime": self._uptime(),
                "vetoes": {"xtz": {"until": "2099-01-01", "reason": "Binance retire XTZ (exemple)",
                                   "url": "https://www.binance.com/", "date": "2026-09-20"}},
                "last_watch": {"day": "2026-09-27", "sentiment": 0.18, "providers": 3,
                               "providers_total": 4,
                               "alerts": ["Parité USDC/USDT normale (exemple)"]},
                "trades": self.trades(),
                "reasoning": self._reasoning(),
                "reasoning_log": [{"day": (datetime.now(timezone.utc) - timedelta(days=k)).date().isoformat(),
                                   "text": "Marché haussier : BTC au-dessus de sa moyenne 150 jours (+4,1 %), "
                                           "achats autorisés. Aujourd'hui : aucun changement, 6 position(s) "
                                           "conservée(s)."} for k in range(6, 0, -1)],
                "pending_entries": {"bch": {"reason": "écart achat/vente anormal (0,74 %, limite 0,50 %)",
                                            "tries": 3, "until": time.time() + 4 * 3600}},
                "anticipation": self._basis(),
                "selection": {"mode": self._sel["mode"], "day": "2026-09-27",
                              "ranking": [{"asset": a, "rank": k + 1, "total_r": r, "trades": n,
                                           "win_rate": 0.45, "eligible": True}
                                          for k, (a, r, n) in enumerate(DEMO_RANK)]}}

    def demo_state(self) -> Dict[str, Any]:
        """Le compte Démo d'exemple, comme l'état du bot le garde : la valeur du
        tableau de bord, dont 60 % en positions ; un essai terminé avant lui."""
        now, st, held = datetime.now(timezone.utc), self.state(), self.positions()["positions"]
        value = self.equity(days=2)[-1]["v"]
        sized = [(p, value * 0.6 / len(held) / p["price"]) for p in held]
        return {**st, "started_at": (now - timedelta(days=74)).isoformat(),
                "capital_basis": {"paper_capital": st["start_equity"], "max_capital": 0.0},
                "realized_pnl_total": sum(t["pnl"] for t in st["trades"]),
                "paper": {"cash": value * 0.4, "holdings": {
                    p["asset"]: {"qty": qty, "entry": p["entry"], "stop": p["stop"], "disaster": p["disaster"],
                                 "risk_quote": (p["entry"] - p["stop"]) * qty, "cost": p["entry"] * qty,
                                 "entry_date": p["entry_date"]} for p, qty in sized}},
                "paper_archive": [{"capital": 150.0, "started_at": (now - timedelta(days=90)).isoformat(),
                                   "ended_at": (now - timedelta(days=74)).isoformat(), "trades": st["trades"][-2:],
                                   "realized_pnl_total": -1.3}]}

    def sections_capital(self) -> float:
        return float(sections.current(self._chosen)["capital"])

    def _basis(self) -> Dict[str, Any]:
        """Niveaux d'exemple de la prochaine décision."""
        day = (datetime.now(timezone.utc) - timedelta(days=1)).date()
        assets = {}
        for a, px in BASE_PRICES.items():
            st, _t, gap = WHY.get(a, ("held", "", None))
            gap = {"bnb": -0.8, "bch": 0.6}.get(a, gap if gap is not None else 12.0)
            assets[a] = {"close": px, "buy_trigger": px * (1 + gap / 100), "mom_ref": px * 0.8,
                         "vol": px * 0.03, "liquid": st != "illiquid"}
        last = self.market.regime()[0]["points"][-1]       # même régime que le reste de la démo
        return {"day": day.isoformat(), "btc_threshold": BASE_PRICES["btc"] * last["sma"] / last["close"],
                "next_close": (datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc)
                               + timedelta(days=2)).isoformat(), "assets": assets}

    def selection_request(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return dict(self._sel, saved=True, unreadable=False)

    def save_selection(self, mode: str, manual: List[str]) -> Dict[str, Any]:
        if mode not in ("auto", "manual") or any(a not in BASE_PRICES for a in manual):
            raise ValueError("sélection invalide")
        self._sel = {"mode": mode, "manual": [a for a in BASE_PRICES if a in manual]}
        return self.selection_request()

    def _reasoning(self) -> Dict[str, Any]:
        assets = {}
        for a in BASE_PRICES:
            if a in HELD:
                assets[a] = {"status": "held", "text": "En portefeuille : la tendance tient, stop à −9,8 % du cours",
                             "breakout_gap_pct": None}
            else:
                st, text, gap = WHY.get(a, ("wait", "Pas de cassure", 10.0))
                assets[a] = {"status": st, "text": text, "breakout_gap_pct": gap}
        reg = self.market.regime()[0]
        last = reg["points"][-1]
        gap = (last["close"] / last["sma"] - 1) * 100
        txt = fr(gap, "+.1f") + " %"
        first = (f"Marché haussier : BTC au-dessus de sa moyenne 150 jours ({txt}), achats autorisés."
                 if reg["bull"] else
                 f"Marché baissier : BTC sous sa moyenne 150 jours ({txt}), aucun achat et stops "
                 f"resserrés pour protéger les gains.")
        return {"day": (datetime.now(timezone.utc) - timedelta(days=1)).date().isoformat(),
                "bull": reg["bull"], "btc_gap_pct": round(gap, 2), "radar": ["eth", "dot", "trx"],
                "assets": assets,
                "lines": [first,
                          "Aujourd'hui : aucun changement, 6 position(s) conservée(s).",
                          "Ruse : achat de BCH différé (conditions d'achat anormales), nouvel essai toutes les 5 min.",
                          "Sous surveillance : ETH (+1,9 %), DOT (+2,7 %), TRX (+4,2 %) avant la cassure."]}

    def reasoning(self, state: Any = None) -> Dict[str, Any]:
        return reasoning_view(self.state())

    def equity(self, days: int = 90, max_points: int = 1500) -> List[Dict[str, float]]:
        rnd = random.Random("equity")
        end = int(time.time()) // 900 * 900
        n = min(days * 96, max_points)
        v, pts = 10_000.0, []
        for i in range(n):
            v *= 1 + rnd.gauss(0.00012, 0.002)
            pts.append({"t": end - (n - 1 - i) * 900, "v": round(v, 2)})
        return pts

    def holdings(self, state: Any = None) -> List[Dict[str, Any]]:
        out = []
        for a in HELD:
            px = BASE_PRICES[a]
            entry = px * 0.99
            stop = entry * 0.9
            if a == "icp":                    # exemple : position proche de sa vente
                stop = px * 0.985
            out.append({"asset": a, "qty": round(100 / (entry - stop), 4), "entry": entry,
                        "stop": stop, "disaster": stop * 0.97, "risk": 100.0,
                        "cost": 100 / (entry - stop) * entry, "entry_date": self._entry[a]})
        return out

    def positions(self, state: Any = None) -> Dict[str, Any]:
        rows = self.holdings()
        prices, _ = self.market.tickers([r["asset"] for r in rows])
        for r in rows:
            px = prices[r["asset"]]["price"]
            r.update(price=px, pnl_pct=round((px / r["entry"] - 1) * 100, 2),
                     r=round((px - r["entry"]) * r["qty"] / r["risk"], 2),
                     stop_dist_pct=round((px - r["stop"]) / px * 100, 2))
        return {"positions": rows, "stale": False}

    def buys(self, state: Any = None) -> List[Dict[str, Any]]:
        return merge_buys(self.state(), self.holdings())

    def trades(self, state: Any = None) -> List[Dict[str, Any]]:
        now = datetime.now(timezone.utc)
        rows = []
        for i, (a, r) in enumerate((("eth", 2.9), ("btc", -1.02), ("bnb", 4.4), ("doge", -0.98),
                                    ("uni", 1.7), ("xrp", -1.05))):
            px = BASE_PRICES[a]
            rows.append({"asset": a, "date": (now - timedelta(days=5 + 9 * i)).isoformat(),
                         "entry_date": (now - timedelta(days=25 + 9 * i)).isoformat(),
                         "entry": px * 0.95, "exit": px * (0.95 + 0.02 * r),
                         "pnl": round(100 * r, 2), "r": r,
                         "reason": "STOP" if r < 0 else "EXCHANGE_STOP", "days": 20,
                         "lesson": "tendance" if r >= 2 else "faux_depart" if r < 0 else "ordinaire",
                         "regime": "haussière, volatilité normale, risk-on"})
        return rows

    def analyse(self, state: Any = None) -> Dict[str, Any]:
        """Analyse d'exemple du portefeuille (même forme que BotData.analyse)."""
        st = self.state()
        pos = self.positions()["positions"]
        eq, day = st["last_equity"], st["last_decision_day"]
        # Positions d'exemple ramenées à 60 % du capital : tailles réalistes.
        held = {p["asset"]: {"qty": eq * 0.6 / len(pos) / p["price"], "price": p["price"], "stop": p["stop"]}
                for p in pos}
        rows = stress.scenarios(held, eq * 0.4, eq)
        return {"attribution": attribution.attribution(self.trades(), {p["asset"]: (p["price"] - p["entry"]) * p["qty"]
                                                                       for p in pos}),
                "risque": {"day": day, "var_pct": 3.1, "cvar_pct": 4.6, "invested_pct": 61.0, "days": 365},
                "stress": {"day": day, "rows": rows, "text": stress.describe(rows, 0.40, 0.02)},
                "qualite": {"day": day, "score": 100.0, "issues": [],
                            "text": "100/100 : dates, valeurs et cours de l'année sans défaut"}}

    def watch(self, state: Any = None) -> Dict[str, Any]:
        st = self.state()
        return {"last": st["last_watch"],
                "vetoes": [dict(v, asset=a) for a, v in st["vetoes"].items()],
                "report_text": "VEILLE DU MARCHÉ (démonstration)\nClimat selon 3 IA : neutre (+0,18).\n"
                               "Peur & Avidité : 70 (avidité) · USDC/USDT 1,0002",
                "report": {"day": st["last_watch"]["day"], "generated": "2026-09-27 00:03 UTC",
                           "items": 42, "fear_greed": 70, "fear_greed_label": "Greed",
                           "usdc_usdt": 1.0002, "errors": [],
                           "providers": [{"label": "Claude", "ok": True, "error": None},
                                         {"label": "GPT", "ok": True, "error": None},
                                         {"label": "Gemini", "ok": True, "error": None},
                                         {"label": "Mistral", "ok": False,
                                          "error": "clé refusée (exemple)"}]},
                "ai": {"configured": ["Claude", "GPT", "Gemini", "Mistral"],
                       "possible": ["Claude", "GPT", "Gemini", "DeepSeek", "Mistral", "Kimi",
                                    "Perplexity", "Grok"]},
                "savoir": self.savoir(), "evenements": self.evenements(), "levier": self.levier(),
                "macro": self.macro()}

    def macro(self) -> Dict[str, Any]:
        """Indicateurs de marché d'exemple, lus par la vraie fonction du bot."""
        idx = self._multi_close().index
        n = len(idx)
        ind = pd.DataFrame({"vix": np.linspace(18.0, 26.3, n), "us3m": np.full(n, 4.17),
                            "us5y": np.linspace(4.2, 4.71, n), "us10y": np.linspace(4.4, 4.9, n),
                            "us30y": np.linspace(4.8, 5.29, n), "dxy": self._multi_close()["dxy"].to_numpy()},
                           index=idx)
        view = multi_actifs.macro_view(ind)
        return dict(view, line=multi_actifs.describe_macro(view))

    _multi: Optional[pd.DataFrame] = None

    def _multi_close(self) -> pd.DataFrame:
        """Clôtures d'exemple des marchés hors cryptos : une marche au hasard
        fixe par marché, sur un peu plus de cinq ans de séances."""
        if self._multi is None:
            idx = pd.bdate_range(end=pd.Timestamp.now(tz="UTC").normalize(), periods=1400)
            cols = {}
            for k, code in enumerate(multi_actifs.ALL_CODES):
                rng = np.random.default_rng(100 + k)
                base = {"Devises": 1.1, "Obligations": 95.0}.get(multi_actifs.CATEGORY.get(code, "Devises"),
                                                                  80.0 + 40 * (k % 7))
                cols[code] = base * np.exp(np.cumsum((0.0006 if k % 3 else -0.0004) + rng.normal(0, 0.009, len(idx))))
            DemoData._multi = pd.DataFrame(cols, index=idx)
        return DemoData._multi

    def countries(self, window: str = "1y") -> Dict[str, Any]:
        """Pays du monde d'exemple : vrai classement, chiffres de la Banque
        mondiale inventés (démonstration)."""
        income = {"Développé": "revenu élevé", "Émergent": "revenu intermédiaire supérieur"}
        book = {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": "", "countries": {
            iso: {"income": income.get(msci, "revenu intermédiaire inférieur"), "capital": "",
                  "indicators": {"growth": [1.0 + k % 5, "2025"], "inflation": [2.0 + k % 4, "2025"],
                                 "unemployment": [4.0 + k % 6, "2025"], "gdp": [1e11 * (1 + k % 9), "2025"]}}
            for k, (iso, _n, _r, msci, *_rest) in enumerate(pays.COUNTRIES)}}
        return pays.countries_view(self._multi_close(), book, window, regional=brvm.composite(self._brvm_book()))

    def _brvm_book(self) -> Dict[str, Any]:
        """Une séance d'exemple de la BRVM (démonstration : cours inventés)."""
        names = (("BRVM-30", 228.62, -0.97, 1.97), ("BRVM - COMPOSITE", 472.04, -0.94, 1.70),
                 ("BRVM - PRESTIGE", 180.92, -0.75, 1.47), ("BRVM - PRINCIPAL", 318.89, -1.20, 0.78),
                 ("BRVM - TELECOMMUNICATIONS", 132.84, -0.81, 3.44), ("BRVM - SERVICES FINANCIERS", 210.83, -1.06, 0.56))
        indices = [{"name": n, "prev": round(c / (1 + v / 100), 2), "close": c, "change": v, "ytd": y} for n, c, v, y in names]
        stocks = [{"symbol": s, "name": n, "volume": vol, "prev": round(c / (1 + v / 100)), "open": c, "close": c, "change": v}
                  for s, n, c, v, vol in (("SNTS", "Exemple Télécom", 3850, -0.26, 3210), ("SGBC", "Exemple Banque", 36995, -0.16, 120),
                                          ("ORAC", "Exemple Mobile", 18900, -1.60, 850), ("UNXC", "Exemple Textile", 1750, 2.94, 5906),
                                          ("BICC", "Exemple Crédit", 30975, 3.94, 410), ("SIVC", "Exemple Industrie", 1480, -7.50, 2200))]
        day = datetime.now(timezone.utc).date().isoformat()
        return {"session": day, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": "",
                "sessions": 1, "indices": indices, "stocks": stocks,
                "activity": {"turnover": 2.24e9, "stocks_cap": 1.85e13, "bonds_cap": 1.34e13}}

    def brvm(self) -> Dict[str, Any]:
        return brvm.view(self._brvm_book(), "")

    def _brokers_book(self) -> Dict[str, Any]:
        """Cours comparés (calculés par courtiers.compare sur des plateformes
        d'exemple) et comptes de démonstration d'exemple : un compte démo
        MetaTrader 5 et un testnet Bybit branchés, Alpaca non branché."""
        now = datetime.now(timezone.utc)
        iso = now.isoformat(timespec="seconds")
        prices = dict(courtiers.compare(list(BASE_PRICES), factory=DemoPlatform, now=now, cache=""), tried_at=iso)
        symbols = {"or": "XAUUSD", "argent": "XAGUSD", "wti": "USOIL", "brent": "UKOIL", "gaz": "XNGUSD",
                   "cuivre": None, "eurusd": "EURUSD", "gbpusd": "GBPUSD", "usdjpy": "USDJPY", "usdchf": "USDCHF",
                   "audusd": "AUDUSD", "usdcad": "USDCAD", "sp500": "US500", "nasdaq100": "USTEC", "dow": "US30",
                   "cac40": "FRA40", "dax": "DE40", "nikkei": "JP225", "ftse": "UK100"}
        specs = {"or": {"price": 2650.0, "lot_value": 265_000.0, "min": 0.01, "step": 0.01, "max": 100.0, "tradable": True},
                 "sp500": {"price": 6000.0, "lot_value": 6000.0, "min": 0.1, "step": 0.1, "max": 500.0, "tradable": True},
                 "eurusd": {"price": 1.05, "lot_value": 105_000.0, "min": 0.01, "step": 0.01, "max": 100.0, "tradable": True}}
        mt5 = {"state": "demo", "checked_at": iso, "seen_at": iso, "message": "compte démo branché (lecture seule, exemple)",
               "account": {"login": "•••123", "server": "MetaQuotes-Demo", "company": "MetaQuotes Ltd.", "currency": "USD",
                           "balance": 10_000.0, "equity": 10_212.5, "leverage": 100, "trade_allowed": True},
               "positions": [{"symbol": "XAUUSD", "side": "achat", "volume": 0.04, "price_open": 2600.0, "profit": 200.0}],
               "symbols": symbols, "specs": specs}
        alpaca = {"state": "absent", "checked_at": iso,
                  "message": "aucun compte papier : python trendguard_bot.py courtiers set-key alpaca"}
        bybit = {"id": "bybit", "name": "Bybit", "state": "demo", "checked_at": iso,
                 "message": "testnet branché (lecture seule, exemple)", "balances": {"USDT": 50_000.0, "BTC": 1.0, "ETH": 1.0}}
        return {"prices": prices, "accounts": {"tried_at": iso, "error": "", "mt5": mt5, "alpaca": alpaca, "testnets": [bybit]}}

    def _brokers_multi(self) -> Dict[str, Any]:
        """Portefeuille fictif hors cryptos d'exemple : quatre positions et leur poids."""
        close = self._multi_close()
        rows = []
        for code, w in (("or", 12.0), ("sp500", 18.0), ("eurusd", 25.0), ("tlt", 9.0)):
            px = float(close[code].iloc[-1])
            rows.append({"code": code, "name": multi_actifs.NAME[code], "category": multi_actifs.CATEGORY[code],
                         "entry": round(px * 0.95, 4), "stop": round(px * 0.9, 4), "price": px,
                         "pnl_pct": (1 / 0.95 - 1) * 100, "weight_pct": w})
        return {"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "portfolio": {"start": "2026-11-24", "equity": 10_350.0, "positions": rows}}

    def brokers(self) -> Dict[str, Any]:
        return courtiers.view(self._brokers_book(), self._brokers_multi(), {})

    _sections: Optional[Dict[str, Any]] = None
    _cryptos: Optional[pd.DataFrame] = None

    def _sections_book(self) -> Dict[str, Any]:
        """Le carnet de vos sections, rempli par les vraies fonctions du suivi
        quotidien sur des cours d'exemple : un essai ouvert il y a trois mois."""
        if DemoData._sections is None:
            idx = pd.date_range(end=pd.Timestamp.now(tz="UTC").normalize() - pd.Timedelta(days=1), periods=900, freq="D")
            cols = {}
            for k, (a, px) in enumerate(SHOWN.items()):
                rng = np.random.default_rng(300 + k)
                walk = np.cumsum((0.0014 if k % 4 else 0.0004) + rng.normal(0, 0.018 + 0.002 * (k % 9), len(idx)))
                cols[a] = px * np.exp(walk - walk[-1])
            close, others = pd.DataFrame(cols, index=idx), self._multi_close()[acces.codes()]
            DemoData._cryptos = close
            volume = pd.DataFrame(5e7, index=idx, columns=close.columns)
            volume["wif"] = 2e6                                                       # trop peu échangée : suivie seulement
            frame = sections_rejeu.build(close, volume, others)
            since = (idx[-1] - pd.Timedelta(days=90)).date().isoformat()
            universe = [{"day": since, "cryptos": list(BASE_PRICES)}]
            names = {**{a: ASSET_NAMES[a][0].title() for a in BASE_PRICES}, **{a: n for a, (_px, n) in FOLLOWED.items()}}
            DemoData._sections = {
                "day": idx[-1].date().isoformat(), "since": since, "choices": [], "names": names,
                "table": catalogue.complete(capital_minimum.rows(frame), close, volume, others, names),
                "trial": sections_suivi.follow(frame, sections.trials([], since)[0], universe)}
        return DemoData._sections

    def _everything(self, live: bool = False) -> Dict[str, Any]:
        book = self._sections_book()
        seen = catalogue.view(book, self.market.everything()[0] if live else None, catalogue.regional(self._brvm_book(), ""))
        return sections_vue.marked(seen, book, {"history": self._chosen, "unreadable": False}, list(BASE_PRICES))

    def values(self, section: str = "") -> Dict[str, Any]:
        return one_section(self._everything(live=True), section)

    def sparks(self, keys: str, window: str = "1y") -> Dict[str, Any]:
        """Les courbes des cartes : les cours d'exemple qui font le catalogue."""
        self._sections_book()
        kept = {**{a + acces.QUOTE: s for a, s in DemoData._cryptos.items()}, **dict(self._multi_close().items())}
        return sparks_view(keys, window, lambda key: kept.get(key, pd.Series(dtype=float)))

    def rows(self) -> List[Dict[str, Any]]:
        return self._everything()["rows"]

    def overview(self) -> Dict[str, Any]:
        return brief(self._everything())

    def value(self, key: str) -> Optional[Dict[str, Any]]:
        return one_value(self._everything(), key)

    def followed(self) -> List[str]:
        return sections_suivi.followed(self._sections_book(), list(BASE_PRICES))

    def sections(self) -> Dict[str, Any]:
        told = {"history": self._chosen, "unreadable": False}
        return sections_vue.view(self._sections_book(), told, list(BASE_PRICES))

    def save_sections(self, wanted: Any, capital: Any) -> Dict[str, Any]:
        """Un choix gardé en mémoire : comme le vrai panneau, le portefeuille
        fictif le suit à la lecture suivante, qui n'a pas lieu en démonstration."""
        base, now = sections.current(self._chosen), datetime.now(timezone.utc)
        self._chosen = [sections.asked(wanted, capital, base, self.followed(), now)]
        return self.sections()

    _analyste: Optional[Dict[str, Any]] = None

    def analyste(self) -> Dict[str, Any]:
        """L'analyste des matières premières sur les cours d'exemple, avec une
        mémoire vide (aucune IA en démonstration)."""
        if DemoData._analyste is None:
            close = self._multi_close()
            DemoData._analyste = analyste.run(close, close.index[-1].to_pydatetime() + timedelta(hours=20), {})
        return DemoData._analyste

    def geo(self) -> Dict[str, Any]:
        return profil.geo_data(profil.profile({}))

    @staticmethod
    def locate(lat: Any, lon: Any) -> Dict[str, Any]:
        return geo_locate(lat, lon)

    def payments(self, country: str = "") -> Dict[str, Any]:
        return paiements.view(country, None)

    _exchange_rows: Optional[List[Dict[str, Any]]] = None

    def exchanges(self) -> Dict[str, Any]:
        """Bourses du monde d'exemple : la vraie structure de chaque place,
        des indices de démonstration et des pages officielles d'exemple (cours
        inventés, sauf la forme)."""
        now = datetime.now(timezone.utc)
        day = bourses.session_day(now)
        close = self._multi_close()
        if DemoData._exchange_rows is None:
            codes = [c for x in bourses.EXCHANGES for c in bourses.index_codes(x) if c in close.columns]
            DemoData._exchange_rows = multi_actifs.summary(close[list(dict.fromkeys(codes))])
        official = {
            "ngx": {"session": day, "sessions": 3, "error": "", "indices": [{"name": "NGX All-Share (ASI)", "close": 245685.87,
                                                                           "change": 0.42}],
                    "stocks": [{"symbol": "EXEMPLE1", "name": "Exemple Banque", "close": 111.0, "change": -0.89},
                               {"symbol": "EXEMPLE2", "name": "Exemple Ciment", "close": 1323.0, "change": 2.4}]},
            "nse_ke": {"session": day, "sessions": 3, "error": "", "stocks": [],
                       "indices": [{"name": "NSE All Share (NASI)", "close": 235.94, "change": -0.27},
                                   {"name": "NSE 20", "close": 4122.09, "change": -0.15}]},
            "casablanca": {"session": day, "sessions": 3, "error": "",
                           "indices": [{"name": "MASI", "close": 16764.82, "change": -0.7},
                                       {"name": "MASI 20", "close": 1249.36, "change": -0.51}],
                           "stocks": [{"name": "Exemple Assurance", "close": 5222.0, "change": 3.0}]},
            "bvmac": {"session": day, "sessions": 3, "error": "",
                      "indices": [{"name": "BVMAC All Share", "close": 1124.02, "change": 0.0}],
                      "stocks": [{"symbol": "EXM", "name": "Exemple Palmeraie", "close": 49000.0, "change": None}]}}
        demo_study = {"design": {"rule_cagr": 1.2, "rule_dd": -3.5, "rule_calmar": 0.34, "trades": 21, "hold_cagr": 4.1,
                                 "hold_dd": -38.6, "hold_calmar": 0.11},
                      "verify": {"rule_cagr": -0.5, "rule_dd": -4.7, "rule_calmar": -0.11, "trades": 12,
                                 "hold_cagr": 5.2, "hold_dd": -16.7, "hold_calmar": 0.31}, "holds": False,
                      "end": day, "code": "cac40"}
        book = {"official": official, "study": {"for": now.isoformat(timespec="seconds"), "rows": {"euronext": demo_study}}}
        return bourses.view(book, close, {"rows": DemoData._exchange_rows}, now, self._brvm_book(), cache="",
                            brvm_cache="")

    def market_info(self, code: str, days: int = 0) -> Dict[str, Any]:
        return market_view(code, self._multi_close(), days, self.value(code))

    def levier(self) -> Dict[str, Any]:
        """Étude du levier d'exemple (même forme que BotData.levier), jugée par
        la vraie règle de levier.py."""
        def per(cagr: float, dd: float, calmar: float, borrow: float) -> Dict[str, float]:
            return {"cagr_pct": cagr, "max_dd_pct": dd, "calmar": calmar, "borrow_pct": borrow}
        rows: List[Dict[str, Any]] = [
            {"name": levier.BASE, "lev": 1.0, "adaptive": False,
             "periods": [per(41.2, -25.4, 1.62, 0), per(32.0, -33.6, 0.95, 0)]},
            {"name": "1,25× fixe", "lev": 1.25, "adaptive": False,
             "periods": [per(51.4, -31.5, 1.63, 5), per(38.9, -40.3, 0.97, 19)]},
            {"name": "2× fixe", "lev": 2.0, "adaptive": False,
             "periods": [per(79.2, -48.7, 1.63, 18), per(55.3, -57.1, 0.97, 32)]},
            {"name": levier.ADAPTIVE_NAME, "lev": levier.ADAPTIVE, "adaptive": True,
             "periods": [per(47.9, -39.7, 1.21, 7), per(38.3, -37.8, 1.01, 19)]}]
        for r in rows:
            r["why"] = "" if r is rows[0] else levier.refusal(r, rows[0])
        allowed, policy, text = levier.decide(rows)
        day = datetime.now(timezone.utc).date().isoformat()
        return {"day": day, "allowed": allowed, "policy": policy, "text": text, "rows": rows,
                "periods": [list(levier.DESIGN), [levier.VERIFY_START, day]], "rate": levier.BORROW_RATE,
                "exposure_pct": [17.0, 33.1]}

    def evenements(self) -> Dict[str, Any]:
        """Calendrier économique d'exemple (même forme que BotData.evenements)."""
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        rows = (("FOMC Meeting Minutes", 30, "", ""), ("CPI m/m", 54, "0.3%", "0.4%"),
                ("Unemployment Claims", 54, "226K", "231K"), ("Retail Sales m/m", 78, "0.4%", "0.6%"))
        return {"events": [{"title": t, "label": evenements.label(t), "forecast": f, "previous": p,
                            "at": (now + timedelta(hours=h)).isoformat(timespec="minutes")} for t, h, f, p in rows],
                "reaction": {"days": 4, "ratio": None, "text": "4 jour(s) d'annonce mesuré(s) ; conclusion à partir de 10"},
                "fetched_at": now.isoformat(timespec="seconds"), "error": ""}

    def savoir(self) -> Dict[str, Any]:
        """Noyau de savoir de démonstration (même forme que savoir.summary)."""
        at = datetime.now(timezone.utc).replace(minute=5, second=0, microsecond=0).isoformat()
        scores = [{"source": "Fear & Greed", "weeks": 389, "rate": 0.537, "chance": 0.488, "edge": 0.049,
                   "t": 1.96, "verdict": "hasard"},
                  {"source": "Presse spécialisée", "weeks": 6, "rate": 0.58, "chance": 0.5, "edge": 0.08,
                   "t": 1.1, "verdict": "observation"},
                  {"source": "Hacker News", "weeks": 6, "rate": 0.47, "chance": 0.5, "edge": -0.03,
                   "t": -0.5, "verdict": "observation"}]
        return {"counts": {"docs": 1840, "today": 312, "views": 4210, "sources": 9, "mb": 1.4,
                           "kinds": {"presse": 96, "recherche": 118, "forum": 74, "social": 16, "tendance": 8}},
                "text": "1 840 connaissances gardées (312 aujourd'hui), 9 sources suivies, aucune source "
                        "prouvée pour l'instant ; en observation : Presse spécialisée (6 semaine(s) sur 20)",
                "kinds": {"articles de presse": 96, "résultats de moteurs de recherche": 118,
                          "messages de forums": 74, "relevés de réseau social": 16, "tendances": 8},
                "last_run": {"at": at, "read": {"Presse spécialisée": 75, "Google Actualités": 100,
                                                "Bing Actualités": 12, "Investing.com": 50, "Hacker News": 40,
                                                "Mastodon": 2, "Tendances CoinGecko": 2, "Fear & Greed": 1},
                             "errors": {}},
                "bilan": {"scores": scores, "opinion": {}, "holds": {}, "influence": True,
                          "record": {"checked": 0, "helped": 0, "avg_pct": None}, "proven": []},
                "recent": [],
                "libre": {"equity": 103.4, "pct": 3.4, "main_pct": 1.2, "positions": ["sol", "xrp"],
                          "rules": {"buy": 0.3, "sell": -0.2, "stop": 0.08},
                          "notes": ["achète XRP (avis +0,42)"], "trades": 4,
                          "top_sources": [["Presse spécialisée", 1.8], ["Google Actualités", 1.2], ["Hacker News", 0.7]],
                          "curve": [], "text": "Bot libre (argent fictif) : 103,40 USDT (+3,4 % depuis le "
                                              "06/10/2026), 2 position(s) ; bot principal : +1,2 %"}}

    def log_tail(self, lines: int = 300) -> List[str]:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        return [f"{now},000 [INFO] [HEARTBEAT] capital 10 420,00 USDT (+4,20 %) | régime BTC HAUSSIER "
                "(démonstration)",
                f"{now},000 [WARNING] [PAPER] ADA/USDT : prix indisponible (exemple)",
                f"{now},000 [INFO] [DAILY] TrendGuard — 6 positions (exemple)"]


class DemoControl:
    def __init__(self) -> None:
        self._state = "running"
        self._autostart = True

    def autonomy(self) -> Dict[str, Any]:
        return {"supervisor": {"running": self._state == "running", "state": "running", "restarts": 1,
                               "last_exit": {"code": 1, "at": (datetime.now(timezone.utc)
                                                               - timedelta(days=3)).isoformat(),
                                             "stalled": False},
                               "since": (datetime.now(timezone.utc) - timedelta(days=5)).isoformat(),
                               "next_start": None},
                "off": self._state != "running", "autostart": self._autostart, "os": "windows",
                "keep_awake": True}

    def set_autostart(self, enabled: bool) -> Tuple[bool, str]:
        self._autostart = bool(enabled)
        return True, ("Démarrage automatique activé (démonstration)." if enabled
                      else "Démarrage automatique désactivé (démonstration).")

    def state(self) -> str:
        return self._state

    def start(self) -> Tuple[bool, str]:
        if self._state == "running":
            return False, "Le bot est déjà en marche."
        self._state = "running"
        return True, "Automatisation démarrée (démonstration)."

    def stop(self) -> Tuple[bool, str]:
        if self._state == "stopped":
            return False, "Le bot est déjà arrêté."
        self._state = "stopped"
        return True, "Arrêt demandé (démonstration)."


# Actualités d'exemple (aucun réseau) : titres marqués « exemple ».
DEMO_NEWS = (
    ("crypto", "fr", "Journal du Coin", "Bitcoin : les ETF enregistrent une semaine d'entrées record", ["btc"], ["ETF"]),
    ("finance", "en", "CNBC", "Stocks edge higher as investors await the Fed's rate decision", [], ["macro"]),
    ("crypto", "en", "CoinDesk", "Cardano developers ship a major network upgrade", ["ada"], []),
    ("finance", "fr", "Le Monde", "La BCE maintient ses taux directeurs, l'inflation ralentit en zone euro", [], ["macro"]),
    ("crypto", "en", "Cointelegraph", "Chainlink expands its oracle network to three new blockchains", ["link"], []),
    ("crypto", "fr", "Cryptoast", "Un protocole DeFi victime d'un piratage, Aave suspend un marché par précaution",
     ["aave"], ["hack"]),
    ("commodities", "en", "CNBC", "Oil slips as supply worries ease; gold holds near its highs", [], []),
    ("crypto", "en", "Decrypt", "Ethereum layer-2 activity hits a new all-time high", ["eth"], []),
    ("indices", "fr", "Google Actualités", "Le CAC 40 termine en hausse, porté par le luxe et les banques", [], []),
    ("stocks", "fr", "Google Actualités", "Toyota relève ses objectifs de ventes, son action grimpe à Tokyo", [], []),
    ("crypto", "fr", "Journal du Coin", "Litecoin : le nombre d'adresses actives grimpe de 12 % sur un mois", ["ltc"], []),
    ("bonds", "en", "CNBC", "Treasury yields rise after stronger-than-expected jobs data", [], ["macro"]),
    ("crypto", "en", "CoinDesk", "Stablecoin supply climbs above a new record as trading volumes recover", [],
     ["stablecoin"]),
    ("crypto", "fr", "Cryptoast", "Polkadot : la feuille de route 2027 dévoilée", ["dot"], []),
    ("forex", "fr", "Le Monde", "Le dollar recule face à l'euro après les propos de la Fed", [], ["macro"]),
    ("stocks", "fr", "Google Actualités", "BRVM : Sonatel et Ecobank portent la séance à Abidjan", [], []),
    ("crypto", "en", "Decrypt", "Stellar partners with a payments firm for cross-border transfers", ["xlm"], []),
    ("indices", "en", "CNBC", "Tech stocks lead Nasdaq to a fresh record close", [], []),
)
DEMO_QUOTES = (("sp500", "S&P 500", "", 7743.0, 0.42), ("nasdaq", "Nasdaq", "", 27068.0, 0.81),
               ("dow", "Dow Jones", "", 51828.0, 0.12), ("cac40", "CAC 40", "", 8077.0, -0.35),
               ("gold", "Or (once, $)", "$", 4295.0, 0.55), ("oil", "Pétrole WTI ($)", "$", 93.3, -1.2),
               ("eurusd", "Euro / dollar", "", 1.1384, -0.03), ("dxy", "Indice dollar", "", 101.0, 0.08),
               ("us10y", "Taux US 10 ans", "%", 5.18, 1.1), ("vix", "VIX (volatilité)", "", 14.9, -3.4))


class DemoNews:
    def snapshot(self) -> Dict[str, Any]:
        """Actualités et marchés fictifs du mode démonstration."""
        now = datetime.now(timezone.utc)
        items = []
        for k, (cat, lang, src, title, assets, topics) in enumerate(DEMO_NEWS):
            items.append({"title": f"{title} (exemple)", "url": "https://www.example.com/",
                          "source": src, "via": src, "category": cat, "lang": lang,
                          "summary": "Article fictif du mode démonstration : les vraies actualités "
                                     "s'affichent quand le panneau tourne avec le bot.",
                          "published": (now - timedelta(minutes=7 + 23 * k)).isoformat(),
                          "assets": assets, "topics": topics,
                          "alert": "hack" in topics and bool(assets)})
        quotes = []
        for qid, name, unit, px, chg in DEMO_QUOTES:
            rnd = random.Random(qid)
            closes, v = [], px / (1 + chg / 100) * 0.97
            for _ in range(21):
                v *= 1 + rnd.gauss(0.0015, 0.008)
                closes.append(round(v, 4))
            closes.append(px)
            quotes.append({"id": qid, "name": name, "unit": unit, "price": px, "change_pct": chg,
                           "closes": closes, "at": now.isoformat(), "source": "démonstration"})
        sources = [{"name": n, "category": c, "lang": lg, "ok": True, "count": 4}
                   for n, c, lg in (("CoinDesk", "crypto", "en"), ("Journal du Coin", "crypto", "fr"),
                                    ("CNBC", "finance", "en"), ("Le Monde", "finance", "fr"))]
        return {"items": items, "sources": sources, "loading": False, "updated": now.isoformat(),
                "markets": {"quotes": quotes, "errors": [],
                            "crypto": {"market_cap_usd": 3.42e12, "market_cap_change_24h_pct": 1.35,
                                       "volume_24h_usd": 1.18e11, "btc_dominance_pct": 57.8,
                                       "eth_dominance_pct": 11.9, "active_cryptos": 21642},
                            "fear_greed": {"value": 74, "label": "Avidité",
                                           "history": [48 + (i * 7) % 30 for i in range(29)] + [74]}}}


def demo_report() -> Dict[str, Any]:
    """Rapport quotidien d'exemple (mode démonstration), même forme que
    trendguard/report.py."""
    from trendguard import report, report_render

    now = datetime.now(timezone.utc).replace(hour=0, minute=31, second=5, microsecond=0)
    ok, warn, info = True, False, None
    sections: List[Dict[str, Any]] = [
        {"title": "Sécurité", "checks": [
            report.chk("Secrets hors de GitHub", ok, "fichier .env exclu de GitHub, jamais publié"),
            report.chk("Droits du fichier des secrets", ok, "réservé à votre compte (exemple)"),
            report.chk("Secrets dans le dépôt GitHub", ok, "aucune clé ni aucun mot de passe"),
            report.chk("Secrets dans les journaux", ok, "aucun secret dans les journaux"),
            report.chk("Secrets dans l'historique des commandes", ok,
                       "aucun secret dans les commandes tapées (PowerShell, terminal, Python)"),
            report.chk("Clé API Binance", info, "absente (normal en Démo)"),
            report.chk("Chiffrement du disque", ok, "C: actif (exemple)"),
            report.chk("Sauvegarde de la base", ok, "faite (812 Ko, intégrité vérifiée), 14 jours gardés",
                       action="base sauvegardée (exemple)"),
            report.chk("Pare-feu Windows", ok, "actif sur tous les réseaux")]},
        {"title": "Santé du bot (le fond)", "checks": [
            report.chk("Bot en marche", ok, "en marche"),
            report.chk("Décision du jour", ok, "prise à 00:02:41 UTC"),
            report.chk("Veille du PC (sur secteur)", warn, "mise en veille : après 30 min",
                       "Paramètres Windows ▸ Alimentation : sur secteur, mise en veille « Jamais » "
                       "(exemple).")]},
        {"title": "Compétences acquises", "checks": [
            report.chk("Apprentissage libre", info, "carnets : normale apprise pour 21 crypto(s) (exemple)")]},
        {"title": "Code, journal et panneau (la forme)", "checks": [
            report.chk("Code du bot", ok, "identique à la version publiée"),
            report.chk("Qualité du code (ruff)", ok, "aucun problème")]}]
    allc = [c for s in sections for c in s["checks"]]
    r = {"ready": True, "running": False, "day": now.date().isoformat(),
         "generated_at": now.isoformat(timespec="seconds"), "mode": "paper",
         "score": {"ok": sum(1 for c in allc if c["ok"] is True),
                   "warn": sum(1 for c in allc if c["ok"] is False),
                   "info": sum(1 for c in allc if c["ok"] is None), "total": len(allc)},
         "verdict": "1 point(s) à corriger",
         "motif": "rapport de la nuit (00:30 UTC)",
         "security": report.score_of(sections[0]["checks"]),
         "changes": ["corrigé : Pare-feu Windows (exemple)"],
         "actions": [c["action"] for c in allc if c.get("action")],
         "recommendations": [c["reco"] for c in allc if c.get("reco")],
         "proposals": ["Amélioration quotidienne (exemple) — https://github.com/"],
         "history": [{"day": f"2026-09-{d:02d}", "ok": ok_, "warn": 1, "total": 12}
                     for d, ok_ in ((26, 8), (27, 9), (28, 9), (29, 10))],
         "sections": sections,
         "delivery": {"email": {"at": now.timestamp(), "ok": True, "error": None}}}
    r["text"] = report_render.render_text(r)
    r["short"] = report_render.render_short(r)
    return r
