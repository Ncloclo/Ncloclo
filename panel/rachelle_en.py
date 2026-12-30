"""Rachelle in English (panel/assistant.py): the answers to the main topics,
written from the same data as the French ones. The panel speaks the official
language of the country of the device that views it (trendguard/profil.py) ;
for any language other than French, Rachelle answers in English and the
device translates if it can (or the configured AI answers in that language).
A topic without an English text is answered in French, saying so."""

from __future__ import annotations

import unicodedata
from typing import Any, Callable, Dict, List, Tuple

from trendguard import analyste, paiements, report_render
from trendguard.devise import XOF_PER_EUR
from trendguard.sauvegarde import KEEP
from trendguard.texte import decimales_prix, jour, norm
from trendguard.texte import en as english
from trendguard.valeurs_noms import ENGLISH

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
    held_back,
    hm,
    rule_settings,
    universe_size,
    wallet_line,
)
from .rachelle_comptes import accounts_text, mode_said
from .rachelle_pourquoi import why_text
from .rachelle_presse import headlines, news_text, values_text
from .rachelle_serveur import machine, on_server, phone_text, said, server_text
from .rachelle_trading import trading_text

WELCOME = f"I'm {NAME}, delighted to welcome you. How can I help you today?"
REFUSED = "🔒 I'm sorry, I can't answer this request: it concerns your security."
MASKED = ("🔒 I'm sorry, I masked your message: it seemed to contain secret information (key, password or code). "
          "It was neither sent nor saved. If it was a real key or password, I advise you to revoke it: on Binance, "
          "« API Management » → delete the key, then create a new one with masked input "
          "(python trendguard_bot.py set-keys).")
SCOPE = ("I can help you with the bot's goals, crypto and financial markets, trading, connecting and setting up "
         "your phone, payments in your country, using the panel and your access.")
NOT_UNDERSTOOD = "I'm sorry, I didn't quite understand your question. " + SCOPE + " Here are a few ideas:"
LISTENING = "I'm listening: what would you like to know?"
BUSY = "I am still answering your previous messages: let me finish, or stop me."
UNREAD = "⚠️ Part of my data cannot be read right now ({what}): my answer may be incomplete."
LOST = ("I can't tell you right now: part of my data cannot be read ({what}), and I would rather say so than give you "
        "a wrong figure.")
DATA_NAMES = {
    "state": "bot state", "status": "bot state", "news": "news and markets", "bourses": "world stock exchanges",
    "assets": "crypto prices", "trades": "closed trades", "btc_since": "bitcoin price", "analyste": "commodities analyst",
    "sections": "your sections", "comptes": "your accounts", "manuel": "your manual trading",
    "auto": "the auto trading team", "valeurs": "prices of all assets",
    "courtiers": "brokers", "reasoning": "reasoning of the day", "positions": "positions", "anticipation": "anticipation",
    "security": "security centre", "report": "daily report", "expert": "expert diagnosis", "modeles": "AI models",
    "rachelle": "the bot's agents", "chantiers": "roadmap", "acceptation": "paper acceptance", "deploiement": "live stages"}
FRENCH_ONLY = "(I can only explain this topic in French for now.)"
OPENERS = ("With pleasure!", "Of course!", "Very good question!", "Gladly!")
CLOSERS = ("Don't hesitate if you have another question.", "I remain at your disposal.",
           "Can I help you with anything else?")
SUGGESTIONS = ["What is the bot's goal?", "What will the bot do tonight?", "How is the crypto market doing?",
               "Am I safe?", "What are the buy signals of the day?", "Price of gold and Toyota",
               "Why does gold rise when interest rates fall?",
               "What is the minimum amount for 5 cryptos and 2 currencies?",
               "How do I trade by myself?", "What is the auto trading team doing?",
               "How do I pay in my country?", "What about the stock market?", "Connect my phone",
               "Host the bot on a server",
               "How do I use the panel?", "Create my access (password)", "What is a stop?"]


def num(v: Any, d: int = 2) -> str:
    try:
        return english(float(v), f",.{d}f")
    except (TypeError, ValueError):
        return "–"


def pc(v: Any, d: int = 1) -> str:
    try:
        return english(float(v), f"+.{d}f") + "%"
    except (TypeError, ValueError):
        return "–"


def px(v: Any) -> str:
    """A price with its useful digits (PEPE: 0.000004600, not 0.00000)."""
    try:
        a = float(v)
    except (TypeError, ValueError):
        return "–"
    return num(a, decimales_prix(a))


def rules(ctx: Dict[str, Any]) -> Dict[str, Any]:
    r = rule_settings(ctx)
    bear = (f"{float(r['bear_trail_atr']):g} × in a bear market" if float(r["bear_trail_atr"]) > 0
            else "the same in a bear market")
    return {"breakout_n": int(r["breakout_n"]), "regime_sma": int(r["regime_sma"]),
            "trail": f"{float(r['trail_atr']):g}", "bear": bear}


GLOSSARY = {
    "stop": ("**Stop**: the price level where the bot sells to limit the loss. The closing stop rises with the "
             "price ({trail} × the volatility below the high; {bear}) and is only checked at the daily close, to "
             "ignore wicks. The catastrophe stop, placed on Binance a little lower, protects against a crash "
             "between two closes."),
    "breakout": ("**Breakout**: the close goes above the highest price of the last {breakout_n} days. It is the "
                 "bot's entry signal, provided the 90-day trend is positive and the market is bullish."),
    "regime": ("**Market regime**: the bot compares bitcoin with its average of the last {regime_sma} days. "
               "Above it, a bull market: purchases allowed. Below it: no purchase, and stops are tightened to "
               "protect the gains."),
    "risk": ("**1% risk**: each purchase is sized so that, if it hits its stop, the loss is about 1% of the "
             "capital. A volatile crypto therefore gets a smaller position than a calm one. The bot may raise "
             "this risk to 2% at most, 0.25% at a time, only if its analysis justifies it, and goes back to 1% at "
             "the first warning (10% drop, bear market)."),
    "r": ("**R**: a multiple of the risk taken. +3 R = a gain equal to three times the loss planned at the start; "
          "−1 R = the planned loss."),
    "drawdown": ("**Drawdown (drop from the high)**: the gap between the current capital and its record. Beyond "
                 "−40%, the emergency stop blocks purchases; it lifts by itself after 60 days if the market has "
                 "turned bullish again (once a year), with the risk halved for 90 days."),
    "paper": ("**Demo (paper mode)**: the bot follows Binance's real prices, but with fictional money. In Live, it is "
              "your money: it takes a Binance key without the right to withdraw, a set capital, a successful Demo "
              "trial, two locks written by your own hand, then a phrase copied out."),
    "spread": ("**Bid/ask spread and order book**: if the spread exceeds 0.5% or too few offers exist near the "
               "price, the bot postpones the purchase and retries every 5 minutes for 6 hours, so as not to buy at "
               "a bad price."),
    "fees": ("**Fees**: 0.1% per purchase and per sale on Binance Spot (less with BNB). The historical results "
             "shown include them, with 0.1% price slippage."),
    "trend": ("**Trend following**: buy what is already rising and keep it as long as the rise lasts. Many small "
              "losses, a few big gains that make the result."),
    "fng": ("**Fear & Greed index**: a barometer of the crypto market's mood, from 0 (extreme fear) to 100 "
            "(euphoria). The bot does not use it to decide; it is shown for information."),
    "dominance": ("**Bitcoin dominance**: bitcoin's share of the total value of cryptos. When it rises, other "
                  "cryptos often do less well."),
    "rsi": ("**RSI (relative strength index)**: an oscillator from 0 to 100 comparing the size of recent rises and "
            "falls, most often over 14 periods. Above 70 the market is called « overbought », below 30 « oversold »; "
            "a strong trend can stay there for a long time. The bot does not use it: it buys the breakout of the "
            "{breakout_n}-day high, in a bull market, and sells on a trailing stop."),
    "macd": ("**MACD**: the gap between two exponential moving averages (often 12 and 26 periods), compared with "
             "its own average (9 periods); their crossings signal a change of momentum, often late. The bot does "
             "not use it: its rule relies on the breakout, bitcoin's regime and a trailing stop."),
    "sma": ("**Moving average**: the average of the last N daily closes, which smooths the variations (the "
            "exponential average gives more weight to recent days). The bot follows only one: bitcoin's "
            "{regime_sma}-day average. Above it, a bull market: purchases allowed; below it, no purchase."),
    "bollinger": ("**Bollinger Bands**: a moving average (often 20 days) between two bands two standard deviations "
                  "away; they widen when volatility rises. The bot does not use them: a combination with a "
                  "Bollinger strategy, studied (research.combinaisons), did better since 2023 but worse over "
                  "2018-2022; it was not kept."),
    "atr": ("**Volatility (ATR)**: the average range of a day (high minus low, opening gap included), over several "
            "days. The bot uses it for its stops: initial stop at 3 × the volatility, trailing stop at {trail} × the "
            "volatility below the high ({bear}). A volatile crypto therefore gets a smaller position, for the same "
            "1% risk."),
    "volume": ("**Volume**: the quantity traded over a period (in USDT on Binance). A move carried by high volume "
               "is more significant. The bot checks the bid/ask spread and the order book before buying; a rise of "
               "more than 60% with a volume at least three times its 30-day median is taken as a real move, not as "
               "a quotation error."),
    "support": ("**Support and resistance**: levels where the price has often bounced (support) or stalled "
                "(resistance). The bot draws none: it buys when the close goes above the {breakout_n}-day high, "
                "that is, when a resistance is crossed."),
    "chandelier": ("**Candlestick**: each candle of a chart shows the open, high, low and close of a period. The "
                   "bot decides on daily candles (close at 00:00 UTC); the panel's charts also show hourly "
                   "candles."),
    "capitalisation": ("**Market capitalisation**: the price multiplied by the number of tokens in circulation; it "
                       "measures the size of a crypto. The crypto market's capitalisation is shown with the "
                       "markets and news. The bot does not use it to choose."),
    "stablecoin": ("**Stablecoin**: a token whose price follows a currency (USDT and USDC follow the dollar). The "
                   "bot's capital is counted in USDT. The risk: a stablecoin losing its peg; the bot's watch "
                   "monitors this kind of announcement."),
    "halving": ("**Bitcoin halving**: about every four years, the miners' reward is halved; the last one took place "
                "in April 2024. The bot does not use it: its rule follows prices only."),
    "dca": ("**DCA (regular purchases)**: investing the same amount at fixed intervals, whatever the price. It is "
            "not the bot's method: it only buys on a breakout, in a bull market, risking 1% of the capital per "
            "purchase."),
    "levier": ("**Leverage**: borrowing to buy more than one's capital; gains and losses are multiplied accordingly. "
               "The bot trades spot, without leverage: its leverage study (docs/LEVIER.md) allows none; at 1.25×, "
               "the worst drop since 2023 would go from −33.6% to −40.3% (emergency stop hit)."),
    "short": ("**Short selling**: betting on a fall by selling a borrowed asset. The bot does not do it: on Binance "
              "Spot it only buys, and stays in USDT in a bear market."),
    "liquidite": ("**Liquidity**: how easily one can buy or sell without moving the price. Before each purchase, the "
                  "bot checks the bid/ask spread (0.5% at most) and the offers near the price; otherwise it "
                  "postpones the purchase."),
    "slippage": ("**Slippage**: the gap between the price wanted and the price obtained. The bot's historical "
                 "results count 0.1% slippage per order on top of fees: a round trip costs about 0.4% of the "
                 "price."),
    "ordre": ("**Orders**: a market order executes at once at the best available price; a limit order waits for a "
              "given price; a stop order triggers at a threshold. The bot decides once a day, after the 00:00 UTC "
              "close, and places its catastrophe stop on Binance. In Demo, no real order is sent."),
    "sharpe": ("**Sharpe ratio**: the return above the risk-free rate divided by the volatility of returns; the "
               "higher it is, the steadier the gain. The bot rather judges its studies by the Calmar ratio (annual "
               "return divided by the worst drop): 1.62 over 2018-2022 and 0.95 since 2023 for the current rule "
               "(docs/LEVIER.md)."),
    "backtest": ("**Backtest**: replaying a rule on price history. The bot's (Binance prices, fees and slippage "
                 "included): from 01/01/2023 to 22/11/2026, about +32% a year, worst drop −34%; BTC simply held "
                 "over the same period: +269% in total, worst drop −53%. The settings were chosen over 2018-2022 "
                 "and frozen on 23/05/2026. Past results, no guarantee."),
}


