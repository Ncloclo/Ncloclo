"""Comprendre (trendguard/etude_regles.py) : les règles dites dans une source,
relevées par motifs et par le modèle local, puis vérifiées. Rien de ce que dit
la source ou le modèle n'est exécuté : une liste fermée de briques."""

from collections import Counter

from commun_etude import EN, FR, brick, kinds, read, real_lines

from trendguard import etude_lecture as lecture
from trendguard import etude_motifs as motifs
from trendguard import etude_regles as regles
from trendguard import etude_rejeu as rejeu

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
    spec, _dropped = rejeu.build_spec(regles.merge(found, []))
    codes = {a["code"] for a in rejeu.alerts(sig, spec, None)}
    assert codes == {"promesse", "martingale", "levier", "stop_absent", "cadence"}
    lev = next(a for a in rejeu.alerts(sig, spec, None) if a["code"] == "levier")
    assert "(×10)" in lev["detail"] and lev["preuve"].startswith("[00:02:00]")   # la citation à part
    assert sig["levier"] == [10.0]                                             # compté une fois


def test_numbers_in_words_and_the_role_of_each_sentence():
    by, _found, _sig = read("[00:00:05] J'achète à la cassure du plus haut des vingt derniers jours.\n"
                            "[00:00:09] Je vends quand le prix passe sous la moyenne mobile cinquante.\n"
                            "[00:00:12] Momentum sur 90 jours positif obligatoire.")
    assert by["cassure"]["params"] == {"jours": 20.0}
    assert by["sous_moyenne"]["params"] == {"jours": 50.0}                      # une vente
    assert by["momentum_positif"]["params"] == {"jours": 90.0}                  # phrase finie avant : un achat
    assert lecture.normalize("deux cents jours, cent cinquante, twenty-one") == "200 jours, 150, 21"
    assert motifs.role_of("je vends tout. puis la moyenne 50", 30) is None
    assert motifs.role_of("et la moyenne 50", 10, "j'achète la cassure") == "entree"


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
    found, _sig = regles.extract([lecture.Line("00:00:12", x.strip(), "vision") for x in VISION.splitlines() if x.strip()])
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
    lines = lecture.lines_of("[00:00:05] Pas de MACD dans cette méthode.")
    ok, why = regles.verify({"type": "macd_haussier", "params": {}, "citation": "MACD"}, lines,
                        [lecture.norm_of(x) for x in lines])
    assert ok is None and why.startswith("dite seulement à la forme négative")


def test_a_negation_covers_its_whole_list():
    """Essai du 22/12/2026 sur une vraie vidéo : les motifs lisaient une bande
    de Bollinger dans ce que le modèle de vision disait ne pas voir."""
    seen = ["- Pas de moyennes mobiles, RSI, MACD, bandes de Bollinger discernables.",
            "Aucun indicateur technique (MM, RSI, MACD, Bollinger…), aucune unité de temps, ni aucun point "
            "d’achat/stop/objectif n’est affiché."]
    found, _sig = regles.extract([lecture.Line("00:01:02", x, "vision") for x in seen])
    assert found == []
    assert kinds("Pas de moyennes mobiles, de RSI ou de bandes de Bollinger : j'achète la cassure des 20 jours.") == {
        "cassure": {"jours": 20.0}}
    assert kinds("Pas besoin d'indicateur compliqué, juste le RSI 2 sous 10.") == {
        "rsi_sous": {"jours": 2.0, "seuil": 10.0}}                           # « juste » : ce qui sert
    assert kinds("No indicators, no oscillators, just the 55-day breakout.") == {"cassure": {"jours": 55.0}}
    assert kinds("Je ne mets pas de stop et j'achète la cassure des 20 jours.") == {"cassure": {"jours": 20.0}}
    assert kinds("Je ne vends pas quand le RSI 14 dépasse 70.") == {}             # la vente elle-même niée
    guess = lecture.Line("00:01:02", "- Un histogramme bleu sous les bougies (peut-être RSI ou MACD, mais pas de label "
                    "ni réglages)", "vision")                                   # essai suivant : une supposition
    assert regles.extract([guess])[0] == []
    assert kinds("Maybe use the RSI 2 below 10, it probably helps.") == {}
    lines = lecture.lines_of("[00:00:05] On dirait un MACD, sans réglage lisible.")
    ok, why = regles.verify({"type": "macd_haussier", "params": {}, "citation": "MACD"}, lines,
                        [lecture.norm_of(x) for x in lines])
    assert ok is None and why == "dite seulement à la forme négative ou comme une supposition : écartée"


