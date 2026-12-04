from __future__ import annotations

from types import SimpleNamespace

import pytest

from nanobot.bus.events import InboundMessage
from nanobot.command.application import (
    BUILTIN_COMMAND_SPECS,
    build_help_text,
    builtin_command_palette,
)
from nanobot.command.later import (
    DEFER_INPUT_META,
    LATER_COMMAND,
    QUEUE_COMMAND,
    register_later_commands,
)
from nanobot.command.results import message_text
from nanobot.command.router import CommandContext, CommandExpansion, CommandRouter


def _router() -> CommandRouter:
    router = CommandRouter()
    register_later_commands(router)
    return router


def _context(content: str) -> CommandContext:
    msg = InboundMessage(
        channel="websocket", sender_id="user", chat_id="chat-1", content=content,
        metadata={"webui": True},
    )
    return CommandContext(
        msg=msg, session=None, key="websocket:chat-1", raw=content,
        loop=SimpleNamespace(), is_user_turn=True,
    )


def _listing_context(content: str, pending: tuple = ()) -> CommandContext:
    """Context whose session has no worker running, so the queue looks idle."""
    ctx = _context(content)
    ctx.loop = SimpleNamespace(
        _pending_queues=SimpleNamespace(waiting=lambda key: pending),
    )
    return ctx


async def test_later_rewrites_its_argument_into_a_deferred_input() -> None:
    router = _router()

    result = await router.dispatch(_context("/later 顺便看下 README"))

    assert isinstance(result, CommandExpansion)
    assert result.message.content == "顺便看下 README"
    assert result.message.metadata[DEFER_INPUT_META] is True
    # The rewritten input must not be routed as another command.
    assert result.message.metadata["original_command"] == LATER_COMMAND


async def test_later_keeps_attachments_and_route_of_the_original_message() -> None:
    msg = InboundMessage(
        channel="telegram", sender_id="user", chat_id="chat-9", content="/later compare these",
        metadata={"topic": 3}, media=["/tmp/a.png"],
    )
    ctx = CommandContext(
        msg=msg, session=None, key="telegram:chat-9", raw=msg.content,
        loop=SimpleNamespace(), is_user_turn=True,
    )

    result = await _router().dispatch(ctx)

    assert isinstance(result, CommandExpansion)
    assert result.message.channel == "telegram"
    assert result.message.chat_id == "chat-9"
    assert result.message.media == ["/tmp/a.png"]
    assert result.message.metadata["topic"] == 3


async def test_later_without_text_only_explains_usage() -> None:
    result = await _router().dispatch(_context("/later"))

    assert result is not None
    assert "Usage: /later" in message_text(result)


async def test_queue_text_enqueues_it_as_a_deferred_input() -> None:
    result = await _router().dispatch(_context("/queue 顺便看下 README"))

    assert isinstance(result, CommandExpansion)
    assert result.message.content == "顺便看下 README"
    assert result.message.metadata[DEFER_INPUT_META] is True
    assert result.message.metadata["original_command"] == QUEUE_COMMAND


async def test_q_alias_enqueues_the_same_way() -> None:
    result = await _router().dispatch(_context("/q 再看一眼量表"))

    assert isinstance(result, CommandExpansion)
    assert result.message.content == "再看一眼量表"
    assert result.message.metadata[DEFER_INPUT_META] is True


@pytest.mark.parametrize("text", ["/q\n再看一眼量表", "/queue\n再看一眼量表", "/q\t再看一眼量表"])
async def test_queue_accepts_any_whitespace_before_the_payload(text: str) -> None:
    """Chat clients send ``/q`` and the payload on the next line."""
    result = await _router().dispatch(_context(text))

    assert isinstance(result, CommandExpansion)
    assert result.message.content == "再看一眼量表"
    assert result.message.metadata[DEFER_INPUT_META] is True


@pytest.mark.parametrize("text", ["/queue", "/queue list", "/q", "/q list"])
async def test_queue_without_text_still_lists_instead_of_enqueuing(text: str) -> None:
    result = await _router().dispatch(_listing_context(text))

    assert not isinstance(result, CommandExpansion)
    assert result is not None
    assert "Queue is empty" in message_text(result)


async def test_queue_drop_still_withdraws() -> None:
    result = await _router().dispatch(_listing_context("/queue drop 1"))

    assert not isinstance(result, CommandExpansion)
    assert result is not None
    assert "Queue is empty" in message_text(result)


def test_later_and_queue_are_registered_with_the_builtin_catalog() -> None:
    commands = {spec.command for spec in BUILTIN_COMMAND_SPECS}
    assert {LATER_COMMAND, QUEUE_COMMAND} <= commands

    help_text = build_help_text()
    assert "/later" in help_text
    assert "/queue" in help_text

    palette = {spec["command"] for spec in builtin_command_palette()}
    assert {LATER_COMMAND, QUEUE_COMMAND} <= palette


@pytest.mark.parametrize("text", ["/later x", "/queue", "/queue list", "/queue drop 2", "/queue 顺便看下", "/q x"])
def test_both_commands_are_dispatchable(text: str) -> None:
    assert _router().is_dispatchable_command(text) is True
