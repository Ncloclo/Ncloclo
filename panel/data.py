"""Lecture seule des données du bot pour le panneau : état, historique du
capital, positions, trades, veille et journal. La base SQLite est ouverte
en lecture seule : le bot peut tourner en même temps, rien n'est modifié."""

from __future__ import annotations

import json
import os
import pathlib
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import pandas as pd

import v29
from trendguard import (
    acces,
    analyste,
    analyste_ia,
    attribution,
    bibliotheque,
    bourses,
    brvm,
    catalogue,
    clotures,
    courtiers,
    evenements,
    levier,
    libre,
    modeles,
    multi_actifs,
    paiements,
    pays,
    pistes,
    profil,
    reglages,
    savoir,
    sections,
    sections_suivi,
    sections_vue,
)
from trendguard import market_watch as mw
from trendguard.config import GuardConfig
from trendguard.journal import silent_logger
from trendguard.systeme import known_state, read_state

from .market import Market


def _ro(path: str) -> Optional[sqlite3.Connection]:
    if not path or path == ":memory:" or not os.path.exists(path):
        return None
    uri = pathlib.Path(os.path.abspath(path)).as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True, timeout=5)


def reasoning_view(st: Dict[str, Any]) -> Dict[str, Any]:
    """Raisonnement du bot (décision du jour, historique, achats différés)."""
    pending = [{"asset": a, "reason": e.get("reason"), "tries": e.get("tries"),
                "until": e.get("until")}
               for a, e in sorted((st.get("pending_entries") or {}).items())]
    return {"current": st.get("reasoning"),
            "history": list(reversed(st.get("reasoning_log") or []))[:30],
            "pending": pending}


