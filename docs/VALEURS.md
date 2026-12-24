# Toutes les valeurs, au même titre

Demande de l'utilisateur du 24/12/2026 : « tous les cryptos, les devises, les
matières premières, les indices, les actions, les obligations […] au même
titre », avec « le maximum de cryptos » et des informations « sur toutes les
valeurs sans exception ».

Avant, le tableau de bord, le menu, les graphiques et les actualités ne
parlaient que du bitcoin et des cryptos. Les cinq autres sections avaient leurs
propres pages, plus pauvres. Il n'y a plus qu'un modèle.

## Combien de valeurs

Aux clôtures du 23/12/2026. « Achetables » : par un accès connu, en petite
somme, avec assez d'historique et d'échanges pour la règle.

| Section | Suivies | Achetables | Exemples |
| --- | --- | --- | --- |
| Cryptos | 388 | 41 | toutes celles que Binance échange contre l'USDT |
| Devises | 93 | 40 | euro, yen, naira, franc CFA, paires croisées, indice du dollar |
| Matières premières | 33 | 14 | or, pétrole, cacao, café, cuivre, blé, uranium |
| Indices | 72 | 60 | S&P 500, CAC 40, Nikkei 225, Sensex, fonds de l'IA |
| Actions | 307 | 194 | Nvidia, Apple, TotalEnergies, Toyota, Sonatel et toute la BRVM |
| Obligations | 21 | 18 | États-Unis, Europe, pays émergents, entreprises |
| **Ensemble** | **914** | **367** | |

Une valeur suivie mais pas achetable garde toutes ses informations. Sa fiche
dit pourquoi elle ne s'achète pas : trop peu échangée, trop récente, ou aucun
accès connu en petite somme.

## Ce que chaque valeur dit

La même fiche pour le bitcoin, l'or ou Toyota, sur le panneau comme chez
Rachelle :

- **son cours**, dans son unité (dollar, once, points, yen…), et la date de sa
  dernière clôture ;
- **ses variations** : une séance, 7 jours, 30 jours, un an ;
- **sa tendance** : l'écart à sa moyenne de 150 séances ;
- **l'avis de la règle du bot**, en deux mots puis en une phrase ;
- **le cours à dépasser** pour un achat, et le stop qu'aurait un achat du jour ;
- **la part des frais** dans le risque, la **somme minimale**, où l'acheter ;
- **votre position fictive**, s'il y en a une ;
- **les actualités** qui la nomment.

| Avis | Ce qu'il veut dire |
| --- | --- |
| Achat possible | la clôture dépasse le plus haut des 30 séances d'avant, en tendance haussière |
| Achat, hors de portée | même chose, mais sans accès pour l'acheter en petite somme |
| Proche d'un achat | à moins de 3 % de ce niveau, et achetable |
| En hausse, attendre | au-dessus de sa moyenne, encore loin du niveau |
| En baisse | sous sa moyenne : la règle n'achète pas |
| Attend le bitcoin | une crypto, tant que le bitcoin est sous sa moyenne de 150 jours |
| Parité fixe | une monnaie tenue par sa banque centrale (franc CFA…) : pas de tendance |
| Trop récente | pas assez de séances pour en juger |

C'est la règle du bot, mesurée partout de la même façon. Ce n'est pas un
conseil, et seul l'essai du bot, sur ses cryptos, peut un jour mener à l'argent
réel ([`DEPLOIEMENT_REEL.md`](DEPLOIEMENT_REEL.md)).

## Où les voir

- **Tableau de bord** : une recherche, puis six cartes identiques (hausses et
  baisses, achats possibles, meilleure et pire séance, votre poche) ; vos deux
  portefeuilles côte à côte ; les achats et les ventes possibles de toutes les
  sections.
- **Toutes les valeurs** : une seule liste. Filtrer (achat possible, proches, en
  hausse, achetables, votre choix, détenues), trier, chercher.
- **Une page par section** : les mêmes cartes et les mêmes filtres.
- **Positions** : celles de vos sections, puis celles de l'essai du bot.
- **Graphiques** : vos deux portefeuilles, une valeur de chaque section, vos
  positions, et toute valeur que vous ajoutez.
