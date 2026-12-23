"""Agents vidéo de l'Atelier (trendguard/video_strategie.py) : comprendre une
stratégie dite dans une vidéo ou un document, la vérifier, la traduire en
briques d'une liste fermée, la rejouer sur les données du bot et la juger par
une règle fixée d'avance. Rien de ce que dit la vidéo ou le modèle n'est
exécuté ; aucun modèle n'est appelé sans modèle local sur ce PC ; la règle du
bot ne change jamais : une stratégie qui passe devient une proposition."""

import json
import os
import re
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from test_atelier import _app
from test_conseiller import FakeEditor, _advisor, _run
from test_dictionnaires import load

from panel import atelier as pat
from trendguard import autonomy
from trendguard import documents as doc
from trendguard import strategy_lab as lab
from trendguard import trend_strategy as ts
from trendguard import video_strategie as vs

FR = """[langue reconnue : fr]
[00:00:05] Bonjour, aujourd'hui je vous montre ma stratégie sur le graphique journalier.
[00:01:10] J'achète quand le prix casse le plus haut des 20 derniers jours
[00:01:30] et que la moyenne mobile 50 est au-dessus de la moyenne mobile 200.
[00:02:00] Mon stop loss est à 2 fois l'ATR sous mon entrée.
[00:02:40] Je vends quand le prix clôture sous le plus bas des 10 derniers jours.
[00:03:10] Je risque 1 % de mon capital par trade, pas plus. Rien n'est garanti.
"""
EN = """[langue reconnue : en]
[00:00:03] This RSI strategy has a 95% win rate, guaranteed profits.
[00:00:40] Buy when the RSI 2 drops below 10 and price is above the 200-day moving average.
[00:01:20] Sell when the close is back above the 5-day moving average.
[00:02:00] I trade it on the 15 minute chart with 10x leverage.
[00:02:30] If it goes against you, double your position.
"""
DOC = """J'achète quand le prix casse le plus haut des 20 derniers jours
et que la moyenne mobile 50 est au-dessus de la moyenne mobile 200.
Je vends sous le plus bas des 10 derniers jours."""


