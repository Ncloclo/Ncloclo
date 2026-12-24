"""
Socle de données du bot (prompt maître, étape 3 ; docs/DONNEES.md) : le
journal financier, en tables reliées, dans la base du bot.

    décision du jour → signal → contrôle du risque → ordre → exécution → trade

Chaque trade remonte ainsi jusqu'à sa décision, au contrôle du risque et à
l'autorisation qui l'ont permis, au signal, à la version de la stratégie et
à la qualité des données du jour (lignée financière, `lineage`).

Règles du socle :
- tables du domaine « fin_ », écrites par ce module seul (dépôt unique :
  aucun autre module n'y écrit de SQL ; un test le vérifie) ;
- clés, clés étrangères, contraintes CHECK et UNIQUE dans la base elle-même ;
  une même intention d'achat ne peut pas produire deux ordres (clé
  d'unicité) ; contrôles du risque et exécutions en ajout seulement
  (déclencheurs qui refusent toute modification ou suppression) ;
- dates en UTC (ISO 8601) ; identifiants uniques (UUID pour les ordres, les
  exécutions et les trades) ;
- schéma versionné par des migrations numérotées, chacune avec son retour
  arrière et son empreinte : une migration déjà appliquée puis modifiée est
  refusée (non-régression).

Pas de table de positions : leur source de vérité reste le portefeuille du
bot (paper) ou Binance (réel) ; une seconde vérité serait concurrente. Une
position ouverte est un ordre d'achat exécuté sans trade de sortie.
"""

from __future__ import annotations

import argparse
import dataclasses
import functools
import hashlib
import json
import pathlib
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Sequence, Tuple

import v29

DATA_SOURCE = "Binance, bougies journalières clôturées (klines publiques)"


