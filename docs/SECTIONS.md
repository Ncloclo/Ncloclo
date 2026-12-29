# Vos sections : votre choix, et la somme minimale

Demande de l'utilisateur du 24/12/2026 : ne plus se limiter au bitcoin.
Cryptos, devises, matières premières, indices, actions et obligations « au même
titre », avec le choix des sections, et la somme minimale selon le nombre de
valeurs de chacune. Ce que le panneau dit de chaque valeur :
[`VALEURS.md`](VALEURS.md).

- **Page « Vos sections »** du panneau (menu Mon bot) : combien il faut, votre
  choix, leur portefeuille fictif, où acheter, ce que dit l'étude.
- **Rachelle** : « quelle somme minimale pour 5 cryptos et 2 devises ? »,
  « avec 50 000 FCFA, que puis-je acheter ? », « combien faut-il pour l'or ? ».
- **Commande** : `python trendguard_bot.py sections` (voir plus bas).

Tout est en argent fictif. Le capital du bot (`docs/COMPTES.md`) n'est pas
touché : il reste sur ses cryptos, seul chemin vers l'argent réel
(`docs/DEPLOIEMENT_REEL.md`).

## La somme minimale

À chaque achat, la règle ne risque que 1 % du capital jusqu'au stop, et ne met
pas plus de 25 % du capital dans une valeur. Plus une valeur est agitée, plus
son stop est loin, plus l'achat est petit. Or un ordre trop petit est refusé
(5 USDT chez Binance, à l'achat comme à la revente), et un lot de change ne se
coupe pas. La somme minimale d'une valeur est celle où l'achat passe tout
juste : l'inverse exact de la taille calculée par le bot
(`trendguard/capital_minimum.py`).

Chaque section ouverte reçoit une poche, toutes égales. Donc :

- une valeur de plus dans une section n'ajoute rien, sauf si elle est plus
  exigeante que les autres : c'est elle qui fixe la taille de la poche ;
- une section de plus ajoute une poche entière ;
- **somme minimale = nombre de sections × la poche la plus exigeante.**

Aux clôtures du 23/12/2026, en USDT, sur toutes les valeurs achetables. Les
montants bougent chaque jour avec les stops : la page a ceux du jour.

| Valeurs par section | Cryptos | Devises | Matières premières | Indices | Actions | Obligations | Les six ensemble |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 22 | 22 | 22 | 22 | 22 | 22 | **131** |
| 2 | 44 | 22 | 22 | 22 | 22 | 22 | **259** |
| 3 | 44 | 22 | 22 | 22 | 22 | 22 | **262** |
| 5 | 44 | 2 156 | 25 | 22 | 22 | 22 | 12 936 |
| 10 | 49 | 2 790 | 37 | 22 | 22 | 22 | 16 740 |
| 20 | 57 | 4 000 | – | 22 | 22 | – | 24 000 |
| 30 | 95 | 4 285 | – | 22 | 22 | – | 25 710 |
| 50 | – | – | – | 25 | 22 | – | 30 720 |
| 100 | – | – | – | – | 34 | – | 30 720 |
| toutes | 1 100 (41) | 5 120 (40) | 60 (14) | 62 (60) | 322 (194) | 22 (18) | 30 720 |

Entre parenthèses : le nombre de valeurs achetables de la section. « – » : elle
en compte moins ; sa poche garde alors toutes les siennes.

- **Les devises par lot coûtent bien plus que tout le reste** : 36 des 40
  s'achètent par lot de 1 000 unités, sans levier, soit 2 000 à 5 000 USDT à
  elles seules. Quatre s'achètent en fonds, pour 22 USDT. La page le dit :
  « bien moins cher : 4 au lieu de 5 ».
- **Jours agités** : quand une valeur s'agite, son stop s'éloigne et l'achat
  rétrécit. La page donne aussi la somme qui suffisait 95 % des jours depuis un
  an : 176 USDT au lieu de 131 pour une valeur par section.
- **Achetable ne veut pas dire tout à la fois** : une poche tient de quatre à
  six positions.
- **Les frais fixes d'un courtier ne sont pas comptés.** Binance Stocks prend au
  moins 0,35 $ par ordre : sur un achat de 5 $, 7 % à l'aller et autant au
  retour. Pour que ces frais restent sous 10 % du risque, il faudrait une poche
  d'environ 820 $ pour un indice au stop à 3,4 %, et 3 100 $ pour des
  obligations au stop à 0,9 %.

## Où s'achète chaque section

Un seul accès est retenu par valeur, celui que les frais ne ruinent pas
(`trendguard/acces.py`, vérifié le 24/12/2026).

| Section | Suivies | Achetables | Accès retenu | Frais comptés, par côté |
| --- | --- | --- | --- | --- |
| Cryptos | 388 | 41 | Binance | 0,2 % |
| Devises | 93 | 40 | fonds cotés à New York (4 : euro, livre, dollar australien, indice du dollar) ; change en lots de 0,01 (36) | 0,05 % ; 0,01 % ou plus |
| Matières premières | 33 | 14 | jeton PAXG de Binance (or) ; fonds cotés à New York (12) ; un fonds de Londres (cacao) | 0,2 % ; 0,05 % |
| Indices | 72 | 60 | fonds cotés à New York | 0,05 % |
| Actions | 259 | 194 | jetons « bStocks » de Binance (88) ; titres cotés à New York (105) ; LVMH à l'unité | 0,2 % ; 0,05 % |
| Obligations | 21 | 18 | fonds cotés à New York | 0,05 % |

- **Suivies mais jamais achetées, même en fictif** : celles sans accès connu en
  petite somme (aluminium, café, coton, franc CFA, actions de la BRVM hors
  SGI…), et celles trop récentes (moins de 250 séances) ou trop peu échangées
  (cryptos à moins de 5 millions de dollars par jour), comme pour le bot.
- **Obligations, argent, pétrole, la plupart des devises** : rien au comptant
  sur Binance. Son seul jeton d'obligations est un fonds à levier (écarté).
- **L'euro et sept fonds d'indices** existent aussi en jetons sur Binance, mais
  leur stop est si proche que 0,4 % de frais aller-retour mangerait une grande
  part du risque : le jeton est signalé, le fonds est retenu.
- **À vérifier dans votre compte** : Binance réserve ses actions en jetons aux
  pays autorisés, sans en publier la liste ; l'ouverture d'un compte chez un
  courtier américain ou MetaTrader 5 dépend aussi du pays (`docs/COURTIERS.md`).

## Votre choix et le portefeuille fictif

- **Une section** : ouverte ou fermée. Dedans, **Étudiées** (au départ : les
  valeurs de l'étude, dont 46 cryptos), **Toutes**, ou
  **Je choisis**. Au départ, les six sont ouvertes, avec 1 000 USDT fictifs.
- **Toutes n'est pas mieux** : la même règle, avec les 388 cryptos, a perdu
  depuis 2023 ([`TOUTES_LES_VALEURS.md`](TOUTES_LES_VALEURS.md)). Élargir n'a
  servi que les devises et les matières premières.
- **Un choix est daté** : il vaut à partir de la clôture du jour (minuit UTC),
  jamais pour les jours d'avant.
- **Changer les sections ouvertes ou le capital** ouvre un nouvel essai ;
  l'ancien est gardé avec son résultat. Cocher une valeur n'en ouvre pas ; une
  valeur décochée déjà détenue reste gérée jusqu'à sa vente.
- **Chaque jour après minuit UTC**, avec le noyau de savoir, le portefeuille est
  rejoué depuis le premier jour de l'essai, avec la règle gelée du bot : mêmes
  cassures, mêmes stops, 1 % de la poche risqué par position. Chaque valeur suit
  son propre régime ; les cryptos, celui de BTC, comme le bot.
- **Un cours qui manque** : le dernier connu est gardé sept jours au plus, et
  redemandé. Une place fermée garde le sien quinze jours au plus.

## Ce que dit l'étude

`docs/SECTIONS_ETUDE.md` (`python -m research.sections`), protocole écrit avant
les mesures, sur les valeurs étudiées. Sans les actions, dont le passé est
flatté (choisies parmi les plus grandes d'aujourd'hui) :

| Portefeuille | 2018-2022, par an | Pire baisse | 2023 → 22/11/2026, par an | Pire baisse |
| --- | --- | --- | --- | --- |
| Une poche égale par section | +16,2 % | −14,5 % | +10,8 % | −10,4 % |
| Cryptos seules (la règle du bot) | +41,2 % | −25,4 % | +32,0 % | −33,6 % |
| BTC conservé sans rien faire | +4,3 % | −81,2 % | +39,9 % | −53,0 % |

- **Tout réunir n'a pas rapporté plus que les cryptos seules** : 35 à 40 % de
  leur gain annuel. Les pires baisses, elles, sont réduites de 43 % puis de
  69 %.
- **Les devises ont perdu sur les deux périodes** (−0,15 R puis −0,30 R par
  trade) ; les indices n'ont gagné que depuis 2023, les obligations qu'avant.
- **Avec moins de 200 USDT**, six poches achètent peu ou rien ; à partir de 500,
  elles font comme avec 10 000.
- Rien de tout cela ne garantit un gain. C'est pourquoi les sections vivent dans
  un portefeuille fictif, à côté du capital du bot.

## Commandes

```text
python trendguard_bot.py sections                              # vos sections, leur portefeuille fictif
python trendguard_bot.py sections minimum                      # somme minimale selon le nombre
python trendguard_bot.py sections minimum crypto=5 devises=2   # … pour ces nombres-là
python trendguard_bot.py sections minimum devises              # … pour une section, ou un marché : apple
python trendguard_bot.py sections avec 200                     # ce que 200 USDT permettent
python trendguard_bot.py sections lire                         # tout relire maintenant
```

## Dans le code

| Module | Rôle |
| --- | --- |
| `trendguard/acces.py` | où s'achète chaque marché, à quels frais, à partir de quel ordre |
| `trendguard/capital_minimum.py` | somme minimale d'un marché, d'une section, d'un choix |
| `trendguard/sections.py` | votre choix, daté, à côté du verrou du bot (`.sections.json`) |
| `trendguard/sections_rejeu.py` | la règle du bot rejouée sur toutes les sections (sa propre boucle, `trend_strategy.backtest`) |
| `trendguard/sections_suivi.py` | lecture quotidienne (`data_sections/`) et portefeuille fictif |
| `trendguard/sections_texte.py` | les phrases, en français et en anglais |
| `trendguard/sections_vue.py` | page du panneau et commande |

Réduit aux cryptos, ce rejeu rend exactement le backtest du bot
(`tests/test_sections.py`). Le choix est un droit du panneau
(`SELECT_SECTIONS`), qui ne permet rien sur le capital du bot ni sur l'argent
réel.

## Sources

- Actions en jetons de Binance : <https://www.binance.com/en/learn/bstocks>
- Binance Stocks (vraies actions, frais fixes) :
  <https://www.binance.com/en-ZA/learn/binance-stocks>
- Achat par fractions chez Alpaca, dès 1 $ :
  <https://docs.alpaca.markets/us/docs/fractional-trading>
- Taille d'un lot MetaTrader 5 : <https://www.mql5.com/en/blogs/post/779060>
- Ordres minimums de Binance : ses filtres publics, relus chaque semaine.
- Cours : Binance (cryptos), Yahoo Finance (autres marchés).
