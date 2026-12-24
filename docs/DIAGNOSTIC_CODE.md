# Diagnostic du code TrendGuard — 30 septembre 2026

Analyse profonde du code, puis harmonisation (textes, nombres, fonctions) et
structuration. Mesures reproductibles : `python -m research.diagnostic_code`.

**Ce qui n'a pas bougé** : aucune règle de trading, aucun réglage de risque,
aucune clé. Le moteur d'exécution `v29/`, qui porte les ordres, est resté tel
quel. Le bot décide, achète et vend exactement comme avant.

## Méthode

Tout le code Python est lu avec `ast` (paquets `trendguard`, `v29`, `panel`,
`research`) :

- taille des modules et des fonctions ;
- complexité d'une fonction : son nombre de branches (`if`, boucles, `try`,
  conditions composées) ;
- code répété : 6 lignes identiques d'affilée à deux endroits ;
- noms définis mais jamais utilisés, tests compris ;
- sens des imports entre paquets ;
- textes affichés : plusieurs mots pour une même chose, typographie, format
  des nombres.

Les mêmes mesures ont été refaites après les changements.

## Mesures

| Mesure | Avant | Après |
| --- | --- | --- |
| Modules Python | 58 | 64 |
| Lignes (hors tests) | 22 668 | 23 132 |
| Plus gros fichier du bot | `bot.py`, 1 590 lignes | `trend_strategy.py`, 996 lignes |
| Fonction la plus complexe hors `v29` | 42 branches | 32 branches |
| Fonctions publiques de 25 lignes ou plus sans docstring | 49 | 0 |
| Zones de code répété hors `v29` | 5 | 0 |
| Noms jamais utilisés hors `v29` | 3 | 0 |
| Imports à contresens (`trendguard` → `research`) | 1 | 0 |
| Formats de nombres écrits à la main | 18 | 1 |
| Script du panneau `app.js` | 1 272 lignes | 1 156 lignes |
| Tests | 471 | 478 |

Le nombre de lignes augmente : docstrings ajoutées, en-têtes des nouveaux
fichiers et outil de diagnostic (190 lignes).

## Points forts constatés

- Les dépendances vont dans un seul sens : `research` et `panel` s'appuient
  sur `trendguard`, qui s'appuie sur `v29`.
- Une seule boucle de backtest sert au bot, aux études et au laboratoire.
- Les accès extérieurs (Binance, git, Windows) sont remplaçables dans les
  tests.
- Aucun secret dans le code, les journaux ou les rapports.

## Harmonisation

### Textes

- « kill-switch » devient partout « arrêt d'urgence » : journal, résumé
  quotidien, ligne de commande, README.
- La ligne de vie du journal (`[HEARTBEAT]`), le résumé de la décision et les
  commandes `status`, `health` et `replay` parlent français.
- L'en-tête du point d'entrée (`trendguard_bot.py`) cite les outils
  `evolution` et `rapport`.

### Nombres

Une seule fonction écrit les nombres à la française, `texte.fr` : virgule
décimale, espace des milliers, vrai signe moins.

- Elle remplace dix-sept formatages écrits à la main (anticipation,
  raisonnement du jour, apprentissage, Rachelle, panneau, rapport, études).
- Les phrases affichées passent par elle : diagnostic, veille, vérification
  avant le mode réel, rejeu, raisons de différer un achat. On lit
  « +2,1 % », « 84 000 » et « −0,5 », plus « +2.1 % » ni « 84,000 » ; un pas
  de cotation s'écrit « 0,00001 », plus « 1e-05 ».
- Trois endroits gardent le point décimal, exprès : les journaux techniques
  de la forme `clé=valeur`, la consigne envoyée aux IA de la veille (elles
  répondent en JSON) et les nombres envoyés à Binance.

### Fonctions

| Avant | Maintenant |
| --- | --- |
| trois études recopiaient le chargement des données et l'écriture du rapport | `research/commun.py` |
| six journaux de simulation ou de vérification réglés à la main | `journal.silent_logger` |
| le rejeu et l'animation construisaient chacun leur bot simulé | `replay.simulated_bot` |
| le laboratoire empruntait ses données aux études | `evolution.load_history`, comme elles |
| trois fonctions jamais appelées | retirées |
| 49 fonctions publiques longues sans explication | 47 ont une docstring, 2 ont été raccourcies |

