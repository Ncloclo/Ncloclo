# TrendGuard (Ncloclo)

Bot de trading Binance Spot en Python. Le bot recommandé est **TrendGuard** :
suivi de tendance sur un portefeuille de 21 crypto-actifs, une décision par
jour, en mode paper par défaut. Mode d'emploi complet dans `README.md`, sommaire
des documents dans `docs/README.md`, organisation du code dans
`docs/ARCHITECTURE.md`.

## Règles de sécurité (prioritaires)

- **Argent réel** :
  - le mode réel reste derrière ses verrous (`ENABLE_LIVE_TRADING=true` +
    `LIVE_TRADING_CONFIRMATION=I_UNDERSTAND_RISK`, puis la porte du réel) ;
  - ne jamais affaiblir ces verrous ni passer en réel sans demande explicite de
    l'utilisateur ;
  - toujours valider en paper, puis sur le testnet (`BINANCE_TESTNET=true`).
- **Clés** :
  - ne jamais écrire une clé d'API, un secret ou un mot de passe dans le code,
    les tests, la documentation ou un commit ;
  - les clés vivent dans `.env` (ignoré par git), avec une clé Binance **sans
    droit de retrait**.
- **Backtests** : ne jamais présenter un résultat comme une garantie de gain.
  Toujours le comparer à BTC conservé sans rien faire, sur la même période.
- **Paramètres gelés** : ceux de TrendGuard ont été choisis sur 2018-2022 et
  gelés le 23/05/2026. Ne pas les régler jusqu'à obtenir un meilleur chiffre sur
  une période. Toute idée nouvelle passe par une étude reproductible
  (`research/`), jugée hors échantillon, avant d'être proposée.
