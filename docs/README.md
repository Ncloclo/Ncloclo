# Documentation TrendGuard — sommaire

Tous les documents du dossier `docs/`, rangés par question. Le mode d'emploi
du bot (installation, commandes, panneau) est dans le
[`README.md`](../README.md) à la racine.

## Comprendre le bot

| Document | Ce qu'on y trouve |
| --- | --- |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | comment le code est rangé, qui dépend de qui, règles communes |
| [`APPRENTISSAGE.md`](APPRENTISSAGE.md) | ce que le bot apprend librement (carnets, ruse, prévisions) |
| [`BIBLIOTHEQUE.md`](BIBLIOTHEQUE.md) | la recherche en finance (arXiv) que le bot lit chaque jour, et ce qu'il en fait |
| [`COMPTES.md`](COMPTES.md) | vos comptes : Démo (argent fictif), Live (votre compte Binance), capital du bot ; les cinq étapes avant l'argent réel |
| [`SERVEUR.md`](SERVEUR.md) | le bot sur un serveur distant : le louer, l'installer, ouvrir son panneau depuis votre PC ou votre téléphone, y envoyer votre essai, mises à jour et copies |
| [`TRADING_MANUEL.md`](TRADING_MANUEL.md) | vos propres ordres, en argent fictif, sur toutes les valeurs des six sections : ordres, graphiques, alertes, filtre des marchés, bilan, exercice sur le passé ; ce que la page ne fait pas, et ce que demandera l'argent réel |
| [`TRADING_AUTO.md`](TRADING_AUTO.md) | l'équipe d'agents qui fait vivre seule une bourse fictive sur les six sections : qui fait quoi, ses règles de risque, comment elle s'améliore |
| [`EVOLUTION.md`](EVOLUTION.md) | les réglages que le bot peut changer seul, sous épreuves |
| [`RAPPORT.md`](RAPPORT.md) | le rapport quotidien de 00:30 UTC : sécurité, diagnostic, envoi |
| [`BOT_TRADING_4H.md`](BOT_TRADING_4H.md) | l'ancien bot en 4 h (bot-trading), réuni dans TrendGuard : ses résultats, ses leçons, son historique |

## Les preuves : études reproductibles

| Document | Question posée |
| --- | --- |
| [`TRENDGUARD_REPORT.md`](TRENDGUARD_REPORT.md) | la stratégie est-elle rentable hors échantillon ? |
| [`TECHNIQUES.md`](TECHNIQUES.md) | quelles techniques d'achat et de vente gagnent, section par section ? (son [protocole](TECHNIQUES_PROTOCOLE.md), écrit avant la mesure) |
| [`ROBUSTESSE.md`](ROBUSTESSE.md) | les résultats tiennent-ils quand tout se dégrade ? |
| [`EXAMEN.md`](EXAMEN.md) | le bot est-il intelligent et rusé ? |
| [`SELECTION.md`](SELECTION.md) | quelles cryptos trader, et quand vendre ? |
| [`ADAPTATION.md`](ADAPTATION.md) | le bot peut-il « apprendre et s'adapter » ? |
| [`STRATEGIES.md`](STRATEGIES.md) | le bot peut-il « apprendre la meilleure stratégie » ? |
| [`COUTS_REELS.md`](COUTS_REELS.md) | combien coûtent vraiment les ordres au carnet de Binance, et jusqu'à quel capital ? |
| [`PETIT_CAPITAL.md`](PETIT_CAPITAL.md) | le bot fait-il avec 100 USDT ce qu'il fait avec 10 000 ? |
| [`INTELLIGENCE.md`](INTELLIGENCE.md) | diagnostics experts du 24 novembre au 23 décembre 2026 : intelligence, compétences, autonomie, performances, affichage, Rachelle, code |
| [`COMBINAISONS.md`](COMBINAISONS.md) | combiner TrendGuard avec les Tortues ou la cassure de Bollinger fait-il mieux ? |
| [`MEILLEURS.md`](MEILLEURS.md) | les idées des meilleurs suiveurs de tendance (cible de volatilité, ensemble de vitesses, renforts…) améliorent-elles la règle ? Et faire rapporter le cash inemployé ? |
| [`GREFFES.md`](GREFFES.md) | les 28 idées classiques des vidéos et des livres (moyennes, RSI, MACD, Bollinger, volume, objectifs…), greffées une à une sur la règle : laquelle l'améliore ? |
| [`MULTI_ACTIFS.md`](MULTI_ACTIFS.md) | la règle du bot sur l'or, le pétrole, les devises, les indices, les obligations et les actions |
| [`SECTIONS_ETUDE.md`](SECTIONS_ETUDE.md) | cryptos, devises, matières premières, indices, actions et obligations au même titre : quel partage du capital, avec quelle somme ? |
| [`TOUTES_LES_VALEURS.md`](TOUTES_LES_VALEURS.md) | la règle gagne-t-elle à acheter beaucoup plus de cryptos, de devises, d'actions… ? |
| [`BINANCE_HORS_CRYPTOS.md`](BINANCE_HORS_CRYPTOS.md) | l'or tokenisé, l'euro et les actions tokenisées de Binance, avec les frais du bot |
| [`UNIVERS_CRYPTO.md`](UNIVERS_CRYPTO.md) | plus de cryptos que les 21 du bot (Solana, NEAR, Sui, Avalanche…) ? |
| [`LEVIER.md`](LEVIER.md) | le bot gagnerait-il à utiliser un levier (fixe ou adaptatif, emprunt compté) ? |
| [`MARCHES_AJOUTES.md`](MARCHES_AJOUTES.md) | les marchés de la synthèse TradingView enrichissent-ils le portefeuille fictif ? Cours du bot vérifiés contre TradingView |
| [`MACRO.md`](MACRO.md) | le VIX, le dollar ou les taux américains auraient-ils aidé TrendGuard ? |
| [`PAYS.md`](PAYS.md) | les 87 pays classés par MSCI, et la règle du bot par groupe (développés, émergents, frontières, autonomes) |
| [`SENTIMENT.md`](SENTIMENT.md) | le financement des contrats à terme ou la peur et l'avidité auraient-ils aidé ? |
| [`PROFIL_PRUDENT.md`](PROFIL_PRUDENT.md) | réduire les mises dans une baisse du capital rendrait-il le bot meilleur ? |
| [`REGIMES.md`](REGIMES.md) | dans quels régimes de marché la stratégie gagne-t-elle, et où échoue-t-elle ? |
| [`COMITE_ETUDE.md`](COMITE_ETUDE.md) | le comité d'agents aurait-il aidé la règle ? |

