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
from datetime import datetime
from pathlib import Path
from typing import Any

from loguru import logger

from nanobot.agent.hook import AgentHook, AgentHookContext

# `skills/<name>` or `plugins/<plugin>/skills/<name>`, in any path-like string.
# The boundary includes whitespace so a shell command such as
# `python3 skills/bee/scripts/bee.py` counts as usage too.
_SKILL_PATH = re.compile(r"(?:^|[\s/\\\"'`])skills[/\\]([^/\\\s\"'`]+)")
# Only two entries actually *use* a skill: reading its SKILL.md, or running a
# script under it. Anything else under the directory is just a path.
_SKILL_READ = re.compile(r"^[/\\]SKILL\.md(?:$|[\s\"'`)\]}·,])")
_SKILL_RUN = re.compile(r"^[/\\]scripts(?:[/\\]|$)")
_NONE_LINE = "skills: none — answered without reading a SKILL.md"
USAGE_MARK = "📖 读了："
# These destinations already show skill usage (CLI line) or are not a person's
# chat (automation turns), so they get no in-message footer.
FOOTER_QUIET_CHANNELS = frozenset({"cli", "cron", "heartbeat", "system", "subagent", "trigger"})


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


def skill_uses_in_text(text: str) -> list[tuple[str, str]]:
    """``(name, kind)`` pairs for the paths that really use a skill.

    ``kind`` is ``read`` for ``skills/<name>/SKILL.md`` and ``run`` for
    ``skills/<name>/scripts/...``; other files under the directory do not count,
    which keeps the record honest about what was actually consulted.
    """
    uses: list[tuple[str, str]] = []
    for match in _SKILL_PATH.finditer(text):
        name = match.group(1).strip()
        if not name or name in {"SKILL.md", "scripts", "."}:
            continue
        tail = text[match.end():]
        if _SKILL_READ.match(tail):
            kind = "read"
        elif _SKILL_RUN.match(tail):
            kind = "run"
        else:
            continue
        use = (name, kind)
        if use not in uses:
            uses.append(use)
    return uses


def skill_uses_in_tool_calls(
    tool_calls: Iterable[Any],
    *,
    tool_names: Iterable[str] = ("read_file", "exec"),
) -> list[tuple[str, str]]:
    """Every (skill, read|run) pair referenced by a turn's tool arguments.

    Only the two entry points that can actually consult a skill are inspected:
    the ``path`` a read tool opens and the ``command`` a shell tool runs. A
    search tool that merely mentions a skill path does not count as usage.
    """
    allowed = set(tool_names)
    found: list[tuple[str, str]] = []
    for tool_call in tool_calls:
        if allowed and getattr(tool_call, "name", None) not in allowed:
            continue
        for text in _walk(_arguments_of(tool_call)):
            for use in skill_uses_in_text(text):
                if use not in found:
                    found.append(use)
    return found


class SkillUsageHook(AgentHook):
    """Accumulate skill references across a turn and report them once at the end.

    Three report channels share the same observation:
    ``emit`` (one CLI line), ``log_path`` (append-only usage log) and the
    ``footer`` appended to the reply itself so remote chats see it too.
    """

    def __init__(
        self,
        emit: Callable[[str], None] | None = None,
        *,
        log_path: Path | None = None,
        footer: bool = False,
        session: str = "",
    ) -> None:
        self._emit = emit
        self._log_path = log_path
        self._footer = footer
        self._session = session
        self._names: list[str] = []
        self._uses: list[tuple[str, str]] = []

    async def before_execute_tools(self, context: AgentHookContext) -> None:
        tool_calls = getattr(context, "tool_calls", ()) or ()
        for use in skill_uses_in_tool_calls(tool_calls):
            if use not in self._uses:
                self._uses.append(use)
        for name in skills_in_tool_calls(tool_calls):
            if name not in self._names:
                self._names.append(name)

    def finalize_content(self, context: AgentHookContext, content: str | None) -> str | None:
        """Append ``📖 读了：…`` once, so the footer never doubles up."""
        if not self._footer or not content or not self._uses:
            return content
        if USAGE_MARK in content:
            return content
        names = self.used_names()
        if not names:
            return content
        return f"{content}\n\n{USAGE_MARK}{'、'.join(names)}"

    def used_names(self) -> list[str]:
        names: list[str] = []
        for name, _kind in self._uses:
            if name not in names:
                names.append(name)
        return names

    async def on_finally(self, _context: Any = None) -> None:
        if self._log_path is not None and self._uses:
            self._write_log()
        if self._emit is not None:
            self._emit(format_usage(self._names))

    def _write_log(self) -> None:
        stamp = datetime.now().astimezone().isoformat(timespec="seconds")
        try:
            self._log_path.parent.mkdir(parents=True, exist_ok=True)
            with self._log_path.open("a", encoding="utf-8") as handle:
                for name, kind in self._uses:
                    handle.write(f"{stamp}\t{name}\t{kind}\t{self._session}\n")
        except OSError as error:
            logger.warning("skill usage log write failed: {}", error)

    @property
    def names(self) -> list[str]:
        return list(self._names)

    @property
    def uses(self) -> list[tuple[str, str]]:
        return list(self._uses)


def make_skill_usage_hook(
    emit: Callable[[str], None] | None,
    *,
    log_path: Path | None = None,
    footer: bool = False,
) -> Callable[[Any], AgentHook | None]:
    """Factory matching the loop's hook-factory signature."""

    def factory(context: Any = None) -> AgentHook | None:
        channel = str(getattr(context, "channel", "") or "")
        session = str(getattr(context, "session_key", "") or "")
        return SkillUsageHook(
            emit=emit,
            log_path=log_path,
            footer=footer and channel not in FOOTER_QUIET_CHANNELS,
            session=session,
        )

    return factory
