"""L'exécution du bot TrendGuard : protection des positions entre deux
clôtures (réel et paper), ventes, stops posés chez Binance, et ruse à
l'achat (carnet d'ordres, achats différés, taille recalculée au prix réel).

Partie de la classe TrendGuardBot (bot.py), qui en hérite.
"""
from __future__ import annotations

import contextlib
import time
from datetime import datetime, timezone
from typing import Any, Dict, Iterator, Optional, Tuple

import ccxt

import v29

from . import (
    autorisation,
    chantiers,
    deploiement,
    learning,
    moteur_risque,
    politique,
    porte,
    postmortem,
    realisme,
)
from . import trend_strategy as ts
from .bot_types import Slot, last_closed_day
from .contrats_base import ContractError, Money
from .contrats_ordres import OrderIntent
from .texte import fr, prix, quantite


class ExecutionMixin:
    """Ordres et protections du bot ; état et réglages : ceux de TrendGuardBot."""

    # ---------- Protection des positions entre deux clôtures ----------

    def _maintain_live(self) -> None:
        """Protection de chaque position ; une paire en erreur (réseau) ne
        bloque jamais la surveillance des autres."""
        for s in self.slots.values():
            if not (s.ctx.position.in_position or s.ctx.pending_order):
                continue
            try:
                with self._noted(s):
                    s.eng.resolve_pending(s.ctx)
                    if s.ctx.position.in_position:
                        px = s.ex.get_ticker()["last"]
                        s.eng.maintain_protection(s.ctx, px)
            except ccxt.NetworkError as e:
                self.logger.warning(f"[PROT] {s.symbol} : réseau ({type(e).__name__}) "
                                    f"→ nouvel essai au prochain cycle")
            except Exception as e:
                self.logger.exception(f"[PROT] {s.symbol} : {e}")
            finally:
                self._save_slot(s)

    @contextlib.contextmanager
    def _noted(self, s: Slot, reason: str = "EXCHANGE_STOP",
               sent: Optional[Dict[str, Any]] = None) -> Iterator[None]:
        """Réel : ce que Binance exécute pendant ce bloc (achat, même confirmé
        après une coupure ; vente décidée, ou faite par le stop) entre aussitôt
        dans l'historique, même si le bloc finit par une panne. `sent` : l'achat
        envoyé (plan, trace) ; sinon, celui gardé avec l'ordre en suspens."""
        p, t0, just_sent = s.ctx.position, time.perf_counter(), sent is not None
        held, opened, bought = p.in_position, p.opened_at, p.buy_price
        sold, info = self._closed_count(s), self._live_info(s)
        sent = sent or (s.ctx.pending_order or {}).get("extra")
        try:
            yield
        finally:
            if not held and (s.ctx.position.in_position or self._closed_count(s) > sold):
                self._opened(s, sent, (time.perf_counter() - t0) * 1000 if just_sent else None)
                opened = self._now.isoformat()
                if sent:
                    info = {"qty": sent["plan"]["qty"], "risk": sent["plan"]["risk_quote"],
                            "stop": sent["plan"]["stop"], "regime": sent["regime"], "trace": sent["trace"]}
            self._harvest_live_trade(s, sold, reason, opened, bought, info)

    def _opened(self, s: Slot, sent: Optional[Dict[str, Any]], latency_ms: Optional[float]) -> None:
        """Achat réel exécuté : historique, journal financier et qualité
        d'exécution. Position reprise chez Binance (base perdue) : le plan
        d'origine n'existe plus, seul l'achat est noté."""
        a, p = s.base.lower(), s.ctx.position
        if sent:
            plan, trace = sent["plan"], sent["trace"]
            price, qty = p.buy_price or plan["exec_price"], p.amount_held or plan["qty"]
            unit = p.cost_basis or price
            self.state.setdefault("entry_regimes", {})[a] = sent["regime"]
            self.state.setdefault("entry_traces", {})[a] = trace
            p.highest_close, p.soft_stop = plan["ref_price"], plan["stop"]
            self._bought(a, plan, trace, self._now, qty=qty, price=price, fees=max(0.0, unit - price) * qty)
            self._record_buy(a, self._now, price, qty, unit * qty, plan["risk_quote"], sent["note"])
            if sent["note"]:
                learning.note_deferral(self._learning(), "bought", sent["gain"])
            self.state["qualite_execution"] = deploiement.note_quality(
                self.state.get("qualite_execution"), a, float(plan["ref_price"]), float(price), latency_ms)
        elif p.in_position:
            self._record_buy(a, self._now, p.buy_price, p.amount_held, p.cost_basis * p.amount_held,
                             p.risk_quote_initial, "repris de Binance")
        self._save_slot(s)
        self._save_state()

    def _maintain_paper(self) -> None:
        """Paper : simulation du stop catastrophe exchange en intrajournalier.
        Exécution réelle (TG_PAPER_REEL) : le stop est comparé au plus bas de
        chaque minute écoulée, comme un STOP_LOSS chez Binance, pas au seul
        dernier prix relevé (une mèche entre deux relevés ne passe plus)."""
        book = self.state["paper"]["holdings"]
        for a in list(book):
            h = book[a]
            s = self.slots.get(a.upper())
            if s is None:
                continue
            if self.g.paper_reel:
                touched, read = self._paper_stop_minutes(s, h)
                if touched is not None:
                    self._paper_exit(a, touched, "EXCHANGE_STOP", trigger=touched)
                    continue
                if read:
                    continue
            try:
                px = s.ex.get_ticker()["last"]
            except Exception as e:
                self.logger.warning(f"[PAPER] {s.symbol} : prix indisponible "
                                    f"({type(e).__name__}) → nouvel essai au prochain cycle")
                continue
            if px <= h["disaster"]:
                trig = min(px, h["disaster"])
                self._paper_exit(a, trig, "EXCHANGE_STOP",
                                 trigger=trig if self.g.paper_reel else None)

    def _paper_stop_minutes(self, s: Slot, h: Dict[str, Any]) -> Tuple[Optional[float], bool]:
        """(prix de déclenchement ou None, bougies lues). Les minutes sont
        relues depuis la dernière surveillance, minute en cours comprise."""
        now_ms = int(self._now.timestamp() * 1000)
        since = int(h.get("watch_ms") or now_ms - 2 * realisme.MINUTE_MS)
        bars = realisme.minute_bars(s.ex.exchange, s.symbol, since, now_ms)
        if bars is None:
            return None, False
        hit = realisme.stop_touch(bars, float(h["disaster"]), since)
        if hit is not None:
            t, px = hit
            self.logger.warning(
                f"[PAPER] {s.symbol} : stop {prix(h['disaster'])} touché dans la minute "
                f"de {datetime.fromtimestamp(t / 1000, tz=timezone.utc):%H:%M} UTC")
            return px, True
        if bars:
            h["watch_ms"] = int(bars[-1][0])   # la minute en cours sera relue
        return None, True

    def _paper_exit(self, a: str, px: float, reason: str,
                    trigger: Optional[float] = None) -> None:
        """Vente paper. Exécution réelle : au carnet d'ordres du moment (stop :
        à partir du prix de déclenchement), aux frais de Binance. Carnet
        illisible, ou exécution réelle désactivée : frais et glissement fixes."""
        book = self.state["paper"]
        h = book["holdings"].pop(a)
        execution = None
        proceeds = None
        if self.g.paper_reel:
            s = self.slots.get(a.upper())
            ob = realisme.read_book(s.ex.exchange, s.symbol) if s is not None else None
            f = realisme.fill(ob, "sell", h["qty"]) if ob else None
            if f is not None:
                fee = realisme.fee_rate(self.g.paper_fee, self.g.paper_fee_bnb)
                ref = px
                px = realisme.sell_price(trigger, f)
                proceeds = h["qty"] * px * (1 - fee)
                execution = {"modele": "carnet", "reference": ref, "cout_pct": f.cost_pct,
                             "frais_pct": fee, "complet": f.complete}
        if proceeds is None:
            proceeds = h["qty"] * px * (1 - self.p.fee - self.p.slippage)
        book["cash"] += proceeds
        pnl = proceeds - h["cost"]
        opened = v29._parse_iso(h["entry_date"]) or self._now
        trade = {"asset": a, "date": self._now.isoformat(), "days": (self._now - opened).days,
                 "entry_date": h["entry_date"], "entry": h["entry"], "exit": px, "pnl": pnl,
                 "r": pnl / h["risk_quote"], "reason": reason}
        if execution is not None:
            trade["execution"] = execution
        if h.get("trace"):
            trade["trace"] = h["trace"]
        trade["qty"] = h["qty"]
        close = getattr(self, "_last_close", None)
        series = close[a] if close is not None and a in close else None
        self._record_trade(postmortem.enrich(trade, series, h["qty"], h["risk_quote"], h.get("stop"),
                                             h.get("regime")))

    # ---------- Décision journalière ----------


    def _execute_exit(self, a: str, reason: str, close_px: Optional[float]) -> bool:
        """Vente décidée à la clôture. True si la position est soldée ; sinon
        la vente reste due (`pending_exits`) et `_retry_exits` la retente à
        chaque cycle, sans attendre la décision du lendemain."""
        s = self.slots.get(a.upper())
        if not self.live:
            # Prix réellement disponible (≈ clôture à 00:02 UTC ; différent
            # si la décision est tardive), clôture en repli.
            px = None
            if s is not None:
                try:
                    px = float(s.ex.get_ticker()["last"])
                except Exception:
                    px = None
            px = px or close_px
            if not px:
                return self._exit_due(a, reason, "prix indisponible")
            self._paper_exit(a, px, reason)
            return self._exit_done(a)
        if s is None or not s.ctx.position.in_position:
            return self._exit_done(a)
        ref = s.ex.get_ticker()["bid"]
        with self._noted(s, reason):
            s.eng.close_position(s.ctx, f"TREND_{reason}", ref)
        self._save_slot(s)
        if s.ctx.position.in_position:
            return self._exit_due(a, reason, "vente non confirmée par Binance")
        return self._exit_done(a)

    def _exit_done(self, a: str) -> bool:
        (self.state.get("pending_exits") or {}).pop(a, None)
        return True

    def _exit_due(self, a: str, reason: str, why: str) -> bool:
        """Vente encore due : gardée dans l'état (elle survit à un
        redémarrage), signalée une fois, retentée au prochain cycle, puis de
        moins en moins souvent (1, 3, 7, 15 min) : chaque essai lève le stop
        de Binance quelques instants avant de le reposer."""
        book = self.state.setdefault("pending_exits", {})
        e = book.get(a)
        if e is None:
            book[a] = {"reason": reason, "since": self._now.isoformat(), "tries": 1, "why": why}
            self.logger.error(f"[VENTE] {a.upper()} : {why} → position encore détenue, nouvel essai "
                              "au prochain cycle")
            self.notifier(f"⚠️ TrendGuard : vente de {a.upper()} non confirmée ({why}). Nouvel essai "
                          "automatique ; le stop posé chez Binance reste en place.", critical=True,
                          dedup_key=f"tg-exit-{a}-{self._now:%Y%m%d}")
        else:
            self._exit_failed(e, why)
        return False

    EXIT_RETRY_MAX_SEC = 900

    def _exit_failed(self, e: Dict[str, Any], why: str) -> None:
        n = int(e.get("tries", 1)) + 1
        wait = min(60 * (2 ** min(n - 1, 10) - 1), self.EXIT_RETRY_MAX_SEC)
        e.update(tries=n, why=why, next=self._now.timestamp() + wait)

    def _retry_exits(self) -> None:
        """Nouvel essai des ventes dues. Une vente décidée à la clôture n'est
        jamais abandonnée, même si le cours repasse au-dessus du stop : c'est
        la règle rejouée au backtest."""
        for a, e in list((self.state.get("pending_exits") or {}).items()):
            s = self.slots.get(a.upper())
            held = (a in self.state["paper"]["holdings"] if not self.live
                    else s is not None and s.ctx.position.in_position)
            if not held:                              # stop de Binance passé entre-temps
                self._exit_done(a)
                continue
            if self.live and s.ctx.pending_order:     # vente ambiguë : résolue par resolve_pending
                continue
            if self._now.timestamp() < float(e.get("next") or 0):
                continue
            try:
                if self._execute_exit(a, str(e.get("reason") or "STOP"), None):
                    self.logger.warning(f"[VENTE] {a.upper()} vendue après {e.get('tries', 1)} essai(s) raté(s)")
                    self._note_asset(a, "sold", "Vendue après un nouvel essai : la première vente n'avait pas "
                                                "été confirmée")
            except Exception as err:                  # réseau : prochain cycle
                self._exit_failed(e, type(err).__name__)

    def _raise_exchange_stops(self, holdings: Dict[str, ts.Holding],
                              snap: Dict[str, Dict[str, float]],
                              now: datetime) -> None:
        for a, h in holdings.items():
            s = self.slots.get(a.upper())
            vol = snap.get(a, {}).get("vol")
            if s is None or not s.ctx.position.in_position or not ts._finite(vol):
                continue
            target = h.stop - self.g.catastrophe_atr * vol
            p = s.ctx.position
            if target <= p.sl_price * (1 + self.g.stop_raise_min_pct):
                continue
            last = s.ex.get_ticker()["last"]
            if target >= last * 0.99:
                continue   # sortie gérée par le stop de clôture
            new_sl = s.ex.round_price(target, "down")
            s.eng._modify_stop(s.ctx, new_sl, int(now.timestamp() * 1000),
                               "TG_TRAIL")
            self._save_slot(s)

    def _raise_paper_disaster(self, holdings: Dict[str, ts.Holding],
                              snap: Dict[str, Dict[str, float]]) -> None:
        """Paper : le stop catastrophe simulé suit le trailing exactement
        comme le STOP_LOSS posé sur Binance en réel (_raise_exchange_stops).
        Sans cela, un krach intrajournalier était simulé au niveau du stop
        d'origine, bien plus bas qu'en réel."""
        book = self.state["paper"]["holdings"]
        for a, h in holdings.items():
            b = book.get(a)
            s = self.slots.get(a.upper())
            vol = snap.get(a, {}).get("vol")
            if b is None or s is None or not ts._finite(vol):
                continue
            target = h.stop - self.g.catastrophe_atr * vol
            if target <= b["disaster"] * (1 + self.g.stop_raise_min_pct):
                continue
            try:
                last = float(s.ex.get_ticker()["last"])
            except Exception:
                last = snap.get(a, {}).get("close") or 0.0
            if target >= last * 0.99:
                continue   # sortie gérée par le stop de clôture
            b["disaster"] = target
            if self.g.paper_reel:
                # Comme un stop remonté chez Binance : seules les minutes qui
                # suivent la remontée sont comparées au nouveau niveau.
                b["watch_ms"] = int(self._now.timestamp() * 1000)

    def _paper_fill_entry(self, s: Slot, plan: Dict[str, Any],
                          cash: float) -> Tuple[Optional[Dict[str, Any]], str]:
        """Achat paper au vrai carnet d'ordres (TG_PAPER_REEL) : prix moyen
        obtenu niveau par niveau, frais de Binance, quantité arrondie au pas
        de la paire, minimum de Binance respecté. Le risque ne dépasse jamais
        celui prévu : la quantité baisse si le carnet coûte plus que prévu.
        (plan exécutable ou None, raison) ; carnet illisible : plan inchangé
        (ancien modèle)."""
        ob = realisme.read_book(s.ex.exchange, s.symbol)
        f = realisme.fill(ob, "buy", plan["qty"]) if ob else None
        if f is None:
            return plan, ""
        p = self.p
        fee = realisme.fee_rate(self.g.paper_fee, self.g.paper_fee_bnb)
        stop = plan["stop"]
        exit_keep = 1 - p.fee - p.slippage   # sortie au stop : hypothèse prudente de la stratégie
        unit = f.price * (1 + fee) - stop * exit_keep
        if unit <= 0:
            return None, "le carnet d'ordres place le prix d'achat sous le stop"
        qty = min(plan["qty"], plan["risk_quote"] / unit, max(cash, 0.0) / (f.price * (1 + fee)))
        qty = s.ex.round_amount(qty)
        if qty <= 0 or qty * f.price < s.ex.min_notional():
            return None, (f"montant sous le minimum de Binance ({fr(s.ex.min_notional(), '.0f')} "
                          f"{self.g.quote})")
        if qty * stop < s.ex.min_notional():
            # La vente au stop est soumise au même minimum : la position serait invendable.
            return None, (f"position invendable à son stop ({fr(qty * stop, '.2f')} pour "
                          f"{fr(s.ex.min_notional(), '.0f')} {self.g.quote} au moins chez Binance)")
        # Une quantité plus petite traverse moins de niveaux : son prix moyen
        # est au plus celui calculé, le risque reste sous celui prévu.
        f = realisme.fill(ob, "buy", qty) or f
        unit = f.price * (1 + fee) - stop * exit_keep
        out = dict(plan)
        out.update({"qty": qty, "entry": f.price, "exec_price": f.price,
                    "cost": qty * f.price * (1 + fee), "risk_quote": qty * unit,
                    "unit_risk": unit,
                    "execution": {"modele": "carnet", "reference": plan.get("exec_price"),
                                  "meilleur_prix": f.best, "cout_pct": f.cost_pct,
                                  "frais_pct": fee, "complet": f.complete}})
        return out, ""

    # ---------- Ruse : exécution des achats ----------

    BOOK_DEPTH_MULT = 3.0       # carnet : 3 × le montant de l'achat…
    BOOK_DEPTH_BAND = 0.01      # … proposé à moins de 1 % du meilleur prix
    RETRY_EVERY_SEC = 300       # achat différé : nouvel essai toutes les 5 min

    def _pending(self) -> Dict[str, Any]:
        return self.state.setdefault("pending_entries", {})

    def _book_anomaly(self, s: Slot, notional: float) -> Optional[str]:
        """Raison de ne PAS acheter maintenant, ou None. Carnet illisible :
        None (décision inchangée, comme sans cette vérification)."""
        fetch = getattr(s.ex.exchange, "fetch_order_book", None)
        if fetch is None:
            return None
        try:
            ob = fetch(s.symbol, limit=100)
            if not (ob.get("bids") or []) or not (ob.get("asks") or []):
                return "carnet d'ordres vide"
            stats = learning.book_stats(ob, self.BOOK_DEPTH_BAND)
            if stats is None:
                return None
            spread, depth = stats
            # Ruse apprise (learning.py) : limite réglée sur la normale de
            # CETTE crypto, jamais plus large que le seuil fixe.
            a, L = s.base.lower(), self._learning()
            limit = learning.spread_limit(L, a, self.g.max_spread)
            drained = learning.depth_drained(L, a, depth, self.g.quote)
            learning.observe_book(L, a, spread, depth)
            if spread > limit:
                return (f"écart achat/vente anormal ({fr(spread * 100, '.2f')} %, limite "
                        f"{fr(limit * 100, '.2f')} %"
                        + (", réglée sur la normale de cette crypto" if limit < self.g.max_spread else "")
                        + ")")
            if depth < self.BOOK_DEPTH_MULT * notional:
                return (f"carnet d'ordres trop mince ({fr(depth, ',.0f')} {self.g.quote} à moins "
                        f"de 1 % du prix pour un achat de {fr(notional, ',.0f')})")
            if drained:
                return drained
        except Exception as e:               # décision inchangée, mais l'achat se fait sans ce contrôle : on le dit
            self.logger.warning(f"[RUSE] carnet de {s.base} illisible ({type(e).__name__}) : achat décidé "
                                "sans cette vérification")
            return None
        return None

    def _defer_entry(self, plan: Dict[str, Any], equity: float, now: datetime,
                     reason: str, price: Optional[float] = None) -> None:
        a = plan["asset"]
        book = self._pending()
        t = now.timestamp()
        e = book.get(a)
        if e is not None:
            e.update(reason=reason, tries=int(e.get("tries", 1)) + 1,
                     next=t + self.RETRY_EVERY_SEC)
            # Le tableau de bord affiche la raison du DERNIER essai.
            self._note_asset(a, "deferred", f"Achat différé : {reason}. Nouvel essai "
                                            f"toutes les 5 min")
            return
        if self.g.entry_retry_hours <= 0:
            self.logger.warning(f"[RUSE] achat de {a.upper()} annulé : {reason}")
            self._entry_notes[a] = ("cancelled", f"Achat annulé : {reason}")
            return
        book[a] = {"plan": plan, "equity": float(equity), "reason": reason, "tries": 1,
                   "since": t, "until": t + self.g.entry_retry_hours * 3600,
                   "next": t + self.RETRY_EVERY_SEC, "price": price}
        learning.note_deferral(self._learning(), "deferred")
        self.logger.warning(
            f"[RUSE] achat de {a.upper()} différé : {reason} → nouvel essai toutes "
            f"les 5 min pendant {fr(self.g.entry_retry_hours, 'g')} h")
        self._entry_notes[a] = ("deferred", f"Achat différé : {reason}. Nouvel essai "
                                            f"toutes les 5 min")
        self._note_asset(a, *self._entry_notes[a])

    def _mark_prices(self, holdings: Dict[str, ts.Holding]) -> Dict[str, float]:
        """Cours actuels des positions détenues (capital réel du moment) ; un
        cours illisible est remplacé par le prix d'achat."""
        prices: Dict[str, float] = {}
        for a, h in holdings.items():
            s = self.slots.get(a.upper())
            try:
                prices[a] = float(s.ex.get_ticker()["last"]) if s else h.entry
            except Exception:
                prices[a] = h.entry
        return prices

    def _retry_pending(self, now: datetime) -> None:
        """Nouvel essai des achats différés, tant que la décision du jour
        tient (régime, plafonds, pas de veto, pas d'arrêt d'urgence)."""
        book = self._pending()
        t = now.timestamp()
        p = self.p
        for a in sorted(book):
            e = book.get(a)
            if e is None or t < e["next"]:
                continue
            if t >= e["until"]:
                book.pop(a, None)
                learning.note_deferral(self._learning(), "abandoned")
                self.logger.warning(f"[RUSE] achat de {a.upper()} abandonné : {e['reason']} "
                                    f"pendant {fr(self.g.entry_retry_hours, 'g')} h")
                self._note_asset(a, "cancelled", f"Achat abandonné : {e['reason']} pendant "
                                                 f"{fr(self.g.entry_retry_hours, 'g')} h")
                continue
            holdings = self._holdings()
            eq, cash = self._equity_and_cash(self._mark_prices(holdings))
            mult = float(self.state.get("risk_mult", 1.0) or 1.0)
            open_risk = sum(h.risk_quote for h in holdings.values())
            if (self.state.get("halted") or not self.state.get("last_regime_bull")
                    or a in holdings or not self._can_enter(a)
                    or a not in self.active_now()
                    or len(holdings) >= p.max_positions
                    or open_risk + e["plan"]["risk_quote"] > p.max_total_risk * eq * mult + 1e-9):
                book.pop(a, None)
                learning.note_deferral(self._learning(), "cancelled")
                self.logger.info(f"[RUSE] achat différé de {a.upper()} abandonné : la situation "
                                 f"a changé depuis la décision")
                self._note_asset(a, "cancelled", "Achat abandonné : la situation a changé "
                                                 "depuis la décision")
                continue
            done = self._execute_entry(e["plan"], eq, now, cash)
            if done is not None:
                self.logger.info(f"[RUSE] {a.upper()} acheté au {e['tries'] + 1}e essai : "
                                 f"carnet d'ordres redevenu normal")
                self._note_asset(a, "bought", "Achetée après un achat différé : carnet "
                                              "d'ordres redevenu normal")
                self.notifier(f"↗ TrendGuard : achat différé de {a.upper()} exécuté "
                              f"(carnet d'ordres redevenu normal)")

    def _execute_entry(self, plan: Dict[str, Any], equity: float,
                       now: datetime, cash_left: float
                       ) -> Optional[Dict[str, Any]]:
        """Exécute une entrée planifiée au prix réellement disponible :
        taille recalculée pour ne jamais risquer plus que prévu (décision
        tardive), entrée annulée si le prix est retombé près du stop.
        Retourne le plan exécuté, ou None."""
        a = plan["asset"]
        s = self.slots.get(a.upper())
        if s is None:
            return None
        try:
            t = s.ex.get_ticker()
            # Un achat au marché paie le prix des vendeurs (ask), en réel comme
            # en paper réaliste ; ancien paper : dernier prix échangé.
            px_now = float(t["ask"] if (self.live or self.g.paper_reel) else t["last"])
        except Exception as e:
            self._defer_entry(plan, equity, now, f"prix indisponible ({type(e).__name__})")
            return None
        # Cash disponible pour le bot : plafonné (TG_MAX_CAPITAL) et diminué
        # des achats déjà faits dans cette décision.
        cash = float(cash_left)
        if not self.live:
            cash = min(cash, float(self.state["paper"]["cash"]))
        adj = ts.reprice_entry(plan, px_now, equity, max(cash, 0.0), self.p)
        drift = px_now / plan["ref_price"] - 1
        if adj is None:
            self.logger.warning(
                f"[ENTRY] {a.upper()} annulée : prix {prix(px_now)} "
                f"({fr(drift * 100, '+.1f')} % vs clôture) trop proche du stop "
                f"{prix(plan['stop'])} ou taille sous le minimum")
            self._pending().pop(a, None)
            self._entry_notes[a] = ("cancelled", "Achat annulé : le prix est retombé près du "
                                                 "stop depuis la clôture (cassure invalidée)")
            self._note_asset(a, *self._entry_notes[a])
            return None
        # Ruse : pas d'achat dans un carnet d'ordres anormal (écart achat /
        # vente très large, carnet vide ou trop mince : krach éclair,
        # manipulation, maintenance). Nouvel essai plus tard dans la journée.
        anomaly = self._book_anomaly(s, adj["cost"])
        if anomaly:
            self._defer_entry(plan, equity, now, anomaly, px_now)
            return None
        waited = self._pending().pop(a, None)
        deferred = waited is not None
        # Bilan de la ruse : prix obtenu par rapport au premier essai (+ = moins cher).
        first = (waited or {}).get("price")
        ruse_gain = (first - px_now) / first if first else None
        if abs(drift) > 0.01:
            self.logger.info(
                f"[ENTRY] {a.upper()} : prix {prix(px_now)} ({fr(drift * 100, '+.1f')} % "
                f"vs clôture) → quantité {quantite(plan['qty'])} → {quantite(adj['qty'])} "
                f"(risque {fr(adj['risk_quote'], '.2f')} {self.g.quote})")
        plan = adj
        if not self.live and self.g.paper_reel:
            # Avant la porte : elle contrôle la quantité et le coût réels.
            real, why = self._paper_fill_entry(s, plan, cash)
            if real is None:
                self.logger.warning(f"[ENTRY] {a.upper()} annulée : {why}")
                self._entry_notes[a] = ("cancelled", f"Achat annulé : {why}")
                self._note_asset(a, *self._entry_notes[a])
                return None
            plan = real
        # Porte d'exécution : aucun achat sans contrôle du risque ni autorisation.
        try:
            trace = self._gate(plan, equity, cash, now)
        except Exception as e:           # porte en panne : aucun achat, la décision continue (fail-closed)
            self.logger.error(f"[PORTE] {a.upper()} : contrôle impossible ({type(e).__name__} : {e}) : achat refusé")
            self._pending().pop(a, None)
            self._entry_notes[a] = ("cancelled", f"Achat refusé : porte d'exécution en panne ({type(e).__name__})")
            self._note_asset(a, *self._entry_notes[a])
            trace = None
        if trace is None:
            return None
        # Validation finale, juste avant l'ordre : rien n'a changé depuis le contrôle ?
        if not self._final_validation(plan, now):
            return None
        disaster = plan["stop"] - self.g.catastrophe_atr * plan["vol"]
        if disaster <= 0:
            disaster = plan["stop"] * 0.5
        if not self.live:
            book = self.state["paper"]
            book["cash"] -= plan["cost"]
            book["holdings"][a] = {
                "qty": plan["qty"], "entry": plan["entry"], "stop": plan["stop"],
                "high": plan["ref_price"], "entry_date": now.isoformat(),
                "risk_quote": plan["risk_quote"], "cost": plan["cost"],
                "disaster": disaster, "regime": (self.state.get("regime_detail") or {}).get("texte"),
                "trace": trace}
            if self.g.paper_reel:
                book["holdings"][a]["watch_ms"] = int(now.timestamp() * 1000)
                if plan.get("execution"):
                    book["holdings"][a]["execution"] = plan["execution"]
            self.logger.info(
                f"[ENTRY] {a.upper()} qty={plan['qty']:.6f} @ "
                f"{plan['entry']:.6f} stop={plan['stop']:.6f} "
                f"risque={plan['risk_quote']:.2f} {self.g.quote}")
            self._record_buy(a, now, plan["entry"], plan["qty"], plan["cost"],
                             plan["risk_quote"], "différé" if deferred else "")
            self._bought(a, plan, trace, now)
            self.state["qualite_execution"] = deploiement.note_quality(
                self.state.get("qualite_execution"), a, float(plan["ref_price"]), float(plan["entry"]), None)
            if deferred:
                learning.note_deferral(self._learning(), "bought", ruse_gain)
            self._save_state()
            return plan
        sent = {"plan": plan, "trace": trace, "note": "différé" if deferred else "", "gain": ruse_gain,
                "regime": (self.state.get("regime_detail") or {}).get("texte")}
        with self._noted(s, sent=sent):
            res = s.eng.enter_planned(
                s.ctx, plan["qty"], plan["exec_price"], sl_abs=disaster,
                tp_abs=plan["ref_price"] * 100,
                meta={"module": "trendguard", "soft_stop": plan["stop"],
                      "risk_per_unit": plan["risk_quote"] / plan["qty"],
                      "equity": equity, "eff_risk_pct": self.p.risk_pct * 100,
                      "score": int(plan["mom"] * 10), "extra": sent},
                candle_ts=int(now.timestamp() * 1000))
        if res != v29.EntryResult.OPENED:
            waiting = bool(s.ctx.pending_order)       # noté « exécuté » s'il est confirmé plus tard
            self._audit("ordre.achat", a, "sans réponse de Binance" if waiting else
                        f"non exécuté ({getattr(res, 'name', res)})", now=now,
                        authorization=trace["authorization_id"], correlation_id=trace["decision_id"],
                        causation_id=trace["risk_check_id"])
            self._journal("record_order", trace["key"], a, "BUY", plan["qty"], plan["exec_price"],
                          self.g.run_mode, "SENT" if waiting else "REJECTED",
                          decision_id=trace["decision_id"], risk_check_id=trace["risk_check_id"],
                          authorization_id=trace["authorization_id"], stop=plan["stop"],
                          reason=str(getattr(res, "name", res)), at=now.isoformat())
        self._save_slot(s)
        self._save_state()
        return plan if res == v29.EntryResult.OPENED else None

    # ---------- Porte d'exécution (porte.py) ----------

    def _production(self, day: str) -> Tuple[bool, str]:
        """Porte du réel (chantiers.py, porte 8), mesurée une fois par jour :
        fermée, aucun achat réel (les ventes restent permises). Une mesure
        impossible la ferme."""
        cached = self.state.get("mise_en_production") or {}
        if cached.get("day") != day:
            try:
                g8 = chantiers.live_gate(self.g, self.state)
                cached = {"day": day, "open": bool(g8["open"]), "missing": g8["missing"][:6]}
            except Exception as e:
                cached = {"day": day, "open": False, "missing": [f"évaluation impossible ({type(e).__name__})"]}
            self.state["mise_en_production"] = cached
            if not cached["open"]:
                self.logger.warning("[PORTE DU RÉEL] fermée : aucun achat réel ; " + " ; ".join(cached["missing"]))
        return bool(cached["open"]), ("ouverte" if cached["open"] else
                                      "fermée : " + " ; ".join(cached["missing"][:3]))

    def _policy(self, intent: Optional[OrderIntent], pf: Any, decision: Any, day: str, now: datetime) -> None:
        """Moteur de politiques (politique.py) : la décision du registre des
        politiques comparée à celle de la porte d'exécution, qui seule
        applique. Un écart est signalé, jamais appliqué ; une panne ne bloque
        rien."""
        view = self.state.get("politique") or {}
        if view.get("day") != day:
            view = {"day": day, "checked": 0, "mismatch": [], "last": None}
        try:
            if intent is not None:
                ev = self.state.get("evenements") or {}
                soon = len(ev.get("upcoming") or []) if ev.get("day") == day else 0
                c = politique.compact(politique.evaluate(intent, pf, self.p, now, soon), decision.status)
                view["checked"] += 1
                view["last"] = c
                if not c["agree"]:
                    view["mismatch"].append(intent.asset)
                    self.logger.warning(f"[POLITIQUE] {intent.asset.upper()} : la porte dit {decision.status}, "
                                        f"les politiques {c['decision']} : registre à corriger")
        except Exception as e:           # consultatif : jamais bloquant
            self.logger.warning(f"[POLITIQUE] évaluation impossible : {e}")
        self.state["politique"] = view

    def _authorization(self, a: str, pf: Any, decision: Any, auth: Any, day: str, now: datetime) -> None:
        """Moteur d'autorisation (autorisation.py) : le droit du bot d'acheter
        (paper ou réel) vérifié à chaque achat, comparé à la réponse de la
        porte. Un écart est signalé, jamais appliqué ; une panne ne bloque
        rien (la porte reste le seul point d'application)."""
        view = self.state.get("autorisation") or {}
        if view.get("day") != day:
            view = {"day": day, "checked": 0, "mismatch": []}
        try:
            act = "TRADE_LIVE" if pf.live else "TRADE_PAPER"
            d = autorisation.decide("bot", act, "ordre", autorisation.trade_context(pf, decision, auth, now), now)
            view["checked"] += 1
            if d.allowed != (decision.status == "APPROVED" and auth.valid_at(now)):
                view["mismatch"].append(a)
                self.logger.warning(f"[AUTORISATION] {a.upper()} : la porte dit {decision.status}, le moteur "
                                    f"d'autorisation {'permis' if d.allowed else 'refusé'} : matrice à corriger")
        except Exception as e:           # consultatif : jamais bloquant
            self.logger.warning(f"[AUTORISATION] vérification impossible : {e}")
        self.state["autorisation"] = view

    def _instrument(self, plan: Dict[str, Any]) -> Tuple[bool, str]:
        """Règles de Binance pour cet achat réel (porte.instrument_check) :
        paire cotée et active, pas du lot, bornes, montant minimum. Règles
        illisibles : refus."""
        s = self.slots.get(plan["asset"].upper())
        if s is None:
            return False, "paire inconnue du bot"
        try:
            market = (getattr(s.ex.exchange, "markets", None) or {}).get(s.symbol) or {}
            return porte.instrument_check(s.ex.rules, s.ex.round_amount(plan["qty"]),
                                          float(plan.get("exec_price") or plan["entry"]),
                                          bool(market) and market.get("active") is not False,
                                          stop=None if plan.get("stop") is None else float(plan["stop"]))
        except Exception as e:
            return False, f"règles de Binance illisibles ({type(e).__name__})"

    def _stage_limits(self, plan: Dict[str, Any], equity: float, day: str) -> Tuple[bool, str]:
        """Plafonds du palier du réel (deploiement.stage_limits) : achats et
        montant achetés aujourd'hui, capital confié au bot fixé par vous."""
        log = self.state.get("porte") or {}
        today = log.get("day") == day
        return deploiement.stage_limits(deploiement.current(self.g), len(log.get("keys") or []) if today else 0,
                                        float(log.get("notional") or 0.0) if today else 0.0, float(plan["cost"]),
                                        float(equity), float(self.g.max_capital))

    def _portfolio(self, plan: Dict[str, Any], equity: float, cash: float, day: str, now: datetime) -> Any:
        """Le portefeuille et les politiques du moment, vus par la porte."""
        holdings = self._holdings()
        g = self.g
        garde = self.state.get("garde") or {}
        return porte.Portfolio(
            equity=float(equity), cash=float(cash), invested=sum(h.cost for h in holdings.values()),
            held_risk=tuple((x, float(h.risk_quote)) for x, h in holdings.items()),
            risk_mult=float(self.state.get("risk_mult", 1.0) or 1.0), expected_day=day,
            universe=frozenset(b.lower() for b in g.universe), allowed=frozenset(self.active_now()),
            vetoed=frozenset(x for x in (self.state.get("vetoes") or {}) if self._vetoed(x)),
            bought_today=frozenset((self.state.get("porte") or {}).get("keys") or ())
            if (self.state.get("porte") or {}).get("day") == day else frozenset(),
            halted=bool(self.state.get("halted")),
            garde_blocked=tuple(garde.get("blocked") or ()) if garde.get("day") == day else (),
            safe_mode=porte.safe_mode(g), live=self.live,
            data_quality=(self.state.get("qualite") or {}).get("score")
            if (self.state.get("qualite") or {}).get("day") == day else None,
            live_armed=bool(g.enable_live_trading and g.live_confirmation == "I_UNDERSTAND_RISK"),
            production=self._production(day) if self.live and g.release_gate else None,
            risk_engine=moteur_risque.gate((self.state.get("moteur_risque") or {}).get("pre"), day, now)
            if g.risk_engine else None,
            instrument=self._instrument(plan) if self.live else None,
            stage=self._stage_limits(plan, equity, day) if self.live else None, stored=self.store.healthy)

    def _final_validation(self, plan: Dict[str, Any], now: datetime) -> bool:
        """Validation finale juste avant l'ordre (porte.final_validation) :
        autorisation encore valable et non consommée, arrêt d'urgence et mode
        sûr toujours levés (mode sûr relu sur le disque), état critique
        inchangé depuis le contrôle, sinon nouveau contrôle. Une validation
        impossible bloque l'achat ; un blocage est tracé au journal d'audit."""
        a = plan["asset"]
        last, self._last_gate = getattr(self, "_last_gate", None), None
        log = self.state.setdefault("porte", {})
        try:
            if not last or last["asset"] != a:
                raise ValueError("contrôle de la porte introuvable")
            pf = self._portfolio(plan, last["equity"], last["cash"], last["day"], now)
            r = porte.final_validation(last["intent"], last["decision"], last["auth"], last["snapshot"], pf,
                                       self.p, now)
            ok, text = r.passed, porte.describe_final(r)
            log["final_checked"] = int(log.get("final_checked", 0)) + 1
            log["revalidated"] = int(log.get("revalidated", 0)) + int(r.revalidated)
        except Exception as e:           # validation impossible : pas d'achat (fail-closed)
            ok, text = False, f"achat arrêté : validation finale impossible ({type(e).__name__} : {e})"
        if ok:
            return True
        log["final_blocked"] = int(log.get("final_blocked", 0)) + 1
        log["reasons"] = (list(log.get("reasons") or []) + [f"{a.upper()} : {text}"])[-10:]
        ids = {"authorization": last["auth"].authorization_id, "correlation_id": last["decision_id"]} if last else {}
        self._audit("porte.validation_finale", a, "BLOCK", reason=text, now=now, **ids)
        self.logger.warning(f"[PORTE] {a.upper()} : {text}")
        self._pending().pop(a, None)
        self._entry_notes[a] = ("cancelled", f"Achat arrêté juste avant l'ordre : {text}")
        self._note_asset(a, *self._entry_notes[a])
        return False

    def _gate(self, plan: Dict[str, Any], equity: float, cash: float,
              now: datetime) -> Optional[Dict[str, str]]:
        """Contrôle du risque et autorisation d'un achat (porte.py), tracés
        dans le journal d'audit : identifiants de la décision, du contrôle et
        de l'autorisation, ou None si l'achat est refusé (raison dans le
        journal du bot et le raisonnement). Un achat qu'on ne peut pas
        tracer est refusé."""
        a = plan["asset"]
        day = last_closed_day(now, self.g.decision_delay_sec)
        decision_id = f"D-{plan.get('day') or day}"
        self._last_gate = None
        pf = self._portfolio(plan, equity, cash, day, now)
        try:
            intent: Optional[OrderIntent] = OrderIntent.from_plan(plan, day)
            decision = porte.check(intent, pf, self.p, now)
        except ContractError as e:
            intent, decision = None, porte.refusal(e, a, now)
        self._policy(intent, pf, decision, day, now)
        auth = porte.authorize(decision, pf, now)
        self._authorization(a, pf, decision, auth, day, now)
        self._journal("record_risk_check", decision_id, a, decision, auth)
        log = self.state.setdefault("porte", {})
        if log.get("day") != day:
            log.clear()
            log.update(day=day, approved=0, refused=0, keys=[], reasons=[])
        text = porte.describe(decision, auth)
        ok = self._audit("porte.controle", a, decision.status, reason=text, now=now,
                         after={"risk_check_id": decision.risk_check_id, "qty": decision.approved_size,
                                "expected_loss": decision.expected_loss, "open_risk_pct": decision.open_risk_pct,
                                "warnings": list(decision.warnings)},
                         authorization=auth.authorization_id, correlation_id=decision_id,
                         causation_id=decision_id)
        if auth.valid_at(now) and ok and intent is not None:
            log["approved"] += 1
            self._last_gate = {"asset": a, "intent": intent, "decision": decision, "auth": auth, "day": day,
                               "equity": float(equity), "cash": float(cash), "snapshot": porte.fingerprint(pf),
                               "decision_id": decision_id}
            return {"decision_id": decision_id, "risk_check_id": decision.risk_check_id,
                    "authorization_id": auth.authorization_id, "key": intent.idempotency_key}
        if auth.authorized and not ok:
            text = "achat refusé : journal d'audit impossible à écrire (un achat sans trace n'est pas permis)"
        log["refused"] += 1
        log["reasons"] = (log["reasons"] + [f"{a.upper()} : {text}"])[-10:]
        self.logger.warning(f"[PORTE] {a.upper()} : {text}")
        self._pending().pop(a, None)
        self._entry_notes[a] = ("cancelled", f"Achat refusé par la porte d'exécution : {text}")
        self._note_asset(a, *self._entry_notes[a])
        return None

    def _bought(self, a: str, plan: Dict[str, Any], trace: Dict[str, str], now: datetime,
                qty: Optional[float] = None, price: Optional[float] = None,
                fees: Optional[float] = None) -> None:
        """Achat exécuté : clé d'unicité gardée pour la journée, ordre et
        exécution dans le journal financier, trace dans le journal d'audit."""
        log = self.state.setdefault("porte", {})
        log.setdefault("keys", []).append(trace["key"])
        log["notional"] = float(log.get("notional") or 0.0) + float(plan["cost"])
        qty = float(qty if qty is not None else plan["qty"])
        price = float(price if price is not None else plan["entry"])
        self._journal("record_order", trace["key"], a, "BUY", qty, price, self.g.run_mode, "FILLED",
                      decision_id=trace["decision_id"], risk_check_id=trace["risk_check_id"],
                      authorization_id=trace["authorization_id"], stop=plan["stop"],
                      fees=fees if fees is not None else qty * price * self.p.fee, at=now.isoformat())
        q = self.g.quote
        self._audit("ordre.achat", a, "exécuté", now=now, authorization=trace["authorization_id"],
                    correlation_id=trace["decision_id"], causation_id=trace["risk_check_id"],
                    after={"qty": plan["qty"], "entry": Money.of(plan["entry"], q).as_dict(),
                           "stop": Money.of(plan["stop"], q).as_dict(), "cost": Money.of(plan["cost"], q).as_dict(),
                           "risk": Money.of(plan["risk_quote"], q).as_dict(), "mode": self.g.run_mode})
