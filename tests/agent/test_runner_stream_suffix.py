"""A footer added in finalize_content must still reach a streaming chat.

Streaming channels render the accumulated deltas; text appended after streaming
finished is invisible there unless it is emitted as one more delta. Only a pure
suffix may be emitted — rewriting earlier text would duplicate what the reader
already saw.
"""

from __future__ import annotations

import asyncio

from nanobot.agent.hook import AgentHook, AgentHookContext
from nanobot.agent.runner import AgentRunner

FOOTER = "\n\n📖 读了：focus"


class _StreamingHook(AgentHook):
    def __init__(self) -> None:
        self.deltas: list[str] = []

    def wants_streaming(self) -> bool:
        return True

    async def on_stream(self, context: AgentHookContext, delta: str) -> None:  # noqa: ARG002
        self.deltas.append(delta)


class _QuietHook(_StreamingHook):
    def wants_streaming(self) -> bool:
        return False


def _context(*streamed: str) -> AgentHookContext:
    context = AgentHookContext(iteration=0, messages=[])
    if streamed:
        context.streamed_content = True
        context.streamed_content_parts.extend(streamed)
    return context


def _emit(hook: AgentHook, context: AgentHookContext, content: str | None) -> None:
    asyncio.run(AgentRunner._emit_stream_suffix(None, hook, context, content))


def test_streams_only_the_appended_footer() -> None:
    hook = _StreamingHook()
    _emit(hook, _context("答案正文"), "答案正文" + FOOTER)

    assert hook.deltas == [FOOTER]


def test_ignores_a_turn_that_did_not_stream() -> None:
    hook = _StreamingHook()
    _emit(hook, _context(), "答案正文" + FOOTER)

    assert hook.deltas == []


def test_ignores_rewritten_text() -> None:
    hook = _StreamingHook()
    _emit(hook, _context("答案正文"), "改写的正文" + FOOTER)

    assert hook.deltas == []


def test_does_not_repeat_the_footer() -> None:
    hook = _StreamingHook()
    context = _context("答案正文")
    _emit(hook, context, "答案正文" + FOOTER)
    _emit(hook, context, "答案正文" + FOOTER)

    assert hook.deltas == [FOOTER]


def test_non_streaming_hook_is_untouched() -> None:
    hook = _QuietHook()
    _emit(hook, _context("答案正文"), "答案正文" + FOOTER)

    assert hook.deltas == []
