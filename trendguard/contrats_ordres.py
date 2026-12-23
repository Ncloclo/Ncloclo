"""Contrats du chemin d'un achat, dans l'ordre : l'intention, le contrôle du
risque, la politique, l'autorisation, la validation finale et le mode sûr.
Leurs données sont vérifiées à la création (contrats_base.py).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from datetime import datetime
from typing import Any, ClassVar, Dict, Tuple

from .contrats_base import (
    DAY_RE,
    LEVELS4,
    ContractError,
    as_plain,
    check_day,
    check_enum,
    check_number,
    check_score01,
    check_timestamp,
    check_uuid,
    check_version,
)


@dataclass(frozen=True)
class OrderIntent:
    """Intention d'achat (OrderIntent.v1), tirée du plan du jour et
    contrôlée par la porte d'exécution avant tout ordre. Les ventes n'en
    ont pas : elles réduisent le risque et ne sont jamais bloquées."""
    VERSION: ClassVar[int] = 1
    asset: str
    qty: float
    entry: float
    stop: float
    cost: float
    risk_quote: float
    decision_day: str
    side: str = "BUY"
    strategy: str = "trendguard"
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        if not isinstance(self.asset, str) or not re.fullmatch(r"[a-z0-9]{2,12}", self.asset):
            raise ContractError("INVALID_FIELD", f"asset : nom de crypto invalide ({self.asset!r})")
        if self.side != "BUY":
            raise ContractError("INVALID_FIELD", f"side : seul l'achat passe par la porte ({self.side!r})")
        for name in ("qty", "entry", "stop", "cost", "risk_quote"):
            object.__setattr__(self, name, check_number(name, getattr(self, name)))
        if not isinstance(self.decision_day, str) or not DAY_RE.match(self.decision_day):
            raise ContractError("INVALID_FIELD", f"decision_day : date AAAA-MM-JJ attendue ({self.decision_day!r})")

    @property
    def idempotency_key(self) -> str:
        """Un achat par crypto et par décision : la même intention ne peut
        jamais produire deux ordres."""
        return f"{self.decision_day}:{self.asset}:{self.side}"

    @classmethod
    def from_plan(cls, plan: Dict[str, Any], day: str) -> "OrderIntent":
        """L'intention tirée d'un plan d'achat du bot (champ manquant :
        ContractError)."""
        missing = [k for k in ("asset", "qty", "entry", "stop", "cost", "risk_quote") if k not in plan]
        if missing:
            raise ContractError("MISSING_FIELD", "plan incomplet : " + ", ".join(missing))
        return cls(asset=plan["asset"], qty=plan["qty"], entry=plan["entry"], stop=plan["stop"],
                   cost=plan["cost"], risk_quote=plan["risk_quote"], decision_day=plan.get("day") or day)


RISK_STATUSES = ("APPROVED", "APPROVED_WITH_LIMIT", "REVIEW", "REJECTED", "EMERGENCY_BLOCK")


@dataclass(frozen=True)
class RiskDecision:
    """Résultat du contrôle du risque (RiskDecision.v1). La porte n'emploie
    que APPROVED, REJECTED et EMERGENCY_BLOCK : elle ne redimensionne
    jamais (c'est le rôle du plan) et ne demande pas d'avis humain en marche
    automatique ; les deux autres statuts restent réservés."""
    VERSION: ClassVar[int] = 1
    risk_check_id: str
    status: str
    approved_size: float
    expected_loss: float
    exposure_pct: float
    open_risk_pct: float
    limit_checks: Tuple[Tuple[str, bool, str], ...]
    warnings: Tuple[str, ...] = ()
    blocking_reasons: Tuple[str, ...] = ()
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        if self.status not in RISK_STATUSES:
            raise ContractError("INVALID_FIELD", f"status inconnu : {self.status!r}")
        if self.status == "APPROVED" and self.blocking_reasons:
            raise ContractError("INCONSISTENT", "un achat approuvé ne peut avoir de raison de blocage")
        if self.status in ("REJECTED", "EMERGENCY_BLOCK") and not self.blocking_reasons:
            raise ContractError("INCONSISTENT", "un refus doit dire pourquoi")

    @property
    def approved(self) -> bool:
        return self.status == "APPROVED"


@dataclass(frozen=True)
class ExecutionAuthorization:
    """Autorisation d'exécuter (ExecutionAuthorization.v1), valable quelques
    minutes, liée au contrôle du risque qui l'a permise."""
    VERSION: ClassVar[int] = 1
    authorized: bool
    authorization_id: str
    policy_version: str
    risk_check_id: str
    expiration: str
    restrictions: Tuple[str, ...] = ()
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        if not self.risk_check_id:
            raise ContractError("MISSING_FIELD", "une autorisation vient toujours d'un contrôle du risque")

    def valid_at(self, now: datetime) -> bool:
        """Autorisée et pas encore expirée à `now`."""
        return self.authorized and now < datetime.fromisoformat(self.expiration)


@dataclass(frozen=True)
class SafeModeState:
    """Mode sûr (SafeModeState.v1) : plus aucun achat ; le bot continue de
    lire, analyser, protéger et vendre ses positions."""
    VERSION: ClassVar[int] = 1
    active: bool = False
    reason: str = ""
    activated_at: str = ""
    activated_by: str = ""
    restricted_operations: Tuple[str, ...] = ("achats",)
    recovery_conditions: str = "python trendguard_bot.py mode-sur off"
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)

    @classmethod
    def from_dict(cls, d: Any) -> "SafeModeState":
        """État relu du fichier du mode sûr ; illisible : mode sûr ACTIF
        (en cas de doute, on n'achète pas)."""
        if not isinstance(d, dict) or not d:
            return cls()
        try:
            names = {f.name for f in fields(cls)}
            kw = {k: (tuple(v) if isinstance(v, list) else v) for k, v in d.items() if k in names}
            return cls(**kw)
        except (TypeError, ContractError):
            return cls(active=True, reason="fichier du mode sûr illisible", activated_by="bot")


