# Toutes les sections au même titre : que donnent-elles ensemble ?

Étude des 21 cryptos du bot et de 90 autres marchés (devises, matières premières, indices, actions, obligations) jusqu'au 22/11/2026, avec la règle du bot inchangée. Protocole écrit avant les mesures : en tête de `research/sections.py`. Régénérer : `python -m research.sections --cache data_multi --binance data_binance`. Mode d'emploi : `docs/SECTIONS.md`.

Les quatre façons de partager le capital :

- capital commun, au plus fort momentum (le classement du bot) ;
- capital commun, les sections à tour de rôle ;
- capital commun, à tour de rôle, une part égale au plus par section ;
- une poche séparée et égale par section.

## Cinq sections, sans les actions (le verdict)

| Partage | 2018-2022 : par an | baisse | Calmar | trades | 2023 → 22/11/2026 : par an | baisse | Calmar | trades | 24/05/2026 → 22/11/2026 : par an | baisse | Calmar | trades |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cryptos seules (la règle du bot) | +41,2 % | −25,4 % | 1,62 | 138 | +32,0 % | −33,6 % | 0,95 | 180 | +19,9 % | −10,5 % | 1,89 | 12 |
| Capital commun, au plus fort momentum (le classement du bot) | +21,9 % | −19,0 % | 1,15 | 362 | +16,9 % | −14,0 % | 1,21 | 284 | −18,5 % | −11,7 % | −1,58 | 39 |
| Capital commun, les sections à tour de rôle | +16,1 % | −27,2 % | 0,59 | 373 | +13,9 % | −18,4 % | 0,76 | 333 | −9,9 % | −9,1 % | −1,08 | 45 |
| Capital commun, à tour de rôle, une part égale au plus par section | +7,3 % | −19,2 % | 0,38 | 348 | +11,6 % | −16,1 % | 0,72 | 316 | −13,0 % | −9,6 % | −1,36 | 36 |
| Une poche séparée et égale par section | +16,2 % | −14,5 % | 1,12 | 615 | +10,8 % | −10,4 % | 1,03 | 607 | −3,1 % | −4,7 % | −0,66 | 73 |
| BTC conservé sans rien faire | +4,3 % | −81,2 % | 0,05 | — | +39,9 % | −53,0 % | 0,75 | — | −36,9 % | −31,9 % | −1,15 | — |

## Six sections, actions comprises (biais du survivant)

| Partage | 2018-2022 : par an | baisse | Calmar | trades | 2023 → 22/11/2026 : par an | baisse | Calmar | trades | 24/05/2026 → 22/11/2026 : par an | baisse | Calmar | trades |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Cryptos seules (la règle du bot) | +41,2 % | −25,4 % | 1,62 | 138 | +32,0 % | −33,6 % | 0,95 | 180 | +19,9 % | −10,5 % | 1,89 | 12 |
| Capital commun, au plus fort momentum (le classement du bot) | +17,3 % | −20,3 % | 0,85 | 374 | +16,0 % | −17,7 % | 0,90 | 339 | −23,3 % | −15,3 % | −1,52 | 49 |
| Capital commun, les sections à tour de rôle | +17,8 % | −25,0 % | 0,71 | 395 | +24,2 % | −17,1 % | 1,41 | 355 | −15,0 % | −10,2 % | −1,47 | 47 |
| Capital commun, à tour de rôle, une part égale au plus par section | +8,7 % | −16,9 % | 0,52 | 395 | +19,4 % | −13,7 % | 1,41 | 332 | −26,4 % | −17,3 % | −1,53 | 48 |
| Une poche séparée et égale par section | +16,3 % | −11,7 % | 1,39 | 797 | +14,7 % | −10,7 % | 1,37 | 782 | −9,2 % | −5,7 % | −1,61 | 101 |
| BTC conservé sans rien faire | +4,3 % | −81,2 % | 0,05 | — | +39,9 % | −53,0 % | 0,75 | — | −36,9 % | −31,9 % | −1,15 | — |

## Verdict

- **Partage retenu : une poche séparée et égale par section** (règle fixée d'avance : le meilleur de ses plus mauvais Calmar ; à moins de 10 % d'écart, le moins de capital).
- **Mieux que les cryptos seules sur les deux périodes : non** (Calmar 1,12 puis 1,03, contre 1,62 puis 0,95).
- Part du capital investie en moyenne : 36 % puis 44 %, contre 17 % puis 33 % pour les cryptos seules.
- Le bot et son essai ne changent pas : les sections vivent dans un second portefeuille, en argent fictif.

## Ce que chaque section apporte

Partage retenu, six sections, trades clos : nombre, et somme des R (1 R : ce que l'achat risquait).

| Section | 2018-2022 : trades | somme | par trade | depuis 2023 : trades | somme | par trade |
|---|---|---|---|---|---|---|
| Cryptos | 138 | +205,0 R | +1,49 R | 180 | +132,1 R | +0,73 R |
| Devises | 51 | −7,7 R | −0,15 R | 60 | −18,3 R | −0,30 R |
| Matières premières | 178 | +95,1 R | +0,53 R | 141 | +38,1 R | +0,27 R |
| Indices | 216 | +1,5 R | +0,01 R | 203 | +54,5 R | +0,27 R |
| Actions (biais du survivant) | 185 | +94,0 R | +0,51 R | 175 | +143,1 R | +0,82 R |
| Obligations | 29 | +22,7 R | +0,78 R | 23 | −4,7 R | −0,20 R |

## Avec une petite somme

Six sections, rendement total de chaque période, pour deux partages : une poche séparée et égale par section (retenu), et capital commun, les sections à tour de rôle. Un achat trop petit pour être passé (5 USDT à la revente, un lot de change, un titre entier) est refusé.

| Capital | Retenu : 2018-2022 | trades | depuis 2023 | trades | L'autre : 2018-2022 | trades | depuis 2023 | trades |
|---|---|---|---|---|---|---|---|---|
| 10 000 USDT | +113 % | 797 | +71 % | 782 | +126 % | 395 | +132 % | 355 |
| 1 000 USDT | +112 % | 770 | +74 % | 753 | +132 % | 348 | +156 % | 342 |
| 500 USDT | +111 % | 758 | +73 % | 734 | +195 % | 344 | +142 % | 340 |
| 200 USDT | +77 % | 669 | +54 % | 635 | +196 % | 348 | +148 % | 327 |
| 100 USDT | +0 % | 0 | +0 % | 0 | +168 % | 322 | +174 % | 320 |
| 50 USDT | +0 % | 0 | +0 % | 0 | +230 % | 304 | +86 % | 262 |

## Limites

- Un backtest n'est pas une garantie de gain, et le passé ne se répète pas.
- Actions : choisies parmi les plus grandes d'aujourd'hui, leur passé est flatté. Elles ne comptent pas dans le verdict.
- Les cours sont ceux des indices et des contrats à terme (Yahoo), en monnaie locale ; le fonds coté qui les suit peut s'en écarter (change, frais de gestion, renouvellement des contrats).
- Les jetons d'actions de Binance n'existent que depuis 2026 : le passé suppose les mêmes frais.
- Frais supposés par accès, à confirmer chez la plateforme ou le courtier ; un minimum fixe par ordre n'est pas compté ici (voir `docs/SECTIONS.md`).
