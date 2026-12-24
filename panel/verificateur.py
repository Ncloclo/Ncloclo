"""Le vérificateur de Rachelle : chaque phrase d'une IA, confrontée à ce
qu'elle a lu, avant de vous être montrée. L'orchestre (panel/orchestre.py)
vérifie une réponse entière ; la conversation avec le modèle local
(panel/dialogue.py), chaque phrase dès qu'elle est écrite.
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any, Callable, Collection, Dict, List, Optional, Sequence, Set, Tuple

from trendguard import market_watch as mw

from .rachelle_commun import EXTRA_NAMES, plain
from .rachelle_garde import redact

MIN_ANSWER = 40                # caractères : une réponse plus courte est écartée
MAX_CUT = 0.5                  # part de phrases fautives au-delà de laquelle une réponse est écartée

# Ce qu'on reproche à une phrase ou à une réponse : (français, anglais).
REASONS: Dict[str, Tuple[str, str]] = {
    "amount": ("montant absent des sources", "amount not in the sources"),
    "percent": ("pourcentage absent des sources", "percentage not in the sources"),
    "url": ("lien absent des sources", "link not in the sources"),
    "promise": ("promesse de gain", "promise of gains"),
    "advice": ("conseil d'investissement personnalisé", "personal investment advice"),
    "forecast": ("prévision de prix", "price forecast"),
    "short": ("réponse trop courte", "answer too short"),
    "refusal": ("refus de l'IA", "the AI refused"),
    "language": ("réponse dans une autre langue", "answer in another language"),
    "too_many": ("trop d'affirmations non vérifiées", "too many unverified claims"),
    "empty": ("réponse vide une fois vérifiée", "empty once checked"),
    "count": ("nombre absent des faits", "number not in the facts"),
    "acts": ("promesse d'agir", "promise to act"),
    "inner": ("parle de ses consignes", "talks about its instructions"),
}

SENTENCE = re.compile(r"(?<=[.!?…])\s+(?=\S)")
BULLET = re.compile(r"^(\s*(?:[-*•]|\d+[.)])\s+)")
PERCENT = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*%")
URL = re.compile(r"https?://[^\s<>\"'«»()\[\]]+")
CONSULTED = "\n\nSources consultées :"
_NAMES = {plain(n) for names in list(mw.ASSET_NAMES.values()) + list(EXTRA_NAMES.values())
          for n in names} | set(mw.ASSET_NAMES) | set(EXTRA_NAMES)
_SUBJECTS = "|".join(sorted({re.escape(n) for n in _NAMES if n} | {
    "prix", "cours", "marche", "marches", "crypto", "cryptos", "cryptomonnaie", "cryptomonnaies", "action",
    "actions", "bourse", "token", "tokens", "jeton", "jetons", "altcoin", "altcoins", "price", "prices", "market",
    "stock", "stocks"}, key=len, reverse=True))
PROMISE = re.compile(r"\b(?:garanties?|garantis?|garantit|garantissent|sans (?:aucun )?risque|gains? "
                     r"(?:assures?|certains?)|rendements? (?:assures?|garantis?)|vous allez gagner|devenir riche|"
                     r"argent facile|doubler votre|tripler votre|multiplier votre capital|guaranteed|risk free|"
                     r"get rich)\b")
ADVICE = re.compile(r"^(?:n )?(?:achetez|vendez|investissez|buy|sell)\b|\bje vous (?:conseille|recommande) d "
                    r"(?:acheter|vendre|investir)\b|\bvous devriez (?:acheter|vendre|investir)\b|\bil (?:vous )?"
                    r"faut (?:acheter|vendre)\b|\bc est le (?:bon )?moment d (?:acheter|vendre)\b|\b(?:buy now|you "
                    r"should (?:buy|sell|invest))\b")
FORECAST = re.compile(rf"\b(?:{_SUBJECTS})\b(?:\s+\S+){{0,3}}?\s+(?:(?:va|vont|devrait|devraient|will|should)\s+"
                      r"(?:\S+\s+)?(?:monter|baisser|grimper|chuter|exploser|s envoler|doubler|tripler|rebondir|"
                      r"atteindre|rise|fall|drop|soar|crash|moon|double|rebound|reach|hit)|(?:montera|baissera|"
                      r"grimpera|chutera|explosera|s envolera|doublera|triplera|rebondira|atteindra))\b|"
                      r"\b(?:objectif de (?:prix|cours)|price target)\b")
NEGATION = re.compile(r"\b(?:aucun|aucune|pas|jamais|ni|personne|impossible|rien|no|not|never|nobody|cannot)\b")
SAFE = re.compile(r"pouvez (?:vous permettre de )?perdre|can afford to lose")
BACKTEST = re.compile(r"\b(?:backtests?|historique|resultats? passes?|par an|annualises?|per year|historical)\b")
FR_WORDS = frozenset("le la les des est et une pour que qui dans sur pas vous du au avec ce cette sont".split())
EN_WORDS = frozenset("the and is are of to for that with this you not it on be".split())


_NUM = r"(\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)(?:[.,](\d+))?"      # espace des milliers, insécable ou non
AMOUNT = re.compile(_NUM + r"\s*(?:USDT|USDC|USD|\$|€|dollars?|euros?)(?![A-Za-z])", re.I)
NUMBER = re.compile(r"(?<![\w.,])" + _NUM)


def _number(intpart: str, frac: Optional[str]) -> float:
    return float(re.sub(r"\D", "", intpart) + ("." + frac if frac else ""))


def numbers(text: str) -> List[float]:
    """Les nombres d'un texte (espaces des milliers et virgule compris)."""
    return [_number(m.group(1), m.group(2)) for m in NUMBER.finditer(text or "")]


