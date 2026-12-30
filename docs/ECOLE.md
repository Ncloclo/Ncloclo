# L'École : comment le bot apprend, sans arrêt

Demande du propriétaire (24/12/2026) : que le bot et le modèle local soient « en
apprentissage constant et continu », qu'ils deviennent experts en trading, en
finance et dans les six sections, et que des agents d'identification, d'analyse,
de contrôle, de validation et de conseil étudient chaque vidéo, vocal, image ou
document donné. En service depuis le 29/12/2026. Page Atelier du panneau :
cartes « L'École du bot » et « Vos contenus ».

## En bref

- **Huit matières au même titre** : Trading, Finance, Cryptos, Devises, Matières
  premières, Indices, Actions, Obligations. La moins avancée passe d'abord.
- **Un sujet, une enquête** : le bot se pose ses questions, interroge toutes ses
  sources en même temps, garde les phrases qui répondent, avec leur source.
  C'est un cours.
- **Un examen par matière et par semaine**, sur des phrases que ni le bot ni le
  modèle local n'ont lues. Les erreurs entrent dans les cours.
- **Vos contenus passent devant cinq agents**, et leur parcours se lit d'un
  clic.
- **Rien ne change la règle de trading ni le code sans vous.** Une technique qui
  réussit tout, un sujet à ajouter, une consigne sans suite : ce sont des
  propositions du Conseiller.

## Ce que veut dire « apprendre » ici

Trois choses différentes, à ne pas confondre :

| | L'École (ici) | L'entraînement ([ENTRAINEMENT.md](ENTRAINEMENT.md)) | Un grand modèle |
| --- | --- | --- | --- |
| Ce qui grandit | la bibliothèque, les cours, les exercices | une couche de neurones, 300 000 nombres | des milliards de nombres |
| Ce que ça donne | le bot sait plus de choses | le bot retrouve mieux ce qu'il sait | — |
| Quand | sans arrêt, tant que le panneau est ouvert | à chaque pas de l'École | impossible sur ce PC, sans carte graphique |

À l'École, le bot range, relie, révise et se fait contrôler. Il ne réécrit pas
ce qu'il lit : chaque phrase d'un cours est citée telle quelle, avec son
numéro de source. Le modèle local lit mieux parce que le bot lui prête de
meilleures notes.

## Le programme

`trendguard/programme.py` tient 343 sujets, relus un à un, répartis en huit
matières et trois niveaux (Licence, Master, Doctorat). S'y ajoutent :

- **Spécialités** : un sujet par valeur suivie (une crypto, une devise, une
  action…), sauf celles que le programme étudie déjà ;
- **Approfondissements** : les notions que le bot découvre dans ses cours, 1 000
  au plus.

L'ordre (`trendguard/cursus.py`) : la matière la moins avancée, à son niveau le
plus bas. Un tour sur deux va à un sujet que nomment vos contenus, pour que le
bot ait de quoi les contrôler. Un cours est relu tous les 90 jours ; un sujet
resté sans source revient dès le lendemain, puis deux fois plus tard à chaque
essai vain.

Pourquoi ce changement : avec l'ancien programme (71 sujets), 44 des 100
premiers cours portaient sur le risque et 5 sur les cryptos.

Un cours écrit avec une règle d'avant est refait à son tour. Depuis le
29/12/2026, une phrase doit répondre à la question, et non plus seulement en
reprendre les mots ; en attendant, un ancien cours ne sert que par ses phrases
qui répondent encore.

## Un cours

1. **Enquête** (`docs/RECHERCHE_APPROFONDIE.md`) : ce que c'est, comment ça
   marche, à quoi ça sert, ses limites et ses risques, ce que disent les études,
   ce qu'en disent ceux qui s'en servent. Pour une valeur : ce qui fait bouger
   son cours, en plus.
2. **Rangement** (`trendguard/cours.py`) : huit phrases au plus par question,
   leurs sources, et les questions restées ouvertes. Une question à laquelle
   deux sources indépendantes répondent est dite « recoupée ».
3. **Phrases mises de côté** pour l'examen : elles ne sont ni dans le cours, ni
   dans la bibliothèque, ni dans les exercices.
4. **Compréhension** par le modèle local, puis **exercices** à 1, 2, 4, 8 et 16
   jours.

Ce qui ne va jamais dans un cours : l'actualité, qui vieillit en quelques jours,
et les textes de YouTube, effacés après 30 jours selon ses règles.

## Les examens

Une question est une phrase jamais lue, le nom de son sujet caché ; il faut le
retrouver parmi quatre sujets de la même matière. Trois candidats :

| Candidat | Ce qu'il a |
| --- | --- |
| Le bot | ses cours, qu'il retrouve par le sens (par les mots si le réseau n'est pas installé), sans IA qui écrit |
| Le modèle local seul | ce qu'il sait déjà |
| Le modèle local avec les notes du bot | les passages que le bot retrouve |

Répondre au hasard donne une bonne réponse sur quatre : une note se lit par
rapport à cela. L'écart entre les deux derniers dit ce que les études du bot
apportent au modèle.

Un niveau est validé quand 90 % de ses sujets sont étudiés et que le bot a
réussi 70 % des questions de ce niveau, sur cinq au moins. « Doctorat validé »
veut dire cela, et rien de plus : ce n'est ni un diplôme, ni une promesse de
gain.

