"""Show which skills a turn actually used — or that it used none.

A skill is not "called" through an API: the agent loads one by reading its
`SKILL.md` (or running a script under it). So usage is derived from the turn's
tool arguments, which keeps the observation honest — a skill that was merely
listed in the index does not count.

Reporting "none" matters as much as reporting a name: a turn that answers from
general knowledge instead of the library is exactly the drift a research cockpit
needs to make visible.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from nanobot.agent.hook import AgentHook, AgentHookContext

# `skills/<name>` or `plugins/<plugin>/skills/<name>`, in any path-like string.
# The boundary includes whitespace so a shell command such as
# `python3 skills/bee/scripts/bee.py` counts as usage too.
_SKILL_PATH = re.compile(r"(?:^|[\s/\\\"'`])skills[/\\]([^/\\\s\"'`]+)")
_NONE_LINE = "skills: none — answered without reading a SKILL.md"


def skill_names_in_text(text: str) -> list[str]:
    """Skill names mentioned by a path inside one string."""
    names: list[str] = []
    for match in _SKILL_PATH.finditer(text):
        name = match.group(1).strip()
        if name and name not in {"SKILL.md", "scripts", "."} and name not in names:
            names.append(name)
    return names


def _walk(value: Any) -> Iterable[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for item in value.values():
            yield from _walk(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk(item)


def _arguments_of(tool_call: Any) -> Any:
    arguments = getattr(tool_call, "arguments", None)
    if arguments is None:
        return {}
    if isinstance(arguments, str):
        try:
            return json.loads(arguments)
        except json.JSONDecodeError:
            return arguments
    return arguments


def skills_in_tool_calls(tool_calls: Iterable[Any]) -> list[str]:
    """Every skill referenced by a turn's tool arguments, in first-use order."""
    found: list[str] = []
    for tool_call in tool_calls:
        for text in _walk(_arguments_of(tool_call)):
            for name in skill_names_in_text(text):
                if name not in found:
                    found.append(name)
    return found


def format_usage(names: list[str]) -> str:
    if not names:
        return _NONE_LINE
    joined = ", ".join(names)
    return f"skills: {joined}"


class SkillUsageHook(AgentHook):
    """Accumulate skill references across a turn and report them once at the end."""

    def __init__(self, emit: Callable[[str], None] | None = None) -> None:
        self._emit = emit
        self._names: list[str] = []

    async def before_execute_tools(self, context: AgentHookContext) -> None:
        for name in skills_in_tool_calls(getattr(context, "tool_calls", ()) or ()):
            if name not in self._names:
                self._names.append(name)

    async def on_finally(self, _context: Any = None) -> None:
        if self._emit is None:
            return
        self._emit(format_usage(self._names))

    @property
    def names(self) -> list[str]:
        return list(self._names)


def make_skill_usage_hook(emit: Callable[[str], None] | None) -> Callable[[Any], AgentHook | None]:
    """Factory matching the loop's hook-factory signature."""

    def factory(_context: Any = None) -> AgentHook | None:
        return SkillUsageHook(emit=emit)

    return factory
