# L'entraînement : le bot apprend à retrouver ce qu'il sait

Demandes du propriétaire : que le bot soit « un modèle à entraîner », en
apprentissage constant (24/12/2026), et que l'on ajoute « le deep mind au modèle
local » (29/12/2026). Google DeepMind sert ici deux fois : par un réseau de
neurones ouvert, EmbeddingGemma 2, et par sa méthode pour apprendre de ses
propres productions. Page Atelier du panneau, carte « L'entraînement du bot ».

## En bref

- **Un réseau de DeepMind lit toute la bibliothèque sur ce PC** et la retrouve
  par le sens : une question écrite avec d'autres mots, ou dans une autre
  langue, tombe quand même sur le bon passage.
- **Une couche de neurones s'entraîne par-dessus**, avec les cours de l'École,
  et avec les questions que le modèle local écrit quand elles l'améliorent.
  C'est un vrai entraînement : trois cent mille nombres ajustés par descente de
  gradient.
- **Elle n'est gardée que si elle fait mieux** que le réseau seul, sur des
  sujets qu'elle n'a jamais vus. Un clic ramène à l'origine.
- **La règle de trading n'est pas concernée** : ce que le bot apprend ici
  l'aide à comprendre et à répondre, pas à décider d'un achat.

## Ce qui s'entraîne, et ce qui ne le peut pas ici

| Réseau | Taille | Sur ce PC |
| --- | --- | --- |
| Modèle choisi par le propriétaire (`qwen3.5-rana`) | 9 milliards de nombres | lit et écrit ; ses nombres ne s'ajustent pas ici |
| Gemma 4, de DeepMind | 7,5 milliards | lit et écrit ; ses nombres ne s'ajustent pas ici |
| EmbeddingGemma 2, de DeepMind | 270 millions | lit ; ses nombres ne s'ajustent pas ici |
| La couche du bot (`trendguard/couche.py`) | 300 000 | **s'entraîne**, en une minute environ |

Ajuster les nombres d'un modèle de plusieurs milliards demande une carte
graphique et beaucoup plus de mémoire que ce PC. Les deux grands modèles
progressent autrement : le bot leur donne de meilleures notes à lire, et la
couche entraînée sert à les choisir.

## Un pas après l'autre

L'École appelle l'entraîneur à chaque pas (`trendguard/entrainement.py`), et
s'arrête dès qu'une question arrive.

1. **Lire** : les phrases des cours, puis toute la bibliothèque, deviennent
   des nombres (768 par texte). Les cours et vos leçons d'abord.
2. **Produire** : devant une phrase d'un cours, le modèle local écrit trois
   questions qu'une personne qui débute poserait (`trendguard/exercices.py`).
3. **Contrôler** : une question mal écrite est jetée ; une question qui ne
   ramène pas à son sujet aussi.
4. **S'entraîner** : la couche rapproche chaque question des phrases qui y
   répondent, et l'éloigne des autres. Trois couches parties de tirages
   différents, dont on garde la moyenne : le résultat doit moins à la chance.
   Le bot essaie deux leçons : les questions des cours seules, puis celles du
   modèle local en plus.
5. **Juger** : en cinq parts, sujet par sujet, chaque question est posée à une
   couche qui n'a jamais vu son sujet.
6. **Garder la meilleure des deux, ou aucune**, et recommencer : un jour plus
   tard avec un dixième de questions en plus, ou une semaine plus tard si les
   cours ont changé. À égalité, les cours seuls.

