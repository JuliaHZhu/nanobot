"""Branch and replay: fork a ledger at a point in time, then compare futures.

The evidence ledger is append-only, which is exactly what makes branching cheap:
a branch is a copy of the events up to one point, plus a record of where it came
from. Nothing is merged back. Two branches are compared as readings, never
reconciled into one history — that is the whole point of a variation.

Typical use: at the moment a decision looked close ("犹豫点"), fork; keep playing
both futures; later compare what each branch's ledger says about the same target.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from nanobot.evidence.store import KIND_MARK, Event, EvidenceStore
from nanobot.evidence.tiers import Reading, aggregate

BRANCHES_DIR_NAME = "branches"
META_FILE = "branch.json"
MAIN = "main"


@dataclass(frozen=True, slots=True)
class BranchInfo:
    name: str
    parent: str
    forked_at: int
    created_at: str
    events: int

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "parent": self.parent,
            "forked_at": self.forked_at,
            "created_at": self.created_at,
            "events": self.events,
        }


def branches_root(workspace: Path) -> Path:
    return workspace / BRANCHES_DIR_NAME


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def branch_workspace(workspace: Path, name: str) -> Path:
    """Branches keep their own evidence directory so readings stay independent."""
    return branches_root(workspace) / name


def list_branches(workspace: Path) -> list[BranchInfo]:
    root = branches_root(workspace)
    if not root.is_dir():
        return []
    found: list[BranchInfo] = []
    for directory in sorted(root.iterdir()):
        meta_path = directory / META_FILE
        if not (directory.is_dir() and meta_path.is_file()):
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        store = EvidenceStore(directory)
        found.append(
            BranchInfo(
                name=str(meta.get("name", directory.name)),
                parent=str(meta.get("parent", MAIN)),
                forked_at=int(meta.get("forked_at", 0)),
                created_at=str(meta.get("created_at", "")),
                events=store.kind_signature("mark")[0] + store.kind_signature("evidence")[0],
            )
        )
    return found


def fork(
    workspace: Path,
    name: str,
    *,
    at_event: int | None = None,
    parent: str = MAIN,
) -> BranchInfo:
    """Copy the parent's events up to ``at_event`` into a new branch.

    ``at_event=None`` means "the whole history so far", which is the right choice
    when the decision point is simply *now*.
    """
    clean = name.strip()
    if not clean or clean in {".", ".."} or "/" in clean or "\\" in clean:
        raise ValueError("branch name must be a single path segment")
    if clean == MAIN:
        raise ValueError("'main' is reserved for the root ledger")

    source_workspace = workspace if parent == MAIN else branch_workspace(workspace, parent)
    if parent != MAIN and not branch_workspace(workspace, parent).is_dir():
        raise ValueError(f"unknown parent branch: {parent}")

    destination = branch_workspace(workspace, clean)
    if destination.exists():
        raise ValueError(f"branch already exists: {clean}")

    source = EvidenceStore(source_workspace)
    events: list[Event] = [
        event for event in source.iter_events() if at_event is None or event.id <= at_event
    ]
    forked_at = max((event.id for event in events), default=0)

    destination.mkdir(parents=True, exist_ok=True)
    target = EvidenceStore(destination)
    for event in events:
        target.append(
            event.kind,
            event.payload,
            occurred_at=event.occurred_at,
            target=str(event.payload.get("target", "")) or None if event.kind == KIND_MARK else None,
        )

    info = BranchInfo(
        name=clean,
        parent=parent,
        forked_at=forked_at,
        created_at=_now(),
        events=len(events),
    )
    (destination / META_FILE).write_text(
        json.dumps(
            {
                "name": clean,
                "parent": parent,
                "forked_at": forked_at,
                "created_at": info.created_at,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return info


def branch_store(workspace: Path, name: str) -> EvidenceStore:
    if name == MAIN:
        return EvidenceStore(workspace)
    directory = branch_workspace(workspace, name)
    if not directory.is_dir():
        raise ValueError(f"unknown branch: {name}")
    return EvidenceStore(directory)


def compare(workspace: Path, target: str, *, branches: list[str] | None = None) -> dict[str, Reading]:
    """Each branch's reading of one target, side by side. Nothing is merged."""
    names = branches or [MAIN, *(info.name for info in list_branches(workspace))]
    readings: dict[str, Reading] = {}
    for name in names:
        try:
            readings[name] = aggregate(branch_store(workspace, name), target)
        except ValueError:
            continue
    return readings


def delete_branch(workspace: Path, name: str) -> None:
    """Remove a branch directory. Refuses to touch main."""
    if name == MAIN:
        raise ValueError("'main' is the root ledger and cannot be deleted")
    directory = branch_workspace(workspace, name)
    if not directory.is_dir():
        raise ValueError(f"unknown branch: {name}")
    shutil.rmtree(directory)
