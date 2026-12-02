"""A local citation graph: nodes are canonical source keys, edges are "cites".

The graph is refreshed monthly rather than continuously, because bibliographic
metadata changes on the order of months and a fresh crawl buys nothing. Two
consequences shape the design:

* the graph is **local** 鈥?fetching happens in one bulk step, and every analysis
  afterwards is deterministic arithmetic with no network;
* every node records **when it was fetched**, so "which keys are stale?" is a
  query rather than a guess.

Edges are replaceable (a paper's reference list can be corrected) while the
source rows keep their own fetch time, which is what the refresh schedule reads.
"""

from __future__ import annotations

import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

CITATION_DIR_NAME = "citations"
CITATION_DB_NAME = "citations.sqlite3"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    key TEXT PRIMARY KEY,
    doi TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    year TEXT NOT NULL DEFAULT '',
    cited_by_count INTEGER NOT NULL DEFAULT 0,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS edges (
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    PRIMARY KEY (src, dst)
);
CREATE INDEX IF NOT EXISTS edges_dst ON edges(dst);
"""


@dataclass(frozen=True, slots=True)
class SourceRow:
    key: str
    doi: str
    title: str
    year: str
    cited_by_count: int
    fetched_at: str


class CitationStore:
    """SQLite-backed citation graph for one workspace."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).expanduser()
        self.path = self.workspace / CITATION_DIR_NAME / CITATION_DB_NAME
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

    def __enter__(self) -> "CitationStore":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    # -- writes ---------------------------------------------------------
    def upsert_source(
        self,
        key: str,
        *,
        doi: str = "",
        title: str = "",
        year: str | int | None = None,
        cited_by_count: int = 0,
        fetched_at: str | None = None,
    ) -> SourceRow:
        clean = key.strip()
        if not clean:
            raise ValueError("source key is required")
        stamp = fetched_at or datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._connect().execute(
                "INSERT INTO sources(key, doi, title, year, cited_by_count, fetched_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(key) DO UPDATE SET "
                "doi=excluded.doi, title=excluded.title, year=excluded.year, "
                "cited_by_count=excluded.cited_by_count, fetched_at=excluded.fetched_at",
                (clean, doi, title, str(year or ""), int(cited_by_count), stamp),
            )
        return SourceRow(clean, doi, title, str(year or ""), int(cited_by_count), stamp)

    def replace_edges(self, src: str, references: list[str]) -> int:
        """Set the outgoing references of one source; returns edges written."""
        clean = src.strip()
        targets = sorted({ref.strip() for ref in references if ref.strip()} - {clean})
        with self._lock:
            connection = self._connect()
            connection.execute("DELETE FROM edges WHERE src = ?", (clean,))
            for dst in targets:
                connection.execute("INSERT OR IGNORE INTO edges(src, dst) VALUES (?, ?)", (clean, dst))
        return len(targets)

    # -- reads ----------------------------------------------------------
    def sources(self) -> list[SourceRow]:
        with self._lock:
            rows = self._connect().execute(
                "SELECT key, doi, title, year, cited_by_count, fetched_at FROM sources ORDER BY key"
            ).fetchall()
        return [
            SourceRow(
                key=str(row["key"]),
                doi=str(row["doi"]),
                title=str(row["title"]),
                year=str(row["year"]),
                cited_by_count=int(row["cited_by_count"]),
                fetched_at=str(row["fetched_at"]),
            )
            for row in rows
        ]

    def graph(self) -> dict[str, set[str]]:
        """Adjacency: key -> keys it cites. Every node appears, even with no edges."""
        graph: dict[str, set[str]] = {row.key: set() for row in self.sources()}
        with self._lock:
            rows = self._connect().execute("SELECT src, dst FROM edges").fetchall()
        for row in rows:
            graph.setdefault(str(row["src"]), set()).add(str(row["dst"]))
            graph.setdefault(str(row["dst"]), set())
        return graph

    def stale(self, *, max_age_days: int = 30, now: datetime | None = None) -> list[SourceRow]:
        """Sources whose metadata is older than the refresh window, oldest first."""
        moment = now or datetime.now(timezone.utc)
        stale: list[tuple[float, SourceRow]] = []
        for row in self.sources():
            try:
                fetched = datetime.fromisoformat(row.fetched_at.replace("Z", "+00:00"))
            except ValueError:
                stale.append((0.0, row))
                continue
            if fetched.tzinfo is None:
                fetched = fetched.replace(tzinfo=timezone.utc)
            age_days = (moment - fetched).total_seconds() / 86400
            if age_days >= max_age_days:
                stale.append((-age_days, row))
        stale.sort(key=lambda item: item[0])
        return [row for _age, row in stale]