class MigrationError(RuntimeError):
    """Migration appliquée puis modifiée, ou retour arrière impossible."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    up: Tuple[str, ...]
    down: Tuple[str, ...]

    @property
    def checksum(self) -> str:
        return hashlib.sha256("\n".join(self.up).encode("utf-8")).hexdigest()[:16]


def _append_only(table: str) -> Tuple[str, ...]:
    return tuple(f"CREATE TRIGGER {table}_{op}_refuse BEFORE {op.upper()} ON {table} "
                 f"BEGIN SELECT RAISE(ABORT, '{table} : ajout seulement'); END"
                 for op in ("update", "delete"))


MIGRATIONS: Tuple[Migration, ...] = (
    Migration(1, "journal financier", up=(
        """CREATE TABLE fin_strategy_versions (
            id TEXT PRIMARY KEY,
            params TEXT NOT NULL CHECK (json_valid(params)),
            code_version TEXT NOT NULL,
            first_seen TEXT NOT NULL)""",
        """CREATE TABLE fin_decisions (
            id TEXT PRIMARY KEY,
            day TEXT NOT NULL UNIQUE CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            mode TEXT NOT NULL CHECK (mode IN ('paper', 'live')),
            strategy_version_id TEXT NOT NULL REFERENCES fin_strategy_versions(id),
            bull INTEGER NOT NULL CHECK (bull IN (0, 1)),
            regime TEXT,
            equity REAL NOT NULL CHECK (equity >= 0),
            halted INTEGER NOT NULL CHECK (halted IN (0, 1)),
            safe_mode INTEGER NOT NULL CHECK (safe_mode IN (0, 1)),
            garde_blocked TEXT NOT NULL CHECK (json_valid(garde_blocked)),
            data_quality REAL CHECK (data_quality IS NULL OR data_quality BETWEEN 0 AND 100),
            data_source TEXT NOT NULL,
            created_at TEXT NOT NULL)""",
        """CREATE TABLE fin_signals (
            id INTEGER PRIMARY KEY,
            decision_id TEXT NOT NULL REFERENCES fin_decisions(id),
            asset TEXT NOT NULL,
            direction TEXT NOT NULL CHECK (direction IN ('LONG', 'EXIT')),
            close REAL CHECK (close IS NULL OR close > 0),
            breakout_level REAL,
            momentum REAL,
            volatility REAL,
            outcome TEXT NOT NULL,
            detail TEXT,
            UNIQUE (decision_id, asset, direction))""",
        """CREATE TABLE fin_risk_checks (
            id TEXT PRIMARY KEY,
            decision_id TEXT NOT NULL REFERENCES fin_decisions(id),
            asset TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('APPROVED', 'APPROVED_WITH_LIMIT', 'REVIEW', 'REJECTED',
                                                   'EMERGENCY_BLOCK')),
            qty REAL NOT NULL CHECK (qty >= 0),
            expected_loss REAL NOT NULL CHECK (expected_loss >= 0),
            open_risk_pct REAL NOT NULL,
            exposure_pct REAL NOT NULL,
            checks TEXT NOT NULL CHECK (json_valid(checks)),
            reasons TEXT NOT NULL CHECK (json_valid(reasons)),
            authorization_id TEXT,
            policy_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            CHECK (status = 'APPROVED' OR authorization_id IS NULL))""",
        *_append_only("fin_risk_checks"),
        """CREATE TABLE fin_orders (
            id TEXT PRIMARY KEY,
            decision_id TEXT REFERENCES fin_decisions(id),
            risk_check_id TEXT REFERENCES fin_risk_checks(id),
            authorization_id TEXT,
            idempotency_key TEXT NOT NULL UNIQUE,
            asset TEXT NOT NULL,
            side TEXT NOT NULL CHECK (side IN ('BUY', 'SELL')),
            qty REAL NOT NULL CHECK (qty > 0),
            price REAL NOT NULL CHECK (price > 0),
            stop REAL,
            mode TEXT NOT NULL CHECK (mode IN ('paper', 'live')),
            status TEXT NOT NULL CHECK (status IN ('FILLED', 'SENT', 'REJECTED')),
            reason TEXT,
            created_at TEXT NOT NULL,
            CHECK (side = 'SELL' OR (decision_id IS NOT NULL AND risk_check_id IS NOT NULL
                                     AND authorization_id IS NOT NULL)))""",
        """CREATE TABLE fin_executions (
            id TEXT PRIMARY KEY,
            order_id TEXT NOT NULL REFERENCES fin_orders(id),
            qty REAL NOT NULL CHECK (qty > 0),
            price REAL NOT NULL CHECK (price > 0),
            fees REAL NOT NULL CHECK (fees >= 0),
            executed_at TEXT NOT NULL)""",
        *_append_only("fin_executions"),
        """CREATE TABLE fin_trades (
            id TEXT PRIMARY KEY,
            entry_order_id TEXT REFERENCES fin_orders(id),
            exit_order_id TEXT NOT NULL UNIQUE REFERENCES fin_orders(id),
            asset TEXT NOT NULL,
            opened_at TEXT,
            closed_at TEXT NOT NULL,
            entry REAL,
            exit REAL,
            pnl REAL NOT NULL,
            r REAL,
            mfe_r REAL,
            mae_r REAL,
            slippage_pct REAL,
            regime TEXT,
            lesson TEXT,
            reason TEXT NOT NULL)""",
        "CREATE INDEX fin_signals_decision ON fin_signals(decision_id)",
        "CREATE INDEX fin_risk_checks_decision ON fin_risk_checks(decision_id)",
        "CREATE INDEX fin_risk_checks_asset ON fin_risk_checks(asset, created_at)",
        "CREATE INDEX fin_orders_decision ON fin_orders(decision_id)",
        "CREATE INDEX fin_orders_asset ON fin_orders(asset, side, status)",
        "CREATE INDEX fin_executions_order ON fin_executions(order_id)",
        "CREATE INDEX fin_trades_entry ON fin_trades(entry_order_id)",
        "CREATE INDEX fin_trades_closed ON fin_trades(closed_at)",
    ), down=(
        "DROP TABLE IF EXISTS fin_trades", "DROP TABLE IF EXISTS fin_executions",
        "DROP TABLE IF EXISTS fin_orders", "DROP TABLE IF EXISTS fin_risk_checks",
        "DROP TABLE IF EXISTS fin_signals", "DROP TABLE IF EXISTS fin_decisions",
        "DROP TABLE IF EXISTS fin_strategy_versions",
    )),
    Migration(2, "avis du comité d'agents", up=(
        """CREATE TABLE fin_committee_views (
            id INTEGER PRIMARY KEY,
            decision_id TEXT NOT NULL REFERENCES fin_decisions(id),
            asset TEXT NOT NULL,
            recommendation TEXT NOT NULL CHECK (recommendation IN ('ACHAT', 'CONSERVER', 'ATTENDRE',
                                                                   'PAS_DE_TRADE', 'PLUS_DE_RECHERCHE', 'BLOCAGE')),
            consensus REAL NOT NULL CHECK (consensus BETWEEN -100 AND 100),
            disagreement TEXT NOT NULL CHECK (disagreement IN ('LOW', 'MEDIUM', 'HIGH')),
            reasons TEXT NOT NULL CHECK (json_valid(reasons)),
            votes TEXT NOT NULL CHECK (json_valid(votes)),
            agents_version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (decision_id, asset))""",
        *_append_only("fin_committee_views"),
        "CREATE INDEX fin_committee_views_decision ON fin_committee_views(decision_id)",
    ), down=("DROP TABLE IF EXISTS fin_committee_views",)),
    # Spécification des contrats de données (§42) : la date limite des
    # données d'une décision, pour prouver qu'elle n'a pas regardé le futur.
    Migration(3, "date limite des données de chaque décision", up=(
        "ALTER TABLE fin_decisions ADD COLUMN data_cutoff_at TEXT "
        "CHECK (data_cutoff_at IS NULL OR data_cutoff_at <= date(day, '+1 day') || 'T00:00:00+00:00')",
    ), down=("ALTER TABLE fin_decisions DROP COLUMN data_cutoff_at",)),
    # Étape 7 : magasin d'indicateurs, prévisions et leur évaluation, analyses
    # du cœur financier (consultatif), en ajout seulement.
    Migration(4, "cœur d'intelligence financière", up=(
        """CREATE TABLE fin_features (
            id INTEGER PRIMARY KEY,
            day TEXT NOT NULL CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            asset TEXT NOT NULL,
            name TEXT NOT NULL,
            value REAL,
            version TEXT NOT NULL,
            data_cutoff_at TEXT NOT NULL CHECK (data_cutoff_at <= date(day, '+1 day') || 'T00:00:00+00:00'),
            created_at TEXT NOT NULL,
            UNIQUE (day, asset, name, version))""",
        *_append_only("fin_features"),
        "CREATE INDEX fin_features_asset ON fin_features(asset, day)",
        """CREATE TABLE fin_forecasts (
            id INTEGER PRIMARY KEY,
            day TEXT NOT NULL CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            asset TEXT NOT NULL,
            horizon_days INTEGER NOT NULL CHECK (horizon_days > 0),
            due_day TEXT NOT NULL CHECK (due_day > day),
            p_up REAL NOT NULL CHECK (p_up BETWEEN 0 AND 1),
            ci_low REAL NOT NULL CHECK (ci_low BETWEEN 0 AND p_up),
            ci_high REAL NOT NULL CHECK (ci_high BETWEEN p_up AND 1),
            expected_return REAL,
            cases INTEGER NOT NULL CHECK (cases >= 0),
            close REAL NOT NULL CHECK (close > 0),
            version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (day, asset, horizon_days, version))""",
        *_append_only("fin_forecasts"),
        "CREATE INDEX fin_forecasts_due ON fin_forecasts(due_day)",
        """CREATE TABLE fin_forecast_evaluations (
            forecast_id INTEGER PRIMARY KEY REFERENCES fin_forecasts(id),
            actual_return REAL NOT NULL,
            hit INTEGER NOT NULL CHECK (hit IN (0, 1)),
            brier REAL NOT NULL CHECK (brier BETWEEN 0 AND 1),
            evaluated_at TEXT NOT NULL)""",
        *_append_only("fin_forecast_evaluations"),
        """CREATE TABLE fin_analyses (
            id INTEGER PRIMARY KEY,
            day TEXT NOT NULL CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            asset TEXT NOT NULL,
            recommendation TEXT NOT NULL CHECK (recommendation IN ('BUY_SIGNAL', 'WATCH', 'NO_TRADE')),
            reasons TEXT NOT NULL CHECK (json_valid(reasons)),
            opportunity REAL CHECK (opportunity IS NULL OR opportunity BETWEEN 0 AND 1),
            version TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE (day, asset, version))""",
        *_append_only("fin_analyses"),
    ), down=("DROP TABLE IF EXISTS fin_analyses", "DROP TABLE IF EXISTS fin_forecast_evaluations",
             "DROP TABLE IF EXISTS fin_forecasts", "DROP TABLE IF EXISTS fin_features")),
    # Étape 11 : chaque évaluation du moteur de risque, avant et après les
    # achats du jour, en ajout seulement (reconstitution et calibrage).
    Migration(5, "moteur de risque", up=(
        """CREATE TABLE fin_risk_assessments (
            id INTEGER PRIMARY KEY,
            assessment_id TEXT NOT NULL UNIQUE,
            day TEXT NOT NULL CHECK (day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
            phase TEXT NOT NULL CHECK (phase IN ('PRE', 'POST')),
            mode TEXT NOT NULL,
            state TEXT NOT NULL CHECK (state IN ('RISK_NORMAL', 'RISK_WARNING', 'RISK_HIGH', 'RISK_CRITICAL',
                                                 'RISK_BLOCKED')),
            approval TEXT NOT NULL CHECK (approval IN ('RISK_APPROVED', 'RISK_APPROVED_WITH_LIMIT', 'RISK_RESTRICTED',
                                                       'RISK_BLOCKED')),
            score REAL NOT NULL CHECK (score BETWEEN 0 AND 1),
            confidence REAL NOT NULL CHECK (confidence BETWEEN 0 AND 1),
            equity REAL NOT NULL CHECK (equity >= 0),
            var95_pct REAL,
            es95_pct REAL,
            var99_pct REAL,
            es99_pct REAL,
            stress_worst_pct REAL,
            budget_used REAL,
            drawdown_pct REAL,
            details TEXT NOT NULL CHECK (json_valid(details)),
            model_version TEXT NOT NULL,
            data_hash TEXT NOT NULL,
            expires_at TEXT NOT NULL CHECK (expires_at > created_at),
            created_at TEXT NOT NULL,
            UNIQUE (day, phase, mode, model_version))""",
        *_append_only("fin_risk_assessments"),
        "CREATE INDEX fin_risk_assessments_day ON fin_risk_assessments(mode, day)",
    ), down=("DROP TABLE IF EXISTS fin_risk_assessments",)),
)


@dataclass(frozen=True)
class Table:
    """Fiche d'une table (règle de l'étape 3 : pourquoi elle existe, qui la
    possède, la lit, la modifie, quel contrat la protège, combien de temps)."""
    name: str
    purpose: str
    readers: str
    writers: str
    contract: str
    retention: str
    index_reason: str = ""


TABLES: Tuple[Table, ...] = (
    Table("fin_schema_migrations", "version du schéma : migrations appliquées et leur empreinte",
          "ce module au démarrage", "ce module (migrate, rollback)", "migrations numérotées", "toujours"),
    Table("fin_strategy_versions", "registre des versions de la stratégie (réglages en vigueur, version du code)",
          "lignée, rapport", "bot, à chaque décision (nouvelle version seulement)", "EvolutionChange.v1", "toujours"),
    Table("fin_decisions", "décision du jour : marché, garde, mode sûr, arrêt d'urgence, qualité, source et date "
          "limite des données", "lignée, rapport, panneau", "bot, une fois par jour",
          "DecisionRecord.v1, NoTradeGate.v1, KillSwitch.v1, MarketData.v1",
          "toujours (une ligne par jour)"),
    Table("fin_signals", "signaux du jour (achats signalés, ventes) et ce qu'il en est advenu",
          "lignée", "bot, à la décision", "Signal.v1", "toujours", "par décision : lignée d'un trade"),
    Table("fin_risk_checks", "chaque contrôle de la porte d'exécution, approuvé ou refusé (jamais modifié)",
          "lignée, rapport", "bot (porte d'exécution), en ajout seulement", "RiskCheck.v1, ExecutionAuthorization.v1",
          "toujours", "par décision ; par crypto et date pour l'historique"),
    Table("fin_orders", "ordres d'achat (avec contrôle et autorisation) et de vente, clé d'unicité",
          "lignée, rapport", "bot (exécution)", "OrderIntent.v1, Order.v1", "toujours",
          "par décision ; par crypto, sens et état pour retrouver l'achat d'une position"),
    Table("fin_executions", "exécutions de chaque ordre : quantité, prix, frais (jamais modifiées)",
          "lignée", "bot (exécution), en ajout seulement", "Order.v1", "toujours", "par ordre"),
    Table("fin_trades", "trades clos reliés à leur ordre d'achat et de vente, analyse après trade",
          "lignée, attribution, rapport", "bot, à la vente", "TradeRecord.v1", "toujours",
          "par ordre d'achat (lignée) ; par date de clôture (bilans)"),
    Table("fin_committee_views", "avis consultatif du comité d'agents sur chaque crypto proposée par la règle "
          "(jamais modifié), pour mesurer s'il aurait aidé", "rapport, diagnostic", "bot, à la décision, en ajout "
          "seulement", "CommitteeView.v1", "toujours", "par décision : avis du jour"),
    Table("fin_features", "magasin d'indicateurs versionnés de chaque crypto, avec la fin de leurs données",
          "analyses, études", "bot, à la décision, en ajout seulement", "Feature.v1", "toujours",
          "par crypto : son historique d'indicateurs"),
    Table("fin_forecasts", "prévisions de fréquence à 30 jours de chaque crypto", "calibration, rapport",
          "bot, à la décision, en ajout seulement", "Forecast.v1", "toujours", "par échéance : prévisions à évaluer"),
    Table("fin_forecast_evaluations", "chaque prévision comparée au résultat (réussite, score de Brier)",
          "calibration, rapport", "bot, à l'échéance, en ajout seulement", "Forecast.v1", "toujours"),
    Table("fin_analyses", "analyse du jour de chaque crypto : signal, à surveiller ou pas de trade, et pourquoi",
          "rapport, Rachelle", "bot, à la décision, en ajout seulement", "FinancialAnalysis.v1", "toujours"),
    Table("fin_risk_assessments", "évaluation du risque du portefeuille avant et après les achats du jour : VaR, "
          "ES, stress, budget, baisse, note, état, décision, détails, fin de validité (jamais modifiée)",
          "moteur de risque (calibrage de la VaR), rapport", "bot, à la décision, en ajout seulement",
          "RiskAssessment.v1", "toujours", "par mode et par jour : VaR annoncée contre résultat du lendemain"),
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _json(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)


class Journal:
    """Le journal financier (dépôt du domaine « fin_ ») : migrations,
    écritures en transaction, lignée et contrôles d'intégrité."""

    def __init__(self, path: str, code_version: str = "inconnue", readonly: bool = False):
        self.path = path or ":memory:"
        self.code_version = code_version
        self.readonly = readonly
        if readonly:                    # rapport, panneau : lecture seule, aucune migration
            uri = pathlib.Path(self.path).resolve().as_uri() + "?mode=ro"
            self.conn = sqlite3.connect(uri, uri=True, timeout=30, isolation_level=None)
        else:
            self.conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=30000")
        if not readonly:
            if self.path != ":memory:":
                self.conn.execute("PRAGMA journal_mode=WAL")
            self.migrate()

    def close(self) -> None:
        self.conn.close()

    # ---- migrations ----

    def _tx(self) -> "_Tx":
        return _Tx(self.conn)

    def applied(self) -> Dict[int, str]:
        """Migrations appliquées : version → empreinte."""
        exists = self.conn.execute("SELECT 1 FROM sqlite_master WHERE name='fin_schema_migrations'").fetchone()
        if not exists:
            if self.readonly:
                return {}
            self.conn.execute("CREATE TABLE fin_schema_migrations (version INTEGER PRIMARY KEY, "
                              "name TEXT NOT NULL, checksum TEXT NOT NULL, applied_at TEXT NOT NULL)")
        return {r["version"]: r["checksum"] for r in self.conn.execute("SELECT * FROM fin_schema_migrations")}

    def migrate(self, migrations: Sequence[Migration] = MIGRATIONS) -> List[int]:
        """Applique les migrations manquantes, dans l'ordre, chacune en une
        transaction ; refuse une migration appliquée puis modifiée."""
        done = self.applied()
        for m in migrations:
            if m.version in done and done[m.version] != m.checksum:
                raise MigrationError(f"migration {m.version} ({m.name}) modifiée après son application")
        new = []
        for m in sorted(migrations, key=lambda m: m.version):
            if m.version in done:
                continue
            with self._tx():
                for sql in m.up:
                    self.conn.execute(sql)
                self.conn.execute("INSERT INTO fin_schema_migrations VALUES (?,?,?,?)",
                                  (m.version, m.name, m.checksum, _now()))
            new.append(m.version)
        return new

    def rollback(self, to_version: int, migrations: Sequence[Migration] = MIGRATIONS) -> List[int]:
        """Retour arrière jusqu'à la version `to_version` (0 : schéma vide)."""
        done = self.applied()
        undone = []
        for m in sorted(migrations, key=lambda m: -m.version):
            if m.version <= to_version or m.version not in done:
                continue
            with self._tx():
                for sql in m.down:
                    self.conn.execute(sql)
                self.conn.execute("DELETE FROM fin_schema_migrations WHERE version=?", (m.version,))
            undone.append(m.version)
        return undone

    # ---- écritures (une transaction chacune) ----

    def strategy_version(self, params: Dict[str, Any]) -> str:
        """Version de la stratégie (empreinte des réglages et du code),
        enregistrée la première fois qu'elle sert."""
        body = _json(params)
        sid = "S-" + hashlib.sha256(f"{body}|{self.code_version}".encode("utf-8")).hexdigest()[:12]
        with self._tx():
            self.conn.execute("INSERT OR IGNORE INTO fin_strategy_versions VALUES (?,?,?,?)",
                              (sid, body, self.code_version, _now()))
        return sid

    def record_decision(self, day: str, mode: str, params: Dict[str, Any], bull: bool, regime: Optional[str],
                        equity: float, halted: bool, safe_mode: bool, garde_blocked: Sequence[str],
                        data_quality: Optional[float], data_cutoff_at: Optional[str] = None) -> str:
        """La décision du jour (une seule par jour : la première gardée) ;
        `data_cutoff_at` : fin de la dernière bougie utilisée (UTC), jamais
        après la fin de la bougie du jour décidé (la base le refuse : pas de
        regard vers le futur)."""
        end = (datetime.fromisoformat(day) + timedelta(days=1)).strftime("%Y-%m-%dT00:00:00+00:00")
        if data_cutoff_at is not None and data_cutoff_at > end:
            raise ValueError(f"décision du {day} : données jusqu'au {data_cutoff_at}, après la bougie décidée "
                             "(regard vers le futur refusé)")
        sid = self.strategy_version(params)
        did = f"D-{day}"
        with self._tx():
            self.conn.execute(
                "INSERT OR IGNORE INTO fin_decisions (id, day, mode, strategy_version_id, bull, regime, equity, "
                "halted, safe_mode, garde_blocked, data_quality, data_source, created_at, data_cutoff_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (did, day, mode, sid, int(bool(bull)), regime, max(0.0, float(equity)), int(bool(halted)),
                 int(bool(safe_mode)), _json(list(garde_blocked)), data_quality, DATA_SOURCE, _now(),
                 data_cutoff_at))
        return did

    def record_signals(self, decision_id: str, rows: Sequence[Dict[str, Any]]) -> int:
        """Signaux du jour et leur issue (achetée, différée, refusée…)."""
        with self._tx():
            for r in rows:
                self.conn.execute(
                    "INSERT OR REPLACE INTO fin_signals (decision_id, asset, direction, close, breakout_level, "
                    "momentum, volatility, outcome, detail) VALUES (?,?,?,?,?,?,?,?,?)",
                    (decision_id, r["asset"], r["direction"], r.get("close"), r.get("breakout_level"),
                     r.get("momentum"), r.get("volatility"), r["outcome"], r.get("detail")))
        return len(rows)

    def record_risk_check(self, decision_id: str, asset: str, decision: Any, authorization: Any) -> None:
        """Un contrôle de la porte d'exécution (jamais modifié ensuite)."""
        with self._tx():
            self.conn.execute(
                "INSERT INTO fin_risk_checks VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (decision.risk_check_id, decision_id, asset, decision.status, decision.approved_size,
                 decision.expected_loss, decision.open_risk_pct, decision.exposure_pct,
                 _json([list(c) for c in decision.limit_checks]), _json(list(decision.blocking_reasons)),
                 (authorization.authorization_id or None) if decision.status == "APPROVED" else None,
                 authorization.policy_version, _now()))

    def record_order(self, key: str, asset: str, side: str, qty: float, price: float, mode: str, status: str,
                     decision_id: Optional[str] = None, risk_check_id: Optional[str] = None,
                     authorization_id: Optional[str] = None, stop: Optional[float] = None,
                     reason: str = "", fees: float = 0.0, at: Optional[str] = None) -> str:
        """Un ordre et, s'il est exécuté, son exécution, dans la même
        transaction. Idempotent : une clé déjà vue renvoie l'ordre existant
        sans rien écrire de plus, sauf un ordre resté sans réponse de Binance
        (« SENT ») et confirmé depuis."""
        row = self.conn.execute("SELECT id, status FROM fin_orders WHERE idempotency_key=?", (key,)).fetchone()
        if row and not (row["status"] == "SENT" and status == "FILLED"):
            return row["id"]
        oid = row["id"] if row else f"O-{uuid.uuid4().hex[:16]}"
        at = at or _now()
        with self._tx():
            if row:
                self.conn.execute("UPDATE fin_orders SET qty=?, price=?, status=? WHERE id=?",
                                  (float(qty), float(price), status, oid))
            else:
                self.conn.execute("INSERT INTO fin_orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                  (oid, decision_id, risk_check_id, authorization_id, key, asset, side, float(qty),
                                   float(price), stop, mode, status, reason or None, at))
            if status == "FILLED":
                self.conn.execute("INSERT INTO fin_executions VALUES (?,?,?,?,?,?)",
                                  (f"X-{uuid.uuid4().hex[:16]}", oid, float(qty), float(price),
                                   max(0.0, float(fees)), at))
        return oid

    def record_trade(self, trade: Dict[str, Any], qty: float, mode: str, fee_rate: float) -> Optional[str]:
        """La vente (ordre et exécution) et le trade clos, relié à l'ordre
        d'achat de la position quand il est connu."""
        exit_px = float(trade.get("exit") or 0.0)
        if qty <= 0 or exit_px <= 0:
            return None
        key = f"{trade['asset']}:{trade.get('entry_date') or trade['date']}:SELL"
        entry_key = (trade.get("trace") or {}).get("key")
        entry = self.conn.execute("SELECT id FROM fin_orders WHERE idempotency_key=?", (entry_key,)).fetchone() \
            if entry_key else None
        exit_id = self.record_order(key, trade["asset"], "SELL", qty, exit_px, mode, "FILLED",
                                    reason=str(trade.get("reason") or ""), fees=qty * exit_px * fee_rate,
                                    at=trade["date"])
        if self.conn.execute("SELECT 1 FROM fin_trades WHERE exit_order_id=?", (exit_id,)).fetchone():
            return None
        tid = f"T-{uuid.uuid4().hex[:16]}"
        with self._tx():
            self.conn.execute(
                "INSERT INTO fin_trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (tid, entry["id"] if entry else None, exit_id, trade["asset"], trade.get("entry_date"),
                 trade["date"], trade.get("entry"), exit_px, float(trade["pnl"]), trade.get("r"),
                 trade.get("mfe_r"), trade.get("mae_r"), trade.get("slippage_pct"), trade.get("regime"),
                 trade.get("lesson"), str(trade.get("reason") or "")))
        return tid

    # ---- lecture ----

    def trades_opened(self) -> List[Tuple[str, str, str]]:
        """(identifiant, crypto, ouverture) de chaque trade du journal."""
        return [(r["id"], r["asset"], r["opened_at"]) for r in
                self.conn.execute("SELECT id, asset, opened_at FROM fin_trades ORDER BY opened_at").fetchall()]

    def decisions(self, limit: int = 365) -> List[Dict[str, Any]]:
        """Les dernières décisions, de la plus ancienne à la plus récente :
        lecture du marché, capital, arrêt d'urgence, mode sûr, garde,
        qualité des données (histoire du monde, étape 25)."""
        rows = self.conn.execute("SELECT day, bull, regime, equity, halted, safe_mode, garde_blocked, data_quality "
                                 "FROM fin_decisions ORDER BY day DESC LIMIT ?", (int(limit),)).fetchall()
        out = []
        for r in reversed(rows):
            try:
                garde = bool(json.loads(r["garde_blocked"] or "[]"))
            except ValueError:
                garde = None
            out.append({"day": r["day"], "bull": bool(r["bull"]), "regime": r["regime"], "equity": r["equity"],
                        "halted": bool(r["halted"]), "safe_mode": bool(r["safe_mode"]), "garde": garde,
                        "data_quality": r["data_quality"]})
        return out

    def first_decision_at(self) -> Optional[str]:
        """Date de la première décision journalisée (mise en service du journal)."""
        return self.conn.execute("SELECT MIN(created_at) FROM fin_decisions").fetchone()[0]

    def lineage(self, trade_id: str) -> Dict[str, Any]:
        """La lignée financière d'un trade : vente, achat, contrôle du
        risque, décision, version de la stratégie, signal, données."""
        q = lambda sql, *a: self.conn.execute(sql, a).fetchone()  # noqa: E731
        t = q("SELECT * FROM fin_trades WHERE id=?", trade_id)
        if t is None:
            raise KeyError(trade_id)
        out: Dict[str, Any] = {"trade": dict(t), "exit_order": dict(q("SELECT * FROM fin_orders WHERE id=?",
                                                                       t["exit_order_id"]))}
        if t["entry_order_id"]:
            o = q("SELECT * FROM fin_orders WHERE id=?", t["entry_order_id"])
            out["entry_order"] = dict(o)
            out["executions"] = [dict(r) for r in self.conn.execute(
                "SELECT * FROM fin_executions WHERE order_id IN (?,?)", (o["id"], t["exit_order_id"]))]
            out["risk_check"] = dict(q("SELECT * FROM fin_risk_checks WHERE id=?", o["risk_check_id"]))
            d = q("SELECT * FROM fin_decisions WHERE id=?", o["decision_id"])
            out["decision"] = dict(d)
            out["strategy"] = dict(q("SELECT * FROM fin_strategy_versions WHERE id=?", d["strategy_version_id"]))
            s = q("SELECT * FROM fin_signals WHERE decision_id=? AND asset=? AND direction='LONG'", d["id"], t["asset"])
            out["signal"] = dict(s) if s else None
            out["data"] = {"source": d["data_source"], "quality": d["data_quality"], "day": d["day"],
                           "cutoff": d["data_cutoff_at"] if "data_cutoff_at" in d.keys() else None}
        return out

    def record_committee(self, decision_id: str, views: Sequence[Dict[str, Any]], agents_version: str) -> int:
        """Avis du comité d'agents du jour (le premier avis par crypto est
        gardé, jamais modifié)."""
        with self._tx():
            for v in views:
                self.conn.execute(
                    "INSERT OR IGNORE INTO fin_committee_views (decision_id, asset, recommendation, consensus, "
                    "disagreement, reasons, votes, agents_version, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
                    (decision_id, v["asset"], v["recommendation"], float(v["consensus"]), v["disagreement"],
                     _json(v.get("reasons") or []), _json(v.get("votes") or {}), agents_version, _now()))
        return len(views)

    def committee_record(self) -> Dict[str, Dict[str, Any]]:
        """Ce qu'a donné chaque recommandation du comité sur les trades
        réellement achetés ensuite : nombre de trades clos et R moyen."""
        rows = self.conn.execute(
            "SELECT v.recommendation AS rec, COUNT(t.id) AS n, AVG(t.r) AS r FROM fin_committee_views v "
            "JOIN fin_orders o ON o.decision_id = v.decision_id AND o.asset = v.asset AND o.side = 'BUY' "
            "JOIN fin_trades t ON t.entry_order_id = o.id GROUP BY v.recommendation").fetchall()
        views = self.conn.execute("SELECT COUNT(*) FROM fin_committee_views").fetchone()[0]
        return {"views": int(views), "by": {r["rec"]: {"trades": int(r["n"]), "avg_r": round(float(r["r"] or 0), 2)}
                                            for r in rows}}

    def record_finance(self, day: str, asset: str, features: Dict[str, Optional[float]], feature_version: str,
                       cutoff: str, analysis: Dict[str, Any], forecast: Optional[Dict[str, Any]],
                       close: Optional[float], horizon_due: Optional[str]) -> None:
        """Le cœur financier du jour pour une crypto (une transaction) :
        indicateurs, analyse et prévision ; une ligne déjà gardée n'est
        jamais remplacée."""
        now = _now()
        with self._tx():
            for name, value in features.items():
                self.conn.execute("INSERT OR IGNORE INTO fin_features (day, asset, name, value, version, "
                                  "data_cutoff_at, created_at) VALUES (?,?,?,?,?,?,?)",
                                  (day, asset, name, value, feature_version, cutoff, now))
            self.conn.execute("INSERT OR IGNORE INTO fin_analyses (day, asset, recommendation, reasons, opportunity, "
                              "version, created_at) VALUES (?,?,?,?,?,?,?)",
                              (day, asset, analysis["recommendation"], _json(list(analysis["reasons"])),
                               analysis.get("opportunity"), analysis["version"], now))
            if forecast and close and close > 0 and horizon_due:
                self.conn.execute("INSERT OR IGNORE INTO fin_forecasts (day, asset, horizon_days, due_day, p_up, "
                                  "ci_low, ci_high, expected_return, cases, close, version, created_at) "
                                  "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                  (day, asset, forecast["horizon_days"], horizon_due, forecast["p_up"],
                                   forecast["ci_low"], forecast["ci_high"], forecast["expected_return"],
                                   forecast["cases"], float(close), forecast["version"], now))

    def record_risk_assessment(self, a: Any) -> None:
        """Une évaluation du moteur de risque (RiskAssessment), gardée telle
        quelle ; la même évaluation n'est jamais remplacée."""
        m = a.metrics
        stress = m.get("stress") or []
        with self._tx():
            self.conn.execute(
                "INSERT OR IGNORE INTO fin_risk_assessments (assessment_id, day, phase, mode, state, approval, score, "
                "confidence, equity, var95_pct, es95_pct, var99_pct, es99_pct, stress_worst_pct, budget_used, "
                "drawdown_pct, details, model_version, data_hash, expires_at, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (a.assessment_id, a.day, a.phase, a.mode, a.state, a.approval, a.score, a.confidence, a.equity,
                 m.get("var95_pct"), m.get("es95_pct"), m.get("var99_pct"), m.get("es99_pct"),
                 stress[0]["loss_pct"] if stress else None, (m.get("budget") or {}).get("used"),
                 (m.get("drawdown") or {}).get("drawdown_pct"),
                 _json({"components": a.components, "limits": a.limits, "warnings": a.warnings,
                        "violations": a.violations, "alerts": a.alerts, "path": a.path}),
                 a.model_version, a.data_hash or "inconnue", a.expires_at, a.created_at))

    def risk_history(self, mode: str, limit: int = 400) -> List[Tuple[float, float]]:
        """(VaR à 95 % annoncée après les achats d'un jour, rendement réalisé
        jusqu'à l'évaluation suivante) pour le calibrage, du plus ancien au
        plus récent."""
        have = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "fin_risk_assessments" not in have:
            return []
        rows = [dict(r) for r in self.conn.execute(
            "SELECT day, phase, equity, var95_pct FROM fin_risk_assessments WHERE mode = ? ORDER BY day, phase",
            (mode,))]
        post = [r for r in rows if r["phase"] == "POST"]
        pre = {r["day"]: r for r in rows if r["phase"] == "PRE"}
        out = []
        for a, b in zip(post, post[1:]):
            nxt = pre.get(b["day"]) or b
            if a["var95_pct"] is not None and a["equity"] > 0:
                out.append((a["var95_pct"] / 100, nxt["equity"] / a["equity"] - 1))
        return out[-limit:]

    def due_forecasts(self, day: str) -> List[Dict[str, Any]]:
        """Prévisions arrivées à échéance et pas encore évaluées."""
        return [dict(r) for r in self.conn.execute(
            "SELECT f.id, f.asset, f.close, f.p_up, f.due_day FROM fin_forecasts f WHERE f.due_day <= ? AND NOT "
            "EXISTS (SELECT 1 FROM fin_forecast_evaluations e WHERE e.forecast_id = f.id) ORDER BY f.id", (day,))]

    def record_forecast_evaluation(self, forecast_id: int, actual_return: float, hit: float, brier: float) -> None:
        """Le résultat d'une prévision (jamais modifié ensuite)."""
        with self._tx():
            self.conn.execute("INSERT OR IGNORE INTO fin_forecast_evaluations VALUES (?,?,?,?,?)",
                              (int(forecast_id), float(actual_return), int(hit), float(brier), _now()))

    def forecast_outcomes(self) -> List[Tuple[float, float]]:
        """(probabilité annoncée, issue 0/1) de chaque prévision évaluée."""
        have = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "fin_forecast_evaluations" not in have:
            return []
        return [(float(r[0]), 1.0 if r[1] > 0 else 0.0) for r in self.conn.execute(
            "SELECT f.p_up, e.actual_return FROM fin_forecasts f JOIN fin_forecast_evaluations e "
            "ON e.forecast_id = f.id ORDER BY f.id")]

    def for_checks(self) -> Dict[str, Any]:
        """Ce que le diagnostic expert compare à d'autres sources : date de
        création du journal, achats exécutés, positions ouvertes, trades."""
        q = lambda sql: [dict(r) for r in self.conn.execute(sql)]  # noqa: E731
        first = q("SELECT applied_at FROM fin_schema_migrations ORDER BY version LIMIT 1")
        return {"since": first[0]["applied_at"] if first else "",
                "buys": q("SELECT idempotency_key, asset FROM fin_orders WHERE side='BUY' AND status='FILLED'"),
                "open": q("SELECT o.idempotency_key, o.asset FROM fin_orders o WHERE o.side='BUY' AND "
                          "o.status='FILLED' AND NOT EXISTS (SELECT 1 FROM fin_trades t WHERE t.entry_order_id=o.id)"),
                "trades": q("SELECT id, asset FROM fin_trades")}

    def trades(self, limit: int = 20) -> List[Dict[str, Any]]:
        """Les derniers trades du journal (les plus récents d'abord)."""
        return [dict(r) for r in self.conn.execute("SELECT * FROM fin_trades ORDER BY closed_at DESC LIMIT ?",
                                                   (limit,))]

    def counts(self) -> Dict[str, int]:
        """Lignes de chaque table (0 pour une table d'une migration pas
        encore appliquée)."""
        have = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        return {t.name: int(self.conn.execute(f"SELECT COUNT(*) FROM {t.name}").fetchone()[0])  # noqa: S608
                if t.name in have else 0 for t in TABLES}

    def verify(self) -> Dict[str, Any]:
        """Intégrité du journal : clés étrangères, achats sans contrôle ou
        sans exécution, déclencheurs d'ajout seul, migrations."""
        applied = self.applied()
        if not applied:
            return {"ok": True, "problems": [], "counts": {t.name: 0 for t in TABLES}, "schema": 0}
        problems: List[str] = []
        fk = self.conn.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            problems.append(f"{len(fk)} lien(s) orphelin(s) (clés étrangères)")
        bad = self.conn.execute("SELECT COUNT(*) FROM fin_orders o WHERE o.status='FILLED' AND NOT EXISTS "
                                "(SELECT 1 FROM fin_executions x WHERE x.order_id=o.id)").fetchone()[0]
        if bad:
            problems.append(f"{bad} ordre(s) exécuté(s) sans exécution")
        bad = self.conn.execute("SELECT COUNT(*) FROM fin_orders o JOIN fin_risk_checks r ON r.id=o.risk_check_id "
                                "WHERE o.side='BUY' AND o.status='FILLED' AND r.status <> 'APPROVED'").fetchone()[0]
        if bad:
            problems.append(f"{bad} achat(s) exécuté(s) sans contrôle approuvé")
        triggers = {r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}
        guarded = {"fin_risk_checks": 1, "fin_executions": 1, "fin_committee_views": 2, "fin_features": 4,
                   "fin_forecasts": 4, "fin_forecast_evaluations": 4, "fin_analyses": 4, "fin_risk_assessments": 5}
        for t in (name for name, version in guarded.items() if version in applied):
            if not {f"{t}_update_refuse", f"{t}_delete_refuse"} <= triggers:
                problems.append(f"{t} : protection d'ajout seul absente")
        expected = {m.version: m.checksum for m in MIGRATIONS}
        if any(expected.get(v) != c for v, c in applied.items()):
            problems.append("schéma différent des migrations du code")
        return {"ok": not problems, "problems": problems, "counts": self.counts(),
                "schema": max(applied) if applied else 0}


