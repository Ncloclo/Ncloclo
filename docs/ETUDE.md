# Études : treize agents lisent, vérifient et essaient vos sources de trading

Demandes du propriétaire (22 et 23/12/2026) : que le bot lise des vidéos, des
audios, des images et des documents, les comprenne, les étudie étape par
étape, les vérifie, puis améliore sa stratégie, avec plusieurs agents
spécialisés. Page Atelier, carte « Ce que le bot étudie ».

## En bref

- **Vos fichiers seulement.** Vidéo, audio, image, PDF (même scanné), Word,
  PowerPoint, Excel, page web enregistrée, texte tapé. Le bot ne télécharge
  aucune vidéo (les conditions de YouTube l'interdisent).
- **Sur ce PC.** Whisper, FFmpeg, RapidOCR et le modèle local (Ollama). Aucune
  IA en ligne ne reçoit la source, sa transcription ou ses images.
- **Avec preuve.** Chaque règle retenue montre la phrase dite, écrite ou
  affichée, avec son heure ou sa page. Un second agent relit le passage pour
  la contester.
- **Deux mesures.** La stratégie de la source est rejouée en entier, puis
  chacune de ses idées est greffée, seule, sur la règle du bot. Repères :
  TrendGuard et BTC conservé sans rien faire.
- **Rien ne change seul.** Ce qui réussit toutes les épreuves devient une
  proposition du Conseiller, sans bouton « Appliquer ». Une étude
  reproductible (`research/`), puis votre accord, restent nécessaires
  (paramètres gelés, `docs/EVOLUTION.md`).

## Mode d'emploi

1. Atelier ▸ charger un fichier (2 Go au plus). Il est lu sur ce PC ; attendre
   le statut « lu ».
2. S'il parle de trading, il est étudié tout seul quand le PC est sur secteur.
   Pour ne pas attendre : « Étudier » dans la bibliothèque. Pour ce qui y était
   déjà : « Étudier toute la bibliothèque ».
3. Lire la carte : règles retenues et leur preuve, règles écartées et pourquoi,
   ce que la source ne dit pas, résultats, idées greffées et leurs épreuves.

Dans le terminal (même bibliothèque) :

```powershell
.venv\Scripts\python trendguard_bot.py atelier etudier "nom ou identifiant"
.venv\Scripts\python trendguard_bot.py atelier idees     # idées déjà essayées
```

Sans élément trouvé, la première commande liste ce qui peut être étudié.

## Les treize agents

| Agent | Ce qu'il fait | Outil, sur ce PC |
| --- | --- | --- |
| 1. L'aiguilleur | de quoi parle la source ? Hors sujet, l'étude s'arrête et ne laisse aucune leçon | motifs (français, anglais) |
| 2. L'oreille | la parole, horodatée, sans les phrases que Whisper répète en boucle ; signale une source presque muette | Whisper, au chargement |
| 3. Le lecteur | les phrases, les tableaux et les pages scannées, remis en ordre | pypdf, archives Office, RapidOCR |
| 4. L'œil | une image par vue différente d'une vidéo, et aux moments où une règle est dite (36 au plus) ; 12 figures d'un document au plus ; leur texte ; les 3 plus parlantes décrites | FFmpeg, RapidOCR, modèle de vision (`TG_VISION_MODEL`) |
| 5. L'analyste | les règles, par motifs, puis par le modèle local, passage par passage, sur toute la source (40 passages au plus) | expressions régulières ; Ollama, invite `video_strategie` |
| 6. Le vérificateur | chaque règle doit avoir sa preuve dans la source | — |
| 7. Le contradicteur | relit chaque passage et dit ce que l'auteur fait de la règle : il la suit, la rejette, raconte ce que font d'autres, ou ne la dit pas | Ollama, invite `contradicteur` |
| 8. Le traducteur | les règles en briques testables (liste fermée de 22) | — |
| 9. Le testeur | la stratégie entière, rejouée en journalier sur les cryptos du bot | `strategy_lab.simulate`, données figées `data_binance` |
| 10. Le juge | la règle des études du bot, fixée d'avance ; les alertes | — |
| 11. L'améliorateur | chaque idée, greffée seule sur la règle du bot | `ts.backtest`, `greffes.py` |
| 12. Le statisticien | huit épreuves, écrites avant la mesure | `greffes.py` |
| 13. Le professeur | ce que la source ne dit pas, ce que d'autres disent aussi, la leçon gardée dans la bibliothèque (Rachelle la cite) | — |

Une étude dure de quelques secondes (texte court, sans modèle local) à une
heure environ (longue vidéo) sur ce PC sans carte graphique. Chaque réponse
d'un outil lent est gardée dans le carnet de la source : coupée, l'étude
reprend où elle en était. Un agent en panne est signalé et les autres
continuent ; un modèle local muet deux fois de suite n'est plus interrogé, et
ce qui lui manque est redemandé plus tard.

## Ce qui protège des contresens

**Le vérificateur** ne garde une règle que si :

- sa preuve est dans la source, avec son unité (l'ATR ou la volatilité pour un
  multiple, « % » pour un pourcentage, un verbe de sortie pour une durée) ;
- la phrase l'affirme : une négation porte sur toute l'énumération qu'elle
  ouvre, une supposition (« peut-être ») n'affirme rien. « Jamais sans » et
  « pas avant que » restent des règles affirmées ;
- la phrase est du bon sens (achat ou vente), et les motifs n'y lisent pas une
  autre règle du même indicateur ;
- pour ce que montre une image, le réglage est écrit ou dit.

Un nombre que la source ne dit pas dans la même phrase prend sa valeur
usuelle, signalée. Un nombre hors des bornes d'une brique (un RSI sous 2) est
pris pour une erreur de lecture : la règle est écartée.

**Le contradicteur** relit le passage entier (« certains achètent dès que le
RSI passe sous 30… moi, jamais » n'est pas une règle de l'auteur). Il cite
d'abord les mots qui comptent, puis choisit dans une liste fermée. Il n'est pas
cru sur parole : une objection sans les mots exacts du passage est ignorée. Une
règle que seul le modèle avait lue, puis contestée, est écartée ; une règle lue
par les motifs reste, avec l'objection à côté : c'est vous qui jugez.

Ce que rend le modèle local est une donnée : un type pris dans la liste fermée
et des nombres bornés. Rien n'est exécuté.

## La stratégie entière : rejouée, puis jugée

- Journalier, achats seulement (Binance au comptant), sur les cryptos du bot.
- Frais du bot (0,1 % par ordre et 0,1 % de glissement), sa taille de position
  (1 % du capital risqué jusqu'au stop), ses plafonds (8 positions, 6 % de
  risque ouvert, 25 % par position).
- Règles évaluées à la clôture. Les conditions d'achat valent ensemble (ET), la
  vente se fait à la première condition remplie (OU). Quand plus d'actifs se
  qualifient que de places, ils sont classés par momentum 90 jours, comme le
  bot. Sans stop dit, celui du bot est ajouté (3 × la volatilité).
- Deux versions : « telle quelle », et « avec le régime du bot » (achats
  seulement quand BTC est au-dessus de sa moyenne 150 jours).

Une version est « à étudier » si elle remplit les trois conditions des études
du bot (`docs/MEILLEURS.md`) :

- au moins 30 trades sur 2018-2022 et depuis 2023 ;
- un Calmar meilleur que celui de TrendGuard sur 2018-2022 ET depuis 2023 ;
- encore meilleur avec des frais et un glissement doublés.

| Verdict | Quand |
| --- | --- |
| À étudier | une version remplit les trois conditions |
| La règle du bot tient | elle ne bat pas TrendGuard sur les deux périodes, ou pas avec des frais doublés |
| Trop peu de trades | moins de 30 trades sur une période |
| Rien de testable | aucune condition d'achat traduisible |
| Hors sujet | la source ne parle pas assez de trading |

La période jamais vue (depuis le 24/05/2026) est montrée pour information, en
rendement total : sur moins d'un an, un rythme annuel serait extrapolé.

## Ses idées, une par une, sur la règle du bot

Une stratégie peut être mauvaise et contenir une bonne idée. Chaque règle
vérifiée est donc greffée seule sur la règle de TrendGuard, dans les seuls
modes permis :

| Greffe | Ce qui change | Briques |
| --- | --- | --- |
| Filtre d'achat | le bot n'achète que si la condition est vraie aussi | tendance, RSI haut, Bollinger haute, MACD, hausse sur N jours |
| Achat de plus | il achète aussi quand elle est vraie, sans attendre sa cassure | les mêmes, et RSI bas, Bollinger basse |
| Réglage | le nombre de la source remplace celui du bot | cassure, stop initial, stop suiveur en volatilité |
| Vente de plus | une vente à côté des stops du bot | les autres ventes |
| Moitié vendue | la moitié vendue à l'objectif, le reste suit la règle | objectif en nombre de fois le risque |

Huit épreuves, écrites le 23/12/2026 avant toute mesure et passées dans cet
ordre (détail et étude de 27 idées classiques : `docs/GREFFES.md`) :

1. au moins 30 trades par période ;
2. un Calmar meilleur que la règle sur 2018-2022 ET depuis 2023, avec une marge
   qui grandit avec le nombre d'idées déjà essayées (5 % jusqu'à 10 idées, 7 %
   jusqu'à 30, 10 % jusqu'à 100, 12 % au-delà), en gardant au moins 80 % du
   rendement ;
