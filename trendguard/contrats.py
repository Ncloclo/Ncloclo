"""
Contrats entre les modules du bot (prompt maître, étape 2 ; docs/CONTRATS.md).

Chaque échange important a un contrat écrit : qui le produit, qui le
consomme, ce qui entre et ce qui sort, les erreurs possibles, les droits, le
délai, les nouveaux essais, l'unicité (idempotence) et la trace laissée
(audit). Le registre ci-dessous est la référence : docs/CONTRATS.md en est
tiré, et un test vérifie que les deux restent identiques ; un contrat changé
oblige donc à relire sa documentation et ses tests.

Les contrats du chemin d'achat (intention d'ordre, contrôle du risque,
autorisation, mode sûr) ont en plus des données vérifiées à la création :
une valeur absente, du mauvais type, hors limites ou d'une autre version est
refusée (ContractError), jamais corrigée en silence.

Ici : le registre, le validateur et le document. Les données vérifiées sont
rangées par domaine : contrats_base.py (erreur, vérifications, enveloppe),
contrats_ordres.py (chemin d'un achat), contrats_ia.py (modèles),
contrats_analyse.py (marchés, règle, rejeu), contrats_rapports.py (examens).
"""

from __future__ import annotations

from dataclasses import MISSING, dataclass, field, fields
from typing import Any, Dict, List, Optional, Tuple

from .contrats_analyse import (
    BacktestResult,
    Feature,
    FinancialSignal,
    Forecast,
    Instrument,
    PortfolioDecision,
    QuantResult,
    Scenario,
    StrategyDecision,
)
from .contrats_base import (
    CLASSIFICATIONS,
    ERROR_CATEGORIES,
    SEMVER,
    Confidence,
    ContractError,
    Envelope,
    Money,
    Provenance,
    Uncertainty,
    ValidationResult,
    check_enum,
)
from .contrats_ia import LLMExecution, ModelCard, ModelConsensus, ModelDisagreement
from .contrats_ordres import (
    AuthorizationDecision,
    ExecutionAuthorization,
    FinalValidationResult,
    OrderIntent,
    PolicyDecision,
    RiskAssessment,
    RiskDecision,
    SafeModeState,
)
from .contrats_rapports import (
    CausalReport,
    ControlPlaneReport,
    EngineeringReport,
    GateReadinessReport,
    GovernanceReport,
    InterfaceReadinessReport,
    LearningGovernanceReport,
    LiveDeploymentReport,
    MemoryHealthReport,
    Observation,
    PaperAcceptanceReport,
    PerceptionReport,
    PlanReport,
    ResearchReport,
    SecurityPostureReport,
    SREReport,
    TwinReport,
    WorldModelReport,
)

# ══════════════════════════════════════════════════════════════════════
# Types communs (spécification des contrats de données v1.0)
# ══════════════════════════════════════════════════════════════════════


# Versions comprises par les consommateurs (§55) et migrations (§56) :
# une évolution incompatible fournit sa migration, jamais en silence.
SUPPORTED = {"ErrorEnvelope": ("1.0.0", "2.0.0"), "Envelope": ("1.0.0",), "Confidence": ("1.0.0",),
             "LLMExecution": ("1.0.0",), "ModelConsensus": ("1.0.0",), "AuditEvent": ("1.0.0", "2.0.0")}


def migrate_error_v1(d: Dict[str, Any]) -> Dict[str, Any]:
    """ErrorEnvelope v1 (étape 2) → v2 (spécification des contrats) :
    error_code → code, timestamp → occurred_at, catégorie et gravité au
    format commun."""
    cat = str(d.get("category", "")).replace("_ERROR", "")
    return {"schema_name": "ErrorEnvelope", "schema_version": "2.0.0", "code": d["error_code"],
            "category": cat if cat in ERROR_CATEGORIES else "SYSTEM", "message": d.get("message", ""),
            "retryable": bool(d.get("retryable")), "severity": str(d.get("severity", "error")).upper(),
            "source": d.get("source", ""), "details": {}, "occurred_at": d.get("timestamp"),
            "correlation_id": d.get("correlation_id") or None}


def upgrade(schema: str, data: Dict[str, Any]) -> Dict[str, Any]:
    """Une donnée d'une version comprise, ramenée à la version courante ;
    une version inconnue est refusée (ContractError)."""
    version = str(data.get("schema_version") or "1.0.0")
    if version not in SUPPORTED.get(schema, ()):
        raise ContractError("UNSUPPORTED_VERSION", f"{schema} {version} : versions comprises "
                                                   f"{', '.join(SUPPORTED.get(schema, ())) or 'aucune'}")
    if schema == "ErrorEnvelope" and version == "1.0.0":
        return migrate_error_v1(data)
    return data


SCHEMAS: Dict[str, Any] = {}          # nom → classe, rempli plus bas


def validate(schema: str, data: Dict[str, Any]) -> ValidationResult:
    """Validateur de contrats (§64) : schéma connu, champs requis présents,
    aucun champ inconnu, types, valeurs permises et bornes vérifiés par le
    contrat lui-même. Rien n'est corrigé : une erreur est dite."""
    cls = SCHEMAS.get(schema)
    if cls is None:
        return ValidationResult(False, (f"schéma inconnu : {schema}",), schema_name=schema)
    if not isinstance(data, dict):
        return ValidationResult(False, ("objet attendu",), schema_name=schema)
    known = {f.name: f for f in fields(cls)}
    errors = [f"champ inconnu : {k}" for k in data if k not in known]
    errors += [f"champ requis absent : {n}" for n, f in known.items()
               if n not in data and f.default is MISSING and f.default_factory is MISSING]
    if not errors:
        try:
            cls(**{k: (tuple(v) if isinstance(v, list) else v) for k, v in data.items()})
        except ContractError as e:
            errors.append(f"{e.code} : {e}")
        except TypeError as e:
            errors.append(f"WRONG_TYPE : {e}")
    return ValidationResult(not errors, tuple(errors), schema_name=schema)


SCHEMAS.update({c.__name__: c for c in (OrderIntent, RiskDecision, ExecutionAuthorization, SafeModeState,
                                        Confidence, Uncertainty, Provenance, Money, Envelope, LLMExecution,
                                        ModelConsensus, ModelDisagreement, Instrument, Feature, Forecast,
                                        Scenario, FinancialSignal, StrategyDecision, BacktestResult,
                                        RiskAssessment, QuantResult, PortfolioDecision,
                                        PaperAcceptanceReport, PolicyDecision, AuthorizationDecision,
                                        FinalValidationResult, GateReadinessReport, LiveDeploymentReport,
                                        ControlPlaneReport, ModelCard, LearningGovernanceReport,
                                        SecurityPostureReport, InterfaceReadinessReport, ResearchReport,
                                        MemoryHealthReport, WorldModelReport, CausalReport, PlanReport,
                                        TwinReport, Observation, PerceptionReport, GovernanceReport,
                                        EngineeringReport, SREReport)})


# ══════════════════════════════════════════════════════════════════════
# Registre des contrats (la référence ; docs/CONTRATS.md en est tiré)
# ══════════════════════════════════════════════════════════════════════

LEVELS = {1: "critique", 2: "cœur", 3: "données", 4: "support"}