class _Tx:
    """Transaction explicite (BEGIN IMMEDIATE … COMMIT, annulée en cas d'erreur)."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    def __enter__(self) -> None:
        self.conn.execute("BEGIN IMMEDIATE")

    def __exit__(self, exc_type: Any, *_a: Any) -> None:
        self.conn.execute("ROLLBACK" if exc_type else "COMMIT")


def describe(v: Dict[str, Any]) -> str:
    """Le bilan de `verify`, en clair ; sans schéma (journal illisible, ou
    pas encore créé), rien n'a été compté ni vérifié."""
    if not v["schema"]:
        return " ; ".join(v["problems"]) or "aucun journal encore"
    c = v["counts"]
    text = (f"schéma v{v['schema']} ; {c['fin_decisions']} décision(s), {c['fin_risk_checks']} contrôle(s) du "
            f"risque, {c['fin_orders']} ordre(s), {c['fin_trades']} trade(s)")
    return text + (" ; intégrité vérifiée" if v["ok"] else " ; PROBLÈMES : " + " ; ".join(v["problems"]))


def catalog() -> str:
    """docs/DONNEES.md : schéma (diagramme), fiche de chaque table, colonnes
    et contraintes tirées de la base elle-même."""
    j = Journal(":memory:")
    try:
        lines = ["# Socle de données de TrendGuard (journal financier)", "",
                 "Tiré de `trendguard/donnees.py` (`python -m trendguard.donnees catalogue` le réécrit) ; un test vérifie "
                 "que ce document et le schéma restent identiques.", "",
                 "```mermaid", "erDiagram",
                 "    fin_strategy_versions ||--o{ fin_decisions : version",
                 "    fin_decisions ||--o{ fin_signals : signaux",
                 "    fin_decisions ||--o{ fin_risk_checks : controles",
                 "    fin_decisions ||--o{ fin_orders : ordres",
                 "    fin_risk_checks ||--o| fin_orders : autorise",
                 "    fin_orders ||--o{ fin_executions : executions",
                 "    fin_orders ||--o| fin_trades : achat",
                 "    fin_orders ||--|| fin_trades : vente",
                 "    fin_decisions ||--o{ fin_committee_views : avis",
                 "    fin_forecasts ||--o| fin_forecast_evaluations : evaluation", "```", ""]
        for t in TABLES:
            cols = j.conn.execute(f"PRAGMA table_info({t.name})").fetchall()
            idx = [r[1] for r in j.conn.execute(f"PRAGMA index_list({t.name})") if not r[1].startswith("sqlite_")]
            lines += [f"## `{t.name}`", "", f"{t.purpose[:1].upper()}{t.purpose[1:]}.", "",
                      "| Rubrique | |", "| --- | --- |",
                      "| Propriétaire | `trendguard/donnees.py` (domaine « fin_ ») |",
                      f"| Lue par | {t.readers} |", f"| Écrite par | {t.writers} |",
                      f"| Contrat | {t.contract} |", f"| Durée de vie | {t.retention} |",
                      f"| Index | {', '.join(f'`{i}`' for i in idx) or 'clé primaire seulement'}"
                      + (f" ({t.index_reason})" if t.index_reason else "") + " |", "",
                      "| Colonne | Type | Obligatoire | Clé |", "| --- | --- | --- | --- |"]
            for c in cols:
                lines.append(f"| `{c[1]}` | {c[2] or '—'} | {'oui' if c[3] or c[5] else 'non'} | "
                             f"{'primaire' if c[5] else ''} |")
            lines.append("")
        return "\n".join(lines)
    finally:
        j.close()


