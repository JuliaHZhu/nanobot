"""Tests for the budgeted evidence view that loads at the start of a turn."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.agent.context import ContextBuilder
from nanobot.evidence import EvidenceStore
from nanobot.evidence.view import build_view


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


def _source(store: EvidenceStore, source: str, quote: str = "verbatim") -> int:
    return store.add_evidence(quote=quote, source_id=source, locator="p.1").id


def test_no_ledger_means_no_section(workspace: Path) -> None:
    assert build_view(workspace) == ""


def test_empty_ledger_means_no_section(workspace: Path) -> None:
    EvidenceStore(workspace).add_evidence(quote="q", source_id="a", locator="p.1")
    assert build_view(workspace) == ""


def test_view_carries_tier_and_counts(workspace: Path) -> None:
    store = EvidenceStore(workspace)
    a = _source(store, "paper-a")
    b = _source(store, "paper-b")
    store.add_mark(target="construct-x", tier="provisional", evidence_ids=[a, b])

    view = build_view(workspace)
    assert "construct-x" in view
    assert "provisional" in view
    assert "1 mark / 2 sources" in view
    assert "evidence_prove" in view


def test_contested_readings_lead(workspace: Path) -> None:
    store = EvidenceStore(workspace)
    a = _source(store, "paper-a")
    b = _source(store, "paper-b")
    c = _source(store, "paper-c", quote="contrary")
    store.add_mark(target="solid", tier="provisional", evidence_ids=[a, b])
    store.add_mark(target="disputed", tier="suggestive", evidence_ids=[c], stance="contradict")

    lines = [line for line in build_view(workspace).splitlines() if line.startswith("- ")]
    assert lines[0].startswith("- disputed")
    assert "(contested)" in lines[0]
    assert "1 contradicting" in lines[0]


def test_line_budget_is_hard(workspace: Path) -> None:
    store = EvidenceStore(workspace)
    for index in range(12):
        evidence_id = _source(store, f"source-{index}")
        store.add_mark(target=f"target-{index:02d}", tier="suggestive", evidence_ids=[evidence_id])

    lines = [line for line in build_view(workspace, limit=8).splitlines() if line.startswith("- ")]
    # 8 targets plus the "more targets" footer.
    assert len(lines) == 9
    assert lines[-1].startswith("- … 4 more")


def test_long_targets_are_truncated(workspace: Path) -> None:
    store = EvidenceStore(workspace)
    evidence_id = _source(store, "paper-a")
    store.add_mark(target="t" * 400, tier="suggestive", evidence_ids=[evidence_id])

    line = next(line for line in build_view(workspace, max_chars=40).splitlines() if line.startswith("- "))
    assert "…" in line
    assert len(line) < 160


def test_rendered_block_stays_within_its_size_budget(workspace: Path) -> None:
    """The default mount is capped, so it cannot creep back up over time."""
    store = EvidenceStore(workspace)
    for index in range(40):
        evidence_id = _source(store, f"source-{index}")
        store.add_mark(
            target=f"a rather long target name for budget checking {index:02d}",
            tier="provisional",
            evidence_ids=[evidence_id],
        )

    view = build_view(workspace)

    assert len(view) < 1200
    assert len([line for line in view.splitlines() if line.startswith("- ")]) <= 9


def test_system_prompt_includes_the_view(workspace: Path) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    store = EvidenceStore(workspace)
    evidence_id = _source(store, "paper-a")
    store.add_mark(target="construct-x", tier="suggestive", evidence_ids=[evidence_id])

    prompt = ContextBuilder(workspace).build_system_prompt(workspace=workspace)

    assert "# Evidence" in prompt
    assert "construct-x" in prompt
    assert "suggestive" in prompt


def test_system_prompt_skips_view_without_ledger(workspace: Path) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    prompt = ContextBuilder(workspace).build_system_prompt(workspace=workspace)
    assert "# Evidence" not in prompt
