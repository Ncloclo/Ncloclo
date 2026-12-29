"""Le modèle local (Ollama), écouté au fil de sa réponse (docs/MODELES.md).

Sur ce PC sans carte graphique, une réponse prend d'une à cinq minutes, et la
mémoire manque souvent : au 23/12/2026, 62 des 112 lectures de l'apprentissage
continu avaient échoué, presque toutes au bout du délai, et ce que le modèle
avait déjà écrit était perdu. Ici :

- la réponse arrive mot à mot ; passé le délai, ce qui est écrit est gardé ;
- une réponse JSON coupée est refermée après son dernier élément entier :
  trois règles lues sur quatre valent mieux qu'aucune ;
- une réponse à Rachelle, coupée elle aussi, garde ses phrases entières
  (`post`) ;
- sa longueur est vraiment bornée : le modèle ne peut pas tourner en rond ;
- une demande à la fois : la suivante attend son tour ici, hors du délai de sa
  réponse, et non dans la file d'Ollama ;
- ce qu'il lira sûrement se lit d'avance (`glance`), pendant que vous écrivez ;
- la conversation passe d'abord : une lecture de fond (étude, apprentissage)
  s'arrête quand Rachelle a besoin de lui, puis reprend ; celle que personne
  n'a demandée (`unasked`) attend même la fin d'une conversation continue
  (`engaged`), dont le modèle garde le fil en mémoire ;
- on peut cesser d'attendre à tout moment (« Arrêter », une question qui
  arrive), même pendant que le modèle lit et n'écrit encore rien ;
- quand ses lectures de fond n'aboutissent plus, il se repose (`resting`) :
  insister ralentirait le PC pour rien ;
- de deux modèles locaux, un seul occupe la mémoire du PC à la fois (`alone`) ;
- si quelqu'un d'autre se sert d'Ollama (`guest`), les lectures que personne
  n'a demandées lui laissent la mémoire, et attendent ;
- Ollama fermé (`up`), les lectures de fond attendent qu'il rouvre.

Confidentialité LOCAL_ONLY : aucune IA en ligne ne reçoit jamais ces textes.
"""

from __future__ import annotations

import contextlib
import http.client
import json
import os
import re
import socket
import sqlite3
import threading
import time
import urllib.parse
import urllib.request
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from . import market_watch as mw
from . import modeles, systeme

ANSWER = 700                         # jetons d'une réponse, au plus (la plus longue réponse entière mesurée : 562)
SHARE = 0.6                          # part du contexte du modèle local donnée au texte à lire
CUT = "coupee"                       # marque d'une réponse JSON coupée (délai ou longueur)
REST = 3600.0                        # repos après une lecture perdue ; doublé à chaque perte de suite
REST_MAX = 6 * 3600.0
LOST = modeles.LOCAL_TIMEOUT / 2     # un échec plus bref ne coûte rien au PC : pas de repos
TALK_LASTS = 15 * 60.0               # une conversation est tenue pour finie 15 minutes après son dernier message
GLANCE = 0.2                         # secondes entre deux « faut-il encore attendre ? »
LEAVES = 20.0                        # secondes laissées à un modèle pour rendre sa mémoire (sa réponse finie, un instant)
LOOK = 20.0                          # secondes entre deux coups d'œil aux modèles qu'Ollama garde en mémoire (`guest`)
GUEST = 30 * 60.0                    # le modèle d'un autre, sans demande depuis si longtemps, ne compte plus
Tokens = Tuple[Optional[int], Optional[int]]
_TURN = threading.Condition()
_TALKS = [0]                         # conversations qui attendent le modèle local, ou qui l'occupent
_SPOKE = [0.0]                       # dernier signe de vie d'une conversation continue (0 : aucune)
_MODEL = threading.Lock()            # une demande à la fois : attendre n'use pas son délai
_READS = [0]                         # demandes faites au modèle depuis que ce programme tourne
_MINE = threading.local()            # lectures que personne n'a demandées, dans ce fil (`unasked`)
_LAST: Dict[str, str] = {}           # le dernier modèle demandé à chaque serveur, par ce programme (`alone`)
_LOOKING = threading.Lock()
_LOOKED = [float("-inf")]            # l'heure du dernier coup d'œil (`guest`)
_OTHERS: Dict[str, Tuple[str, float]] = {}     # les modèles d'un autre : quand ils partiront, et depuis quand c'est dit


