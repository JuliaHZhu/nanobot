"""Carry the workspace focus slot into every human turn.

The slot is one sentence in ``<workspace>/state/focus.json`` recording what the
user is working on right now. Telling the model to read it in ``AGENTS.md`` is a
wish, not a guarantee: the instruction can sit in the system prompt while the
turn still skips it. Attaching the note as runtime context removes the choice —
the sentence is in front of the model before it answers.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any, Mapping

from nanobot.runtime_context import RuntimeContextBlock, wrap_runtime_context_lines
from nanobot.session.automation_turns import automation_history_overrides

if TYPE_CHECKING:
    from nanobot.agent.tools.context import RequestContext
    from nanobot.runtime_context import RuntimeContextProvider

FOCUS_STATE_RELPATH = Path("state") / "focus.json"
# A slot is one sentence; anything longer is a task list that belongs elsewhere.
MAX_FOCUS_CHARS = 200
FOCUS_SOURCE = "focus_slot"


def load_focus_note(workspace: Path | str | None) -> tuple[str, str]:
    """Return ``(note, updated)`` from the workspace slot; empty when unset."""
    if workspace is None:
        return "", ""
    path = Path(workspace) / FOCUS_STATE_RELPATH
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return "", ""
    if not isinstance(raw, Mapping):
        return "", ""
    note = raw.get("focus")
    if not isinstance(note, str):
        return "", ""
    note = " ".join(note.split())[:MAX_FOCUS_CHARS].strip()
    updated = raw.get("updated")
    return note, updated if isinstance(updated, str) else ""


def focus_slot_context(workspace: Path | str | None) -> RuntimeContextProvider:
    """Build the provider that carries the focus slot into human turns."""

    async def provider(request: RequestContext) -> RuntimeContextBlock | None:
        # Automation turns have their own instruction; a work slot would only
        # pull them off task.
        _text, automation_meta = automation_history_overrides(request.metadata)
        if automation_meta:
            return None
        note, updated = load_focus_note(workspace)
        if not note:
            return None
        lines = [f"当前专注（用户手写，唯一权威）：{note}"]
        if updated:
            lines.append(f"写入时间：{updated}")
        lines.append("围绕这句话推进，不另起话题；回复里不复述这一行，也不改动它。")
        return RuntimeContextBlock(
            source=FOCUS_SOURCE,
            content=wrap_runtime_context_lines(lines),
        )

    return provider
