"""Rule packs: a hard budget of one-line rules, mounted but never authored here.

A day's reflection is compiled by a skill into an immutable pack. The kernel only
decides which rules occupy the fixed number of prompt slots:

* a rule that keeps surviving across packs is promoted to the long-term slots;
* the remaining slots come from the newest pack, so recent context dominates;
* nothing is ever edited in place — a pack is an artifact, the mount is a view.

The budget is the whole point. A prompt that grows by one line per day stops
being read, so the number of slots is fixed and a rule must earn its place by
reappearing in later packs.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

PACKS_DIR_NAME = "rules/packs"
DEFAULT_BUDGET = 10
DEFAULT_LONG_TERM_SLOTS = 5
DEFAULT_PROMOTE_AFTER = 3
# One mounted rule is one line: past this length it stops being read.
MAX_RULE_CHARS = 200
_RULE_BULLET = re.compile(r"^\s*[-*]\s+(?P<text>\S.*)$")


def _clip(text: str, *, limit: int = MAX_RULE_CHARS) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= limit:
        return collapsed
    return collapsed[: limit - 1].rstrip() + "…"


def packs_dir(workspace: Path) -> Path:
    return workspace / PACKS_DIR_NAME


def normalize(rule: str) -> str:
    """Identity of a rule, so rewrapping or punctuation cannot mint a new one."""
    text = " ".join(rule.split()).strip().lower()
    return text.rstrip("。.;；,，")


@dataclass(frozen=True, slots=True)
class Rule:
    text: str
    pack: str
    key: str

    def __post_init__(self) -> None:  # pragma: no cover - frozen dataclass helper
        object.__setattr__(self, "key", normalize(self.text))


@dataclass(frozen=True, slots=True)
class Pack:
    name: str
    rules: tuple[Rule, ...]


def read_pack(path: Path) -> Pack:
    """Read one pack file; bullet lines are rules, everything else is ignored."""
    rules: list[Rule] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = _RULE_BULLET.match(line)
        if not match:
            continue
        text = match.group("text").strip()
        if text:
            rules.append(Rule(text=text, pack=path.stem, key=normalize(text)))
    return Pack(name=path.stem, rules=tuple(rules))


def read_packs(workspace: Path) -> list[Pack]:
    """All packs, oldest first; the ``YYYY-MM-DD`` prefix sorts lexicographically."""
    directory = packs_dir(workspace)
    if not directory.is_dir():
        return []
    packs = [read_pack(path) for path in sorted(directory.glob("*.md"))]
    return [pack for pack in packs if pack.rules]


def survival(workspace: Path) -> dict[str, int]:
    """How many distinct packs each normalized rule appears in."""
    counts: dict[str, int] = {}
    for pack in read_packs(workspace):
        for key in {rule.key for rule in pack.rules}:
            counts[key] = counts.get(key, 0) + 1
    return counts


def build_view(
    workspace: Path,
    *,
    budget: int = DEFAULT_BUDGET,
    long_term_slots: int = DEFAULT_LONG_TERM_SLOTS,
    promote_after: int = DEFAULT_PROMOTE_AFTER,
) -> str:
    """Mount at most ``budget`` rules: promoted long-term first, then the newest pack."""
    packs = read_packs(workspace)
    if not packs or budget <= 0:
        return ""

    counts = survival(workspace)
    newest = packs[-1]
    long_term_max = max(0, min(long_term_slots, budget))

    promoted: list[Rule] = []
    seen: set[str] = set()
    for pack in reversed(packs):
        for rule in pack.rules:
            if rule.key in seen:
                continue
            if counts.get(rule.key, 0) >= promote_after and len(promoted) < long_term_max:
                promoted.append(rule)
                seen.add(rule.key)

    recent: list[Rule] = []
    for rule in newest.rules:
        if rule.key in seen or len(promoted) + len(recent) >= budget:
            continue
        recent.append(rule)
        seen.add(rule.key)

    lines = [f"- {_clip(rule.text)}" for rule in promoted + recent]
    if not lines:
        return ""

    header = (
        "# Rules\n\n"
        f"{len(lines)}/{len(counts)} mounted from `{newest.name}` "
        f"({len(promoted)} long-term, budget {budget})."
    )
    return header + "\n\n" + "\n".join(lines)


def pack_digest(path: Path) -> str:
    """Content address of a pack, so a mount can be reproduced later."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]
