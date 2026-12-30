# Techniques d'achat et de vente, section par section : protocole

Écrit le 30/12/2026 à 08:30 UTC, avant toute mesure, et publié tel quel. Rien
ici ne change après avoir vu un résultat ; les deux précisions de la fin sont
datées. Les résultats : [TECHNIQUES.md](TECHNIQUES.md).

## La question

Pour chacune des six sections, quelles techniques connues d'achat et de vente
gagnent de l'argent après frais, sur des époques où elles n'ont pas été
choisies, et font-elles mieux que la règle gelée du bot ?

## Les données

- Hors cryptos : 478 marchés de Yahoo depuis 1999 (ouverture, plus haut, plus
  bas, clôture ; divisions d'actions comprises, dividendes et intérêts non
  comptés). Décision à la clôture, exécution à l'ouverture suivante de cette
  place.
- Cryptos : clôtures de Binance depuis 2017 ; le marché ne ferme pas,
  l'exécution se fait à la clôture.
- Coût de chaque ordre : celui de l'accès retenu (acces.py), écart compris. Une
  valeur sans accès connu n'est pas éprouvée : personne ne pourrait suivre la
  technique.
- Matières premières (décidé à 08:55 UTC, avant toute vérification) : le
  contrat, puis le fonds que l'on achète dès qu'il existe. Le fonds perd ce que
  coûte de renouveler le contrat : 25 % par an pour le gaz, 10 % pour le blé.
- Devises (idem) : lire turque, rand, peso mexicain et forint écartés. Leurs
  taux sont si hauts que tenir la position coûterait chaque nuit plus que la
  tendance ne rapporte, et aucun historique gratuit ne le compte.
- Ni dividendes, ni intérêts, ni rémunération de l'argent qui attend : les deux
  se compensent à peu près.
- Limite : les actions d'aujourd'hui sont des survivantes. Tout y paraît
  meilleur ; l'épreuve du hasard, faite sur les mêmes actions, a le même biais.

## Trois époques

| | Hors cryptos | Cryptos |
| --- | --- | --- |
| Recherche (on y choisit) | 2000 → 2017 | 2018-2022, une crypto sur deux |
| Vérification 1 | 2018 → 2022 | 2018-2022, l'autre moitié |
| Vérification 2 | 2023 → aujourd'hui | 2023 → aujourd'hui, toutes |

## Les techniques

Dix-huit façons d'acheter, chacune avec les nombres de sa source et sa propre
vente ; six autres façons de vendre. Aucun nombre n'est réglé. La règle gelée du
bot est mesurée à côté, dans chaque section.

Argent d'une section : une poche ; 1 % risqué jusqu'au stop de départ (3 × la
volatilité du bot, le même pour toutes, jugé à la clôture), 8 positions, 25 %
par position, 6 % de risque cumulé, jamais de levier ; 250 séances d'historique
au moins, et pour une crypto 5 millions de dollars échangés par jour, comme le
bot.

Acheter (C : clôture ; mensuel : décidé à la première séance du mois) :

| Technique | Achat | Vente propre | Source |
| --- | --- | --- | --- |
| tortues55 | C > plus haut de 55 séances | C < plus bas de 20 | Tortues, système 2 (Faith) |
| tortues20 | C > plus haut de 20 | C < plus bas de 10 | Tortues, système 1 |
| momentum12 | mensuel, C > C il y a 252 séances | mensuel, C <= | Moskowitz, Ooi, Pedersen 2012 |
| moyenne200 | mensuel, C > moyenne 200 | mensuel, C <= | Faber 2007 |
| croix50_200 | la moyenne 50 passe au-dessus de la 200 | elle repasse dessous | Brock, Lakonishok, LeBaron 1992 |
| trois_vitesses | mensuel, hausse sur 2 au moins de 21, 63, 252 | mensuel, 1 au plus | Hurst, Ooi, Pedersen 2017 |
| macd | MACD 12-26 passe au-dessus de son signal 9, au-dessus de zéro | il repasse dessous | Appel |
| keltner | C passe au-dessus de moyenne exp. 20 + 2 × volatilité | C < moyenne exp. 20 | Keltner |
| resserrement | bandes de Bollinger au plus étroit de 125 séances dans les 10 dernières, C > bande haute | C < moyenne 20 | Bollinger 2001 |
| rsi2 | RSI 2 < 10 et C > moyenne 200 | C > moyenne 5 | Connors, Alvarez 2008 |
| repli20 | C repasse au-dessus de la moyenne 20, moyenne 50 > 200 | stop suiveur 5 × volatilité | Connors, Raschke 1995 |
| force_relative | mensuel, hausse de 12 mois sauf le dernier : tiers de tête, et positive | mensuel, hors moitié de tête ou négative | Jegadeesh, Titman 1993 ; Antonacci 2014 |
| sommet52 | mensuel, tiers le plus près du plus haut de 252 séances | mensuel, hors moitié de tête | George, Hwang 2004 |
| calme | mensuel, tiers le moins volatil et C > moyenne 200 | mensuel, hors moitié ou C <= moyenne 200 | Blitz, van Vliet 2007 |
| retournement5 | hebdomadaire, tiers le plus baissier sur 5 séances et C > moyenne 200 | 5 séances | Lehmann 1990 ; Jegadeesh 1990 |
| valeur5ans | mensuel, tiers le plus bas sur 5 ans sauf la dernière année | mensuel, hors moitié | De Bondt, Thaler 1985 |
| fin_de_mois | l'avant-dernier jour ouvré du mois | la 3e séance du mois | Lakonishok, Smidt 1988 ; McConnell, Xu 2008 |
| halloween | fin octobre | fin avril | Bouman, Jacobsen 2002 |

