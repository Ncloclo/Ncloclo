# Trading manuel

Demande du propriétaire (30/12/2026) : un bouton « pour le trading manuel qui
permet de sélectionner manuellement et de faire du trading manuel en démo comme
en live », et « une plateforme de trading expert avec toutes les commodités
possibles, prenant en compte toutes les sections, toutes les valeurs ».

## En bref

- **Vous décidez, la plateforme exécute.** Vous choisissez la valeur, la somme,
  le stop et l'objectif. Le ticket montre l'avis de la règle du bot ; il ne
  décide jamais à votre place.
- **Toutes les valeurs au même titre** : cryptos, devises, matières premières,
  indices, actions (BRVM comprise) et obligations ont le même ticket, les mêmes
  graphiques et le même bilan.
- **En argent fictif pour l'instant** : une bourse de 10 000 USDT, à part de
  l'essai du bot. L'essai du bot reste ainsi celui de sa seule règle, et ses
  soixante jours avant le Live ne sont pas faussés par vos ordres.
- **Le Live n'est pas encore ouvert ici.** La page le dit, et ce qu'il demandera
  (plus bas).
- **Un bon résultat en Démo ne promet rien.** Le bilan compare toujours vos
  trades au bitcoin gardé sans rien faire, et dit quand ils sont trop peu
  nombreux pour conclure.

Pour l'ouvrir : le bouton « Trading manuel » en haut de chaque page, l'onglet du
même nom, ou « Trader » dans la fenêtre de n'importe quelle valeur.

| Vue | À quoi elle sert |
| --- | --- |
| Trader | graphiques, ticket d'ordre, positions, ordres en attente, journal, carnet d'ordres, listes, alertes |
| Marchés | filtrer et trier toutes les valeurs, carte de chaleur, export pour un tableur |
| Bilan | ce que disent vos trades clos, face au bitcoin |
| Rejeu | s'exercer sur le passé, bougie par bougie, la suite cachée |

## Passer un ordre

| Type d'ordre | Quand il achète |
| --- | --- |
| Au marché | tout de suite, au cours affiché |
| Limite | si le cours descend jusqu'à votre limite, jamais plus cher |
| Stop d'achat | si le cours monte jusqu'à votre seuil : on suit une cassure |
| Stop-limite | armé à votre seuil, puis acheté à votre limite au plus |

- **La somme** s'écrit en USDT, ou se déduit du risque : « 1 % » engage ce qu'il
  faut pour perdre 1 % de la bourse au stop, frais compris, et pas davantage.
- **Le stop** est un cours, ou une distance (« 5 % »). Un bouton propose celui
  de la règle du bot, à trois fois la volatilité.
- **L'objectif** est un cours, une distance (« 10 % »), ou un multiple du
  risque : « 2R » vise deux fois ce que vous risquez.
- **Le stop suiveur** remonte derrière le plus haut, à la distance choisie.
- **La validité** : jusqu'à annulation, un jour, sept jours ou trente jours.
- **Deux ordres liés** : le premier exécuté annule l'autre.
- **Une étiquette et une note** par ordre : le bilan les relit.

Avant de valider, le ticket dit ce que l'ordre représente : quantité, somme,
perte au stop, gain à l'objectif, gain pour 1 risqué, frais aller-retour, seuil
de rentabilité. Seule une impossibilité bloque l'ordre (pas assez d'argent
libre, stop au-dessus de l'achat, somme sous le minimum). Le reste est un
avertissement ; la décision vous appartient :

| Avertissement | Quand |
| --- | --- |
| sans stop | toute la somme est exposée |
| stop serré | les frais dépassent 10 % de ce que vous risquez |
| risque élevé | plus de 2 % de la bourse sur un ordre, ou plus de 6 % sur toutes vos positions |
| grosse position | plus de 25 % de la bourse sur une seule valeur |
| objectif proche | moins de 1,5 visé pour 1 risqué |
| parité fixe | une devise tenue par sa banque centrale bouge à peine |
| coût estimé | aucun accès connu : les frais sont une estimation |

Les seuils de 25 % et de 6 % sont ceux que le bot s'impose. Celui des frais
vient d'une mesure : avec ses stops les plus serrés, le bot y laisse 8,6 % de ce
qu'il risque.

## Sur le graphique

