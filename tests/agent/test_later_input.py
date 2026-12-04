from __future__ import annotations

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from agent.session_helpers import make_agent_loop
from nanobot.agent.session_inbox import SessionInbox
from nanobot.bus.events import InboundMessage, OutboundMessage
from nanobot.bus.queue import MessageBus
from nanobot.command.later import DEFER_INPUT_META, register_later_commands
from nanobot.command.results import message_text
from nanobot.command.router import CommandContext, CommandRouter
from nanobot.providers.base import LLMResponse
from nanobot.session.recovery import PENDING_FOLLOWUP_ID_KEY, pending_followups


@pytest.fixture
async def loop(tmp_path):
    provider = MagicMock(aclose=AsyncMock())
    provider.get_default_model.return_value = "test-model"
    provider.generation = SimpleNamespace(max_tokens=4096)
    provider.chat_stream_with_retry = AsyncMock(
        return_value=LLMResponse(content="Reviewed", tool_calls=[], usage=None)
    )
    agent = make_agent_loop(bus=MessageBus(), provider=provider, workspace=tmp_path, model="test-model")
    try:
        yield agent
    finally:
        await agent.aclose()


def _inbound(content: str, chat_id: str) -> InboundMessage:
    return InboundMessage(channel="weixin", sender_id="user", chat_id=chat_id, content=content)


async def _outbound_texts(loop) -> list[str]:
    texts = []
    while not loop.bus.outbound.empty():
        message = loop.bus.outbound.get_nowait()
        if isinstance(message, OutboundMessage):
            texts.append(message.content)
    return texts


async def _dispatch(loop, key: str, content: str) -> OutboundMessage:
    router = CommandRouter()
    register_later_commands(router)
    msg = InboundMessage(channel="websocket", sender_id="user", chat_id=key.split(":", 1)[1], content=content)
    ctx = CommandContext(msg=msg, session=None, key=key, raw=content, loop=loop, is_user_turn=True)
    response = await router.dispatch(ctx)
    assert isinstance(response, OutboundMessage)
    return response


async def _wait_until_queued(loop, key: str) -> None:
    async with asyncio.timeout(3):
        while (inbox := loop._pending_queues.get(key)) is None or inbox.empty():
            await asyncio.sleep(0)


async def test_later_input_waits_for_the_running_turn_instead_of_being_injected(loop) -> None:
    first_call = asyncio.Event()
    release = asyncio.Event()
    calls: list[str] = []
    later_text = "顺便把 README 也读一遍"

    async def respond(**kwargs):
        calls.append(str(kwargs["messages"]))
        if len(calls) == 1:
            first_call.set()
            await release.wait()
        return LLMResponse(content="Reviewed")

    loop.provider.chat_stream_with_retry = AsyncMock(side_effect=respond)
    run = asyncio.create_task(loop.run())
    try:
        await loop.bus.publish_inbound(_inbound("Review the project", "later"))
        await asyncio.wait_for(first_call.wait(), 3)
        await loop.bus.publish_inbound(_inbound(f"/later {later_text}", "later"))
        await _wait_until_queued(loop, "weixin:later")
        # The queued input must not have joined the turn that is still running.
        assert len(calls) == 1

        release.set()
        await asyncio.wait_for(asyncio.gather(*loop._active_tasks["weixin:later"]), 5)

        assert len(calls) == 2
        assert later_text not in calls[0]
        assert later_text in calls[1]
        # Two finished turns mean two replies, not one turn with an interjection.
        assert (await _outbound_texts(loop)).count("Reviewed") == 2
    finally:
        release.set()
        loop.stop()
        await asyncio.wait_for(run, 5)