def gloss(key: str) -> Callable[[Dict[str, Any]], str]:
    return lambda ctx: GLOSSARY[key].format(**rules(ctx))


def a_hello(ctx: Dict[str, Any]) -> str:
    return ("Hello, delighted to see you again! What can I do for you? You can pick a question below or write "
            "your own.")


def a_who(ctx: Dict[str, Any]) -> str:
    return (f"My name is {NAME}, the assistant of your TrendGuard panel. " + SCOPE
            + " I can't change anything myself: I explain, you decide.")


def a_thanks(ctx: Dict[str, Any]) -> str:
    return "My pleasure! I remain at your disposal if you have another question."


def a_bye(ctx: Dict[str, Any]) -> str:
    return "Goodbye, and thank you for your visit! Have a lovely day, see you soon."


def a_objectives(ctx: Dict[str, Any]) -> str:
    st = ctx.get("status") or {}
    r = rules(ctx)
    return (
        "**Goal**: capture the big trends of every market while limiting each loss: cryptos, currencies, commodities, "
        "indices, stocks and bonds, on an equal footing.\n"
        + (f"- {every_value(ctx)} assets followed, all with the same information: price, trend, signal of the rule, minimum "
           "amount (“All assets” page).\n" if every_value(ctx) else "")
        + "- Your sections: a portfolio of fictional money, one equal pocket per open section, the same rule everywhere "
        "(« Sections » page).\n"
        f"- The bot capital, the only road to real money: {universe_size(ctx)} cryptos quoted in USDT on Binance Spot "
        f"({mode_said(st.get('mode'), 'en')}). Its rule:\n"
        f"- Purchase when a crypto breaks its high of the last {r['breakout_n']} days and its underlying trend "
        "(90 days) is positive, only if bitcoin is above its "
        f"{r['regime_sma']}-day average (bull market).\n"
        "- Each purchase risks 1% of the capital; the bot can go up to 2% in steps if its analysis justifies it, "
        f"and goes back to 1% at the first warning; {int(st.get('max_positions') or 8)} positions at most.\n"
        "- Sale when the price closes below a stop that rises with the price; a catastrophe stop placed on "
        "Binance against crashes; emergency stop at −40%.\n"
        "- History on Binance's real prices (fees included), from 1 January 2023 to 22 November 2026: about "
        "+32% a year, worst drop −34%. BTC held without doing anything over the same period: +269% in total "
        "(about +40% a year), worst drop −53%. 35 to 50% winning trades: the gains, larger than the losses, "
        "make the result. Past results, no guarantee for the future.")


def a_anticipation(ctx: Dict[str, Any]) -> str:
    """Likely sales and purchases at the next close, with current prices."""
    f = ctx.get("anticipation") or {}
    if not f.get("ready"):
        return ("The anticipation will be available after the bot's first decision (daily close at 00:00 UTC): I "
                "will then be able to tell you what it will probably do.")
    lines = [f"**Next decision in {hm(f.get('hours_left'))}** (00:00 UTC close). With the current prices:"]
    sells = [s for s in f.get("sells") or [] if s["prob"] >= 0.05][:4]
    for s in sells:
        lines.append(f"- 📉 {s['asset'].upper()}: sold if the close falls below {px(s['stop'])} "
                     f"({pc(s['dist_pct'])} from the price), probability {round(s['prob'] * 100)}%.")
    if f.get("sells") and not sells:
        lines.append("- 📉 No likely sale: all positions are far from their stop.")
    buys = [b for b in f.get("buys") or [] if b["prob"] >= 0.05][:4]
    for b in buys:
        blocked = ", but blocked" if b.get("blocked") else ""
        lines.append(f"- 📈 {b['asset'].upper()}: purchase if the close goes above {px(b['trigger'])} "
                     f"({pc(b['dist_pct'])} from the price), probability {round(b['prob'] * 100)}%{blocked}.")
    if not buys:
        lines.append("- 📈 No likely purchase before the close.")
    r = f.get("risk") or {}
    if r:
        lines.append(f"- Risk committed: {num(r.get('open_risk_pct'), 1)}% of the capital out of "
                     f"{num(r.get('budget_pct'), 0)}% allowed, {r.get('slots', 0)} free slot(s).")
    lines.append("These are indicative probabilities, not certainties: the bot decides alone at the close, with "
                 "its usual rules.")
    return "\n".join(lines)


def a_status(ctx: Dict[str, Any]) -> str:
    st = ctx.get("status") or {}
    state = {"running": "running", "stopped": "stopped", "starting": "starting", "stopping": "stopping",
             "restarting": "restarting automatically"}.get(st.get("state"), st.get("state") or "unknown")
    lines = [f"The bot is **{state}** ({mode_said(st.get('mode'), 'en')})."]
    if st.get("equity") is not None:
        ch = ""
        if st.get("start_equity"):
            ch = f", {pc((st['equity'] / st['start_equity'] - 1) * 100)} since the start"
        lines.append(f"- Capital: {num(st['equity'])} USDT{ch}.")
    lines.append(f"- Positions: {st.get('positions', 0)} / {st.get('max_positions', 8)}.")
    if st.get("drawdown_pct") is not None:
        lines.append("- Drop from the high: " + (f"{pc(st['drawdown_pct'])}." if st["drawdown_pct"] < 0
                                                  else "none, the capital is at its high."))
    if st.get("regime_bull") is not None:
        lines.append("- Crypto market: " + ("bullish, purchases allowed." if st["regime_bull"] else "bearish, no purchase."))
    lines += [w for w in [wallet_line(ctx, "en")] if w]
    return "\n".join(lines)