class Interrupted(modeles.Stopped):
    """On n'attend plus la réponse : la conversation a besoin du modèle
    local, ou la personne a appuyé sur « Arrêter »."""


class Busy(Exception):
    """Le tour d'une question n'est pas venu : le modèle local en sert d'autres."""


def _listens(url: str) -> bool:
    """Un serveur écoute-t-il à cette adresse ? Une autre machine du réseau a
    une seconde pour répondre, ce PC le délai de `systeme.listens`."""
    at = urllib.parse.urlsplit(url)
    host, port = at.hostname or "", at.port or (443 if at.scheme == "https" else 80)
    return systeme.listens(host, port) if host in ("localhost", "127.0.0.1", "::1") else systeme.listens(host, port, 1.0)


def up(env: Optional[Dict[str, str]] = None) -> bool:
    """Le modèle local est-il configuré, et son serveur (Ollama) ouvert ?"""
    provider = modeles.local_provider(os.environ if env is None else env)
    return provider is not None and _listens(provider.url)


def resting(env: Optional[Dict[str, str]] = None, now: Optional[float] = None) -> float:
    """L'heure à laquelle les lectures que personne n'a demandées peuvent
    reprendre (0 : tout de suite). Une lecture perdue au bout du délai en
    annonce d'autres : la mémoire du PC est pleine, et recommencer toutes les
    vingt minutes le ralentit pour rien (nuit du 23/12/2026 : 5 lectures
    perdues sur 7, 5 minutes chacune). Une heure de repos, doublée à chaque
    perte de suite, six au plus ; une réponse, même à Rachelle, y met fin. Ce
    que vous demandez (question, image chargée, « Étudier ») n'attend pas."""
    env = os.environ if env is None else env
    try:
        with contextlib.closing(modeles.Ledger(env.get("TG_LLM_DB") or modeles.DEFAULT_DB, readonly=True)) as trace:
            count, last = trace.lost("local", LOST)
    except sqlite3.Error:                              # aucun appel noté encore
        return 0.0
    until = last + min(REST * 2 ** (count - 1), REST_MAX) if count else 0.0
    return until if until > (time.time() if now is None else now) else 0.0


def engage() -> None:
    """Une conversation continue donne signe de vie : message reçu, réponse
    finie. Le modèle en garde le fil : une autre lecture entre deux messages
    l'obligerait à tout relire (20 s et plus sur ce PC)."""
    with _TURN:
        _SPOKE[0] = time.monotonic()


def disengage() -> None:
    """La conversation continue est effacée : les lectures de fond reprennent."""
    with _TURN:
        _SPOKE[0] = 0.0
        _TURN.notify_all()


def engaged() -> float:
    """Les secondes avant qu'une conversation continue soit tenue pour finie ;
    0 s'il n'y en a pas."""
    return max(0.0, _SPOKE[0] + TALK_LASTS - time.monotonic()) if _SPOKE[0] else 0.0


def reads() -> int:
    """Combien de demandes ce programme a faites au modèle local : un nombre
    qui a changé dit qu'il a lu autre chose, et perdu le fil d'avant."""
    return _READS[0]


def plain(model: str) -> str:
    """Le nom d'un modèle, tel qu'il se compare : Ollama y ajoute « :latest »."""
    return model.strip().lower().removesuffix(":latest")


def kept(url: str) -> Dict[str, str]:
    """Les modèles qu'Ollama garde dans la mémoire du PC, et l'heure à laquelle
    chacun la rendra (elle recule à chaque demande). Une erreur : Ollama vient
    de se fermer, ou c'est un autre serveur."""
    there = mw.http_json(urllib.parse.urljoin(url, "/api/ps"), 2.0).get("models") or []
    return {plain(str(m.get("name") or "")): str(m.get("expires_at") or "") for m in there}


