# Pourquoi un marché bouge

Le 29/12/2026, à la question « Pourquoi l'or monte quand les taux baissent ? »,
Rachelle citait des phrases sur l'or et des phrases sur les taux, sans jamais
donner la raison. Des phrases qui nomment deux choses ne disent pas ce qui les
relie. Le bot connaît désormais ces raisons, les donne d'abord, et montre où les
vérifier et ce que les cours en disent.

## Ce que vous pouvez demander

| Question | Ce que Rachelle répond |
| --- | --- |
| « Pourquoi l'or monte quand les taux baissent ? » | la raison qui relie les deux, puis quand elle ne tient pas |
| « Pourquoi l'or baisse quand les taux baissent ? » | que c'est d'habitude l'inverse, et ce qui peut l'expliquer |
| « Qu'est-ce qui fait bouger le pétrole ? » | ses causes connues, de la plus forte à la plus faible, et ce qu'elles ont fait ces six dernières semaines |
| « Quel est l'effet d'un dollar fort ? » | ce qu'il change aux autres marchés |
| « Pourquoi l'or monte quand la bourse baisse ? » | la cause commune (la peur), quand l'un ne fait pas bouger l'autre |
| « Pourquoi Nvidia baisse quand les taux montent ? » | ce qui vaut pour les actions, et ce que montre le cours de Nvidia |
| « Pourquoi le yen monte quand le café baisse ? » | qu'elle ne connaît aucune raison, et ce qu'en montrent les cours |

Toutes les valeurs suivies se nomment : cryptos, devises, matières premières,
indices, actions, obligations. En français et en anglais.

## Ce que contient une réponse

1. **La raison**, en une phrase : « En général, quand les taux d'intérêt
   baissent, l'or monte. » Elle commence par « En théorie » quand les cours ne
   la
   montrent pas, ou quand trop peu de cas l'ont montrée.
2. **Pourquoi**, puis **quand cela ne tient pas**.
3. **Ce que disent les cours** : les variations d'une semaine à l'autre, en
   2018-2022 puis depuis 2023, vont-elles ensemble ou en sens contraire ?
4. **Ces six dernières semaines** : ce que chacune des deux a fait, et si cette
   raison joue en ce moment.
5. **Où le vérifier** : une phrase exacte d'une source sûre, traduite et dite
   traduite, avec son lien. Quand aucune page ne le dit assez clairement, c'est
   écrit.

Une réponse approfondie s'ouvre sur la même raison. L'enquête du bot apporte
ensuite d'autres sources, mais seules celles qui disent la même chose la
vérifient. Le modèle local ne réécrit pas une raison connue : la réponse arrive
en 13 secondes au lieu de 221, et reste exacte (mesuré le 30/12/2026).

La solidité d'une telle réponse est « élevée » si une source sûre dit la même
chose et si les cours ne la démentent pas ; « moyenne » sinon ; « faible » quand
aucune raison ne relie les deux.

## Ce que les cours montrent

Le bot connaît 78 raisons, relues une à une. Il en a retrouvé 70 dans une source
sûre (Wikipédia, Réserve fédérale de Chicago, Banque des règlements
internationaux, Fonds monétaire international). Vingt-quatre se mesurent avec
les
cours qu'il garde ; les autres parlent de choses sans cours (une guerre, une
sécheresse, le chômage).

| Ce que montrent les cours depuis 2018 | Raisons | Exemples (corrélation 2018-2022, puis depuis 2023) |
| --- | --- | --- |
| nettement | 9 | taux et obligations (−0,91 puis −0,94), dollar et or (−0,53 puis −0,35), peur et actions (−0,71 puis −0,82), bitcoin et autres cryptos (0,76 puis 0,81) |
| un peu | 5 | taux et or (−0,30 puis −0,18), Nasdaq et bitcoin (0,20 puis 0,25) |
| presque pas | 10 | taux et actions (0,07 puis 0,02), peur et or (−0,14 puis −0,10), dollar et pétrole (−0,14 puis 0,15) |

Une raison connue de tous peut donc ne presque rien expliquer d'une semaine à
l'autre. C'est pourquoi la réponse le dit, et pourquoi le bot n'achète ni ne
vend
jamais sur une de ces raisons.

## Ce que le bot n'en fait pas

- **Jamais une prévision** : plusieurs causes jouent toujours à la fois. Chaque
  réponse le rappelle.
- **Jamais un conseil, jamais la règle de trading** : ces raisons servent à
  comprendre.
- **Jamais une raison inventée** : sans raison connue, Rachelle le dit. Une
  corrélation sans raison est signalée comme telle.

## Dans le code

| Module (`trendguard/`) | Son rôle |
| --- | --- |
| `mecanismes.py` | lire la question : la cause, l'effet, leur sens ; trouver la raison |
| `mecanismes_liens.py` | les 78 raisons, avec ce qui les rompt |
| `mecanismes_mots.py` | les mots qui nomment chaque chose, en français et en anglais |
| `mecanismes_valeurs.py` | les valeurs suivies que nomme la question |
| `mecanismes_mesure.py` | ce que les cours en disent, sans aucune requête |
| `mecanismes_preuves.py` | la phrase exacte d'une source sûre pour chaque raison |
| `mecanismes_texte.py` | la réponse, écrite |

`panel/rachelle_pourquoi.py` la fait dire à Rachelle ; `panel/composition.py` et
`panel/relecture.py` l'emploient dans une réponse approfondie.

Tests : `tests/test_mecanismes.py`, avec 188 questions types dans
`tests/pourquoi_questions.txt`, et `tests/test_rachelle_pourquoi.py`.

## Ajouter une raison

1. Écrire le lien dans `mecanismes_liens.py` : la cause, l'effet, le sens, la
   raison et ce qui la rompt, en français et en anglais. Une cause nouvelle
   reçoit ses mots dans `mecanismes_mots.py`.
2. Chercher une source sûre qui le dit, et recopier sa phrase **mot pour mot**
   dans `mecanismes_preuves.py`, avec sa traduction. Une phrase qui nomme la
   cause
   et l'effet sans les relier ne prouve rien. Sans source, ne rien mettre : la
   réponse le dira.
3. Ajouter deux ou trois questions à `tests/pourquoi_questions.txt`.
