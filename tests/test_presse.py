"""Les actualités et vos valeurs : un article est relié aux valeurs qu'il nomme,
quelle que soit leur section (panel/presse.py), et Rachelle en parle valeur par
valeur (panel/rachelle_presse.py)."""

import pytest

from panel import presse, rachelle_presse
from tests.commun_valeurs import book, everything, row
from trendguard import catalogue, valeurs_noms

ROWS = [row("btc/usdt", mine=True), row("ada/usdt"), row("aave/usdt"), row("tm", mine=True), row("aapl"), row("or", held=True),
        row("brent"), row("eurusd"), row("dxy"), row("cac40"), row("tlt")]


def article(title, summary="", category="finance", **more):
    return {"title": title, "summary": summary, "category": category, "url": "https://ex.com/1", "source": "Média",
            "via": "Média", "alert": False, "assets": [], **more}


def read(*items, own=(), held=(), rows=ROWS):
    return presse.Reader().tagged(items, rows, own, held)


def keys(item):
    return [v["key"] for v in item["values"]]


def test_an_article_says_which_values_it_names_whatever_their_section():
    oil, car, coin = read(article("Le Brent recule, l'or se maintient", "Le CAC 40 aussi.", "commodities"),
                          article("Toyota relève ses objectifs", "Le titre gagne 4 % à Tokyo."), article("Bitcoin : record", "", "crypto"))
    assert keys(oil) == ["brent", "or", "cac40"] and [v["title"] for v in oil["values"]] == [True, True, False]
    assert oil["sections"] == ["commodities"]                       # d'après le titre : le CAC 40 n'est dit qu'en passant
    assert keys(car) == ["tm"] and car["sections"] == ["stocks"]     # « finance » n'est pas une section
    assert keys(coin) == ["btc/usdt"] and coin["sections"] == ["crypto"]
    assert (oil["values"][1]["name"], oil["values"][1]["en"], oil["values"][1]["section"]) == ("Or", "Gold", "commodities")


def test_a_silent_title_leaves_the_summary_to_say_the_section():
    told = read(article("Les marchés respirent", "L'euro remonte face au dollar."))[0]
    assert set(keys(told)) == {"eurusd", "dxy"} and told["sections"] == ["forex"]
    nothing = read(article("La BCE maintient ses taux"))[0]
    assert nothing["values"] == [] and nothing["sections"] == [] and nothing["mine"] is False


def test_an_article_is_yours_when_it_names_your_choice_a_position_or_a_crypto_of_the_bot():
    mine, held, other, own, kept = read(article("Toyota ouvre une usine"), article("L'or marque une pause"), article("Apple dévoile un produit"),
                                        article("Cardano met à jour son réseau"), article("Aave se développe"), own=["ada"], held=["aave"])
    assert [x["mine"] for x in (mine, held, other, own, kept)] == [True, True, False, True, True]
    assert [x["values"][0]["held"] for x in (mine, held, other, own, kept)] == [False, True, False, False, True]


def test_an_alert_needs_a_sensitive_subject_about_a_value_of_yours_in_the_title():
    """« Aave : un piratage » si le bot tient Aave ; pas une autre crypto, ni un sujet ordinaire, ni le seul résumé."""
    def alert(title, summary="", **who):
        return read(article(title, summary), **who)[0]["alert"]
    assert alert("Toyota visé par une plainte") and alert("Aave victime d'un piratage", held=["aave"])
    assert not alert("Aave victime d'un piratage") and not alert("Toyota relève ses objectifs")
    assert not alert("Un constructeur visé par une plainte", "Toyota dit coopérer.")
    assert read(article("Un titre", alert=True))[0]["alert"]          # déjà dit par la lecture du flux


def test_two_articles_at_the_same_address_are_both_read():
    """Un média qui donne la même adresse à deux articles ne prête pas les valeurs de l'un à l'autre."""
    first, second = read(article("L'or monte"), article("Toyota monte"))
    assert keys(first) == ["or"] and keys(second) == ["tm"]


def test_an_article_is_read_only_once_until_the_list_of_values_changes(monkeypatch):
    looked, real = [], valeurs_noms.find
    monkeypatch.setattr(presse.valeurs_noms, "find", lambda text, rows: looked.append(text) or real(text, rows))
    reader, items = presse.Reader(), [article("Toyota et Apple", "Rien d'autre.")]
    assert keys(reader.tagged(items, ROWS)[0]) == ["tm", "aapl"] and len(looked) == 2          # titre, résumé
    assert keys(reader.tagged(items, ROWS)[0]) == ["tm", "aapl"] and len(looked) == 2
    fewer = [r for r in ROWS if r["key"] != "aapl"]
    assert keys(reader.tagged(items, fewer)[0]) == ["tm"] and len(looked) == 4                 # une valeur de moins : relu
    reader.tagged([], ROWS)
    assert reader._read == {}                                         # un article parti n'encombre plus la mémoire


def test_an_article_never_carries_more_values_than_a_reader_can_use():
    long = "Bitcoin, Cardano, Aave, Toyota, Apple, Brent, CAC 40"
    assert len(read(article(long))[0]["values"]) == presse.MOST < 7


