"""Contrats des rapports d'examen (acceptation, porte, déploiement, contrôle,
apprentissage, sécurité, interface, recherche, mémoire, monde, causes, plan,
jumeau, perception, gouvernance, ingénierie, fiabilité) : la note suit les
critères, la bande suit la note, un défaut P0 l'emporte sur la note.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar, Dict, Optional, Tuple

from .contrats_base import (
    ContractError,
    as_plain,
    check_day,
    check_enum,
    check_number,
    check_score01,
    check_timestamp,
    check_uuid,
    check_version,
    readiness_band,
)


def _exam_header(obj: Any, statuses: Tuple[str, ...], bands: Tuple[str, ...], modes: Tuple[str, ...]) -> None:
    """En-tête d'un rapport d'examen : version du contrat, état, bande et
    mode connus, identifiant et date valides."""
    check_version(obj, obj.VERSION)
    check_enum("status", obj.status, statuses)
    check_enum("band", obj.band, bands)
    check_enum("mode", obj.mode, modes)
    check_uuid("report_id", obj.report_id)
    check_timestamp("created_at", obj.created_at)


# Seuil bas de chaque bande d'un examen noté, de la plus haute à la plus basse.
GRADE_FLOORS = {"READY": 95, "CANDIDATE": 90, "VALIDATION": 80, "DEVELOPMENT": 70, "NOT_READY": 0}

PAPER_FLOORS = {"PAPER_READY": 95, "PAPER_READY_CANDIDATE": 90, "VALIDATING": 80, "DEVELOPMENT": 70, "REJECTED": 0}


def _graded(obj: Any, total: int, floors: Dict[str, int] = GRADE_FLOORS) -> float:
    """Note d'un examen (de 0 à 100), ses `total` critères AC tous comptés,
    et sa bande qui suit la note (chaque bande va de son seuil à celui de la
    bande au-dessus)."""
    score = check_number("readiness_score", obj.readiness_score, positive=False)
    if not 0 <= score <= 100:
        raise ContractError("OUT_OF_RANGE", "readiness_score : de 0 à 100")
    if obj.passed + obj.failed + obj.unknown + obj.not_applicable != total:
        raise ContractError("INCONSISTENT", f"les {total} critères AC-001 à AC-{total:03d} sont tous comptés")
    ceilings = dict(zip(floors, [100.01, *list(floors.values())[:-1]]))
    if not floors[obj.band] <= score < ceilings[obj.band]:
        raise ContractError("INCONSISTENT", "la bande suit la note")
    return score


ACCEPTANCE_STATUSES = ("ACCEPTED", "BLOCKED")

ACCEPTANCE_BANDS = ("PAPER_READY", "PAPER_READY_CANDIDATE", "VALIDATING", "DEVELOPMENT", "REJECTED")

GATE_READINESS_STATUSES = ("READY_FOR_CONTROLLED_LIVE_EXECUTION", "NOT_READY")

GATE_BANDS = ("READY", "CANDIDATE", "VALIDATION", "DEVELOPMENT", "NOT_READY")

# Étape 17 (exécution réelle par paliers) : paliers, verdict.
DEPLOYMENT_STAGES = ("SHADOW", "PAPER", "SIMULATED_LIVE", "CONTROLLED_LIVE", "LIMITED_PRODUCTION", "PRODUCTION")

LIVE_READINESS_STATUSES = ("READY_FOR_STAGED_LIVE_EXECUTION", "NOT_READY")

# Étape 18 (plan de contrôle) : verdict, gravités des incidents.
CONTROL_STATUSES = ("READY_FOR_PRODUCTION_CONTROLLED_OPERATIONS", "NOT_READY")

INCIDENT_SEVERITIES = ("P0", "P1", "P2", "P3", "P4")

LEARNING_STATUSES = ("READY_FOR_CONTROLLED_CONTINUOUS_LEARNING", "NOT_READY")

# Étape 20 (cybersécurité) : verdict.
SECURITY_STATUSES = ("READY_FOR_PRODUCTION_SECURITY", "NOT_READY")

# Étape 21 (interface) : verdict.
INTERFACE_STATUSES = ("READY", "REJECTED")

# Étape 22 (recherche) : verdicts des affirmations.
MEMORY_STATUSES = ("READY_FOR_GOVERNED_LONG_TERM_MEMORY", "NOT_READY")

WORLD_STATUSES = ("READY_FOR_ADVANCED_REASONING_AND_WORLD_MODEL", "NOT_READY")

PLAN_STATUSES = ("READY_FOR_AUTONOMOUS_PLANNING", "NOT_READY")

TWIN_STATUSES = ("READY", "REJECTED")

MONTE_CARLO_STATUSES = ("CONVERGED", "MONTE_CARLO_NOT_CONVERGED", "NOT_RUN")

OBSERVATION_MODALITIES = ("SERIE", "JUGEMENT", "CARNET", "HORLOGE", "EVENEMENT")

PERCEPTION_STATUSES = ("READY", "CANDIDATE", "VALIDATING", "DEVELOPMENT", "REJECTED", "NOT_READY")

GOVERNANCE_STATUSES = ("READY", "CANDIDATE", "VALIDATING", "DEVELOPMENT", "REJECTED", "BLOCKED")

QUALITY_GATES = ("FUNCTIONAL", "CONTRACT", "SECURITY", "PERFORMANCE", "RELIABILITY", "DATA_INTEGRITY", "OBSERVABILITY",
                 "FAILURE_RECOVERY", "REPRODUCIBILITY", "GOVERNANCE")

GATE_RESULTS = ("PASS", "FAIL", "WAIVED")

READINESS_BANDS = ("READY", "RELEASE_CANDIDATE", "VALIDATING", "DEVELOPMENT", "REJECTED", "NOT_READY")


def _readiness(r: Any) -> float:
    """Statut, note et défauts P0 cohérents : un P0 donne NOT_READY quelle que
    soit la note ; sinon le statut est la bande de la note."""
    check_enum("status", r.status, READINESS_BANDS)
    check_enum("mode", r.mode, ("paper", "live"))
    check_uuid("report_id", r.report_id)
    check_timestamp("created_at", r.created_at)
    score = check_number("readiness_score", r.readiness_score, positive=False)
    if not 0 <= score <= 100:
        raise ContractError("OUT_OF_RANGE", "readiness_score : de 0 à 100")
    expected = "NOT_READY" if r.p0_failures else readiness_band(score)
    if r.status != expected:
        raise ContractError("INCONSISTENT", f"statut {r.status} : attendu {expected} (P0 et note)")
    return score


GOAL_STATES = ("CREATED", "VALIDATED", "PLANNING", "PLAN_READY", "APPROVAL_PENDING", "APPROVED", "EXECUTING",
               "MONITORING", "COMPLETED", "FAILED", "PAUSED", "CANCELLED", "BLOCKED", "EXPIRED", "REJECTED", "SAFE_MODE")

WORLD_KINDS = ("OBSERVATION", "INTERPRETATION", "HYPOTHESIS", "INFERENCE", "PREDICTION", "SCENARIO", "DECISION")

CLAIM_VERDICTS = ("CONFIRMED", "PROBABLY_TRUE", "UNCERTAIN", "CONTESTED", "PROBABLY_FALSE", "FALSE", "OUTDATED",
                  "INSUFFICIENT_EVIDENCE")


@dataclass(frozen=True)
class PaperAcceptanceReport:
    """Verdict des critères d'acceptation du paper (PaperAcceptanceReport.v1,
    étape 13 §52-53) : ACCEPTED (prêt pour le moteur de politique) seulement
    sans aucun P0 raté, avec une note d'au moins 95, l'observation suffisante
    et l'écart au backtest compris ; sinon BLOCKED, avec ce qui manque.
    Jamais une autorisation de trader en réel."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    next_step: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    observation_days: float
    observation_events: int
    missing: Tuple[str, ...]
    engine_version: str
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, ACCEPTANCE_STATUSES, ACCEPTANCE_BANDS, ("paper", "testnet", "live"))
        score = _graded(self, 44, PAPER_FLOORS)
        if self.observation_days < 0 or self.observation_events < 0:
            raise ContractError("OUT_OF_RANGE", "observation : jamais négative")
        if self.status == "ACCEPTED":
            if self.p0_failures or self.missing or score < 95 or self.next_step != "POLICY_ENGINE":
                raise ContractError("INCONSISTENT", "accepté : aucun P0 raté, note ≥ 95, rien ne manque, étape "
                                                    "suivante la politique")
        elif not self.missing or self.next_step != "CORRECTION":
            raise ContractError("INCONSISTENT", "bloqué : dit toujours ce qui manque ; étape suivante la correction")
        if self.authorized:
            raise ContractError("POLICY", "le paper valide la préparation, jamais le réel", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class GateReadinessReport:
    """Examen de la porte d'exécution (GateReadinessReport.v1, étape 16
    §68-69, §73) : critères AC-001 à AC-050, note pondérée, essai de chaos.
    READY_FOR_CONTROLLED_LIVE_EXECUTION seulement sans P0 raté, avec une
    note d'au moins 95 et aucun ordre non autorisé au chaos. Jamais une
    autorisation de trader en réel (la porte du réel en décide)."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    chaos_orders: int
    chaos_unauthorized: int
    engine_version: str
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, GATE_READINESS_STATUSES, GATE_BANDS, ("paper", "testnet", "live"))
        score = _graded(self, 50)
        if self.chaos_orders < 0 or not 0 <= self.chaos_unauthorized <= self.chaos_orders:
            raise ContractError("OUT_OF_RANGE", "chaos : des nombres d'ordres cohérents")
        if self.status == "READY_FOR_CONTROLLED_LIVE_EXECUTION" and (
                self.p0_failures or score < 95 or self.chaos_orders <= 0 or self.chaos_unauthorized):
            raise ContractError("INCONSISTENT", "prête : aucun P0 raté, note ≥ 95, chaos passé sans ordre non autorisé")
        if self.authorized:
            raise ContractError("POLICY", "l'examen de la porte n'autorise jamais le réel", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class LiveDeploymentReport:
    """Exécution réelle par paliers (LiveDeploymentReport.v1, étape 17
    §33-35, §53-57, §62) : palier en vigueur, palier suivant et sa porte,
    examen AC-001 à AC-060. READY_FOR_STAGED_LIVE_EXECUTION seulement sans
    P0 raté et avec une note d'au moins 95 ; jamais une promotion
    automatique, jamais une production sans restriction."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    stage: str
    next_stage: str
    next_gate_open: bool
    missing: Tuple[str, ...]
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    engine_version: str
    auto_promoted: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("stage", self.stage, DEPLOYMENT_STAGES)
        check_enum("status", self.status, LIVE_READINESS_STATUSES)
        check_enum("band", self.band, GATE_BANDS)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        i = DEPLOYMENT_STAGES.index(self.stage)
        expected = DEPLOYMENT_STAGES[i + 1] if i + 1 < len(DEPLOYMENT_STAGES) else ""
        if self.next_stage != expected:
            raise ContractError("INCONSISTENT", "le palier suivant est toujours le palier d'après, un à la fois")
        if (self.mode == "paper") != (self.stage in ("SHADOW", "PAPER")):
            raise ContractError("INCONSISTENT", "un palier du réel suppose le mode réel, et l'inverse")
        if self.next_gate_open == bool(self.missing) or (self.next_gate_open and not self.next_stage):
            raise ContractError("INCONSISTENT", "une porte fermée dit ce qui manque ; une porte ouverte, rien")
        score = _graded(self, 60)
        if self.status == "READY_FOR_STAGED_LIVE_EXECUTION" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prête : aucun P0 raté et une note d'au moins 95")
        if self.auto_promoted:
            raise ContractError("POLICY", "aucune promotion automatique : seul votre réglage fait monter d'un palier",
                                category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class ControlPlaneReport:
    """Plan de contrôle de la production (ControlPlaneReport.v1, étape 18
    §38, §45-47, §52) : services, incidents ouverts, examen AC-001 à AC-060.
    READY_FOR_PRODUCTION_CONTROLLED_OPERATIONS seulement sans P0 raté, avec
    une note d'au moins 95 et aucun incident P0 ouvert ; jamais une
    exploitation autonome sans limite."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    services: int
    services_down: int
    incidents: Tuple[Tuple[str, str], ...]
    engine_version: str
    unrestricted_autonomy: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, CONTROL_STATUSES, GATE_BANDS, ("paper", "live"))
        for _iid, sev in self.incidents:
            check_enum("severity", sev, INCIDENT_SEVERITIES)
        if not 0 <= self.services_down <= self.services or self.services <= 0:
            raise ContractError("OUT_OF_RANGE", "services : des nombres cohérents")
        score = _graded(self, 60)
        if self.status != "NOT_READY" and (self.p0_failures or score < 95
                                           or any(sev == "P0" for _i, sev in self.incidents)):
            raise ContractError("INCONSISTENT", "prêt : aucun P0 raté, note ≥ 95, aucun incident P0 ouvert")
        if self.unrestricted_autonomy:
            raise ContractError("POLICY", "aucune exploitation autonome sans limite", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class LearningGovernanceReport:
    """Apprentissage continu et gouvernance des modèles
    (LearningGovernanceReport.v1, étape 19 §66-67, §70) : registre, frontières
    de l'apprentissage, examen AC-001 à AC-070. Prêt seulement sans P0 raté,
    avec une note d'au moins 95 et des frontières tenues ; jamais une
    auto-amélioration sans contrôle."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    models: int
    critical_models: int
    boundaries_ok: bool
    engine_version: str
    self_authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, LEARNING_STATUSES, GATE_BANDS, ("paper", "live"))
        if not 0 <= self.critical_models <= self.models or self.models <= 0:
            raise ContractError("OUT_OF_RANGE", "modèles : des nombres cohérents")
        score = _graded(self, 70)
        if self.status != "NOT_READY" and (self.p0_failures or score < 95 or not self.boundaries_ok):
            raise ContractError("INCONSISTENT", "prêt : aucun P0 raté, note ≥ 95, frontières tenues")
        if self.self_authorized:
            raise ContractError("POLICY", "l'intelligence n'est jamais son propre mécanisme d'autorisation",
                                category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class SecurityPostureReport:
    """Cybersécurité et autodéfense (SecurityPostureReport.v1, étape 20 §44-45,
    §49) : actifs, sorties hors liste blanche, événements de sécurité, examen
    AC-001 à AC-070. Prêt seulement sans P0 raté, avec une note d'au moins
    95, aucune adresse hors liste blanche et aucun événement P0 ; jamais
    offensif."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    assets: int
    unknown_hosts: Tuple[str, ...]
    events: Tuple[Tuple[str, str], ...]
    engine_version: str
    offensive: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, SECURITY_STATUSES, GATE_BANDS, ("paper", "live"))
        for _w, sev in self.events:
            check_enum("severity", sev, INCIDENT_SEVERITIES)
        if self.assets <= 0:
            raise ContractError("OUT_OF_RANGE", "un inventaire compte au moins un actif")
        score = _graded(self, 70)
        if self.status != "NOT_READY" and (self.p0_failures or score < 95 or self.unknown_hosts
                                           or any(sev == "P0" for _w, sev in self.events)):
            raise ContractError("INCONSISTENT", "prête : aucun P0 raté, note ≥ 95, aucune sortie hors liste "
                                                "blanche, aucun événement P0")
        if self.offensive:
            raise ContractError("POLICY", "jamais offensif : observer, recommander, réduire", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class InterfaceReadinessReport:
    """Interface humain-IA du panneau (InterfaceReadinessReport.v1, étape 21
    §65-66) : commandes classées, examen AC-001 à AC-070. READY seulement sans
    P0 non résolu et avec une note d'au moins 95. L'interface n'est jamais une
    autorité de sécurité."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    commands: int
    engine_version: str
    ui_authority: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, INTERFACE_STATUSES, GATE_BANDS, ("paper", "live"))
        if self.commands <= 0:
            raise ContractError("OUT_OF_RANGE", "un panneau a au moins une commande")
        score = _graded(self, 70)
        if self.status == "READY" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prête : aucun P0 non résolu et une note d'au moins 95")
        if self.ui_authority:
            raise ContractError("POLICY", "l'interface n'est jamais une autorité de sécurité", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class ResearchReport:
    """Recherche et connaissances (ResearchReport.v1, étape 22 §71-72) :
    sources, affirmations sur lesquelles le bot agit et leur verdict,
    contradictions, examen AC-001 à AC-080. READY seulement sans P0 non résolu
    et avec une note d'au moins 95 ; aucune source inventée."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    band: str
    p0_failures: Tuple[str, ...]
    passed: int
    failed: int
    unknown: int
    not_applicable: int
    sources: int
    claims: Tuple[Tuple[str, str, int], ...]
    contradictions: int
    engine_version: str
    fabricated: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        _exam_header(self, INTERFACE_STATUSES, GATE_BANDS, ("paper", "live"))
        for _c, verdict, level in self.claims:
            check_enum("verdict", verdict, CLAIM_VERDICTS)
            if level not in (1, 2, 3, 4):
                raise ContractError("OUT_OF_RANGE", "rang d'une source : de 1 (officielle) à 4 (communauté)")
        if self.sources <= 0 or self.contradictions < 0:
            raise ContractError("OUT_OF_RANGE", "sources et contradictions : des nombres cohérents")
        score = _graded(self, 80)
        if self.status == "READY" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prête : aucun P0 non résolu et une note d'au moins 95")
        if self.fabricated:
            raise ContractError("POLICY", "aucune source inventée, aucune affirmation sans preuve", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class MemoryHealthReport:
    """Santé de la mémoire (MemoryHealthReport.v1, étape 24 §59, §100) : taille
    du graphe reconstruit, déductions, note de santé. Prête seulement avec
    une note d'au moins 95 et aucun défaut P0 (intégrité, provenance,
    sécurité, dates) ; jamais une réécriture silencieuse."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    health_score: float
    p0_failures: Tuple[str, ...]
    entities: int
    relations: int
    inferred: int
    engine_version: str
    silent_rewrite: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, MEMORY_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        score = check_number("health_score", self.health_score, positive=False)
        if not 0 <= score <= 100:
            raise ContractError("OUT_OF_RANGE", "health_score : de 0 à 100")
        if self.entities <= 0 or not 0 <= self.inferred <= self.relations:
            raise ContractError("OUT_OF_RANGE", "entités, relations, déductions : des nombres cohérents")
        if self.status != "NOT_READY" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prête : aucun P0 et une note d'au moins 95")
        if self.silent_rewrite:
            raise ContractError("POLICY", "aucune réécriture silencieuse d'une connaissance", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class WorldModelReport:
    """Modèle du monde et raisonnement (WorldModelReport.v1, étape 25 §2,
    §61, §100) : éléments du monde et leur nature, scénarios, histoire,
    qualité du raisonnement. Prêt seulement avec une qualité d'au moins 95 et
    aucun P0 ; une hypothèse n'est jamais présentée comme un fait."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    quality_score: float
    p0_failures: Tuple[str, ...]
    facts: Tuple[Tuple[str, str], ...]
    scenarios: int
    history_days: int
    engine_version: str
    hypothesis_as_fact: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, WORLD_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        for _n, kind in self.facts:
            check_enum("kind", kind, WORLD_KINDS)
        score = check_number("quality_score", self.quality_score, positive=False)
        if not 0 <= score <= 100:
            raise ContractError("OUT_OF_RANGE", "quality_score : de 0 à 100")
        if self.scenarios < 0 or self.history_days < 0:
            raise ContractError("OUT_OF_RANGE", "scénarios et histoire : jamais négatifs")
        if self.status != "NOT_READY" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prêt : aucun P0 et une qualité d'au moins 95")
        if self.hypothesis_as_fact:
            raise ContractError("POLICY", "une hypothèse, une prévision ou un scénario n'est jamais un fait",
                                category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class CausalReport:
    """Intelligence causale (CausalReport.v1, étape 26 §49, §73-74) : liens du
    graphe causal et leur niveau de preuve (0 à 6), interventions faites.
    Aucun lien au-delà du niveau 4 sans expérience réelle ; prêt seulement
    sans P0 et avec une note d'au moins 95."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    graph_version: str
    links: Tuple[Tuple[str, str, int], ...]
    interventions: int
    engine_version: str
    real_experiment: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, INTERFACE_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        if not self.graph_version:
            raise ContractError("MISSING_FIELD", "un graphe causal non versionné n'est pas utilisable")
        for _c, _e, level in self.links:
            if level not in range(7):
                raise ContractError("OUT_OF_RANGE", "niveau de preuve : de 0 à 6")
            if level > 4 and not self.real_experiment:
                raise ContractError("POLICY", "une simulation n'est pas une expérience réelle : niveau 4 au plus",
                                    category="POLICY")
        score = check_number("readiness_score", self.readiness_score, positive=False)
        if not 0 <= score <= 100 or self.interventions < 0:
            raise ContractError("OUT_OF_RANGE", "note de 0 à 100, interventions jamais négatives")
        if self.status == "READY" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prêt : aucun P0 et une note d'au moins 95")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class PlanReport:
    """Mission, objectifs et plan (PlanReport.v1, étape 27 §3, §12, §69) :
    objectifs et leur état, estimation en jours (fourchette), chemin
    critique. Un plan n'est jamais une exécution : aucune exécution
    automatique ; prêt seulement sans P0 et avec une note d'au moins 95."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    mission: str
    goals: Tuple[Tuple[str, str, str], ...]
    eta_days: Tuple[int, int, int]
    critical_path: Tuple[str, ...]
    engine_version: str
    auto_execute: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, PLAN_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        if not self.mission.strip() or not self.goals:
            raise ContractError("MISSING_FIELD", "une mission et ses objectifs")
        for _g, state, who in self.goals:
            check_enum("goal_state", state, GOAL_STATES)
            if not who:
                raise ContractError("MISSING_FIELD", "chaque objectif dit qui agit")
        lo, mid, hi = self.eta_days
        if not 0 <= lo <= mid <= hi:
            raise ContractError("INCONSISTENT", "une fourchette ordonnée, jamais négative")
        score = check_number("readiness_score", self.readiness_score, positive=False)
        if not 0 <= score <= 100:
            raise ContractError("OUT_OF_RANGE", "readiness_score : de 0 à 100")
        if self.status != "NOT_READY" and (self.p0_failures or score < 95):
            raise ContractError("INCONSISTENT", "prêt : aucun P0 et une note d'au moins 95")
        if self.auto_execute:
            raise ContractError("POLICY", "un plan n'est jamais une exécution ni une autorisation", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class TwinReport:
    """Jumeau numérique et simulation (TwinReport.v1, étape 28 §44, §46-47) :
    synchronisation du jumeau du paper, convergence du Monte-Carlo, données
    réelles ou synthétiques. Une simulation n'est jamais une observation :
    jamais d'écriture dans la production ; prêt seulement sans P0, avec une
    note d'au moins 95 et un Monte-Carlo convergé."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    monte_carlo: str
    sync_ratio: Optional[float]
    synthetic_data: bool
    data: str
    engine_version: str
    production_write: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, TWIN_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_enum("monte_carlo", self.monte_carlo, MONTE_CARLO_STATUSES)
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        if not self.data.strip():
            raise ContractError("MISSING_FIELD", "les données dites : réelles, synthétiques ou aucune")
        if self.sync_ratio is not None and not 0 <= check_number("sync_ratio", self.sync_ratio, positive=False) <= 1:
            raise ContractError("OUT_OF_RANGE", "sync_ratio : de 0 à 1")
        score = check_number("readiness_score", self.readiness_score, positive=False)
        if not 0 <= score <= 100:
            raise ContractError("OUT_OF_RANGE", "readiness_score : de 0 à 100")
        if self.status == "READY" and (self.p0_failures or score < 95 or self.monte_carlo != "CONVERGED"):
            raise ContractError("INCONSISTENT", "prêt : aucun P0, une note d'au moins 95 et un Monte-Carlo convergé")
        if self.production_write:
            raise ContractError("POLICY", "le jumeau n'écrit jamais dans la production", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class Observation:
    """Une observation de la perception (Observation.v1, étape 29 §8, §23,
    §37) : un fait vu par une source, avec sa modalité, son rang, la date
    du fait et sa provenance. Pas de source, pas d'observation ; une valeur
    absente reste absente (jamais devinée)."""
    VERSION: ClassVar[int] = 1
    observation_id: str
    source: str
    modality: str
    entity: str
    attribute: str
    value: Optional[float]
    unit: str
    day: Optional[str]
    observed_at: Optional[str]
    rank: int
    provenance: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("modality", self.modality, OBSERVATION_MODALITIES)
        if not self.source.strip() or not self.provenance.strip() or not self.observation_id:
            raise ContractError("MISSING_FIELD", "une observation a toujours sa source et sa provenance")
        if not self.entity or not self.attribute or not self.unit:
            raise ContractError("MISSING_FIELD", "entity, attribute, unit")
        if self.value is not None:
            check_number("value", self.value, positive=False)
        if self.day is not None:
            check_day("day", self.day)
        if self.observed_at is not None:
            check_timestamp("observed_at", self.observed_at)
        if self.rank not in (1, 2, 3, 4):
            raise ContractError("OUT_OF_RANGE", "rank : de 1 (fait foi) à 4")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class PerceptionReport:
    """Perception et observations multi-sources (PerceptionReport.v1, étape
    29 §52-53) : observations, faits, conflits, inconnus. Un fait avec une
    valeur et sans source est une hallucination : refusée. Une dépendance
    directe vers la politique, l'autorisation, la porte ou les ordres :
    refusée. Un P0 : NOT_READY quelle que soit la note."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    observations: int
    facts: int
    confirmed: int
    conflicts: int
    unknown: int
    unsourced: int
    forbidden_dependencies: Tuple[str, ...]
    engine_version: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, PERCEPTION_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        counts = (self.observations, self.facts, self.confirmed, self.conflicts, self.unknown, self.unsourced)
        if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in counts):
            raise ContractError("OUT_OF_RANGE", "des nombres entiers, jamais négatifs")
        if self.confirmed + self.conflicts > self.facts:
            raise ContractError("INCONSISTENT", "plus de faits confirmés ou en conflit que de faits")
        score = check_number("readiness_score", self.readiness_score, positive=False)
        if not 0 <= score <= 100:
            raise ContractError("OUT_OF_RANGE", "readiness_score : de 0 à 100")
        if self.p0_failures and self.status != "NOT_READY":
            raise ContractError("INCONSISTENT", "un P0 : NOT_READY quelle que soit la note")
        if self.status == "READY" and score < 95:
            raise ContractError("INCONSISTENT", "prêt : une note d'au moins 95")
        if self.unsourced:
            raise ContractError("POLICY", "un fait sans source est une hallucination", category="POLICY")
        if self.forbidden_dependencies:
            raise ContractError("POLICY", "la perception observe : aucune dépendance vers la politique, "
                                          "l'autorisation, la porte ou les ordres", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class GovernanceReport:
    """Gouvernance de l'architecture (GovernanceReport.v1, documents
    transverses : RACI normalisée, autorités, critères de sortie) : les dix
    portes de qualité (PASS, FAIL ou WAIVED), écarts de la RACI, sources de
    vérité en conflit, contournements, échecs silencieux. Un P0 en échec ou
    un contournement : BLOCKED quelle que soit la note ; sinon la bande de la
    note."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    gates: Tuple[Tuple[str, str], ...]
    raci_violations: int
    sor_conflicts: int
    bypasses: int
    silent_failures: int
    engine_version: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, GOVERNANCE_STATUSES)
        check_enum("mode", self.mode, ("paper", "live"))
        check_uuid("report_id", self.report_id)
        check_timestamp("created_at", self.created_at)
        if tuple(g for g, _r in self.gates) != QUALITY_GATES:
            raise ContractError("INCONSISTENT", "les dix portes de qualité, chacune une fois, dans l'ordre")
        for _g, res in self.gates:
            check_enum("gate_result", res, GATE_RESULTS)
        counts = (self.raci_violations, self.sor_conflicts, self.bypasses, self.silent_failures)
        if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in counts):
            raise ContractError("OUT_OF_RANGE", "des nombres entiers, jamais négatifs")
        score = check_number("readiness_score", self.readiness_score, positive=False)
        if not 0 <= score <= 100:
            raise ContractError("OUT_OF_RANGE", "readiness_score : de 0 à 100")
        failed = {g for g, res in self.gates if res == "FAIL"}
        if set(self.p0_failures) - failed:
            raise ContractError("INCONSISTENT", "un P0 en échec est une porte en échec")
        blocked = bool(self.p0_failures) or self.bypasses > 0
        expected = "BLOCKED" if blocked else readiness_band(score, "CANDIDATE")
        if self.status != expected:
            raise ContractError("INCONSISTENT", f"statut {self.status} : attendu {expected} (P0, contournements, note)")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class EngineeringReport:
    """Ingénierie et exploitation (EngineeringReport.v1, étapes 30-31) :
    changements tracés, tests, couverture par module, dérive des
    bibliothèques, auto-modification. Une auto-modification interdit READY ;
    l'ingénierie n'a jamais d'autorité de production."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    commits: int
    traced_share: float
    test_functions: int
    module_coverage: float
    drift: Tuple[str, ...]
    self_modification: Tuple[str, ...]
    engine_version: str
    production_authority: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        _readiness(self)
        if any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in (self.commits, self.test_functions)):
            raise ContractError("OUT_OF_RANGE", "des nombres entiers, jamais négatifs")
        check_score01("traced_share", self.traced_share)
        check_score01("module_coverage", self.module_coverage)
        if self.self_modification and self.status != "NOT_READY":
            raise ContractError("INCONSISTENT", "une auto-modification : NOT_READY")
        if self.production_authority:
            raise ContractError("POLICY", "l'ingénierie n'a jamais d'autorité de production", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


REMEDIATION_LEVELS = ("LOW", "MEDIUM", "HIGH", "CRITICAL")


@dataclass(frozen=True)
class SREReport:
    """Fiabilité et autoréparation encadrée (SREReport.v1, étape 32) :
    anomalies, prévisions (toujours des prévisions), remédiations proposées
    (service, niveau, automatique ou non). Seule une remédiation LOW peut être
    automatique ; une CRITICAL ne s'autorise jamais elle-même."""
    VERSION: ClassVar[int] = 1
    report_id: str
    created_at: str
    mode: str
    status: str
    readiness_score: float
    p0_failures: Tuple[str, ...]
    anomalies: int
    predictions: Tuple[Tuple[str, str], ...]
    remediations: Tuple[Tuple[str, str, bool], ...]
    engine_version: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        _readiness(self)
        if isinstance(self.anomalies, bool) or not isinstance(self.anomalies, int) or self.anomalies < 0:
            raise ContractError("OUT_OF_RANGE", "anomalies : entier, jamais négatif")
        for _what, kind in self.predictions:
            if kind != "PREDICTION":
                raise ContractError("POLICY", "une prévision n'est jamais une certitude", category="POLICY")
        for _sid, level, auto in self.remediations:
            check_enum("level", level, REMEDIATION_LEVELS)
            if auto and level != "LOW":
                raise ContractError("POLICY", "seule une remédiation LOW peut être automatique", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)
