"""Tests for the evidence commands: list, show, review, stamp."""

from __future__ import annotations

from pathlib import Path

import pytest
from rich.console import Console
from typer.testing import CliRunner

from nanobot.cli.lab import create_evidence_app
from nanobot.evidence import EvidenceStore

runner = CliRunner()


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture()
def evidence_cli() -> object:
    return create_evidence_app(console=Console(width=200))


def _seed(workspace: Path) -> None:
    store = EvidenceStore(workspace)
    first = store.add_evidence(quote="边界条件应显式写出", source_id="paper-a", locator="p.12").id
    second = store.add_evidence(quote="必须给出适用情境", source_id="paper-b", locator="p.4").id
    store.add_mark(target="构念X边界", tier="provisional", evidence_ids=[first, second])


def test_list_shows_targets(workspace: Path, evidence_cli) -> None:
    _seed(workspace)

    result = runner.invoke(evidence_cli, ["list", "--workspace", str(workspace)])

    assert result.exit_code == 0, result.stdout
    assert "构念X边界" in result.stdout
    assert "provisional" in result.stdout


def test_list_on_an_empty_ledger_says_so(workspace: Path, evidence_cli) -> None:
    result = runner.invoke(evidence_cli, ["list", "--workspace", str(workspace)])

    assert result.exit_code == 0, result.stdout
    assert "Empty ledger" in result.stdout


def test_show_prints_the_quotes(workspace: Path, evidence_cli) -> None:
    _seed(workspace)

    result = runner.invoke(evidence_cli, ["show", "构念X边界", "--workspace", str(workspace)])

    assert result.exit_code == 0, result.stdout
    assert "边界条件应显式写出" in result.stdout
    assert "paper-a" in result.stdout


def test_review_lists_the_stamp_queue(workspace: Path, evidence_cli) -> None:
    _seed(workspace)

    result = runner.invoke(evidence_cli, ["review", "--workspace", str(workspace)])

    assert result.exit_code == 0, result.stdout
    assert "stamp?" in result.stdout


def test_stamp_mints_verified(workspace: Path, evidence_cli) -> None:
    _seed(workspace)

    stamped = runner.invoke(evidence_cli, ["stamp", "构念X边界", "--workspace", str(workspace)])
    assert stamped.exit_code == 0, stamped.stdout
    assert "verified" in stamped.stdout

    listing = runner.invoke(evidence_cli, ["list", "--workspace", str(workspace)])
    assert "verified" in listing.stdout


def test_stamp_refuses_a_target_without_evidence(workspace: Path, evidence_cli) -> None:
    result = runner.invoke(evidence_cli, ["stamp", "空目标", "--workspace", str(workspace)])

    assert result.exit_code == 1
    assert "cites no evidence" in result.stdout


def test_stamp_accepts_explicit_evidence_ids(workspace: Path, evidence_cli) -> None:
    store = EvidenceStore(workspace)
    evidence_id = store.add_evidence(quote="单独一条", source_id="paper-z", locator="p.1").id
    store.add_mark(target="t", tier="suggestive", evidence_ids=[evidence_id])

    result = runner.invoke(
        evidence_cli,
        ["stamp", "t", "--evidence", str(evidence_id), "--workspace", str(workspace)],
    )

    assert result.exit_code == 0, result.stdout
    assert "verified" in result.stdout