def merge_buys(state: Dict[str, Any], holdings: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Tous les achats du bot, du plus ancien au plus récent : journal des
    achats (écrit par le bot à l'instant de chaque achat), complété par les
    trades clos et les positions ouvertes pour les achats plus anciens.
    Un même achat vu deux fois (à moins de 30 min d'écart) n'est gardé
    qu'une fois."""
    out: List[Dict[str, Any]] = []

    def add(asset: Any, date: Any, price: Any, qty: Any = None, cost: Any = None,
            note: str = "") -> None:
        t = _ts(date)
        if t is None or not asset or not price:
            return
        if any(b["asset"] == asset and abs(b["t"] - t) < 1800 for b in out):
            return
        out.append({"asset": asset, "date": date, "t": t, "price": float(price),
                    "qty": qty, "cost": cost, "note": note})
    for b in state.get("buys") or []:
        add(b.get("asset"), b.get("date"), b.get("price"), b.get("qty"), b.get("cost"),
            b.get("note") or "")
    for h in holdings:
        add(h.get("asset"), h.get("entry_date"), h.get("entry"), h.get("qty"), h.get("cost"))
    for tr in state.get("trades") or []:
        add(tr.get("asset"), tr.get("entry_date"), tr.get("entry"))
    out.sort(key=lambda b: b["t"])
    return out


def watch_summary(rep: Dict[str, Any]) -> Dict[str, Any]:
    """Ce que la page Veille montre du dernier rapport : indicateurs,
    actualités lues, état de chaque IA consultée."""
    ind = rep.get("indicators") or {}
    providers = [{"label": mw.PROVIDER_BY_NAME[n].label if n in mw.PROVIDER_BY_NAME else n,
                  "ok": bool(r.get("ok")), "error": r.get("error")}
                 for n, r in sorted((rep.get("providers") or {}).items())]
    return {"day": rep.get("day"), "generated": rep.get("generated"), "items": rep.get("items"),
            "fear_greed": ind.get("fear_greed"), "fear_greed_label": ind.get("fear_greed_label"),
            "usdc_usdt": ind.get("usdc_usdt"), "providers": providers,
            # Contrats à terme de Binance (trendguard/derives.py) : financement,
            # intérêt ouvert, comptes acheteurs.
            "derives": ind.get("derives"),
            "errors": list(rep.get("errors") or [])}


def ai_summary() -> Dict[str, List[str]]:
    """IA de la veille : celles dont une clé est enregistrée (leur nom
    seulement, jamais la clé) et celles qu'on peut ajouter."""
    have = [p.label for p, _key, _model in mw.configured()]
    return {"configured": have, "possible": [p.label for p in mw.PROVIDERS]}


def _ts(value: Any) -> Optional[int]:
    """Horodatage ISO → secondes UNIX (UTC)."""
    dt = v29._parse_iso(str(value)) if value else None
    return int(dt.timestamp()) if dt else None


SPARKS = 80                                          # courbes de cartes rendues d'un coup, au plus
_KEY = re.compile(r"[a-z0-9_]+(/usdt)?")             # une valeur du catalogue : jamais un chemin


def sparks_view(keys: str, window: str, closes: Callable[[str], pd.Series]) -> Dict[str, Any]:
    """Les courbes de cartes : les clôtures de ces valeurs (« btc/usdt,or »,
    SPARKS au plus) sur `window`, éclaircies ; une valeur sans historique n'y
    est pas. `closes` : les clôtures gardées d'une valeur."""
    window = window if window in multi_actifs.SPARK_SESSIONS else "1y"
    asked = [k for k in keys.split(",") if _KEY.fullmatch(k)][:SPARKS]
    curves = {k: multi_actifs.spark(closes(k), window, sessions_of=multi_actifs.SPARK_DAYS if k.endswith(acces.QUOTE) else None)
              for k in asked}
    return {"window": window, "sparks": {k: v for k, v in curves.items() if len(v) > 1}}


def market_view(code: str, close: pd.DataFrame, days: int, value: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Fenêtre de détail d'un marché : son état, les points de son graphique
    (clôture, moyenne de 150 séances, niveau de cassure) et sa ligne du
    catalogue. Elle s'arrête à la même séance que cette ligne : une séance
    encore ouverte, déjà dans le fichier, n'est pas une clôture."""
    if code not in multi_actifs.NAME:
        raise ValueError("marché inconnu")
    s = close[code].dropna() if code in close.columns else pd.Series(dtype=float)
    if s.empty:
        raise ValueError("historique pas encore lu : première lecture avec le noyau de savoir")
    if value and value["day"]:
        s = s.loc[:value["day"]]
    return {"detail": multi_actifs.market_detail(code, s), "points": multi_actifs.market_points(s, max(0, min(int(days), 4000))),
            "sma": multi_actifs.REGIME_N, "breakout_n": 30, "value": value}


def brief(seen: Dict[str, Any]) -> Dict[str, Any]:
    """Le catalogue sans ses lignes : ce que lit le tableau de bord."""
    return {k: v for k, v in dict(seen, count=len(seen["rows"])).items() if k not in ("rows", "missing")}


def one_value(seen: Dict[str, Any], key: str) -> Optional[Dict[str, Any]]:
    """Une ligne du catalogue, avec où elle s'achète et sa position dans le
    portefeuille fictif de vos sections."""
    row = next((r for r in seen["rows"] if r["key"] == key), None)
    if row is None:
        return None
    held = (seen["trial"] or {}).get("positions") or []
    return dict(sections_vue.told_value(row), position=next((p for p in held if p["key"] == key), None))


def one_section(seen: Dict[str, Any], section: str) -> Dict[str, Any]:
    """Le catalogue, ou une seule de ses six sections."""
    return dict(seen, rows=[r for r in seen["rows"] if r["section"] == section]) if section else seen


def geo_locate(lat: Any, lon: Any) -> Dict[str, Any]:
    """Position (latitude, longitude) → ville la plus proche et son pays."""
    try:
        la, lo = float(lat), float(lon)
    except (TypeError, ValueError):
        raise ValueError("position illisible")
    found = profil.nearest_city(la, lo)
    if found is None:
        raise ValueError("table des villes indisponible")
    return found


class BotData:
    def __init__(self, gcfg: Any, market: Market):
        self.g = gcfg
        self.market = market
        self.multi_cache = os.path.join(v29.FILES_DIR, "data_multi")       # suivi quotidien (collecte.py)
        self.brvm_cache = os.path.join(v29.FILES_DIR, "data_brvm")         # séances de la BRVM gardées par le bot
        self.crypto_cache = os.path.join(v29.FILES_DIR, sections_suivi.CACHE)       # bougies de toutes les cryptos suivies
        self._kept: Dict[str, Tuple[float, pd.Series]] = {}                # valeur -> (date du fichier, clôtures)
        self._countries: Dict[str, Tuple[Any, Dict[str, Any]]] = {}        # durée -> (ce qui a été lu, page des pays)

    # ---------- État ----------

    def state(self) -> Dict[str, Any]:
        """L'état du bot ; illisible, systeme.UnreadableState : le panneau dit
        la panne (503), au lieu de montrer un bot arrêté sans position."""
        return read_state(self.g.db_file)

    def _applied(self, state: Optional[Dict[str, Any]] = None) -> GuardConfig:
        """La configuration, avec les cryptos que le bot suit vraiment
        (reglages.as_applied) ; `state` : son état, s'il est déjà lu."""
        return reglages.as_applied(self.g, known_state(self.state)[0] if state is None else state)

    def equity(self, days: int = 90, max_points: int = 1500) -> List[Dict[str, float]]:
        """Courbe du capital de l'essai en cours : les relevés d'avant son
        départ (`started_at` ; un essai paper à un autre capital, par
        exemple) n'y sont jamais mêlés."""
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        born = self.state().get("started_at")
        if isinstance(born, str) and born > since:
            since = born
        con = _ro(self.g.db_file)
        if con is None:
            return []
        try:
            rows = con.execute("SELECT ts, equity FROM equity WHERE mode=? AND ts>=? "
                               "ORDER BY id", (self.g.run_mode, since)).fetchall()
        except sqlite3.Error:
            rows = []
        finally:
            con.close()
        pts = [{"t": t, "v": round(float(v), 2)} for ts, v in rows
               if v is not None and (t := _ts(ts)) is not None]
        step = max(1, len(pts) // max_points)
        return pts[::step] if step > 1 else pts

    # ---------- Positions et trades ----------

    def holdings(self, state: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        state = self.state() if state is None else state
        out: List[Dict[str, Any]] = []
        if self.g.run_mode == "paper":
            for a, h in sorted((state.get("paper") or {}).get("holdings", {}).items()):
                out.append({"asset": a, "qty": h["qty"], "entry": h["entry"], "stop": h["stop"],
                            "disaster": h.get("disaster"), "risk": h["risk_quote"],
                            "cost": h.get("cost"), "entry_date": h.get("entry_date")})
            return out
        if not os.path.exists(self.g.db_file):
            return out
        store = v29.Store(self.g.db_file, silent_logger("trendguard.panel.store"))
        try:
            for base in self._applied(state).universe:
                ctx = store.load_context(key=f"ctx:{base}/{self.g.quote}")
                if ctx and ctx.position.in_position:
                    p = ctx.position
                    out.append({"asset": base.lower(), "qty": p.amount_held, "entry": p.buy_price,
                                "stop": p.soft_stop or p.sl_price, "disaster": p.sl_price,
                                "risk": p.risk_quote_initial,
                                "cost": p.cost_basis * p.amount_held, "entry_date": p.opened_at})
        finally:
            store.close()
        return out

    def positions(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        rows = self.holdings(state)
        prices: Dict[str, Dict[str, float]] = {}
        stale = False
        if rows:
            try:
                prices, stale = self.market.tickers([r["asset"] for r in rows])
            except Exception:
                stale = True
        for r in rows:
            px = (prices.get(r["asset"]) or {}).get("price")
            r["price"] = px
            if px:
                r["pnl_pct"] = round((px / r["entry"] - 1) * 100, 2)
                r["r"] = round((px - r["entry"]) * r["qty"] / r["risk"], 2) if r["risk"] else None
                r["stop_dist_pct"] = round((px - r["stop"]) / px * 100, 2)
        return {"positions": rows, "stale": stale}

    def selection_request(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        from trendguard.selection import read_selection
        state = self.state() if state is None else state
        return read_selection(self._applied(state), state.get("selection"))

    def save_selection(self, mode: str, manual: List[str]) -> Dict[str, Any]:
        from trendguard.selection import write_selection
        return write_selection(self._applied(), mode, manual)

    def buys(self, state: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        state = self.state() if state is None else state
        return merge_buys(state, self.holdings(state))

    def trades(self, state: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
        state = self.state() if state is None else state
        return list(reversed(state.get("trades", [])))[:300]

    def analyse(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Analyse du portefeuille (page Positions) : d'où viennent les
        résultats (positions au cours du moment), risque d'un jour, tests de
        résistance et qualité des données de la dernière décision."""
        state = self.state() if state is None else state
        pos = self.positions(state)["positions"]
        open_pnl = {p["asset"]: (p["price"] - p["entry"]) * p["qty"] for p in pos if p.get("price")}
        return {"attribution": attribution.attribution(state.get("trades") or [], open_pnl),
                "risque": state.get("risque_jour") or {}, "stress": state.get("stress") or {},
                "qualite": state.get("qualite") or {}}

    # ---------- Veille et journal ----------

    def watch(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        state = self.state() if state is None else state
        text, rep = "", {}
        con = _ro(getattr(self.g, "watch_db", "") or mw.DEFAULT_DB)
        if con is not None:
            try:
                row = con.execute("SELECT report FROM reports ORDER BY day DESC LIMIT 1").fetchone()
                if row:
                    rep = json.loads(row[0])
                    text = mw.render(rep)
            except (sqlite3.Error, KeyError, ValueError):
                text, rep = "", {}
            finally:
                con.close()
        vetoes = [dict(v, asset=a) for a, v in sorted((state.get("vetoes") or {}).items())]
        return {"last": state.get("last_watch"), "vetoes": vetoes, "report_text": text,
                "report": watch_summary(rep), "ai": ai_summary(), "savoir": self.savoir(),
                "evenements": self.evenements(state), "modeles": self.modeles(),
                "bibliotheque": self.bibliotheque(), "marches": self.marches(), "levier": self.levier(),
                "macro": self.macro()}

    def macro(self) -> Optional[Dict[str, Any]]:
        """Indicateurs de marché du jour (lecture seule) : VIX, dollar, taux
        américains ; None tant qu'ils n'ont pas été lus."""
        view = self._multi_book().get("macro")
        return dict(view, line=multi_actifs.describe_macro(view)) if isinstance(view, dict) and view else None

    def _open_savoir(self) -> Any:
        """Le noyau de savoir ouvert en lecture seule (à refermer), ou None :
        désactivé, pas encore créé ou illisible."""
        path = getattr(self.g, "savoir_db", "") or savoir.DEFAULT_DB
        if not getattr(self.g, "savoir", False) or not os.path.exists(path):
            return None
        try:
            return savoir.Memory(path, readonly=True)
        except sqlite3.Error:
            return None

    def _from_savoir(self, *keys: str) -> Optional[List[Any]]:
        """Valeurs gardées dans le noyau de savoir (lecture seule) ; None sans
        noyau de savoir ou s'il est illisible."""
        memory = self._open_savoir()
        if memory is None:
            return None
        try:
            return [memory.get(k) for k in keys]
        except (sqlite3.Error, ValueError):
            return None
        finally:
            memory.close()

    def levier(self) -> Optional[Dict[str, Any]]:
        """Étude du levier (lecture seule) : levier permis par la règle du bot
        et chaque politique étudiée ; jamais appliqué. None sans noyau de savoir."""
        got = self._from_savoir(levier.KEY)
        if got is None:
            return None
        book = got[0] if isinstance(got[0], dict) else {}
        return {"day": book.get("day"), "allowed": book.get("allowed", 1.0), "policy": book.get("policy") or "",
                "text": book.get("text") or "", "rows": book.get("rows") or [],
                "periods": book.get("periods") or [], "rate": book.get("rate", levier.BORROW_RATE),
                "exposure_pct": book.get("exposure_pct") or []}

    def _multi_close(self, codes: Sequence[str]) -> pd.DataFrame:
        """Clôtures de ces marchés hors cryptos, sur leur calendrier commun."""
        read = {c: self._closes(c) for c in codes}
        return multi_actifs.together({c: s for c, s in read.items() if len(s)})

    def _closes(self, key: str) -> pd.Series:
        """Les clôtures gardées d'une valeur : une crypto (« btc/usdt »), une
        action de la BRVM (« brvm_snts ») ou un autre marché (« or ») ; un
        fichier n'est relu que s'il a changé."""
        if key.endswith(acces.QUOTE):
            folder, code, read = self.crypto_cache, key.removesuffix(acces.QUOTE), sections_suivi.closes
        elif key.startswith("brvm_"):
            folder, code, read = self.brvm_cache, key.removeprefix("brvm_"), brvm.closes
        else:
            folder, code, read = self.multi_cache, key, clotures.read
        path = os.path.join(folder, f"{code}.csv")
        stamp = os.path.getmtime(path) if os.path.exists(path) else 0.0
        if self._kept.get(key, (None,))[0] != stamp:
            self._kept[key] = (stamp, read(path))
        return self._kept[key][1]

    def _multi_book(self) -> Dict[str, Any]:
        got = self._from_savoir(multi_actifs.KEY)
        return got[0] if got and isinstance(got[0], dict) else {}

    def countries(self, window: str = "1y") -> Dict[str, Any]:
        """Page des pays du monde (lecture seule) : classement MSCI, indice,
        devise, indicateurs de la Banque mondiale. Refaite seulement quand un
        cours ou un carnet a changé."""
        got = self._from_savoir(pays.KEY, brvm.KEY)
        book = got[0] if got and isinstance(got[0], dict) else {}
        regional = brvm.composite(got[1] if got else None)
        for code in pays.MARKETS:
            self._closes(code)
        seen = ([self._kept[c][0] for c in pays.MARKETS], book.get("fetched_at"), book.get("error"), regional)
        if self._countries.get(window, (None,))[0] != seen:
            self._countries[window] = (seen, pays.countries_view(self._multi_close(pays.MARKETS), book, window, regional))
        return self._countries[window][1]

    def brvm(self) -> Dict[str, Any]:
        """Page BRVM (lecture seule) : indices, activité, actions de la
        dernière séance lue, et l'historique construit par le bot."""
        got = self._from_savoir(brvm.KEY)
        return brvm.view(got[0] if got else None, self.brvm_cache)

    def exchanges(self) -> Dict[str, Any]:
        """Page « Bourses du monde » (lecture seule) : chaque place, sa séance,
        ses indices (Yahoo, pages officielles), son régulateur, son accès
        depuis votre pays (TG_PAYS) et l'étude de la règle."""
        got = self._from_savoir(bourses.KEY, multi_actifs.KEY, brvm.KEY)
        close = self._multi_close(bourses.MARKETS)
        return bourses.view(got[0] if got else None, close, got[1] if got else None, datetime.now(timezone.utc),
                            got[2] if got else None, brvm_cache=self.brvm_cache, profile=profil.of_config(self.g))

    def brokers(self) -> Dict[str, Any]:
        """Page « Courtiers » (lecture seule) : comptes de démonstration, plan
        miroir à blanc, cours comparés et annuaire. Du fichier .env, seule la
        présence des identifiants est regardée, jamais leur valeur."""
        got = self._from_savoir(courtiers.KEY, multi_actifs.KEY)
        env = dict(os.environ, TG_PAYS=getattr(self.g, "pays", "") or "", TG_FUSEAU=getattr(self.g, "fuseau", "") or "")
        return courtiers.view(got[0] if got else None, got[1] if got else None, env)

    def analyste(self) -> Dict[str, Any]:
        """Page « Analyste » (lecture seule) : la dernière vue de l'analyste des
        matières premières, gardée par le noyau de savoir ; à défaut, l'analyse
        du moment, sans rien enregistrer. L'état de l'IA est relu à chaque fois."""
        got = self._from_savoir(analyste.KEY)
        book = got[0] if got and isinstance(got[0], dict) else None
        if not book or not book.get("analyses"):
            close = multi_actifs.load(self.multi_cache, list(analyste.CODES) + list(analyste.SUPPORT))
            if close.empty:
                return {"analyses": [], "ia": {"etat": analyste_ia.enabled(dict(os.environ))[1]}}
            try:
                state = analyste.load_state()                               # une copie : rien n'est écrit
            except OSError:                                                 # tenue par le bot à cet instant
                state = {}
            book = analyste.run(close, datetime.now(timezone.utc), state)
        return dict(book, ia=dict(book.get("ia") or {}, etat=analyste_ia.enabled(dict(os.environ))[1]))

    def sections(self) -> Dict[str, Any]:
        """Page « Sections » : votre choix, la somme minimale selon le nombre de
        marchés et le portefeuille fictif, tels que le suivi quotidien les a
        gardés dans le noyau de savoir."""
        got = self._from_savoir(sections_suivi.KEY)
        return sections_vue.view(got[0] if got else None, sections.read_choices(self.g), self._applied().universe)

    def values(self, section: str = "") -> Dict[str, Any]:
        """Page « Toutes les valeurs », ou celle d'une section (lecture seule) :
        le catalogue de la dernière lecture, actions de la BRVM comprises, au
        cours du moment pour les cryptos ; et ce qui est à vous
        (sections_vue.marked)."""
        return one_section(self._everything(live=section in ("", acces.CRYPTO)), section)

    def sparks(self, keys: str, window: str = "1y") -> Dict[str, Any]:
        """Les courbes des cartes (lecture seule) : `keys`, des valeurs du
        catalogue séparées par des virgules."""
        return sparks_view(keys, window, self._closes)

    def _everything(self, live: bool = False) -> Dict[str, Any]:
        got = self._from_savoir(sections_suivi.KEY, brvm.KEY)
        book, regional = (got[0], got[1]) if got else (None, None)
        now: Dict[str, Tuple[float, Optional[float]]] = {}
        if live and book:
            try:
                now = self.market.everything()[0]
            except Exception:                        # sans Internet : la clôture, avec son jour
                now = {}
        seen = catalogue.view(book, now, catalogue.regional(regional, self.brvm_cache))
        return sections_vue.marked(seen, book, sections.read_choices(self.g), self._applied().universe)

    def rows(self) -> List[Dict[str, Any]]:
        """Toutes les valeurs, à leur dernière clôture, et ce qui est à vous :
        de quoi relier les actualités aux valeurs (presse.py)."""
        return self._everything()["rows"]

    def overview(self) -> Dict[str, Any]:
        """Les six sections en bref, à leur dernière clôture, et leur
        portefeuille fictif : le tableau de bord."""
        return brief(self._everything())

    def value(self, key: str) -> Optional[Dict[str, Any]]:
        """Une valeur du catalogue, à sa dernière clôture (« btc/usdt », « or »),
        pour sa fenêtre de détail ; None si elle n'est pas encore lue."""
        return one_value(self._everything(), key)

    def followed(self) -> List[str]:
        """Toutes les cryptos suivies, celles du bot comprises : leurs
        graphiques sont montrés."""
        got = self._from_savoir(sections_suivi.KEY)
        return sections_suivi.followed(got[0] if got else None, self._applied().universe)

    def save_sections(self, wanted: Any, capital: Any) -> Dict[str, Any]:
        """Enregistre votre choix de sections et leur capital fictif ; rend la
        page. ValueError si le choix n'est pas recevable."""
        got = self._from_savoir(sections_suivi.KEY)
        sections.write_choice(self.g, wanted, capital, sections_suivi.followed(got[0] if got else None, self._applied().universe))
        return self.sections()

    def geo(self) -> Dict[str, Any]:
        """Pays, fuseaux et langues officielles, pour que l'appareil reconnaisse
        lui-même son pays et sa langue (rien de l'appareil ne revient au bot)."""
        return profil.geo_data(profil.of_config(self.g))

    @staticmethod
    def locate(lat: Any, lon: Any) -> Dict[str, Any]:
        """La ville la plus proche d'une position, calculée sur ce PC (la
        position n'est ni gardée ni envoyée ailleurs)."""
        return geo_locate(lat, lon)

    def payments(self, country: str = "") -> Dict[str, Any]:
        """Page « Paiement » : les moyens de payer du pays demandé (celui du
        profil du bot sinon). Information seulement."""
        return paiements.view(country, self.g)

    def market_info(self, code: str, days: int = 0) -> Dict[str, Any]:
        """Détail d'un marché hors cryptos (lecture seule)."""
        return market_view(code, self._multi_close([code] if code in multi_actifs.NAME else []), days, self.value(code))

    def marches(self) -> Optional[Dict[str, Any]]:
        """Tous les marchés hors cryptos (lecture seule) : état de chacun pour
        la règle et portefeuille en argent fictif ; None sans noyau de savoir."""
        got = self._from_savoir(multi_actifs.KEY)
        if got is None:
            return None
        book = got[0] if isinstance(got[0], dict) else {}
        return {"rows": book.get("rows") or [], "portfolio": book.get("portfolio"), "binance": book.get("binance"),
                "fetched_at": book.get("fetched_at"), "error": book.get("error") or "",
                "unread": [multi_actifs.NAME.get(c, c) for c in book.get("unread") or []]}

    def bibliotheque(self) -> Optional[Dict[str, Any]]:
        """Bibliothèque de recherche (lecture seule) : pistes tirées des
        travaux récents d'arXiv, avec la question à vérifier ; None sans
        noyau de savoir."""
        got = self._from_savoir(bibliotheque.KEY, pistes.KEY)
        if got is None:
            return None
        book, tested = got
        book = book if isinstance(book, dict) else {}
        return {"pistes": bibliotheque.pistes(book, verdicts=tested), "kept": len(book.get("papers") or []),
                "fetched_at": book.get("fetched_at"), "error": book.get("error") or "",
                "tested_on": (tested or {}).get("day") if isinstance(tested, dict) else None}

    def modeles(self) -> Dict[str, Any]:
        """Modèles d'IA (lecture seule) : santé mesurée des modèles configurés,
        jamais une clé ni une mesure inventée."""
        rows = modeles.status(path=modeles.ledger_path(getattr(self.g, "watch_db", "")))
        return {"text": modeles.describe(rows), "mode": modeles.mode(rows),
                "rows": [dict({k: r[k] for k in ("label", "model", "kind", "calls", "failures", "p50_ms", "breaker",
                                                  "lifecycle", "lifecycle_reason", "health_score")},
                              accuracy=(r["bench"] or {}).get("accuracy"))
                         for r in rows if r["configured"]]}

    def evenements(self, state: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """Calendrier économique (lecture seule) : annonces américaines
        importantes de la veille à dans 7 jours, réaction du bitcoin mesurée à
        la dernière décision ; None sans noyau de savoir."""
        got = self._from_savoir(evenements.KEY)
        if got is None:
            return None
        book = got[0]
        state = known_state(self.state)[0] or {} if state is None else state      # le calendrier se lit aussi sans lui
        now = datetime.now(timezone.utc)
        book = book if isinstance(book, dict) else {}
        return {"events": evenements.window(book, now - timedelta(days=1), now + timedelta(days=7)),
                "reaction": (state.get("evenements") or {}).get("reaction"),
                "fetched_at": book.get("fetched_at"), "error": book.get("error") or ""}

    def savoir(self) -> Optional[Dict[str, Any]]:
        """Noyau de savoir (lecture seule) : taille, dernière lecture,
        fiabilité des sources, avis du bot ; None s'il n'existe pas encore."""
        memory = self._open_savoir()
        if memory is None:
            return None
        try:
            out = savoir.summary(memory, datetime.now(timezone.utc).date().isoformat())
            st = known_state(self.state)[0] or {}
            out["libre"] = libre.summary(memory.get("libre"), st.get("last_equity"), st.get("start_equity"))
            return out
        except (sqlite3.Error, ValueError, KeyError, TypeError):
            return None
        finally:
            memory.close()

    def reasoning(self, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        return reasoning_view(self.state() if state is None else state)

    def log_tail(self, lines: int = 300) -> List[str]:
        path = self.g.log_file
        if not path or path == os.devnull or not os.path.exists(path):
            return []
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            fh.seek(max(0, size - 256_000))
            data = fh.read().decode("utf-8", "replace")
        return data.splitlines()[-max(10, min(2000, lines)):]
