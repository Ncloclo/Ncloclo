# Diagnostics experts de l'intelligence du bot

## Sixième diagnostic (23 décembre 2026) : le code entier

Demande : « analyse profonde, diagnostic, audit, correction, harmonisation,
puis structure de tout le code ». Compte rendu complet, avec les mesures :
[`DIAGNOSTIC_CODE.md`](DIAGNOSTIC_CODE.md), « Suite du 23 décembre 2026 ».

- **Le plus sérieux** : une limite d'argent écrite à la française
  (`TG_MAX_CAPITAL=1 000`, `TG_RISK_PCT=0,005`) était remplacée en silence par
  la valeur par défaut, parfois « tout le compte ». Elle est lue, ou le bot
  refuse de démarrer et nomme le réglage. Le `.env` en service n'était pas
  concerné.
- **États du bot** : une lecture refusée un instant par Windows ne peut plus
  effacer un état (réglages approuvés, registre, bibliothèque). Un choix de
  cryptos illisible n'ouvre plus tous les achats.
- **Contrôles** : ce qui n'a pas pu être vérifié s'affiche « non vérifié », plus
  « conforme ».
- **Structure** : un métier par fichier, aucune fonction de plus de 100 lignes
  hors trois exceptions voulues, chaque module à sa ligne dans
  [`ARCHITECTURE.md`](ARCHITECTURE.md) ; des tests tiennent ces règles.
- **Ce qui ne change pas** : la règle de trading, les réglages de risque, les
  verrous du réel. L'ancien et le nouveau code donnent les mêmes résultats sur
  les mêmes entrées.

## Cinquième diagnostic (22 décembre 2026) : Rachelle, ses agents et les IA

Demande : Rachelle « donne des réponses erronées, bugue et ne communique pas
avec les LLM ». Elle doit consulter en même temps le modèle local, les IA en
ligne, le web et vos fichiers, par des agents qui vérifient, corrigent et
fusionnent ; le bot doit lui transmettre ce qu'il sait, et apprendre. Détail du
fonctionnement : `docs/RACHELLE.md`.

### Ce qui n'allait pas (mesuré)

- **Aucune IA appelée.** Rachelle envoyait tout son contexte, environ 14 000
  jetons ; le modèle local n'en accepte que 4 096 : il était écarté d'office.
  Aucune clé d'IA en ligne n'est saisie. Toutes les réponses étaient donc des
  réponses intégrées.
- **Réponses hors sujet.** Batterie de 40 questions courantes posées au
  panneau en marche : 18 hors sujet. « Bonjour, comment va le bot ? » ne
  recevait que le bonjour ; « Combien de trades ? », l'état général ;
  « Qu'est-ce que le RSI ? », un passage d'un livre de compilation ; « Le bot
  a-t-il des bugs ? », un passage d'un livre de hacking ; « Combien coûte une
  transaction ? », l'état du bot, en 23 s ; « Résume le rapport de cette
  nuit », la prochaine décision.
- **Causes** : des sujets manquants (positions, trades, performance face à
  BTC, cryptos suivies, santé, conversions, capacités, météo…), une crypto
  citée qui l'emportait sur tout autre sujet, des passages de vos documents
  cités sur un seul mot commun.

### Corrigé

- 10 sujets et 19 notions ajoutés. Une crypto citée ne passe plus devant un
  autre sujet nommé (« Pourquoi le bot a vendu ADA ? » : ses trades). Un
  passage de vos documents n'est cité que s'il reprend vraiment la question.
  Les actualités suivent la famille demandée (« actualités crypto »).
- L'orchestre (`panel/orchestre.py`) : réponse immédiate, puis agents en
  parallèle quand la question le mérite. Le modèle local reçoit un dossier à
  sa taille (4 500 caractères, réponse en 600 jetons) ; une IA en ligne
  approuvée, un dossier complet. Puis vérificateur phrase par phrase,
  correcteur, fusion, auditeur. L'itinéraire de chaque agent s'affiche dans
  le chat.
- Le cerveau du bot transmet ses analyses proches de la question (comité,
  veille, régime, sélection, diagnostic, risque…). Une réponse solide sur une
  notion générale entre dans sa bibliothèque.
- Dates : l'analyste écrivait « OR — 2026-12-21 » et l'heure des annonces en
  ISO. Elles suivent maintenant les règles du quatrième diagnostic.

### Mesure après correction

