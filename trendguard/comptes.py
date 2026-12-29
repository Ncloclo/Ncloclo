"""
Vos comptes : Démo, Live, et le capital du bot (docs/COMPTES.md).

    compte Démo      argent fictif, 10 000 USDT au départ : le mode paper du bot
    compte Live      votre compte Binance : le mode réel, derrière tous ses verrous
    capital du bot   la somme que vous lui confiez dans le compte en service ; au
                     reste du compte, il ne touche jamais

Un seul compte est en service à la fois (`RUN_MODE`). Ce module montre et règle,
il ne passe aucun ordre. Passer en Live demande que vous ayez vous-même, à la
main, écrit les deux verrous du réel dans `.env` : ni le panneau ni ce module ne
les écrivent, et tant qu'une condition manque (`steps`), rien ne bascule. Dans le
compte Live en service, le capital du bot ne peut que baisser d'ici.

    python trendguard_bot.py comptes                  # vos comptes, et ce qui manque avant le Live
    python trendguard_bot.py comptes demo 10000       # la somme du compte Démo (nouvel essai)
    python trendguard_bot.py comptes capital 500      # le capital du bot dans le compte en service
    python trendguard_bot.py comptes live             # passer en Live (phrase à recopier)
    python trendguard_bot.py comptes retour           # revenir en Démo
"""

from __future__ import annotations

import argparse
import contextlib
import dataclasses
import os
import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Mapping, NamedTuple, Optional, Sequence, Tuple

import v29

from . import audit, autonomy, chantiers, compte_binance
from .config import (
    ACCOUNT_NAMES,
    BOT_CAPITAL,
    NEW_TRIAL,
    BadSettings,
    GuardConfig,
    any_exposed,
    change_settings,
    fixed_at_launch,
    load_guard_config_from_env,
    setting_now,
)
from .journal import silent_logger
from .market_watch import http_json
from .systeme import account_start, on_server, read_state, realized_since
from .texte import fr, jour

DEMO_LEAST, DEMO_MOST = 100.0, 1_000_000.0      # sous 100 USDT, des achats sont refusés (docs/PETIT_CAPITAL.md)
LIVE_LEAST = compte_binance.MIN_LIVE_CAPITAL
PHRASE = "PASSER EN LIVE"                       # à recopier pour changer de compte
STOP_SEC = 300                                  # le bot finit son cycle avant de s'arrêter
LOCKS = "ENABLE_LIVE_TRADING=true\nLIVE_TRADING_CONFIRMATION=I_UNDERSTAND_RISK"
SET_KEYS = r".venv\Scripts\python trendguard_bot.py set-keys"
CHOICES = (".selection.json", ".sections.json")     # vos choix vous suivent d'un compte à l'autre
AT_NEXT_START = "Le bot l'appliquera à son prochain démarrage (bouton AUTO)."


def money(v: float) -> str:
    """« 10 000 USDT », « 381,50 USDT »."""
    return fr(v, ",.0f" if v == int(v) else ",.2f") + " USDT"


def _plain(v: float) -> str:
    return str(int(v)) if v == int(v) else f"{v:.2f}"


# ---------- Ce que contient un compte ----------

def account(rows: Sequence[Mapping[str, Any]], cash: float, start: Optional[float]) -> Dict[str, Any]:
    """Un compte en chiffres : sa valeur, ce qui est libre, ce qui est investi
    (au cours du moment, sinon au prix d'achat) et le gain depuis `start`."""
    invested = sum(float(r["qty"]) * float(r.get("price") or r["entry"]) for r in rows)
    cost = sum(float(r.get("cost") or float(r["qty"]) * float(r["entry"])) for r in rows)
    value = cash + invested
    gain = None if start is None else value - start
    return {"capital": start, "value": value, "free": cash, "invested": invested, "cost": cost, "positions": len(rows),
            "gain": gain, "gain_pct": None if gain is None or not start else gain / start * 100}