## Structuration

- **Le bot** : `bot.py` (1 590 lignes) est réparti en quatre fichiers. Le
  cœur reste dans `bot.py` (démarrage, cycle, décision, boucle) ; les routines
  du cycle vont dans `bot_routines.py`, l'exécution des ordres dans
  `bot_execution.py`, les types communs dans `bot_types.py`. C'est toujours
  une seule classe, `TrendGuardBot`.
- **La vérification publique** (`verify` sans clé) : une fonction de 132
  lignes devient une fonction de 73 lignes et deux fonctions d'étape.
- **Le serveur du panneau** : la classe des requêtes HTTP sort de la fonction
  de 139 lignes qui l'enfermait ; la connexion et la lecture du corps ont
  chacune leur méthode.
- **L'interface du panneau** : le rapport quotidien et le centre de sécurité
  ont leur module, `static/js/rapport.js`, comme les graphiques et Rachelle.
- **Les documents** : un sommaire (`docs/README.md`) ; l'architecture à jour
  (`docs/ARCHITECTURE.md`).
- **Les règles tiennent seules** : `tests/test_structure.py` vérifie à chaque
  envoi le sens des dépendances, la docstring de chaque module et de chaque
  fonction publique longue, l'absence de code inutilisé et l'usage de
  `texte.fr`.

## Un défaut corrigé au passage

Une requête trop volumineuse envoyée au panneau était refusée sans être lue.
Sous Windows, la connexion pouvait alors être coupée avant que le refus
n'arrive : le navigateur voyait une erreur de réseau au lieu du message
« requête trop volumineuse ». Le corps est maintenant lu sans être gardé,
jusqu'à 1 Mo, puis refusé. Ce défaut, rare, a fait échouer une fois le test
concerné pendant ce travail.

## Suite du 30 septembre : recommandations appliquées

Après le diagnostic de 13 h ([`AUDIT.md`](AUDIT.md)), ses six recommandations
de code ont été appliquées, puis le code restructuré et harmonisé autour
d'elles. Aucune règle de trading, aucun réglage de risque, aucune clé n'a
bougé ; le moteur `v29/` est resté tel quel.

| Mesure | Au matin | Après |
| --- | --- | --- |
| Modules Python | 64 | 69 |
| Lignes (hors tests) | 23 132 | 24 023 |
| Plus gros fichier hors `v29` | `report.py`, 1 012 lignes | `trend_strategy.py`, 996 lignes |
| Mémoire réservée par processus du bot | 341 Mo | 104 Mo |
| Tests | 478 | 518 |

### Recommandations appliquées

- **Mémoire** : chaque processus du bot n'utilise qu'un fil de calcul. numpy
  réservait environ 30 Mo par fil dès son chargement, pour rien : le
  superviseur, le bot, le panneau et la démonstration réservent chacun trois
  fois moins de mémoire, pour les mêmes résultats.
- **Disque et mémoire du PC** : le rapport quotidien et le centre de sécurité
  préviennent sous 10 % de place libre (ou 2 Go) et quand 90 % de la mémoire
  est réservé aux programmes.
- **`verify`** : une clé refusée n'arrête plus la vérification ; le marché,
  les règles des paires et les ordres du jour sont vérifiés sans elle.
- **Dossier `.venv` incomplet** (installation interrompue) : le bot garde les
  bibliothèques du PC au lieu de ne plus démarrer.
- **Panneau** : le plus haut affiché n'est jamais sous le capital en direct.
- **E-mail** : après trois refus du mot de passe à la suite, un seul essai par
  jour ; reprise dès qu'un bon mot de passe est enregistré.

### Structuration

- **Le rapport quotidien** : `report.py` (1 012 lignes) est réparti en quatre
  fichiers. L'assemblage, l'archive et l'envoi restent dans `report.py` ; les
  contrôles de sécurité vont dans `report_security.py`, la santé du fond et de
  la forme dans `report_health.py`, la mise en page dans `report_render.py`.
- **Le panneau** : le centre de sécurité sort de `server.py` (955 lignes) vers
  `security.py` ; `PanelApp` en hérite, comme le bot hérite de ses routines.

