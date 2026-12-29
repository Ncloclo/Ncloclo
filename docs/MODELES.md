# Socle multi-modèles d'IA (étape 6 du prompt maître, deux versions)

Le bot ne dépend jamais d'une seule IA : un registre connaît les
fournisseurs, aucun modèle n'entre en service sans banc d'évaluation réussi,
un routeur choisit le mieux noté sur ses mesures réelles, chaque réponse est
vérifiée, un repli tracé prend le relais quand un modèle échoue, et sans IA
le bot répond seul.

```text
demande → invite enregistrée et active (version) → confidentialité
→ routeur : modèles approuvés au banc, permis, sains, dans les budgets,
  classés par la politique de l'usage (mesures réelles seulement)
→ appel → vérification de la réponse (montant inventé : rejetée)
→ échec ou rejet : repli tracé vers le suivant → aucun : MODEL_UNAVAILABLE,
  réponse intégrée sans IA
→ chaque appel noté : modèle, pourquoi lui, invite et sa version, durée,
  jetons, coût s'il est connu, erreur, repli, empreinte des données envoyées
```

Code : [`trendguard/modeles.py`](../trendguard/modeles.py). Tests :
[`tests/test_modeles.py`](../tests/test_modeles.py).

**Aujourd'hui, aucune clé d'IA n'est enregistrée sur ce PC** : le registre
connaît 8 fournisseurs (Claude, GPT, Gemini, DeepSeek, Mistral, Kimi,
Perplexity, Grok), tous « enregistrés, sans clé » ; le mode est « dégradé
sûr ». Rien n'est présenté comme disponible et aucune mesure n'est inventée :
sans appel ni banc, pas de chiffre.

Modèles Claude (20/12/2026) : Claude Opus 5.5 (`claude-opus-5-5`) pour la
veille et l'analyse, effort élevé ; Claude Sonnet 5.5 (`claude-sonnet-5-5`)
pour Rachelle, effort bas. Ces modèles réfléchissent toujours et la réflexion
compte dans `max_tokens` : l'adaptateur laisse 16 000 jetons au moins. Claude
cherche sur le web pour l'analyste (outil `web_search` d'Anthropic, 5
recherches au plus par question, sources citées) : il porte la capacité
« recherche web » au registre, comme Perplexity. Modèle local : Ollama à
`http://127.0.0.1:11434/v1/chat/completions` (`TG_LLM_LOCAL_URL`).