3. encore meilleur avec des frais doublés ;
4. pas pire dans les crises passées ;
5. un plateau : ses voisins (nombres × 0,8 et × 1,25) tiennent aussi ;
6. encore meilleur sans la crypto à qui l'idée doit le plus ;
7. meilleur Calmar dans au moins 90 % de 1 000 histoires tirées au sort ;
8. pas de pire baisse plus forte, par simple hasard.

La marge grandit parce que, sur beaucoup d'essais, l'un finit par mieux faire
par chance. Une idée retenue est jugée de nouveau quand la marge monte ; si elle
ne passe plus, sa proposition est retirée. Une idée « à étudier » est suivie
chaque jour en argent fictif, sur des jours que l'étude n'a jamais vus.

## Sans qu'on le demande

- Seuls les fichiers ajoutés depuis le 23/12/2026 entrent dans la file ; le
  bouton « Étudier toute la bibliothèque » y met les autres. Les cours du
  programme, les leçons et ce que le bot a lui-même appris n'y entrent pas.
- Un fichier est étudié s'il parle assez de trading (5 notions, ou 2 règles
  lisibles d'emblée).
- Une étude à la fois, sur secteur seulement, avec au moins 1 Go de mémoire
  libre. Études et cycles d'apprentissage vont chacun leur tour.
