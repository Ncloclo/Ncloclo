# Vidéos YouTube dans le panneau

Demande du 24/12/2026 : chercher des vidéos YouTube par mots, extraits ou
moments précis, et les lire dans le panneau. Page « Vidéos », groupe « Veille et
analyses ».

## Votre clé

1. Dans Google Cloud, activez « YouTube Data API v3 » et limitez la clé à cette
   seule API. Laissez la restriction d'application sur « Aucune ».
2. Dans un terminal, dans le dossier du bot :

   ```powershell
   .venv\Scripts\python trendguard_bot.py videos cle
   ```

3. Collez la clé : rien ne s'affiche. Le bot la vérifie auprès de YouTube, puis
   la range dans `.env`. Refusée, elle n'est pas écrite, et le bot dit pourquoi.

La clé ne quitte pas ce PC, sauf vers YouTube, dans un en-tête. Le panneau ne
l'envoie jamais à la page. Sans clé, un lien collé se lit quand même.

## Ce que fait la page

- **Chercher** : des mots, avec la langue, la durée, l'ordre ou une chaîne.
- **Moments clés** : si l'auteur a écrit des temps dans sa description (« 3:15
  Où placer le stop »), la page montre ceux qui parlent de votre recherche. Un
  clic lance la vidéo à cet endroit.
- **Coller un lien** : la vidéo s'ouvre au moment du lien (`?t=75`).
- **Vos moments** : gardez un temps et vos mots, retrouvez-les ensuite. 500 au
  plus, dans `data_videos/moments.json`.

Dans le terminal : `videos chercher <mots>` et `videos moments [mots]`.

## Ce qu'elle ne peut pas faire

YouTube ne donne le texte parlé d'une vidéo qu'à son auteur. La recherche lit
donc les titres, les descriptions et les moments écrits, jamais ce qui est dit.
Pour une vidéo que vous avez en fichier, l'Atelier l'écoute en entier sur ce PC
([ETUDE.md](ETUDE.md)).

Certaines vidéos ne se lisent que sur YouTube (choix de l'auteur, âge, pays) :
la page le dit et donne le lien.

## Limites de YouTube

| Règle | Dans le bot |
| --- | --- |
| 100 recherches par jour et par clé | 30 au plus pour Rachelle, 40 pour l'Atelier, le reste pour vous ; la même recherche le même jour ne compte qu'une fois |
| Titres et descriptions gardés 30 jours au plus | relus après 7 jours, effacés après 30 |
| Aucun téléchargement de vidéo | lecteur officiel seulement, créé quand vous cliquez |

Sources :
[quotas](https://developers.google.com/youtube/data/determine_quota_cost),
[règles pour les
développeurs](https://developers.google.com/youtube/terms/developer-policies),
[lecteur](https://developers.google.com/youtube/player_parameters).

## Ce que Google voit

Rien tant que vous ne cherchez pas. Une recherche envoie vos mots et votre pays
à YouTube ; les images des résultats viennent de ses serveurs. Le lecteur
(`youtube-nocookie.com`) ne s'ouvre qu'au clic et se ferme quand vous quittez la
page.

Une vidéo ne change jamais la règle du bot.

## Code

- `trendguard/youtube.py` : le seul client de l'API, partagé avec Rachelle et
  l'Atelier (liens, temps, moments, compteur, règle des 30 jours).
- `trendguard/videos.py` : la commande et vos moments.
- `panel/videos.py`, `panel/static/js/pages/videos.js` : la page.
- Essais : `tests/test_youtube.py`, `tests/test_videos_panneau.py`,
  `tests/web/videos.spec.js`.