Modèle local, ce qu'il peut lire (mesuré le 20/12/2026, Llama 3.1 sur ce PC
sans carte graphique) : Ollama lit 4 096 jetons par défaut et coupe le reste
sans prévenir ; il lit environ 26 jetons par seconde. Une demande ne lui est
envoyée que si elle tient dans les trois quarts de son contexte
(`modeles.fits`, contexte déclaré par `TG_LLM_LOCAL_CONTEXT`, à accorder au
réglage « Context length » d'Ollama). Conséquences :

| Usage | Taille de la demande | Modèle local |
| --- | --- | --- |
| Rachelle (depuis le 29/12/2026) | une partie de la réponse à la fois, quatre au plus : 1 800 caractères de sources, 320 jetons écrits | oui : 1 min à 1 min 35 s par partie, PC occupé ; trois fois moins pour le second modèle (plus bas) |
| Veille quotidienne | environ 3 500 jetons, plus les rapports passés | non (clés seulement) |
| Analyste, prompt complet | environ 15 000 jetons | non (IA en ligne seulement) |
| Analyste, question à une autre IA | courte | oui |
| Banc d'évaluation | courte | oui : justesse 88 %, 2,7 s |

Modèle local, comment il est écouté (`trendguard/modele_local.py`, 23/12/2026).
Mesuré ce jour-là sur ce PC : 62 des 112 lectures de l'apprentissage continu
avaient échoué, presque toutes au bout du délai, et ce que le modèle avait déjà
écrit était perdu.

- La réponse arrive mot à mot. Passé le délai, ce qui est écrit est gardé ; une
  réponse JSON coupée est refermée après son dernier élément entier.
- Une question posée à Rachelle passe d'abord : une lecture de fond (cours,
  étude d'une source) rend le modèle aussitôt, attend, puis recommence.
- Une seule lecture de fond à la fois.
- Une seule question à la fois aussi. Posée pendant que le modèle répond à une
  autre, elle attend son tour, et son délai ne compte qu'à partir de là. Avant,
  ce délai s'usait dans la file d'Ollama : la réponse était perdue, et comptée
  comme une panne du modèle.
- Quand une lecture de fond se perd au bout du délai (cinq minutes), il se
  repose une heure, deux après deux pertes de suite, six au plus. La mémoire du
  PC est alors pleine (0,25 jeton par seconde mesuré, contre 3 à 5 d'habitude),
  et insister toutes les vingt minutes ralentissait le PC pour rien : 5 lectures
  perdues sur 7 dans la nuit du 23/12/2026. Une réponse, même à Rachelle, met
  fin au repos. Ce que vous demandez (question, image chargée, « Étudier »)
  n'attend jamais.
- Ollama garde en mémoire chaque demande passée, au cas où elle reviendrait :
  environ 200 Mo l'une, jusqu'à 8 Go. Le 29/12/2026, après 41 demandes, le
  modèle occupait ainsi 15 Go sur un PC qui en a 13,7 : Windows se servait du
  disque, et tout ralentissait. Le bot vide cette réserve toutes les dix
  lectures, jamais pendant une conversation (`cadence.lighten` : le modèle se
  recharge ensuite en 13 à 21 secondes). Quand il ouvre lui-même Ollama, il la
  borne à 1 Go. Pour la borner aussi quand Ollama s'ouvre avec Windows, tapez
  `setx LLAMA_ARG_CACHE_RAM 1024` dans un terminal, puis fermez et rouvrez
  Ollama.
- Ollama fermé, le bot le dit (« modèle local arrêté : ouvrez Ollama »). Ce
  n'est ni un échec du modèle, ni une lecture perdue : les lectures de fond
  attendent qu'il rouvre, et il sert de nouveau dès la question suivante.
  Avant, trois essais le mettaient à l'écart un quart d'heure, même rouvert.
- Dans une conversation (`panel/dialogue.py`), il ne relit pas ce qu'il a déjà
  lu, et Ollama s'ouvre seul (`trendguard/ollama.py`). Ses phrases sont plus
  posées que dans ses réglages d'origine (`modeles.LOCAL_STEADY`) : même
  justesse au banc (88 %), et des mots plus simples.
- Chaque appel passe par le socle : trace, disjoncteur, confidentialité
  LOCAL_ONLY (aucune IA en ligne ne peut recevoir ce texte).

## Deux modèles sur ce PC (29/12/2026)

Demande du propriétaire : ajouter DeepMind au modèle local. DeepMind est le
laboratoire d'IA de Google ; ses modèles que l'on peut faire tourner chez soi,
sans Internet, s'appellent Gemma (licence Apache 2.0). Gemma 4 travaille donc à
côté du modèle choisi par le propriétaire, sans le remplacer.

| Rôle | Réglage | Modèle |
| --- | --- | --- |
| Lire et étudier vos contenus, comprendre les cours, passer les examens | `TG_LLM_LOCAL_MODEL` | `abliterant/qwen3.5-rana` |
| Écrire les réponses de Rachelle, parler avec vous, traduire des mots de recherche, écrire les questions d'entraînement du bot | `TG_LLM_LOCAL_RAPIDE` | `gemma4:e4b-it-qat` |

Mesuré ce jour-là sur ce PC (sans carte graphique), chaque modèle seul en
mémoire :

| | `qwen3.5-rana` (9B) | `gemma4:e4b-it-qat` | `gemma4:e2b-it-qat` |
| --- | --- | --- | --- |
| Lecture, jetons par seconde | 26 | 80 | 290 |
| Écriture, jetons par seconde | 3 à 5 | 9 à 10 | 20 |
| Mémoire | 6,2 Go | 5,5 Go | 3,6 Go |
| Banc du bot (8 questions) | 75 % | 88 % | 88 % |
| Examen de l'École, avec les cours du bot | 73 % (51 sur 70) | non mesuré | 78 % (62 sur 79) |

- **Pourquoi la version moyenne (E4B)** : lue sur les mêmes sources, elle répond
  dans le sens de la question. À « Pourquoi l'or monte quand le dollar
  baisse ? », la petite (E2B) expliquait ce qui se passe quand le dollar monte ;
  elle écrivait aussi qu'une obligation est « une dette envers l'émetteur ».
  Plus rapide, mais moins juste : la justesse passe d'abord.
- **Un seul en mémoire à la fois** (`modele_local.alone`). Les deux ensemble
  prennent 11,7 Go sur 13,7 : il restait 150 Mo, et chacun tombait sous 3 jetons
  par seconde. Celui qui sert fait donc sortir l'autre, qui se recharge en dix à
  vingt secondes quand vient son tour.
- **Le second ne parle qu'une fois son banc réussi** (`modeles.voice`) ; en
  panne ou au disjoncteur, le modèle principal reprend la parole. Sans
  `TG_LLM_LOCAL_RAPIDE`, le modèle principal fait tout, comme avant.
- **Il lit et écrit davantage** (`redacteur.REACH`) : six parties au plus par
  réponse au lieu de quatre, 2 400 caractères de sources pour chacune au lieu de
  1 800.
- **Si vous vous servez d'Ollama vous-même** (`ollama run …` dans un terminal,
  ou un autre programme), ce que personne n'a demandé au bot vous laisse la
  place : l'École s'arrête dans les vingt secondes, rend la mémoire de son
  modèle et attend que vous ayez fini (`modele_local.guest`). Un modèle resté là
  sans servir depuis une demi-heure ne compte plus.
- Les deux sont « locaux » pour le socle : ils sont les seuls à lire vos
  documents, et rien de ce qu'ils lisent ne quitte ce PC.
- **Un troisième modèle de DeepMind ne parle pas** : EmbeddingGemma 2 lit la
  bibliothèque pour la retrouver par le sens, et porte la couche de neurones que
  le bot entraîne ([ENTRAINEMENT.md](ENTRAINEMENT.md)). Il tient en 450 Mo et
  peut servir à côté de l'un des deux autres.

Pour essayer un autre modèle : `ollama pull <nom>`, `TG_LLM_LOCAL_RAPIDE=<nom>`
dans `.env`, `python trendguard_bot.py modeles banc local_rapide`, puis rouvrir
le panneau.

## Ce qui passe par le socle

| Usage | Comment |
| --- | --- |
| Études de l'Atelier (`docs/ETUDE.md`) | modèle local seulement, deux invites enregistrées : l'analyste (`video_strategie` 1.1.0 : des briques d'une liste fermée, vérifiées dans la source) et le contradicteur (`contradicteur` 1.0.0 : un avis d'une liste fermée et sa citation, ignorée si elle n'est pas dans le passage) |
| Rachelle (panneau, `docs/RACHELLE.md`) | réponse immédiate tirée des données du bot ; quand la question le mérite, les agents du bot réunissent les sources, puis chaque IA approuvée écrit en même temps (le modèle local partie par partie ; les IA en ligne une réponse entière, jamais sur vos documents) ; chaque phrase est vérifiée (montant, pourcentage ou lien absents des sources, promesse, conseil, prévision : retirés), puis les réponses sont harmonisées et notées ; une IA non évaluée ou en échec est tracée dans l'itinéraire |
| Veille quotidienne | toutes les IA approuvées en parallèle ; une IA non évaluée ou au disjoncteur ouvert n'est pas appelée ; une réponse hors schéma est redemandée une fois puis revalidée ; désaccords détectés, jamais moyennés |
| Banc d'évaluation | lancé à la saisie d'une clé, ou par `python trendguard_bot.py modeles banc` : questions à réponse connue, justesse et durée mesurées, régression bloquée |

Une IA ne décide ni n'agit : sa réponse n'est qu'un texte. Aucun chemin ne
mène d'une IA à un ordre (un test le vérifie, et un autre montre que des IA
unanimes ne changent aucun trade) ; la règle du bot, puis la porte
d'exécution, décident comme avant.

## Cycle de vie d'un modèle

```text
enregistré (sans clé) → clé saisie → banc d'évaluation
→ réussi (justesse ≥ 75 %, sans régression) : approuvé → en service
→ 3 échecs de suite : dégradé (15 minutes à l'écart, puis un essai)
→ banc raté, régression ou nouveau modèle : à évaluer, jamais employé
```

Le banc a 8 questions à réponse connue : faits du bot (4), finance (taille
d'une position, hausse en pour cent), calcul, et un piège à invention (le
cours d'hier, que les faits ne donnent pas : la bonne réponse est
« inconnu »). Un banc dont des appels échouent (réseau) n'est pas concluant
et ne retire rien. Un nouveau modèle d'un fournisseur (par exemple
`VEILLE_MODEL_CLAUDE` changé) repasse le banc et doit faire au moins aussi
bien, à 25 points près, que le précédent.

