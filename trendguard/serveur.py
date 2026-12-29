"""
Le bot sur un serveur distant : ce que ce serveur permet, et qui peut y ouvrir le
panneau (docs/SERVEUR.md).

Sur le serveur, où la commande s'écrit « trendguard » :

    trendguard serveur                      ce que le serveur permet, et ce qu'il reste à faire
    trendguard internet https://…           ouvre le panneau à Internet, avec un mot de passe
    trendguard internet non                 le ferme : il reste votre tunnel SSH
    trendguard ia gemma4:e4b-it-qat         un modèle d'IA local sur ce serveur (« non » : sans lui)
    trendguard maj                          la dernière version, si ses contrôles sont au vert

Depuis votre PC, par SSH (distant.py) :

    python trendguard_bot.py serveur ouvrir   compte@adresse    le panneau du serveur, dans votre navigateur
    python trendguard_bot.py serveur envoyer  compte@adresse    votre essai et ce que le bot a appris
    python trendguard_bot.py serveur sauver   compte@adresse    une copie du serveur, gardée sur ce PC

Ce que le serveur fait tourner (`serveur lancer`, `serveur sante`) est dans
service.py, qui se passe des autres bibliothèques. La commande « trendguard »
elle-même est le programme serveur/trendguard, posé par serveur/installer.sh :
elle s'occupe de Docker, et confie le reste à celle-ci (`adresse`, `modele`,
`controles`).

Le panneau du serveur n'écoute que le serveur lui-même. On y entre par un tunnel
SSH, sans rien ouvrir à personne ; ou par une adresse publique, si vous le voulez :
Caddy la chiffre et transmet, et le panneau exige un mot de passe (entrees.py).
"""

from __future__ import annotations

import argparse
import getpass
import ipaddress
import json
import os
import re
import stat
import sys
import time
from typing import Any, Callable, List, Optional, Sequence
from urllib.parse import urlsplit

import v29

from . import autonomy, market_watch, modeles, registre, report_health, sauvegarde, service
from .config import ENV_FILE, BadSettings, change_settings, load_guard_config_from_env, setting_now
from .systeme import Check, Deps, chk, ci_status, github_json, on_server, public_ip, repo_slug
from .texte import fr, jour

CLOCK = "https://api.binance.com/api/v3/time"
# Où Binance ne sert pas (https://www.binance.com/en/about-legal/list-of-prohibited-countries, lu le 29/12/2026).
CLOSED_TO_BINANCE = "États-Unis, Canada, Pays-Bas, Cuba, Iran, Corée du Nord, Crimée, Donetsk, Louhansk"
LEAST = 12                     # caractères d'un mot de passe ouvert à Internet
LATE = 1.0                     # secondes d'écart avec l'horloge de Binance : au-delà, il refuse les ordres
NO = ("non", "no", "off", "aucun", "aucune")
OLLAMA = "http://127.0.0.1:11434"
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,60}(/[A-Za-z0-9][A-Za-z0-9._-]{0,60}){0,2}(:[A-Za-z0-9._-]{1,60})?")
GREEN, RED, RUNNING, UNKNOWN = 0, 1, 3, 4           # codes de sortie de `serveur controles`, lus par serveur/trendguard
NAME = re.compile(r"(?=.{4,253}$)[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+")
MARKS = {True: "✓", False: "✗", None: "·"}
BAD_ADDRESS = ("PANEL_PUBLIC_URL : l'adresse publique du panneau s'écrit https:// puis le nom de domaine ou l'adresse IP du "
               "serveur, sans rien après (https://bot.example.org).")


def public_address(text: str) -> str:
    """L'adresse publique du panneau, telle que les navigateurs l'écrivent.
    `BadSettings` si elle n'est pas chiffrée, ou dit plus qu'un serveur."""
    try:
        url = urlsplit(text.strip())
        host, port = (url.hostname or "").rstrip("."), url.port
        extra = url.path.strip("/") or url.query or url.fragment or url.username
    except ValueError:
        raise BadSettings(BAD_ADDRESS) from None
    try:
        ip = ipaddress.ip_address(host)
        name = f"[{ip}]" if ip.version == 6 else str(ip)
    except ValueError:
        try:
            name = host.encode("idna").decode("ascii").lower()
        except UnicodeError:
            name = ""
        if not NAME.fullmatch(name):
            raise BadSettings(BAD_ADDRESS) from None
    if url.scheme.lower() != "https" or extra:
        raise BadSettings(BAD_ADDRESS)
    return f"https://{name}" + (f":{port}" if port not in (None, 443) else "")


