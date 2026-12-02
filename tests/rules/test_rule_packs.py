"""Tests for the budgeted rule-pack mount."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.agent.context import ContextBuilder
from nanobot.rules import MAX_RULE_CHARS, build_view, packs_dir, read_packs, survival


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


def _write_pack(workspace: Path, name: str, rules: list[str]) -> None:
    directory = packs_dir(workspace)
    directory.mkdir(parents=True, exist_ok=True)
    body = f"# Rules {name}\n\n" + "\n".join(f"- {rule}" for rule in rules) + "\n"
    (directory / f"{name}.md").write_text(body, encoding="utf-8")


def test_no_packs_means_no_section(workspace: Path) -> None:
    assert build_view(workspace) == ""


def test_only_bullets_are_rules(workspace: Path) -> None:
    directory = packs_dir(workspace)
    directory.mkdir(parents=True)
    (directory / "2026-01-01.md").write_text(
        "# Title\n\nSome prose that is not a rule.\n\n- keep this\n* and this\n", encoding="utf-8"
    )

    pack = read_packs(workspace)[0]
    assert [rule.text for rule in pack.rules] == ["keep this", "and this"]


def test_mount_prefers_the_newest_pack(workspace: Path) -> None:
    _write_pack(workspace, "2026-01-01", ["old rule"])
    _write_pack(workspace, "2026-01-02", ["new rule"])

    view = build_view(workspace)

    assert "new rule" in view
    assert "old rule" not in view


def test_budget_is_hard(workspace: Path) -> None:
    _write_pack(workspace, "2026-01-01", [f"rule {index}" for index in range(30)])

    lines = [line for line in build_view(workspace, budget=10).splitlines() if line.startswith("- ")]
    assert len(lines) == 10


def test_a_rule_line_is_clipped_to_one_readable_line(workspace: Path) -> None:
    _write_pack(workspace, "2026-01-01", ["x" * 500])

    line = next(line for line in build_view(workspace).splitlines() if line.startswith("- "))
    assert line.endswith("…")
    assert len(line) <= MAX_RULE_CHARS + 2


def test_reappearing_rules_are_promoted_to_long_term(workspace: Path) -> None:
    for day in ("01", "02", "03"):
        _write_pack(workspace, f"2026-01-{day}", ["always do the check", f"day {day} detail"])
    _write_pack(workspace, "2026-01-04", ["brand new rule"])

    view = build_view(workspace, promote_after=3)

    assert "always do the check" in view
    assert "brand new rule" in view
    # The newest pack alone would have dropped the recurring rule; promotion kept it.
    assert "long-term" in view


def test_survival_counts_distinct_packs(workspace: Path) -> None:
    _write_pack(workspace, "2026-01-01", ["same rule", "same rule"])
    _write_pack(workspace, "2026-01-02", ["Same  Rule."])

    counts = survival(workspace)
    assert counts == {"same rule": 2}


def test_context_mounts_the_rules(workspace: Path) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    _write_pack(workspace, "2026-01-01", ["lead with the conclusion"])

    prompt = ContextBuilder(workspace).build_system_prompt(workspace=workspace)

    assert "# Rules" in prompt
    assert "lead with the conclusion" in prompt


def test_context_skips_rules_without_packs(workspace: Path) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    prompt = ContextBuilder(workspace).build_system_prompt(workspace=workspace)
    assert "# Rules" not in prompt
