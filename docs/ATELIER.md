# Atelier : apprendre au bot, modifier son code

Page « Atelier » du panneau (menu Réglages et outils ; ou Réglages ▸ « Ouvrir
l'Atelier »), et commande `atelier` dans le terminal. Tout se passe sur ce PC,
sans IA en ligne.

## Ce que vous pouvez lui donner

| Famille | Formats | Lu par |
| --- | --- | --- |
| Textes | .txt, .md, .csv, .json, .srt, code… | tel quel |
| Documents | Word (.docx), Excel (.xlsx), PowerPoint (.pptx, notes comprises), OpenDocument, livres EPUB | leur archive, sans bibliothèque |
| PDF | .pdf | pypdf (page par page) ; les pages scannées par RapidOCR (150 au plus, environ 20 s chacune) |
| Pages web | .html | texte gardé, scripts retirés |
| Images | .png, .jpg, .webp… | RapidOCR (le texte de l'image) ; modèle de vision d'Ollama (description), si configuré |
| Audio | .mp3, .wav, .m4a, .ogg… | Whisper (`small`), horodaté |
| Vidéo | .mp4, .mkv, .mov, .webm… | FFmpeg extrait le son, puis Whisper |

Jusqu'à 2 Go par fichier. Un fichier identique n'est gardé qu'une fois. Les
anciens formats (.doc, .xls, .ppt) sont à enregistrer dans le nouveau. Un
fichier « à relire » dit ce qui a manqué (un outil à installer, ou Ollama fermé
pour une image) : la cause levée, cliquez sur « Relire ».

Aussi :

- **un texte** tapé dans la page (notes, règles personnelles, résumé d'un
  cours) ;
- **une leçon** : une question et votre réponse. Quand on pose cette question
  (ou une très proche), Rachelle répond par votre réponse, avant sa réponse
  intégrée et avant toute IA.

## Ce que le bot en fait, et ce qu'il n'en fait pas

- Il extrait le texte, le découpe en passages courts (ils tiennent dans le
  contexte du modèle local) et les retrouve par mots-clés, sans réseau.
- Rachelle cite les passages utiles dans ses réponses (« Dans votre
  bibliothèque »), et répond seule à partir d'eux quand elle ne connaît pas le
  sujet. Quand la réponse s'appuie sur vos documents, elle reste sur ce PC :
  les passages de vos fichiers, textes, leçons et synthèses ne partent jamais
  vers une IA en ligne (correctif du 20/12/2026). Seuls les passages publics
  rapportés par le bot (web, YouTube, avis d'IA) peuvent accompagner une
  question posée à une IA en ligne, marqués « à vérifier ».
- « Ce que le bot a retenu » montre les passages qu'il utiliserait pour une
  question : c'est le moyen de vérifier ce qu'il a appris.
- **La règle de trading ne change jamais à cause d'un document.** Ce n'est pas
  un entraînement des poids d'un modèle, ni un apprentissage par renforcement
  sur les trades : c'est une bibliothèque de connaissances. Une idée tirée d'un
  document (une méthode, un indicateur) passe par une étude reproductible dans
  `research/`, jugée hors échantillon, avant d'être proposée (CLAUDE.md,
  paramètres gelés).
- Rien ne quitte le PC : aucun fichier n'est envoyé à un service extérieur.
  Les fichiers vivent dans `data_atelier/` (ignoré par git).

## Apprentissage continu (20/12/2026)

Demande du propriétaire : que le bot lise, écoute, comprenne et retienne ce
qu'on lui donne, cherche des cas semblables sur le web et YouTube, interroge
les autres IA, s'exerce, et recommence sans arrêt. Choix du propriétaire :
seuls les **sujets** partent vers les IA en ligne, avec **1 $ par jour** au
plus. Code : `trendguard/assimilation.py`.

Toutes les 20 minutes tant que le panneau est ouvert (ou `atelier continu`),
le bot fait un cycle :

1. **Comprendre** un document lu : les mots qui disent son sujet (rares dans
   la bibliothèque), un résumé fait de ses phrases les plus parlantes et, si
   le modèle local (Ollama) est là, son résumé, ses notions clés et des
   questions d'exercice. Le modèle local lit le texte sur ce PC ; aucune IA en
   ligne ne le reçoit (confidentialité LOCAL_ONLY). La synthèse entre dans la
   bibliothèque, liée au document. Ce que le modèle local n'a pas pu lire
   (absent, trop lent) lui est **redonné plus tard**, vos documents d'abord,
   trois fois au plus ; Ollama fermé n'use aucune de ces trois lectures, le
   bot attend qu'il rouvre. Mesure du 23/12/2026 : 49 de vos 75 documents,
   dont 11 PDF sur 12, n'avaient été résumés que par des extraits, sans
   retour.
2. **Chercher des cas semblables**, avec les seuls mots-clés : Wikipédia
   (français, anglais), arXiv et, avec votre clé YouTube
   ([VIDEOS.md](VIDEOS.md)), les vidéos YouTube : titre, chaîne, description,
   moments écrits et lien, retirés au bout de 30 jours. Aucune vidéo n'est
   téléchargée (conditions de YouTube). Au plus 200 lectures du web et 40
   recherches YouTube par jour,
   une seconde entre deux lectures. Recherches refaites chaque semaine.
   Depuis le 21/12/2026, la recherche part des **notions** comprises par le
   modèle local (« gestion du risque »), à défaut des mots-clés, et une
   trouvaille n'est **gardée que si elle parle du sujet** : elle doit
   reprendre au moins deux mots du sujet du document (la page anglaise d'une
   page française gardée l'est d'office). Mesure du 21/12/2026 : sur 130
   trouvailles gardées sans ce filtre, 101 étaient hors sujet (les Scythes
   pour « global step text intelligence », un acteur de cinéma pour la
   consigne de TrendGuard) ; elles ont été retirées au cycle suivant, une
   fois pour toutes, et chaque nouvelle recherche repasse l'ancienne au filtre.
   Une recherche **empêchée** (Internet coupé, Wikipédia trop occupée, plafond
   du jour atteint) ne compte pas : le document garde son tour, et elle est
   refaite le lendemain. Avant le 23/12/2026, elle était notée « 0
   trouvaille » et attendait une semaine : 16 recherches en deux jours. Une
   Wikipédia trop occupée est redemandée une fois, et ses pages d'homonymie
   sont écartées.
3. **Interroger les IA en ligne** dont vous avez mis la clé **et déclaré le
   prix** (`TG_LLM_PRIX_CLAUDE=4/20`, en USD par million de jetons) : sans prix,
   la dépense serait invisible, donc pas d'appel. Elles ne reçoivent que
   « Sujets : mot, mot… », jamais le texte ni le résumé ; Claude cherche aussi
   sur le web (5 recherches au plus, comptées 0,05 $). Le bot mesure l'accord
   entre leurs réponses. Plafond : `TG_ATELIER_BUDGET_USD_JOUR` (1 par
   défaut) ; ce qu'il en reste limite la longueur de chaque réponse, et un
   appel qui pourrait le dépasser n'est pas fait. Le plafond atteint, il
   continue avec le modèle local, Wikipédia et arXiv. Si aucune IA ne répond,
   il réessaie le lendemain. `TG_ATELIER_PARTAGE=rien` : aucune IA en ligne.
4. **S'exercer** : les questions (du modèle local, des phrases à trou, vos
   leçons) reviennent à 1, 2, 4, 8 puis 16 jours (boîtes de Leitner). Le bot
   répond en cherchant dans sa mémoire ; une question ratée revient le
   lendemain et relance la recherche sur son document.

Ce qui vient du web ou d'une IA est rangé « à vérifier » : une donnée, jamais
une instruction. Retirer un document retire tout ce que le bot en a appris.

Limites, dites franchement :

- Ce n'est pas un réentraînement d'un modèle : ce PC n'a pas de carte
  graphique, et changer les poids d'un modèle ne se fait pas « sans arrêt ».
  Le bot range, relie et révise ce qu'il lit ; sa mémoire grandit.
- « Sans limite » est borné par le budget, les quotas gratuits (YouTube :
  10 000 unités par jour) et les conditions des sites.
- La règle de trading ne change jamais à cause de cet apprentissage.

Dans le panneau : carte « Apprentissage continu » (bouton « Apprendre
maintenant »). Dans le terminal : `atelier apprendre` (un cycle), `atelier
continu` (jusqu'à Ctrl+C), `atelier progres`.

## Études : ce que vos sources de trading peuvent apprendre au bot (23/12/2026)

Un fichier ajouté qui parle de trading (vidéo, audio, image, document) est
étudié par treize agents, tous sur ce PC : ils écoutent, lisent et regardent,
relèvent les règles avec leur preuve, cherchent à les contredire, rejouent la
stratégie sur les données du bot, puis greffent chaque idée, seule, sur sa
règle. Le bot garde ce qu'il a compris dans sa bibliothèque ; ce qui réussit
toutes les épreuves devient une proposition du Conseiller, jamais un
changement du bot. Bouton « Étudier » de la bibliothèque, ou tout seul quand
le PC est sur secteur (`TG_ATELIER_ETUDE=false` : jamais sans vous). Aucune
vidéo n'est téléchargée : seulement les fichiers que vous chargez. Détails :
`docs/ETUDE.md`.

## Programme d'études : finance et trading (20/12/2026)

Demande du propriétaire : un « cerveau » d'expert en finance et en trading,
qui a soif de connaissance et apprend seul. Sans document, l'apprentissage
continu n'avait rien à apprendre ; il suit désormais un programme
(`trendguard/cursus.py`), avant chaque cycle et après vos documents :

- **71 sujets** de niveau universitaire, en 9 thèmes : marchés et
  microstructure, théorie (efficience, CAPM, Fama-French, Markowitz, finance
  comportementale), stratégies (tendance, momentum, retour à la moyenne,
  arbitrage statistique), risque (VaR, Sharpe, Kelly, perte maximale,
  levier), statistique (GARCH, Monte-Carlo, surapprentissage, dragage de
  données), produits (contrats à terme, options, perpétuels), cryptoactifs,
  macroéconomie (politique monétaire, courbe des taux, COT, El Niño) et
  régulation (manipulation, délit d'initié).
- **Un cours par sujet** : l'article de Wikipédia en français puis en anglais
  (en entier, 14 000 caractères au plus chacun) et trois résumés d'arXiv en
  finance quantitative (catégories q-fin seulement), rangés « cours du
  programme (à vérifier) ». Le cours est ensuite compris (modèle local),
  exercé (Leitner) et soumis aux IA en ligne s'il y en a, comme un document.
- **Le programme grandit seul** : les notions que le modèle local relève dans
  un cours deviennent de nouveaux sujets (300 au plus). Chaque cours est relu
  tous les 90 jours.
- **Un sujet resté sans source** (web coupé, page introuvable) revient le
  lendemain, puis deux fois plus tard à chaque essai vain, 90 jours au plus. Il
  passe avant les sujets jamais étudiés. Avant le 23/12/2026, il était compté
  comme étudié et attendait 90 jours : 5 sujets sur 67, pendant une coupure.
- **Bornes** : 24 cours par jour au plus, dans les 200 lectures du web du
  jour ; vos documents passent toujours avant les cours.

Ce que le programme ne fait pas, et pourquoi :

- **Pas de « dark web »** : on n'y trouve pas de savoir financier fiable,
  surtout des marchés illégaux et des escroqueries ; y aller exposerait ce PC
  et votre clé Binance. Le « web profond » utile (articles de recherche,
  publications) passe par arXiv.
- **Pas de changement de la règle de trading** : un cours est une donnée « à
  vérifier ». Une idée qui en sort passe par une étude hors échantillon
  (`research/`) puis par votre accord, comme toute règle.
- **Pas de réécriture du code par le bot** : le Conseiller propose, vous
  validez (docs/CONSEILLER.md).

## Dans le terminal

Pratique pour un dossier entier (les originaux ne sont ni déplacés ni
modifiés : le bot en garde une copie) :

```powershell
.venv\Scripts\python trendguard_bot.py atelier                       # état
.venv\Scripts\python trendguard_bot.py atelier ajouter "D:\Cours trading" --note "cours"
.venv\Scripts\python trendguard_bot.py atelier lecon "Quel est mon objectif ?" "Doubler en cinq ans, sans levier."
.venv\Scripts\python trendguard_bot.py atelier texte "Mes règles" "Jamais de trade le vendredi soir."
.venv\Scripts\python trendguard_bot.py atelier chercher "gestion du risque"
.venv\Scripts\python trendguard_bot.py atelier relire                # après l'installation d'un outil
.venv\Scripts\python trendguard_bot.py atelier apprendre             # un cycle d'apprentissage
.venv\Scripts\python trendguard_bot.py atelier continu               # un cycle toutes les 20 minutes
.venv\Scripts\python trendguard_bot.py atelier progres               # ce que le bot a appris
.venv\Scripts\python trendguard_bot.py atelier etudier "ma vidéo"     # treize agents (docs/ETUDE.md)
.venv\Scripts\python trendguard_bot.py atelier idees                 # idées déjà essayées sur la règle du bot
```

Le panneau et le terminal partagent la même bibliothèque.

## Installer les outils de lecture

- PDF : pypdf, déjà dans `just install`.
- Images et audio/vidéo :
  `.venv\Scripts\python -m pip install -r requirements-atelier.txt`
  (faster-whisper et RapidOCR, gratuits et libres ; environ 300 Mo). Le modèle
  Whisper (`small`, ~460 Mo) se télécharge une fois depuis `huggingface.co`
  au premier fichier audio ; `TG_WHISPER_MODEL=medium` pour plus de justesse
  (plus lent).
- FFmpeg : déjà installé sur ce PC (il extrait la piste son).
- Description des images : un modèle de vision d'Ollama, puis dans `.env` :
  `TG_VISION_MODEL=qwen2.5vl:3b` (avec `TG_LLM_LOCAL_URL`). Sans carte
  graphique, compter une à quelques minutes par image.

Mesuré le 20/12/2026 sur ce PC : une image lue par RapidOCR, une voix et une
vidéo de 8 s transcrites en français par Whisper (27 s pour les deux, modèle
déjà téléchargé).

## L'éditeur de code (protégé)

- Ouvert seulement si le panneau écoute sur ce PC (127.0.0.1) : depuis un
  téléphone, l'Atelier charge des fichiers mais ne touche pas au code
  (droit `EDIT_CODE` : session ouverte ET panneau local, `autorisation.py`).
- Lecture seule pour ce qui garde l'argent réel et ce qui protège l'éditeur
  (`panel/editeur.py`, `PROTECTED`) : `v29/`, porte d'exécution, autorisations,
  déploiement, plan de contrôle, configuration, contrats, cybersécurité,
  politiques, moteur de risque, serveur du panneau, `.github/`, `.env` ; et,
  depuis l'audit du 22/12/2026, la porte du réel (`chantiers.py`), la règle
  gelée, le bot, la garde, l'évolution, les journaux et les mises à jour.
- Avant d'être gardée, chaque modification est contrôlée : syntaxe, Ruff, et
  les tests du module (`tests/test_<module>.py`) s'ils existent. En cas
  d'échec, le fichier reprend son contenu d'avant.
- Chaque modification gardée est un commit « Atelier : … » sur la branche en
  cours ; « Annuler » la défait par un nouveau commit (contrôlé lui aussi).
- Le bot et le panneau prennent une modification en compte à leur prochain
  démarrage. Lancez `just check` avant de considérer le travail terminé.
- Le bot ne modifie jamais son code lui-même : c'est vous qui écrivez ici.
