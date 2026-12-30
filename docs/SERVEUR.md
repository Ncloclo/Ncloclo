# Le bot sur un serveur distant

Demande du propriétaire (29/12/2026) : préparer tout le projet pour un
hébergement cloud à distance. Un serveur est un ordinateur loué, allumé jour et
nuit. Le bot y tourne sans votre PC, et vous ouvrez son panneau d'où vous êtes.

## En bref

- **Tout le projet y va** : le bot, son panneau, l'Atelier, l'École, Rachelle
  et, si le serveur est assez grand, un modèle d'IA local.
- **Votre essai vous suit.** Une commande l'envoie de votre PC au serveur, avec
  ce que le bot a appris. Vos clés ne partent jamais.
- **Personne d'autre n'y entre.** Rien n'est ouvert à Internet au départ : vous
  y accédez par une liaison chiffrée, depuis votre PC.
- **Depuis votre téléphone** aussi, si vous le voulez : une commande ouvre une
  adresse protégée par un mot de passe.
- **L'argent réel garde tous ses verrous**, plus un : il ne se règle que par la
  liaison chiffrée, jamais par l'adresse ouverte à Internet.
- **Les résultats ne changent pas.** Un serveur évite les coupures de votre PC ;
  il ne rend pas la règle meilleure.

Six étapes, dans l'ordre. Les commandes du serveur commencent par `trendguard`,
celles de votre PC par `.venv\Scripts\python trendguard_bot.py`, depuis le
dossier du bot.

## 1. Louer le serveur

Chez n'importe quel hébergeur, demandez un « VPS » (serveur privé virtuel) avec
**Ubuntu 24.04**, sur processeur Intel, AMD ou ARM. Ubuntu 22.04 et Debian 12
conviennent aussi.

| Ce que vous voulez | Mémoire | Processeurs | Disque |
| --- | --- | --- | --- |
| le bot, son panneau, l'École | 2 Go | 1 ou 2 | 25 Go |
| la même chose, avec des vidéos et des vocaux à lire | 4 Go | 2 | 40 Go |
| la même chose, avec un modèle d'IA local | 12 à 16 Go | 4 ou plus | 60 Go |