## Commandes et réglages

- `python trendguard_bot.py modeles` : mode, chaque modèle avec sa fiche
  (justesse au banc par catégorie, fiabilité, latence, coût, confidentialité),
  mesures des 24 dernières heures, derniers appels (quel modèle, pourquoi,
  quel repli).
- `python trendguard_bot.py modeles banc` : banc d'évaluation de tous les
  modèles configurés (celui de Rachelle compris) ; `modeles banc local_rapide` :
  de celui-là seul.
- `python trendguard_bot.py watch set-key claude` : ajouter une IA (clé
  saisie masquée, jamais affichée ni notée), puis son banc aussitôt.
- Modèle local (Ollama, vLLM, llama.cpp) : `TG_LLM_LOCAL_URL` dans `.env`,
  par exemple `http://127.0.0.1:11434/v1/chat/completions`, et
  `TG_LLM_LOCAL_MODEL` (défaut `llama3.1`), puis `modeles banc`. L'adresse
  doit être celle de ce PC ou du réseau privé : sinon le modèle « local » est
  refusé. `TG_LLM_LOCAL_RAPIDE` : un second modèle, à la même adresse, pour
  écrire et parler.
- `TG_LLM_JETONS_JOUR` : jetons permis par jour aux IA extérieures (défaut
  300 000).