def a_crypto_market(ctx: Dict[str, Any]) -> str:
    """The crypto market right now (bitcoin, market cap, dominance, Fear & Greed)."""
    news = ctx.get("news") or {}
    m = news.get("markets") or {}
    c, f = m.get("crypto"), m.get("fear_greed")
    lines = ["**Crypto market right now**:"]
    btc = (news.get("crypto_prices") or {}).get("btc") or {}
    if btc.get("price"):
        lines.append(f"- Bitcoin: ${num(btc['price'], 0)} ({pc(btc.get('change_pct'))} over 24 h).")
    if c:
        lines.append(f"- Total market cap: ${num(c['market_cap_usd'] / 1e9, 0)} billion "
                     f"({pc(c.get('market_cap_change_24h_pct'))} over 24 h); bitcoin dominance "
                     f"{num(c.get('btc_dominance_pct'), 1)}%.")
    if f:
        lines.append(f"- Fear & Greed: {f['value']}/100 (0 = extreme fear, 100 = euphoria).")
    st = ctx.get("status") or {}
    if st.get("regime_bull") is not None:
        sma = rules(ctx)["regime_sma"]
        lines.append("- For the bot: " + (f"BTC above its {sma}-day average, purchases allowed." if st["regime_bull"]
                                          else f"BTC below its {sma}-day average, no purchase."))
    heads = headlines(ctx, "crypto")
    if heads:
        lines += ["Headlines:"] + heads
    if len(lines) == 1:
        lines.append("- Data loading: try again in a minute.")
    return "\n".join(lines)


def a_finance(ctx: Dict[str, Any]) -> str:
    news = ctx.get("news") or {}
    quotes = {q["id"]: q for q in (news.get("markets") or {}).get("quotes") or []}
    lines = ["**Financial markets (change of the day)**:"]
    for qid in ("sp500", "nasdaq", "cac40", "gold", "oil", "eurusd", "us10y"):
        q = quotes.get(qid)
        if q:
            unit = "%" if q.get("unit") == "%" else ""
            lines.append(f"- {q['name']}: {num(q['price'], 2 if q['price'] < 1000 else 0)}{unit} "
                         f"({pc(q.get('change_pct'), 2)}).")
    heads = headlines(ctx, "finance")
    if heads:
        lines += ["Headlines:"] + heads
    if len(lines) == 1:
        lines.append("- Prices loading: try again in a minute.")
    lines.append("The bot follows currencies, commodities, indices, stocks and bonds on an equal footing with cryptos: ask "
                 "me “Toyota price”, “currencies” or “buy signals”, or open the “All assets” page. With its capital, "
                 "the bot only buys cryptos; your sections buy the rest with fictional money.")
    return "\n".join(lines)


def a_news(ctx: Dict[str, Any]) -> str:
    return news_text(ctx, "en")


def a_pourquoi(ctx: Dict[str, Any]) -> str:
    return why_text(ctx, "en")


def a_serveur(ctx: Dict[str, Any]) -> str:
    return server_text(ctx, "en")


def a_phone(ctx: Dict[str, Any]) -> str:
    if on_server(ctx):
        return phone_text(ctx, "en")
    urls = (ctx.get("status") or {}).get("lan_urls") or []
    now = (f"Wi-Fi access already active: open {urls[0]} on the phone." if urls else
           "Wi-Fi access is not active on this panel yet.")
    return (
        "**Connecting from a phone** (same Wi-Fi as the PC):\n"
        "- 1. On the PC, create your access: python trendguard_bot.py set-panel-password (masked input) and "
        "answer « o » to « accès depuis un téléphone ».\n"
        "- 2. The panel opens to the Wi-Fi at the next computer start; right away: VS Code task « Panneau — accès "
        "téléphone (port 8766) ».\n"
        "- 3. Windows asks to allow Python: tick « Private networks » only.\n"
        "- 4. On the phone, open the address shown in Settings ▸ On your phone (http://PC-address:port) and enter "
        "the password.\n"
        f"{now}\n"
        "Away from home (4G): never open a port on your router; install a free VPN such as Tailscale on the PC "
        "and the phone, or put the bot on a server (ask me “host the bot”). Avoid public Wi-Fi.")


def a_phone_setup(ctx: Dict[str, Any]) -> str:
    return (
        "**Setting up the phone** (the panel becomes an app):\n"
        "- Android (Chrome): open the panel, menu ⋮ then « Add to home screen » or « Install app ».\n"
        "- iPhone (Safari): Share button then « Add to Home Screen ».\n"
        "- The TrendGuard icon then opens full screen, with the tab bar at the bottom.\n"
        f"- Alerts on the phone: WhatsApp or e-mail with python trendguard_bot.py alerts configurer (on {machine(ctx, 'en')}), "
        "then python trendguard_bot.py alerts tester.\n"
        "There is no APK file to download, and none is needed: the app installs from the panel itself.")


def a_interface(ctx: Dict[str, Any]) -> str:
    """Le mode d'emploi du panneau, en anglais : les boutons du haut, puis chaque groupe du menu."""
    return (
        "**Using the panel**:\n"
        "- AUTO (top right) starts the automation; STOP stops it cleanly, with no restart. In Live, a "
        "confirmation is asked.\n"
        "- « Demo » and « Live », next to it, open the « Accounts » page: they show, they change nothing. « Manual trading » "
        "opens the page where you place your own orders, « Auto trading » the one of the team of agents; both with fictitious money.\n"
        "- The menu sorts the pages into six groups; under each page's title, what it holds.\n"
        "- My bot: dashboard (the six sections, your two portfolios, « What the bot thinks », news ticker that pauses under "
        "the mouse), accounts (Demo, Live, bot capital), your sections, all assets (search, sorting, signals of the day), "
        "positions and sales, charts (a click opens the detail: candles, purchases, sales, stops, zoom), log.\n"
        "- Trading: manual trading (charts, orders, alerts, market filter, review and practice on the past, for every asset); auto "
        "trading (the team of agents, its meetings, the technique of each section).\n"
        "- The six sections: cryptos, currencies, commodities, indices, stocks, bonds, each with the same information; the "
        f"Cryptos page also shows why the bot keeps or drops its {universe_size(ctx)} cryptos.\n"
        "- Watch and analysis: news (crypto and financial markets, filterable articles), watch, "
        "commodities analyst, videos.\n"
        "- Exchanges and brokers: countries of the world, world stock exchanges, BRVM, brokers (demo accounts only).\n"
        "- Settings and tools: settings (start with the computer, alerts, theme, language, phone), "
        "payment (the ways to pay in your country), workshop.\n"
        "- Rachelle (bottom right) answers your questions; she can't change anything.")


def a_account(ctx: Dict[str, Any]) -> str:
    st = ctx.get("status") or {}
    active = ("A password is already set for this panel." if st.get("password") else
              "No password is set: the panel is only open on this PC.")
    head = ("**Your access to the panel**: there is no public sign-up, because the panel controls a bot that "
            "manages money. Access is reserved for the owner:\n")
    if on_server(ctx):
        return head + said("access", "en") + "Never type this password in this window."
    return head + (
        "- On the PC itself, no password: only this PC can access it.\n"
        "- For a phone, create or change the password on the PC: python trendguard_bot.py set-panel-password "
        "(10 characters minimum, masked input).\n"
        "- Each device stays signed in for 30 days; « Log out » in Settings.\n"
        "- To sign out every device: change the password, then restart the computer.\n"
        f"{active}\n"
        "Never type this password in this window.")


def a_keys(ctx: Dict[str, Any]) -> str:
    ip = said("ip", "en") if on_server(ctx) else "the IP address of your connection if possible"
    return (
        "**Binance keys, safely**:\n"
        "- Create the key on Binance with reading and Spot trading, NEVER the withdrawal permission, and limit it "
        f"to {ip}.\n"
        f"- Save it on {machine(ctx, 'en')} with python trendguard_bot.py set-keys: masked input, checked with Binance, stored in "
        "the private .env file.\n"
        "- Never paste it in a conversation, an e-mail or this panel. If it happened: delete it on Binance and "
        "create a new one.\n"
        "- Turn on two-factor authentication (2FA) on your Binance account.")


def a_security(ctx: Dict[str, Any]) -> str:
    sec = ctx.get("security") or {}
    checks = sec.get("checks") or []
    ok = sum(1 for c in checks if c.get("ok") is True)          # passed out of checked, as in the panel
    warn = sum(1 for c in checks if c.get("ok") is False)
    info = len(checks) - ok - warn
    lines = ["**Your security**" + (f": {ok} protections green out of {ok + warn} checked"
                                    + (f", {info} for information" if info else "") + "."
                                    if checks else ".")]
    lines += ["My advice:",
              "- Never type a key, a password or a code in a message, even here.",
              "- Binance key without the withdrawal permission, limited to your IP address; two-factor "
              "authentication (2FA) on the account.",
              said("ports", "en") if on_server(ctx) else
              "- Away from home, use a VPN (Tailscale), never an open port on the router.",
              "- Beware of messages promising gains or asking for your codes: Binance will never ask for them.",
              "- The details of each check are in Settings ▸ Security report."]
    return "\n".join(lines)


def a_alerts(ctx: Dict[str, Any]) -> str:
    return (f"**Alerts**: Telegram, e-mail and WhatsApp. On {machine(ctx, 'en')}: python trendguard_bot.py alerts configurer "
            "(masked input), then python trendguard_bot.py alerts tester, or the « Test » button in Settings. By "
            "default, only critical alerts go by e-mail and WhatsApp (ALERT_LEVEL=all to receive everything).")


def a_autonomy(ctx: Dict[str, Any]) -> str:
    if on_server(ctx):
        return said("autonomy", "en")
    au = (ctx.get("status") or {}).get("autonomy") or {}
    auto = (f"Starting with the computer is {'on' if au['autostart'] else 'off'} (Settings ▸ Autonomy). "
            if "autostart" in au else "")
    return ("**Autonomy**: AUTO starts a supervisor that restarts the bot if it crashes or freezes. "
            f"{auto}The PC does not go to sleep by itself while the bot "
            "runs. STOP is respected: no restart, even after a reboot, until the next AUTO.")


