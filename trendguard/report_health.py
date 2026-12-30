"""Rapport quotidien, santé du fond et de la forme (docs/RAPPORT.md) :
panneau, bot, disque et mémoire du PC, Wi-Fi, journal des 24 dernières
heures, stratégie, compétences acquises, code et contrôles GitHub. Lecture
seule.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Mapping, Optional, Tuple

from . import (
    acceptation,
    apprentissage,
    attribution,
    audit,
    autorisation,
    causal,
    chantiers,
    controle,
    cyber,
    deploiement,
    donnees,
    evolution,
    gouvernance,
    ingenierie,
    jumeau,
    learning,
    libre,
    memoire,
    modeles,
    monde,
    moteur_portefeuille,
    moteur_risque,
    objectifs,
    perception,
    politique,
    postmortem,
    recherche,
    registre,
    reglages,
    risque,
    savoir,
    sre,
)
from .config import file_settings
from .systeme import (
    Check,
    Deps,
    UnreadableState,
    changed_files,
    chk,
    ci_status,
    disk_breakdown,
    on_server,
    pc_resources,
    repo_slug,
    top_programs,
)
from .systeme import git as _git
from .texte import fr, jour, jour_heure

_STAMP = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})")
DISK_MIN_GB = 2                 # en dessous, le bot ne peut plus écrire longtemps
DISK_MIN_PCT = 10               # en dessous, Windows manque de place pour ses mises à jour
DISK_RECO = (f"Libérez de la place sur le disque : moins de {DISK_MIN_PCT} % ou de {DISK_MIN_GB} Go sont "
             f"libres ({'le système' if on_server() else 'Windows'} en a besoin pour ses mises à jour, le bot pour sa base et "
             "ses journaux).")
NOT_CHECKED = "vérification impossible : l'état du bot ne se lit pas"
MEMORY_MAX_PCT = 90             # au-dessus, Windows refuse bientôt de la mémoire aux programmes


def panel_fetch(port: int, password: str) -> Dict[str, Any]:
    """Statut et centre de sécurité du panneau en marche (ce PC)."""
    base = f"http://127.0.0.1:{port}"
    out: Dict[str, Any] = {}
    t0 = time.time()
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=10) as r:
            r.read()
        out["ms"] = round((time.time() - t0) * 1000)
    except (OSError, urllib.error.URLError):
        return out
    headers: Dict[str, str] = {}
    if password:
        req = urllib.request.Request(
            base + "/api/login", method="POST", data=json.dumps({"password": password}).encode(),
            headers={"X-TrendGuard": "1", "Origin": base, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                cookie = (r.headers.get("Set-Cookie") or "").split(";")[0]
                headers["Cookie"] = cookie
        except (OSError, urllib.error.URLError):
            return out
    for key, path in (("status", "/api/status"), ("security", "/api/security")):
        try:
            req = urllib.request.Request(base + path, headers=headers)
            with urllib.request.urlopen(req, timeout=30) as r:
                out[key] = json.loads(r.read().decode("utf-8"))
        except (OSError, ValueError, urllib.error.URLError):
            continue
    return out


def _log_tail_24h(path: str, now: datetime) -> List[str]:
    since = (now - timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()[-20000:]
    except OSError:
        return []
    return [line.rstrip("\n") for line in lines if (m := _STAMP.match(line)) and m.group(1) >= since]


def check_log(log_file: str, now: datetime) -> Check:
    """Journal des 24 dernières heures : erreurs du bot, séparées de ses
    alertes critiques et des coupures d'Internet ou de Binance, et
    avertissements."""
    lines = _log_tail_24h(log_file, now)
    if not lines:
        return chk("Journal des 24 dernières heures", None, "vide ou illisible")
    # Ce qui n'est pas une panne du bot : ce qu'il dit au propriétaire
    # ([NOTIFY] ; jusqu'au 23/12/2026, en ERROR et répété en [NOTIFIER-OFF])
    # et les coupures d'Internet ou de Binance, qu'il rattrape seul.
    said = [x for x in lines if "[NOTIFY]" in x or "[NOTIFIER-OFF]" in x]
    alerts = [x for x in said if "[NOTIFY]" in x and "[NOTIFY] ✅" not in x]
    grave = [x for x in lines if ("[ERROR]" in x or "[CRITICAL]" in x) and x not in said]
    network = [x for x in grave if re.search(
        r"NetworkError|RequestTimeout|ExchangeNotAvailable|réseau|injoignable", x)]
    errors = [x for x in grave if x not in network]
    warns = [x for x in lines if "[WARNING]" in x and x not in said]
    tags: Dict[str, int] = {}
    for x in warns:
        m = re.search(r"\[WARNING\] (\[[^\]]+\])", x)
        tags[m.group(1) if m else "[?]"] = tags.get(m.group(1) if m else "[?]", 0) + 1
    top = ", ".join(f"{t} × {n}" for t, n in sorted(tags.items(), key=lambda kv: -kv[1])[:3])
    return chk("Journal des 24 dernières heures", not errors,
               f"{len(lines)} lignes, {len(errors)} erreur(s), {len(warns)} avertissement(s)"
               + (f" ({top})" if top else "")
               + (f" ; {len(network)} coupure(s) d'Internet ou de Binance rattrapée(s)" if network else "")
               + (f" ; {len(alerts)} alerte(s) critique(s) émise(s)" if alerts else "")
               + (" (Telegram non configuré)" if alerts and any(
                   "[NOTIFIER-OFF]" in x or "(Telegram non configuré)" in x for x in said) else ""),
               "" if not errors else "Erreurs à examiner : " + errors[-1][20:160])


def decision_time(log_file: str, now: datetime) -> Optional[str]:
    """Heure (UTC) de la décision quotidienne d'aujourd'hui, d'après le journal."""
    today = now.strftime("%Y-%m-%d")
    for line in reversed(_log_tail_24h(log_file, now)):
        if "[DAILY]" in line and line.startswith(today):
            return line[11:19]
    return None


def state_check(lost: Optional[UnreadableState]) -> List[Check]:
    """L'état du bot ne se lit pas : un défaut, dit une fois, avec la marche à
    suivre (ce qui en dépend n'est alors pas vérifié, jamais « prêt »)."""
    return [] if lost is None else [chk("État du bot", False, f"illisible : {lost}", lost.advice)]


