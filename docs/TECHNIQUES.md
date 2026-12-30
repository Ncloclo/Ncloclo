# Techniques d'achat et de vente, section par section

Demande du propriétaire (29/12/2026) : améliorer les techniques d'achat et de
vente de toutes les sections, « les plus puissantes, précises et robustes »,
après « tous les tests possibles ».

Étude du 30/12/2026. Dix-huit façons d'acheter et sept de vendre, publiées par
des chercheurs et des traders, avec les nombres de leurs sources. Elles sont
rejouées sur les valeurs que l'on peut vraiment acheter, depuis 2000 (les
cryptos depuis 2018), avec les frais de chaque marché. Le protocole a été écrit
avant la première mesure : [TECHNIQUES_PROTOCOLE.md](TECHNIQUES_PROTOCOLE.md).
Régénérer : `python -m research.techniques`.

## En bref

- **La règle du bot tient son rang.** Sur les cryptos, les matières premières et
  les indices, aucune des techniques vérifiées ne fait mieux qu'elle dans les
  deux époques.
- **Sur les actions, une technique la dépasse** : acheter chaque mois celles qui
  ont le plus monté en un an, vendre sous la moyenne de 50 séances. Elle a donné
  +9,7 % par an de 2018 à 2022, puis +43,3 % depuis 2023. Garder toutes ces
  actions sans rien faire a donné +14,4 % puis +28,5 % : ce sont celles qui ont
  survécu jusqu'à aujourd'hui.
- **Sur les devises et les obligations, rien ne gagne après frais.** Mieux vaut
  ne pas y trader.
- **Aucune technique n'a réussi toutes les épreuves**, pas même la règle du bot.
  Huit ans de vérification ne suffisent pas à écarter la chance quand on a
  essayé dix-neuf couples. Elles sont donc suivies en argent fictif, par
  l'équipe du [trading auto](TRADING_AUTO.md).
- **Rien ne change dans le bot.**

Comment lire les tableaux : « par trade » compte le gain en R, en fois ce que le
trade risquait. Le rapport de Sharpe compare le gain à l'agitation de la
courbe : au-dessus de 1, c'est bon ; sous 0,5, c'est faible.

## Ce que suit chaque section

| Section | Technique suivie | Statut | 2018-2022, par an | Depuis 2023, par an | Épreuves manquées |
| --- | --- | --- | --- | --- | --- |
| Cryptos | Règle du bot | la règle du bot | +41,2 %, baisse −24 % | +21,0 %, baisse −36 % | malgré le nombre d'essais |
| Devises | rien : aucune technique ne gagne | rien | – | – | – |
| Matières premières | Règle du bot | la règle du bot | +13,4 %, baisse −17 % | +20,6 %, baisse −17 % | mieux que des achats au hasard, malgré le nombre d'essais |
| Indices | Règle du bot | la règle du bot | +6,1 %, baisse −16 % | +5,3 %, baisse −23 % | mieux que des achats au hasard, malgré le nombre d'essais |
| Actions | Force relative, vendue sous la moyenne de 50 séances | à l'essai | +9,7 %, baisse −45 % | +43,3 %, baisse −23 % | mieux que des achats au hasard, malgré le nombre d'essais |
| Obligations | rien : aucune technique ne gagne | rien | – | – | – |

## La recherche

L'époque où l'on choisit : 2000 à 2017 (une crypto sur deux, 2018 à 2022, pour
les cryptos). Les cinq meilleures façons d'acheter de chaque section, chacune
avec sa meilleure vente. En gras : ce qui passe à la vérification.

### Cryptos (les 30 plus échangées de chaque jour, parmi 370)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| Hiver boursier | +25,1 % | −29 % | 1,06 | 22 | +12,14 R |
| **Canal de Keltner, vendue après 20 séances** | +27,6 % | −36 % | 0,97 | 242 | +0,59 R |
| **MACD** | +16,1 % | −17 % | 0,95 | 158 | +0,51 R |
| **Tortues, 55 séances, vendue à 2 fois le risque** | +14,8 % | −26 % | 0,82 | 212 | +0,37 R |
| Force relative | +27,9 % | −51 % | 0,79 | 57 | +4,94 R |
| *La règle du bot* | +11,0 % | −25 % | 0,58 | 124 | +0,47 R |
| *Tout garder sans rien faire* | −25,2 % | −92 % | 0,20 | – | – |

