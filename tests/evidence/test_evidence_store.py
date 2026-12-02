"""Tests for the append-only evidence ledger and its tier aggregation."""

from __future__ import annotations

import json
import sqlite3

import pytest

from nanobot.evidence import EvidenceError, EvidenceStore, aggregate, ledger_path
from nanobot.evidence.store import KIND_EVIDENCE


@pytest.fixture()
def store(tmp_path):
    return EvidenceStore(tmp_path)


def _evidence(store: EvidenceStore, *, source: str, quote: str = "a verbatim line") -> int:
    return store.add_evidence(quote=quote, source_id=source, locator="p.1").id


def test_ledger_is_insert_only(store: EvidenceStore) -> None:
    event = store.add_evidence(quote="quoted", source_id="paper-a", locator="p.3")

    with pytest.raises(sqlite3.DatabaseError):
        with sqlite3.connect(store.path) as connection:
            connection.execute("UPDATE events SET kind = 'mark' WHERE id = ?", (event.id,))

    with pytest.raises(sqlite3.DatabaseError):
        with sqlite3.connect(store.path) as connection:
            connection.execute("DELETE FROM events WHERE id = ?", (event.id,))

    assert [item.id for item in store.iter_events(kind=KIND_EVIDENCE)] == [event.id]


def test_evidence_requires_quote_and_locator(store: EvidenceStore) -> None:
    with pytest.raises(EvidenceError, match="verbatim quote"):
        store.add_evidence(quote="   ", source_id="paper-a", locator="p.1")
    with pytest.raises(EvidenceError, match="source_id"):
        store.add_evidence(quote="text", source_id=" ", locator="p.1")
    with pytest.raises(EvidenceError, match="locator"):
        store.add_evidence(quote="text", source_id="paper-a", locator="")


def test_verified_tier_is_human_only(store: EvidenceStore) -> None:
    evidence_id = _evidence(store, source="paper-a")

    with pytest.raises(EvidenceError, match="only a human"):
        store.add_mark(
            target="construct-x",
            tier="verified",
            evidence_ids=[evidence_id],
            source_kind="ai_infer",
        )

    mark = store.add_mark(
        target="construct-x",
        tier="verified",
        evidence_ids=[evidence_id],
        source_kind="human",
    )
    assert mark.payload["tier"] == "verified"


def test_mark_requires_known_evidence(store: EvidenceStore) -> None:
    with pytest.raises(EvidenceError, match="unknown evidence ids"):
        store.add_mark(target="t", tier="suggestive", evidence_ids=[999])

    mark_event = store.add_mark(target="t", tier="speculative", evidence_ids=[_evidence(store, source="a")])
    with pytest.raises(EvidenceError, match="not evidence events"):
        store.add_mark(target="t", tier="suggestive", evidence_ids=[mark_event.id])


def test_tiers_stack_by_independent_source(store: EvidenceStore) -> None:
    first = _evidence(store, source="paper-a")
    store.add_mark(target="term-y", tier="suggestive", evidence_ids=[first])
    assert aggregate(store, "term-y").tier == "suggestive"

    # Same paper, second quote: still one independent source.
    second = _evidence(store, source="paper-a", quote="another line")
    store.add_mark(target="term-y", tier="suggestive", evidence_ids=[second])
    reading = aggregate(store, "term-y")
    assert reading.tier == "suggestive"
    assert reading.support_marks == 2
    assert len(reading.support_sources) == 1

    third = _evidence(store, source="paper-b")
    store.add_mark(target="term-y", tier="provisional", evidence_ids=[third])
    reading = aggregate(store, "term-y")
    assert reading.tier == "provisional"
    assert reading.support_sources == ("paper-a", "paper-b")


def test_single_contradiction_demotes_and_is_counted(store: EvidenceStore) -> None:
    a = _evidence(store, source="paper-a")
    b = _evidence(store, source="paper-b")
    store.add_mark(target="edge-z", tier="provisional", evidence_ids=[a])
    store.add_mark(target="edge-z", tier="provisional", evidence_ids=[b])
    assert aggregate(store, "edge-z").tier == "provisional"

    contrary = _evidence(store, source="paper-c", quote="it does not hold")
    store.add_mark(
        target="edge-z",
        tier="suggestive",
        evidence_ids=[contrary],
        stance="contradict",
    )
    reading = aggregate(store, "edge-z")
    assert reading.tier == "suggestive"
    assert reading.contested is True
    # Nothing was deleted: the supporting marks are still on the ledger.
    assert reading.support_marks == 2
    assert reading.contradict_sources == ("paper-c",)


def test_human_verification_stays_visible_under_contradiction(store: EvidenceStore) -> None:
    a = _evidence(store, source="paper-a")
    store.add_mark(target="claim-w", tier="verified", evidence_ids=[a], source_kind="human")
    contra = _evidence(store, source="paper-b", quote="counterexample")
    store.add_mark(target="claim-w", tier="suggestive", evidence_ids=[contra], stance="contradict")

    reading = aggregate(store, "claim-w")
    assert reading.tier == "verified"
    assert reading.contested is True
    assert "(contested)" in reading.summary()


def test_reading_is_recomputed_not_stored(store: EvidenceStore) -> None:
    evidence_id = _evidence(store, source="paper-a")
    store.add_mark(target="live-target", tier="speculative", evidence_ids=[evidence_id])
    before = aggregate(store, "live-target")

    # A new source raises the reading without touching any stored conclusion.
    extra = _evidence(store, source="paper-b")
    store.add_mark(target="live-target", tier="suggestive", evidence_ids=[extra])
    after = aggregate(store, "live-target")

    assert before.support_sources == ("paper-a",)
    assert after.support_sources == ("paper-a", "paper-b")
    assert after.tier == "provisional"


def test_ledger_path_is_inside_workspace(tmp_path) -> None:
    assert ledger_path(tmp_path) == tmp_path / "evidence" / "evidence.sqlite3"


def test_events_keep_occurred_and_recorded_time(store: EvidenceStore) -> None:
    event = store.add_evidence(
        quote="dated line",
        source_id="paper-a",
        locator="p.9",
        occurred_at="2026-01-02T03:04:05+00:00",
    )
    stored = store.get(event.id)
    assert stored is not None
    assert stored.occurred_at == "2026-01-02T03:04:05+00:00"
    assert stored.recorded_at >= stored.occurred_at


def test_evidence_round_trips_as_json(store: EvidenceStore) -> None:
    store.add_evidence(quote="引号 \"and\" 中文", source_id="访谈-1", locator="第 4 段")
    events = list(store.iter_events(kind=KIND_EVIDENCE))
    assert len(events) == 1
    assert json.loads(json.dumps(events[0].payload, ensure_ascii=False))["quote"] == "引号 \"and\" 中文"


def test_marks_and_evidence_are_the_only_kinds(store: EvidenceStore) -> None:
    with pytest.raises(EvidenceError, match="unknown event kind"):
        store.append("memory_write", {"text": "silently remembered"})