POLICY_ACTIONS = ("ALLOW", "ALLOW_WITH_LIMITS", "REDUCE_SIZE", "NO_TRADE", "REQUIRE_HUMAN_APPROVAL", "BLOCK",
                  "SAFE_MODE", "FREEZE_ACCOUNT")

# Étape 16 (porte d'exécution) : validation finale, examen de la porte.
FINAL_VALIDATION_STATUSES = ("PASS", "BLOCK")

# Étape 11 (moteur de risque) : états, décisions pour les achats, phases, niveaux d'alerte.
RISK_STATES = ("RISK_NORMAL", "RISK_WARNING", "RISK_HIGH", "RISK_CRITICAL", "RISK_BLOCKED")

RISK_APPROVALS = ("RISK_APPROVED", "RISK_APPROVED_WITH_LIMIT", "RISK_RESTRICTED", "RISK_BLOCKED")

RISK_PHASES = ("PRE", "POST")

ALERT_LEVELS = ("INFO", "NOTICE", "WARNING", "HIGH", "CRITICAL", "EMERGENCY")


@dataclass(frozen=True)
class RiskAssessment:
    """Évaluation du risque du portefeuille (RiskAssessment.v1, étape 11 §47
    et §77) : mesures, composantes et leur niveau, limites et leur usage,
    alertes, note (jamais seule : avec ses composantes), état, décision pour
    les achats, chemin dans la machine à états, fin de validité. Un blocage
    dit pourquoi ; jamais une autorisation."""
    VERSION: ClassVar[int] = 1
    assessment_id: str
    day: str
    phase: str
    mode: str
    state: str
    approval: str
    path: Tuple[str, ...]
    score: float
    confidence: float
    equity: float
    metrics: Dict[str, Any]
    components: Dict[str, str]
    limits: Tuple[Tuple[str, float, str], ...]
    warnings: Tuple[str, ...]
    violations: Tuple[str, ...]
    alerts: Tuple[Tuple[str, str, str], ...]
    required_actions: Tuple[str, ...]
    model_version: str
    limits_version: str
    data_hash: str
    created_at: str
    expires_at: str
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("state", self.state, RISK_STATES)
        check_enum("approval", self.approval, RISK_APPROVALS)
        check_enum("phase", self.phase, RISK_PHASES)
        check_uuid("assessment_id", self.assessment_id)
        check_day("day", self.day)
        check_timestamp("created_at", self.created_at)
        check_timestamp("expires_at", self.expires_at)
        if datetime.fromisoformat(self.expires_at) <= datetime.fromisoformat(self.created_at):
            raise ContractError("INCONSISTENT", "une évaluation a une durée de validité")
        object.__setattr__(self, "score", check_score01("score", self.score))
        object.__setattr__(self, "confidence", check_score01("confidence", self.confidence))
        for name, level in self.components.items():
            check_enum(f"components.{name}", level, LEVELS4)
        for level, _code, _text in self.alerts:
            check_enum("alerts", level, ALERT_LEVELS)
        if (self.state == "RISK_BLOCKED") != (self.approval == "RISK_BLOCKED"):
            raise ContractError("INCONSISTENT", "état bloqué et décision bloquée vont ensemble")
        if self.approval == "RISK_BLOCKED" and not self.violations:
            raise ContractError("INCONSISTENT", "un blocage dit toujours pourquoi")
        if not self.path or self.path[-1] != self.state:
            raise ContractError("INCONSISTENT", "le chemin de la machine à états finit par l'état")
        if self.authorized:
            raise ContractError("POLICY", "une évaluation du risque n'est jamais une autorisation", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class PolicyDecision:
    """Décision du moteur de politiques pour une intention d'achat
    (PolicyDecision.v1, étape 14 §35-37) : l'action la plus grave des
    politiques qui ne tiennent pas, les politiques évaluées (avec leur
    version), les violations et avertissements expliqués, une durée de
    validité. Jamais une autorisation : la porte d'exécution décide."""
    VERSION: ClassVar[int] = 1
    decision_id: str
    asset: str
    decision: str
    registry_version: str
    evaluated: Tuple[str, ...]
    violations: Tuple[str, ...]
    warnings: Tuple[str, ...]
    created_at: str
    expires_at: str
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("decision", self.decision, POLICY_ACTIONS)
        check_uuid("decision_id", self.decision_id)
        check_timestamp("created_at", self.created_at)
        check_timestamp("expires_at", self.expires_at)
        if datetime.fromisoformat(self.expires_at) <= datetime.fromisoformat(self.created_at):
            raise ContractError("INCONSISTENT", "une décision de politique expire")
        if not self.evaluated:
            raise ContractError("INCONSISTENT", "une décision dit quelles politiques ont été évaluées")
        blocking = POLICY_ACTIONS.index(self.decision) >= POLICY_ACTIONS.index("NO_TRADE")
        if blocking and not self.violations:
            raise ContractError("INCONSISTENT", "un refus dit toujours quelle politique ne tient pas")
        if self.decision == "ALLOW" and (self.violations or self.warnings):
            raise ContractError("INCONSISTENT", "« permis » sans réserve : ni violation ni avertissement")
        if self.decision in ("ALLOW_WITH_LIMITS", "REDUCE_SIZE") and not self.warnings:
            raise ContractError("INCONSISTENT", "une limite dit laquelle")
        if self.authorized:
            raise ContractError("POLICY", "une décision de politique n'est jamais une autorisation", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class AuthorizationDecision:
    """Décision du moteur d'autorisation (AuthorizationDecision.v1, étape 15
    §10, §37) : qui, quoi, sur quelle ressource, permis ou refusé, raisons et
    conditions vérifiées, version de la matrice, fin de validité. Une IA, un
    agent ou une identité extérieure n'obtient jamais un droit critique."""
    VERSION: ClassVar[int] = 1
    decision_id: str
    principal: str
    principal_type: str
    action: str
    resource: str
    allowed: bool
    reasons: Tuple[str, ...]
    conditions: Tuple[Tuple[str, bool], ...]
    policy_version: str
    created_at: str
    expires_at: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_uuid("decision_id", self.decision_id)
        check_timestamp("created_at", self.created_at)
        check_timestamp("expires_at", self.expires_at)
        if datetime.fromisoformat(self.expires_at) <= datetime.fromisoformat(self.created_at):
            raise ContractError("INCONSISTENT", "une décision d'autorisation expire")
        if not self.reasons:
            raise ContractError("INCONSISTENT", "une décision dit toujours pourquoi")
        if self.allowed and not all(bool(ok) for _c, ok in self.conditions):
            raise ContractError("INCONSISTENT", "permis seulement si chaque condition est remplie")
        critical = ("AUTHORIZE_BUY", "TRADE_LIVE", "CHANGE_RISK", "ARM_LIVE", "SAFE_MODE_OFF", "KILL_RESET",
                    "SET_SECRETS", "MERGE_CODE")
        if self.allowed and self.action in critical and self.principal_type in ("AGENT", "AI_MODEL", "EXTERNAL"):
            raise ContractError("POLICY", "une IA, un agent ou une identité extérieure n'a jamais de droit critique",
                                category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class FinalValidationResult:
    """Validation finale d'un achat, juste avant l'ordre (FinalValidationResult.v1,
    étape 16 §21, §42) : autorisation encore valable, liée à son contrôle et
    non consommée ; arrêt d'urgence et mode sûr toujours levés ; état
    critique inchangé depuis le contrôle, sinon nouveau contrôle. PASS
    seulement si chaque vérification tient."""
    VERSION: ClassVar[int] = 1
    validation_id: str
    risk_check_id: str
    authorization_id: str
    status: str
    checks: Tuple[Tuple[str, bool, str], ...]
    snapshot_before: str
    snapshot_after: str
    revalidated: bool
    reasons: Tuple[str, ...]
    created_at: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, FINAL_VALIDATION_STATUSES)
        check_uuid("validation_id", self.validation_id)
        check_timestamp("created_at", self.created_at)
        if not self.checks:
            raise ContractError("INCONSISTENT", "une validation finale vérifie toujours quelque chose")
        if (self.status == "PASS") != all(bool(ok) for _n, ok, _d in self.checks):
            raise ContractError("INCONSISTENT", "PASS seulement si chaque vérification tient")
        if self.status == "PASS" and not self.authorization_id:
            raise ContractError("POLICY", "aucun ordre sans autorisation", category="POLICY")
        if self.status == "BLOCK" and not self.reasons:
            raise ContractError("INCONSISTENT", "un blocage dit toujours pourquoi")
        if self.revalidated != (self.snapshot_before != self.snapshot_after):
            raise ContractError("INCONSISTENT", "un état changé depuis le contrôle est toujours contrôlé de nouveau")

    @property
    def passed(self) -> bool:
        return self.status == "PASS"

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)