@functools.lru_cache(maxsize=None)
def code_version() -> str:
    """Version du code en service (git), lue une fois par processus."""
    from .registre import git_version
    return git_version()


def path_for(gcfg: Any) -> str:
    """Le journal vit dans la base du bot (sauvegardée chaque nuit avec elle)."""
    db = getattr(gcfg, "db_file", "") or ":memory:"
    return db


def main(argv: Optional[List[str]] = None) -> int:
    """Commande `donnees` : vérifier (défaut), lignée d'un trade, réécrire
    docs/DONNEES.md."""
    from .config import load_guard_config_from_env
    ap = argparse.ArgumentParser(description="Socle de données de TrendGuard (journal financier)")
    ap.add_argument("action", nargs="?", default="verifier", choices=["verifier", "lignee", "catalogue"])
    ap.add_argument("trade", nargs="?", default="", help="(lignee) identifiant du trade, ou rien pour le dernier")
    args = ap.parse_args(argv)
    v29.ensure_utf8_stdio()
    if args.action == "catalogue":
        path = pathlib.Path(__file__).resolve().parent.parent / "docs" / "DONNEES.md"
        path.write_text(catalog(), encoding="utf-8", newline="\n")
        print(f"{path} réécrit")
        return 0
    j = Journal(path_for(load_guard_config_from_env()))
    try:
        if args.action == "verifier":
            v = j.verify()
            print(f"Journal financier : {describe(v)}")
            return 0 if v["ok"] else 1
        tid = args.trade or next((t["id"] for t in j.trades(1)), "")
        if not tid:
            print("Aucun trade clos dans le journal pour l'instant.")
            return 0
        print(json.dumps(j.lineage(tid), ensure_ascii=False, indent=1, default=str))
        return 0
    finally:
        j.close()


def params_of(p: Any) -> Dict[str, Any]:
    """Réglages de la stratégie, écrivables dans le registre des versions."""
    return json.loads(_json(dataclasses.asdict(p)))


if __name__ == "__main__":
    raise SystemExit(main())
