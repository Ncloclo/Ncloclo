# Diagnostics experts de l'intelligence du bot

## Deuxième diagnostic (20 décembre 2026)

Même demande, plus le prompt système v1.2 du Formateur (« améliore avec ce
fichier »). Mesuré sur le bot en marche : `diagnose`, `evolution`, `health`,
`savoir`, `modeles`, `expert --rapide`, `bibliotheque`.

### État mesuré

- **Marché** : BTC sous sa moyenne de 150 jours depuis 38 jours (−33,6 %) ;
  aucun achat permis, 0 position (paper, 100 USDT, 46 paires). C'est la règle
  qui protège le capital.
- **Performance** : espérance des 24 derniers mois +0,49 R (intervalle à 90 %
  de −0,00 à +1,05 R), contre +1,29 R au 24/11 ; rejeu depuis 2019 +52,9 %/an,
  baisse max −31,2 % ; 5ᵉ sur 12 au tournoi sur 2 ans. Rien qui justifie de
  toucher aux paramètres gelés.
- **Évolution encadrée** : niveau Apprenti ; 10 réglages essayés chaque jour,
  aucun ne passe toutes les épreuves (le plus proche : stop initial 3 → 2,5).
- **Noyau de savoir** : 8 sources, aucune encore prouvée. Reddit refusé sans
  compte. « Presse spécialisée » tombait entière quand CoinDesk répondait 429.
- **IA** : aucune configurée. **Bibliothèque** : versions v1 et v2 d'un même
  travail comptées deux fois.

### Corrigé le 20 décembre

- **Rapport COT de la CFTC** (`cot.py`, prompt §5 et §18.5) : l'expert
  positionnement de l'analyste, jusque-là muet, lit chaque jour l'API publique
  de la CFTC (15 matières premières ; Brent et aluminium hors CFTC, dits tels
  quels). Il ne vote qu'aux extrêmes de l'indice COT, faiblement (±0,3), et son
  poids suit ses résultats notés. Information seulement.
- **Climat : ENSO** (`enso.py`, prompt §5, §8 et annexe F) : El Niño ou La
  Niña, lus chaque semaine dans l'indice ONI de la NOAA. L'expert climat de
  l'analyste rappelle la phase et son effet habituel (blé, maïs, soja, sucre,
  café, coton, gaz en hiver) sans voter : poids nul tant qu'une étude n'a pas
  mesuré cet effet sur les cours.
- **Presse** : un flux en panne n'éteint plus les autres (comme Investing.com) ;
  les messages d'erreur compressés (gzip) sont rendus lisibles.
- **Bibliothèque** : une nouvelle version d'un travail remplace l'ancienne, les
  doublons déjà gardés sont fondus.
- **Profil prudent** (`docs/PROFIL_PRUDENT.md`), marqué « à étudier » par les
  pistes du 15/12 : étude au protocole fixé d'avance. Il réduit la pire baisse
  (vers −21 %) mais coûte 9 à 11 points de rendement par an, fait moins bien
  sur 2018-2022 avec les 21 paires, sans plateau avec 46. **Pas de
  proposition** ; l'option reste désactivée.

### Sécurité : apprendre pour se défendre et enseigner (demande du 20/12)

L'utilisateur a fourni des ouvrages de sécurité (Erickson « The Art of
Exploitation », guide Metasploit, « Les bases du hacking », « Sécurité
informatique ») et demandé que le bot « apprenne ces méthodes, s'exerce pour
mieux se défendre et être un professeur », « à titre éducatif ».

Fait : un **Formateur sécurité** (`trendguard/formateur_securite.py`,
`docs/FORMATEUR_SECURITE.md`, commande `formateur`). Douze leçons défensives —
concept, mécanisme de l'attaque, défense, et ce que ça change pour le bot,
chacune reliée à une protection déjà mesurée par `cyber.py`. Le module n'est
que du texte : aucune bibliothèque réseau, aucun exploit, rien qui s'exécute.

Non fait, et pourquoi : brancher un outil d'attaque ou un « exercice »
d'exploitation. Un cours sur une attaque rend plus fort ; un outil d'attaque
autonome sur un bot qui tient les clés Binance et lit Internet seul est un
danger pour le propriétaire (et un délit s'il vise autrui, quel que soit le
responsable déclaré). On ne s'exerce que dans un labo à soi (machines
virtuelles isolées), jamais depuis le bot.