Les 40 mêmes questions, posées au panneau construit avec les vraies données
du bot (agents non lancés) : 40 réponses sur le sujet, environ 1,1 s chacune.
10 auraient été approfondies : notions, cryptos, analyses demandées. L'état
du bot ne l'est que si la question demande une explication ou une analyse,
ou sur le bouton « 🔎 Approfondir ».

### Ce qui ne change pas

- La règle de trading : Rachelle et ses agents informent, ils ne décident
  rien.
- Vos documents et pièces jointes ne vont qu'au modèle local.
- Pas d'auto-modification du code. Que le bot « réorganise sa structure »
  seul reste refusé : une erreur arrêterait le bot, et une règle changée sans
  étude hors échantillon est interdite. Le bot propose dans le Conseiller ;
  vous validez.
- IA en ligne : aucune clé pour l'instant. Pour en ajouter une :
  `python trendguard_bot.py watch set-key claude` (saisie masquée, banc
  d'évaluation lancé tout seul).

## Quatrième diagnostic (21 décembre 2026) : cohérence de l'affichage

Demande : « il y a trop de bugs, rien n'est cohérent ». Relevé page par page
sur le panneau en marche, puis dans le code : chaque fois qu'un même fait était
calculé ou écrit de deux façons, une seule a été gardée.

### Incohérences corrigées

- **Capital** : la courbe reprenait les lignes d'une course précédente (chute
  verticale de 10 000 à 100 USDT). Elle commence au démarrage du bot actuel
  (`BotData.equity`, `started_at`).
- **Moteur de risque** : « risque normal, achats permis » s'affichait en marché
  baissier. Il dit maintenant « rien ne bloque côté risque, mais le marché
  baissier interdit les achats (la règle) » (`moteur_risque.describe`), sur le
  tableau de bord, dans la santé et chez Rachelle.
- **Anticipation** : le message du marché baissier apparaissait deux fois ;
  « 6 places libres » contredisait « 0 / 8 positions ». Elle écrit « budget pour
  6 positions de plus (8 au plus) », et « cassure si > … » quand l'achat serait
  bloqué.
- **Qualité des données** : 50 % en un jour d'un côté, 60 % confirmé par le
  volume de l'autre. Une seule règle désormais (`qualite.EXTREME`,
  `qualite.heavy_volume`) : un vrai mouvement est une information, pas un
  défaut.
- **Nombres** : PEPE s'affichait « 0,00000 », des zéros sortaient en « −0,0 % »
  et des négatifs avec un tiret « - ». Les prix gardent leurs chiffres utiles,
  et le signe « − » n'apparaît que devant un nombre non nul, en Python
  (`texte.fr`, `texte.decimales_prix`) comme dans le panneau (`core.js`). Un
  zéro sans signe garde la largeur de sa colonne (tableaux des études).
- **Prix et quantités** : le journal du bot, le terminal, le comité, la porte du
  réel et l'analyse financière écrivaient les cours en notation `'.6g'` : PEPE,
  l'une des 46 paires du paper, sortait en « 4,6e−06 ». Ils passent tous par
  `texte.prix` et `texte.quantite`, avec environ quatre chiffres significatifs,
  comme `fpx` dans le panneau (« 84 123 », « 2,512 », « 0,000004600 »).
- **Page de rejeu** : elle avait ses propres règles d'écriture (tiret « - »,
  « −0 », année sur deux chiffres). Elle suit maintenant celles du panneau. Le
  résultat annoncé en tête ne correspondait pas à celui de la courbe : il
  partait de la clôture du premier jour, après les frais des premiers achats.
  Les mesures partent désormais du capital de départ, comme la courbe.