def a_sauvegardes(ctx: Dict[str, Any]) -> str:
    return (f"**Backups**: every night, the bot copies its database (positions, trades, settings) to its “sauvegardes” "
            f"folder, reads the copy back and keeps the last {KEEP}. A damaged copy never replaces a good one; the daily "
            "report says whether all went well.\n"
            "**If the database gets damaged**, the panel says so at the top of every page. In the bot's folder:\n"
            "- 1. Stop the bot: python trendguard_bot.py stop\n"
            "- 2. Put the latest backup back: python trendguard_bot.py restaurer-base (the old database is kept beside "
            "it)\n"
            "- 3. Start it again with the AUTO button.\n"
            "Do not copy a backup by hand: after a power cut, what is left of the old database would damage it too.")


def a_report(ctx: Dict[str, Any]) -> str:
    r = ctx.get("report") or {}
    if not r.get("ready"):
        return ("**Daily report**: every day at 00:30 UTC, the bot makes a deep analysis (security, health, "
                "strategy, skills, code) and sends it to you by e-mail and WhatsApp. The first one is not ready "
                "yet: Settings ▸ Daily report ▸ Generate now.")
    ok, n = report_render.judged(r.get("score"))
    return (f"**Daily report of {jour(r.get('day'))}**: {ok} compliant checks out of {n} verified. "
            "Full report (in French): Settings ▸ Daily report ▸ Full report.")


ADVICE = {"open": "I can't decide for you: nobody knows tomorrow's price.",
          "facts": "Here are today's facts, and what the bot's rule says.",
          "sell": "To sell, this rule waits for no forecast: it sells when the close falls below its stop, which rises with the price "
                  "and never goes down.",
          "close": "Only invest what you can afford to lose."}


def a_advice(ctx: Dict[str, Any]) -> str:
    return f"{ADVICE['open']} {ADVICE['close']}"


def a_sell(ctx: Dict[str, Any]) -> str:
    lines = ["**The bot also sells, automatically**: each purchase is sold when the day's close falls below its "
             "trailing stop. This stop rises with the price and never goes down: the gain is locked in as it "
             "goes, and the sale happens when the trend runs out of steam. A catastrophe stop placed on Binance "
             "protects against a crash between two closes."]
    for p in ((ctx.get("positions") or {}).get("positions") or [])[:8]:
        if not p.get("entry") or not p.get("stop"):
            continue
        locked = p["stop"] / p["entry"] - 1
        lines.append(f"- {p['asset'].upper()}: sale if the close falls below {px(p['stop'])}; "
                     f"{'gain' if locked >= 0 else 'loss'} locked at {pc(locked * 100)}.")
    lines.append("Selling earlier, at a fixed gain, did worse in the past: +0.45 to +0.54 R per trade against "
                 "+0.70 R by letting the gain run. Sales appear as a red ▼ on the charts.")
    return "\n".join(lines)


def a_selection(ctx: Dict[str, Any]) -> str:
    sel = (ctx.get("status") or {}).get("selection") or {}
    n, total = len(sel.get("active") or []), universe_size(ctx)
    mode = "auto selection" if sel.get("mode") == "auto" else "manual selection"
    return ("**Choosing the bot's cryptos** (Cryptos page):\n"
            f"- Auto selection: all {total} cryptos followed are ticked; the bot buys one only on its signal, in "
            "a bull market. It is the default, recommended setting.\n"
            "- Manual selection: at first, the 10 most profitable cryptos over 2 years are ticked; tick or untick "
            "the others (as long as none is ticked, the bot buys nothing).\n"
            "- A held crypto that leaves the selection stays managed until it is sold."
            + (f"\nCurrently: {mode}, {n} buyable crypto(s) out of {total}." if sel else ""))


def a_sections(ctx: Dict[str, Any]) -> str:
    return about_sections(ctx, "en", ENGLISH)


def a_valeurs(ctx: Dict[str, Any]) -> str:
    return values_text(ctx, "en") + ("" if every_value(ctx) else "\n\n" + a_finance(ctx))


def a_watch(ctx: Dict[str, Any]) -> str:
    return ("**Watch**: every hour, and just before each decision, the bot reads Binance's official announcements "
            "(a crypto that Binance delists is no longer bought) and, if AIs are configured, their opinion on "
            "the news, as advice only. The details are in the Watch tab.")


def a_risk(ctx: Dict[str, Any]) -> str:
    text = GLOSSARY["risk"]
    f = ctx.get("anticipation") or {}
    r = f.get("risk") or {}
    if f.get("ready") and r:
        text += (f"\nRight now: {r.get('positions', 0)} position(s), risk committed {num(r.get('open_risk_pct'), 1)}% "
                 f"out of {num(r.get('budget_pct'), 0)}% allowed, {r.get('slots', 0)} free slot(s) for new "
                 "purchases.")
    return text


def a_bourses(ctx: Dict[str, Any]) -> str:
    b = ctx.get("bourses") or {}
    rows = b.get("rows") or []
    if not rows:
        return "The world's stock exchanges are described on the « World stock exchanges » page of the panel."
    opened = [r["name"].split(" (")[0] for r in rows if (r.get("status") or {}).get("open")]
    lines = [f"**World stock exchanges**: {len(rows)} exchanges followed, {len(opened)} in session right now"
             + (f" ({', '.join(opened[:5])})" if opened else "") + "."]
    lines.append("To invest from your country: an approved intermediary for your country's exchange; elsewhere, a "
                 "regulated international broker that accepts residents of your country (to be checked).")
    lines.append("The details of each exchange (hours, indices, regulator, access from your country) are on the "
                 "« World stock exchanges » page. The bot reads these exchanges for its knowledge; it places no "
                 "order there.")
    return "\n".join(lines)


def a_courtiers(ctx: Dict[str, Any]) -> str:
    c = ctx.get("courtiers") or {}
    acc = c.get("accounts") or {}
    lines = ["**Brokers and demo accounts** (never a real account, no order sent):"]
    for key, label in (("mt5", "MetaTrader 5 (currencies, gold, indices)"),
                       ("alpaca", "Alpaca (US stocks, paper account)")):
        s = acc.get(key) or {}
        lines.append(f"- {label}: {STATES.get(str(s.get('state')), 'not connected')}.")
    lines.append("Connect a demo account: python trendguard_bot.py courtiers set-key mt5 (or alpaca, bybit…), "
                 "masked input, account checked before being kept.")
    return "\n".join(lines)


# Account states (trendguard/courtiers.py, STATES, same keys), in English.
STATES = {"absent": "not connected", "attente": "not read yet", "demo": "demo connected", "refuse": "REFUSED",
          "erreur": "error", "ferme": "terminal closed", "indisponible": "unavailable"}


REGIMES = {"tendance_haussiere": "uptrend", "tendance_baissiere": "downtrend", "range": "range (no direction)",
           "volatilite_haute": "high volatility", "choc": "shock"}
DIRECTIONS = {"haussier": "higher", "baissier": "lower", "neutre": "no clear direction"}
STATUSES = {"alerte": "ALERT", "surveillance": "watch", "rien": "nothing", "suspendu": "suspended"}
EXPERT_NAMES = {"technique": "technical", "quant": "quant", "macro": "macro", "fondamental": "fundamental",
                "saisonnier": "seasonal", "positionnement": "positioning", "climat": "climate",
                "geopolitique": "geopolitics"}


def a_analyste(ctx: Dict[str, Any]) -> str:
    """The commodities analyst: the named market, or all of them."""
    v = ctx.get("analyste") or {}
    rows = v.get("analyses") or []
    if not rows:
        return "The commodities analyst has not worked yet: it follows the daily reading of prices (« Analyst » page)."
    raw = unicodedata.normalize("NFKD", str(ctx.get("message", "")))
    text = " ".join("".join(ch if ch.isalnum() else " " for ch in raw if not unicodedata.combining(ch)).lower().split())
    picked = [a for a in rows if a["marche"] in analyste.named(text)][:2]
    lines = []
    for a in picked or sorted(rows, key=lambda x: -x["probabilite"])[:5]:
        lv = a.get("niveaux") or {}
        line = (f"- **{ENGLISH.get(a['marche'], a['nom'])}**: {STATUSES[a['statut']]}, leaning "
                f"{DIRECTIONS[a['direction']]} over 1-6 weeks ({a['probabilite'] * 100:.0f}%), {REGIMES[a['regime']]}")
        if picked and lv.get("invalidation") is not None:
            line += f"; the idea fails on a close {'below' if a['direction'] == 'haussier' else 'above'} {lv['invalidation']:,.2f}"
        lines.append(line + ".")
        if picked:
            votes = ", ".join(f"{EXPERT_NAMES.get(k, k)} {val:+.2f}" for k, val in (a.get("avis_experts") or {}).items()
                              if val is not None)
            lines.append(f"  Experts: {votes}." + (" Disputed market." if a.get("desaccords") else ""))
    head = "**Commodities analyst**" + (f" (session of {v.get('last_close')})" if v.get("last_close") else "") + ":"
    return "\n".join([head] + lines + ["Information only: no order; the bot's rule does not change."])


