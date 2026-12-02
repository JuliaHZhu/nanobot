"""Monthly refresh: fetch bibliographic metadata, then hand it to the local graph.

Fetching is the only part of the citation subsystem that touches the network, and
it runs on a monthly cadence because that is how fast bibliographic data actually
changes. The fetch function is injectable so the refresh logic is testable
without a network call, and so a different provider can be dropped in later.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable, Iterable

from nanobot.citation.store import CitationStore, SourceRow

OPENALEX_WORK = "https://api.openalex.org/works/{identifier}"
TIMEOUT_S = 20.0

FetchedRecord = dict[str, object]
Fetcher = Callable[[SourceRow], FetchedRecord | None]


def _get_json(url: str, *, timeout: float = TIMEOUT_S) -> FetchedRecord | None:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read(4 * 1024 * 1024))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def _identifier(row: SourceRow) -> str:
    if row.doi:
        return f"doi:{row.doi}"
    if row.key.startswith("doi:"):
        return f"doi:{row.key[4:]}"
    return ""


def openalex_lookup(row: SourceRow) -> FetchedRecord | None:
    """Look one source up on OpenAlex; returns a normalised record or None."""
    identifier = _identifier(row)
    if not identifier:
        return None
    payload = _get_json(OPENALEX_WORK.format(identifier=identifier))
    if not payload:
        return None
    referenced = [str(item).rsplit("/", 1)[-1] for item in payload.get("referenced_works") or []]
    return {
        "doi": str(payload.get("doi") or "").removeprefix("https://doi.org/").lower(),
        "title": str(payload.get("display_name") or row.title),
        "year": str(payload.get("publication_year") or row.year),
        "cited_by_count": int(payload.get("cited_by_count") or 0),
        "references": [f"openalex:{work_id}" for work_id in referenced if work_id],
    }


@dataclass(frozen=True, slots=True)
class RefreshResult:
    refreshed: int
    failed: int
    remaining: int

    def as_dict(self) -> dict[str, int]:
        return {
            "refreshed": self.refreshed,
            "failed": self.failed,
            "remaining": self.remaining,
        }


def refresh(
    store: CitationStore,
    *,
    max_age_days: int = 30,
    limit: int = 50,
    fetcher: Fetcher = openalex_lookup,
    now: datetime | None = None,
) -> RefreshResult:
    """Refresh stale sources in order, oldest first, at most ``limit`` per run."""
    moment = now or datetime.now(timezone.utc)
    stale = store.stale(max_age_days=max_age_days, now=moment)
    batch = stale[: max(limit, 0)]
    refreshed = 0
    failed = 0
    for row in batch:
        record = fetcher(row)
        if not record:
            failed += 1
            continue
        store.upsert_source(
            row.key,
            doi=str(record.get("doi") or row.doi),
            title=str(record.get("title") or row.title),
            year=record.get("year") or row.year,
            cited_by_count=int(record.get("cited_by_count") or 0),
            fetched_at=moment.isoformat(),
        )
        store.replace_edges(row.key, [str(ref) for ref in record.get("references") or []])
        refreshed += 1
    remaining = max(len(stale) - len(batch), 0)
    return RefreshResult(refreshed=refreshed, failed=failed, remaining=remaining)


def ingest_records(store: CitationStore, records: Iterable[FetchedRecord]) -> int:
    """Load an offline export (JSONL or a list) into the graph."""
    count = 0
    for record in records:
        key = str(record.get("key") or "").strip()
        if not key:
            continue
        store.upsert_source(
            key,
            doi=str(record.get("doi") or ""),
            title=str(record.get("title") or ""),
            year=record.get("year"),
            cited_by_count=int(record.get("cited_by_count") or record.get("cited_by") or 0),
            fetched_at=record.get("fetched_at") or None,
        )
        store.replace_edges(key, [str(ref) for ref in record.get("references") or []])
        count += 1
    return count
