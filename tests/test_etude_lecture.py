"""Lire (trendguard/etude_lecture.py) : le texte d'une source remis en phrases,
chacune avec l'endroit d'où elle vient."""

import time

from trendguard import etude_lecture as lecture


def texts(source):
    return [x.text for x in lecture.lines_of(source)]


def test_the_sentences_of_a_printed_page_are_put_back_together():
    page = """[page 3]
Ma méthode est simple : j'achète quand le prix clôture au-
dessus du plus haut des 20 derniers jours et que la moyenne
mobile 50 est au-dessus de la 200. Mon stop loss est placé à 2 fois l'ATR sous mon
entrée. Je vends quand le RSI 14 dé-
passe 70, ex. après une forte hausse."""
    assert texts(page) == [
        "Ma méthode est simple : j'achète quand le prix clôture au-dessus du plus haut des 20 derniers jours et que la "
        "moyenne mobile 50 est au-dessus de la 200.",
        "Mon stop loss est placé à 2 fois l'ATR sous mon entrée.",
        "Je vends quand le RSI 14 dépasse 70, ex. après une forte hausse."]
    assert all(x.place == "page 3" and x.source == "texte" for x in lecture.lines_of(page))


def test_a_title_gives_its_side_to_its_list_only():
    lines = lecture.lines_of("[page 1]\nConditions de sortie\n• RSI 14 au-dessus de 80\n• clôture sous la moyenne mobile 20\n"
                             "\n1. Règles d'achat :\nRSI 2 sous 10\nUn paragraphe entier parle ensuite du marché, sans rien "
                             "dire de plus.")
    assert [(x.text, x.head) for x in lines] == [
        ("Conditions de sortie", ""), ("RSI 14 au-dessus de 80", "Conditions de sortie"),
        ("clôture sous la moyenne mobile 20", "Conditions de sortie"), ("Règles d'achat :", ""),
        ("RSI 2 sous 10", "Règles d'achat :"),
        ("Un paragraphe entier parle ensuite du marché, sans rien dire de plus.", "")]
    assert lecture.one_role("Achat") == "entree" and lecture.one_role("Achat et vente") is None


def test_a_table_is_read_column_by_column():
    sheet = "[feuille 1]\nIndicateur\tRéglage\tAchat\tVente\nRSI\t14\tsous 30\tau-dessus de 70\nMoyenne mobile\t200\tprix au-dessus\t—"
    assert texts(sheet) == ["Indicateur | Réglage | Achat | Vente", "Achat : RSI 14 sous 30", "Vente : RSI 14 au-dessus de 70",
                            "Achat : Moyenne mobile 200 prix au-dessus"]
    assert texts("\tAchat\tVente\nRSI 14\tsous 30\tau-dessus de 70")[1:] == ["Achat : RSI 14 sous 30",
                                                                            "Vente : RSI 14 au-dessus de 70"]
    assert texts("Achat\tRSI 14 sous 30\nVente\tRSI 14 au-dessus de 70") == ["Achat | RSI 14 sous 30",
                                                                          "Vente | RSI 14 au-dessus de 70"]


def test_each_line_keeps_its_place_and_its_proof():
    lines = lecture.lines_of("[langue reconnue : fr]\n[00:01:05] J'achète.\n[page 4, scannée]\nLe stop est a 5% sous le prix.\n"
                             "[texte lu dans l'image]\nACHAT\tRSI14\n[description par le modèle de vision local]\nUn graphique.\n"
                             "[diapositive 2]\nSortie rapide.")
    assert [(x.source, x.where) for x in lines] == [
        ("parole", "00:01:05"), ("scan", "page 4, scannée"), ("écran", "texte de l'image"),
        ("vision", "image vue par le modèle de vision"), ("texte", "diapositive 2")]
    assert lines[0].proof == "[00:01:05] « J'achète. »" and lines[2].text == "ACHAT | RSI14"
    assert lecture.places(lines) == {"parole": 1, "scan": 1, "écran": 1, "vision": 1, "texte": 1}
    far = lecture.Line("", "mot " * 80 + "la règle est ici " + "fin " * 40, "texte", "page 9")
    assert "la règle est ici" in far.proof_at(far.text.index("la règle")) and len(far.proof_at(400)) < lecture.QUOTE + 20
    assert lecture.language("[langue reconnue : es]\n[00:00:01] Hola") == "es" and lecture.language("un document") == ""


def test_subtitles_are_read_like_a_transcript():
    srt = "1\n00:00:05,000 --> 00:00:08,000\nJ'achète quand le <i>RSI 14</i>\npasse sous 30\n\n2\n00:01:08,500 --> 00:01:10,000\nJe vends."
    assert [(x.stamp, x.text) for x in lecture.lines_of(srt)] == [
        ("00:00:05", "J'achète quand le RSI 14"), ("00:00:05", "passe sous 30"), ("00:01:08", "Je vends.")]


def test_a_scan_or_an_image_is_put_back_into_words():
    fixed = {"quandlersi14passesous30": "quand le rsi 14 passe sous 30", "rsl 14": "rsi 14", "2oo jours": "200 jours",
             "l4 jours": "14 jours", "stopa5% sousleprix": "stop a 5% sous le prix", "sma200": "sma200", "15min": "15min",
             "breakoutof the20-dayhigh": "breakout of the 20-day high"}
    assert {k: lecture.ocr_fix(k) for k in fixed} == fixed
    # Un vrai mot n'est jamais coupé, même s'il contient deux mots de la liste.
    for word in ("depuis", "maintenant", "surachat", "vendredi", "maison", "monde", "parcours", "opensource"):
        assert lecture.split_word(word) == word


def test_markdown_small_letters_and_long_texts():
    assert texts("# Ma stratégie\n## Entrée\n- **RSI 14** sous 30") == ["Ma stratégie", "Entrée", "RSI 14 sous 30"]
    assert texts("achat quand rsi 14 sous 30\nstop a 5 %\nvente rsi au dessus de 70") == [
        "achat quand rsi 14 sous 30", "stop a 5 %", "vente rsi au dessus de 70"]
    start = time.time()
    lines = lecture.lines_of("mot " * 60_000 + "\n" + "x" * 50_000)
    assert max(len(x.text) for x in lines) <= lecture.LONG and time.time() - start < 5   # sans ponctuation : coupé, vite
    assert lecture.lines_of("") == []
