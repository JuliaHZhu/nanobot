"""Review queues: what needs a human stamp, and what has gone stale.

A confidence tier is only useful if something acts on it. Two queues close the
loop, and both are computed rather than stored:

* **stamp** — readings that have climbed as far as evidence alone can take them
  but still lack a human ``verified`` mark. Ordered so the disputed and the
  best-supported come first, because that is where a stamp changes behaviour.
* **recheck** — readings whose evidence is old and which nobody has stamped.
  Ageing is deliberate: a conclusion built by an earlier model should be
  re-read, while a human stamp does not expire.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from nanobot.evidence.store import EvidenceStore
from nanobot.evidence.tiers import Reading, aggregate, known_targets

DEFAULT_OLDER_THAN_DAYS = 90
DEFAULT_LIMIT = 20
_TIER_RANK = {"verified": 3, "provisional": 2, "suggestive": 1, "speculative": 0}


@dataclass(frozen=True, slots=True)
class StampItem:
    reading: Reading

    @property
    def target(self) -> str:
        return self.reading.target

    def as_dict(self) -> dict[str, object]:
        return self.reading.as_dict()


@dataclass(frozen=True, slots=True)
class RecheckItem:
    reading: Reading
    newest_evidence_at: str
    age_days: int

    @property
    def target(self) -> str:
        return self.reading.target

    def as_dict(self) -> dict[str, object]:
        payload = self.reading.as_dict()
        payload["newest_evidence_at"] = self.newest_evidence_at
        payload["age_days"] = self.age_days
        return payload


def _parse(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _newest_evidence_at(store: EvidenceStore, reading: Reading) -> datetime | None:
    stamps = [
        parsed
        for parsed in (
            _parse(event.occurred_at) for event in store.get_many(list(reading.evidence_ids))
        )
        if parsed is not None
    ]
    return max(stamps) if stamps else None


def stamp_queue(store: EvidenceStore, *, limit: int = DEFAULT_LIMIT) -> list[StampItem]:
    """Readings that evidence supports but no human has verified, most urgent first."""
    items = [
        StampItem(reading)
        for reading in (aggregate(store, target) for target in known_targets(store))
        if not reading.verified_by_human and reading.support_marks > 0
    ]
    items.sort(
        key=lambda item: (
            0 if item.reading.contested else 1,
            -_TIER_RANK.get(item.reading.tier, 0),
            -len(item.reading.support_sources),
            item.reading.target,
        )
    )
    return items[: max(limit, 0)]


def recheck_queue(
    store: EvidenceStore,
    *,
    older_than_days: int = DEFAULT_OLDER_THAN_DAYS,
    limit: int = DEFAULT_LIMIT,
    now: datetime | None = None,
) -> list[RecheckItem]:
    """Unstamped readings whose newest evidence is older than the cutoff."""
    moment = now or datetime.now(timezone.utc)
    cutoff = moment - timedelta(days=max(older_than_days, 0))
    items: list[RecheckItem] = []
    for target in known_targets(store):
        reading = aggregate(store, target)
        if reading.verified_by_human or not reading.support_marks:
            continue
        newest = _newest_evidence_at(store, reading)
        if newest is None or newest > cutoff:
            continue
        age_days = max((moment - newest).days, 0)
        items.append(
            RecheckItem(
                reading=reading,
                newest_evidence_at=newest.isoformat(),
                age_days=age_days,
            )
        )
    items.sort(key=lambda item: (-item.age_days, item.reading.target))
    return items[: max(limit, 0)]