### Toujours refusé, et pourquoi

- **Dark web** : contenus illégaux ou volés, sources invérifiables, risque de
  piégeage ; rien qu'un bot de trading puisse utiliser honnêtement.
- **Réécrire seul son code ou ses règles** : un bot qui modifie ce qui le
  contrôle peut aussi défaire ses verrous. Il propose, une étude hors
  échantillon tranche, vous décidez (`docs/EVOLUTION.md`).
- **Décider seul en argent réel** : le bot est autonome en paper ; le réel
  reste derrière ses verrous et votre accord exprès.

### De votre côté

- Une clé d'IA, ou un modèle local gratuit (`TG_LLM_LOCAL_URL`), pour
  l'analyste avec IA.
- Une application Reddit en lecture seule, avec vos propres clés, pour
  rouvrir Reddit.
- Brancher le chargeur du PC : sur batterie, Windows peut suspendre le bot.

## Premier diagnostic (24 novembre 2026)

Votre demande : vérifier l'intelligence du bot, ses compétences, ses
capacités, son autonomie et ses performances, corriger les manques, et le doter
d'un cerveau d'expert qui apprend seul. Mesuré sur le bot en marche (paper,
21 paires), avec `python trendguard_bot.py diagnose` et l'état du bot.

## Verdict

- **Le cerveau existe et il est bien conçu.** Il comprend une stratégie
  validée hors échantillon, quinze agents, un noyau de savoir qui lit Internet,
  une évolution encadrée, un bot libre et un modèle du monde.
- **Ses vrais manques étaient ailleurs.** Ils tenaient à des sources (aucune
  IA configurée, Reddit refusé, aucune recherche lue) et à l'autonomie (aucun
  redémarrage avec Windows).
- **Le marché baissier explique l'inactivité actuelle.** Aucun achat n'est
  permis tant que BTC reste sous sa moyenne de 150 jours (−16 % le 23/11,
  depuis 12 jours). C'est la règle qui protège le capital, pas une panne.

## Intelligence : la décision

| Mesure (prix Binance, frais et glissement compris) | Résultat |
| --- | --- |
| Backtest 2019 → 23/11/2026 | +42,6 %/an, baisse max −33,6 %, Sharpe 1,24, 318 trades |
| 12 derniers mois glissants | +13,6 % (médiane historique +30,4 %) |
| Fenêtres de 12 / 24 / 36 mois finies en gain | 80 % / 92 % / 100 % |
| 79 trades des 24 derniers mois | espérance +1,29 R (intervalle 90 % : +0,47 à +2,20 R) |
| Tournoi de 12 stratégies (`docs/STRATEGIES.md`) | aucune ne bat TrendGuard sur 2018-2022 puis depuis 2023 |
| Suivre la meilleure stratégie du moment | pas mieux que de s'en tenir à TrendGuard |

- Sur les 24 derniers mois seuls, TrendGuard n'est que 7e sur 12, derrière la
  cassure de Bollinger et les Tortues. Une fenêtre courte ne suffit pas pour
  conclure, et le bot a raison de ne pas en changer seul.
- Chaque règle compte (`docs/EXAMEN.md`). Le petit capital est réglé depuis
  le 24/11 (`docs/PETIT_CAPITAL.md`).
- Aucun résultat passé n'est une garantie : le bot traverse des baisses de
  25 à 35 % et des séries de 8 à 13 pertes.

## Compétences et capacités : état réel

| Module | État le 24/11/2026 |
| --- | --- |
| Comité de 15 agents | prêt ; n'a pas siégé (aucun candidat à l'achat en marché baissier) |
| Noyau de savoir | environ 590 textes par jour ; 7 sources sur 8 lues |
| Sources prouvées | aucune pour l'instant : il faut 20 semaines vérifiées par source |
| Conseil des IA | **inactif : aucune clé d'IA enregistrée** |
| Reddit | **refuse les lectures sans compte** (404, 429) |
| Recherche scientifique | **absente** jusqu'au 24/11 |
| Évolution encadrée | niveau Apprenti ; 10 réglages essayés, aucun n'a réussi toutes les épreuves |
| Bot libre (argent fictif) | 9 980 USDT sur 10 000 ; repart avec 100 USDT à la prochaine décision |

