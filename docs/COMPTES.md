# Vos comptes : Démo, Live et capital du bot

Demande du propriétaire (29/12/2026) : un bouton Démo pour s'entraîner avec un
compte de 10 000 dollars, un bouton Live relié à son vrai compte chez Binance,
et un compte à part pour le bot, le « capital du bot ».

## En bref

| Compte | Ce qu'il contient | Qui s'en sert |
| --- | --- | --- |
| **Démo** | de l'argent fictif : 10 000 USDT, ou la somme de votre choix | le bot, aux vrais prix de Binance, sans aucun ordre réel |
| **Live** | votre argent, chez Binance | vous ; et le bot, dans la limite de son capital |
| **Capital du bot** | la somme que vous lui confiez dans l'un ou l'autre | le bot seul, avec ses gains et ses pertes |

- **Un seul compte est en service à la fois.** Le bouton coloré, en haut de
  chaque page, dit lequel.
- **Les deux boutons montrent, ils ne changent rien** : ils ouvrent la page
  « Comptes » sur leur compte.
- **Passer en Live est votre geste.** Cinq étapes doivent être faites, puis une
  phrase recopiée. Ni le bot, ni Rachelle, ni une mise à jour ne le font.
- **Aucun verrou de l'argent réel n'a été retiré.** La page les explique et les
  vérifie ; elle n'en ouvre aucun.

Un USDT vaut à très peu près un dollar : le compte Démo de 10 000 USDT est le
compte de 10 000 dollars demandé.

## Le compte Démo

Le bot y achète et y vend comme en vrai : mêmes prix, mêmes frais, même règle.
Rien n'est envoyé à Binance.

- **Changer la somme** : de 100 à 1 000 000 USDT. Un nouvel essai commence, aux
  gains remis à zéro. L'ancien est gardé dans « Essais terminés ».
- **Recommencer** : un nouvel essai à la même somme.
- **Ce que cela coûte** : les soixante jours d'essai demandés avant le Live
  repartent de zéro. C'est pourquoi le bouton demande une confirmation.
- **Vos sections** (devises, matières premières, indices, actions,
  obligations) ont leur propre portefeuille fictif. Un bouton propose de lui
  donner la même somme ; il ne change jamais seul.
- **Vos propres ordres** se passent ailleurs, dans une bourse fictive à part
  ([`TRADING_MANUEL.md`](TRADING_MANUEL.md)) : ils ne touchent ni au compte Démo
  du bot, ni à ses soixante jours d'essai.

## Le capital du bot

C'est la seule somme dont il dispose. Il n'achète qu'avec elle, plus ses gains
et moins ses pertes. Au reste du compte, il ne touche jamais.

| | En Démo | En Live |
| --- | --- | --- |
| Au départ | tout le compte | rien : à fixer par vous |
| Au moins | 100 USDT | 100 USDT |
| Changer la somme | un nouvel essai commence | ses positions restent, ses gains se comptent depuis la nouvelle somme |
| Pendant qu'il est en service | libre | la page ne sait que la baisser ; l'augmenter demande d'écrire `TG_MAX_CAPITAL` dans `.env` |

Un exemple : vous avez 3 000 USDT chez Binance et vous en confiez 500 au bot.
S'il en gagne 40, il dispose de 540. S'il en perd 60, il dispose de 440. Les
2 500 autres restent à vous, quoi qu'il fasse.

## Avant le Live : cinq étapes

La page les montre dans l'ordre et dit ce qui manque. Une étape que le panneau
ne peut pas vérifier n'est pas une étape faite.

1. **Votre compte Binance est relié.** Créez sur Binance une clé API avec la
   lecture et le trading Spot, sans droit de retrait. Saisissez-la vous-même
   dans un terminal (`python trendguard_bot.py set-keys`) : rien ne s'affiche.
   Une clé déjà montrée à quelqu'un, ou collée dans une conversation, est
   refusée.
2. **La clé achète et vend, jamais ne retire.** Le bot lit ses droits chez
   Binance. Un droit de retrait, d'emprunt ou de transfert ferme le Live.