**Le lieu compte.** Binance refuse des pays entiers. Ne louez jamais aux
États-Unis, au Canada ni aux Pays-Bas ; ce sont, avec Cuba, l'Iran, la Corée du
Nord, la Crimée, Donetsk et Louhansk, les endroits de
[sa liste](https://www.binance.com/en/about-legal/list-of-prohibited-countries)
(lue le 29/12/2026). La France et l'Allemagne n'y sont pas. Même là, un
hébergeur peut être refusé : le programme d'installation le demande
à Binance en premier, et s'arrête avant d'installer le bot si la réponse est
non.
Choisissez donc une location à l'heure ou au mois.

**Une offre gratuite existe**, chez Oracle (« Always Free ») : 2 processeurs
ARM,
12 Go de mémoire et 200 Go de disque
([conditions](https://docs.oracle.com/en-us/iaas/Content/FreeTier/freetier_topic-Always_Free_Resources.htm),
lues le 29/12/2026). Oracle peut reprendre un serveur gratuit qu'il juge
inactif : gardez une copie chez vous (étape 5). Le lieu se choisit à
l'inscription, une fois pour toutes.

**Votre clé d'entrée.** L'hébergeur demande une « clé SSH ». Sur votre PC, dans
PowerShell :

```powershell
ssh-keygen -t ed25519
Get-Content "$env:USERPROFILE\.ssh\id_ed25519.pub"
```

La seconde commande affiche la clé **publique**, une ligne qui commence par
`ssh-ed25519` : c'est elle que l'on colle chez l'hébergeur. Le fichier sans
`.pub` est la clé privée : ne la donnez à personne.

L'hébergeur vous donne alors une adresse et un compte, par exemple
`ubuntu@203.0.113.7` ou `root@203.0.113.7`. Tout ce qui suit s'en sert.

## 2. Installer le bot

Entrez dans le serveur, puis lancez l'installation :

```bash
ssh ubuntu@203.0.113.7
sudo apt-get update && sudo apt-get install -y git
sudo git clone https://github.com/Ncloclo/Ncloclo.git /opt/trendguard
sudo /opt/trendguard/serveur/installer.sh
```

Le programme vérifie le système, le disque et Binance, installe Docker, prépare
le bot et le démarre. À la fin, il dit ce que le serveur permet. Le relancer ne
casse rien.

Le bot tourne avec de l'argent fictif : 10 000 USDT, sur vingt et une cryptos.
L'étape 4 le remplace par votre essai.

## 3. Ouvrir son panneau depuis votre PC

```powershell
.venv\Scripts\python trendguard_bot.py serveur ouvrir ubuntu@203.0.113.7
```

Votre navigateur s'ouvre sur le panneau du serveur, reconnaissable à son badge
« SERVEUR ». La liaison passe par SSH : elle est chiffrée, et elle se ferme avec
Ctrl+C. Le bot, lui, continue.

Le panneau de votre PC et celui du serveur peuvent rester ouverts en même temps.

## 4. Envoyer votre essai et ce que le bot a appris

```powershell
.venv\Scripts\python trendguard_bot.py demenager
.venv\Scripts\python trendguard_bot.py serveur envoyer ubuntu@203.0.113.7
.venv\Scripts\python trendguard_bot.py stop
.venv\Scripts\python trendguard_bot.py autostart off
```

La première commande montre ce qui partirait, et sa taille. La deuxième
l'envoie. Les deux dernières arrêtent le bot de votre PC : deux bots qui
avancent chacun de leur côté ne feraient plus un seul essai.

| Part | Ne part jamais |
| --- | --- |
| l'essai du compte Démo : positions, trades, décisions, date de début | vos clés et vos mots de passe |
| ce que le bot a appris : cours, notes, bibliothèque, entraînement | les verrous et les limites de l'argent réel |
| l'historique des marchés et vos sections | un compte Live en service |
| les réglages qui valent partout | ce qui est propre à votre PC : adresses, chemins, modèle local |

- **Vos fichiers d'origine** (vidéos, documents) restent sur votre PC. Le bot
  garde ce qu'il y a lu. Pour les envoyer aussi : `--documents`.
- **Rien n'est écrasé.** Ce que l'envoi remplace est rangé à côté, et
  `trendguard demenager annuler` le remet en place.
- **Un essai déjà avancé sur le serveur est protégé** : l'envoi est refusé, sauf
  avec `--remplacer`.

Ensuite, saisissez vos clés **sur le serveur**. Rien ne s'affiche pendant la
saisie, et elles n'en sortent plus :

```bash
trendguard watch set-key gemini     # une IA en ligne, facultatif
trendguard videos cle               # YouTube, facultatif
trendguard set-keys                 # Binance, seulement pour l'argent réel
```

## 5. Garder une copie chez vous

Le serveur sauvegarde sa base chaque nuit, mais sur son propre disque. Une fois
par semaine, depuis votre PC :

```powershell
.venv\Scripts\python trendguard_bot.py serveur sauver ubuntu@203.0.113.7
```

La copie est relue avant de compter, puis rangée dans le dossier `sauvegardes`
de votre PC. Pour la remettre sur un serveur neuf, copiez-la dessus puis lancez
`trendguard demenager importer <fichier>`.

## 6. Ouvrir le panneau sur votre téléphone (facultatif)

Sur le serveur, avec son adresse :

```bash
trendguard internet https://203.0.113.7
```

Le bot demande un mot de passe de douze caractères au moins, obtient un
certificat, puis dit que l'adresse est ouverte. Sur le téléphone, ouvrez-la,
entrez le mot de passe, puis menu du navigateur ▸ « Ajouter à l'écran
d'accueil ». Pour refermer : `trendguard internet non`.

- **Sans nom de domaine**, le certificat vaut six jours et se renouvelle seul.
  Let's Encrypt en délivre gratuitement pour une simple adresse IP depuis
  janvier
  2026
  ([annonce](https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability.html)).
- **Avec un nom de domaine**, faites-le d'abord mener au serveur (enregistrement
  « A » chez votre vendeur de noms), puis écrivez-le à la place de l'adresse.
- **Si l'adresse ne répond pas**, les ports 80 et 443 sont presque toujours
  fermés chez l'hébergeur : pare-feu de son site, « Security List » chez Oracle.

Par cette adresse, on voit tout, on parle à Rachelle, on arrête et on relance le
bot, on règle le compte Démo. On ne peut ni passer en Live, ni changer le
capital réel, ni modifier le code : seulement par l'étape 3.

## Au quotidien

| Pour… | Sur le serveur |
| --- | --- |
| voir où en est le serveur, et ce qu'il reste à faire | `trendguard serveur` |
| voir l'essai | `trendguard status` |
| lire le journal en direct (Ctrl+C pour quitter) | `trendguard journal` |
| installer la dernière version | `trendguard maj` |
| arrêter, relancer | `trendguard arreter`, `trendguard demarrer` |
| modifier un réglage | `trendguard reglages`, puis `trendguard redemarrer` |
| toute autre commande du bot | `trendguard rapport`, `trendguard comptes`… |

**Les mises à jour.** Le panneau annonce une nouvelle version, mais ne
l'installe
pas : c'est vous qui lancez `trendguard maj`. Elle n'est installée que si tous
ses contrôles sont au vert sur GitHub. Si le bot ne donne pas signe de vie
ensuite, la version d'avant revient seule. Vos données ne sont pas touchées.

**Les correctifs du système** s'installent seuls chaque nuit. Quand l'un d'eux
demande un redémarrage, `trendguard serveur` le dit ; après `sudo reboot`, le
bot repart tout seul.

**Un arrêt du serveur** laisse au bot une minute et demie pour finir son cycle.
En Live, ses stops restent posés chez Binance pendant l'arrêt.

## Un modèle d'IA local sur le serveur (facultatif)

```bash
trendguard ia gemma4:e4b-it-qat
```

La commande installe Ollama à côté du bot, télécharge le modèle, puis lui fait
passer le même examen que sur votre PC ; il ne sert que s'il réussit. Sans carte
graphique, il répond lentement, comme sur un PC : choisissez un serveur de 12 Go
de mémoire et de quatre processeurs au moins. `trendguard ia non` l'enlève.

Une IA en ligne ne demande aucune mémoire au serveur, et répond plus vite.

Le réseau de Google DeepMind qui s'entraîne sur vos cours
([`ENTRAINEMENT.md`](ENTRAINEMENT.md)) ne part pas avec l'envoi : il pèse 346 Mo
et se télécharge mieux sur place, avec `trendguard entrainement installer`. Ce
que le bot a appris avec lui, en revanche, a déjà suivi.

## L'argent réel sur un serveur

Rien ne change aux [cinq étapes](COMPTES.md), et deux choses s'ajoutent :

1. **Limitez votre clé Binance à l'adresse du serveur** (« Restreindre l'accès
   aux IP de confiance », sur Binance). `trendguard serveur` donne cette
   adresse.
   Une clé volée ne sert alors à rien ailleurs. Et toujours sans droit de
   retrait.
