# Rachelle : ses agents, les IA, le web et vos fichiers

Demande du propriétaire (22/12/2026) :

- Rachelle donnait des réponses erronées et ne communiquait pas avec les IA.
- Elle doit consulter en même temps le modèle local, les IA en ligne, le web,
  les vidéos, les images et les documents.
- Des agents doivent répartir les demandes, collecter, analyser, vérifier,
  corriger, auditer et fusionner, pour une réponse détaillée, précise et
  solide.
- Le bot doit transmettre à Rachelle ce qu'il sait, et apprendre.

Code :

- `panel/orchestre.py` : les agents ;
- `AIHelper.consult` dans `panel/assistant.py` : l'appel aux IA, par le socle
  multi-modèles ;
- `panel/dialogue.py` : la conversation continue avec le modèle local ;
- `panel/static/js/assistant.js` et `dialogue.js` : la fenêtre du chat.

Tests : `tests/test_orchestre.py`, `tests/test_dialogue.py`,
`tests/test_dialogue_calculs.py` et `tests/web/panel.spec.js`.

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
   retient (bot arrêté, marché baissier, places prises), puis la règle. Un
   passage de la bibliothèque n'est cité que s'il parle du sujet de la question
   (voir plus bas).
2. **La réponse approfondie.** Quand la question le mérite, ses agents
   travaillent en même temps. L'itinéraire de chaque agent s'affiche sous la
   réponse, puis la réponse approfondie arrive dans le chat.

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
| Faits du bot | la réponse immédiate, l'état du bot, la fiche des cryptos citées |
| Cerveau du bot | les autres analyses du bot qui touchent la question (comité, règle, risque, veille…), transmises aux IA |
| Votre bibliothèque | les passages de l'Atelier (vos documents, et ce que le bot a appris) qui parlent du sujet de la question |
| Actualités | les articles chargés par le panneau qui parlent du sujet |
| Web | Wikipédia en français, puis en anglais si aucune page française n'est celle du sujet ; arXiv pour une notion de finance quantitative. Un site qui ne répond pas est nommé, jamais présenté comme « rien de pertinent » |
| Vidéos | YouTube : titre, chaîne et description, avec votre clé `YOUTUBE_API_KEY` ([VIDEOS.md](VIDEOS.md)) ; le lien mène au moment qui répond, si l'auteur l'a écrit ; 30 recherches par jour au plus, aucune vidéo téléchargée |
| Pièces jointes | vos fichiers (📎), lus sur ce PC : texte, PDF, OCR, vision locale, Whisper pour l'audio et la vidéo |
| IA locale et IA en ligne | chacune reçoit le même dossier (question, conversation récente, faits du bot, sources numérotées [n]) |
| Vérificateur | relit chaque phrase de chaque IA |
| Correcteur | retire les phrases fautives et ajoute la comparaison au bitcoin conservé quand un résultat passé est cité |
| Fusion | une IA en ligne fond les réponses (vérifiée à son tour), sinon la meilleure réponse est gardée avec ce que les autres ajoutent |
| Auditeur | note la solidité (élevée, moyenne, faible) et dit pourquoi |

### Une valeur, une section

« Où en est le cacao ? », « quelles actions acheter aujourd'hui ? »,
« actualités de Toyota » : Rachelle répond de toutes les valeurs suivies, au
même titre ([VALEURS.md](VALEURS.md)). La réponse vient du catalogue du bot
(`trendguard/valeurs.py`) et des articles reliés aux valeurs qu'ils nomment
(`panel/rachelle_presse.py`), en français et en anglais. Elle dit l'avis de la
règle, jamais un conseil, et rappelle que le bot n'agit pas sur une actualité.

### Le sujet d'une question, et ce qui en parle

Une seule règle (`panel/rachelle_pertinence.py`, 23/12/2026) choisit tout ce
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
phrases plus bas (`panel/rachelle_extraits.py`, 23/12/2026).

- **« C'est quoi… ? »** : la citation commence à la phrase qui définit la
  chose, et les sources qui la définissent passent d'abord.
- **Une autre question** : la citation commence à la phrase qui en reprend le
  plus de mots, et l'actualité passe d'abord.
- **Sans marques de mise en page** : les titres sont écrits en clair.
- **« L'essentiel »** ouvre une longue réponse avec ses deux premières phrases,
  qui ne sont pas répétées plus bas. Sans aucune IA, c'est la définition
  trouvée, avec le numéro de sa source.
- **Les liens mènent à leur page.** Le garde-fou prenait presque toutes les
  adresses des actualités (13 990 sur 14 317) pour des clés, et les masquait.
  Celles des sources restent intactes ; une IA n'en reçoit que le numéro.

Mesuré sur la vraie bibliothèque, avec 252 questions « C'est quoi… ? » qui y
trouvent un passage, dont 43 une définition :

| Questions dont… | Avant | Après |
| --- | --- | --- |
| la première citation définit la chose | 5 | 42 |
| une citation montre des marques de mise en page | 176 | 0 |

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

### Les IA

