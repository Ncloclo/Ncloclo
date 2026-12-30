#!/usr/bin/env python3
"""
Alertes TrendGuard : Telegram, e-mail et WhatsApp.

Les notifications du bot (arrêt d'urgence, retrait officiel d'une crypto
détenue, alerte de la veille, décision bloquée…) partent sur Telegram comme
avant, et aussi par e-mail et WhatsApp selon ALERT_LEVEL :
  critical (défaut) : alertes critiques seulement ;
  all               : aussi le résumé quotidien et les autres messages.
L'envoi se fait dans un fil dédié : un serveur de messagerie lent ne
retarde jamais une action de trading, et une panne d'un canal n'empêche
pas les autres. Une alerte critique ratée faute de réseau (PC qui se
réveille, Internet coupé) est renvoyée dès que le réseau revient, marquée
« en retard » ; un mot de passe refusé reste affiché comme la cause à
corriger, même si une coupure du réseau suit.

  python trendguard_bot.py alerts configurer     # saisie guidée (mots de passe masqués)
  python trendguard_bot.py alerts tester         # message de test sur chaque canal

Variables (.env) :
  E-mail   : SMTP_HOST, SMTP_PORT (587 = STARTTLS, 465 = SSL), SMTP_USER,
             SMTP_PASSWORD, ALERT_EMAIL_TO
  WhatsApp : WHATSAPP_PROVIDER=callmebot (gratuit, usage personnel) avec
             WHATSAPP_PHONE et CALLMEBOT_APIKEY ; ou WHATSAPP_PROVIDER=twilio
             avec WHATSAPP_PHONE, TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
             TWILIO_WHATSAPP_FROM
"""

from __future__ import annotations

import base64
import os
import queue
import smtplib
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from email.message import EmailMessage
from typing import Any, Callable, Dict, List, Optional, Tuple

import v29

from . import autonomy
from .systeme import typed

WHATSAPP_MAX = 1500          # caractères par message WhatsApp
ERROR_MAX = 300              # caractères gardés d'une cause d'échec
PAUSE_AFTER = 3              # refus du mot de passe à la suite avant la pause
PAUSE_RETRY_SEC = 24 * 3600  # en pause : un essai par jour
PAUSE_FILE = os.path.join(v29.FILES_DIR, "trendguard.alertes.json")
RETRY_EVERY_SEC = 300        # alerte critique ratée faute de réseau : nouvel essai toutes les 5 min…
RETRY_FOR_SEC = 6 * 3600     # … pendant 6 h au plus


def _env(env: Dict[str, str], name: str, default: str = "") -> str:
    return (env.get(name) or default).strip()


def network_failure(e: Optional[BaseException]) -> bool:
    """Panne passagère du réseau (serveur introuvable, délai dépassé,
    connexion impossible) : l'envoi vaut d'être retenté. Jamais un mot de
    passe ou un envoi refusés."""
    if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
        return True
    return isinstance(e, (socket.gaierror, TimeoutError, ConnectionError, smtplib.SMTPConnectError))


def refused(e: Exception, already: int = 0) -> bool:
    """Le serveur refuse le mot de passe. Une connexion coupée ne compte
    qu'après un premier refus (`already`) : c'est ce que fait Gmail quand
    les refus se répètent ; seule, c'est une panne passagère."""
    return isinstance(e, smtplib.SMTPAuthenticationError) or (
        already > 0 and isinstance(e, smtplib.SMTPServerDisconnected))


