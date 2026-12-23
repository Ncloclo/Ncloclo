"""Banc de phrases (trendguard/etude_regles.py) : ce qu'une personne attentive
lirait dans chacune, écrit avant de régler les motifs (23/12/2026). Une règle
manquée est un oubli ; une règle lue dans la seconde liste est un contresens,
plus grave : la stratégie testée ne serait plus celle de la source."""

import pytest
from commun_etude import found_in

J, S = "jours", "seuil"
RULES = [
    # Achat, en français.
    ("J'achète dès que le cours clôture au-dessus du plus haut des 55 derniers jours.", {"cassure": {J: 55}}),
    ("On entre à la cassure du plus haut de 20 séances.", {"cassure": {J: 20}}),
    ("Achat sur cassure du canal de Donchian 20.", {"cassure": {J: 20}}),
    ("J'achète quand le prix dépasse son sommet des 4 dernières semaines.", {"cassure": {J: 28}}),
    ("Le signal d'achat : une clôture au-dessus de la moyenne mobile 200.", {"moyenne_au_dessus": {J: 200}}),
    ("J'entre uniquement si le prix est au-dessus de la MM200.", {"moyenne_au_dessus": {J: 200}}),
    ("N'achetez jamais quand le prix est sous la moyenne mobile 200.", {"moyenne_au_dessus": {J: 200}}),
    ("Achetez quand la moyenne mobile 20 croise à la hausse la moyenne mobile 50.",
     {"croisement_moyennes": {"courte": 20, "longue": 50}}),
    ("J'achète lorsque la MM50 passe au-dessus de la MM200.", {"croisement_moyennes": {"courte": 50, "longue": 200}}),
    ("Acheter au golden cross.", {"croisement_moyennes": {}}),
    ("J'achète quand le RSI descend sous 30.", {"rsi_sous": {S: 30}}),
    ("J'achète quand le RSI 2 jours est inférieur à 10.", {"rsi_sous": {J: 2, S: 10}}),
    ("Achat lorsque le RSI est en zone de survente.", {"rsi_sous": {}}),
    ("J'entre quand le RSI repasse au-dessus de 50.", {"rsi_au_dessus": {S: 50}}),
    ("J'achète quand le prix touche la bande de Bollinger basse.", {"bollinger_basse": {}}),
    ("Achat quand le prix sort par le haut des bandes de Bollinger (20, 2).",
     {"bollinger_haute": {J: 20, "ecarts": 2}}),
    ("J'achète quand le MACD croise sa ligne de signal à la hausse.", {"macd_haussier": {}}),
    ("Achat si le MACD (12, 26, 9) est au-dessus de sa ligne de signal.",
     {"macd_haussier": {"rapide": 12, "lente": 26, "signal": 9}}),
    ("J'achète les cryptos dont la performance sur 90 jours est positive.", {"momentum_positif": {J: 90}}),
    ("Je n'achète que si le momentum sur 3 mois est positif.", {"momentum_positif": {J: 90}}),
    # Vente, en français.
    ("Mon stop loss est à 5 % sous le prix d'achat.", {"stop_pourcentage": {"pourcent": 5}}),
    ("Je place toujours un stop à 2 ATR.", {"stop_volatilite": {"multiple": 2}}),
    ("Le stop initial est placé à 3 fois la volatilité.", {"stop_volatilite": {"multiple": 3}}),
    ("Ensuite je remonte mon stop suiveur à 10 % du plus haut.", {"suiveur_pourcentage": {"pourcent": 10}}),
    ("J'utilise un stop suiveur à 3 ATR.", {"suiveur_volatilite": {"multiple": 3}}),
    ("Je laisse courir mes gains avec un stop suiveur.", {"suiveur_volatilite": {}}),
    ("Mon objectif est à 15 %.", {"objectif_pourcentage": {"pourcent": 15}}),
    ("Je prends mes bénéfices à +20 %.", {"objectif_pourcentage": {"pourcent": 20}}),
    ("Take profit à 2R.", {"objectif_r": {"multiple": 2}}),
    ("Je vise un ratio risque/rendement de 1 pour 3.", {"objectif_r": {"multiple": 3}}),
    ("Je vends quand le prix clôture sous la moyenne mobile 20.", {"sous_moyenne": {J: 20}}),
    ("Je sors dès que le cours repasse au-dessus de la moyenne mobile 5.", {"retour_moyenne": {J: 5}}),
    ("Sortie sous le plus bas des 10 derniers jours.", {"canal_bas": {J: 10}}),
    ("Je coupe ma position si le cours casse le plus bas de 20 jours.", {"canal_bas": {J: 20}}),
    ("Je vends lorsque la moyenne 50 repasse sous la moyenne 200.",
     {"croisement_inverse": {"courte": 50, "longue": 200}}),
    ("Vente quand le RSI dépasse 70.", {"rsi_sortie": {S: 70}}),
    ("Je vends quand le MACD passe sous sa ligne de signal.", {"macd_baissier": {}}),
    ("Je sors au bout de 10 jours si rien ne s'est passé.", {"duree": {J: 10}}),
    ("Vente après 5 jours.", {"duree": {J: 5}}),
    ("Je garde la position pendant 20 jours maximum.", {"duree": {J: 20}}),
    # Anglais.
    ("Buy when price breaks above the 20-day high.", {"cassure": {J: 20}}),
    ("Go long on a 55 day breakout.", {"cassure": {J: 55}}),
    ("Buy a new 52-week high.", {"cassure": {J: 364}}),
    ("Enter long when the 50-day moving average crosses above the 200-day moving average.",
     {"croisement_moyennes": {"courte": 50, "longue": 200}}),
    ("When the 50 period simple moving average (SMA) crosses over the 100 period SMA, go long when the market opens.",
     {"croisement_moyennes": {"courte": 50, "longue": 100}}),
    ("We buy only if price is above the 200 EMA.", {"moyenne_au_dessus": {J: 200}}),
    ("Never buy below the 200-day moving average.", {"moyenne_au_dessus": {J: 200}}),
    ("Buy when RSI(14) is below 30.", {"rsi_sous": {J: 14, S: 30}}),
    ("Buy when the RSI is oversold.", {"rsi_sous": {}}),
    ("Buy when price closes below the lower Bollinger Band.", {"bollinger_basse": {}}),
    ("Enter on a close above the upper Bollinger Band (20, 2).", {"bollinger_haute": {J: 20, "ecarts": 2}}),
    ("Buy when the MACD line crosses above the signal line.", {"macd_haussier": {}}),
    ("Buy if the 12-month return is positive.", {"momentum_positif": {J: 360}}),
    ("Place your stop loss 2% below entry.", {"stop_pourcentage": {"pourcent": 2}}),
    ("I use a 2% stop loss.", {"stop_pourcentage": {"pourcent": 2}}),
    ("Stop loss at 1.5 ATR.", {"stop_volatilite": {"multiple": 1.5}}),
    ("Use a 3 ATR trailing stop.", {"suiveur_volatilite": {"multiple": 3}}),
    ("Use a 10% trailing stop.", {"suiveur_pourcentage": {"pourcent": 10}}),
    ("Take profit at 5%.", {"objectif_pourcentage": {"pourcent": 5}}),
    ("My target is 3 times my risk.", {"objectif_r": {"multiple": 3}}),
    ("Risk reward ratio of 1:2.", {"objectif_r": {"multiple": 2}}),
    ("Sell when price closes below the 20-day moving average.", {"sous_moyenne": {J: 20}}),
    ("Exit when the close drops below the 10-day low.", {"canal_bas": {J: 10}}),
    ("Exit when RSI goes above 70.", {"rsi_sortie": {S: 70}}),
    ("Sell after 10 days.", {"duree": {J: 10}}),
    ("Hold for 5 days.", {"duree": {J: 5}}),
    ("Exit when the 50 SMA crosses below the 200 SMA.", {"croisement_inverse": {"courte": 50, "longue": 200}}),
    ("Sell when the MACD crosses below its signal line.", {"macd_baissier": {}}),
    # Deux règles dans une phrase ; une vente dite par un renvoi à l'achat.
    ("J'achète quand le RSI passe sous 30 et je vends quand il dépasse 70.", {"rsi_sous": {S: 30}, "rsi_sortie": {S: 70}}),
    ("RSI 14 : achat sous 30, vente au-dessus de 70.", {"rsi_sous": {J: 14, S: 30}, "rsi_sortie": {J: 14, S: 70}}),
    ("Buy when RSI < 30, sell when RSI > 70.", {"rsi_sous": {S: 30}, "rsi_sortie": {S: 70}}),
    ("J'achète quand la MM20 croise au-dessus de la MM50 et je vends quand elle repasse en dessous.",
     {"croisement_moyennes": {"courte": 20, "longue": 50}, "croisement_inverse": {"courte": 20, "longue": 50}}),
    ("Buy when the MACD crosses above its signal line and sell on the opposite signal.",
     {"macd_haussier": {}, "macd_baissier": {}}),
    ("J'achète au-dessus de la moyenne mobile 200 et je vends quand le prix repasse en dessous.",
     {"moyenne_au_dessus": {J: 200}, "sous_moyenne": {J: 200}}),
    ("[00:00:05] J'achète quand la EMA 9 croise la EMA 21\n[00:00:08] et je vends au signal inverse.",
     {"croisement_moyennes": {"courte": 9, "longue": 21}, "croisement_inverse": {"courte": 9, "longue": 21}}),
    ("Mon stop est à 8 %, mon objectif à 24 %.",
     {"stop_pourcentage": {"pourcent": 8}, "objectif_pourcentage": {"pourcent": 24}}),
    ("Stop 5 %, objectif 15 %.", {"stop_pourcentage": {"pourcent": 5}, "objectif_pourcentage": {"pourcent": 15}}),
    ("Stop loss: 3%, take profit: 9%", {"stop_pourcentage": {"pourcent": 3}, "objectif_pourcentage": {"pourcent": 9}}),
    ("Entrée : clôture > plus haut 20 jours ; sortie : clôture < plus bas 10 jours.",
     {"cassure": {J: 20}, "canal_bas": {J: 10}}),
    # D'autres tournures.
    ("Je vends à +10 %.", {"objectif_pourcentage": {"pourcent": 10}}),
    ("Sell when the trade is up 10%.", {"objectif_pourcentage": {"pourcent": 10}}),
    ("On achète quand le prix est au-dessus de la moyenne mobile exponentielle à 20 périodes.",
     {"moyenne_au_dessus": {J: 20}}),
    ("Le prix doit être au-dessus de la EMA 200 avant d'acheter.", {"moyenne_au_dessus": {J: 200}}),
    ("Quand la EMA 9 coupe la EMA 21 vers le haut, j'achète.", {"croisement_moyennes": {"courte": 9, "longue": 21}}),
    ("Quand la moyenne rapide (10) passe au-dessus de la moyenne lente (30), on achète.",
     {"croisement_moyennes": {"courte": 10, "longue": 30}}),
    ("Acheter quand le cours franchit sa moyenne à 50 jours.", {"moyenne_au_dessus": {J: 50}}),
    ("Buy the breakout of the last 20 candles.", {"cassure": {J: 20}}),
    ("J'attends la clôture au-dessus de la résistance des 30 derniers jours pour acheter.", {"cassure": {J: 30}}),
    ("Je vends la moitié à 2R et je laisse courir le reste.", {"objectif_r": {"multiple": 2}}),
    ("Stop-loss : 1,5 x ATR(14)", {"stop_volatilite": {"multiple": 1.5}}),
    ("Le stop loss se place sous le plus bas des 10 derniers jours.", {"canal_bas": {J: 10}}),
    ("Exit when price crosses back below the 50-day moving average.", {"sous_moyenne": {J: 50}}),
    ("Trail your stop 2 ATR below the highest high.", {"suiveur_volatilite": {"multiple": 2}}),
    ("The golden cross is a buy signal.", {"croisement_moyennes": {}}),
    ("When the MACD crosses above its signal line, buy.", {"macd_haussier": {}}),
    # Ce que rend un tableau, une liste, une image.
    ("[page 1]\nConditions d'achat\n• RSI 14 sous 30\n• prix au-dessus de la moyenne 200",
     {"rsi_sous": {J: 14, S: 30}, "moyenne_au_dessus": {J: 200}}),
    ("[page 1]\nSortie\n• stop suiveur\n• RSI 14 au-dessus de 80", {"suiveur_volatilite": {}, "rsi_sortie": {S: 80}}),
    ("[feuille 1]\nIndicateur\tAchat\tVente\nMACD\thaussier\tbaissier", {"macd_haussier": {}, "macd_baissier": {}}),
    ("[texte lu dans l'image]\nACHAT\tRSI14 sous30\nSTOP 2xATR", {"rsi_sous": {J: 14, S: 30}, "stop_volatilite": {"multiple": 2}}),
]
NOTHING = [
    # Un indicateur nommé n'est pas une règle.
    "MACD", "Bollinger Bands ;", "Trailing stop", "│   ├── trailing.py", "Trailing Stop Engine", "RSI, MACD, moyennes mobiles",
    "Bollinger distance to mean", "J'utilise le RSI et le MACD.", "Je vais vous expliquer le MACD.", "Golden cross",
    "On achète avec les bandes de Bollinger.", "Vous connaissez tous le RSI et la zone de survente.",
    "Structure de prix, moyennes mobiles, momentum (RSI, MACD), volumes, supports et résistances.",
    # Une définition, de l'histoire, une nouvelle.
    "Le stop suiveur (ou trailing stop) est un ordre à seuil de déclenchement à la vente qui se réajuste.",
    "Trailing stop is a popular strategy by which the investor will sell the asset after a drawdown.",
    "Le but du stop suiveur est de suivre la hausse d'une valeur.",
    "Le RSI mesure la vitesse des mouvements de prix.", "Le MACD est un indicateur très utilisé pour acheter.",
    "Le golden cross est un signal que tout le monde regarde.", "Quand le MACD est haussier, le marché monte souvent.",
    "Le MACD a été inventé par Gerald Appel dans les années 1970.",
    "Le bitcoin a atteint son plus haut depuis 20 jours.",
    "Bitcoin hit a new 20-day high yesterday.",
    "Le bitcoin affiche une hausse de 10 % sur 7 jours.",
    "Le rendement sur 30 jours est de 5 %.",
    "En 2020, le bitcoin a gagné 300 % en 12 mois.",
    # Un objectif qui n'est pas une vente.
    "text target_volatility = 10 %", "Target RC = 10 %", "Target = 20 %",
    "Un objectif de rendement de 1 % par mois est irréaliste.",
    "Mon objectif est de gagner 10 % par an.",
    "Abonnez-vous, objectif 10 000 abonnés !",
    "Objectif : comprendre le RSI en 14 minutes.",
    # Le contraire d'une règle.
    "Je n'utilise pas le RSI.", "Évitez d'acheter quand le RSI est au-dessus de 70.",
    "Never buy when the RSI is above 70.", "Ne vendez pas quand le RSI dépasse 70.",
    "Un stop à 2 % est trop serré.", "A 2% stop loss is too tight.",
    # Des mots qui se ressemblent.
    "Vendredi, le marché ferme après 5 jours de hausse.", "Attendez 3 bougies de confirmation.",
    "On se retrouve vendredi après 5 jours de pause.", "Sell in May and go away.", "Buy the dip.",
    "La réunion est fermée après 3 semaines de travaux.",
    "Si vous aviez acheté il y a 20 jours, vous auriez gagné 15 %.",
]


@pytest.mark.parametrize("phrase, wanted", RULES, ids=[p[:60] for p, _w in RULES])
def test_a_rule_is_read(phrase, wanted):
    got = found_in(phrase)
    assert set(got) == set(wanted), got
    for kind, params in wanted.items():
        assert {k: got[kind]["params"][k] for k in params} == params, got[kind]
        assert all(got[kind]["dit"][k] for k in params)                 # chaque nombre attendu est dit


@pytest.mark.parametrize("phrase", NOTHING, ids=[p[:60] for p in NOTHING])
def test_nothing_is_read_where_no_rule_is_said(phrase):
    assert found_in(phrase) == {}