def test_what_the_vision_model_describes_is_a_rule_only_with_its_setting_and_its_use():
    """Essais du 22/12/2026 sur une vraie vidéo : « chandeliers japonais »
    lus comme un stop suiveur « Chandelier Exit », « celle du milieu » (une
    bande de volume) comme un retour à la moyenne, et des indicateurs que le
    modèle de vision nommait sans réglage comme des règles. Le 23/12/2026 :
    un indicateur affiché avec son réglage n'en est pas une non plus."""
    seen = lecture.Line("00:01:02", "- Écran droit : graphique en chandeliers japonais avec zones bleues/jaunes, et un "
                   "sous-graphique avec histogramme rouge/bleu. Une moyenne mobile, période non lisible.", "vision")
    assert regles.extract([seen])[0] == []
    assert kinds("Je regarde les chandeliers japonais en 4 heures, avec un stop sous le creux.") == {}
    assert kinds("Je sors avec un chandelier exit à 3 ATR.") == {"suiveur_volatilite": {"multiple": 3.0}}
    lines = [lecture.Line("00:01:02", "Une moyenne mobile est visible sur le graphique.", "vision")]
    ok, why = regles.verify({"type": "moyenne_au_dessus", "params": {"jours": 200.0}, "citation": "moyenne mobile"},
                        lines, [lecture.norm_of(x) for x in lines])
    assert ok is None and why == regles.WHY["vision"]
    average = {"type": "moyenne_au_dessus", "params": {"jours": 200.0}, "citation": "moyenne mobile"}
    for text, kept in (("Moyenne mobile 200 au-dessus du prix.", False), ("Prix au-dessus de la moyenne mobile 200.", False),
                       ("- ACHAT : prix au-dessus de la moyenne mobile 200", True)):
        lines = [lecture.Line("00:01:02", text, "vision")]
        ok, why = regles.verify(average, lines, [lecture.norm_of(x) for x in lines])
        assert (ok["dit"] == {"jours": True} and not why) if kept else (ok is None and why == regles.WHY["vision"])
    lines = lecture.lines_of("[00:09:55] Je prends les trois bandes de volume, avec celle du milieu "
                                "représentée par le POC.")
    ok, why = regles.verify({"type": "retour_moyenne", "params": {}, "citation": "celle du milieu"}, lines,
                        [lecture.norm_of(x) for x in lines])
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
    els, notes = regles.from_model(js)
    assert [e["type"] for e in els] == ["cassure", "rsi_sous"]
    assert els[0]["params"] == {"jours": 20.0} and els[1]["params"] == {}
    assert notes[0].startswith("règle hors de la liste testable : __import__") and len(notes) == 6
    assert regles.from_model({"entree": None}) == ([], [])
    els, notes = regles.from_model({"entree": [{"type": "cassure {jours}", "params": {"jours": 20}},
                                           {"type": "rsi_sous(x)", "params": {}}, {"type": "{cassure}"}]})
    assert [(e["type"], e["params"]) for e in els] == [("cassure", {"jours": 20.0}), ("rsi_sous", {})]
    assert notes == ["règle hors de la liste testable : {cassure}"]          # le gabarit recopié, pas plus


