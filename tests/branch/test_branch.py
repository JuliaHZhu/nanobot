"""Tests for branch/replay and the fork semantics."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.branch import MAIN, compare, delete_branch, fork, list_branches
from nanobot.evidence import EvidenceStore


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture()
def ledger(workspace: Path) -> EvidenceStore:
    store = EvidenceStore(workspace)
    a = store.add_evidence(quote="早先的证据", source_id="paper-a", locator="p.1").id
    store.add_mark(target="choose-scale", tier="suggestive", evidence_ids=[a])
    return store


def test_fork_copies_history_up_to_the_point(workspace: Path, ledger: EvidenceStore) -> None:
    first_id = ledger.kind_signature("evidence")[1]
    info = fork(workspace, "alt", at_event=first_id)

    assert info.forked_at == first_id
    branch = EvidenceStore(workspace / "branches" / "alt")
    events = list(branch.iter_events())
    assert len(events) == 1
    assert events[0].quote == "早先的证据"


def test_fork_without_a_point_copies_everything(workspace: Path, ledger: EvidenceStore) -> None:
    info = fork(workspace, "full")

    assert info.events == 2
    assert list_branches(workspace)[0].events == 2


def test_branch_is_independent_of_the_parent(workspace: Path, ledger: EvidenceStore) -> None:
    fork(workspace, "alt")
    branch = EvidenceStore(workspace / "branches" / "alt")
    extra = branch.add_evidence(quote="分支里才有的证据", source_id="paper-b", locator="p.9").id
    branch.add_mark(target="choose-scale", tier="suggestive", evidence_ids=[extra])

    from nanobot.evidence import aggregate

    main_reading = aggregate(ledger, "choose-scale")
    branch_reading = aggregate(branch, "choose-scale")

    assert len(main_reading.support_sources) == 1
    assert len(branch_reading.support_sources) == 2
    assert branch_reading.tier == "provisional"


def test_compare_reports_each_branch_side_by_side(workspace: Path, ledger: EvidenceStore) -> None:
    fork(workspace, "alt")
    branch = EvidenceStore(workspace / "branches" / "alt")
    extra = branch.add_evidence(quote="另一条", source_id="paper-b", locator="p.2").id
    branch.add_mark(target="choose-scale", tier="suggestive", evidence_ids=[extra])

    readings = compare(workspace, "choose-scale")

    assert set(readings) == {MAIN, "alt"}
    assert readings[MAIN].tier == "suggestive"
    assert readings["alt"].tier == "provisional"


def test_duplicate_branch_is_refused(workspace: Path, ledger: EvidenceStore) -> None:
    fork(workspace, "alt")

    with pytest.raises(ValueError, match="already exists"):
        fork(workspace, "alt")


def test_reserved_and_unsafe_names_are_refused(workspace: Path, ledger: EvidenceStore) -> None:
    with pytest.raises(ValueError, match="reserved"):
        fork(workspace, MAIN)
    with pytest.raises(ValueError, match="single path segment"):
        fork(workspace, "../escape")


def test_unknown_parent_is_refused(workspace: Path, ledger: EvidenceStore) -> None:
    with pytest.raises(ValueError, match="unknown parent"):
        fork(workspace, "child", parent="ghost")


def test_branch_of_branch_keeps_the_chain(workspace: Path, ledger: EvidenceStore) -> None:
    fork(workspace, "alt")
    info = fork(workspace, "alt-2", parent="alt")

    assert info.parent == "alt"
    names = {item.name for item in list_branches(workspace)}
    assert names == {"alt", "alt-2"}


def test_delete_removes_only_that_branch(workspace: Path, ledger: EvidenceStore) -> None:
    fork(workspace, "alt")
    fork(workspace, "other")

    delete_branch(workspace, "alt")

    assert [item.name for item in list_branches(workspace)] == ["other"]
    with pytest.raises(ValueError, match="root ledger"):
        delete_branch(workspace, MAIN)
