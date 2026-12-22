# S'inspirer des meilleurs suiveurs de tendance

Données Binance des 21 paires du bot jusqu'au 22/11/2026, frais et glissement de 0,1 % par côté, 1 % de risque par achat, paramètres gelés inchangés. Régénérer : `python -m research.meilleurs --cache data_binance --multi data_multi`.

## Partie 1 : sept idées sur la règle

Protocole fixé avant les mesures : sept variantes déclarées à l'avance ; une variante n'est « à étudier » que si son Calmar bat celui de la règle sur 2018-2022 ET depuis 2023, puis encore avec des frais et un glissement doublés. Cible de volatilité des variantes A et B : 8 % par an (médiane de la règle sur 2018-2022).

| Variante | 2018-2022 : CAGR | baisse | Calmar | trades | 2023 → : CAGR | baisse | Calmar | trades | 24/05/2026 → : rendement | baisse |
|---|---|---|---|---|---|---|---|---|---|---|
| Règle actuelle (référence) | +41,2 % | −25,4 % | 1,62 | 138 | +32,0 % | −33,6 % | 0,95 | 180 | +9,5 % | −10,5 % |
| A. Cible de volatilité, réduction seulement | +18,1 % | −17,3 % | 1,05 | 123 | +15,2 % | −20,1 % | 0,76 | 148 | +3,9 % | −5,5 % |
| B. Cible de volatilité, ×0,5 à ×1,5 | +18,6 % | −20,5 % | 0,91 | 126 | +18,4 % | −24,5 % | 0,75 | 161 | +4,1 % | −5,5 % |
| C. Ensemble de vitesses à l'achat | +41,1 % | −29,5 % | 1,40 | 149 | +30,6 % | −33,5 % | 0,91 | 182 | +31,5 % | −12,3 % |
| D. Hausse sur 12 mois exigée | +33,5 % | −20,5 % | 1,63 | 112 | +30,1 % | −33,6 % | 0,90 | 144 | +4,4 % | −7,1 % |
| E. Tiers au plus fort momentum | +26,1 % | −25,5 % | 1,02 | 123 | +36,2 % | −31,1 % | 1,16 | 156 | +8,4 % | −10,6 % |
| F. Renforts façon Tortues | +33,7 % | −24,3 % | 1,39 | 107 | +27,3 % | −35,0 % | 0,78 | 149 | +1,6 % | −8,5 % |
| G. Régime par vote de trois moyennes | +41,2 % | −25,4 % | 1,62 | 138 | +30,7 % | −36,8 % | 0,84 | 181 | +9,5 % | −10,5 % |
| BTC conservé sans rien faire | +4,3 % | −81,2 % | 0,05 | — | +39,9 % | −53,0 % | 0,75 | — | −20,5 % | −31,9 % |

## Lecture

Calmar de chaque variante contre celui de la règle (1,62 sur 2018-2022, 0,95 depuis 2023) :

- A. Cible de volatilité, réduction seulement : 1,05 (moins bien), puis 0,76 (moins bien).
- B. Cible de volatilité, ×0,5 à ×1,5 : 0,91 (moins bien), puis 0,75 (moins bien).
- C. Ensemble de vitesses à l'achat : 1,40 (moins bien), puis 0,91 (moins bien).
- D. Hausse sur 12 mois exigée : 1,63 (mieux), puis 0,90 (moins bien).
- E. Tiers au plus fort momentum : 1,02 (moins bien), puis 1,16 (mieux).
- F. Renforts façon Tortues : 1,39 (moins bien), puis 0,78 (moins bien).
- G. Régime par vote de trois moyennes : 1,62 (égal), puis 0,84 (moins bien).

## Verdict

- Battent la règle sur les deux périodes : **aucune**.
- **La règle actuelle tient** : aucune variante ne passe la règle fixée d'avance. Rien ne change dans le bot.

## Partie 2 : faire travailler la trésorerie

Les fonds de suivi de tendance placent la plus grande part de leur capital en bons du Trésor : leurs rendements publiés comprennent ces intérêts (Hurst, Ooi et Pedersen, 2017). Le bot garde son cash en USDT, qui ne rapporte rien. Mesure : le cash inemployé rapporte chaque jour le taux américain à 3 mois connu la veille (^IRX). C'est une référence, pas une promesse : le taux d'un produit d'épargne crypto diffère et change. Partie ajoutée après la partie 1 ; aucune décision d'achat ou de vente ne change.

| | 2018-2022 : CAGR | baisse | Calmar | investi en moyenne | taux moyen | 2023 → : CAGR | baisse | Calmar | investi en moyenne | taux moyen | 24/05/2026 → : rendement |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Règle actuelle (référence) | +41,2 % | −25,4 % | 1,62 | 17 % | 1,3 % | +32,0 % | −33,6 % | 0,95 | 33 % | 4,5 % | +9,5 % |
| Règle + cash rémunéré au taux US à 3 mois | +42,8 % | −24,4 % | 1,76 | 17 % | 1,3 % | +35,9 % | −31,9 % | 1,13 | 33 % | 4,5 % | +11,0 % |

- Calmar : 1,62 → 1,76 sur 2018-2022, 0,95 → 1,13 depuis 2023 ; meilleur sur les deux périodes, et encore avec des frais doublés.
- Sur 100 USDT, environ 3,9 USDT de plus par an aux taux de 2023-2026 : le bot est le plus souvent en cash, et ce cash ne rapporte rien aujourd'hui.
- Ce n'est pas un gain de stratégie : c'est l'intérêt du cash, connu d'avance. Son risque est celui de la plateforme qui garde l'argent : un produit d'épargne crypto n'est pas un bon du Trésor (faillites de Celsius et de BlockFi en 2022), ses conditions changent, et le bot devrait récupérer son cash avant chaque achat.
- **Proposition, non appliquée** : rien n'est branché sur le bot ni sur votre compte. D'abord une simulation en paper, puis votre accord ; jamais sur le compte réel sans demande expresse.

## Limites

- Un backtest n'est pas une garantie de gain ; comparer toujours à BTC conservé sur la même période.
- Sept variantes essayées : plus on en essaie, plus l'une peut battre la règle par chance sur deux périodes.
- Période jamais vue : portefeuilles partis de zéro le 24/05/2026 (positions de 2018 non comprises) ; trop peu de trades pour conclure.
- Les 21 paires actuelles du bot : biais du survivant (cryptos encore cotées aujourd'hui).
