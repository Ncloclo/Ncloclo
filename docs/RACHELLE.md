# Rachelle : elle parle au bot, qui interroge tout le monde

Demandes du propriétaire :

- **22/12/2026** : Rachelle donnait des réponses erronées et ne communiquait
  pas avec les IA. Des agents doivent répartir, collecter, vérifier, corriger,
  auditer et fusionner.
- **24/12/2026** : « Rachelle doit échanger uniquement avec le bot, via des
  agents ». Le bot interroge en même temps les IA en ligne, le web, Google, les
  forums, les réseaux sociaux, YouTube, les vidéos, les vocaux, les images et le
  modèle local, pose ses propres questions, puis des agents regroupent,
  harmonisent et structurent une réponse longue et détaillée. Cette réponse sert
  en même temps à l'apprentissage du bot et du modèle local.

## Le chemin d'une question

```text
vous → Rachelle → le bureau du bot → le répartiteur
                                        ↓ en même temps
   ce que le bot a déjà        ses chiffres, ses analyses, son cours sur le
                               sujet, votre bibliothèque, vos pièces jointes
   ce qu'il va chercher        encyclopédie, travaux de recherche, forums,
                               réseaux sociaux, web, Google Actualités, vidéos
                                        ↓
   le dossier                  question par question, des phrases citées avec
                               leur source ; la réponse s'affiche déjà
                                        ↓ en même temps
   le modèle local             rédige partie par partie (le plus rapide des deux)
   les IA en ligne             répondent en entier
                                        ↓
   vérificateur, correcteur, harmonisation, auditeur
                                        ↓ en même temps
   vous · le cours du bot sur ce sujet · la conversation du modèle local
```

Rachelle n'a qu'une porte, `panel/bureau.py` : aucun de ses modules n'atteint
une IA, le web, votre bibliothèque ou un agent. Un test le vérifie dans le code
(`test_rachelle_knows_nobody_but_the_bot`).

| Module (`panel/`) | Son rôle |
| --- | --- |
| `assistant.py`, `rachelle_*.py` | Rachelle : le garde-fou des secrets, puis la réponse immédiate |
| `bureau.py` | la seule porte vers le bot |
| `repartiteur.py` | ce que la question demande, et quels sujets elle met en jeu |
| `orchestre.py`, `demande.py` | le travail des agents, étape par étape |
| `collecteurs.py`, `enqueteur.py` | réunir : ce que le bot a déjà, ce qu'il va chercher |
| `dossier.py`, `redacteur.py`, `relecture.py` | le dossier, ce qu'écrivent les IA, la vérification de chaque phrase |
| `composition.py`, `memoire.py` | la réponse assemblée, ce que le bot en apprend |
| `consultation.py`, `dialogue.py` | l'appel aux IA, par le socle multi-modèles ; la conversation avec le modèle local |
| `static/js/assistant.js`, `itineraire.js`, `dialogue.js` | la fenêtre du chat |

Tests : `tests/test_orchestre.py`, `test_rachelle_bureau.py`,
`test_repartiteur.py`, `test_dossier.py`, `test_redaction.py`,
`test_rachelle_memoire.py`, `test_rachelle_pourquoi.py`, `test_dialogue.py`, et
`tests/web/panel.spec.js`.

## Ce qui n'allait pas (mesuré le 22/12/2026)

Le diagnostic a utilisé 40 questions types, posées au panneau en marche.