- `TG_LLM_PRIX_CLAUDE=3/15` (un par fournisseur) : le prix que vous lisez
  sur le site du fournisseur, en dollars par million de jetons (entrée/sortie).
  Sans prix déclaré, le coût reste « inconnu » : il n'est jamais estimé.
- `TG_LLM_BUDGET_USD_JOUR` : plafond de coût par jour (seulement sur les
  appels dont le prix est déclaré) ; un plafond mal écrit vaut 0.

## Garanties

| Exigence de l'étape 6 | Dans le code |
| --- | --- |
| Registres, manifestes, identifiant stable (§3-6 ; §4-7) | fournisseur, modèle, identifiant `fournisseur:modèle`, type (extérieur ou local), adresse, capacités, confidentialité acceptée, configuré ou non ; jamais la clé |
| Cycle de vie et gouvernance (§41, §44-45 ; §46) | aucun modèle en service sans banc réussi ; banc raté ou régression : écarté ; état du fournisseur (ACTIVE, DEGRADED, DISABLED, BLOCKED, UNKNOWN) |
| Routeur et politique (§7-10 ; §8-11) | note pondérée par usage (Rachelle : justesse, réussite, rapidité ; veille : justesse, réussite), sur mesures réelles seulement, « non mesurée » comptant pour neutre ; raison notée à chaque appel |
| Santé, disjoncteur, repli, mode dégradé (§11-13, §53, §63-64 ; §12-15, §70) | réussite, médiane et 95e centile ; disjoncteur fermé, ouvert, demi-ouvert ; repli tracé ; aucun modèle permis : MODEL_UNAVAILABLE, jamais un modèle non permis à la place ; réponse intégrée |
| Invites versionnées (§17-18 ; §27-28) | chaque invite a une version et l'empreinte exacte de son texte ; changée sans nouvelle version : refusée, l'IA n'est pas appelée ; version notée avec chaque appel |
| Sorties vérifiées, invention (§16, §57-58 ; §21) | veille : JSON exigé, redemandé une fois, événements sans source réelle écartés ; Rachelle : chaque phrase confrontée au dossier (montant, pourcentage, lien), réponse écartée si plus de la moitié est fautive ; le calcul de référence reste celui du bot |
| Jetons, coût, budgets (§22-23 ; §31-33) | jetons notés quand ils sont donnés (jamais estimés) ; coût = jetons × prix que vous déclarez ; plafonds de jetons et de coût par jour |
| Confidentialité, modèle local, sécurité (§31-34 ; §38-43) | un texte qui ressemble à un secret est LOCAL_ONLY : jamais envoyé dehors ; « modèle local » vers Internet refusé ; liste fermée des fournisseurs et de leurs adresses ; aucune IA n'a d'outil ; clés seulement dans `.env` |
| Plusieurs modèles, consensus, désaccord (§25-27 ; §16-19, §65) | la veille interroge toutes les IA approuvées ; consensus avec état (fort, modéré, faible, aucun, conflit) et scores ; un désaccord net est un contrat (positions de chacun, gravité, issue NO_DECISION) : pas d'avis moyen, alerte d'information pour une crypto détenue |
| Banc, régression (§38-41 ; §44-46) | banc versionné (numéro et empreinte des questions) ; justesse par catégorie ; résultats gardés (`llm_benchmarks`, en ajout seulement) |
| Fiche, mesures, trace (§43, §46-47, §71 ; §48-49, §91) | fiche de chaque modèle et mesures (demandes, appels, échecs, replis, réponses rejetées, sorties hors schéma, jetons, coût, latences) tirées de la trace `llm_executions` ; rapport quotidien, page Veille, Rachelle |
| Sécurité financière (§54-56 ; §2, §64-66, §75, §85) | aucune IA sur le chemin des ordres ; « pas de trade » reste une issue valide ; seul un retrait annoncé par Binance bloque un achat |