2. **Un seul bot sur ce compte.** Arrêtez celui de votre PC avant : deux bots
   sur
   un même compte se prendraient leurs ordres. C'est aussi pourquoi un compte
   Live en service ne déménage pas.

Le passage en Live se fait dans le panneau, par la liaison de l'étape 3.

## Ce qui protège le serveur

| Risque | Ce qui est fait |
| --- | --- |
| quelqu'un trouve le panneau | il n'écoute que le serveur lui-même ; aucun port n'est ouvert, sauf si vous lancez `trendguard internet` |
| quelqu'un essaie des mots de passe | essais comptés par visiteur, puis tous ensemble : trop d'erreurs, et plus personne n'entre par Internet pendant dix minutes |
| une page piégée agit à votre place | adresse exacte exigée, cookie réservé à la liaison chiffrée, demandes venues d'un autre site refusées |
| un programme prend la main dans le bot | il tourne sans aucun droit d'administration, dans une image en lecture seule |
| une clé fuit | elles sont dans un fichier lisible par le bot seul, jamais dans l'image, jamais dans un envoi |
| une mauvaise version s'installe | contrôles GitHub au vert exigés, et retour automatique à la précédente |
| le serveur disparaît | votre copie hebdomadaire (étape 5) |

Le code ne se modifie pas depuis le panneau d'un serveur : la page Atelier l'y
montre en lecture seule. Modifiez-le sur votre PC, envoyez-le sur GitHub, puis
lancez `trendguard maj`.

## Ailleurs que sur un VPS

