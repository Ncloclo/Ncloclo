"""Ce que les deux langues de Rachelle partagent (rachelle_fr.py,
rachelle_en.py) : son nom, les mots d'une question ramenés à leur forme
simple, les cryptos citées, les durées, le pays de l'appareil.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

from trendguard import acces, profil, sections_texte, valeurs, valeurs_noms
from trendguard import market_watch as mw
from trendguard.devise import XOF_PER_EUR
from trendguard.texte import fr

NAME = "Rachelle"

RULES_DEFAULT = {"breakout_n": 30, "regime_sma": 150, "trail_atr": 5.0, "bear_trail_atr": 2.0}


def rule_settings(ctx: Dict[str, Any]) -> Dict[str, Any]:
    """Les réglages de la règle en vigueur (l'évolution encadrée peut les
    avoir changés), ou ceux d'origine tant que l'état du bot manque."""
    return dict(RULES_DEFAULT, **((ctx.get("status") or {}).get("rules") or {}))


def held_back(ctx: Dict[str, Any]) -> str:
    """Ce qui retient le bot d'acheter avant même de regarder une crypto :
    « stopped » (à l'arrêt), « bear » (marché baissier), « full » (toutes ses
    places prises) ; "" quand rien de général ne le retient."""
    st = ctx.get("status") or {}
    if st.get("state") in ("stopped", "stopping"):
        return "stopped"
    if st.get("regime_bull") is False:
        return "bear"
    return "full" if int(st.get("positions") or 0) >= int(st.get("max_positions") or 8) else ""


def hm(hours: Any) -> str:
    """Une durée en heures et minutes, la même dans les deux langues."""
    try:
        m = max(0, int(round(float(hours) * 60)))
    except (TypeError, ValueError):
        return "–"
    return f"{m // 60} h {m % 60:02d}" if m >= 60 else f"{m} min"


def nombre(v: Any, d: int = 2) -> str:
    """Un nombre à la française, ou « – » s'il manque (réponses en français)."""
    try:
        return fr(float(v), f",.{d}f")
    except (TypeError, ValueError):
        return "–"


def universe_size(ctx: Dict[str, Any]) -> int:
    """Nombre de cryptos suivies par le bot : 21 par défaut, plus si
    TG_UNIVERSE en ajoute (jamais un « 21 » écrit en dur dans une réponse)."""
    st = ctx.get("status") or {}
    return int((st.get("selection") or {}).get("universe") or len(st.get("universe") or ()) or 21)


# Famille d'actualités que nomme la question (« actualités crypto », "crypto
# news") : ses titres d'abord ; aucun mot reconnu, tous les titres.
NEWS_KINDS = (("crypto", ("crypto", "cryptos", "cryptomonnaie", "cryptomonnaies", "bitcoin", "btc", "ethereum",
                          "altcoin", "altcoins", "cryptocurrency", "cryptocurrencies")),
              ("finance", ("bourse", "bourses", "finance", "financiere", "financieres", "economie",
                           "economique", "actions", "wall street", "stock", "stocks", "economy")))


def news_kind(message: str) -> Optional[str]:
    """La famille d'actualités que nomme la question (crypto, finance), ou None."""
    t = unicodedata.normalize("NFKD", message or "")
    t = " " + re.sub(r"[^a-z0-9]+", " ", "".join(c for c in t if not unicodedata.combining(c)).lower()) + " "
    return next((kind for kind, words in NEWS_KINDS if any(f" {w} " in t for w in words)), None)


def country_of(ctx: Dict[str, Any], device_country: str) -> str:
    """Le pays dont parler : celui de l'appareil s'il est connu, sinon celui
    du profil du bot."""
    iso = str(device_country or "").strip().upper()
    if iso in profil.names():
        return iso
    return str(((ctx.get("bourses") or {}).get("profile") or {}).get("country") or profil.DEFAULT_COUNTRY)


def norm(text: str) -> str:
    """Minuscules, sans accents, ponctuation → espaces."""
    t = unicodedata.normalize("NFKD", text or "")
    t = "".join(c for c in t if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9.$@]+", " ", t).strip()


def plain(text: str) -> str:
    """Comme `norm`, sans les points de fin de phrase (« un stop. » → « un
    stop ») ; un nombre décimal garde le sien (« 0.5 »)."""
    return re.sub(r"\s+", " ", re.sub(r"(?<!\d)\.|\.(?!\d)", " ", norm(text))).strip()