class Pause:
    """Après trois refus du mot de passe à la suite, un canal n'essaie plus
    qu'une fois par jour : chaque essai raté est une connexion refusée sur
    votre compte de messagerie, qui finit par se bloquer. L'envoi reprend
    dès qu'un essai réussit ou que le fichier .env change (nouveau mot de
    passe enregistré) ; un test demandé est toujours envoyé."""

    def __init__(self, path: str, env_file: str = "", clock: Callable[[], float] = time.time):
        self.path, self.env_file, self.clock = path, env_file, clock

    def held(self, name: str) -> Optional[str]:
        """Cause de la pause du canal, ou None s'il peut envoyer."""
        s = autonomy.read_json(self.path).get(name) or {}
        n, last = int(s.get("refusals") or 0), float(s.get("last_try") or 0)
        if n < PAUSE_AFTER or self.clock() - last >= PAUSE_RETRY_SEC:
            return None
        try:
            if os.path.getmtime(self.env_file) > last:
                return None
        except OSError:
            pass
        return (f"en pause après {n} refus du mot de passe (un essai par jour) : enregistrez le "
                "bon avec python trendguard_bot.py alerts configurer (Gmail : « mot de passe "
                "d'application », myaccount.google.com/apppasswords)")

    def note(self, name: str, error: Optional[Exception]) -> None:
        """Résultat d'un essai : réussi (None), mot de passe refusé, ou autre
        panne (réseau…), qui ne compte pas."""
        try:
            state = autonomy.read_to_rewrite(self.path)
            already = int((state.get(name) or {}).get("refusals") or 0)
            if error is None:
                if name not in state:
                    return
                del state[name]
            elif refused(error, already):
                state[name] = {"refusals": already + 1, "last_try": self.clock()}
            else:
                return
            if state:
                autonomy.write_json(self.path, state)
            else:
                os.remove(self.path)
        except OSError:
            pass


# ══════════════════════════════════════════════════════════════════════
# CANAUX
# ══════════════════════════════════════════════════════════════════════

class EmailChannel:
    name, label = "email", "E-mail"

    def __init__(self, host: str, port: int, user: str, password: str, to: str,
                 smtp_factory: Optional[Callable[..., Any]] = None):
        self.host, self.port, self.user = host, port, user
        self.password, self.to = password, to
        self.smtp_factory = smtp_factory

    @classmethod
    def from_env(cls, env: Dict[str, str]) -> "EmailChannel":
        return cls(_env(env, "SMTP_HOST"), v29._env_i("SMTP_PORT", 587, env), _env(env, "SMTP_USER"),
                   env.get("SMTP_PASSWORD", ""), _env(env, "ALERT_EMAIL_TO"))

    @property
    def enabled(self) -> bool:
        return bool(self.host and self.to)

    @property
    def secrets(self) -> List[str]:
        return [self.password]

    supports_html = True

    def send(self, subject: str, text: str, html: Optional[str] = None) -> None:
        """Texte brut, et page mise en forme en plus si `html` est donné (la
        messagerie affiche la page, ou le texte si elle ne lit pas le HTML)."""
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.user or self.to
        msg["To"] = self.to
        msg.set_content(text)
        if html:
            msg.add_alternative(html, subtype="html")
        context = ssl.create_default_context()
        if self.smtp_factory is not None:
            smtp = self.smtp_factory(self.host, self.port)
        elif self.port == 465:
            smtp = smtplib.SMTP_SSL(self.host, self.port, timeout=20, context=context)
        else:
            smtp = smtplib.SMTP(self.host, self.port, timeout=20)
        with smtp:
            if self.port != 465:
                smtp.starttls(context=context)
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(msg)


class WhatsAppCallMeBot:
    """WhatsApp personnel gratuit (callmebot.com) : une fois, ajouter leur
    numéro à ses contacts et leur envoyer « I allow callmebot to send me
    messages » pour recevoir sa clé (CALLMEBOT_APIKEY)."""
    name, label = "whatsapp", "WhatsApp (CallMeBot)"

    def __init__(self, phone: str, apikey: str,
                 get: Optional[Callable[[str], Tuple[int, str]]] = None):
        self.phone, self.apikey, self._get = phone, apikey, get

    @property
    def enabled(self) -> bool:
        return bool(self.phone and self.apikey)

    @property
    def secrets(self) -> List[str]:
        return [self.apikey]

    def send(self, subject: str, text: str) -> None:
        body = f"{subject}\n{text}"[:WHATSAPP_MAX]
        url = "https://api.callmebot.com/whatsapp.php?" + urllib.parse.urlencode(
            {"phone": self.phone, "text": body, "apikey": self.apikey})
        status, reply = (self._get or _http_get)(url)
        if status != 200 or "error" in reply.lower()[:200]:
            raise RuntimeError(f"CallMeBot a refusé l'envoi (HTTP {status})")


