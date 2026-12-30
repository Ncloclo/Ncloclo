# TrendGuard + V29.6 — Bots de trading Binance Spot

> ⚠️ Logiciel de trading automatisé : risque de perte en capital. Les
> performances passées ne garantissent pas les performances futures. Validez
> toujours en **paper**, puis sur le **testnet Binance**, avant tout capital
> réel.

Le dépôt contient deux stratégies partageant le même moteur d'exécution
sécurisé :

| | **TrendGuard** (recommandée) | V29.6 intraday |
| --- | --- | --- |
| Code | `trendguard_bot.py` et paquet `trendguard/` | `v29/intraday/` (`python -m v29`), rangé à part |
| Style | Suivi de tendance, portefeuille multi-actifs, journalier | Signaux multi-modules, une paire, 1 h |
| Validation | Données réelles 2018→2026, hors échantillon, walk-forward | Aucun avantage démontré |
| Risque | 1 % du capital par trade | 1 % par trade |

## Organisation du code

Une seule commande à retenir : `python trendguard_bot.py <commande>` (liste
complète : `python trendguard_bot.py --help`). Le code est rangé par rôle ;
détail module par module dans [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md),
sommaire de tous les documents dans [`docs/README.md`](docs/README.md), dernier
diagnostic du code dans [`docs/DIAGNOSTIC_CODE.md`](docs/DIAGNOSTIC_CODE.md).

| Dossier | Contenu |
| --- | --- |
| `trendguard_bot.py` | point d'entrée unique : bot, panneau, outils |
| `trendguard/` | le bot TrendGuard : stratégie, décision, anticipation, autonomie, alertes, veille, diagnostic |
| `v29/` | moteur d'exécution Binance commun (ordres, stops, base, verrou) et bot V29.6 |
| `panel/` | panneau de contrôle : serveur local, Rachelle, interface web |
| `research/` | études reproductibles (adaptation, palier de risque, sélection, robustesse, examen) et diagnostic du code |
| `tests/` | tests Python et tests dans le navigateur |
| `docs/` | rapports, études, audit, diagnostic du code, revues hebdomadaires |
| `templates/` | gabarit de la page d'animation du rejeu |
| `serveur/` | installer le bot sur un serveur distant, et la commande `trendguard` de ce serveur |

## TrendGuard

### Règles

1. **Régime** : entrées autorisées seulement si BTC clôture au-dessus de sa
   moyenne 150 jours ; en régime baissier, les stops ouverts sont resserrés.
2. **Entrée** : clôture au-dessus du plus haut des 30 clôtures précédentes,
   momentum 90 j positif, liquidité suffisante ; candidats classés par momentum.
3. **Stop** : initial à 3 × volatilité, puis trailing « chandelier » à 5 ×
   volatilité sous le plus haut (2 × en régime baissier), évalué à la clôture.
4. **Taille** : **1 % du capital risqué par trade** ; max 8 positions, 6 % de
   risque cumulé, 25 % du capital par position. Pas d'achat si la position,
   revendue à son stop, vaudrait moins que le minimum de Binance (5 USDT + 5 %).
   Le bot fonctionne ainsi dès 100 USDT comme avec 10 000 ; sous 50 USDT, il
   refuse de plus en plus d'achats
   ([`docs/PETIT_CAPITAL.md`](docs/PETIT_CAPITAL.md)).
5. **Levier** : aucun, le bot trade au comptant. Chaque semaine, il rejoue sa
   stratégie avec un levier fixe (1,25× à 3×) ou adaptatif, emprunt compté, et
   sa règle fixée d'avance n'en permet aucun : sans levier, la pire baisse
   depuis 2023 atteint déjà −34 % ([`docs/LEVIER.md`](docs/LEVIER.md)).

### Résultats

Détails complets : [`docs/TRENDGUARD_REPORT.md`](docs/TRENDGUARD_REPORT.md).

Données Coin Metrics, 24 actifs dont plusieurs effondrés (FTT, EOS, NEO…).
Frais 0,1 % + slippage 0,1 % par côté. Paramètres choisis sur 2018-2022,
puis **gelés** et testés une seule fois sur 2023→mai 2026 :

| Période | CAGR | Max DD | Sharpe | Trades | Gagnants | Gain moy. | Perte moy. |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 2018-2022 (conception) | +44,1 % | −24,6 % | 1,22 | 161 | 49 % | +4,2 R | −1,03 R |
| **2023-2026 (hors échantillon)** | **+40,0 %** | **−33,4 %** | **1,22** | 176 | 36 % | +3,9 R | −1,02 R |
| BTC achat-conservation 2023-2026 | +57,0 % | −49,1 % | 1,19 | — | — | — | — |

- Les 144 variantes de paramètres testées en conception sont toutes rentables :
  le résultat ne tient pas à un réglage chanceux.
- En walk-forward (ré-optimisation tous les 6 mois), la stratégie fait +45,8 %
  par an avec un drawdown max de −28 %.
- À ne pas attendre : un taux de réussite élevé. La stratégie gagne 36 à 49 % de
  ses trades, mais un gain moyen vaut environ 3,8 fois une perte moyenne.
- Il faut accepter des séries de 7 à 12 pertes consécutives et des drawdowns de
  25 à 35 %.
- Pour plus de stabilité, `TG_RISK_PCT=0.005` donne −18 % de drawdown pour +28 %
  par an.

### Auto-diagnostic et adaptation ([`docs/ADAPTATION.md`](docs/ADAPTATION.md))

`python trendguard_bot.py diagnose` analyse, sans passer d'ordre :

- **le système** : horloge et latence vers Binance, bot actif, disque ;
- **les données** : retards, trous, prix aberrants, liquidité ;
- **le marché** : régime BTC, hésitation, volatilité ;
- **les signaux du jour** ;
- **le portefeuille** : risque engagé, corrélations, scénarios de krach ;
- **la santé de la stratégie** : l'avantage statistique existe-t-il encore ?
  Avec la probabilité historique de finir en gain sur 12, 24 et 36 mois ;
- **les résultats réels du bot comparés à l'historique**, par un test
  statistique ;
- **les alternatives** : un tournoi de sept stratégies sur les 24 derniers mois
  indique si TrendGuard reste compétitive.

Le bot relance ce diagnostic tous les 7 jours (`TG_AUTO_DIAGNOSE_DAYS`) et
notifie en cas d'alerte.

Les règles ne changent que par l'évolution encadrée, après des épreuves
strictes : sur données réelles, les adaptations « apprises des résultats
récents » font moins bien hors échantillon. Seul un **profil prudent**
optionnel est proposé (`TG_DD_THROTTLE=0.10:0.5` : risque divisé par 2
au-delà de 10 % de baisse). Il réduit la pire baisse de −33,6 % à −24,2 % sur
2023-2026, pour +32 % par an au lieu de +37 %.

### Sélection des cryptos et prise de bénéfice ([`docs/SELECTION.md`](docs/SELECTION.md))