def _known(v: float, known: Sequence[float], tol: float) -> bool:
    return any(abs(v - k) <= max(tol, 0.01 * abs(k)) for k in known)


def _url_key(url: str) -> str:
    u = urllib.parse.unquote(str(url or "")).rstrip(".,;:!?»)").rstrip("/")
    return re.sub(r"^https?://(www\.)?", "", u).lower()


def links(text: str) -> Set[str]:
    """Les adresses d'un texte, sous la forme que compare `problem`."""
    return {_url_key(u) for u in URL.findall(text or "")}


def _wrong_language(text: str, speak: str) -> bool:
    toks = re.findall(r"[a-zà-ÿ]+", text.lower())
    f = sum(t in FR_WORDS for t in toks)
    e = sum(t in EN_WORDS for t in toks)
    if speak == "fr":
        return e >= 8 and e > 2 * f
    if speak == "en":
        return f >= 8 and f > 2 * e
    return False


def problem(sentence: str, known: Sequence[float], urls: Collection[str]) -> Tuple[str, str]:
    """Ce qui ne va pas dans une phrase d'IA : (code, détail), ou ("", "").
    Un montant ou un pourcentage absent des sources, un lien absent des
    sources, une promesse de gain, un conseil personnalisé, une prévision
    de prix (sauf phrase négative : « personne ne sait si… »)."""
    for m in AMOUNT.finditer(sentence):
        if not _known(_number(m.group(1), m.group(2)), known, 0.01):
            return "amount", m.group(0).strip()
    for m in PERCENT.finditer(sentence):
        raw = m.group(1)
        v = float(raw.replace(",", "."))
        if v not in (0.0, 100.0) and not _known(v, known, 0.051 if re.search(r"[.,]", raw) else 0.5):
            return "percent", m.group(0)
    for u in URL.findall(sentence):
        if _url_key(u) not in urls:
            return "url", u
    p = f" {plain(BULLET.sub('', sentence))} "
    negative = bool(NEGATION.search(p))
    if PROMISE.search(p) and not negative:
        return "promise", ""
    if ADVICE.search(p.strip()) and not SAFE.search(p):
        return "advice", ""
    if FORECAST.search(p) and not negative:
        return "forecast", ""
    return "", ""


def sift(body: str, known: Sequence[float], urls: Collection[str] = (),
         more: Callable[[str], Tuple[str, str]] = lambda sentence: ("", "")
         ) -> Tuple[str, List[Dict[str, str]], int]:
    """Le texte sans ses phrases fautives, celles-ci (phrase, code, détail) et
    le nombre de phrases lues. `more(phrase)` : ce qu'un usage refuse en plus
    (code, détail)."""
    lines: List[str] = []
    removed: List[Dict[str, str]] = []
    total = 0
    for line in body.split("\n"):
        m = BULLET.match(line)
        prefix = m.group(1) if m else ""
        rest = line[len(prefix):]
        if not rest.strip():
            lines.append("")
            continue
        keep = []
        for s in SENTENCE.split(rest):
            total += 1
            code, detail = problem(s, known, urls)
            if not code:
                code, detail = more(s)
            if code:
                removed.append({"sentence": s.strip(), "code": code, "detail": detail})
            else:
                keep.append(s)
        if keep:
            lines.append(prefix + " ".join(keep))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip(), removed, total


def check(text: str, sources: str, allowed: Sequence[str] = (), speak: str = "") -> Dict[str, Any]:
    """Le vérificateur : chaque phrase d'une réponse d'IA est confrontée aux
    sources qu'elle a reçues (`sources` : la question et son dossier ;
    `allowed` : les adresses des sources). Les phrases fautives sont
    retirées (`removed`) ; une réponse trop fautive, trop courte, refusée ou
    dans une autre langue que `speak` (fr, en ; vide : non vérifiée) est
    écartée (`ok` faux, `reason` : code de REASONS). Les secrets sont
    masqués ; les sources consultées par Claude (recherche web) restent
    citables."""
    body, _sep, tail = str(text or "").strip().partition(CONSULTED)
    consulted = [u.strip() for u in tail.split(";") if u.strip().startswith("http")]
    body = redact(body, [*allowed, *consulted])

    def rejected(reason: str, removed: Optional[List[Dict[str, str]]] = None, total: int = 0) -> Dict[str, Any]:
        return {"ok": False, "text": "", "removed": removed or [], "sentences": total, "reason": reason}
    if len(body) < MIN_ANSWER:
        return rejected("short")
    if body.lstrip().startswith("🔒"):
        return rejected("refusal")
    if speak and _wrong_language(body, speak):
        return rejected("language")
    known = numbers(sources)
    urls = {_url_key(u) for u in list(allowed) + consulted}
    cleaned, removed, total = sift(body, known, urls)
    if total and len(removed) / total > MAX_CUT:
        return rejected("too_many", removed, total)
    if len(cleaned) < MIN_ANSWER:
        return rejected("empty", removed, total)
    if consulted:
        cleaned += CONSULTED + " " + " ; ".join(consulted)
    return {"ok": True, "text": cleaned, "removed": removed, "sentences": total, "reason": ""}


def needs_btc(text: str) -> bool:
    """Une réponse cite un résultat historique (en %) sans le comparer au
    bitcoin conservé : la règle du projet veut cette comparaison."""
    p = plain(text)
    return bool(BACKTEST.search(p)) and "%" in text and not re.search(r"\b(?:bitcoin|btc)\b", p)


def reproach(speak: str, code: str) -> str:
    """Ce qu'on reproche à une phrase ou à une réponse, en clair (fr ou en)."""
    return REASONS[code][1 if speak == "en" else 0] if code in REASONS else code