def synthetic(seed=7, names=("btc", "eth", "xrp", "doge")):
    """Un marché inventé de 2017 à la fin de 2026 : les périodes des études
    du bot (2018-2022, depuis 2023, jamais vue) y sont toutes."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2017-01-01", "2026-12-20", freq="D", tz="UTC")
    close = {}
    for k, a in enumerate(names):
        drift = rng.normal(0.0004, 0.0006, len(idx) // 200 + 1).repeat(200)[: len(idx)]
        close[a] = 100 * np.exp(np.cumsum(drift + rng.normal(0, 0.035 + 0.005 * k, len(idx))))
    close = pd.DataFrame(close, index=idx)
    return close, pd.DataFrame(1e8, index=idx, columns=list(names))


@pytest.fixture(scope="module")
def market():
    close, volume = synthetic()
    return vs.prepare(close, volume)


def read(text):
    found, sig = vs.extract(vs.transcript_lines(text))
    return {e["type"]: e for e in found}, found, sig


def brick(kind, line=0, **params):
    vals, ok = vs.checked(kind, params, {k: True for k in params})
    return {"type": kind, "params": vals, "dit": ok, "preuve": "", "ligne": line, "pos": 0, "par": "motifs",
            "note": "", "moment": None}


# ---------- L'analyste (motifs) ----------

def test_patterns_read_a_french_strategy_with_its_proof():
    by, _found, sig = read(FR)
    assert by["cassure"]["params"] == {"jours": 20.0}
    assert by["croisement_moyennes"]["params"] == {"courte": 50.0, "longue": 200.0}   # « et que… » : un achat
    assert by["stop_volatilite"]["params"] == {"multiple": 2.0}
    assert by["canal_bas"]["params"] == {"jours": 10.0}
    assert set(by) == {"cassure", "croisement_moyennes", "stop_volatilite", "canal_bas"}
    assert by["cassure"]["preuve"].startswith("[00:01:10] « J'achète quand le prix casse")
    assert by["cassure"]["moment"] == 70.0
    assert dict(sig["unites"]) == {"1d": 1} and not sig["promesse"] and not sig["levier"]


def test_patterns_read_an_english_strategy_and_its_red_flags():
    by, found, sig = read(EN)
    assert by["rsi_sous"]["params"] == {"jours": 2.0, "seuil": 10.0}
    assert by["moyenne_au_dessus"]["params"] == {"jours": 200.0}
    assert by["retour_moyenne"]["params"] == {"jours": 5.0}
    spec, _dropped = vs.build_spec(vs.merge(found, []))
    codes = {a["code"] for a in vs.alerts(sig, spec, None)}
    assert codes == {"promesse", "martingale", "levier", "stop_absent", "cadence"}
    lev = next(a for a in vs.alerts(sig, spec, None) if a["code"] == "levier")
    assert "(×10)" in lev["detail"] and lev["preuve"].startswith("[00:02:00]")   # la citation à part
    assert sig["levier"] == [10.0]                                             # compté une fois


def test_numbers_in_words_and_the_role_of_each_sentence():
    by, _found, _sig = read("[00:00:05] J'achète à la cassure du plus haut des vingt derniers jours.\n"
                            "[00:00:09] Je vends quand le prix passe sous la moyenne mobile cinquante.\n"
                            "[00:00:12] Momentum sur 90 jours positif obligatoire.")
    assert by["cassure"]["params"] == {"jours": 20.0}
    assert by["sous_moyenne"]["params"] == {"jours": 50.0}                      # une vente
    assert by["momentum_positif"]["params"] == {"jours": 90.0}                  # phrase finie avant : un achat
    assert vs.normalize("deux cents jours, cent cinquante, twenty-one") == "200 jours, 150, 21"
    assert vs.role_of("je vends tout. puis la moyenne 50", 30) is None
    assert vs.role_of("et la moyenne 50", 10, "j'achète la cassure") == "entree"


def kinds(text):
    found, _sig = vs.extract(vs.transcript_lines("[00:00:05] " + text))
    return {f["type"]: f["params"] for f in found}


VISION = """1. Texte écrit :
- ACHAT : cassure du plus haut des 20 jours
- STOP : 2 x ATR sous l'entrée
- VENTE : sous le plus bas des 10 jours
2. Graphique de cours visible :
- Indicateurs affichés : aucun (seule ligne horizontale présente)
- Réglages des indicateurs : non visibles → pas de MM, RSI, MACD, Bollinger…
- Unité de temps : non indiquée (mais mention “20 jours” et “10 jours” suggère timeframe journalier ou supérieur)
- Achat : signal implicite à la cassure de la ligne jaune (“Plus haut 20 jours”) — pas de point précis marqué
→ Rien d’autre n’est visible."""


def test_a_rule_said_in_the_negative_is_not_a_rule():
    """Essai de l'œil du 22/12/2026 sur une vraie image : le modèle de vision
    écrivait « pas de MM, RSI, MACD, Bollinger… », et les motifs y lisaient
    un MACD et une bande de Bollinger."""
    found, _sig = vs.extract([vs.Line("00:00:12", x.strip(), "vision") for x in VISION.splitlines() if x.strip()])
    assert {f["type"] for f in found} == {"cassure", "stop_volatilite", "canal_bas"}
    assert found[0]["preuve"].startswith("[image 00:00:12, vu par le modèle de vision]")
    assert kinds("Je n'utilise ni le RSI ni le MACD, j'achète la cassure du plus haut des 20 jours.") == {
        "cassure": {"jours": 20.0}}
    assert kinds("No Bollinger bands, no MACD: buy the 55-day breakout.") == {"cassure": {"jours": 55.0}}
    assert kinds("Je ne mets pas de stop loss à 2 %, je mets un stop suiveur à 10 %.") == {
        "suiveur_pourcentage": {"pourcent": 10.0}}
    assert kinds("J'achète la cassure des 20 jours sauf si le RSI 14 est au-dessus de 80.") == {"cassure": {"jours": 20.0}}
    assert kinds("Je n'achète jamais sans que la moyenne 50 soit au-dessus de la moyenne 200.") == {
        "croisement_moyennes": {"courte": 50.0, "longue": 200.0}}            # « jamais sans » : une obligation
    assert kinds("I don't sell until the close is below the 10-day low.") == {"canal_bas": {"jours": 10.0}}
    lines = vs.transcript_lines("[00:00:05] Pas de MACD dans cette méthode.")
    ok, why = vs.verify({"type": "macd_haussier", "params": {}, "citation": "MACD"}, lines,
                        [vs.normalize(x.text) for x in lines])
    assert ok is None and why.startswith("dite seulement à la forme négative")


def test_a_negation_covers_its_whole_list():
    """Essai du 22/12/2026 sur une vraie vidéo : les motifs lisaient une bande
    de Bollinger dans ce que le modèle de vision disait ne pas voir."""
    seen = ["- Pas de moyennes mobiles, RSI, MACD, bandes de Bollinger discernables.",
            "Aucun indicateur technique (MM, RSI, MACD, Bollinger…), aucune unité de temps, ni aucun point "
            "d’achat/stop/objectif n’est affiché."]
    found, _sig = vs.extract([vs.Line("00:01:02", x, "vision") for x in seen])
    assert found == []
    assert kinds("Pas de moyennes mobiles, de RSI ou de bandes de Bollinger : j'achète la cassure des 20 jours.") == {
        "cassure": {"jours": 20.0}}
    assert kinds("Pas besoin d'indicateur compliqué, juste le RSI 2 sous 10.") == {
        "rsi_sous": {"jours": 2.0, "seuil": 10.0}}                           # « juste » : ce qui sert
    assert kinds("No indicators, no oscillators, just the 55-day breakout.") == {"cassure": {"jours": 55.0}}
    assert kinds("Je ne mets pas de stop et j'achète la cassure des 20 jours.") == {"cassure": {"jours": 20.0}}
    assert kinds("Je ne vends pas quand le RSI 14 dépasse 70.") == {}             # la vente elle-même niée
    guess = vs.Line("00:01:02", "- Un histogramme bleu sous les bougies (peut-être RSI ou MACD, mais pas de label "
                    "ni réglages)", "vision")                                   # essai suivant : une supposition
    assert vs.extract([guess])[0] == []
    assert kinds("Maybe use the RSI 2 below 10, it probably helps.") == {}
    lines = vs.transcript_lines("[00:00:05] On dirait un MACD, sans réglage lisible.")
    ok, why = vs.verify({"type": "macd_haussier", "params": {}, "citation": "MACD"}, lines,
                        [vs.normalize(x.text) for x in lines])
    assert ok is None and why == "dite seulement à la forme négative ou comme une supposition : écartée"


def test_what_the_vision_model_names_without_a_setting_is_not_a_rule():
    """Essais du 22/12/2026 sur une vraie vidéo : « chandeliers japonais »
    lus comme un stop suiveur « Chandelier Exit », « celle du milieu » (une
    bande de volume) comme un retour à la moyenne, et des indicateurs que le
    modèle de vision nommait sans réglage comme des règles."""
    seen = vs.Line("00:01:02", "- Écran droit : graphique en chandeliers japonais avec zones bleues/jaunes, et un "
                   "sous-graphique avec histogramme rouge/bleu. Une moyenne mobile, période non lisible.", "vision")
    assert vs.extract([seen])[0] == []
    assert kinds("Je regarde les chandeliers japonais en 4 heures, avec un stop sous le creux.") == {}
    assert kinds("Je sors avec un chandelier exit à 3 ATR.") == {"suiveur_volatilite": {"multiple": 3.0}}
    lines = [vs.Line("00:01:02", "Une moyenne mobile est visible sur le graphique.", "vision")]
    ok, why = vs.verify({"type": "moyenne_au_dessus", "params": {"jours": 200.0}, "citation": "moyenne mobile"},
                        lines, [vs.normalize(x.text) for x in lines])
    assert ok is None and why == "vue seulement par le modèle de vision, sans son réglage : écartée"
    lines = [vs.Line("00:01:02", "Moyenne mobile 200 au-dessus du prix.", "vision")]
    ok, _ = vs.verify({"type": "moyenne_au_dessus", "params": {"jours": 200.0}, "citation": "moyenne mobile"},
                      lines, [vs.normalize(x.text) for x in lines])
    assert ok["dit"] == {"jours": True}                                       # avec son réglage : gardée
    lines = vs.transcript_lines("[00:09:55] Je prends les trois bandes de volume, avec celle du milieu "
                                "représentée par le POC.")
    ok, why = vs.verify({"type": "retour_moyenne", "params": {}, "citation": "celle du milieu"}, lines,
                        [vs.normalize(x.text) for x in lines])
    assert ok is None and why.startswith("aucune trace")


def test_a_moving_average_said_without_the_word_mobile():
    assert kinds("J'achète quand la moyenne 50 est au-dessus de la moyenne 200.") == {
        "croisement_moyennes": {"courte": 50.0, "longue": 200.0}}
    assert kinds("J'achète quand le prix est au-dessus de la moyenne 200.") == {"moyenne_au_dessus": {"jours": 200.0}}
    assert kinds("Je vends quand la moyenne 20 passe sous la moyenne 50.") == {
        "croisement_inverse": {"courte": 20.0, "longue": 50.0}}
    assert kinds("Je fais en moyenne 20 trades par mois, 40 % de gagnants.") == {}   # pas une moyenne mobile


def test_a_number_out_of_its_bounds_is_misread_and_set_aside():
    by, _found, _sig = read("[00:00:05] J'achète quand le RSI 14 passe sous 2.")       # seuil 2 : hors bornes
    assert "rsi_sous" not in by


# ---------- L'analyste (modèle local) et le vérificateur ----------

def test_the_model_answer_is_data_from_a_closed_list_never_code():
    js = {"entree": [{"type": "cassure", "params": {"jours": "20"}, "citation": "casse le plus haut des 20 jours"},
                     {"type": "__import__('os').system('calc')", "params": {}},
                     {"type": "rsi_sous", "params": {"jours": True, "seuil": "trente"}}, "texte libre"],
          "sortie": "pas une liste", "remarques": ["achat sur le support"] * 9}
    els, notes = vs.from_model(js)
    assert [e["type"] for e in els] == ["cassure", "rsi_sous"]
    assert els[0]["params"] == {"jours": 20.0} and els[1]["params"] == {}
    assert notes[0].startswith("règle hors de la liste testable : __import__") and len(notes) == 6
    assert vs.from_model({"entree": None}) == ([], [])
    els, notes = vs.from_model({"entree": [{"type": "cassure {jours}", "params": {"jours": 20}},
                                           {"type": "rsi_sous(x)", "params": {}}, {"type": "{cassure}"}]})
    assert [(e["type"], e["params"]) for e in els] == [("cassure", {"jours": 20.0}), ("rsi_sous", {})]
    assert notes == ["règle hors de la liste testable : {cassure}"]          # le gabarit recopié, pas plus


def test_the_checker_drops_invented_rules_and_numbers_never_said():
    lines = vs.transcript_lines("[00:00:10] J'achète quand le prix casse le plus haut des 20 jours.\n"
                                "[00:01:00] Je vends sous le plus bas des 15 derniers jours.")
    norm = [vs.normalize(x.text) for x in lines]
    ok, why = vs.verify({"type": "rsi_sous", "params": {"jours": 14.0, "seuil": 30.0}, "citation": "RSI"}, lines, norm)
    assert ok is None and why.startswith("aucune trace dans la vidéo")
    ok, _ = vs.verify({"type": "canal_bas", "params": {"jours": 12.0}, "citation": "plus bas"}, lines, norm)
    assert ok["params"] == {"jours": 10.0} and ok["dit"] == {"jours": False}    # 12 jamais dit : valeur usuelle
    ok, _ = vs.verify({"type": "canal_bas", "params": {"jours": 15.0}, "citation": "plus bas"}, lines, norm)
    assert ok["params"] == {"jours": 15.0} and ok["dit"] == {"jours": True}
    no, _ = vs.verify({"type": "canal_bas", "params": {"jours": 20.0}, "citation": "plus bas"}, lines, norm)
    assert no["dit"] == {"jours": False}                     # 20, dit dans la phrase d'avant (l'achat)
    assert ok["preuve"].startswith("[00:01:00]") and ok["par"] == "modèle local" and ok["moment"] == 60.0
    merged = vs.merge([brick("canal_bas", 1, jours=15)], [ok])
    assert len(merged) == 1 and merged[0]["par"] == "motifs et modèle local"


def test_the_checker_wants_the_right_side_and_the_patterns_reading():
    """Essai du 22/12/2026 avec le vrai modèle local : il avait ajouté « vente
    sous la moyenne 20 jours » (la vidéo ne parle de moyenne que pour
    acheter) et lu « la moyenne 50 au-dessus de la 200 » comme « le prix
    au-dessus de la moyenne 200 »."""
    _by, found, _sig = read(FR)
    lines = vs.transcript_lines(FR)
    norm = [vs.normalize(x.text) for x in lines]
    ok, why = vs.verify({"type": "sous_moyenne", "params": {}, "citation": "moyenne mobile"}, lines, norm, found)
    assert ok is None and why.startswith("dite seulement pour l'autre sens")
    ok, why = vs.verify({"type": "moyenne_au_dessus", "params": {"jours": 200.0},
                         "citation": "la moyenne mobile 50 est au-dessus de la moyenne mobile 200"}, lines, norm, found)
    assert ok is None and why.startswith("la même phrase est lue autrement par les motifs")
    ok, _ = vs.verify({"type": "croisement_moyennes", "params": {"courte": 50.0, "longue": 200.0},
                       "citation": "moyenne mobile 50"}, lines, norm, found)
    assert ok["params"] == {"courte": 50.0, "longue": 200.0}   # deux moyennes face à face : un croisement
    ok, _ = vs.verify({"type": "stop_volatilite", "params": {"multiple": 2.0}, "citation": "stop loss"}, lines, norm,
                      found)
    assert ok["params"] == {"multiple": 2.0}           # « sous mon entrée » : un stop reste une vente
    two = vs.transcript_lines("[00:00:05] J'achète au-dessus de la moyenne 200, je vends sous la moyenne 20.")
    ok, _ = vs.verify({"type": "sous_moyenne", "params": {"jours": 20.0}, "citation": "sous la moyenne 20"}, two,
                      [vs.normalize(x.text) for x in two])
    assert ok["params"] == {"jours": 20.0}             # la seconde moyenne de la phrase est bien une vente


# Extraits d'une vraie vidéo (offre et demande, en 5 minutes), essai du
# 22/12/2026 ; Whisper y entend « Skyrimward » pour « risk reward ».
REAL = """[langue reconnue : fr]
[00:00:34] Ça avec une précision chirurgicale,
[00:00:36] permettant d'obtenir de très bons ratios Skyrimward.
[00:03:11] Et pour identifier la structure de marché,
[00:03:13] je vais simplement observer les sommets et les creux.
[00:03:15] Dans une tendance haussière,
[00:03:16] on va généralement retrouver des sommets et des creux de plus en plus haut.
[00:03:30] Le premier, c'est le BOS.
[00:03:31] Breakout structure, c'est une cassure de structure
[00:03:34] qui vient confirmer une continuation de tendance.
[00:11:47] Si vous voulez être plutôt conservateur,
[00:11:48] vous pouvez simplement attendre
[00:11:50] que le marché vienne rejeter une fois, deux fois
[00:11:52] avec 2 à 3 bougies d'indécision
[00:11:54] à l'intérieur de votre zone,
[00:11:56] ici en 5 minutes timeframe
[00:11:57] et de préférence
[00:11:58] sur une session avec énormément de volatilité.
[00:12:18] Après, ma stratégie va être simple.
[00:12:19] Toujours chercher entre 3 à 5 euros sur Esquerryward
[00:12:22] full close sur ma position
[00:12:24] avec un stop loss assez serré
[00:12:26] juste au-dessus de ma bougie de réjection
[00:12:28] ou alors juste au-dessus de mon niveau de supply.
[00:13:38] Et avec ces différentes clôtures partielles,
[00:13:40] selon le setup et selon l'impulsion que j'obtiens,
[00:13:42] je cherche toujours généralement
[00:13:44] à obtenir un ratio risk & reward full close
[00:13:47] entre 3 à 5.
[00:17:27] Par exemple
[00:17:28] dans le cas d'un achat
[00:17:29] je veux rechercher
[00:17:30] un MSS haussier
[00:17:31] avant une cassure
[00:17:32] d'un sommet
[00:17:33] court terme significatif.
[00:19:10] Par exemple
[00:19:10] si je risque 1
[00:19:11] pour un objectif
[00:19:12] de 3.
[00:19:13] Alors je suis sur un ratio
[00:19:14] théorique
[00:19:14] de 1 pour 3.
"""


def real_lines():
    """Des passages de la vraie transcription (Whisper), tels quels, chacun
    jusqu'à une fin de phrase."""
    lines = vs.transcript_lines(REAL) + [vs.Line("00:12:23", "Stop:5,24(0,122）524,", "écran")]   # l'œil (RapidOCR)
    return lines, [vs.normalize(x.text) for x in lines]


