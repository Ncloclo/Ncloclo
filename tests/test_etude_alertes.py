"""Les alertes d'une étude (trendguard/etude_alertes.py) : ce que la source
conseille, et ce qu'elle refuse. « Ne tradez jamais sans stop » n'est pas une
source qui trade sans stop : le 23/12/2026, 24 phrases sur 44 donnaient
l'alerte contraire. Banc écrit en trois fois ; à la dernière, sans rien
régler, 25 phrases sur 28 étaient bien lues."""

from collections import Counter

import pytest
from commun_etude import brick, read, real_lines

from trendguard import etude_alertes as alertes
from trendguard import etude_lecture as lecture
from trendguard import etude_regles as regles
from trendguard import etude_rejeu as rejeu

SAID = {                                             # signal attendu, et lui seul
    "levier": [
        "J'utilise un levier de 10.", "Avec un effet de levier x5 maximum.",
        "Pas plus de 5x de levier.", "Jamais plus de levier 3.", "I trade it with 10x leverage.",
        "Le levier permet de multiplier les gains.", "Un levier raisonnable, pas plus de 3 fois.",
        "Le trading avec effet de levier, je l'ai arrêté.",
        "On peut prendre un levier de 3 sur les contrats perpétuels.",
        "Leverage: 20x cross margin.", "You should not use more than 2x leverage.",
        "Le levier maximum que j'accepte est de 5.", "Utilisez un petit levier, x2 ou x3.",
        "Ouvrez une position avec un levier ×20.", "With 5x leverage a 20% move wipes you out.",
        "Je limite mon levier à 3.",
    ],
    "martingale": [
        "If it goes against you, double your position.", "Après une perte, je double ma mise.",
        "Je moyenne à la baisse.", "La méthode consiste à doubler la mise à chaque perte.",
        "Quand le trade va contre moi, je renforce ma position perdante.",
        "Averaging down is how accounts blow up.", "We average down every time price drops 5%.",
        "On double la taille après trois pertes.", "Double down when the price falls.",
        "Doubler sa position en perte, c'est la ruine assurée.",
        "La grille moyenne à la baisse automatiquement.",
    ],
    "sans_stop": [
        "Je trade sans stop loss.", "No stop loss, I just wait.",
        "Je n'ai pas besoin de stop, je surveille.",
        "Certains tradent sans stop, c'est une erreur.", "I don't use a stop.",
        "Il n'y a aucun stop dans cette méthode.", "Un trade sans stop est un pari.",
        "Trader sans stop, c'est conduire sans ceinture.",
        "There is no stop in this system, we exit on the signal.",
    ],
    "promesse": [
        "Gains garantis !", "Un taux de réussite de 95 %.", "Je vous garantis 10 % par mois.",
        "Cette méthode gagne à coup sûr.", "It works 98% of the time.",
        "Zéro risque, que des gains.", "Résultat garanti en 30 jours.",
        "Le taux de réussite atteint 92 %.",
        "Devenir riche rapidement, c'est possible avec cette méthode.",
    ],
    "stop_serre": [
        "Le stop loss est assez serré.", "Mon stop est très court, juste sous la bougie.",
        "Je place un petit stop sous le creux.", "A tight stop just below the wick.",
        "Avec un stop serré, on perd souvent mais peu.",
    ]
}
NOTHING = [                                          # refusé, nié ou sans rapport : aucun signal
    "Je n'utilise pas de levier et je risque 1 % de mon capital.", "Je trade sans levier.",
    "Aucun levier, jamais.", "N'utilisez jamais de levier.",
    "Je n'utilise jamais l'effet de levier.", "Évitez le levier quand vous débutez.",
    "Évitez d'utiliser un effet de levier.", "I never use leverage.", "No leverage, spot only.",
    "We trade without leverage.", "Avoid leverage at all costs.", "Don't use leverage.",
    "Je n'utilise pas de levier x10.", "Je ne fais jamais de martingale.", "Pas de martingale.",
    "Ne doublez jamais votre mise après une perte.", "Never double your position after a loss.",
    "N'utilisez pas la martingale.", "La martingale est à éviter.",
    "Ne moyennez jamais à la baisse.", "Ne tradez jamais sans stop.",
    "Je ne trade jamais sans stop loss.", "Never trade without a stop.",
    "Pas de trade sans stop loss.", "Pas de stop loss serré : laissez respirer la position.",
    "Rien n'est garanti.", "Aucune stratégie ne garantit un gain.",
    "Une stratégie sans risque, ça n'existe pas.", "Évitez les stops trop serrés.",
    "Ici on trade au comptant, donc pas de marge ni de levier.",
    "Je déconseille l'effet de levier aux débutants.",
    "Trading spot means there is no leverage involved.",
    "Sans effet de levier, la perte est limitée au capital.",
    "Je refuse la martingale, c'est du suicide.", "Surtout, ne faites pas de martingale !",
    "Ne renforcez jamais une position perdante.", "Never average down.",
    "Il ne faut jamais moyenner à la baisse.",
    "Toujours mettre un stop, jamais de trade sans stop.", "On n'entre pas sans stop loss.",
    "You must not trade without a stop loss.", "Personne ne peut vous garantir un résultat.",
    "Rien n'est sans risque.", "This is not a guaranteed profit.",
    "Les rendements passés ne garantissent pas les rendements futurs.",
    "Un stop trop court se fait toucher sans arrêt.", "N'utilisez pas de stop serré.",
    "Do not use tight stops.", "Le bot trade au comptant, sans marge et sans levier.",
    "Mon conseil : laissez tomber le levier.", "There is no need for leverage here.",
    "On n'a pas besoin de levier pour gagner.",
    "Si vous perdez, ne cherchez pas à vous refaire en doublant la mise.",
    "You never want to add to a losing trade.", "Aucun de mes trades ne se fait sans stop.",
    "Il est hors de question de trader sans stop.",
    "I always use a stop, never without a stop.", "Rien ne garantit que cela continuera.",
    "Le taux de réussite est de 45 %.", "No strategy can guarantee profits.",
    "Il n'y a pas d'argent facile en bourse.", "Je serre mon stop au maximum.",
    "On garde un stop large, jamais serré.", "Keep your stops wide, not tight.",
]
UNITS = [
    ("Je ne trade jamais en 5 minutes, c'est du bruit : je regarde la bougie journalière.", {"1d"}),
    ("Oubliez le graphique en 1 minute.", set()),
    ("Mon pas de temps : bougies de 5 minutes.", {"5m"}),
    ("Pas de temps : 5 minutes, sur le graphique.", {"5m"}),
    ("Je travaille sur des bougies de 15 minutes.", {"15m"}),
    ("No day trading, only daily candles.", {"1d"}),
    ("Évitez le scalping.", set()),
    ("Pas de scalping ici, on travaille en bougies de 4 heures.", {"4h"}),
    ("Le graphique de 4 heures donne la direction, celui de 5 minutes l'entrée.", {"4h", "5m"}),
]
RISKS = [
    ("Ne risquez jamais plus de 2 % du capital par trade.", [2.0]),
    ("Je n'utilise pas de levier et je risque 3 % du capital par trade.", [3.0]),
    ("Je ne risque pas 5 % de mon capital.", []),
    ("Risquer 10 % de son capital est une folie.", []),
]


