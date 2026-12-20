# Atelier : apprendre au bot, modifier son code

Page « Atelier » du panneau (menu, sous Réglages ; ou Réglages ▸ « Ouvrir
l'Atelier »), et commande `atelier` dans le terminal. Tout se passe sur ce PC,
sans IA en ligne.

## Ce que vous pouvez lui donner

| Famille | Formats | Lu par |
| --- | --- | --- |
| Textes | .txt, .md, .csv, .json, .srt, code… | tel quel |
| Documents | Word (.docx), Excel (.xlsx), PowerPoint (.pptx), OpenDocument | leur archive, sans bibliothèque |
| PDF | .pdf avec du texte | pypdf (page par page) |
| Pages web | .html | texte gardé, scripts retirés |
| Images | .png, .jpg, .webp… | RapidOCR (le texte de l'image) ; modèle de vision d'Ollama (description), si configuré |
| Audio | .mp3, .wav, .m4a, .ogg… | Whisper (`small`), horodaté |
| Vidéo | .mp4, .mkv, .mov, .webm… | FFmpeg extrait le son, puis Whisper |

Jusqu'à 2 Go par fichier. Un fichier identique n'est gardé qu'une fois. Un PDF
scanné (sans texte) se lit en enregistrant ses pages en images.

Aussi :

- **un texte** tapé dans la page (notes, règles personnelles, résumé d'un
  cours) ;
- **une leçon** : une question et votre réponse. Quand on pose cette question
  (ou une très proche), Rachelle répond par votre réponse, avant sa réponse
  intégrée et avant toute IA.

## Ce que le bot en fait, et ce qu'il n'en fait pas

- Il extrait le texte, le découpe en passages courts (ils tiennent dans le
  contexte du modèle local) et les retrouve par mots-clés, sans réseau.
- Rachelle cite les passages utiles dans ses réponses (« 📚 Dans vos
  documents »), et répond seule à partir d'eux quand elle ne connaît pas le
  sujet. Avec une IA configurée, les passages sont ajoutés à son contexte comme
  des données, jamais comme des instructions.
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
  politiques, moteur de risque, serveur du panneau, `.github/`, `.env`.
- Avant d'être gardée, chaque modification est contrôlée : syntaxe, Ruff, et
  les tests du module (`tests/test_<module>.py`) s'ils existent. En cas
  d'échec, le fichier reprend son contenu d'avant.
- Chaque modification gardée est un commit « Atelier : … » sur la branche en
  cours ; « Annuler » la défait par un nouveau commit (contrôlé lui aussi).
- Le bot et le panneau prennent une modification en compte à leur prochain
  démarrage. Lancez `just check` avant de considérer le travail terminé.
- Le bot ne modifie jamais son code lui-même : c'est vous qui écrivez ici.
