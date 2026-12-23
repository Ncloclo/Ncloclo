"""Contrats de l'analyse des marchés et de la stratégie : instrument, mesure,
prévision, scénarios, signal, analyse, décision de la règle, rejeu, mesure
quantitative, allocation, et les règles d'une bougie.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, ClassVar, Dict, Optional, Tuple

from .contrats_base import (
    SEMVER,
    Confidence,
    ContractError,
    as_plain,
    check_count,
    check_day,
    check_enum,
    check_number,
    check_score01,
    check_timestamp,
    check_uuid,
    check_version,
)

NO_TRADE_REASONS = ("MODEL_DISAGREEMENT", "INSUFFICIENT_DATA", "HIGH_RISK", "STALE_DATA", "LOW_CONFIDENCE",
                    "POLICY_BLOCK", "MARKET_UNCERTAINTY")

ASSET_CLASSES = ("EQUITY", "ETF", "BOND", "INDEX", "FX", "COMMODITY", "CRYPTO", "RATE", "DERIVATIVE")

INSTRUMENT_STATUSES = ("TRADING", "VETO", "DELISTED", "NO_DATA")

SIGNAL_DIRECTIONS = ("LONG", "SHORT", "NEUTRAL")

SIGNAL_TYPES = ("TREND", "MOMENTUM", "MEAN_REVERSION", "BREAKOUT", "VALUE", "QUALITY", "GROWTH", "MACRO", "EVENT",
                "SENTIMENT", "VOLATILITY", "STATISTICAL_ARBITRAGE")

HORIZONS = ("INTRADAY", "SHORT_TERM", "MEDIUM_TERM", "LONG_TERM")

SIGNAL_STATUSES = ("CANDIDATE", "VALIDATED", "REJECTED", "EXPIRED")

ANALYSIS_RECOMMENDATIONS = ("BUY_SIGNAL", "WATCH", "NO_TRADE")

SCENARIO_NAMES = ("EXTREME", "STRESS", "BEAR", "BASE", "BULL")

INSTRUMENT_RE = re.compile(r"^[a-z]+:[a-z]+:[A-Z0-9]+-[A-Z0-9]+$")

# Étape 9 (moteur de stratégie) : raisons précises de la règle, décisions et états.
STRATEGY_REASONS = ("NO_BREAKOUT", "NO_MOMENTUM", "SHORT_HISTORY", "LOW_LIQUIDITY", "NO_VOLATILITY",
                    "REGIME_BLOCK", "DATA_INVALID")

STRATEGY_DECISIONS = ("TRADE_CANDIDATE", "NO_TRADE", "HOLD", "EXIT")

STRATEGY_STATES = ("STRATEGY_READY", "NO_TRADE", "STRATEGY_BLOCKED", "IN_POSITION")

# Étape 10 (moteur de backtest) : verdicts, préparation au moteur de risque, limite obligatoire.
BACKTEST_STATUSES = ("VALID", "VALID_WITH_WARNINGS", "INVALID", "REJECTED")

BACKTEST_READINESS = ("READY_FOR_RISK", "RESEARCH_ONLY", "REJECTED")

NO_GUARANTEE = "Un backtest n'est pas une garantie de performance future."

QUANT_STATUSES = ("VALIDATED", "VALIDATED_WITH_WARNINGS", "INVALID")

PAST_NOT_PROMISE = "Une mesure du passé n'est ni une certitude ni une promesse."

PORTFOLIO_DECISIONS = ("HOLD", "REVIEW", "NO_ALLOCATE")

REBALANCE_DECISIONS = ("NO_REBALANCE", "REBALANCE_PROPOSED")


def _opt01(name: str, v: Any) -> Optional[float]:
    return None if v is None else check_score01(name, v)


@dataclass(frozen=True)
class Instrument:
    """Un instrument du référentiel (Instrument.v1, §8 de l'étape 7)."""
    instrument_id: str
    symbol: str
    base: str
    quote: str
    exchange: str
    asset_class: str
    currency: str
    timezone: str
    calendar: str
    listing_date: Optional[str]
    status: str
    tick_size: Optional[float] = None
    lot_step: Optional[float] = None
    min_notional: Optional[float] = None

    def __post_init__(self) -> None:
        if not INSTRUMENT_RE.match(self.instrument_id or ""):
            raise ContractError("INVALID_FIELD", f"instrument_id : place:marché:BASE-DEVISE attendu ({self.instrument_id!r})")
        check_enum("asset_class", self.asset_class, ASSET_CLASSES)
        check_enum("status", self.status, INSTRUMENT_STATUSES)
        if self.listing_date is not None:
            check_day("listing_date", self.listing_date)
        for name in ("tick_size", "lot_step", "min_notional"):
            if getattr(self, name) is not None:
                check_number(name, getattr(self, name))


@dataclass(frozen=True)
class Feature:
    """Un indicateur du magasin (Feature.v1, §21 de l'étape 7, §42 des
    contrats) : valeur (None : non mesurable, jamais 0), version, fin des
    données qui l'ont produit."""
    instrument_id: str
    day: str
    name: str
    value: Optional[float]
    version: str
    data_cutoff_at: str

    def __post_init__(self) -> None:
        check_day("day", self.day)
        if not re.fullmatch(r"[a-z0-9_]+", self.name or ""):
            raise ContractError("INVALID_FIELD", f"name : nom d'indicateur attendu ({self.name!r})")
        if self.value is not None:
            object.__setattr__(self, "value", check_number("value", self.value, positive=False))
        if not SEMVER.match(self.version):
            raise ContractError("INVALID_VERSION", f"version MAJEUR.MINEUR.CORRECTIF attendue ({self.version!r})")
        check_timestamp("data_cutoff_at", self.data_cutoff_at)
        end = datetime.fromisoformat(self.day).replace(tzinfo=timezone.utc) + timedelta(days=1)
        if datetime.fromisoformat(self.data_cutoff_at.replace("Z", "+00:00")) > end:
            raise ContractError("LOOK_AHEAD", f"{self.name} du {self.day} : données jusqu'au {self.data_cutoff_at}, "
                                              "après la bougie (regard vers le futur)")


@dataclass(frozen=True)
class Forecast:
    """Prévision de fréquence (Forecast.v1, §29) : probabilités observées
    dans un passé comparable, intervalle, nombre de cas ; jamais un prix."""
    instrument_id: str
    day: str
    horizon_days: int
    p_up: float
    p_target: float
    target: float
    p_drawdown20: float
    expected_return: float
    q10: float
    q90: float
    ci_low: float
    ci_high: float
    cases: int
    version: str

    def __post_init__(self) -> None:
        check_day("day", self.day)
        if not isinstance(self.horizon_days, int) or self.horizon_days <= 0:
            raise ContractError("OUT_OF_RANGE", "horizon_days : entier positif attendu")
        for name in ("p_up", "p_target", "p_drawdown20", "ci_low", "ci_high"):
            object.__setattr__(self, name, check_score01(name, getattr(self, name)))
        if not self.ci_low <= self.p_up <= self.ci_high:
            raise ContractError("INCONSISTENT", "la probabilité doit être dans son intervalle")
        if self.q10 > self.q90:
            raise ContractError("INCONSISTENT", "intervalle de rendement inversé")
        check_count("cases", self.cases)


@dataclass(frozen=True)
class Scenario:
    """Un scénario (Scenario.v1, §28)."""
    name: str
    probability: float
    cases: int
    expected_return: Optional[float]
    expected_volatility: Optional[float]
    expected_drawdown: Optional[float]
    invalidating: str

    def __post_init__(self) -> None:
        check_enum("name", self.name, SCENARIO_NAMES)
        object.__setattr__(self, "probability", check_score01("probability", self.probability))
        check_count("cases", self.cases)


@dataclass(frozen=True)
class ScenarioSet:
    """Les scénarios d'un instrument : leurs probabilités font 1 (contrôlé)."""
    instrument_id: str
    day: str
    horizon_days: int
    scenarios: Tuple[Scenario, ...]
    cases: int
    version: str

    def __post_init__(self) -> None:
        check_day("day", self.day)
        if sorted(s.name for s in self.scenarios) != sorted(SCENARIO_NAMES):
            raise ContractError("INCONSISTENT", "chaque scénario une fois : " + ", ".join(SCENARIO_NAMES))
        if abs(sum(s.probability for s in self.scenarios) - 1) > 1e-6:
            raise ContractError("PROBABILITIES", "la somme des probabilités des scénarios doit faire 1")
        if sum(s.cases for s in self.scenarios) != self.cases:
            raise ContractError("INCONSISTENT", "les cas des scénarios doivent faire le total")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class FinancialSignal:
    """Signal financier (FinancialSignal.v1, §32 des contrats, §23 de l'étape
    7) : candidat seulement ; rendement attendu None tant qu'il n'est pas
    mesuré ; un signal n'est jamais une autorisation."""
    signal_id: str
    instrument_id: str
    direction: str
    signal_type: str
    strength: float
    confidence: Optional[Confidence]
    horizon: str
    entry_condition: str
    exit_condition: str
    expected_return: Optional[float]
    expected_risk: Optional[float]
    source_features: Tuple[str, ...]
    model_version: str
    status: str
    day: str

    def __post_init__(self) -> None:
        check_enum("direction", self.direction, SIGNAL_DIRECTIONS)
        check_enum("signal_type", self.signal_type, SIGNAL_TYPES)
        check_enum("horizon", self.horizon, HORIZONS)
        check_enum("status", self.status, SIGNAL_STATUSES)
        object.__setattr__(self, "strength", check_score01("strength", self.strength))
        object.__setattr__(self, "expected_risk", _opt01("expected_risk", self.expected_risk))
        check_day("day", self.day)

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class FinancialAnalysis:
    """Analyse d'une crypto (FinancialAnalysis.v1, §60 et §37 de l'étape 7) :
    recommandation, raisons de ne pas acheter (codes du contrat NO_TRADE),
    classement indicatif, confiances séparées, détails, preuves, risques,
    contradictions, conditions d'invalidation. Jamais une autorisation."""
    instrument_id: str
    day: str
    recommendation: str
    reasons: Tuple[str, ...]
    reason_texts: Tuple[str, ...]
    opportunity: Optional[float]
    confidence: Dict[str, Any]
    details: Dict[str, Any]
    evidence: Tuple[str, ...]
    risks: Tuple[str, ...]
    contradictions: Tuple[str, ...]
    invalidating: Tuple[str, ...]
    authorized: bool = False

    def __post_init__(self) -> None:
        check_enum("recommendation", self.recommendation, ANALYSIS_RECOMMENDATIONS)
        for r in self.reasons:
            check_enum("reasons", r, NO_TRADE_REASONS)
        hard = [r for r in self.reasons if r != "LOW_CONFIDENCE"]
        if self.recommendation == "NO_TRADE" and not hard:
            raise ContractError("INCONSISTENT", "« pas de trade » dit toujours pourquoi")
        if self.recommendation == "BUY_SIGNAL" and self.reasons:
            raise ContractError("INCONSISTENT", "un signal d'achat ne peut avoir de raison de s'abstenir")
        if len(self.reasons) != len(self.reason_texts):
            raise ContractError("INCONSISTENT", "chaque raison a son explication")
        object.__setattr__(self, "opportunity", _opt01("opportunity", self.opportunity))
        if self.authorized:
            raise ContractError("POLICY", "une analyse n'est jamais une autorisation", category="POLICY")
        check_day("day", self.day)

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class StrategyDecision:
    """Décision de la règle pour une crypto (StrategyDecision.v1, étape 9
    §39) : candidate, « pas de trade » avec ses raisons, position tenue ou
    sortie due ; chaque condition avec son résultat et ses valeurs.
    Probabilité et rendement attendu absents : la règle n'en estime pas.
    Jamais une autorisation : la porte d'exécution décide."""
    VERSION: ClassVar[int] = 1
    strategy_id: str
    strategy_version: str
    instrument_id: str
    day: str
    regime: str
    direction: str
    entry_condition: bool
    exit_condition: bool
    conditions: Tuple[Tuple[str, bool, str], ...]
    signal: Optional[float]
    expected_cost: float
    position_size: Optional[float]
    stop_loss: Optional[float]
    status: str
    decision: str
    reasons: Tuple[str, ...] = ()
    reason_texts: Tuple[str, ...] = ()
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("regime", self.regime, ("BULL", "BEAR"))
        check_enum("direction", self.direction, SIGNAL_DIRECTIONS)
        check_enum("status", self.status, STRATEGY_STATES)
        check_enum("decision", self.decision, STRATEGY_DECISIONS)
        for r in self.reasons:
            check_enum("reasons", r, STRATEGY_REASONS)
        check_day("day", self.day)
        if not INSTRUMENT_RE.match(self.instrument_id):
            raise ContractError("INVALID_FIELD", f"instrument_id : {self.instrument_id!r}")
        if self.authorized:
            raise ContractError("POLICY", "une décision de stratégie n'est jamais une autorisation",
                                category="POLICY")
        if len(self.reasons) != len(self.reason_texts):
            raise ContractError("INCONSISTENT", "chaque raison a son explication")
        if self.decision == "TRADE_CANDIDATE" and (self.reasons or not self.entry_condition):
            raise ContractError("INCONSISTENT", "une candidate remplit toutes les conditions")
        if self.decision == "NO_TRADE" and not self.reasons:
            raise ContractError("INCONSISTENT", "« pas de trade » dit toujours pourquoi")
        if (self.decision in ("HOLD", "EXIT")) != (self.status == "IN_POSITION"):
            raise ContractError("INCONSISTENT", "tenir ou vendre concerne une position détenue")
        check_number("expected_cost", self.expected_cost, positive=False)
        if self.expected_cost < 0:
            raise ContractError("OUT_OF_RANGE", "expected_cost : un coût n'est jamais négatif")
        object.__setattr__(self, "position_size", _opt01("position_size", self.position_size))

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class BacktestResult:
    """Résultat validé d'un backtest (BacktestResult.v1, étape 10 §54 et
    §77) : verdict, préparation au moteur de risque, empreintes des données,
    de la configuration et du résultat, mesures, note de qualité, réserves,
    raisons de rejet et limites, dont toujours « pas une garantie »."""
    VERSION: ClassVar[int] = 1
    run_id: str
    status: str
    readiness: str
    strategy_id: str
    strategy_version: str
    dataset_hash: str
    config_hash: str
    result_hash: str
    periods: Tuple[Tuple[str, str], ...]
    metrics: Dict[str, Any]
    quality_score: float
    warnings: Tuple[str, ...]
    rejection_reasons: Tuple[str, ...]
    limitations: Tuple[str, ...]
    created_at: str
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, BACKTEST_STATUSES)
        check_enum("readiness", self.readiness, BACKTEST_READINESS)
        check_uuid("run_id", self.run_id)
        check_timestamp("created_at", self.created_at)
        object.__setattr__(self, "quality_score", check_score01("quality_score", self.quality_score))
        for name in ("dataset_hash", "config_hash", "result_hash"):
            if not getattr(self, name):
                raise ContractError("INVALID_FIELD", f"{name} : empreinte requise (reproductibilité)")
        for a, b in self.periods:
            check_day("periods", a)
            check_day("periods", b)
        if self.status == "REJECTED" and not self.rejection_reasons:
            raise ContractError("INCONSISTENT", "un rejet dit toujours pourquoi")
        if self.readiness == "READY_FOR_RISK" and (self.status not in ("VALID", "VALID_WITH_WARNINGS")
                                                   or self.rejection_reasons):
            raise ContractError("INCONSISTENT", "seul un backtest valide est prêt pour le moteur de risque")
        if NO_GUARANTEE not in self.limitations:
            raise ContractError("POLICY", "les limites disent toujours qu'un backtest n'est pas une garantie",
                                category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class QuantResult:
    """Résultat du laboratoire quantitatif (QuantResult.v1, étape 8 §89) :
    état, empreintes des données, du code et du résultat, graine, cryptos
    étudiées, conclusions tirées des chiffres, réserves et limites (dont
    toujours « une mesure du passé n'est pas une promesse »). Jamais un
    signal d'achat ni une autorisation."""
    VERSION: ClassVar[int] = 1
    run_id: str
    status: str
    engine_version: str
    dataset_hash: str
    code_hash: str
    result_hash: str
    seed: int
    assets: Tuple[str, ...]
    findings: Tuple[str, ...]
    warnings: Tuple[str, ...]
    limitations: Tuple[str, ...]
    created_at: str
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("status", self.status, QUANT_STATUSES)
        check_uuid("run_id", self.run_id)
        check_timestamp("created_at", self.created_at)
        for name in ("dataset_hash", "code_hash", "result_hash"):
            if not getattr(self, name):
                raise ContractError("INVALID_FIELD", f"{name} : empreinte requise (reproductibilité)")
        if "btc" not in self.assets:
            raise ContractError("INVALID_FIELD", "BTC est requis (facteur de marché, régime)")
        if self.status == "VALIDATED" and self.warnings:
            raise ContractError("INCONSISTENT", "un résultat avec réserves n'est pas « validé » sans réserve")
        if PAST_NOT_PROMISE not in self.limitations:
            raise ContractError("POLICY", "les limites disent toujours qu'une mesure du passé n'est pas une promesse",
                                category="POLICY")
        if self.authorized:
            raise ContractError("POLICY", "une mesure quantitative n'est jamais une autorisation", category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


@dataclass(frozen=True)
class PortfolioDecision:
    """Décision du moteur de portefeuille (PortfolioDecision.v1, étape 12
    §61) : dans les contraintes (HOLD), à regarder (REVIEW, avec les
    contraintes dépassées) ou aucune position (NO_ALLOCATE) ; exposition,
    liquidités, concentration, risque engagé ; rééquilibrage proposé ou non.
    Consultative : jamais un ordre ni une autorisation."""
    VERSION: ClassVar[int] = 1
    decision_id: str
    day: str
    decision: str
    engine_version: str
    positions: int
    exposure: float
    cash_share: float
    hhi: float
    risk_used: float
    violations: Tuple[str, ...]
    rebalance: str
    created_at: str
    authorized: bool = False
    version: int = 1

    def __post_init__(self) -> None:
        check_version(self, self.VERSION)
        check_enum("decision", self.decision, PORTFOLIO_DECISIONS)
        check_enum("rebalance", self.rebalance, REBALANCE_DECISIONS)
        check_uuid("decision_id", self.decision_id)
        check_day("day", self.day)
        check_timestamp("created_at", self.created_at)
        if not isinstance(self.positions, int) or self.positions < 0:
            raise ContractError("OUT_OF_RANGE", "positions : entier positif ou nul")
        for name in ("exposure", "cash_share", "hhi"):
            object.__setattr__(self, name, check_score01(name, getattr(self, name)))
        if self.risk_used < 0:
            raise ContractError("OUT_OF_RANGE", "risk_used : jamais négatif")
        if (self.decision == "REVIEW") != bool(self.violations):
            raise ContractError("INCONSISTENT", "« à regarder » dit toujours pourquoi, et seulement alors")
        if (self.decision == "NO_ALLOCATE") != (self.positions == 0):
            raise ContractError("INCONSISTENT", "« aucune position » va avec zéro position")
        if self.authorized:
            raise ContractError("POLICY", "une décision de portefeuille n'est jamais une autorisation",
                                category="POLICY")

    def as_dict(self) -> Dict[str, Any]:
        return as_plain(self)


def ohlcv_violations(rows: Any) -> int:
    """Bougies incohérentes (§41) : plus haut sous l'ouverture, la clôture
    ou le plus bas ; plus bas au-dessus ; volume négatif. Une bougie
    incomplète (valeur absente) n'est pas comptée ici : elle est « inconnue »,
    pas « fausse » (la qualité des données la compte à part)."""
    o, h, low, c, v = (rows[k].astype(float) for k in ("open", "high", "low", "close", "volume"))
    known = o.notna() & h.notna() & low.notna() & c.notna()
    bad = known & ((h < o) | (h < c) | (h < low) | (low > o) | (low > c))
    return int(bad.sum() + (v < 0).sum())
