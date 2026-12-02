"""Tests for skill-usage reporting."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from nanobot.agent.hooks import (
    SkillUsageHook,
    format_usage,
    make_skill_usage_hook,
    skill_names_in_text,
    skills_in_tool_calls,
)


def test_extracts_a_workspace_skill_read() -> None:
    text = "/home/me/.nanobot/workspace/skills/term-audit/SKILL.md"

    assert skill_names_in_text(text) == ["term-audit"]


def test_extracts_a_relative_path() -> None:
    assert skill_names_in_text("skills/scale-verifier/SKILL.md") == ["scale-verifier"]


def test_extracts_a_plugin_skill() -> None:
    assert skill_names_in_text("plugins/acme/skills/report/SKILL.md") == ["report"]


def test_extracts_a_script_invocation() -> None:
    command = "python3 skills/bee/scripts/bee.py decompress bricolage"

    assert skill_names_in_text(command) == ["bee"]


def test_ignores_lookalikes_and_bare_roots() -> None:
    assert skill_names_in_text("notskills/x/SKILL.md") == []
    assert skill_names_in_text("skills/") == []
    assert skill_names_in_text("skills") == []


def test_deduplicates_within_one_string() -> None:
    text = "skills/bee/SKILL.md and skills/bee/scripts/bee.py"

    assert skill_names_in_text(text) == ["bee"]


class _ToolCall:
    def __init__(self, name: str, arguments: object) -> None:
        self.name = name
        self.arguments = arguments


def test_reads_arguments_across_nesting() -> None:
    calls = [
        _ToolCall("read_file", {"path": "skills/term-audit/SKILL.md"}),
        _ToolCall("exec", {"command": "python3 skills/scale-verifier/scripts/run.py"}),
    ]

    assert skills_in_tool_calls(calls) == ["term-audit", "scale-verifier"]


def test_parses_json_string_arguments() -> None:
    calls = [_ToolCall("read_file", '{"path": "skills/bee/SKILL.md"}')]

    assert skills_in_tool_calls(calls) == ["bee"]


def test_no_skill_use_is_reported_explicitly() -> None:
    assert skills_in_tool_calls([_ToolCall("read_file", {"path": "notes.md"})]) == []
    assert format_usage([]) == "skills: none — answered without reading a SKILL.md"


def test_format_lists_names() -> None:
    assert format_usage(["a", "b"]) == "skills: a, b"


@pytest.mark.asyncio
async def test_hook_reports_once_at_the_end() -> None:
    emitted: list[str] = []
    hook = SkillUsageHook(emit=emitted.append)
    context = SimpleNamespace(
        tool_calls=[_ToolCall("read_file", {"path": "skills/term-audit/SKILL.md"})]
    )

    await hook.before_execute_tools(context)
    await hook.before_execute_tools(
        SimpleNamespace(tool_calls=[_ToolCall("read_file", {"path": "skills/bee/SKILL.md"})])
    )
    await hook.on_finally(SimpleNamespace())

    assert emitted == ["skills: term-audit, bee"]


@pytest.mark.asyncio
async def test_hook_reports_none_for_a_bare_turn() -> None:
    emitted: list[str] = []
    hook = SkillUsageHook(emit=emitted.append)

    await hook.before_execute_tools(SimpleNamespace(tool_calls=[]))
    await hook.on_finally(SimpleNamespace())

    assert emitted and emitted[0].startswith("skills: none")


def test_factory_returns_a_hook() -> None:
    factory = make_skill_usage_hook(lambda _line: None)

    assert isinstance(factory(None), SkillUsageHook)


@pytest.mark.asyncio
async def test_composite_hook_forwards_to_the_usage_hook() -> None:
    from nanobot.agent.hook import CompositeHook

    emitted: list[str] = []
    usage = SkillUsageHook(emit=emitted.append)
    composite = CompositeHook([usage])

    await composite.before_execute_tools(
        SimpleNamespace(tool_calls=[_ToolCall("read_file", {"path": "skills/bee/SKILL.md"})])
    )
    await composite.on_finally(SimpleNamespace())

    assert emitted == ["skills: bee"]
