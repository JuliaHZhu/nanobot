"""Search skills, including inside a thick skill's sections."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from nanobot.agent.skill_search import DEFAULT_LIMIT, SkillCorpus, outline, search, section
from nanobot.agent.skills import SkillsLoader
from nanobot.agent.tools.base import Tool, ToolResult, tool_parameters
from nanobot.agent.tools.context import ToolContext


@tool_parameters(
    {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What you need to do; searches names, descriptions, headings."},
            "skill": {"type": "string", "description": "Read one skill instead: its section outline."},
            "heading": {"type": "string", "description": "With skill: return just that section's body."},
            "limit": {"type": "integer", "description": "Max matches, default 5."},
        },
        "additionalProperties": False,
    },
)
class SkillSearchTool(Tool):
    """Find the skill that covers a task, or the section of a long skill."""

    def __init__(self, workspace: Path | None = None) -> None:
        self._workspace = workspace
        self._corpus: SkillCorpus | None = None

    @property
    def name(self) -> str:
        return "skill_search"

    @property
    def read_only(self) -> bool:
        return True

    @property
    def description(self) -> str:
        return (
            "Search installed skills by task, name, or section heading. Pass `skill` to get "
            "that skill's outline, and `heading` to read one section instead of the whole body."
        )

    @classmethod
    def create(cls, ctx: ToolContext) -> "SkillSearchTool":
        return cls(Path(ctx.workspace))

    def _loader(self) -> SkillCorpus:
        if self._workspace is None:
            raise ValueError("no workspace bound to this tool")
        if self._corpus is None:
            self._corpus = SkillCorpus(SkillsLoader(self._workspace))
        return self._corpus

    async def execute(self, **kwargs: Any) -> Any:
        loader = self._loader()
        skill = str(kwargs.get("skill") or "").strip()
        heading = str(kwargs.get("heading") or "").strip()

        if skill:
            if heading:
                body = section(loader, skill, heading)
                if not body:
                    return ToolResult.error(f"no section '{heading}' in skill '{skill}'")
                return json.dumps({"skill": skill, "heading": heading, "body": body}, ensure_ascii=False)
            headings = outline(loader, skill)
            if not headings:
                return ToolResult.error(f"no skill named '{skill}'")
            return json.dumps({"skill": skill, "headings": list(headings)}, ensure_ascii=False)

        query = str(kwargs.get("query") or "").strip()
        if not query:
            return ToolResult.error("pass a query, or a skill name")
        limit = int(kwargs.get("limit") or DEFAULT_LIMIT)
        matches = search(loader, query, limit=limit)
        if not matches:
            return json.dumps({"query": query, "matches": [], "note": "no skill matches"}, ensure_ascii=False)
        return json.dumps(
            {"query": query, "matches": [match.as_dict() for match in matches]},
            ensure_ascii=False,
        )