def test_what_a_real_video_taught_the_checker():
    """Le vérificateur avait gardé « vente après 3 jours » (« 2 à 3 bougies
    d'indécision ») et « stop à 5,24 × la volatilité » (l'outil de position
    du graphique : « Stop: 5,24 (0,122 %) », un écart de prix)."""
    lines, norm = real_lines()

    def check(kind, citation="", **params):
        return vs.verify({"type": kind, "params": params, "citation": citation}, lines, norm)
    for kind, params, why in (("duree", {"jours": 3.0}, "jours ou bougies comptés sans sortie"),
                              ("stop_volatilite", {"multiple": 5.24}, "stop dit sans l'ATR ni la volatilité"),
                              ("stop_pourcentage", {"pourcent": 5.24}, "stop dit sans pourcentage"),
                              ("objectif_pourcentage", {"pourcent": 3.0}, "objectif dit sans pourcentage")):
        ok, reason = check(kind, **params)
        assert ok is None and reason.startswith(why), (kind, reason)
    ok, _ = check("objectif_r", "très bons ratios", multiple=3.0)
    assert ok["params"] == {"multiple": 3.0} and ok["dit"] == {"multiple": True}
    assert ok["preuve"] == ("[00:13:40] « selon le setup et selon l'impulsion que j'obtiens, … je cherche toujours "
                            "généralement … à obtenir un ratio risk & reward full close … entre 3 à 5. »")
    alone = vs.transcript_lines("[00:19:12] de 3.\n[00:19:13] Alors je suis sur un ratio")
    ok, _ = vs.verify({"type": "objectif_r", "params": {"multiple": 3.0}, "citation": "ratio"}, alone,
                      [vs.normalize(x.text) for x in alone])
    assert ok["dit"] == {"multiple": False} and ok["preuve"] == "[00:19:13] « Alors je suis sur un ratio »"
    ok, _ = check("cassure", "observer les sommets et les creux", jours=20.0)
    assert ok["preuve"].startswith("[00:03:31]") and ok["dit"] == {"jours": False}
    ok, _ = check("cassure", "avant une cassure", jours=20.0)                 # la phrase coupée, en entier
    assert ok["preuve"] == ("[00:17:29] « je veux rechercher … un MSS haussier … avant une cassure … d'un sommet … "
                            "court terme significatif. »")
    alone = vs.transcript_lines("[00:03:13] je vais simplement observer les sommets et les creux.")
    ok, why = vs.verify({"type": "cassure", "params": {}, "citation": ""}, alone, [vs.normalize(x.text) for x in alone])
    assert ok is None and why.startswith("sommets ou résistances dits sans cassure")
    for text, kind in (("Je vends au bout de 10 jours.", "duree"), ("Je garde la position 15 jours puis je sors.", "duree"),
                       ("Mon stop loss est à 2 ATR sous l'entrée.", "stop_volatilite"),
                       ("Mon stop est à 8 % sous l'achat.", "stop_pourcentage"),
                       ("Je prends mes profits à +25 %.", "objectif_pourcentage")):
        one = vs.transcript_lines("[00:00:05] " + text)
        ok, why = vs.verify({"type": kind, "params": {}, "citation": ""}, one, [vs.normalize(x.text) for x in one])
        assert ok is not None, (text, why)