Produire, contrôler, ne garder que le juste, s'entraîner dessus, recommencer :
c'est la méthode publiée par DeepMind sous le nom de
[ReST](https://arxiv.org/abs/2308.08998).

## Ce que cela change

- **La bibliothèque** (Atelier, Rachelle, Conseiller) se cherche par le sens
  d'abord, par les mots ensuite. La recherche de l'Atelier dit, pour chaque
  passage, comment il a été trouvé.
- **Le sujet d'une question** est reconnu même quand elle ne le nomme pas : il
  faut que les trois phrases les plus proches viennent du même cours. Rachelle
  n'emploie cette piste que si la question ne nomme rien, et ne parle ni du bot
  ni de vous.
- **Les examens de l'École** : le bot répond par le sens de ses cours.
- **« Je ne sais pas » reste une réponse** : en dessous d'une proximité de 0,70,
  aucun passage n'est cité.

## De quoi il a le droit d'apprendre

| Source | Pour s'entraîner |
| --- | --- |
| Wikipédia, résumés d'arXiv | oui : leurs licences le permettent |
| Questions écrites par le modèle local de ce PC | oui |
| Vos documents, vidéos, vocaux et leçons | non : ils se cherchent par le sens, sur ce PC, sans servir à l'entraînement |
| Mastodon, Stack Exchange, YouTube, extraits des moteurs, revues | non : leurs règles ou leurs droits l'interdisent, ou ne le disent pas |
| Réponses des IA en ligne | non |
| Phrases mises de côté pour les examens | non : elles serviraient à tricher |

## Mesures du 29/12/2026

Sur les cours de ce jour-là : 53 sujets, 1 488 phrases dont 1 141 permises.
Toutes les questions portent sur des sujets jamais vus à l'entraînement.

| Épreuve | Réseau seul | Avec la couche |
| --- | --- | --- |
| Questions de débutant écrites à la main, bon sujet en tête | 30 sur 50 | 32 sur 50 |
| Questions des cours, bonne phrase en tête | 83 sur 249 | 108 sur 249 |
| Phrases d'examen, le bon sujet parmi quatre | 79 sur 96 | 82 sur 96 |
| Ensemble | 192 sur 395 | 222 sur 395 |

Sur 1 911 vrais passages de la bibliothèque et 45 questions de débutant :

| Recherche | Bon passage en tête | Bon passage dans les cinq premiers |
| --- | --- | --- |
| Par les mots, comme avant | 10 | 21 |
| Par le sens | 22 | 26 |
| Par le sens, puis par les mots (retenu) | 24 | 29 |

Les questions écrites par Gemma ont été essayées sur les mêmes cours : 443
questions sur 154 phrases, un quart des phrases qui en attendent. Trois séries
de tirages ; le nombre de questions de l'épreuve est entre parenthèses.

| Leçon | Débutant (50) | Cours (249) | Examen (96) | Ensemble (395) |
| --- | --- | --- | --- | --- |
| Aucune : le réseau seul | 30 | 83 | 79 | 192 |
| Les cours seuls | 32 | 108 | 82 à 83 | 222 à 223 |
| Les cours et les questions de Gemma | 33 à 34 | 103 à 106 | 81 | 217 à 221 |

Elles aident un peu les questions de débutant et coûtent davantage ailleurs. Le
bot n'en fait donc pas une règle : il essaie les deux leçons à chaque
entraînement, garde la meilleure, et la carte de l'Atelier dit laquelle.

- **Hors sujet** : sur quinze questions sans rapport avec la finance (« Qui est
  le président de la France ? »), aucune ne reçoit de passage.
- **Examens** : 82 à 85 % par le sens, contre 54 % par les mots. Au hasard :
  25 %.
- **Sujet deviné** : dit pour 18 questions de débutant sur 50, juste les 18
  fois. Pour les autres, le bot se tait plutôt que de se tromper.
- **Essayé et refusé** : apprendre d'une phrase dont le nom du sujet est caché.
  Six tirages sur six faisaient perdre trois à huit questions de débutant.

Cinquante questions, c'est peu : deux réponses d'écart ne prouvent rien à elles
seules. C'est l'ensemble des trois épreuves qui décide, et le journal de la
carte garde chaque résultat, bon ou mauvais.

## Installer le réseau

Il ne vient pas avec le bot : 346 Mo, téléchargés une fois depuis
[Hugging Face](https://huggingface.co/onnx-community/embeddinggemma-2-ONNX)
(licence Apache 2.0), à une version fixée, empreinte vérifiée. Bouton
« Installer » de la carte, ou :

```powershell
.venv\Scripts\python trendguard_bot.py entrainement installer
```

Il demande les outils de lecture de l'Atelier
(`.venv\Scripts\python -m pip install -r requirements-atelier.txt`). Sans lui,
le bot cherche par les mots, comme avant.

## Dans le terminal

```powershell
.venv\Scripts\python trendguard_bot.py entrainement              # où il en est
.venv\Scripts\python trendguard_bot.py entrainement apprendre    # un pas, maintenant
.venv\Scripts\python trendguard_bot.py entrainement chercher "Qui passe mes ordres ?"
.venv\Scripts\python trendguard_bot.py entrainement origine      # le réseau de DeepMind seul
.venv\Scripts\python trendguard_bot.py entrainement reprendre    # la couche entraînée
```

`TG_ATELIER_ENTRAINEMENT=false` dans `.env` arrête l'entraînement et la
recherche par le sens.

## Ce que cela coûte au PC

- Environ 450 Mo de mémoire quand le réseau lit, rendus après trois minutes sans
  lecture. S'il reste moins de 0,8 Go libres, il attend.
- Lire la bibliothèque une première fois prend quelques heures, par pas d'une
  minute. Ensuite, seul le nouveau est lu.
- Vos textes ne quittent jamais le PC. Leurs nombres sont gardés à côté d'eux
  (`data_atelier/sens/`) et effacés avec eux.

## Limites

- Retrouver le bon passage n'est pas avoir raison : un cours vaut ce que valent
  ses sources.
- La couche apprend ce que les cours contiennent. Sur un sujet jamais étudié,
  elle n'apporte presque rien.
- Une technique d'achat ou de vente ne se juge pas ici, mais par son rejeu sur
  les cours passés, puis en argent fictif ([ETUDE.md](ETUDE.md)).

Code : `trendguard/sens.py` (le réseau), `vecteurs.py` (la bibliothèque par le
sens), `couche.py` (la couche et sa descente de gradient), `exercices.py`,
`epreuve.py` et `banc_sens.py` (le jugement), `entrainement.py`, qui les
enchaîne. Panneau : `static/js/entrainement.js`.
