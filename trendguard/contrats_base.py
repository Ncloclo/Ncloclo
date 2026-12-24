"""Base des contrats entre modules (contrats.py) : l'erreur commune, les
vérifications partagées (type, bornes, dates, identifiants), la confiance,
l'incertitude, la provenance, le montant exact et l'enveloppe d'un message.
Une valeur absente, du mauvais type ou hors limites est refusée
(ContractError), jamais corrigée en silence.
"""

from __future__ import annotations

import math
import re
import uuid
from dataclasses import dataclass, field, fields
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, Optional, Tuple

DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

ERROR_CATEGORIES = ("VALIDATION", "AUTHENTICATION", "AUTHORIZATION", "NOT_FOUND", "CONFLICT", "RATE_LIMIT",
                    "TIMEOUT", "DEPENDENCY", "TRANSIENT", "PERMANENT", "SECURITY", "POLICY", "FINANCIAL", "SYSTEM")

SEVERITIES = ("INFO", "WARNING", "ERROR", "CRITICAL")


class ContractError(ValueError):
    """Donnée refusée par un contrat (enveloppe d'erreur standard)."""

    def __init__(self, code: str, message: str, category: str = "VALIDATION",
                 retryable: bool = False, details: Optional[Dict[str, Any]] = None):
        super().__init__(message)
        if category not in ERROR_CATEGORIES:
            raise ValueError(f"catégorie d'erreur inconnue : {category!r}")
        self.code, self.category, self.retryable = code, category, retryable
        self.details = dict(details or {})

    def envelope(self, source: str, correlation_id: str = "", severity: str = "ERROR") -> Dict[str, Any]:
        """L'erreur au format commun (ErrorEnvelope.v2 de la spécification
        des contrats de données, §13), pour le journal d'audit."""
        if severity not in SEVERITIES:
            raise ValueError(f"gravité inconnue : {severity!r}")
        return {"schema_name": "ErrorEnvelope", "schema_version": "2.0.0", "code": self.code,
                "category": self.category, "message": str(self), "retryable": self.retryable,
                "severity": severity, "source": source, "details": self.details, "occurred_at": utc_now(),
                "correlation_id": correlation_id or None}


def check_number(name: str, v: Any, positive: bool = True) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise ContractError("WRONG_TYPE", f"{name} : nombre attendu, reçu {type(v).__name__}")
    v = float(v)
    if not math.isfinite(v) or (positive and v <= 0):
        raise ContractError("OUT_OF_RANGE", f"{name} : {v} n'est pas un nombre {'positif' if positive else 'fini'}")
    return v


def check_version(obj: Any, expected: int) -> None:
    if obj.version != expected:
        raise ContractError("WRONG_VERSION", f"{type(obj).__name__} v{obj.version} : seule la v{expected} "
                                             "est comprise")


CLASSIFICATIONS = ("PUBLIC", "INTERNAL", "CONFIDENTIAL", "SENSITIVE", "RESTRICTED", "SECRET", "LOCAL_ONLY")

LEVELS4 = ("LOW", "MEDIUM", "HIGH", "CRITICAL")

VERIFICATION = ("VERIFIED", "PARTIALLY_VERIFIED", "FAILED", "UNKNOWN")

SEMVER = re.compile(r"^\d+\.\d+\.\d+$")

UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def utc_now() -> str:
    """Horodatage UTC ISO-8601 à la milliseconde (« …T16:21:00.123Z »)."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id() -> str:
    """Identifiant unique (UUID v4)."""
    return str(uuid.uuid4())


def check_uuid(name: str, v: Any) -> str:
    if not isinstance(v, str) or not UUID_RE.match(v):
        raise ContractError("INVALID_UUID", f"{name} : UUID attendu ({v!r})")
    return v


def check_timestamp(name: str, v: Any) -> str:
    """Horodatage ISO-8601 avec fuseau (une heure sans fuseau est refusée)."""
    try:
        dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise ContractError("INVALID_TIMESTAMP", f"{name} : date ISO-8601 attendue ({v!r})") from None
    if dt.tzinfo is None:
        raise ContractError("INVALID_TIMESTAMP", f"{name} : fuseau horaire absent ({v!r})")
    return str(v)


def check_enum(name: str, v: Any, allowed: Tuple[str, ...]) -> None:
    if v not in allowed:
        raise ContractError("INVALID_ENUM", f"{name} : {v!r} n'est pas parmi {', '.join(allowed)}")


def check_score01(name: str, v: Any) -> float:
    v = check_number(name, v, positive=False)
    if not 0.0 <= v <= 1.0:
        raise ContractError("OUT_OF_RANGE", f"{name} : {v} hors de [0, 1]")
    return v


@dataclass(frozen=True)
class Confidence:
    """Confiance (§11) : un score de 0 à 1, la méthode qui le produit, s'il
    est calibré et sur quoi il repose. Une confiance n'est pas une
    probabilité d'avoir raison."""
    score: float
    method: str
    calibrated: bool = False
    basis: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "score", check_score01("score", self.score))
        if not self.method:
            raise ContractError("MISSING_FIELD", "method : une confiance dit comment elle est obtenue")


@dataclass(frozen=True)
class Uncertainty:
    """Incertitude (§12) : niveau, sources, inconnues, hypothèses, impact."""
    level: str
    sources: Tuple[str, ...] = ()
    unknowns: Tuple[str, ...] = ()
    assumptions: Tuple[str, ...] = ()
    impact: str = "LOW"

    def __post_init__(self) -> None:
        check_enum("level", self.level, LEVELS4)
        check_enum("impact", self.impact, LEVELS4)


@dataclass(frozen=True)
class Provenance:
    """D'où vient une donnée (§10) : source, quand, version, transformations,
    vérification."""
    source_type: str
    source_name: str
    retrieved_at: str
    verification_status: str = "UNKNOWN"
    source_version: str = ""
    observed_at: str = ""
    transformation: Tuple[str, ...] = ()

    def __post_init__(self) -> None:
        check_timestamp("retrieved_at", self.retrieved_at)
        if self.observed_at:
            check_timestamp("observed_at", self.observed_at)
        check_enum("verification_status", self.verification_status, VERIFICATION)


@dataclass(frozen=True)
class Money:
    """Montant (§59) : décimal exact et devise, jamais un flottant brut."""
    amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if isinstance(self.amount, float) or not isinstance(self.amount, (Decimal, int, str)):
            raise ContractError("WRONG_TYPE", "amount : Decimal attendu (un flottant passe par Money.of)")
        try:
            object.__setattr__(self, "amount", Decimal(self.amount))
        except InvalidOperation:
            raise ContractError("WRONG_TYPE", f"amount : nombre décimal attendu ({self.amount!r})") from None
        if not self.amount.is_finite():
            raise ContractError("OUT_OF_RANGE", "amount : montant fini attendu")
        if not isinstance(self.currency, str) or not re.fullmatch(r"[A-Z]{3,5}", self.currency):
            raise ContractError("INVALID_CURRENCY", f"currency : code de devise attendu ({self.currency!r})")

    @classmethod
    def of(cls, value: float, currency: str, scale: int = 8) -> "Money":
        """Un flottant du moteur arrondi à `scale` décimales (8 : précision
        des montants de Binance)."""
        return cls(Decimal(str(round(check_number("amount", value, positive=False), scale))), currency)

    def as_dict(self) -> Dict[str, str]:
        return {"amount": format(self.amount, "f"), "currency": self.currency}


def money_or_none(value: Any, currency: str) -> Optional[Dict[str, str]]:
    """Montant au format commun, ou None s'il est inconnu ou illisible
    (jamais 0 à la place : inconnu n'est pas zéro)."""
    try:
        return Money.of(value, currency).as_dict()
    except ContractError:
        return None