def test_the_checker_drops_invented_rules_and_numbers_never_said():
    lines = lecture.lines_of("[00:00:10] J'achète quand le prix casse le plus haut des 20 jours.\n"
                                "[00:01:00] Je vends sous le plus bas des 15 derniers jours.")
    norm = [lecture.norm_of(x) for x in lines]
    ok, why = regles.verify({"type": "rsi_sous", "params": {"jours": 14.0, "seuil": 30.0}, "citation": "RSI"}, lines, norm)
    assert ok is None and why.startswith("aucune trace dans la source")
    ok, _ = regles.verify({"type": "canal_bas", "params": {"jours": 12.0}, "citation": "plus bas"}, lines, norm)
    assert ok["params"] == {"jours": 10.0} and ok["dit"] == {"jours": False}    # 12 jamais dit : valeur usuelle
    ok, _ = regles.verify({"type": "canal_bas", "params": {"jours": 15.0}, "citation": "plus bas"}, lines, norm)
    assert ok["params"] == {"jours": 15.0} and ok["dit"] == {"jours": True}
    no, _ = regles.verify({"type": "canal_bas", "params": {"jours": 20.0}, "citation": "plus bas"}, lines, norm)
    assert no["dit"] == {"jours": False}                     # 20, dit dans la phrase d'avant (l'achat)
    assert ok["preuve"].startswith("[00:01:00]") and ok["par"] == "modèle local" and ok["moment"] == 60.0
    merged = regles.merge([brick("canal_bas", 1, jours=15)], [ok])
    assert len(merged) == 1 and merged[0]["par"] == "motifs et modèle local"


def test_the_checker_wants_the_right_side_and_the_patterns_reading():
    """Essai du 22/12/2026 avec le vrai modèle local : il avait ajouté « vente
    sous la moyenne 20 jours » (la vidéo ne parle de moyenne que pour
    acheter) et lu « la moyenne 50 au-dessus de la 200 » comme « le prix
    au-dessus de la moyenne 200 »."""
    _by, found, _sig = read(FR)
    lines = lecture.lines_of(FR)
    norm = [lecture.norm_of(x) for x in lines]
    ok, why = regles.verify({"type": "sous_moyenne", "params": {}, "citation": "moyenne mobile"}, lines, norm, found)
    assert ok is None and why.startswith("dite seulement pour l'autre sens")
    ok, why = regles.verify({"type": "moyenne_au_dessus", "params": {"jours": 200.0},
                         "citation": "la moyenne mobile 50 est au-dessus de la moyenne mobile 200"}, lines, norm, found)
    assert ok is None and why.startswith("la même phrase est lue autrement par les motifs")
    ok, _ = regles.verify({"type": "croisement_moyennes", "params": {"courte": 50.0, "longue": 200.0},
                       "citation": "moyenne mobile 50"}, lines, norm, found)
    assert ok["params"] == {"courte": 50.0, "longue": 200.0}   # deux moyennes face à face : un croisement
    ok, _ = regles.verify({"type": "stop_volatilite", "params": {"multiple": 2.0}, "citation": "stop loss"}, lines, norm,
                      found)
    assert ok["params"] == {"multiple": 2.0}           # « sous mon entrée » : un stop reste une vente
    two = lecture.lines_of("[00:00:05] J'achète au-dessus de la moyenne 200, je vends sous la moyenne 20.")
    ok, _ = regles.verify({"type": "sous_moyenne", "params": {"jours": 20.0}, "citation": "sous la moyenne 20"}, two,
                      [lecture.norm_of(x) for x in two])
    assert ok["params"] == {"jours": 20.0}             # la seconde moyenne de la phrase est bien une vente