### Devises (35 valeurs)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| **Croisement 50 et 200** | +1,1 % | −26 % | 0,16 | 185 | +0,49 R |
| **Trois vitesses** | +0,8 % | −28 % | 0,13 | 317 | +0,22 R |
| **Repli sur la moyenne 20, vendue après 20 séances** | +0,5 % | −31 % | 0,11 | 1 133 | +0,07 R |
| Les oubliées de cinq ans | −0,9 % | −57 % | 0,08 | 142 | −0,27 R |
| Canal de Keltner | −1,2 % | −57 % | 0,07 | 1 466 | −0,04 R |
| *La règle du bot* | −1,1 % | −55 % | 0,06 | 828 | −0,03 R |
| *Tout garder sans rien faire* | −0,1 % | −22 % | 0,00 | – | – |

### Matières premières (14 valeurs)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| **Rebond des perdants, vendue à 2 fois le risque** | +8,1 % | −33 % | 0,55 | 582 | +0,32 R |
| **Repli sur la moyenne 20, vendue sous le plus bas de 20 séances** | +9,0 % | −40 % | 0,44 | 520 | +0,44 R |
| **Les plus calmes** | +6,4 % | −36 % | 0,37 | 149 | +1,43 R |
| Près du sommet annuel | +6,9 % | −39 % | 0,37 | 277 | +0,73 R |
| Hiver boursier | +4,4 % | −39 % | 0,33 | 90 | +1,18 R |
| *La règle du bot* | +4,3 % | −50 % | 0,29 | 579 | +0,20 R |
| *Tout garder sans rien faire* | +5,0 % | −59 % | 0,34 | – | – |

### Indices (61 valeurs)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| **Les plus calmes** | +8,0 % | −23 % | 1,02 | 128 | +3,46 R |
| **Croisement 50 et 200** | +10,7 % | −27 % | 0,97 | 135 | +3,51 R |
| **Moyenne de 200 séances** | +11,3 % | −36 % | 0,92 | 166 | +3,90 R |
| Trois vitesses | +11,1 % | −32 % | 0,91 | 253 | +2,09 R |
| Hiver boursier | +4,8 % | −17 % | 0,77 | 87 | +2,44 R |
| *La règle du bot* | +7,1 % | −31 % | 0,71 | 761 | +0,41 R |
| *Tout garder sans rien faire* | +2,1 % | −58 % | 0,21 | – | – |

### Actions (207 valeurs)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| **Rebond des perdants, vendue à 2 fois le risque** | +11,3 % | −31 % | 0,74 | 906 | +0,27 R |
| **Force relative, vendue sous la moyenne de 50 séances** | +9,4 % | −47 % | 0,63 | 844 | +0,28 R |
| **Croisement 50 et 200** | +7,8 % | −50 % | 0,51 | 261 | +1,65 R |
| Repli RSI 2 | +7,0 % | −31 % | 0,51 | 5 757 | +0,03 R |
| Élan sur 12 mois | +8,5 % | −61 % | 0,48 | 200 | +1,45 R |
| *La règle du bot* | −4,1 % | −82 % | −0,15 | 1 410 | −0,04 R |
| *Tout garder sans rien faire* | +10,9 % | −50 % | 0,61 | – | – |

### Obligations (18 valeurs)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| **Les oubliées de cinq ans** | +0,2 % | −5 % | 0,10 | 61 | +0,18 R |
| Repli sur la moyenne 20 | +0,0 % | −10 % | 0,02 | 424 | −0,14 R |
| Trois vitesses | +0,0 % | −12 % | 0,02 | 203 | −0,19 R |
| Les plus calmes | −0,1 % | −5 % | −0,05 | 96 | −0,34 R |
| Rebond des perdants | −0,2 % | −9 % | −0,06 | 868 | −0,10 R |
| *La règle du bot* | −0,7 % | −10 % | −0,19 | 347 | −0,11 R |
| *Tout garder sans rien faire* | +1,2 % | −10 % | 0,27 | – | – |

### Cryptos, toutes (370 valeurs)

| Achat et vente | Par an | Pire baisse | Sharpe | Trades | Par trade |
| --- | --- | --- | --- | --- | --- |
| **MACD** | +37,2 % | −31 % | 1,35 | 238 | +0,77 R |
| **Tortues, 55 séances, vendue stop suiveur à 3 × la volatilité** | +29,3 % | −30 % | 1,11 | 285 | +0,53 R |
| Hiver boursier | +25,5 % | −25 % | 1,09 | 22 | +12,20 R |
| **Près du sommet annuel, vendue stop suiveur à 3 × la volatilité** | +22,0 % | −45 % | 1,08 | 190 | +0,69 R |
| Élan sur 12 mois | +38,3 % | −75 % | 0,83 | 58 | +8,98 R |
| *La règle du bot* | +25,4 % | −21 % | 0,99 | 154 | +0,85 R |
| *Tout garder sans rien faire* | −4,6 % | −92 % | 0,45 | – | – |