def test_an_objective_said_over_several_lines():
    """Whisper coupe les phrases : « Alors je suis sur un ratio » /
    « théorique » / « de 1 pour 3. ». Le modèle local ne l'a relevé qu'à un
    essai sur deux, et la lecture sur deux lignes ne suffisait pas."""
    found, _sig = vs.extract(real_lines()[0])
    assert [(f["type"], f["params"], f["preuve"]) for f in found] == [
        ("objectif_r", {"multiple": 3.0}, "[00:19:13] « Alors je suis sur un ratio … théorique … de 1 pour 3. »")]

    def split(*parts):
        text = "\n".join(f"[00:00:{5 + 2 * k:02d}] {x}" for k, x in enumerate(parts))
        f, _s = vs.extract(vs.transcript_lines(text))
        return [(x["type"], x["params"], x["preuve"]) for x in f]
    assert split("Je ne vise pas un ratio", "de 1 pour 5.") == []                         # nié
    assert split("Mon ratio de 1 pour 2", "puis je sors.") == [
        ("objectif_r", {"multiple": 2.0}, "[00:00:05] « Mon ratio de 1 pour 2 »")]           # une fois, sa ligne
    assert split("Mon ratio est bon.", "De 1 pour 3 sur ce trade.") == []                 # deux phrases
    assert split("Mon ratio", "est", "de 1 pour 4.") == [
        ("objectif_r", {"multiple": 4.0}, "[00:00:05] « Mon ratio … est … de 1 pour 4. »")]
    assert split("Mon ratio", "en général,", "très souvent", "de 1 pour 4.") == []        # trop loin


