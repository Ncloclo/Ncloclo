"""
Les entrées du panneau : par où arrive une page, et ce que cela permet
(docs/SERVEUR.md).

- `HERE`, cette machine (127.0.0.1) : votre PC ou, si le bot est sur un serveur,
  votre tunnel SSH. Il faut déjà être entré dans la machine : c'est la seule
  entrée d'où se règlent l'argent réel et le code (autorisation.py).
- `NETWORK`, le réseau local (--host 0.0.0.0) : mot de passe.
- `internet(adresse)`, l'adresse publique d'un serveur, chiffrée : Caddy tient le
  certificat et transmet à un second port, ouvert à la machine seule. Mot de
  passe, adresse exacte, cookie réservé au chiffré, essais comptés par visiteur
  et tous ensemble.

Chaque requête sait par où elle est entrée (`CURRENT`) : ce qu'une entrée
interdit l'est pour elle seule, les autres restent ouvertes.
"""

from __future__ import annotations

import ipaddress
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Dict, Mapping, Optional
from urllib.parse import urlsplit

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
USUAL_PORT = "8765"
# Ce qu'ajoute un programme qui transmet la demande d'un autre appareil (Caddy, nginx…).
RELAYED = ("X-Forwarded-For", "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP", "Forwarded")
SEATS = 128                    # demandes servies à la fois par l'adresse publique (une page en ouvre une quarantaine)
PATIENCE = 120.0               # secondes sans rien recevoir d'un visiteur d'Internet : il libère sa place
CROWD_FAILS = 60               # essais ratés de tous les visiteurs ensemble, sur dix minutes, avant de fermer l'adresse publique


@dataclass(frozen=True)
class Door:
    """Une entrée. `here` : sur cette machine ; `origin` : l'adresse publique
    (« https://bot.example.org »), vide ailleurs."""
    here: bool = False
    origin: str = ""

    def admits(self, headers: Mapping[str, str]) -> bool:
        """La page demandée est-elle celle de cette entrée ? Le site d'un autre ne
        peut pas se faire passer pour le panneau (« DNS rebinding ») ; et rien de
        ce qui vient d'Internet n'entre par la machine, même transmis par elle."""
        host = (headers.get("Host") or "").lower()
        if self.origin:
            return host.removesuffix(":443") == urlsplit(self.origin).netloc
        if not self.here:
            return True
        return host.rsplit(":", 1)[0].strip("[]") in LOOPBACK and not any(headers.get(h) for h in RELAYED)

    def same_origin(self, headers: Mapping[str, str]) -> bool:
        """Cette action vient-elle du panneau, et non d'un autre site ?"""
        origin = headers.get("Origin")
        return headers.get("X-TrendGuard") == "1" and origin in (None, self.origin or f"http://{headers.get('Host')}")

    def visitor(self, headers: Mapping[str, str], address: str) -> str:
        """Qui essaie d'entrer, pour compter ses essais ratés. Par Internet, la
        dernière adresse notée par Caddy : les autres, le visiteur a pu les écrire
        lui-même. En IPv6, un abonné dispose de milliards d'adresses : les siennes
        (/64) comptent pour une."""
        if not self.origin:
            return address
        try:
            ip = ipaddress.ip_address((headers.get("X-Forwarded-For") or "").split(",")[-1].strip())
        except ValueError:
            return address
        if isinstance(ip, ipaddress.IPv6Address):
            return str(ip.ipv4_mapped or ipaddress.ip_network((ip, 64), strict=False))
        return str(ip)

    def cookie_name(self, headers: Mapping[str, str]) -> str:
        """Un navigateur range ses cookies par machine sans regarder le port : le
        panneau de ce PC et celui du serveur, ouvert par un tunnel sur ce même PC,
        ont chacun le leur."""
        if self.origin:
            return "__Host-tg_session"          # refusé par le navigateur s'il n'est pas chiffré, ou posé par un autre
        port = (headers.get("Host") or "").rpartition(":")[2]
        return f"tg_session_{port}" if port.isdigit() and port != USUAL_PORT else "tg_session"

    def cookie(self, headers: Mapping[str, str], token: str, seconds: int) -> str:
        """Le cookie de session à poser ; `seconds` à 0 : à effacer."""
        return (f"{self.cookie_name(headers)}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={seconds}"
                + ("; Secure" if self.origin else ""))

    def token(self, headers: Mapping[str, str]) -> Optional[str]:
        """La session de cette page, si elle en a une."""
        name = self.cookie_name(headers)
        for part in (headers.get("Cookie") or "").split(";"):
            k, _, v = part.strip().partition("=")
            if k == name:
                return v
        return None

    def extra(self) -> Dict[str, str]:
        """Les en-têtes propres à l'adresse publique : toujours chiffrée, et
        absente des moteurs de recherche."""
        return {"Strict-Transport-Security": "max-age=31536000",
                "X-Robots-Tag": "noindex, nofollow"} if self.origin else {}


HERE = Door(here=True)
NETWORK = Door()
CURRENT: ContextVar[Optional[Door]] = ContextVar("entree", default=None)      # celle de la demande en cours


def internet(origin: str) -> Door:
    """L'adresse publique du panneau (serveur.public_address)."""
    return Door(origin=origin)
