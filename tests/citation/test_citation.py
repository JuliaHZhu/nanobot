"""Tests for the local citation graph and its metrics."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nanobot.citation import (
    CitationStore,
    co_citation,
    couples,
    hits,
    ingest_records,
    pagerank,
    ranks,
    refresh,
)


@pytest.fixture()
def store(tmp_path: Path) -> CitationStore:
    return CitationStore(tmp_path)


def _graph() -> dict[str, set[str]]:
    # a, b are seminal; c and d both cite them; e cites c.
    return {
        "a": set(),
        "b": set(),
        "c": {"a", "b"},
        "d": {"a", "b"},
        "e": {"c"},
    }


def test_pagerank_ranks_seminal_work_first() -> None:
    rank = pagerank(_graph())
    ordered = sorted(rank, key=lambda key: -rank[key])

    assert ordered[0] in {"a", "b"}
    assert rank["a"] > rank["e"]


def test_hubs_and_authorities_separate_the_roles() -> None:
    hubs, authorities = hits(_graph())

    # c and d point at many works; a and b are pointed at.
    assert hubs["c"] > hubs["a"]
    assert authorities["a"] > authorities["c"]


def test_co_citation_finds_the_front() -> None:
    pairs = co_citation(_graph(), minimum=2)

    assert ("a", "b", 2) in pairs


def test_couples_find_sources_sharing_a_reference_list() -> None:
    rows = couples(_graph(), minimum=2)

    assert {"left": "c", "right": "d", "shared": 2} in rows


def test_ranks_table_is_bounded_and_sorted() -> None:
    rows = ranks(_graph(), limit=3)

    assert len(rows) == 3
    assert rows[0]["pagerank"] >= rows[-1]["pagerank"]


def test_store_round_trip_and_edges(store: CitationStore) -> None:
    store.upsert_source("doi:10.1/a", doi="10.1/a", title="A", year=2020, cited_by_count=10)
    store.upsert_source("doi:10.1/b", doi="10.1/b", title="B", year=2021)
    written = store.replace_edges("doi:10.1/a", ["doi:10.1/b", "doi:10.1/b", ""])

    assert written == 1
    assert store.graph()["doi:10.1/a"] == {"doi:10.1/b"}
    assert len(store.sources()) == 2


def test_self_citation_is_dropped(store: CitationStore) -> None:
    store.upsert_source("k", title="K")
    assert store.replace_edges("k", ["k"]) == 0


def test_stale_lists_oldest_first(store: CitationStore) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    fresh = datetime.now(timezone.utc).isoformat()
    store.upsert_source("old", fetched_at=old)
    store.upsert_source("fresh", fetched_at=fresh)

    stale = store.stale(max_age_days=30)

    assert [row.key for row in stale] == ["old"]


def test_refresh_uses_the_injected_fetcher(store: CitationStore) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    store.upsert_source("doi:10.1/a", doi="10.1/a", title="A", fetched_at=old)
    calls: list[str] = []

    def fake_fetcher(row):
        calls.append(row.key)
        return {
            "doi": "10.1/a",
            "title": "A revised",
            "year": 2020,
            "cited_by_count": 42,
            "references": ["openalex:W1", "openalex:W2"],
        }

    result = refresh(store, max_age_days=30, fetcher=fake_fetcher)

    assert calls == ["doi:10.1/a"]
    assert result.refreshed == 1
    assert result.failed == 0
    source = store.sources()[0]
    assert source.cited_by_count == 42
    assert source.title == "A revised"
    assert store.graph()["doi:10.1/a"] == {"openalex:W1", "openalex:W2"}


def test_refresh_counts_failures_without_losing_the_row(store: CitationStore) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    store.upsert_source("k", title="K", fetched_at=old)

    result = refresh(store, max_age_days=30, fetcher=lambda _row: None)

    assert (result.refreshed, result.failed) == (0, 1)
    assert store.sources()[0].title == "K"


def test_refresh_respects_the_batch_limit(store: CitationStore) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=90)).isoformat()
    for index in range(5):
        store.upsert_source(f"k{index}", fetched_at=old)

    result = refresh(store, max_age_days=30, limit=2, fetcher=lambda row: {"title": row.key})

    assert result.refreshed == 2
    assert result.remaining == 3


def test_ingest_records_loads_an_export(store: CitationStore) -> None:
    count = ingest_records(
        store,
        [
            {"key": "k1", "title": "One", "references": ["k2"]},
            {"key": "k2", "title": "Two"},
            {"title": "no key"},
        ],
    )

    assert count == 2
    assert store.graph()["k1"] == {"k2"}
