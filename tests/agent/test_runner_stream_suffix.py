"""A footer added in finalize_content must still reach a streaming chat.

Streaming channels render the accumulated deltas; text appended after streaming
finished is invisible there unless it is emitted as one more delta. The runner
asks the hook what it appended, so a provider that re-normalises the body cannot
hide the footer. Degraded responses emit nothing: their finalized text carries a
provider notice, and those deltas rebuild the preserved reply.
"""

from __future__ import annotations

import asyncio

from nanobot.agent.hook import AgentHook, AgentHookContext
from nanobot.agent.runner import AgentRunner, _appended_suffix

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


def _emit(
    hook: AgentHook,
    context: AgentHookContext,
    content: str | None,
    *,
    appended: str = "",
    degraded: bool = False,
) -> None:
    asyncio.run(
        AgentRunner._emit_stream_suffix(
            None,
            hook,
            context,
            content,
            appended=appended,
            degraded=degraded,
        )
    )


def test_streams_only_the_appended_footer() -> None:
    hook = _StreamingHook()
    _emit(hook, _context("答案正文"), "答案正文" + FOOTER, appended=FOOTER)

    assert hook.deltas == [FOOTER]


def test_appended_footer_survives_a_renormalised_body() -> None:
    """Providers rewrite whitespace, so the body rarely extends the deltas exactly."""
    hook = _StreamingHook()
    _emit(hook, _context("答案  正文"), "答案 正文" + FOOTER, appended=FOOTER)

    assert hook.deltas == [FOOTER]


def test_streams_a_pure_suffix_without_a_reported_append() -> None:
    hook = _StreamingHook()
    _emit(hook, _context("Hello"), "Hello World")

    assert hook.deltas == [" World"]


def test_ignores_a_turn_that_did_not_stream() -> None:
    hook = _StreamingHook()
    _emit(hook, _context(), "答案正文" + FOOTER, appended=FOOTER)

    assert hook.deltas == []


def test_ignores_a_rewritten_body_without_a_reported_append() -> None:
    hook = _StreamingHook()
    _emit(hook, _context("答案正文"), "改写的正文" + FOOTER, appended=FOOTER)

    assert hook.deltas == [FOOTER]


def test_does_not_repeat_the_footer() -> None:
    hook = _StreamingHook()
    context = _context("答案正文")
    _emit(hook, context, "答案正文" + FOOTER, appended=FOOTER)
    _emit(hook, context, "答案正文" + FOOTER, appended=FOOTER)

    assert hook.deltas == [FOOTER]


def test_degraded_response_emits_nothing() -> None:
    """On error/refusal the finalized text is a provider notice, not a footer.

    Those deltas rebuild the preserved reply, so appending them would corrupt it.
    """
    hook = _StreamingHook()
    _emit(
        hook,
        _context("The answer is 42."),
        "The answer is 42.\n\nnetwork diagnostic, not assistant text",
        degraded=True,
    )

    assert hook.deltas == []


def test_non_streaming_hook_is_untouched() -> None:
    hook = _QuietHook()
    _emit(hook, _context("答案正文"), "答案正文" + FOOTER, appended=FOOTER)

    assert hook.deltas == []


def test_appended_suffix_reports_only_the_hook_addition() -> None:
    assert _appended_suffix("答案正文", "答案正文" + FOOTER) == FOOTER
    assert _appended_suffix("答案正文", "改写的正文" + FOOTER) == ""
    assert _appended_suffix(None, "答案正文") == ""
    assert _appended_suffix("答案正文", None) == ""
