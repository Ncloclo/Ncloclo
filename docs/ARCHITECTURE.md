# Architecture du code TrendGuard

Ce document décrit comment le code est rangé, qui dépend de qui, et les règles
communes à tous les fichiers. Il sert de carte pour lire ou modifier le bot.

## Une seule commande

Tout passe par `python trendguard_bot.py <commande>` : le bot, le panneau,
l'autonomie, les clés, et les outils (alertes, veille, stratégie, laboratoire,
animation). `python trendguard_bot.py --help` donne la liste complète.

| Avant | Maintenant |
| --- | --- |
| `python alerts.py configurer` | `python trendguard_bot.py alerts configurer` |
| `python market_watch.py set-key claude` | `python trendguard_bot.py watch set-key claude` |
| `python trend_strategy.py download --data data` | `python trendguard_bot.py strategy download --data data` |
| `python strategy_lab.py --cache data_binance` | `python trendguard_bot.py lab --cache data_binance` |
| `python replay_animation.py` | `python trendguard_bot.py animation` |
| `python research_selection.py` | `python -m research.selection` |
| `python v29.py backtest` | `python -m v29 backtest` |

Les commandes du bot (`run`, `panel`, `supervise`, `stop`, `set-keys`…), la
clé « Démarrer avec l'ordinateur » et les tâches VS Code ne changent pas.

## Bibliothèques : l'environnement propre du bot

Les bibliothèques du bot sont dans le dossier `.venv`, à côté du code, aux
versions de `requirements-docker.txt` : celles de l'image Docker et des
contrôles GitHub. Les autres logiciels du PC gardent les leurs, et une mise à
jour des uns ne casse plus les autres.

- `trendguard_bot.py` relance toute commande dans ce dossier avant de lire le
  reste du code (`trendguard/environnement.py`, bibliothèque standard
  seulement). Sous Linux et macOS, le processus est remplacé ; sous Windows, qui
  ne sait pas le faire, le premier processus attend la fin de la commande et
  transmet son code de sortie.
- Un processus lancé par le bot (superviseur, bot, rapport, panneau relancé)
  reste dans l'environnement de son parent : la variable `TRENDGUARD_ENV`, posée
  par le premier, passe aux suivants.
- Sans dossier `.venv`, s'il est incomplet (installation interrompue) ou s'il
  ne peut pas être lancé, le bot tourne avec les bibliothèques du PC. La clé
  « Démarrer avec l'ordinateur » garde donc le Python de l'installation : le
  démarrage ne dépend pas de ce dossier.
- Chaque processus du bot n'utilise qu'un fil de calcul (`limit_math_threads`).
  numpy réserve environ 30 Mo de mémoire par fil dès son chargement : avec huit
  fils, 341 Mo par processus ; avec un seul, 104 Mo, pour les mêmes résultats.
- Le rapport quotidien compare les bibliothèques installées aux versions testées
  et cherche leurs failles connues (`pip-audit`) ; une faille que ccxt, qui
  épingle ses bibliothèques, empêche encore de corriger n'est qu'une
  information, jusqu'à ce que sa version publiée accepte la correction. Les
  installer reste une
  recommandation : README, « Bibliothèques du bot ».

## Dossiers

| Dossier | Rôle |
| --- | --- |
| `trendguard_bot.py` | point d'entrée unique ; ré-exporte les noms du paquet `trendguard` |
| `trendguard/` | le bot TrendGuard |
| `v29/` | moteur d'exécution Binance (ordres, stops, base, verrou) ; ancien bot V29.6 rangé dans `v29/intraday/` |
| `panel/` | panneau de contrôle (serveur local et interface web) |
| `research/` | études reproductibles, lecture seule : une idée, un protocole fixé avant la mesure, un rapport dans `docs/` |
| `tests/` | tests Python (`pytest`) et navigateur (`tests/web/`, Playwright) |
| `templates/` | gabarit de la page d'animation du rejeu |
| `serveur/` | hébergement sur un serveur distant (`docs/SERVEUR.md`) : installation, commande `trendguard`, adresse chiffrée (Caddy), service systemd ; avec `Dockerfile` et `docker-compose.yml` à la racine |
| `docs/` | rapports de recherche, audit, revues hebdomadaires ; sommaire dans `docs/README.md` |

Les fichiers de fonctionnement (base `*.db`, journaux `*.log`, verrous,
choix du panneau) restent à la racine, à côté de `trendguard_bot.py`, et ne
sont jamais envoyés sur GitHub. VS Code les masque dans l'explorateur
(`.vscode/settings.json`). Dans le code, ce dossier s'appelle `v29.FILES_DIR` ;
`v29.APP_DIR` est celui du programme. C'est le même sur un PC. Sur un serveur,
le programme est en lecture seule, et `TG_DOSSIER` range les fichiers à part :
la version suivante les retrouve. Les tests ont aussi leur dossier : un test qui
ouvre un fichier du bot, ou va sur Internet, échoue (`tests/conftest.py`).

## Le paquet `trendguard/`