### Harmonisation

| Avant | Maintenant |
| --- | --- |
| le panneau et le rapport avaient chacun leurs seuils et leurs phrases pour l'alimentation du PC | un seul constat (`report_security.battery_check`), repris par le panneau, comme ceux du disque et de la mémoire (`report_health.resource_checks`) |
| trois endroits envoyaient une alerte, chacun avec sa gestion des pannes | une seule fonction, `AlertHub._send` |
| deux noms pour lire ou écrire un fichier JSON du bot, et deux lectures faites à la main | `autonomy.read_json` et `autonomy.write_json` partout |
| six paragraphes du README coupés au milieu d'une phrase | recollés |

## Suite du 20 décembre 2026 : code répété ramené à zéro

Le code a grandi de 64 à 153 modules depuis septembre, et 30 zones de code
répété étaient revenues hors `v29/`. Les mesures sont faites avec le même
détecteur, qui ignore désormais les listes d'imports : deux modules peuvent
importer les mêmes noms sans répéter de logique.

| Mesure (hors `v29/`) | Avant | Après |
| --- | --- | --- |
| Zones de code répété | 30 | 0 |
| Lignes Python (`trendguard`, `panel`, `research`, `v29`) | 62 822 | 62 531 |

Ce qui a été mis en commun, sans changer aucune règle ni aucun résultat :

| Avant | Après |
| --- | --- |
| huit lectures périodiques (arXiv, BRVM, COT, ENSO, stablecoins, marchés, pays, calendrier économique) recopiaient leur squelette : date de l'essai, panne notée, carnet gardé | `market_watch.refresh_book` ; la date du dernier essai, `market_watch.last_try` |
| sept examens écrivaient chacun les tableaux « Familles » et « Critères », et deux calculaient chacun la note | `acceptation.criteria_tables` et `acceptation.grade` |
| dix-neuf commandes écrivaient leur rapport `--out` à la main, sans fins de ligne LF | `write_markdown` (LF, comme le dépôt) et `show_report`, aujourd'hui dans `markdown.py` |
| chaque commande d'examen relisait réglages et état, parfois l'historique | `systeme.current` ; une commande d'examen ordinaire, `systeme.exam_main` |
| cinq examens lisaient l'historique gardé avec la même garde | `evolution.cached_history` |
| huit contrats d'examen vérifiaient note, comptes et bande ligne à ligne | `_graded` et `_exam_header`, aujourd'hui dans `contrats_rapports.py` |
| les commandes `cot` et `enso` étaient identiques | `savoir.source_command` |
| le panneau ouvrait le noyau de savoir de trois façons | `BotData._open_savoir` |
| les périodes de jugement (2018-2022, 2023, 24/05/2026) écrites dans seize modules | `trend_strategy.IS_PERIOD`, `VERIFY_START`, `UNSEEN_START` |

Laissé ce jour-là, comme en septembre : le moteur `v29/` (porte les ordres
réels) et les fonctions longues des moteurs de risque et de contrôle
(`moteur_risque.assess`, `report_health.analysis_checks`), découpées depuis,
le 23 décembre.

## Suite du 23 décembre 2026 : audit du code entier

Demande : « analyse profonde, diagnostic, audit, correction, harmonisation,
puis structure de tout le code ». Le bot, le panneau, les études et le moteur
d'ordres ont été relus. Aucune règle de trading, aucun réglage de risque,
aucune clé n'a changé, et le bot est resté en argent fictif.

### Le défaut le plus sérieux : des limites d'argent remplacées en silence

Le fichier `.env` n'acceptait que l'écriture anglaise. Un nombre à la
française, une unité écrite à côté ou une faute de frappe étaient remplacés
par la valeur par défaut, parfois bien plus large. Le seul avertissement
partait dans une console que le bot, lancé sans fenêtre, n'a pas.