Vendre autrement : stop suiveur 5 × la volatilité (le bot) ; chandelier 3 ×
(LeBeau) ; plus bas de 20 séances ; moyenne 50 ; objectif de 2 fois le risque ;
20 séances.

## Étape 1 : la recherche

Sur l'époque de recherche seulement : les dix-huit avec leur vente ; puis les
trois meilleures (rapport de Sharpe, 60 trades au moins) avec chacune des six
autres ventes. Trois couples au plus par section passent à la suite : les
meilleurs, un seul par façon d'acheter. Un couple qui perd (gain moyen ≤ 0) ne
passe jamais.

## Étape 2 : la vérification, une seule fois

Un couple est « retenu » s'il réussit tout :

1. trades : 30 au moins dans chaque époque de vérification ;
2. gain : R moyen positif dans les trois époques, et gain quotidien de la poche
   au-delà de sa marge sur les deux vérifications réunies (rapport de Sharpe ×
   racine des années > 1,64 : les trades simultanés se ressemblent, leur nombre
   tromperait) ;
3. frais doublés : R moyen encore positif dans les deux vérifications ;
4. un jour de retard de plus : idem ;
5. voisins : chaque nombre × 0,8 et × 1,25 : R moyen positif sur les
   vérifications réunies, pour tous ;
6. sans son meilleur marché : R moyen encore positif sur les vérifications
   réunies ;
7. moitiés : sur 200 partages au sort des marchés en deux, R moyen positif dans
   90 % des moitiés ;
8. hasard : mêmes ventes, mêmes marchés, achats décalés au sort dans le temps
   (200 fois) : le couple fait mieux que 95 % d'entre eux (rapport de Sharpe,
   vérifications réunies) ;
9. nombre d'essais : le rapport de Sharpe des vérifications dépasse celui que le
   meilleur de tous les couples vérifiés, toutes sections réunies, atteindrait
   par chance (Bailey et López de Prado, 2014), avec une probabilité de 95 %.

« À l'essai » : 1 à 4 réussies, et deux épreuves manquées au plus parmi 5 à 9.
Assez pour être suivi en argent fictif, pas assez pour être cru.

## Étape 3 : face à la règle du bot

Pour chaque section, la règle gelée passe les mêmes épreuves. Une technique
retenue « fait mieux » si son rapport rendement / pire baisse (Calmar) dépasse
celui de la règle dans les DEUX vérifications.

## Ce qui en découle

- Dans l'argent fictif du « Trading auto » : chaque section suit sa meilleure
  technique retenue ; à défaut la meilleure « à l'essai » ; à défaut la règle
  gelée si elle réussit elle-même les épreuves 1 à 4 ; à défaut elle reste à
  l'écart, et c'est dit.
- Dans le capital du bot : rien. Une proposition n'est possible qu'après 90
  jours de suivi fictif et une étude dédiée, sur l'accord du propriétaire.

## Deux précisions, ajoutées le 30/12/2026 à 09:33 UTC, après le premier passage

1. Cryptos. Avec toutes les cryptos de Binance (370), aucun couple ne passe, et
   la règle du bot non plus. C'était connu : l'étude du 24/12/2026
   (TOUTES_LES_VALEURS.md) montrait déjà que la règle perd quand elle achète
   bien au-delà des trente cryptos les plus échangées. Second passage, sur ces
   trente-là seulement, choisies chaque jour ; le premier reste publié à côté,
   et ses couples comptent dans le nombre d'essais de l'épreuve 9.
2. Quand la règle gelée réussit elle aussi les épreuves 1 à 4, le protocole ne
   disait pas qui l'emporte. Lecture retenue, la plus prudente : la section
   garde la règle, sauf si ce qui la remplace a un meilleur Calmar dans les DEUX
   vérifications. Deux candidats sont alors comparés à elle, sans aucun
   réglage : le meilleur couple, et l'ensemble, c'est-à-dire tous les couples
   qui ont réussi les épreuves 1 à 4, règle comprise, chacun avec une part égale
   de la poche.