def bot_checks(gcfg: Any, st: Optional[Dict[str, Any]], status: Optional[Dict[str, Any]],
               now: datetime) -> List[Check]:
    """Santé du bot pour le rapport : marche, dernier cycle, disponibilité sur
    7 jours, relance automatique, démarrage avec l'ordinateur (panneau en
    marche), décision du jour, arrêt d'urgence, risque et mode. `st` : None si
    l'état du bot ne se lit pas."""
    return (running_checks(status) + [decision_check(gcfg, now), halt_check(gcfg, st),
                                      risk_check(gcfg), mode_check(gcfg)])


def running_checks(status: Optional[Dict[str, Any]]) -> List[Check]:
    """Ce que dit le panneau en marche : bot en marche, dernier cycle,
    disponibilité sur 7 jours, relance automatique, démarrage avec
    l'ordinateur (rien si le panneau ne répond pas)."""
    out: List[Check] = []
    if status:
        running = status.get("state") in ("running", "restarting")
        out.append(chk("Bot en marche", running, {"running": "en marche", "restarting":
                   "relance après une erreur", "stopped": "ARRÊTÉ"}.get(status.get("state"), "?"),
                       "" if running else "Cliquez sur AUTO dans le panneau."))
        age = status.get("last_cycle_age_s")
        out.append(chk("Dernier cycle", age is not None and age < 300,
                       f"il y a {age} s" if age is not None else "aucun",
                       "" if age is not None and age < 300 else "Le bot ne tourne plus : AUTO."))
        u = status.get("uptime") or {}
        week = u.get("week_pct")
        out.append(chk("Disponibilité (7 jours)", None if week is None else week >= 95,
                       "mesure en cours" if week is None else f"{fr(week, '.0f')} % du temps",
                       "" if week is None or week >= 95 else
                       ("Le serveur ou le bot s'est arrêté (trendguard journal) : le bot" if on_server() else
                        "Laissez le PC allumé et branché en continu : le bot") + f" n'a tourné que {week:.0f} % du "
                       "temps sur 7 jours."))
        au = status.get("autonomy") or {}
        sup = (au.get("supervisor") or {}).get("running")
        out.append(chk("Relance automatique", bool(sup), "active" if sup else "inactive",
                       "" if sup else "Cliquez sur AUTO dans le panneau."))
        out.append(chk("Démarrage avec l'ordinateur", bool(au.get("autostart")),
                       "activé" if au.get("autostart") else "désactivé",
                       "" if au.get("autostart") else "Réglages ▸ Démarrer avec l'ordinateur."))
    return out


def decision_check(gcfg: Any, now: datetime) -> Check:
    """Décision du jour prise à l'heure (avant 00:10 UTC), d'après le journal."""
    dt_ = decision_time(gcfg.log_file, now)
    late = dt_ is not None and dt_ > "00:10:00"
    why, advice = (("serveur ou bot arrêté", "Le journal dit pourquoi : trendguard journal.") if on_server() else
                   ("PC éteint ou en veille", "Laissez le PC allumé la nuit, sur secteur."))
    return chk("Décision du jour", None if dt_ is None else not late,
               "pas encore dans le journal" if dt_ is None else f"prise à {dt_} UTC"
               + (f" (en retard : {why} à minuit)" if late else ""), advice if late else "")


def halt_check(gcfg: Any, st: Optional[Dict[str, Any]]) -> Check:
    """Arrêt d'urgence prêt, ou déclenché avec la date de sa reprise ; non
    vérifié si l'état du bot ne se lit pas (`st` : None)."""
    if st is None:
        return chk("Arrêt d'urgence", None, NOT_CHECKED)
    halted = bool(st.get("halted"))
    resume_days = getattr(gcfg, "kill_resume_days", 0)
    return chk("Arrêt d'urgence", not halted,
               f"déclenché : {st.get('halt_reason')}"
               + (f" ; {st['resume_note']}" if st.get("resume_note") else "") if halted
               else f"prêt (−{gcfg.kill_drawdown * 100:.0f} % depuis le plus haut ; "
                    + (f"reprise automatique après {resume_days} jours si le marché redevient "
                       "haussier)" if resume_days > 0 else "levé par la commande resume)"),
               "" if not halted else "Lisez la cause ; pour relancer les achats sans attendre : "
                                     "arrêtez le bot puis python trendguard_bot.py resume.")


def risk_check(gcfg: Any) -> Check:
    """Risque du fichier .env dans les limites sages (1 % par achat, 2 % au
    plus par palier, 6 % cumulé, 8 positions, arrêt à −40 %)."""
    p = gcfg.params
    top = getattr(gcfg, "risk_max_pct", p.risk_pct)
    wise = p.risk_pct <= 0.01 and top <= 0.02 and p.max_total_risk <= 0.06 \
        and p.max_positions <= 8 and gcfg.kill_drawdown <= 0.40
    return chk("Risque configuré", wise,
               f"{fr(p.risk_pct * 100, 'g')} % par achat ({fr(min(top, 2 * p.risk_pct) * 100, 'g')} % "
               f"au plus si l'analyse du bot le justifie), {fr(p.max_total_risk * 100, 'g')} % "
               f"cumulé, {p.max_positions} positions, arrêt d'urgence à "
               f"−{fr(gcfg.kill_drawdown * 100, 'g')} %",
               "" if wise else "Revenez aux limites sages : 1 % par achat (2 % au plus par "
                               "palier), 6 % cumulé, 8 positions, arrêt à −40 % (fichier .env).")


def settings_check(env: Mapping[str, str]) -> Check:
    """Les réglages du fichier .env, lus comme vous les avez écrits : ni nom
    inconnu (faute de frappe), ni valeur illisible."""
    bad = reglages.problems(env)
    return chk("Réglages du fichier .env", not bad,
               "tous lus comme vous les avez écrits" if not bad else " ; ".join(bad),
               "" if not bad else "Corrigez ces réglages dans le fichier .env (liste et valeurs possibles : "
                                  "python trendguard_bot.py docs), puis relancez le bot.")