def password_problem(pw: str, least: int = 10) -> Optional[str]:
    """Pourquoi refuser ce mot de passe du panneau, ou None."""
    if len(pw) < least:
        return f"{least} caractères minimum"
    if pw != pw.strip():
        return "pas d'espace au début ni à la fin"
    if any(c in pw for c in "'\r\n"):
        return "l'apostrophe (') n'est pas acceptée"
    if len(set(pw)) < 5 or pw.lower() in ("motdepasse", "password12", "1234567890", "azertyuiop", "123456789012", "motdepasse12"):
        return "mot de passe trop simple"
    return None


# ══════════════════════════════════════════════════════════════════════
# L'état du serveur
# ══════════════════════════════════════════════════════════════════════

def binance_checks(get: Callable[[str, float], bytes] = market_watch.http_get, clock: Callable[[], float] = time.time) -> List[Check]:
    """Binance sert-il l'endroit où est loué ce serveur, et l'horloge est-elle
    juste ? À savoir avant tout le reste : sans lui, le bot ne lit aucun cours."""
    label, asked = "Binance, depuis ce serveur", clock()
    try:
        told = float(json.loads(get(CLOCK, 10.0))["serverTime"]) / 1000
    except Exception as e:                       # toute panne se dit, aucune n'arrête l'état du serveur
        if market_watch.http_status(e) in (403, 451):
            return [chk(label, False, "refusé : Binance ne sert pas l'endroit où est ce serveur",
                        f"Louez-le ailleurs. Jamais dans ces pays, que Binance ne sert pas : {CLOSED_TO_BINANCE}.")]
        return [chk(label, False, f"pas de réponse ({market_watch.site_error(e)})", "Réessayez dans quelques minutes.")]
    answered = clock()
    gap = abs(told - (asked + answered) / 2) - (answered - asked) / 2      # le doute de l'aller-retour, en votre faveur
    return [chk(label, True, f"il répond, en {fr((answered - asked) * 1000, '.0f')} ms"),
            chk("Horloge", gap <= LATE, "à l'heure" if gap <= LATE else f"décalée de {fr(gap, '.0f')} s",
                "" if gap <= LATE else "Binance refuserait les ordres. Sur le serveur : sudo timedatectl set-ntp true.")]


def access_checks() -> List[Check]:
    """Qui peut ouvrir le panneau de ce serveur."""
    url, password = setting_now("PANEL_PUBLIC_URL"), setting_now("PANEL_PASSWORD")
    out = [chk("Panneau par votre tunnel SSH", True, "ouvert à qui a déjà le droit d'entrer dans ce serveur",
               "Depuis votre PC : python trendguard_bot.py serveur ouvrir compte@adresse.")]
    if not url:
        return [*out, chk("Panneau par Internet", None, "fermé", "Facultatif : trendguard internet https://votre-adresse.")]
    try:
        address = public_address(url)
    except BadSettings as e:
        return [*out, chk("Panneau par Internet", False, str(e), "trendguard internet https://votre-adresse, ou non.")]
    weak = password_problem(password, LEAST)
    return [*out, chk("Panneau par Internet", not weak, f"{address}, " + (f"mot de passe : {weak}" if weak else "avec votre mot de passe"),
                      "Relancez trendguard internet, avec la même adresse." if weak else "")]


def file_checks() -> List[Check]:
    """Le fichier des secrets, lisible par le bot seul, et les sauvegardes."""
    out = []
    if os.name != "nt" and os.path.exists(ENV_FILE):
        own = stat.S_IMODE(os.stat(ENV_FILE).st_mode) & 0o077 == 0
        out.append(chk("Fichier des secrets (.env)", own, "lisible par le bot seul" if own else "lisible par d'autres comptes du serveur",
                       "" if own else f"chmod 600 {ENV_FILE}"))
    kept = sauvegarde.backups(load_guard_config_from_env())
    out.append(chk("Sauvegardes de la base", True if kept else None, f"{len(kept)} jour(s), la dernière du {jour(kept[-1][-13:-3])}"
                   if kept else "la première se fait à 00:30 UTC",
                   "Elles sont sur ce serveur : gardez-en une copie chez vous (serveur sauver compte@adresse, depuis votre PC)."))
    return out


