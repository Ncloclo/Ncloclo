"""Réseau ou courant coupé pendant un ordre réel, contre le faux Binance.

La coupure est essayée à chaque requête d'un achat, d'un stop relevé et d'une
vente : avant qu'elle parte, puis après que Binance l'a faite. À la fin, le bot
sait exactement ce que Binance sait. Avant le 24/12/2026, une coupure juste
après l'envoi d'un stop faisait oublier une position encore ouverte."""

from datetime import timedelta

import ccxt
import pytest

import v29
from conftest import build_env
from fake_binance import FakeBinance
from test_trendguard import DAY, SIM_FROM, feed, make_bot, synthetic_market
from trendguard import cli
from trendguard.bot import TrendGuardBot

REQUESTS = ("create_order", "cancel_order", "fetch_order", "fetch_open_orders", "fetch_balance", "fetch_ticker",
            "fetch_my_trades")


class PowerCut(BaseException):
    """Tout s'arrête net : aucun `except Exception` ne la retient."""


class Line:
    """Le fil entre le bot et Binance, coupé à la requête `at`. `lost` : nombre
    de requêtes sans réponse, ou 0 pour une coupure de courant."""

    def __init__(self, exchange, only=REQUESTS):
        self.n, self.at, self.after, self.lost, self.fall, self.down, self.cut = 0, 0, False, 0, None, 0, False
        for name in REQUESTS:
            setattr(exchange, name, self._wrap(getattr(exchange, name), name in only))

    def arm(self, at, after, lost, fall=None):
        self.n, self.at, self.after, self.lost, self.fall, self.cut = 0, at, after, lost, fall, False

    def _wrap(self, real, counted):
        def call(*a, **k):
            if self.down:
                self.down -= 1
                raise ccxt.NetworkError("coupé")
            self.n += counted
            if counted and self.n == self.at:
                self.at, self.cut = 0, True
                if self.after:
                    real(*a, **k)
                if self.fall:
                    self.fall()
                if not self.lost:
                    raise PowerCut
                self.down = self.lost - 1
                raise ccxt.NetworkError("coupé")
            return real(*a, **k)
        return call


def _bot(fb, logger, store=None):
    env = build_env("live", fb=fb, logger=logger, use_oco=False, stop_only_protection=True, pending_order_timeout_sec=0)
    if store is not None:                                       # redémarrage sur ce que la base a gardé
        env.store = env.eng.store = store
        env.ctx = store.load_context() or v29.BotContext()
    return env


def _buy(env):
    env.eng.enter_planned(env.ctx, 1000.0, 0.10, 0.0913, 10.0, {"module": "trendguard"}, 1)


SCENES = {"achat": ([], _buy), "stop relevé": ([_buy], lambda e: e.eng._modify_stop(e.ctx, 0.0951, 2, "TG_TRAIL")),
          "vente": ([_buy], lambda e: e.eng.close_position(e.ctx, "TREND_STOP", 0.0999))}


def _play(logger, scene, *cut):
    """La scène avec sa coupure, puis les cycles suivants. None : la scène a
    moins de requêtes que cela."""
    fb, (before, act) = FakeBinance(quote_balance=1000.0), SCENES[scene]
    line, env = Line(fb), _bot(fb, logger)
    for step in before:
        step(env)
    at, after, lost, fall = cut
    line.arm(at, after, lost, (lambda: fb.set_price(0.09)) if fall else None)
    try:
        act(env)
    except PowerCut:
        env = _bot(fb, logger, env.store)
        v29.reconcile(env.ctx, env.cfg, env.ex, logger, env.eng)
    except ccxt.NetworkError:
        pass
    if not line.cut:
        return None
    line.down = 0
    for _ in range(3):
        env.eng.resolve_pending(env.ctx)
        if env.ctx.position.in_position:
            env.eng.maintain_protection(env.ctx, fb.fetch_ticker("TRX/USDT")["last"])
    return env


@pytest.mark.parametrize("fall", [False, True], ids=["", "le cours chute"])
@pytest.mark.parametrize("scene", SCENES)
def test_a_cut_at_any_moment_never_loses_a_position(logger, scene, fall):
    tried = 0
    for lost in (0, 1, 2, 4, 5, 6, 9, 99):
        for after in (False, True):
            at = 1
            while env := _play(logger, scene, at, after, lost, fall):
                where = f"{scene}, requête {at}, {'après' if after else 'avant'}, {lost} sans réponse"
                p, stops = env.ctx.position, env.fb.open_protection_orders()
                held = env.fb.free["TRX"] + env.fb.locked["TRX"]
                if held > 10:                                   # tenue : connue, avec son vrai stop
                    assert p.in_position and p.amount_held == pytest.approx(held, abs=1.5), where
                    assert [(o["id"], o["stop"]) for o in stops] == [(p.standalone_stop_order_id, p.sl_price)], where
                else:                                           # vendue : une fois, au prix réel
                    assert not p.in_position and not stops, where
                    noted = env.ctx.portfolio.last_trades
                    assert len(noted) == (env.fb.free["USDT"] != 1000.0), where
                    assert sum(t["pnl"] for t in noted) == pytest.approx(env.fb.free["USDT"] - 1000.0, abs=0.02), where
                assert not env.ctx.pending_order and not env.ctx.risk.halted, where
                at, tried = at + 1, tried + 1
    assert tried > 50


