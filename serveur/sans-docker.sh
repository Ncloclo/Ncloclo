# shellcheck shell=bash
# Le bot sans Docker (docs/SERVEUR.md) : un service de systemd (trendguard.service),
# sous le compte « trendguard ». La commande « trendguard » lit ce fichier quand ce
# service existe : mêmes commandes, mêmes messages, d'autres moyens.
COMPTE=trendguard
FICHIERS=/var/lib/trendguard
PYTHON="$DOSSIER/.venv/bin/python"

en_marche() { systemctl is-active --quiet trendguard; }

bot() { sudo -u "$COMPTE" env TG_DOSSIER="$FICHIERS" TG_SERVEUR=true "$PYTHON" "$DOSSIER/trendguard_bot.py" "$@"; }

seul() { bot "$@"; }

journal() { journalctl --unit trendguard --follow --lines "$1" --output cat; }

fichiers() { printf '%s\n' "$FICHIERS"; }

partir() {
  local essai
  systemctl start trendguard
  for essai in $(seq 1 $((ATTENTE / 5))); do
    if bot serveur sante > /dev/null 2>&1; then return 0; fi
    sleep 5
  done
  return 1
}

arreter() {
  dire "Le bot finit son cycle et s'arrête (une minute et demie au plus)…"
  systemctl stop trendguard
}

# Une nouvelle version : ses bibliothèques, puis un nouveau départ.
construire() { "$PYTHON" -m pip install --quiet -r "$DOSSIER/requirements-docker.txt"; }
garder() { :; }
remettre() { construire; }
menage() { :; }
relancer() { systemctl stop trendguard && partir; }

internet() { arret "Cette commande demande Docker (docs/SERVEUR.md). Sans lui, le panneau s'ouvre depuis votre PC : serveur ouvrir"; }
ia() { arret "Cette commande demande Docker (docs/SERVEUR.md). Sans lui, installez Ollama vous-même, puis : trendguard serveur modele $*"; }
