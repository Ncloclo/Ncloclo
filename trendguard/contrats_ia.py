"""Contrats des IA : un appel à un modèle, l'accord et le désaccord entre
modèles, la fiche d'un modèle.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar, Dict, Optional, Tuple

from .contrats_base import (
    CLASSIFICATIONS,
    LEVELS4,
    ContractError,
    as_plain,
    check_count,
    check_enum,
    check_score01,
    check_timestamp,
    check_uuid,
    check_version,
    new_id,
)

CONSENSUS_STATUSES = ("STRONG", "MODERATE", "WEAK", "NONE", "CONFLICT")

LLM_STATUSES = ("COMPLETED", "FAILED", "TIMEOUT", "CANCELLED")


@dataclass(frozen=True)
class LLMExecution:
    """Un appel à un modèle d'IA (LLMExecution.v1, §24 et §49)."""
    execution_id: str
    request_id: str
    purpose: str
    provider: str
    model: str
    prompt_id: str
    prompt_version: str
    classification: str
    status: str
    latency_ms: int
    input_tokens: Optional[int] = None
    output_tokens: Optional[int] = None
    error: str = ""
    fallback_from: str = ""
    reason: str = ""
    input_hash: str = ""

    def __post_init__(self) -> None:
        check_uuid("execution_id", self.execution_id)
        check_uuid("request_id", self.request_id)
        check_enum("classification", self.classification, CLASSIFICATIONS)
        check_enum("status", self.status, LLM_STATUSES)
        check_count("latency_ms", self.latency_ms)
        check_count("input_tokens", self.input_tokens)
        check_count("output_tokens", self.output_tokens)
        if self.status != "COMPLETED" and not self.error:
            raise ContractError("INCONSISTENT", "un appel raté dit pourquoi")


@dataclass(frozen=True)
class ModelConsensus:
    """Consensus de plusieurs modèles (ModelConsensus.v1, §28) : état,
    accord et désaccord de 0 à 1, désaccords par sujet (plus bas, plus
    haut)."""
    status: str
    participants: int
    agreement_score: float
    disagreement_score: float
    disagreements: Dict[str, Tuple[float, float]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        check_enum("status", self.status, CONSENSUS_STATUSES)
        check_count("participants", self.participants)
        for name in ("agreement_score", "disagreement_score"):
            object.__setattr__(self, name, check_score01(name, getattr(self, name)))
        if self.disagreements and self.status != "CONFLICT":
            raise ContractError("INCONSISTENT", "un désaccord net fait un consensus CONFLICT")
        if self.participants == 0 and self.status != "NONE":
            raise ContractError("INCONSISTENT", "sans participant, pas de consensus")


DISAGREEMENT_TYPES = ("FACTUAL", "NUMERICAL", "LOGICAL", "TEMPORAL", "FINANCIAL", "STRATEGIC", "INTERPRETATIVE",
                      "POLICY")

RESOLUTIONS = ("OPEN", "RESOLVED", "ESCALATED", "NO_DECISION")


@dataclass(frozen=True)
class ModelDisagreement:
    """Désaccord entre modèles (ModelDisagreement.v1 ; §29 de la
    spécification, §27 de l'étape 6) : sujet, type, gravité, position de
    chacun, issue. NO_DECISION : pas de moyenne trompeuse, le désaccord est
    montré tel quel."""
    subject: str
    type: str
    severity: str
    positions: Tuple[Tuple[str, float], ...]
    resolution_status: str = "NO_DECISION"
    disagreement_id: str = field(default_factory=new_id)

    def __post_init__(self) -> None:
        check_enum("type", self.type, DISAGREEMENT_TYPES)
        check_enum("severity", self.severity, LEVELS4)
        check_enum("resolution_status", self.resolution_status, RESOLUTIONS)
        check_uuid("disagreement_id", self.disagreement_id)
        if len(self.positions) < 2:
            raise ContractError("INCONSISTENT", "un désaccord oppose au moins deux positions")


# Étape 19 (apprentissage continu) : états des modèles, niveaux de risque, verdict.
MODEL_STATES = ("DRAFT", "TRAINING", "VALIDATING", "PENDING_APPROVAL", "APPROVED", "SHADOW", "CANARY", "ACTIVE",
                "DEGRADED", "SUSPENDED", "RETIRED", "REJECTED", "BLOCKED", "EMERGENCY_DISABLED")

MODEL_RISKS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


@dataclass(frozen=True)
class ModelCard:
    """Fiche d'un modèle (ModelCard.v1, étape 19 §13-15) : à quoi il sert, ce
    qu'il ne peut pas faire, ses données, sa validation, ses limites, son
    plan de retour, son niveau de risque et son état. Un modèle CRITICAL a
    un propriétaire humain et un plan de retour ; un modèle qui n'achète pas
    ne peut pas être déclaré capable d'acheter."""
    VERSION: ClassVar[int] = 1
    model_id: str
    name: str
    kind: str
    purpose: str
    forbidden_use: str
    data: str
    validation: str
    limitations: str
    rollback: str
    risk: str
    state: str
    can_trade: bool
    owner: str
    model_version: str
    fingerprint: str
    created_at: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("risk", self.risk, MODEL_RISKS)
        check_enum("state", self.state, MODEL_STATES)
        check_timestamp("created_at", self.created_at)
        for name in ("model_id", "name", "purpose", "forbidden_use", "data", "validation", "limitations",
                     "model_version", "fingerprint"):
            if not str(getattr(self, name)).strip():
                raise ContractError("MISSING_FIELD", f"fiche incomplète : {name}")
        if self.risk == "CRITICAL" and (self.owner != "vous" or not self.rollback.strip()):
            raise ContractError("POLICY", "un modèle critique a un propriétaire humain et un plan de retour",
                                category="POLICY")
        if self.can_trade and self.model_id != "regle":
            raise ContractError("POLICY", "seule la règle décide d'un achat ; les autres modèles conseillent ou "
                                          "réduisent", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)