def test_coins_that_are_not_free_are_never_dust(live_env):
    """Vente demandée alors que tout est bloqué par un stop inconnu : la
    position était soldée comme de la poussière."""
    env = live_env
    env.fb.set_price(0.10)
    _buy(env)
    env.ctx.position.clear_protection_ids()
    held = env.ctx.position.amount_held
    assert env.eng._market_exit(env.ctx, held, "TREND_STOP", 0.0999) is False
    assert env.ctx.position.amount_held == held and env.ctx.position.has_protection_ids()
    assert env.eng.close_position(env.ctx, "TREND_STOP", 0.0999) and env.fb.free["TRX"] < 1


def test_a_recovered_position_has_no_take_profit(logger):
    """Base perdue, position reprise : TrendGuard n'a pas d'objectif de gain. Le
    bot en inventait un, et vendait au premier stop relevé au-dessus."""
    fb = FakeBinance(quote_balance=1000.0)
    _buy(_bot(fb, logger))
    env = build_env("live", fb=fb, logger=logger, use_oco=False, stop_only_protection=True, recovery_adopt_orders=True)
    v29.reconcile(env.ctx, env.cfg, env.ex, logger, env.eng)
    assert env.ctx.position.sl_price == 0.0913
    fb.set_price(0.14)
    assert env.eng._modify_stop(env.ctx, 0.12, 2, "TG_TRAIL")
    assert env.ctx.position.in_position and [o["stop"] for o in fb.open_protection_orders()] == [0.12]


# ---------- L'historique de TrendGuard ----------

def _cycle(bot, fb, close, day, minutes=5):
    for a in close.columns:
        fb.set_price(f"{a.upper()}/USDT", float(close[a].loc[day]))
    bot.run_cycle(now=day.to_pydatetime() + DAY + timedelta(minutes=minutes))


def _restart(bot, fb, logger):
    again = TrendGuardBot(bot.g, logger, fb, bot.store, v29.Notifier("", "", logger=logger))
    again.sleep = lambda s: None
    assert again.boot()
    return again


@pytest.fixture
def first_buy(logger):
    """Le bot en réel la veille de son premier achat, et le jour de cet achat."""
    close, volume = synthetic_market()
    bot, fb = make_bot("live", close, logger)
    feed(fb, close, volume)
    assert bot.boot()
    return bot, fb, close, close.index[SIM_FROM]


@pytest.mark.parametrize("lost", [0, 99], ids=["courant", "réseau"])
def test_a_purchase_confirmed_after_a_cut_enters_the_history(first_buy, logger, lost):
    bot, fb, close, day = first_buy
    line = Line(fb, only=("create_order",))
    line.arm(1, True, lost)
    try:
        _cycle(bot, fb, close, day)
    except PowerCut:
        bot = _restart(bot, fb, logger)
    except ccxt.NetworkError:
        pass
    line.down = 0
    bot._maintain_live()
    held = [s for s in bot.slots.values() if s.ctx.position.in_position]
    assert len(held) == 1
    a, p = held[0].base.lower(), held[0].ctx.position
    buy = [b for b in bot.state["buys"] if b["asset"] == a]
    assert len(buy) == 1 and buy[0]["qty"] == p.amount_held and buy[0]["price"] == p.buy_price
    assert bot.state["entry_traces"][a]["key"] and p.highest_close == pytest.approx(float(close[a].loc[day]))
    assert bot.store.load_context(key=held[0].eng.context_key).position.standalone_stop_order_id


def test_a_sale_made_while_the_bot_was_off_enters_the_history(first_buy, logger):
    """PC en veille, stop exécuté chez Binance : la vente manquait aux trades."""
    bot, fb, close, day = first_buy
    _cycle(bot, fb, close, day)
    s = next(s for s in bot.slots.values() if s.ctx.position.in_position)
    before = len(bot.state["trades"])
    fb.set_price(s.symbol, s.ctx.position.sl_price * 0.99)
    again = _restart(bot, fb, logger)
    sold = again.state["trades"][before:]
    assert [t["asset"] for t in sold] == [s.base.lower()] and not again.slots[s.base].ctx.position.in_position
    assert sold[0]["pnl"] < 0 and sold[0]["entry"] == s.ctx.position.buy_price and sold[0]["trace"]["key"]


def test_a_stopped_pair_is_told_and_restarted_by_resume(first_buy, logger, capsys, monkeypatch, tmp_path):
    bot, fb, close, day = first_buy
    s = bot.slots["ETH"]
    v29.halt_ctx(s.ctx, "PANIC_FAILED")
    bot._save_slot(s)
    _cycle(bot, fb, close, day)
    said = "achats arrêtés, vente d'urgence refusée par Binance (vérifiez sur Binance, puis commande resume, bot arrêté)"
    assert not bot._can_enter("eth") and any(said in line for line in bot.state["reasoning"]["lines"])
    monkeypatch.setattr(cli.v29, "Store", lambda *a, **k: bot.store)
    monkeypatch.setattr(cli.v29, "acquire_instance_locks", lambda *a: [])
    monkeypatch.setattr(bot.store, "close", lambda: None)
    assert cli._status(bot.g, resume=False) == 0 and f"ETH : {said}" in capsys.readouterr().out
    assert cli._status(bot.g, resume=True) == 0 and "Achats relancés sur ETH" in capsys.readouterr().out
    assert _restart(bot, fb, logger)._can_enter("eth")