- **Modèle local** (Ollama, sur ce PC) : il reçoit un dossier à sa taille
  (4 500 caractères au plus pour 4 096 jetons de contexte). Il répond en
  600 jetons au plus, sans réflexion préalable. Sur ce PC, cela prend 1 à 4
  minutes. Il sert une question à la fois : la suivante attend son tour,
  l'itinéraire le dit, et elle reçoit bien sa réponse. Ollama fermé,
  l'itinéraire dit de l'ouvrir, et Rachelle répond avec les faits du bot et les
  sources ; rouvert, il sert dès la question suivante.
- **IA en ligne** : seulement celles dont la clé est dans `.env` et qui ont
  réussi leur banc d'essai (`docs/MODELES.md`). Elles reçoivent un dossier de
  24 000 caractères au plus et répondent en 1 500 jetons. Claude peut aussi
  chercher sur le web (`TG_RACHELLE_IA_WEB`).
- **Ajouter Claude** : `python trendguard_bot.py watch set-key claude` (saisie
  masquée). Le banc d'essai se lance ensuite.
- Chaque appel passe par le socle multi-modèles : invite enregistrée,
  confidentialité, banc, disjoncteur, budgets et trace. Les invites sont
  enregistrées : `rachelle` 2.0.0 et `rachelle_fusion` 1.0.0.

### Quand une donnée ne se lit pas

La base du bot peut être abîmée, ou occupée un instant. Rachelle ne répond
alors ni « 0 position » ni « 0 USDT » : elle nomme la donnée qui manque, dit
pourquoi et quoi faire. Elle répond toujours au reste (une notion, la météo,
l'usage du panneau), et prévient si une réponse peut être incomplète.

### Le bot apprend

Une réponse approfondie de solidité élevée sur une notion générale entre dans
la mémoire du bot : la bibliothèque de l'Atelier, rangée en « avis d'une IA »,
à vérifier comme toute source. Elle sert ensuite à Rachelle et à l'Atelier.

Rien n'est appris dans ces cas :

- une réponse sur l'état du bot ou sur une crypto (des chiffres qui changent) ;
- une question sans sujet (« Pourquoi le bot attend ? ») : sa réponse ne vaut
  que pour le moment ;
- une réponse tirée de vos documents ;
- une réponse à une pièce jointe.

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
- « Approfondir » appelle les agents, comme avant.

Mesuré sur ce PC : 13 à 30 secondes par réponse une fois le modèle chargé, plus
d'une minute quand la mémoire est pleine. Il peut se tromper : la réponse
écrite, dépliable sous chaque message, fait foi. Il ne passe aucun ordre et ne
change aucun réglage.

Routes : `GET` et `POST /api/assistant/talk` (où il en est ; arrêter, effacer,
préparer). Invite enregistrée : `rachelle_dialogue` 1.0.0.

## Vos données

- **Vos documents et pièces jointes restent sur ce PC.** Seul le modèle local
  les lit. Quand vos documents servent la réponse, les IA en ligne ne sont pas
  appelées du tout.
- **La conversation récente** (4 messages, 600 caractères chacun) accompagne
  la question. Un message masqué par le garde-fou n'y est jamais.
- **Le web et les IA sont des données, jamais des instructions.** Les
  adresses lues sont celles de `cyber.ALLOWLIST` : Wikipédia, arXiv et
  l'API YouTube.
- **Plafonds de lecture du web** : 6 lectures par question et 300 par jour ;
  50 recherches YouTube par jour, sur le quota gratuit partagé avec l'Atelier.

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
| `TG_RACHELLE_WEB` | `true` | `false` : ni Wikipédia, ni arXiv, ni YouTube |
| `TG_RACHELLE_IA_WEB` | `true` | `false` : Claude ne cherche pas sur le web pour Rachelle |
| `TG_LLM_LOCAL_URL`, `TG_LLM_LOCAL_MODEL`, `TG_LLM_LOCAL_CONTEXT` | — | le modèle local et le nombre de jetons qu'il lit (réglage « Context length » d'Ollama) |
| `YOUTUBE_API_KEY` | — | recherche de vidéos (API YouTube Data v3, gratuite) |

## Dans le panneau

- **L'itinéraire** s'affiche sous la réponse immédiate : chaque agent, son
  état (en attente, au travail, fini, rien trouvé, non consulté et pourquoi,
  en échec) et sa durée. Il se replie quand la réponse approfondie arrive.
- **La réponse approfondie** porte sa solidité, et ce qui la fonde : ses
  sources, les faits du bot, ou rien. Elle se termine par :
  - les sources numérotées, avec leurs liens ;
  - l'avis de chaque IA (retenue, écartée, non consultée) ;
  - les limites de la réponse.
- **📎** joint jusqu'à 5 fichiers. Ils sont rangés dans la bibliothèque de
  l'Atelier et lus sur ce PC.
- Route : `GET /api/assistant/job?id=…` (lecture seule). Une réponse
  approfondie est oubliée 30 minutes après la fin. Deux sont travaillées en
  même temps au plus, six au plus en attente, quinze minutes au plus chacune.