def bot_part(acct: Mapping[str, Any], cap: float, realized: float) -> Dict[str, Any]:
    """Le capital du bot dans ce compte : la somme confiée (`cap` ; 0 : tout le
    compte), ce qu'elle vaut, ce qu'elle a gagné, et ce qu'il peut encore
    dépenser. Le même calcul que le bot (`_apply_capital_cap`) : la somme
    confiée, plus ses gains et ses pertes."""
    if not cap > 0:
        return {"cap": 0.0, "whole": True, "entrusted": acct["capital"], "value": acct["value"], "free": acct["free"],
                "invested": acct["invested"], "gain": acct["gain"], "gain_pct": acct["gain_pct"], "outside": 0.0}
    value = max(0.0, min(acct["value"], cap + realized + acct["invested"] - acct["cost"]))
    free = max(0.0, min(acct["free"], value - acct["invested"]))
    return {"cap": cap, "whole": False, "entrusted": cap, "value": value, "free": free, "invested": acct["invested"],
            "gain": value - cap, "gain_pct": (value / cap - 1) * 100, "outside": max(0.0, acct["value"] - value)}


def demo_rows(state: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Les positions fictives du bot, telles que son état les garde."""
    held = (state.get("paper") or {}).get("holdings") or {}
    return [{"asset": a, "qty": h["qty"], "entry": h["entry"], "stop": h["stop"], "disaster": h.get("disaster"),
             "risk": h["risk_quote"], "cost": h.get("cost"), "entry_date": h.get("entry_date")}
            for a, h in sorted(held.items())]


def past_trials(state: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Les essais Démo terminés, gardés par le bot, le plus récent d'abord."""
    return [{"capital": t.get("capital"), "start": t.get("started_at"), "end": t.get("ended_at"),
             "trades": len(t.get("trades") or []), "realized": t.get("realized_pnl_total") or 0.0}
            for t in reversed(state.get("paper_archive") or [])]


def real_rows(db_file: str, universe: Sequence[str], quote: str = compte_binance.QUOTE) -> List[Dict[str, Any]]:
    """Les positions réelles du bot, lues dans sa base (une fiche par paire),
    sous la même forme que `demo_rows`."""
    if not db_file or not os.path.exists(db_file):
        return []
    out = []
    with contextlib.closing(v29.Store(db_file, silent_logger("trendguard.comptes"))) as store:
        for base in universe:
            ctx = store.load_context(key=f"ctx:{base}/{quote}")
            if ctx and ctx.position.in_position:
                p = ctx.position
                out.append({"asset": base.lower(), "qty": p.amount_held, "entry": p.buy_price,
                            "stop": p.soft_stop or p.sl_price, "disaster": p.sl_price, "risk": p.risk_quote_initial,
                            "cost": p.cost_basis * p.amount_held, "entry_date": p.opened_at})
    return out


# ---------- Avant le Live ----------

class Now(NamedTuple):
    """Les réglages du compte Live tels qu'ils sont écrits maintenant."""
    key: str
    secret: str
    testnet: bool
    cap: Optional[float]                # None : illisible
    armed: bool                         # vos deux verrous sont écrits
    shown: Optional[bool]               # la clé a déjà été montrée (None : la liste des clés exposées ne se lit pas)


def now_set(env: Optional[Mapping[str, str]] = None) -> Now:
    """Lit `.env` tel qu'il est maintenant : une clé ou un verrou vient
    peut-être d'y être écrit. `env` : des réglages donnés à part (essais)."""
    try:
        cap: Optional[float] = v29.read_number(setting_now(BOT_CAPITAL["live"], env) or "0")
    except ValueError:
        cap = None
    # Les seuls mots acceptés par le verrou lui-même (v29.live_switch).
    armed = (setting_now("ENABLE_LIVE_TRADING", env).lower() in ("1", "true", "yes", "on")
             and setting_now("LIVE_TRADING_CONFIRMATION", env) == "I_UNDERSTAND_RISK")
    key, secret = setting_now("BINANCE_API_KEY", env), setting_now("BINANCE_API_SECRET", env)
    return Now(key, secret, v29.yes_no(setting_now("BINANCE_TESTNET", env)) is True, cap, armed, any_exposed(key, secret))


def _step(key: str, label: str, ok: Optional[bool], detail: str, todo: str = "", copy: str = "") -> Dict[str, Any]:
    return {"key": key, "label": label, "ok": ok, "detail": detail, "todo": "" if ok else todo, "copy": "" if ok else copy}


def _key_step(now: Now) -> Dict[str, Any]:
    """Une clé est enregistrée, et personne d'autre que vous ne l'a vue."""
    label = "Votre compte Binance est relié"
    where = "dans un terminal du serveur (SSH)" if on_server() else "dans un terminal ouvert dans le dossier du bot"
    if not (now.key and now.secret):
        return _step("cle", label, False, "aucune clé",
                     "Sur Binance, créez une clé API avec la lecture et le trading Spot, sans droit de retrait. Puis "
                     f"saisissez-la vous-même {where} : rien ne s'affiche pendant la saisie.", SET_KEYS)
    if now.shown is None:
        return _step("cle", label, False, "la liste des clés exposées ne se lit pas",
                     "Tant qu'elle ne se lit pas, rien ne dit que votre clé est restée secrète.")
    if now.shown:
        return _step("cle", label, False, "cette clé a déjà été montrée",
                     f"Supprimez-la chez Binance, créez-en une autre, puis saisissez-la vous-même {where}.", SET_KEYS)
    return _step("cle", label, True, "clé enregistrée sur l'ordinateur du bot")


def _rights_step(linked: bool, real: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """La clé achète et vend, et ne peut jamais retirer."""
    label = "La clé achète et vend, jamais ne retire"
    if not linked or real is None:
        return _step("droits", label, None, "vérifiés dès que la clé est enregistrée" if not linked else "pas encore lus")
    if not real["ok"]:
        return _step("droits", label, False, real["why"], "Tant que Binance refuse la lecture, le Live reste fermé.")
    r = real["rights"]
    if r["withdraw"] is None:
        return _step("droits", label, False, "Binance n'a pas donné les droits de la clé", "Réessayez dans un instant.")
    if r["withdraw"]:
        return _step("droits", label, False, "le retrait est AUTORISÉ", "Désactivez tout de suite le droit de retrait de "
                     "cette clé : Binance ▸ Gestion des API ▸ Modifier les restrictions.")
    if not r["trade"]:
        return _step("droits", label, False, "le trading Spot n'est pas autorisé", "Activez le trading Spot de cette clé : "
                     "Binance ▸ Gestion des API ▸ Modifier les restrictions.")
    if r["extra"]:
        return _step("droits", label, False, "droits inutiles au bot : " + ", ".join(r["extra"]),
                     "Décochez-les : Binance ▸ Gestion des API ▸ Modifier les restrictions.")
    return _step("droits", label, True, "acheter et vendre seulement ; retrait interdit")


def _capital_step(cap: Optional[float], real: Optional[Mapping[str, Any]]) -> Dict[str, Any]:
    """La somme confiée au bot est écrite, et le compte la contient."""
    label = "Le capital du bot est fixé"
    todo = f"Écrivez la somme que vous lui confiez, {money(LIVE_LEAST)} au moins : c'est tout ce qu'il pourra utiliser."
    if cap is None:
        return _step("capital", label, False, "somme illisible dans .env (TG_MAX_CAPITAL)", todo)
    if not cap > 0:
        return _step("capital", label, False, "pas encore fixé", todo)
    if cap < LIVE_LEAST:
        return _step("capital", label, False, f"{money(cap)} : trop peu, Binance refuserait la plupart des ordres", todo)
    if real is not None and real["ok"]:
        if cap > real["total"]:
            return _step("capital", label, False, f"{money(cap)} confiés, mais le compte n'en contient que {money(round(real['total'], 2))}",
                         "Baissez cette somme, ou déposez ce qui manque sur Binance.")
        if real["free"] < LIVE_LEAST:
            return _step("capital", label, False, f"seulement {money(round(real['free'], 2))} libres en USDT",
                         "Le bot achète avec des USDT : convertissez sur Binance la somme que vous lui confiez.")
    return _step("capital", label, True, f"{money(cap)} : au reste du compte, le bot ne touche jamais")


def steps(now: Now, real: Optional[Mapping[str, Any]], gate: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Ce qu'il faut avant le Live, dans l'ordre. `ok` : fait (True), à faire
    (False), pas encore vérifiable (None). `real` : le compte lu par
    `compte_binance.read`, None s'il ne l'a pas encore été ; `gate` : la porte
    du réel (`chantiers.live_gate`)."""
    items, met = gate.get("items") or [], sum(1 for _l, ok, _d in gate.get("items") or [] if ok)
    proved = _step("porte", "Le bot a fait ses preuves en Démo", bool(gate.get("open")),
                   f"{met} conditions réunies sur {len(items)}" if items else "; ".join(gate.get("missing") or ["non mesurée"]),
                   "Le bot les mesure lui-même chaque jour ; il n'y a rien à faire que le laisser tourner et corriger ce "
                   "qui est marqué.")
    proved["items"] = [{"label": label, "ok": bool(ok), "detail": detail} for label, ok, detail in items]
    return [
        _key_step(now), _rights_step(bool(now.key and now.secret), real), _capital_step(now.cap, real), proved,
        _step("verrous", "Vos deux verrous sont écrits, de votre main", now.armed,
              "le réel est armé par vous" if now.armed else "le réel n'est pas armé",
              ("Sur le serveur, ouvrez le fichier .env (commande « trendguard reglages »)" if on_server() else
               "Ouvrez le fichier .env du dossier du bot") + " et ajoutez ces deux lignes vous-même. Ce panneau ne les écrira "
              "jamais : elles sont votre signature.", LOCKS)]


def ready(found: Sequence[Mapping[str, Any]]) -> bool:
    """Tout est fait : une condition non vérifiée n'est pas une condition remplie."""
    return bool(found) and all(s["ok"] is True for s in found)


def gate_now(gcfg: GuardConfig, state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """La porte du réel, mesurée maintenant ; une mesure impossible la ferme."""
    return dict(chantiers.summary(gcfg, state)["live"])


# ---------- Vos réglages ----------

def _amount(raw: Any, least: float, most: float, what: str) -> float:
    """Une somme saisie : « 10 000 », « 10000 », « 250,50 ». Refusée, elle dit pourquoi."""
    try:
        v = round(v29.read_number(str(raw).upper().replace("USDT", "").replace("$", "")), 2)
    except ValueError:
        raise ValueError(f"{what} : écrivez un nombre seul, par exemple {fr(max(least, 500.0), ',.0f')}.") from None
    if not least <= v <= most:
        raise ValueError(f"{what} : entre {money(least)} et {money(most)}.")
    return v


def commanded(*names: str) -> None:
    """Refuse d'écrire un réglage que `.env` ne commande pas."""
    for name in names:
        if fixed_at_launch(name):
            raise ValueError(f"{name} a été donné au lancement du programme (Docker, terminal) : changez-le là-bas, .env ne "
                             "le commande pas.")


def write_env(values: Dict[str, str]) -> None:
    """Écrit ces réglages dans `.env`, s'il les commande tous."""
    commanded(*values)
    change_settings(values)


def with_sums(gcfg: GuardConfig, written: Mapping[str, str]) -> GuardConfig:
    """La configuration, avec les sommes qui viennent d'être écrites."""
    caps = {mode: float(written[name]) for mode, name in BOT_CAPITAL.items() if name in written}
    return dataclasses.replace(gcfg, paper_capital=float(written.get("TG_PAPER_CAPITAL", gcfg.paper_capital)),
                               max_capital=caps.get(gcfg.run_mode, gcfg.max_capital),
                               live_capital=caps.get("live", gcfg.live_capital))


def apply_now(gcfg: GuardConfig) -> str:
    """Le bot ne lit ses réglages qu'à son démarrage : en marche, il redémarre
    seul, une fois son cycle fini ; arrêté, il les lira au prochain."""
    if autonomy.lock_held(gcfg.lock_file) and autonomy.request_restart(gcfg):
        return "Le bot redémarre pour l'appliquer : comptez une minute."
    return AT_NEXT_START


def demo_cap(gcfg: GuardConfig) -> float:
    """Le capital du bot dans le compte Démo (0 : tout le compte), quel que
    soit le compte en service."""
    if gcfg.run_mode == "paper":
        return gcfg.max_capital
    try:
        return max(0.0, v29.read_number(setting_now(BOT_CAPITAL["paper"]) or "0"))
    except ValueError:                            # illisible : la Démo refusera de démarrer, et nommera ce réglage
        return 0.0


def _again_mark(gcfg: GuardConfig) -> str:
    """La demande de recommencer l'essai Démo, que le bot lit à son démarrage."""
    return autonomy.sidecar(autonomy.of_mode(gcfg.lock_file, "paper"), NEW_TRIAL)


def waiting(gcfg: GuardConfig, state: Mapping[str, Any]) -> bool:
    """Un nouvel essai Démo attend-il que le bot redémarre ? (une autre somme
    est écrite, ou vous avez demandé de recommencer)"""
    mark, basis = _again_mark(gcfg), state.get("capital_basis")
    if mark and os.path.exists(mark):
        return True
    return isinstance(basis, dict) and (basis.get("paper_capital"), basis.get("max_capital")) != (gcfg.paper_capital, demo_cap(gcfg))


Write = Callable[[Dict[str, str]], Any]            # la démonstration du panneau écrit en mémoire


def set_demo(gcfg: GuardConfig, raw: Any, state: Mapping[str, Any], again: bool = False, write: Write = write_env) -> str:
    """La somme du compte Démo. Un nouvel essai commence, l'ancien est gardé ;
    la même somme : seulement si vous demandez de recommencer (`again`)."""
    v = _amount(raw, DEMO_LEAST, DEMO_MOST, "Compte Démo")
    same = v == (account_start(state) or gcfg.paper_capital) == gcfg.paper_capital
    if same and not again:
        raise ValueError(f"Le compte Démo est déjà à {money(v)} : « Recommencer » ouvre un nouvel essai à cette somme.")
    told = f"Compte Démo : {money(v)} fictifs. Un nouvel essai commence ; l'ancien est gardé dans vos essais terminés. "
    wanted = {"TG_PAPER_CAPITAL": _plain(v)}
    if demo_cap(gcfg) >= v:                       # plus que le compte n'en contient
        wanted[BOT_CAPITAL["paper"]] = "0"
        told += "Le capital du bot redevient tout le compte. "
    write(wanted)
    if same and _again_mark(gcfg):                # une autre somme suffit à ouvrir un nouvel essai
        autonomy.write_text(_again_mark(gcfg), _plain(v))
    return told + (apply_now(gcfg) if gcfg.run_mode == "paper" else "Il vous attendra au retour en Démo.")


def set_bot_capital(gcfg: GuardConfig, mode: str, raw: Any, write: Write = write_env) -> str:
    """Le capital du bot dans un compte. Démo : toute somme, ou 0 pour tout le
    compte. Live : une somme fixée ; s'il est en service, elle ne peut que
    baisser d'ici (l'augmenter demande d'écrire dans `.env` soi-même)."""
    name, live = BOT_CAPITAL[mode], mode == "live"
    whole = not live and str(raw).strip() in ("", "0")
    top = DEMO_MOST if live else gcfg.paper_capital
    v = 0.0 if whole else _amount(raw, LIVE_LEAST, top, "Capital du bot")
    in_service = gcfg.run_mode == mode
    if v == (gcfg.live_capital if live else demo_cap(gcfg)) and (v or whole):
        raise ValueError(f"Le capital du bot en {ACCOUNT_NAMES[mode]} est déjà {'de ' + money(v) if v else 'tout le compte'}.")
    if live and in_service and gcfg.max_capital > 0 and v > gcfg.max_capital:
        raise ValueError(f"En Live, le capital du bot ne peut que baisser d'ici ({money(gcfg.max_capital)} aujourd'hui). Pour "
                         f"l'augmenter, écrivez vous-même {name} dans le fichier .env.")
    write({name: _plain(v)})
    told = f"Capital du bot en {ACCOUNT_NAMES[mode]} : " + (f"{money(v)}. " if v else "tout le compte. ")
    told += "" if live else "Un nouvel essai commence ; l'ancien est gardé dans vos essais terminés. "
    return told + (apply_now(gcfg) if in_service else "Il s'appliquera quand ce compte sera en service.")


# ---------- Changer de compte ----------

def why_not_live(found: Sequence[Mapping[str, Any]]) -> str:
    """Ce qui tient le Live fermé, en une phrase ; "" : tout est fait."""
    if ready(found):
        return ""
    return "Le Live reste fermé. À faire d'abord : " + " ; ".join(s["label"] for s in found if s["ok"] is not True) + "."


def why_not_back(held: Sequence[Any]) -> str:
    """Ce qui empêche de revenir en Démo : jamais une position réelle laissée
    sans bot pour surveiller son stop. "" : rien."""
    return "" if not held else (f"Le bot tient {len(held)} position(s) réelle(s) : il doit rester en Live tant qu'elles sont "
                                "ouvertes, pour surveiller leurs stops.")


def confirmed(phrase: Any) -> bool:
    """La phrase recopiée est-elle la bonne ?"""
    return " ".join(str(phrase or "").upper().split()) == PHRASE


def note_path(gcfg: GuardConfig) -> str:
    """Le dernier changement de compte, réussi ou refusé, pour la page."""
    return autonomy.sidecar(autonomy.of_mode(gcfg.lock_file, "paper"), ".compte.json")


def note(gcfg: GuardConfig, to: str, ok: Optional[bool], why: str) -> None:
    """Garde l'issue d'un changement de compte (`ok` à None : en cours)."""
    path = note_path(gcfg)
    if path:
        with contextlib.suppress(OSError):        # la page le dira moins bien ; le compte, lui, est déjà le bon
            autonomy.write_json(path, {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "to": to, "ok": ok,
                                       "why": why})


def config_for(mode: str) -> GuardConfig:
    """Le bot tel qu'il serait dans ce compte. En Live, `BadSettings` si l'un
    de vos deux verrous manque : le refus vient des verrous eux-mêmes. Pour un
    programme à un seul fil : `RUN_MODE` change le temps de la lecture."""
    before = os.environ.get("RUN_MODE")
    os.environ["RUN_MODE"] = mode
    try:
        return load_guard_config_from_env()
    finally:
        if before is None:
            os.environ.pop("RUN_MODE", None)
        else:
            os.environ["RUN_MODE"] = before


def _held(gcfg: GuardConfig) -> bool:
    return autonomy.lock_held(gcfg.lock_file) or bool(autonomy.supervisor_status(gcfg).get("running"))


def _stop_bot(gcfg: GuardConfig, wait: Callable[[float], Any], clock: Callable[[], float]) -> bool:
    """Arrête proprement le bot du compte en service ; s'il n'a pas fini à
    temps, la demande est retirée et il continue."""
    if not _held(gcfg):
        return True
    autonomy.request_stop(gcfg, "changement de compte")
    limit = clock() + STOP_SEC
    while _held(gcfg):
        if clock() > limit:
            autonomy.allow_start(gcfg)
            return False
        wait(1.0)
    return True


def _carry(gcfg: GuardConfig, target: GuardConfig) -> None:
    """Vos choix (cryptos, sections) suivent d'un compte à l'autre : le bot n'y
    achète pas une crypto que vous aviez décochée."""
    for ext in CHOICES:
        mine = autonomy.read_strict(autonomy.sidecar(gcfg.lock_file, ext))
        if mine:
            autonomy.write_json(autonomy.sidecar(target.lock_file, ext), mine)


def change(gcfg: GuardConfig, to: str, say: Callable[[str], Any] = print, restart: Callable[[], bool] = autonomy.restart_panel,
           wait: Callable[[float], Any] = time.sleep, clock: Callable[[], float] = time.monotonic) -> bool:
    """Met l'autre compte en service : le bot s'arrête, `RUN_MODE` est écrit, le
    panneau se rouvre. Le bot, lui, attend votre clic sur AUTO. Les conditions
    ont été vérifiées par l'appelant (`main`) ; les verrous du réel le sont
    encore ici, par la configuration elle-même."""
    def refuse(why: str) -> bool:
        note(gcfg, to, False, why)
        say(f"❌ {why} Rien n'a changé.")
        return False
    try:
        target = config_for(to)
    except BadSettings as e:
        return refuse(f"{e}.")
    if target.db_file == gcfg.db_file:
        return refuse("TG_DB_FILE impose la même base aux deux comptes : retirez ce réglage de .env.")
    try:
        _carry(gcfg, target)
    except (OSError, ValueError):
        return refuse("Vos choix de cryptos et de sections ne se lisent pas : refaites-les dans le panneau.")
    say(f"Arrêt du bot en {ACCOUNT_NAMES[gcfg.run_mode]} : il finit son cycle…")
    if not _stop_bot(gcfg, wait, clock):
        return refuse("Le bot n'a pas pu s'arrêter à temps : réessayez dans quelques minutes.")
    autonomy.request_stop(target, "clic sur AUTO attendu")       # il ne démarre jamais seul dans son nouveau compte
    change_settings({"RUN_MODE": to})
    with contextlib.suppress(OSError, ValueError):               # une trace manquante ne remet pas l'ancien compte
        audit.AuditLog(audit.path_for(gcfg)).append(
            "vous", "compte.change", "compte", "appliqué", reason=f"compte {ACCOUNT_NAMES[to]} mis en service",
            before={"compte": gcfg.run_mode}, after={"compte": to})
    note(gcfg, to, True, "")
    say(f"✅ Compte {ACCOUNT_NAMES[to]} en service. Le bot attend votre clic sur AUTO.")
    if not restart():
        say("Fermez puis rouvrez le panneau pour qu'il suive ce compte.")
    return True


# ---------- Commande ----------

def public_prices() -> Dict[str, float]:
    """Le cours en USDT de chaque crypto de Binance, sans clé."""
    rows = http_json(f"{v29.PUBLIC_DATA_API}/ticker/price")
    return {str(r["symbol"])[:-len(compte_binance.QUOTE)]: float(r["price"]) for r in rows
            if str(r["symbol"]).endswith(compte_binance.QUOTE)}


def render(gcfg: GuardConfig, state: Mapping[str, Any], real: Optional[Mapping[str, Any]],
           found: Sequence[Mapping[str, Any]], cap: Optional[float]) -> str:
    """Vos comptes en quelques lignes, et ce qui manque avant le Live."""
    rows, book = demo_rows(state), state.get("paper") or {}
    start = account_start(state) or gcfg.paper_capital
    demo = account(rows, float(book.get("cash", start)), start)
    part = bot_part(demo, demo_cap(gcfg), realized_since(state))
    lines = [f"En service : compte {ACCOUNT_NAMES[gcfg.run_mode]}", "",
             f"Compte Démo (argent fictif)   {money(round(demo['value'], 2))}, départ {money(start)}"
             + (f" le {jour(state.get('started_at'))}" if state.get("started_at") else ""),
             f"  Capital du bot              {'tout le compte' if part['whole'] else money(part['cap'])}"
             f" ; libre {money(round(part['free'], 2))}",
             "Compte Live (Binance)         " + ("aucune clé enregistrée" if real is None else real["why"] if not real["ok"]
                                                 else f"{money(round(real['total'], 2))}, dont {money(round(real['free'], 2))} "
                                                 "libres" + (" (testnet : argent fictif de Binance)" if real["testnet"] else "")),
             "  Capital du bot              " + ("illisible" if cap is None else money(cap) if cap > 0 else "pas encore fixé"),
             "", "Avant le Live :"]
    for s in found:
        lines.append(f"  {'✔' if s['ok'] else '✘' if s['ok'] is False else '…'} {s['label']} : {s['detail']}")
        lines += [f"      {s['todo']}"] if s["todo"] else []
        lines += [f"        {row}" for row in s["copy"].splitlines()]
    return "\n".join(lines)


def _refused(gcfg: GuardConfig, to: str, why: str) -> int:
    note(gcfg, to, False, why)
    print(f"❌ {why}")
    return 1


def _back(gcfg: GuardConfig) -> int:
    """Revenir en Démo : jamais en laissant une position réelle sans bot."""
    if gcfg.run_mode == "paper":
        print("Le compte Démo est déjà en service.")
        return 0
    why = why_not_back(real_rows(gcfg.db_file, gcfg.universe))
    if why:
        return _refused(gcfg, "paper", why)
    return 0 if change(gcfg, "paper") else 1


def _go_live(gcfg: GuardConfig, now: Now, found: Sequence[Mapping[str, Any]], phrase: Optional[str],
             ask: Callable[[str], str]) -> int:
    """Passer en Live : tout doit être fait, et la phrase recopiée."""
    if gcfg.run_mode == "live":
        print("Le compte Live est déjà en service.")
        return 0
    why = why_not_live(found)
    if why:
        return _refused(gcfg, "live", why)
    if phrase is None:
        phrase = ask(f"Le bot pourra utiliser {money(now.cap or 0)} de votre compte Binance"
                     f"{' (testnet)' if now.testnet else ', en argent réel'}. Écrivez « {PHRASE} » pour confirmer : ")
    if not confirmed(phrase):
        return _refused(gcfg, "live", "Phrase de confirmation différente : le compte Démo reste en service.")
    return 0 if change(gcfg, "live") else 1


def look(prices: compte_binance.Prices, env: Optional[Mapping[str, str]] = None,
         read: Callable[..., Dict[str, Any]] = compte_binance.read) -> Tuple[Now, Optional[Dict[str, Any]]]:
    """Les réglages du Live et le compte Binance, lus maintenant ; le compte
    est None tant qu'aucune clé n'est enregistrée."""
    now = now_set(env)
    return now, read(now.key, now.secret, now.testnet, prices) if now.key and now.secret else None


def main(argv: Optional[Sequence[str]] = None, ask: Callable[[str], str] = input,
         read: Callable[..., Dict[str, Any]] = compte_binance.read) -> int:
    """La commande `comptes` : montrer, régler la Démo ou le capital du bot,
    changer de compte. Le bouton Live du panneau passe par elle (`--phrase`) :
    tout y est vérifié de nouveau, dans un programme à part qui survit au
    redémarrage du panneau."""
    ap = argparse.ArgumentParser(description="Vos comptes : Démo, Live et capital du bot")
    ap.add_argument("action", nargs="?", default="etat", choices=("etat", "demo", "capital", "live", "retour"))
    ap.add_argument("somme", nargs="?", default="", help="(demo, capital) en USDT")
    ap.add_argument("--recommencer", action="store_true", help="(demo) nouvel essai à la même somme")
    ap.add_argument("--phrase", default=None, help=argparse.SUPPRESS)       # déjà recopiée dans le panneau
    args = ap.parse_args(argv)
    gcfg = load_guard_config_from_env()
    demo_db = autonomy.of_mode(gcfg.db_file, "paper")
    try:
        if args.action == "demo":
            print(set_demo(gcfg, args.somme or gcfg.paper_capital, read_state(demo_db), args.recommencer))
            return 0
        if args.action == "capital":
            print(set_bot_capital(gcfg, gcfg.run_mode, args.somme))
            return 0
        if args.action in ("live", "retour") and args.phrase is None:
            commanded("RUN_MODE")                 # le panneau, lui, l'a déjà vérifié : il donne RUN_MODE à ses outils
    except ValueError as e:
        print(f"❌ {e}")
        return 2
    if args.action == "retour":
        return _back(gcfg)
    now, real = look(public_prices, read=read)
    found = steps(now, real, gate_now(gcfg))
    if args.action == "live":
        return _go_live(gcfg, now, found, args.phrase, ask)
    print(render(gcfg, read_state(demo_db), real, found, now.cap))
    return 0