3. **Le capital du bot est fixé.** 100 USDT au moins, présents sur le compte.
4. **Le bot a fait ses preuves en Démo.** C'est la porte du réel : soixante
   jours d'essai, dix trades clos, une sécurité sans défaut, une vérification
   sans ordre réussie… Le bot la mesure chaque jour
   ([`DEPLOIEMENT_REEL.md`](DEPLOIEMENT_REEL.md)).
5. **Vos deux verrous sont écrits, de votre main**, dans le fichier `.env`. Le
   panneau affiche les deux lignes à recopier ; il refuse de les écrire.

Quand les cinq sont faites, recopiez « PASSER EN LIVE » et validez. Tout est
vérifié une seconde fois, puis :

1. le bot finit son cycle et s'arrête en Démo ;
2. le compte Live est mis en service, et le panneau se rouvre ;
3. le bot attend votre clic sur **AUTO** : il n'achète rien avant.

Vos choix de cryptos et de sections vous suivent d'un compte à l'autre.

## Revenir en Démo

Un bouton suffit, avec confirmation. Il est refusé tant que le bot tient une
position réelle : quelqu'un doit surveiller ses stops. Une fois les positions
vendues, le retour est possible, et votre essai Démo reprend où il était.

## D'où régler quoi

| | Sur l'ordinateur du bot | Du téléphone, avec le mot de passe |
| --- | --- | --- |
| Voir les trois comptes | oui | oui |
| Régler le compte Démo | oui | oui |
| Fixer le capital du bot en Live | oui | non |
| Passer en Live, revenir en Démo | oui | non |
| Saisir une clé, écrire les verrous | dans un terminal et dans `.env`, jamais dans la page | non |

## Votre vie privée

- La clé reste sur l'ordinateur du bot. Elle ne s'affiche nulle part, et la page
  ne la reçoit jamais.
- La lecture du compte Binance ne peut passer aucun ordre : toutes les
  fonctions d'ordre sont remplacées par une erreur avant la première requête.
- Rachelle sait quel compte est en service et ce qui manque avant le Live.
  Elle ne connaît jamais ce que contient votre compte Binance, car une réponse
  approfondie peut passer par une IA en ligne.

## Commandes

```text
python trendguard_bot.py comptes                    # vos comptes, et ce qui manque avant le Live
python trendguard_bot.py comptes demo 10000         # la somme du compte Démo (nouvel essai)
python trendguard_bot.py comptes demo 10000 --recommencer
python trendguard_bot.py comptes capital 500        # le capital du bot dans le compte en service
python trendguard_bot.py comptes live               # passer en Live (cinq étapes, puis la phrase)
python trendguard_bot.py comptes retour             # revenir en Démo
```

## Réglages

| Réglage | Rôle |
| --- | --- |
| `RUN_MODE` | le compte en service : `paper` (Démo) ou `live` |
| `TG_PAPER_CAPITAL` | la somme du compte Démo |
| `TG_PAPER_MAX_CAPITAL` | le capital du bot en Démo ; 0 : tout le compte |
| `TG_MAX_CAPITAL` | le capital du bot en Live |

Dans le code et les documents techniques, le compte Démo garde son nom
d'origine, « paper ». Un réglage donné au lancement du programme (Docker,
terminal) l'emporte sur `.env` : la page le dit et ne l'écrit pas.

Avec `BINANCE_TESTNET=true`, le compte Live est celui du testnet, l'argent
fictif de Binance. Les cinq étapes sont les mêmes.

## Où c'est écrit

| Fichier | Rôle |
| --- | --- |
| [`trendguard/comptes.py`](../trendguard/comptes.py) | les règles : sommes, étapes, changement de compte, commande |
| [`trendguard/compte_binance.py`](../trendguard/compte_binance.py) | la lecture de Binance, sans ordre possible |
| [`panel/comptes.py`](../panel/comptes.py) | la page : lecture au plus une fois par minute, droits, issue du dernier changement |
| [`panel/rachelle_comptes.py`](../panel/rachelle_comptes.py) | ce que Rachelle en dit |

Tests : `tests/test_comptes.py`, `tests/test_comptes_panneau.py`,
`tests/test_rachelle_comptes.py` et `tests/web/comptes.spec.js`. Droits :
[`MOTEUR_AUTORISATION.md`](MOTEUR_AUTORISATION.md).