@dataclass(frozen=True)
class Contract:
    contract_id: str
    purpose: str
    producer: str
    consumer: str
    inputs: str
    outputs: str
    errors: str
    permissions: str
    timeout: str
    retry: str
    idempotency: str
    audit: str
    level: int
    files: Tuple[str, ...] = field(default_factory=tuple)
    version: str = "1.0.0"
    classification: str = "INTERNAL"
    status: str = "ACTIVE"

    def __post_init__(self) -> None:
        if not SEMVER.match(self.version):
            raise ContractError("INVALID_VERSION", f"{self.contract_id} : version MAJEUR.MINEUR.CORRECTIF attendue")
        check_enum("classification", self.classification, CLASSIFICATIONS)
        check_enum("status", self.status, ("ACTIVE", "DEPRECATED"))


REGISTRY: Tuple[Contract, ...] = (
    Contract("OrderIntent.v1", "intention d'achat tirée du plan du jour", "exécution (bot_execution.py)",
             "porte d'exécution (porte.py)", "crypto, quantité, prix d'entrée, stop, coût, risque, jour de la décision",
             "intention validée, clé d'unicité jour:crypto:BUY",
             "MISSING_FIELD, WRONG_TYPE, OUT_OF_RANGE, INVALID_FIELD, WRONG_VERSION", "bot seulement",
             "immédiat", "aucun (l'achat différé repasse par la porte à chaque essai)",
             "un achat par crypto et par décision", "contrôle de la porte", 1,
             ("trendguard/contrats_ordres.py", "trendguard/bot_execution.py")),
    Contract("RiskCheck.v1", "contrôle déterministe du risque avant tout achat", "exécution",
             "porte d'exécution", "OrderIntent, portefeuille du moment, réglages de risque, garde, mode sûr, "
             "évaluation du jour du moteur de risque",
             "RiskDecision : APPROVED, REJECTED ou EMERGENCY_BLOCK, chaque contrôle et sa raison",
             "contrat refusé = achat refusé", "règles fixes, aucune IA", "immédiat", "aucun",
             "même entrée, même décision", "chaque décision, approuvée ou refusée", 1, ("trendguard/porte.py",)),
    Contract("ExecutionAuthorization.v1", "autorisation d'envoyer l'ordre, liée au contrôle du risque",
             "porte d'exécution", "exécution (paper) ou moteur d'ordres v29 (réel)", "RiskDecision, mode, réel armé",
             "autorisée ou non, identifiant, version de la politique, expiration (5 min), restrictions",
             "réel non armé, contrôle refusé", "réel : ENABLE_LIVE_TRADING et LIVE_TRADING_CONFIRMATION",
             "5 minutes", "aucun", "liée à un seul contrôle", "identifiant gardé avec l'achat", 1,
             ("trendguard/porte.py",)),
    Contract("Order.v1", "ordre d'achat au marché et stop de secours posé chez Binance", "moteur v29 (réel)",
             "Binance Spot", "quantité, identifiant client unique, stop de secours",
             "exécution (prix, quantité, frais) ou ordre ambigu", "fonds insuffisants, ordre refusé, ambigu",
             "clé API : lecture et trading Spot, retrait interdit", "délai de ccxt",
             "jamais à l'aveugle : un ordre ambigu arrête la paire jusqu'au rapprochement",
             "intention écrite avant l'ordre, résolue par l'identifiant client au démarrage", "achat et vente", 1,
             ("v29/execution.py", "v29/exchange.py")),
    Contract("TradeRecord.v1", "trade clos relié à sa décision et à son autorisation", "exécution",
             "journal des trades, attribution, apprentissage", "achat, vente, raison de la sortie",
             "résultat, R, meilleur et pire moment, glissement, régime, leçon, identifiants",
             "trade sans clôtures : excursions inconnues", "bot seulement", "immédiat", "aucun",
             "une vente ferme un seul trade", "vente", 1, ("trendguard/postmortem.py", "trendguard/bot.py")),
    Contract("AuditEvent.v2", "trace infalsifiable de chaque opération critique", "bot (un seul écrivain)",
             "rapport quotidien, commande audit, diagnostic expert",
             "acteur, action et type d'événement (Domaine.Entité.Action), objet, avant, après (montants en "
             "décimal avec devise), raison, autorisation, résultat, corrélation (la décision) et cause",
             "ligne chaînée à la précédente par son empreinte ; les lignes v1 restent lisibles et vérifiées",
             "journal illisible : achats refusés",
             "écriture par le bot seul ; aucun module ne modifie ni n'efface", "immédiat", "aucun",
             "numéro unique et croissant", "c'est l'audit", 1, ("trendguard/audit.py",), version="2.0.0",
             classification="CONFIDENTIAL"),
    Contract("SafeModeState.v1", "mode sûr : plus aucun achat, protection et ventes maintenues",
             "vous (commande mode-sur)", "porte d'exécution, décision du jour",
             "actif ou non, raison, date, qui", "achats refusés (EMERGENCY_BLOCK) tant qu'il est actif",
             "fichier illisible : mode sûr actif", "vous seul", "immédiat", "aucun", "état unique",
             "activation et levée", 1, ("trendguard/porte.py",)),
    Contract("KillSwitch.v1", "arrêt d'urgence : baisse de 40 % depuis le plus haut", "décision du jour",
             "porte d'exécution, panneau, rapport", "capital, plus haut, réglage TG_KILL_DRAWDOWN",
             "plus aucun achat ; reprise prudente après 60 jours de marché haussier, ou commande resume", "aucune",
             "bot ; levée manuelle bot arrêté", "à la décision", "aucun", "état unique",
             "déclenchement et reprise", 1, ("trendguard/bot.py",)),
    Contract("NoTradeGate.v1", "garde « NO TRADE » du jour", "décision du jour", "porte d'exécution, raisonnement",
             "données du jour, mouvement de BTC, perte du jour, place sur le disque",
             "liste des raisons de ne pas acheter aujourd'hui", "mesure ratée : contrôle non bloquant",
             "règles fixes", "à la décision", "aucun", "une garde par jour", "dans l'état du bot", 1,
             ("trendguard/garde.py",)),
    Contract("MarketData.v1", "bougies journalières clôturées de Binance", "Binance (klines publiques)",
             "décision du jour, régimes, qualité", "21 paires, bougies jusqu'à la dernière clôture",
             "clôtures et volumes, bougies en cours exclues ; bougies incohérentes (OHLCV.v1) : crypto écartée "
             "du jour", "réseau : décision reportée, BTC manquant ou incohérent : reportée",
             "lecture publique", "3 essais par paire", "3 essais, attente croissante", "lecture seule",
             "note de qualité sur 100", 3, ("trendguard/bot.py", "trendguard/qualite.py")),
    Contract("Signal.v1", "cassure du plus haut de 30 jours, momentum 90 jours", "stratégie (trend_strategy.py)",
             "plan d'achat", "clôtures, volatilité, régime de BTC", "cryptos à acheter, classées",
             "données insuffisantes : pas de signal", "règles fixes", "immédiat", "aucun",
             "même bougie, même signal", "raisonnement du jour", 2, ("trendguard/trend_strategy.py",)),
    Contract("EntryPlan.v1", "taille de chaque achat (1 % de risque) sous les plafonds", "stratégie",
             "exécution", "signaux, portefeuille, capital, argent disponible, réglages",
             "quantité, prix, stop, risque, coût par crypto",
             "position invendable à son stop (minimum de Binance, 5 USDT + 5 %) : pas d'achat",
             "règles fixes", "immédiat", "aucun", "une décision par jour", "raisonnement du jour", 2,
             ("trendguard/trend_strategy.py",)),
    Contract("AIOpinion.v1", "avis des IA sur le marché (veille)", "IA consultées (market_watch.py)",
             "veille, noyau de savoir", "actualités du jour", "avis de −1 à +1 par crypto",
             "IA en panne ou clé refusée : ignorée", "clés saisies masquées ; une IA ne passe jamais d'ordre",
             "60 s par IA", "aucun", "un avis par jour", "rapport de la veille", 2,
             ("trendguard/market_watch.py",)),
    Contract("KnowledgeHold.v1", "achat reporté par le noyau de savoir", "noyau de savoir (savoir.py)",
             "décision du jour", "avis des sources PROUVÉES sur les cours réels", "crypto à ne pas acheter aujourd'hui",
             "noyau illisible : aucun report", "peut seulement reporter un achat, jamais vendre ni acheter",
             "à la décision", "aucun", "un report par crypto et par jour", "reports vérifiés après 7 jours", 2,
             ("trendguard/savoir.py",)),
    Contract("EvolutionChange.v1", "réglage adopté par l'évolution encadrée", "évolution (evolution.py)",
             "bot, à la décision suivante", "épreuves sur 8 ans de cours, réglages permis par le niveau",
             "réglage à l'essai 30 jours, confirmé ou annulé", "épreuve ratée : rien ne change",
             "jamais le risque cumulé, le nombre de positions, l'arrêt d'urgence ni le mode réel",
             "une fois par jour", "aucun", "un seul changement à l'essai", "registre des expériences", 2,
             ("trendguard/evolution.py", "trendguard/registre.py")),
    Contract("PanelCommand.v1", "commandes du panneau : marche, arrêt, sélection, démarrage", "vous (panneau)",
             "contrôle du bot", "en-tête du panneau, origine, mot de passe", "fait ou refusé, message",
             "origine inconnue, mot de passe raté (blocage après 5 échecs)", "ce PC seulement",
             "immédiat", "aucun", "état cible (marche ou arrêt)", "journal du bot", 4,
             ("panel/server.py", "panel/control.py")),
    Contract("OHLCV.v1", "règles d'une bougie : plus haut ≥ ouverture, clôture et plus bas ; plus bas ≤ "
             "ouverture et clôture ; volume ≥ 0", "Binance (klines publiques)", "décision du jour, qualité des données",
             "bougies des 90 derniers jours de chaque crypto", "nombre de bougies incohérentes",
             "une bougie incohérente : la crypto est écartée du jour (BTC : décision reportée)", "lecture seule",
             "à la décision", "à la décision suivante", "mêmes bougies, même verdict", "journal du bot, qualité", 3,
             ("trendguard/contrats_analyse.py", "trendguard/bot.py", "trendguard/qualite.py"), classification="PUBLIC"),
    Contract("DecisionRecord.v1", "décision du jour dans le journal financier, avec la date limite de ses "
             "données (data_cutoff_at)", "décision du jour", "journal financier, lignée des trades",
             "jour, mode, réglages, régime, capital, gardes, qualité, fin des données utilisées",
             "identifiant D-jour ; contrainte : les données s'arrêtent avant la décision (pas de regard vers le futur)",
             "données postérieures à la décision : refusées par la base", "bot seulement", "immédiat", "aucun",
             "une décision par jour", "journal financier", 3, ("trendguard/donnees.py", "trendguard/bot.py"),
             classification="CONFIDENTIAL"),
    Contract("Envelope.v1", "enveloppe commune d'un message entre modules", "tout module (contrats_base.py)",
             "tout module", "type, schéma et version, producteur, contenu, classification, provenance",
             "identifiant, corrélation, cause, trace, horodatage UTC à la milliseconde",
             "UUID, version, date ou classification invalides : refusé", "selon la classification", "immédiat",
             "aucun", "identifiant unique du message", "selon le contenu", 4, ("trendguard/contrats_base.py",)),
    Contract("ErrorEnvelope.v2", "erreur au format commun (code, catégorie, gravité, nouvel essai permis)",
             "tout module", "journal d'audit, rapport", "erreur d'un contrat",
             "code, catégorie, message, nouvel essai permis, gravité, source, détails, date, corrélation ; "
             "une erreur v1 est migrée", "catégorie ou gravité inconnues : refusé", "aucun", "immédiat",
             "selon « retryable »", "aucune", "selon l'erreur", 4, ("trendguard/contrats_base.py",), version="2.0.0"),
    Contract("Confidence.v1", "confiance et incertitude d'un avis (score de 0 à 1, méthode, calibrée ou non, "
             "bases ; niveau, inconnues, impact)", "comité d'agents", "Rachelle, panneau, journal",
             "avis des agents", "Confidence et Uncertainty",
             "score hors de [0, 1], méthode absente, niveau inconnu : refusé",
             "une confiance n'est jamais une probabilité d'avoir raison ni une autorisation", "immédiat", "aucun",
             "un avis, une confiance", "avec l'avis", 2, ("trendguard/contrats_base.py", "trendguard/comite.py")),
    Contract("ModelSelection.v1", "choix du modèle d'IA pour une demande, avec ses raisons",
             "routeur (modeles.py)", "exécution des modèles", "modèles connus, confidentialité, santé, budget",
             "modèles retenus dans l'ordre, raison de chacun, modèles écartés et pourquoi",
             "aucun modèle permis : réponse intégrée sans IA", "règles fixes", "immédiat", "aucun",
             "même état, même choix", "raison notée avec chaque appel", 2, ("trendguard/modeles.py",)),
    Contract("LLMExecution.v1", "un appel à un modèle d'IA", "exécution des modèles (modeles.py)",
             "trace des IA, rapport, panneau", "demande (identifiant), modèle, invite et sa version, classe "
             "de confidentialité", "identifiant d'exécution, réussi ou non, durée, jetons (inconnus : vides), "
             "erreur, repli, raison, empreinte des données envoyées",
             "échec : repli sur le modèle suivant, tracé", "clés jamais notées", "60 s",
             "repli sur un autre modèle (pas le même)", "identifiant unique par appel",
             "table llm_executions, en ajout seulement", 2, ("trendguard/modeles.py",)),
    Contract("ModelConsensus.v1", "consensus des IA de la veille", "veille (market_watch.py)",
             "rapport de la veille, panneau, Rachelle", "avis validés de chaque IA, fiabilité mesurée",
             "état (STRONG, MODERATE, WEAK, NONE, CONFLICT), accord et désaccord de 0 à 1, désaccords par crypto",
             "désaccord net : pas d'avis moyen", "conseil seulement : aucun effet sur les ordres", "à la veille",
             "aucun", "un consensus par jour", "rapport de la veille", 2, ("trendguard/market_watch.py",),
             classification="PUBLIC"),
    Contract("ModelDisagreement.v1", "désaccord net entre IA sur un sujet (une crypto, le climat)",
             "veille (market_watch.py)", "rapport de la veille, panneau, Rachelle",
             "positions de chaque IA (−1 à +1)", "sujet, type, gravité, positions, issue (NO_DECISION : pas de moyenne)",
             "moins de deux positions, type ou gravité inconnus : refusé", "conseil seulement", "à la veille",
             "aucun", "un désaccord par sujet et par rapport", "rapport de la veille", 2,
             ("trendguard/contrats_ia.py", "trendguard/market_watch.py"), classification="PUBLIC"),
    Contract("PromptVersion.v1", "invite enregistrée : version, empreinte exacte, statut", "socle des modèles (modeles.py)",
             "exécution des modèles, veille, Rachelle, banc", "texte de l'invite",
             "« version#empreinte » notée avec chaque appel",
             "texte changé sans nouvelle version, ou invite non active : IA non appelée",
             "une invite ne change que par une revue du code (et son test)", "immédiat", "aucun",
             "une empreinte par version", "trace des appels", 2, ("trendguard/modeles.py",)),
    Contract("ModelBenchmark.v1", "banc d'évaluation d'un modèle d'IA, versionné", "banc (modeles.py)",
             "routeur (approbation), fiche du modèle, rapport", "questions à réponse connue : faits, finance, "
             "calcul, piège à invention", "justesse par catégorie, durée, erreurs, approuvé ou non et pourquoi",
             "appels en erreur : banc non concluant ; justesse sous 75 % ou régression : modèle écarté",
             "aucun modèle en service sans banc réussi", "60 s par question", "banc à refaire",
             "un résultat par modèle et par banc", "table llm_benchmarks, en ajout seulement", 2,
             ("trendguard/modeles.py",)),
    Contract("CommitteeView.v1", "avis consultatif du comité d'agents sur une crypto", "comité (comite.py)",
             "journal financier, Rachelle, panneau", "marché, régime, portefeuille, politique",
             "recommandation, consensus, confiance (Confidence.v1), incertitude, raisons, votes",
             "agent critique absent : BLOCAGE", "jamais une autorisation", "à la décision", "aucun",
             "un avis par crypto et par décision", "journal financier (avis du comité), en ajout seulement", 2,
             ("trendguard/comite.py",)),
    Contract("ExpertDiagnosis.v1", "diagnostic expert du bot (noyau cognitif)", "diagnostic expert (expert.py)",
             "rapport quotidien, Rachelle, panneau", "état, décision, audit, journal, journal du bot, PC, réseau",
             "verdict, constats avec gravité et preuves, propositions (jamais des actions)",
             "outil en panne : constat « inconnu », jamais inventé", "lecture seule", "00:45 UTC",
             "à la nuit suivante", "un diagnostic par nuit", "fichier du diagnostic, rapport", 2,
             ("trendguard/expert.py", "trendguard/cognitif.py")),
    Contract("PortfolioAnalysis.v1", "analyse du portefeuille : risque d'un jour, tests de résistance, attribution",
             "décision du jour (risque.py, stress.py, attribution.py)", "panneau, rapport, raisonnement",
             "positions, clôtures, trades clos", "VaR et CVaR à 95 %, pertes par scénario, résultat par crypto",
             "données insuffisantes : non mesuré", "mesures seulement, aucune décision", "à la décision", "aucun",
             "une analyse par décision", "dans l'état du bot", 2,
             ("trendguard/risque.py", "trendguard/stress.py", "trendguard/attribution.py")),
    Contract("Experiment.v1", "expérience notée au registre (réglages, données, version du code, résultats)",
             "évolution, études (registre.py)", "rejeu, contrôle, rapport", "réglages, période, données, code",
             "identifiant E0001…, empreinte des données, mesures, rejouable à l'identique",
             "rejeu différent : signalé", "écriture par le bot", "à chaque épreuve", "rejeu sur demande",
             "un identifiant par expérience", "fichier du registre", 3, ("trendguard/registre.py",)),
    Contract("ReleaseGate.v1", "porte du réel (porte 8), mesurée sur l'état du bot", "feuille de route (chantiers.py)",
             "porte d'exécution (achats réels), rapport, Rachelle",
             "portes 1 à 7, essai paper, réglages, arrêt d'urgence, mode sûr, journaux, alertes, rapport, vérification",
             "ouverte ou fermée, et chaque condition manquante", "mesure impossible : porte fermée",
             "aucune option ne la contourne ; fermée, aucun achat réel", "une fois par jour", "à la décision suivante",
             "une mesure par jour", "raisonnement et rapport quotidien", 1, ("trendguard/chantiers.py",)),
    Contract("Instrument.v1", "référentiel des instruments (cryptos suivies)", "cœur financier (finance.py)",
             "analyses, panneau", "liste des cryptos, première bougie, veto de la veille, règles de cotation connues",
             "identifiant stable place:marché:BASE-DEVISE, classe, devise, calendrier 24/7, état",
             "règle de cotation inconnue : vide, jamais inventée", "lecture seule", "à la décision", "aucun",
             "un identifiant par instrument", "analyse du jour", 3, ("trendguard/finance.py",), classification="PUBLIC"),
    Contract("Feature.v1", "indicateur versionné du magasin (technique, quantitatif)", "cœur financier (finance.py)",
             "analyses, journal financier", "bougies clôturées", "valeur (vide si non mesurable), version, fin des "
             "données", "données postérieures à la bougie : refusé (regard vers le futur)", "lecture seule",
             "à la décision", "aucun", "un indicateur par crypto, jour et version", "journal financier", 3,
             ("trendguard/finance.py", "trendguard/donnees.py"), classification="PUBLIC"),
    Contract("Forecast.v1", "prévision de fréquence à 30 jours", "cœur financier (finance.py)",
             "analyses, journal financier, calibration", "clôtures passées dans un marché comparable",
             "probabilité de hausse et son intervalle, rendement moyen et intervalle de 80 %, nombre de cas",
             "moins de 12 cas : aucune prévision", "jamais un prix annoncé ni un ordre", "à la décision",
             "évaluée à l'échéance", "une prévision par crypto et par jour", "journal financier (évaluation comprise)",
             2, ("trendguard/finance.py",), classification="PUBLIC"),
    Contract("Scenario.v1", "scénarios à 30 jours : fort recul, crise, baisse, central, hausse",
             "cœur financier (finance.py)", "analyses, Rachelle", "clôtures passées dans un marché comparable",
             "probabilité (leur somme fait 1), rendement, volatilité et baisse moyens, conditions d'invalidation",
             "somme différente de 1 ou scénario manquant : refusé", "information", "à la demande", "aucun",
             "un jeu par crypto et par jour", "analyse", 2, ("trendguard/finance.py",), classification="PUBLIC"),
    Contract("FinancialSignal.v1", "signal de la règle au format commun", "cœur financier (finance.py)",
             "analyses, journal", "indicateurs de la règle, régime de BTC",
             "direction, type, force, confiance, horizon, conditions d'entrée et de sortie, risque attendu, "
             "version de la règle", "rendement attendu inconnu : vide", "candidat seulement : la porte décide",
             "à la décision", "aucun", "un signal par crypto et par jour", "analyse", 2,
             ("trendguard/finance.py",), classification="PUBLIC"),
    Contract("FinancialAnalysis.v1", "analyse d'une crypto par le cœur financier (aide à la décision)",
             "cœur financier (finance.py)", "journal financier, Rachelle, rapport, commande finance",
             "indicateurs, qualité, régime, liens entre cryptos, calendrier, sentiment, prévisions, comité",
             "signal, à surveiller ou pas de trade avec les raisons, classement indicatif, confiances, preuves, "
             "risques, contradictions, conditions d'invalidation", "« pas de trade » sans raison : refusé",
             "jamais une autorisation", "à la décision", "aucun", "une analyse par crypto et par jour",
             "journal financier", 2, ("trendguard/finance.py",)),
    Contract("StrategySpec.v1", "fiche déclarative de la règle : langage sûr, versionnée, verrouillée sur le code",
             "moteur de stratégie (moteur_strategie.py)", "validation, backtest, décisions, Rachelle, commande regle",
             "réglages en vigueur", "conditions d'achat et de vente, stops, taille, contraintes, coûts, liquidité, "
             "réglages et plages validées, verrous du code", "fiche hors du langage permis : refusée, raison dite",
             "lecture seule : une fiche ne passe aucun ordre", "immédiat", "aucun", "même fiche, même empreinte",
             "version et empreinte dans chaque décision", 2, ("trendguard/moteur_strategie.py",),
             classification="PUBLIC"),
    Contract("StrategyDecision.v1", "décision de la règle pour une crypto : candidate, pas de trade, tenue ou vendue",
             "moteur de stratégie (moteur_strategie.py)", "raisonnement, rapport, Rachelle",
             "fiche compilée, indicateurs du jour, régime de BTC, positions",
             "chaque condition avec ses valeurs, raisons au format commun, taille et stop d'un achat, coût "
             "aller-retour", "« pas de trade » sans raison, candidate incomplète : refusées",
             "jamais une autorisation : la porte décide", "à la décision", "aucun", "une décision par crypto et par jour",
             "écart avec la règle exécutée signalé au journal du bot et au rapport", 2,
             ("trendguard/moteur_strategie.py",)),
    Contract("BacktestManifest.v1", "manifeste d'un backtest : tout ce qu'il faut pour le refaire à l'identique",
             "moteur de backtest (moteur_backtest.py)", "rapport de validation, vous",
             "configuration, données, fiche de la règle, code", "version du code, empreintes des données, de la "
             "configuration, du code, de l'environnement et du résultat, graine", "résultat refait différent : INVALID",
             "lecture seule : aucun ordre", "étude hors ligne", "aucun", "mêmes entrées, même empreinte du résultat",
             "dans le rapport de validation", 3, ("trendguard/moteur_backtest.py",), classification="PUBLIC"),
    Contract("BacktestResult.v1", "verdict d'un backtest : valide, avec réserves, invalide ou rejeté ; prêt pour le "
             "moteur de risque ou recherche seulement", "moteur de backtest (moteur_backtest.py)",
             "moteur de risque, vous", "backtest de la règle, épreuves, statistique",
             "mesures par époque, Sharpe probabiliste et dégonflé, note de qualité, réserves, raisons de rejet, "
             "limites", "rejet sans raison, « prêt » sans validité, limites sans « pas une garantie » : refusés",
             "jamais une autorisation : la règle en service ne change pas", "étude hors ligne", "aucun",
             "un résultat par manifeste", "dans le rapport de validation", 2, ("trendguard/moteur_backtest.py",)),
    Contract("RiskAssessment.v1", "évaluation du risque du portefeuille avant et après les achats du jour",
             "moteur de risque (moteur_risque.py)", "porte d'exécution, journal financier, raisonnement, rapport, "
             "Rachelle", "positions, cours et volumes validés, capital, plus haut, réglages de risque, garde, "
             "évaluations passées", "VaR et ES (quatre méthodes, 1 à 10 jours), volatilité, queue, corrélations, "
             "concentration, liquidité, baisse, budget, contributions, stress et stress inversé, limites, alertes, "
             "note et composantes, état et décision, fin de validité", "moteur en panne, données critiques "
             "invalides ou évaluation périmée : aucun achat (mode sûr), ventes permises", "lecture seule : jamais "
             "une autorisation", "à chaque décision", "aucun : la décision suivante réévalue",
             "une évaluation par jour, avant et après les achats", "journal financier, en ajout seulement", 1,
             ("trendguard/moteur_risque.py",)),
    Contract("QuantResult.v1", "résultat du laboratoire quantitatif : lois, stationnarité, persistance, volatilité, "
             "liens entre cryptos, pouvoir prédictif de la règle, anomalies, ruptures, régimes cachés",
             "moteur quantitatif (moteur_quant.py)", "vous, rapport docs/QUANT.md, moteurs de stratégie et de risque "
             "(lecture)", "cours et volumes journaliers en cache, réglages de la règle", "statistiques, tests avec "
             "statistique, p, effet et taille d'échantillon, corrections des tests multiples, conclusions, manifeste",
             "section aux données insuffisantes : INSUFFICIENT_DATA, jamais un chiffre inventé ; empreinte absente : "
             "refusé", "lecture seule : jamais un signal d'achat ni une autorisation", "étude hors ligne", "aucun",
             "mêmes données, même graine : même empreinte du résultat", "dans le rapport du laboratoire", 3,
             ("trendguard/moteur_quant.py",), classification="PUBLIC"),
    Contract("PortfolioDecision.v1", "état et décision consultative du portefeuille à chaque décision : dans les "
             "contraintes, à regarder ou aucune position", "moteur de portefeuille (moteur_portefeuille.py)",
             "raisonnement du jour, rapport, Rachelle, vous", "positions, cours, capital, liquidités, réglages de "
             "la règle", "poids, exposition, liquidités, concentration, risque engagé, volatilité, contributions, "
             "allocations comparées, rééquilibrage (jamais : la règle laisse courir les gagnants)",
             "« à regarder » sans raison, poids hors bornes, contrainte relâchée : refusés ; panne : aucune "
             "conséquence sur le trading", "lecture seule : jamais un ordre ni une autorisation", "à chaque décision",
             "aucun : la décision suivante réévalue", "une décision par jour", "dans l'état du bot", 2,
             ("trendguard/moteur_portefeuille.py",)),
    Contract("PaperAcceptanceReport.v1", "verdict des critères d'acceptation du paper (AC-001 à AC-044) : accepté "
             "(prêt pour le moteur de politique) ou bloqué, avec ce qui manque", "acceptation du paper (acceptation.py)",
             "rapport quotidien, Rachelle, vous", "état du bot, journal financier, audit, tests du dépôt, cours en "
             "cache (écart au backtest)", "état de chaque critère et sa preuve, note par famille et pondérée, "
             "observation, écart paper/backtest, gouvernance, verdict", "P0 raté, mesure impossible d'un P0, "
             "observation trop courte, écart inexpliqué : BLOCKED ; un accepté incohérent est refusé",
             "lecture seule : jamais une autorisation du réel", "à la demande et chaque nuit", "aucun",
             "un verdict par évaluation", "dans le rapport et docs/ACCEPTATION.md", 2, ("trendguard/acceptation.py",)),
    Contract("PolicyDecision.v1", "décision des politiques pour une intention d'achat : permis, limité, taille "
             "réduite, pas d'achat aujourd'hui, votre accord d'abord, interdit, mode sûr, compte gelé",
             "moteur de politiques (politique.py)", "journal du bot, état du bot, rapport, Rachelle",
             "intention d'achat, portefeuille et politiques du moment (vue de la porte), réglages",
             "politiques évaluées et leur version, violations et avertissements (observé, seuil), action la plus "
             "grave, fin de validité", "politique illisible : blocage ; refus sans raison, « permis » avec réserve : "
             "refusés", "lecture seule : la porte d'exécution applique, jamais une autorisation",
             "à chaque contrôle de la porte", "aucun", "une décision par contrôle",
             "écart avec la porte signalé au journal du bot", 1, ("trendguard/politique.py",)),
    Contract("AuthorizationDecision.v1", "qui peut faire quoi : identité, action, ressource, permis ou refusé, "
             "avec raisons et conditions", "moteur d'autorisation (autorisation.py)", "panneau (chaque action), "
             "bot (chaque achat), vous", "identité, action, ressource, conditions du moment (réel armé, porte du "
             "réel, évaluation du risque, contrôle approuvé…)", "décision, raisons, conditions vérifiées, version "
             "de la matrice, fin de validité", "identité, action ou condition inconnue : refus ; droit critique "
             "donné à une IA ou à un agent : refusé par le contrat", "lecture seule : décide, n'exécute rien",
             "à chaque action du panneau et à chaque achat", "aucun", "une décision par demande",
             "refus du panneau renvoyés avec leur raison ; écart avec la porte au journal du bot", 1,
             ("trendguard/autorisation.py",)),
    Contract("FinalValidationResult.v1", "validation finale d'un achat juste avant l'ordre : autorisation encore "
             "valable et non consommée, arrêt d'urgence et mode sûr levés, état inchangé depuis le contrôle (sinon "
             "nouveau contrôle)", "porte d'exécution (porte.py)", "bot (chaque achat), journal d'audit en cas de "
             "blocage", "intention, contrôle et autorisation de la porte, état critique au contrôle et juste avant "
             "l'ordre", "vérifications, empreintes avant/après, nouveau contrôle, raisons", "vérification impossible "
             "ou état changé hors des limites : blocage ; « PASS » avec une vérification fausse : refusé",
             "bloque seulement : ne rend jamais possible un achat refusé par la porte", "à chaque achat",
             "aucun : la décision suivante recommence", "une validation par achat",
             "blocages comptés dans l'état du bot et au journal d'audit", 1, ("trendguard/porte.py",)),
    Contract("GateReadinessReport.v1", "examen de la porte d'exécution : critères AC-001 à AC-050, note pondérée, "
             "essai de chaos", "examen de la porte (porte_examen.py)", "rapport, Rachelle, vous",
             "état du bot, code (routes vers Binance), tests du dépôt, essai de chaos", "état de chaque critère et "
             "sa preuve, note par famille et pondérée, chaos (ordres, ordres non autorisés, latences), verdict",
             "P0 raté ou non mesurable, ordre non autorisé au chaos : NOT_READY ; un « prêt » incohérent est refusé",
             "lecture seule : jamais une autorisation du réel", "à la demande", "aucun", "un examen par appel",
             "dans docs/PORTE_EXAMEN.md", 2, ("trendguard/porte_examen.py",)),
    Contract("LiveDeploymentReport.v1", "exécution réelle par paliers : palier en vigueur (lu dans vos réglages), "
             "palier suivant et sa porte, examen AC-001 à AC-060", "paliers du réel (deploiement.py)",
             "rapport, Rachelle, vous", "réglages, état du bot, acceptation du paper, porte du réel, examen de la "
             "porte d'exécution, tests du dépôt", "palier, portes et ce qui manque, état de chaque critère, note "
             "pondérée, verdict", "P0 raté ou non mesurable : NOT_READY ; palier sauté, porte ouverte qui dit ce qui "
             "manque, promotion automatique : refusés", "lecture seule : jamais une promotion ni une autorisation du "
             "réel", "à la demande", "aucun", "un examen par appel", "dans docs/DEPLOIEMENT.md", 2,
             ("trendguard/deploiement.py",)),
    Contract("ControlPlaneReport.v1", "plan de contrôle de la production : santé des services, dépendances, "
             "objectifs de service, incidents, reprise, superviseur borné, examen AC-001 à AC-060",
             "plan de contrôle (controle.py)", "rapport, Rachelle, vous", "état du bot, journaux, sauvegardes, "
             "ordinateur, réglages, tests du dépôt", "état de chaque service, incidents P0 à P4 et leur procédure, "
             "objectifs et budgets d'erreur, RPO et RTO mesurés, verdict", "mesure impossible : « non mesuré », jamais "
             "une réussite ; prêt avec un incident P0 ouvert : refusé", "lecture seule : il voit, il n'agit pas",
             "à la demande ; chaque nuit dans le rapport", "aucun", "un état par appel ; journal des incidents",
             "incidents ouverts et clos dans <bot>.incidents.json", 2, ("trendguard/controle.py",)),
    Contract("ModelCard.v1", "fiche d'un modèle : usage, interdits, données, validation, limites, plan de retour, "
             "niveau de risque, état", "gouvernance des modèles (apprentissage.py)", "vous, Rachelle, l'examen",
             "réglages, état de l'évolution, versions des moteurs", "fiche complète, empreinte, état lu dans le bot",
             "fiche incomplète, modèle critique sans propriétaire ni retour, modèle déclaré acheteur hors la règle : "
             "refusés", "lecture seule", "à la demande", "aucun", "une fiche par modèle et par version", "dans "
             "docs/APPRENTISSAGE.md", 2, ("trendguard/apprentissage.py",)),
    Contract("LearningGovernanceReport.v1", "apprentissage continu et gouvernance des modèles : registre, "
             "champion et challenger, dérive, frontières de l'apprentissage, examen AC-001 à AC-070",
             "gouvernance des modèles (apprentissage.py)", "rapport, Rachelle, vous", "registre, état du bot, cours "
             "en cache, tests du dépôt", "état de chaque critère, note, frontières vérifiées, verdict",
             "P0 raté, frontière franchie : NOT_READY ; auto-autorisation : refusée", "lecture seule : il mesure, il "
             "ne change rien", "à la demande", "aucun", "un examen par appel", "dans docs/APPRENTISSAGE.md", 2,
             ("trendguard/apprentissage.py",)),
    Contract("SecurityPostureReport.v1", "cybersécurité et autodéfense : inventaire des actifs, sorties vers "
             "Internet comparées à la liste blanche, intégrité du code, bibliothèques, événements, réponses "
             "prévues, examen AC-001 à AC-070", "cybersécurité (cyber.py)", "rapport, Rachelle, vous",
             "code (adresses), git, versions installées, état du bot, rapport de la nuit (libellés seulement)",
             "état de chaque critère, note, sorties hors liste, événements, verdict", "adresse hors liste blanche, "
             "événement P0 : NOT_READY ; « offensif » : refusé", "lecture seule : jamais offensif, jamais un secret "
             "lu", "à la demande ; chaque nuit dans le rapport", "aucun", "un état par appel",
             "dans docs/CYBER.md (sans adresse ni nom de réseau)", 2, ("trendguard/cyber.py",)),
    Contract("InterfaceReadinessReport.v1", "interface humain-IA du panneau : commandes classées (lire, analyser, "
             "simuler, recommander, modifier ; aucune n'exécute), fraîcheur des données, « Pourquoi ? », examen "
             "AC-001 à AC-070", "panneau (panel/interface.py)", "vous, l'examen", "code du panneau (routes, pages), "
             "état du bot, tests du dépôt", "état de chaque critère, note, verdict", "P0 non résolu : REJECTED ; "
             "interface déclarée autorité de sécurité : refusée", "lecture seule : le panneau transmet, il ne décide "
             "pas", "à la demande", "aucun", "un examen par appel", "dans docs/INTERFACE.md", 4,
             ("panel/interface.py",)),
    Contract("ResearchReport.v1", "recherche et connaissances : sources (rang, confiance, validité, "
             "dépendances), affirmations sur lesquelles le bot agit et leur verdict, contradictions du jour, examen "
             "AC-001 à AC-080", "recherche (recherche.py)", "rapport, Rachelle, vous", "base du savoir (lecture "
             "seule), état du bot (retraits de Binance), tests du dépôt", "sources, verdicts, contradictions, note, "
             "verdict", "source inventée ou affirmation sans preuve : refusées ; P0 non résolu : REJECTED",
             "lecture seule : il juge ce que le bot croit, il ne change rien", "à la demande ; chaque nuit dans le "
             "rapport", "aucun", "un examen par appel", "dans docs/CONNAISSANCES.md", 3,
             ("trendguard/recherche.py",)),
    Contract("MemoryHealthReport.v1", "mémoire et graphe de connaissances reconstruits depuis les sources de "
             "vérité : entités, relations, déductions marquées, note de santé", "mémoire (memoire.py)",
             "rapport, Rachelle, vous", "état du bot, journal financier, registres des modèles, des services, des "
             "contrats et des procédures (lecture seule)", "graphe en mémoire, santé par famille, contradictions, "
             "verdict", "relation sans extrémité, fait sans source, texte extérieur pris pour un fait, dates "
             "inversées : P0 ; réécriture silencieuse : refusée", "lecture seule : la mémoire se reconstruit, "
             "les sources gardent leur historique", "à la demande ; chaque nuit dans le rapport", "aucun",
             "une reconstruction par appel", "santé dans le rapport", 3, ("trendguard/memoire.py",)),
    Contract("WorldModelReport.v1", "modèle du monde et raisonnement : état du monde daté, sourcé et classé "
             "(observation, interprétation, déduction, scénario, décision), histoire et changements, raisonnement du "
             "jour, scénarios de choc sans probabilité", "modèle du monde (monde.py)", "rapport, Rachelle, vous",
             "état du bot, journal financier (décisions), fichier du mode sûr", "éléments du monde, changements, "
             "étapes du raisonnement, scénarios, qualité", "hypothèse présentée comme un fait : refusée ; P0 : "
             "NOT_READY", "lecture seule : il raisonne, il ne décide rien", "à la demande ; chaque nuit dans le "
             "rapport", "aucun", "un état par appel ; 90 instantanés gardés", "dans docs/MONDE_ETAT.md", 3,
             ("trendguard/monde.py",)),
    Contract("CausalReport.v1", "intelligence causale : graphe causal de la règle versionné, interventions do() "
             "dans le simulateur époque par époque avec témoin négatif, paradoxe de Simpson, niveau de preuve de "
             "chaque lien, causes racines des incidents", "intelligence causale (causal.py)", "rapport, Rachelle, "
             "vous", "cours en cache, réglages, plan de contrôle", "liens et niveaux de preuve, effets mesurés, "
             "causes racines, note", "lien au-delà du niveau 4 sans expérience réelle : refusé ; graphe non versionné "
             ": refusé ; P0 : REJECTED", "lecture seule : les interventions restent dans le simulateur",
             "à la demande ; chaque nuit dans le rapport (sans interventions)", "aucun", "un examen par appel",
             "dans docs/CAUSES.md", 3, ("trendguard/causal.py",)),
    Contract("SREReport.v1", "fiabilité et autoréparation encadrée : anomalies mesurées, prévisions de panne, "
             "capacité, rayon d'impact, remédiations proposées par niveau", "SRE (sre.py)", "rapport, Rachelle, vous",
             "plan de contrôle, état du bot, place sur le disque, historique des mesures",
             "anomalies, prévisions, capacité, remédiations, note",
             "prévision présentée comme certitude : refusée ; remédiation non LOW automatique : refusée ; P0 : "
             "NOT_READY", "lecture seule : propose, n'exécute rien (le superviseur relance déjà le bot)",
             "à la demande ; chaque nuit dans le rapport (mesure du jour gardée)", "aucun", "une mesure par jour",
             "dans docs/SRE_ETAT.md", 3, ("trendguard/sre.py",)),
    Contract("EngineeringReport.v1", "ingénierie et exploitation : changements du code tracés, tests et "
             "couverture par module, chaîne de contrôle GitHub, versions figées contre installées, retour arrière, "
             "auto-modification", "ingénierie (ingenierie.py)", "rapport, Rachelle, vous",
             "historique git, tests, workflow GitHub, bibliothèques installées", "changements, tests, dérive, note",
             "auto-modification : NOT_READY ; autorité de production : refusée ; P0 : NOT_READY",
             "lecture seule : le bot n'écrit jamais son propre code", "à la demande ; chaque nuit dans le rapport",
             "aucun", "un rapport par appel", "dans docs/INGENIERIE_ETAT.md", 3, ("trendguard/ingenierie.py",)),
    Contract("GovernanceReport.v1", "gouvernance de l'architecture : dix portes de qualité, RACI (un seul "
             "responsable par responsabilité), qui peut quoi, une source de vérité par donnée, frontières vérifiées "
             "dans le code, échecs silencieux", "gouvernance (gouvernance.py)", "rapport, Rachelle, vous",
             "code du dépôt, registre des contrats, composants, journal d'audit, état du bot",
             "portes, RACI, autorités, sources de vérité, frontières, note",
             "P0 en échec ou contournement : BLOCKED ; statut hors de sa bande : refusé",
             "lecture seule : mesure et dit, ne change rien", "à la demande ; chaque nuit dans le rapport", "aucun",
             "un rapport par appel", "dans docs/GOUVERNANCE_ETAT.md", 3, ("trendguard/gouvernance.py",)),
    Contract("Observation.v1", "une observation de la perception : source, modalité, rang, date du fait, "
             "provenance", "perception (perception.py)", "perception (fusion), rapport", "état du bot, caches de bougies",
             "l'observation", "sans source ou sans provenance : refusée ; date illisible : refusée ; rang hors de 1 à 4 : "
             "refusé", "lecture seule", "à chaque perception", "aucun", "identifiant tiré du contenu",
             "dans docs/PERCEPTION_ETAT.md", 2, ("trendguard/perception.py",)),
    Contract("PerceptionReport.v1", "perception et observations multi-sources : observations alignées dans le temps, "
             "faits confirmés ou en conflit (la source de plus haut rang l'emporte), inconnus dits, manifeste des "
             "dépendances", "perception (perception.py)", "rapport, Rachelle, vous", "état du bot, caches de bougies",
             "faits, conflits, inconnus, dépendances, note",
             "fait sans source : refusé (hallucination) ; dépendance interdite : refusée ; P0 : NOT_READY",
             "lecture seule : la perception observe, elle ne décide pas", "à la demande ; chaque nuit dans le rapport",
             "aucun", "un rapport par appel", "dans docs/PERCEPTION_ETAT.md", 3, ("trendguard/perception.py",)),
    Contract("TwinReport.v1", "jumeau numérique et simulation : le paper rejoué par la boucle de backtest, "
             "Monte-Carlo dont la convergence est vérifiée, crises rejouées, panne injectée, sensibilité aux réglages",
             "jumeau (jumeau.py)", "rapport, Rachelle, vous", "état du paper, cours en cache, réglages",
             "synchronisation, Monte-Carlo, crises, sensibilité, note",
             "Monte-Carlo non convergé : REJECTED ; écriture dans la production : refusée ; P0 : REJECTED",
             "lecture seule : une simulation n'est jamais une observation", "à la demande ; chaque nuit dans le rapport",
             "aucun", "même graine, mêmes données : même résultat", "dans docs/JUMEAU_ETAT.md", 3,
             ("trendguard/jumeau.py",)),
    Contract("PlanReport.v1", "mission, objectifs et plan : objectifs mesurables (critère, état, qui agit, "
             "dépendances), chemin critique, estimation de l'ouverture de la porte du réel en fourchette, vos "
             "actions", "objectifs (objectifs.py)", "rapport, Rachelle, vous", "porte du réel, acceptation du paper, "
             "état du bot, moteur d'autorisation", "objectifs, chemin critique, estimation, actions, note",
             "exécution automatique : refusée ; fourchette désordonnée : refusée ; P0 : NOT_READY",
             "lecture seule : un plan ne lance rien", "à la demande ; chaque nuit dans le rapport", "aucun",
             "un plan par appel", "dans docs/PLAN.md", 3, ("trendguard/objectifs.py",)),
    Contract("HealthReport.v1", "rapport quotidien et centre de sécurité", "rapport (report.py)",
             "vous (e-mail, panneau)", "état du bot, PC, journal, GitHub", "constats conformes, à corriger, informations",
             "source illisible : information", "lecture seule", "00:30 UTC", "rattrapé au retour du PC",
             "un rapport par jour", "rapports gardés 14 jours", 4, ("trendguard/report.py",)),
)