- **Dates** : « 2026-12-20 » apparaissait dans une trentaine de textes (alertes,
  garde, évolution, contrôle, analyste, levier, veille, comité). Tous écrivent
  « 20/12/2026 » (`texte.jour`), et l'heure « 20/12/2026 à 00:30 »
  (`texte.jour_heure` : rapport quotidien et son objet, diagnostic expert,
  journal d'audit, mode sûr, registre des expériences, page de rejeu). Le
  panneau écrit l'année en entier (« 20/12/2026 », plus « 20/12/26 »).
- **Fuseaux horaires** : à l'ouest de Greenwich, le panneau écrivait un jour
  de bougie (« 2026-12-21 ») un jour trop tôt, et l'heure du rapport était
  celle de l'appareil sous l'étiquette « UTC ». Un jour seul s'écrit en UTC
  (`fdate`), l'heure du rapport aussi (`rapport.js`, centre de sécurité).
- **Rapport quotidien** : « 31 / 79 » comptait les simples informations comme
  des échecs. Le score est maintenant « contrôles conformes sur contrôles
  vérifiés », partout (`report_render.judged`). Un contrôle montré en direct
  n'est plus contredit par un « corrigé » de la nuit.
- **Cryptos** : le nombre de cryptos était écrit en dur (« 21 »), même quand
  `TG_UNIVERSE` en ajoute ; le nombre réel est affiché. « Achetable » sur chaque
  carte, en marché baissier, devient « Sélectionnée ».
- **Veille** : « Extreme Fear » passe en « peur extrême », et « Avis des IA :
  aucune configurée » en « aucune IA en ligne » (le modèle local a sa ligne). Le
  titre « Climat selon les IA » devient « Climat de l'actualité ». Le calendrier
  affiche « 0,2 % » au lieu de « 0.2% », et « nouvel essai » n'est plus écrit
  deux fois.
- **Sécurité** : l'antivirus affichait « signatures de 65535 jour(s) » ; il
  affiche « âge des signatures inconnu ». La garde écrivait « régime btc » ;
  elle écrit « régime BTC ».
- **Chiffres de backtest** : la note de sélection et l'objectif présenté par
  Rachelle citaient un rendement seul. Ils le comparent à BTC conservé sur la
  même période, « résultats passés, sans garantie ». L'objectif cite le chiffre
  officiel (du 01/01/2023 au 22/11/2026 : +32 % par an, pire baisse −34 % ; BTC
  conservé : +269 % au total, environ +40 % par an, pire baisse −53 %), au lieu
  d'un mélange de deux études.

### Audit du code (22 décembre 2026)

Suite de la même demande. Les pistes relevées dans le code ont été vérifiées
une à une. Chaque défaut confirmé est corrigé, avec son test.

- **Page de rejeu vide** : sans trade perdant (par exemple aucun trade en
  marché baissier), le facteur de profit vaut l'infini. Le bloc de données
  contenait alors « Infinity », qui n'est pas du JSON, et la page affichait
  « Données du rejeu absentes ». Elle écrit maintenant du JSON strict
  (`null`), comme le panneau.
- **Verdict du backtest** : le palier de déploiement et l'acceptation
  cherchaient le mot « VALIDE » dans les 3 000 premiers caractères de
  `docs/VALIDATION.md`. Un verdict « INVALIDE » contient « VALIDE » et aurait
  donc compté comme validé. Seul le verdict du résumé est lu désormais
  (`moteur_backtest.report_accepted`) : « VALIDE » ou « VALIDE AVEC
  RÉSERVES », comme la commande `validation`.
- **Notes des examens** (acceptation, apprentissage, contrôle, cybersécurité,
  déploiement, porte, recherche) : la bande était calculée sur la note non
  arrondie. Une note de 89,97 s'affichait « 90,0/100 » avec la bande « en
  validation », et le contrat refusait ce rapport. La note est arrondie au
  dixième avant d'être classée (`acceptation.grade`).
- **Comité** : quatre agents enregistrés (chercheur, macro, dérivés, flux)
  n'entraient jamais dans l'équipe, alors que `docs/AGENTS.md` en annonce
  quinze. Leurs relevés étaient préparés chaque nuit pour rien. Ils siègent
  maintenant (`comite-1.1.0`), sans voter. Le banc d'essai rend les mêmes
  recommandations, avec le même consensus et le même désaccord (8 scénarios).
- **Dates des rapports générés** : « Mesuré le 2026-10-09 » dans 16 rapports,
  ainsi que les périodes, les dates des données de validation et des commits.
  Les générateurs écrivent « 09/10/2026 » (`texte.jour`). Les rapports déjà
  écrits sont convertis, sans être recalculés : leurs chiffres ne changent pas.
- **Veille** : Rachelle disait que le bot lit les annonces de Binance « chaque
  jour ». Il les lit toutes les heures, et juste avant chaque décision si la
  dernière lecture a plus de 10 minutes.
- **Score de sécurité du panneau** : « x / 15 » comptait les simples
  informations comme des échecs, ce qui avait déjà été corrigé dans le rapport
  quotidien. Le panneau affiche maintenant les contrôles conformes sur les
  contrôles vérifiés. Rachelle dit « x protections au vert sur y vérifiées,
  z pour information ».

### Ce qui ne change pas

Aucune règle de trading ni aucun paramètre gelé : seulement ce qui est affiché,
et le calcul fait pour l'afficher. Chaque correction a son test.

## Troisième diagnostic (21 décembre 2026)

Demande : « analyse expert diagnostique profonde, corrige, applique les
recommandations, harmonise et structure ». Mesuré sur le bot en marche :
`diagnose`, `status`, `atelier progres`, `modeles banc`, journaux du bot et du
noyau de savoir, registre des appels aux modèles (`trendguard_modeles.db`).

### État mesuré

- **Système** : sain. Horloge à 0,4 s de Binance, latence 312 ms, dernier
  cycle il y a une minute, décision du 20/12 prise à l'heure, 130 Go libres.
- **Alimentation** : le PC passe sur batterie presque chaque jour (cinq fois
  du 19 au 21/12) ; le 20/12, le bot a été arrêté 2 h 42 (veille de Windows).
  C'est la première cause d'arrêt du bot.
- **Marché** : BTC sous sa moyenne de 150 jours depuis 39 jours (−34,4 %),
  volatilité au 91ᵉ percentile ; aucun achat permis, 100 % USDT. La règle
  protège le capital.
- **Stratégie** (rejeu 01/01/2019 → 20/12/2026, paramètres gelés) :
  +52,9 %/an, baisse max −31,2 %. **BTC conservé** sur la même période :
  +1 123 % au total (environ +37 %/an), baisse max −76,6 %. Sur 12 mois :
  stratégie +16,8 %, BTC −47,4 %. Ce sont des mesures passées, pas une
  garantie.
- **Espérance des 80 trades des 24 derniers mois** : +0,30 R, intervalle à
  90 % de −0,14 à +0,82 R. L'intervalle contient zéro : l'avantage récent
  n'est pas prouvé. Les paramètres restent gelés ; seule une étude hors
  échantillon pourrait justifier un changement.
- **Modèle local** (`abliterant/qwen3.5-rana`) : banc 88 % (calcul 100 %,
  faits 100 %, finance 50 %, invention 100 %), 3,9 s en médiane. Il comprend
  désormais un document en 3 minutes environ (179 s mesurées), au lieu
  d'échouer à 60 s.
- **Apprentissage** : 74 documents à vous, 21 compris, 61 questions
  d'exercice (95 % de réussite sur 7 jours), un cours du programme étudié.
  Mais **101 des 130 trouvailles du web étaient hors sujet** : les Scythes
  pour « global step text intelligence », un acteur de cinéma pour la
  consigne de TrendGuard, le GIF, les montagnes Rocheuses.
- **Journaux** : la NGX était notée « lecture ratée » jusqu'à trois fois par
  jour, alors qu'elle attendait seulement la clôture de Lagos. Les
  notifications sont écrites au niveau ERROR, mais c'est voulu :
  `report_health` et `expert` les reconnaissent et les écartent des vraies
  erreurs.
- **Documentation** : 54 documents sur 74 manquaient au sommaire
  (`docs/README.md`), et cinq modules manquaient dans `ARCHITECTURE.md`.

### Corrigé le 21 décembre

- **Recherche de l'apprentissage** (`assimilation.py`) : elle part des
  notions comprises par le modèle local, et une trouvaille n'est gardée que si
  elle reprend au moins deux mots du sujet. Les 101 trouvailles hors sujet ont
  été retirées une fois pour toutes, et chaque nouvelle recherche repasse
  l'ancienne au filtre.
- **NGX** (`bourses.py`) : pendant la séance, le bot attend la clôture sans
  noter d'échec et sans lire la page.
- **Sommaire de la documentation** : tous les documents y sont, rangés par
  question. Les étapes du prompt maître ont chacune une ligne (conception et
  état mesuré).
- **Architecture** : `realisme.py`, `derives.py`, `devise.py`,
  `rachelle_en.py` et `panel/__main__.py` sont décrits.
- La veille (20/12) : le modèle local a 5 minutes et doit répondre en JSON ;
  le programme d'études en finance est en place.

### De votre côté

- **Garder le PC branché**, mise en veille sur « Jamais » sur secteur, et
  capot fermé = « Ne rien faire » (Paramètres Windows ▸ Alimentation).
- Une clé d'IA en ligne avec son prix déclaré, pour que l'Atelier interroge
  d'autres IA (1 $ par jour au plus) ; une clé `YOUTUBE_API_KEY`, si vous
  voulez les vidéos.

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