def guest(env: Optional[Dict[str, str]] = None, clock: Callable[[], float] = time.monotonic) -> bool:
    """Quelqu'un d'autre se sert-il d'Ollama : vous, dans un terminal
    (`ollama run …`), ou un autre programme ? Son modèle et celui du bot
    rempliraient la mémoire du PC (le 29/12/2026 : 150 Mo libres, et chacun
    trois fois plus lent) : ce que personne n'a demandé au bot attend. Un modèle
    laissé là sans servir ne compte plus au bout de GUEST secondes."""
    env = os.environ if env is None else env
    provider = modeles.local_provider(env)
    if provider is None:
        return False
    with _LOOKING:
        now = clock()
        if now - _LOOKED[0] >= LOOK:
            _LOOKED[0] = now
            ours = {plain(m) for m in (env.get("TG_VISION_MODEL") or "", *(p.model for p in modeles.local_providers(env)))}
            before = dict(_OTHERS)
            _OTHERS.clear()
            try:
                there = kept(provider.url) if _listens(provider.url) else {}
            except Exception:            # fermé à l'instant, ou un autre serveur : personne à ménager
                there = {}
            for model, leaves in there.items():
                if model not in ours:
                    known = before.get(model)
                    _OTHERS[model] = known if known is not None and known[0] == leaves else (leaves, now)
        return any(now - since < GUEST for _leaves, since in _OTHERS.values())


def gives_way(env: Optional[Dict[str, str]] = None) -> bool:
    """Ce fil lit-il sans qu'on le lui ait demandé, pendant une conversation
    continue, ou pendant que quelqu'un d'autre se sert d'Ollama ? Il fait alors
    autre chose, ou attend."""
    return getattr(_MINE, "unasked", False) and (engaged() > 0 or guest(env))


def spoken_to() -> bool:
    """Une question attend-elle le modèle local, ou l'occupe-t-elle ? Un travail
    de fond qui ne se sert pas de lui (entrainement.py) s'arrête aussi : le
    processeur du PC est à elle."""
    return _TALKS[0] > 0 or gives_way()


@contextlib.contextmanager
def unasked() -> Iterator[None]:
    """Les lectures faites ici, dans ce fil, personne ne les a demandées
    (apprentissage continu, étude automatique) : elles attendent aussi la fin
    d'une conversation continue. Une image jointe, « Étudier » ou « Apprendre
    maintenant » passent, elles, entre deux messages."""
    _MINE.unasked = True
    try:
        yield
    finally:
        _MINE.unasked = False


@contextlib.contextmanager
def conversation(patience: float = modeles.LOCAL_TIMEOUT) -> Iterator[None]:
    """Le temps d'une question à Rachelle : la lecture de fond en cours rend le
    modèle local, les autres attendent qu'elle ait fini. Une question posée
    pendant une autre attend son tour ici, `patience` secondes au plus (Busy
    au-delà). Dans la file d'Ollama, cette attente comptait dans les cinq
    minutes de sa réponse : de deux questions à la suite, la seconde perdait
    la sienne (23/12/2026)."""
    with _TURN:
        _TALKS[0] += 1
    try:
        if not _MODEL.acquire(timeout=max(0.0, patience)):
            raise Busy("le modèle local répond à d'autres questions")
        try:
            yield
        finally:
            _MODEL.release()
    finally:
        with _TURN:
            _TALKS[0] -= 1
            _TURN.notify_all()


def dismiss(url: str, model: str) -> bool:
    """Demande à Ollama de retirer un modèle de la mémoire du PC, avec les
    demandes passées qu'il y gardait ; une réponse en cours se termine d'abord,
    et la prochaine demande le rechargera. Faux : ce n'est pas fait (Ollama
    fermé, ou un autre serveur, qui s'en occupe seul)."""
    try:
        mw.http_post_json(urllib.parse.urljoin(url, "/api/generate"), {"model": model, "keep_alive": 0}, {}, timeout=LEAVES)
    except Exception:                    # fermé à l'instant : sa mémoire est déjà rendue ; sinon, ce sera pour la suite
        return False
    return True