CONVENTIONS = (
    "Identifiants : UUID v4 pour les nouveaux contrats (messages, appels aux IA) ; les identifiants lisibles "
    "existants restent (décision `D-2026-10-06`, clé d'achat `jour:crypto:BUY`).",
    "Corrélation : l'identifiant de la décision relie le contrôle du risque, l'autorisation, l'ordre et la "
    "vente ; la cause (`causation_id`) dit quel événement a provoqué le suivant.",
    "Dates : UTC, ISO-8601 avec fuseau ; une heure sans fuseau est refusée.",
    "Versions : MAJEUR.MINEUR.CORRECTIF ; une évolution incompatible change le MAJEUR et fournit sa "
    "migration (ErrorEnvelope v1 → v2), jamais en silence.",
    "Classification : PUBLIC, INTERNAL, CONFIDENTIAL, SENSITIVE, RESTRICTED, SECRET, LOCAL_ONLY ; LOCAL_ONLY "
    "ne sort jamais du PC.",
    "Montants : `Money` (décimal exact et devise) aux frontières (journal d'audit) ; le moteur de trading v29 "
    "calcule en flottants arrondis à la précision de Binance.",
    "Unités : dans le nom du champ (`_usdt`, `_ms`, `_pct` en pour cent) ; un taux interne est une fraction "
    "(`risk_pct = 0.01` pour 1 %).",
    "Inconnu n'est pas zéro : une valeur inconnue est vide (`None`), jamais 0 ni faux (jetons non donnés par "
    "un fournisseur, rendement attendu).",
    "Confiance : un score de 0 à 1 avec sa méthode ; jamais une probabilité d'avoir raison, jamais une "
    "autorisation.",
    "Immuable : décisions, contrôles du risque, exécutions, avis du comité, appels aux IA et audit sont en "
    "ajout seulement ; une correction est une nouvelle ligne.",
    "Validation : `contrats.validate(schéma, données)` refuse un champ inconnu, absent, du mauvais type, hors "
    "bornes ou d'une valeur non permise ; rien n'est corrigé en silence.",
)


