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
- `panel/static/js/assistant.js` : la fenêtre du chat.

Tests : `tests/test_orchestre.py` et `tests/web/panel.spec.js`.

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
   monnaies, météo, et 19 notions de trading. Un passage de vos documents
   n'est cité que s'il reprend vraiment les mots de la question.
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
| Vos documents | les passages de la bibliothèque de l'Atelier qui répondent vraiment à la question |
| Actualités | les articles chargés par le panneau qui parlent du sujet |
| Web | Wikipédia (français, puis anglais) et, pour une notion de finance quantitative, arXiv |
| Vidéos | YouTube : titre, chaîne et description, avec votre clé `YOUTUBE_API_KEY` ; aucune vidéo téléchargée |
| Pièces jointes | vos fichiers (📎), lus sur ce PC : texte, PDF, OCR, vision locale, Whisper pour l'audio et la vidéo |
| IA locale et IA en ligne | chacune reçoit le même dossier (question, conversation récente, faits du bot, sources numérotées [n]) |
| Vérificateur | relit chaque phrase de chaque IA |
| Correcteur | retire les phrases fautives et ajoute la comparaison au bitcoin conservé quand un résultat passé est cité |
| Fusion | une IA en ligne fond les réponses (vérifiée à son tour), sinon la meilleure réponse est gardée avec ce que les autres ajoutent |
| Auditeur | note la solidité (élevée, moyenne, faible) et dit pourquoi |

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
  minutes.
- **IA en ligne** : seulement celles dont la clé est dans `.env` et qui ont
  réussi leur banc d'essai (`docs/MODELES.md`). Elles reçoivent un dossier de
  24 000 caractères au plus et répondent en 1 500 jetons. Claude peut aussi
  chercher sur le web (`TG_RACHELLE_IA_WEB`).
- **Ajouter Claude** : `python trendguard_bot.py watch set-key claude` (saisie
  masquée). Le banc d'essai se lance ensuite.
- Chaque appel passe par le socle multi-modèles : invite enregistrée,
  confidentialité, banc, disjoncteur, budgets et trace. Les invites sont
  enregistrées : `rachelle` 2.0.0 et `rachelle_fusion` 1.0.0.

### Le bot apprend

Une réponse approfondie de solidité élevée sur une notion générale entre dans
la mémoire du bot : la bibliothèque de l'Atelier, rangée en « avis d'une IA »,
à vérifier comme toute source. Elle sert ensuite à Rachelle et à l'Atelier.

Rien n'est appris dans ces cas :

- une réponse sur l'état du bot ou sur une crypto (des chiffres qui changent) ;
- une réponse tirée de vos documents ;
- une réponse à une pièce jointe.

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
- **La réponse approfondie** porte sa solidité. Elle se termine par :
  - les sources numérotées, avec leurs liens ;
  - l'avis de chaque IA (retenue, écartée, non consultée) ;
  - les limites de la réponse.
- **📎** joint jusqu'à 5 fichiers. Ils sont rangés dans la bibliothèque de
  l'Atelier et lus sur ce PC.
- Route : `GET /api/assistant/job?id=…` (lecture seule). Une réponse
  approfondie est oubliée 30 minutes après la fin. Deux sont travaillées en
  même temps au plus, six au plus en attente, quinze minutes au plus chacune.
