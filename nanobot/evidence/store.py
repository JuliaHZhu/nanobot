"""Append-only evidence ledger.

The ledger is the only place a research claim can come from. Nothing here
stores a conclusion: it stores quotes, their provenance, and marks that say how
much a quote supports or contradicts a target. Readings are recomputed from
those events, so a conclusion can never drift away from its evidence.

Two invariants are enforced by the storage layer itself:

* rows are insert-only — ``UPDATE``/``DELETE`` abort inside SQLite;
* every evidence event must carry a verbatim quote *and* a locator, so a
  paraphrase cannot be recorded as if it were evidence.

One connection is kept per store: reopening SQLite for every append made a
10k-event ledger take minutes, and a day of work writes that many events.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

EVIDENCE_DB_NAME = "evidence.sqlite3"
EVIDENCE_DIR_NAME = "evidence"

KIND_EVIDENCE = "evidence"
KIND_MARK = "mark"
KINDS = frozenset({KIND_EVIDENCE, KIND_MARK})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    target TEXT,
    payload TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS events_kind_target ON events(kind, target);
CREATE TRIGGER IF NOT EXISTS events_no_update
BEFORE UPDATE ON events
BEGIN
    SELECT RAISE(ABORT, 'evidence store is append-only');
END;
CREATE TRIGGER IF NOT EXISTS events_no_delete
BEFORE DELETE ON events
BEGIN
    SELECT RAISE(ABORT, 'evidence store is append-only');
END;
"""

_COLUMNS = "id, kind, target, payload, occurred_at, recorded_at"


class EvidenceError(ValueError):
    """A caller tried to record something the ledger refuses."""


@dataclass(frozen=True, slots=True)
class Event:
    id: int
    kind: str
    payload: dict[str, Any]
    occurred_at: str
    recorded_at: str
    target: str | None = None

    @property
    def quote(self) -> str:
        return str(self.payload.get("quote", ""))

    @property
    def source_id(self) -> str:
        return str(self.payload.get("source_id", ""))


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def ledger_path(workspace: Path) -> Path:
    return workspace / EVIDENCE_DIR_NAME / EVIDENCE_DB_NAME