def applied_check(st: Optional[Dict[str, Any]], panel: Optional[Mapping[str, str]] = None) -> Check:
    """Le bot applique-t-il le fichier .env d'aujourd'hui ? Il ne le lit qu'à
    son démarrage : un réglage changé depuis n'agit pas, et rien ne le disait
    (24/12/2026 : 46 cryptos suivies, 21 demandées depuis un jour). `panel` :
    l'environnement du panneau, qui ne le lit aussi qu'une fois."""
    label, file = "Réglages appliqués", file_settings()
    if file is None or st is None:
        return chk(label, None, NOT_CHECKED if st is None else "pas de fichier .env : réglages donnés au lancement")
    wanted, used = reglages.applied(file), st.get("reglages") or {}
    bot = reglages.late(used, wanted)
    here = reglages.late(reglages.applied(panel), wanted) if panel is not None else []
    said = [f"{who} n'applique pas encore le fichier .env : {', '.join(names)}"
            for who, names in (("le bot", bot), ("le panneau", here)) if names]
    if said:
        todo = ("Le bot relit ce fichier à son démarrage : cliquez sur ARRÊTER, puis sur AUTO une fois le bot arrêté."
                if bot else "Le panneau relit ce fichier à l'ouverture de la session Windows.")
        if wanted["RUN_MODE"] == "paper" and any(name.startswith("TG_PAPER_CAPITAL") for name in bot):
            todo += (f" Le capital fictif change : un nouvel essai commencera, et le compte de ses "
                     f"{chantiers.PAPER_DAYS_MIN} jours repartira de zéro.")
        return chk(label, False, " ; ".join(said), todo)
    return chk(label, True if used else None,
               "ceux du fichier .env" if used else "ceux du bot seront connus à son prochain démarrage")


def mode_check(gcfg: Any) -> Check:
    return chk("Mode", None if gcfg.run_mode == "live" else True,
               "RÉEL" if gcfg.run_mode == "live" else "paper : aucun argent réel en jeu")


def disk_state(free_gb: float, total_gb: float) -> Tuple[bool, str]:
    """(trop peu de place, texte) : la même règle et les mêmes mots pour le
    rapport, le panneau et le diagnostic. Trop peu : moins de 2 Go ou de
    10 % libres, en Go comme Windows les affiche."""
    pct = free_gb / total_gb * 100 if total_gb else 100.0
    return (free_gb < DISK_MIN_GB or pct < DISK_MIN_PCT,
            f"{fr(free_gb, '.1f')} Go libres sur {fr(total_gb, '.0f')} ({fr(pct, '.0f')} %)")


def _disk_detail(deps: Optional[Deps], root: str, free: float,
                 prev_free: Optional[float]) -> Tuple[str, str]:
    """Disque presque plein, dans le rapport : où part la place (tailles,
    jamais de noms de fichiers), ce qui a été perdu depuis le rapport
    précédent, et le conseil qui va avec."""
    parts = disk_breakdown(deps, root) or {}
    big = sorted(((k, v) for k, v in parts.items() if v >= 0.1), key=lambda kv: -kv[1])
    text = ""
    if prev_free is not None and prev_free - free >= 0.5:
        text += f" ; {fr(prev_free - free, '.1f')} Go de moins qu'au rapport précédent"
    if big:
        text += " ; où part la place : " + ", ".join(f"{k} {fr(v, '.1f')} Go" for k, v in big)
    advice = []
    if parts.get("Téléchargements", 0) >= 2:
        advice.append(f"triez le dossier Téléchargements ({fr(parts['Téléchargements'], '.0f')} Go, "
                      "sans toucher au dossier du bot)")
    if parts.get("Fichiers temporaires", 0) >= 1 or parts.get("Corbeille", 0) >= 1:
        advice.append("videz la corbeille et les fichiers temporaires (Paramètres ▸ Système ▸ Stockage)")
    if parts.get("Fichier d'échange de Windows", 0) >= 6:
        advice.append("fermez des programmes puis redémarrez le PC : le fichier d'échange rétrécit au "
                      "redémarrage")
    return text, (DISK_RECO + " Ici : " + " ; ".join(advice) + ".") if advice else DISK_RECO


# Wi-Fi des 26 dernières heures (journal de Windows) : heure UTC, connexion
# (8001) ou déconnexion (8003), réseau, raison (2 et 3 : demandées par
# l'utilisateur ; les autres sont des coupures).
WIFI_SCRIPT = (
    "Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-WLAN-AutoConfig/Operational';"
    "Id=8001,8003; StartTime=(Get-Date).AddHours(-26)} -ErrorAction SilentlyContinue | "
    "ForEach-Object { $d = ([xml]$_.ToXml()).Event.EventData.Data; '{0}|{1}|{2}|{3}' -f "
    "$_.TimeCreated.ToUniversalTime().ToString('o'), $_.Id, ($d | Where-Object Name -eq 'SSID').'#text', "
    "($d | Where-Object Name -eq 'ReasonCode').'#text' }")
WIFI_USER_REASONS = ("2", "3")
WIFI_DROPS_MAX = 3              # coupures en 24 h au-delà desquelles un réseau est à éviter
# Marques de téléphones : un réseau à leur nom est sans doute un partage de connexion.
PHONE_HINTS = re.compile(r"\b(oppo|redmi|xiaomi|poco|tecno|infinix|itel|galaxy|samsung|iphone|honor|"
                         r"huawei|pixel|nokia|vivo|realme|oneplus|moto|androidap)\b", re.I)


# Plantages de Windows des 30 derniers jours (journal Système, Kernel-Power
# 41 : redémarrage sans arrêt propre) : heure UTC, code de l'écran bleu (0 :
# arrêt brutal sans écran bleu), premier paramètre, bouton d'alimentation.
CRASH_SCRIPT = (
    "Get-WinEvent -FilterHashtable @{LogName='System'; Id=41; StartTime=(Get-Date).AddDays(-30)} "
    "-ErrorAction SilentlyContinue | ForEach-Object { $d = ([xml]$_.ToXml()).Event.EventData.Data; "
    "'{0}|{1}|{2}|{3}' -f $_.TimeCreated.ToUniversalTime().ToString('o'), "
    "($d | Where-Object Name -eq 'BugcheckCode').'#text', "
    "($d | Where-Object Name -eq 'BugcheckParameter1').'#text', "
    "($d | Where-Object Name -eq 'PowerButtonTimestamp').'#text' }")