| Écrit dans le `.env` | Compris avant | Compris maintenant |
| --- | --- | --- |
| `TG_RISK_PCT=0,005` (0,5 % par achat) | 1 % par achat | 0,5 % |
| `TG_MAX_TOTAL_RISK=0,03` | 6 % de risque cumulé | 3 % |
| `TG_KILL_DRAWDOWN=0,25` | arrêt d'urgence à −40 % | à −25 % |
| `TG_MAX_CAPITAL=1 000` | tout le compte | 1 000 USDT |
| `TG_MAX_CAPITAL=500 USDT` | tout le compte | refus de démarrer, réglage nommé |
| `TG_MAX_TOTAL_RISK=6`, pour dire 6 % | 600 % : plus aucun plafond | refus de démarrer, réglage nommé |
| `BINANCE_TESTNET=oui`, en mode réel | la vraie plateforme | le testnet |
| `TG_SAVOIR=oui` | noyau de savoir éteint | allumé |
| `PANEL_ASSISTANT_IA=off` | IA de Rachelle allumées | éteintes |
| `TG_MAX_CAPTIAL=500` (faute de frappe) | rien, sans un mot | signalé au démarrage et chaque nuit |

Le `.env` du bot en service ne contenait aucune de ces écritures : ses
réglages se lisent à l'identique avant et après.

La règle, désormais (`trendguard/reglages.py`) :

- **Une seule table** décrit les 103 réglages. Un test vérifie qu'elle dit la
  même chose que le code et que `.env.example` : 30 réglages manquaient à la
  commande `docs`, 17 au fichier d'exemple.
- **Une seule lecture** : oui et non en français comme en anglais, « 0,005 »,
  « 10 000 ». Sont signalés « 1,000 » (mille, ou un ?) et « 15,5 » là où il
  faut un nombre entier.
- **Une limite d'argent illisible ou hors de ses bornes** : le bot ne démarre
  pas et nomme le réglage, jamais sa valeur (ce peut être un secret).
- **Un plafond de dépense des IA illisible** vaut zéro ; un accord illisible
  vaut non.
- **Le reste** (nom inconnu, valeur mal écrite) est dit dans le journal au
  démarrage et dans le rapport de la nuit.
- **L'interrupteur de l'argent réel** garde ses mots d'origine : « oui » ne
  l'ouvre pas.

### Ordres réels : une coupure pouvait faire oublier une position

Le bot n'a jamais traité d'argent réel : rien de ceci n'est arrivé. Les essais
ne pouvaient pas le voir, car leur faux Binance répondait autrement que le vrai
connecteur. Les ordres ont été rejoués avec ccxt lui-même (réseau remplacé),
puis coupés, courant ou réseau, à chacune de leurs requêtes.

| En argent réel | Avant | Maintenant |
| --- | --- | --- |
| Base du bot perdue, son stop resté chez Binance | stop non reconnu, position oubliée | position reprise, avec le vrai prix du stop |
| Réponse perdue après la pose ou le relèvement d'un stop | jetons bloqués par ce stop, crus vendus : position oubliée | stop retrouvé, position gardée |
| Réseau coupé pendant qu'il cherche ce stop | vente d'urgence, achats de la paire arrêtés sans le dire | relu au cycle suivant |
| Position reprise chez Binance | vendue sur un objectif de gain que TrendGuard n'a pas | seul le stop suiveur la vend |
| Achat confirmé après une coupure, vente faite bot éteint | absents de l'historique | notés |

- **1 020 coupures essayées** : avec l'ancien code, 22 faisaient oublier la
  position et 36 arrêtaient la paire pour de bon. Avec le nouveau, aucune, et
  l'argent noté est celui du compte.
- **Une paire arrêtée** se lit dans `status` et dans la décision du jour ; la
  commande `resume` la relance.
- **51 essais** le vérifient à chaque envoi (`tests/test_connecteur.py`,
  `tests/test_coupures.py`) ; 11 échouent sur l'ancien code.

### Fichiers d'état : une lecture ratée n'efface plus rien

Quinze modules lisaient leur fichier d'état en tolérant l'échec (illisible :
vide), puis le réécrivaient. Sous Windows, un antivirus ou une sauvegarde peut
refuser une lecture un instant : l'état entier disparaissait alors (réglages
approuvés de l'évolution, registre des expériences, bibliothèque de
l'Atelier…).

- `autonomy.read_to_rewrite` attend, réessaie, et met de côté un fichier abîmé
  (`.abime`) au lieu de l'effacer. `read_json`, tolérante, ne sert plus qu'à
  afficher, ou à relire ce qui se recalcule ou se télécharge de nouveau.