def test_the_news_of_a_section_or_of_the_whole_economy():
    items = read(article("L'or monte", category="commodities"), article("La BCE parle"), article("Bitcoin : record", category="crypto"))
    assert [i["title"] for i in presse.about(items, "commodities")] == ["L'or monte"]
    assert [i["title"] for i in presse.about(items, "finance")] == ["L'or monte", "La BCE parle"]
    assert [i["title"] for i in presse.about([article("Lu sans valeurs", category="forex")], "forex")] == ["Lu sans valeurs"]


def test_a_value_in_the_title_comes_before_one_in_passing():
    items = read(article("Les Bourses montent", "Toyota gagne 2 %."), article("Toyota relève ses objectifs"), article("L'or monte"))
    assert [i["title"] for i in presse.naming(items, ["tm"])] == ["Toyota relève ses objectifs", "Les Bourses montent"]


# ---------- Rachelle ----------

NEWS = read(article("Toyota relève ses objectifs", source="Les Echos"), article("Le dollar recule face à l'euro", category="forex", source="AFP"),
            article("Bitcoin : record d'entrées", category="crypto", source="CoinDesk"),
            article("Aave victime d'un piratage", category="crypto", source="The Block"), held=["aave"], own=["btc", "aave"])


def ask(message, lang="fr", items=NEWS, rows=ROWS):
    return rachelle_presse.news_text({"message": message, "news": {"items": items, "held": ["aave"]}, "valeurs": {"rows": rows}}, lang)


def test_rachelle_gives_the_news_of_the_value_you_name():
    text = ask("actualités de Toyota")
    assert "**Actualités : Toyota**" in text and "- Toyota relève ses objectifs (Les Echos)" in text and "Bitcoin" not in text
    english = ask("any news about gold and Toyota?", "en")
    assert "**News about " in english and "Gold" in english and "Toyota relève ses objectifs (Les Echos)" in english


def test_rachelle_says_when_nobody_talks_about_a_value():
    """Rien sur Apple : elle le dit, puis donne les nouvelles de sa section, sans faire passer Toyota pour Apple."""
    text = ask("actualités d'Apple")
    assert text.startswith("Aucun article des 48 dernières heures ne nomme Apple.")
    assert "**Dernières actualités des actions**" in text and "Toyota relève ses objectifs" in text
    none = ask("news about TLT", "en", [i for i in NEWS if "Toyota" not in i["title"]])
    assert none.startswith("No article of the last 48 hours names") and "**Latest news**" in none      # rien non plus sur sa section


@pytest.mark.parametrize("message, lang, title, first", (
    ("actualités des devises", "fr", "Dernières actualités des devises", "Le dollar recule face à l'euro"),
    ("latest crypto news", "en", "Latest crypto news", "Bitcoin : record d'entrées"),
    ("les nouvelles de la bourse", "fr", "Dernières actualités financières", "Toyota relève ses objectifs"),
    ("quoi de neuf ?", "fr", "Dernières actualités", "Toyota relève ses objectifs")))
def test_rachelle_gives_the_news_of_a_section_or_the_latest(message, lang, title, first):
    lines = ask(message, lang).splitlines()
    assert lines[0].startswith(f"**{title}**") and lines[1].startswith(f"- {first} (")


def test_a_worrying_article_about_a_position_is_repeated_apart():
    text = ask("actualités de Toyota")
    assert "⚠️ À surveiller, cela concerne une valeur détenue : Aave victime d'un piratage (The Block)" in text
    assert "le bot ne vend pas sur une rumeur" in text
    assert "⚠️" not in ask("actualités de Toyota", items=[i for i in NEWS if "Aave" not in i["title"]])


def test_before_the_first_reading_she_asks_to_wait():
    assert ask("actualités", items=[]) == rachelle_presse.SAID["fr"]["loading"]
    assert "Toyota relève ses objectifs" in ask("actualités de Toyota", rows=[])          # cours pas encore lus : les noms suffisent


def test_the_card_of_a_value_ends_with_its_news_then_the_note():
    seen = catalogue.view(book(everything()))
    ctx = {"message": "Que penses-tu de Toyota ?", "news": {"items": NEWS}, "valeurs": seen, "status": {}}
    lines = rachelle_presse.values_text(ctx, "fr").splitlines()
    told = lines.index(rachelle_presse.SAID["fr"]["also"])
    assert lines[told + 1] == "- Toyota relève ses objectifs (Les Echos)" and "**Toyota** (action)" in lines[0] + lines[1] + lines[2]
    assert "aucun ordre réel" in lines[-1] and lines[-2] == ""         # la note reste la dernière
    alone = rachelle_presse.values_text(dict(ctx, news={"items": []}), "fr")
    assert rachelle_presse.SAID["fr"]["also"] not in alone and alone.endswith(lines[-1])


def test_the_two_languages_have_the_same_sentences():
    fr, en = rachelle_presse.SAID["fr"], rachelle_presse.SAID["en"]
    assert set(fr) == set(en) and set(fr["titles"]) == set(en["titles"])