def test_a_stop_said_shown_or_set_aside_by_the_video():
    found, sig = vs.extract(real_lines()[0])
    spec, _ = vs.build_spec(vs.merge(found, []))
    al = {a["code"]: a for a in vs.alerts(sig, spec, None)}
    assert set(al) == {"stop_non_traduit", "stop_serre", "cadence"}          # pas « la vidéo ne donne pas de stop »
    assert al["stop_non_traduit"]["preuve"] == "[00:12:24] « avec un stop loss assez serré »"
    assert "stop à 0,122 % du prix" in al["stop_serre"]["detail"] and "en mangent 328 %" in al["stop_serre"]["detail"]
    assert al["stop_serre"]["preuve"].startswith("[image 00:12:23, texte à l'écran]")
    assert spec["sortie"][0]["note"] == "ajouté : aucun stop de la vidéo n'est testable (celui du bot)"
    _f, sig = vs.extract(vs.transcript_lines("[00:00:05] Je mets un petit stop, juste sous la mèche."))
    al = {a["code"]: a for a in vs.alerts(sig, spec, None)}
    assert al["stop_serre"]["detail"].startswith("La vidéo dit de placer un stop serré")
    by, _found, sig = read("[00:00:05] Je ne mets jamais de stop serré, mon stop est à 8 % sous l'achat.")
    assert by["stop_pourcentage"]["params"] == {"pourcent": 8.0} and not sig["sans_stop"] and not sig["stop_serre"]
    assert not [a for a in vs.alerts(sig, vs.build_spec(list(by.values()))[0], None) if a["code"].startswith("stop")]
    _by, _found, sig = read("[00:00:05] Je ne mets pas de stop loss à 2 %, je mets un stop suiveur à 10 %.")
    assert not sig["sans_stop"]                                                 # un stop précis nié, pas tout stop
    for text in ("Pas de stop.", "Pas de stop loss, jamais.", "I never use a stop."):
        assert read("[00:00:05] " + text)[2]["sans_stop"], text
    assert not read("[00:00:05] La chasse aux stops des acheteurs.")[2]["stop_dit"]


def test_a_tie_between_time_units_warns_about_the_shortest():
    """Vraie vidéo, 7ᵉ passage : 4 h, 1 h et 5 min dits deux fois chacun (la
    direction en 4 h, les entrées en 5 min) ; l'alerte suivait l'ordre de
    lecture et disait « Cadence 4h »."""
    _f, sig = vs.extract([])
    spec, _ = vs.build_spec([brick("cassure", 0, jours=20)])
    sig["unites"] = Counter({"1d": 1, "4h": 2, "1h": 2, "5m": 2})
    al = {a["code"]: a for a in vs.alerts(sig, spec, None)}
    assert al["cadence"]["titre"] == "Cadence courte (5m)" and "cadence_4h" not in al
    sig["unites"] = Counter({"1d": 5, "1h": 1})
    assert not {"cadence", "cadence_4h"} & {a["code"] for a in vs.alerts(sig, spec, None)}


# ---------- Le traducteur ----------

def test_the_translator_keeps_one_rule_per_group_and_adds_the_bot_stop():
    spec, dropped = vs.build_spec([
        brick("rsi_sous", 0, jours=2, seuil=10), brick("rsi_au_dessus", 1, jours=14, seuil=60),
        brick("cassure", 2, jours=20), brick("moyenne_au_dessus", 3, jours=200), brick("momentum_positif", 4, jours=90),
        brick("macd_haussier", 5, rapide=12, lente=26, signal=9), brick("bollinger_haute", 6, jours=20, ecarts=2)])
    assert [e["type"] for e in spec["entree"]] == ["rsi_sous", "cassure", "moyenne_au_dessus", "momentum_positif"]
    reasons = [d["raison"] for d in dropped]
    assert reasons[0].startswith("même genre que « RSI 2 jours sous 10 (survente) »")
    assert sum("plus de 4 conditions d'achat" in r for r in reasons) == 2
    stop = spec["sortie"][0]
    assert spec["stop_ajoute"] and stop["type"] == "stop_volatilite" and stop["params"] == {"multiple": 3.0}
    assert stop["par"] == "bot" and stop["texte"] == "stop initial à 3 × la volatilité sous l'achat"
    assert vs.label(brick("stop_pourcentage", pourcent=2.5)) == "stop initial à 2,5 % sous l'achat"
    spec, _ = vs.build_spec([brick("cassure", 0, jours=55), brick("stop_pourcentage", 1, pourcent=8)])
    assert not spec["stop_ajoute"] and [e["type"] for e in spec["sortie"]] == ["stop_pourcentage"]


# ---------- Le testeur ----------

def test_replay_with_the_bot_costs_against_trendguard_and_btc(market):
    _by, found, _sig = read(FR)
    spec, _ = vs.build_spec(vs.merge(found, []))
    res = vs.replay(spec, market)
    assert [n for n, *_r in market.periods] == ["2018-2022", "depuis 2023", "jamais vue"]
    for v, _label in vs.VERSIONS:
        assert list(res[v]["periodes"]) == ["2018-2022", "depuis 2023", "jamais vue"]
        assert list(res[v]["frais_doubles"]) == ["2018-2022", "depuis 2023"]
        assert res[v]["periodes"]["2018-2022"]["trades"] > 0
    assert market.reference["btc"]["2018-2022"]["trades"] is None             # BTC conservé : aucun trade
    assert res["telle_quelle"]["periodes"]["2018-2022"]["sur_un_an"]
    assert market.reference["trendguard"]["jamais vue"]["sur_un_an"] is False  # 7 mois : le total, pas un an
    line = vs._cell(res["telle_quelle"]["periodes"]["jamais vue"])
    assert "sur la période" in line and "/an" not in line and "Calmar" not in line
    w = res["frais"]
    assert w["poids_median"] == pytest.approx(0.4 / w["distance_mediane"] * 100)
    stressed = vs.stressed(market.p)
    assert stressed.fee == 2 * market.p.fee and stressed.slippage == 2 * market.p.slippage
    json.dumps(vs._jsonable(res), allow_nan=False)


