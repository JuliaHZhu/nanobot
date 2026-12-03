"""Queue an input for the next turn instead of injecting it into the running one.

Ordinary text sent while a turn is running is injected at the next model step
(see ``AgentLoop._prepare_followup``).  ``/later`` keeps the text in the session
FIFO instead, so it runs as its own turn once the active one finishes.
"""

from __future__ import annotations

from dataclasses import replace

from nanobot.bus.events import InboundMessage, OutboundMessage
from nanobot.bus.outbound_events import CommandLine
from nanobot.command.results import command_reply, line
from nanobot.command.router import CommandContext, CommandExpansion, CommandInput, CommandRouter
from nanobot.command.spec import BuiltinCommandSpec
from nanobot.session.recovery import PENDING_FOLLOWUP_ID_KEY, pending_followups
from nanobot.utils.helpers import truncate_text

LATER_COMMAND = "/later"
QUEUE_COMMAND = "/queue"
QUEUE_COMMAND_ALIAS = "/q"

# Marks an input that must not be injected into the turn already running.
DEFER_INPUT_META = "defer_to_next_turn"

_QUEUE_PREVIEW_CHARS = 80

LATER_COMMAND_SPEC = BuiltinCommandSpec.localized(
    LATER_COMMAND,
    "clock",
    "<text>",
    lifecycle="agent_turn_with_args",
    accepts_args=True,
)

QUEUE_COMMAND_SPEC = BuiltinCommandSpec.localized(
    QUEUE_COMMAND,
    "list",
    "[<text>|list|drop <n>]",
    lifecycle="agent_turn_with_args",
    accepts_args=True,
)


def _deferred_input(msg: InboundMessage, command: str, text: str) -> CommandExpansion:
    """Rewrite an input so the running turn will not pick it up."""
    return CommandExpansion(
        message=replace(
            msg,
            content=text,
            metadata={
                **msg.metadata,
                "original_command": command,
                "original_content": msg.content,
                DEFER_INPUT_META: True,
            },
        ),
    )


async def cmd_later(ctx: CommandInput) -> CommandExpansion | OutboundMessage:
    """Rewrite the argument into an input the running turn will not pick up."""
    text = ctx.args.strip()
    if not text:
        return command_reply(ctx.msg, LATER_COMMAND, line("later.usage"))
    return _deferred_input(ctx.msg, LATER_COMMAND, text)


def _is_deferred(message: object) -> bool:
    metadata = getattr(message, "metadata", None)
    return isinstance(metadata, dict) and metadata.get(DEFER_INPUT_META) is True


def _waiting(loop: object, key: str) -> tuple[list[InboundMessage], list[InboundMessage]]:
    """Split the inputs still owed by this session into deferred and other work.

    The live inbox knows about every channel; the journal only covers inputs it
    can replay, so it is the fallback for a session with no worker running.
    """
    pending = loop._pending_queues.waiting(key)  # pyright: ignore[reportPrivateUsage]
    if pending is None:
        session = loop.sessions.state.peek_header(key)  # pyright: ignore[reportPrivateUsage]
        pending = tuple(pending_followups(session)) if session is not None else ()
    return (
        [item for item in pending if _is_deferred(item)],
        [item for item in pending if not _is_deferred(item)],
    )


async def cmd_queue(ctx: CommandContext) -> CommandExpansion | OutboundMessage:
    """Enqueue text directly, or inspect and withdraw what is already waiting."""
    args = ctx.args.strip()
    lowered = args.lower()
    if lowered == "drop" or lowered.startswith("drop "):
        return await _drop(ctx, args[len("drop"):].strip())
    if args and lowered != "list":
        # Plain ``/queue <text>`` is the short form of ``/later <text>``.
        return _deferred_input(ctx.msg, QUEUE_COMMAND, args)

    deferred, inline = _waiting(ctx.loop, ctx.key)

    parts: list[CommandLine | str] = [line("queue.empty")]
    if deferred:
        parts = [line("queue.header", count=len(deferred))]
        for index, item in enumerate(deferred, start=1):
            parts.append(line(
                "queue.item",
                index=index,
                text=truncate_text(item.content, _QUEUE_PREVIEW_CHARS),
                id=str(_followup_id(item) or "-"),
            ))

    if inline:
        parts.append(line("queue.inline", count=len(inline)))
    return command_reply(ctx.msg, QUEUE_COMMAND, *parts)


def _followup_id(message: object) -> str | None:
    metadata = getattr(message, "metadata", None)
    if not isinstance(metadata, dict):
        return None
    identifier = metadata.get(PENDING_FOLLOWUP_ID_KEY)
    return identifier if isinstance(identifier, str) and identifier else None


async def _drop(ctx: CommandContext, target: str) -> OutboundMessage:
    """Withdraw the Nth queued input before any turn starts on it."""
    deferred, _ = _waiting(ctx.loop, ctx.key)
    try:
        index = int(target) - 1
    except ValueError:
        return command_reply(ctx.msg, QUEUE_COMMAND, line("queue.usage"))
    if not deferred:
        return command_reply(ctx.msg, QUEUE_COMMAND, line("queue.empty"))
    if index < 0 or index >= len(deferred):
        return command_reply(ctx.msg, QUEUE_COMMAND, line("queue.dropMissing", count=len(deferred)))

    item = deferred[index]
    preview = truncate_text(item.content, _QUEUE_PREVIEW_CHARS)
    removed = await ctx.loop._pending_queues.discard(  # pyright: ignore[reportPrivateUsage]
        ctx.key, lambda candidate: candidate is item,
    )
    if not removed:
        return command_reply(ctx.msg, QUEUE_COMMAND, line("queue.dropStarted", text=preview))
    identifier = _followup_id(item)
    if identifier is not None:
        await ctx.loop.sessions.state.acknowledge_followups(ctx.key, [identifier])
    return command_reply(ctx.msg, QUEUE_COMMAND, line("queue.dropped", text=preview))


def register_later_commands(router: CommandRouter) -> None:
    """Register ``/later``, the ``/queue`` enqueue-or-list command, and ``/q``."""
    router.input_command(LATER_COMMAND, cmd_later)
    router.add_spec(LATER_COMMAND_SPEC, after="/goal")
    router.exact(QUEUE_COMMAND, cmd_queue)
    router.prefix(f"{QUEUE_COMMAND} ", cmd_queue)
    router.exact(QUEUE_COMMAND_ALIAS, cmd_queue)
    router.prefix(f"{QUEUE_COMMAND_ALIAS} ", cmd_queue)
    router.add_spec(QUEUE_COMMAND_SPEC, after=LATER_COMMAND)
