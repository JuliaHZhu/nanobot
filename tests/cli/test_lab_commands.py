"""Tests for the branch and strategy commands."""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.console import Console
from typer.testing import CliRunner

from nanobot.cli.lab import create_branch_app, create_citation_app, create_strategy_app
from nanobot.evidence import EvidenceStore

runner = CliRunner()


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture()
def branch_cli() -> object:
    return create_branch_app(console=Console(width=200))


@pytest.fixture()
def strategy_cli() -> object:
    return create_strategy_app(console=Console(width=200))


def test_strategy_record_then_list(workspace: Path, strategy_cli) -> None:
    record = runner.invoke(
        strategy_cli,
        ["record", "先画概念图", "--outcome", "win", "--context", "选刊顺利", "--workspace", str(workspace)],
    )
    assert record.exit_code == 0, record.stdout
    assert "Recorded" in record.stdout

    listing = runner.invoke(strategy_cli, ["list", "--workspace", str(workspace)])
    assert listing.exit_code == 0, listing.stdout
    assert "先画概念图" in listing.stdout
    assert "neutral" in listing.stdout or "pick" in listing.stdout


def test_strategy_rejects_a_bad_outcome(workspace: Path, strategy_cli) -> None:
    result = runner.invoke(
        strategy_cli, ["record", "x", "--outcome", "maybe", "--workspace", str(workspace)]
    )

    assert result.exit_code == 1
    assert "outcome" in result.stdout


def test_strategy_avoid_lists_losing_strategies(workspace: Path, strategy_cli) -> None:
    for _ in range(6):
        runner.invoke(
            strategy_cli, ["record", "先找文献", "--outcome", "loss", "--workspace", str(workspace)]
        )

    result = runner.invoke(strategy_cli, ["avoid", "--workspace", str(workspace)])

    assert result.exit_code == 0
    assert "先找文献" in result.stdout


def test_branch_fork_and_list(workspace: Path, branch_cli) -> None:
    store = EvidenceStore(workspace)
    evidence_id = store.add_evidence(quote="早先的证据", source_id="paper-a", locator="p.1").id
    store.add_mark(target="choose-scale", tier="suggestive", evidence_ids=[evidence_id])

    forked = runner.invoke(branch_cli, ["fork", "alt", "--workspace", str(workspace)])
    assert forked.exit_code == 0, forked.stdout
    assert "Forked" in forked.stdout

    listing = runner.invoke(branch_cli, ["list", "--workspace", str(workspace)])
    assert listing.exit_code == 0
    assert "alt" in listing.stdout
    assert "main" in listing.stdout


def test_branch_compare_shows_both_readings(workspace: Path, branch_cli) -> None:
    store = EvidenceStore(workspace)
    evidence_id = store.add_evidence(quote="早先", source_id="paper-a", locator="p.1").id
    store.add_mark(target="t", tier="suggestive", evidence_ids=[evidence_id])
    runner.invoke(branch_cli, ["fork", "alt", "--workspace", str(workspace)])
    branch = EvidenceStore(workspace / "branches" / "alt")
    extra = branch.add_evidence(quote="第二条", source_id="paper-b", locator="p.2").id
    branch.add_mark(target="t", tier="suggestive", evidence_ids=[extra])

    result = runner.invoke(branch_cli, ["compare", "t", "--workspace", str(workspace)])

    assert result.exit_code == 0, result.stdout
    assert "main" in result.stdout and "alt" in result.stdout


def test_branch_fork_refuses_duplicates(workspace: Path, branch_cli) -> None:
    EvidenceStore(workspace).add_evidence(quote="q", source_id="a", locator="p.1")
    runner.invoke(branch_cli, ["fork", "alt", "--workspace", str(workspace)])

    again = runner.invoke(branch_cli, ["fork", "alt", "--workspace", str(workspace)])

    assert again.exit_code == 1
    assert "already exists" in again.stdout


@pytest.fixture()
def citation_cli() -> object:
    return create_citation_app(console=Console(width=200))


def test_citation_ingest_then_rank(workspace: Path, citation_cli, tmp_path: Path) -> None:
    export = tmp_path / "export.jsonl"
    export.write_text(
        "\n".join(
            [
                '{"key": "doi:10.1/a", "title": "Seminal", "year": 1990}',
                '{"key": "doi:10.1/c", "title": "Review", "year": 2020, "references": ["doi:10.1/a"]}',
            ]
        ),
        encoding="utf-8",
    )

    ingested = runner.invoke(
        citation_cli, ["ingest", str(export), "--workspace", str(workspace)]
    )
    assert ingested.exit_code == 0, ingested.stdout

    ranked = runner.invoke(citation_cli, ["rank", "--workspace", str(workspace)])
    assert ranked.exit_code == 0, ranked.stdout
    assert "doi:10.1/a" in ranked.stdout


def test_citation_fronts_lists_co_citation(workspace: Path, citation_cli, tmp_path: Path) -> None:
    export = tmp_path / "export.jsonl"
    export.write_text(
        "\n".join(
            [
                '{"key": "a"}',
                '{"key": "b"}',
                '{"key": "c", "references": ["a", "b"]}',
                '{"key": "d", "references": ["a", "b"]}',
            ]
        ),
        encoding="utf-8",
    )
    runner.invoke(citation_cli, ["ingest", str(export), "--workspace", str(workspace)])

    fronts = runner.invoke(citation_cli, ["fronts", "--workspace", str(workspace)])

    assert fronts.exit_code == 0
    assert "a" in fronts.stdout and "b" in fronts.stdout


def test_citation_stale_on_an_empty_graph_says_ingest_first(citation_cli, workspace: Path) -> None:
    stale = runner.invoke(citation_cli, ["stale", "--workspace", str(workspace)])

    assert stale.exit_code == 0
    assert "No sources yet" in stale.stdout
    assert "Everything is current" not in stale.stdout


def test_citation_structure_reports_metadata_coverage(workspace: Path, citation_cli, tmp_path: Path) -> None:
    export = tmp_path / "export.jsonl"
    export.write_text(
        "\n".join(
            [
                '{"key": "a"}',
                '{"key": "b", "references": ["a", "outside"]}',
            ]
        ),
        encoding="utf-8",
    )
    runner.invoke(citation_cli, ["ingest", str(export), "--workspace", str(workspace)])

    readout = runner.invoke(citation_cli, ["structure", "--workspace", str(workspace)])

    assert readout.exit_code == 0
    assert "3 nodes (2 with metadata, 1 cited-only)" in readout.stdout
