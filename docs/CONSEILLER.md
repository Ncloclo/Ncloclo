# Conseiller : réponses approfondies, auto-diagnostic, propositions

Demande du propriétaire (20/12/2026) : que le bot participe à son
amélioration, réponde en profondeur, pose ses questions, fasse des
suggestions et des recommandations, se diagnostique, cherche sur le web,
interroge les autres IA et sa mémoire, puis harmonise le tout en une réponse
finale enrichie. Code : `panel/conseiller.py` ; carte « Conseiller » de la
page Atelier.

Choix du propriétaire, le même jour :

- **Vous validez.** Le bot ne change jamais son code seul. Il diagnostique,
  explique et propose ; « Appliquer » passe par l'éditeur protégé (contrôles
  Ruff et tests du module, un commit, annulable ; fichiers qui gardent
  l'argent réel en lecture seule ; ouvert sur ce PC seulement).
- **La question seule** part vers les IA en ligne : ni vos documents, ni vos
  leçons, ni ses synthèses.

## Réponse approfondie

1. **Mémoire**, sur ce PC : vos leçons, vos documents, ce que le bot a appris
   (bibliothèque de l'Atelier) et ce qu'il sait de son propre état (la même
   base que Rachelle). Un passage n'est cité que s'il parle du sujet, en
   commençant par la phrase qui répond (la règle de Rachelle,
   `docs/RACHELLE.md`).
2. **Web** : Wikipédia (français puis anglais, par le lien entre les langues)
   et arXiv, sur le sujet de la question. Seules les pages qui en parlent sont
   gardées (la même règle) ; un site qui ne répond pas est nommé.
3. **Autres IA** : chaque IA en ligne dont la clé et le prix sont déclarés
   (`TG_LLM_PRIX_CLAUDE=4/20`) reçoit la question ; Claude cherche aussi sur
   le web. Le budget du jour est partagé avec l'apprentissage continu
   (`TG_ATELIER_BUDGET_USD_JOUR`, 1 $ par défaut).
4. **Harmonisation** : le modèle local (Ollama) fond le tout en une réponse
   structurée, avec ses questions et ses recommandations ; votre mémoire ne
   va qu'à lui. Sans modèle local, le bot garde les phrases sur lesquelles
   les IA s'accordent (chaque phrase doit être reprise par les autres).
5. **Réponse finale**, en sections : « Réponse », « Ce que dit ma mémoire »,
   « Sur le web (à vérifier) », « Avis des autres IA (à vérifier) », avec
   leur taux d'accord, puis « Mes questions pour vous » et
   « Recommandations ». La réponse est gardée dans la bibliothèque.

Sans IA en ligne ni modèle local, la réponse vient de la mémoire et du web.

## Les questions du bot

Le bot vous pose des questions : après une réponse approfondie (ce qui lui
manque pour mieux répondre) ou après son diagnostic (modèle local, IA en
ligne, clé YouTube). Votre réponse devient une leçon : il la redonnera.

## Auto-diagnostic

Une fois par jour quand le panneau est ouvert, ou sur « Diagnostiquer
maintenant » :

| Constat | Ce que le bot propose |
| --- | --- |
| Ruff | correction sûre préparée par Ruff, à appliquer d'un clic ; sinon, à la main |
| Échec silencieux (`except` sans motif) | écrire le motif ou noter l'erreur |
| Frontière critique (chaîne des ordres réels) | à examiner ; rien n'est préparé |
| Adresse Internet non déclarée | la déclarer dans `cyber.ALLOWLIST` ou la retirer |
| Fichiers à relire | la raison de chacun (outil à installer, Ollama à ouvrir), puis « Relire » dans l'Atelier |
| Réussite aux exercices sous 60 % | leçons ou documents plus précis |
| Fichiers modifiés hors commit | les garder par un commit ou les annuler |
| Contrôle impossible (Ruff ou git sans réponse) | dit « non vérifié », jamais « aucune remarque » |
| Un sujet découvert et bien étudié à l'École | l'ajouter au programme (`trendguard/programme.py`) : « Appliquer » écrit la ligne, contrôlée et annulable |
| Des consignes qu'aucun document du bot ne dit suivre | la liste de leurs étapes ; rien n'est construit seul ([ECOLE.md](ECOLE.md)) |

Une proposition écartée ne revient pas tant que le constat ne change pas.

## Stratégies et idées de vos sources

Une stratégie, ou une seule de ses idées greffée sur la règle du bot, qui
réussit toutes les épreuves d'une étude (`docs/ETUDE.md`) devient une
proposition « stratégie » : son verdict, ses règles, la commande qui refait la
mesure (`python -m research.greffes --idee …`) et ce qu'il reste à faire (une
étude reproductible, jugée hors échantillon, puis votre accord). Elle n'a pas
de bouton « Appliquer » : le bot refuse de l'appliquer d'un clic. Une idée qui
ne passe plus, parce que la marge exigée a monté, est retirée. Les 20 dernières
sont gardées ; une proposition écartée le reste quand la même étude est
refaite.

## Ce qui ne change pas

- La règle de trading et ses paramètres gelés : une idée passe par une étude
  reproductible (`research/`), jugée hors échantillon.
- Les verrous du réel, et les fichiers qui gardent l'argent réel : lecture
  seule, même pour une proposition validée.
- Ce n'est pas un réentraînement de modèle : le bot range, relie et révise.