class EvidenceStore:
    """SQLite-backed append-only ledger for one workspace."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).expanduser()
        self.path = ledger_path(self.workspace)
        self._lock = threading.RLock()
        self._connection: sqlite3.Connection | None = None

    # -- plumbing -------------------------------------------------------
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
                connection.execute("PRAGMA synchronous=NORMAL")
            except sqlite3.OperationalError:
                # Another process (gateway or CLI) can hold the lock while the
                # journal mode is switched. WAL is an optimisation, not a
                # requirement, so keep working on the default journal.
                pass
            self._connection = connection
            return connection

    def close(self) -> None:
        with self._lock:
            if self._connection is not None:
                self._connection.close()
                self._connection = None

    def __enter__(self) -> "EvidenceStore":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def __del__(self) -> None:  # pragma: no cover - best effort cleanup
        try:
            self.close()
        except Exception:
            pass

    # -- writes ---------------------------------------------------------
    def append(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        occurred_at: str | None = None,
        target: str | None = None,
    ) -> Event:
        if kind not in KINDS:
            raise EvidenceError(f"unknown event kind: {kind}")
        recorded_at = now_iso()
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self._lock:
            connection = self._connect()
            cursor = connection.execute(
                "INSERT INTO events(kind, target, payload, occurred_at, recorded_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (kind, target, body, occurred_at or recorded_at, recorded_at),
            )
            event_id = int(cursor.lastrowid or 0)
        return Event(
            id=event_id,
            kind=kind,
            payload=payload,
            occurred_at=occurred_at or recorded_at,
            recorded_at=recorded_at,
            target=target,
        )

    def add_evidence(
        self,
        *,
        quote: str,
        source_id: str,
        locator: str,
        occurred_at: str | None = None,
        note: str = "",
    ) -> Event:
        """Record one verbatim quote. A paraphrase without a locator is refused."""
        clean_quote = quote.strip()
        if not clean_quote:
            raise EvidenceError("evidence requires a verbatim quote")
        clean_source = source_id.strip()
        if not clean_source:
            raise EvidenceError("evidence requires a source_id")
        clean_locator = locator.strip()
        if not clean_locator:
            raise EvidenceError("evidence requires a locator (page, section, or line)")
        return self.append(
            KIND_EVIDENCE,
            {
                "quote": clean_quote,
                "source_id": clean_source,
                "locator": clean_locator,
                "note": note.strip(),
            },
            occurred_at=occurred_at,
        )

    def add_mark(
        self,
        *,
        target: str,
        tier: str,
        evidence_ids: list[int],
        stance: str = "support",
        source_kind: str = "ai_infer",
        occurred_at: str | None = None,
        comment: str = "",
    ) -> Event:
        from nanobot.evidence.tiers import HUMAN_SOURCE, TIER_ORDER

        clean_target = target.strip()
        if not clean_target:
            raise EvidenceError("mark requires a target")
        if tier not in TIER_ORDER:
            raise EvidenceError(f"unknown tier: {tier}")
        if tier == "verified" and source_kind != HUMAN_SOURCE:
            raise EvidenceError("only a human can mark a claim verified")
        if stance not in {"support", "contradict"}:
            raise EvidenceError(f"unknown stance: {stance}")
        if not evidence_ids:
            raise EvidenceError("a mark must cite at least one evidence id")
        cited = self.get_many(evidence_ids)
        missing = sorted({int(value) for value in evidence_ids} - {event.id for event in cited})
        if missing:
            raise EvidenceError(f"unknown evidence ids: {missing}")
        wrong_kind = [event.id for event in cited if event.kind != KIND_EVIDENCE]
        if wrong_kind:
            raise EvidenceError(f"ids are not evidence events: {sorted(wrong_kind)}")
        return self.append(
            KIND_MARK,
            {
                "target": clean_target,
                "tier": tier,
                "stance": stance,
                "source_kind": source_kind,
                "evidence_ids": sorted({int(value) for value in evidence_ids}),
                "comment": comment.strip(),
            },
            occurred_at=occurred_at,
            target=clean_target,
        )

    # -- reads ----------------------------------------------------------
    def _rows(self, query: str, params: tuple[Any, ...] = ()) -> list[Event]:
        with self._lock:
            connection = self._connect()
            rows = connection.execute(query, params).fetchall()
        return [
            Event(
                id=int(row["id"]),
                kind=str(row["kind"]),
                payload=json.loads(row["payload"]),
                occurred_at=str(row["occurred_at"]),
                recorded_at=str(row["recorded_at"]),
                target=str(row["target"]) if row["target"] is not None else None,
            )
            for row in rows
        ]

    def iter_events(self, *, kind: str | None = None) -> Iterator[Event]:
        if kind is None:
            yield from self._rows(f"SELECT {_COLUMNS} FROM events ORDER BY id")
            return
        yield from self._rows(
            f"SELECT {_COLUMNS} FROM events WHERE kind = ? ORDER BY id", (kind,)
        )

    def marks(self) -> list[Event]:
        """Every mark, in insertion order — the input to a single-pass reading."""
        return self._rows(f"SELECT {_COLUMNS} FROM events WHERE kind = ? ORDER BY id", (KIND_MARK,))

    def kind_signature(self, kind: str) -> tuple[int, int]:
        """(row count, highest id) for one kind, so caches can detect growth cheaply."""
        with self._lock:
            connection = self._connect()
            row = connection.execute(
                "SELECT COUNT(*) AS n, COALESCE(MAX(id), 0) AS m FROM events WHERE kind = ?",
                (kind,),
            ).fetchone()
        return int(row["n"]), int(row["m"])

    def evidence_sources(self) -> dict[int, str]:
        """Evidence id to source id, loaded once so readings do not re-query."""
        sources: dict[int, str] = {}
        for event in self._rows(
            f"SELECT {_COLUMNS} FROM events WHERE kind = ?", (KIND_EVIDENCE,)
        ):
            sources[event.id] = event.source_id.strip()
        return sources

    def get(self, event_id: int) -> Event | None:
        rows = self._rows(f"SELECT {_COLUMNS} FROM events WHERE id = ?", (int(event_id),))
        return rows[0] if rows else None

    def get_many(self, event_ids: list[int] | set[int]) -> list[Event]:
        ids = sorted({int(value) for value in event_ids})
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        return self._rows(
            f"SELECT {_COLUMNS} FROM events WHERE id IN ({placeholders}) ORDER BY id",
            tuple(ids),
        )
