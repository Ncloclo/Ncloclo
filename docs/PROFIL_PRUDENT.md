# Profil prudent : faut-il l'activer ?

Historique Binance jusqu'au 2026-11-22. Régénérer : `python -m research.profil_prudent --cache data_binance --univers data_univers`.

Le profil prudent divise le risque de chaque nouvel achat par 2 quand le capital est à plus de 10 % sous son plus haut (option `TG_DD_THROTTLE=0.10:0.5`, désactivée). Les pistes de la semaine (15/12/2026) le marquaient « à étudier » ; l'étude de septembre, sur les 21 paires, le trouvait moins bon sur 2018-2022 (`docs/ROBUSTESSE.md`).

Protocole et règle de décision fixés avant les mesures : voir l'en-tête de `research/profil_prudent.py`.

BTC acheté au début de chaque période et conservé, sans rien faire : 2018-2022 : +24 % au total, pire baisse −81,2 % ; 2023 → 2026-11-22 : +269 % au total, pire baisse −53,0 % ; 24/05/2026 → 2026-11-22 : −20 % au total, pire baisse −31,9 %.

## 21 paires (défaut du code) — frais et glissement du bot (0,1 % + 0,1 % par côté)

| Variante | 2018-2022 : rendement/an | baisse max | Calmar | trades | 2023 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | 24/05/2026 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | hasard : pire baisse 1 fois sur 20 | hasard : résultat médian sur 3 ans |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| règle actuelle (sans profil) | +41,2 % | −25,4 % | 1,62 | 138 | +32,0 % | −33,6 % | 0,95 | 180 | +19,9 % | −10,5 % | 1,89 | 12 | −40,7 % | +149 % |
| profil prudent 10 % → ×0,5 (l'option) | +31,8 % | −20,6 % | 1,54 | 142 | +27,3 % | −24,2 % | 1,13 | 179 | +19,9 % | −10,5 % | 1,89 | 12 | −33,7 % | +104 % |
| voisin 8 % → ×0,5 | +32,6 % | −23,8 % | 1,37 | 141 | +23,4 % | −22,3 % | 1,05 | 186 | +21,7 % | −9,8 % | 2,21 | 12 | −34,4 % | +105 % |
| voisin 12 % → ×0,5 | +29,9 % | −24,0 % | 1,25 | 144 | +29,5 % | −24,8 % | 1,19 | 181 | +19,9 % | −10,5 % | 1,89 | 12 | −34,6 % | +102 % |
| voisin 15 % → ×0,5 | +39,5 % | −26,7 % | 1,48 | 140 | +27,4 % | −26,3 % | 1,04 | 178 | +19,9 % | −10,5 % | 1,89 | 12 | −36,4 % | +123 % |
| deux paliers 10 % → ×0,5, 20 % → ×0,25 | +29,7 % | −22,4 % | 1,32 | 145 | +19,7 % | −23,6 % | 0,84 | 180 | +19,9 % | −10,5 % | 1,89 | 12 | −34,3 % | +81 % |

## 21 paires (défaut du code) — frais et glissement doublés

| Variante | 2018-2022 : rendement/an | baisse max | Calmar | trades | 2023 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | 24/05/2026 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | hasard : pire baisse 1 fois sur 20 | hasard : résultat médian sur 3 ans |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| règle actuelle (sans profil) | +32,8 % | −21,6 % | 1,52 | 136 | +27,9 % | −33,8 % | 0,83 | 180 | +17,1 % | −10,4 % | 1,64 | 12 | −41,2 % | +118 % |
| profil prudent 10 % → ×0,5 (l'option) | +30,4 % | −20,5 % | 1,48 | 141 | +19,7 % | −22,0 % | 0,90 | 183 | +17,1 % | −10,4 % | 1,64 | 12 | −33,8 % | +88 % |
| voisin 8 % → ×0,5 | +27,9 % | −22,5 % | 1,24 | 144 | +22,8 % | −22,0 % | 1,03 | 183 | +19,3 % | −9,6 % | 2,01 | 12 | −35,5 % | +81 % |
| voisin 12 % → ×0,5 | +27,7 % | −24,2 % | 1,15 | 144 | +22,6 % | −23,9 % | 0,95 | 181 | +17,1 % | −10,4 % | 1,64 | 12 | −35,5 % | +89 % |
| voisin 15 % → ×0,5 | +28,9 % | −19,6 % | 1,48 | 138 | +23,9 % | −26,6 % | 0,90 | 177 | +17,1 % | −10,4 % | 1,64 | 12 | −36,3 % | +99 % |
| deux paliers 10 % → ×0,5, 20 % → ×0,25 | +28,8 % | −23,0 % | 1,25 | 143 | +17,5 % | −21,6 % | 0,81 | 175 | +17,1 % | −10,4 % | 1,64 | 12 | −33,1 % | +75 % |

## 46 paires (bot paper) — frais et glissement du bot (0,1 % + 0,1 % par côté)

| Variante | 2018-2022 : rendement/an | baisse max | Calmar | trades | 2023 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | 24/05/2026 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | hasard : pire baisse 1 fois sur 20 | hasard : résultat médian sur 3 ans |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| règle actuelle (sans profil) | +54,6 % | −29,2 % | 1,87 | 146 | +36,3 % | −31,2 % | 1,16 | 202 | +12,1 % | −11,9 % | 1,02 | 19 | −39,8 % | +209 % |
| profil prudent 10 % → ×0,5 (l'option) | +43,6 % | −21,5 % | 2,03 | 151 | +27,4 % | −20,8 % | 1,32 | 202 | +4,4 % | −11,7 % | 0,38 | 20 | −33,7 % | +155 % |
| voisin 8 % → ×0,5 | +40,3 % | −20,0 % | 2,01 | 150 | +29,8 % | −20,8 % | 1,44 | 202 | +5,3 % | −11,3 % | 0,47 | 20 | −32,8 % | +147 % |
| voisin 12 % → ×0,5 | +36,2 % | −20,1 % | 1,80 | 150 | +36,5 % | −20,7 % | 1,77 | 200 | +12,1 % | −11,9 % | 1,02 | 19 | −35,1 % | +156 % |
| voisin 15 % → ×0,5 | +53,0 % | −21,2 % | 2,50 | 146 | +30,3 % | −25,6 % | 1,18 | 209 | +12,1 % | −11,9 % | 1,02 | 19 | −37,1 % | +189 % |
| deux paliers 10 % → ×0,5, 20 % → ×0,25 | +43,3 % | −21,5 % | 2,02 | 151 | +27,4 % | −20,8 % | 1,32 | 202 | +4,4 % | −11,7 % | 0,38 | 20 | −34,1 % | +117 % |

## 46 paires (bot paper) — frais et glissement doublés

| Variante | 2018-2022 : rendement/an | baisse max | Calmar | trades | 2023 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | 24/05/2026 → 2026-11-22 : rendement/an | baisse max | Calmar | trades | hasard : pire baisse 1 fois sur 20 | hasard : résultat médian sur 3 ans |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| règle actuelle (sans profil) | +49,5 % | −29,1 % | 1,70 | 145 | +32,3 % | −31,5 % | 1,02 | 200 | +9,2 % | −11,8 % | 0,78 | 19 | −40,1 % | +186 % |
| profil prudent 10 % → ×0,5 (l'option) | +39,7 % | −21,4 % | 1,86 | 151 | +26,4 % | −20,7 % | 1,27 | 202 | +9,2 % | −11,8 % | 0,78 | 19 | −33,2 % | +134 % |
| voisin 8 % → ×0,5 | +35,6 % | −19,8 % | 1,80 | 153 | +22,1 % | −19,2 % | 1,15 | 206 | +3,3 % | −11,2 % | 0,29 | 20 | −33,1 % | +124 % |
| voisin 12 % → ×0,5 | +33,6 % | −20,0 % | 1,68 | 150 | +22,8 % | −22,2 % | 1,03 | 206 | +9,2 % | −11,8 % | 0,78 | 19 | −35,2 % | +116 % |
| voisin 15 % → ×0,5 | +43,4 % | −21,2 % | 2,04 | 149 | +26,9 % | −25,1 % | 1,07 | 206 | +9,2 % | −11,8 % | 0,78 | 19 | −38,2 % | +161 % |
| deux paliers 10 % → ×0,5, 20 % → ×0,25 | +39,7 % | −21,4 % | 1,86 | 151 | +26,4 % | −20,7 % | 1,27 | 202 | +9,2 % | −11,8 % | 0,78 | 19 | −34,3 % | +117 % |

## Verdict (règle fixée avant les mesures)

- **non** — 21 paires (défaut du code) : bat la règle actuelle sur 2018-2022 et depuis 2023
- **non** — 21 paires (défaut du code), frais doublés : bat la règle actuelle sur les deux périodes
- oui — 46 paires (bot paper) : bat la règle actuelle sur 2018-2022 et depuis 2023
- oui — 46 paires (bot paper), frais doublés : bat la règle actuelle sur les deux périodes
- **non** — 46 paires (bot paper) : les voisins 8 %, 12 % et 15 % font au moins aussi bien (plateau)

**Pas de proposition** : le profil prudent reste une option désactivée. Il réduit la baisse maximale, mais ne remplit pas toutes les conditions fixées d'avance.

## Limites

- Un backtest n'est pas une garantie de gain ; comparer toujours à BTC conservé sur la même période (`docs/STRATEGIES.md`).
- Le Calmar avantage mécaniquement un profil qui réduit la baisse : le rendement par an se lit à côté.
- Univers du bot paper : biais du survivant (cryptos liquides aujourd'hui, `docs/UNIVERS_CRYPTO.md`).
- La période jamais vue est courte : elle informe, elle ne décide pas.