# Un symbole qui est aussi un mot courant (« sol », « near », « one », « etc »…)
# ne compte qu'écrit en majuscules.
UNSAFE_SYMBOLS = frozenset("etc one atm prom near pump trump link dot uni sol hype dash neo algo lista sahara "
                           "ena mubarak".split())


def _names(asset: str) -> Tuple[str, ...]:
    return tuple(mw.ASSET_NAMES.get(asset, ())) + valeurs_noms.CRYPTOS.get(asset, ())


def asset_label(asset: str) -> str:
    """« Solana (SOL) », ou le symbole seul pour une crypto sans nom connu."""
    names = [n for n in _names(asset) if n != asset]
    return f"{names[0].title()} ({asset.upper()})" if names else asset.upper()


def _own_cryptos(ctx: Optional[Dict[str, Any]]) -> List[str]:
    """Les cryptos du bot (celles qu'il connaît d'avance quand son état ne se lit pas)."""
    st = (ctx or {}).get("status") or {}
    return [str(a).lower() for a in st.get("universe") or []] or list(dict.fromkeys([*mw.ASSET_NAMES, *valeurs_noms.CRYPTOS]))


def values_named(message: str, ctx: Optional[Dict[str, Any]] = None) -> List[Dict[str, Any]]:
    """Les valeurs citées dans la question, cryptos du bot à part (`assets_named` :
    elles ont leur fiche détaillée) : Toyota, l'or, la couronne suédoise, SHIB…"""
    rows = ((ctx or {}).get("valeurs") or {}).get("rows") or valeurs.unread()
    own = {a + acces.QUOTE for a in _own_cryptos(ctx)}
    return [dict(r) for r in valeurs_noms.find(message, rows) if r["key"] not in own]


def assets_named(message: str, ctx: Optional[Dict[str, Any]] = None) -> List[str]:
    """Les cryptos du bot citées dans la question : par leur nom
    (« solana »), par leur symbole s'il n'est pas un mot courant (« btc »),
    ou en majuscules (« SOL »), sauf dans un message tout en majuscules.
    Rendues dans l'ordre de l'univers."""
    universe = _own_cryptos(ctx)
    text = f" {plain(message)} "
    raw = unicodedata.normalize("NFKC", message or "")
    letters = [c for c in raw if c.isalpha()]
    shouting = len(letters) >= 12 and sum(c.isupper() for c in letters) / len(letters) > 0.6
    found: List[str] = []
    names = ((n, a) for a in universe for n in _names(a) if not (n == a and a in UNSAFE_SYMBOLS))
    for name, a in sorted(names, key=lambda x: -len(x[0])):     # « neo », « dash » : en majuscules seulement
        plural = "s?" if name.endswith(("coin", "ether")) else ""       # « des bitcoins » ; jamais « suis » pour SUI
        key = re.compile(rf" {re.escape(plain(name))}{plural} ")
        if key.search(text):
            text = key.sub(" ", text)           # « bitcoin cash » ne compte pas aussi pour « bitcoin »
            if a not in found:
                found.append(a)
    for a in universe:
        if a in found:
            continue
        if a not in UNSAFE_SYMBOLS and len(a) >= 3 and f" {a} " in text:
            found.append(a)
        elif not shouting and re.search(rf"(?<![A-Za-z0-9]){re.escape(a.upper())}(?![A-Za-z0-9])", raw):
            found.append(a)
    order = {a: i for i, a in enumerate(universe)}
    return sorted(found, key=lambda a: order.get(a, len(order)))


class AssetFacts(NamedTuple):
    """Ce que le bot sait d'une crypto, avant de le dire en français ou en anglais."""
    asset: str
    row: Dict[str, Any]                       # cours, volume, veto et raison du jour
    position: Optional[Dict[str, Any]]
    analysis: Dict[str, Any]                  # analyse financière, et la bougie lue
    analysis_day: Any
    committee: Dict[str, Any]
    news: List[Dict[str, Any]]                # les deux dernières


def asset_facts(ctx: Dict[str, Any]) -> List[AssetFacts]:
    """Les trois premières cryptos citées dans le message, avec ce que le bot
    en sait ; vide si aucune n'est citée."""
    rows = {r.get("asset"): r for r in ctx.get("assets") or []}
    held = {p.get("asset"): p for p in (ctx.get("positions") or {}).get("positions") or []}
    views, finance = (ctx.get("comite") or {}).get("views") or {}, ctx.get("finance") or {}
    news = (ctx.get("news") or {}).get("items") or []
    return [AssetFacts(a, rows.get(a) or {}, held.get(a), (finance.get("assets") or {}).get(a) or {}, finance.get("day"),
                       views.get(a) or {}, [i for i in news if a in (i.get("assets") or [])][:2])
            for a in assets_named(ctx.get("message", ""), ctx)[:3]]


