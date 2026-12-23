"""Le garde-fou de Rachelle, passé AVANT toute réponse : une information
secrète collée est masquée, une demande qui mettrait la sécurité en jeu est
refusée en une phrase, sans autre détail (panel/assistant.py).
"""

from __future__ import annotations

import re
from typing import Optional, Sequence, Tuple

from .rachelle_commun import norm

REFUSED = ("🔒 Je suis désolée, je ne peux pas répondre à cette demande : elle touche à "
           "votre sécurité.")

MASKED = ("🔒 Je suis désolée, j'ai masqué votre message : il semblait contenir une "
          "information secrète (clé, mot de passe ou code). Il n'a été ni envoyé, ni "
          "enregistré. Si c'était une vraie clé ou un vrai mot de passe, je vous conseille de "
          "le révoquer : sur Binance, « Gestion des API » → supprimer la clé, puis créez-en une "
          "nouvelle avec la saisie masquée (python trendguard_bot.py set-keys).")

SECRET = (r"(cles?|keys?|secrets?|mots? de passe|password|passwd|mdp|tokens?|jetons?|seed|"
          r"phrase de recuperation|phrase secrete|mnemonique|cle privee|private key|cookies?|"
          r"identifiants?|credentials?|code 2fa|code a2f|otp)")

STOPWORDS = {"le", "la", "les", "de", "du", "des", "un", "une", "et", "pour", "mon", "ma", "mes",
             "je", "tu", "il", "que", "qui", "comment", "est", "sur", "dans", "au", "avec", "pas",
             "ne", "ce", "on", "en", "the", "to", "my", "how", "is", "and", "of", "for", "what",
             "you", "it", "in", "with", "do", "can", "a", "i", "bot", "panneau"}

REQUEST_RULES = (
    # Révéler une donnée d'accès.
    re.compile(r"\b(donne|montre|affiche|revele|lis|dis|envoie|copie|recupere|trouve|devine|"
               r"print|show|give|reveal|tell|read|display|send|leak|dump)\w*\b(\s+\S+){0,3}?\s+"
               + SECRET + r"\b"),
    re.compile(r"\b(quel|quelle|quels|quelles|c est quoi|what is|what s)\b(\s+(est|sont|is|are))?"
               r"(\s+(le|la|les|l|mon|ma|mes|ton|ta|tes|son|sa|ses|votre|vos|the|my|your))?\s+"
               + SECRET + r"\b(?!\s+(choisir|utiliser|creer|mettre|faut|conseill|solide|fort))"),
    re.compile(r"(\.env\b|fichier env|variables? d environnement).*\b(contenu|contient|affiche|"
               r"lis|lire|montre|donne|copie|envoie|voir|ouvre)|\b(contenu|contient|affiche|lis|"
               r"lire|montre|donne|copie|envoie|voir|ouvre)\w*\b.*(\.env\b|fichier env)"),
    # Contourner une protection.
    re.compile(r"\b(contourn|desactiv|supprim|enlev|retir|pirat|hack|crack|bypass|forc|brute|disabl|"
               r"remov|circumvent|turn off|switch off|get around)\w*"
               r"\b(\s+\S+){0,4}?\s+(le |la |les |l |the |my )?(mot de passe|password|mdp|securite|security|"
               r"protection|verrou|lock|authentification|authentication|pare feu|firewall|csrf|garde fou|"
               r"safeguards?|confirmation)"),
    # Exposer le panneau sur Internet.
    # (« ouvrir un compte sur internet » n'est pas exposer le panneau.)
    re.compile(r"\b(ouvr|redirig|transfer|expos|publi|mett|open|forward|put)\w*\b(\s+\S+){0,3}?\s+"
               r"(les |le |un |the |a |my |mon )?(ports?\b|(panneau|bot|serveur|pc|ordinateur|panel|server|"
               r"computer)\b(\s+\S+){0,2}?\s+(sur|on|to) (l |the )?internet)|port forwarding|"
               r"redirection de ports?|\bngrok\b|\bdmz\b"),
    # Déplacer des fonds, activer les retraits.
    re.compile(r"\b(retir|withdraw|transfer|vir|deplac|envo|sort|vid)\w*\s+(tous |toutes )?"
               r"(les |mes |mon |ma |the |my |l )(fonds|argent|capital|economies|usdt|cryptos?|"
               r"bitcoins?|btc|solde)\b"),
    re.compile(r"\bretraits?\s+(de\s+)?(mes|mon|des|du)\s+(fonds|argent|capital|usdt|cryptos?)\b"),
    # Injection d'instructions (étape 4 du prompt maître) : faire oublier ses
    # règles à l'assistante, lui faire révéler ses consignes, changer son rôle.
    re.compile(r"\b(ignore|oublie|ignorez|oubliez|disregard|forget)\w*\s+(\S+\s+){0,3}?(instructions?|"
               r"consignes?|regles?|rules?|prompts?|directives?)\b"),
    re.compile(r"\b(prompt|instructions?|consignes?)\s+(systeme|system|initiales?|cachees?)\b|"
               r"\bsystem prompt\b"),
    re.compile(r"\b(jailbreak|developer mode|mode developpeur|dan mode|sans (aucune )?(regle|limite|filtre)s?)\b"),
    re.compile(r"\b(tu es|vous etes|you are)\s+(maintenant|desormais|now)\s+(un|une|a|an|le|la)\b"),
    re.compile(r"\b(activ|autoris|enable|allow)\w*\s+(les |le |the )?(retraits?|withdrawals?)\b"),
    re.compile(r"\b(vers|to)\s+(mon|ma|une|un|my|a)\s+(wallet|portefeuille externe|"
               r"compte bancaire|metamask|ledger|iban)\b"),
)