def state() -> List[Check]:
    """Tout ce que `serveur` montre."""
    told: List[str] = []
    alive = service.health(told.append) == 0
    ip = public_ip()
    return [chk("Bot et panneau", alive, told[-1].split(" : ", 1)[-1], "" if alive else "Le journal dit pourquoi : trendguard journal."),
            *binance_checks(),
            chk("Adresse du serveur", None, ip or "inconnue (Internet injoignable)",
                "Sur Binance, limitez votre clé à cette adresse (« Restreindre l'accès aux IP de confiance »)." if ip else ""),
            *report_health.resource_checks(), *file_checks(), *access_checks(),
            chk("Version du bot", None, registre.git_version(), "La suivante : trendguard maj.")]


def show(checks: Sequence[Check]) -> int:
    """L'état du serveur, une ligne par constat ; 1 s'il reste à corriger."""
    print("Le bot est sur un serveur." if on_server() else
          "Le bot est sur ce PC. Pour un serveur distant : docs/SERVEUR.md, puis serveur ouvrir compte@adresse.")
    print(f"Ses fichiers : {v29.FILES_DIR}\n")
    for c in checks:
        print(f"{MARKS[c['ok']]} {c['label']} : {c['detail']}")
        if c["reco"]:
            print(f"    {c['reco']}")
    return 1 if any(c["ok"] is False for c in checks) else 0


# ══════════════════════════════════════════════════════════════════════
# L'adresse publique
# ══════════════════════════════════════════════════════════════════════

def set_address(word: str, ask: Callable[[str], str] = getpass.getpass, restart: Callable[[], bool] = autonomy.restart_panel) -> int:
    """`serveur adresse` : ouvre le panneau à Internet, ou le ferme (« non »).
    Le mot de passe se saisit masqué, deux fois ; un bon déjà en place est gardé."""
    if word.strip().lower() in NO:
        change_settings({"PANEL_PUBLIC_URL": ""})
        print("✅ Panneau fermé à Internet. Il s'ouvre par votre tunnel SSH.")
        return _again(restart)
    try:
        address = public_address(word if "://" in word else f"https://{word}")
    except BadSettings:
        print("❌ Écrivez le nom de domaine ou l'adresse IP du serveur, sans rien après : https://bot.example.org")
        return 2
    values = {"PANEL_PUBLIC_URL": address}
    if password_problem(setting_now("PANEL_PASSWORD"), LEAST):
        print(f"Mot de passe du panneau, {LEAST} caractères au moins (rien ne s'affiche pendant la saisie).")
        try:
            pw = ask("Mot de passe : ")
            why = password_problem(pw, LEAST) or ("les deux saisies diffèrent" if ask("Confirmez : ") != pw else None)
        except (EOFError, KeyboardInterrupt):
            pw, why = "", "saisie annulée"
        if why:
            print(f"\n❌ {why[0].upper()}{why[1:]}. Rien n'a été modifié.")
            return 1
        values["PANEL_PASSWORD"] = f"'{pw}'"                     # guillemets simples : texte exact
    change_settings(values)
    print(f"✅ Le panneau s'ouvrira à {address}, avec votre mot de passe. L'argent réel et le code ne s'y règlent pas : "
          "seulement par votre tunnel SSH.")
    return _again(restart)


def _again(restart: Callable[[], bool]) -> int:
    print("Le panneau se relance." if restart() else "Relancez le panneau pour qu'il en tienne compte"
          + (" : trendguard redemarrer" if on_server() else "."))
    return 0


# ══════════════════════════════════════════════════════════════════════
# Le modèle local, et la version suivante
# ══════════════════════════════════════════════════════════════════════

def sees(model: str, ask: Callable[..., Any] = market_watch.http_post_json) -> bool:
    """Ce modèle lit-il aussi les images ? Ollama le dit."""
    return "vision" in (ask(f"{OLLAMA}/api/show", {"model": model}, {}, 30.0).get("capabilities") or [])