class WhatsAppTwilio:
    """WhatsApp via Twilio (compte Twilio, numéro WhatsApp validé)."""
    name, label = "whatsapp", "WhatsApp (Twilio)"

    def __init__(self, phone: str, sid: str, token: str, sender: str,
                 post: Optional[Callable[..., Tuple[int, str]]] = None):
        self.phone, self.sid, self.token, self.sender = phone, sid, token, sender
        self._post = post

    @property
    def enabled(self) -> bool:
        return bool(self.phone and self.sid and self.token and self.sender)

    @property
    def secrets(self) -> List[str]:
        return [self.token]

    def send(self, subject: str, text: str) -> None:
        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.sid}/Messages.json"
        form = {"From": f"whatsapp:{self.sender}", "To": f"whatsapp:{self.phone}",
                "Body": f"{subject}\n{text}"[:WHATSAPP_MAX]}
        auth = base64.b64encode(f"{self.sid}:{self.token}".encode()).decode()
        status, _ = (self._post or _http_post_form)(url, form, auth)
        if status not in (200, 201):
            raise RuntimeError(f"Twilio a refusé l'envoi (HTTP {status})")


def _http_get(url: str) -> Tuple[int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": "TrendGuard-alertes"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def _http_post_form(url: str, form: Dict[str, str], basic_auth: str) -> Tuple[int, str]:
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode(), method="POST",
                                 headers={"Authorization": f"Basic {basic_auth}",
                                          "User-Agent": "TrendGuard-alertes"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, r.read(2000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""


def whatsapp_from_env(env: Dict[str, str]) -> Optional[Any]:
    provider = _env(env, "WHATSAPP_PROVIDER", "callmebot").lower()
    phone = _env(env, "WHATSAPP_PHONE")
    if provider == "twilio":
        return WhatsAppTwilio(phone, _env(env, "TWILIO_ACCOUNT_SID"),
                              env.get("TWILIO_AUTH_TOKEN", ""), _env(env, "TWILIO_WHATSAPP_FROM"))
    return WhatsAppCallMeBot(phone, env.get("CALLMEBOT_APIKEY", ""))


# ══════════════════════════════════════════════════════════════════════
# DIFFUSION
# ══════════════════════════════════════════════════════════════════════

class AlertHub:
    """Remplace v29.Notifier auprès du bot (même appel) : Telegram, puis
    e-mail et WhatsApp selon le niveau, dans un fil d'envoi dédié."""

    def __init__(self, telegram: Any, channels: List[Any], level: str = "critical",
                 logger: Any = None, async_mode: bool = True, dedup_sec: int = 600,
                 pause: Optional[Pause] = None, clock: Callable[[], float] = time.time):
        self.telegram = telegram
        self.channels = [c for c in channels if c is not None and c.enabled]
        self.level = level if level in ("critical", "all") else "critical"
        self.logger = logger
        self.dedup_sec = dedup_sec
        self.pause = pause
        self.clock = clock
        self._sent: Dict[str, float] = {}
        # Dernier envoi de chaque canal : {"at", "ok", "error"}, et la dernière
        # cause à corriger ("cause", "cause_at" : mot de passe refusé…), gardée
        # tant qu'aucun envoi ne réussit (centre de sécurité du panneau).
        self.last: Dict[str, Dict[str, Any]] = {}
        self._failure: Dict[str, Optional[BaseException]] = {}
        # Alertes critiques ratées faute de réseau, à renvoyer.
        self._retry: List[Dict[str, Any]] = []
        self._lock = threading.Lock()
        self._q: "queue.Queue" = queue.Queue(maxsize=200)
        self._thread: Optional[threading.Thread] = None
        if async_mode and self.channels:
            self._thread = threading.Thread(target=self._worker, name="alertes", daemon=True)
            self._thread.start()

    @property
    def enabled(self) -> bool:
        return bool(getattr(self.telegram, "enabled", False) or self.channels)

    def __call__(self, msg: str, dedup_key: Optional[str] = None,
                 critical: bool = False, sync: bool = False, asked: bool = False) -> bool:
        """`asked` : un message que vous avez demandé (alerte de cours) part sur
        tous vos canaux, quel que soit le niveau d'alerte du bot."""
        msg = typed(msg)
        ok = self.telegram(msg, dedup_key=dedup_key, critical=critical, sync=sync) \
            if self.telegram is not None else True
        if self.channels and (critical or asked or self.level == "all"):
            key = dedup_key or msg[:200]
            now = time.time()
            with self._lock:
                if now - self._sent.get(key, 0) < self.dedup_sec:
                    return ok
                self._sent[key] = now
            if self._thread is None or sync:
                self._deliver(msg, critical)
            else:
                try:
                    self._q.put_nowait((msg, critical))
                except queue.Full:
                    self._log("warning", "[ALERTES] file pleine, message ignoré")
        return ok

    def _worker(self) -> None:
        while True:
            try:
                item = self._q.get(timeout=RETRY_EVERY_SEC if self._retry else None)
            except queue.Empty:
                self.retry_due()
                continue
            if item is None:
                return
            self._deliver(*item)
            self.retry_due()

    def retry_due(self) -> int:
        """Renvoie les alertes critiques ratées faute de réseau dont l'heure
        est venue, marquées « en retard » ; abandonne après 6 h ou si le
        canal refuse l'envoi pour une autre raison. Nombre d'alertes
        parties."""
        now, sent = self.clock(), 0
        with self._lock:
            due = [e for e in self._retry if e["next"] <= now]
        for e in due:
            ch = next((c for c in self.channels if c.name == e["ch"]), None)
            if ch is None or now - e["first"] > RETRY_FOR_SEC:
                self._log("warning", f"[ALERTES] alerte abandonnée après {RETRY_FOR_SEC // 3600} h sans "
                                     f"réseau : {e['msg'][:80]}")
                self._drop(e)
                continue
            when = time.strftime("%d/%m à %H:%M UTC", time.gmtime(e["first"]))
            err = self._send(ch, e["subject"], f"{e['msg']}\n\n(Alerte envoyée en retard : prévue le {when}, "
                                               "le réseau ne répondait pas.)", tag="ALERTES")
            if err is None:
                sent += 1
                self._log("info", f"[ALERTES] {ch.label} : alerte du {when} envoyée en retard")
                self._drop(e)
            elif network_failure(self._failure.get(ch.name)):
                e["next"] = now + RETRY_EVERY_SEC
            else:
                self._drop(e)
        return sent

    def _hold(self, ch: Any, subject: str, msg: str) -> None:
        """Alerte critique ratée faute de réseau : gardée pour un nouvel essai."""
        now = self.clock()
        with self._lock:
            if not any(e["ch"] == ch.name and e["msg"] == msg for e in self._retry):
                self._retry.append({"ch": ch.name, "subject": subject, "msg": msg, "first": now,
                                    "next": now + RETRY_EVERY_SEC})

    def _drop(self, entry: Dict[str, Any]) -> None:
        with self._lock:
            if entry in self._retry:
                self._retry.remove(entry)

    def _send(self, ch: Any, subject: str, text: str, html: Optional[str] = None,
              tag: str = "", force: bool = False) -> Optional[str]:
        """Un envoi sur un canal, noté pour le centre de sécurité. Renvoie la
        cause d'un échec, en clair et sans secret (None : envoyé). `tag` :
        étiquette de l'avertissement écrit au journal ; `force` : envoyer
        même si le canal est en pause (test demandé)."""
        err = None if force or self.pause is None else self.pause.held(ch.name)
        failure: Optional[Exception] = None
        if err is None:
            try:
                if html and getattr(ch, "supports_html", False):
                    ch.send(subject, text, html=html)
                else:
                    ch.send(subject, text)
            except Exception as e:
                failure = e
                err = v29.scrub_secrets(explain_send_error(e, getattr(ch, "host", "")),
                                        ch.secrets)[:ERROR_MAX]
            if self.pause is not None:
                self.pause.note(ch.name, failure)
        self._failure[ch.name] = failure
        if err and tag:
            self._log("warning", f"[{tag}] {ch.label} : envoi impossible ({err})")
        self._note(ch.name, err, failure)
        return err

    def _deliver(self, msg: str, critical: bool) -> Dict[str, Optional[str]]:
        subject = ("🛑 TrendGuard : alerte critique" if critical
                   else "TrendGuard : notification")
        out: Dict[str, Optional[str]] = {}
        for ch in self.channels:
            out[ch.name] = self._send(ch, subject, msg, tag="ALERTES")
            if out[ch.name] and critical and network_failure(self._failure.get(ch.name)):
                self._hold(ch, subject, msg)
        return out

    def send_report(self, subject: str, full: str, short: str,
                    html: Optional[str] = None) -> Dict[str, Optional[str]]:
        """Rapport quotidien, quel que soit le niveau d'alerte : complet par
        e-mail (mis en forme si `html`), résumé par WhatsApp et Telegram.
        Résultat par canal (None = envoyé)."""
        results: Dict[str, Optional[str]] = {}
        full, short, html = typed(full), typed(short), html and typed(html)
        if getattr(self.telegram, "enabled", False):
            ok = bool(self.telegram(f"{subject}\n{short}", dedup_key=f"rapport-{subject}", sync=True))
            results["telegram"] = None if ok else "envoi Telegram refusé"
        for ch in self.channels:
            whole = ch.name == "email"
            results[ch.name] = self._send(ch, subject, full if whole else short,
                                          html if whole else None, tag="RAPPORT")
        return results

    def _note(self, name: str, err: Optional[str], failure: Optional[BaseException] = None) -> None:
        """Dernier envoi du canal ; une panne passagère du réseau n'efface pas
        la dernière cause à corriger (mot de passe refusé…)."""
        with self._lock:
            prev = self.last.get(name) or {}
            rec: Dict[str, Any] = {"at": self.clock(), "ok": err is None, "error": err}
            if err is not None and not network_failure(failure):
                rec["cause"], rec["cause_at"] = err, rec["at"]
            elif err is not None and prev.get("cause"):
                rec["cause"], rec["cause_at"] = prev["cause"], prev.get("cause_at")
            self.last[name] = rec

    def _log(self, level: str, text: str) -> None:
        if self.logger is not None:
            getattr(self.logger, level)(text)

    def status(self) -> List[Dict[str, Any]]:
        out = [{"name": "telegram", "label": "Telegram",
                "enabled": bool(getattr(self.telegram, "enabled", False))}]
        out += [{"name": c.name, "label": c.label, "enabled": True} for c in self.channels]
        return out

    def test(self, name: str) -> Tuple[bool, str]:
        """Message de test sur un canal (depuis le panneau ou la ligne de commande)."""
        text = ("Message de test de TrendGuard : les alertes arrivent bien sur ce canal. "
                "Aucune action n'est nécessaire.")
        if name == "telegram":
            if not getattr(self.telegram, "enabled", False):
                return False, "Telegram n'est pas configuré (TELEGRAM_TOKEN, TELEGRAM_CHAT_ID)"
            ok = bool(self.telegram(text, dedup_key=f"test-{time.time()}", sync=True))
            self._note(name, None if ok else "envoi Telegram refusé : vérifiez le jeton et le chat")
            return ok, ""
        for ch in self.channels:
            if ch.name == name:
                err = self._send(ch, "TrendGuard : test des alertes", text, force=True)
                return err is None, err or ""
        return False, f"{name} n'est pas configuré (python trendguard_bot.py alerts configurer)"

    def close(self, timeout: float = 5.0) -> None:
        if self._thread is not None:
            try:
                self._q.put_nowait(None)
            except queue.Full:
                pass
            self._thread.join(timeout)
            self._thread = None
        if self.telegram is not None and hasattr(self.telegram, "close"):
            self.telegram.close()


def build_notifier(logger: Any = None, env: Optional[Dict[str, str]] = None,
                   pause_file: Optional[str] = None) -> AlertHub:
    """Les alertes du bot, d'après le fichier .env. La pause après trois
    refus du mot de passe est gardée dans `pause_file` (celui du bot avec
    l'environnement réel ; aucune avec un environnement fourni, sauf si le
    fichier est donné)."""
    from . import config as tgc
    if env is None:
        env, pause_file = os.environ, pause_file or PAUSE_FILE
    telegram = v29.Notifier(_env(env, "TELEGRAM_TOKEN"), _env(env, "TELEGRAM_CHAT_ID"), logger=logger)
    return AlertHub(telegram, [EmailChannel.from_env(env), whatsapp_from_env(env)],
                    _env(env, "ALERT_LEVEL", "critical").lower(), logger,
                    pause=Pause(pause_file, tgc.ENV_FILE) if pause_file else None)


# ══════════════════════════════════════════════════════════════════════
# CLI
# ══════════════════════════════════════════════════════════════════════

def _ask_smtp_host(read: Callable[[str], str], say: Callable[..., None]) -> str:
    """Serveur d'ENVOI (SMTP) : un nom complet comme smtp.gmail.com. Un
    serveur de réception (« pop3 », « imap ») ou un nom incomplet est refusé."""
    for _ in range(3):
        host = read("Serveur SMTP [smtp.gmail.com] : ").strip() or "smtp.gmail.com"
        if "." in host and " " not in host and not host.lower().startswith(("pop", "imap")):
            return host
        say(f"   « {host} » n'est pas un serveur d'envoi. Gmail : smtp.gmail.com ; "
            "Outlook : smtp.office365.com ; Yahoo : smtp.mail.yahoo.com.")
    say("   Serveur Gmail retenu : smtp.gmail.com.")
    return "smtp.gmail.com"


def _is_app_password(pw: str) -> bool:
    return len(pw) == 16 and pw.isalpha() and pw.isascii()


def _ask_smtp_password(host: str, secret: Callable[[str], str], say: Callable[..., None]) -> str:
    """Gmail n'accepte qu'un mot de passe d'application : 16 lettres,
    affichées par groupes de 4 (espaces retirés). Un mot de passe habituel
    est signalé et redemandé deux fois."""
    prompt = "Mot de passe SMTP (Gmail : mot de passe d'application) : "
    pw = secret(prompt).strip()
    if host != "smtp.gmail.com":
        return pw
    for _ in range(2):
        if _is_app_password(pw.replace(" ", "")):
            break
        say("   Ce n'est pas un mot de passe d'application Gmail (16 lettres, par exemple "
            "« abcd efgh ijkl mnop ») : Gmail le refuserait. Créez-en un sur "
            "myaccount.google.com/apppasswords, puis collez-le ici.")
        pw = secret(prompt).strip()
    return pw.replace(" ", "") if _is_app_password(pw.replace(" ", "")) else pw


def explain_send_error(e: Exception, host: str = "") -> str:
    """Cause d'un envoi raté, en clair (sans aucun secret)."""
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("identifiant ou mot de passe refusés par le serveur. Gmail : utilisez un "
                "« mot de passe d'application » (myaccount.google.com/apppasswords), pas "
                "votre mot de passe habituel ; puis python trendguard_bot.py alerts configurer")
    if isinstance(e, socket.gaierror):
        return (f"serveur « {host} » introuvable : vérifiez son nom (Gmail : smtp.gmail.com) "
                "ou la connexion Internet")
    if isinstance(e, smtplib.SMTPServerDisconnected):
        return ("le serveur a coupé la connexion : vérifiez le port (587 ou 465) et le mot de passe"
                + (" (Gmail : « mot de passe d'application », myaccount.google.com/apppasswords)"
                   if "gmail" in host.lower() else ""))
    return f"{type(e).__name__}: {e}"


def cmd_configure(env_path: Optional[str] = None, read: Callable[[str], str] = input,
                  secret: Optional[Callable[[str], str]] = None, out=None) -> int:
    """Saisie guidée ; les mots de passe et clés ne s'affichent pas."""
    import getpass

    from . import config as tgc
    out = out or sys.stdout
    secret = secret or getpass.getpass
    path = env_path or tgc.ENV_FILE
    say = lambda m="": print(m, file=out)       # noqa: E731
    values: Dict[str, str] = {}
    try:
        say("── Alertes par e-mail (laisser vide pour passer)")
        to = read("Adresse qui reçoit les alertes : ").strip()
        if to:
            values["ALERT_EMAIL_TO"] = to
            values["SMTP_HOST"] = _ask_smtp_host(read, say)
            values["SMTP_PORT"] = read("Port [587] : ").strip() or "587"
            values["SMTP_USER"] = read(f"Identifiant SMTP [{to}] : ").strip() or to
            if values["SMTP_HOST"] == "smtp.gmail.com":
                say("   Gmail refuse votre mot de passe habituel : créez un « mot de passe "
                    "d'application » (16 lettres) sur myaccount.google.com/apppasswords "
                    "(la validation en deux étapes doit être activée).")
            values["SMTP_PASSWORD"] = _ask_smtp_password(values["SMTP_HOST"], secret, say)
        say("── Alertes WhatsApp (laisser vide pour passer)")
        phone = read("Numéro WhatsApp au format international (ex. +2250700000000) : ").strip()
        if phone:
            values["WHATSAPP_PHONE"] = phone
            provider = (read("Service : 1 = CallMeBot (gratuit), 2 = Twilio [1] : ").strip() or "1")
            if provider == "2":
                values["WHATSAPP_PROVIDER"] = "twilio"
                values["TWILIO_ACCOUNT_SID"] = read("Twilio Account SID : ").strip()
                values["TWILIO_AUTH_TOKEN"] = secret("Twilio Auth Token : ").strip()
                values["TWILIO_WHATSAPP_FROM"] = read("Numéro WhatsApp Twilio (ex. +14155238886) : ").strip()
            else:
                values["WHATSAPP_PROVIDER"] = "callmebot"
                say("   CallMeBot : ajoutez leur numéro à vos contacts et envoyez-leur "
                    "« I allow callmebot to send me messages » (voir callmebot.com).")
                values["CALLMEBOT_APIKEY"] = secret("Clé CallMeBot (apikey) : ").strip()
        level = read("Niveau : 1 = alertes critiques seulement, 2 = tout (dont le "
                     "résumé quotidien) [1] : ").strip()
        values["ALERT_LEVEL"] = "all" if level == "2" else "critical"
    except (EOFError, KeyboardInterrupt):
        say("\nAnnulé. Rien n'a été modifié.")
        return 1
    tgc.set_env_vars(path, values)
    os.environ.update(values)
    say(f"✅ Réglages enregistrés dans {path}. Test : python trendguard_bot.py alerts tester")
    return 0


def cmd_test(env: Optional[Dict[str, str]] = None, out=None) -> int:
    out = out or sys.stdout
    hub = build_notifier(env=env)
    ok_all = True
    for ch in hub.status():
        if not ch["enabled"]:
            print(f"  –  {ch['label']} : non configuré", file=out)
            continue
        ok, err = hub.test(ch["name"])
        ok_all &= ok
        print(f"  {'✓' if ok else '✗'} {ch['label']}" + ("" if ok else f" : {err}"), file=out)
    hub.close()
    return 0 if ok_all else 1


def main(argv: Optional[List[str]] = None) -> int:
    v29.ensure_utf8_stdio()
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "tester"
    if cmd == "configurer":
        return cmd_configure()
    if cmd == "tester":
        return cmd_test()
    print("Usage : python trendguard_bot.py alerts configurer | tester")
    return 2


if __name__ == "__main__":
    sys.exit(main())
