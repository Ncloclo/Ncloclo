"""Lire (trendguard/etude_lecture.py) : le texte d'une source remis en phrases,
chacune avec l'endroit d'où elle vient."""

import time

from trendguard import documents
from trendguard import etude_lecture as lecture


def texts(source):
    return [x.text for x in lecture.lines_of(source)]


def on_image(*pieces, high=22):
    """Ce que rend RapidOCR : (gauche, haut, texte) → quatre points, texte, confiance."""
    return [[[[x, y], [x + 11 * len(t), y], [x + 11 * len(t), y + high], [x, y + high]], t, 0.9] for x, y, t in pieces]


def test_two_blocks_of_an_image_are_read_one_after_the_other():
    """La légende d'un graphique et l'encadré voisin, sous un titre et au-dessus d'une source d'un bord à l'autre."""
    legend = [(60, 60, "MM 20"), (60, 86, "MM 50"), (60, 112, "RSI (14)")]
    rules = [(700, 111, "ACHAT"), (700, 152, "Cassure du plus haut 55 jours"), (700, 196, "VENTE"), (700, 240, "RSI 14 à 70")]
    wide = "Ma stratégie de tendance sur les cryptos, expliquée simplement pour tous les débutants pressés"
    read = ["MM 20", "MM 50", "RSI (14)", "", "ACHAT", "Cassure du plus haut 55 jours", "VENTE", "RSI 14 à 70"]
    assert documents.reading_order(on_image(*rules, *legend)) == read
    assert documents.reading_order(on_image((20, 10, wide), *rules, *legend, (20, 300, wide))) == [wide, *read, "", wide]
    # Un tableau, dont les lignes se répondent, reste lu ligne par ligne ; un texte, d'un seul tenant.
    cells = [("Indicateur", "Réglage", "Action"), ("RSI 14", "sous 30", "achat"), ("RSI 14", "à 70", "vente")]
    grid = [(x, 40 + 40 * k, t) for k, row in enumerate(cells) for x, t in zip((40, 400, 800), row)]
    assert documents.reading_order(on_image(*grid)) == ["\t".join(row) for row in cells]
    assert documents.reading_order(on_image((20, 10, wide), (20, 50, wide), (20, 90, "fin."))) == [wide, wide, "fin."]


def test_a_title_says_what_the_next_number_is():
    """« STOP », puis « 2 x ATR » à la ligne ; le titre d'un bloc ne passe pas dans le bloc voisin."""
    seen = lecture.lines_of("[texte lu dans l'image]\nVENTE\nClôture sous la MM 50\nSTOP\n2 x ATR sous l'achat\n\nMM 20")
    assert [(x.text, x.head) for x in seen] == [
        ("VENTE", ""), ("Clôture sous la MM 50", "VENTE"), ("STOP", "VENTE"), ("STOP : 2 x ATR sous l'achat", "VENTE"),
        ("MM 20", "")]
    assert texts("[diapositive 4]\nStop loss\n• 5 % sous l'entrée\n• jamais déplacé") == [
        "Stop loss", "Stop loss : 5 % sous l'entrée", "jamais déplacé"]
    # Une ligne qui dit déjà de quoi elle parle, ou un but dans le temps, n'est pas complétée.
    assert texts("[diapositive 1]\nObjectif\nGagner 10 % par mois") == ["Objectif", "Gagner 10 % par mois"]
    assert texts("[diapositive 1]\nStop\nMon stop est à 5 %") == ["Stop", "Mon stop est à 5 %"]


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
             "breakoutof the20-dayhigh": "breakout of the 20-day high",
             # Relevés sur un vrai graphique lu par RapidOCR (23/12/2026) : « l' » y devient « I' ».
             "cloture souslamm50": "cloture sous la mm 50", "2xatrsousi'achat": "2 x atr sous l'achat",
             "sous le prixd'achat": "sous le prix d'achat",
             "btc/usdt1dbinance": "btc/usdt 1d binance", "eurusd,15m,oanda": "eurusd,15m,oanda",
             "i'm in when it's above": "i'm in when it's above", "aujourd'hui": "aujourd'hui"}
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