def a_paiements(ctx: Dict[str, Any]) -> str:
    country = str(ctx.get("country") or "CI")
    v = paiements.methods(country)
    lines = [f"**Paying and getting paid in {v['name_en']}** (information, to be checked with each service):"]
    for k in v["kinds"]:
        names = [m["name_en"] for m in v["methods"] if m["kind"] == k["code"]]
        if names:
            lines.append(f"- {k['en']}: {', '.join(names[:6])}.")
    lines.append("For the bot: USDT can be bought on Binance (P2P with your local methods, or by card); never "
                 "release USDT before you see the money arrive.")
    lines.append(v["safety"][0]["en"])
    lines.append("The details are on the « Payment » page of the menu.")
    return "\n".join(lines)


BOT_STATES = {"running": "running", "stopped": "stopped", "starting": "starting", "stopping": "stopping",
              "restarting": "restarting automatically"}      # the bot itself (STATES: broker accounts)
REASONS = {"STOP": "closing stop hit", "EXCHANGE_STOP": "catastrophe stop (placed on Binance) hit",
           "DELISTED": "delisted by Binance", "STOP_LATE": "closing stop (catch-up)", "TP": "profit taken"}


def _since(st: Dict[str, Any]) -> str:
    return f" since the start on {jour(st['started_at'])}" if st.get("started_at") else ""


def a_positions(ctx: Dict[str, Any]) -> str:
    """Open positions, their result and their stop."""
    st = ctx.get("status") or {}
    view = ctx.get("positions") or {}
    pos = view.get("positions") or []
    most = int(st.get("max_positions") or 8)
    if not pos:
        bear = (f" The market is bearish (bitcoin below its {rules(ctx)['regime_sma']}-day average): no purchase "
                "while it lasts." if st.get("regime_bull") is False else "")
        cash = f" ({num(st['equity'])} USDT)" if st.get("equity") is not None else ""
        return f"**No open position**: the bot is entirely in USDT{cash}.{bear} It can hold {most} positions at most."
    lines = [f"**{len(pos)} open position(s)** out of {most} at most:"]
    for p in pos[:8]:
        parts = [f"bought at {px(p.get('entry'))}"]
        if p.get("price") is not None:
            parts.append(f"price {px(p['price'])}")
        if p.get("pnl_pct") is not None:
            parts.append(pc(p["pnl_pct"]))
        if p.get("r") is not None:
            parts.append(f"{float(p['r']):+.2f} R")
        if p.get("stop") is not None:
            dist = f" ({pc(p['stop_dist_pct'])} from the price)" if p.get("stop_dist_pct") is not None else ""
            parts.append(f"stop {px(p['stop'])}{dist}")
        since = f", since {jour(p['entry_date'])}" if p.get("entry_date") else ""
        lines.append(f"- {str(p.get('asset', '')).upper()}: " + ", ".join(parts) + since + ".")
    if view.get("stale"):
        lines.append("(Current prices unavailable: results may be missing.)")
    lines.append("Each position is sold if the daily close falls below its stop; a catastrophe stop placed on Binance "
                 "protects it between two closes.")
    return "\n".join(lines)


def _trade_line(t: Dict[str, Any]) -> str:
    parts = []
    if t.get("entry") and t.get("exit"):
        parts.append(f"bought {px(t['entry'])} → sold {px(t['exit'])}")
    if t.get("r") is not None:
        parts.append(f"{float(t['r']):+.2f} R")
    if t.get("pnl") is not None:
        parts.append(f"{float(t['pnl']):+,.2f} USDT")
    if t.get("days") is not None:
        parts.append(f"{t['days']} d")
    code = str(t.get("reason") or "")
    why = REASONS.get(code, code.lower() or "reason not recorded")
    return f"- {str(t.get('asset', '')).upper()} on {jour(t.get('date'))}: " + ", ".join(parts) + f" ({why})."


def a_trades(ctx: Dict[str, Any]) -> str:
    """Closed trades (count, success, latest), and why a named crypto was sold."""
    st = ctx.get("status") or {}
    trades = list(ctx.get("trades") or [])
    since = _since(st)
    named = assets_named(ctx.get("message", ""), ctx)
    rule = (f"The bot sells when the daily close falls below its trailing stop, which rises with the price "
            f"({rules(ctx)['trail']} × the volatility below the high): it is its rule, applied without exception.")
    if named:
        mine = [t for t in trades if t.get("asset") in named]
        names = ", ".join(a.upper() for a in named)
        if not mine:
            total = f"It has made {len(trades)} trade(s) in all." if trades else "It has not made any trade yet."
            return f"The bot has sold no {names} position{since}: it did not buy any. {total}\n{rule}"
        return "\n".join([f"**Trades on {names}**{since}:"] + [_trade_line(t) for t in mine[:5]] + [rule])
    if not trades:
        bear = (f" The market is bearish (bitcoin below its {rules(ctx)['regime_sma']}-day average): the rule does "
                "not buy while it lasts." if st.get("regime_bull") is False else "")
        return (f"**No closed trade{since}**: the bot has not bought or sold anything yet.{bear} In the long run, "
                "expect 35 to 50% winning trades: a few big gains make the result.")
    wins = [t for t in trades if float(t.get("pnl") or 0) > 0]
    pnl = sum(float(t.get("pnl") or 0) for t in trades)
    total_r = sum(float(t.get("r") or 0) for t in trades)
    return "\n".join([f"**{len(trades)} closed trade(s){since}**: {len(wins)} winning "
                      f"({len(wins) / len(trades) * 100:.0f}%), result {pnl:+,.2f} USDT, i.e. {total_r:+.2f} R.",
                      "Latest trades:"] + [_trade_line(t) for t in trades[:5]]
                     + ["Details: Positions page."])


def a_performance(ctx: Dict[str, Any]) -> str:
    """The bot's result since its start, against bitcoin simply held over the same period, then the history."""
    st = ctx.get("status") or {}
    lines = [f"**The bot's performance**{_since(st)}:"]
    eq, start = st.get("equity"), st.get("start_equity")
    if eq is not None and start:
        lines.append(f"- The bot: {num(start)} → {num(eq)} USDT, i.e. {pc((eq / start - 1) * 100)}.")
    btc = ctx.get("btc_since") or {}
    if btc.get("start") and btc.get("now"):
        lines.append(f"- BTC simply held over the same period: {px(btc['start'])} → {px(btc['now'])} USDT, i.e. "
                     f"{pc((btc['now'] / btc['start'] - 1) * 100)}.")
    else:
        lines.append("- BTC held over the same period: starting price unavailable for now.")
    if not ctx.get("trades"):
        lines.append("- No closed trade: the capital has not moved yet"
                     + (" (bear market: the rule does not buy)." if st.get("regime_bull") is False else "."))
    lines.append("History on Binance's real prices (fees included): from 01/01/2023 to 22/11/2026, about +32% a year "
                 "(worst drop −34%) against +269% in total for BTC held (worst drop −53%); over 2018-2022, +41% a "
                 "year (worst drop −25%) against +24% in total for BTC. Past results, no guarantee: in a strong rise, "
                 "holding bitcoin has often done better; the bot's interest is to limit the drops.")
    return "\n".join(lines)


def _asset_card(f: AssetFacts) -> str:
    """The card of a crypto: price, position, today's reason, financial analysis, committee, news."""
    a, r, p, fa, view = f.asset, f.row, f.position, f.analysis, f.committee
    lines = [f"**{asset_label(a)}**"]
    if r.get("price") is not None:
        ch = f", {pc(r['change_pct'])} over 24 h" if r.get("change_pct") is not None else ""
        span = (f" (high {px(r['high'])}, low {px(r['low'])})"
                if r.get("high") is not None and r.get("low") is not None else "")
        lines.append(f"- Price: {px(r['price'])} USDT{ch}{span}.")
    else:
        lines.append("- Price unavailable for now (Binance unreachable or crypto outside the universe).")
    if r.get("volume_quote"):
        lines.append(f"- Volume traded over 24 h: {num(float(r['volume_quote']) / 1e6, 1)} million USDT.")
    if p:
        gain = f", {pc(p['pnl_pct'])}" if p.get("pnl_pct") is not None else ""
        dist = f" ({pc(p['stop_dist_pct'])} from the price)" if p.get("stop_dist_pct") is not None else ""
        lines.append(f"- Held by the bot: bought at {px(p.get('entry'))}{gain}, stop at {px(p.get('stop'))}{dist}.")
    elif r:
        lines.append("- The bot does not hold it at the moment.")
    if r.get("vetoed"):
        lines.append(f"- Blocked by the watch: {r.get('veto_reason') or 'official Binance announcement'}.")
    if r.get("why"):
        lines.append(f"- Today's reason (in French): {r['why']}")
    if fa.get("reco"):
        reco = {"BUY_SIGNAL": "the rule's buy signal", "WATCH": "to watch", "NO_TRADE": "no trade"}
        why = f" ({' ; '.join(fa['reasons'][:2])}, in French)" if fa.get("reasons") else ""
        past = (f"; in comparable past cases, up after 30 days {num(fa['p_up'] * 100, 0)}% of the time "
                f"({fa.get('cases')} cases)" if fa.get("p_up") is not None else "")
        lines.append(f"- Financial analysis (candle of {jour(f.analysis_day)}) — {a.upper()}: "
                     f"{reco.get(fa['reco'], fa['reco'])}{why}{past}. It helps to understand; it does not "
                     "decide.")
    if view.get("text"):
        lines.append(f"- Agent committee (advisory, in French): {view['text']}")
        lines += [f"  - {r}" for r in view.get("reasons", [])[1:3]]
    lines += [f"- News: {i['title']} ({i.get('source', '')})" for i in f.news]
    return "\n".join(lines)


