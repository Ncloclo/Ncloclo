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
| [`EVOLUTION.md`](EVOLUTION.md) | les réglages que le bot peut changer seul, sous épreuves |
| [`RAPPORT.md`](RAPPORT.md) | le rapport quotidien de 00:30 UTC : sécurité, diagnostic, envoi |
| [`BOT_TRADING_4H.md`](BOT_TRADING_4H.md) | l'ancien bot en 4 h (bot-trading), réuni dans TrendGuard : ses résultats, ses leçons, son historique |

## Les preuves : études reproductibles

| Document | Question posée |
| --- | --- |
| [`TRENDGUARD_REPORT.md`](TRENDGUARD_REPORT.md) | la stratégie est-elle rentable hors échantillon ? |
| [`ROBUSTESSE.md`](ROBUSTESSE.md) | les résultats tiennent-ils quand tout se dégrade ? |
| [`EXAMEN.md`](EXAMEN.md) | le bot est-il intelligent et rusé ? |
| [`SELECTION.md`](SELECTION.md) | quelles cryptos trader, et quand vendre ? |
| [`ADAPTATION.md`](ADAPTATION.md) | le bot peut-il « apprendre et s'adapter » ? |
| [`STRATEGIES.md`](STRATEGIES.md) | le bot peut-il « apprendre la meilleure stratégie » ? |
| [`COUTS_REELS.md`](COUTS_REELS.md) | combien coûtent vraiment les ordres au carnet de Binance, et jusqu'à quel capital ? |
| [`PETIT_CAPITAL.md`](PETIT_CAPITAL.md) | le bot fait-il avec 100 USDT ce qu'il fait avec 10 000 ? |
| [`INTELLIGENCE.md`](INTELLIGENCE.md) | diagnostics experts du 24 novembre et du 20 décembre 2026 : intelligence, compétences, autonomie, performances |
| [`COMBINAISONS.md`](COMBINAISONS.md) | combiner TrendGuard avec les Tortues ou la cassure de Bollinger fait-il mieux ? |
| [`MULTI_ACTIFS.md`](MULTI_ACTIFS.md) | la règle du bot sur l'or, le pétrole, les devises, les indices, les obligations et les actions |
| [`BINANCE_HORS_CRYPTOS.md`](BINANCE_HORS_CRYPTOS.md) | l'or tokenisé, l'euro et les actions tokenisées de Binance, avec les frais du bot |
| [`UNIVERS_CRYPTO.md`](UNIVERS_CRYPTO.md) | plus de cryptos que les 21 du bot (Solana, NEAR, Sui, Avalanche…) ? |
| [`LEVIER.md`](LEVIER.md) | le bot gagnerait-il à utiliser un levier (fixe ou adaptatif, emprunt compté) ? |
| [`MARCHES_AJOUTES.md`](MARCHES_AJOUTES.md) | les marchés de la synthèse TradingView enrichissent-ils le portefeuille fictif ? Cours du bot vérifiés contre TradingView |
| [`MACRO.md`](MACRO.md) | le VIX, le dollar ou les taux américains auraient-ils aidé TrendGuard ? |
| [`PAYS.md`](PAYS.md) | les 87 pays classés par MSCI, et la règle du bot par groupe (développés, émergents, frontières, autonomes) |
| [`SENTIMENT.md`](SENTIMENT.md) | le financement des contrats à terme ou la peur et l'avidité auraient-ils aidé ? |
| [`PROFIL_PRUDENT.md`](PROFIL_PRUDENT.md) | réduire les mises dans une baisse du capital rendrait-il le bot meilleur ? |

Les dix-huit dernières indiquent en tête la commande qui les régénère ; le
rapport de recherche se régénère avec `python trendguard_bot.py strategy
research --data data`. Ce sont des diagnostics : une règle du bot ne change
qu'après l'une d'elles (dernière en date : `PETIT_CAPITAL.md`, minimum d'achat,
24/11/2026).

## Contrôles et suivi

| Document | Ce qu'on y trouve |
| --- | --- |
| [`AUDIT.md`](AUDIT.md) | audit et diagnostic expert du 28 au 30 septembre 2026 : état, constats, plan d'action |
| [`DIAGNOSTIC_CODE.md`](DIAGNOSTIC_CODE.md) | analyse du code du 30 septembre 2026 : mesures, harmonisation, structure |
| [`revues/`](revues/) | revues hebdomadaires écrites par la routine du lundi |
| [`BRVM.md`](BRVM.md) | la BRVM (Abidjan) : ce que le bot lit, garde et en fait |
| [`PROFIL.md`](PROFIL.md) | votre profil : pays, fuseau horaire et monnaie ; un bot universel |
| [`PAIEMENTS.md`](PAIEMENTS.md) | la page Paiement : moyens de payer du pays de l'appareil, position et vie privée |
| [`LANGUES.md`](LANGUES.md) | la langue officielle du pays de l'appareil, pour le panneau et Rachelle |
| [`ATELIER.md`](ATELIER.md) | Atelier : charger fichiers, vidéos, images et textes, apprendre des leçons à Rachelle, modifier le code (protégé) ; ce qui change et ce qui ne change pas |
| [`CONSEILLER.md`](CONSEILLER.md) | Conseiller : réponses approfondies (mémoire, web, autres IA, harmonisation), questions du bot, auto-diagnostic et propositions validées par vous |
| [`FORMATEUR_SECURITE.md`](FORMATEUR_SECURITE.md) | cours de sécurité défensif (éducatif) : comprendre une attaque pour s'en défendre, relié aux protections du bot |
| [`ANALYSTE.md`](ANALYSTE.md) | l'analyste des matières premières : le prompt système v1.2, sans IA puis avec une IA |
| [`BOURSES.md`](BOURSES.md) | bourses du monde : séances, indices, régulateurs, pages officielles lues, règle mesurée sur chaque place |
| [`COURTIERS.md`](COURTIERS.md) | courtiers et plateformes : annuaire, cours comparés, comptes de démonstration, plan miroir à blanc |
