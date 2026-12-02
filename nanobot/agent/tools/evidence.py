"""Evidence ledger tools: record quotes, mark confidence, prove a claim.

These tools replace the old "remember this" path for research claims. A claim is
never written down; it is recomputed from the marks that point at it, so what an
agent reports can always be expanded back into the quotes it rests on.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from nanobot.agent.tools.base import Tool, ToolResult, tool_parameters
from nanobot.agent.tools.context import ToolContext, current_request_context
from nanobot.evidence.store import EvidenceError, EvidenceStore
from nanobot.evidence.tiers import HUMAN_SOURCE, TIER_ORDER, aggregate

_TIER_HELP = " | ".join(TIER_ORDER)


def _workspace(ctx: ToolContext | None, request_workspace: Path | None) -> Path:
    if request_workspace is not None:
        return Path(request_workspace)
    if ctx is not None:
        return Path(ctx.workspace)
    raise EvidenceError("no workspace is bound to this request")


def _store(ctx: ToolContext | None, request_workspace: Path | None) -> EvidenceStore:
    return EvidenceStore(_workspace(ctx, request_workspace))


@tool_parameters(
    {
        "type": "object",
        "properties": {
            "quote": {"type": "string", "description": "Verbatim source text."},
            "source_id": {"type": "string", "description": "Document or chat id."},
            "locator": {"type": "string", "description": "Page, section, or line."},
        },
        "required": ["quote", "source_id", "locator"],
        "additionalProperties": False,
    },
)
class EvidenceAddTool(Tool):
    """Append one verbatim quote to the workspace evidence ledger."""

    def __init__(self, ctx: ToolContext | None = None) -> None:
        self._ctx = ctx

    @property
    def name(self) -> str:
        return "evidence_add"

    @property
    def description(self) -> str:
        return "Record a verbatim quote as evidence. Paraphrases are rejected."

    @classmethod
    def create(cls, ctx: ToolContext) -> "EvidenceAddTool":
        return cls(ctx)

    async def execute(self, **kwargs: Any) -> Any:
        request = current_request_context()
        try:
            store = _store(self._ctx, request.workspace if request else None)
            event = store.add_evidence(
                quote=str(kwargs["quote"]),
                source_id=str(kwargs["source_id"]),
                locator=str(kwargs["locator"]),
            )
        except EvidenceError as exc:
            return ToolResult.error(str(exc))
        return json.dumps({"evidence_id": event.id, "source_id": event.source_id})


@tool_parameters(
    {
        "type": "object",
        "properties": {
            "target": {"type": "string", "description": "Claim, term, or construct."},
            "tier": {"type": "string", "enum": list(TIER_ORDER), "description": f"{_TIER_HELP}."},
            "evidence_ids": {"type": "array", "items": {"type": "integer"}, "description": "Cited evidence ids."},
            "stance": {"type": "string", "enum": ["support", "contradict"]},
        },
        "required": ["target", "tier", "evidence_ids"],
        "additionalProperties": False,
    },
)
class EvidenceMarkTool(Tool):
    """Append a confidence mark for one target."""

    def __init__(self, ctx: ToolContext | None = None) -> None:
        self._ctx = ctx

    @property
    def name(self) -> str:
        return "evidence_mark"

    @property
    def description(self) -> str:
        return (
            "Mark a target's confidence with the evidence it cites. 'verified' is human-only; "
            "contradictions are new marks, never replacements."
        )

    @classmethod
    def create(cls, ctx: ToolContext) -> "EvidenceMarkTool":
        return cls(ctx)

    async def execute(self, **kwargs: Any) -> Any:
        request = current_request_context()
        source_kind = (
            "human"
            if request is not None and request.metadata.get("human_mark") is True
            else "ai_infer"
        )
        try:
            store = _store(self._ctx, request.workspace if request else None)
            event = store.add_mark(
                target=str(kwargs["target"]),
                tier=str(kwargs["tier"]),
                evidence_ids=[int(value) for value in kwargs["evidence_ids"]],
                stance=str(kwargs.get("stance") or "support"),
                source_kind=source_kind,
            )
        except EvidenceError as exc:
            return ToolResult.error(str(exc))
        reading = aggregate(store, str(kwargs["target"]))
        return json.dumps({"mark_id": event.id, "reading": reading.as_dict()}, ensure_ascii=False)


@tool_parameters(
    {
        "type": "object",
        "properties": {
            "target": {"type": "string", "description": "Claim, term, or construct."},
            "query": {
                "type": "string",
                "description": "Instead of a target: search quotes. Supports source:/locator:/id: filters.",
            },
            "limit": {"type": "integer"},
        },
        "additionalProperties": False,
        "anyOf": [{"required": ["target"]}, {"required": ["query"]}],
    },
)
class EvidenceProveTool(Tool):
    """Recompute one target's reading, or retrieve the quotes that match a query."""

    def __init__(self, ctx: ToolContext | None = None) -> None:
        self._ctx = ctx

    @property
    def name(self) -> str:
        return "evidence_prove"

    @property
    def read_only(self) -> bool:
        return True

    @property
    def description(self) -> str:
        return (
            "Read the ledger. With `target`: its confidence and full evidence chain. "
            "With `query`: locally ranked quotes (BM25, deterministic), before any assertion."
        )

    @classmethod
    def create(cls, ctx: ToolContext) -> "EvidenceProveTool":
        return cls(ctx)

    async def execute(self, **kwargs: Any) -> Any:
        from nanobot.evidence.search import DEFAULT_LIMIT as SEARCH_LIMIT
        from nanobot.evidence.search import EvidenceIndex

        request = current_request_context()
        target = str(kwargs.get("target") or "").strip()
        query = str(kwargs.get("query") or "").strip()
        try:
            if query and not target:
                index = EvidenceIndex(_workspace(self._ctx, request.workspace if request else None))
                hits = index.search(query, limit=int(kwargs.get("limit") or SEARCH_LIMIT))
                return json.dumps(
                    {"query": query, "count": len(hits), "hits": [hit.as_dict() for hit in hits]},
                    ensure_ascii=False,
                )
            store = _store(self._ctx, request.workspace if request else None)
            reading = aggregate(store, target)
            chain = [
                {
                    "evidence_id": event.id,
                    "source_id": event.source_id,
                    "locator": event.payload.get("locator", ""),
                    "quote": event.quote,
                    "occurred_at": event.occurred_at,
                }
                for event in store.get_many(list(reading.evidence_ids))
            ]
        except EvidenceError as exc:
            return ToolResult.error(str(exc))
        return json.dumps(
            {"reading": reading.as_dict(), "summary": reading.summary(), "evidence": chain},
            ensure_ascii=False,
        )