**Sans Docker**, sur un serveur Linux avec Python 3.12 (Ubuntu 24.04 l'a) : le
fichier [`trendguard.service`](../serveur/trendguard.service) lance le bot et
son panneau avec le système, sous un compte à eux.

```bash
sudo apt-get update && sudo apt-get install -y git python3.12-venv
sudo useradd --system --home-dir /var/lib/trendguard --shell /usr/sbin/nologin trendguard
sudo git clone https://github.com/Ncloclo/Ncloclo.git /opt/trendguard && cd /opt/trendguard
sudo git config --system --add safe.directory /opt/trendguard
sudo python3.12 -m venv .venv
sudo .venv/bin/python -m pip install -r requirements-docker.txt
sudo cp serveur/trendguard.service /etc/systemd/system/
sudo ln -s /opt/trendguard/serveur/trendguard /usr/local/bin/trendguard
sudo systemctl enable --now trendguard
```

Tout le reste de cette page vaut alors aussi : `trendguard status`, `trendguard
journal`, `trendguard maj`, l'envoi de votre essai. Seules les commandes
`internet` et `ia` demandent Docker.

**Chez un hébergeur de conteneurs** (qui construit l'image depuis GitHub et
chiffre lui-même l'adresse), quatre réglages à écrire dans son site :

| Réglage | Valeur |
| --- | --- |
| volume permanent | monté sur `/data`, écrit par le compte 10001 |
| `PANEL_PUBLIC_URL` | l'adresse https que l'hébergeur vous donne |
| `PANEL_PASSWORD` | votre mot de passe, douze caractères au moins |
| `PANEL_PUBLIC_HOST` | `0.0.0.0`, et le port public dans `PANEL_PUBLIC_PORT` (8766 au départ) |

Sans volume permanent, tout est perdu à chaque nouvelle version. Un hébergement
qui endort le programme quand personne ne le regarde ne convient pas : le bot
doit tourner sans arrêt. L'argent réel ne s'y règle pas, faute de liaison SSH
jusqu'à la machine.

## Ce qui a été essayé, et ce qui ne l'a pas été

Le 29/12/2026, sur un serveur Ubuntu 24.04 reproduit dans le PC du propriétaire
(processeur Intel, démarrage et connexion SSH comme chez un hébergeur), en
suivant cette page :

| Essai | Résultat |
| --- | --- |
| installation sur un serveur neuf | 7 min 16 s, Docker compris |
| installation relancée | 1 min, rien de perdu |
| premier jour du bot, avec toutes ses études | 1,1 Go de mémoire au plus, 600 Mo ensuite |
| arrêt propre, puis reprise | 4 s, puis 6 s |
| bot et panneau tués net | tous deux de retour en 10 s |
| serveur redémarré | le bot repart seul en 6 s |
| essai envoyé depuis le PC (32 Mo), puis annulé | 24 s ; l'essai d'avant est revenu |
| copie rapportée sur le PC | 27 s |
| panneau ouvert par la liaison SSH | toutes les pages, badge « SERVEUR » |
| adresse ouverte à Internet, sans nom de domaine | 8 s, certificat de six jours |
| téléphone par cette adresse | mot de passe exigé ; argent réel et code refusés |
| la même chose sans Docker | bibliothèques en 85 s, panneau prêt en 4 s |

Le certificat venait d'une autorité d'essai installée à côté, celle que Let's
Encrypt fournit pour cela.

**Pas encore essayé** : un serveur vraiment loué, un processeur ARM (toutes les
bibliothèques du bot existent pour lui), un certificat de Let's Encrypt
lui-même, l'offre gratuite d'Oracle, un modèle d'IA local sur le serveur.

## Pour revenir en arrière

- **Rapatrier l'essai sur votre PC** : `serveur sauver`, puis `demenager
  importer` avec le fichier obtenu, le bot de votre PC arrêté.
- **Tout enlever du serveur** : rendez-le à l'hébergeur, après avoir gardé une
  copie. Pour ne retirer que le bot, dans `/opt/trendguard` :
  `sudo docker compose down` (sans Docker : `sudo systemctl disable --now
  trendguard`). Ses fichiers restent dans le volume `trendguard-donnees` (sans
  Docker : `/var/lib/trendguard`) tant que vous ne les effacez pas.