AMOUNT_ASKED = re.compile(r"(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d[\d \u00a0\u202f]*(?:[.,]\d+)?)\s*"
                          r"(\$|€|usdt|usd|dollars?|euros?|fcfa|francs? cfa|cfa|xof)", re.I)


def amount_asked(message: str, lang: str = "fr") -> Tuple[float, str]:
    """Le montant d'une question et sa monnaie : « 50 000 FCFA » → (50 000,
    « XOF ») ; (0, « ») sans montant. Hors du français, « 1,000 » vaut mille."""
    m = AMOUNT_ASKED.search(message or "")
    if not m:
        return 0.0, ""
    raw, unit = re.sub(r"[ \u00a0\u202f]", "", m.group(1)), m.group(2).lower()
    raw = raw.replace(",", "") if lang != "fr" and not re.fullmatch(r"\d+,\d{1,2}", raw) else raw.replace(",", ".")
    try:
        value = float(raw)
    except ValueError:                        # « 1,000.50 » écrit à l'anglaise dans une question en français
        value = float(raw.replace(".", "", raw.count(".") - 1))
    return value, "USD" if unit in ("$", "usdt", "usd", "dollar", "dollars") else "EUR" if unit[0] in "€e" else "XOF"


def voice_of(ctx: Dict[str, Any], lang: str) -> sections_texte.Voice:
    """La langue des réponses chiffrées, et la monnaie de votre profil à côté de l'USDT."""
    d = (ctx.get("status") or {}).get("devise") or {}
    if not d.get("rate") or d.get("code") in (None, "USDT", "USD"):
        return sections_texte.Voice(lang)
    return sections_texte.Voice(lang, float(d["rate"]), str(d.get("label") or d["code"]), int(d.get("decimals", 2)))


def about_values(ctx: Dict[str, Any], lang: str) -> str:
    """Rachelle : toutes les valeurs au même titre, dans la langue demandée ; la
    fiche de celles que nomme la question, une section, les signaux du jour ou
    les six sections résumées (trendguard/valeurs.py)."""
    return valeurs.answer(ctx.get("valeurs") or {}, str(ctx.get("message") or ""), voice_of(ctx, lang))


def every_value(ctx: Dict[str, Any]) -> int:
    """Combien de valeurs le bot suit au même titre, dans les six sections (0 : pas encore lues)."""
    return len((ctx.get("valeurs") or {}).get("rows") or ())


def wallet_line(ctx: Dict[str, Any], lang: str) -> str:
    """Le portefeuille fictif de vos sections, en une phrase ("" si aucune n'est ouverte)."""
    trial = (ctx.get("sections") or {}).get("trial")
    return "- " + sections_texte.trial_text(trial, voice_of(ctx, lang)) if trial else ""


def followed_cryptos(ctx: Dict[str, Any]) -> int:
    """Combien de cryptos de Binance le bot suit au même titre (0 : pas encore lues)."""
    seen = (ctx.get("valeurs") or {}).get("sections") or []
    return next((int(s["followed"]) for s in seen if s["id"] == acces.CRYPTO), 0)


def about_sections(ctx: Dict[str, Any], lang: str, names: Optional[Dict[str, str]] = None) -> str:
    """Rachelle : vos sections, dans la langue demandée. La somme minimale pour
    des nombres ou des marchés, ce que permet un montant (« 50 000 FCFA »,
    converti au cours du bot), sinon l'essentiel (trendguard/sections_texte.py).
    `names` : le nom de certains marchés dans cette langue, par code."""
    message, seen = str(ctx.get("message") or ""), ctx.get("sections") or {}
    d = (ctx.get("status") or {}).get("devise") or {}
    value, unit = amount_asked(message, lang)
    said = AMOUNT_ASKED.search(message)
    if unit != "USD":
        eurusd = float(d.get("eurusdt") or 0.0)
        value = value / (1.0 if unit == "EUR" else XOF_PER_EUR) * eurusd
    rows = [dict(r, name=(names or {}).get(r["code"], r["name"])) for r in seen.get("rows") or []]
    return sections_texte.answer(dict(seen, rows=rows), message, voice_of(ctx, lang), assets_named(message, ctx), value,
                                 said[0] if said and unit != "USD" else "")