def a_asset(ctx: Dict[str, Any]) -> str:
    """All the bot knows of the named cryptos, with no price forecast."""
    cards = [_asset_card(f) for f in asset_facts(ctx)]
    if not cards:
        return a_crypto_market(ctx)
    cards.append("I give neither personal investment advice nor price forecasts: the bot only buys a crypto if its "
                 f"close breaks its {rules(ctx)['breakout_n']}-day high, in a bull market.")
    return "\n\n".join(cards)


def a_universe(ctx: Dict[str, Any]) -> str:
    """How many cryptos the bot follows, and which."""
    st = ctx.get("status") or {}
    uni = [str(a).upper() for a in st.get("universe") or []]
    n = len(uni) or universe_size(ctx)
    sel = st.get("selection") or {}
    lines = [f"**The bot buys among {n} cryptos** quoted in USDT on Binance Spot" + (f": {', '.join(uni)}." if uni else ".")]
    lines.append("- " + ("Auto selection: all can be bought" if sel.get("mode") != "manual"
                         else f"Manual selection: {len(sel.get('active') or [])} can be bought")
                 + "; the bot only buys one on its signal, in a bull market.")
    if n > 21:
        lines.append("- The original 21, plus those added by TG_UNIVERSE (research.univers_crypto study, in Demo "
                     "only).")
    every = followed_cryptos(ctx)
    if every > n:
        lines.append(f"- In all, {every} Binance cryptos are followed with the same information (“All assets” page); your "
                     "sections can buy them with fictional money.")
    lines.append("To choose: Cryptos page ▸ selection.")
    return "\n".join(lines)


def a_sante(ctx: Dict[str, Any]) -> str:
    """Is the bot well? State, report, incidents, reliability."""
    st = ctx.get("status") or {}
    state = BOT_STATES.get(st.get("state"), st.get("state") or "unknown")
    lines = [f"**The bot's health**: it is {state} ({mode_said(st.get('mode'), 'en')})."]
    r = ctx.get("report") or {}
    if r.get("ready"):
        ok, n = report_render.judged(r.get("score"))
        lines.append(f"- Report of {jour(r.get('day'))}: {ok} compliant checks out of {n} verified.")
        lines += [f"- To do (in French): {reco}" for reco in (r.get("recommendations") or [])[:2]]
    view = ctx.get("controle") or {}
    if view.get("text"):
        lines.append(f"- Control plane (in French): {view['text']}.")
    incidents = view.get("incidents") or []
    lines += [f"- Incident {i.get('severity', '')}: {i.get('what', '')} ({i.get('detail', '')})."
              for i in incidents[:3]]
    if view and not incidents:
        lines.append("- No open incident.")
    if (ctx.get("sre") or {}).get("text"):
        lines.append(f"- Reliability (in French): {ctx['sre']['text']}.")
    lines.append("Every change to the code first passes its automatic checks (tests, Ruff, web pages in Chrome). Full "
                 "diagnosis: python trendguard_bot.py expert. If a figure seems wrong to you, tell me which one: the "
                 "« Why? » button shows where it comes from.")
    return "\n".join(lines)


def a_rachelle(ctx: Dict[str, Any]) -> str:
    """How Rachelle answers: she only talks to the bot; whom it asks for her
    (measured state), and how to add an AI."""
    r = ctx.get("rachelle") or {}
    lines = ["**How I answer**: at once, with my written rules and the bot's data. For the rest, I only talk to the bot: "
             "when a question deserves it, it asks all its agents at the same time, and the answer is written before your "
             "eyes, with each agent's itinerary:",
             "- what it already has: its figures, its analyses, its School's course on the topic, your library, the news, "
             "your attachments;",
             "- what it looks up: encyclopedia (Wikipedia), research papers (arXiv, OpenAlex), forums (Stack Exchange, "
             "Hacker News), social networks (Mastodon), web pages, Google News, videos (YouTube); it asks itself its own "
             "questions (what it is, how it works, the limits, what studies say…) and searches again for those left "
             "unanswered;"]
    if r.get("demo"):
        lines.append("- in the demo, the agents are simulated: no AI and no web reading.")
    else:
        loc, quick = r.get("local"), r.get("quick")
        if loc and quick:
            lines.append(f"- two AIs of this PC, only one in memory at a time: {quick['model']}, {quick['state']}, writes my "
                         f"answers and talks with you (« Local model » switch of the chat); {loc['model']}, {loc['state']}, "
                         "reads and studies your content. Only they read your documents and attachments;")
        else:
            lines.append(f"- local AI: {loc['label']} ({loc['model']}), {loc['state']}; only it reads your documents and "
                         "attachments; to talk with it: the « Local model » switch of the chat;" if loc else
                         "- local AI: none (TG_LLM_LOCAL_URL and TG_LLM_LOCAL_MODEL in .env, with Ollama);")
        cloud = r.get("cloud") or []
        lines.append("- online AIs: " + ", ".join(f"{c['label']} ({c['state']})" for c in cloud)
                     + "; they receive the question, the bot's facts and public sources, never your documents;"
                     if cloud else
                     "- online AIs: no key yet; to add one: python trendguard_bot.py watch set-key claude (masked "
                     "entry, benchmark run automatically);")
        if r.get("ai_enabled") is False:
            lines.append("- PANEL_ASSISTANT_IA=false: no AI is consulted.")
    lines.append("- then a checker (amounts, percentages and links absent from the sources, promises of gains, "
                 "personal advice), a corrector, the merger into a single answer and an auditor that rates its "
                 "reliability;")
    lines.append("- the answer goes at the same time to you, to the bot's course on this topic and to the local model: "
                 "every question you ask teaches them something.")
    lines.append("If an answer seems wrong to you, tell me which one: « Why? » shows where it comes from, and you can "
                 "teach me the right answer in the Workshop (lesson).")
    return "\n".join(lines)


def a_capacites(ctx: Dict[str, Any]) -> str:
    """What Rachelle can read (documents, images, audio, video)."""
    r = ctx.get("rachelle") or {}
    tools = r.get("tools") or {}
    if r.get("attach") is False:
        return ("I read your files on this PC (documents, images, audio, video), but not in the demo: open the real "
                "panel, then the chat's paperclip 📎 or the Workshop.")
    return "\n".join([
        "**Yes, I read your files, on this PC**: attach them with the chat's paperclip 📎 (or in the Workshop), then "
        "ask your question:",
        "- documents: PDF, Word, Excel, PowerPoint, texts, web pages"
        + ("" if tools.get("pdf", True) else " (PDF: install pypdf)") + ";",
        "- images: text read by OCR" + (" and description by the local vision model" if tools.get("vision") else "")
        + ";",
        "- audio and video: speech transcribed by Whisper"
        + ("" if tools.get("whisper", True) and tools.get("ffmpeg", True) else " (install faster-whisper and FFmpeg)")
        + "; the pictures of a trading video are looked at by the study agents (Workshop, « Study » button), not in "
          "this chat;",
        "- everything is read on this PC: your files' content only goes to the local model, never to an online AI."])


def a_conversion(ctx: Dict[str, Any]) -> str:
    """Euro, dollar, USDT and CFA franc, at the current rate."""
    d = (ctx.get("status") or {}).get("devise") or {}
    eurusd = d.get("eurusdt")
    lines = ["**Conversions** (current rates, for information):",
             "- 1 euro = 655.957 CFA francs (fixed parity of the BCEAO and the BEAC)."]
    if eurusd:
        lines.append(f"- 1 dollar ≈ {XOF_PER_EUR / eurusd:,.1f} CFA francs (1 euro ≈ {eurusd:.4f} dollar, Binance "
                     f"rate of {jour(d.get('at'))}).")
    if d.get("rate") and d.get("code") not in (None, "USDT", "USD", "FCFA", "XOF"):
        lines.append(f"- 1 USDT ≈ {float(d['rate']):,.2f} {d.get('label') or d['code']}.")
    v, unit = amount_asked(ctx.get("message", ""), "en")
    if v and eurusd:
        if unit == "USD":
            lines.append(f"- {v:,.2f} dollars ≈ {v * XOF_PER_EUR / eurusd:,.0f} CFA francs ≈ {v / eurusd:,.2f} euros.")
        elif unit == "EUR":
            lines.append(f"- {v:,.2f} euros = {v * XOF_PER_EUR:,.0f} CFA francs ≈ {v * eurusd:,.2f} dollars.")
        else:
            lines.append(f"- {v:,.0f} CFA francs ≈ {v / XOF_PER_EUR:,.2f} euros ≈ {v / XOF_PER_EUR * eurusd:,.2f} "
                         "dollars.")
    if not eurusd:
        lines.append("- The dollar rate is not known to the bot yet (read from Binance at each cycle).")
    lines.append("The real rate of a transaction depends on your bank or payment service (exchange fees on top).")
    return "\n".join(lines)


HELD_BACK = {"stopped": "The bot is stopped: it buys nothing until it is started again.",
             "bear": "The market is bearish (bitcoin below its {sma}-day average): the rule buys nothing while it "
                     "lasts.",
             "full": "Its {most} slots are taken: it needs a sale before any new purchase."}
REASONS = {"NO_BREAKOUT": "no breakout", "LOW_LIQUIDITY": "volume too low", "REGIME_BLOCK": "BTC below its average",
           "NO_MOMENTUM": "negative momentum", "SHORT_HISTORY": "history too short",
           "NO_VOLATILITY": "volatility not measured", "DATA_INVALID": "unusable data"}
