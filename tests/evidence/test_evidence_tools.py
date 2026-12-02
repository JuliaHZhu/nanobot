"""Tests for the evidence tools the agent actually calls."""

from __future__ import annotations

import asyncio
import json

import pytest

from nanobot.agent.tools.context import RequestContext, ToolContext, request_context
from nanobot.agent.tools.evidence import EvidenceAddTool, EvidenceMarkTool, EvidenceProveTool
from nanobot.evidence import EvidenceStore, aggregate


@pytest.fixture()
def workspace(tmp_path):
    return tmp_path / "workspace"


@pytest.fixture()
def bound(workspace):
    workspace.mkdir(parents=True, exist_ok=True)
    ctx = ToolContext(config=_tools_config(), workspace=str(workspace))
    request = RequestContext(channel="cli", chat_id="c1", workspace=workspace)
    with request_context(request):
        yield ctx


def _tools_config():
    from nanobot.config.schema import ToolsConfig

    return ToolsConfig()


def test_add_then_mark_then_prove(bound, workspace) -> None:
    add = EvidenceAddTool.create(bound)
    mark = EvidenceMarkTool.create(bound)
    prove = EvidenceProveTool.create(bound)

    first = json.loads(_run(add.execute(
        quote="The construct was measured with five items.",
        source_id="paper-2024-a",
        locator="p.7",
    )))
    second = json.loads(_run(add.execute(
        quote="A second study used an equivalent five-item scale.",
        source_id="paper-2025-b",
        locator="Table 2",
    )))

    _run(mark.execute(
        target="five-item scale",
        tier="provisional",
        evidence_ids=[first["evidence_id"], second["evidence_id"]],
    ))

    payload = json.loads(_run(prove.execute(target="five-item scale")))
    assert payload["reading"]["tier"] == "provisional"
    assert payload["reading"]["support_sources"] == ["paper-2024-a", "paper-2025-b"]
    assert [item["source_id"] for item in payload["evidence"]] == ["paper-2024-a", "paper-2025-b"]
    assert "provisional" in payload["summary"]


def test_tool_refuses_paraphrase_and_ai_verification(bound) -> None:
    add = EvidenceAddTool.create(bound)
    mark = EvidenceMarkTool.create(bound)

    refused = asyncio.run(add.execute(quote="   ", source_id="s", locator="p.1"))
    assert getattr(refused, "is_error", False) is True

    evidence_id = json.loads(_run(add.execute(quote="exact words", source_id="s", locator="p.1")))[
        "evidence_id"
    ]
    ai_verified = asyncio.run(mark.execute(target="t", tier="verified", evidence_ids=[evidence_id]))
    assert getattr(ai_verified, "is_error", False) is True
    assert "human" in str(ai_verified)


def test_contradiction_is_appended_not_replacing(bound, workspace) -> None:
    add = EvidenceAddTool.create(bound)
    mark = EvidenceMarkTool.create(bound)

    support = json.loads(_run(add.execute(quote="holds", source_id="a", locator="p.1")))["evidence_id"]
    contra = json.loads(_run(add.execute(quote="fails here", source_id="b", locator="p.2")))["evidence_id"]
    _run(mark.execute(target="edge", tier="suggestive", evidence_ids=[support]))
    _run(mark.execute(target="edge", tier="suggestive", evidence_ids=[contra], stance="contradict"))

    reading = aggregate(EvidenceStore(workspace), "edge")
    assert reading.tier == "suggestive"
    assert reading.contested is True
    assert reading.support_marks == 1 and reading.contradict_marks == 1


def _run(awaitable):
    result = asyncio.run(awaitable)
    assert not getattr(result, "is_error", False), result
    return str(result)
