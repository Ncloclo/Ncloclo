# Les idées classiques du trading, greffées sur la règle du bot

Rapport de `python -m research.greffes --cache data_binance` : 21 cryptos du bot, données jusqu'au 22/11/2026, frais et glissement du bot. Protocole : `trendguard/greffes.py`, écrit avant les mesures. 28 idées essayées : marge exigée sur le Calmar de 7 %.

## Résultat

Aucune idée ne réussit toutes les épreuves : **la règle du bot tient**. Rien ne change dans le bot.

| Idée | 2018-2022 : Calmar | depuis 2023 : Calmar | Jamais vue (total) | Épreuves réussies | Issue |
| --- | --- | --- | --- | --- | --- |
| **Règle du bot** | 1,62 (+41 %/an, 138 trades) | 0,95 (+32 %/an, 180 trades) | +9,5 % | | référence |
| cassure de 20 jours au lieu de 30 | 1,67 (+38 %/an, 143 trades) | 1,11 (+35 %/an, 189 trades) | +14,2 % | 1 | épreuve « Deux époques » ratée |
| achat du bot seulement si : RSI 14 jours au-dessus de 50 | 1,62 (+41 %/an, 138 trades) | 0,95 (+32 %/an, 180 trades) | +9,5 % | 1 | elle ne change aucun trade du bot |
| achat du bot seulement si : hausse sur 90 jours | 1,62 (+41 %/an, 138 trades) | 0,95 (+32 %/an, 180 trades) | +9,5 % | 1 | elle ne change aucun trade du bot |
| achat aussi quand : clôture au-dessus de la moyenne 200 jours | 1,75 (+51 %/an, 222 trades) | 0,93 (+31 %/an, 288 trades) | +2,7 % | 1 | épreuve « Deux époques » ratée |
| stop suiveur à 10 % sous le plus haut, en plus des stops du bot | 1,53 (+33 %/an, 197 trades) | 0,97 (+28 %/an, 213 trades) | +6,4 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : clôture au-dessus de la bande de Bollinger haute (20 jours, 2 écarts-types) | 1,50 (+38 %/an, 146 trades) | 1,04 (+36 %/an, 186 trades) | +14,5 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : clôture sous la bande de Bollinger basse (20 jours, 2 écarts-types) | 1,50 (+43 %/an, 185 trades) | 0,95 (+31 %/an, 246 trades) | −2,6 % | 1 | épreuve « Deux époques » ratée |
| achat du bot seulement si : MACD (12, 26, 9) au-dessus de sa ligne de signal | 1,49 (+38 %/an, 135 trades) | 0,95 (+32 %/an, 172 trades) | +9,5 % | 1 | épreuve « Deux époques » ratée |
| achat du bot seulement si : moyenne 50 jours au-dessus de la moyenne 200 jours | 1,45 (+32 %/an, 115 trades) | 0,87 (+26 %/an, 139 trades) | +11,4 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : RSI 14 jours au-dessus de 50 | 1,64 (+54 %/an, 192 trades) | 0,85 (+29 %/an, 267 trades) | +4,7 % | 1 | épreuve « Deux époques » ratée |
| vente quand le MACD (12, 26, 9) passe sous sa ligne de signal, en plus des stops du bot | 1,53 (+32 %/an, 205 trades) | 0,84 (+22 %/an, 291 trades) | +4,7 % | 1 | épreuve « Deux époques » ratée |
| moitié vendue à 2 fois le risque, le reste suit la règle du bot | 1,39 (+28 %/an, 135 trades) | 0,85 (+24 %/an, 177 trades) | +10,2 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : MACD (12, 26, 9) au-dessus de sa ligne de signal | 1,37 (+36 %/an, 176 trades) | 0,79 (+27 %/an, 266 trades) | −0,3 % | 1 | épreuve « Deux époques » ratée |
| achat du bot seulement si : clôture au-dessus de la moyenne 200 jours | 1,33 (+37 %/an, 131 trades) | 0,90 (+30 %/an, 171 trades) | +9,5 % | 1 | épreuve « Deux époques » ratée |
| vente sous le plus bas des 10 jours précédents, en plus des stops du bot | 1,32 (+37 %/an, 158 trades) | 0,96 (+30 %/an, 205 trades) | +8,2 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : RSI 14 jours sous 30 (survente) | 1,44 (+38 %/an, 145 trades) | 0,77 (+28 %/an, 197 trades) | +1,5 % | 1 | épreuve « Deux époques » ratée |
| vente sous la moyenne 20 jours, en plus des stops du bot | 1,31 (+34 %/an, 161 trades) | 1,03 (+31 %/an, 211 trades) | +8,0 % | 1 | épreuve « Deux époques » ratée |
| vente à 2 fois le risque (objectif), en plus des stops du bot | 1,29 (+30 %/an, 240 trades) | 0,84 (+23 %/an, 281 trades) | +9,2 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : moyenne 50 jours au-dessus de la moyenne 200 jours | 1,77 (+51 %/an, 214 trades) | 0,73 (+27 %/an, 285 trades) | +1,1 % | 1 | épreuve « Deux époques » ratée |
| achat du bot seulement si : volume au-dessus de sa moyenne 20 jours | 1,22 (+36 %/an, 134 trades) | 1,02 (+34 %/an, 166 trades) | +17,2 % | 1 | épreuve « Deux époques » ratée |
| achat aussi quand : hausse sur 90 jours | 1,66 (+52 %/an, 223 trades) | 0,71 (+26 %/an, 300 trades) | +3,5 % | 1 | épreuve « Deux époques » ratée |
| achat du bot seulement si : clôture au-dessus de la bande de Bollinger haute (20 jours, 2 écarts-types) | 1,17 (+34 %/an, 133 trades) | 1,13 (+34 %/an, 154 trades) | +13,0 % | 1 | épreuve « Deux époques » ratée |
| stop suiveur à 3 × la volatilité au lieu de 5 | 1,42 (+32 %/an, 192 trades) | 0,68 (+16 %/an, 253 trades) | +3,3 % | 1 | épreuve « Deux époques » ratée |
| vente quand la moyenne 50 jours passe sous la moyenne 200 jours, en plus des stops du bot | 1,18 (+33 %/an, 290 trades) | 0,64 (+19 %/an, 414 trades) | +15,3 % | 1 | épreuve « Deux époques » ratée |
| stop initial à 5 % sous l'achat au lieu de 3 × la volatilité | 1,07 (+49 %/an, 163 trades) | 1,04 (+41 %/an, 182 trades) | +7,8 % | 1 | épreuve « Deux époques » ratée |
| vente après 10 jours, en plus des stops du bot | 1,05 (+31 %/an, 251 trades) | 1,40 (+28 %/an, 310 trades) | +4,8 % | 1 | épreuve « Deux époques » ratée |
| vente à +10 % (objectif), en plus des stops du bot | 0,94 (+24 %/an, 358 trades) | 0,68 (+17 %/an, 339 trades) | +8,5 % | 1 | épreuve « Deux époques » ratée |
| vente quand le RSI 14 jours dépasse 70, en plus des stops du bot | 1,06 (+20 %/an, 668 trades) | 0,09 (+2 %/an, 832 trades) | +4,1 % | 1 | épreuve « Deux époques » ratée |

## Comment lire ce tableau

- Calmar : rendement annuel divisé par la pire baisse. Les deux premières épreuves comparent chaque idée à la règle du bot sur 2018-2022 **et** depuis 2023 ; les six suivantes ne sont passées que par une idée qui les réussit.
- La période jamais vue (depuis le 24/05/2026, après le gel des paramètres du bot) est montrée pour information, en rendement total : elle ne décide de rien.
- Un résultat passé ne promet rien pour la suite.
