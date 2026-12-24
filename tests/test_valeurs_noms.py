"""De quelle valeur parle-t-on ? De vraies phrases, et ce que `find` doit y
reconnaître parmi les 860 valeurs (trendguard/valeurs_noms.py)."""

import pytest

from tests.commun_valeurs import everything
from trendguard import valeurs_noms

ROWS = everything()
# (phrase, clés attendues) : rien, quand le mot est pris dans son sens courant.
BANK = (
    ("Prix de Toyota ?", "tm"), ("que vaut toyota", "tm"), ("Que penses-tu d'Apple et de Nvidia ?", "aapl nvda"),
    ("cours de la couronne suédoise", "fx_sek"), ("Swedish krona price", "fx_sek"), ("USD/SEK", "fx_sek"),
    ("eur/usd", "eurusd"), ("EURUSD monte ?", "eurusd"), ("l'euro baisse-t-il ?", "eurusd"),
    ("le dollar monte ?", "dxy"), ("cours du dollar", "dxy"), ("Que vaut le yen ?", "usdjpy"),
    ("prix en dollars de l'or", "or"), ("le prix de l'or en dollar", "or"), ("cours de l'or", "or"), ("or", "or"),
    ("gold price", "or"), ("L'or monte ?", "or"), ("cours de l'argent", "argent"), ("combien d'argent faut-il ?", ""),
    ("j'ai de l'argent à placer", ""), ("Prix du blé et du maïs", "ble mais"), ("mais pourquoi ?", ""),
    ("Oui mais le maïs monte", "mais"), ("prix du café", "cafe"), ("cacao", "cacao"), ("cocoa", "cacao"),
    ("jus d'orange", "jusorange"), ("cours d'Orange", "orange"), ("Que penses-tu d'Orange ?", "orange"),
    ("une couleur orange", ""), ("action Orange", "orange"), ("SHIB", "shib/usdt"),
    ("prix de shiba inu", "shib/usdt"), ("shiba inu", "shib/usdt"), ("Bitcoin et ethereum", "btc/usdt eth/usdt"),
    ("des bitcoins", "btc/usdt"), ("bitcoin cash", "bch/usdt"), ("prix du sol", "sol/usdt"), ("SOL", "sol/usdt"),
    ("solana", "sol/usdt"), ("le sol est mouillé", ""), ("CAC 40", "cac40"), ("le cac40", "cac40"),
    ("le CAC monte ?", "cac40"), ("S&P 500", "sp500"), ("sp500", "sp500"), ("Nasdaq", "nasdaq100"),
    ("nasdaq composite", "nasdaqcomp"), ("Dow Jones", "dow"), ("Le dax et le nikkei", "dax nikkei"), ("LVMH", "mc"),
    ("l'action LVMH", "mc"), ("TotalEnergies", "tte"), ("action Total", "tte"), ("combien au total ?", ""),
    ("vaut au total", ""), ("TLT", "tlt"), ("obligations", ""), ("les actions", ""), ("AMD", "amd"),
    ("quel est le stop ?", ""), ("le bot est-il en marche ?", ""), ("LE BOT EST-IL EN MARCHE ?", ""), ("BOT", "bot"),
    ("arrête le BOT", ""), ("Pourquoi le bot attend ?", ""), ("explique le momentum", ""),
    ("cours de Momentum", "mmt/usdt"), ("le flux des stablecoins", ""), ("test", "tst/usdt"), ("un test rapide", ""),
    ("ton opinion", ""), ("your opinion about gold", "or"), ("what about apple or tesla", "aapl tsla"),
    ("price or volume", ""), ("action F", "f"), ("Ford", "f"), ("f", "f f/usdt"), ("crypto C", "c/usdt"),
    ("action C", "c"), ("STX", "stx stx/usdt"), ("action STX", "stx"), ("crypto STX", "stx/usdt"), ("seagate", "stx"),
    ("stacks", "stx/usdt"), ("PEPE", "pepe/usdt"), ("pepe", "pepe/usdt"), ("prix du pepe", "pepe/usdt"),
    ("dogecoin ou litecoin ?", "doge/usdt ltc/usdt"), ("near", "near/usdt"), ("NEAR protocol", "near/usdt"),
    ("franc CFA", "fx_xof"), ("50 000 FCFA", ""), ("avec 100 euros", ""), ("avec 1 euro", ""), ("1 000 yen", ""),
    ("naira", "fx_ngn"), ("le rand sud-africain", "fx_zar"), ("livre sterling", "gbpusd"), ("livre turque", "fx_try"),
    ("j'ai lu un livre", ""), ("Nestlé et L'Oréal", "nestle loreal"), ("hermes", "hermes"),
    ("société générale", "socgen"), ("BNP", "bnp"), ("Air Liquide", "airliquide"),
    ("Volkswagen, BMW, Mercedes", "volkswagen bmw mercedes"), ("Paris Saint-Germain", "psg/usdt"),
    ("google", "googl"), ("cherche sur Google", ""), ("action Google", "googl"),
    ("recherche google sur le bitcoin", "btc/usdt"), ("Alphabet", "googl"), ("facebook", "meta"),
    ("les réseaux sociaux facebook et reddit", ""), ("payer avec visa", ""), ("action Visa", "v"),
    ("GMT", "gmt/usdt"), ("à 18 h GMT", ""), ("El Niño ENSO", ""), ("prix du pétrole", "brent"), ("wti", "wti"),
    ("gaz naturel", "gaz"), ("gaz européen", "gazeurope"), ("uranium", "uranium"), ("lait", "lait"),
    ("bovins", "bovins"), ("riz", "riz"), ("coton et sucre", "coton sucre"), ("Samsung", "samsung"),
    ("Coca-Cola", "ko"), ("McDonald's", "mcd"), ("AT&T", "t"), ("Johnson & Johnson", "jnj"), ("JPMorgan", "jpm"),
    ("berkshire hathaway", "brkb"), ("world liberty financial", "wlfi/usdt"), ("uni", "uni/usdt"),
    ("uniswap", "uni/usdt"), ("LINK et DOT", "link/usdt dot/usdt"), ("envoie le link", ""), ("Hang Seng", "hangseng"),
    ("KOSPI", "kr_kospi"), ("BEL 20", "be_bel20"), ("SMI", "ch_smi"), ("Quelle est l'inflation (IPC) ?", ""),
    ("币安人生", "币安人生/usdt"), ("0x", "zrx/usdt"), ("1inch", "1inch/usdt"),
    ("combien faut-il pour acheter Tesla avec 200 USDT ?", "tsla"), ("MADRID", ""), ("MAD", "fx_mad"),
    ("NOK", "nok fx_nok"), ("action Nokia", "nok"), ("devise NOK", "fx_nok nok"), ("Spotify", "spot"),
    ("SpaceX", "spcx"), ("anthropic", "ant"), ("Claude d'Anthropic", ""), ("the graph shows a price", ""),
    ("Que dit The Graph ?", "grt/usdt"), ("Que fait Zoom ?", "zm"), ("fais un zoom", ""),
    ("euro stoxx 50", "stoxx50"), ("bitcoin", "btc/usdt"), ("btc eth", "btc/usdt eth/usdt"),
    ("QUE VAUT BTC AUJOURD'HUI ?", "btc/usdt"), ("QUE VAUT TOYOTA AUJOURD'HUI ?", "tm"), ("PAXG", "or"),
    ("le prix du paxg", "or"), ("WEAT", "ble"), ("DIA", "dia/usdt"), ("NVDAB", "nvda"), ("EUR", "eurusd"),
    ("orange action", "orange"), ("HOME crypto", "home/usdt"), ("quelles sont mes actions ?", ""),
    ("un prix en EUR", ""),
)


@pytest.mark.parametrize("text, wanted", BANK)
def test_a_value_is_recognised_as_people_name_it(text, wanted):
    assert sorted(r["key"] for r in valeurs_noms.find(text, ROWS)) == sorted(wanted.split())


def test_a_list_needs_no_sentence():
    """La commande `valeurs toyota or shib` : chaque mot désigne une valeur."""
    said = [r["key"] for r in valeurs_noms.find("toyota or shib target", ROWS, listed=True)]
    assert said == ["tm", "or", "shib/usdt", "tgt"]


def test_every_followed_value_answers_to_its_own_name():
    """Aucune valeur n'est muette : seule dans la question, son nom la retrouve."""
    lost = [r["full"] for r in ROWS if r["key"] not in {x["key"] for x in valeurs_noms.find(str(r["full"]).split(" (")[0], ROWS)}]
    assert lost == []


def test_the_english_name_exists_for_what_only_french_speaks_understand():
    """Matières premières, devises et obligations : un nom anglais chacune."""
    codes = [r["code"] for r in ROWS if r["section"] in ("commodities", "bonds") or r["code"].startswith("fx_")]
    assert [c for c in codes if c not in valeurs_noms.ENGLISH] == []
