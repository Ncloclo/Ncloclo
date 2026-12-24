"""Ce que Rachelle dit des actualités, en français et en anglais : celles de la
valeur que nomme la question (« actualités de Toyota »), celles d'une section
(« news about currencies »), ou les dernières. Les articles viennent de
panel/news.py, reliés aux valeurs par presse.py ; information de tiers, jamais
vérifiée : le bot n'agit pas dessus.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence

from trendguard import catalogue, sections_texte, valeurs, valeurs_noms
from trendguard.texte import a_plat

from . import presse
from .rachelle_commun import about_values

# Ce que les noms des sections ne disent pas (sections_texte.WORDS).
_WORDS = (("crypto", ("bitcoin", "btc", "ethereum", "altcoin", "altcoins", "cryptomonnaie", "cryptomonnaies",
                      "cryptocurrency", "cryptocurrencies")),
          ("finance", ("bourse", "bourses", "finance", "financiere", "financieres", "financial", "economie", "economique",
                       "economy", "wall street", "stock market")),
          ("commodities", ("petrole", "metaux", "oil", "metals")), ("bonds", ("taux", "interest rates", "yields")))
SAID: Dict[str, Dict[str, Any]] = {
    "fr": {"titles": {"crypto": "Dernières actualités crypto", "forex": "Dernières actualités des devises",
                      "commodities": "Dernières actualités des matières premières", "stocks": "Dernières actualités des actions",
                      "indices": "Dernières actualités des indices boursiers", "bonds": "Dernières actualités des obligations",
                      "finance": "Dernières actualités financières", "": "Dernières actualités"},
           "head": "**{title}** :", "of": "Actualités : {names}", "and": " et ",
           "none": "Aucun article des 48 dernières heures ne nomme {names}.", "loading": "Les actualités se chargent : réessayez dans une minute.",
           "hot": "⚠️ À surveiller, cela concerne une valeur détenue : {title} ({source}). Information de tiers, non vérifiée : "
                  "le bot ne vend pas sur une rumeur, son stop le protège.", "also": "Dans l'actualité :"},
    "en": {"titles": {"crypto": "Latest crypto news", "forex": "Latest currency news", "commodities": "Latest commodity news",
                      "stocks": "Latest stock news", "indices": "Latest stock index news", "bonds": "Latest bond news",
                      "finance": "Latest financial news", "": "Latest news"},
           "head": "**{title}** (third-party information, not verified):", "of": "News about {names}", "and": " and ",
           "none": "No article of the last 48 hours names {names}.", "loading": "The news is loading: try again in a minute.",
           "hot": "⚠️ Worth watching, this is about an asset you hold: {title} ({source}). Third-party information, not verified: "
                  "the bot does not sell on a rumour, its stop protects it.", "also": "In the news:"}}
SHOWN = 5                                # articles cités pour une question
WITH_CARD = 3                            # articles cités sous la fiche d'une valeur


def kind_of(message: str) -> Optional[str]:
    """La famille d'actualités que nomme la question : une section, « finance »
    (la bourse, l'économie), ou None."""
    flat = f" {a_plat(message)} "
    said = next((k for k, words in _WORDS if any(f" {w} " in flat for w in words)), None)
    named = sections_texte.sections_in(message)
    return said or (named[0] if len(named) == 1 else None)


def lines(items: Sequence[Mapping[str, Any]], most: int = WITH_CARD) -> List[str]:
    """Des titres, un par ligne, avec leur média."""
    return [f"- {i['title']} ({i['source']})" for i in items[:most]]


def headlines(ctx: Mapping[str, Any], kind: str, most: int = WITH_CARD) -> List[str]:
    """Les derniers titres d'une section, ou de « finance »."""
    return lines(presse.about((ctx.get("news") or {}).get("items") or [], kind), most)


def news_text(ctx: Mapping[str, Any], lang: str) -> str:
    """Les actualités que demande la question."""
    said, news, message = SAID[lang], ctx.get("news") or {}, str(ctx.get("message") or "")
    items = news.get("items") or []
    if not items:
        return str(said["loading"])
    rows = (ctx.get("valeurs") or {}).get("rows") or valeurs.unread()
    found = valeurs_noms.find(message, rows)[:SHOWN]
    names = said["and"].join(catalogue.names(r)["en" if lang == "en" else "name"] for r in found)
    out: List[str] = []
    picked = presse.naming(items, [r["key"] for r in found])
    title = str(said["of"]).format(names=names)
    if not picked:
        out += [str(said["none"]).format(names=names)] if found else []
        kind = found[0]["section"] if found else kind_of(message)
        picked = presse.about(items, kind) if kind else []
        title = said["titles"][kind if kind and picked else ""]
    out += [str(said["head"]).format(title=title), *lines(picked or items, SHOWN)]
    held = set(news.get("held") or [])
    hot = [i for i in items if i.get("alert") and (held & set(i.get("assets") or []) or any(v["held"] for v in i.get("values") or []))]
    return "\n".join(out + [str(said["hot"]).format(title=i["title"], source=i["source"]) for i in hot[:2]])


def values_text(ctx: Mapping[str, Any], lang: str) -> str:
    """La fiche des valeurs que nomme la question (rachelle_commun.about_values)
    et ce que l'actualité en dit ; ou la réponse sur une section, sans plus."""
    text, rows = about_values(dict(ctx), lang), (ctx.get("valeurs") or {}).get("rows") or []
    found = valeurs_noms.find(str(ctx.get("message") or ""), rows)[:valeurs.MOST_CARDS]
    told = lines(presse.naming((ctx.get("news") or {}).get("items") or [], [r["key"] for r in found]))
    if not told:
        return text
    body, _cut, note = text.rpartition("\n\n")                  # la note « information seulement » reste à la fin
    return "\n".join([body, "", str(SAID[lang]["also"]), *told, "", note]) if body else text

