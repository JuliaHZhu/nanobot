"""Confidence tiers and the aggregation that turns marks into one reading.

Tiers stack; they are not a boolean. A reading is always recomputed from the
ledger, so deleting the cache cannot lose a conclusion and adding evidence
cannot require rewriting history.

The rules encoded here are deliberately mechanical:

* independence is counted per *source*, so re-reading one paper twice never
  looks like two corroborating studies;
* a single contradicting source demotes an AI-built reading, because research
  conclusions do not survive by majority vote;
* ``verified`` is reserved for a human and is never downgraded silently — it is
  reported as contested instead.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

from nanobot.evidence.store import KIND_MARK, Event, EvidenceStore

TIER_ORDER: tuple[str, ...] = ("speculative", "suggestive", "provisional", "verified")
HUMAN_SOURCE = "human"
PROVISIONAL_SOURCE_COUNT = 2


@dataclass(frozen=True, slots=True)
class Reading:
    """Recomputed view of one target."""

    target: str
    tier: str
    contested: bool
    support_marks: int
    contradict_marks: int
    support_sources: tuple[str, ...]
    contradict_sources: tuple[str, ...]
    verified_by_human: bool
    evidence_ids: tuple[int, ...] = field(default_factory=tuple)

    def as_dict(self) -> dict[str, object]:
        return {
            "target": self.target,
            "tier": self.tier,
            "contested": self.contested,
            "support_marks": self.support_marks,
            "contradict_marks": self.contradict_marks,
            "support_sources": list(self.support_sources),
            "contradict_sources": list(self.contradict_sources),
            "verified_by_human": self.verified_by_human,
            "evidence_ids": list(self.evidence_ids),
        }

    def summary(self) -> str:
        """One line, counts always visible: the tier alone is not the reading."""
        label = f"{self.tier}{' (contested)' if self.contested else ''}"
        return (
            f"{self.target}: {label} "
            f"[support {self.support_marks} marks / {len(self.support_sources)} sources; "
            f"contradict {self.contradict_marks} marks / "
            f"{len(self.contradict_sources)} sources]"
        )


def _sources_for(store: EvidenceStore, mark: Event) -> set[str]:
    ids = mark.payload.get("evidence_ids") or []
    sources: set[str] = set()
    for event in store.get_many([int(value) for value in ids]):
        source = event.source_id.strip()
        if source:
            sources.add(source)
    return sources


def marks_for_target(store: EvidenceStore, target: str) -> list[Event]:
    return [
        event
        for event in store.iter_events(kind=KIND_MARK)
        if str(event.payload.get("target", "")).strip() == target.strip()
    ]


def aggregate_all(store: EvidenceStore) -> dict[str, Reading]:
    """Every target's reading in one pass over the ledger.

    The per-target form re-scanned the whole ledger for each target, which is
    quadratic: a 10k-event ledger took 24s to render a nine-line view. Readings
    are needed for the prompt every turn, so they are computed in a single pass
    over marks with the evidence sources resolved once.
    """
    sources = store.evidence_sources()
    support_marks: dict[str, int] = {}
    contradict_marks: dict[str, int] = {}
    support_sources: dict[str, set[str]] = {}
    contradict_sources: dict[str, set[str]] = {}
    verified: dict[str, bool] = {}
    evidence_ids: dict[str, set[int]] = {}

    for mark in store.marks():
        target = str(mark.payload.get("target", "")).strip()
        if not target:
            continue
        cited = {int(value) for value in mark.payload.get("evidence_ids") or []}
        evidence_ids.setdefault(target, set()).update(cited)
        mark_sources = {sources[value] for value in cited if sources.get(value)}
        stance = str(mark.payload.get("stance", "support"))
        if stance == "contradict":
            contradict_marks[target] = contradict_marks.get(target, 0) + 1
            contradict_sources.setdefault(target, set()).update(mark_sources)
            continue
        support_marks[target] = support_marks.get(target, 0) + 1
        support_sources.setdefault(target, set()).update(mark_sources)
        if (
            str(mark.payload.get("tier", "speculative")) == "verified"
            and str(mark.payload.get("source_kind", "ai_infer")) == HUMAN_SOURCE
        ):
            verified[target] = True

    readings: dict[str, Reading] = {}
    for target in sorted(evidence_ids):
        up = support_sources.get(target, set())
        down = contradict_sources.get(target, set())
        contested = bool(down)
        if verified.get(target):
            # A human stamp stays visible; the contradiction is reported, not hidden.
            tier = "verified"
        elif contested:
            tier = "suggestive" if up else "speculative"
        elif len(up) >= PROVISIONAL_SOURCE_COUNT:
            tier = "provisional"
        elif up:
            tier = "suggestive"
        else:
            tier = "speculative"
        readings[target] = Reading(
            target=target,
            tier=tier,
            contested=contested,
            support_marks=support_marks.get(target, 0),
            contradict_marks=contradict_marks.get(target, 0),
            support_sources=tuple(sorted(up)),
            contradict_sources=tuple(sorted(down)),
            verified_by_human=bool(verified.get(target)),
            evidence_ids=tuple(sorted(evidence_ids[target])),
        )
    return readings


def aggregate(store: EvidenceStore, target: str) -> Reading:
    """Recompute one target's reading."""
    found = aggregate_all(store).get(target.strip())
    if found is not None:
        return found
    return Reading(
        target=target,
        tier="speculative",
        contested=False,
        support_marks=0,
        contradict_marks=0,
        support_sources=(),
        contradict_sources=(),
        verified_by_human=False,
        evidence_ids=(),
    )


def readings(store: EvidenceStore, targets: Iterable[str]) -> list[Reading]:
    return [aggregate(store, target) for target in targets]

def known_targets(store: EvidenceStore) -> list[str]:
    """Every target that has at least one mark, straight from the indexed column."""
    seen: list[str] = []
    for mark in store.marks():
        target = str(mark.payload.get("target", "")).strip()
        if target and target not in seen:
            seen.append(target)
    return seen
