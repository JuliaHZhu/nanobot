"""The budgeted evidence projection that loads at the start of every turn.

The ledger can hold thousands of marks; the prompt cannot. This view therefore
carries *handles*, not conclusions: one line per target with its tier and the
counts behind it. Anything the agent wants to assert must still go through
``evidence_prove``, which expands the line back into quotes.

Two rules keep it honest:

* the line count is a hard budget, so the view cannot grow without a decision;
* counts are always shown, because ``provisional`` with two sources and
  ``provisional`` with twelve are different readings.
"""

from __future__ import annotations

from pathlib import Path

from nanobot.evidence.store import EvidenceStore, ledger_path
from nanobot.evidence.tiers import Reading, aggregate, known_targets

DEFAULT_LIMIT = 8
DEFAULT_MAX_CHARS = 120
_TIER_RANK = {"verified": 3, "provisional": 2, "suggestive": 1, "speculative": 0}


def _plural(count: int, noun: str) -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


def _line(reading: Reading, *, max_chars: int) -> str:
    target = reading.target if len(reading.target) <= max_chars else reading.target[: max_chars - 1] + "…"
    counts = f"{_plural(reading.support_marks, 'mark')} / {_plural(len(reading.support_sources), 'source')}"
    if reading.contradict_sources:
        counts += f"; {_plural(len(reading.contradict_sources), 'contradicting source')}"
    label = f"{reading.tier} (contested)" if reading.contested else reading.tier
    return f"- {target} — {label} [{counts}]"


def _order(reading: Reading) -> tuple[int, int, str]:
    # Contested readings decide behaviour, so they lead; then strength; then name.
    return (0 if reading.contested else 1, -_TIER_RANK.get(reading.tier, 0), reading.target)


def build_view(
    workspace: Path,
    *,
    limit: int = DEFAULT_LIMIT,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> str:
    """Render at most ``limit`` evidence lines for the system prompt."""
    if limit <= 0 or not ledger_path(workspace).is_file():
        return ""
    store = EvidenceStore(workspace)
    targets = known_targets(store)
    if not targets:
        return ""

    readings = [aggregate(store, target) for target in targets]
    readings.sort(key=_order)
    shown = readings[:limit]

    header = (
        "# Evidence\n\n"
        f"{len(readings)} target(s) tracked. Counts are part of the reading: "
        "use `evidence_prove` before asserting any of these as established."
    )
    hidden = len(readings) - len(shown)
    lines = [_line(reading, max_chars=max_chars) for reading in shown]
    if hidden > 0:
        lines.append(f"- … {hidden} more target(s) not shown")
    return header + "\n\n" + "\n".join(lines)