## La cadence

| Situation | Rythme |
| --- | --- |
| Sur secteur, personne au clavier depuis 5 minutes | un pas après l'autre, une minute entre deux |
| Sur secteur, quelqu'un travaille | autant de repos que de travail, cinq minutes au moins |
| Sur batterie | un pas toutes les vingt minutes |

Un pas est un cycle d'apprentissage ou une étude de vos fichiers, chacun son
tour. Une question à Rachelle passe toujours d'abord. Quand la mémoire du PC est
pleine, le modèle local se repose et le bot continue sans lui. Si vous vous
servez d'Ollama vous-même (`ollama run …`, ou un autre programme), l'École
s'arrête dans les vingt secondes, rend la mémoire de son modèle, et ne le
reprend que lorsque vous avez fini.

Plafonds du jour : 60 cours, 1 000 lectures de Wikipédia et d'arXiv, à la
cadence que ces sites demandent ; les autres sources ont chacune le leur
(`trendguard/toile.py`).

## Vos contenus : cinq agents

| Agent | Ce qu'il fait |
| --- | --- |
| Identification | ce que c'est, par des signes que vous pouvez relire ; le modèle local donne son avis ; votre correction l'emporte |
| Analyse | qui l'a compris, ses notions, et les règles lues dedans si c'est une technique |
| Contrôle | ce que des sources indépendantes confirment ou contredisent, mots exacts à l'appui |
| Validation | les exercices réussis, et l'épreuve de la technique sur les données du bot |
| Conseil | ce que le bot en fait, et ce qui dépend de vous |

Le chemin dépend de la nature du contenu :

| Nature | Chemin |
| --- | --- |
| Technique de trading | treize agents (`docs/ETUDE.md`), rejeu, huit épreuves ; proposée seulement si elle fait mieux que la règle |
| Cours | compris, contrôlé, exercé ; ses notions élargissent le programme |
| Consignes de construction (un « prompt », un cahier des charges) | comparées à ce que le bot fait déjà ; jamais appliquées seules |
| Actualité | gardée et citée ; non apprise |
| Tableau de données | gardé et consultable |
| Autre sujet | gardé pour vos questions ; rien n'est cherché sur le web |

Le bot s'est trompé ? La liste « Ce que c'est », dans le parcours, le corrige.

## Ce qui change après votre validation

Le Conseiller (`docs/CONSEILLER.md`) reçoit de l'École trois sortes de
propositions :

- **un sujet découvert et bien étudié** : le bouton « Appliquer » ajoute une
  ligne à `trendguard/programme.py`, contrôlée, gardée par un commit et
  annulable ;
- **des consignes sans suite connue** : celles qu'aucun document du bot ne dit
  suivre. Rien n'est construit seul ;
- **une technique ou une idée qui réussit toutes les épreuves** : une étude
  reproductible, puis votre accord.

## Ce qui quitte ce PC

- Vers les sites publics : le nom d'un sujet et quelques mots de recherche.
  Jamais votre question entière, vos documents, votre nom.
- Vers une IA en ligne, si vous en activez une : les sujets seulement, dans la
  limite d'un dollar par jour.
- Vos contenus sont lus, compris et contrôlés ici. Le contrôle se fait avec les
  cours et les pages publiques déjà gardés : il n'envoie rien.

## Mesures du 28/12/2026

- **Identification**, sur 87 contenus : 19 à 107 mots de consigne pour mille
  mots dans les consignes, 4 au plus ailleurs ; 8 à 39 mots des marchés pour
  mille dans les vidéos de trading, 0,5 au plus dans les livres sur autre chose.
- **Contrôle** par le modèle local, douze affirmations face à neuf cours : les
  deux fausses dont les cours parlaient sont contredites, cinq des neuf justes
  confirmées, aucune confirmée à tort. 67 à 82 secondes pour six affirmations.
- **Parcours** des 87 contenus : 0,12 seconde.

Ce sont de petits essais : ils disent que la méthode tient debout, pas qu'elle
ne se trompe jamais.

## Limites

- Un cours vaut ce que valent ses sources : Wikipédia, des résumés d'articles,
  des forums. Il est « à vérifier ».
- Une affirmation « absente » des sources n'est ni vraie, ni fausse.
- Une question à choix multiple mesure la reconnaissance d'un sujet, pas la
  capacité à gagner de l'argent.
- Sans Ollama, le bot étudie et passe ses examens seul ; le modèle local n'est
  pas noté.

## Dans le terminal

```powershell
.venv\Scripts\python trendguard_bot.py atelier apprendre     # un cycle, maintenant
.venv\Scripts\python trendguard_bot.py atelier continu       # la même cadence que le panneau, jusqu'à Ctrl+C
.venv\Scripts\python trendguard_bot.py atelier progres       # où en sont les études
```

Code : `trendguard/programme.py` (les sujets), `cursus.py` (l'ordre),
`enquete.py`, `enquete_questions.py`, `enquete_lecture.py` et
`enquete_sources.py` (la recherche), `cours.py`, `examens.py`, `cadence.py` (le
rythme), `identification.py`, `recoupement.py` (le contrôle), `parcours.py`, et
`assimilation.py`, qui les enchaîne. Panneau : `static/js/ecole.js` et
`contenus.js`.