Presque toutes indiquent en tête la commande qui les régénère ; le rapport de
recherche se régénère avec `python trendguard_bot.py strategy research --data
data`. Ce sont des diagnostics : une règle du bot ne change qu'après l'une
d'elles (dernière en date : `PETIT_CAPITAL.md`, minimum d'achat, 24/11/2026).

## Contrôles et suivi

| Document | Ce qu'on y trouve |
| --- | --- |
| [`AUDIT.md`](AUDIT.md) | audit et diagnostic expert du 28 au 30 septembre 2026 : état, constats, plan d'action |
| [`DIAGNOSTIC_CODE.md`](DIAGNOSTIC_CODE.md) | analyses du code du 30 septembre au 23 décembre 2026 : défauts corrigés, mesures, harmonisation, structure |
| [`revues/`](revues/) | revues hebdomadaires écrites par la routine du lundi |

## Apprendre avec le bot

| Document | Ce qu'on y trouve |
| --- | --- |
| [`ECOLE.md`](ECOLE.md) | l'École du bot : huit matières au même titre, cours, examens et corrections, cadence, le parcours de chacun de vos contenus, ce qui attend votre accord |
| [`ENTRAINEMENT.md`](ENTRAINEMENT.md) | l'entraînement du bot sur ce PC : le réseau de Google DeepMind, la couche de neurones qui apprend des cours, ce qu'elle a le droit d'apprendre, ses notes, ce qu'un PC sans carte graphique ne permet pas |
| [`RECHERCHE_APPROFONDIE.md`](RECHERCHE_APPROFONDIE.md) | l'enquête : les questions du bot, ses sept agents (encyclopédies, articles, forums, réseaux, web, Google, YouTube), le tri, les sources qu'il ne lit pas et pourquoi |
| [`ATELIER.md`](ATELIER.md) | Atelier : charger fichiers, vidéos, images et textes, apprentissage continu, modifier le code (protégé) ; ce qui change et ce qui ne change pas |
| [`ETUDE.md`](ETUDE.md) | études : treize agents lisent vos vidéos, audios, images et documents de trading, vérifient chaque règle, rejouent la stratégie et greffent chaque idée sur la règle du bot ; ce que le bot en apprend, ce qu'il n'en fait jamais seul |
| [`RACHELLE.md`](RACHELLE.md) | Rachelle : elle ne parle qu'au bot. Réponse immédiate, puis les agents du bot (ce qu'il sait déjà, sept familles de sources, pièces jointes, IA locale et en ligne) réunissent, vérifient, harmonisent et notent une réponse détaillée ; ce que le bot en apprend, ce qu'elle ne fait pas |
| [`MECANISMES.md`](MECANISMES.md) | pourquoi un marché bouge : les 78 raisons que le bot connaît, ce que les cours en montrent, la source de chacune |
| [`TRADINGVIEW.md`](TRADINGVIEW.md) | TradingView : ce que ses conditions permettent, les 58 sujets que sa liste d'outils a ajoutés à l'École, le modèle de la plateforme |
| [`CONSEILLER.md`](CONSEILLER.md) | Conseiller : réponses approfondies (mémoire, web, autres IA, harmonisation), questions du bot, auto-diagnostic et propositions validées par vous |
| [`FORMATEUR_SECURITE.md`](FORMATEUR_SECURITE.md) | cours de sécurité défensif (éducatif) : comprendre une attaque pour s'en défendre, relié aux protections du bot |
| [`SAVOIR.md`](SAVOIR.md) | noyau de savoir : ce que le bot lit sur Internet, demande aux IA, et ce qu'il en fait (ou pas) |
| [`TRADING.md`](TRADING.md) | ce que le bot sait du trading : grands traders, stratégies publiées (testées dans son tournoi), plateformes |
| [`LIBRE.md`](LIBRE.md) | bot libre : un second portefeuille fictif qui applique seul ce qu'il apprend, à côté du bot principal |