def signals(text):
    return regles.extract(lecture.lines_of("[00:00:05] " + text))[1]


def warned(text):
    s = signals(text)
    lever = {"levier"} if s["levier_dit"] or any(x >= 2 for x in s["levier"]) else set()
    return lever | {k for k in SAID if k != "levier" and s[k]}


@pytest.mark.parametrize("kind", SAID)
def test_what_a_source_advises_is_signalled(kind):
    assert {t: warned(t) for t in SAID[kind] if warned(t) != {kind}} == {}


def test_what_a_source_refuses_is_not_signalled():
    assert {t: warned(t) for t in NOTHING if warned(t)} == {}


def test_a_time_unit_or_a_risk_set_aside_is_not_the_source_s():
    assert {t: set(signals(t)["unites"]) for t, want in UNITS if set(signals(t)["unites"]) != want} == {}
    assert {t: signals(t)["risque"] for t, want in RISKS if signals(t)["risque"] != want} == {}


def test_a_stop_said_shown_or_set_aside_by_the_video():
    found, sig = regles.extract(real_lines()[0])
    nothing, _ = rejeu.build_spec(regles.merge(found, []))                   # aucun achat : rien n'est testé, aucun stop ajouté
    assert {a["code"] for a in alertes.alerts(sig, nothing, None)} == {"stop_serre", "cadence"}
    spec, _ = rejeu.build_spec([brick("cassure", jours=20), *regles.merge(found, [])])
    al = {a["code"]: a for a in alertes.alerts(sig, spec, None)}
    assert set(al) == {"stop_non_traduit", "stop_serre", "cadence"}          # pas « la vidéo ne donne pas de stop »
    assert al["stop_non_traduit"]["preuve"] == "[00:12:24] « avec un stop loss assez serré »"
    assert "stop à 0,122 % du prix" in al["stop_serre"]["detail"] and "en mangent 328 %" in al["stop_serre"]["detail"]
    assert al["stop_serre"]["preuve"].startswith("[image 00:12:23, texte à l'écran]")
    assert spec["sortie"][0]["note"] == "ajouté : aucun stop de la source n'est testable (celui du bot)"
    _f, sig = regles.extract(lecture.lines_of("[00:00:05] Je mets un petit stop, juste sous la mèche."))
    al = {a["code"]: a for a in alertes.alerts(sig, spec, None)}
    assert al["stop_serre"]["detail"].startswith("La source dit de placer un stop serré")
    by, _found, sig = read("[00:00:05] Je ne mets jamais de stop serré, mon stop est à 8 % sous l'achat.")
    assert by["stop_pourcentage"]["params"] == {"pourcent": 8.0} and not sig["sans_stop"] and not sig["stop_serre"]
    assert not [a for a in alertes.alerts(sig, rejeu.build_spec(list(by.values()))[0], None) if a["code"].startswith("stop")]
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
    al = {a["code"]: a for a in alertes.alerts(sig, spec, None)}
    assert al["cadence"]["titre"] == "Cadence courte (5 min)" and "cadence_4h" not in al
    assert alertes.units_said(sig) == ["5m", "1h", "4h", "1d"]                   # la fiche et la carte : même ordre
    assert [alertes.unit_name(u) for u in ("5m", "4h", "1d", "1w", "intraday")] == ["5 min", "4 h", "1 jour", "1 semaine",
                                                                                   "intraday"]
    sig["unites"] = Counter({"1d": 5, "1h": 1})
    assert not {"cadence", "cadence_4h"} & {a["code"] for a in alertes.alerts(sig, spec, None)}


def test_alerts_for_a_tight_stop_and_a_high_risk():
    _by, found, sig = read("[00:00:05] Je risque 5 % de mon capital par trade.\n"
                           "[00:00:09] Mon stop est à 0,5 % sous l'entrée, en UT 4h.")
    spec, _ = rejeu.build_spec(regles.merge(found, []))
    assert spec["sortie"][0]["params"] == {"pourcent": 0.5}
    w = {"distance_mediane": 0.5, "distance_serree": 0.5, "poids_median": 80.0, "poids_serre": 80.0}
    al = {a["code"]: a for a in alertes.alerts(sig, spec, {"frais": w})}
    assert set(al) == {"risque", "stop_serre", "cadence_4h"}
    assert "mangent 80,0 %" in al["stop_serre"]["detail"] and "risque 5 % du capital" in al["risque"]["detail"]