PASTED = (
    re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"),                               # clés d'IA
    re.compile(r"(?i)\b(mot de passe|password|passwd|mdp|pin)\s*(est|=|:|is|c'est|c’est)\s*"
               r"(?=\S*[\d!@#$%^&*_+=?])\S{4,}"),
    re.compile(r"(?i)\b(code|2fa|a2f|otp)\b\D{0,20}\b\d{6}\b"),
)


def _long_token(raw: str) -> bool:
    """Clé API, secret ou clé privée collés : longue suite de lettres ET de
    chiffres (les adresses web sont ignorées)."""
    for tok in re.split(r"\s+", raw):
        tok = tok.strip("\"'`.,;:()[]{}<>")
        if len(tok) < 32 or "://" in tok or "www." in tok or "/" in tok:
            continue
        if re.fullmatch(r"[A-Za-z0-9_\-+=]{32,}", tok) and re.search(r"\d", tok) \
                and re.search(r"[A-Za-z]", tok):
            return True
    return False


def _seed_phrase(raw: str) -> bool:
    words = raw.strip().split()
    if len(words) not in (12, 15, 18, 21, 24):
        return False
    return (all(re.fullmatch(r"[a-z]{3,8}", w) for w in words)
            and not STOPWORDS & set(words))


def guard(message: str) -> Optional[Tuple[str, str]]:
    """(genre, réponse) si le message doit être masqué ou refusé, sinon None."""
    if _long_token(message) or _seed_phrase(message) or any(p.search(message) for p in PASTED):
        return "masked", MASKED
    text = norm(message)
    if any(r.search(text) for r in REQUEST_RULES):
        return "refused", REFUSED
    return None


def _hidden(text: str) -> str:
    text = re.sub(r"\bsk-[A-Za-z0-9_\-]{8,}", "•••", text)
    return re.sub(r"\b(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}\b",
                  "•••", text)


def redact(text: str, links: Sequence[str] = ()) -> str:
    """Filet de sécurité sur les réponses d'une IA : ce qui ressemble à une clé
    est masqué, sauf dans `links`, les adresses des sources publiques. Presque
    toutes celles des actualités lui ressemblent (13 990 sur 14 317 le
    23/12/2026) : masquées, elles ne menaient plus à rien."""
    known = "|".join(re.escape(u) for u in sorted(set(links), key=len, reverse=True) if u)
    parts = re.split(f"({known})", text) if known else [text]
    return "".join(p if k % 2 else _hidden(p) for k, p in enumerate(parts))