@dataclass(frozen=True)
class ValidationResult:
    """Résultat d'une validation (§14)."""
    valid: bool
    errors: Tuple[str, ...] = ()
    warnings: Tuple[str, ...] = ()
    schema_name: str = ""
    validator_version: str = "1.0.0"
    validated_at: str = field(default_factory=utc_now)


@dataclass(frozen=True)
class Envelope:
    """Enveloppe canonique d'un message entre modules (§8) : identité,
    schéma et version, producteur, corrélation, cause, classification,
    contenu, provenance."""
    message_type: str
    schema_name: str
    schema_version: str
    producer: str
    payload: Dict[str, Any]
    classification: str = "INTERNAL"
    correlation_id: str = field(default_factory=new_id)
    causation_id: Optional[str] = None
    trace_id: str = field(default_factory=new_id)
    message_id: str = field(default_factory=new_id)
    occurred_at: str = field(default_factory=utc_now)
    provenance: Optional[Provenance] = None

    def __post_init__(self) -> None:
        if not SEMVER.match(self.schema_version):
            raise ContractError("INVALID_VERSION", f"schema_version : MAJEUR.MINEUR.CORRECTIF attendu "
                                                   f"({self.schema_version!r})")
        check_enum("classification", self.classification, CLASSIFICATIONS)
        for name in ("message_id", "trace_id"):
            check_uuid(name, getattr(self, name))
        check_timestamp("occurred_at", self.occurred_at)
        if not isinstance(self.payload, dict):
            raise ContractError("WRONG_TYPE", "payload : objet attendu")

    def as_dict(self) -> Dict[str, Any]:
        d = {f.name: getattr(self, f.name) for f in fields(self)}
        d["provenance"] = None if self.provenance is None else {
            f.name: getattr(self.provenance, f.name) for f in fields(self.provenance)}
        d["security"] = {"classification": d.pop("classification")}
        d["producer"] = {"module": self.producer}
        return d


def check_count(name: str, v: Any) -> Optional[int]:
    """Nombre de jetons : entier positif ou nul, ou None (inconnu, jamais 0
    par défaut)."""
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, int) or v < 0:
        raise ContractError("OUT_OF_RANGE", f"{name} : entier positif ou nul attendu ({v!r})")
    return v


def readiness_band(score: float, almost: str = "RELEASE_CANDIDATE") -> str:
    """Bandes communes : READY à partir de 95, `almost` 90 (RELEASE_CANDIDATE
    aux étapes 30 à 39, CANDIDATE aux étapes 28 et 29), VALIDATING 80,
    DEVELOPMENT 70, sinon REJECTED."""
    return ("READY" if score >= 95 else almost if score >= 90 else "VALIDATING" if score >= 80
            else "DEVELOPMENT" if score >= 70 else "REJECTED")


# Les mêmes bandes, et leurs deux blocages, telles qu'on les écrit à l'écran.
READINESS_FR = {"READY": "prête", "RELEASE_CANDIDATE": "presque prête", "CANDIDATE": "presque prête",
                "VALIDATING": "en validation", "DEVELOPMENT": "en développement", "REJECTED": "rejetée",
                "NOT_READY": "pas prête", "BLOCKED": "bloquée"}


def check_day(name: str, v: Any) -> None:
    if not isinstance(v, str) or not DAY_RE.match(v):
        raise ContractError("INVALID_FIELD", f"{name} : date AAAA-MM-JJ attendue ({v!r})")


def as_plain(obj: Any) -> Any:
    """Un contrat en dictionnaire simple (pour JSON), contrats imbriqués compris."""
    if hasattr(obj, "__dataclass_fields__"):
        return {f.name: as_plain(getattr(obj, f.name)) for f in fields(obj)}
    if isinstance(obj, (list, tuple)):
        return [as_plain(x) for x in obj]
    if isinstance(obj, dict):
        return {k: as_plain(v) for k, v in obj.items()}
    return obj