- **Actualités** : 18 flux, au moins un par section. Chaque article est relié
  aux valeurs qu'il nomme ; un sujet sensible (piratage, sanction…) sur une
  valeur à vous donne une alerte.
- **Rachelle** : « où en est le cacao ? », « quelles actions acheter
  aujourd'hui ? », « actualités de Toyota ». Elle reconnaît les noms, les
  surnoms et les symboles, et écarte les mots courants (« or » la conjonction,
  « cours » d'anglais).

```text
python trendguard_bot.py valeurs                    # les six sections, résumées
python trendguard_bot.py valeurs toyota or shib     # la fiche de ces valeurs
python trendguard_bot.py valeurs devises            # une section
python trendguard_bot.py valeurs signaux            # ce que la règle achèterait aujourd'hui
```

## Faut-il tout acheter ? Non

Suivre toutes les valeurs informe. Les acheter toutes a fait perdre :
[`TOUTES_LES_VALEURS.md`](TOUTES_LES_VALEURS.md) rejoue la règle du bot, sans
la changer, avec de plus en plus de cryptos.

| Cryptos achetables | 2018-2022 : total, pire baisse | 2023 → 23/12/2026 : total, pire baisse |
| --- | --- | --- |
| Les 10 plus échangées du jour | +328 %, −21 % | +213 %, −22 % |
| Les 30 plus échangées | +496 %, −24 % | +110 %, −36 % |
| Les 50 plus échangées | +547 %, −27 % | +41 %, −41 % |
| Les 100 plus échangées | +378 %, −30 % | −24 %, −55 % |
| Toutes (388) | +372 %, −31 % | −9 %, −48 % |
| Les 46 étudiées (choisies après coup) | +781 %, −29 % | +234 %, −31 % |
| BTC conservé sans rien faire | +24 %, −81 % | +183 %, −65 % |

Élargir a servi les devises et les matières premières, sur les deux périodes ;
il a desservi les cryptos, les actions et les obligations. D'où les trois choix
de chaque section ([`SECTIONS.md`](SECTIONS.md)) : **Étudiées** (au départ),
**Toutes**, ou **Je choisis**. En argent fictif. Un résultat passé ne garantit
aucun gain.

## D'où viennent les cours

- **Cryptos** : Binance, en direct ; l'avis de la règle, lui, attend la clôture
  de minuit UTC.
- **Devises, matières premières, indices, actions, obligations** : Yahoo
  Finance, une lecture par jour après la clôture de New York (22:30 UTC). Un
  cours lu en pleine séance n'est pas une clôture : il ne compte pas.
- **BRVM** : les pages publiques de brvm.org ([`BRVM.md`](BRVM.md)). Le bot
  construit leur historique depuis le 24/11/2026 ; la règle s'y appliquera
  après 250 séances.
- **Un cours manquant** est dit : la valeur reste dans la liste, et le bot la
  redemande.

## Dans le code

| Module | Rôle |
| --- | --- |
| `trendguard/marches_elargis.py` | les marchés ajoutés le 24/12/2026, leur unité et leur accès |
| `trendguard/cryptos.py` | les cryptos de Binance ; jetons indexés et monnaies stables écartés |
| `trendguard/catalogue.py` | les mêmes informations pour toutes ; les six sections en bref |
| `trendguard/valeurs_noms.py` | reconnaître une valeur dans une phrase, la nommer dans les deux langues |
| `trendguard/valeurs.py` | la fiche en phrases : Rachelle et la commande |
| `panel/presse.py`, `panel/rachelle_presse.py` | les actualités reliées aux valeurs ; ce que Rachelle en dit |
| `panel/static/js/valeurs.js`, `liste.js`, `six.js`, `recherche.js` | noms et avis, cartes et liste, les six cartes, la recherche |
| `research/toutes_valeurs.py` | l'étude |

Un chiffre n'est calculé qu'à un endroit : le tableau de bord, une page de
section, « Vos sections » et Rachelle lisent le même catalogue
(`/api/overview`, `/api/values`, `/api/market`, `/api/sparks`).
