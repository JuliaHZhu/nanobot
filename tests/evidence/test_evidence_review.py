"""Tests for the two review queues."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from nanobot.evidence import EvidenceStore
from nanobot.evidence.review import recheck_queue, stamp_queue


@pytest.fixture()
def store(tmp_path: Path) -> EvidenceStore:
    return EvidenceStore(tmp_path)


def _evidence(store: EvidenceStore, source: str, *, at: str | None = None) -> int:
    return store.add_evidence(
        quote="quote", source_id=source, locator="p.1", occurred_at=at
    ).id


def _old(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()


def test_stamp_queue_lists_unverified_readings(store: EvidenceStore) -> None:
    a = _evidence(store, "paper-a")
    store.add_mark(target="term-x", tier="suggestive", evidence_ids=[a])

    items = stamp_queue(store)

    assert [item.target for item in items] == ["term-x"]
    assert items[0].reading.verified_by_human is False


def test_stamp_queue_drops_verified_readings(store: EvidenceStore) -> None:
    a = _evidence(store, "paper-a")
    store.add_mark(target="term-x", tier="verified", evidence_ids=[a], source_kind="human")

    assert stamp_queue(store) == []


def test_stamp_queue_leads_with_contested(store: EvidenceStore) -> None:
    a = _evidence(store, "paper-a")
    b = _evidence(store, "paper-b")
    c = _evidence(store, "paper-c", at=_old(0))
    store.add_mark(target="calm", tier="provisional", evidence_ids=[a, b])
    store.add_mark(target="disputed", tier="suggestive", evidence_ids=[a, c])
    store.add_mark(target="disputed", tier="suggestive", evidence_ids=[c], stance="contradict")

    items = stamp_queue(store)

    assert [item.target for item in items][0] == "disputed"
    assert items[0].reading.contested is True


def test_recheck_queue_uses_evidence_age(store: EvidenceStore) -> None:
    fresh = _evidence(store, "paper-new", at=_old(5))
    stale = _evidence(store, "paper-old", at=_old(200))
    store.add_mark(target="recent", tier="suggestive", evidence_ids=[fresh])
    store.add_mark(target="aging", tier="provisional", evidence_ids=[stale])

    items = recheck_queue(store, older_than_days=90)

    assert [item.target for item in items] == ["aging"]
    assert items[0].age_days >= 199


def test_recheck_queue_skips_stamped_readings(store: EvidenceStore) -> None:
    stale = _evidence(store, "paper-old", at=_old(400))
    store.add_mark(target="settled", tier="verified", evidence_ids=[stale], source_kind="human")

    assert recheck_queue(store, older_than_days=30) == []


def test_recheck_queue_honours_the_limit(store: EvidenceStore) -> None:
    for index in range(5):
        evidence_id = _evidence(store, f"source-{index}", at=_old(200 + index))
        store.add_mark(target=f"t-{index}", tier="suggestive", evidence_ids=[evidence_id])

    assert len(recheck_queue(store, limit=2)) == 2


def test_queues_are_empty_without_marks(store: EvidenceStore) -> None:
    _evidence(store, "paper-a")

    assert stamp_queue(store) == []
    assert recheck_queue(store) == []