Le noyau de savoir ne laisse aucune source non prouvée influencer le bot.
C'est la prudence d'un expert : la plupart des avis lus sur Internet ne
prédisent pas mieux que le hasard.

## Autonomie

- Le superviseur relance le bot après un plantage, et l'anti-veille garde le
  PC éveillé pendant que le bot tourne.
- **Manque** : le démarrage avec Windows n'est pas activé. Le redémarrage du
  PC du 24/11 à 14:01 a laissé le bot arrêté jusqu'à une relance à la main.
- **Manque** : le service d'heure de Windows est arrêté. Le PC retarde de
  8 secondes ; le bot se règle sur l'heure de Binance.

## Corrigé le 24 novembre

- **Bibliothèque de recherche** (`docs/BIBLIOTHEQUE.md`) : chaque jour, les
  travaux de finance quantitative d'arXiv qui touchent aux règles du bot,
  chacun relié à la règle concernée et à la question à vérifier.
- **Agent « chercheur »** (douzième agent du comité) : il cite ces travaux à
  chaque achat étudié, sans voter.
- **Agents macro, dérivés et flux** : annonces économiques, levier des
  contrats à terme, argent qui entre ou sort par les stablecoins. Ils
  informent le comité ; ils ne gagneront un poids de vote qu'après une étude
  qui prouve leur utilité.
- **Pistes testées par le bot** : chaque semaine, la question de chaque thème
  est posée à ses données (`docs/BIBLIOTHEQUE.md`). Premier verdict : la règle
  actuelle tient partout.
- **Étude des combinaisons** (`docs/COMBINAISONS.md`) : TrendGuard avec les
  Tortues ou la cassure de Bollinger fait mieux depuis 2023, moins bien sur
  2018-2022 ; la règle fixée d'avance n'en retient aucune.
- **Levier étudié par le bot** (`docs/LEVIER.md`) : chaque semaine, il rejoue
  sa stratégie avec un levier fixe ou adaptatif, emprunt compté. Sa règle n'en
  permet aucun : sans levier, la baisse depuis 2023 atteint déjà −34 % ; à
  1,25×, l'arrêt d'urgence (−40 %) aurait été touché. Jamais appliqué : le bot
  trade au comptant.
- **Erreurs des sources** : Reddit n'est plus présenté comme une erreur de
  modèle d'IA ; le refus des lectures sans compte est dit tel quel.
- **Environnement** : aucune fenêtre de console vide, journal en direct,
  Python 3.12 indépendant de tout autre logiciel.

## À faire de votre côté

- **Démarrage avec Windows** : `python trendguard_bot.py autostart on`.
- **Heure de Windows**, dans un PowerShell administrateur : `Set-Service
  W32Time -StartupType Automatic; Start-Service W32Time; w32tm /resync`.
- **Conseil des IA** : enregistrer au moins une clé d'IA (tâche VS Code «
  Veille IA — enregistrer une clé d'IA »). Plusieurs IA proposent un accès
  gratuit limité.

## Ce que le bot ne fera pas, et pourquoi

- **Lire le dark web.** On y trouve des marchés illégaux, des arnaques de type
  « pump and dump » et des logiciels malveillants, pas de savoir financier
  fiable. Y connecter le bot exposerait le PC et les clés Binance. Le « web
  profond » utile est légal : bases de recherche (arXiv), données publiques
  des marchés et des banques centrales.
- **Réécrire seul son code ou ses règles.** Un bot qui modifie son propre code
  pourrait retirer ses stops ou ses verrous du réel. Il propose et éprouve :
  l'évolution encadrée règle certains paramètres sous épreuves
  (`docs/EVOLUTION.md`), le bot libre essaie tout en argent fictif, et toute règle
  nouvelle passe par une étude reproductible jugée hors échantillon.
- **Agir sur une information non prouvée.** Un texte lu, même d'une IA, est
  une donnée, jamais un ordre.
