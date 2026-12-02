"""Append-only evidence ledger.

The ledger is the only place a research claim can come from. Nothing here
stores a conclusion: it stores quotes, their provenance, and marks that say how
much a quote supports or contradicts a target. Readings are recomputed from
those events, so a conclusion can never drift away from its evidence.

Two invariants are enforced by the storage layer itself:

* rows are insert-only — ``UPDATE``/``DELETE`` abort inside SQLite;
* every evidence event must carry a verbatim quote *and* a locator, so a
  paraphrase cannot be recorded as if it were evidence.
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
    payload TEXT NOT NULL,
    occurred_at TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_kind ON events(kind);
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


class EvidenceError(ValueError):
    """A caller tried to record something the ledger refuses."""


@dataclass(frozen=True, slots=True)
class Event:
    id: int
    kind: str
    payload: dict[str, Any]
    occurred_at: str
    recorded_at: str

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
        self._lock = threading.Lock()
        self._initialized = False

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=10.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        if not self._initialized:
            connection.executescript(_SCHEMA)
            self._initialized = True
        return connection

    # -- writes ---------------------------------------------------------
    def append(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        occurred_at: str | None = None,
    ) -> Event:
        if kind not in KINDS:
            raise EvidenceError(f"unknown event kind: {kind}")
        recorded_at = now_iso()
        body = json.dumps(payload, ensure_ascii=False, sort_keys=True)
        with self._lock:
            connection = self._connect()
            try:
                cursor = connection.execute(
                    "INSERT INTO events(kind, payload, occurred_at, recorded_at) VALUES (?, ?, ?, ?)",
                    (kind, body, occurred_at or recorded_at, recorded_at),
                )
                event_id = int(cursor.lastrowid or 0)
                connection.commit()
            finally:
                # sqlite3's context manager commits but never closes; an unclosed
                # handle keeps the file locked, which breaks renames and cleanup.
                connection.close()
        return Event(
            id=event_id,
            kind=kind,
            payload=payload,
            occurred_at=occurred_at or recorded_at,
            recorded_at=recorded_at,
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
        missing = sorted(set(evidence_ids) - {event.id for event in self.get_many(evidence_ids)})
        if missing:
            raise EvidenceError(f"unknown evidence ids: {missing}")
        wrong_kind = [
            event.id for event in self.get_many(evidence_ids) if event.kind != KIND_EVIDENCE
        ]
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
        )

    # -- reads ----------------------------------------------------------
    def iter_events(self, *, kind: str | None = None) -> Iterator[Event]:
        query = "SELECT id, kind, payload, occurred_at, recorded_at FROM events"
        params: tuple[Any, ...] = ()
        if kind is not None:
            query += " WHERE kind = ?"
            params = (kind,)
        query += " ORDER BY id"
        connection = self._connect()
        try:
            for row in connection.execute(query, params):
                yield Event(
                    id=int(row["id"]),
                    kind=str(row["kind"]),
                    payload=json.loads(row["payload"]),
                    occurred_at=str(row["occurred_at"]),
                    recorded_at=str(row["recorded_at"]),
                )
        finally:
            connection.close()

    def get(self, event_id: int) -> Event | None:
        connection = self._connect()
        try:
            row = connection.execute(
                "SELECT id, kind, payload, occurred_at, recorded_at FROM events WHERE id = ?",
                (int(event_id),),
            ).fetchone()
        finally:
            connection.close()
        if row is None:
            return None
        return Event(
            id=int(row["id"]),
            kind=str(row["kind"]),
            payload=json.loads(row["payload"]),
            occurred_at=str(row["occurred_at"]),
            recorded_at=str(row["recorded_at"]),
        )

    def get_many(self, event_ids: list[int] | set[int]) -> list[Event]:
        ids = sorted({int(value) for value in event_ids})
        if not ids:
            return []
        placeholders = ",".join("?" * len(ids))
        connection = self._connect()
        try:
            rows = connection.execute(
                f"SELECT id, kind, payload, occurred_at, recorded_at FROM events "
                f"WHERE id IN ({placeholders}) ORDER BY id",
                ids,
            ).fetchall()
        finally:
            connection.close()
        return [
            Event(
                id=int(row["id"]),
                kind=str(row["kind"]),
                payload=json.loads(row["payload"]),
                occurred_at=str(row["occurred_at"]),
                recorded_at=str(row["recorded_at"]),
            )
            for row in rows
        ]