- Chaque écriture passe par son propre fichier temporaire, puis un
  remplacement d'un seul geste. Les restes d'une écriture coupée sont retirés
  la nuit.
- **Choix des cryptos illisible** : le bot le prenait pour « auto », donc toutes
  les cryptos devenaient achetables. Il garde le dernier choix appliqué, sinon
  il n'achète rien.
- **Achat et vente** : l'état est enregistré aussitôt, plus seulement en fin de
  cycle. Aucun achat si la dernière écriture de la base a échoué (vingtième
  contrôle de la porte, `porte.v4`).

### Contrôles qui rassuraient sans avoir vérifié

- Si la liste des clés exposées ne se lit pas, la cybersécurité répond « non
  vérifié », et plus « rien à signaler ».
- « Seul le bot envoie des ordres » était vérifié sur une liste de vingt modules
  écrite à la main. Tout le code est lu : un module ajouté demain est surveillé
  sans qu'on y pense (`gouvernance.reach`).
- Les pannes avalées sans un mot (carnet d'ordres illisible, ordre ouvert non
  compris, notification perdue…) sont écrites dans le journal.
- Lancés sur le PC du bot, les essais lisaient son `.env` et ouvraient
  certaines de ses bases : leur résultat pouvait dépendre de vos réglages. Ils
  ont leurs réglages et leur dossier (`v29.FILES_DIR`, posé par
  `tests/conftest.py`), et un essai qui ouvre un fichier du bot échoue. Un
  essai qui va sur Internet aussi : trois le faisaient encore, sur 1 873.
- **Antivirus** : seul Microsoft Defender était regardé. Il s'éteint quand un
  autre prend sa place, et le rapport demandait chaque nuit de le réactiver sur
  un PC déjà protégé. L'antivirus en service est maintenant celui que Windows
  déclare actif.
- **Prévision d'arrêt** : le rapport annonçait « arrêt imprévu vers 18 h UTC
  (probabilité 100 %) ». Il comptait les jours avec un arrêt à n'importe quelle
  heure, et 14 jours sur 14 ne font pas une certitude. Il dit maintenant ce
  qu'il compte, avec 94 % au plus.
- Une faille sans correction publiée restait « à surveiller » pour toujours. Le
  rapport regarde maintenant si la bibliothèque qui exige la fautive peut s'en
  passer. C'était le cas d'`orjson` (quatre failles connues le 24 décembre) :
  ccxt 4.5.98, désormais la version testée, n'en a plus besoin.

### Une base illisible passait pour un bot sans position

Abîmée par une coupure de courant, ou seulement occupée, la base du bot était
lue comme une base vide. Le panneau et Rachelle annonçaient « 0 position », et
la commande `status` s'arrêtait sur une erreur de Python.

- **Un seul lecteur de l'état** en dehors du bot (`systeme.read_state`). S'il ne
  peut pas lire, il dit pourquoi et quoi faire, et tout le monde le répète : le
  panneau, Rachelle, le rapport, le centre de sécurité, les commandes.
- **Le reste fonctionne** : la panne s'écrit en haut de chaque page, et les
  actualités, les marchés, le rapport ou l'Atelier s'affichent toujours.
  Rachelle répond à ce qui ne dépend pas de cette donnée, et nomme celle qui
  manque ; avant, une seule donnée illisible la rendait muette.
- **La porte du réel reste fermée** tant que l'état ne se lit pas.

### Remettre une sauvegarde à la main était un piège

La procédure écrite disait de copier la dernière sauvegarde à la place de la
base. Essayé sur une base laissée par une coupure de courant : ses dernières
écritures restent à côté d'elle (`-wal`), et SQLite les rejoue sur la
sauvegarde.

| Écritures restées à côté | Après une copie à la main | Avec `restaurer-base` |
| --- | --- | --- |
| 3 | l'ancien état illisible revient, sans un mot | l'état de la sauvegarde, base saine |
| 400 | la bonne sauvegarde est abîmée à son tour | l'état de la sauvegarde, base saine |

- **Une commande** remplace la copie (`restaurer-base`, `sauvegarde.py`) : elle
  vérifie la sauvegarde, met de côté l'ancienne base et ses restes, ne supprime
  rien, et refuse d'agir si le bot tourne.