| Module | Rôle |
| --- | --- |
| `trend_strategy.py` | la règle gelée, et elle seule : indicateurs, achats, ventes, taille des positions, boucle de backtest, sélection des cryptos |
| `rapport_recherche.py` | le rapport de recherche de la règle (`docs/TRENDGUARD_REPORT.md`) et sa commande `strategy` |
| `config.py` | configuration du bot (`GuardConfig`) lue dans `.env`, limites d'argent strictes (`BadSettings`), journal |
| `reglages.py` | tous les réglages du fichier `.env` en une table (défaut, rôle, choix) ; ce que le bot ne lit pas comme vous l'avez écrit, ou n'applique pas encore ; plafonds des IA ; commande `docs` |
| `bot.py` | `TrendGuardBot` : démarrage, cycle, décision quotidienne, sélection, boucle |
| `realisme.py` | exécution paper au plus près du réel : vrai carnet d'ordres de Binance, vrais frais, quantités aux règles de la paire, stops surveillés à la minute |
| `bot_routines.py` | routines du cycle : disponibilité, veille, horloge, évolution et rapport lancés, anticipation, apprentissage, heartbeat |
| `bot_execution.py` | exécution : entretien des positions, ventes, stops remontés, achats rusés (carnet anormal, achat différé) |
| `bot_types.py` | types partagés du bot : `Slot`, `DecisionDeferred`, `last_closed_day` |
| `selection.py` | cryptos sélectionnées pour le bot (il n'en achète une que sur son signal, en marché haussier), choisies dans le panneau |
| `explain.py` | raisonnement du jour, en phrases simples |
| `anticipation.py` | ventes, achats et risques probables à la prochaine clôture |
| `autonomy.py` | superviseur, démarrage avec l'ordinateur, anti-veille, arrêt demandé |
| `suivi.py` | journal du bot en direct dans un terminal (`journal`, `supervise` et `run` quand le bot tourne déjà) |
| `service.py` | le bot et son panneau tenus en marche ensemble sur un serveur, relancés s'ils tombent, arrêtés proprement, et leur santé ; bibliothèque standard seulement (`serveur lancer`, `serveur sante`) |
| `serveur.py` | le serveur distant (`docs/SERVEUR.md`) : ce qu'il permet (Binance, horloge, mémoire, accès), l'adresse publique et son mot de passe, le modèle local, le verdict de GitHub sur une version ; commande `serveur` |
| `distant.py` | de votre PC au serveur, par SSH : ouvrir son panneau, lui envoyer votre essai, en garder une copie |
| `demenagement.py` | l'essai et ce que le bot a appris dans une archive, relue entière avant de compter, mise en place par échange et annulable ; jamais une clé, jamais un compte Live en service ; commande `demenager` |
| `bibliotheque.py` | bibliothèque de recherche : travaux d'arXiv reliés aux règles du bot, des pistes jamais appliquées seules |
| `pistes.py` | le bot teste les pistes : variantes déclarées par thème, rejouées sur ses données, verdict par thème |
| `flux.py` | offre de stablecoins (DefiLlama), pour l'agent flux du comité (information seulement) |
| `derives.py` | contrats à terme perpétuels de Binance (API publique, sans clé) : positionnement des spéculateurs, pour l'agent dérivés du comité (poids nul, information) |
| `clotures.py` | les clôtures gardées, un fichier par valeur : une seule lecture pour tous les marchés |
| `multi_actifs.py` | tous les marchés hors cryptos (Yahoo) : règle sur les séances réelles de chaque marché, suivi quotidien après la clôture de New York, portefeuille en argent fictif, indicateurs de marché (VIX, dollar, taux), indices et devises des pays, données des pages du panneau |
| `acces.py` | où s'achète chaque marché des six sections (cryptos, devises, matières premières, indices, actions, obligations) : jeton de Binance, fonds coté, lot de change ou titre entier, frais et plus petit ordre (`docs/SECTIONS.md`) |
| `capital_minimum.py` | la somme minimale d'un marché, d'une section et d'un choix : l'inverse exact de la taille calculée par le bot, une poche égale par section, stops du jour et jours agités |
| `sections.py` | votre choix de sections, de marchés et de capital fictif, daté, à côté du verrou du bot ; jamais le capital du bot |
| `sections_rejeu.py` | la règle du bot rejouée sur toutes les sections (sa boucle, par crochets) : partages du capital, poches séparées et égales |
| `comptes.py` | vos comptes (`docs/COMPTES.md`) : compte Démo, compte Live, capital du bot ; les cinq étapes avant le Live, la somme de chacun, le changement de compte ; commande `comptes` |
| `compte_binance.py` | votre compte Binance, lu avec votre clé sans jamais pouvoir passer un ordre : soldes en USDT, droits de la clé, essai d'une clé neuve |
| `manuel.py` | la bourse fictive du trading manuel (`docs/TRADING_MANUEL.md`) : vos ordres, vos positions, vos trades, à part de l'essai du bot ; son fichier et son verrou |
| `manuel_moteur.py` | ce que le marché fait d'un ordre fictif, bougie après bougie : au marché, à cours limité, à déclenchement, stop, stop suiveur, objectif, ordres liés ; ni réseau, ni fichier, ni horloge |
| `manuel_controle.py` | avant un ordre : ce qui l'empêche, ce qui doit être dit, ce qu'il représente (somme, risque, frais, point mort) |
| `manuel_bilan.py` | ce que vaut la bourse fictive, ce que disent les trades clos et s'ils suffisent pour conclure |
| `manuel_rejeu.py` | le rejeu bougie par bougie : vos décisions rejouées par le même moteur, avec les mêmes coûts |
| `manuel_export.py`, `manuel_texte.py` | vos trades dans un fichier pour tableur ; ce que le trading manuel écrit sur vos canaux d'alerte |
| `equipe.py` | l'équipe du trading auto (`docs/TRADING_AUTO.md`) : sa mémoire, sa réunion du jour, le gestionnaire du risque, les ordres fictifs, les rivales auxquelles elle est comparée |
| `equipe_specialiste.py` | le spécialiste d'une section : ses valeurs, ses positions jugées séance par séance, ses idées d'achat, par le banc du laboratoire |
| `equipe_avis.py` | les conseillers : le contradicteur, le modèle de ce PC, les IA en ligne ; leur invite, et ce qu'elles lisent |
| `equipe_notes.py` | l'auditeur : chaque avis noté vingt séances plus tard, les voix prouvées, la santé des techniques suivies |
| `equipe_choix.py`, `techniques_etude.json` | la technique de chaque section et ses chiffres, écrits par l'étude `research/techniques.py`, par rien d'autre |
| `labo_moteur.py` | le banc d'essai des techniques : une section, sa poche, ses décisions à la clôture et ses ordres à l'ouverture suivante |
| `techniques.py` | dix-huit façons d'acheter et sept de vendre, avec les nombres de leurs sources |
| `labo_epreuves.py` | les neuf épreuves d'une technique, écrites avant toute mesure, et son verdict |
| `labo_donnees.py` | l'historique du laboratoire : marchés depuis 1999, cryptos depuis 2017, coût d'un ordre, clôtures fausses écartées |
| `instruments.py` | une valeur vue par un ordre : source de ses cours, coûts, plus petit ordre, lot |
| `bougies.py` | les bougies de toute valeur hors cryptos (Yahoo), de la minute à la semaine, et les heures de sa séance |
| `reperes.py` | vos alertes de cours, vos listes de valeurs et vos dessins sur les graphiques |
| `sections_suivi.py` | suivi quotidien des sections : bougies des cryptos complétées (`data_sections/`), une ligne par marché, portefeuille fictif rejoué |
| `sections_texte.py` | vos sections en phrases, en français et en anglais : lire une question (nombres, marchés, montant), y répondre |
| `sections_vue.py` | vos sections montrées : page du panneau et commande `sections` |
| `marches_elargis.py` | les 312 marchés ajoutés pour couvrir les six sections (devises, matières premières, indices, actions, obligations), leur unité de cours et leur accès : des données, sans calcul (`docs/VALEURS.md`) |
| `cryptos.py` | la liste des cryptos que Binance échange contre l'USDT, avec leur nom : jetons indexés (actions, or, monnaies stables) écartés |
| `catalogue.py` | le catalogue : les mêmes informations pour toutes les valeurs (cours, variations, tendance, distance à l'achat, somme minimale), les six sections en bref, les actions de la BRVM |
| `valeurs.py` | une valeur, une section ou les signaux du jour en phrases, en français et en anglais : Rachelle et commande `valeurs` |
| `valeurs_noms.py` | reconnaître une valeur dans une question : noms, surnoms, symboles, mots courants à ne pas confondre |
| `pays.py` | les 87 pays classés par MSCI (revue 2026), leur indice, leur devise, et la Banque mondiale (API ouverte, relue chaque semaine) |
| `brvm.py` | la BRVM (Abidjan) : ses deux pages publiques lues après chaque séance, historique construit par le bot (data_brvm/) |
| `profil.py` | votre profil : pays, fuseau horaire et monnaie (TG_PAYS, TG_FUSEAU, TG_DEVISE), noms et fuseaux des 249 pays (base des fuseaux, sans réseau) ; langues officielles (CLDR), groupes de fuseaux alias, ville la plus proche d'une position (villes.tsv.gz, GeoNames) |
| `devise.py` | le capital dans votre monnaie (une soixantaine), frais de change et impôt compris : ce qu'un retrait complet rapporterait |
| `paiements.py` | moyens de payer de chaque pays et de sa zone (paiement mobile, cartes, passerelles, banque, envoi d'argent, USDT), en français et en anglais ; information seulement |
| `analyste.py` | analyste des 17 matières premières (méthode du prompt v1.2, sans IA) : régime, conseil d'experts, probabilité, invalidation, audit, journal et post-mortem, prévisions d'entraînement notées, relations mesurées, lacunes (data_analyste/) |
| `documents.py` | bibliothèque du propriétaire (Atelier) : fichiers, textes et leçons lus sur ce PC sans IA en ligne (Office, PDF, images par RapidOCR et vision locale, audio et vidéo par Whisper et FFmpeg), passages et recherche ; jamais la règle de trading ; commande `atelier` |
| `assimilation.py` | apprentissage continu (`docs/ECOLE.md`), un cycle après l'autre : identifier vos contenus, les comprendre (modèle local seul), chercher des cas semblables (sujets et mots-clés seulement), contrôler, s'exercer (boîtes de Leitner), aller à l'École, passer ses examens ; IA en ligne sur les seuls sujets, 1 $ par jour ; commandes `atelier apprendre/continu/progres` |
| `cursus.py` | l'ordre des études : huit matières au même titre, la moins avancée d'abord, valeurs suivies et notions découvertes comprises ; un cours relu tous les 90 jours, un sujet sans source repris dès le lendemain |
| `programme.py` | le programme d'études : 343 sujets, huit matières, trois niveaux, et où Wikipédia range chacun ; des données, et l'ajout d'un sujet que vous validez |
| `cadence.py` | quand le bot apprend : sans arrêt si personne ne se sert du PC, au ralenti sinon, peu sur batterie ; un cycle ou une étude, chacun son tour |
| `cours.py` | un cours : les phrases qui répondent à chaque question, avec leur source ; celles mises de côté pour l'examen ; exercices et corrections (data_atelier/cours/) |
| `examens.py` | l'examen de chaque matière, chaque semaine : le bot, le modèle local seul, le modèle avec les notes du bot ; bulletin et niveaux validés |
| `entrainement.py` | l'entraînement du bot sur ce PC (`docs/ENTRAINEMENT.md`) : lire les cours et la bibliothèque, faire écrire des questions, entraîner une couche de neurones, la juger sur des sujets jamais vus, ne la garder que si elle fait mieux ; commande `entrainement` ; jamais la règle de trading |
| `sens.py` | le sens d'un texte en 768 nombres, par un réseau ouvert de Google DeepMind (EmbeddingGemma 2) lu sur ce PC : téléchargement vérifié, mémoire rendue quand il ne sert plus |
| `vecteurs.py` | la bibliothèque retrouvée par le sens : chaque passage lu une fois, ses nombres gardés à côté de lui et effacés avec lui ; sous le seuil, aucun passage |
| `couche.py` | la couche de neurones que le bot entraîne (descente de gradient, moyenne de trois tirages), et ce qui range les textes devant une question |
| `exercices.py` | les questions d'entraînement écrites par le modèle local, à partir des phrases dont la licence le permet ; le cahier |
| `epreuve.py` | le jugement d'une couche : cinq parts, sujet par sujet, face au réseau seul ; la règle qui la garde ou l'écarte |
| `banc_sens.py` | cinquante questions de débutant et quinze hors sujet, écrites à la main, jamais apprises ; des données |
| `identification.py` | l'agent d'identification : ce qu'est un contenu (technique, cours, consignes, actualité, données, autre), par des signes que l'on peut relire ; votre mot l'emporte |
| `recoupement.py` | l'agent de contrôle : ce qu'affirme un contenu, comparé aux cours et aux pages publiques ; le modèle local n'est cru qu'avec les mots exacts de la source |
| `parcours.py` | le parcours d'un contenu : ce que les cinq agents en ont fait, et les étapes de vos consignes que le bot suit déjà ; relit, ne décide rien |
| `enquete.py` | l'enquête (`docs/RECHERCHE_APPROFONDIE.md`) : juge chaque phrase d'une source, question par question, et garde celles qui répondent, citées avec leur source ; sans IA ni réseau |
| `enquete_questions.py` | les questions que le bot se pose sur un sujet, et les mots, en français et en anglais, d'une phrase qui y répond ; des données |
| `enquete_lecture.py` | lire une source de l'enquête : ses vraies phrases, chacune avec celle à qui elle renvoie |
| `enquete_sources.py` | les sept agents qui réunissent les sources d'une enquête, tous en même temps, puis la seconde recherche sur ce qui manque ; une source muette est dite |
| `wikipedia.py` | lire Wikipédia, en français et en anglais : un seul endroit, une panne jamais prise pour « aucune page », un homonyme jamais pris pour le sujet |
| `anglais.py` | les mots d'une question en anglais, pour les forums et les travaux de recherche : une table, sans IA ; un mot inconnu n'est jamais deviné |
| `etude.py` | études de l'Atelier (`docs/ETUDE.md`), le bureau : lance les treize agents sur une vidéo, un audio, une image ou un document, garde leurs rapports (data_atelier/strategies/), étudie seul ce qui est ajouté (secteur et mémoire libre), envoie au Conseiller ce qui réussit tout ; jamais la règle de trading ; commandes `atelier etudier` et `atelier idees` |
| `etude_agents.py` | les treize agents d'une étude, l'un après l'autre : chacun écrit ce qu'il a fait, un agent en panne n'arrête pas les autres |
| `etude_aiguilleur.py` | l'aiguilleur : de quoi parle une source, et la file de l'étude automatique |
| `etude_lecture.py` | le lecteur : phrases, tableaux, pages scannées et textes d'images remis en ordre et en mots, chaque ligne avec son endroit (page, minute) ; fonctions pures |
| `etude_oeil.py`, `figures.py` | l'œil : vues différentes d'une vidéo (FFmpeg), figures d'un document, leur texte (RapidOCR), les plus parlantes décrites par le modèle de vision local |
| `etude_briques.py` | la liste fermée des 23 briques testables : nombres, bornes, valeur usuelle, preuve exigée |
| `etude_motifs.py` | l'analyste par motifs : les règles dites dans une phrase, en français ou en anglais (banc : `tests/test_etude_phrases.py`) |
| `etude_regles.py` | l'analyste (motifs, puis modèle local) et le vérificateur : preuve dans la source, unité, forme affirmative, bon sens |
| `etude_contradicteur.py` | le contradicteur : le modèle local relit chaque passage et dit si l'auteur suit la règle, la rejette ou la prête à d'autres (elle est alors écartée) ; une objection sans citation exacte est ignorée |
| `etude_alertes.py` | les alertes : promesse de gain, martingale, levier, stop absent ou serré, cadence courte ; ce que la source refuse n'en donne pas (banc : `tests/test_etude_alertes.py`) |
| `etude_rejeu.py` | le traducteur, le testeur (`strategy_lab.simulate`, frais et plafonds du bot, face à TrendGuard et à BTC conservé) et le juge (règle fixée d'avance) |
| `greffes.py` | l'améliorateur et le statisticien : chaque idée greffée seule sur la règle du bot (`ts.backtest`), huit épreuves écrites avant la mesure, marge selon le nombre d'essais, suivi en argent fictif |
| `etude_professeur.py` | le professeur : ce que la source ne dit pas, les notions hors de la liste, les liens entre sources, la leçon |
| `etude_carnet.py` | le carnet d'une étude : chaque réponse d'un outil lent gardée sous l'empreinte de ce qui l'a produite, pour reprendre sans tout relire |
| `modele_local.py` | le modèle local écouté au fil de sa réponse : une réponse coupée est gardée et refermée, une question de Rachelle passe avant les lectures de fond ; Ollama est-il ouvert (`up`), le modèle se repose-t-il (`resting`) |
| `ollama.py` | Ollama sur ce PC : l'ouvrir sans fenêtre quand vous parlez au modèle local, charger celui-ci, dire s'il est en mémoire |
| `formateur_securite.py` | formateur sécurité : cours défensif (éducatif) tiré des ouvrages fournis, chaque leçon reliée à une protection mesurée par `cyber.py` ; jamais offensif, aucune bibliothèque réseau |
| `cot.py` | positionnement des fonds : rapport COT de la CFTC (API publique, chaque jour), indice COT sur 3 ans, avis de l'expert positionnement de l'analyste aux extrêmes (information seulement) |
| `enso.py` | climat : El Niño / La Niña, indice ONI de la NOAA (chaque semaine), phase selon la définition de la NOAA, effet habituel par marché rappelé par l'expert climat de l'analyste, sans vote (information seulement) |
| `youtube.py` | le seul client de YouTube (API officielle, votre clé) : liens, temps, moments écrits par l'auteur, compteur du jour partagé par la page, Rachelle et l'Atelier, données effacées après 30 jours |
| `videos.py` | commande `videos` : saisie masquée de la clé, recherche, vos moments clés (data_videos/) |
| `toile.py` | le seul client des autres sources publiques que le bot interroge pour répondre (moteurs, Google Actualités, forums, réseau social, revues) : compte du jour, écart et pauses de chaque site (data_toile/), des mots de recherche seulement ; commande `toile` |
| `analyste_ia.py` | le prompt v1.2 (prompts/trendguard_v1_2.md) envoyé à l'IA activée : contexte rempli, outils contrôlés (autre IA, page de la liste blanche), mémoire écrite par l'IA vérifiée |
| `bourses.py` | bourses du monde : 28 places (séances, indices, régulateurs, accès depuis votre pays), pages officielles du Nigeria, du Kenya, du Maroc et de la BVMAC lues après chaque séance (data_bourses/), règle mesurée sur chaque place |
| `courtiers.py` | courtiers et plateformes : annuaire, cours des cryptos comparés entre plateformes (6 h), comptes de démonstration (MetaTrader 5, Alpaca papier, testnets CCXT ; réel refusé), plan miroir à blanc, adresses vérifiées à chaque requête |
| `levier.py` | levier étudié chaque semaine : politiques fixes et adaptative, emprunt compté, règle fixée d'avance ; jamais appliqué (comptant) |
| `uptime.py` | disponibilité : arrêts de plus d'une heure, leur cause, temps de marche |
| `learning.py` | apprentissage libre : normale des carnets, ruse réglée sur elle, prévisions corrigées par l'expérience |
| `evolution.py` | évolution encadrée : réglages ajustés par le bot sous épreuves, niveaux, essais de 30 jours |
| `report.py` | rapport quotidien : assemblage, archive, envoi, ligne de commande |
| `report_security.py` | contrôles de sécurité du rapport : secrets, clé Binance, Windows, alimentation, bibliothèques ; protections sûres appliquées seules |
| `sauvegarde.py` | la base du bot : sauvegarde de chaque nuit relue avant de compter, contrôle d'intégrité, et commande `restaurer-base` qui remet la dernière à la place d'une base abîmée, gardée à côté |
| `report_health.py` | santé du fond et de la forme : panneau, bot, disque et mémoire du PC, journal, stratégie, compétences, code |
| `report_render.py` | mise en page du rapport : texte, résumé court, page de l'e-mail |
| `maintenance.py` | recommandations appliquées seules : veille du PC, mises à jour validées par le propriétaire |
| `systeme.py` | accès au système partagé : programmes lancés sans fenêtre (`run` pour du texte, `quiet` pour des octets : le panneau n'a pas de console), git, GitHub, réglages de Windows, bibliothèques installées, disque et mémoire, serveur qui écoute sur ce PC (`listens`) ; seul lecteur de l'état du bot en dehors de lui (`read_state` ; illisible : `UnreadableState`, la raison et quoi faire) |
| `environnement.py` | environnement propre du bot (dossier `.venv`) : commande relancée dedans s'il est complet, un seul fil de calcul, Python du démarrage avec l'ordinateur |
| `commun.py` | petites fonctions communes, sans état (nombre ou rien, JSON strict, moments d'une série, séance du jour, donnée récente) : une seule écriture de chacune |
| `markdown.py` | rapports en Markdown : mise en forme du dépôt, fins de ligne LF, affichage |
| `texte.py` | nombres écrits à la française (`fr`, `fr_plain` ; jamais de « −0 »), dates (`jour` : « 24/11/2026 ») et décimales d'un prix (`decimales_prix` : PEPE garde ses chiffres utiles) pour le bot, le panneau, les rapports et les études ; `panel/static/js/core.js` applique les mêmes règles côté panneau |
| `pertinence.py` | le sujet d'une question et ce qui en parle : une seule règle pour tout ce que Rachelle cite (bibliothèque, actualités, web, vidéos) |
| `mecanismes.py` | « pourquoi l'or monte quand les taux baissent ? » : la cause et l'effet que nomme une question, leur sens, et la raison qui les relie ([MECANISMES.md](MECANISMES.md)) |
| `mecanismes_liens.py`, `mecanismes_mots.py` | les raisons connues, relues une à une, avec ce qui les rompt ; les mots qui nomment chaque chose, en français et en anglais (des données) |
| `mecanismes_valeurs.py` | les valeurs suivies que nomme un « pourquoi », et comment les dire dans une phrase |
| `mecanismes_mesure.py` | ce que les cours gardés disent d'une raison : ensemble, en sens contraire ou sans lien, et les six dernières semaines |
| `mecanismes_preuves.py` | pour chaque raison, la phrase exacte d'une source sûre et sa traduction (des données) |
| `mecanismes_texte.py` | une raison, écrite : ce qui répond, pourquoi, quand cela ne tient pas, ce que disent les cours, où le vérifier |
| `extraits.py` | ce qu'elle cite d'un texte : sans marques de mise en page, en commençant par la phrase qui répond ; l'essentiel d'une longue réponse |
| `garde_fou.py` | son garde-fou, passé avant toute réponse : secret collé masqué, demande dangereuse refusée |
| `verificateur.py` | le vérificateur : ce qu'aucune IA n'a le droit de dire (montant, pourcentage ou lien absent des sources, promesse, conseil), phrase par phrase |
| `journal.py` | journaux muets des simulations et des vérifications (`silent_logger`) |
| `alerts.py` | alertes Telegram, e-mail et WhatsApp ; un canal dont le mot de passe est refusé trois fois n'essaie plus qu'une fois par jour |
| `market_watch.py` | veille : annonces officielles de Binance, actualités, avis des IA ; lecture du web (`http_get`) et pannes dites en français (`friendly_error`, `site_error`) |
| `regimes.py` | régimes de marché : tendance de BTC, volatilité, appétit pour le risque, phase ; information et journal des trades, aucune décision |
| `garde.py` | garde « NO TRADE » avant les achats du jour : données, mouvement de BTC, perte du jour, disque ; seuils sans effet sur 8 ans de résultats |
| `postmortem.py` | analyse après chaque trade : régime à l'achat, meilleur et pire moment en R, glissement, leçon |
| `risque.py` | risque d'un jour du portefeuille (VaR et CVaR historiques) |
| `stress.py` | tests de résistance des positions du moment : krachs sans stops, crise de liquidité, pic de volatilité, retrait de la cote, décrochage de l'USDT |
| `qualite.py` | qualité des données : note sur 100 des clôtures avant chaque décision, bougies incohérentes comprises |
| `attribution.py` | attribution des résultats : par crypto, régime, type de sortie, leçon ; pourquoi le bot a gagné ou perdu |
| `evenements.py` | calendrier économique : grandes annonces américaines (information), réaction du bitcoin mesurée avec le temps |
| `registre.py` | registre des expériences (évolution, contrôles) rejouables à l'identique, carte du modèle |
| `contrats.py` | contrats entre les modules : le registre (version, propriétaire, classification), le validateur, les migrations et le document `docs/CONTRATS.md`, qui en est tiré |
| `contrats_base.py` | types et vérifications communs des contrats : confiance, incertitude, provenance, montant, enveloppe, erreur |
| `contrats_ordres.py` | contrats du chemin d'un achat : intention, contrôle du risque, politique, autorisation, validation finale, mode sûr |
| `contrats_analyse.py` | contrats de l'analyse des marchés et de la stratégie |
| `contrats_ia.py` | contrats des IA : appel, accord et désaccord entre modèles, fiche |
| `contrats_rapports.py` | contrats des rapports d'examen : la note suit les critères, un défaut P0 l'emporte sur la note |
| `porte.py` | porte d'exécution : contrôle déterministe du risque et autorisation avant chaque achat ; mode sûr |
| `audit.py` | journal d'audit chaîné : chaque opération critique avec son type, sa décision et sa cause, toute modification détectée |
| `cognitif.py` | noyau cognitif : plan en graphe de tâches validé, orchestration (états, délais, nouveaux essais selon la cause, annulation), vérification croisée, incertitude, décision jamais autorisée seule |
| `expert.py` | diagnostic expert par le noyau cognitif (lecture seule), chaque jour à 00:45 UTC et à la demande |
| `agents.py` | socle multi-agents : manifestes, registre (quarantaine, disjoncteur, mesures), bus de messages, tableau noir cloisonné, superviseur, débat, désaccord, consensus |
| `finance.py` | cœur d'intelligence financière : instruments, qualité, indicateurs versionnés sans fuite, régime, liens, scénarios, prévisions de fréquence et calibration, signal, classement, « pas de trade » ; consultatif |
| `moteur_quant.py` | moteur quantitatif, consultatif : rendements, statistiques, lois et normalité, tests (et tests multiples), stationnarité, persistance, volatilité (EWMA, GARCH), corrélations, covariance rétrécie, composantes principales, régression, bêta à BTC, cointégration, pouvoir prédictif de la règle, anomalies, ruptures, régimes cachés ; manifeste reproductible ; aucun ordre |
| `moteur_strategie.py` | moteur de stratégie : la règle en fiche déclarative (langage sûr, sans code exécuté), versionnée et verrouillée sur le code, validée jusqu'à « prête pour le backtest », vérifiée chaque nuit contre la règle exécutée ; chaque crypto candidate ou « pas de trade » avec la condition qui manque ; consultatif |
| `moteur_backtest.py` | moteur de backtest : la boucle du bot entourée de preuves (manifeste reproductible, données validées, coûts, glissement et retard éprouvés, capacité, régimes, références, Sharpe probabiliste et dégonflé, probabilité de sur-ajustement, équipe rouge), verdict et « prête pour le moteur de risque » ; étude hors ligne |
| `moteur_risque.py` | moteur de risque : avant et après les achats de chaque décision, VaR et perte moyenne au-delà (quatre méthodes, la plus prudente retenue, calibrée), volatilité, queue, corrélations, concentration, liquidité, baisse, budget, contributions, stress et stress inversé, note, état et décision valables 24 heures ; sans évaluation valide, la porte refuse tout achat |
| `moteur_portefeuille.py` | moteur de portefeuille, consultatif : à chaque décision, poids, exposition, liquidités, concentration, risque engagé, volatilité, contributions au risque ; mêmes cryptos réparties autrement (parts égales, inverse de la volatilité, variance minimale, parité de risque, Sharpe maximal) ; contraintes jamais relâchées ; jamais de rééquilibrage ni d'ordre ; étude de la taille des achats |
| `acceptation.py` | critères d'acceptation du paper (AC-001 à AC-044) : chaque critère mesuré sur le bot ou prouvé par des tests du dépôt, note pondérée, observation, paper contre backtest de la même période, verdict (prêt pour le moteur de politique, ou bloqué et pourquoi) ; jamais une autorisation du réel |
| `politique.py` | moteur de politiques : registre déclaratif et versionné des règles d'achat (22 politiques, langage fermé), action la plus grave, décision expliquée valable 5 minutes, politique illisible = blocage ; comparé à chaque achat à la porte d'exécution, qui seule applique ; simulation des politiques de risque |
| `autorisation.py` | moteur d'autorisation : identités, rôles, permissions et conditions du moment, refus par défaut, séparation des tâches (la règle propose, la porte autorise, le bot exécute), aucune IA ni agent avec un droit critique, délégations sans re-délégation ; vérifié à chaque achat et à chaque action du panneau |
| `porte_examen.py` | examen de la porte d'exécution : critères AC-001 à AC-050 (code, bot, tests du dépôt), une seule route d'achat vers Binance vérifiée, chaos de 10 000 demandes jugé par un oracle indépendant, note pondérée et verdict qui n'autorise jamais le réel |
| `deploiement.py` | exécution réelle par paliers : palier lu dans vos réglages (jamais de promotion automatique), portes mesurées entre paliers, plafonds du réel contrôlé appliqués par la porte d'exécution en réel, qualité des exécutions (écart au cours de décision, délai), examen AC-001 à AC-060 |
| `controle.py` | plan de contrôle de la production, en lecture seule : 18 services et leur santé (vivant, prêt, métier), dépendances et points uniques de défaillance, objectifs de service et budgets d'erreur, incidents P0 à P4 regroupés par cause avec leur procédure versionnée, RPO et RTO mesurés, superviseur borné, examen AC-001 à AC-060 |
| `apprentissage.py` | apprentissage continu et gouvernance des modèles : registre et fiches des 11 modèles, niveau de risque, machine d'états, champion et challenger, dérive (données, concept, performance, exécution), frontières de l'apprentissage vérifiées, évolution gelée en réel contrôlé, examen AC-001 à AC-070 |
| `cyber.py` | cybersécurité et autodéfense, en lecture seule : inventaire des actifs sans aucun secret, adresses Internet du code comparées à une liste blanche, intégrité du code (fichiers modifiés hors Pull Request), bibliothèques à la version testée, événements et réponse prévue, jamais offensif, examen AC-001 à AC-070 |
| `recherche.py` | recherche et connaissances, en lecture seule : 12 sources classées en 4 rangs avec leur confiance (rang, fiabilité mesurée, fraîcheur), leur validité et leurs dépendances, verdict de chaque affirmation sur laquelle le bot agit, contradictions du jour, examen AC-001 à AC-080 |
| `memoire.py` | mémoire et graphe de connaissances reconstruits depuis les sources de vérité (état du bot, journal financier, registres) : chaque fait avec sa provenance, ses dates et sa nature (observé, déduit, rapporté) ; tout sur une entité, ce qui était vrai à une date, chemin ; note de santé |
| `monde.py` | modèle du monde et raisonnement : état du monde daté, sourcé et classé (observé, interprété, déduit, scénario, décision), 90 instantanés et ce qui a changé, histoire jour par jour, raisonnement de la décision du jour, scénarios de choc sans probabilité, note de qualité |
| `causal.py` | intelligence causale : graphe causal de la règle (versionné, sans cycle), interventions do() dans le simulateur époque par époque avec témoin négatif, paradoxe de Simpson, niveau de preuve de chaque lien (4 au plus sans expérience réelle), causes racines des incidents |
| `objectifs.py` | mission et objectifs : la porte du réel point par point, l'acceptation du paper et les paliers du réel en objectifs mesurables (critère, état, qui agit, dépendances), chemin critique, estimation en fourchette, vos actions ; un plan ne lance rien |
| `jumeau.py` | jumeau numérique : l'essai paper rejoué par la boucle de backtest (achats identiques, écarts expliqués), Monte-Carlo par blocs dont la convergence est vérifiée, crises rejouées, panne de données injectée, sensibilité aux réglages ; isolé de la production |
| `perception.py` | perception multi-sources : observations datées de chaque source (bougies du bot, caches, note des données, carnets, horloge, calendrier), alignées dans le temps, recoupées (confirmées ou en conflit, jamais une moyenne), inconnus dits ; manifeste des dépendances statut × type |
| `gouvernance.py` | gouvernance de l'architecture : RACI normalisée (un seul responsable), qui peut quoi, une source de vérité par donnée, frontières critiques vérifiées dans le code, zéro échec silencieux, dix portes de qualité et la note ; lecture seule |
| `ingenierie.py` | ingénierie et exploitation : changements du code tracés (git), tests et couverture par module, chaîne de contrôle GitHub, versions figées contre installées, retour arrière, auto-modification interdite (seule la mise à jour validée par vous écrit) |
| `sre.py` | fiabilité (SRE) : anomalies avec leur référence, prévisions de panne (disque, arrêts aux mêmes heures), capacité, rayon d'impact, remédiations classées LOW à CRITICAL (seule la relance du bot est automatique) ; une mesure par jour dans `<bot>.sre.json` |
| `chantiers.py` | feuille de route : composants, priorités, dépendances typées, preuves, santé, portes 1 à 8 ; la porte du réel ferme les achats réels |
| `modeles.py` | socle multi-modèles d'IA : registre des fournisseurs et des modèles, cycle de vie (banc obligatoire), invites versionnées, routeur par politique, santé, disjoncteur, repli tracé, réponses vérifiées, budgets de jetons et de coût, confidentialité, fiches et mesures ; Rachelle et la veille passent par lui |
| `comite.py` | comité de quinze agents financiers (quatre informent sans voter), consultatif : avis motivé sur chaque crypto que la règle propose d'acheter, banc d'essai |
| `donnees.py` | socle de données : journal financier (décisions, signaux, contrôles du risque, ordres, exécutions, trades) dans la base du bot, migrations, lignée de chaque trade |
| `libre.py` | bot libre : second portefeuille fictif qui apprend de chaque source, se fait son avis, agit seul et révise ses propres règles chaque semaine, à côté du bot principal |
| `savoir.py` | noyau de savoir : textes de la presse, des moteurs de recherche, d'un forum, d'un réseau social et avis des IA, chaque source jugée sur les cours réels ; l'avis des sources prouvées peut seulement reporter un achat |
| `collecte.py` | une lecture d'Internet, toutes les 15 minutes, dans un processus à part : les textes, puis chaque carnet d'information à son rythme (bibliothèque, bourses, COT, climat…) ; une source en panne n'arrête pas les suivantes ; commande `savoir` |
| `watch_claude.py` | avis de Claude pour la veille |
| `diagnostics.py` | auto-diagnostic hebdomadaire (lecture seule) |
| `strategy_lab.py` | laboratoire des stratégies |
| `replay.py` | rejeu paper sur un historique réel ; bot simulé commun au rejeu et à l'animation (`simulated_bot`) |
| `replay_animation.py` | page d'animation du rejeu |
| `cli.py` | ligne de commande |

## Le panneau `panel/`

| Fichier | Rôle |
| --- | --- |
| `__main__.py` | `python -m panel [--demo] [--host H] [--port P]` : lance le panneau |
| `server.py` | serveur local : pages, API (une table de routes), sécurité des accès, anticipation |
| `entrees.py` | les entrées du panneau : cette machine (ou un tunnel SSH), le réseau local, l'adresse publique d'un serveur ; ce que chacune exige et permet |
| `security.py` | centre de sécurité : état des protections en direct ; alimentation, disque et mémoire repris du rapport quotidien |
| `data.py`, `market.py` | lecture de la base du bot (sans la modifier) ; cours publics de Binance, lus d'avance et gardés : une page n'attend jamais le réseau |
| `fraicheur.py` | une valeur lue sur Internet sans faire attendre le panneau : gardée, puis relue en arrière-plan ; `market.py` et `plateforme_cours.py` en héritent |
| `niveaux.py` | la règle du bot sur un graphique : ses niveaux jour par jour, pour toute valeur |
| `plateforme.py` | la page « Trading manuel » : ce qu'elle montre et transmet ; les règles sont dans `trendguard/manuel*.py` |
| `plateforme_cours.py` | les cours de toute valeur : bougies, cours du moment, séance, retard de la source |
| `plateforme_moteur.py` | son battement : les cours que vos ordres, vos positions et vos alertes attendent, et les bougies manquées relues au retour |
| `equipe.py` | la page « Trading auto » : ce qu'elle montre et transmet, et le fil qui réunit l'équipe une fois par jour ; les règles sont dans `trendguard/equipe*.py` |
| `control.py` | bouton AUTO / ARRÊTER (superviseur), démarrage avec l'ordinateur |
| `comptes.py` | la page « Comptes » : ce qu'elle montre et transmet ; les règles sont dans `trendguard/comptes.py` ; jamais une clé ni un verrou du réel, et rien de votre compte Binance pour Rachelle |
| `interface.py` | interface humain-IA du panneau : chaque commande classée (aucune n'exécute un ordre), fraîcheur des données, « Pourquoi ? » sous chaque réponse de Rachelle, état global en dix domaines, attribution des actions, examen AC-001 à AC-070 |
| `assistant.py` | Rachelle : la conversation (garde-fou, réponse immédiate, leçons) ; tout le reste, elle le demande au bot (`bureau.py`) |
| `rachelle_sujets.py` | de quoi parle une question, et la réponse intégrée qui en découle, dans la langue demandée |
| `rachelle_fr.py`, `rachelle_fr_moteurs.py` | ses réponses en français, sujet par sujet ; celles sur les moteurs du bot et leurs examens |
| `rachelle_en.py` | ses réponses en anglais, pour toute langue autre que le français |
| `rachelle_commun.py` | ce que ses langues partagent : mots ramenés à leur forme simple, cryptos citées, durées, pays de l'appareil |
| `rachelle_passages.py` | les passages de la bibliothèque et les leçons qui répondent vraiment à une question |
| `news.py` | actualités (18 flux, au moins un par section) et cours des marchés du panneau |
| `presse.py` | de quelles valeurs parle chaque article, et lesquels sont « à vous » |
| `rachelle_presse.py` | les actualités d'une valeur ou d'une section, dites par Rachelle, en français et en anglais |
| `rachelle_pourquoi.py` | pourquoi un marché bouge, dit par Rachelle en français et en anglais : la raison que le bot connaît, ou l'aveu qu'il n'en connaît aucune |
| `rachelle_comptes.py` | vos comptes dits par Rachelle, en français et en anglais ; jamais un montant de votre compte Binance |
| `rachelle_trading.py` | votre trading manuel dit par Rachelle, en français et en anglais ; jamais vos étiquettes ni vos notes |
| `rachelle_auto.py` | le trading auto dit par Rachelle, en français et en anglais : la bourse de l'équipe, la technique de chaque section, la dernière réunion |
| `rachelle_serveur.py` | le bot sur un serveur, dit par Rachelle en français et en anglais : l'héberger, ouvrir son panneau, ce qui change quand il y est |
| `bureau.py` | le bureau du bot : la seule porte par laquelle Rachelle lui parle (question à approfondir, conversation, leçons, passages) ; ce qui manque ou tombe en panne laisse sa réponse intégrée |
| `orchestre.py` | l'orchestre du bot (`docs/RACHELLE.md`) : qui travaille, dans quel ordre, et la réponse qui s'écrit pendant ce temps |
| `repartiteur.py` | une question mérite-t-elle une enquête, et sur quoi : un sujet, une valeur, une question qui met deux sujets en rapport, des mots libres |
| `demande.py` | une question en cours : l'itinéraire de ses agents, son brouillon, sa réponse |
| `collecteurs.py` | ce que le bot a déjà, sur ce PC : faits, autres analyses, bibliothèque, actualités, pièces jointes |
| `enqueteur.py` | ce qu'il cherche : son cours, puis sept agents en même temps, une seconde recherche sur ce qui manque ; lectures comptées, une page lue une fois |
| `dossier.py` | le dossier d'une question : ses parties, leurs sources numérotées, ce qu'en lit chaque IA ; ce qui est à vous ne va qu'au modèle local |
| `redacteur.py` | ce qu'écrivent les IA : le modèle local une partie à la fois, les IA en ligne en entier, leur harmonisation ; leurs invites enregistrées |
| `relecture.py` | la relecture : chaque phrase confrontée à ce que l'IA a lu, titres et listes mis en forme, solidité de la réponse |
| `composition.py` | la réponse que vous lisez : l'essentiel, une partie par question, les faits du bot, ce qui reste ouvert, la suite, les sources, les limites |
| `memoire.py` | ce que le bot en retient : le cours du sujet, une notion nouvelle au programme, une réponse solide à une question libre |
| `consultation.py` | consulter une IA par le socle multi-modèles (`AIHelper.consult`) : invite, confidentialité, banc, budget et trace |
| `orchestre_textes.py` | les mots des agents : leur nom, leurs étapes, les titres de la réponse, en français et en anglais |
| `demo_enquete.py` | les sources écrites pour la démonstration : rien n'y est lu |
| `dialogue.py` | conversation continue avec le modèle local : ce qu'il lit de chaque message, ses phrases vérifiées avant d'être montrées, l'arrêt, l'oubli |
| `dialogue_calculs.py` | les calculs d'un message, faits par le code pour le modèle local |
| `videos.py` | page Vidéos : recherche ou lien collé, moments, état ; la clé n'y est jamais envoyée ; la même page en démonstration |
| `atelier.py`, `editeur.py` | page Atelier : l'École, vos contenus et leur parcours, votre mot sur leur nature, l'envoi par morceaux ; éditeur de code protégé (sur ce PC seulement, fichiers du réel en lecture seule, contrôles, commit annulable) |
| `conseiller.py` | conseiller de l'Atelier : réponse approfondie (mémoire, Wikipédia, arXiv, autres IA qui ne reçoivent que la question, harmonisation par le modèle local), questions du bot gardées comme leçons, auto-diagnostic (Ruff, échecs silencieux, frontières, adresses, dépôt), ce que propose l'École, et propositions appliquées seulement sur validation, par l'éditeur protégé |
| `demo.py` | données fictives pour `--demo` et les tests |
| `demo_comptes.py` | les trois comptes en démonstration : les vraies règles, tout en mémoire |
| `demo_plateforme.py` | le trading manuel en démonstration : cours d'exemple pour toute valeur, bourse déjà remplie |
| `demo_equipe.py` | le trading auto en démonstration : la vraie équipe sur des cours d'exemple, quelques réunions déjà tenues |
| `static/app.js` | point d'entrée : thème, achat en temps réel, clavier, démarrage |
| `static/js/core.js` | outils communs : formats, DOM, tableaux, temps de chargement, API, notifications |
| `static/js/charts.js` | graphiques communs : options, flèches d'achats et de ventes, stops, courbes animées |
| `static/js/zoom.js` | zoom et période de toutes les courbes : − + ↺, périodes qui glissent avec le temps, période visible écrite |
| `static/js/indicateurs.js` | calculs des indicateurs techniques, purs et testés |
| `static/js/analyse.js` | graphique d'analyse : prix, indicateurs, panneaux synchronisés, lectures technique et rapide |
| `static/js/etat.js` | état du bot, barre du haut, bouton AUTO, achat en temps réel |
| `static/js/navigation.js` | onglets, titre et sous-titre de la page (l'info-bulle de son onglet), rafraîchissement de la page affichée |
| `static/js/detail.js` | fenêtre de détail d'un graphique |
| `static/js/connexion.js` | mot de passe du panneau |
| `static/js/somme.js` | la somme minimale dans le navigateur : la règle de `capital_minimum.py`, recalculée à chaque nombre écrit, en USDT ou dans la monnaie du profil |
| `static/js/valeurs.js` | une valeur dans l'interface : son nom dans les deux langues, l'avis de la règle en mots, la recherche, le catalogue lu une fois pour toutes les pages |
| `static/js/liste.js` | les valeurs d'une section ou de toutes, en cartes ou en liste : filtres, tri, recherche, courbes chargées à la vue |
| `static/js/six.js` | les six cartes de section, identiques, et les achats possibles de chacune |
| `static/js/recherche.js` | le champ « Chercher une valeur » du tableau de bord et des graphiques |
| `static/js/pages/*.js` | une page par onglet (tableau, actualités, graphiques, positions, veille, journal, réglages) ; `valeurs.js` : toutes les valeurs ; `marches.js` : une page par section, sur un seul modèle ; `comptes.js` : vos comptes, Démo, Live et capital du bot ; `cryptos.js` : ce que la page Cryptos a de plus, le choix des cryptos du bot ; `sections.js` : vos sections, leur choix et leur portefeuille fictif ; `pays.js` : les pays du monde ; `brvm.js` : la BRVM |
| `static/js/trading/*.js` | la page « Trading manuel » (`pages/trading.js` l'assemble), une partie par fichier. `bureau.js` : la valeur choisie, les actions, et les événements qui relient les autres ; `ticket.js` : l'ordre ; `tableaux.js` : positions, ordres, journal ; `graphiques.js`, `cadre.js`, `gestes.js`, `traits.js`, `seuils.js`, `place.js` : les graphiques, leurs dessins et leurs niveaux à déplacer ; `carnet.js`, `reperes.js`, `marche.js`, `bilan.js`, `rejeu.js` : une vue chacun ; `mots.js` : les codes du serveur en clair ; `pieces.js` : les pièces de formulaire |
| `static/js/auto/*.js` | la page « Trading auto » (`pages/auto.js` l'assemble) : `suivi.js`, la bourse, sa courbe et ses positions ; `reunion.js`, les comptes rendus et les notes des conseillers ; `techniques.js`, ce que suit chaque section et ses chiffres ; `mots.js`, les codes du serveur en clair |
| `static/js/assistant.js` | fenêtre de Rachelle, garde-fou des secrets côté navigateur ; itinéraire des agents, réponse qui s'écrit, bouton « Approfondir », questions à poser ensuite, pièces jointes, liens des sources |
| `static/js/etudes.js` | études de l'Atelier : les treize agents et leur verdict, source par source |
| `static/js/ecole.js` | l'École du bot : bulletin des huit matières, cadence, journal ; le parcours d'un contenu devant les cinq agents |
| `static/js/entrainement.js` | l'entraînement du bot : le réseau et son téléchargement, les notes avec et sans la couche, le retour à l'origine |
| `static/js/contenus.js` | la bibliothèque de l'Atelier : vos contenus, triés par nature, et à part ce que le bot a appris seul |
| `static/js/formes.js` | les formes communes de la page Atelier : bloc qui se déplie, étiquette, phrase, liste, petit tableau, lien |
| `static/js/geo.js` | pays de l'appareil : fuseau horaire, langue ou position (« Me localiser ») |
| `static/js/i18n.js`, `langue.js`, `i18n/*.js` | langues du panneau : traduction, choix de la langue, dictionnaires (`docs/LANGUES.md`) |
| `static/js/rapport.js` | rapport quotidien et centre de sécurité (onglet Réglages) |
| `static/sw.js` | interface gardée sur l'appareil : le panneau s'ouvre sans réseau |
| `static/app.css` | une feuille, en 12 sections numérotées (sommaire en tête) |

Règles de l'interface : une page s'enregistre auprès de `navigation.js` et ne
connaît pas les autres pages ; ce qu'une page doit annoncer passe par un
événement (« tg:achat ») ; tout texte venant des données passe par
`textContent` ; un contrôle (bouton, groupe de boutons, liste, recherche) a la
hauteur `--ctl-h` ; une couleur d'indicateur vient de la palette validée
(`--s1` à `--s6`) ; une courbe a sa barre de zoom (`zoom.js`), et un
rafraîchissement ne défait jamais un zoom fait à la main. Un onglet se range
dans un des six groupes du menu, et son info-bulle dit ce que contient sa
page (écrite sous son titre) ; une page longue se range en parties titrées
(`.page-part`, `.page-section`).

## Le paquet `v29/`

L'ancien fichier `v29.py` (7 483 lignes) mélangeait le moteur d'exécution
utilisé par TrendGuard et l'ancien bot V29.6 intraday. Ils sont maintenant
séparés : `v29/` ne contient que le moteur, et l'ancien bot est rangé dans
`v29/intraday/`, chargé seulement quand on s'en sert.

| Moteur (`v29/`) | Rôle |
| --- | --- |
| `constants.py` | constantes, dossier du programme et dossier des fichiers du bot, fichier `.env` |
| `utils.py` | variables d'environnement, secrets masqués, heure de Binance, client Binance |
| `config.py` | configuration par paire |
| `models.py` | types partagés : positions, portefeuille, contexte |
| `infra.py` | journaux, alertes Telegram, verrou d'instance, heartbeat |
| `store.py` | base SQLite : état, trades, intentions d'ordres |
| `exchange.py` | adaptateur Binance Spot : ordres, soldes, règles de marché |
| `risk.py` | taille des positions, disjoncteurs, stops |
| `execution.py` | moteur d'exécution : entrées, protections, sorties |
| `reconciliation.py` | réconciliation avec Binance au démarrage |
| `__main__.py` | `python -m v29` : l'ancien bot V29.6, en ligne de commande |

| Ancien bot (`v29/intraday/`) | Rôle |
| --- | --- |
| `adaptive.py`, `indicators.py`, `signals.py` | moteur adaptatif, indicateurs et signaux |
| `blockchain.py` | wallet EVM (optionnel, avec web3) |
| `backtest.py` | métriques, backtest, walk-forward du bot V29 |
| `runner.py`, `cli.py` | boucle et ligne de commande (`python -m v29`) |

`import v29` donne accès à tous les noms du moteur (`v29.Store`,
`v29.ExecutionEngine`…) sans charger l'ancien bot ni web3 ; l'ancien bot :
`from v29 import intraday`. Un test le vérifie.

## Les études `research/`

Lancées à la main (`python -m research.<etude> --cache data_binance`), en
lecture seule. Une étude mesure ; elle ne change jamais une règle.

| Étude | Question et rapport |
| --- | --- |
| `adaptation.py`, `palier.py` | adapter le risque ? choisir seul 1 à 2 % par achat ? (`ADAPTATION.md`) |
| `selection.py` | quelles cryptos, et prendre ses bénéfices ? (`SELECTION.md`) |
| `robustness.py` | les résultats tiennent-ils quand tout se dégrade ? (`ROBUSTESSE.md`) |
| `exam.py` | chaque règle du bot est-elle utile ? (`EXAMEN.md`) |
| `regimes.py` | dans quels marchés la règle gagne-t-elle ? (`REGIMES.md`) |
| `couts.py` | que coûtent les vrais carnets d'ordres ? (`COUTS_REELS.md`) |
| `petit_capital.py` | 100 USDT comme 10 000 ? (`PETIT_CAPITAL.md`) |
| `garde.py` | quels seuils pour la garde « NO TRADE » ? (`PLATEFORME.md`) |
| `profil_prudent.py` | faut-il réduire le risque en baisse ? (`PROFIL_PRUDENT.md`) |
| `comite.py` | le comité d'agents aurait-il aidé ? (`COMITE_ETUDE.md`) |
| `sentiment.py`, `macro.py` | financement, peur, VIX, dollar, taux (`SENTIMENT.md`, `MACRO.md`) |
| `levier.py` | un levier ? (`LEVIER.md`) |
| `combinaisons.py`, `meilleurs.py`, `greffes.py` | d'autres stratégies, les meilleurs suiveurs de tendance, les idées classiques (`COMBINAISONS.md`, `MEILLEURS.md`, `GREFFES.md`) |
| `univers_crypto.py`, `binance_hors_cryptos.py` | plus de cryptos ? les actions et l'or de Binance ? (`UNIVERS_CRYPTO.md`, `BINANCE_HORS_CRYPTOS.md`) |
| `multi_actifs.py`, `marches_ajoutes.py`, `pays.py` | la règle hors des cryptos (`MULTI_ACTIFS.md`, `MARCHES_AJOUTES.md`, `PAYS.md`) |
| `sections.py` | toutes les sections au même titre : quel partage du capital, et avec quelle somme ? (`SECTIONS_ETUDE.md`) |
| `toutes_valeurs.py` | jusqu'où élargir ? les marchés étudiés contre toutes les valeurs, section par section (`TOUTES_LES_VALEURS.md`) |
| `techniques.py` | quelles techniques d'achat et de vente gagnent, section par section ? Écrit aussi ce que suit l'équipe du trading auto (`TECHNIQUES.md`) |
| `commun.py` | leurs données, leurs options et l'écriture du rapport, une fois pour toutes |
| `diagnostic_code.py` | mesures de la structure du code (`DIAGNOSTIC_CODE.md`) |
| `villes.py` | refait la table des villes du panneau (GeoNames) |

## Une seule boucle de backtest

`trendguard/trend_strategy.py` contient LA boucle de backtest (`backtest`),
avec les mêmes fonctions que le bot (`update_positions`, `plan_entries`) et
une seule formule de taille de position (`entry_levels`, `size_position`).
Les études la réutilisent avec des crochets (`BacktestHooks`) au lieu de la
recopier :

| Étude | Crochet utilisé |
| --- | --- |
| profil prudent, espérance récente, corrélation, entrées par jour (`research/adaptation.py`) | `risk_cap`, `filter_plans` |
| auto-sélection des plus rentables, prise de bénéfice (`research/selection.py`) | `choose`, `take_profit` |
| palier de risque rejoué pas à pas, arrêt d'urgence levé seul (`research/palier.py`) | `risk_scale` |
| idées des meilleurs suiveurs de tendance : cible de volatilité, filtres, renforts, cash rémunéré (`research/meilleurs.py`) | `risk_scale`, `choose`, `add_on`, `cash_yield` |
| variantes de tendance et de régime (`trendguard/strategy_lab.py`) | paramètres et régime |
| toutes les sections au même titre (`trendguard/sections_rejeu.py`, `research/sections.py`) | `plan`, `sell`, `exec_cost` |
| idées de vos vidéos et documents, greffées une à une (`trendguard/greffes.py`, `research/greffes.py`) | `choose`, `sell`, `take_profit`, paramètres |

Seules les stratégies aux règles différentes (rotation et retour à la
moyenne du laboratoire, stratégies lues dans une source) ont leur simulateur
(`strategy_lab.simulate` ; crochet `levels` : niveaux d'achat et de stop,
ceux du bot par défaut), qui calcule la taille des positions avec la même
formule. Une correction faite
dans la boucle vaut ainsi pour le bot, le backtest et toutes les études :
les trois rapports régénérés après cette unification sont identiques, à
l'octet près.

## Dépendances

```text
research ──► trendguard ──► v29
panel ─────► trendguard ──► v29
trendguard_bot.py ─► trendguard
```

- `v29` ne connaît ni TrendGuard ni le panneau ; son moteur ne dépend pas
  de l'ancien bot (`v29/intraday/`).
- Dans `trendguard`, `config.py`, `selection.py` et `explain.py` ne
  dépendent pas du bot ; `bot.py` s'appuie sur eux, sur la stratégie,
  l'anticipation, la veille et le diagnostic ; `cli.py` assemble le tout et
  n'est importé que par les points d'entrée (`trendguard_bot.py`,
  `python -m panel`).
- Le rapport quotidien est en quatre fichiers : `report.py` assemble les
  contrôles de `report_security.py` et de `report_health.py`, puis les met en
  page avec `report_render.py`. Le panneau reprend les mêmes constats
  (`panel/security.py`, dont hérite `PanelApp`) : un seuil ou un texte ne
  s'écrit qu'une fois.
- Les fichiers du bot se lisent et s'écrivent par `autonomy.py` :
  `read_json` pour afficher (vide si le fichier ne se lit pas) ;
  `read_strict` quand le prendre pour vide serait dangereux ;
  `read_to_rewrite` avant de le réécrire (abîmé, il est mis de côté sous le
  nom `.abime`) ; `write_json` et `write_text` écrivent à côté, puis
  remplacent d'un coup : une panne de courant ne coupe jamais un fichier.
  Tout envoi d'alerte passe par une seule fonction (`AlertHub._send`), toute
  lecture du web par `market_watch.http_get`.
- Hors du bot, son état se lit par `systeme.read_state` seulement. Une base
  absente donne un état vide (bot neuf) ; une base abîmée ou occupée lève
  `UnreadableState`, jamais prise pour un bot sans position. Une page qui peut
  s'afficher sans l'état passe par `known_state`, et dit ce qui manque.
- Une panne de réseau se dit par `market_watch.site_error` pour un site public
  (il n'a pas de clé à refuser), par `friendly_error` pour un service appelé
  avec une clé.
- Seul `bot.py` importe l'exécution des ordres. `gouvernance.reach` lit tout
  le code chaque nuit : un module ajouté demain est surveillé sans être
  inscrit nulle part.
- Le bot est une seule classe en trois fichiers : `bot.py` (le cœur),
  `bot_routines.py` et `bot_execution.py` (deux parties ajoutées par
  héritage), avec les types communs dans `bot_types.py`.
- Le panneau lit la base du bot sans la modifier et ne passe aucun ordre.
- Rachelle (`assistant.py`, `rachelle_*.py`) ne parle qu'au bot, par
  `bureau.py` : ses modules n'atteignent ni une IA, ni le web, ni la
  bibliothèque, ni les agents (`tests/test_rachelle_bureau.py` le vérifie).
- Le code du bot n'importe jamais `research` : le laboratoire et les études
  chargent leurs données par la même fonction (`evolution.load_history`, via
  `research/commun.py` pour les études).

## Règles communes

- **Langue** : commentaires, documentation, messages et journaux en
  français ; noms de variables et de fonctions en anglais.
- **Imports** : bibliothèque standard, puis bibliothèques externes, puis
  modules du projet (`v29`, `trendguard`, `panel`, `research`), puis imports
  relatifs. Ordre vérifié par `ruff` (`pyproject.toml`), comme les imports
  inutilisés et les erreurs courantes.
- **Types** : `mypy` lit tout le code (`pyproject.toml`) et refuse ce qui le
  casserait en marche : une fonction qui ne rend pas ce qu'elle annonce, un
  argument oublié, un nom qu'un module n'a pas.
- **Journaux** : une étiquette entre crochets par sujet (`[ORD]`, `[STOP]`,
  `[VEILLE]`, `[RUSE]`, `[ANTICIPATION]`…).
- **Nombres** : dans une phrase affichée, écrits à la française par
  `texte.fr` (virgule décimale, espace des milliers, vrai signe moins). Le
  point décimal reste dans les journaux techniques de la forme `clé=valeur`,
  la consigne envoyée aux IA et les nombres envoyés à Binance.
- **Simulations** : un seul bot simulé (`replay.simulated_bot`) et un seul
  journal muet (`journal.silent_logger`) pour le rejeu, l'animation et les
  vérifications.
- **Modules** : un seul métier par module, dit par sa première phrase et par
  sa ligne dans ce document. Un nom s'importe du module qui le définit,
  jamais d'un autre ; aucun import en rond.
- **Fonctions** : une docstring en français pour toute fonction publique
  longue ; hors `v29/`, aucune fonction de plus de 100 lignes. Trois
  exceptions, exprès : la boucle de la règle, la décision du jour et l'achat,
  dont chaque contrôle se lit dans l'ordre.
- **Pannes** : une erreur avalée sans rien dire porte sa raison en
  commentaire ; une source en panne se dit dans le journal.
- **Réglages** : une seule table, `trendguard/reglages.py`, comparée par un
  test au code et à `.env.example` (l'ancien bot garde la sienne, `ENV_DOC`
  dans `v29/constants.py`). « oui », « true », « 0,005 » et « 0.005 » se
  lisent partout pareil (`v29.yes_no`, `v29.read_number`, `v29.read_whole`
  pour un nombre entier). Dans le doute, le choix sûr : une limite d'argent
  illisible empêche le démarrage, un plafond
  des IA illisible vaut 0, un accord illisible n'est pas donné, et le verrou
  de l'argent réel ne s'ouvre qu'avec ses mots d'origine. Un message nomme le
  réglage, jamais sa valeur : ce peut être un secret. Le bot garde dans son
  état ceux qu'il applique (`reglages.applied`, sans aucune clé) : comparés au
  fichier `.env`, ils disent ce qui attend un redémarrage. Hors du bot, la
  liste des cryptos se lit par `reglages.as_applied` : celles qu'il suit
  vraiment, jamais celles d'un fichier pas encore appliqué.
- **Secrets** : jamais écrits dans un journal ni affichés ; saisie masquée
  seulement (`set-keys`, `set-panel-password`, `alerts configurer`,
  `watch set-key`).
- **Argent** : paper par défaut, 1 % de risque par achat, arrêt d'urgence ;
  le mode réel exige une double confirmation.
- **Tests** : chaque changement de comportement vient avec un test ; la suite
  complète et les tests navigateur tournent sur GitHub à chaque envoi.

## Vérifier

```bash
python -m pytest tests -q            # tests Python
python -m ruff check .               # style, imports, erreurs courantes
python -m mypy                       # types
python trendguard_bot.py rapport failles         # failles connues des versions testées
```

Sur un PC qui a le dossier `.venv`, ces quatre commandes se lancent avec son
Python (`.venv\Scripts\python` sous Windows, `.venv/bin/python` ailleurs) : les
tests tournent alors avec les bibliothèques du bot.