## La vérification

Une seule fois, sur deux époques qui n'ont servi à rien choisir. 19 couples en
tout.

### Cryptos

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| Canal de Keltner, vendue après 20 séances | à l'essai | +35,0 %, −53 %, +0,67 R | +20,3 %, −45 %, +0,27 R | malgré le nombre d'essais |
| MACD | à l'essai | +24,8 %, −18 %, +0,73 R | +16,7 %, −30 %, +0,27 R | malgré le nombre d'essais |
| Tortues, 55 séances, vendue à 2 fois le risque | à l'essai | +18,6 %, −30 %, +0,40 R | +10,1 %, −39 %, +0,17 R | malgré le nombre d'essais |
| Règle du bot | à l'essai | +41,2 %, −24 %, +1,57 R | +21,0 %, −36 %, +0,53 R | malgré le nombre d'essais |
| *Tous ceux qui tiennent, à parts égales* | – | +31,0 %, −35 %, +0,74 R | +17,2 %, −32 %, +0,29 R | – |
| *Tout garder sans rien faire* | – | −4,2 %, −88 % | −11,8 %, −86 % | – |

### Devises

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| Croisement 50 et 200 | refusée | +0,5 %, −10 %, −0,10 R | −1,7 %, −12 %, −0,31 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, réglages voisins, sans sa meilleure valeur, sur des moitiés de valeurs, mieux que des achats au hasard, malgré le nombre d'essais |
| Trois vitesses | refusée | −1,2 %, −14 %, −0,22 R | −1,1 %, −13 %, −0,24 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, réglages voisins, sans sa meilleure valeur, sur des moitiés de valeurs, mieux que des achats au hasard, malgré le nombre d'essais |
| Repli sur la moyenne 20, vendue après 20 séances | refusée | −1,2 %, −11 %, −0,01 R | +1,0 %, −6 %, +0,09 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, réglages voisins, sur des moitiés de valeurs, mieux que des achats au hasard, malgré le nombre d'essais |
| Règle du bot | refusée | +0,3 %, −12 %, +0,01 R | −0,5 %, −8 %, −0,09 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, réglages voisins, sans sa meilleure valeur, sur des moitiés de valeurs, mieux que des achats au hasard, malgré le nombre d'essais |
| *Tout garder sans rien faire* | – | +0,9 %, −3 % | +1,3 %, −3 % | – |

### Matières premières

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| Rebond des perdants, vendue à 2 fois le risque | refusée | +3,5 %, −19 %, +0,13 R | +6,2 %, −13 %, +0,19 R | un gain au-delà de la marge d'erreur, mieux que des achats au hasard, malgré le nombre d'essais |
| Repli sur la moyenne 20, vendue sous le plus bas de 20 séances | à l'essai | +7,6 %, −21 %, +0,37 R | +16,1 %, −18 %, +0,77 R | mieux que des achats au hasard, malgré le nombre d'essais |
| Les plus calmes | à l'essai | +7,2 %, −12 %, +1,68 R | +14,5 %, −12 %, +3,19 R | mieux que des achats au hasard, malgré le nombre d'essais |
| Règle du bot | à l'essai | +13,4 %, −17 %, +0,46 R | +20,6 %, −17 %, +0,74 R | mieux que des achats au hasard, malgré le nombre d'essais |
| *Tous ceux qui tiennent, à parts égales* | – | +9,5 %, −12 %, +0,55 R | +17,2 %, −12 %, +1,01 R | – |
| *Tout garder sans rien faire* | – | +4,8 %, −32 % | +4,6 %, −21 % | – |