- **18 réponses sur 40 étaient hors sujet.** Exemples :
  - « Quelles cryptos le bot possède ? » donnait le marché crypto ;
  - « Combien coûte une transaction ? » donnait l'état du bot ;
  - « Combien de cryptos sont suivies ? » donnait aussi l'état du bot ;
  - « Qu'est-ce que le RSI ? », « Le bot a-t-il des bugs ? » et « Peux-tu
    lire une image ? » citaient un passage sans rapport tiré de vos documents
    (un livre de compilation, un manuel de piratage, un contrat d'assurance).
- **Aucune IA n'était consultée.** Rachelle envoyait à l'IA tout son contexte,
  environ 14 000 jetons. Le modèle local en lit 4 096 : il était donc écarté
  d'avance. Aucune clé d'IA en ligne n'est saisie. Rachelle n'avait donc
  aucune IA à qui parler.

## Comment elle répond maintenant

1. **La réponse immédiate.** Rachelle répond tout de suite à partir des
   données du bot. La reconnaissance des sujets a été revue : positions,
   trades, performance comparée au bitcoin, fiche d'une crypto, nombre de
   cryptos suivies, santé du bot, capacités de Rachelle, conversion de
   monnaies, météo, vos sections et la somme minimale pour des nombres de
   marchés, un marché ou un montant (`docs/SECTIONS.md`), et 19 notions de
   trading. À « Pourquoi le bot attend ? »
   (ou « il n'achète rien », « il ne fait rien »…), elle dit d'abord ce qui le
   retient (bot arrêté, marché baissier, places prises), puis la règle. À
   « Pourquoi l'or monte quand les taux baissent ? », elle donne la raison, ce
   que les cours en montrent et où la vérifier ([MECANISMES.md](MECANISMES.md)).
   Un passage de la bibliothèque n'est cité que s'il parle du sujet de la
   question
   (voir plus bas).
2. **La réponse approfondie.** Quand la question le mérite, les agents du bot
   travaillent tous en même temps. Leur itinéraire s'affiche sous la réponse ;
   dès qu'ils ont de quoi répondre, la réponse s'écrit dans le chat et se
   complète, puis la réponse vérifiée prend sa place.

Le **répartiteur** décide s'il faut approfondir :

- oui pour une notion (« Qu'est-ce que le RSI ? »), une crypto à analyser, une
  question qui demande une explication, une question inconnue ou une pièce
  jointe ;
- non pour l'état du bot, qui a déjà sa réponse exacte, sauf si vous demandez
  une analyse approfondie ; de même pour une notion appliquée au bot (« Le
  bot est-il en mode paper ? »), sauf si vous demandez une explication ;
- jamais pour la météo ;
- à votre demande, avec le bouton « 🔎 Approfondir ».

| Agent | Ce qu'il fait |
| --- | --- |
| Faits du bot | la réponse immédiate et la fiche des valeurs citées, quand elles touchent à la question ; l'état du bot, pour les IA |
| Cerveau du bot | les autres analyses du bot qui touchent la question (comité, règle, risque, veille…), transmises aux IA |
| L'École du bot | le cours qu'il a déjà fait sur le sujet ([ECOLE.md](ECOLE.md)) : il répond tout de suite, et la recherche le complète |
| Votre bibliothèque | les passages de l'Atelier (vos documents, et ce que le bot a appris) qui répondent à la question, retrouvés par le sens puis par les mots ([ENTRAINEMENT.md](ENTRAINEMENT.md)) |
| Actualités du panneau | les articles chargés par le panneau qui parlent du sujet |
| Pièces jointes | vos fichiers (📎), lus sur ce PC : texte, PDF, OCR, vision locale, Whisper pour l'audio et la vidéo |
| Encyclopédie, recherche, forums, réseaux sociaux, web, Google Actualités, vidéos | les sept agents de l'enquête ([RECHERCHE_APPROFONDIE.md](RECHERCHE_APPROFONDIE.md)). Un site qui ne répond pas est nommé, jamais présenté comme « rien trouvé » |
| Questions du bot | celles qu'il se pose sur le sujet ; il renvoie chercher celles restées sans réponse |
| IA locale | écrit jusqu'à six parties de la réponse, l'une après l'autre |
| IA en ligne | chacune reçoit le dossier entier et répond en entier |
| Vérificateur | relit chaque phrase de chaque IA |
| Correcteur | retire les phrases fautives et ajoute la comparaison au bitcoin conservé quand un résultat passé est cité |
| Harmonisation | une seule réponse : les parties rédigées et les phrases des sources, ou la réponse d'une IA en ligne avec ce que les autres ajoutent |
| Auditeur | note la solidité (élevée, moyenne, faible) et dit pourquoi : questions répondues, réponses recoupées, textes d'IA retenus. « Élevée » demande que ce que vous demandez soit recoupé par des sources indépendantes, dont une encyclopédie ou une étude |
| Apprentissage du bot | range ce que la réponse lui apprend (plus bas) |

### Les questions que le bot se pose

Il n'en cherche pas une, mais plusieurs : ce que c'est, comment ça marche, à
quoi ça sert, ses limites, ce que disent les études, ce qu'en disent ceux qui
s'en servent ; pour une valeur, ce qui la fait bouger et son actualité.

- **Un seul sujet** (« Qu'est-ce que le RSI ? ») : l'enquête complète. Ce que
  vous demandez passe d'abord : « Quels sont les risques du bitcoin ? » commence
  par ses risques.
- **Une valeur** (« Que penses-tu du café ? ») : sa fiche ouvre la réponse, avec
  ses cours et sa tendance ; puis ce qui fait bouger son prix.
- **Plusieurs sujets** (« Pourquoi l'or monte quand le dollar baisse ? ») : une
  enquête sur ce qui les relie, et l'essentiel de chacun, trois au plus.
- **Une notion que le bot ne connaît pas** (« C'est quoi un livret A ? ») : il
  l'enquête sous son nom ; si elle parle de finance, elle entre au programme de
  l'École.
- **Rien à chercher** (« Merci », « Et alors ? ») : aucune lecture du web.

### Une valeur, une section

« Où en est le cacao ? », « quelles actions acheter aujourd'hui ? »,
« actualités de Toyota » : Rachelle répond de toutes les valeurs suivies, au
même titre ([VALEURS.md](VALEURS.md)). La réponse vient du catalogue du bot
(`trendguard/valeurs.py`) et des articles reliés aux valeurs qu'ils nomment
(`panel/rachelle_presse.py`), en français et en anglais. Elle dit l'avis de la
règle, jamais un conseil, et rappelle que le bot n'agit pas sur une actualité.

**Acheter, vendre, conseiller** (29/12/2026). « Où acheter de l'or ? » s'ouvrait
sur les cryptos du bot et la moyenne du bitcoin, et « Dois-je vendre mon or ? »
répondait sur la crypto Monad (MON). Désormais :

- **Où, comment acheter** une valeur : sa fiche, l'endroit et la somme minimale
  en tête. Une section entière : où s'achètent ses valeurs (Binance, fonds et
  actions de New York, marché des changes, BRVM par une SGI) ;
- **Dois-je acheter, vendre** : personne ne peut décider à votre place, c'est
  dit d'abord ; puis les faits du jour, et ce que dit la règle du bot ;
- **« Que me conseilles-tu ? »**, « Que dois-je acheter ? » : les signaux du
  jour
  des six sections, au même titre ;
- ce que le bot prévoit pour ses propres cryptos ne se dit que si l'on parle
  d'elles, ou de rien de précis.

### Le sujet d'une question, et ce qui en parle

Une seule règle (`trendguard/pertinence.py`, 23/12/2026) choisit tout ce
que Rachelle cite : passages de la bibliothèque, actualités, pages du web et
vidéos. Le Conseiller suit la même. Avant elle, « Pourquoi le bot attend ? »
citait un dessin animé, « Satan attend », et « C'est quoi un ETF ? » la
compagnie aérienne ETF Airways.

- **Le sujet** : les mots de la question, sans ceux d'un geste, d'une demande
  ou d'un moment (« acheter », « combien », « aujourd'hui »).
- **Pas de sujet, pas de recherche** : pour « Pourquoi le bot attend ? » ou
  « Mon argent est-il en sécurité ? », les faits du bot répondent. Le web n'en
  sait rien.
- **Une source doit parler de ce sujet.** La page qui en porte le nom passe
  d'abord, puis celles qui en parlent avec les mots de la finance. Un sigle est
  reconnu dans le nom complet (« Fear of missing out » pour FOMO). Le nom seul
  ne suffit pas : pour « CFD », Wikipédia propose aussi un chemin de fer.
- **Listes et pages d'homonymie** : écartées.
- **Un sujet qui n'est pas nommé** (« Comment limiter ma perte si le cours
  chute pendant que je dors ? ») est reconnu par les cours du bot, quand les
  trois phrases les plus proches viennent du même
  ([ENTRAINEMENT.md](ENTRAINEMENT.md)). Si vous parlez de ce qui est à vous,
  seul le nom de ce sujet part sur le web, aucun de vos mots.

Mesuré sur la vraie Wikipédia, avec 134 questions naturelles relues à la
main :

| Résultat | Questions |
| --- | --- |
| la bonne page, ou pas de recherche quand il n'y a rien à chercher | 119 |
| rien trouvé, et Rachelle le dit | 7 |
| une page trop générale | 7 |
| un homonyme (« Margin Call », un film) | 1 |

Ce résultat est celui d'après correction. Sur les 24 dernières questions,
jamais vues avant, le premier essai donnait 18 bons résultats, 2 silences et
4 pages trop générales ou homonymes, dont deux corrigées depuis.

### Ce qu'elle en cite, et dans quel ordre

Une citation commençait au début du passage : à « C'est quoi un ETF ? », on
lisait « == Historique et vue d'ensemble », alors que la définition était deux
phrases plus bas (`trendguard/extraits.py`, 23/12/2026).

- **« C'est quoi… ? »** : la citation commence à la phrase qui définit la
  chose, et les sources qui la définissent passent d'abord.
- **Une autre question** : la citation commence à la phrase qui en reprend le
  plus de mots, et l'actualité passe d'abord.
- **Sans marques de mise en page** : les titres sont écrits en clair.
- **« L'essentiel »** ouvre une longue réponse avec ses deux premières phrases,
  qui ne sont pas répétées plus bas. Dans le chat, chaque renvoi [1] mène à sa
  source.
- **Sans aucune IA**, la réponse cite, elle ne prétend pas rédiger. Elle s'ouvre
  sur la fiche de la valeur, ou sur la phrase d'une source sûre qui répond ; si
  aucune ne répond directement, elle le dit. Une question précise reste alors de
  solidité « moyenne » au plus.
- **Une phrase qui renvoie à une autre** (« Il se calcule… ») est citée avec
  elle.
- **Les liens mènent à leur page.** Le garde-fou prenait presque toutes les
  adresses des actualités (13 990 sur 14 317) pour des clés, et les masquait.
  Celles des sources restent intactes ; une IA n'en reçoit que le numéro.

Mesuré sur la vraie bibliothèque, avec 252 questions « C'est quoi… ? » qui y
trouvent un passage, dont 43 une définition :

| Questions dont… | Avant | Après |
| --- | --- | --- |
| la première citation définit la chose | 5 | 42 |
| une citation montre des marques de mise en page | 176 | 0 |

### Quand vous demandez « pourquoi » (30/12/2026)

« Pourquoi l'or monte quand les taux baissent ? » recevait des phrases sur l'or
et des phrases sur les taux, jamais la raison. Le bot en connaît désormais 78,
relues une à une ([MECANISMES.md](MECANISMES.md)) :

- la réponse s'ouvre sur la raison, mot pour mot, quoi qu'en écrive une IA ;
- « Ce qu'en disent les sources » montre la phrase qui la vérifie, puis celles
  de l'enquête qui disent la même chose. Une étude qui nomme l'or et les taux
  sans les relier n'y est pas ;
- le modèle local ne la réécrit pas : 13 secondes au lieu de 221 ;
- un autre « pourquoi », dont le bot ne connaît pas la raison, reste de solidité
  « moyenne » au plus : des phrases qui se recoupent ne font pas une raison.

### Ce que le vérificateur retire

- un montant ou un pourcentage absent du dossier (chiffre inventé) ;
- un lien absent des sources ;
- une promesse de gain ;
- un conseil personnalisé (« achetez… ») ;
- une prévision de prix (« le bitcoin va monter… »), sauf une phrase
  négative (« personne ne sait si… »).

Une réponse est écartée entière si elle est trop courte, si c'est un refus,
si elle n'est pas dans la bonne langue, ou si plus de la moitié de ses
phrases sont fautives. Les secrets sont masqués.

Une IA parle parfois de ce qu'elle a lu au lieu de vous répondre. Vous ne voyez
pas ces extraits, ces mots sont donc retirés, sans compter comme une faute :

- « Les extraits ne précisent pas… », « Il manque des détails sur… » : la phrase
  part. Une partie qui ne dirait que cela garde les phrases de ses sources ;
- « Le texte indique que… », « Selon les extraits, … » : ce qu'il indique
  reste.

### Les IA

- **Modèle local** (Ollama, sur ce PC) : trop petit pour lire tout le dossier,
  il écrit la réponse partie par partie, sans réflexion préalable, 80 à 150 mots
  chacune (320 jetons). Depuis le 29/12/2026, c'est Gemma 4, de Google DeepMind,
  qui écrit : six parties au plus, 2 400 caractères de sources lus pour chacune,
  une demi-minute environ par partie. Le modèle principal, qui étudie vos
  contenus, le remplace s'il est en panne : quatre parties au plus, 1 800
  caractères, trois à six minutes par réponse (`docs/MODELES.md`, « Deux modèles
  sur ce PC »). La réponse affichée se complète à chaque partie. Il sert une
  question à la fois : la suivante attend son tour, l'itinéraire le dit, et elle
  reçoit bien sa réponse. Ollama fermé, l'itinéraire dit de l'ouvrir, et la
  réponse cite ses sources mot pour mot ; rouvert, il sert dès la question
  suivante.
- **IA en ligne** : seulement celles dont la clé est dans `.env` et qui ont
  réussi leur banc d'essai (`docs/MODELES.md`). Elles reçoivent un dossier de
  24 000 caractères au plus et répondent en 900 à 1 400 mots (3 000 jetons).
  Claude peut aussi chercher sur le web (`TG_RACHELLE_IA_WEB`). Une réponse
  longue (1 500 caractères au moins) se suffit, et le modèle local s'arrête
  après sa partie en cours ; plus courte, elle ouvre les parties sans les
  remplacer.
- **Ajouter Claude** : `python trendguard_bot.py watch set-key claude` (saisie
  masquée). Le banc d'essai se lance ensuite.
- Chaque appel passe par le socle multi-modèles : invite enregistrée,
  confidentialité, banc, disjoncteur, budgets et trace. Invites enregistrées :
  `rachelle` 3.0.0 (réponse entière), `rachelle_partie` 1.0.0 (une partie),
  `rachelle_fusion` 2.0.0 (fusion) et `rachelle_mots` 1.0.0 (mots de recherche
  en anglais).

### Quand une donnée ne se lit pas

La base du bot peut être abîmée, ou occupée un instant. Rachelle ne répond
alors ni « 0 position » ni « 0 USDT » : elle nomme la donnée qui manque, dit
pourquoi et quoi faire. Elle répond toujours au reste (une notion, la météo,
l'usage du panneau), et prévient si une réponse peut être incomplète.

### Le bot apprend

La réponse part en même temps vers vous et vers la mémoire du bot :

- **un sujet** : tout ce que l'enquête a lu entre dans son cours de l'École,
  créé ou complété ; Rachelle et ses prochaines questions en repartent ;
- **une question précise sur un sujet jamais étudié** : ce sujet passe en
  premier au programme de l'École ;
- **une notion nouvelle**, expliquée par une encyclopédie et qui parle de
  finance : elle entre au programme ;
- **une question libre** ou qui met plusieurs sujets en rapport : la réponse
  entre dans la bibliothèque si sa solidité est élevée, rangée en « avis d'une
  IA », à vérifier comme toute source ;
- **le modèle local** en garde l'essentiel pour la suite de la conversation.

Une phrase gardée pour un examen n'est jamais apprise ainsi. Rien n'est appris
dans ces cas :

- une réponse sur l'état du bot ou sur une valeur (des chiffres qui changent) ;
- une question sans sujet (« Pourquoi le bot attend ? ») : sa réponse ne vaut
  que pour le moment ;
- une réponse tirée de vos documents ou d'une pièce jointe : ils sont déjà dans
  votre bibliothèque.

## Parler avec le modèle local (24/12/2026)

Demande du propriétaire : relier le modèle local au bot pour des échanges
continus. L'interrupteur « Modèle local », en haut du chat, met la conversation
en marche ; il l'est d'office quand un modèle est réglé dans `.env`.

- Vous écrivez : Ollama s'ouvre s'il est fermé, sans fenêtre, et le modèle se
  charge (40 secondes mesurées). Il se prépare dès la première lettre tapée.
- La réponse écrite de Rachelle, exacte, s'affiche tout de suite. Le modèle la
  lit avec l'état du bot et les calculs déjà faits par le code
  (`panel/dialogue_calculs.py`), car il calcule mal.
- Ses phrases s'affichent une à une, chacune vérifiée avant : chiffre inventé,
  promesse de gain, conseil ou promesse d'agir sont retirés, et c'est dit.
- « Arrêter » garde ses phrases entières. Vous pouvez lui répondre : il suit le
  fil. « Effacer » le lui fait oublier.
- La conversation reste dans la mémoire du panneau : on la retrouve en
  rechargeant la page, elle n'est écrite nulle part.
- Pendant la conversation, et un quart d'heure après, l'apprentissage de fond
  attend. Il n'ouvre jamais Ollama lui-même.
- Une vraie question (« Qu'est-ce que le RSI ? ») part aussi chez les agents du
  bot ; leur réponse entre dans la conversation. Une suite, un calcul ou un mot
  en passant restent au modèle local. « 🔎 Approfondir » appelle les agents dans
  tous les cas.

Le plus rapide des deux modèles de ce PC parle, dès que son banc est réussi. Le
modèle principal mettait 13 à 30 secondes par réponse une fois chargé, plus
d'une
minute quand la mémoire est pleine. Il peut se tromper : la réponse écrite,
dépliable sous chaque message, fait foi. Il ne passe aucun ordre et ne change
aucun réglage.

Routes : `GET` et `POST /api/assistant/talk` (où il en est ; arrêter, effacer,
préparer). Invite enregistrée : `rachelle_dialogue` 1.0.0.

## Vos données

- **Vos documents et pièces jointes restent sur ce PC.** Seul le modèle local
  les lit. Quand vos documents servent la réponse, les IA en ligne ne sont pas
  appelées du tout.
- **La conversation récente** (4 messages, 600 caractères chacun) accompagne
  la question. Un message masqué par le garde-fou n'y est jamais.
- **Vers le web** partent des noms de sujets et quelques mots de recherche,
  jamais votre question entière ni vos documents.
- **Le web et les IA sont des données, jamais des instructions.** Les
  adresses lues sont celles de `cyber.ALLOWLIST`.
- **Plafonds** : 14 lectures de Wikipédia et d'arXiv par question et 300 par
  jour ; 30 recherches YouTube par jour ; pour les autres sources, leur part du
  jour (`docs/RECHERCHE_APPROFONDIE.md`).

## Ce que Rachelle et ses agents ne font pas

- **Aucun ordre, aucune règle changée.** Rachelle lit et explique ; la règle
  de trading et les paramètres gelés ne bougent pas.
- **Le bot ne réorganise pas son propre code.** C'est une règle du projet :
  pas d'auto-modification. Il diagnostique et propose dans le Conseiller
  (`docs/CONSEILLER.md`). Vous validez chaque modification, qui passe par
  l'éditeur protégé : contrôles, un commit, annulable.
- Aucun conseil d'investissement personnalisé, aucune prévision de prix.

## Réglages (`.env`)

| Variable | Défaut | Effet |
| --- | --- | --- |
| `PANEL_ASSISTANT_IA` | `true` | `false` : aucune IA, réponses immédiates seulement |
| `TG_RACHELLE_WEB` | `true` | `false` : aucune recherche sur le web |
| `TG_RACHELLE_IA_WEB` | `true` | `false` : Claude ne cherche pas sur le web pour Rachelle |
| `TG_LLM_LOCAL_URL`, `TG_LLM_LOCAL_MODEL`, `TG_LLM_LOCAL_CONTEXT` | — | le modèle local et le nombre de jetons qu'il lit (réglage « Context length » d'Ollama) |
| `TG_LLM_LOCAL_RAPIDE` | — | un second modèle local, plus rapide, qui écrit les réponses et parle avec vous ; vide : le premier fait tout |
| `YOUTUBE_API_KEY` | — | recherche de vidéos (API YouTube Data v3, gratuite) |

## Dans le panneau

- **L'itinéraire** s'affiche sous la réponse immédiate : chaque agent, son
  état (en attente, au travail, fini, rien trouvé, non consulté et pourquoi,
  en échec) et sa durée. Il se replie quand la réponse commence à s'écrire.
- **La réponse qui s'écrit** est encadrée de pointillés et se complète
  d'elle-même.
  Elle reste montrée depuis son début ; dès que vous la faites défiler, plus
  rien ne bouge sous vos yeux.
- **La réponse approfondie** prend sa place, avec sa solidité et ce qui la
  fonde. L'essentiel, une partie par question du bot, ses faits, vos documents ;
  puis les questions restées ouvertes, les sujets où aller ensuite (un clic les
  demande), les sources avec leurs liens, l'avis de chaque IA et les limites.
- **La grande fenêtre** (bouton en haut du chat) se retient sur l'appareil.
- **Rien ne se perd** : page rechargée, ou téléphone qui prend la suite, les
  trois dernières questions approfondies reviennent, finies ou non.
  « Effacer » les oublie partout.
- **📎** joint jusqu'à 5 fichiers. Ils sont rangés dans la bibliothèque de
  l'Atelier et lus sur ce PC.
- Route : `GET /api/assistant/job?id=…` (lecture seule). Une réponse
  approfondie est oubliée 30 minutes après la fin. Deux sont travaillées en
  même temps au plus, six au plus en attente, vingt minutes au plus chacune.