async def test_deferred_input_gets_a_durable_id_while_its_turn_is_pending(loop) -> None:
    key = "websocket:journal"
    loop.sessions.get_or_create(key)
    queued = InboundMessage(
        channel="websocket", sender_id="user", chat_id="journal", content="later please",
        metadata={DEFER_INPUT_META: True, "webui": True},
    )

    prepared = await loop._prepare_followup(SessionInbox(), queued)

    assert prepared is not None
    identifier = prepared.metadata[PENDING_FOLLOWUP_ID_KEY]
    assert identifier
    assert [item.content for item in pending_followups(loop.sessions.get_or_create(key))] == ["later please"]


async def test_queue_lists_deferred_inputs_and_drops_one(loop) -> None:
    key = "websocket:queue"
    loop.sessions.get_or_create(key)
    deferred = InboundMessage(
        channel="websocket", sender_id="user", chat_id="queue", content="second task",
        metadata={DEFER_INPUT_META: True},
    )
    identifier = await loop.sessions.state.queue_followup(key, deferred)
    assert identifier is not None
    queued = replace(deferred, metadata={**deferred.metadata, PENDING_FOLLOWUP_ID_KEY: identifier})

    listing = message_text(await _dispatch(loop, key, "/queue"))
    assert "1 queued" in listing
    assert "second task" in listing
    assert identifier[:4] in listing

    inbox = SessionInbox()
    loop._pending_queues.install(key, inbox)
    inbox.put_nowait(queued)
    try:
        dropped = message_text(await _dispatch(loop, key, "/queue drop 1"))
        assert "Dropped" in dropped
        assert inbox.empty()
    finally:
        loop._pending_queues.detach(key, inbox)

    assert pending_followups(loop.sessions.get_or_create(key)) == []
    assert "Queue is empty" in message_text(await _dispatch(loop, key, "/queue"))


async def test_queue_drop_reports_a_position_that_does_not_exist(loop) -> None:
    key = "websocket:queue-empty"
    loop.sessions.get_or_create(key)

    assert "Queue is empty" in message_text(await _dispatch(loop, key, "/queue drop 3"))


async def test_queue_covers_channels_that_cannot_journal_followups(loop) -> None:
    """Feishu-style input never gets a follow-up id, yet must stay visible."""
    key = "feishu:chat-1"
    queued = InboundMessage(
        channel="feishu", sender_id="user", chat_id="chat-1", content="read the appendix too",
        metadata={DEFER_INPUT_META: True, "original_command": "/later"},
    )
    inbox = SessionInbox()
    loop._pending_queues.install(key, inbox)
    inbox.put_nowait(queued)
    try:
        listing = message_text(await _dispatch(loop, key, "/queue"))
        assert "1 queued" in listing
        assert "read the appendix too" in listing

        assert "Dropped" in message_text(await _dispatch(loop, key, "/queue drop 1"))
        assert inbox.empty()
    finally:
        loop._pending_queues.detach(key, inbox)


async def test_queue_text_waits_for_the_running_turn_like_later(loop) -> None:
    first_call = asyncio.Event()
    release = asyncio.Event()
    calls: list[str] = []
    queued_text = "把这句话排进队列"

    async def respond(**kwargs):
        calls.append(str(kwargs["messages"]))
        if len(calls) == 1:
            first_call.set()
            await release.wait()
        return LLMResponse(content="Reviewed")

    loop.provider.chat_stream_with_retry = AsyncMock(side_effect=respond)
    run = asyncio.create_task(loop.run())
    try:
        await loop.bus.publish_inbound(_inbound("Review the project", "queue-e2e"))
        await asyncio.wait_for(first_call.wait(), 3)
        await loop.bus.publish_inbound(_inbound(f"/queue {queued_text}", "queue-e2e"))
        await _wait_until_queued(loop, "weixin:queue-e2e")
        assert len(calls) == 1

        release.set()
        await asyncio.wait_for(asyncio.gather(*loop._active_tasks["weixin:queue-e2e"]), 5)

        assert len(calls) == 2
        assert queued_text not in calls[0]
        assert queued_text in calls[1]
    finally:
        release.set()
        loop.stop()
        await asyncio.wait_for(run, 5)