### Indices

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| Les plus calmes | refusée | +3,1 %, −20 %, +0,32 R | +1,7 %, −12 %, +0,43 R | un gain au-delà de la marge d'erreur, mieux que des achats au hasard, malgré le nombre d'essais |
| Croisement 50 et 200 | refusée | −1,2 %, −29 %, −0,27 R | +11,0 %, −19 %, +2,38 R | assez de trades, un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, mieux que des achats au hasard, malgré le nombre d'essais |
| Moyenne de 200 séances | à l'essai | +10,2 %, −28 %, +0,67 R | +4,0 %, −24 %, +1,28 R | mieux que des achats au hasard, malgré le nombre d'essais |
| Règle du bot | à l'essai | +6,1 %, −16 %, +0,13 R | +5,3 %, −23 %, +0,16 R | mieux que des achats au hasard, malgré le nombre d'essais |
| *Tous ceux qui tiennent, à parts égales* | – | +8,2 %, −21 %, +0,25 R | +4,7 %, −23 %, +0,37 R | – |
| *Tout garder sans rien faire* | – | +3,6 %, −35 % | +9,5 %, −19 % | – |

### Actions

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| Rebond des perdants, vendue à 2 fois le risque | refusée | +3,3 %, −39 %, +0,08 R | +10,6 %, −20 %, +0,23 R | un gain au-delà de la marge d'erreur, mieux que des achats au hasard, malgré le nombre d'essais |
| Force relative, vendue sous la moyenne de 50 séances | à l'essai | +9,7 %, −45 %, +0,25 R | +43,3 %, −23 %, +0,90 R | mieux que des achats au hasard, malgré le nombre d'essais |
| Croisement 50 et 200 | refusée | −2,4 %, −36 %, −0,28 R | +23,7 %, −24 %, +2,72 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, mieux que des achats au hasard, malgré le nombre d'essais |
| Règle du bot | refusée | +6,2 %, −34 %, +0,14 R | +33,6 %, −32 %, +0,48 R | un gain au-delà de la marge d'erreur, mieux que des achats au hasard, malgré le nombre d'essais |
| *Tout garder sans rien faire* | – | +14,4 %, −33 % | +28,5 %, −24 % | – |

### Obligations

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| Les oubliées de cinq ans | refusée | −2,8 %, −19 %, −0,62 R | −2,0 %, −15 %, −0,49 R | assez de trades, un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, réglages voisins, sans sa meilleure valeur, sur des moitiés de valeurs, mieux que des achats au hasard, malgré le nombre d'essais |
| Règle du bot | refusée | −0,6 %, −8 %, +0,12 R | −2,5 %, −11 %, −0,46 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, réglages voisins, sans sa meilleure valeur, sur des moitiés de valeurs, mieux que des achats au hasard, malgré le nombre d'essais |
| *Tout garder sans rien faire* | – | −2,6 %, −25 % | −1,0 %, −10 % | – |

### Cryptos, toutes

| Achat et vente | Verdict | 2018-2022 : par an, baisse, par trade | Depuis 2023 | Épreuves manquées |
| --- | --- | --- | --- | --- |
| MACD | refusée | +43,8 %, −34 %, +1,15 R | −11,0 %, −67 %, −0,03 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, mieux que des achats au hasard, malgré le nombre d'essais |
| Tortues, 55 séances, vendue stop suiveur à 3 × la volatilité | refusée | +31,8 %, −52 %, +0,59 R | −19,3 %, −78 %, −0,09 R | un gain au-delà de la marge d'erreur, frais doublés, un jour de retard, mieux que des achats au hasard, malgré le nombre d'essais |
| Près du sommet annuel, vendue stop suiveur à 3 × la volatilité | refusée | +33,7 %, −33 %, +0,92 R | −3,7 %, −39 %, +0,00 R | frais doublés, mieux que des achats au hasard, malgré le nombre d'essais |
| Règle du bot | refusée | +64,8 %, −30 %, +2,38 R | −3,7 %, −51 %, +0,03 R | frais doublés, un jour de retard, malgré le nombre d'essais |
| *Tout garder sans rien faire* | – | +4,4 %, −86 % | −31,8 %, −94 % | – |

## Les techniques

Chacune est essayée avec sa propre vente. Les trois meilleures de chaque section
le sont ensuite avec six autres ventes : stop suiveur à 5 × la volatilité, stop
suiveur à 3 × la volatilité, sous le plus bas de 20 séances, sous la moyenne de
50 séances, à 2 fois le risque, après 20 séances.