- **Vos niveaux** : l'achat, le stop, l'objectif, les ordres en attente et les
  alertes se voient sur le graphique. Un stop, un objectif ou un ordre se
  déplace à la souris ou au doigt. La croix retire un objectif, un ordre ou une
  alerte ; un stop ne se retire que dans « Gérer », pour qu'un geste ne vous
  laisse pas sans protection.
- **Clic droit** (ou appui long) : acheter à ce cours, y poser un stop, un
  objectif ou une alerte.
- **Un, deux ou quatre graphiques**, chacun avec sa valeur, son unité de temps
  (de 1 minute à 1 semaine), son tracé (bougies, Heikin Ashi, barres, ligne,
  aire), son échelle et ses indicateurs. « Même valeur partout » les accorde.
- **Dessiner** : ligne de tendance, rayon, lignes horizontale et verticale,
  canal, rectangle, retracements de Fibonacci, texte ; une règle pour mesurer un
  mouvement ; un aimant qui accroche les cours de la bougie. Vos dessins sont
  gardés avec la valeur.
- **Comparer** deux valeurs, **enregistrer** le graphique en image.
- **Au clavier** : « / » cherche une valeur, « A » achète, « V » vend, « 1 » à
  « 7 » changent l'unité de temps, « Échap » lâche l'outil, « Suppr » efface le
  dessin choisi.

## Comment un ordre s'exécute

Les cours sont réels ; seul l'argent est fictif. Quand une bougie ne dit pas ce
qui est arrivé d'abord, le pire est retenu :

- le stop et l'objectif touchés dans la même bougie : c'est le stop ;
- une ouverture au-delà du stop : la vente se fait à l'ouverture, plus bas que
  le stop demandé ;
- une limite seulement touchée ne suffit pas : le cours doit passer dessous ;
- le stop suiveur remonte à la fin de chaque bougie, jamais pendant.