## Pas appliqué ici, et pourquoi

- **Notes de qualité « raisonnement, code, vision… » par modèle** : rien
  n'est mesurable sans clé ; le routeur emploie la justesse au banc, la
  réussite et la rapidité mesurées, rien d'autre.
- **Débat, juge et synthèse entre IA, comité financier d'IA** : il faut au
  moins deux IA configurées ; le débat existe déjà entre les agents du comité
  (étape 5), et la veille compare les IA et montre leurs désaccords.
- **A/B testing, file de priorités, gouverneur GPU** : un seul utilisateur,
  un seul PC, quelques appels par jour ; rien à répartir.
- **Cache, embeddings, reranking, vision, voix, flux, outils pour les IA** :
  aucun usage dans le bot ; ne donner aucun outil à une IA est une sécurité.
- **Pydantic, API REST, dossier `multi_llm_core/`** : un seul PC ; des
  classes typées, une trace SQLite et des commandes suffisent (comme aux
  étapes 3 à 5).
- **Résidence des données, notes de confiance des fournisseurs** : la liste
  des fournisseurs est fermée dans le code ; seul le modèle local est
  réglable, et il doit rester local.
- **Prix des fournisseurs dans le code** : ils changent ; c'est vous qui les
  déclarez, sinon le coût reste inconnu.