| Technique | Achat | Sa propre vente | Source |
| --- | --- | --- | --- |
| Règle du bot | à la cassure de 30 séances, élan positif, marché haussier | stop suiveur à 5 × la volatilité | TrendGuard, gelée le 23/05/2026 |
| Tortues, 55 séances | au-dessus du plus haut de 55 séances | sous le plus bas de 20 séances | les Tortues, système 2 (Faith, 2007) |
| Tortues, 20 séances | au-dessus du plus haut de 20 séances | sous le plus bas de 10 séances | les Tortues, système 1 (Faith, 2007) |
| Élan sur 12 mois | chaque mois, si le cours dépasse celui d'il y a 12 mois | chaque mois, s'il ne le dépasse plus | Moskowitz, Ooi et Pedersen, 2012 |
| Moyenne de 200 séances | chaque mois, si le cours dépasse sa moyenne de 200 séances | chaque mois, s'il ne la dépasse plus | Faber, 2007 |
| Croisement 50 et 200 | quand la moyenne de 50 séances passe au-dessus de celle de 200 | quand elle repasse dessous | Brock, Lakonishok et LeBaron, 1992 |
| Trois vitesses | chaque mois, si le cours monte sur deux durées au moins : 1, 3 et 12 mois | chaque mois, s'il n'en reste qu'une | Hurst, Ooi et Pedersen, 2017 |
| MACD | quand le MACD passe au-dessus de son signal, au-dessus de zéro | quand il repasse dessous | Appel, 1979 |
| Canal de Keltner | quand le cours sort par le haut de son canal de volatilité | sous le milieu du canal | Keltner, 1960 |
| Resserrement de Bollinger | à la sortie par le haut, après six mois de bandes au plus étroit | sous la moyenne de 20 séances | Bollinger, 2001 |
| Repli RSI 2 | après un creux de deux séances, dans une tendance haussière | au premier rebond, au-dessus de la moyenne de 5 séances | Connors et Alvarez, 2008 |
| Repli sur la moyenne 20 | quand le cours repasse au-dessus de sa moyenne de 20 séances, en tendance haussière | stop suiveur à 5 × la volatilité | Connors et Raschke, 1995 |
| Force relative | chaque mois, le tiers de la section qui a le plus monté en un an, s'il monte | chaque mois, si la valeur sort de la première moitié | Jegadeesh et Titman, 1993 ; Antonacci, 2014 |
| Près du sommet annuel | chaque mois, le tiers de la section le plus près de son plus haut d'un an | chaque mois, si la valeur sort de la première moitié | George et Hwang, 2004 |
| Les plus calmes | chaque mois, le tiers le moins agité de la section, en tendance haussière | chaque mois, si la valeur sort de la première moitié ou de sa tendance | Blitz et van Vliet, 2007 |
| Rebond des perdants | chaque semaine, le tiers qui a le plus baissé, en tendance haussière | après 5 séances | Lehmann, 1990 ; Jegadeesh, 1990 |
| Les oubliées de cinq ans | chaque mois, le tiers qui a le moins monté en cinq ans | chaque mois, si la valeur sort de la première moitié | De Bondt et Thaler, 1985 |
| Fin de mois | l'avant-dernier jour ouvré du mois | à la troisième séance du mois suivant | Lakonishok et Smidt, 1988 ; McConnell et Xu, 2008 |
| Hiver boursier | au début de novembre | au début de mai | Bouman et Jacobsen, 2002 |

## Ce que l'étude a appris en chemin

- **Le cours affiché ne dit pas tout.** Le fonds qui suit le gaz naturel perd
  environ 25 % par an face au contrat, celui du blé 10 % : il faut renouveler le
  contrat, et cela coûte. Les matières premières sont donc mesurées sur le fonds
  que l'on achète, et l'équipe n'achète ni gaz ni blé.
- **Sur les cryptos, mieux vaut s'en tenir aux plus échangées.** Avec les 370
  cryptos de Binance, rien ne passe, règle comprise. Avec les trente plus
  échangées de chaque jour, les quatre couples vérifiés gagnent dans les deux
  époques.
- **Gagner souvent n'est pas gagner.** Acheter un creux de deux séances sur les
  indices réussit 64 fois sur 100, et ne rapporte pourtant que 1,7 % par an.
- **Une règle peut dormir longtemps.** Celle du bot perdait 4 % par an sur les
  actions de 2000 à 2017.

## Limites

- **Les actions sont des survivantes** : celles d'aujourd'hui, rejouées dans le
  passé. Tout y paraît meilleur, à commencer par les garder sans rien faire.
- **Ni dividendes, ni intérêts, ni rémunération de l'argent qui attend** ne sont
  comptés.
- **Une partie des cryptos disparues manque** : Binance ne publie plus leurs
  cours.
- **Le passé ne garantit rien.** Une technique qui a gagné sur trois époques
  peut perdre sur la quatrième.