def test_the_lab_default_stop_is_unchanged_and_a_percent_stop_is_kept(market):
    spec, _ = vs.build_spec([brick("cassure", 0, jours=20), brick("canal_bas", 1, jours=10)])
    feats = vs.features(market.close, market.volume, market.p, spec)
    entry_fn, exit_fn, levels, p = vs.translate(spec, market.p)
    assert levels is None and p.init_stop_atr == 3.0
    a = lab.simulate(market.close, feats, market.regime, p, "2019-01-01", "2020-12-31", entry_fn, exit_fn,
                     rank_fn=lambda s: s["mom"])
    b = lab.simulate(market.close, feats, market.regime, p, "2019-01-01", "2020-12-31", entry_fn, exit_fn,
                     rank_fn=lambda s: s["mom"], levels=ts.entry_levels)
    pd.testing.assert_series_equal(a[0], b[0])
    assert a[1] == b[1] and a[1]
    spec, _ = vs.build_spec([brick("cassure", 0, jours=20), brick("stop_pourcentage", 1, pourcent=8)])
    res = vs.replay(spec, market)
    assert res["frais"]["distance_mediane"] == pytest.approx(8.0) and res["frais"]["poids_median"] == pytest.approx(5.0)


# ---------- Le juge ----------

def _row(calmar, trades=40):
    return {"calmar": calmar, "trades": trades, "cagr": 10.0, "baisse_max": -10.0}


def _results(c1, c2, s1, s2, trades=40):
    one = {"periodes": {"2018-2022": _row(c1, trades), "depuis 2023": _row(c2, trades)},
           "frais_doubles": {"2018-2022": _row(s1, trades), "depuis 2023": _row(s2, trades)}}
    return {"telle_quelle": one, "avec_regime": json.loads(json.dumps(one)), "frais": None}


def test_the_judge_rule_is_fixed_in_advance():
    m = SimpleNamespace(periods=[("2018-2022", "", ""), ("depuis 2023", "", "")],
                        reference={"trendguard": {"2018-2022": _row(1.62), "depuis 2023": _row(0.95)},
                                   "trendguard_frais_doubles": {"2018-2022": _row(1.4), "depuis 2023": _row(0.8)}})
    spec = {"entree": [brick("cassure", jours=20)], "sortie": []}
    assert vs.judge({"entree": [], "sortie": []}, None, None)["code"] == "non_testable"
    r = _results(1.8, 1.1, 1.5, 0.9)
    verdict = vs.judge(spec, r, m)
    assert verdict["code"] == "a_etudier" and "pas une garantie de gain" in verdict["texte"]
    assert r["telle_quelle"]["juge"] == {"assez_de_trades": True, "bat_trendguard": True, "tient_frais_doubles": True}
    assert vs.judge(spec, _results(1.8, 0.9, 1.5, 0.9), m)["code"] == "ne_bat_pas"     # une période seulement
    assert vs.judge(spec, _results(1.8, 1.1, 1.3, 0.9), m)["code"] == "ne_bat_pas"     # pas avec frais doublés
    assert vs.judge(spec, _results(1.8, 1.1, 1.5, 0.9, trades=12), m)["code"] == "trop_peu"
    assert vs.judge(spec, _results(None, None, None, None), m)["code"] == "ne_bat_pas"


def test_alerts_for_a_tight_stop_and_a_high_risk():
    _by, found, sig = read("[00:00:05] Je risque 5 % de mon capital par trade.\n"
                           "[00:00:09] Mon stop est à 0,5 % sous l'entrée, en UT 4h.")
    spec, _ = vs.build_spec(vs.merge(found, []))
    assert spec["sortie"][0]["params"] == {"pourcent": 0.5}
    w = {"distance_mediane": 0.5, "distance_serree": 0.5, "poids_median": 80.0, "poids_serre": 80.0}
    al = {a["code"]: a for a in vs.alerts(sig, spec, {"frais": w})}
    assert set(al) == {"risque", "stop_serre", "cadence_4h"}
    assert "mangent 80,0 %" in al["stop_serre"]["detail"] and "risque 5 % du capital" in al["risque"]["detail"]


# ---------- L'œil ----------

def test_frames_where_rules_are_said_and_the_ffmpeg_commands(tmp_path):
    times = vs.frame_times(600.0, [100.0, 105.0, 300.0])
    assert 102.0 in times and 302.0 in times and 107.0 not in times and len(times) <= vs.MAX_FRAMES
    assert all(b - a >= vs.FRAME_GAP for a, b in zip(times, times[1:]))
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return SimpleNamespace(stdout="", stderr="  Duration: 00:12:34.56, start: 0.000000, bitrate: 1 kb/s")
    assert vs.video_duration("v.mp4", run) == pytest.approx(754.56)
    assert vs.video_duration("v.mp4", lambda *a, **k: SimpleNamespace(stdout="", stderr="")) is None
    out = tmp_path / "x.jpg"

    def run_grab(cmd, **kw):
        calls.append(cmd)
        out.write_bytes(b"jpg")
        return SimpleNamespace()
    assert vs.grab("v.mp4", 61.3, str(out), run_grab)
    cmd = calls[-1]
    assert cmd[0] == "ffmpeg" and cmd[cmd.index("-ss") + 1] == "61.3" and cmd[cmd.index("-frames:v") + 1] == "1"
    assert not any("://" in c for c in cmd)                                     # rien ne part sur le réseau
    assert vs.stamp_of(3725.9) == "01:02:05" and vs.seconds("01:02:05") == 3725.0


# ---------- Confidentialité ----------

