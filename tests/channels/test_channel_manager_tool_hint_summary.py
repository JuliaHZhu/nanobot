import asyncio
from types import MethodType
from unittest.mock import AsyncMock, MagicMock

import pytest

from nanobot.bus.outbound_events import ProgressEvent, outbound_message_for_event
from nanobot.bus.queue import MessageBus
from nanobot.channels.base import BaseChannel
from nanobot.channels.manager import ChannelManager
from nanobot.config.schema import Config
from nanobot.utils.tool_hints import summarize_tool_hints


def make_manager(*, mode: str = "summary", config_path=None):
    config = Config.model_validate({
        "channels": {"websocket": {"enabled": False}, "toolHintMode": mode},
    })
    manager = ChannelManager(config, MessageBus(), config_path=config_path)
    channel = MagicMock(spec=BaseChannel)
    channel.send = AsyncMock()
    channel.stop = AsyncMock()
    channel.has_pending_delivery = False
    channel.send_tool_hints = True
    channel.send_progress = True
    channel.tool_hint_max_length = 40
    channel.prepare_tool_events = MethodType(BaseChannel.prepare_tool_events, channel)
    manager.channels["websocket"] = channel
    return manager, channel


def tool_hint(name: str, *, chat_id: str = "chat"):
    event = ProgressEvent(
        tool_hint=True,
        tool_events=[{"version": 1, "phase": "start", "call_id": f"{name}-1", "name": name, "arguments": {}}],
    )
    return outbound_message_for_event(channel="websocket", chat_id=chat_id, event=event)


async def wait_until(predicate):
    async with asyncio.timeout(5):
        while not predicate():
            await asyncio.sleep(0.01)


def sent_contents(channel) -> list[str]:
    return [call.args[0].content for call in channel.send.await_args_list]


async def test_summary_mode_sends_one_line_instead_of_one_message_per_tool(tmp_path):
    manager, channel = make_manager(config_path=tmp_path / "config.json")
    manager._dispatch_task = asyncio.create_task(manager._dispatch_outbound())
    try:
        for name in ("exec", "exec", "read_file", "exec"):
            await manager.bus.publish_outbound(tool_hint(name))
        await manager.bus.publish_outbound(
            outbound_message_for_event(channel="websocket", chat_id="chat", event=None, content="Done"),
        )
        await wait_until(lambda: not manager.has_pending_delivery)
    finally:
        await manager.stop_all()

    assert sent_contents(channel) == ["exec ×3 · read_file", "Done"]


async def test_summary_is_flushed_before_another_chat_keeps_working(tmp_path):
    manager, channel = make_manager(config_path=tmp_path / "config.json")
    manager._dispatch_task = asyncio.create_task(manager._dispatch_outbound())
    try:
        await manager.bus.publish_outbound(tool_hint("grep", chat_id="a"))
        await manager.bus.publish_outbound(tool_hint("grep", chat_id="b"))
        await wait_until(lambda: len(channel.send.await_args_list) == 2)
    finally:
        await manager.stop_all()

    hints = [(call.args[0].chat_id, call.args[0].content) for call in channel.send.await_args_list]
    assert sorted(hints) == [("a", "grep"), ("b", "grep")]


async def test_each_mode_still_delivers_every_hint(tmp_path):
    manager, channel = make_manager(mode="each", config_path=tmp_path / "config.json")
    manager._dispatch_task = asyncio.create_task(manager._dispatch_outbound())
    try:
        for name in ("exec", "grep"):
            await manager.bus.publish_outbound(tool_hint(name))
        await wait_until(lambda: len(channel.send.await_args_list) == 2)
    finally:
        await manager.stop_all()

    assert sent_contents(channel) == ["exec", "grep"]


async def test_off_mode_drops_tool_hints_entirely(tmp_path):
    manager, channel = make_manager(mode="off", config_path=tmp_path / "config.json")
    manager._dispatch_task = asyncio.create_task(manager._dispatch_outbound())
    try:
        await manager.bus.publish_outbound(tool_hint("exec"))
        await manager.bus.publish_outbound(
            outbound_message_for_event(channel="websocket", chat_id="chat", event=None, content="Done"),
        )
        await wait_until(lambda: not manager.has_pending_delivery)
    finally:
        await manager.stop_all()

    assert sent_contents(channel) == ["Done"]


@pytest.mark.parametrize(
    ("names", "expected"),
    [
        (["exec"], "exec"),
        (["exec", "exec", "read_file"], "exec ×2 · read_file"),
        ([], ""),
        ([f"tool{i}" for i in range(10)], "tool0 · tool1 · tool2 · tool3 · tool4 · tool5 · tool6 · tool7 · +2"),
    ],
)
def test_summarize_tool_hints(names, expected):
    assert summarize_tool_hints(names) == expected