def test_what_a_real_video_taught_the_checker():
    """Le vérificateur avait gardé « vente après 3 jours » (« 2 à 3 bougies
    d'indécision ») et « stop à 5,24 × la volatilité » (l'outil de position
    du graphique : « Stop: 5,24 (0,122 %) », un écart de prix)."""
    lines, norm = real_lines()

    def check(kind, citation="", **params):
        return regles.verify({"type": kind, "params": params, "citation": citation}, lines, norm)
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
    # Un nombre d'une autre phrase n'est pas « dit » ; un ratio cité sans nombre
    # ni emploi n'est pas une règle.
    for said, kept in (("Je vends sur un bon ratio", True), ("Alors je suis sur un ratio", False)):
        alone = lecture.lines_of(f"[00:19:12] de 3.\n[00:19:13] {said}")
        ok, why = regles.verify({"type": "objectif_r", "params": {"multiple": 3.0}, "citation": "ratio"}, alone,
                                [lecture.norm_of(x) for x in alone])
        if kept:
            assert ok["dit"] == {"multiple": False} and ok["preuve"] == f"[00:19:13] « {said} »"
        else:
            assert ok is None and why == "indicateur cité sans dire quand agir : écartée"
    # « Breakout structure, c'est une cassure de structure » définit ; « dans le
    # cas d'un achat […] avant une cassure » s'en sert.
    ok, _ = check("cassure", "observer les sommets et les creux", jours=20.0)
    assert ok["preuve"].startswith("[00:17:29]") and ok["dit"] == {"jours": False}
    ok, _ = check("cassure", "avant une cassure", jours=20.0)                 # la phrase coupée, en entier
    assert ok["preuve"] == ("[00:17:29] « je veux rechercher … un MSS haussier … avant une cassure … d'un sommet … "
                            "court terme significatif. »")
    alone = lecture.lines_of("[00:03:13] je vais simplement observer les sommets et les creux.")
    ok, why = regles.verify({"type": "cassure", "params": {}, "citation": ""}, alone, [lecture.norm_of(x) for x in alone])
    assert ok is None and why.startswith("sommets ou résistances dits sans cassure")
    for text, kind in (("Je vends au bout de 10 jours.", "duree"), ("Je garde la position 15 jours puis je sors.", "duree"),
                       ("Mon stop loss est à 2 ATR sous l'entrée.", "stop_volatilite"),
                       ("Mon stop est à 8 % sous l'achat.", "stop_pourcentage"),
                       ("Je prends mes profits à +25 %.", "objectif_pourcentage")):
        one = lecture.lines_of("[00:00:05] " + text)
        ok, why = regles.verify({"type": kind, "params": {}, "citation": ""}, one, [lecture.norm_of(x) for x in one])
        assert ok is not None, (text, why)


def test_an_objective_said_over_several_lines():
    """Whisper coupe les phrases : « Alors je suis sur un ratio » /
    « théorique » / « de 1 pour 3. ». Le modèle local ne l'a relevé qu'à un
    essai sur deux, et la lecture sur deux lignes ne suffisait pas."""
    found, _sig = regles.extract(real_lines()[0])
    assert [(f["type"], f["params"], f["preuve"]) for f in found] == [
        ("objectif_r", {"multiple": 3.0}, "[00:19:13] « Alors je suis sur un ratio … théorique … de 1 pour 3. »")]

    def split(*parts):
        text = "\n".join(f"[00:00:{5 + 2 * k:02d}] {x}" for k, x in enumerate(parts))
        f, _s = regles.extract(lecture.lines_of(text))
        return [(x["type"], x["params"], x["preuve"]) for x in f]
    assert split("Je ne vise pas un ratio", "de 1 pour 5.") == []                         # nié
    assert split("Mon ratio de 1 pour 2", "puis je sors.") == [
        ("objectif_r", {"multiple": 2.0}, "[00:00:05] « Mon ratio de 1 pour 2 »")]           # une fois, sa ligne
    assert split("Mon ratio est bon.", "De 1 pour 3 sur ce trade.") == []                 # deux phrases
    assert split("Mon ratio", "est", "de 1 pour 4.") == [
        ("objectif_r", {"multiple": 4.0}, "[00:00:05] « Mon ratio … est … de 1 pour 4. »")]
    assert split("Mon ratio", "en général,", "très souvent", "de 1 pour 4.") == []        # trop loin


