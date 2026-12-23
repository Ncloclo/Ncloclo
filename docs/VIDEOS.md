# Agents vidéo : comprendre, étudier et juger une stratégie de trading

Demande du propriétaire (22/12/2026) : des agents qui regardent et écoutent
une vidéo de trading (ou d'autres documents), comprennent la stratégie,
l'apprennent, l'étudient et l'appliquent pour améliorer celle du bot. Code :
`trendguard/video_strategie.py` ; page Atelier, carte « Stratégies vues dans
vos vidéos ».

## En bref

- **Vos fichiers seulement.** Seules les vidéos chargées dans l'Atelier sont
  analysées. Le bot ne télécharge aucune vidéo (les conditions de YouTube
  l'interdisent). Une transcription (.srt, .txt) ou un document (PDF, Word,
  page web, texte tapé) s'analyse de la même façon.
- **Sur ce PC.** Whisper, FFmpeg, RapidOCR et le modèle local (Ollama). Aucune
  IA en ligne ne reçoit la vidéo, sa transcription ou ses images.
- **Comprendre** : sept agents relèvent les règles, chacune avec sa preuve (la
  phrase dite ou écrite à l'écran, avec son heure).
- **Apprendre** : le bot garde ce qu'il a compris dans sa bibliothèque
  (« Stratégie vue dans « … » », rangée avec la vidéo) ; Rachelle peut le citer.
- **Étudier** : la stratégie est rejouée sur les données du bot, avec ses
  frais, face à TrendGuard et à BTC conservé sans rien faire.
- **Appliquer** : jamais seul. Une stratégie qui passe la règle fixée d'avance
  devient une proposition du Conseiller, « à étudier ». Une étude
  reproductible (`research/`), jugée hors échantillon, puis votre accord
  restent nécessaires (paramètres gelés, `docs/EVOLUTION.md`). Elle n'a pas de
  bouton « Appliquer », et le compte réel n'est jamais touché.

## Mode d'emploi

1. Atelier ▸ charger la vidéo (2 Go au plus). Elle est transcrite sur ce PC ;
   attendre le statut « lu ».
2. Dans la bibliothèque, « Analyser la stratégie ». Une analyse à la fois ; la
   carte « Stratégies vues dans vos vidéos » suit les agents en direct.
3. Lire le résultat : règles retenues (avec leur preuve), règles écartées et
   pourquoi, alertes, tableau des résultats, verdict.

Dans le terminal (même bibliothèque) :

```powershell
.venv\Scripts\python trendguard_bot.py atelier strategie "nom ou identifiant"
```

Sans élément trouvé, la commande liste les éléments analysables.

## Les sept agents

| Agent | Ce qu'il fait | Outil, sur ce PC |
| --- | --- | --- |
| L'oreille | transcription horodatée | Whisper, au chargement dans l'Atelier |
| L'œil | jusqu'à 12 images : 2 s après chaque règle dite, puis à intervalles réguliers (20 s d'écart au moins) ; leur texte ; pour 3 d'entre elles, ce que montre le graphique | FFmpeg, RapidOCR, modèle de vision local (`TG_VISION_MODEL`) |
| L'analyste | règles relevées par motifs (français, anglais, nombres en lettres ; un objectif dit sur deux ou trois lignes d'une même phrase, que Whisper coupe, est lu en entier) et par le modèle local, passage par passage | expressions régulières ; Ollama (`TG_LLM_LOCAL_URL`), invite `video_strategie` 1.0.0 |
| Le vérificateur | une règle du modèle n'est gardée que si sa preuve est dans la vidéo avec son unité (l'ATR ou la volatilité pour un multiple, « % » pour un pourcentage, un verbe de sortie pour une durée, un franchissement pour une cassure), à la forme affirmative (une négation porte sur toute l'énumération qu'elle ouvre ; une supposition, « peut-être », n'affirme rien), dans une phrase du bon sens (achat ou vente), et si les motifs ne lisent pas cette phrase comme une autre règle du même indicateur ; un nombre qui n'est pas dit dans la même phrase (deux lignes au plus de part et d'autre, sans passer un point) prend la valeur usuelle, signalée ; la preuve montrée est la phrase entière, que Whisper coupe en lignes | — |
| Le traducteur | règles traduites en briques d'une liste fermée (22) : une par genre, une par groupe opposé, 4 conditions d'achat au plus ; sans stop dit, celui du bot (3 × la volatilité) | — |
| Le testeur | rejeu sur les cryptos du bot, en journalier | `strategy_lab.simulate`, données figées `data_binance` |
| Le juge | règle fixée d'avance, alertes | — |

Ce que rend le modèle local est une donnée : un type pris dans la liste
fermée et des nombres bornés. Rien n'est exécuté ; une règle hors de la liste
devient une remarque.

Une règle dite à la forme négative n'en est pas une : « pas de MACD », « ni
le RSI ni le MACD », « sans Bollinger », « sauf si le RSI… ». « Jamais sans »
et « pas avant que » restent des règles affirmées.

## Comment une stratégie est rejouée

- Journalier, achats seulement (Binance au comptant), sur les cryptos du bot.
- Frais du bot (0,1 % par ordre et 0,1 % de glissement), taille du bot (1 % du
  capital risqué jusqu'au stop), plafonds du bot (8 positions, 6 % de risque
  ouvert, 25 % par position).
- Règles évaluées à la clôture. Les conditions d'achat valent ensemble (ET),
  la vente se fait à la première condition remplie (OU). Quand plus d'actifs
  se qualifient que de places, ils sont classés par momentum 90 jours, comme
  le bot.
- Deux versions : « vidéo telle quelle » (sans filtre de marché) et « vidéo +
  régime du bot » (achats seulement quand BTC est au-dessus de sa moyenne 150
  jours).
- Trois périodes : 2018-2022 (conception du bot), depuis 2023, et la période
  jamais vue (depuis le 24/05/2026). Celle-ci est montrée pour information, en
  rendement total : sur moins d'un an, un rythme annuel serait extrapolé.
- Repères sur les mêmes périodes : TrendGuard (frais normaux et doublés) et BTC
  conservé sans rien faire.
- Poids des frais dans le risque d'un trade (0,4 % aller-retour divisé par la
  distance du stop), en médiane et pour les stops les plus serrés.

## La règle du juge, fixée d'avance

Celle des études du bot (`docs/MEILLEURS.md`). Une version est « à étudier »
si elle remplit les trois conditions :

- au moins 30 trades sur 2018-2022 et depuis 2023 ;
- un Calmar meilleur que celui de TrendGuard sur 2018-2022 ET depuis 2023 ;
- encore meilleur avec des frais et un glissement doublés (face à TrendGuard
  aux frais doublés).

| Verdict | Quand |
| --- | --- |
| À étudier | une version remplit les trois conditions : proposition du Conseiller |
| La règle du bot tient | elle ne bat pas TrendGuard sur les deux périodes, ou pas avec des frais doublés |
| Trop peu de trades | moins de 30 trades sur une période |
| Rien de testable | aucune condition d'achat traduisible |

« À étudier » n'est pas une garantie de gain : c'est le point de départ d'une
étude reproductible.

## Alertes

| Alerte | Quand | Ce que fait le testeur |
| --- | --- | --- |
| Promesse de gain | « garanti », « sans risque », réussite de 90 % ou plus | rien : un taux de réussite ne dit rien du gain moyen |
| Martingale | doubler la mise après une perte, moyenner à la baisse | non testée |
| Levier | levier, marge, contrats à terme | testée sans levier (`docs/LEVIER.md`) |
| Pas de stop, stop non dit | « sans stop » (pas « pas de stop serré »), ou aucun stop | stop du bot ajouté |
| Stop non traduit | un stop placé autrement (sous un creux, au-dessus d'une bougie, écart en points) | stop du bot ajouté |
| Stop serré | frais au-delà de 10 % du risque (TrendGuard : 4,6 %), mesurés au rejeu, ou d'après le stop que la vidéo dit (« stop serré », « stop à 0,5 % ») ou affiche (« Stop: 5,24 (0,122 %) » de l'outil de position d'un graphique) | testée avec le stop traduit, ou celui du bot |
| Cadence courte | 1 à 30 min, 1 h, 2 h, intraday | testée en journalier |
| Cadence en heures | 4 h, 6 h, 8 h, 12 h | testée en journalier |
| Risque par trade élevé | plus de 2 % du capital | testée avec 1 % |

## Les briques testables (liste fermée)

Valeur usuelle entre parenthèses, quand la vidéo ne dit pas le nombre.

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

Un nombre dit hors des bornes d'une brique (un RSI sous 2, par exemple) est
pris pour une erreur de lecture : la règle est écartée.

## Limites

- Journalier et achats seulement. Une stratégie intraday est testée en
  journalier ; la vente à découvert et les options ne sont pas testées.
- Une règle hors des 22 briques (figures chartistes, supports tracés à la
  main, volumes, Ichimoku…) n'est pas testée : elle reste une remarque.
- Les motifs comprennent le français et l'anglais. Le modèle local lit
  d'autres langues, mais le vérificateur cherche les mots de la règle en
  français ou en anglais.
- Le modèle local varie d'un essai à l'autre (de 1 à 9 règles proposées
  sur la même vidéo) : les motifs et le vérificateur restent la base.
- Le modèle de vision décrit ce qu'il croit voir, souvent à la négative ou
  au conditionnel : une règle n'en est tirée que s'il en donne le réglage.
- Lenteur sur ce PC sans carte graphique : environ 1 min par passage pour le
  modèle local, 3 min par image pour le modèle de vision, quelques secondes
  pour le rejeu. Une analyse à la fois, dans un fil à part : le panneau reste
  utilisable.

## Essais du 22/12/2026

**Rejeu sur les données du bot.** Exemple écrit : achat sur le plus haut des
20 jours avec la moyenne 50 au-dessus de la 200, stop à 2 × l'ATR, vente sous
le plus bas des 10 jours. Rejeu en 3 s sur les 21 cryptos. Les repères
retrouvent les chiffres publiés de TrendGuard (Calmar 1,62 puis 0,95 ; +9,5 %
sur la période jamais vue, contre −20,5 % pour BTC).

| Période | Vidéo telle quelle | Vidéo + régime du bot | TrendGuard | BTC conservé |
| --- | --- | --- | --- | --- |
| 2018-2022 | Calmar 1,49 ; +49,5 %/an ; −33,2 % ; 171 trades | 1,49 ; +45,4 %/an ; −30,4 % ; 150 | 1,62 ; +41,2 %/an ; −25,4 % ; 138 | 0,05 ; +4,3 %/an ; −81,2 % |
| Depuis 2023 | 0,97 ; +35,2 %/an ; −36,2 % ; 218 | 0,96 ; +35,1 %/an ; −36,5 % ; 194 | 0,95 ; +32,0 %/an ; −33,6 % ; 180 | 0,75 ; +39,9 %/an ; −53,0 % |
| Jamais vue | +29,7 % ; 21 trades | +22,3 % ; 17 | +9,5 % ; 12 | −20,5 % |

Verdict : la règle du bot tient (moins bien sur 2018-2022). La période jamais
vue, plus favorable, est trop courte pour juger.

**Modèle local.** Environ 1 min par passage. Au premier essai, il a ajouté
deux règles que l'exemple ne dit pas : « vente sous la moyenne 20 jours » (la
vidéo ne parle de moyenne que pour acheter) et « prix au-dessus de la moyenne
200 » (la vidéo dit « la moyenne 50 au-dessus de la 200 »). Le vérificateur
les laissait passer. Corrigé : bon sens de la phrase, lecture des motifs
(test `test_the_checker_wants_the_right_side_and_the_patterns_reading`).

**L'œil.** Vidéo fabriquée de 45 s : un graphique en chandeliers et trois
règles écrites à l'écran. RapidOCR lit le texte en 25 s (chargement compris),
et les motifs en tirent les trois règles : cassure des 20 jours, stop à 2 ×
l'ATR, vente sous le plus bas des 10 jours. Le modèle de vision
(`abliterant/qwen3.5-rana`) décrit juste le graphique et ses règles, mais en
172 s par image : c'est l'étape la plus lente (3 images décrites au plus,
environ 9 minutes). Sa description disait « pas de MM, RSI, MACD,
Bollinger… », où les motifs lisaient un MACD et une bande de Bollinger.
Corrigé : une règle niée n'est pas une règle (test
`test_a_rule_said_in_the_negative_is_not_a_rule`). Aussi ajouté : « la
moyenne 50 au-dessus de la moyenne 200 » se lit sans le mot « mobile », et
« en moyenne 20 trades » n'est pas une moyenne mobile.

**Une vraie vidéo.** « Voici la stratégie de trading qui m'a rendu
rentable », chargée par le propriétaire dans l'Atelier. La méthode : des
zones d'offre et de demande tracées à la main, la direction en 4 h, les
entrées en 5 minutes, un stop serré au-dessus de la bougie de rejet, un
objectif de 3 à 5 fois le risque, et des achats comme des ventes à
découvert. 916 lignes de transcription, 12 images, environ 10 minutes par
passage sur ce PC. Les sept premiers passages ont révélé des erreurs ;
chacune est corrigée, avec son test. Le 8ᵉ n'en a plus trouvé.

| Passage | Erreur trouvée | Correction |
| --- | --- | --- |
| 1 | gardées à tort : « vente après 3 jours » (tiré de « 2 à 3 bougies d'indécision ») ; « stop à 5,24 × la volatilité » (l'outil de position du graphique, « Stop: 5,24 (0,122 %) », un écart de prix lu par RapidOCR) ; une cassure prouvée par « observer les sommets et les creux » ; le stop serré non signalé | chaque brique exige son unité, et l'écart dit sa raison ; stop serré dit ou affiché ; alerte « Stop non traduit » |
| 2 et 3 | « Alors je suis sur un ratio » / « théorique » / « de 1 pour 3. » : Whisper coupe la phrase, et les motifs ne lisaient pas l'objectif | phrase lue sur trois lignes ; un nombre ne compte que dans sa phrase |
| 4 | une bande de Bollinger lue dans ce que le modèle de vision ne voyait pas (« Pas de moyennes mobiles, RSI, MACD, bandes de Bollinger discernables ») ; le type « cassure {jours} » (gabarit de l'invite recopié par le modèle local) écarté | la négation porte sur toute l'énumération ; le type est lu sans le gabarit |
| 5 | un MACD lu dans une supposition (« peut-être RSI ou MACD, mais pas de label ») ; une preuve réduite à « avant une cassure » | une supposition n'affirme rien ; la preuve est la phrase entière |
| 6 | « chandeliers japonais » (les bougies) lus comme un stop suiveur « Chandelier Exit » ; « les trois bandes de volume, avec celle du milieu » comme un retour à la moyenne | « chandelier exit » seulement ; le milieu d'une bande seulement ; un indicateur nommé par le modèle de vision sans son réglage n'est pas une règle |
| 7 | l'alerte disait « Cadence 4h » : 4 h, 1 h et 5 min dits autant de fois, et l'ordre de lecture décidait | à égalité, l'unité la plus courte, celle des entrées |

Ce qui se traduit en briques : achat sur une cassure (« Breakout structure,
c'est une cassure de structure », 20 jours, valeur usuelle), vente à 3 fois
le risque (« ratio de 1 pour 3 ») et stop du bot (3 × la volatilité), faute
de brique pour un stop au-dessus d'une bougie. Rejeu des 7ᵉ et 8ᵉ passages
(mêmes règles, mêmes chiffres) :

| Période | Vidéo telle quelle | Vidéo + régime du bot | TrendGuard | BTC conservé |
| --- | --- | --- | --- | --- |
| 2018-2022 | Calmar 0,41 ; +21,7 %/an ; −52,6 % ; 305 trades | 0,70 ; +24,7 %/an ; −35,3 % ; 194 | 1,62 ; +41,2 %/an ; −25,4 % ; 138 | 0,05 ; +4,3 %/an ; −81,2 % |
| Depuis 2023 | 0,56 ; +18,5 %/an ; −32,7 % ; 275 | 0,87 ; +28,7 %/an ; −32,9 % ; 226 | 0,95 ; +32,0 %/an ; −33,6 % ; 180 | 0,75 ; +39,9 %/an ; −53,0 % |
| Jamais vue | +4,9 % ; 30 trades | +20,4 % ; 25 | +9,5 % ; 12 | −20,5 % |

Verdict : la règle du bot tient. Ce rejeu ne teste pas la méthode telle
qu'elle se pratique (5 minutes, zones tracées à la main, ventes à
découvert, stop au-dessus de la bougie de rejet) : seulement ce qui s'en
traduit en briques journalières. Alertes : stop non traduit, stop serré
(dit dans la vidéo ; affiché à 0,122 % du prix sur une image des premiers
passages, les frais aller-retour en mangeraient 328 % du risque), cadence courte. Le
modèle local a proposé de 1 à 9 règles selon le passage : les motifs et le
vérificateur restent la base. La leçon est dans la bibliothèque ; rien ne
change dans le bot.

## Fichiers

- `trendguard/video_strategie.py` : les sept agents, le rapport, la commande.
- `data_atelier/strategies/` : les analyses (20 gardées ; une analyse part avec
  sa vidéo).
- `panel/atelier.py`, `panel/server.py` (`POST /api/atelier/strategie`),
  `panel/static/js/pages/atelier.js` : la carte et le bouton.
- `panel/conseiller.py` : la proposition « stratégie », jamais appliquée d'un
  bouton.
- Tests : `tests/test_video_strategie.py`, `tests/web/atelier.spec.js`.
