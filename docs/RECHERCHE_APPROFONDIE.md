# L'enquête : chercher en profondeur, citer, vérifier

Demande du propriétaire (24/12/2026) : que le bot interroge en même temps le
web, la recherche de Google, les forums, les réseaux sociaux, YouTube, les
vidéos, les vocaux, les images et les IA, pose ses propres questions, et que des
agents récoltent, regroupent, harmonisent et structurent les réponses. En
service depuis le 29/12/2026 pour les cours de l'École (`docs/ECOLE.md`) et pour
les questions que vous posez à Rachelle (`docs/RACHELLE.md`).

## Le chemin d'une enquête

1. **Le sujet** : une notion (« stop suiveur »), une valeur (« le blé »), une
   question, ou deux sujets que l'on rapproche (« l'or et le dollar »).
2. **Ses questions.** Le bot n'en pose pas une, mais six ou sept : ce que c'est,
   comment ça marche, à quoi ça sert, ses limites et ses risques, ce que disent
   les études, ce qu'en disent ceux qui s'en servent ; pour une valeur, ce qui
   fait bouger son cours et son actualité.
3. **La récolte.** Sept agents lisent leurs sources en même temps, en 90
   secondes au plus. Chacun dit ce qu'il a trouvé, ou pourquoi il n'a rien lu.
4. **Le tri.** Une source qui ne parle pas du sujet est écartée. Dans les
   autres, chaque phrase est jugée question par question (plus bas) ; les
   répétitions sont retirées ; une même source ne fournit que trois phrases par
   question.
5. **La seconde recherche.** Une question trop peu servie est reprise, avec
   d'autres mots, chez les agents qui peuvent y répondre.
6. **Le dossier** : pour chaque question, des phrases citées telles quelles avec
   le numéro de leur source, et la liste des questions restées ouvertes.

Aucune IA n'intervient dans ces six étapes : les mêmes textes donnent toujours
le même dossier, et chaque choix se relit dans le code
(`trendguard/enquete.py`).

## Une phrase qui répond

La première règle comptait les mots communs. Le 29/12/2026, vingt vraies
questions relues mot à mot ont montré ses erreurs ; chacune a sa règle, et son
essai (`tests/test_enquete_lecture.py`, `test_enquete_tri.py`).

| Ce qui était cité à tort | La règle |
| --- | --- |
| « Destinés à des investisseurs professionnels, ils… », qui parlait d'autres fonds | une phrase qui renvoie à une autre est citée avec elle, ou pas du tout |
| la limite de taille d'un bloc, parmi les risques du bitcoin | d'une valeur, une phrase doit parler de ce que fait son cours |
| une récolte de pommes, pour l'action Apple ; un pari sur sa réputation, pour le « staking » | le mot doit avoir le sens que lui donne l'encyclopédie |
| « Cet article étudie le lien entre… » | une étude est citée pour ce qu'elle trouve, pas pour ce qu'elle annonce |
| une hausse, à « Pourquoi le yen baisse ? » | la cause doit aller dans le sens de la question |
| deux définitions, à « Quelle est la différence… ? » | une comparaison demande une phrase qui distingue les deux |
| « L'or devrait atteindre… » | une prévision de cours n'est jamais répétée |

Quand rien ne répond, la question reste ouverte, et le dossier le dit : le bot
cite moins, mais ce qu'il cite répond.

## Les sources

| Agent | Sources | Par jour |
| --- | --- | --- |
| Encyclopédie | Wikipédia, article entier, français et anglais | 1 000 lectures, avec arXiv |
| Recherche | arXiv (finance, économie), OpenAlex, sinon Crossref | 60 chacun hors arXiv |
| Forums | Stack Exchange, Hacker News | 200 et 100 |
| Réseaux sociaux | Mastodon | 100 |
| Web | recherche d'Ollama (clé gratuite), sinon Marginalia | 60 et 40 |
| Google | Google Actualités, titres du mois | 100 |
| Vidéos | YouTube, avec votre clé : titre, description, moments écrits | 100, partagées par tout le bot |

Chaque site a son écart entre deux lectures, et une pause quand il en demande
une. Les études du bot n'utilisent que 70 % des lectures du jour des autres
sources : le reste est à vos questions.

Vos vidéos, vocaux, images et documents sont lus sur ce PC (`docs/ATELIER.md`) ;
ils sont une source de plus pour une réponse, jamais envoyée.

## Ce qui n'est pas lu, et pourquoi

| Source | Raison |
| --- | --- |
| X, Facebook, Instagram, TikTok | pas de recherche officielle gratuite pour un programme |
| Reddit, DuckDuckGo | leur fichier robots.txt interdit la lecture automatique |
| StockTwits | ses conditions interdisent la lecture automatique |
| Bluesky | sa recherche est réservée aux comptes |
| Google (moteur) | son API de recherche est fermée aux nouveaux clients et s'arrête le 01/01/2027 |

La liste vit dans `toile.CLOSED` ; la commande `toile` la montre.

## Ce qui part, ce qui revient

- **Il part** le nom du sujet et quelques mots. Pour une question personnelle,
  seuls ses mots de recherche partent.
- **Il revient** des textes traités comme des données. Une phrase qui donnerait
  un ordre au bot reste une phrase : rien ne l'exécute.
- **Une panne est dite** : « Stack Exchange ne répond pas », jamais « rien
  trouvé ».
- **Rien de tout cela n'entraîne un modèle** : Mastodon l'interdit, et les
  moteurs et les forums ne donnent que des extraits à citer.

## Mesures

Neuf vraies enquêtes du 25/12/2026 (carry trade, courbe des taux, halving,
indice boursier, obligation, or, stop suiveur, pétrole, RSI), sans moteur de
recherche ni YouTube, jugées avec la règle du 29/12/2026 :

- 209 sources parlaient du sujet, 92 sont citées (117 avec l'ancienne règle) ;
- 47 questions sur 62 ont une réponse, dont 28 par deux sources indépendantes au
  moins ;
- le tri d'une enquête prend 0,1 à 0,8 seconde ; la récolte, elle, attend les
  sites.

Les quinze questions restées sans réponse sont écrites dans le dossier. Une
phrase citée répond à la question ; rien ne dit pour autant qu'elle a raison.

## Dans le terminal

```powershell
.venv\Scripts\python trendguard_bot.py toile                              # chaque source, ses lectures du jour
.venv\Scripts\python trendguard_bot.py toile chercher "trailing stop"     # ce que chacune en dit
.venv\Scripts\python trendguard_bot.py toile cle                          # clé gratuite d'Ollama : saisie masquée, vérifiée
```

Code : `trendguard/enquete.py` (le tri, le dossier), `enquete_questions.py` (les
questions et les mots qui y répondent), `enquete_lecture.py` (les phrases d'une
source), `enquete_sources.py` (les agents), `toile.py` et `wikipedia.py` (la
lecture), `pertinence.py` et `extraits.py` (ce qui parle du sujet, et la phrase
à citer).