DECISIONS = {"TRADE_CANDIDATE": "all the buying conditions are met", "NO_TRADE": "no trade, a buying condition is missing",
             "HOLD": "held, kept as long as the close stays above the stop", "EXIT": "sold, close below the stop"}


def a_regle(ctx: Dict[str, Any]) -> str:
    """The rule of the bot: what holds it back now, the candidates of the
    day, and why it does not buy."""
    sg = ctx.get("strategie") or {}
    assets, why, r = sg.get("assets") or {}, held_back(ctx), rules(ctx)
    lines = [HELD_BACK[why].format(sma=r["regime_sma"],
                                   most=int((ctx.get("status") or {}).get("max_positions") or 8))] if why else []
    lines.append(f"**The rule of the bot**: it buys a crypto when its daily close breaks its {r['breakout_n']}-day "
                 f"high, with a positive 90-day momentum, enough history and volume, and only if bitcoin is above its "
                 f"{r['regime_sma']}-day average.")
    if assets:
        words = set(norm(ctx.get("message", "")).split())
        named = [a for a in assets if a in words]
        ready = ", ".join(a.upper() for a in sg.get("candidates") or [])
        lines.append(f"At the {jour(sg.get('day'))} close: "
                     + (f"candidates: {ready}." if ready else "no crypto meets all the buying conditions."))
        lines += [f"- {a.upper()}: {DECISIONS.get(assets[a]['d'], assets[a]['d'])}." for a in named]
        top = sorted((sg.get("reasons") or {}).items(), key=lambda kv: -kv[1])[:2]
        if top and not named:
            lines.append("Most frequent reasons not to buy: "
                         + ", ".join(f"{REASONS.get(k, k)} ({v})" for k, v in top) + ".")
    return "\n".join(lines)


def a_meteo(ctx: Dict[str, Any]) -> str:
    return "I don't check the weather: it is not my field. " + SCOPE


def a_comptes(ctx: Dict[str, Any]) -> str:
    return accounts_text(ctx, "en")


def a_auto(ctx: Dict[str, Any]) -> str:
    return auto_text(ctx, "en")


def a_manuel(ctx: Dict[str, Any]) -> str:
    return trading_text(ctx, "en")


EN: Dict[str, Callable[[Dict[str, Any]], str]] = {
    "hello": a_hello, "who": a_who, "thanks": a_thanks, "bye": a_bye, "objectives": a_objectives,
    "anticipation": a_anticipation, "status": a_status, "crypto_market": a_crypto_market, "finance": a_finance,
    "news": a_news, "serveur": a_serveur, "phone": a_phone, "phone_setup": a_phone_setup, "interface": a_interface,
    "account": a_account, "keys": a_keys, "security": a_security, "alerts": a_alerts, "autonomy": a_autonomy,
    "report": a_report, "sauvegardes": a_sauvegardes, "advice": a_advice, "sell": a_sell, "selection": a_selection,
    "sections": a_sections, "comptes": a_comptes, "manuel": a_manuel, "auto": a_auto, "valeurs": a_valeurs, "pourquoi": a_pourquoi, "watch": a_watch,
    "risk": a_risk, "bourses": a_bourses, "courtiers": a_courtiers, "paiements": a_paiements, "analyste": a_analyste,
    "positions": a_positions, "trades": a_trades, "performance": a_performance, "asset": a_asset,
    "universe": a_universe, "sante": a_sante, "rachelle": a_rachelle, "capacites": a_capacites,
    "conversion": a_conversion, "meteo": a_meteo, "regle": a_regle,
    **{k: gloss(k) for k in GLOSSARY},
}
# English keywords of each topic (normalised: lower case, no accents nor
# punctuation) ; the French ones still count, a person may mix both.
KEYS: Dict[str, Tuple[str, ...]] = {
    "hello": ("hi", "hello", "hey", "good morning", "good afternoon", "good evening", "help"),
    "who": ("who are you", "your name", "what can you do", "introduce yourself", "what are you"),
    "thanks": ("thanks", "thank you", "great", "perfect", "awesome", "excellent"),
    "bye": ("goodbye", "bye", "see you", "good night", "have a nice day"),
    "objectives": ("goal", "goals", "objective", "strategy", "what does the bot do", "how does the bot work",
                   "how does it work", "purpose", "returns", "expected performance"),
    "anticipation": ("tonight", "tomorrow", "next close", "what will the bot do", "will the bot", "will sell",
                     "will buy", "next sale", "next purchase", "probability", "probable", "next decision",
                     "worst case"),
    "regle": ("bot waiting", "waiting for", "waiting to buy", "isn t the bot buying", "isn t buying", "not buying",
              "doesn t the bot buy", "didn t the bot buy", "won t the bot buy", "doesn t buy", "not buy",
              "hasn t the bot bought", "hasn t bought", "not bought", "bot doing nothing", "isn t the bot trading",
              "doesn t the bot trade", "doesn t trade", "not trading", "no purchase", "no purchases",
              "buying conditions", "conditions to buy", "entry conditions", "rule of the bot", "bot s rule"),
    "status": ("status", "state", "bot state", "state of the bot", "balance", "capital", "how much", "profit",
               "loss", "result", "running", "is the bot running", "portfolio value", "how is the bot"),
    "auto": ("auto trading", "automatic trading", "automated trading", "team of agents", "trading team", "the team", "trading agents",
             "last meeting", "minutes of the meeting", "auto trading button", "which technique", "which techniques", "best technique", "best techniques",
             "buying techniques", "selling techniques", "trading techniques", "best strategy", "best strategies", "trading strategies"),
    "manuel": ("manual trading", "~manual", "manually", "trade manually", "buy manually", "sell manually", "myself", "by myself",
               "trade myself", "trade by myself", "buy myself", "sell myself", "my own orders", "place my own orders", "my orders", "my order",
               "place an order", "place orders", "cancel an order", "cancel my order", "pending order", "pending orders", "waiting orders",
               "trading platform", "heat map", "heatmap", "market filter", "market screener", "screener", "draw on the chart",
               "draw a line", "trend line", "my review", "review of my trades", "practise trading", "practice trading",
               "practise on the past", "practice on the past", "manual trading button"),
    "comptes": ("my accounts", "accounts", "demo account", "live account", "real account", "binance account", "binance balance",
                "real money", "bot capital", "the bot capital", "bot s capital", "capital of the bot", "entrust", "entrusted to the bot", "demo button",
                "live button", "demo mode", "live mode", "real mode", "in real mode", "paper mode", "in paper mode", "go live",
                "going live", "switch to live", "back to demo", "switch accounts", "restart the trial", "restart the demo",
                "new trial"),
    "positions": ("positions", "open positions", "my positions", "what does the bot hold", "holdings",
                  "what is held", "stops"),
    "trades": ("trades", "closed trades", "trade history", "last trades", "why did the bot sell", "why sold",
               "sales history", "sold", "win rate", "winrate", "success rate", "the bot bought", "did the bot buy"),
    "performance": ("performance", "how much has the bot made", "how much did the bot make", "compared to bitcoin",
                    "versus bitcoin", "vs bitcoin", "beat bitcoin",
                    "compare to bitcoin", "compare with bitcoin", "compared with bitcoin", "against bitcoin",
                    "better than bitcoin", "worse than bitcoin", "since the start", "return so far"),
    "valeurs": ("all assets", "all the assets", "which assets", "all values", "all the values", "which values", "buy signal", "buy signals", "signals", "signals of the day",
                "currencies", "which currencies", "which stocks", "the stocks", "bonds", "which bonds", "indices", "indexes",
                "gainers", "losers", "top gainers", "top losers", "biggest movers"),
    "universe": ("which cryptos", "how many cryptos", "cryptos followed", "list of cryptos", "universe",
                 "coins followed"),
    "sante": ("health", "is the bot ok", "is everything ok", "bug", "bugs", "errors", "incidents", "malfunction"),
    "rachelle": ("how do you answer", "which ai", "local ai", "local model", "ollama", "llm", "online ai",
                 "cloud ai", "are you connected", "your sources", "wrong answers"),
    "capacites": ("can you read", "read a file", "read an image", "read a pdf", "image", "images", "video",
                  "videos", "audio", "attachment", "attach a file", "upload a file"),
    "conversion": ("convert", "conversion", "exchange rate", "cfa", "cfa franc", "cfa francs", "fcfa", "xof",
                   "in euros", "in dollars"),
    "meteo": ("weather", "temperature", "rain", "sunny"),
    "crypto_market": ("crypto market", "~crypto", "~cryptos", "~bitcoin", "~btc", "~ethereum", "how is the market",
                      "~market", "market trend", "altcoins"),
    "finance": ("stock market", "stocks", "shares", "interest rates", "fed", "inflation", "wall street"),
    "bourses": ("stock exchange", "stock exchanges", "world exchanges", "regulator", "invest from",
                "invest in stocks", "buy shares", "nyse", "london", "johannesburg", "lagos", "nairobi", "tokyo"),
    "courtiers": ("broker", "brokers", "~demo account", "metatrader", "mt5", "alpaca", "paper account", "testnet",
                  "testnets"),
    "news": ("news", "headlines", "latest news"),
    "serveur": ("server", "servers", "cloud", "cloud server", "remote server", "on a server", "vps", "host", "hosting", "hosted",
                "host the bot", "docker", "container", "ssh tunnel", "ssh", "move the bot", "run day and night",
                "without my pc", "pc off", "domain name", "public address"),
    "phone": ("phone", "smartphone", "mobile phone", "remote", "remotely", "wifi", "wi fi", "connect", "vpn",
              "android", "iphone", "4g"),
    "phone_setup": ("set up my phone", "set up the phone", "install", "home screen", "app", "apk", "pwa"),
    "interface": ("how to use", "use the panel", "~panel", "button", "tab", "menu", "dashboard", "user guide",
                  "how does the panel work"),
    "account": ("account", "sign up", "register", "password", "login", "log in", "log out", "logout", "access",
                "create my access"),
    "keys": ("api key", "api keys", "binance key", "2fa", "two factor", "withdrawal permission"),
    "security": ("security", "secure", "safe", "am i safe", "protect", "protection", "hack", "hacker", "hacked",
                 "scam", "scams", "phishing"),
    "alerts": ("alert", "alerts", "notify me", "warn me", "alert me", "whatsapp", "email", "e mail", "notification", "notifications", "telegram",
               "sms"),
    "autonomy": ("autonomous", "autonomy", "restart", "reboot", "computer", "start with the computer", "crash",
                 "supervisor"),
    "sauvegardes": ("backup", "backups", "backed up", "back up", "restore", "restore the backup",
                    "restore the database", "damaged database", "database is damaged", "corrupted database",
                    "database is corrupted", "state unreadable"),
    "report": ("report", "daily report", "security report", "last night s report",
               "report from last night", "tonight s report", "nightly report", "summarize the report"),
    "advice": ("should i", "advice", "advise", "recommend", "prediction", "forecast", "will it go up", "will it go down", "best crypto",
               "what to buy", "invest", "best investment", "best investments"),
    "sell": ("sell", "selling", "sold", "sale", "sales", "take profit", "profits", "gains", "when does it sell"),
    "selection": ("selection", "select", "choose cryptos", "most profitable", "tick", "untick"),
    "sections": ("my sections", "all sections", "asset class", "asset classes", "minimum capital", "minimum amount",
                 "minimum investment", "minimum deposit", "starting capital", "how many markets"),
    "watch": ("watch", "~ai", "announcements", "delisting", "delisted", "blocked"),
    "stop": ("stop", "stop loss", "trailing stop", "catastrophe stop"),
    "breakout": ("breakout", "new high"),
    "regime": ("regime", "bull market", "bear market", "bullish", "bearish"),
    "risk": ("risk", "risks", "position size", "1 percent", "how much does it bet", "how much can i lose", "maximum loss",
             "most i can lose"),
    "r": ("r multiple", "what does r mean", "in r"),
    "drawdown": ("drawdown", "emergency stop", "kill switch"),
    "paper": ("paper", "paper trading", "fake money"),
    "spread": ("spread", "order book"),
    "fees": ("fees", "fee", "commission"),
    "trend": ("trend following", "trend"),
    "fng": ("fear", "greed", "fear and greed"),
    "dominance": ("dominance",),
    "rsi": ("rsi", "relative strength", "overbought", "oversold"),
    "macd": ("macd",),
    "sma": ("moving average", "moving averages", "sma", "ema", "exponential moving average"),
    "bollinger": ("bollinger", "bollinger bands"),
    "atr": ("atr", "average true range", "volatility"),
    "volume": ("volume", "trading volume"),
    "support": ("support", "resistance", "support and resistance"),
    "chandelier": ("candle", "candles", "candlestick", "candlesticks"),
    "capitalisation": ("market cap", "capitalization", "capitalisation", "market capitalization"),
    "stablecoin": ("stablecoin", "stablecoins", "usdc", "tether"),
    "halving": ("halving",),
    "dca": ("dca", "dollar cost averaging", "regular purchases"),
    "levier": ("leverage", "leveraged", "margin trading"),
    "short": ("short selling", "shorting", "go short"),
    "liquidite": ("liquidity",),
    "slippage": ("slippage",),
    "ordre": ("market order", "limit order", "stop order", "order types", "types of orders"),
    "sharpe": ("sharpe", "sharpe ratio", "calmar"),
    "backtest": ("backtest", "backtests", "backtesting", "historical results"),
    "analyste": ("analyst", "commodities", "commodity", "raw materials"),
    "paiements": ("payment", "payments", "pay", "how to pay", "how do i pay", "payment methods", "mobile money",
                  "bank card", "prepaid card", "debit card", "credit card", "bank", "banking", "bank transfer",
                  "deposit", "withdraw money", "top up", "orange money", "mtn momo", "m pesa", "wave", "paypal",
                  "visa", "mastercard", "money transfer", "western union"),
}


