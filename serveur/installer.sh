#!/usr/bin/env bash
# Installe le bot sur un serveur neuf (docs/SERVEUR.md) : Ubuntu 22.04 ou plus
# récent, Debian 12 ou plus récent, sur processeur Intel, AMD ou ARM.
#
#   sudo git clone https://github.com/Ncloclo/Ncloclo.git /opt/trendguard
#   sudo /opt/trendguard/serveur/installer.sh
#
# Il installe Docker depuis son dépôt officiel, construit l'image du bot, le
# lance, et pose la commande « trendguard ». Le relancer ne casse rien. Le bot
# démarre avec de l'argent fictif, et son panneau n'est ouvert à personne.
set -euo pipefail

DOSSIER="$(dirname "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")")"
MEMOIRE_MIN=1700                     # Mo : en dessous, le bot et son panneau ne tiennent pas
DISQUE_MIN=8                         # Go libres : l'image, l'historique des marchés, une copie de l'image d'avant

dire() { printf '\n%s\n' "$*"; }
arret() { printf '\n❌ %s\n' "$*" >&2; exit 1; }

verifier() {
  [ "$(id -u)" -eq 0 ] || arret "Lancez-le avec les droits d'administration : sudo $0"
  # shellcheck source=/dev/null
  . /etc/os-release
  case "${ID:-}" in
    ubuntu|debian) ;;
    *) arret "Ce serveur est sous ${PRETTY_NAME:-un système inconnu}. Choisissez Ubuntu ou Debian ; ailleurs, installez Docker vous-même puis lancez : docker compose up -d --build" ;;
  esac
  case "$(dpkg --print-architecture)" in
    amd64|arm64) ;;
    *) arret "Ce processeur ($(dpkg --print-architecture)) n'est pas pris en charge : il faut amd64 ou arm64." ;;
  esac
  local libre
  libre="$(df --output=avail -BG "$DOSSIER" | tail -n 1 | tr -dc 0-9)"
  [ "$libre" -ge "$DISQUE_MIN" ] || arret "Il reste $libre Go sur le disque : il en faut $DISQUE_MIN."
}

# Avant tout le reste : sans Binance, le bot ne lit aucun cours, et un serveur mal
# placé ne se répare pas.
binance() {
  local code
  code="$(curl --silent --max-time 15 --output /dev/null --write-out '%{http_code}' https://api.binance.com/api/v3/time || true)"
  case "$code" in
    200) dire "✓ Binance répond depuis ce serveur." ;;
    451|403) arret "Binance refuse l'endroit où est ce serveur (code $code). Louez-en un ailleurs : jamais aux États-Unis, au Canada ni aux Pays-Bas (docs/SERVEUR.md). Le bot n'a pas été installé." ;;
    *) arret "Binance ne répond pas depuis ce serveur (code $code) : vérifiez sa connexion, puis relancez." ;;
  esac
}

docker_officiel() {
  if docker compose version > /dev/null 2>&1; then dire "✓ Docker est déjà là."; return; fi
  dire "Installation de Docker, depuis son dépôt officiel…"
  # shellcheck source=/dev/null
  . /etc/os-release
  install -m 0755 -d /etc/apt/keyrings
  curl --silent --show-error --fail --location "https://download.docker.com/linux/$ID/gpg" --output /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  cat > /etc/apt/sources.list.d/docker.sources <<FIN
Types: deb
URIs: https://download.docker.com/linux/$ID
Suites: ${UBUNTU_CODENAME:-$VERSION_CODENAME}
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
FIN
  apt-get update -qq
  apt-get install -y -qq docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
}

# Un petit serveur sans fichier d'échange arrête un programme dès que sa mémoire
# est pleine, par exemple pendant la construction de l'image.
memoire() {
  local total echange
  total="$(awk '/^MemTotal/ {printf "%d", $2 / 1024}' /proc/meminfo)"
  echange="$(awk '/^SwapTotal/ {printf "%d", $2 / 1024}' /proc/meminfo)"
  [ "$total" -ge "$MEMOIRE_MIN" ] || arret "Ce serveur a $total Mo de mémoire : il en faut 2 Go."
  if [ "$total" -lt 3600 ] && [ "$echange" -eq 0 ] && [ ! -e /swapfile ]; then
    dire "Ajout d'un fichier d'échange de 2 Go (/swapfile)…"
    fallocate -l 2G /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=2048 status=none
    chmod 600 /swapfile
    mkswap /swapfile > /dev/null
    swapon /swapfile
    grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
  fi
  # Le bot prend ce qu'il lui faut, et laisse au serveur de quoi répondre.
  local limite=$((total - 500))
  if [ "$limite" -gt 3000 ]; then limite=3000; fi
  grep -q '^TG_MEMOIRE=' "$DOSSIER/.env" || echo "TG_MEMOIRE=${limite}m" >> "$DOSSIER/.env"
}

principal() {
  verifier
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq ca-certificates curl
  binance
  apt-get install -y -qq git nano unattended-upgrades
  docker_officiel
  cd "$DOSSIER"
  grep -qxF "$DOSSIER" <<< "$(git config --global --get-all safe.directory)" ||
    git config --global --add safe.directory "$DOSSIER"
  # Les correctifs de sécurité du système s'installent seuls, chaque nuit.
  printf 'APT::Periodic::Update-Package-Lists "1";\nAPT::Periodic::Unattended-Upgrade "1";\n' > /etc/apt/apt.conf.d/20auto-upgrades
  if [ ! -e .env ]; then
    printf '# Les choix de ce serveur pour Docker Compose. Les clés du bot ne sont pas ici : trendguard set-keys\n' > .env
    chmod 600 .env
  fi
  memoire
  sed -i '/^TG_VERSION=/d' .env
  echo "TG_VERSION=$(git rev-parse HEAD)" >> .env
  chmod +x serveur/trendguard
  ln -sf "$DOSSIER/serveur/trendguard" /usr/local/bin/trendguard
  dire "Construction de l'image du bot (cinq à quinze minutes selon le serveur)…"
  docker compose build --pull trendguard ||
    arret "L'image ne se construit pas ; ce qui a manqué est écrit ci-dessus. Un bot déjà installé continue avec la sienne. Relancez l'installation : si l'échec revient, gardez ces lignes."
  trendguard demarrer || exit 1
  dire "Ils repartent seuls avec le serveur. Un bot neuf travaille avec de l'argent fictif."
  trendguard serveur || true
  dire "Depuis votre PC, dans le dossier du bot :
  python trendguard_bot.py serveur ouvrir   ${SUDO_USER:-root}@adresse-du-serveur     le panneau, dans votre navigateur
  python trendguard_bot.py serveur envoyer  ${SUDO_USER:-root}@adresse-du-serveur     votre essai et ce que le bot a appris"
}

principal "$@"
exit