def test_a_stop_said_shown_or_set_aside_by_the_video():
    found, sig = regles.extract(real_lines()[0])
    spec, _ = rejeu.build_spec(regles.merge(found, []))
    al = {a["code"]: a for a in rejeu.alerts(sig, spec, None)}
    assert set(al) == {"stop_non_traduit", "stop_serre", "cadence"}          # pas « la vidéo ne donne pas de stop »
    assert al["stop_non_traduit"]["preuve"] == "[00:12:24] « avec un stop loss assez serré »"
    assert "stop à 0,122 % du prix" in al["stop_serre"]["detail"] and "en mangent 328 %" in al["stop_serre"]["detail"]
    assert al["stop_serre"]["preuve"].startswith("[image 00:12:23, texte à l'écran]")
    assert spec["sortie"][0]["note"] == "ajouté : aucun stop de la source n'est testable (celui du bot)"
    _f, sig = regles.extract(lecture.lines_of("[00:00:05] Je mets un petit stop, juste sous la mèche."))
    al = {a["code"]: a for a in rejeu.alerts(sig, spec, None)}
    assert al["stop_serre"]["detail"].startswith("La source dit de placer un stop serré")
    by, _found, sig = read("[00:00:05] Je ne mets jamais de stop serré, mon stop est à 8 % sous l'achat.")
    assert by["stop_pourcentage"]["params"] == {"pourcent": 8.0} and not sig["sans_stop"] and not sig["stop_serre"]
    assert not [a for a in rejeu.alerts(sig, rejeu.build_spec(list(by.values()))[0], None) if a["code"].startswith("stop")]
    _by, _found, sig = read("[00:00:05] Je ne mets pas de stop loss à 2 %, je mets un stop suiveur à 10 %.")
    assert not sig["sans_stop"]                                                 # un stop précis nié, pas tout stop
    for text in ("Pas de stop.", "Pas de stop loss, jamais.", "I never use a stop."):
        assert read("[00:00:05] " + text)[2]["sans_stop"], text
    assert not read("[00:00:05] La chasse aux stops des acheteurs.")[2]["stop_dit"]


def test_a_tie_between_time_units_warns_about_the_shortest():
    """Vraie vidéo, 7ᵉ passage : 4 h, 1 h et 5 min dits deux fois chacun (la
    direction en 4 h, les entrées en 5 min) ; l'alerte suivait l'ordre de
    lecture et disait « Cadence 4h »."""
    _f, sig = regles.extract([])
    spec, _ = rejeu.build_spec([brick("cassure", 0, jours=20)])
    sig["unites"] = Counter({"1d": 1, "4h": 2, "1h": 2, "5m": 2})
    al = {a["code"]: a for a in rejeu.alerts(sig, spec, None)}
    assert al["cadence"]["titre"] == "Cadence courte (5 min)" and "cadence_4h" not in al
    assert regles.units_said(sig) == ["5m", "1h", "4h", "1d"]                   # la fiche et la carte : même ordre
    assert [regles.unit_name(u) for u in ("5m", "4h", "1d", "1w", "intraday")] == ["5 min", "4 h", "1 jour", "1 semaine",
                                                                                   "intraday"]
    sig["unites"] = Counter({"1d": 5, "1h": 1})
    assert not {"cadence", "cadence_4h"} & {a["code"] for a in rejeu.alerts(sig, spec, None)}


def test_the_checker_refuses_a_named_indicator_and_a_forbidden_condition():
    """Le modèle local peut bâtir une règle sur un simple nom, ou à l'envers
    d'une interdiction : la phrase doit s'en servir."""
    def check(text, kind, **params):
        lines = lecture.lines_of(text)
        norm = [lecture.norm_of(x) for x in lines]
        found, _sig = regles.extract(lines)
        return regles.verify({"type": kind, "params": params, "citation": text}, lines, norm, found)
    named = "indicateur cité sans dire quand agir : écartée"
    assert check("Nos outils : RSI, MACD, moyennes mobiles.", "macd_haussier") == (None, named)
    assert check("Le stop suiveur est un ordre à la vente.", "suiveur_volatilite", multiple=3)[0] is None
    ok, why = check("Évitez d'acheter quand le RSI est au-dessus de 70.", "rsi_au_dessus", jours=14, seuil=70)
    assert ok is None and why.startswith("dite seulement à la forme négative")
    ok, _ = check("N'achetez jamais sous la moyenne mobile 200.", "moyenne_au_dessus", jours=200)
    assert ok["params"] == {"jours": 200.0}                                    # lue ainsi par les motifs aussi
    ok, _ = check("J'achète quand le MACD devient haussier.", "macd_haussier")
    assert ok["type"] == "macd_haussier" and not any(ok["dit"].values())