Le bot achète ET vend : chaque position est revendue quand la clôture passe sous
son stop suiveur, qui monte avec le prix et verrouille le gain. `python -m
research.selection --cache data_binance` compare, avec le protocole habituel
(choix sur 2018-2022, vérification sur 2023 → aujourd'hui), le bot sur ses 21
cryptos, l'auto-sélection des 10 (ou 14) plus rentables, et trois prises de
bénéfice fixes (+3 R, +5 R, moitié à +3 R). Aucune ne bat la référence sur les
deux périodes : le bot garde ses 21 cryptos par défaut (« Sélection auto » du
panneau) et laisse courir ses gains ; la « Sélection manuelle » part des 10 plus
rentables, à ajuster soi-même.

### Laboratoire de stratégies ([`docs/STRATEGIES.md`](docs/STRATEGIES.md))

`python trendguard_bot.py lab --cache data_binance` répond, sur les données
Binance, à la question « le bot peut-il apprendre et adopter la meilleure
stratégie ? » :

- **Tournoi de 7 stratégies** définies à l'avance : trois horizons de suivi de
  tendance, deux filtres de régime, une rotation de momentum et un retour à la
  moyenne. Toutes risquent 1 % par trade, avec les mêmes frais et plafonds.
  Aucune ne bat TrendGuard à la fois sur 2018-2022 et sur 2023-2026.
- **Taux de réussite élevé ≠ rentabilité** : le retour à la moyenne gagne 61 à
  69 % de ses trades pour une espérance quasi nulle.
- **Chef d'orchestre** : confier le capital, tous les 6 mois, à la meilleure
  stratégie des 24 derniers mois a fait moins bien que TrendGuard seule sur les
  deux périodes.
- **Le succès se mesure sur la durée** : 80 % des fenêtres de 12 mois finissent
  en gain et 92 % des fenêtres de 24 mois (2019-2026, sans garantie pour
  l'avenir).

### Panneau de contrôle (`python trendguard_bot.py panel`)

Application web locale, ouverte dans le navigateur (VS Code : « TrendGuard —
panneau de contrôle ») :

- **AUTO** démarre l'automatisation du bot, relancé seul s'il plante,
  **ARRÊTER** l'arrête proprement (fin du cycle en cours, état enregistré, stops
  Binance laissés en place) et sans relance. En Live, une confirmation est
  demandée ;
- **Démo** et **Live**, à côté, ouvrent la page **Comptes** : le compte Démo
  (argent fictif, 10 000 USDT ou la somme de votre choix), le compte Live
  (votre compte Binance) et le capital du bot, la seule somme dont il dispose.
  Passer en Live demande cinq étapes et une phrase recopiée ; les clés et les
  verrous restent à votre main ([`docs/COMPTES.md`](docs/COMPTES.md)) ;
- **Actualités** : bandeau qui défile lentement en haut du tableau de bord (il
  s'arrête sous la souris) ; un clic ouvre la page Marchés et actualités :
  capitalisation crypto, dominance du bitcoin, indice Peur & Avidité, indices
  boursiers, or, pétrole, dollar et taux sur un mois, plus fortes hausses et
  baisses des cryptos du bot, et les articles des dernières 48 h (crypto et
  finance, en français et en anglais) avec les cryptos du bot qu'ils citent.
  Sources publiques sans clé : CoinDesk, Cointelegraph, Decrypt, Journal du
  Coin, Cryptoast, CNBC, Le Monde, Google Actualités, CoinGecko, alternative.me,
  Yahoo Finance ;
- **Rachelle, l'assistante** (bouton en bas à droite, sur toutes les pages) :
  fenêtre de dialogue polie et chaleureuse sur les objectifs du bot, les marchés
  crypto et financiers (avec les chiffres du moment), le trading, la connexion
  et la configuration d'un téléphone, l'utilisation de l'interface et l'accès au
  panneau. Réponse immédiate tirée des données du bot ; quand la question le
  mérite, les agents du bot l'approfondissent (`docs/RACHELLE.md`) : ce qu'il
  sait déjà, vos documents, encyclopédies, travaux de recherche, forums, réseaux
  sociaux, web, Google Actualités, YouTube, pièces jointes, modèle local et IA
  en ligne approuvées ; chaque phrase vérifiée, réponses harmonisées et notées,
  itinéraire affiché (`PANEL_ASSISTANT_IA=false` pour s'en passer).
  Garde-fou appliqué avant toute réponse : une clé, un mot de passe, un code ou
  une phrase de récupération collés sont masqués sans jamais quitter la page,
  avec le conseil de les révoquer ; toute demande qui toucherait à la sécurité
  (révéler une clé ou le `.env`, contourner une protection, ouvrir un port,
  activer les retraits, déplacer des fonds) est refusée poliment en une phrase.
  Rachelle ne voit que des données publiques et ne peut rien modifier ;
- **Anticipation** (tableau de bord) : ce que le bot fera probablement à la
  prochaine clôture, avec les cours du moment et les mêmes règles que le bot
  (`anticipation.py`). Ventes possibles : niveau exact du stop, distance au
  cours, probabilité, gain ou perte verrouillés. Achats possibles : niveau à
  dépasser, probabilité, et ce qui bloquerait l'achat (plafond de risque, marché
  baissier, crypto non sélectionnée…). Plus le niveau de BTC sous lequel le bot
  n'achèterait plus, le risque engagé et le pire cas si tous les stops étaient
  touchés, et des conseils en phrases simples. Probabilités indicatives
  (volatilité de chaque crypto, temps restant), jamais une prévision de prix ;
  les règles ne changent pas ;
- **Ce que pense le bot** (tableau de bord) : sa décision du jour expliquée et
  les cryptos proches d'un signal d'achat. Une actualité sensible (piratage,
  retrait, régulation) qui cite une crypto détenue s'affiche dans les alertes ;
- **Graphiques** : capital, régime BTC et chaque position en temps réel ; un
  clic ouvre le détail, comme sur une plateforme de trading. Barre d'outils
  rangée par groupes : unité de temps (15 min à 1 jour), affichage (bougies,
  barres, Heikin Ashi, ligne), échelle (prix, logarithmique, %) et
  indicateurs : 26, rangés par famille, expliqués en une phrase, avec des
  modèles prêts (Essentiel, Tendance, Élan, Volatilité, Volume, Ichimoku,
  Règle du bot). Sur le prix : moyennes mobiles 20, 50 et 200, moyennes
  exponentielles, VWAP, Ichimoku, Supertrend, SAR, Bollinger, Keltner,
  Donchian, points pivots, Fibonacci. Dans des panneaux synchronisés dessous
  (zoom, défilement, curseur) : volume, RSI, MACD, stochastique, ADX, MFI,
  OBV, CCI, Williams %R, ROC, ATR. Et la règle du bot elle-même, calculée par
  la stratégie : cassure de 30 jours, momentum de 90 jours. Une légende
  vivante donne les valeurs sous le curseur ; une lecture technique de la
  dernière bougie explique chaque signal (haussier, baissier, à surveiller)
  et rappelle que le bot ne suit que sa règle et ses stops. La courbe du
  capital a son panneau de baisse depuis le plus haut, le régime BTC son
  écart à la moyenne de 150 jours. Tous les achats du bot sont marqués d'une
  flèche ▲ au prix payé, sur le graphique de la crypto (intervalle choisi pour
  que l'achat reste visible) et sur la courbe du capital ; les ventes d'une
  flèche ▼. Le bot inscrit chaque achat à l'instant où il a lieu : le panneau
  l'annonce aussitôt (« Achat en temps réel ») et redessine les graphiques ;
- **Toutes les valeurs** : 914 valeurs suivies (cryptos, devises, matières
  premières, indices, actions, obligations) dans une seule liste, avec les mêmes
  informations : cours, variations, tendance, avis de la règle, somme minimale,
  où l'acheter ([`docs/VALEURS.md`](docs/VALEURS.md)) ;
- **Cryptos**, **Devises**, **Matières premières**, **Indices**, **Actions** et
  **Obligations** : une page par section, sur un seul modèle. Chaque valeur a sa
  carte (cours, variation, courbe sur 1 mois à 5 ans, avis de la règle) et sa
  fiche (graphique, niveau à dépasser, stop, volatilité, position fictive). Hors
  cryptos, argent fictif seulement : aucun ordre réel ;
- **Celles du bot**, dans la page Cryptos : les cryptos qu'il peut acheter (21
  par défaut), la raison de son choix et sa rentabilité sur 2 ans (achats ET
  ventes), filtres (sélectionnées, détenues, surveillées, bloquées) et
  recherche. **Choix des cryptos du bot**
  (il n'en achète une que sur son signal, en marché haussier) : « Sélection
  auto » (par défaut, recommandée) : toutes les cryptos suivies, cochées,
  meilleur résultat historique ([`docs/SELECTION.md`](docs/SELECTION.md), sur
  les 21 cryptos d'origine, de 2023 au 27/09/2026 : +37,2 % par an, baisse max
  −33,6 %, contre +15,5 % par an avec les 10 plus rentables ; BTC conservé
  sur la même période : +54,5 % par an, baisse max −53 % ; résultats passés,
  sans garantie) ; ou « Sélection
  manuelle » : les 10 cryptos les plus rentables sur 2 ans (bénéfice des achats
  et des ventes) cochées au départ, à cocher ou décocher soi-même ; le bot
  n'achète que les cryptos cochées. Une crypto décochée
  déjà détenue reste gérée jusqu'à sa vente ;
- **Vos sections** (menu Mon bot) : la somme minimale selon le nombre de
  valeurs de chaque section, en USDT ou dans votre monnaie ; votre choix de
  sections et de valeurs ; leur portefeuille fictif, une poche égale par
  section ; où s'achète chaque valeur. Le capital du bot n'est pas touché, et
  l'étude le dit : tout réunir a moins rapporté que les cryptos seules, avec des
  baisses bien plus petites ([`docs/SECTIONS.md`](docs/SECTIONS.md)) ;
- **Trading manuel** (menu Trading, ou le bouton en haut) : vos propres ordres,
  en argent fictif, sur toutes les valeurs des six sections. Ordres au marché,
  limites et stops, taille calculée d'après le risque, graphiques où dessiner et
  déplacer ses niveaux, alertes, filtre des marchés, bilan comparé au bitcoin,
  exercice sur le passé. Aucun ordre réel ne part de cette page
  ([`docs/TRADING_MANUEL.md`](docs/TRADING_MANUEL.md)) ;
- **Trading auto** (menu Trading, ou le bouton en haut) : une équipe d'agents
  fait vivre seule une bourse fictive sur les six sections, une réunion par
  jour. Chaque section suit la technique qu'une étude lui a trouvée, ou reste en
  dehors si rien n'y gagne ; les IA conseillent et sont notées, un gestionnaire
  du risque tranche. En pause tant que vous ne l'avez pas mise en service
  ([`docs/TRADING_AUTO.md`](docs/TRADING_AUTO.md),
  [`docs/TECHNIQUES.md`](docs/TECHNIQUES.md)) ;
- **Pays du monde** : les 87 pays classés par MSCI (revue de juin 2026 :
  développé, émergent, frontière, autonome), rangés par région, chacun avec son
  principal indice (49 pays ; sinon le fonds coté à New York qui suit son
  indice MSCI), sa devise face au dollar et les chiffres de la Banque mondiale
  (revenu, croissance, inflation, chômage, dette, solde courant ; API ouverte,
  relue chaque semaine). Les indices des pays sont aussi dans la page Indices
  ([`docs/PAYS.md`](docs/PAYS.md)) ;
- **BRVM** (bourse régionale de l'UEMOA, à Abidjan) : indices, activité du
  marché et toutes les actions cotées, lus après chaque séance sur les deux
  pages publiques de brvm.org ; le bot construit l'historique séance après
  séance ([`docs/BRVM.md`](docs/BRVM.md)) ;
- **Bourses du monde** (menu Bourses et courtiers) : les 28 grandes places de
  cotation (NYSE, Nasdaq, Euronext, Londres, Tokyo, Shanghai, Johannesburg,
  Lagos, Casablanca, BVMAC…), chacune avec sa séance (heure locale et heure de
  chacun), ses indices et leur tendance, son régulateur et l'accès depuis votre
  pays ; le Nigeria, le Kenya, le Maroc et la BVMAC lus sur leurs pages
  officielles après chaque séance, comme la BRVM ; la règle du bot mesurée sur
  chaque place ([`docs/BOURSES.md`](docs/BOURSES.md)) ;
- **Votre profil** : votre pays, votre fuseau horaire et votre monnaie
  (`TG_PAYS`, `TG_FUSEAU`, `TG_DEVISE` ; Côte d'Ivoire, Abidjan et FCFA par
  défaut). Le bot parle de votre situation, où que vous soyez : heures des
  bourses dans votre heure, accès aux bourses et aux courtiers depuis votre
  pays, capital dans votre monnaie (une soixantaine)
  ([`docs/PROFIL.md`](docs/PROFIL.md)) ;
- **Analyste** (menu Veille et analyses) : la méthode du prompt système
  TrendGuard v1.2 appliquée chaque jour aux 17 matières premières (régime,
  conseil d'experts, probabilité, invalidation, trois raisons d'avoir tort),
  notée à son échéance et calibrée par des prévisions d'entraînement ; avec une
  IA activée, le prompt complet lui est envoyé. Information seulement
  ([`docs/ANALYSTE.md`](docs/ANALYSTE.md)) ;
- **Vidéos** (menu Veille et analyses) : chercher sur YouTube avec votre clé
  (`trendguard_bot.py videos cle`), lire une vidéo au bon moment, garder vos
  moments clés ([`docs/VIDEOS.md`](docs/VIDEOS.md)) ;
- **Atelier** (menu Réglages et outils) : donner au bot textes, documents,
  images, vocaux et vidéos, lus sur ce PC
  ([`docs/ATELIER.md`](docs/ATELIER.md)). L'École du bot étudie sans arrêt huit
  matières au même titre (trading, finance et les six sections), passe un examen
  chaque semaine, reconnaît ce qu'est chaque contenu, le contrôle et dit ce
  qu'il en fait ([`docs/ECOLE.md`](docs/ECOLE.md)). Une technique de trading est
  rejouée puis éprouvée ([`docs/ETUDE.md`](docs/ETUDE.md)). Le Conseiller
  propose, vous validez ([`docs/CONSEILLER.md`](docs/CONSEILLER.md)) ;
- **Paiement** (menu, sous Réglages) : les moyens de payer, d'être payé et
  d'envoyer de l'argent dans le pays de l'appareil et sa zone (paiement
  mobile, cartes de débit et prépayées, passerelles en ligne, banque, envoi
  d'argent, passage aux USDT du bot) ; pays reconnu sur l'appareil (fuseau,
  langue), ou ville trouvée par « Me localiser » si vous l'autorisez, sans
  service extérieur. Le bot n'encaisse rien
  ([`docs/PAIEMENTS.md`](docs/PAIEMENTS.md)) ;
- **Langue** : le panneau et Rachelle prennent la langue officielle du pays de
  l'appareil (anglais complet ; allemand, espagnol, portugais, russe, chinois
  et arabe pour l'essentiel ; les autres langues par la traduction de
  l'appareil dans Chrome) ; autre choix dans Réglages ▸ Affichage
  ([`docs/LANGUES.md`](docs/LANGUES.md)) ;
- **Courtiers** (menu Bourses et courtiers) : comptes de démonstration seulement
  (MetaTrader 5 pour les devises, l'or et les indices ; compte papier Alpaca
  pour les actions américaines ; testnets des plateformes crypto), un compte
  réel étant refusé ; plan miroir à blanc (aucun ordre envoyé) ; cours des
  cryptos du bot comparés à dix autres plateformes toutes les six heures ;
  annuaire des courtiers ([`docs/COURTIERS.md`](docs/COURTIERS.md)) ;
- **Indicateurs de marché** (page Veille) : VIX, indice du dollar, taux US à 10
  ans et courbe 10 ans − 3 mois, lus chaque jour après la clôture de New York.
  Information seulement : aucun filtre tiré d'eux n'a passé l'étude
  ([`docs/MACRO.md`](docs/MACRO.md)) ;
- **Menu** : six groupes titrés (Mon bot ; Trading ; Les six sections ; Veille
  et analyses ; Bourses et courtiers ; Réglages et outils, Paiement juste sous
  Réglages) ; sous le titre de chaque page, ce qu'elle contient ; Veille et
  Réglages rangés en parties titrées ; au téléphone, quatre raccourcis en bas et
  « Menu » pour toutes les pages ;
- **Temps de réflexion** : chaque passage d'une rubrique ou d'une sélection à
  une autre (onglet, filtre, tri, graphique détaillé, intervalle) affiche une
  icône de chargement pendant au moins 3 s, avec une barre de progression,
  pendant que les données se chargent réellement ; Rachelle réfléchit au moins 3
  s, jusqu'à 6 s pour une question et une réponse longues. Réglable dans
  Réglages ▸ Affichage (3 s, 1 s ou aucun) ;
- **Positions**, **Veille**, **Journal** et **Réglages** (démarrage avec
  l'ordinateur, test des alertes, thème clair ou sombre, accès depuis un
  téléphone) ;
- **Centre de sécurité** (Réglages) : accès au panneau, essais de mot de passe
  ratés, mode, présence des clés (jamais leur valeur), droit de retrait, `.env`
  privé, arrêt d'urgence, relance automatique, disponibilité du bot sur 7
  jours (à corriger sous 95 %), alimentation, disque et mémoire du PC (mêmes
  seuils que le rapport quotidien), alertes (à corriger si le dernier envoi
  d'un canal a échoué). Après 5 mots de passe ratés en 10 min, l'adresse est
  bloquée 5 min.

Rachelle répond aussi à « Que va faire le bot ce soir ? » (anticipation et
conseils) et « Suis-je en sécurité ? » (centre de sécurité et bonnes
pratiques).

Le panneau lit la base du bot sans la modifier et ne passe aucun ordre réel.
Sans bot ni réseau, `--demo` affiche des données fictives.

Compatibilité : Windows, Linux et macOS (Python et un navigateur). Sur un
téléphone Android ou un iPhone connecté au même Wi-Fi : créer le mot de passe
avec `python trendguard_bot.py set-panel-password` (saisie masquée, accès Wi-Fi
proposé), lancer `python trendguard_bot.py panel --host 0.0.0.0` (ou redémarrer
l'ordinateur), ouvrir l'adresse affichée, puis « Ajouter à l'écran d'accueil » :
le panneau s'ouvre comme une application. Il n'y a pas de fichier APK : il
faudrait publier le panneau sur Internet en HTTPS, ce qui exposerait la commande
du bot.

### Alertes par e-mail et WhatsApp (`trendguard/alerts.py`)

`python trendguard_bot.py alerts configurer` (saisie masquée des mots de passe)
puis `python trendguard_bot.py alerts tester`. Les alertes partent sur Telegram,
par e-mail (SMTP, par exemple Gmail avec un mot de passe d'application) et sur
WhatsApp (CallMeBot, gratuit pour un usage personnel, ou Twilio). Par défaut,
seules les alertes critiques (arrêt d'urgence, retrait officiel d'une crypto
détenue, alerte forte de la veille, PC portable sur batterie depuis une minute,
puis chargeur rebranché) partent par e-mail et WhatsApp ; `ALERT_LEVEL=all` y
ajoute le résumé quotidien. Un canal en panne ne ralentit jamais le trading ;
une alerte critique ratée faute de réseau est renvoyée dès qu'il revient. Un
canal dont le mot de passe est refusé trois fois de suite n'essaie plus qu'une
fois par jour, pour ne pas faire bloquer votre compte de messagerie ; il reprend
dès qu'un bon mot de passe est enregistré, et le bouton « Tester » envoie
toujours.

**Alertes d'anticipation** (`TG_ANTICIPATION=true` par défaut) : dans les 3
heures avant la clôture de 00:00 UTC, le bot prévient une seule fois par crypto
et par soir quand une vente ou un achat devient probable (60 % ou plus) : « 📉
Vente probable ce soir : ADA si la clôture passe sous 0,2700 ». Elles partent
sur Telegram, et par e-mail et WhatsApp avec `ALERT_LEVEL=all`. Rien n'est
avancé : la décision reste celle de la clôture.

### Bot autonome, rusé, qui explique ses choix (`autonomy.py`)

**Autonome.** Le bouton AUTO du panneau lance un superviseur (`python
trendguard_bot.py supervise`) qui démarre le bot et le relance tout seul s'il
s'arrête sur une erreur (attente de 10 s, puis 30 s, 1 min… jusqu'à 10 min,
alerte au 3e plantage d'affilée) ou s'il ne donne plus signe de vie pendant 30
min. Avec `python trendguard_bot.py autostart on` (ou l'interrupteur « Démarrer
avec l'ordinateur » des Réglages), le bot et le panneau démarrent à chaque
ouverture de session : clé « Run » de Windows (sans droits administrateur),
services systemd de l'utilisateur sous Linux, LaunchAgents sous macOS. Tant que
le bot tourne, l'ordinateur ne se met pas en veille tout seul
(`TG_KEEP_AWAKE=false` pour l'autoriser ; l'écran peut s'éteindre, fermer le
capot reste possible). ARRÊTER (ou `python trendguard_bot.py stop`) est
respecté : aucune relance, même au prochain démarrage de l'ordinateur, jusqu'au
prochain AUTO.

**Disponibilité** (`uptime.py`). À chaque reprise après plus d'une heure sans
cycle, le bot note l'arrêt et sa cause probable (PC éteint ou en veille, bot
figé, Internet coupé, arrêt demandé) ; au premier démarrage, les arrêts passés
sont reconstitués d'après son journal. Un arrêt non demandé déclenche une
alerte critique (e-mail compris) avec la durée, l'heure et le conseil pour
l'éviter. Réglages ▸ Autonomie affiche le temps de marche sur 24 h et 7 jours,
hors arrêts demandés.

**Apprentissage libre** (`learning.py`,
[`docs/APPRENTISSAGE.md`](docs/APPRENTISSAGE.md)). Apprendre, s'adapter, ruser
et s'informer sont libres, rapides et précis : le bot apprend l'écart
achat/vente et la profondeur normaux du carnet de chaque crypto (relevés toutes
les 10 min le temps de les apprendre, puis toutes les heures) et diffère un
achat dès qu'un carnet s'écarte de sa normale ; il compare chaque probabilité
annoncée à la clôture et corrige les suivantes ; il relit les annonces
officielles de Binance toutes les heures. Un seuil appris n'est jamais plus
large que le seuil fixe, et aucune décision n'est avancée.

**Évolution encadrée** (`evolution.py`,
[`docs/EVOLUTION.md`](docs/EVOLUTION.md)). Chaque jour après la décision, le bot
cherche un meilleur réglage (cassure, stops, lecture du marché) et le soumet à
cinq épreuves : deux époques, frais doublés, énigmes des crises passées, plateau
et hasard. Le plus simple qui les réussit toutes est adopté, puis mis à l'essai
30 jours. Réussi, le bot monte de niveau (Apprenti, Compagnon, Expert, Maître :
plus de liberté, épreuves plus dures) ; raté, retour aux anciens réglages et un
niveau de moins. Il peut aussi porter son risque par achat de 1 % à 2 %, un cran
de 0,25 % à la fois, seulement si son analyse le justifie (meilleur sur les deux
époques, pire baisse et hasard loin de l'arrêt d'urgence), le capital près de
son plus haut et le marché haussier ; il redescend aussitôt à 1 % à la première
alerte (`TG_RISK_MAX_PCT=0.01` : jamais plus de 1 %). Premier examen, le 30
septembre 2026 : il garde 1 %, car un tirage malchanceux sur 20 à 1,25 %
frôlerait l'arrêt d'urgence (section 6 de
[`docs/ADAPTATION.md`](docs/ADAPTATION.md)). Nombre de positions, arrêt
d'urgence et passage en réel restent hors de sa portée. `python
trendguard_bot.py evolution` affiche le niveau, le palier et
l'historique ; `TG_EVOLUTION=false` garde des réglages fixes.

**Rapport quotidien et recommandations appliquées** (`report.py`,
`maintenance.py`, [`docs/RAPPORT.md`](docs/RAPPORT.md)). Chaque jour à 00:30
UTC, le bot applique d'abord seul les recommandations sûres et réversibles :
veille du PC sur secteur « Jamais » (réglages d'origine gardés, `rapport
restaurer`), sauvegarde vérifiée de sa base (`restaurer-base` la remet en place
si la base s'abîme), droits du fichier des secrets,
secrets masqués dans les journaux et l'historique des commandes. Il installe
aussi les améliorations que vous avez validées sur GitHub (Pull Request
fusionnée par vous, contrôles au vert), avec contrôle de démarrage, redémarrage
et retour automatique en arrière en cas de problème ; jamais un changement que
vous n'avez pas validé. Puis il fait une analyse profonde de lui-même (sécurité,
santé, stratégie, compétences, code et journal) : le rapport s'affiche dans
Réglages ▸ Rapport quotidien et Rapport de sécurité, et part par e-mail
(complet) et WhatsApp (résumé). Il refait l'analyse et le rapport aussitôt après
une compétence acquise (réglage ou palier de risque changé par l'évolution
encadrée). Sécurité contrôlée chaque nuit : secrets, clé Binance (droits
superflus, âge, adresse à autoriser), dossier hors du nuage, chiffrement du
disque, mises à jour de Windows, pare-feu, antivirus. Une routine Claude Code
propose chaque nuit au plus une amélioration testée du code en Pull Request, à
valider d'un clic.

**Rusé à l'achat, discipliné à la vente.** Avant chaque achat, le bot lit le
carnet d'ordres de Binance. Écart achat/vente supérieur à 0,5 %
(`TG_MAX_SPREAD`), carnet vide, ou moins de 3 fois le montant de l'achat proposé
à moins de 1 % du prix (krach éclair, manipulation, maintenance) : l'achat est
différé et réessayé toutes les 5 minutes pendant 6 heures
(`TG_ENTRY_RETRY_HOURS`), puis abandonné. Un prix momentanément illisible est
traité de la même façon, au lieu de faire perdre l'achat du jour. La taille est
toujours recalculée au prix réel : un achat différé ne risque jamais plus de 1
%. Les ventes, elles, ne sont jamais retardées. Le stop de clôture reste
invisible du marché (aucun ordre posé à ce niveau) et le stop catastrophe est
placé plus bas : une mèche qui « chasse les stops » ne fait pas sortir le bot.

**Il explique ses choix.** Chaque jour, la carte « Ce que pense le bot » du
tableau de bord résume sa décision (régime du marché, achats, ventes, cryptos
proches d'un signal d'achat), et chaque carte de la page Cryptos dit pourquoi le
bot détient, achète ou ignore cette crypto : pas de cassure (avec la hausse
encore nécessaire), tendance de fond négative, trop peu échangée, bloquée par la
veille, plafond de risque atteint. Le filtre « Surveillées » montre les
candidates.

Ce que le bot ne fait pas : changer seul ses règles après quelques résultats.
Les études du dépôt ([`docs/ADAPTATION.md`](docs/ADAPTATION.md),
[`docs/STRATEGIES.md`](docs/STRATEGIES.md)) montrent que ces « adaptations »
font moins bien que les règles fixes sur la période qu'elles n'ont pas vue. Son
intelligence est ailleurs : auto-diagnostic hebdomadaire de son avantage
statistique, veille officielle Binance et avis des IA, revue hebdomadaire par
Claude Code, qui propose les changements par PR sans jamais les appliquer seule.

### Animation du rejeu (`trendguard/replay_animation.py`)

`python trendguard_bot.py animation` rejoue le vrai bot, jour après jour, sur
les clôtures réelles de Binance (depuis le 1er janvier 2025 par défaut), puis
ouvre une page HTML animée : le marché de chaque crypto avec les achats, les
ventes et les stops du bot, le régime BTC, le capital face au BTC conservé, la
décision de chaque jour étape par étape et le portefeuille paper actuel du bot.
Les prix et les décisions sont réels ; les ordres sont simulés (capital fictif
de 10 000 USDT). Aucune clé API, aucun ordre. Options : `--start`, `--end`,
`--capital`, `--out`, `--no-open`.

La page tient en un seul fichier, sans serveur : style, script et données y
sont intégrés. Elle ne fait aucune requête hormis les polices (politique de
sécurité du contenu) et se pilote au clavier : Espace, ← →, Début et Fin, et
les flèches sur un graphique pour lire chaque jour. Le gabarit est dans
`templates/` (HTML, CSS et JavaScript séparés).

En ligne : <https://ncloclo.github.io/Ncloclo/>, régénérée chaque nuit à
00:30 UTC par GitHub Actions (`.github/workflows/pages.yml`) à partir des
données publiques de Binance (`data-api.binance.vision`, sans clé).
Activation unique sur GitHub : Settings ▸ Pages ▸ Source : « GitHub Actions ».
La section du portefeuille paper n'y figure pas : la base du bot reste sur ce
PC.

### Veille de marché par IA (`trendguard/market_watch.py`)

Chaque jour, pendant que le bot tourne :

1. **Annonces officielles Binance**, lues sans IA : une crypto dont Binance
   annonce le retrait de la cote, ou la suppression de sa paire USDT, n'est
   plus achetée pendant 90 jours. La veille ne vend jamais une position
   détenue : une alerte conseille de la vendre avant la date du retrait.
2. **Actualités** (Google Actualités, CoinDesk, Cointelegraph, Decrypt), indice
   Fear & Greed et parité USDC/USDT.
3. **Analyse par les IA, en parallèle** : Claude, GPT, Gemini, DeepSeek,
   Mistral, Kimi, Perplexity (recherche web en direct) et Grok, selon les clés
   présentes dans `.env`. Un événement doit citer une source réellement
   collectée qui nomme la crypto ; une alerte demande l'accord d'au moins deux
   IA.
4. **Mémoire** : les résumés des 7 derniers jours sont redonnés aux IA, et
   l'avis de chaque IA est comparé au cours réel 7 jours plus tard. Son poids
   dans le consensus suit sa fiabilité mesurée, après 30 avis vérifiés.

Aucune IA ne passe d'ordre ni ne bloque un achat : un message manipulateur
publié sur un forum n'a aucun effet sur le trading. Le rapport s'affiche dans
le journal (`[VEILLE]`), part sur Telegram en cas d'alerte et apparaît dans
`diagnose`.

```bash
python trendguard_bot.py watch set-key claude   # clé d'IA en saisie masquée
python trendguard_bot.py watch check            # teste chaque IA configurée
python trendguard_bot.py watch                  # rapport du jour
python trendguard_bot.py watch --no-ai          # sans IA (mots-clés seulement)
```

Sans clé d'IA, la veille fonctionne quand même : annonces officielles et
mots-clés. Chaque IA facture ses appels, à raison d'un rapport par jour.

### Noyau de savoir (`trendguard/savoir.py`, [`docs/SAVOIR.md`](docs/SAVOIR.md))

Toutes les 15 minutes, dans un processus à part, le bot lit la presse
spécialisée, Investing.com (ses flux RSS publics seulement), Google et Bing
Actualités, le forum Hacker News, le réseau social Mastodon, les tendances de
CoinGecko, l'indice Fear & Greed (avec tout son historique depuis 2018) et, si
des clés sont enregistrées, l'avis des IA. Chaque texte devient une
connaissance datée ; le noyau grandit à chaque lecture.

Chaque source est jugée sur les cours réels, 7 jours après chacun de ses avis :
« fiable » ou « trompeuse » seulement après 20 semaines et avec 99 % de
certitude. L'avis des seules sources prouvées peut reporter un achat, jamais
plus (ni vente, ni achat, ni risque en plus, ni règle changée) ; chaque report
est vérifié et le bot les suspend s'ils coûtent plus qu'ils n'évitent. Bilan
dans le panneau (Veille ▸ Noyau de savoir), dans le rapport quotidien et avec
`python trendguard_bot.py savoir`.

### Prompt maître appliqué ([`docs/PLATEFORME.md`](docs/PLATEFORME.md))

Les exigences du « prompt maître » (plateforme IA, finance quantitative,
risque, trading) servent de grille : ce que le bot faisait déjà, ce qui a été
ajouté, ce qui viendra. Ajouts du 6 octobre : régimes de marché et conditions
où la stratégie gagne le moins ([`docs/REGIMES.md`](docs/REGIMES.md)), garde
« NO TRADE » avant les achats (données, krach, perte du jour, disque), analyse
après chaque trade (leçon, meilleur et pire moment), risque d'un jour du
portefeuille (VaR, CVaR). Deuxième phase : qualité des données notée avant
chaque décision, tests de résistance des positions (krachs, crise de
liquidité, décrochage de l'USDT), attribution des résultats (page Positions),
calendrier des grandes annonces américaines (page Veille, information), et
registre des expériences rejouables avec la carte du modèle
(`python trendguard_bot.py registre carte`). Étape 2 : contrats entre les
modules ([`docs/CONTRATS.md`](docs/CONTRATS.md)), porte d'exécution
déterministe avant chaque achat, journal d'audit infalsifiable
(`python trendguard_bot.py audit`), mode sûr
(`python trendguard_bot.py mode-sur on|off`). Étape 3 : journal financier
en tables reliées dans la base du bot, chaque trade traçable jusqu'à ses
données ([`docs/DONNEES.md`](docs/DONNEES.md),
`python trendguard_bot.py donnees lignee`), sauvegarde de la nuit réellement
relue. Étape 4 : noyau cognitif ([`docs/COGNITIF.md`](docs/COGNITIF.md)) ; le
bot fait lui-même son « analyse et diagnostic expert »
(`python trendguard_bot.py expert`, et chaque nuit), propose sans jamais agir,
et Rachelle en résume le résultat. Étape 5 : comité de onze agents financiers
([`docs/AGENTS.md`](docs/AGENTS.md)), qui donne chaque nuit un avis motivé et
consultatif sur les cryptos que la règle propose d'acheter
(`python trendguard_bot.py comite aave`) ; éprouvé sur 8 ans, il ne ferait
pas mieux que la règle en décidant seul, il reste donc consultatif. Étape 6 :
socle multi-modèles d'IA ([`docs/MODELES.md`](docs/MODELES.md),
`python trendguard_bot.py modeles`) : une IA n'entre en service qu'après un
banc d'évaluation réussi ; la mieux notée répond, sa réponse est vérifiée, une
IA en panne est remplacée (repli noté), un secret ne sort jamais du PC ;
aucune clé d'IA aujourd'hui, donc rien n'est présenté comme disponible.
Étape 7 : cœur d'intelligence financière ([`docs/FINANCE.md`](docs/FINANCE.md),
`python trendguard_bot.py finance aave`) : chaque nuit, chaque crypto analysée
(qualité, indicateurs, régime, scénarios, prévisions de fréquence évaluées à
30 jours) et dite « signal », « à surveiller » ou « pas de trade », sans
jamais changer une décision.
Étape 8 : moteur quantitatif ([`docs/MOTEUR_QUANT.md`](docs/MOTEUR_QUANT.md),
`python trendguard_bot.py quant`) : le laboratoire statistique, consultatif ;
dernier rapport ([`docs/QUANT.md`](docs/QUANT.md)) : rendements non normaux,
volatilité qui se regroupe, signal seul peu prédictif, avantage tiré de la
gestion des trades (gain moyen +4,37 R contre une perte moyenne de −0,97 R).
Étape 9 : moteur de stratégie
([`docs/MOTEUR_STRATEGIE.md`](docs/MOTEUR_STRATEGIE.md),
`python trendguard_bot.py regle`) : la règle écrite en fiche (langage sûr,
versionnée, verrouillée sur le code), validée « prête pour le backtest » et
vérifiée chaque nuit contre la règle exécutée (0 écart sur 2017-2026) ; pour
chaque crypto, la condition d'achat qui manque.
Étape 10 : moteur de backtest
([`docs/MOTEUR_BACKTEST.md`](docs/MOTEUR_BACKTEST.md),
`python trendguard_bot.py validation`) : la règle rejouée avec un manifeste
reproductible, des données contrôlées, des coûts, un glissement et des achats
en retard éprouvés, la capacité, les régimes, des achats au hasard pour
comparer et une statistique qui tient compte des essais ; dernier rapport
([`docs/VALIDATION.md`](docs/VALIDATION.md)) : valide, prête pour le moteur de
risque. Un backtest n'est jamais une garantie de performance future.
Étape 11 : moteur de risque ([`docs/MOTEUR_RISQUE.md`](docs/MOTEUR_RISQUE.md),
`python trendguard_bot.py risque`) : avant et après les achats de chaque
décision, le risque du portefeuille mesuré (VaR calibrée, perte au-delà,
queue, corrélations, liquidité, budget, contributions, stress et choc qui
déclencherait l'arrêt d'urgence), gardé au journal ; sans évaluation valide
du jour, aucun achat (les ventes restent permises).
Étape 12 : moteur de portefeuille
([`docs/MOTEUR_PORTEFEUILLE.md`](docs/MOTEUR_PORTEFEUILLE.md),
`python trendguard_bot.py portefeuille`) : à chaque décision, poids,
concentration, risque engagé et part de chaque crypto dans le risque, comparés
à d'autres répartitions ; jamais de rééquilibrage ; la taille des achats de la
règle (même risque jusqu'au stop) éprouvée sur deux époques
([`docs/PORTEFEUILLE.md`](docs/PORTEFEUILLE.md)).
Étape 13 : critères d'acceptation du paper
([`docs/ACCEPTATION_PAPER.md`](docs/ACCEPTATION_PAPER.md),
`python trendguard_bot.py acceptation`) : 44 critères mesurés sur le bot ou
prouvés par des tests, note pondérée, observation et paper comparé au
backtest de la même période ; un seul critère bloquant raté suffit à bloquer.
Étape 14 : moteur de politiques
([`docs/MOTEUR_POLITIQUE.md`](docs/MOTEUR_POLITIQUE.md),
`python trendguard_bot.py politique`) : les règles d'achat en registre
versionné et expliqué ; une politique illisible bloque ; même décision que la
porte d'exécution, vérifiée à chaque achat.
Étape 15 : moteur d'autorisation
([`docs/MOTEUR_AUTORISATION.md`](docs/MOTEUR_AUTORISATION.md),
`python trendguard_bot.py autorisation`) : qui peut faire quoi, refus par
défaut, séparation des tâches ; armer le réel, le risque, les secrets et le
code restent à vous seul ; chaque action du panneau est vérifiée.
Étape 16 : porte d'exécution
([`docs/PORTE_EXECUTION.md`](docs/PORTE_EXECUTION.md),
`python trendguard_bot.py porte`) : validation finale juste avant l'ordre
(rien n'a changé depuis le contrôle), règles de Binance en réel, une seule
route d'achat, chaos de 10 000 demandes sans ordre non autorisé ; examen
AC-001 à AC-050.
Étape 17 : exécution réelle par paliers
([`docs/DEPLOIEMENT_REEL.md`](docs/DEPLOIEMENT_REEL.md),
`python trendguard_bot.py deploiement`) : paper, réel simulé, réel contrôlé
(2 achats par jour, 40 % du capital par jour, capital plafonné), production
limitée, production ; seul votre réglage `TG_PALIER_REEL` fait monter d'un
palier.
Étape 18 : plan de contrôle
([`docs/PLAN_DE_CONTROLE.md`](docs/PLAN_DE_CONTROLE.md),
`python trendguard_bot.py controle`) : santé de 18 services, incidents
regroupés par cause avec leur procédure, objectifs de service, sauvegardes
(RPO, RTO), superviseur borné ; il voit, il n'agit pas.
Étape 19 : gouvernance des modèles
([`docs/APPRENTISSAGE_CONTINU.md`](docs/APPRENTISSAGE_CONTINU.md),
`python trendguard_bot.py apprentissage`) : registre et fiches des modèles,
dérive mesurée, frontières de l'apprentissage vérifiées ; l'évolution est
gelée en réel contrôlé.
Étape 20 : cybersécurité ([`docs/CYBERSECURITE.md`](docs/CYBERSECURITE.md),
`python trendguard_bot.py cyber`) : inventaire sans secret, adresses Internet
du code sur une liste blanche, intégrité du code et des bibliothèques,
réponse prévue à chaque risque ; jamais offensif.
Étape 21 : interface ([`docs/INTERFACE.md`](docs/INTERFACE.md)) : chaque
commande du panneau classée (aucune n'exécute un ordre), fraîcheur des
données, « Pourquoi ? » sous chaque réponse de Rachelle, lecture à voix haute.
Étape 22 : recherche et connaissances ([`docs/RECHERCHE.md`](docs/RECHERCHE.md),
`python trendguard_bot.py recherche`) : rang, confiance et validité de
chaque source, verdict de chaque affirmation, contradictions ; seule
Binance peut bloquer un achat.
Étape 24 : mémoire ([`docs/MEMOIRE.md`](docs/MEMOIRE.md),
`python trendguard_bot.py memoire ETH`) : un graphe de connaissances
reconstruit depuis les sources de vérité, chaque fait avec sa source et ses
dates.
Étape 25 : modèle du monde ([`docs/MONDE.md`](docs/MONDE.md),
`python trendguard_bot.py monde`) : ce que le bot voit, ce qui a changé, le
raisonnement du jour, et « et si le marché perdait 20 % ? » sans probabilité
inventée.
Étape 26 : intelligence causale ([`docs/CAUSAL.md`](docs/CAUSAL.md),
`python trendguard_bot.py causal`) : ce qui cause quoi dans la règle, éprouvé
par intervention dans le simulateur, avec son niveau de preuve.
Étape 27 : objectifs ([`docs/OBJECTIFS.md`](docs/OBJECTIFS.md),
`python trendguard_bot.py objectifs`) : le chemin jusqu'au réel, objectif
par objectif, qui doit agir, et une estimation en fourchette (jamais une
promesse).
Étape 28 : jumeau numérique ([`docs/JUMEAU.md`](docs/JUMEAU.md),
`python trendguard_bot.py jumeau`) : l'essai paper rejoué par le
simulateur, un Monte-Carlo dont la convergence est vérifiée, les crises
rejouées, une panne injectée, la sensibilité aux réglages.
Étape 29 : perception ([`docs/PERCEPTION.md`](docs/PERCEPTION.md),
`python trendguard_bot.py perception`) : ce que le bot voit du marché,
source par source, daté, recoupé ; ce qui manque est dit inconnu.
Gouvernance ([`docs/GOUVERNANCE.md`](docs/GOUVERNANCE.md),
`python trendguard_bot.py gouvernance`) : qui est responsable de quoi, qui
peut quoi, les frontières vérifiées dans le code et dix portes de qualité.
Étapes 30 et 31 : ingénierie et exploitation
([`docs/INGENIERIE.md`](docs/INGENIERIE.md), `python trendguard_bot.py
ingenierie`) :
chaque changement du code tracé et testé, les versions figées comparées à
celles du PC ; le bot n'écrit jamais son propre code.
Étape 32 : fiabilité ([`docs/SRE.md`](docs/SRE.md), `python trendguard_bot.py
sre`) :
anomalies, prévisions de panne, capacité et remédiations proposées ; seule
la relance du bot est automatique.
Cadre de priorités et de dépendances
([`docs/FEUILLE_DE_ROUTE.md`](docs/FEUILLE_DE_ROUTE.md),
`python trendguard_bot.py chantiers portes`) : chaque composant prouvé, et
une porte du réel mesurée chaque jour ; fermée, aucun achat réel.
Spécification des contrats de données ([`docs/CONTRATS.md`](docs/CONTRATS.md)) :
types communs, validateur, versions et migrations ; audit corrélé (chaque
achat remonte à sa décision et à son contrôle du risque) ; bougies vérifiées ;
chaque décision note où s'arrêtent ses données (pas de regard vers le futur).

### Bot libre (`trendguard/libre.py`, [`docs/LIBRE.md`](docs/LIBRE.md))

À votre demande, un second portefeuille fictif agit librement à côté du bot
principal : il apprend chaque jour quelles sources du noyau de savoir voient
juste, se fait son propre avis, achète et vend seul, et révise ses propres
règles chaque semaine. Il ne touche jamais au bot principal ni à l'argent
réel ; les deux capitaux s'affichent côte à côte pour juger sur pièces.

### Revue hebdomadaire par Claude Code

Chaque lundi, un agent Claude Code dans le cloud relit la veille, le
diagnostic et le laboratoire des stratégies, fait ses propres recherches sur
le web, revoit le code, puis ouvre une Pull Request avec un rapport en
français (`docs/revues/`). Il ne fusionne jamais : vous décidez. Il ne change
la stratégie que si une variante bat TrendGuard sur 2018-2022 **et** sur
2023 à aujourd'hui, jamais le risque de 1 % par trade.

Son environnement n'a pas accès à Binance : GitHub Actions
(`.github/workflows/donnees.yml`) prépare ses données le lundi à 00:40 UTC
sur la branche `donnees` (veille, diagnostic, laboratoire, historique
Binance). Réglages de l'agent : <https://claude.ai/code/routines>.

### Bibliothèques du bot

Le bot a son propre jeu de bibliothèques Python, dans le dossier `.venv` à côté
du code : les versions de `requirements-docker.txt`, celles que GitHub teste à
chaque envoi. Elles sont séparées de celles des autres logiciels du PC, qui
gardent les leurs. Toute commande `python trendguard_bot.py …` passe d'elle-même
par ce dossier ; s'il n'existe pas, le bot tourne avec les bibliothèques du PC.

Première installation, ou mise à jour quand les versions testées changent (bot
et panneau arrêtés, dans le dossier du bot). Sous Windows, le dossier `.venv`
est créé avec le Python 3.12 géré par uv (la version de la CI), rangé dans
votre profil : il ne dépend d'aucun autre logiciel.

```powershell
uv python install 3.12                                                         # une seule fois
& "$env:APPDATA\uv\python\cpython-3.12-windows-x86_64-none\python.exe" -m venv .venv
.venv\Scripts\python -m pip install -r requirements-docker.txt ruff pip-audit mypy==2.4.1  # Windows
.venv/bin/python -m pip install -r requirements-docker.txt ruff pip-audit mypy==2.4.1      # Linux, macOS
```

Avec `just` : `just install`, puis `just check` (Ruff, types, tests Python,
pages web dans Chrome), `just dev` (panneau) et `just journal` (journal en
direct).

Chaque nuit, le rapport quotidien vérifie que ces bibliothèques sont aux
versions testées et sans faille connue, et dit quoi faire sinon. Il ne les
installe jamais lui-même. Une faille qu'une bibliothèque empêche encore de
corriger (ccxt exige des versions exactes de ses propres bibliothèques) est
signalée sans alarme, jusqu'au jour où sa nouvelle version accepte la
correction, ou se passe de la bibliothèque fautive : le rapport le dit alors.
Dans ce second cas, la fautive reste installée après la mise à jour :
désinstallez-la (`.venv\Scripts\python -m pip uninstall orjson`, par exemple).
`python trendguard_bot.py rapport failles` fait le même contrôle sur les
versions testées ; c'est celui de GitHub.

### Utilisation

```bash
python trendguard_bot.py strategy download --data data          # historique Coin Metrics
python trendguard_bot.py strategy research --data data          # régénère le rapport
python trendguard_bot.py docs                                   # tous les réglages du fichier .env
RUN_MODE=paper python trendguard_bot.py run                     # paper, prix réels Binance
python trendguard_bot.py replay --data data --start 2025-06-01  # paper rejoué sur l'historique réel
python trendguard_bot.py status                                 # état du portefeuille
python trendguard_bot.py comptes                                # vos comptes : Démo, Live, capital du bot
python trendguard_bot.py diagnose                               # auto-diagnostic complet (lecture seule)
python trendguard_bot.py verify                                 # sans clé : test réel des ordres du jour, sans envoi
python trendguard_bot.py set-keys                               # clés API vérifiées par Binance, saisie masquée
python trendguard_bot.py lab --cache data_binance               # tournoi des stratégies + méta-apprentissage
python -m research.selection --cache data_binance               # auto-sélection et prise de bénéfice
python -m research.palier --cache data_binance                  # palier de risque 1 → 2 %, arrêt d'urgence
python -m research.robustness --cache data_binance              # robustesse : coûts, réglages, hasard
python -m research.exam --cache data_binance                    # examen : intelligence et ruse
python trendguard_bot.py animation                              # animation du bot sur les prix réels Binance
python trendguard_bot.py panel                                  # panneau de contrôle (navigateur)
python trendguard_bot.py set-panel-password                     # accès depuis un téléphone (saisie masquée)
python trendguard_bot.py supervise                              # bot relancé seul en cas de plantage
python trendguard_bot.py journal                                # journal du bot en direct (Ctrl+C : le bot continue)
python trendguard_bot.py autostart on                           # démarrage avec l'ordinateur (off : retiré)
python trendguard_bot.py stop                                   # arrêt propre, sans relance
python trendguard_bot.py restaurer-base                         # base abîmée : remet la dernière sauvegarde
python trendguard_bot.py alerts configurer                      # alertes e-mail et WhatsApp
```

### Dans VS Code

1. Ouvrez le dossier du projet, puis installez l'extension **Python** (proposée
   automatiquement).
2. Lancez `Terminal ▸ Exécuter la tâche… ▸ Installer les dépendances`.
3. Copiez `.env.example` en `.env`. Les réglages par défaut conviennent pour le
   mode paper. Un nombre s'y écrit avec un point ou une virgule, un choix par
   `oui`/`non` ou `true`/`false` ; une limite d'argent que le bot ne peut pas
   lire l'empêche de démarrer, et il dit laquelle. Le bot ne lit ce fichier
   qu'à son démarrage : après un changement, cliquez sur **ARRÊTER**, puis sur
   **AUTO**. Le centre de sécurité (« Réglages appliqués ») nomme ceux qui
   attendent encore.
4. Ouvrez `Exécuter et déboguer`, choisissez une configuration, puis appuyez sur
   **F5** :
   - **TrendGuard — paper (prix réels Binance)** : le bot en continu, lancé
     sans débogueur. Sous débogueur, une exception ou un point d'arrêt le met
     en pause sans prévenir ;
   - **TrendGuard — un seul cycle** : une décision, puis arrêt ;
   - **TrendGuard — rejeu paper 12 mois** : télécharge l'historique et le
     rejoue ;
   - **TrendGuard — animation du rejeu** : page animée du bot sur les prix
     réels Binance, ouverte dans le navigateur ;
   - **TrendGuard — statut du portefeuille** ;
   - **Tests (pytest)**.

Live, testnet d'abord :

```bash
python trendguard_bot.py set-keys     # répondre 1 (testnet) : clés en saisie masquée
BINANCE_TESTNET=true RUN_MODE=live ENABLE_LIVE_TRADING=true \
LIVE_TRADING_CONFIRMATION=I_UNDERSTAND_RISK python trendguard_bot.py run
```

Ne tapez jamais une clé dans une commande : elle resterait dans l'historique du
terminal (le rapport quotidien l'y masque s'il la trouve).

Compte réel :

1. Créez la clé API sur Binance **sans droit de retrait**, limitée à l'adresse
   IP du serveur.
2. Enregistrez l'API Key et la Secret Key par saisie masquée :
   `python trendguard_bot.py set-keys`. Dans VS Code, c'est la tâche
   « Binance — enregistrer les clés API ». Binance vérifie d'abord les clés
   (lecture du compte, aucun ordre) : des clés inversées ou appartenant au
   testnet sont corrigées automatiquement, et rien n'est écrit si Binance les
   refuse. Les clés ne passent ni par l'écran ni par l'historique du terminal.
   Une clé déjà montrée dans une conversation ou une capture est refusée (le bot
   en garde l'empreinte, jamais la clé) : créez-en une neuve.
   `BINANCE_TESTNET` ne concerne que le mode réel : le paper suit toujours le
   vrai marché.
3. Lancez `python trendguard_bot.py verify` : droits de la clé (retrait
   interdit, trading autorisé), soldes, validation des ordres par Binance et
   simulation des achats du jour. **Aucun ordre n'est passé.** Sans clé, la
   commande fait déjà un test réel en lecture seule : connexion, règles
   Binance des 21 paires, et ordres du jour construits aux pas de quantité et
   de prix réels (capital simulé : `TG_MAX_CAPITAL` ou `TG_PAPER_CAPITAL`).
4. Fixez le capital du bot, la somme en USDT que vous lui confiez : page
   « Comptes » du panneau, ou `TG_MAX_CAPITAL`. Le bot gère alors un sous-compte
   virtuel (cette somme, plus ses propres gains et pertes), quel que soit le
   solde réel du compte. L'arrêt d'urgence s'applique à ce capital.
5. Passez en Live, page « Comptes » (en terminal : `comptes live`). Tout est
   vérifié, la porte du réel comprise ; ce qui manque est dit.

Le bot prend ses décisions une fois par jour, juste après la clôture de 00:00
UTC. Il appelle **exactement les mêmes fonctions** que le backtest. Un test
vérifie la parité exacte : mêmes trades, même PnL, même equity.

S'il a été arrêté plusieurs jours, le bot rattrape au redémarrage les clôtures
manquées : il réévalue chaque stop jour par jour (trailing compris) et vend au
prix actuel toute position dont le stop a été franchi pendant l'arrêt. Il ne
prend aucune entrée sur un jour passé.

Chaque position est protégée à deux niveaux :

- le **stop de clôture** de la stratégie, qui fixe le risque de 1 % ;
- un **stop catastrophe** `STOP_LOSS` posé sur Binance, 1 × volatilité plus
  bas, remonté avec le trailing. Il protège d'un krach entre deux clôtures.

Au-delà de 40 % de baisse depuis le plus haut, l'arrêt d'urgence bloque les
achats (`TG_KILL_DRAWDOWN`) ; les positions restent protégées par leurs stops.
Il se lève seul, avec prudence, après 60 jours (`TG_KILL_RESUME_DAYS` ; `0` :
jamais seul) si le marché est redevenu haussier et que le dernier
auto-diagnostic ne conclut pas à la perte de l'avantage de la stratégie : le
plus haut repart du capital actuel et le risque par achat reste divisé par deux
pendant 90 jours. Une seule fois par an : un deuxième arrêt dans l'année attend
votre décision. Pour le lever sans attendre, arrêtez le bot puis lancez `python
trendguard_bot.py resume` : la commande est refusée tant que le bot tourne, car
il réécrirait son état au cycle suivant. En réel, elle relance aussi les achats
d'une paire arrêtée (une vente d'urgence refusée par Binance, par exemple) ;
`status` et la décision du jour nomment ces paires et la raison.

**Une seule instance par compte Binance.** Un verrou empêche deux bots de
partager la même base sur une même machine. Il ne peut rien contre deux
machines ou deux copies du projet. En mode réel, le bot refuse donc de
démarrer s'il trouve sur le compte des ordres à son nom qu'il ne connaît pas :
une autre instance tourne peut-être. Si c'est votre base qui a été perdue,
relancez une seule fois avec `TG_ALLOW_RECOVERY=true` pour reprendre ces
positions.

### Heure du bot = heure de Binance

Le bot ne se fie pas à l'horloge du PC. Il mesure l'écart avec l'heure du
serveur Binance au démarrage, puis toutes les heures (en paper comme en réel),
et vit à l'heure de Binance pour :

- la décision quotidienne et la clôture des bougies (00:00 UTC chez Binance) ;
- l'horodatage des ordres signés : Binance refuse ceux qui s'écartent de plus
  de 10 s. Un ordre refusé pour cette raison (-1021) est renvoyé une fois
  après recalage, avec le même identifiant ;
- les dates enregistrées et les journaux, millisecondes comprises.

La mesure compare l'heure du serveur au milieu de l'aller-retour réseau et
retient la requête la plus rapide. L'erreur reste sous un demi aller-retour
(± 0,2 s sur une connexion à 430 ms). La méthode de ccxt, elle, se trompe
d'un demi aller-retour de plus. Le démarrage et chaque battement de cœur
affichent l'écart, par exemple `heure Binance (PC en retard de 1,3 s sur
Binance)`.

Régler l'horloge du PC reste conseillé. Si le service de temps Windows est
arrêté, lancez ces commandes dans un PowerShell **administrateur** :

```powershell
sc.exe config w32time start= auto
net start w32time
w32tm /config /manualpeerlist:"time.windows.com,0x9" /syncfromflags:manual /update
w32tm /resync /force
```

### Pannes réseau

- Chaque bougie journalière est demandée trois fois avant d'être déclarée
  indisponible.
- Si les données d'une crypto **détenue** manquent, la décision du jour est
  reportée au cycle suivant, au lieu de vendre la position comme si elle avait
  été retirée de la cote. Le stop catastrophe posé sur Binance reste actif. Une
  notification part si le blocage dure plus d'une heure.
- Une paire injoignable ne bloque pas la surveillance des autres positions.
- Si un cycle reste bloqué plus de 20 minutes, la pile de chaque thread est
  écrite dans `<journal>.blocage.txt` (par exemple
  `trendguard_paper.log.blocage.txt`), pour savoir où le bot s'est arrêté.
  `diagnose` signale un bot qui tourne sans réussir ses cycles.

## Sur un serveur distant ([`docs/SERVEUR.md`](docs/SERVEUR.md))

Le bot, son panneau, l'Atelier et l'École tournent jour et nuit sur un serveur
loué, sans votre PC. Vous ouvrez le panneau depuis votre PC par une liaison
chiffrée, ou depuis votre téléphone par une adresse protégée. Le mode d'emploi,
du choix du serveur aux sauvegardes, est dans
[`docs/SERVEUR.md`](docs/SERVEUR.md).

Sur un serveur neuf (Ubuntu ou Debian, 2 Go de mémoire au moins, dans un pays
que Binance sert) :

```bash
sudo git clone https://github.com/Ncloclo/Ncloclo.git /opt/trendguard
sudo /opt/trendguard/serveur/installer.sh
```

Puis, depuis votre PC :

```powershell
.venv\Scripts\python trendguard_bot.py serveur ouvrir  compte@adresse   # le panneau du serveur
.venv\Scripts\python trendguard_bot.py serveur envoyer compte@adresse   # votre essai et ce que le bot a appris
.venv\Scripts\python trendguard_bot.py serveur sauver  compte@adresse   # une copie, gardée sur ce PC
```

| Sur le serveur | Commande |
| --- | --- |
| Ce que le serveur permet, et ce qu'il reste à faire | `trendguard serveur` |
| L'essai en cours, le journal en direct | `trendguard status`, `trendguard journal` |
| Ouvrir le panneau à Internet, ou le refermer | `trendguard internet https://…`, `trendguard internet non` |
| Installer la dernière version, si ses contrôles sont au vert | `trendguard maj` |
| Un modèle d'IA local (12 Go de mémoire conseillés) | `trendguard ia gemma4:e4b-it-qat` |
| Arrêter, relancer (l'essai est conservé) | `trendguard arreter`, `trendguard demarrer` |

- Rien n'est ouvert à Internet au départ. Les clés se saisissent sur le serveur
  et n'en sortent plus ; l'envoi depuis votre PC n'en contient aucune.
- Le code est en lecture seule, dans une image sans droit d'administration ; les
  données sont dans le volume `trendguard-donnees`.
- L'argent réel garde ses verrous, et ne se règle que par la liaison chiffrée.

## Moteur d'exécution (commun, paquet `v29/`)

- Une position live n'est jamais laissée sans protection exchange : la
  protection est revérifiée à chaque cycle, avec un stop logiciel en dernier
  recours.
- Aucune vente marché n'est envoyée tant que l'annulation de la protection
  n'est pas confirmée. Chaque jambe est relue après annulation.
- Chaque exécution est comptée une seule fois (registre par `order_id`).
- Chaque ordre est précédé d'une intention persistée, résolue par client-id
  après un crash ou un timeout.
- Les quantités sont plafonnées au solde réel, et les frais prélevés en base
  sont pris en compte.
- La reconciliation au boot est *fail-closed*.

Le paquet `v29/` ne contient plus que ce moteur (configuration, base,
adaptateur Binance, risque, exécution, réconciliation). L'ancien bot V29.6
intraday est rangé à part dans `v29/intraday/`, chargé seulement quand on s'en
sert : `python -m v29 bot | backtest | walkforward | status | resume` (voir
`python -m v29 docs`).

## Tests

```bash
python -m pytest tests -q      # plus de 1 500 tests, simulateurs Binance Spot mono et multi-paires
python -m ruff check .         # style, imports, erreurs courantes
python -m mypy                 # types : ce qui casserait le programme en marche
```

Sur un PC qui a le dossier `.venv`, lancez-les avec son Python
(`.venv\Scripts\python -m pytest tests -q` sous Windows) : ils tournent alors
avec les bibliothèques du bot.

À chaque envoi sur GitHub, `.github/workflows/checks.yml` lance les tests et
Ruff (les types se contrôlent sur le PC), puis vérifie la page d'animation et le
panneau de contrôle dans deux navigateurs, Chromium et Google Chrome : ESLint
sur les scripts et tests Playwright (`tests/web/`) sur une page d'exemple et le
panneau en démonstration, sans réseau. Sur le PC, avec le Chrome installé :
`npm install`, puis `node node_modules/@playwright/test/cli.js test -c
tests/web/playwright.config.js --project chrome`.

## Limites connues

- Un GitHub Codespace s'arrête après une période d'inactivité, et le bot avec
  lui : le rattrapage limite les dégâts, mais les stops ne sont plus surveillés
  pendant l'arrêt. Pour faire tourner le bot en continu, louez un serveur
  allumé en permanence (voir « Sur un serveur distant »).
- Les simulateurs reproduisent les mécanismes de risque de Binance Spot :
  soldes bloqués, frais en base, OCO (l'autre jambe expire dès une exécution
  partielle), carnet à profondeur finie, filtres de prix, de quantité et de
  nombre d'ordres, erreurs à statut inconnu (-1001, 503) et courses entre deux
  appels API. Ils ne remplacent pas le **testnet**, seul moyen de valider les
  vraies réponses de l'API avec des clés.
- La recherche utilise les clôtures USD de Coin Metrics, alors que le bot live
  utilise les clôtures USDT de Binance. Les deux séries sont très proches, sans
  être identiques.
- Les résultats dépendent pour une part notable de quelques actifs (ZEC, XRP,
  BTC sur 2023-2026). Sans ces trois-là, la stratégie reste positive mais tombe
  à +16 % par an. Gardez donc un univers large.
