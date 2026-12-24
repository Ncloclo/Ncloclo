# Toutes les valeurs : que donne la règle avec beaucoup plus de marchés ?

Étude jusqu'au 23/12/2026 : 388 cryptos de Binance et 340 autres valeurs qui s'achètent quelque part. Règle, paramètres et coûts du bot inchangés. Ce qui était connu avant l'étude est dit en tête de `research/toutes_valeurs.py`. Régénérer : `python -m research.toutes_valeurs`.

## Combien de cryptos ?

Cryptos seules. Chaque jour, seules les plus échangées de Binance ce jour-là sont achetables (régime du bitcoin, 250 jours d'historique et 5 M$ échangés par jour, comme pour le bot).

| Cryptos achetables | 2018-2022 : total | baisse | Calmar | trades | 2023 → 23/12/2026 : total | baisse | Calmar | trades | 24/05/2026 → 23/12/2026 : total | baisse | Calmar | trades |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Les 5 plus échangées | +112 % | −16 % | 1,03 | 81 | +107 % | −18 % | 1,11 | 89 | +7 % | −8 % | 1,59 | 9 |
| Les 10 plus échangées | +328 % | −21 % | 1,63 | 126 | +213 % | −22 % | 1,50 | 141 | +12 % | −9 % | 2,34 | 12 |
| Les 15 plus échangées | +438 % | −23 % | 1,76 | 142 | +190 % | −27 % | 1,15 | 164 | +14 % | −11 % | 2,18 | 14 |
| Les 20 plus échangées | +523 % | −23 % | 1,96 | 152 | +141 % | −34 % | 0,72 | 186 | +9 % | −14 % | 1,16 | 16 |
| Les 30 plus échangées | +496 % | −24 % | 1,78 | 169 | +110 % | −36 % | 0,56 | 207 | +10 % | −13 % | 1,46 | 16 |
| Les 40 plus échangées | +466 % | −25 % | 1,66 | 178 | +66 % | −39 % | 0,35 | 232 | +8 % | −16 % | 0,88 | 20 |
| Les 50 plus échangées | +547 % | −27 % | 1,70 | 177 | +41 % | −41 % | 0,22 | 259 | +2 % | −20 % | 0,16 | 25 |
| Les 75 plus échangées | +607 % | −27 % | 1,78 | 179 | −37 % | −65 % | −0,17 | 306 | −8 % | −27 % | −0,49 | 36 |
| Les 100 plus échangées | +378 % | −30 % | 1,24 | 181 | −24 % | −55 % | −0,12 | 316 | −9 % | −28 % | −0,55 | 37 |
| Les 150 plus échangées | +372 % | −31 % | 1,19 | 182 | −17 % | −53 % | −0,09 | 343 | −9 % | −28 % | −0,55 | 37 |
| Toutes | +372 % | −31 % | 1,19 | 182 | −9 % | −48 % | −0,05 | 340 | −9 % | −28 % | −0,55 | 37 |
| Les 21 du bot (choisies après coup) | +460 % | −25 % | 1,62 | 138 | +194 % | −34 % | 0,93 | 180 | +9 % | −11 % | 1,59 | 12 |
| Les 46 étudiées (choisies après coup) | +781 % | −29 % | 1,87 | 146 | +234 % | −31 % | 1,13 | 202 | +6 % | −12 % | 0,86 | 19 |

## Section par section

Chaque section seule, avec sa poche. « Étudiés » : les marchés de `docs/SECTIONS_ETUDE.md` (cryptos : les 46) ; « Tous » : toutes les valeurs suivies qui s'achètent quelque part.

| Section | Marchés | 2018-2022 : total | baisse | Calmar | trades | 2023 → 23/12/2026 : total | baisse | Calmar | trades | 24/05/2026 → 23/12/2026 : total | baisse | Calmar | trades |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cryptos | Étudiés (46) | +781 % | −29 % | 1,87 | 146 | +234 % | −31 % | 1,13 | 202 | +6 % | −12 % | 0,86 | 19 |
| Cryptos | Tous (388) | +372 % | −31 % | 1,19 | 182 | −9 % | −48 % | −0,05 | 340 | −9 % | −28 % | −0,55 | 37 |
| Devises | Étudiés (8) | +0 % | −10 % | 0,01 | 120 | −6 % | −9 % | −0,17 | 109 | +2 % | −2 % | 1,55 | 16 |
| Devises | Tous (40) | +54 % | −22 % | 0,41 | 257 | +37 % | −5 % | 1,71 | 163 | +4 % | −2 % | 3,51 | 23 |
| Matières premières | Étudiés (13) | +77 % | −18 % | 0,67 | 180 | +30 % | −23 % | 0,29 | 141 | −8 % | −11 % | −1,16 | 21 |
| Matières premières | Tous (14) | +97 % | −18 % | 0,80 | 191 | +81 % | −22 % | 0,73 | 150 | −6 % | −11 % | −1,01 | 22 |
| Indices | Étudiés (49) | +23 % | −15 % | 0,28 | 228 | +30 % | −11 % | 0,61 | 213 | −7 % | −11 % | −1,03 | 34 |
| Indices | Tous (60) | +38 % | −12 % | 0,55 | 230 | +37 % | −20 % | 0,41 | 229 | −18 % | −21 % | −1,41 | 50 |
| Actions | Étudiés (17) | +111 % | −17 % | 0,96 | 191 | +184 % | −26 % | 1,16 | 177 | −20 % | −23 % | −1,39 | 30 |
| Actions | Tous (208) | +62 % | −31 % | 0,33 | 378 | +250 % | −32 % | 1,15 | 304 | −21 % | −32 % | −1,02 | 52 |
| Obligations | Étudiés (3) | +5 % | −6 % | 0,18 | 29 | −2 % | −4 % | −0,14 | 23 | +0 % | 0 % | 0,00 | 0 |
| Obligations | Tous (18) | −4 % | −9 % | −0,09 | 102 | −11 % | −12 % | −0,23 | 84 | −1 % | −1 % | −1,69 | 3 |

Par trade, en R (1 R : ce que l'achat risquait) :

| Section | Étudiés : 2018-2022 | depuis 2023 | Tous : 2018-2022 | depuis 2023 |
|---|---|---|---|---|
| Cryptos | +1,77 R | +0,75 R | +1,00 R | +0,04 R |
| Devises | −0,08 R | −0,21 R | +0,29 R | +0,51 R |
| Matières premières | +0,53 R | +0,27 R | +0,49 R | +0,57 R |
| Indices | +0,03 R | +0,21 R | +0,10 R | +0,26 R |
| Actions | +0,49 R | +0,77 R | +0,11 R | +0,51 R |
| Obligations | +0,78 R | −0,20 R | +0,03 R | −0,46 R |

## Les poches ensemble

Une poche égale par section, jamais rééquilibrée.

| Portefeuille | 2018-2022 : total | baisse | Calmar | trades | 2023 → 23/12/2026 : total | baisse | Calmar | trades | 24/05/2026 → 23/12/2026 : total | baisse | Calmar | trades |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cinq sections, sans les actions : étudiés | +176 % | −20 % | 1,13 | 623 | +58 % | −12 % | 0,99 | 629 | −2 % | −5 % | −0,48 | 80 |
| Cinq sections, sans les actions : tous | +102 % | −16 % | 0,95 | 748 | +17 % | −11 % | 0,38 | 860 | −7 % | −10 % | −1,19 | 118 |
| Six sections : étudiés | +166 % | −18 % | 1,22 | 805 | +78 % | −11 % | 1,44 | 806 | −5 % | −6 % | −1,31 | 110 |
| Six sections : tous | +92 % | −16 % | 0,86 | 1120 | +49 % | −20 % | 0,52 | 1162 | −9 % | −12 % | −1,30 | 170 |
| BTC conservé sans rien faire | +24 % | −81 % | 0,05 | — | +183 % | −65 % | 0,46 | — | −39 % | −50 % | −1,14 | — |

## Ce qu'il faut en retenir

- Cryptos : la règle a perdu de l'argent depuis 2023 avec les 75 plus échangées, les 100 plus échangées, les 150 plus échangées, toutes.
- « Tous » fait mieux que « Étudiés » sur les deux périodes dans : Devises, Matières premières.
- « Tous » fait moins bien sur les deux périodes dans : Cryptos, Actions, Obligations.
- Le bot garde sa règle et sa liste. « Tous » se choisit dans la page Sections, en argent fictif.

## Limites

- Un backtest n'est pas une garantie de gain, et le passé ne se répète pas.
- Cryptos retirées de Binance depuis : elles manquent, ce qui flatte toutes les lignes de cryptos.
- Actions, jetons et fonds : choisis parmi ceux d'aujourd'hui, leur passé est flatté (biais du survivant).
- Cours d'indices, de contrats et de devises (Yahoo) en monnaie locale ; coûts supposés par accès (`trendguard/acces.py`), à confirmer chez la plateforme ou le courtier.