## Marchés, bourses et courtiers

| Document | Ce qu'on y trouve |
| --- | --- |
| [`VALEURS.md`](VALEURS.md) | toutes les valeurs au même titre : 914 cryptos, devises, matières premières, indices, actions et obligations ; ce que chacune dit, où les voir, faut-il tout acheter |
| [`SECTIONS.md`](SECTIONS.md) | vos sections : votre choix, la somme minimale selon le nombre de valeurs, où acheter chacune, leur portefeuille fictif |
| [`VIDEOS.md`](VIDEOS.md) | vidéos YouTube dans le panneau : votre clé, chercher, lire au bon moment, vos moments clés, les limites de YouTube |
| [`ANALYSTE.md`](ANALYSTE.md) | l'analyste des matières premières : le prompt système v1.2, sans IA puis avec une IA |
| [`BOURSES.md`](BOURSES.md) | bourses du monde : séances, indices, régulateurs, pages officielles lues, règle mesurée sur chaque place |
| [`BRVM.md`](BRVM.md) | la BRVM (Abidjan) : ce que le bot lit, garde et en fait |
| [`COURTIERS.md`](COURTIERS.md) | courtiers et plateformes : annuaire, cours comparés, comptes de démonstration, plan miroir à blanc |

## Votre profil

| Document | Ce qu'on y trouve |
| --- | --- |
| [`PROFIL.md`](PROFIL.md) | votre profil : pays, fuseau horaire et monnaie ; un bot universel |
| [`PAIEMENTS.md`](PAIEMENTS.md) | la page Paiement : moyens de payer du pays de l'appareil, position et vie privée |
| [`LANGUES.md`](LANGUES.md) | la langue officielle du pays de l'appareil, pour le panneau et Rachelle |

## La plateforme, étape par étape (prompt maître)

Chaque étape a son document de conception ; la plupart ont aussi un état
mesuré, réécrit par la commande indiquée en tête.

