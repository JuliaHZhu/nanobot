"""Strategy effectiveness: an append-only record of what worked.

A strategy is a procedure (often a skill) plus a record of what happened when it
was used. That record is append-only for the same reason the evidence ledger is:
a strategy that failed must not be quietly rewritten into one that worked.

Ranking uses the **Wilson lower bound** rather than the raw win rate. A raw rate
treats 2/2 and 90/100 as comparable, which is exactly the mistake a research log
should not make: two lucky tries must not outrank a hundred honest ones. The
lower bound also makes decisions mechanical 鈥?`pick`, `neutral`, `avoid` 鈥?so the
verdict does not depend on the model's mood.

Everything here is local and deterministic; nothing calls a model.
"""

from __future__ import annotations

import math
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

STRATEGY_DIR_NAME = "strategies"
STRATEGY_DB_NAME = "strategies.sqlite3"
OUTCOMES = ("win", "loss")
Z = 1.96
PICK_AT = 0.60
AVOID_AT = 0.40

_SCHEMA = """
CREATE TABLE IF NOT EXISTS attempts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    strategy TEXT NOT NULL,
    outcome TEXT NOT NULL,
    context TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_strategy ON attempts(strategy);
CREATE TRIGGER IF NOT EXISTS attempts_no_update
BEFORE UPDATE ON attempts
BEGIN
    SELECT RAISE(ABORT, 'strategy log is append-only');
END;
CREATE TRIGGER IF NOT EXISTS attempts_no_delete
BEFORE DELETE ON attempts
BEGIN
    SELECT RAISE(ABORT, 'strategy log is append-only');
END;
"""


@dataclass(frozen=True, slots=True)
class Attempt:
    id: int
    strategy: str
    outcome: str
    context: str
    created_at: str


@dataclass(frozen=True, slots=True)
class Effectiveness:
    strategy: str
    wins: int
    losses: int

    @property
    def attempts(self) -> int:
        return self.wins + self.losses

    @property
    def rate(self) -> float:
        return self.wins / self.attempts if self.attempts else 0.0

    def interval(self) -> tuple[float, float]:
        """Wilson score interval at 95%, which stays sane on small samples."""
        total = self.attempts
        if total == 0:
            return 0.0, 1.0
        p = self.rate
        denominator = 1 + Z * Z / total
        centre = p + Z * Z / (2 * total)
        margin = Z * math.sqrt(p * (1 - p) / total + Z * Z / (4 * total * total))
        return max(0.0, (centre - margin) / denominator), min(1.0, (centre + margin) / denominator)

    @property
    def lower_bound(self) -> float:
        return self.interval()[0]

    @property
    def upper_bound(self) -> float:
        return self.interval()[1]

    @property
    def verdict(self) -> str:
        if self.attempts == 0:
            return "untested"
        if self.lower_bound >= PICK_AT:
            return "pick"
        if self.upper_bound <= AVOID_AT:
            return "avoid"
        return "neutral"

    def as_dict(self) -> dict[str, object]:
        low, high = self.interval()
        return {
            "strategy": self.strategy,
            "wins": self.wins,
            "losses": self.losses,
            "attempts": self.attempts,
            "rate": round(self.rate, 3),
            "lower_bound": round(low, 3),
            "upper_bound": round(high, 3),
            "verdict": self.verdict,
        }


class StrategyStore:
    """Append-only effectiveness log for one workspace."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).expanduser()
        self.path = self.workspace / STRATEGY_DIR_NAME / STRATEGY_DB_NAME
        self._lock = threading.RLock()
        self._connection: sqlite3.Connection | None = None

    def _connect(self) -> sqlite3.Connection:
        with self._lock:
            if self._connection is not None:
                return self._connection
            self.path.parent.mkdir(parents=True, exist_ok=True)
            connection = sqlite3.connect(
                self.path, timeout=10.0, isolation_level=None, check_same_thread=False
            )
            connection.row_factory = sqlite3.Row
            connection.executescript(_SCHEMA)
            try:
                connection.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError:
                # A concurrent process may hold the lock; the default journal is fine.
                pass
            self._connection = connection
            return connection

    def close(self) -> None:
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def __enter__(self) -> "StrategyStore":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def record(self, strategy: str, outcome: str, *, context: str = "") -> Attempt:
        clean_strategy = strategy.strip()
        if not clean_strategy:
            raise ValueError("strategy name is required")
        clean_outcome = outcome.strip().lower()
        if clean_outcome not in OUTCOMES:
            raise ValueError(f"outcome must be one of {OUTCOMES}")
        created_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            cursor = self._connect().execute(
                "INSERT INTO attempts(strategy, outcome, context, created_at) VALUES (?, ?, ?, ?)",
                (clean_strategy, clean_outcome, context.strip(), created_at),
            )
            attempt_id = int(cursor.lastrowid or 0)
        return Attempt(
            id=attempt_id,
            strategy=clean_strategy,
            outcome=clean_outcome,
            context=context.strip(),
            created_at=created_at,
        )

    def attempts(self, strategy: str | None = None) -> list[Attempt]:
        query = "SELECT id, strategy, outcome, context, created_at FROM attempts"
        params: tuple[object, ...] = ()
        if strategy is not None:
            query += " WHERE strategy = ?"
            params = (strategy.strip(),)
        query += " ORDER BY id"
        with self._lock:
            rows = self._connect().execute(query, params).fetchall()
        return [
            Attempt(
                id=int(row["id"]),
                strategy=str(row["strategy"]),
                outcome=str(row["outcome"]),
                context=str(row["context"]),
                created_at=str(row["created_at"]),
            )
            for row in rows
        ]

    def effectiveness(self, strategy: str) -> Effectiveness:
        attempts = self.attempts(strategy)
        wins = sum(1 for attempt in attempts if attempt.outcome == "win")
        return Effectiveness(strategy=strategy.strip(), wins=wins, losses=len(attempts) - wins)

    def strategies(self) -> list[str]:
        with self._lock:
            rows = self._connect().execute(
                "SELECT DISTINCT strategy FROM attempts ORDER BY strategy"
            ).fetchall()
        return [str(row["strategy"]) for row in rows]

    def ranking(self) -> list[Effectiveness]:
        """Best-evidenced first: lower bound desc, then attempts desc, then name."""
        scored = [self.effectiveness(name) for name in self.strategies()]
        scored.sort(key=lambda item: (-item.lower_bound, -item.attempts, item.strategy))
        return scored

    def avoided(self) -> list[Effectiveness]:
        """Strategies whose record says stop 鈥?the accumulated '绂佸尯'."""
        return [item for item in self.ranking() if item.verdict == "avoid"]