| Valeurs | Source des cours | Coût compté par ordre |
| --- | --- | --- |
| cryptos, or, actions vendues par Binance | Binance pour les cryptos, Yahoo pour le reste | 0,2 % : frais 0,1 %, écart 0,1 % |
| fonds et actions de New York | Yahoo | 0,05 % |
| devises, par lot | Yahoo | 0,01 à 0,07 % |
| actions de la BRVM | pages publiques de la BRVM, clôtures seulement | 1,4 %, estimé ([Fluxbourse](https://fluxbourse.com/articles/frais-courtage-brvm-combien-ca-coute-2026)) |
| sans accès connu | Yahoo | 0,1 %, estimé |

- **Cours différés** : l'or et Paris arrivent avec 10 à 15 minutes de retard,
  Tokyo aussi. La page l'écrit à côté du cours, et l'ordre s'exécute au cours
  affiché.
- **Place fermée** : un achat ou une vente attend l'ouverture.
- **PC éteint** : au retour, les bougies manquées sont relues. Un stop touché
  cette nuit-là est vendu à son cours, pas à celui du réveil.
- **Lots** : une devise s'achète par lot entier ; le ticket dit le minimum.

## Marchés, listes et alertes

La vue « Marchés » filtre toutes les valeurs sur ce que le bot mesure chaque
jour : variations, tendance, élan, distance au plus haut, volatilité, avis de la
règle. Des filtres sont prêts ; les vôtres se gardent sous un nom. La carte de
chaleur montre une case par valeur, colorée par rapport à sa propre section :
une devise bouge moins qu'une crypto. Ces chiffres décrivent le passé, ils ne
prédisent rien.

Une alerte prévient, elle n'achète rien. Dix conditions :

- **à tout moment** : cours au-dessus ou en dessous d'un niveau, hausse ou
  baisse depuis la dernière clôture ;
- **à la clôture du jour** : RSI, moyenne, plus haut ou plus bas de plusieurs
  séances.

Elle sonne une fois, ou se réarme (une fois par heure au plus). Un message part
sur vos canaux (Telegram, WhatsApp, e-mail) seulement si vous l'avez coché. Le
panneau doit tourner pour veiller ; s'il était fermé, il relit ce qu'il a
manqué.

## Le bilan

Chaque gain se compte en R : combien de fois ce que vous risquiez au départ. Un
trade perdu au stop vaut environ −1 R.

- **Trente trades au moins** avant de juger une méthode. En dessous, le bilan le
  dit et ne conclut pas. Un trade sans stop n'a pas de risque de départ, donc
  pas de R : il ne compte pas dans ces trente.
- **La marge d'erreur** de la moyenne est affichée. Tant qu'elle comprend zéro,
  la chance peut encore tout expliquer.
- **Avec ou contre la règle du bot** : son avis est gardé avec chaque achat,
  pour voir si vous faites mieux en la suivant ou en vous en écartant.
- **Par section, par sortie, par type d'ordre, par étiquette** : ce qui vous
  réussit, et ce qui vous coûte.
- **Face au bitcoin** gardé sans rien faire, sur la même période.
- **Rachelle** répond à « Où en est mon trading manuel ? » : elle lit votre
  bourse, jamais vos étiquettes ni vos notes, et ne passe aucun ordre.
- **Export** pour un tableur. « Recommencer » ouvre une nouvelle bourse, de 100
  à 1 000 000 USDT ; l'ancienne est archivée.

## Le rejeu

Choisissez une date, ou laissez faire le hasard : le graphique s'arrête là, et
vous avancez bougie par bougie. Vos achats passent par le même moteur et les
mêmes frais que votre bourse. « À l'aveugle » cache la valeur et la date, pour
que votre mémoire ne vous aide pas. Rien n'est gardé, et votre bourse ne bouge
pas.

## Ce que la plateforme ne fait pas

- **Ni vente à découvert, ni levier** : la bourse reste au comptant, sans dette,
  comme le compte du bot.
- **Aucune donnée de TradingView** : ses conditions l'interdisent
  ([TRADINGVIEW.md](TRADINGVIEW.md)). Les graphiques viennent de sa bibliothèque
  libre, avec sa mention.
- **Le carnet d'ordres** ne se lit que pour les cryptos : les autres places ne
  publient pas le leur gratuitement.
- **Les petites unités de temps** (1 à 15 minutes) servent à placer un ordre,
  pas à trader à cette cadence : dans les essais du bot sur le bitcoin, avec un
  stop à 0,4 %, les frais mangeaient la moitié du risque et toutes les
  stratégies perdaient.
- **Les dividendes, les intérêts et le portage** (l'écart de taux entre deux
  monnaies) ne sont pas comptés.

## Et l'argent réel ?

Aucun ordre réel ne part de cette page aujourd'hui. Quand le Live y sera ouvert,
il demandera :

1. le compte Live en service, après ses cinq étapes ([COMPTES.md](COMPTES.md)) ;
2. l'ordinateur où tourne le bot : jamais d'ordre réel depuis le téléphone ;
3. un récapitulatif à confirmer pour chaque ordre, avec sa somme, son risque et
   ses frais ;
4. une valeur que Binance vend au comptant. Les autres sections se tradent chez
   un courtier.

## Pour les développeurs

| Module | Son métier |
| --- | --- |
| `trendguard/manuel_moteur.py` | ce que le marché fait d'un ordre, bougie après bougie ; ni réseau, ni fichier, ni horloge |
| `trendguard/manuel.py` | la bourse : son fichier, ses ordres, ses positions |
| `trendguard/manuel_controle.py` | ce qui est refusé, ce qui est signalé |
| `trendguard/manuel_bilan.py`, `manuel_export.py` | le bilan, le fichier pour tableur |
| `trendguard/manuel_rejeu.py` | le rejeu sur le passé |
| `trendguard/reperes.py` | alertes, listes, dessins |
| `trendguard/instruments.py`, `bougies.py` | source, coût et lot de chaque valeur ; bougies hors cryptos |
| `panel/plateforme.py` | ce que demande la page (`/api/trading`) |
| `panel/plateforme_cours.py`, `plateforme_moteur.py` | les cours, et le battement qui fait vivre les ordres |
| `panel/static/js/trading/` | la page, une partie par fichier ; `bureau.js` les relie |

- **Fichiers** : `….manuel.json` et `….manuel-reperes.json`, à côté de la base
  du compte Démo. Ils suivent les sauvegardes et le déménagement vers un
  serveur.
- **Un seul programme écrit** : un second panneau ne fait que lire, et le dit.
- **Aucun ordre réel** : ces modules ne connaissent ni Binance avec une clé, ni
  `bot_execution` ; `gouvernance.reach` le vérifie.
- **Changer le moteur** : faire passer `tests/test_manuel_moteur.py`, écrit cas
  par cas ; puis `tests/web/trading.spec.js`, qui refait les gestes dans Chrome.