CRASHES_MAX_WEEK = 2            # plantages en 7 jours à partir desquels c'est à corriger
# Les écrans bleus les plus courants, en clair.
BUGCHECKS = {
    0x0A: "pilote ou mémoire (IRQL_NOT_LESS_OR_EQUAL)", 0x1A: "gestion de la mémoire (MEMORY_MANAGEMENT)",
    0x3B: "erreur d'un service du système, souvent un pilote (SYSTEM_SERVICE_EXCEPTION)",
    0x50: "mémoire ou pilote (PAGE_FAULT_IN_NONPAGED_AREA)",
    0x7A: "lecture du disque ratée (KERNEL_DATA_INPAGE_ERROR)",
    0x7E: "pilote défaillant (SYSTEM_THREAD_EXCEPTION_NOT_HANDLED)",
    0x9F: "pilote bloqué à la mise en veille ou au réveil (DRIVER_POWER_STATE_FAILURE)",
    0xD1: "pilote défaillant (DRIVER_IRQL_NOT_LESS_OR_EQUAL)",
    0xEF: "processus vital de Windows arrêté (CRITICAL_PROCESS_DIED)",
    0x124: "erreur matérielle (WHEA_UNCORRECTABLE_ERROR)",
    0x139: "contrôle de sécurité du noyau (KERNEL_SECURITY_CHECK_FAILURE)"}
BUGCHECK_DETAILS = {(0x1A, 0x3F): "une page relue depuis le fichier d'échange ne correspondait plus à ce qui "
                                  "avait été écrit : mémoire, disque ou pilote"}
CRASH_RECO = ("Lancez le diagnostic de la mémoire de Windows (touche Windows, tapez mdsched), installez les "
              "mises à jour de Windows et des pilotes (disque, Intel Optane/RST), et vérifiez le disque "
              "(chkdsk) ; si cela se répète, faites contrôler le PC.")


