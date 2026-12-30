# Trading auto

Demande du propriétaire (30/12/2026) : un bouton « pour le trading auto, qui
permet au bot, aux modèles d'IA locaux et aux modèles d'IA du nuage de
s'organiser à travers plusieurs agents experts, spécialisés en trading, adoptant
les meilleures stratégies et techniques et s'améliorant au fur et à mesure ».

## En bref

- **Une équipe d'agents, une réunion par jour, une bourse fictive.** Elle achète
  et vend seule, sur les six sections, 10 000 USDT fictifs au départ.
- **Une technique par section**, choisie par une étude, pas par une opinion :
  dix-huit façons d'acheter et sept de vendre, éprouvées depuis 2000
  ([TECHNIQUES.md](TECHNIQUES.md)). Une section où rien ne gagne reste en
  dehors.
- **Les IA conseillent, elles ne décident pas.** Chaque avis est noté vingt
  séances plus tard. Une voix ne compte que lorsqu'elle a fait ses preuves, et
  ne sait que réduire un achat.
- **Rien n'est promis.** La page compare toujours l'équipe à la technique seule,
  à la règle du bot et au bitcoin gardé.
- **Aucun ordre réel.** L'essai du bot et votre compte Binance ne sont jamais
  touchés.

Pour l'ouvrir : le bouton « Trading auto » en haut de chaque page, ou l'onglet
du même nom. L'équipe est en pause tant que vous ne l'avez pas mise en service.

## Ce que suit chaque section

D'après l'étude du 30/12/2026 :

| Section | Technique | Pourquoi |
| --- | --- | --- |
| Cryptos, parmi les trente plus échangées | la règle du bot | aucune ne fait mieux dans les deux époques de vérification |
| Matières premières | la règle du bot | idem |
| Indices | la règle du bot | idem |
| Actions | force relative, à l'essai : acheter chaque mois celles qui ont le plus monté en un an, vendre sous la moyenne de 50 séances | la règle du bot n'y passe pas les épreuves |
| Devises | aucune | rien ne gagne après frais |
| Obligations | aucune | rien ne gagne après frais |

« À l'essai » veut dire : assez pour être suivie en argent fictif, pas assez
pour être crue. Aucune technique n'a réussi toutes les épreuves, pas même la
règle du bot.

## Qui fait quoi

| Agent | Son travail | Ce qu'il ne peut pas faire |
| --- | --- | --- |
| Veilleur des cours | vérifier que les clôtures du jour sont arrivées, section par section | faire acheter sur un cours ancien |
| Six spécialistes | appliquer la technique de leur section : achats proposés, stops qui montent, ventes | choisir leur technique |
| Contradicteur | chercher ce qui parle contre un achat : hausse précipitée, année en baisse, valeur agitée, même pari qu'une position tenue | bloquer seul un achat |
| Modèles d'IA | lire les faits publics d'une valeur et dire « pour », « contre » ou « sans avis » | passer un ordre, voir votre bourse |
| Gestionnaire du risque | fixer la somme, ou refuser | dépasser ses plafonds |
| Exécutant | passer les ordres fictifs, avec les frais de chaque marché | acheter sans stop |
| Auditeur | noter les avis, suivre les techniques, suspendre celle qui déçoit | effacer une mauvaise note |

Le modèle de ce PC répond d'abord ; une IA en ligne n'est interrogée que si vous
avez saisi sa clé et permis le partage des sujets, dans le budget du jour de
l'Atelier. Elle ne reçoit que des chiffres publics et des titres de presse,
jamais vos positions ni vos sommes.

## Une journée

1. **00:20 UTC** : le suivi du jour a lu les clôtures de la veille. En retard,
   elles sont attendues trois heures, puis la réunion se tient avec les seules
   sections à jour.
2. Chaque spécialiste relit ses positions, séance par séance. Le PC est resté
   éteint trois jours ? Les trois clôtures sont jugées dans l'ordre.
3. Les idées d'achat passent devant les conseillers, puis devant le gestionnaire
   du risque.
4. Les ordres partent : tout de suite pour une crypto, à la prochaine ouverture
   pour une place fermée.
5. Le compte rendu s'écrit : qui a dit quoi, ce qui a été acheté, refusé, vendu,
   et pourquoi.

## Les règles du risque

Celles du bot, section par section :

- une part égale de la bourse pour chaque section suivie ;
- 1 % de cette part risqué par achat, jusqu'au stop de départ (3 × la
  volatilité) ;
- 8 positions et 6 % de risque cumulé par section, 25 % de sa part au plus sur
  une valeur ;
- un stop de clôture qui ne fait que monter, et un stop catastrophe plus bas,
  qui veille en continu ;
- aucun achat après une perte de 8 % en un jour ;
- jamais de levier, jamais de vente à découvert.

Certaines valeurs sont écartées d'office, parce que personne ne pourrait les
tenir : le gaz naturel et le blé (le fonds qui les suit perd 25 % et 10 % par an
face au cours affiché), la lire turque, le rand, le peso mexicain et le forint
(leurs taux mangent le gain).

## Comment elle s'améliore

- **Les conseillers** : chaque avis rendu est noté, que l'achat ait eu lieu ou
  non. Il faut trente « contre » notés, et qu'ils tombent justes nettement plus
  souvent que le hasard, pour qu'une voix soit comptée. Elle se perd de la même
  façon.
- **Les techniques** : leurs trades sont comparés à ce que l'étude annonçait.
  Une technique qui fait bien moins est surveillée (achats réduits de moitié),
  puis suspendue si elle perd.
- **L'étude** se rejoue sur des données neuves : `python -m
  research.techniques`. Un choix ne change que par elle.

L'équipe ne change jamais la règle du bot. Une technique ne pourrait servir le
capital du bot qu'après quatre-vingt-dix jours de suivi fictif, une étude
dédiée, et votre accord.

## Ce qu'il faut en attendre

- **Des semaines sans achat** : plusieurs techniques décident une fois par mois.
- **Des pertes** : la plupart de ces techniques perdent plus souvent qu'elles ne
  gagnent, et vivent de quelques longs mouvements.
- **Des écarts avec l'étude** : dividendes et intérêts ne sont pas comptés,
  certains cours arrivent en retard, et l'avenir ne ressemble pas au passé.

## Pour les développeurs

| Module | Son métier |
| --- | --- |
| `trendguard/equipe.py` | l'équipe : sa mémoire, sa réunion, le risque, les ordres |
| `trendguard/equipe_specialiste.py` | une section : ses valeurs, ses positions jugées, ses idées |
| `trendguard/equipe_avis.py` | le contradicteur et les IA (invite `equipe.avis`) |
| `trendguard/equipe_notes.py` | les avis notés, les voix, la santé des techniques |
| `trendguard/equipe_choix.py` | la technique de chaque section, écrite par l'étude |
| `trendguard/labo_moteur.py`, `techniques.py`, `labo_epreuves.py` | le banc d'essai, les techniques, les épreuves |
| `panel/equipe.py` | la page (`/api/auto`), et le fil qui réunit l'équipe |

- **Le même code partout** : la poche d'une section (`labo_moteur.Till`) décide
  de la même façon dans l'étude et le soir de la réunion ;
  `tests/test_equipe.py` le vérifie jour après jour.
- **Fichiers** : `….auto.json` (la bourse) et `….equipe.json` (la mémoire), à
  côté de la base du compte Démo.
- **La réunion dure** : les IA prennent leur temps, et la page ne les attend
  jamais.