def alone(url: str, model: str) -> None:
    """Avant une demande à `model` : l'autre modèle local du bot rend la
    mémoire du PC. Chargés ensemble, ils la remplissent (9,8 Go sur 13,7), et
    Windows met le premier sur le disque (mesuré le 29/12/2026)."""
    before, _LAST[url] = _LAST.get(url), model
    if before is not None and before != model:
        dismiss(url, before)


def _never() -> bool:
    return False


@contextlib.contextmanager
def _dial(req: urllib.request.Request, timeout: float, leave: Callable[[], bool] = _never) -> Iterator[Any]:
    """La réponse du serveur, ligne à ligne. Tant que le modèle lit la demande
    (jusqu'à une minute sur ce PC), rien n'arrive, et une question ou
    « Arrêter » attendaient son premier mot : la ligne est désormais coupée
    dès que `leave()` est vrai, ce qui arrête aussi le modèle."""
    at = urllib.parse.urlsplit(req.full_url)
    line = (http.client.HTTPSConnection if at.scheme == "https" else http.client.HTTPConnection)(
        at.hostname or "", at.port, timeout=timeout)
    over = threading.Event()

    def watch(plug: socket.socket) -> None:
        while not over.wait(GLANCE):
            if leave():
                with contextlib.suppress(OSError):     # déjà fermée : rien à couper
                    plug.shutdown(socket.SHUT_RDWR)
                return
    try:
        line.connect()
        threading.Thread(target=watch, args=(line.sock,), name="modele-local-ligne", daemon=True).start()
        line.request("POST", at.path or "/", body=req.data, headers=dict(req.header_items()))
        answer = line.getresponse()
        if answer.status != 200:
            raise mw.HttpError(answer.status, answer.read(300).decode("utf-8", "replace"))
        yield answer
    finally:
        over.set()
        line.close()


def listen(url: str, body: Dict[str, Any], timeout: float = modeles.LOCAL_TIMEOUT,
           opener: Optional[Callable[..., Any]] = None, clock: Callable[[], float] = time.monotonic,
           leave: Callable[[], bool] = _never, hear: Callable[[str], None] = lambda text: None
           ) -> Tuple[str, Tokens, bool]:
    """La réponse d'un serveur compatible (« chat/completions »), reçue mot à
    mot : (texte, (jetons lus, écrits) s'ils sont donnés, entière ?).
    `hear(texte)` est appelé à chaque mot, avec tout ce qui est écrit. Passé
    `timeout` secondes, ou si le serveur s'arrête, ce qui est arrivé est
    rendu ; rien d'arrivé : TimeoutError, ou ConnectionError s'il s'est
    arrêté. `leave()` vrai : Interrupted, même avant le premier mot. `opener`
    remplace la ligne (essais)."""
    if opener is None:
        alone(url, str(body.get("model") or ""))
    data = json.dumps(dict(body, stream=True, stream_options={"include_usage": True})).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST",
                                 headers={"User-Agent": mw.UA, "Content-Type": "application/json"})
    out: List[str] = []
    usage: Dict[str, Any] = {}
    whole = late = ended = False
    _READS[0] += 1
    end = clock() + timeout
    try:
        with (opener(req, timeout=timeout) if opener else _dial(req, timeout, leave)) as answer:
            for raw in answer:
                if leave() and not ended:
                    raise Interrupted                  # la connexion fermée arrête aussi le modèle
                row = raw.decode("utf-8", "replace").strip()
                if row == "data: [DONE]":
                    ended = True
                    break
                if row.startswith("data:"):
                    piece = json.loads(row[5:])
                    if piece.get("error"):
                        raise RuntimeError(str(piece["error"])[:200])
                    usage = piece.get("usage") or usage
                    for choice in piece.get("choices") or []:
                        word = str((choice.get("delta") or {}).get("content") or "")
                        whole = whole or choice.get("finish_reason") == "stop"
                        ended = ended or bool(choice.get("finish_reason"))
                        if word:
                            out.append(word)
                            hear("".join(out))
                if clock() >= end:
                    late = True
                    break
    except TimeoutError:                               # plus rien n'arrive : ce qui est écrit suffit peut-être
        late = True
    except (ConnectionError, http.client.IncompleteRead):        # Ollama fermé en route : de même
        pass
    if leave() and not ended:                          # la ligne vient d'être coupée ici : ce n'est pas une panne
        raise Interrupted
    text = "".join(out)
    if not text and not whole and not ended:           # fermé après 76 s sans un mot, il passait pour trop lent (23/12/2026)
        raise TimeoutError("timed out") if late else ConnectionError("connexion fermée sans réponse")
    return text, (usage.get("prompt_tokens"), usage.get("completion_tokens")), whole