- Une étude coupée ou incomplète est reprise, 3 essais au plus.
- Rachelle passe d'abord : une lecture de fond rend le modèle local dès que
  vous posez une question, puis recommence (`docs/MODELES.md`).
- `TG_ATELIER_ETUDE=false` dans `.env` : aucune étude que vous n'avez pas
  demandée.

## Alertes

| Alerte | Quand | Ce que fait le testeur |
| --- | --- | --- |
| Promesse de gain | « garanti », « sans risque », réussite de 90 % ou plus | rien : un taux de réussite ne dit rien du gain moyen |
| Martingale | doubler la mise après une perte, moyenner à la baisse | non testée |
| Levier | levier, marge, contrats à terme | testée sans levier (`docs/LEVIER.md`) |
| Pas de stop, stop non dit | « sans stop » (pas « pas de stop serré »), ou aucun stop | stop du bot ajouté |
| Stop non traduit | un stop placé autrement (sous un creux, au-dessus d'une bougie, écart en points) | stop du bot ajouté |
| Stop serré | frais au-delà de 10 % du risque (TrendGuard : 4,6 %), mesurés au rejeu, ou d'après le stop dit ou affiché | testée avec le stop traduit, ou celui du bot |
| Cadence courte | 1 à 30 min, 1 h, 2 h, intraday | testée en journalier |
| Cadence en heures | 4 h, 6 h, 8 h, 12 h | testée en journalier |
| Risque par trade élevé | plus de 2 % du capital | testée avec 1 % |
| Plusieurs réglages | la même règle dite avec plusieurs nombres | la plus précise, puis la plus répétée ; chacune est greffée à part |

## Les briques testables (liste fermée)

Valeur usuelle entre parenthèses, quand la source ne dit pas le nombre.

| Achat (toutes ensemble) | Vente (la première qui se produit) |
| --- | --- |
| clôture au-dessus du plus haut des N jours précédents (20) | stop initial à N % sous l'achat (5) |
| clôture au-dessus de la moyenne N jours (200) | stop initial à N × la volatilité sous l'achat (3) |
| moyenne courte au-dessus de la moyenne longue (50, 200) | stop suiveur à N % sous le plus haut (10) |
| RSI sous un seuil, survente (14 jours, 30) | stop suiveur à N × la volatilité sous le plus haut (3) |
| RSI au-dessus d'un seuil (14 jours, 50) | vente à +N % (objectif, 10) |
| clôture au-dessus de la bande de Bollinger haute (20 jours, 2 écarts-types) | vente à N fois le risque (objectif, 2) |
| clôture sous la bande de Bollinger basse (20 jours, 2 écarts-types) | vente sous la moyenne N jours (20) |
| MACD au-dessus de sa ligne de signal (12, 26, 9) | vente au retour au-dessus de la moyenne N jours (20) |
| hausse sur N jours (90) | vente sous le plus bas des N jours précédents (10) |
| | vente quand la moyenne courte passe sous la longue (50, 200) |
| | vente quand le RSI dépasse un seuil (14 jours, 70) |
| | vente quand le MACD passe sous sa ligne de signal (12, 26, 9) |
| | vente après N jours (10) |

Les notions hors de la liste (zones d'offre et de demande, Fibonacci, Ichimoku,
volume, VWAP…) sont nommées, jamais testées.

## Limites

- Journalier et achats seulement. Une stratégie intraday est testée en
  journalier ; la vente à découvert et les options ne le sont pas.
- Les motifs comprennent le français et l'anglais. Pour une autre langue,
  signalée, le modèle local lit, mais le vérificateur cherche ses mots en
  français ou en anglais.
- Le modèle local varie d'un essai à l'autre : motifs et vérificateur restent
  la base. Le modèle de vision décrit ce qu'il croit voir : une règle n'en est
  tirée que si son réglage est écrit ou dit.
- Une étude passée ne promet rien : les données de 2018 à 2026 sont les mêmes
  pour toutes les idées, d'où la marge exigée et le suivi sur des jours jamais
  vus.