def contract(contract_id: str) -> Contract:
    """Un contrat du registre par son identifiant (KeyError s'il n'existe pas)."""
    for c in REGISTRY:
        if c.contract_id == contract_id:
            return c
    raise KeyError(contract_id)


def render() -> str:
    """docs/CONTRATS.md : la matrice des contrats et la fiche de chacun."""
    lines = ["# Contrats entre les modules de TrendGuard", "",
             "Tiré du registre `trendguard/contrats.py` (`python -m trendguard.contrats` le réécrit) ; un test "
             "vérifie que ce document et le registre restent identiques.", "",
             "| Contrat | Producteur (propriétaire) | Consommateurs | Version | Classification | Niveau |",
             "| --- | --- | --- | --- | --- | --- |"]
    for c in sorted(REGISTRY, key=lambda c: (c.level, c.contract_id)):
        lines.append(f"| `{c.contract_id}` | {c.producer} | {c.consumer} | {c.version} | {c.classification} "
                     f"| {LEVELS[c.level]} |")
    lines += ["", "## Conventions communes", ""] + [f"- {x}" for x in CONVENTIONS]
    for c in sorted(REGISTRY, key=lambda c: (c.level, c.contract_id)):
        lines += ["", f"## {c.contract_id}", "", f"{c.purpose[:1].upper()}{c.purpose[1:]}.", "",
                  "| Rubrique | Contrat |", "| --- | --- |"]
        for label, value in (("Producteur", c.producer), ("Consommateur", c.consumer), ("Entrée", c.inputs),
                             ("Sortie", c.outputs), ("Erreurs", c.errors), ("Droits", c.permissions),
                             ("Délai", c.timeout), ("Nouveaux essais", c.retry), ("Unicité", c.idempotency),
                             ("Trace (audit)", c.audit), ("Fichiers", ", ".join(f"`{f}`" for f in c.files))):
            lines.append(f"| {label} | {value} |")
    return "\n".join(lines) + "\n"


def main(argv: Optional[List[str]] = None) -> int:
    """Réécrit docs/CONTRATS.md à partir du registre."""
    import pathlib
    path = pathlib.Path(__file__).resolve().parent.parent / "docs" / "CONTRATS.md"
    path.write_text(render(), encoding="utf-8", newline="\n")
    print(f"{path} réécrit ({len(REGISTRY)} contrats)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