def _my_turn(timeout: float = modeles.LOCAL_TIMEOUT) -> None:
    """Une lecture de fond attend que Rachelle n'ait plus besoin du modèle ;
    si personne ne l'a demandée, que la conversation continue soit finie, et que
    personne d'autre ne se serve d'Ollama."""
    while True:
        with _TURN:
            _TURN.wait_for(lambda: _TALKS[0] == 0, timeout=timeout)
            while getattr(_MINE, "unasked", False) and engaged() > 0:
                _TURN.wait(max(GLANCE, engaged()))
        if not gives_way():                            # hors du verrou : une question n'attend pas qu'Ollama réponde
            return
        time.sleep(LOOK)


def background(url: str, body: Dict[str, Any], timeout: float = modeles.LOCAL_TIMEOUT,
               opener: Optional[Callable[..., Any]] = None,
               clock: Callable[[], float] = time.monotonic) -> Tuple[str, Tokens, bool]:
    """`listen` pour une lecture de fond : elle attend son tour, et recommence
    quand une conversation l'a interrompue. Personne ne l'a demandée, et
    quelqu'un d'autre se sert d'Ollama : elle s'arrête et rend la mémoire."""
    unasked_here = getattr(_MINE, "unasked", False)    # lu dans ce fil : un autre surveille la ligne

    def leave() -> bool:
        return _TALKS[0] > 0 or (unasked_here and guest())
    while True:
        _my_turn(timeout)
        with _MODEL:
            if _TALKS[0]:                              # une question vient d'arriver : à elle d'abord
                continue
            try:
                return listen(url, body, timeout, opener, clock, leave=leave)
            except Interrupted:
                if unasked_here and guest():
                    dismiss(url, str(body.get("model") or ""))
                continue


_END = re.compile(r"(?<!\d)[.!?…](?=\s|$)|\d[.!?…](?=\s)")     # « 1. » en fin de texte : un nombre coupé, peut-être


def whole_part(text: str) -> str:
    """Un texte en train de s'écrire, arrêté à la fin de sa dernière phrase
    (ou ligne) entière ; un titre resté sans texte est retiré. "" si rien
    d'entier n'est arrivé."""
    *lines, last = text.rstrip().split("\n")
    ends = [m.end() for m in _END.finditer(last)]
    cut = last[:ends[-1]] if ends else ""
    lines.append("" if cut.count("**") % 2 else cut)   # coupée au milieu d'un passage en gras
    while lines and (not lines[-1].strip() or re.fullmatch(r"\*\*[^*]+\*\*\s*:?|#+ .*", lines[-1].strip())):
        lines.pop()
    return "\n".join(lines).rstrip()


def whole_sentences(text: str) -> str:
    """Une réponse coupée en route : ses phrases entières, marquées « […] »."""
    kept = whole_part(text)
    return kept + " […]" if kept else ""


def post(url: str, payload: Dict[str, Any], _headers: Dict[str, str], timeout: float = modeles.LOCAL_TIMEOUT,
         opener: Optional[Callable[..., Any]] = None, clock: Callable[[], float] = time.monotonic,
         leave: Callable[[], bool] = _never, hear: Callable[[str], None] = lambda text: None) -> Dict[str, Any]:
    """Une demande au modèle local, comme `market_watch.http_post_json`, mais
    écoutée mot à mot (`hear`) : passé le délai ou la longueur permise, la
    réponse garde ses phrases entières (`whole_sentences`). Arrêtée par la
    personne (`leave`), elle garde de même ce qui est écrit ; rien d'écrit :
    Interrupted, qui n'est pas un échec du modèle."""
    heard = [""]

    def note(text: str) -> None:
        heard[0] = text
        hear(text)
    try:
        text, (read, written), whole = listen(url, payload, timeout, opener, clock, leave, note)
    except Interrupted:
        text, read, written, whole = heard[0], None, None, False
        if not whole_part(text):
            raise
    text = text if whole else whole_sentences(text)
    if not text and not whole:
        raise TimeoutError("timed out")
    return {"choices": [{"message": {"content": text}}], "usage": {"prompt_tokens": read, "completion_tokens": written}}