def test_no_model_is_called_without_a_local_one(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(vs, "_local_json", lambda env, text: called.append(text))
    for env in ({}, {"TG_LLM_LOCAL_URL": "https://api.example.com/v1"}):
        an = vs.Analyzer(doc.Library(str(tmp_path / "lib"), env=env))
        rep = {"notes": [], "remarques": []}
        assert an.read_with_model(rep, vs.transcript_lines(FR)) == []
        assert rep["notes"] == ["Modèle local absent : règles relevées par motifs seulement."]
    assert called == []


# ---------- Les sept agents, de bout en bout ----------

def test_the_agents_end_to_end_learn_and_keep_the_proof(tmp_path, market):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Ma stratégie", DOC)
    asked = []

    def ask(system, text):
        asked.append((system, text))
        return {"entree": [{"type": "cassure", "params": {"jours": 20}, "citation": "casse le plus haut des 20 jours"},
                           {"type": "rsi_sous", "params": {"jours": 14, "seuil": 30}, "citation": "RSI sous 30"}],
                "sortie": [], "remarques": ["achat en tendance"]}
    an = vs.Analyzer(lib, loader=lambda: (market.close, market.volume), ask=ask)
    an._market = market
    rep = an.analyze(e["id"])
    assert rep["status"] == "fini" and not rep["error"]
    assert [s["status"] for s in rep["steps"]] == ["fait", "sauté", "fait", "fait", "fait", "fait", "fait"]
    assert asked and asked[0][0] == vs.SYSTEM and "plus haut des 20" in asked[0][1]
    assert any(d["raison"].startswith("aucune trace dans la vidéo") for d in rep["ecartees"])   # RSI inventé
    assert [x["type"] for x in rep["spec"]["entree"]] == ["cassure", "croisement_moyennes"]
    assert rep["spec"]["entree"][0]["par"] == "motifs et modèle local"
    assert [x["type"] for x in rep["spec"]["sortie"]] == ["stop_volatilite", "canal_bas"] and rep["spec"]["stop_ajoute"]
    assert rep["verdict"]["code"] in ("a_etudier", "ne_bat_pas", "trop_peu") and rep["remarques"] == ["achat en tendance"]
    json.dumps(an.report(e["id"]), allow_nan=False)
    learned = [x for x in lib.entries() if x["kind"] == "synthese" and x.get("source") == e["id"]]
    assert len(learned) == 1 and lib.text_of(learned[0]["id"]).startswith("Stratégie vue dans « Ma stratégie »")
    an.analyze(e["id"])                                                         # revue : la leçon est remplacée
    assert len([x for x in lib.entries() if x["kind"] == "synthese"]) == 1
    with pytest.raises(ValueError, match="pas de stratégie"):
        an.start(learned[0]["id"])                                              # ce que le bot a appris : non
    view = an.view()
    assert [r["id"] for r in view["items"]] == [e["id"]] and view["min_trades"] == vs.MIN_TRADES
    lib.remove(e["id"])                                                         # vidéo retirée : analyse aussi
    assert an.view()["items"] == [] and not os.listdir(an.folder())


def test_starting_checks_the_item_and_runs_one_analysis_at_a_time(tmp_path, market):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Méthode", DOC)
    an = vs.Analyzer(lib, loader=lambda: (market.close, market.volume))
    for bad, msg in (("", "introuvable"), ("0123456789ab", "introuvable")):
        with pytest.raises(ValueError, match=msg):
            an.start(bad)
    lib._update(e["id"], status="lecture en cours")
    with pytest.raises(ValueError, match="lecture pas finie"):
        an.start(e["id"])
    lib._update(e["id"], status="lu")
    an.busy = "ffffffffffff"
    with pytest.raises(ValueError, match="déjà en cours"):
        an.start(e["id"])
    an.busy = None
    r = an.start(e["id"])
    an.thread.join(120)
    assert r["ok"] and "lancée" in r["message"] and an.busy is None
    assert an.view()["items"][0]["status"] == "fini"
    rep = an.report(e["id"])
    rep["status"] = "en cours"
    autonomy.write_json(an._path(e["id"]), rep)
    assert an.view()["items"][0]["status"] == "interrompue"                    # panneau relancé en pleine analyse


def test_an_agent_failure_is_written_in_the_report(tmp_path):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Méthode", DOC)

    def broken():
        raise RuntimeError("données absentes")
    an = vs.Analyzer(lib, loader=broken)
    an.start(e["id"])
    an.thread.join(60)
    rep = an.report(e["id"])
    assert rep["status"] == "erreur" and "données absentes" in rep["error"]
    assert next(s for s in rep["steps"] if s["id"] == "testeur")["status"] == "échec"


def test_the_terminal_command(tmp_path, monkeypatch, market):
    lib = doc.Library(str(tmp_path / "lib"), env={})
    lib.add_text("Ma méthode", DOC)
    monkeypatch.setattr(vs, "load_market", lambda cache=None: (market.close, market.volume))
    out = []
    assert vs.cli(lib, "méthode", say=out.append) == 0
    assert any(x.startswith("✓ Le juge") for x in out) and any("Verdict : " in x for x in out)
    assert vs.cli(lib, "inconnue", say=out.append) == 1 and "Élément introuvable" in out[-2]
    monkeypatch.setattr(doc, "Library", lambda: lib)
    assert doc.main(["strategie", "inconnue"]) == 1


# ---------- Le Conseiller et le panneau ----------

def test_a_strategy_that_passes_becomes_a_proposal_you_decide(tmp_path):
    adv = _advisor(tmp_path, run=_run, editor=FakeEditor())
    eid = adv.lib.entries()[0]["id"]
    rep = {"id": eid, "name": "ma vidéo.mp4", "status": "fini",
           "spec": {"entree": [{"texte": "clôture au-dessus du plus haut des 20 jours précédents"}],
                    "sortie": [{"texte": "stop initial à 3 × la volatilité sous l'achat"}]},
           "verdict": {"code": "a_etudier", "texte": "À étudier : essai."}}
    p = adv.propose_strategy(rep)
    adv.review()                                                                # le diagnostic la garde
    props = {x["id"]: x for x in adv.view()["proposals"]}
    assert props[p["id"]]["kind"] == "stratégie" and props[p["id"]]["status"] == "nouvelle"
    assert not props[p["id"]]["fix"] and "research/" in props[p["id"]]["advice"]
    with pytest.raises(ValueError, match="étude reproductible"):
        adv.apply(p["id"])                                                      # jamais d'un bouton
    adv.dismiss(p["id"])
    adv.propose_strategy(rep)                                                   # revue : votre décision tient
    assert {x["id"]: x for x in adv.view()["proposals"]}[p["id"]]["status"] == "écartée"
    other = _advisor(tmp_path / "b", run=_run, editor=FakeEditor())            # analyse faite dans le terminal
    oid = other.lib.entries()[0]["id"]
    os.makedirs(os.path.join(other.lib.root, vs.DIR))
    autonomy.write_json(os.path.join(other.lib.root, vs.DIR, f"{oid}.json"), dict(rep, id=oid))
    other.review()
    assert any(x["kind"] == "stratégie" for x in other.view()["proposals"])


def test_the_panel_route_runs_the_agents_on_this_pc(tmp_path, market):
    app = _app(tmp_path)
    e = app.library.add_text("Stratégie", DOC)
    assert app.api("GET", "/api/atelier", {}, {})[1]["strategies"] is None    # pas d'agents : rien
    assert app.api("POST", "/api/atelier/strategie", {}, {"id": e["id"]})[0] == 400
    app.videos = vs.Analyzer(app.library, env={}, loader=lambda: (market.close, market.volume))
    code, r = app.api("POST", "/api/atelier/strategie", {}, {"id": e["id"]})
    assert code == 200 and r["ok"]
    app.videos.thread.join(120)
    code, view = app.api("GET", "/api/atelier", {}, {})
    assert code == 200 and view["strategies"]["items"][0]["status"] == "fini"
    assert view["notes"] == pat.NOTES and "aucune vidéo n'est téléchargée" in pat.NOTES[-1]
    assert app.api("POST", "/api/atelier/strategie", {}, {"id": "zz"})[0] == 400


# ---------- Les textes du panneau ont leur anglais ----------

# Mots qui font d'une partie variable une phrase française (i18n.js : FRENCH).
FRENCH = re.compile(r"[èêàùçôîûëïœ]|\b(?:le|les|des|du|une|et|est|sont|pour|dans|sur|avec|sans|pas|vous|votre"
                    r"|vos|aux|cette|ces|qui|elle|ou|par|plus|chaque|aucun|aucune|depuis|selon|jour|jours|été|être)\b",
                    re.I)


def _patterns(en):
    out = []
    for fr in en:
        if not re.search(r"\{\d+\}", fr):
            continue
        rx = "".join("(.*?)" if re.fullmatch(r"\{\d+\}", part) else re.escape(part)
                     for part in re.split(r"(\{\d+\})", fr))
        out.append((re.compile("^" + rx + "$", re.S), len(re.sub(r"\{\d+\}", "", fr))))
    return out


def test_every_text_of_the_agents_has_its_english(market, tmp_path):
    """Comme i18n.js : le texte exact, ou un modèle à trous ({0}) dont la
    partie fixe pèse au moins 20 % du texte, et 50 % quand une partie
    variable est une phrase française que le dictionnaire ne connaît pas."""
    en = load("en")
    pats = _patterns(en)

    def fits(rx, fixed, text):
        m = rx.match(text)
        raw = m and any(v.strip() not in en and FRENCH.search(v) for v in m.groups())
        return bool(m) and fixed >= 0.2 * len(text) and not (raw and fixed < 0.5 * len(text))

    def translated(text):
        return text in en or any(fits(rx, fixed, text) for rx, fixed in pats)
    texts = [lb for _k, lb in vs.STEPS] + [lb for _k, lb in vs.VERSIONS] + list(vs.NOTES) + list(pat.NOTES)
    texts += [vs.label({"type": k, "params": vs.checked(k, {}, {})[0]}) for k in vs.BRICKS]
    m = SimpleNamespace(periods=[("2018-2022", "", ""), ("depuis 2023", "", "")],
                        reference={"trendguard": {"2018-2022": _row(1.0), "depuis 2023": _row(1.0)},
                                   "trendguard_frais_doubles": {"2018-2022": _row(1.0), "depuis 2023": _row(1.0)}})
    spec = {"entree": [brick("cassure", jours=20)], "sortie": []}
    for res in (_results(2, 2, 2, 2), _results(0, 0, 0, 0), _results(2, 2, 2, 2, trades=3)):
        t = vs.judge(spec, res, m)["texte"]
        texts += [t, t.split(" :")[0]]
    t = vs.judge({"entree": [], "sortie": []}, None, None)["texte"]
    texts += [t, t.split(" :")[0]]
    _by, found, sig = read(EN + "[00:03:00] Je risque 5 % de mon capital par trade.\n[00:03:10] Pas de stop.")
    spec, dropped = vs.build_spec(vs.merge(found, []) + [brick("rsi_au_dessus", 9, jours=14, seuil=60)])
    w = {"distance_mediane": 1.0, "distance_serree": 1.0, "poids_median": 40.0, "poids_serre": 40.0}
    for a in vs.alerts(sig, spec, {"frais": w}):
        texts += [a["titre"], a["detail"]]
    texts += [d["raison"] for d in dropped] + [e["note"] for e in spec["sortie"] if e["note"]]
    found, sig = vs.extract(real_lines()[0])                                   # stop non traduit, stop serré affiché
    spec, _ = vs.build_spec(vs.merge(found, []))
    _f, said = vs.extract(vs.transcript_lines("[00:00:05] Je mets un petit stop, juste sous la mèche."))
    for a in vs.alerts(sig, spec, None) + vs.alerts(said, spec, None):
        texts += [a["titre"], a["detail"]]
    texts += [why for _rx, why in vs.LOOSE.values()] + [e["note"] for e in spec["sortie"] if e["note"]]
    lib = doc.Library(str(tmp_path / "lib"), env={})
    e = lib.add_text("Ma stratégie", DOC)
    an = vs.Analyzer(lib, ask=lambda system, text: {               # trois règles que le vérificateur écarte
        "entree": [{"type": "rsi_sous", "params": {}, "citation": "RSI"},
                   {"type": "moyenne_au_dessus", "params": {"jours": 200}, "citation": "la moyenne mobile 50 est"}],
        "sortie": [{"type": "sous_moyenne", "params": {}, "citation": "moyenne mobile"}]})
    an._market = market
    rep = an.analyze(e["id"])
    assert len(rep["ecartees"]) == 3
    texts += [x["label"] for x in rep["steps"]] + [x["detail"] for x in rep["steps"]] + rep["notes"]
    texts += [d["raison"] for d in rep["ecartees"]] + [x["texte"] for x in rep["spec"]["entree"] + rep["spec"]["sortie"]]
    missing = [t for t in texts if t and not translated(t)]
    assert not missing, missing