@tool_parameters(
    {
        "type": "object",
        "properties": {
            "mode": {"type": "string", "enum": ["stamp", "recheck"]},
            "limit": {"type": "integer"},
            "older_than_days": {"type": "integer", "description": "Recheck cutoff, default 90."},
        },
        "required": ["mode"],
        "additionalProperties": False,
    },
)
class EvidenceReviewTool(Tool):
    """List the readings that need a human decision or a fresh look."""

    def __init__(self, ctx: ToolContext | None = None) -> None:
        self._ctx = ctx

    @property
    def name(self) -> str:
        return "evidence_review"

    @property
    def read_only(self) -> bool:
        return True

    @property
    def description(self) -> str:
        return (
            "List readings needing attention: 'stamp' for unverified ones, "
            "'recheck' for those whose evidence has aged. Read-only."
        )

    @classmethod
    def create(cls, ctx: ToolContext) -> "EvidenceReviewTool":
        return cls(ctx)

    async def execute(self, **kwargs: Any) -> Any:
        from nanobot.evidence.review import recheck_queue, stamp_queue

        request = current_request_context()
        mode = str(kwargs["mode"])
        limit = int(kwargs.get("limit") or 20)
        try:
            store = _store(self._ctx, request.workspace if request else None)
            if mode == "stamp":
                items = [item.as_dict() for item in stamp_queue(store, limit=limit)]
            elif mode == "recheck":
                older = int(kwargs.get("older_than_days") or 90)
                items = [
                    item.as_dict()
                    for item in recheck_queue(store, older_than_days=older, limit=limit)
                ]
            else:
                return ToolResult.error(f"unknown mode: {mode}")
        except EvidenceError as exc:
            return ToolResult.error(str(exc))
        return json.dumps({"mode": mode, "count": len(items), "items": items}, ensure_ascii=False)


def human_source_allowed() -> str:
    """The one source kind allowed to mint a verified tier."""
    return HUMAN_SOURCE