def glance(url: str, payload: Dict[str, Any], _headers: Dict[str, str], timeout: float = modeles.LOCAL_TIMEOUT,
           leave: Callable[[], bool] = _never) -> Dict[str, Any]:
    """Une lecture d'avance : le modèle lit la demande et la garde en
    mémoire ; le jeton qu'il écrit pour finir n'est pas une réponse."""
    _word, (read, written), _whole = listen(url, payload, timeout, leave=leave)
    return {"choices": [{"message": {"content": ""}}], "usage": {"prompt_tokens": read, "completion_tokens": written}}


def mended(text: str) -> Tuple[Optional[Dict[str, Any]], bool]:
    """L'objet JSON d'une réponse : (objet, entier ?). Une réponse coupée en
    route est refermée après son dernier élément entier ; (None, False) si
    rien ne se lit."""
    a = text.find("{")
    b = text.rfind("}")
    if a < 0:
        return None, False
    try:
        whole = json.loads(text[a:b + 1])
        return (whole, True) if isinstance(whole, dict) else (None, False)
    except ValueError:
        pass
    closers: List[str] = []                            # ce qui reste ouvert, du dehors au dedans
    cuts: List[Tuple[int, str]] = []                   # (fin d'un élément entier, de quoi refermer)
    quoted = escaped = False
    for k in range(a, len(text)):
        c = text[k]
        if quoted:
            quoted, escaped = (c != '"' or escaped), (c == "\\" and not escaped)
        elif c == '"':
            quoted = True
        elif c in "{[":
            closers.append("}" if c == "{" else "]")
        elif c in "}]":
            if not closers or closers.pop() != c:
                break
            cuts.append((k + 1, "".join(reversed(closers))))
        elif c == ",":
            cuts.append((k, "".join(reversed(closers))))
    for at, rest in reversed(cuts):
        try:
            part = json.loads(text[a:at] + rest)
        except ValueError:
            continue
        return (part, False) if isinstance(part, dict) and part else (None, False)
    return None, False


def _problem(text: str) -> str:
    return "" if mended(text)[0] is not None else "réponse hors du format JSON demandé"


def local_json(env: Dict[str, str], prompt_id: str, system: str, text: str,
               limit: int = ANSWER, name: str = modeles.LOCAL) -> Optional[Dict[str, Any]]:
    """Une réponse JSON d'un modèle local (`name` : le principal, sauf
    demande ; `limit` jetons au plus), sur le début de `text` qui tient dans son
    contexte ; None s'il n'est pas là ou répond mal. Une réponse coupée garde ses
    éléments entiers et porte la marque CUT. Aucune IA en ligne ne peut recevoir
    ce texte (LOCAL_ONLY)."""
    provider = modeles.local_provider(env, name)
    if provider is None:
        return None
    part = text[:int(modeles.local_context(env) * modeles.CHARS_PER_TOKEN * SHARE)]
    _my_turn()                                         # attendre avant l'appel : la trace mesure la lecture, pas l'attente

    def call(m: modeles.ModelManifest) -> Tuple[str, Tokens]:
        body = {"model": m.model, "max_tokens": limit, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": part}],
                **modeles.LOCAL_NO_THINKING}
        answer, tokens, _whole = background(provider.url, body)
        return answer, tokens
    try:
        done = modeles.execute("atelier", (prompt_id, system), part, call, env=env, base_privacy="LOCAL_ONLY",
                               models=[m for m in modeles.registry(env) if m.provider == provider.name], verify=_problem)
    except Exception:                                  # trace illisible, invite modifiée : réponse sans lui
        return None
    got, whole = mended(done.text) if done.ok else (None, False)
    return got if got is None or whole else dict(got, **{CUT: True})
