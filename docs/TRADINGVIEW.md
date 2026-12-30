# TradingView : ce que le bot en retient

Demande du propriétaire, le 30/12/2026 : lire la page des offres de TradingView,
en tirer « tous les renseignements et infos possibles pour le bot et les modèles
IA locaux », puis s'en servir « pour enrichir le fond du bot ».

Les pages publiques ont été lues : offres, conditions, aide, documentation.
Aucun
compte n'a été créé et aucun essai gratuit n'a été lancé : cela demande une
identité et une carte bancaire, que seul le propriétaire peut donner.

## Ce que ses conditions permettent

D'après ses [conditions d'utilisation](https://www.tradingview.com/policies/),
relues le 30/12/2026 :

| Usage | Permis ? |
| --- | --- |
| regarder ses graphiques soi-même | oui |
| afficher ses graphiques libres ([Lightweight Charts](https://github.com/tradingview/lightweight-charts), Apache 2.0), avec sa mention et un lien | oui : le panneau s'en sert déjà |
| lire ses pages ou ses données par un programme | non |
| entraîner, régler ou tester une IA avec ses contenus | non |
| faire décider ou passer des ordres par un programme à partir de ses données, alertes et webhooks compris | non |

Le bot ne lit donc rien chez TradingView et n'apprend rien de ses contenus. Il
garde ses sources : Binance pour les cryptos, Yahoo pour les autres marchés. Les
noms des outils et des techniques, eux, sont de la finance générale : le bot les
étudie ailleurs.

## Ce que le bot en a tiré

**58 sujets de plus à son École** (30/12/2026). Sa liste d'outils a servi de
liste de contrôle : ce que l'École n'enseignait pas encore y est entré, chacun
avec sa page libre de Wikipédia, vérifiée une à une. Le programme passe de 285 à
343 sujets ([ECOLE.md](ECOLE.md)).

| Famille | Sujets ajoutés |
| --- | --- |
| figures | figures chartistes, tête et épaules, double sommet, drapeau et fanion, tasse avec anse, figures en chandeliers, cassure |
| tracés et niveaux | ligne de tendance, point pivot, retracement de Fibonacci |
| sortes de graphiques | OHLC, Heikin Ashi, Renko, Kagi, points et figures |
| indicateurs | stochastique, Ichimoku, SAR parabolique, indicateur directionnel, OBV, CCI, MFI, Williams %R, VWAP, canaux de Donchian et de Keltner, profil de marché, intérêt ouvert, ligne avances-déclins |
| méthode | swing trading, trading simulé, calendrier économique, saisonnalité, ratios de Calmar et rendement-risque, rotation sectorielle |

Le bot et son modèle local les étudient comme les autres : cours, exercices,
examens. Aucun ne change la règle de trading sans une étude hors échantillon et
votre accord.

**Un modèle pour la plateforme de trading du panneau.** Ce que les traders
trouvent chez TradingView, construit ici avec les données du bot :

| Outil | Dans le bot |
| --- | --- |
| bougies, barres, ligne, Heikin Ashi, zoom, plein écran | déjà là (analyse d'une valeur) |
| une vingtaine d'indicateurs, retracements de Fibonacci, points pivots, jeux d'indicateurs | déjà là |
| achats et ventes du bot sur le graphique, stop et niveau d'achat | déjà là |
| rejeu de la règle, jour après jour | déjà là (`replay`) |
| backtest, comparé au bitcoin conservé | déjà là |
| calendrier économique, actualités par valeur | déjà là (Veille, Actualités) |
| listes de suivi, alertes de prix, filtres de marché, carte de chaleur, ordres depuis le graphique, plusieurs graphiques, dessins, rejeu bougie par bougie, statistiques de vos trades | fait le 30/12/2026 : page [« Trading manuel »](TRADING_MANUEL.md) |

## Ce que vous pouvez faire de votre côté

Un compte TradingView n'est pas nécessaire au bot. Si vous en voulez un pour
vous, ses [offres](https://www.tradingview.com/pricing/) vont, le 30/12/2026, de
12,95 $ par mois (Essential) à 199,95 $ (Ultimate), payés à l'année ; il existe
aussi une offre gratuite. À partir d'Essential, son
[connecteur d'IA](https://www.tradingview.com/mcp/docs) permet de poser vos
questions à une IA sur ses données, 10 fois par jour, avec les mêmes
interdictions : ni ordre automatique, ni entraînement.