def why(src: str, cycle_label: str, sources: List[str]) -> List[str]:
    """« Why? » of an answer, in English (panel/interface.py)."""
    out = ["answered by " + ("the local model of this PC, from Rachelle's written answer; each sentence checked before "
                             "it is shown, it can still be wrong; nothing leaves this PC" if src == "modele"
                             else "an AI, checked (invented amounts refused)" if src not in ("local", "")
                             else "Rachelle on this PC, without AI (written rules)")]
    out.append(f"bot state: {cycle_label}")
    out += [f"source: {s}" for s in sources]
    out.append("she does not act: no answer places an order or changes a setting")
    return out


# Keywords in other major languages (Spanish, Portuguese, German, Italian,
# Russian, Chinese, Arabic, Japanese, Korean, Hindi, Turkish), so that a
# question asked without device translation still finds its topic. Latin
# script: normalised (lower case, no accents); other scripts: searched as is.
WORLD_KEYS: Dict[str, Tuple[str, ...]] = {
    "hello": ("hola", "buenos dias", "buenas tardes", "ola", "bom dia", "boa tarde", "hallo", "guten tag",
              "guten morgen", "ciao", "buongiorno", "merhaba", "привет", "здравствуйте", "добрый день", "你好",
              "您好", "مرحبا", "السلام عليكم", "こんにちは", "안녕하세요", "नमस्ते"),
    "who": ("quien eres", "como te llamas", "quem e voce", "como se chama", "wer bist du", "wie heisst du",
            "chi sei", "кто ты", "как тебя зовут", "你是谁", "你叫什么", "من أنت", "ما اسمك"),
    "thanks": ("gracias", "obrigado", "obrigada", "danke", "grazie", "tesekkurler", "tesekkur ederim", "спасибо",
               "谢谢", "شكرا", "ありがとう", "감사합니다", "धन्यवाद"),
    "bye": ("adios", "hasta luego", "tchau", "ate logo", "tschuss", "auf wiedersehen", "arrivederci",
            "до свидания", "пока", "再见", "مع السلامة", "وداعا"),
    "status": ("estado del bot", "saldo", "ganancias", "estado do bot", "kontostand", "guthaben", "stato del bot",
               "статус", "баланс", "капитал", "状态", "余额", "资金", "حالة", "رصيد", "رأس المال"),
    "objectives": ("objetivo", "estrategia", "como funciona", "ziel", "strategie", "wie funktioniert",
                   "obiettivo", "strategia", "come funziona", "цель", "стратегия", "как работает", "目标", "策略",
                   "如何运作", "怎么运作", "هدف", "استراتيجية", "كيف يعمل"),
    "paiements": ("pago", "pagos", "pagar", "tarjeta", "banco", "transferencia", "pagamento", "pagamentos",
                  "cartao", "zahlung", "zahlungen", "bezahlen", "karte", "uberweisung", "ueberweisung",
                  "pagare", "carta", "banca", "bonifico", "odeme", "banka", "оплата", "платеж", "платить",
                  "карта", "банк", "перевод", "支付", "付款", "银行卡", "银行", "转账", "دفع", "الدفع", "بطاقة",
                  "بنك", "تحويل", "支払い", "銀行", "결제", "은행", "भुगतान"),
    "security": ("seguridad", "seguranca", "sicherheit", "sicurezza", "guvenlik", "безопасность", "安全", "أمان",
                 "الأمان", "حماية"),
    "crypto_market": ("mercado cripto", "criptomonedas", "criptomoedas", "kryptowahrung", "kryptomarkt",
                      "criptovalute", "крипто", "биткоин", "加密货币", "比特币", "العملات المشفرة", "بيتكوين"),
    "interface": ("como usar", "panel de control", "painel", "bedienung", "wie benutze", "come usare", "pannello",
                  "как пользоваться", "панель", "怎么用", "如何使用", "面板", "كيف أستخدم", "لوحة"),
    "phone": ("telefono", "movil", "celular", "telefone", "handy", "telefon", "cellulare", "телефон", "手机",
              "هاتف", "الهاتف"),
    "advice": ("debo comprar", "consejo", "prediccion", "devo comprar", "conselho", "previsao", "soll ich",
               "prognose", "devo comprare", "consiglio", "previsione", "стоит ли", "совет", "прогноз", "建议",
               "应该买", "预测", "نصيحة", "هل يجب", "توقع"),
    "sell": ("vender", "venta", "venda", "verkaufen", "verkauf", "vendere", "vendita", "продать", "продажа",
             "卖出", "出售", "بيع"),
    "risk": ("riesgo", "risco", "risiko", "rischio", "риск", "风险", "مخاطر", "المخاطرة"),
    "news": ("noticias", "nachrichten", "notizie", "haberler", "новости", "新闻", "أخبار"),
    "bourses": ("bolsa", "bolsas", "bolsa de valores", "borse", "boerse", "aktien", "borsa", "биржа", "交易所",
                "股市", "بورصة", "البورصة"),
}