def crash_events(deps: Deps) -> Optional[List[Tuple[datetime, int, int, bool]]]:
    """(heure UTC, code de l'écran bleu, premier paramètre, bouton
    d'alimentation maintenu) des plantages de Windows sur 30 jours ; None
    ailleurs que sous Windows ou si le journal est illisible."""
    if not deps.platform.startswith("win"):
        return None
    try:
        r = deps.run(["powershell", "-NoProfile", "-Command", CRASH_SCRIPT], timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    out = []
    for line in (r.stdout or "").splitlines():
        parts = line.strip().split("|")
        if len(parts) != 4:
            continue
        try:
            t = datetime.fromisoformat(parts[0].replace("Z", "+00:00")).astimezone(timezone.utc)
            code, param = int(parts[1] or "0", 0), int(parts[2] or "0", 0)   # décimal ou 0x…
        except ValueError:
            continue
        out.append((t, code, param, (parts[3] or "0") not in ("0", "")))
    return sorted(out)


def crash_text(code: int, param: int, button: bool) -> str:
    """Un plantage, en clair."""
    if code == 0:
        return ("arrêt forcé au bouton d'alimentation" if button
                else "arrêt brutal sans écran bleu (coupure de courant, batterie vide ou PC figé)")
    what = BUGCHECK_DETAILS.get((code, param)) or BUGCHECKS.get(code, "cause à rechercher")
    return f"écran bleu 0x{code:X} : {what}"


def crash_check(deps: Deps, now: datetime) -> List[Check]:
    """Plantages de Windows (écran bleu, arrêt brutal) sur 7 et 30 jours :
    une information au premier, à corriger dès 2 en 7 jours. Rien ailleurs
    que sous Windows."""
    events = crash_events(deps)
    if events is None:
        return []
    month = [e for e in events if e[0] >= now - timedelta(days=30)]
    week = [e for e in month if e[0] >= now - timedelta(days=7)]
    if not month:
        return [chk("Plantages de Windows", True, "aucun en 30 jours")]
    listed = " ; ".join(f"{t:%d/%m %H:%M} UTC, {crash_text(c, p, b)}" for t, c, p, b in month[-3:])
    bad = len(week) >= CRASHES_MAX_WEEK
    return [chk("Plantages de Windows", False if bad else None,
                f"{len(week)} en 7 jours, {len(month)} en 30 jours : {listed}", CRASH_RECO)]


def wifi_events(deps: Deps) -> List[Tuple[datetime, str, str, str]]:
    """(heure UTC, 8001 ou 8003, réseau, raison) du journal Wi-Fi de Windows,
    dans l'ordre ; vide ailleurs ou s'il est illisible."""
    if not deps.platform.startswith("win"):
        return []
    try:
        r = deps.run(["powershell", "-NoProfile", "-Command", WIFI_SCRIPT], timeout=60)
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for line in (r.stdout or "").splitlines() if r.returncode == 0 else []:
        parts = line.strip().split("|")
        if len(parts) != 4 or parts[1] not in ("8001", "8003") or not parts[2]:
            continue
        try:
            t = datetime.fromisoformat(parts[0].replace("Z", "+00:00")).astimezone(timezone.utc)
        except ValueError:
            continue
        out.append((t, parts[1], parts[2], parts[3]))
    return sorted(out)


def wifi_check(deps: Deps, now: datetime) -> List[Check]:
    """Wi-Fi des dernières 24 heures : coupures par réseau, réseau à
    préférer, et réseau en service à la décision de 00:02 (partage de
    connexion d'un téléphone ?). Les noms des réseaux restent dans le
    rapport (ce PC, l'e-mail du propriétaire), jamais dans les fichiers
    publiés."""
    events = wifi_events(deps)
    if not events:
        return []
    since = now - timedelta(hours=24)
    decision = now.replace(hour=0, minute=2, second=0, microsecond=0)
    drops: Dict[str, int] = {}
    current = at_decision = None
    for t, kind, ssid, reason in events:
        if t <= decision:
            at_decision = ssid if kind == "8001" else (None if at_decision == ssid else at_decision)
        if kind == "8001":
            current = ssid
            drops.setdefault(ssid, 0)
            continue
        if t >= since and reason not in WIFI_USER_REASONS:
            drops[ssid] = drops.get(ssid, 0) + 1
        if current == ssid:
            current = None
    worst = max(drops, key=lambda k: drops[k])
    # Réseau à préférer : le plus stable, hors partage de connexion d'un
    # téléphone quand il y a mieux ; nettement plus stable (4 fois moins de
    # coupures) pour valoir un conseil.
    fixed = [k for k in drops if not PHONE_HINTS.search(k)] or list(drops)
    best = min(fixed, key=lambda k: drops[k])
    bad = drops[worst] >= WIFI_DROPS_MAX and worst != best and drops[best] * 4 <= drops[worst]
    parts = [f"réseau actuel : {current}" if current else "aucun réseau Wi-Fi en ce moment",
             "coupures en 24 h : " + ", ".join(f"{k} {n}" for k, n in sorted(drops.items(), key=lambda kv: -kv[1]))]
    if at_decision:
        phone = " (sans doute le partage de connexion d'un téléphone)" if PHONE_HINTS.search(at_decision) else ""
        parts.append(f"à la décision de 00:02 : {at_decision}{phone}")
    reco = (f"Préférez le réseau « {best} » : dans Paramètres ▸ Réseau et Internet ▸ Wi-Fi, décochez "
            f"« Se connecter automatiquement » pour « {worst} » ({drops[worst]} coupures en 24 h)."
            if bad else "")
    return [chk("Wi-Fi (24 h)", False if bad else None, " ; ".join(parts), reco)]


def resource_checks(deps: Optional[Deps] = None, root: str = "", detail: bool = False,
                    prev_free: Optional[float] = None,
                    r: Optional[Dict[str, Any]] = None) -> List[Check]:
    """Place sur le disque et mémoire du PC ou du serveur, pour le rapport et le
    centre de sécurité du panneau : à corriger avant d'en manquer. Avec
    `detail` (rapport quotidien) : où part la place, ce qui a été perdu
    depuis le rapport précédent (`prev_free`, en Go), et les programmes qui
    prennent le plus de mémoire."""
    r = r if r is not None else pc_resources(deps, root)
    if not r:
        return []
    low, text = disk_state(r["disk_free"], r["disk_total"])
    reco = DISK_RECO if low else ""
    if low and detail:
        more, reco = _disk_detail(deps, root, r["disk_free"], prev_free)
        text += more
    out = [chk("Espace disque", not low, text, reco)]
    used, limit = r.get("memory_used"), r.get("memory_limit")
    if used is not None and limit:
        share = used / limit * 100
        full = share >= MEMORY_MAX_PCT
        text = (f"{fr(share, '.0f')} % réservés aux programmes ({fr(used, '.1f')} Go sur "
                f"{fr(limit, '.1f')} possibles)")
        server = on_server()
        reco = "" if not full else (
            "Quand la mémoire d'un serveur est pleine, Linux arrête un programme : retirez le modèle local, ou prenez un "
            "serveur avec plus de mémoire (docs/SERVEUR.md)." if server else
            "Fermez des programmes ou des onglets du navigateur : quand la mémoire du PC est pleine, Windows peut arrêter le bot.")
        progs = top_programs(deps) if full and detail else None
        if progs:
            text += " ; plus gros programmes : " + ", ".join(
                f"{name} {fr(gb, '.1f')} Go ({n} processus)" for name, n, gb in progs)
            reco += f" Le plus gourmand : {progs[0][0]} ({fr(progs[0][2], '.1f')} Go)."
        out.append(chk("Mémoire du serveur" if server else "Mémoire du PC", not full, text, reco))
    return out


def code_checks(root: str, deps: Deps, gh: Optional[Callable[[str], Any]]) -> Tuple[List[Check], List[str]]:
    """Code du bot : intègre, d'origine, contrôlé ; propositions en attente."""
    out = []
    files = changed_files(deps, root)
    if files is None:
        out.append(chk("Code du bot", None, "vérification impossible (git absent)"))
    else:
        out.append(chk("Code du bot", not files, "identique à la version publiée" if not files else
                       "modifié localement : " + ", ".join(files[:5]),
                       "" if not files else "Si ce n'est pas une mise à jour en cours, demandez "
                                            "une vérification : fichiers du bot modifiés."))
    slug = repo_slug(deps, root)
    out.append(chk("Origine du code", bool(slug), f"github.com/{slug}" if slug else "inconnue",
                   "" if slug else "Le dépôt n'est plus relié à GitHub : demandez une vérification."))
    head = (_git(deps, root, "rev-parse", "HEAD") or "").strip()
    proposals: List[str] = []
    if gh and slug and head:
        try:
            ok, bad = ci_status(gh, slug, head)
            out.append(chk("Contrôles GitHub de cette version", ok,
                           "en cours ou absents" if ok is None else ("tests, qualité et sécurité au vert"
                                                                     if ok else "en échec : " + ", ".join(bad)),
                           "" if ok is not False else "Demandez une correction : les contrôles "
                                                      "automatiques échouent."))
        except Exception as e:
            out.append(chk("Contrôles GitHub de cette version", None, f"injoignables ({type(e).__name__})"))
        try:
            pulls = gh(f"https://api.github.com/repos/{slug}/pulls?state=open&per_page=20") or []
            proposals = [f"{p.get('title')} — {p.get('html_url')}" for p in pulls if isinstance(p, dict)]
        except Exception as e:                    # le résultat des contrôles, déjà lu, reste seul affiché
            out.append(chk("Propositions GitHub", None, f"injoignables ({type(e).__name__})"))
    try:
        r = deps.run([sys.executable, "-m", "ruff", "check", root, "--quiet"], cwd=root)
        if r.returncode == 0:
            out.append(chk("Qualité du code (ruff)", True, "aucun problème"))
        elif "No module named" in (r.stderr or ""):
            out.append(chk("Qualité du code (ruff)", None, "ruff non installé"))
        else:
            n = len([x for x in (r.stdout or "").splitlines() if x.strip()])
            out.append(chk("Qualité du code (ruff)", False, f"{n} ligne(s) signalée(s)",
                           "Demandez une correction du code."))
    except (OSError, subprocess.SubprocessError):
        out.append(chk("Qualité du code (ruff)", None, "vérification impossible"))
    return out, proposals


LEVEL_OK = {"OK": True, "INFO": True, "ATTENTION": None, "ALERTE": False}


def strategy_checks(gcfg: Any, deps: Deps) -> List[Check]:
    """Diagnostic expert de la stratégie (le même que `diagnose`)."""
    try:
        if deps.diagnose is not None:
            findings, day = deps.diagnose(gcfg)
        else:
            from .cli import diagnose_findings
            findings, day = diagnose_findings(gcfg)
    except Exception as e:
        return [chk("Diagnostic de la stratégie", None, f"indisponible ({type(e).__name__})")]
    n_ok = sum(1 for f in findings if f.level in ("OK", "INFO"))
    out = [chk("Diagnostic de la stratégie", not any(f.level == "ALERTE" for f in findings),
               f"bougie du {jour(day)} : {n_ok} contrôle(s) conforme(s) sur {len(findings)}")]
    for f in findings:
        if f.level in ("ATTENTION", "ALERTE"):
            out.append(chk(f.section, LEVEL_OK[f.level], f.message, f.reco))
    return out


def knowledge_check(gcfg: Any) -> List[Check]:
    """Noyau de savoir : ce qu'il a lu, les sources prouvées, ses reports
    d'achat ; une information, jamais un point à corriger."""
    path = getattr(gcfg, "savoir_db", "") or ""
    if not getattr(gcfg, "savoir", False) or not path or not os.path.exists(path):
        return []
    memory = savoir.Memory(path, readonly=True)
    try:
        s = savoir.summary(memory, datetime.now(timezone.utc).date().isoformat())
    finally:
        memory.close()
    errors = (s.get("last_run") or {}).get("errors") or {}
    out = [chk("Noyau de savoir", None, s["text"] + (f" ; sources en panne à la dernière lecture : "
                                                     f"{', '.join(errors)}" if errors else ""))]
    memory = savoir.Memory(path, readonly=True)
    try:
        free = libre.summary(memory.get("libre"))
    finally:
        memory.close()
    if free:
        out.append(chk("Bot libre", None, free["text"]))
    return out


def _cached_close(gcfg: Any) -> Tuple[Any, Any]:
    """Cours en cache de l'évolution (jamais retéléchargés ici) ; rien si le
    cache manque."""
    import v29
    path = os.path.join(v29.FILES_DIR, "data_evolution")
    have = [a for a in gcfg.universe if os.path.exists(os.path.join(path, f"{a.lower()}.csv"))]
    if not have:
        return None, None
    try:
        return evolution.load_history(path, have, max_age_days=None)
    except Exception:                    # cache illisible : écart au backtest non mesuré
        return None, None


def analysis_checks(gcfg: Any, st: Optional[Dict[str, Any]]) -> List[Check]:
    """Risque et analyse du portefeuille, d'après la dernière décision :
    qualité des données, VaR, tests de résistance, attribution des
    résultats, calendrier économique, registre des expériences. Des
    informations, jamais des points à corriger. Rien de cela ne se mesure
    sans l'état du bot (`st` : None)."""
    if st is None:
        return [chk("Analyses du portefeuille", None, NOT_CHECKED)]
    return (_market_checks(st) + _gate_checks(gcfg, st) + _engine_checks(gcfg, st) + _decision_checks(gcfg, st))


def _market_checks(st: Dict[str, Any]) -> List[Check]:
    """Les données, le risque du portefeuille et le calendrier."""
    out: List[Check] = []
    q = st.get("qualite") or {}
    if q.get("text"):
        out.append(chk("Qualité des données", True if q.get("score", 0) >= 90 else None,
                       f"bougie du {jour(q.get('day'))} : {q['text']}"))
    rj = st.get("risque_jour") or {}
    if rj.get("var_pct") is not None:
        out.append(chk("Risque d'un jour (VaR)", None, risque.describe(rj)))
    sr = st.get("stress") or {}
    if sr.get("text"):
        out.append(chk("Tests de résistance", None, sr["text"]))
    out.append(chk("Attribution des résultats", None,
                   attribution.attribution(st.get("trades") or [], {})["text"]))
    ev = st.get("evenements") or {}
    if ev:
        nxt = ev.get("upcoming") or []
        out.append(chk("Calendrier économique", None,
                       (f"{len(nxt)} annonce(s) américaine(s) importante(s) dans les 48 heures"
                        if nxt else "aucune annonce américaine importante dans les 48 heures")
                       + f" ; {(ev.get('reaction') or {}).get('text', '')}"
                       + (f" ; dernière lecture ratée : {ev['error']}" if ev.get("error") else "")))
    return out


def _gate_checks(gcfg: Any, st: Dict[str, Any]) -> List[Check]:
    """La porte d'exécution, les journaux et le moteur de risque."""
    out: List[Check] = []
    pt = st.get("porte") or {}
    if pt.get("day"):
        out.append(chk("Porte d'exécution", None,
                       f"décision du {jour(pt['day'])} : {pt.get('approved', 0)} achat(s) autorisé(s), "
                       f"{pt.get('refused', 0)} refusé(s)"
                       + (f", {pt['final_blocked']} arrêté(s) juste avant l'ordre" if pt.get("final_blocked") else "")
                       + (" ; " + " ; ".join(pt.get("reasons") or [])
                          if pt.get("refused") or pt.get("final_blocked") else "")))
    ms = st.get("mode_sur") or {}
    if ms.get("active"):
        out.append(chk("Mode sûr", None, f"actif depuis le {jour_heure(ms.get('since'))} "
                                         f"({ms.get('reason') or 'demandé'}) : aucun achat",
                       "Pour reprendre les achats : python trendguard_bot.py mode-sur off"))
    v = audit.verify(audit.path_for(gcfg))
    if v["events"] or not v["ok"]:
        out.append(chk("Journal d'audit", v["ok"], audit.describe(v),
                       "" if v["ok"] else "Le journal d'audit a été modifié à la main ou abîmé : ne le corrigez pas, "
                                          "gardez-le tel quel et signalez-le (le bot continue d'écrire à la suite)."))
    db = donnees.path_for(gcfg)
    if db != ":memory:" and os.path.exists(db):
        try:
            j = donnees.Journal(db, readonly=True)
            try:
                v = j.verify()
                cr: Dict[str, Any] = j.committee_record() if v["schema"] >= 2 else {"views": 0, "by": {}}
            finally:
                j.close()
            if cr["views"]:
                by = " ; ".join(f"« {r.lower().replace('_', ' ')} » : {x['trades']} trade(s), "
                                f"{fr(x['avg_r'], '+.2f')} R en moyenne" for r, x in sorted(cr["by"].items()))
                out.append(chk("Comité d'agents", None, f"{cr['views']} avis consultatif(s) gardé(s)"
                               + (f" ; trades achetés ensuite selon l'avis : {by}" if by else
                                  " ; aucun trade clos à comparer pour l'instant")
                               + " (jugé à partir de 20 trades par avis)"))
            out.append(chk("Journal financier", v["ok"] if v["schema"] else None, donnees.describe(v),
                           "" if v["ok"] else "Le journal financier a un défaut : python trendguard_bot.py "
                                              "donnees, puis signalez-le (rien n'est corrigé en silence)."))
        except Exception as e:           # un bilan illisible n'empêche pas le rapport
            out.append(chk("Journal financier", None, f"illisible ({type(e).__name__})"))
    mr = st.get("moteur_risque") or {}
    view = mr.get("post") or mr.get("pre")
    if view:
        bear = (st.get("reasoning") or {}).get("bull") is False     # la règle interdit déjà les achats
        text = f"décision du {jour(mr.get('day'))} : " + moteur_risque.describe(view, bear=bear)
        added = mr.get("added") or {}
        if added.get("var95_pct"):
            text += f" Achats du jour : VaR à 95 % {fr(added['var95_pct'], '+.1f')} point(s)."
        if view.get("model"):
            text += f" Calibrage de la VaR : {view['model']}."
        out.append(chk("Moteur de risque", False if view.get("error") else None, text,
                       "Lire le journal du bot ([RISQUE]) : sans évaluation, aucun achat." if view.get("error") else ""))
    return out


def _measured(label: str, make: Callable[[], Check]) -> Check:
    """Un bilan du rapport ; s'il ne peut pas être mesuré, il le dit, et les
    autres continuent."""
    try:
        return make()
    except Exception as e:
        return chk(label, None, f"état non mesuré ({type(e).__name__})")


def _engine_checks(gcfg: Any, st: Dict[str, Any]) -> List[Check]:
    """Les bilans des moteurs, chacun mesuré à part : celui qui échoue
    n'empêche pas les autres."""
    def paper() -> Check:
        close, volume = _cached_close(gcfg)
        ac = acceptation.evaluate(gcfg, st, close=close, volume=volume, params=evolution.params_for(gcfg))
        return chk("Acceptation du paper", None, acceptation.describe(ac))

    def control() -> Check:
        cp = controle.evaluate(gcfg, st, light=True)
        urgent = bool(cp["incidents"]) and cp["incidents"][0]["severity"] in ("P0", "P1")
        return chk("Plan de contrôle", False if urgent else None, controle.describe(cp),
                   "Suivez la procédure de l'incident : python trendguard_bot.py controle" if urgent else "")

    def models() -> Check:
        ap = apprentissage.evaluate(gcfg, st)
        return chk("Gouvernance des modèles", None if ap["boundaries"]["ok"] else False, apprentissage.describe(ap),
                   "" if ap["boundaries"]["ok"] else "Une frontière de l'apprentissage n'est plus tenue : "
                                                     "python trendguard_bot.py apprentissage")

    def security() -> Check:
        cy = cyber.evaluate(gcfg, st, light=True, report={})
        return chk("Cybersécurité", None if cy["egress"]["ok"] else False, cyber.describe(cy),
                   "" if cy["egress"]["ok"] else "Adresse Internet hors liste blanche dans le code : "
                                                 "python trendguard_bot.py cyber")

    def memory() -> Check:
        mm = memoire.evaluate(gcfg, st)
        return chk("Mémoire", False if mm["health"]["p0"] else None, memoire.describe(mm))

    def twin() -> Check:
        close, volume = _cached_close(gcfg)
        return chk("Jumeau numérique", None, jumeau.describe(
            jumeau.evaluate(gcfg, st, close, volume, params=evolution.params_for(gcfg), light=True)))

    def told(label: str, describe: Callable[[Any], str], evaluate: Callable[[], Any]) -> Tuple[str, Callable[[], Check]]:
        return label, lambda: chk(label, None, describe(evaluate()))

    return [_measured(label, make) for label, make in (
        ("Acceptation du paper", paper), ("Plan de contrôle", control), ("Gouvernance des modèles", models),
        ("Cybersécurité", security),
        told("Recherche et connaissances", recherche.describe, lambda: recherche.evaluate(gcfg, st)),
        ("Mémoire", memory),
        told("Modèle du monde", monde.describe, lambda: monde.evaluate(gcfg, st)),
        told("Intelligence causale", causal.describe, lambda: causal.evaluate(gcfg, st)),
        told("Fiabilité (SRE)", sre.describe, lambda: sre.evaluate(gcfg, st, record=True)),
        told("Ingénierie et exploitation", ingenierie.describe, lambda: ingenierie.evaluate(gcfg)),
        told("Gouvernance", gouvernance.describe, lambda: gouvernance.evaluate(gcfg, st)),
        told("Perception", perception.describe,
             lambda: perception.evaluate(gcfg, st, perception.load_caches(gcfg.universe))),
        ("Jumeau numérique", twin),
        told("Mission et objectifs", objectifs.describe, lambda: objectifs.evaluate(gcfg, st)))]


def _decision_checks(gcfg: Any, st: Dict[str, Any]) -> List[Check]:
    """Ce que chaque moteur a dit de la dernière décision, et le registre des
    expériences."""
    out: List[Check] = []
    out.append(chk("Paliers du réel", None, deploiement.describe(gcfg) + " ; exécutions : "
                   + deploiement.describe_quality(st.get("qualite_execution"))))
    au = st.get("autorisation") or {}
    if au.get("day"):
        out.append(chk("Moteur d'autorisation", False if au.get("mismatch") else None,
                       f"décision du {jour(au['day'])} : " + autorisation.describe(au),
                       "Écart entre la matrice des droits et la porte : à signaler (la porte reste l'autorité)."
                       if au.get("mismatch") else ""))
    pol = st.get("politique") or {}
    if pol.get("day"):
        out.append(chk("Moteur de politiques", False if pol.get("mismatch") else None,
                       f"décision du {jour(pol['day'])} : " + politique.describe(pol),
                       "Écart entre le registre des politiques et la porte : à signaler (la porte reste "
                       "l'autorité)." if pol.get("mismatch") else ""))
    pf = st.get("portefeuille") or {}
    if pf.get("day"):
        out.append(chk("Moteur de portefeuille", False if pf.get("error") else None,
                       f"décision du {jour(pf['day'])} : " + moteur_portefeuille.describe(pf)))
    sg = st.get("strategie") or {}
    if sg.get("day"):
        text = (f"décision du {jour(sg['day'])} : fiche {sg.get('id')} v{sg.get('version')}, "
                f"{len(sg.get('candidates') or [])} candidate(s), {sg.get('no_trade', 0)} « pas de trade »")
        text += (" ; ÉCART avec la règle exécutée : " + ", ".join(a.upper() for a in sg["mismatch"])
                 if sg.get("mismatch") else " ; fiche fidèle à la règle exécutée")
        out.append(chk("Moteur de stratégie", None, text))
    fi = st.get("finance") or {}
    if fi.get("day"):
        cal, fis = fi.get("calibration") or {}, fi.get("fis") or {}
        text = (f"décision du {jour(fi['day'])} : {len(fi.get('assets') or {})} crypto(s) analysée(s), "
                f"{len(fi.get('signals') or [])} signal(s), {fi.get('no_trade', 0)} « pas de trade »")
        text += (f" ; prévisions évaluées : {cal['n']}, Brier {fr(cal['brier'], '.3f')} (hasard : 0,250), "
                 f"direction juste {fr(cal['hit_ratio'] * 100, '.0f')} %" if cal.get("n") else
                 " ; aucune prévision encore évaluée (échéance 30 jours)")
        if fis.get("score") is not None:
            text += f" ; note d'intelligence financière {fr(fis['score'] * 100, '.0f')}/100"
        if fi.get("drift"):
            text += " ; dérive : " + " ; ".join(fi["drift"][:3])
        if fi.get("contagion"):
            text += " ; contagion : les cryptos bougent ensemble"
        out.append(chk("Intelligence financière", None, text + " (consultatif)"))
    entries = registre.load(registre.registry_path(gcfg))
    if entries:
        last = entries[-1]
        out.append(chk("Registre des expériences", None,
                       f"{len(entries)} expérience(s) notée(s) ; dernière : {last.get('id')} du "
                       f"{jour(last.get('at'))} ({last.get('kind')})"))
    return out


def _model_advice(row: Dict[str, Any]) -> str:
    """Quoi faire d'un modèle d'IA écarté. Un modèle local n'a pas de clé."""
    if row["status"] == "BLOCKED":
        return f"{row['label']} : banc raté, à refaire (python trendguard_bot.py modeles banc)"
    return f"{row['label']} : pannes répétées, " + (
        "ouvrez Ollama, ou fermez des programmes s'il répond trop lentement" if row["kind"] == "LOCAL"
        else "vérifiez sa clé et son crédit")


def skills_checks(gcfg: Any, st: Optional[Dict[str, Any]]) -> List[Check]:
    """Compétences acquises : apprentissage libre, noyau de savoir, modèles
    d'IA et évolution encadrée ; non mesurées sans l'état du bot (`st` : None)."""
    if st is None:
        return [chk("Compétences", None, NOT_CHECKED)]
    lr = learning.summary(st.get("learning"))
    out = [chk("Apprentissage libre", None, lr["text"]),
           chk("Journal des trades", None, postmortem.summary(st.get("trades") or [])["text"])]
    try:
        out += knowledge_check(gcfg)
    except Exception as e:           # un bilan illisible n'empêche pas le rapport
        out.append(chk("Noyau de savoir", None, f"bilan illisible : {e}"))
    try:
        rows = modeles.status(path=modeles.ledger_path(getattr(gcfg, "watch_db", "")))
        bad = [r for r in rows if r["configured"] and (r["status"] == "BLOCKED" or r["breaker"] == "OPEN")]
        out.append(chk("Modèles d'IA", False if bad else None, modeles.describe(rows),
                       " ; ".join(map(_model_advice, bad)) + "." * bool(bad)))
    except Exception as e:           # trace illisible : le rapport continue
        out.append(chk("Modèles d'IA", None, f"trace illisible ({type(e).__name__})"))
    try:
        g8 = chantiers.live_gate(gcfg, st)
        closed = getattr(gcfg, "run_mode", "paper") == "live" and not g8["open"]
        out.append(chk("Porte du réel", False if closed else None, chantiers.describe_live(g8),
                       "Achats réels bloqués tant qu'elle est fermée : python trendguard_bot.py chantiers portes"
                       if closed else ""))
    except Exception as e:           # mesure impossible : le rapport continue (la porte reste fermée)
        out.append(chk("Porte du réel", None, f"mesure impossible ({type(e).__name__})"))
    if lr["brier_raw"] is not None:
        # Une information, jamais un point à corriger : l'apprentissage se
        # juge sur la durée (au moins 100 prévisions comparées à la clôture).
        enough = lr["forecasts"] >= 100
        better = lr["brier_cal"] <= lr["brier_raw"]
        out.append(chk("Précision des prévisions", True if enough and better else None,
                       f"erreur {fr(lr['brier_raw'], '.3f')} brute, {fr(lr['brier_cal'], '.3f')} "
                       f"corrigée, sur {fr(lr['forecasts'], '.0f')} prévisions"
                       + ("" if enough else " (jugée à partir de 100)")
                       + ("" if not enough or better else " : la correction apprise n'aide pas "
                                                          "encore, elle reste tempérée par le modèle")))
    ev = evolution.summary(gcfg)
    if ev.get("enabled"):
        changes = ", ".join(f"{c['param']} {c['from']} → {c['to']}" for c in ev["changes"]) or "réglages d'origine"
        out.append(chk("Évolution encadrée", None, f"niveau {ev['level']}/{ev['levels']} ({ev['name']}) ; "
                                                   f"{changes}" + (f" ; {ev['last_text']}" if ev.get("last_text") else "")))
        r = ev["risk"]
        out.append(chk("Palier de risque", None, f"{fr(r['pct'], 'g')} % par achat ({fr(r['max_pct'], 'g')} % "
                                                 "au plus, selon l'analyse du bot)"
                       + (f" ; {r['last_text']}" if r.get("last_text") else "")))
    return out