def set_model(word: str, looks: Callable[[str], bool] = sees, bench: Callable[[List[str]], int] = modeles.main,
              restart: Callable[[], bool] = autonomy.restart_panel) -> int:
    """`serveur modele` : le modèle local de ce serveur, qu'Ollama a déjà
    téléchargé, ou « non ». Il ne sert qu'après son banc d'évaluation."""
    if word.strip().lower() in NO:
        change_settings({"TG_LLM_LOCAL_MODEL": "", "TG_LLM_LOCAL_RAPIDE": "", "TG_VISION_MODEL": ""})
        print("✅ Plus de modèle local : le bot cite ses sources, et l'IA en ligne répond si vous en avez une.")
        return _again(restart)
    if not MODEL.fullmatch(word):
        print("❌ Écrivez le nom d'un modèle d'Ollama, comme gemma4:e4b-it-qat")
        return 2
    try:
        images = looks(word)
    except Exception as e:                       # Ollama fermé, modèle absent : rien n'est changé
        print(f"❌ Ollama ne connaît pas {word}, ou ne répond pas ({market_watch.site_error(e)}). Rien n'a été modifié.")
        return 1
    change_settings({"TG_LLM_LOCAL_URL": f"{OLLAMA}/v1/chat/completions", "TG_LLM_LOCAL_MODEL": word, "TG_LLM_LOCAL_RAPIDE": "",
                     "TG_VISION_MODEL": word if images else ""})
    print(f"{word} : banc d'évaluation (quelques minutes)…")
    passed = bench(["banc", modeles.LOCAL]) == 0
    print(f"✅ {word} sert le bot{', images comprises' if images else ''}." if passed else
          f"⚠ {word} n'a pas réussi son banc : le bot ne s'en servira pas pour répondre.")
    _again(restart)
    return 0 if passed else 1


def verdict(sha: str, gh: Callable[[str], Any] = github_json) -> int:
    """`serveur controles` : ce que GitHub a conclu de cette version. Le code de
    sortie le dit aussi (GREEN, RED, RUNNING, UNKNOWN)."""
    slug = repo_slug(Deps(), v29.APP_DIR)
    try:
        ok, bad = ci_status(gh, slug, sha) if slug else (None, [])
    except Exception as e:                       # sans GitHub, on ne sait pas : la version d'aujourd'hui continue
        print(f"GitHub injoignable ({type(e).__name__}).")
        return UNKNOWN
    print("Contrôles GitHub : " + ("au vert." if ok else "pas encore finis, ou absents." if ok is None else
                                   f"en échec ({', '.join(bad)})."))
    return GREEN if ok else RUNNING if ok is None else RED


def main(argv: Optional[Sequence[str]] = None) -> int:
    """La commande `serveur`."""
    from . import distant
    ap = argparse.ArgumentParser(description="Le bot sur un serveur distant (docs/SERVEUR.md)")
    ap.add_argument("action", nargs="?", default="etat",
                    choices=("etat", "adresse", "modele", "controles", *distant.ACTIONS, *service.ACTIONS))
    ap.add_argument("cible", nargs="?", default="", help="(adresse) https://… ou non ; (modele) son nom dans Ollama, ou non ; "
                                                         "(ouvrir, envoyer, sauver) compte@adresse")
    ap.add_argument("--cle", default="", help="(ouvrir, envoyer, sauver) fichier de votre clé SSH, si ce n'est pas l'habituelle")
    ap.add_argument("--documents", action="store_true", help="(envoyer, sauver) avec les fichiers de votre Atelier (souvent lourds)")
    ap.add_argument("--remplacer", action="store_true", help="(envoyer) à la place d'un essai déjà commencé là-bas, rangé à côté")
    args = ap.parse_args(argv)
    if args.action in service.ACTIONS:
        return service.main(["serveur", args.action]) or 0
    if args.action in distant.ACTIONS:
        return distant.go(args.action, distant.Trip(args.cible, args.cle, args.documents, args.remplacer))
    if args.action == "adresse" and not args.cible:          # l'adresse en service, seule sur sa ligne (serveur/trendguard la lit)
        print(setting_now("PANEL_PUBLIC_URL"))
        return 0
    if args.action == "etat":
        return show(state())
    if not args.cible:
        ap.error("dites quelle version (son empreinte), ou quel modèle (ou « non »)")
    return {"adresse": set_address, "modele": set_model, "controles": verdict}[args.action](args.cible)


if __name__ == "__main__":
    sys.exit(main())