- **Panneau** : il écoute sur `127.0.0.1`. Ne l'ouvrir au réseau (`--host
  0.0.0.0`) qu'avec son mot de passe (`set-panel-password`).

## État des connaissances

### Le poids des frais dépend de la distance du stop

Poids des frais dans le risque d'un trade = frais aller-retour / distance du
stop.

- **Bot-trading (BTC/USDT, intraday, novembre 2026)** : stops serrés à 0,4 %,
  donc les frais (0,2 % aller-retour) mangeaient la moitié du risque, et toutes
  les stratégies perdaient environ 10 % à toutes les cadences.
- **TrendGuard (mesuré le 23/11/2026 sur 3 270 entrées Binance depuis 2018)** :
  - stop initial (3 × volatilité) : en médiane à 8,7 % du prix ; P10 4,7 % ; P90
    14,1 % ;
  - frais + glissement aller-retour (0,4 %) : environ 4,6 % du risque en
    médiane, 8,6 % pour les stops les plus serrés.
- **En pratique** : ne jamais proposer de stop serré. Toute nouvelle stratégie
  doit vérifier ce rapport avant d'être testée plus loin.

### Cadences (bot-trading, BTC/USDT, frais 0,1 % par ordre, évaluation du 12/11/2026)

- **5 min, 15 min, 1 h** : toujours perdant (−1 % à −10 %). Ne pas proposer ces
  cadences.
- **4 h, sur 9 ans** : `tendance` +44 % (+54 % puis +9 % par moitié),
  `croisement` +28 %, `prudente` +25 %. BTC sans rien faire : +1165 %.
- **1 jour, sur 9 ans** : +9 % à +13 %, contre +779 % pour BTC conservé.
- **Conclusion** : une seule paire ne suffit pas. L'avantage de TrendGuard vient
  du portefeuille multi-actifs journalier, avec un filtre de régime BTC. Le bot
  V29.6 intraday (`v29/intraday/`) n'a aucun avantage démontré.
- **Un seul projet** : l'ancien dossier `python/bot-trading` est réuni ici
  depuis le 25/11/2026 (`docs/BOT_TRADING_4H.md`, historique Git dans
  `docs/archives/bot-trading.bundle`). Ne pas recréer un second bot à part.

### TrendGuard (prix Binance, 21 paires du bot)

Chiffres du 23/11/2026, issus de `trend_strategy.backtest` avec les paramètres
par défaut sur `data_binance`.

- **2018-2022 (conception)** : +41 %/an, baisse max −25 %, 138 trades. Sur la
  même période, BTC conservé fait +24 % au total.
- **2023 → 22/11/2026** : +32 %/an (+194 %), baisse max −34 %, 180 trades. Sur
  la même période, BTC conservé fait +269 % au total (baisse max −53 %).
- **24/05 → 22/11/2026 (période jamais vue au moment du gel)** : +9,5 %, contre
  −20,5 % pour BTC. 12 trades seulement : non probant.
- **Profil des trades** : 37 à 44 % de gagnants, un gain moyen d'environ 3,8 à
  4,5 R pour une perte moyenne d'environ 1 R (1 % du capital). Il faut
  s'attendre à des séries de 8 à 13 pertes. Une part notable des gains vient de
  quelques actifs (ZEC, XRP, BTC).

### Perte du jour : 8 %, pas 3 % (vérifié le 23/11/2026)

`trendguard/garde.py` interdit les achats après une perte du jour de 8 %. Le
seuil de 3 % de bot-trading a été rejoué jusqu'au 22/11/2026 avec `python -m
research.garde --cache data_binance`, et il dégrade la stratégie.

| Période | Seuil 8 % | Seuil 3 % |
| --- | --- | --- |
| 2018-2022 | Calmar 1,54 | Calmar 1,34 (baisse max −23,4 % contre −20,6 %) |
| Depuis 2023 | Calmar 1,13 | Calmar 1,08 |
| Jours sans achat | 5 | 66 |

S'interdire d'acheter après une mauvaise journée fait manquer des reprises. Ne
pas reproposer ce seuil sans nouvelle étude.

### Petit capital : minimum de Binance compté au stop (24/11/2026)

`ts.size_position` refuse un achat si la position, revendue à son stop, vaudrait
moins de 5 USDT + 5 % (filtre NOTIONAL de Binance, qui vaut aussi pour la vente).
L'ancien minimum fixe de 10 USDT à l'achat refusait, avec 100 USDT, les achats à
stop large. Étude : `python -m research.petit_capital --cache data_binance`
(`docs/PETIT_CAPITAL.md`), fiche de la stratégie passée en version 1.1.0.

| Capital | 2018-2022 | 2023 → 22/11/2026 | 24/05 → 22/11/2026 |
| --- | --- | --- | --- |
| 10 000 USDT (inchangé) | +460 % | +194 % | +9,5 % |
| 100 USDT, ancienne règle | +454 % | +219 % | +2,6 % |
| 100 USDT, règle actuelle | +454 % | +195 % | +9,5 % |

- Le minimum vient des règles de Binance, pas des résultats. Depuis 2023,
  l'ancienne règle faisait mieux à 100 USDT par chance : les achats refusés ont
  plutôt perdu.
- Sous 50 USDT, de plus en plus d'achats sont refusés ; à 20 USDT, aucun ne
  passe. Ne pas conseiller moins de 100 USDT.

### Bibliothèque de recherche et agent chercheur (24/11/2026)

`trendguard/bibliotheque.py` lit chaque jour les travaux d'arXiv (q-fin) qui
touchent aux règles du bot ; l'agent « chercheur » du comité les cite sans
voter. Une piste ne change jamais une règle sans étude hors échantillon.
Diagnostic complet : `docs/INTELLIGENCE.md`. Refusés et pourquoi : lire le dark
web, réécrire seul son code, agir sur une information non prouvée.

- Agents macro, dérivés, flux (stablecoins, `trendguard/flux.py`) : poids 0
  tant qu'une étude n'a pas prouvé leur utilité.
- `trendguard/pistes.py` : chaque semaine, variantes déclarées par thème,
  rejouées sur les données du bot ; une variante n'est « à étudier » que si
  elle bat la règle sur 2018-2022 ET depuis 2023. 24/11/2026 : la règle tient
  partout.
- Combinaisons (`python -m research.combinaisons --cache data_binance`) :
  TrendGuard + Tortues / Bollinger / Tendance rapide font mieux depuis 2023
  (Calmar 1,06 à 1,26 contre 0,95) mais moins bien sur 2018-2022 (1,05 à 1,54
  contre 1,62) ; corrélations 0,87 à 0,93. Aucune retenue : ne pas reproposer
  sans nouvelles données.

### Au-delà des cryptos (24/11/2026)

`python -m research.multi_actifs --cache data_multi` (`docs/MULTI_ACTIFS.md`) :
la règle transposée (régime propre à chaque actif) sur 21 marchés hors cryptos
(matières premières, devises, indices, obligations ; actions à part, biais du
survivant).

- Frais de Binance : perdante partout ; ils mangent 23 à 45 % du risque d'un
  trade sur devises, indices, obligations (stop à 0,9-1,8 % du prix).
- Correctif du 24/11/2026 : la règle se calcule sur les séances réelles de
  chaque marché (`multi_actifs.sessions`) ; une place fermée garde son cours 10
  séances. Avant, les jours fermés (cours recopié) diluaient la volatilité, et
  la semaine d'or de Shanghai passait pour un retrait de la cote (−36 R fictifs).
- Coûts réels, après correctif : espérance +0,18 R par trade sur 2018-2022
  (contre +1,50 R sur les cryptos) ; moitié-moitié avec les cryptos : Calmar
  1,09 puis 0,95 (contre 1,62 puis 0,95), règle fixée d'avance non satisfaite
  (elle l'était avant le correctif : 1,72 puis 1,05).
- Décision : plus de proposition ; le portefeuille fictif reste suivi pour
  information (choix de l'utilisateur : argent fictif partout) ; aucun ordre
  réel (il faudrait un courtier). Le XOF a une parité fixe avec l'euro.
- Panneau : ces marchés y sont au même titre que les cryptos (voir « Toutes
  les valeurs »).

### Profil universel (25/11/2026)

- Demande de l'utilisateur : ne pas se limiter à la Côte d'Ivoire.
  `trendguard/profil.py` (`docs/PROFIL.md`) : pays (`TG_PAYS`, CI par
  défaut), fuseau (`TG_FUSEAU`, sinon celui du pays), monnaie (`TG_DEVISE`,
  sinon celle du pays) ; 249 pays (noms et fuseaux tirés de tzdata, français
  pour les pays suivis et l'Afrique).
- `devise.py` : une soixantaine de monnaies (euro par Binance, franc CFA par
  sa parité, les autres par les cours Yahoo du suivi quotidien).
- Bourses : accès local ou étranger selon le pays, heures dans votre heure
  (le panneau les écrit dans l'heure de l'appareil), guide général et notes
  par zone ; choix du pays sur la page. Courtiers : accueil selon le pays
  (Côte d'Ivoire : sources secondaires ; États-Unis : CFD interdits).

### Analyste des matières premières (25/11/2026)

- Demande de l'utilisateur : améliorer le bot avec le prompt système TrendGuard
  v1.2 du Formateur, rangé tel quel dans `trendguard/prompts/trendguard_v1_2.md`
  et enregistré dans le socle des IA (`analyste` 1.2.0 : le modifier demande une
  nouvelle version).
- `trendguard/analyste.py` (`docs/ANALYSTE.md`) : la méthode appliquée par le
  code, sans IA, aux 17 matières premières ; chaque analyse est notée 4 semaines
  plus tard, les prévisions à 5 séances donnent la calibration. Information
  seulement : n'agit jamais sur la règle du bot.
- `trendguard/analyste_ia.py` : rien ne part sans IA configurée et
  `TG_ANALYSTE_IA=true` ; outils contrôlés ; mémoire écrite par l'IA à l'essai.
- Rapport COT de la CFTC (20/12/2026) : `trendguard/cot.py`, API publique
  `publicreporting.cftc.gov` (déclarée dans `cyber.ALLOWLIST`), lue une fois
  par jour par le noyau de savoir, contrat par contrat ; indice COT des
  gestionnaires de fonds sur 156 semaines. L'expert positionnement vote ±0,3
  aux seuls extrêmes (≥ 90, ≤ 10), s'abstient si le rapport a plus de 14
  jours ; Brent et aluminium hors CFTC. Commande `trendguard_bot.py cot`.
- Climat ENSO (20/12/2026) : `trendguard/enso.py`, indice ONI de la NOAA
  (`www.cpc.ncep.noaa.gov`, dans `cyber.ALLOWLIST`), lu chaque semaine ;
  définition NOAA (5 trimestres au-delà de ±0,5 °C). L'expert climat rappelle
  la phase et son effet habituel (blé, maïs, soja, sucre, café, coton, gaz en
  hiver) sans voter (poids 0 tant qu'aucune étude ne mesure l'effet) ; visible
  dans « À surveiller ». Commande `trendguard_bot.py enso`. La commande
  `analyste` lit désormais les mêmes carnets que le cycle quotidien
  (`analyste.books_of`).

### Modèle local et IA (20/12/2026)

- Modèle local (`TG_LLM_LOCAL_URL`, `TG_LLM_LOCAL_MODEL` dans `.env`) :
  Llama 3.1 au départ (banc 88 %, 2,7 s), retiré le 20/12/2026 au choix de
  l'utilisateur. Depuis : `abliterant/qwen3.5-rana` (9B, version sans refus,
  lit les images ; aussi `TG_VISION_MODEL`), banc 75 % (calcul 0 %), 10,3 s.
  Il réfléchit avant de répondre : 116 s pour un calcul simple contre 2 s sans
  réflexion, d'où `modeles.LOCAL_NO_THINKING` (`reasoning_effort: none`) sur
  tout appel local. PC : Core Ultra 5 135U, 16 Go (13,7 utilisables), sans
  carte graphique. Le modèle ne reçoit que ce qui tient dans les trois quarts
  de son contexte (`modeles.fits`). La veille et le prompt complet de
  l'analyste passent par les IA en ligne ; Rachelle lui confie une partie de
  la réponse à la fois (voir « Rachelle ne parle qu'au bot »).
- Deux modèles sur ce PC (29/12/2026, demande de l'utilisateur : « ajoute
  également le deep mind au model local ») : Gemma 4, de Google DeepMind
  (`TG_LLM_LOCAL_RAPIDE=gemma4:e4b-it-qat`), écrit les réponses de Rachelle et
  parle ; le modèle choisi par l'utilisateur garde la lecture et l'étude, ne pas
  le remplacer sans sa demande. Un seul en mémoire à la fois
  (`modele_local.alone`) : ensemble, il restait 150 Mo et chacun tombait sous 3
  jetons par seconde. Le second ne parle qu'une fois son banc réussi
  (`modeles.voice`). La petite Gemma (E2B) est trois fois plus rapide, mais
  répondait à l'envers (« quand le dollar monte » pour « quand il baisse »). Si
  quelqu'un d'autre se sert d'Ollama (`modele_local.guest`), l'École lui laisse
  la mémoire du PC. Mesures : `docs/MODELES.md`.
- Claude : `claude-opus-5-5` (veille, analyse) et `claude-sonnet-5-5`
  (Rachelle) ; recherche web par Claude pour l'analyste. Aucune clé d'IA en
  ligne saisie à cette date.
- Diagnostic : une variation > 60 % avec un volume ≥ 3 fois sa médiane de 30
  jours est un vrai mouvement (information), pas une erreur de cotation.

### Atelier (20/12/2026)

- Demande de l'utilisateur : une barre dans Réglages pour éditer le code et
  « faire apprendre » le bot avec textes, documents, images, audio, vidéo, sans
  IA extérieure. Choix : éditeur « Protégé », les trois familles de fichiers.
- `trendguard/documents.py` (`docs/ATELIER.md`, page Atelier, commande
  `atelier`) : bibliothèque lue sur ce PC (Office par leur archive, pypdf,
  RapidOCR, vision Ollama si `TG_VISION_MODEL`, Whisper + FFmpeg ; PyAV
  évité, incompatible). Passages et recherche par mots ; Rachelle cite les
  passages, une leçon (question → réponse) passe avant tout. Jamais la règle
  de trading : ce n'est pas un entraînement de modèle.
- `panel/editeur.py` : fichiers du réel en lecture seule (`PROTECTED`),
  contrôles avant de garder, un commit par modification, annulable ; ouvert
  seulement sur 127.0.0.1 (droit `EDIT_CODE`, condition `loopback`).
  Envoi de fichiers par morceaux (`/api/atelier/upload`, 2 Go), accès vérifié
  avant de lire le corps.
- Apprentissage continu (20/12/2026, demande de l'utilisateur) :
  `trendguard/assimilation.py`, à la cadence de `trendguard/cadence.py` (fil
  lancé par `panel/server.main`, jamais par `build_app`) : comprendre (modèle
  local seul), chercher, interroger les IA en ligne, s'exercer (Leitner). Choix
  de l'utilisateur : seuls les sujets partent (`TG_ATELIER_PARTAGE`), 1 $ par
  jour (`TG_ATELIER_BUDGET_USD_JOUR`), IA sans prix déclaré jamais appelée.
  Rachelle ne transmet plus aucun passage de vos documents à une IA en ligne.
  Pas un réentraînement de modèle ; jamais la règle de trading.
  Recherche filtrée (21/12/2026) : notions du modèle local, trouvaille gardée
  seulement si elle reprend 2 mots du sujet ; 101 sur 130 étaient hors sujet.
- Conseiller (20/12/2026, demande de l'utilisateur) : `panel/conseiller.py`
  (`docs/CONSEILLER.md`) : réponse approfondie (mémoire, web, autres IA,
  harmonisation par le modèle local), questions du bot (réponse gardée
  comme leçon), auto-diagnostic quotidien et propositions. Choix de
  l'utilisateur : il valide chaque modification (la règle « pas
  d'auto-modification » reste) ; seule sa question part vers les IA en ligne.
- Programme d'études (20/12/2026, demande d'un « cerveau d'expert en finance
  qui apprend seul ») : devenu l'École (section suivante). Refusé de nouveau :
  le « dark web » (aucun savoir fiable, risque pour le PC et la clé Binance) et
  toute règle changée par un cours sans étude hors échantillon.

### L'École du bot (29/12/2026)

Demande de l'utilisateur (24/12/2026) : que le bot et le modèle local soient
« en apprentissage constant et continu », experts en trading, finance et dans
les six sections ; que des agents d'identification, d'analyse, de contrôle, de
validation et de conseil étudient chaque vidéo, vocal, image ou document ; code
modifié « après ma validation » (`docs/ECOLE.md`,
`docs/RECHERCHE_APPROFONDIE.md`).

- **Huit matières au même titre** : `trendguard/programme.py` (343 sujets relus
  un à un, trois niveaux), plus un sujet par valeur suivie et les notions
  découvertes (1 000 au plus). La matière la moins avancée passe d'abord
  (`cursus.py`) : avant, 44 des 100 premiers cours portaient sur le risque et 5
  sur les cryptos. Un tour sur deux va à ce que nomment les contenus de
  l'utilisateur.
- **Un cours est une enquête** : `enquete.py` (tri), `enquete_questions.py`
  (questions, mots qui y répondent), `enquete_lecture.py` (phrases d'une
  source), sans aucune IA ni aucun réseau, et `enquete_sources.py` (sept agents
  en même temps, seconde recherche). Les phrases sont citées telles quelles,
  avec leur source ; jamais d'actualité ni de texte de YouTube (effacé après 30
  jours) dans un cours. Changer la règle de tri : monter `cursus.VERSION` (3
  depuis le 29/12/2026), les cours d'avant sont refaits à leur tour.
- **Une phrase doit répondre** (29/12/2026) : chaque règle du tri vient d'une
  vraie page citée à tort. Toucher au tri : faire passer
  `tests/test_enquete_lecture.py` et `test_enquete_tri.py`, faits de ces pages.
  Une question sans réponse reste ouverte ; ne pas baisser la barre pour remplir
  une case.
- **Examens** (`examens.py`) : une phrase mise de côté pour l'examen n'est ni
  dans le cours, ni dans la bibliothèque, ni dans les exercices. Y toucher
  ôterait tout sens aux notes. Une note se lit contre le hasard : une bonne
  réponse sur quatre.
- **Cadence** (`cadence.py`) : un pas après l'autre quand personne n'est au
  clavier, moitié moins sinon, toutes les vingt minutes sur batterie. Une
  question à Rachelle passe toujours d'abord.
- **Nature d'un contenu** (`identification.py`) : par des signes lisibles, sans
  IA ; la parole de l'utilisateur l'emporte. Des consignes de construction ne
  sont ni étudiées comme une stratégie, ni exercées, ni cherchées sur le web (la
  moitié des études y passait) : le parcours dit quel document du bot les suit.
- **Contrôle** (`recoupement.py`) : le modèle local n'est cru que s'il recopie
  les mots exacts de la source. Essai du 28/12/2026 sur douze affirmations :
  aucune confirmée à tort.
- **À la cadence des sites** : `market_watch.PACES` (Wikipédia, arXiv : tout le
  bot partage le même compte) et `toile.SOURCES`. Une source muette est dite,
  jamais prise pour « rien trouvé ». Jamais lus (`toile.CLOSED`, vérifié le
  24/12/2026) : StockTwits, Reddit, DuckDuckGo, X, Facebook, Instagram, TikTok,
  Bluesky.
- **N'entraînent jamais un modèle** : Mastodon (il l'interdit), Stack Exchange,
  YouTube, les extraits des moteurs de recherche, les réponses des IA en ligne.
- **Code** : le Conseiller n'applique qu'une ligne de `programme.py`, sur le
  clic de l'utilisateur ; consignes et techniques restent des propositions.

### L'entraînement du bot (29/12/2026)

Demandes de l'utilisateur : que le bot soit « un modèle à entraîner », et que
l'on ajoute « le deep mind au model local » (`docs/ENTRAINEMENT.md`).

- **Ce qui s'entraîne vraiment** : une couche de 300 000 nombres
  (`trendguard/couche.py`), posée sur EmbeddingGemma 2, un réseau ouvert de
  DeepMind (`sens.py`, 346 Mo dans `data_sens/`, jamais dans Git). Les nombres
  du modèle de l'utilisateur et de Gemma 4 ne s'ajustent pas sur ce PC : le
  dire, ne jamais laisser croire le contraire.
- **À quoi elle sert** : retrouver par le sens, dans la bibliothèque et les
  cours, ce qui répond à une question (`vecteurs.py`, `Library.nearest`) ;
  reconnaître le sujet d'une question qui ne le nomme pas ; passer les examens.
  Jamais la règle de trading.
- **Gardée seulement si elle fait mieux** que le réseau seul, sur des sujets
  jamais vus (`epreuve.py`, règle écrite avant la mesure) : 222 bonnes réponses
  sur 395, contre 192. Les questions qu'écrit Gemma (`exercices.py`) ne servent
  que si elles aident ; au premier essai, non (217 à 221).
- **Seuil de 0,70** (`vecteurs.NEAR`) : en dessous, rien n'est cité. Aucune
  réponse à tort sur 15 questions hors sujet ; ne pas le baisser pour citer
  davantage.
- **Permis pour s'entraîner** (`exercices.ALLOWED`) : Wikipédia, arXiv, les
  questions d'un modèle de ce PC. Jamais vos documents, les forums, YouTube, une
  IA en ligne, ni une phrase d'examen.
- Essayé et refusé : apprendre d'une phrase dont le nom du sujet est caché (3 à
  8 questions de débutant perdues, six tirages sur six).

### Rachelle ne parle qu'au bot (22 et 29/12/2026)

Demandes de l'utilisateur : Rachelle donnait des réponses erronées et ne
parlait à aucune IA ; elle doit « échanger uniquement avec le bot, via des
agents », et le bot interroger en même temps IA en ligne, web, Google, forums,
réseaux sociaux, YouTube, fichiers et modèle local, poser ses propres
questions, puis rendre une réponse longue et détaillée, dont lui et le modèle
local apprennent (`docs/RACHELLE.md`).

- Cause mesurée : 18 réponses sur 40 hors sujet (batterie de questions), et
  aucune IA appelée (contexte de ~14 000 jetons, modèle local à 4 096, aucune
  clé en ligne).
- **Une seule porte** : `panel/bureau.py`. Aucun module de Rachelle
  (`assistant.py`, `rachelle_*.py`) n'atteint une IA, le web, la bibliothèque ou
  un agent (`test_rachelle_knows_nobody_but_the_bot`).
- **Le chemin** : réponse immédiate ; puis, si le répartiteur le juge utile
  (notion, valeur, explication, question inconnue, pièce jointe, bouton
  « Approfondir » ; jamais l'état du bot sans demande, ni la météo), ce que le
  bot a déjà (faits, analyses, cours, documents) et la même enquête que l'École
  (`panel/enqueteur.py`), en même temps ; un dossier par question
  (`dossier.py`) ; les IA écrivent (`redacteur.py`) : le modèle local partie par
  partie, selon sa vitesse (`REACH` : quatre parties et 1 800 caractères lus
  chacune ; six et 2 400 pour Gemma ; 320 jetons écrits), les IA en ligne une
  réponse entière (24 000 caractères lus) ; relecture phrase par phrase et
  solidité (`relecture.py`) ; réponse assemblée (`composition.py`). La réponse
  se lit pendant qu'elle s'écrit (`/api/assistant/job`).
- **Invites** : `rachelle` 3.0.0, `rachelle_partie` 1.0.0, `rachelle_fusion`
  2.0.0, `rachelle_mots` 1.0.0.
- **Sans IA, la réponse cite** : elle s'ouvre sur la fiche de la valeur ou sur
  la phrase d'une source sûre qui répond, et dit quand aucune ne répond. Une
  question précise que personne n'a rédigée n'est jamais « élevée ».
- Vos documents et pièces jointes : modèle local seulement ; s'ils servent la
  réponse, aucune IA en ligne n'est appelée et rien n'en est appris.
- **Le bot apprend** (`panel/memoire.py`) : ce que l'enquête a lu sur un sujet
  entre dans son cours ; une question précise sur un sujet jamais étudié le met
  en tête du programme ; une notion de finance inconnue y entre ; une réponse
  libre de solidité élevée devient « avis d'une IA ». Jamais l'état du bot, une
  valeur, vos documents, ni une phrase d'examen.
- Refusé : que le bot réorganise seul son code (pas d'auto-modification) ;
  il propose dans le Conseiller, l'utilisateur valide.
- Ce qu'elle cite (23/12/2026) : une seule règle, `trendguard/pertinence.py`
  (`subject`, `to_search`, `closeness`), pour documents, actualités, web, vidéos
  et Conseiller. « Pourquoi le bot attend ? » citait le dessin animé « Satan
  attend ». Toucher à cette règle : faire passer `tests/test_pertinence.py`,
  fait des vraies pages qui l'avaient trompée.
- Comment elle le cite (23/12/2026) : `trendguard/extraits.py`, sans marques
  de mise en page, en commençant par la phrase qui répond ; « C'est quoi… ? » :
  ce qui définit d'abord ; sinon l'actualité d'abord. Les adresses des sources
  passent le garde-fou (`redact(texte, adresses)`) : presque toutes celles des
  actualités ressemblent à une clé. Une IA n'en reçoit que le numéro.
- Conversation continue avec le modèle local (24/12/2026, demande de
  l'utilisateur) : `panel/dialogue.py`, interrupteur dans le chat,
  `/api/assistant/talk`. Ollama s'ouvre seul quand la personne écrit
  (`trendguard/ollama.py`), jamais pour une lecture de fond. On n'ajoute qu'à la
  fin de la conversation (le modèle ne relit rien) ; les calculs sont faits par
  le code (`dialogue_calculs.py`) ; chaque phrase est vérifiée avant d'être
  montrée. Rien n'est écrit sur le disque, rien n'agit. Changer l'invite :
  nouvelle version de `rachelle_dialogue`.
- Modèle local : une question à la fois (`modele_local.conversation`), la
  suivante attend son tour. Ollama fermé (`modele_local.up`) est dit
  (`modeles.LOCAL_DOWN`) et ne compte ni comme un échec du modèle, ni comme une
  lecture perdue ; les lectures de fond attendent qu'il rouvre.
- Une panne n'est pas « rien trouvé » : web injoignable ou plafond du jour,
  c'est dit, et la recherche ou le sujet du programme revient le lendemain.

### Pourquoi un marché bouge (30/12/2026)

« Pourquoi l'or monte quand les taux baissent ? » recevait des phrases sur l'or
et sur les taux, jamais la raison (`docs/MECANISMES.md`).

- **78 raisons relues une à une** (`trendguard/mecanismes_liens.py`), en
  français et en anglais : la raison, et ce qui la rompt. 70 ont leur phrase
  exacte d'une source sûre (`mecanismes_preuves.py`, traduction dite). Sans
  source assez claire, la réponse le dit ; ne pas en mettre une qui nomme la
  cause et l'effet sans les relier.
- **Ce que les cours en montrent** est dit à côté (`mecanismes_mesure.py`) : 9
  raisons nettement, 5 un peu, 10 presque pas, les autres sans cours. Une raison
  que les cours ne montrent pas commence par « En théorie ». Jamais une
  prévision, jamais la règle de trading.
- **Personne ne réécrit une raison connue** : le modèle local prenait 221
  secondes au lieu de 13, et la brouillait. Une IA en ligne s'ajoute, sans la
  remplacer.
- Toucher aux mots ou aux liens : faire passer `tests/test_mecanismes.py` (188
  questions types) et `tests/test_rachelle_pourquoi.py`.

### Études : treize agents (22 et 23/12/2026)

Demandes de l'utilisateur : que le bot lise vidéos, audios, images et
documents, les comprenne, les étudie étape par étape, les vérifie, puis
améliore sa stratégie, avec plusieurs agents spécialisés (`docs/ETUDE.md`).

- Un module par métier : `etude.py` (bureau), `etude_agents.py` (les treize,
  dans l'ordre), puis `etude_lecture`, `_motifs`, `_briques`, `_regles`,
  `_oeil`, `_contradicteur`, `_alertes`, `_rejeu`, `_professeur`, `_carnet`,
  et `greffes.py`. Atelier, bouton « Étudier » ; commandes `atelier etudier`
  et `atelier idees`.
- Tout reste sur ce PC (Whisper, RapidOCR, modèle local) ; aucune vidéo
  téléchargée. Seul un choix dans la liste fermée de 23 briques est testé.
- Une règle retenue a sa preuve dans la source. Affichée n'est pas dite : la
  légende d'un graphique n'est pas une règle. Une règle que l'auteur rejette
  ou prête à d'autres est écartée, mots exacts à l'appui.
- Deux mesures : la stratégie entière rejouée, puis chaque idée greffée seule
  sur la règle du bot (`greffes.py`), avec huit épreuves écrites le 23/12/2026
  avant toute mesure et une marge qui grandit avec le nombre d'idées essayées.
  Ne pas assouplir ce protocole après coup.
- Étude de 28 idées classiques (`python -m research.greffes`,
  `docs/GREFFES.md`) : aucune ne passe. Les plus proches : cassure de 20 jours
  (Calmar 1,67 puis 1,11), filtre de volume (1,22 puis 1,02), contre 1,62 puis
  0,95 pour la règle. Ne pas les reproposer sans nouvelles données.
- « À étudier » : proposition du Conseiller, sans bouton Appliquer ; étude
  `research/`, puis accord de l'utilisateur. Jamais la règle.
- Étude automatique (`TG_ATELIER_ETUDE`) : fichiers ajoutés depuis le
  23/12/2026 seulement, sur secteur, un à la fois ; Rachelle passe d'abord.
- Modèle local trop lent (mémoire du PC pleine) : il se repose une heure,
  doublée à chaque lecture perdue de suite, six au plus
  (`modele_local.resting`) ; un document lu par ses seuls extraits lui est
  redonné ensuite, trois fois au plus. Une question n'attend jamais.
- Vraie vidéo du propriétaire (offre et demande, entrées en 5 min, 3 à 5 R) :
  Calmar 0,41 puis 0,56 : la règle tient.
- Toucher aux motifs, aux alertes ou aux invites : faire passer les bancs de
  phrases (`tests/test_etude_phrases.py`, `test_etude_alertes.py`), et une
  nouvelle version de l'invite (`modeles.PROMPTS`).

### Cohérence de l'affichage (21/12/2026)

Demande de l'utilisateur : « rien n'est cohérent » (`docs/INTELLIGENCE.md`,
quatrième diagnostic). Règles désormais suivies partout :

- Dates pour l'utilisateur : `texte.jour` (« 20/12/2026 ») et `texte.jour_heure`
  (« 20/12/2026 à 00:30 ») ; `fdate` dans le panneau, année en entier. Jamais
  l'ISO brut, sauf noms de fichiers et champs JSON relus par le code.
- Heures : « UTC » seulement sur une heure UTC ; un jour seul (bougie) s'écrit
  en UTC dans le panneau (`fdate`), sinon il recule d'un jour à l'ouest.
- Nombres : `texte.fr` en Python, `nf`/`fpct`/`fR`/`fpx` de `core.js` dans le
  panneau ; signe « − », jamais de « −0 » (la largeur d'une colonne est gardée).
  Prix et quantités : `texte.prix` et `texte.quantite`, environ quatre chiffres
  significatifs comme `fpx` (PEPE : « 0,000004600 ») ; jamais `'.6g'`, qui
  écrit « 4,6e−06 ». La page de rejeu (`templates/rejeu_trendguard.js`) suit
  les mêmes règles que le panneau.
- Résultats : mesurés depuis le capital de départ, comme la courbe qui les
  montre (rejeu : `replay_animation.build_replay`).
- Scores : conformes sur vérifiés (`report_render.judged`, `judged` de
  `rapport.js`) dans le rapport, le centre de sécurité et chez Rachelle ; une
  information ne compte pas. Notes d'examen arrondies au dixième avant la
  bande (`acceptation.grade`).
- Verdict du backtest : lu seulement par `moteur_backtest.report_accepted`
  (jamais une recherche du mot « VALIDE », que contient « INVALIDE »).
- Comité : tout agent de `comite.AGENTS` siège (`comite.NEEDED`, 15 agents
  dont 4 sans vote : chercheur, macro, dérivés, flux).
- Rapports générés (`docs/*_ETAT.md`, acceptation, validation…) : dates par
  `texte.jour`, comme ailleurs. Page autonome : JSON strict (NaN et infini
  deviennent `null`).
- Nombre de cryptos suivies lu dans l'état (`rachelle_commun.universe_size`),
  jamais « 21 » en dur ; plafond de positions lu dans la configuration.
- Mouvement extrême : une seule règle (`qualite.EXTREME`, volume
  `qualite.heavy_volume`).
- État du code (23/12/2026) : une version est jugée par le seul flux
  `checks.yml`, terminé (`systeme.ci_status`) ; les fichiers modifiés se lisent
  par `systeme.changed_files`, sans `.vscode/` (réécrit par l'éditeur ; la mise
  à jour de nuit, qui le comptait, ne s'installait jamais sur ce PC).

### Code rangé et réglages (23/12/2026)

Demande de l'utilisateur : audit expert, correction, harmonisation et structure
de tout le code (`docs/DIAGNOSTIC_CODE.md`, « Suite du 23 décembre 2026 » ;
règles détaillées dans `docs/ARCHITECTURE.md`). Rien n'a changé dans la règle,
le risque ou les verrous du réel.

- **Réglages** : tout réglage a sa ligne dans `trendguard/reglages.py`, dans
  `.env.example`, et se lit par `v29._env_b`, `_env_f`, `_env_i` ou, pour une
  limite d'argent, `config._limit` (illisible ou hors de ses bornes : le bot
  refuse de démarrer, `BadSettings`). Un message nomme le réglage, jamais sa
  valeur. Avant, `TG_MAX_CAPITAL=1 000` valait « tout le compte », et
  `TG_MAX_TOTAL_RISK=6` 600 % de risque cumulé. `ENABLE_LIVE_TRADING` garde ses
  mots d'origine : « oui » n'ouvre pas le réel. Le `.env` n'est lu qu'au
  démarrage : le bot garde dans son état ce qu'il applique (`reglages.applied`,
  sans clé), et « Réglages appliqués » (rapport, centre de sécurité) nomme ce
  qui attend un ARRÊTER puis AUTO. Le panneau et la commande `sections`
  montrent les cryptos que le bot applique (`reglages.as_applied`), jamais
  celles d'un fichier en attente.
- **Sources du savoir** : une source lue en plusieurs fois passe par
  `savoir._each` (un refus ne coûte que sa part, dite « en partie » dans le
  journal) et a son rang dans `recherche.SOURCES`. Reddit retiré le 24/12/2026 :
  son `robots.txt` interdit toute lecture automatique, 1 429 refus sur 1 429. Ne
  pas le remettre sans application déclarée chez lui. StockTwits retiré le
  29/12/2026 : ses conditions interdisent la lecture par un programme
  (`savoir.RETIRED` : ses avis passés restent, sans être jugés). Mastodon le
  remplace : l'humeur par auteur, sans garder ni texte ni nom.
- **Fichiers d'état** : `autonomy.read_json` pour afficher seulement ;
  `read_to_rewrite` dès qu'on réécrit ensuite (un fichier abîmé est mis de côté
  en `.abime`) ; `read_strict` pour décider ; `write_json` ou `write_text` pour
  écrire.
- **État du bot** : hors du bot, lu par `systeme.read_state` seulement ; une base
  abîmée ou occupée lève `UnreadableState` (jamais « 0 position »), une page qui
  s'affiche sans lui passe par `known_state`. Sauvegardes : `sauvegarde.py` ;
  base abîmée : commande `restaurer-base`, jamais une copie à la main (les
  restes `-wal` de l'ancienne base réécrivent la sauvegarde).
- **Pannes de réseau** : `market_watch.site_error` pour un site public,
  `friendly_error` pour un service avec clé ; jamais le texte brut de Python.
- **Dossier des fichiers du bot** : `v29.FILES_DIR` (bases, états, `data_*`,
  `.env`) ; `v29.APP_DIR` est le programme (code, gabarits). Les essais ont leur
  dossier et leurs réglages : un essai qui ouvre un fichier du bot, ou va sur
  Internet, échoue (`tests/conftest.py`).
- **Modules** : un métier par fichier, un nom importé de là où il est défini,
  aucun import en rond, aucune fonction de plus de 100 lignes hors `v29/` (trois
  exceptions voulues). Chaque module a sa ligne dans `docs/ARCHITECTURE.md`.
  `tests/test_structure.py` refuse le reste.
- **Contrats** : `contrats_base`, `_ordres`, `_ia`, `_analyse`, `_rapports`.
  **Rachelle** : `rachelle_*.py`, un fichier par rôle ; `assistant.py` ne fait que
  les relier.
- **Ordres** : seul `bot.py` importe `bot_execution` ; `gouvernance.reach` lit tout
  le code pour le vérifier. Toucher à `v29/` ou à `bot_execution` : faire passer
  `tests/test_connecteur.py` (vrai ccxt, réseau remplacé) et
  `tests/test_coupures.py` (courant ou réseau coupé à chaque requête). Des jetons
  absents du solde libre ne sont vendus qu'une fois les ordres ouverts lus : un
  stop du bot peut les bloquer.
- **Fonctions communes** : `commun.py`, `texte.py`, `markdown.py`,
  `market_watch.http_get` (taille bornée). Ne pas en recopier.
- Une panne ne s'avale pas sans un mot : elle va dans le journal, et un contrôle
  impossible s'affiche « non vérifié », jamais « conforme ».

### Menu et pages (22/12/2026)

Demande de l'utilisateur : réorganiser le menu « de façon logique, bien
distinguée », ainsi que toutes les pages.

- Menu en six groupes titrés, chacun détaché par un trait : Mon bot (tableau de
  bord, comptes, vos sections, toutes les valeurs, positions, graphiques,
  journal) ; Trading (trading manuel, trading auto, 30/12/2026) ; Les six
  sections (cryptos, devises, matières premières, indices, actions,
  obligations) ; Veille et analyses (actualités, veille, analyste, vidéos) ;
  Bourses et courtiers (pays du monde, bourses du monde, BRVM, courtiers) ;
  Réglages et outils (Réglages, Paiement juste dessous comme demandé le 25/11,
  Atelier). Au téléphone, quatre raccourcis : tableau, valeurs, sections,
  positions.
- Sous le titre de chaque page : ce qu'elle contient, l'info-bulle de son onglet
  (`i18n.source`, traduite comme tout texte ; cachée au téléphone).
- Veille en trois parties (le marché aujourd'hui ; avis et sources ; études du
  bot), Réglages en deux (santé du bot ; préférences) : `.page-part` et
  `.page-section` ; une partie sans carte affichée disparaît avec son titre.
  Paiement : les moyens de payer d'abord, la langue en dernier.

### Vidéos YouTube (24/12/2026)

Demande de l'utilisateur : chercher des vidéos YouTube par mots ou moments précis
et les lire dans le panneau, avec sa clé (`docs/VIDEOS.md`).

- `trendguard/youtube.py` est le seul client de l'API : la page, Rachelle (30
  recherches par jour) et l'Atelier (40) partagent les 100 de YouTube. Ne pas
  appeler l'API ailleurs.
- La clé se saisit par `videos cle` (masquée, vérifiée avant d'être écrite) ; elle
  part dans un en-tête, jamais dans une adresse, et la page ne la reçoit jamais.
- Règles de YouTube : aucun téléchargement ; ses données effacées après 30 jours
  (`KEPT`, `tidy`, `Learner.expire`) ; lecteur officiel, au clic seulement, sans
  rien par-dessus. Pas de programme de Google dans le panneau (`script-src
  'self'`).
- Le texte parlé n'est donné qu'à l'auteur : on cherche dans les titres, les
  descriptions et les moments écrits. Ne pas promettre plus.
- `referrerPolicy` du lecteur : sans elle, YouTube refuse de lire (erreur 153).

### Toutes les valeurs, au même titre (24/12/2026)

Demande de l'utilisateur : que tout ne tourne plus autour du bitcoin ; « le
maximum de cryptos » et des informations sur « toutes les valeurs sans
exception » (`docs/VALEURS.md`).

- 914 valeurs suivies (388 cryptos, 93 devises, 33 matières premières, 72
  indices, 307 actions dont 48 de la BRVM, 21 obligations), 367 achetables.
  Un seul catalogue (`trendguard/catalogue.py`) : tableau de bord, pages de
  section, « Vos sections », Rachelle et commande `valeurs` lisent les mêmes
  chiffres. Ne pas recompter ailleurs.
- Un seul modèle de page, de carte, de fiche et de mots pour les six sections
  (`marches.js`, `liste.js`, `six.js`, `valeurs.js`). Ne plus rien écrire qui ne
  vaille que pour les cryptos, sauf ce qui leur est propre : le capital du bot,
  le régime du bitcoin.
- Mots : « valeur » en français, « asset » en anglais ; « achat possible »,
  « proche d'un achat ». Noms : `valeurs_noms` (français, anglais, surnoms, faux
  amis). Toute valeur ajoutée a son nom anglais, et une devise ou un indice sa
  précision (`PRECISE`) : `tests/test_catalogue.py`.
- Une séance encore ouverte n'est pas une clôture : elle ne compte ni dans le
  catalogue ni dans la fiche.
- « Acheter », « vendre », « que me conseilles-tu ? » (29/12/2026,
  `rachelle_sujets.advised`) : les faits de ce que la question nomme, ou des six
  sections ; « où acheter » : l'endroit et la somme en tête. Ce que le bot
  prévoit pour ses cryptos ne se dit que si l'on parle d'elles, ou de rien de
  précis : « Où acheter de l'or ? » s'ouvrait sur la moyenne du bitcoin.
- Acheter toutes les cryptos perd : `python -m research.toutes_valeurs`
  (`docs/TOUTES_LES_VALEURS.md`), 388 cryptos : +372 % en 2018-2022, puis −9 %
  depuis 2023 (baisse max −48 %) ; les 30 plus échangées : +496 % puis +110 % ;
  BTC conservé : +24 % puis +183 %. Élargir ne sert que les devises et les
  matières premières. Le bot garde sa liste ; « Toutes » se choisit en argent
  fictif. Ne pas ouvrir le capital du bot à toutes les cryptos sans nouvelle
  étude.
- Actualités : 18 flux, au moins un par section ; chaque article est relié aux
  valeurs qu'il nomme (`panel/presse.py`). Requêtes Google Actualités en
  `intitle:` : en plein texte, elles ramenaient du hors sujet.

### Vos sections (24/12/2026)

Demande de l'utilisateur : ne plus se limiter au bitcoin ; cryptos, devises,
matières premières, indices, actions et obligations « au même titre », choix des
sections, somme minimale selon le nombre de valeurs (`docs/SECTIONS.md`).

- Le capital du bot ne change pas (cryptos seules, seul chemin vers le réel). À
  côté, un portefeuille fictif : une poche séparée et égale par section ouverte,
  la règle gelée du bot, rejouée chaque jour par sa propre boucle.
- `python -m research.sections --cache data_multi --binance data_binance`
  (`docs/SECTIONS_ETUDE.md`), sans les actions : Calmar 1,12 puis 1,03 pour les
  poches, contre 1,62 puis 0,95 pour les cryptos seules. Pas mieux sur les deux
  périodes, mais pire baisse −14,5 % puis −10,4 % (contre −25,4 % et −33,6 %).
  Devises perdantes sur les deux périodes. Ne pas y engager le capital du bot
  sans nouvelle étude.
- Dans une section : « Étudiées » (au départ : les valeurs de l'étude, dont 46
  cryptos), « Toutes » ou « Je choisis » (`sections.AUTO`, `ALL`, ou une liste).
- Somme minimale = nombre de sections × la poche la plus exigeante
  (`capital_minimum.py`, l'inverse exact de `ts.size_position`). Au 23/12/2026,
  sur toutes les valeurs achetables : 131 USDT pour une valeur par section, 259
  pour deux, 262 pour trois, 12 936 pour cinq. Trente-six devises s'achètent par
  lot, soit 2 000 à 5 000 USDT chacune. À 100 USDT, six poches n'achètent rien.
- Un accès par marché (`acces.py`) : ne pas le changer sans vérifier frais et
  stop. Frais fixes d'un courtier non comptés ; disponibilité en Côte d'Ivoire
  jamais affirmée. Obligations, argent, pétrole et la plupart des devises : rien
  au comptant sur Binance.
- Même règle deux fois, exprès : Python (`capital_minimum.estimate`) et
  navigateur (`somme.js`) ; `tests/web/sections.spec.js` compare les deux.
  Toute phrase nouvelle : `sections_texte.SAID`, en français et en anglais.
- Yahoo rend parfois une réponse d'une seule séance, ou vide une clôture récente
  (coton et dix indices, 23/12/2026) : `multi_actifs.completed` garde
  l'historique et fait relire.

### Vos comptes : Démo, Live, capital du bot (29/12/2026)

Demande de l'utilisateur : « un bouton demo pour le mode paper avec un compte
demo de 10000 US et un autre live pour le mode réel lié à un compte réel
Binance et un compte pour bot mentionné bot capital » (`docs/COMPTES.md`).

- **Mots montrés** : compte Démo, compte Live, capital du bot, tenus à un seul
  endroit (`config.ACCOUNT_NAMES`). « paper » et « réel » restent dans le code,
  les réglages et les documents techniques ; plus d'« essai du bot » dans le
  panneau.
- **Règles** dans `trendguard/comptes.py`, page dans `panel/comptes.py`. Les
  boutons du haut ouvrent la page, ils ne changent jamais rien.
- **Passer en Live** : cinq étapes (`comptes.steps`), une phrase recopiée, tout
  vérifié deux fois ; le bot attend ensuite le clic sur AUTO. Une étape non
  vérifiable n'est pas faite. Le panneau n'écrit jamais les deux verrous
  (`config.BY_HAND`) ni une clé ; la porte du réel reste exigée, même sur le
  testnet. Ne rien assouplir ici sans demande expresse.
- **Revenir en Démo** : jamais tant que le bot tient une position réelle.
- **Capital du bot** : `TG_MAX_CAPITAL` en Live, `TG_PAPER_MAX_CAPITAL` en Démo.
  En Live et en service, le panneau ne sait que le baisser.
- **Changer une somme en Démo ouvre un nouvel essai** : l'ancien est archivé, et
  les 60 jours exigés avant le réel repartent de zéro. C'est dit avant.
- **Argent réel réglé sur l'ordinateur du bot seulement** (`SET_LIVE_CAPITAL`,
  `SWITCH_ACCOUNT` : condition `loopback`) ; le téléphone les voit, et règle
  la Démo.
- **Compte Binance** lu par `compte_binance.read`, toute fonction d'ordre
  remplacée par une erreur. Rachelle n'en connaît jamais le contenu
  (`Accounts.told`) : sa réponse peut passer par une IA en ligne.

### Trading manuel (30/12/2026)

Demande de l'utilisateur : « ajoute 2 autres boutons un pour le trading manuel
[…] en demo comme en live puis un autre bouton pour le trading auto […] puis une
plateforme de tradinh expert […] prenant en compte toutes les sections toutes
les valeurs » (`docs/TRADING_MANUEL.md`). Livré : le trading manuel en Démo, la
plateforme, et le trading auto (section suivante). À venir : le trading manuel
en Live.

- **Une bourse fictive à part** (`trendguard/manuel*.py`, 10 000 USDT) : jamais
  dans l'essai du bot, dont les 60 jours doivent rester ceux de sa seule règle.
- **Toutes les valeurs au même titre** : même ticket, mêmes graphiques, même
  bilan ; coûts et lots de `acces.py`. Ne rien écrire qui ne vaille que pour les
  cryptos, sauf le carnet d'ordres (public chez Binance seulement).
- **Le pire est retenu** quand une bougie est ambiguë (stop avant objectif,
  vente à l'ouverture sous le stop). Toucher au moteur : faire passer
  `tests/test_manuel_moteur.py`.
- **Avertir, ne pas interdire** : seule une impossibilité refuse un ordre. Un
  stop ne se retire pas d'un geste sur le graphique.
- **Un seul verdict** sur les trades clos (`manuel_bilan.verdict`), pour la page
  et pour Rachelle : rien n'est conclu sous 30 trades avec un stop. L'avis de la
  règle du bot est gardé avec chaque achat, pour comparer.
- **Rachelle** lit la bourse (`Platform.told`), jamais les étiquettes ni les
  notes ; elle ne passe aucun ordre.
- **Le Live n'y est pas ouvert** : il demandera le compte Live en service et ses
  cinq étapes, l'ordinateur du bot, une confirmation par ordre, une valeur que
  Binance vend, et l'exécution par le bot lui-même. Ne rien assouplir.
- Cours : Binance, Yahoo (en retard de 10 à 15 minutes sur certaines places, dit
  à côté du cours), pages de la BRVM. Jamais TradingView.

### Trading auto et techniques (30/12/2026)

Demandes de l'utilisateur : « ameliore egalement les strategies et technique de
vente et achats de toutes la sections […] qu'ils les ameliorent au fur à mesure
avant tous les test possibles », puis un bouton « pour le trading auto qui
permet au bot et aux model ia locaux et aux model ia cloud de s'oranisé […] à
travers plusieurs agent ia expert » (`docs/TRADING_AUTO.md`,
`docs/TECHNIQUES.md`).

- **L'étude d'abord** (`python -m research.techniques`) : 18 façons d'acheter et
  7 de vendre, avec les nombres de leurs sources, depuis 2000 ; choix sur une
  époque, vérification une seule fois sur deux autres, neuf épreuves. Le
  protocole (`docs/TECHNIQUES_PROTOCOLE.md`) a été écrit avant la mesure : ne
  pas l'assouplir après coup.
- **Résultat** : la règle gelée tient sur les cryptos (les 30 plus échangées),
  les matières premières et les indices. Actions : force relative, vendue sous
  la moyenne de 50 séances, à l'essai (+9,7 % puis +43,3 % par an ; tout
  garder : +14,4 % puis +28,5 %, biais du survivant). Devises et obligations :
  rien ne gagne, la section reste en dehors. Aucune technique ne passe les neuf
  épreuves. Ne pas reproposer ces techniques pour le capital du bot sans
  nouvelles données.
- **Une technique par section**, lue dans `trendguard/techniques_etude.json`,
  que seule l'étude écrit. Une matière première se mesure sur le fonds que l'on
  achète : le contrat affiché cache 25 % de perte par an sur le gaz, 10 % sur le
  blé.
- **L'équipe** (`trendguard/equipe*.py`) : veilleur, six spécialistes,
  contradicteur, modèles d'IA, gestionnaire du risque, exécutant, auditeur ; une
  réunion par jour à 00:20 UTC. Sa bourse fictive est à part (10 000 USDT), en
  pause tant que l'utilisateur ne l'a pas mise en service.
- **Les IA conseillent** : chaque avis est noté 20 séances plus tard ; une voix
  ne compte qu'après 30 « contre » nettement meilleurs que le hasard, et ne sait
  que réduire un achat. Elles ne reçoivent que des chiffres publics et des
  titres de presse. Changer l'invite : nouvelle version de `equipe.avis`.
- **Le même calcul partout** : la poche d'une section (`labo_moteur.Till`)
  décide pareil dans l'étude et à la réunion. Y toucher : faire passer
  `tests/test_labo.py` et `tests/test_equipe.py`, qui rejoue l'équipe jour après
  jour contre le banc.
- **Jamais la règle du bot** : 90 jours de suivi fictif, une étude dédiée et
  l'accord de l'utilisateur avant toute proposition. Ne jamais promettre un
  profit : la page montre l'équipe à côté de la technique seule, de la règle du
  bot et du bitcoin.

### Sur un serveur distant (29/12/2026)

Demande de l'utilisateur : « prepare tous le projet pour un environment
d'hebergement cloud à distance » (`docs/SERVEUR.md`).

- **Un VPS Linux**, avec Docker (`serveur/installer.sh`) ou sans
  (`serveur/trendguard.service`) ; la même commande `serveur/trendguard` dans
  les deux cas (`serveur/sans-docker.sh` : ce qui change sans Docker). Essayé le
  29/12/2026 sur un serveur reproduit dans le PC (mesures dans
  `docs/SERVEUR.md`), jamais chez un hébergeur : rien n'est déployé ni loué à la
  place de l'utilisateur.
- **Programme et fichiers séparés** : l'image est en lecture seule et contient
  tout le dépôt (le centre de sécurité et les examens le lisent) ; les fichiers
  vont dans `TG_DOSSIER`. Ne jamais écrire à côté du code : `v29.FILES_DIR`.
- **Entrées du panneau** (`panel/entrees.py`) : la machine (tunnel SSH), le
  réseau local, l'adresse publique. L'argent réel et le code ne se règlent que
  par la machine (`loopback`) ; une demande transmise par Caddy n'est jamais
  « la machine ». Ne pas assouplir.
- **Déménagement** (`trendguard/demenagement.py`) : jamais une clé, un mot de
  passe, un verrou du réel ni un compte Live en service ; tout s'échange, rien
  ne s'efface.
- **Mises à jour** : le bot les annonce, `trendguard maj` les installe
  (contrôles GitHub au vert, retour automatique). Le bot d'un serveur ne se met
  jamais à jour seul.
- **Mots** : une commande montrée passe par `systeme.typed`, qui écrit
  « trendguard » sur un serveur ; « ce PC » n'est pas réécrit partout, le badge
  « SERVEUR » et une phrase disent qu'il s'agit du serveur.
- **Fins de ligne et droits** : `serveur/*` en LF, les deux programmes en mode
  exécutable dans Git (`tests/test_installation.py`).
- **Lieux** : Binance ne sert ni les États-Unis, ni le Canada, ni les Pays-Bas ;
  l'installateur le demande en premier.

### Profil prudent (20/12/2026)

`python -m research.profil_prudent --cache data_binance --univers
data_univers` (`docs/PROFIL_PRUDENT.md`) : `TG_DD_THROTTLE=0.10:0.5`, marqué
« à étudier » par les pistes du 15/12. Pire baisse ramenée vers −21 % (contre
−25 à −34 %), mais 9 à 11 points de rendement par an en moins ; 21 paires :
Calmar 1,54 contre 1,62 sur 2018-2022 ; 46 paires : mieux sur les deux
périodes, mais pas de plateau (12 % : 1,80 contre 1,87) et période jamais vue
+4,4 % contre +12,1 %. Pas de proposition : l'option reste désactivée. Ne pas
reproposer sans nouvelles données.

### Formateur sécurité, éducatif (20/12/2026)

Demande de l'utilisateur (ouvrages de hacking fournis) : que le bot apprenne
ces méthodes, s'exerce « pour mieux se défendre et être un professeur », « à
titre éducatif ». `trendguard/formateur_securite.py` (`docs/FORMATEUR_SECURITE.md`,
commande `formateur`) : 12 leçons défensives (concept, mécanisme, défense, ce
que ça change pour le bot), chacune reliée à une protection mesurée par
`cyber.py`. Module de texte seul : aucune bibliothèque réseau, aucun exploit,
rien ne s'exécute (test `test_it_imports_nothing_offensive`). Refusé, et à
refuser de nouveau : brancher un outil d'attaque ou un « exercice »
d'exploitation sur le bot (danger, et délit s'il vise autrui) ; on ne s'exerce
que dans un labo à soi, hors du bot. Même esprit que `cyber.py` (jamais
offensif, AC-055).

### Langues et paiements (25/11/2026)

- Demande de l'utilisateur : reconnaître la position de l'utilisateur, lui
  montrer les moyens de paiement de son pays, et parler la langue officielle
  de son pays (« pour toutes les langues »), avec un bouton Paiement sous
  Réglages.
- `trendguard/paiements.py` (`docs/PAIEMENTS.md`) : une soixantaine de pays,
  leur zone et les moyens de partout ; information seulement, aucun lien,
  aucune donnée de carte demandée.
- Pays de l'appareil (`panel/static/js/geo.js`) : fuseau horaire (groupes
  d'alias départagés par la langue), langue, ou position (« Me localiser »,
  ville la plus proche cherchée sur le PC dans `trendguard/villes.tsv.gz`,
  GeoNames CC BY 4.0) ; `Permissions-Policy: geolocation=(self)`.
- Langue (`docs/LANGUES.md`) : langues officielles CLDR figées dans
  `profil.py` ; dictionnaires `panel/static/js/i18n/` (anglais complet,
  allemand, espagnol, portugais, russe, chinois, arabe pour l'essentiel) ;
  traduction de l'appareil (Chrome) pour le reste ; Rachelle en anglais
  (`panel/rachelle_en.py`) hors du français, l'IA dans toute langue. Tout
  nouveau texte du panneau doit entrer dans `i18n/en.js`
  (`tests/test_dictionnaires.py`).

### Bourses du monde (25/11/2026)

- `trendguard/bourses.py` (`docs/BOURSES.md`) : 28 places (région, zone,
  ville, monnaie, fuseau, séances, régulateur, indices, accès depuis la Côte
  d'Ivoire). Heures incertaines marquées « indicatives » (B3, NSE de
  Nairobi) ; BVMAC et GSE sans heures. NGX : 9 h - 16 h depuis le 27/04/2026.
- Pages officielles lues comme la BRVM, une fois par séance après 17:00 UTC
  (clé « bourses » du noyau de savoir, historique dans `data_bourses/`) :
  NGX (JSON publics de son site), NSE de Nairobi, Bourse de Casablanca,
  BVMAC (bulletin PDF, pypdf). Pas lues : EGX (injoignable), GSE (pas de page
  à jour).
- Quatre indices ajoutés à `multi_actifs.WORLD` : NYSE Composite, SZSE
  Component, Sensex, FTSE/JSE Top 40 (le TASI n'a pas d'historique
  journalier chez Yahoo : la place saoudienne garde le fonds KSA).
- Étude de la règle sur l'indice principal de chaque place (protocole de
  `research/pays.py`) : elle ne tient que sur 2 places sur 20 (Hong Kong,
  Corée du Sud), de justesse. Information seulement.
- Assistante : sujets « bourses » (fiche d'une place nommée, guide pour
  investir depuis la Côte d'Ivoire) et « courtiers ».

### Courtiers (25/11/2026)

- `trendguard/courtiers.py` (`docs/COURTIERS.md`) : annuaire (15 courtiers
  MetaTrader 5, Alpaca, 104 plateformes CCXT dont 48 à testnet, SGI de la
  BRVM ; disponibilité en Côte d'Ivoire jamais affirmée sans source).
- Cours des cryptos du bot sur dix plateformes face à Binance, toutes les 6 h
  (clé « courtiers » du noyau de savoir ; listes des marchés gardées une
  semaine dans `data_courtiers/`). Information seulement. Première lecture :
  Binance à 0,02 % de la médiane des autres.
- Comptes de démonstration seulement, lus chaque heure : MetaTrader 5
  (`trade_mode` démo exigé, sinon refus ; le terminal n'est jamais ouvert par
  la lecture de l'heure), Alpaca (adresse du compte papier seule),
  testnets CCXT (mode test obligatoire, adresses du testnet seules ; OKX :
  en-tête de démonstration exigé). Identifiants dans `.env` par
  `courtiers set-key`, vérifiés avant d'être écrits.
- Chaque requête CCXT passe par `courtiers.guard` : adresse hors de
  `cyber.ALLOWLIST` (ou du testnet) refusée avant de partir.
- Aucun ordre envoyé : plan miroir à blanc (portefeuille fictif hors cryptos
  recopié au même poids). Ordres de démonstration seulement après un premier
  essai réussi sur un vrai compte démo de l'utilisateur.

### BRVM (24/11/2026)

- `trendguard/brvm.py` (`docs/BRVM.md`) : les deux pages publiques de brvm.org
  (indices, actions) lues une fois par séance après 16:30 UTC, à 11 s d'écart
  (robots.txt : Crawl-delay 10), dans la collecte du noyau de savoir. Pas
  d'historique publié : le bot construit le sien (`data_brvm/`, première séance
  le 24/11/2026) ; jour férié = page inchangée, rien n'est ajouté.
- Page « BRVM » du panneau ; BRVM Composite sur les huit pays de l'UEMOA. Règle
  applicable après 150/250 séances ; aucun ordre réel (il faudrait une SGI).

### Pays du monde (24/11/2026)

- `trendguard/pays.py` : 87 pays, classement MSCI de juin 2026 (revue
  d'accessibilité, annexe II ; résultats du 23/06/2026) : 23 développés, 24
  émergents, 5 frontières avancés, 23 frontières (dont les 8 pays de l'UEMOA,
  bourse BRVM), 12 autonomes. Grèce développée et Bulgarie frontière en mai
  2027 ; Indonésie et Turquie sous surveillance (revue de novembre 2026).
- Indice de 49 pays chez Yahoo (`multi_actifs.WORLD` ; fonds MSCI cotés à New
  York quand l'indice local n'a pas d'historique), 51 devises
  (`multi_actifs.CURRENCIES`), Banque mondiale relue chaque semaine (clé
  « pays » du noyau de savoir ; chiffres de plus de 5 ans écartés).
- Ne pas confondre avec `trendguard/monde.py`, le modèle du monde (raisonnement).
- `python -m research.pays --cache data_multi` (`docs/PAYS.md`) : la règle bat
  l'achat-conservation seulement sur les frontières (4 indices : trop peu pour
  conclure) ; information seulement.

### TradingView : ses outils, jamais ses données (30/12/2026)

Demande de l'utilisateur : lire l'offre de TradingView et s'en servir « pour
enrichir le fond du bot » (`docs/TRADINGVIEW.md`).

- Ses conditions interdisent la lecture par un programme, l'entraînement d'une
  IA et tout ordre décidé par un programme à partir de ses données (alertes et
  webhooks compris). Aucun compte créé, aucun essai lancé.
- Sa liste d'outils a servi de liste de contrôle : 58 sujets ajoutés à
  `programme.py`, chacun étudié dans sa page libre de Wikipédia. Elle sert aussi
  de modèle à la plateforme de trading du panneau.
- Les graphiques du panneau sont les siens, libres (Lightweight Charts, Apache
  2.0) : garder la mention et le lien.

### Synthèse des marchés de TradingView (24/11/2026)

- Jamais de collecte automatique sur TradingView ni Investing.com : leurs
  conditions l'interdisent. Mêmes marchés lus chez Yahoo ; Investing.com
  seulement par ses flux RSS publics (source « Investing.com » du noyau de
  savoir, jugée comme les autres).
- 26 marchés ajoutés (`multi_actifs.ADDED` : platine, produits agricoles,
  indices d'Asie, d'Europe et du Brésil, NZD/USD, DXY, SHY, TSMC, AMD, Anthropic,
  SpaceX) et 5 indicateurs (VIX, taux US 3 mois à 30 ans). Étude
  `python -m research.marches_ajoutes --cache data_multi`
  (`docs/MARCHES_AJOUTES.md`) : l'univers élargi fait moins bien sur 2018-2022
  (Calmar −0,07 contre 0,05) ; suivis pour information, hors du portefeuille
  fictif (`ADDED_IN_PORTFOLIO = False`).
- Cours du bot contre TradingView : 31 sur 39 à 0,5 % près ; les autres lus en
  pleine séance. D'où la lecture quotidienne après la clôture de New York
  (22:30 UTC, `multi_actifs.due`).
- `python -m research.macro --cache data_binance --multi data_multi`
  (`docs/MACRO.md`) : VIX > 30, dollar fort, choc de taux, courbe inversée ;
  aucun filtre ne gagne sur les deux périodes. VIX > 30 aurait évité 7 achats
  perdants en 2018-2022, mais aucune occasion depuis 2023 : à revoir après la
  prochaine période de stress, pas avant. Information seulement (Veille, agent
  macro du comité, poids nul).

### Sur Binance au-delà des 21 cryptos (24/11/2026)

- Binance liste des actions tokenisées (« bStocks » : NVDAB, GOOGLB, QQQB…),
  l'or (PAXG, XAUT) et l'euro (EUR/USDT). `python -m research.binance_hors_cryptos
  --cache data_multi` : manche de 9 actifs (sous-jacents Yahoo, frais de
  Binance) +6,6 %/an puis +29,3 %/an, espérance +0,28 R ; 75 % cryptos et 25 %
  manche : Calmar 1,74 puis 1,36 (contre 1,62 puis 0,95), mais biais de
  popularité et période jamais vue moins bonne. Suivie en argent fictif
  (`multi_actifs.BINANCE`, page Veille). Écartés : fonds à levier, sociétés non
  cotées, cotations trop récentes.
- `python -m research.univers_crypto --cache data_univers` : 21 + 25 cryptos
  liquides (liste gardée dans `data_univers/candidats.json`) ; Calmar 1,87 puis
  1,16 (contre 1,62 puis 0,95), forte part de biais du survivant ; période
  jamais vue moins bonne. Appliqué au bot paper seulement, par `TG_UNIVERSE`
  dans `.env` (le code garde les 21 par défaut).

### Idées des meilleurs suiveurs de tendance (22/12/2026)

Demande de l'utilisateur : revoir toute la stratégie en s'inspirant des
meilleurs au monde. `python -m research.meilleurs --cache data_binance
--multi data_multi` (`docs/MEILLEURS.md`) : sept variantes déclarées d'avance,
paramètres gelés inchangés ; règle fixée d'avance : Calmar meilleur sur
2018-2022 ET depuis 2023, puis encore avec des frais doublés.

| Variante (inspiration) | 2018-2022 | Depuis 2023 |
| --- | --- | --- |
| Règle actuelle | 1,62 | 0,95 |
| Cible de volatilité, réduction (Moreira-Muir, Man) | 1,05 | 0,76 |
| Cible de volatilité ×0,5 à ×1,5 | 0,91 | 0,75 |
| Ensemble de vitesses à l'achat (AHL, Winton) | 1,40 | 0,91 |
| Hausse sur 12 mois exigée (Moskowitz-Ooi-Pedersen) | 1,63 | 0,90 |
| Tiers au plus fort momentum (Liu-Tsyvinski-Wu) | 1,02 | 1,16 |
| Renforts façon Tortues | 1,39 | 0,78 |
| Régime par vote 100/150/200 jours | 1,62 | 0,84 |

- Aucune ne passe : la règle tient, rien ne change dans le bot. Le risque déjà
  fixé par la distance du stop fait office de cible de volatilité par trade ;
  la réduire au niveau du portefeuille coupe les grandes tendances.
- Crochets `add_on` (renforts) et `cash_yield` (cash rémunéré) de
  `ts.backtest` : études seulement, absents du bot. Ne pas reproposer ces
  variantes sans nouvelles données.
- Partie 2, trésorerie : le bot n'est investi qu'à 17 % (2018-2022) et 33 %
  (depuis 2023) en moyenne ; son cash en USDT ne rapporte rien. Rémunéré au
  taux US à 3 mois (référence, pas un produit réel) : Calmar 1,76 puis 1,13,
  environ +3,9 points par an depuis 2023. Pas un gain de stratégie : risque de
  la plateforme (Celsius, BlockFi en 2022). Proposition seulement : simulation
  en paper puis accord de l'utilisateur ; jamais sur le compte réel sans
  demande expresse.

### Levier (24/11/2026)

`trendguard/levier.py` : chaque semaine (01:30 UTC), le bot rejoue sa stratégie
avec un levier fixe (1,25× à 3×) et une politique adaptative (1,5× en marché
haussier, à moins de 10 % du sommet), emprunt compté à 10 % par an. Une
politique n'est permise que si son Calmar n'est pas moins bon sur 2018-2022 ET
depuis 2023, et si sa pire baisse reste au-dessus de −30 %. Verdict dans la page
Veille ; jamais appliqué : le bot trade au comptant, sans moteur d'emprunt.

- `python -m research.levier --cache data_binance` (`docs/LEVIER.md`) : aucun
  levier permis, même avec un emprunt à 20 %. Jusqu'à 2×, le Calmar ne bouge
  presque pas (1,62 → 1,63 puis 0,95 → 0,97) : rendement et baisse sont
  multipliés ensemble. Sans levier, la baisse depuis 2023 atteint déjà −33,6 % ;
  à 1,25×, −40,3 % (arrêt d'urgence touché). L'adaptative fait pire (Calmar
  1,21 sur 2018-2022).
- Ne pas proposer de levier réel sans accord exprès : testnet d'abord, moteur
  d'emprunt à construire, verrous du réel inchangés.

## Commandes (Windows, depuis la racine)

- **Installation** (Python 3.12, la version de la CI, géré par uv) : `uv python
  install 3.12`, puis `& "$env:APPDATA\uv\python\cpython-3.12-windows-x86_64-none\python.exe"
  -m venv .venv`, puis `just install`. Jamais un Python rangé dans le dossier
  d'un autre logiciel : le `.venv` en dépendait jusqu'au 24/11/2026.
- **`just`** : `check` (Ruff, types, tests Python, pages web dans Chrome),
  `lint`, `types`, `test`, `web`, `dev` (panneau), `journal`, `statut`.
- **Journal en direct** : `.venv\Scripts\python trendguard_bot.py journal`.
  Le bot lancé par le panneau (AUTO) ou le superviseur tourne sans fenêtre et
  écrit dans `trendguard_paper.log` ; lancés depuis un terminal, `supervise`
  et `run` affichent ce journal quand le bot tourne déjà.
- **Jamais de console pour un processus de fond sous Windows** : `pythonw.exe`
  (`autonomy.gui_python`). Un programme console lancé « caché » ouvre une
  fenêtre vide sous Windows 11 (Windows Terminal), et la fermer arrête le
  programme.
- **Le panneau n'a pas de console** : une commande qu'il lance passe par
  `systeme.run` (texte, en UTF-8) ou `systeme.quiet` (octets), jamais par
  `subprocess` directement (`tests/test_structure.py` le refuse). Sinon elle
  ouvre une fenêtre noire et sa sortie se perd. Les essais, lancés d'un
  terminal, ne le voient pas : essayer aussi avec `pythonw`
  (`tests/test_sans_fenetre.py`).
- **Bot paper** : `.venv\Scripts\python trendguard_bot.py run`. État : `status`.
  Panneau : `panel` (<http://127.0.0.1:8765>).
- **Rejeu sur l'historique réel** : `trendguard_bot.py replay --data data
  --start 2025-06-01`.
- **Études** : `.venv\Scripts\python -m research.<etude> --cache data_binance`.
  Rapport principal : `trendguard_bot.py strategy research --data data`.
- **Contrôles** : `.venv\Scripts\python -m pytest tests -q`,
  `.venv\Scripts\python -m ruff check .` et `.venv\Scripts\python -m mypy`
  (types, réglés dans `pyproject.toml`). La CI lance les deux premiers, pas
  les types : `just check` sur le PC les vérifie.
- **Tests navigateur** (panneau et page d'animation) : dans Chromium et Google
  Chrome (`tests/web/playwright.config.js`, deux projets ; la CI lance les
  deux). Sur le PC : `just install` (installe aussi `node_modules` et le
  Chromium de Playwright), puis `node
  node_modules/@playwright/test/cli.js test -c tests/web/playwright.config.js
  --project chrome` (ou `--project chromium`, comme la CI).

## Conventions

- Python 3.12, Ruff (100 colonnes), noms et textes en français.
- Branches : `amelioration/AAAA-MM-JJ` pour une amélioration, `revue/AAAA-MM-JJ`
  pour la revue hebdomadaire.
- Une étude ne change pas une règle du bot : elle mesure. Une règle ne change
  qu'après une étude reproductible, documentée dans `docs/`.
- Pas d'auto-modification du code par le bot. Les réglages qu'il peut changer
  seul sont décrits dans `docs/EVOLUTION.md`.
