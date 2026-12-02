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


def aggregate(store: EvidenceStore, target: str) -> Reading:
    """Recompute one target's reading from every mark that points at it."""
    support_marks = 0
    contradict_marks = 0
    support_sources: set[str] = set()
    contradict_sources: set[str] = set()
    verified_by_human = False
    evidence_ids: set[int] = set()

    for mark in marks_for_target(store, target):
        stance = str(mark.payload.get("stance", "support"))
        tier = str(mark.payload.get("tier", "speculative"))
        source_kind = str(mark.payload.get("source_kind", "ai_infer"))
        cited = {int(value) for value in mark.payload.get("evidence_ids") or []}
        evidence_ids.update(cited)
        sources = _sources_for(store, mark)
        if stance == "contradict":
            contradict_marks += 1
            contradict_sources.update(sources)
            continue
        support_marks += 1
        support_sources.update(sources)
        if tier == "verified" and source_kind == HUMAN_SOURCE:
            verified_by_human = True

    contested = bool(contradict_sources)
    if verified_by_human and not contested:
        tier = "verified"
    elif verified_by_human and contested:
        # A human stamp stays visible; the contradiction is reported, not hidden.
        tier = "verified"
    elif contested:
        tier = "suggestive" if support_sources else "speculative"
    elif len(support_sources) >= PROVISIONAL_SOURCE_COUNT:
        tier = "provisional"
    elif support_sources:
        tier = "suggestive"
    else:
        tier = "speculative"

    return Reading(
        target=target,
        tier=tier,
        contested=contested,
        support_marks=support_marks,
        contradict_marks=contradict_marks,
        support_sources=tuple(sorted(support_sources)),
        contradict_sources=tuple(sorted(contradict_sources)),
        verified_by_human=verified_by_human,
        evidence_ids=tuple(sorted(evidence_ids)),
    )


def readings(store: EvidenceStore, targets: Iterable[str]) -> list[Reading]:
    return [aggregate(store, target) for target in targets]

def known_targets(store: EvidenceStore) -> list[str]:
    """Every target that has at least one mark."""
    seen: list[str] = []
    for mark in store.iter_events(kind=KIND_MARK):
        target = str(mark.payload.get("target", "")).strip()
        if target and target not in seen:
            seen.append(target)
    return seen
