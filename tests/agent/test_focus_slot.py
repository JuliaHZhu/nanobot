from __future__ import annotations

import json

import pytest

from nanobot.agent.focus_slot import focus_slot_context, load_focus_note
from nanobot.agent.tools.context import RequestContext
from nanobot.runtime_context import RUNTIME_CONTEXT_TAG


def _write_slot(workspace, payload) -> None:
    path = workspace / "state" / "focus.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )


def _request(metadata=None) -> RequestContext:
    return RequestContext(
        channel="feishu",
        chat_id="c1",
        original_user_text="ambidextrous activities",
        metadata=dict(metadata or {}),
    )


def test_load_reads_the_slot_note(tmp_path):
    _write_slot(tmp_path, {"focus": "thesis · AMB 层已定", "updated": "2026-12-04 09:10"})
    assert load_focus_note(tmp_path) == ("thesis · AMB 层已定", "2026-12-04 09:10")


@pytest.mark.parametrize("payload", ["", "not json", [], {"focus": ""}, {"focus": 7}, {"updated": "x"}])
def test_load_returns_empty_for_unusable_slots(tmp_path, payload):
    _write_slot(tmp_path, payload)
    assert load_focus_note(tmp_path) == ("", "")


def test_load_returns_empty_when_slot_is_missing(tmp_path):
    assert load_focus_note(tmp_path) == ("", "")
    assert load_focus_note(None) == ("", "")


def test_note_is_flattened_to_one_line_and_bounded(tmp_path):
    _write_slot(tmp_path, {"focus": "第一句\n" + "长" * 500})
    note, _ = load_focus_note(tmp_path)
    assert "\n" not in note
    assert len(note) == 200


async def test_provider_attaches_the_slot_to_a_human_turn(tmp_path):
    _write_slot(tmp_path, {"focus": "thesis · KACQ→AMB→OI→SCA", "updated": "2026-12-04 09:10"})
    block = await focus_slot_context(tmp_path)(_request())
    assert block is not None
    assert block.source == "focus_slot"
    assert block.content.startswith(RUNTIME_CONTEXT_TAG)
    assert "thesis · KACQ→AMB→OI→SCA" in block.content
    assert "2026-12-04 09:10" in block.content


async def test_provider_stays_silent_when_the_slot_is_empty(tmp_path):
    _write_slot(tmp_path, {"focus": "", "updated": "2026-12-04 09:10"})
    assert await focus_slot_context(tmp_path)(_request()) is None


async def test_provider_stays_silent_on_automation_turns(tmp_path):
    _write_slot(tmp_path, {"focus": "thesis · KACQ→AMB→OI→SCA"})
    cron_like = _request({"_cron_trigger": {"job_id": "x", "run_id": "r1"}})
    assert await focus_slot_context(tmp_path)(cron_like) is None