| Étape | Conception | État mesuré | Sujet |
| --- | --- | --- | --- |
| — | [`PLATEFORME.md`](PLATEFORME.md) | – | le prompt maître appliqué à TrendGuard : vue d'ensemble des étapes |
| 4 | [`COGNITIF.md`](COGNITIF.md) | – | noyau cognitif : d'une demande à un résultat vérifié |
| 5 | [`AGENTS.md`](AGENTS.md) | – | comité d'agents financiers : analyses croisées, critique, vote |
| 6 | [`MODELES.md`](MODELES.md) | – | socle multi-modèles d'IA : registre, routage, banc d'essai, modèle local |
| 7 | [`FINANCE.md`](FINANCE.md) | – | cœur d'intelligence financière : l'analyse de chaque nuit |
| 8 | [`MOTEUR_QUANT.md`](MOTEUR_QUANT.md) | [`QUANT.md`](QUANT.md) | moteur quantitatif et son laboratoire sur les cours de Binance |
| 9 | [`MOTEUR_STRATEGIE.md`](MOTEUR_STRATEGIE.md) | – | la règle écrite comme une fiche versionnée |
| 10 | [`MOTEUR_BACKTEST.md`](MOTEUR_BACKTEST.md) | [`VALIDATION.md`](VALIDATION.md) | moteur de backtest et validation de la règle |
| 11 | [`MOTEUR_RISQUE.md`](MOTEUR_RISQUE.md) | – | risque évalué avant et après les achats |
| 12 | [`MOTEUR_PORTEFEUILLE.md`](MOTEUR_PORTEFEUILLE.md) | [`PORTEFEUILLE.md`](PORTEFEUILLE.md) | portefeuille : taille des achats éprouvée |
| 13 | [`ACCEPTATION_PAPER.md`](ACCEPTATION_PAPER.md) | [`ACCEPTATION.md`](ACCEPTATION.md) | critères d'acceptation du paper |
| 14 | [`MOTEUR_POLITIQUE.md`](MOTEUR_POLITIQUE.md) | – | quand un achat est permis, limité ou soumis à votre accord |
| 15 | [`MOTEUR_AUTORISATION.md`](MOTEUR_AUTORISATION.md) | – | qui peut faire quoi, sur quelle ressource |
| 16 | [`PORTE_EXECUTION.md`](PORTE_EXECUTION.md) | [`PORTE_EXAMEN.md`](PORTE_EXAMEN.md) | dernière barrière avant un ordre |
| 17 | [`DEPLOIEMENT_REEL.md`](DEPLOIEMENT_REEL.md) | [`DEPLOIEMENT.md`](DEPLOIEMENT.md) | exécution réelle par paliers (verrous du réel) |
| 18 | [`PLAN_DE_CONTROLE.md`](PLAN_DE_CONTROLE.md) | [`CONTROLE.md`](CONTROLE.md) | plan de contrôle de la production |
| 19 | [`APPRENTISSAGE_CONTINU.md`](APPRENTISSAGE_CONTINU.md) | – | apprentissage continu et gouvernance des modèles |
| 20 | [`CYBERSECURITE.md`](CYBERSECURITE.md) | [`CYBER.md`](CYBER.md) | cybersécurité et autodéfense (jamais offensive) |
| 21 | [`INTERFACE.md`](INTERFACE.md) | – | interface humain-IA du panneau |
| 22 | [`RECHERCHE.md`](RECHERCHE.md) | [`CONNAISSANCES.md`](CONNAISSANCES.md) | recherche et connaissances : ce que le bot lit et croit |
| 24 | [`MEMOIRE.md`](MEMOIRE.md) | – | mémoire et graphe de connaissances |
| 25 | [`MONDE.md`](MONDE.md) | [`MONDE_ETAT.md`](MONDE_ETAT.md) | raisonnement et modèle du monde |
| 26 | [`CAUSAL.md`](CAUSAL.md) | [`CAUSES.md`](CAUSES.md) | intelligence causale : ce qui est prouvé |
| 27 | [`OBJECTIFS.md`](OBJECTIFS.md) | [`PLAN.md`](PLAN.md) | mission, objectifs et plan |
| 28 | [`JUMEAU.md`](JUMEAU.md) | [`JUMEAU_ETAT.md`](JUMEAU_ETAT.md) | jumeau numérique et simulation |
| 29 | [`PERCEPTION.md`](PERCEPTION.md) | [`PERCEPTION_ETAT.md`](PERCEPTION_ETAT.md) | perception et observations multi-sources |
| 30-31 | [`INGENIERIE.md`](INGENIERIE.md) | [`INGENIERIE_ETAT.md`](INGENIERIE_ETAT.md) | ingénierie et exploitation |
| 32 | [`SRE.md`](SRE.md) | [`SRE_ETAT.md`](SRE_ETAT.md) | fiabilité et autoréparation encadrée |
| transverse | [`GOUVERNANCE.md`](GOUVERNANCE.md) | [`GOUVERNANCE_ETAT.md`](GOUVERNANCE_ETAT.md) | gouvernance de l'architecture (RACI, décisions) |

## Registres tirés du code

Réécrits par leur module ; un test vérifie qu'ils sont à jour.

| Document | Ce qu'on y trouve |
| --- | --- |
| [`CONTRATS.md`](CONTRATS.md) | contrats entre les modules (`python -m trendguard.contrats`) |
| [`DONNEES.md`](DONNEES.md) | socle de données, journal financier (`python -m trendguard.donnees catalogue`) |
| [`FEUILLE_DE_ROUTE.md`](FEUILLE_DE_ROUTE.md) | feuille de route : priorités, dépendances et portes (`python -m trendguard.chantiers`) |