- **La sauvegarde de la nuit** ne prend sa place qu'une fois relue : une copie
  abîmée ne remplace plus celle du jour et n'en chasse plus une ancienne.

### Pannes de réseau : dites en français

Internet coupé, une carte du panneau affichait `ConnectionError :
HTTPSConnectionPool(…`. Un site public qui limite les lectures donnait « clé API
refusée », alors qu'il n'a pas de clé. Désormais : « réseau injoignable »,
« délai dépassé », « le site limite les lectures sans compte », et la raison
donnée par le service quand il en donne une (crédit épuisé, modèle absent
d'Ollama).

### Journal : une alerte n'est pas une panne

Chaque message destiné au propriétaire était écrit deux fois dans le journal,
et en « ERROR », même « ✅ chargeur rebranché ». Du 20 au 23 décembre : 74 lignes
rouges sur la page Journal, pour aucune panne, alors que le rapport de la nuit
comptait, à raison, zéro erreur. Désormais, une ligne par message :
avertissement pour une alerte, information pour une bonne nouvelle. Un
événement grave (arrêt d'urgence, vente non confirmée…) garde sa propre ligne,
en « ERROR » ou « CRITICAL ».

### Rachelle et l'apprentissage : ce que la version en service a montré

L'audit fini, le bot remis en service a été interrogé comme vous le feriez.
Les réponses approfondies de Rachelle citaient parfois n'importe quoi, faute
d'une règle commune qui dise de quoi parle une question.

| Question | Source citée avant | Maintenant |
| --- | --- | --- |
| « Pourquoi le bot attend ? » | un dessin animé, « Satan attend » | aucune : les faits du bot répondent |
| « Pourquoi le bot n'achète pas ? » | un album de Dalida, « Le Petit Gonzales » | aucune, de même |
| « C'est quoi un ETF ? » | une compagnie aérienne, ETF Airways | « Fonds négocié en bourse » |
| « Comment se protéger contre l'inflation ? » | « Marché financier », comme pour toute question de finance | « Inflation » |

- **Une seule règle**, désormais, pour la bibliothèque, les actualités, le web,
  les vidéos et le Conseiller (`rachelle_pertinence.py`, mesurée sur la vraie
  Wikipédia : [`RACHELLE.md`](RACHELLE.md)).
- **Deux questions de suite** : la seconde perdait la réponse du modèle local,
  occupé par la première. Elle attend maintenant son tour, et l'apprentissage
  de fond lui cède la place.
- **« Pourquoi le bot attend ? »** n'était pas comprise ; seule « Pourquoi le
  bot n'achète pas ? » l'était. Rachelle répond aux deux, en français et en
  anglais, et dit d'abord ce qui retient le bot.
- **Une panne n'est plus une réponse.** Wikipédia trop occupée, ou le plafond
  du jour atteint, comptait comme « rien trouvé » : 5 sujets d'étude sur 67
  étaient écartés pour 90 jours, et 16 recherches notées sans avoir été
  faites. Le bot redemande le lendemain, puis de moins en moins souvent.
- **Rien n'est appris d'un moment.** Une réponse sur l'état du bot aurait pu
  entrer dans sa bibliothèque et ressortir des semaines plus tard.
- **Une citation commence à la phrase qui répond**, au lieu du début du
  passage. Sur 252 questions « C'est quoi… ? », 43 ont leur définition dans la
  bibliothèque : elle ouvrait 5 réponses, elle en ouvre 42.
- **Les liens des actualités étaient masqués.** Le garde-fou prenait 13 990
  adresses sur 14 317 pour des clés. Le lien ne menait nulle part, et une
  question qui trouvait une actualité n'allait plus à aucune IA en ligne.
- **Ollama fermé n'est pas une panne du modèle.** Trois essais le mettaient à
  l'écart un quart d'heure, même rouvert, et l'apprentissage usait les trois
  lectures permises d'un document sans rien lire. Le bot dit maintenant
  « ouvrez Ollama », attend, et s'en ressert dès qu'il rouvre.
- **Une réponse simple arrive trois fois plus vite** : 0,25 seconde au lieu de
  0,8, mesuré le 24/12/2026 sur une copie des données, verrous tenus comme
  quand le bot tourne. Chaque question demandait au panneau s'il répondait, et
  Windows perdait 0,3 seconde sur une adresse où rien n'écoute ; elle vérifiait
  cinq fois que le bot tournait, avec une pause à chaque fois. Juste après un
  apprentissage, toutes les vingt minutes, elle attendait aussi que toute la
  bibliothèque soit relue : 2 à 4 secondes, contre 0,3 en ne relisant que le
  document changé. Mêmes résultats sur 1 384 recherches.
- Une leçon ajoutée depuis le terminal sert dès la question suivante, et non
  plus à la prochaine lecture de la liste.
- Une erreur de Python s'affichait quand le web ne trouvait rien.

### Un panneau sans console, ce qu'aucun essai ne voyait

Le panneau tourne sans console, pour ne laisser aucune fenêtre à l'écran. Un
programme qu'il lançait sans précaution ouvrait la sienne, et ce qu'il écrivait
s'y perdait. Les essais, lancés d'un terminal, ne pouvaient pas le voir : c'est
le bot en service, regardé vivre, qui l'a montré le 24 décembre.

| Dans le vrai panneau | Avant | Maintenant |
| --- | --- | --- |
| Page Atelier laissée ouverte | une fenêtre noire toutes les 15 secondes | aucune |
| Étude d'une vidéo | une fenêtre noire par image, jusqu'à 36 | aucune |
| « Appliquer », dans le Conseiller | bloqué deux minutes, sans rien corriger | fait en une seconde |
| Le même bouton, sur un fichier qui porte un accent | « déjà appliquée », à tort | corrigé |
| Diagnostic de chaque jour | Ruff muet, compté « aucune remarque » | ses remarques, ou « non vérifié » |
| Mise à jour de la nuit | jamais installée : les réglages que VS Code réécrit passaient pour une intervention en cours | installée, et ces réglages gardés |

- **Une seule façon de lancer un programme** (`systeme.run` pour du texte,
  `systeme.quiet` pour des octets) ; neuf fichiers le faisaient chacun à leur
  façon. `tests/test_structure.py` refuse toute autre, et
  `tests/test_sans_fenetre.py` lance Ruff comme le vrai panneau.

### Des réglages demandés, mais pas appliqués

Le bot lit le fichier `.env` à son démarrage, et son superviseur lui repassait
les anciens réglages à chaque relance. Le 24 décembre, il suivait 46 cryptos ;
le fichier en demandait 21 depuis un jour. Rien ne le disait.

- **« Réglages appliqués »**, nouvelle ligne du rapport de la nuit et du centre
  de sécurité, nomme ce qui attend : « `TG_UNIVERSE` (46 cryptos au lieu de 21
  cryptos) ». Le bot garde dans son état les réglages qu'il a lus, sans aucune
  clé, et le contrôle les compare au fichier.
- **ARRÊTER, puis AUTO**, relit le fichier. Un programme relancé ne reçoit plus
  les anciens réglages de celui qui le lance. Si le capital fictif change, la
  ligne prévient : un nouvel essai commence, et le compte de ses 60 jours, exigé
  par la porte du réel, repart de zéro.
- **Les cryptos montrées** par le panneau et par la commande `sections` sont
  celles que le bot suit. Le panneau, relancé après lui, lisait déjà le
  nouveau fichier : il n'en montrait et n'en laissait cocher que 21.

### Sources du savoir : ce que le journal a montré

| Source | Avant | Maintenant |
| --- | --- | --- |
| StockTwits | une crypto refusée faisait perdre les cinq autres du passage : 31 lectures sur 74 le 23 décembre | seule la crypto refusée manque, et le journal dit « en partie » |
| Reddit | 1 429 lectures en un mois, toutes refusées ; son `robots.txt` interdit toute lecture automatique | retiré |
| Investing.com | lue depuis le 24 novembre, absente du classement des sources | classée avec la presse ; Google et Bing Actualités, qui la reprennent, ne la confirment pas |

Le suivi quotidien des idées de l'Atelier, « lu sans être rafraîchi »,
téléchargeait 21 historiques quand celui du bot manquait. Il attend, désormais
(relevé par la proposition automatique du 24 décembre).

### Contrôle de types

mypy relit tout le code à chaque `just check`, sur le PC. À la première
lecture : 751 remarques, dont un seul vrai défaut, l'erreur de Python
ci-dessus. Il est donc réglé pour ne signaler que ce qui casserait le programme
en marche (`pyproject.toml`, `[tool.mypy]`).

### Structure

| Mesure | Avant | Après |
| --- | --- | --- |
| Modules Python | 178 | 197 |
| Lignes (hors tests) | 74 522 | 77 532 |
| Plus gros fichier hors `v29` | `contrats.py`, 2 696 lignes | `orchestre.py`, 1 578 lignes |
| Fonction la plus longue | 248 lignes | 156 lignes, gardée exprès |
| Fonction la plus complexe | 140 branches | 63 branches |
| Zones de code répété hors `v29` | 3 | 1 |
| Noms jamais utilisés | 1 | 0 |
| Noms utilisés par les seuls tests | 10 | 3, exprès |
| Noms importés de seconde main | 3 | 0 |
| Fonctions de test | 1 208 | 1 353 |

| Avant | Maintenant |
| --- | --- |
| Rachelle : 2 394 lignes dans `assistant.py` | un fichier par métier (`rachelle_*.py`), 225 lignes dans `assistant.py` |
| les contrats de tous les domaines dans un fichier | `contrats_base`, `_ordres`, `_ia`, `_analyse`, `_rapports` |
| la règle de trading mêlée à son rapport et au Markdown | `trend_strategy.py` ne garde que la règle gelée ; `rapport_recherche.py`, `markdown.py` |
| la collecte d'Internet mêlée au noyau de savoir | `collecte.py` |
| une fonction de 248 lignes pour le risque, une de 203 pour les contrôles d'analyse | une fonction par contrôle |
| nombres, jours de séance, JSON strict, moments statistiques recopiés d'un module à l'autre | `commun.py` |

Hors `v29/`, trois fonctions de plus de 100 lignes restent, exprès : le
backtest, la décision du jour et l'achat. Elles se lisent dans l'ordre où
l'argent bouge.
`tests/test_structure.py` refuse toute autre fonction de cette taille, un
import en rond, un nom importé de seconde main, et un module sans sa ligne dans
[`ARCHITECTURE.md`](ARCHITECTURE.md).

### Comment on sait que rien d'autre n'a bougé

L'ancien et le nouveau code ont reçu les mêmes entrées, tirées au hasard ou
relevées sur le bot : collecte (300 cas), santé (400), acceptation (600),
robustesse (40), examen (300), évolution (120), 1 808 réponses de Rachelle et
6 000 fiches de cryptos. Aucune différence, sauf huit réponses de Rachelle,
voulues : la règle du bot, dite en anglais. Le rejeu sur les cours de Binance
donne le même résultat qu'avant : Calmar 1,62 sur 2018-2022, puis 0,95 depuis
2023.

## Laissé volontairement

- **Le moteur `v29/`** : ses cinq zones répétées, une sixième partagée avec
  `alerts.py` (la fermeture des envois) et ses fonctions longues. Il est stable
  et porte les ordres réels. Y ont changé la lecture des réglages, la trace des
  pannes, la santé de la base (de nouveau bonne après une écriture réussie),
  des noms que rien n'utilisait et, dans les ordres, la seule reprise après une
  coupure (voir plus haut).
- **L'envoi de jetons de l'ancien bot** (`v29/intraday/blockchain.py`,
  `send_token`) : rien ne l'appelle, et TrendGuard n'utilise pas ce fichier.
- **Trois fonctions de plus de 100 lignes** hors `v29/` : le backtest, la
  décision du jour et l'achat (voir plus haut).
- **Les imports faits dans une fonction**, quand ils évitent de charger une
  grosse bibliothèque ou un import en rond.
- **Les fonctions courtes sans docstring** (les réponses de Rachelle, les
  routes du panneau) : leur nom dit ce qu'elles font.
- **Les revues datées** (`docs/revues/`) gardent leurs mots d'origine.

## Refaire ce diagnostic

```bash
python -m research.diagnostic_code          # les mesures
python -m pytest tests/test_structure.py -q # les règles
python -m ruff check .                      # style et imports
python -m mypy                              # types
```
