"""Deterministic search over skills, including inside thick skill bodies.

The skills index loads every turn and is bounded by a description budget, so a
large corpus loses recall: the agent sees names and one line each, but not the
section that answers its question. This search fills that gap without adding an
embedding store or a tokenizer dependency.

Design constraints, matching the rest of the kernel:

* **deterministic** — the same query and corpus always rank identically, so a
  prompt cannot drift because of index timing;
* **explainable** — every match reports why it matched (name, description, or a
  heading);
* **bounded output** — at most ``limit`` matches, each with a few headings;
* **cached per corpus** — the corpus is bounded by design, so it is read once and
  searched in memory. Reading every skill body per query made a single search
  take seconds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from nanobot.agent.skills import SkillsLoader

DEFAULT_LIMIT = 5
MAX_HEADINGS_PER_MATCH = 4
# A CJK phrase is matched by its character bigrams, so a near-miss still scores.
MIN_BIGRAM_COVERAGE = 0.5

_HEADING = re.compile(r"^#{1,4}\s+(?P<title>.+?)\s*$", re.MULTILINE)
_SPLIT = re.compile(r"[\s,，。;；:：()（）\[\]【】/|、]+")
_CJK = re.compile(r"[\u3400-\u9fff]")
_FRONTMATTER = re.compile(r"^---\s*\n(?P<body>.*?)\n---\s*\n", re.DOTALL)
_DESCRIPTION = re.compile(r"^description:\s*(?P<value>.*)$", re.MULTILINE)


def _frontmatter_description(text: str) -> str:
    """Read the description straight from the file.

    ``SkillsLoader.get_skill_description`` re-discovers the whole corpus per call,
    so building an index through it was quadratic: 89 skills took 6.5s.
    """
    match = _FRONTMATTER.match(text)
    if not match:
        return ""
    found = _DESCRIPTION.search(match.group("body"))
    if not found:
        return ""
    return found.group("value").strip().strip("\"'")


@dataclass(frozen=True, slots=True)
class SkillMatch:
    name: str
    score: int
    description: str
    matched_on: tuple[str, ...]
    headings: tuple[str, ...]
    path: str

    def as_dict(self) -> dict[str, object]:
        return {
            "name": self.name,
            "score": self.score,
            "matched_on": list(self.matched_on),
            "description": self.description,
            "headings": list(self.headings),
            "path": self.path,
        }


@dataclass(frozen=True, slots=True)
class _Entry:
    name: str
    path: str
    description: str
    headings: tuple[str, ...]
    body: str


def _has_cjk(text: str) -> bool:
    return _CJK.search(text) is not None


def _bigrams(term: str) -> list[str]:
    return [term[index:index + 2] for index in range(len(term) - 1)] or [term]


def _terms(query: str) -> list[str]:
    return [raw.strip().lower() for raw in _SPLIT.split(query.strip()) if len(raw.strip()) >= 2]


def _coverage(text: str, term: str) -> float:
    """How much of a term appears in a text: 1.0 exact, else CJK bigram coverage."""
    if not term:
        return 0.0
    if term in text:
        return 1.0
    if _has_cjk(term) and len(term) > 2:
        grams = _bigrams(term)
        present = sum(1 for gram in grams if gram in text)
        return present / len(grams)
    return 0.0


class SkillCorpus:
    """One pass over the installed skills, then in-memory search."""

    def __init__(self, loader: SkillsLoader) -> None:
        self.loader = loader
        self._entries: list[_Entry] | None = None

    def entries(self) -> list[_Entry]:
        if self._entries is None:
            loaded: list[_Entry] = []
            for entry in self.loader.list_skills(filter_unavailable=False):
                path = Path(entry["path"])
                # Read the file directly: load_skill() re-lists the whole corpus on
                # each call, which made building this index quadratic in skills.
                try:
                    body = path.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    body = ""
                description = _frontmatter_description(body)
                headings = tuple(match.group("title").strip() for match in _HEADING.finditer(body))
                loaded.append(
                    _Entry(
                        name=entry["name"],
                        path=entry["path"],
                        description=description,
                        headings=headings,
                        body=body,
                    )
                )
            self._entries = loaded
        return self._entries

    def invalidate(self) -> None:
        self._entries = None

    def get(self, name: str) -> _Entry | None:
        return next((entry for entry in self.entries() if entry.name == name), None)


def _as_corpus(source: SkillCorpus | SkillsLoader) -> SkillCorpus:
    return source if isinstance(source, SkillCorpus) else SkillCorpus(source)


def search(
    source: SkillCorpus | SkillsLoader,
    query: str,
    *,
    limit: int = DEFAULT_LIMIT,
) -> list[SkillMatch]:
    """Rank skills against a query by name, description, then heading text."""
    terms = _terms(query)
    if not terms or limit <= 0:
        return []

    exact = query.strip().lower()
    matches: list[SkillMatch] = []
    for entry in _as_corpus(source).entries():
        name_lower = entry.name.lower()
        description_lower = entry.description.lower()
        headings_lower = [heading.lower() for heading in entry.headings]

        score = 0.0
        reasons: list[str] = []
        if name_lower == exact:
            score += 100
            reasons.append("name:exact")
        elif _coverage(name_lower, exact) >= MIN_BIGRAM_COVERAGE:
            score += 55
            reasons.append("name:partial")

        for term in terms:
            name_hit = _coverage(name_lower, term)
            if name_hit >= MIN_BIGRAM_COVERAGE:
                score += 40 * name_hit
                if "name" not in reasons and "name:exact" not in reasons:
                    reasons.append("name")
            description_hit = _coverage(description_lower, term)
            if description_hit >= MIN_BIGRAM_COVERAGE:
                score += 12 * description_hit
                if "description" not in reasons:
                    reasons.append("description")
            heading_hits = sum(
                1 for heading in headings_lower if _coverage(heading, term) >= MIN_BIGRAM_COVERAGE
            )
            if heading_hits:
                score += 6 * min(heading_hits, 3)
                if "headings" not in reasons:
                    reasons.append("headings")

        # A coherent hit — every term present in the description — outranks a
        # skill that merely shares one ambiguous word.
        if terms and all(
            _coverage(description_lower, term) >= MIN_BIGRAM_COVERAGE for term in terms
        ):
            score += 15
            if "description:all" not in reasons:
                reasons.append("description:all")

        if score <= 0:
            continue
        matched_headings = tuple(
            heading
            for heading in entry.headings
            if any(_coverage(heading.lower(), term) >= MIN_BIGRAM_COVERAGE for term in terms)
        )[:MAX_HEADINGS_PER_MATCH]
        matches.append(
            SkillMatch(
                name=entry.name,
                score=round(score),
                description=entry.description,
                matched_on=tuple(reasons),
                headings=matched_headings,
                path=entry.path,
            )
        )

    # Deterministic: score desc, then name asc. No dependence on walk order.
    matches.sort(key=lambda match: (-match.score, match.name))
    return matches[:limit]


def outline(source: SkillCorpus | SkillsLoader, name: str, *, limit: int = 16) -> tuple[str, ...]:
    """Section headings of one skill, so a thick body can be read selectively."""
    entry = _as_corpus(source).get(name)
    return entry.headings[:limit] if entry else ()


def section(source: SkillCorpus | SkillsLoader, name: str, heading: str) -> str:
    """The body under one heading, up to the next heading of the same or higher level."""
    entry = _as_corpus(source).get(name)
    if entry is None:
        return ""
    lines = entry.body.splitlines()
    start = None
    level = 0
    for index, line in enumerate(lines):
        match = _HEADING.match(line)
        if match and match.group("title").strip().lower() == heading.strip().lower():
            start = index
            level = len(line) - len(line.lstrip("#"))
            break
    if start is None:
        return ""
    collected: list[str] = []
    for line in lines[start + 1:]:
        match = _HEADING.match(line)
        if match and (len(line) - len(line.lstrip("#"))) <= level:
            break
        collected.append(line)
    return "\n".join(collected).strip()


def skill_path(source: SkillCorpus | SkillsLoader, name: str) -> Path | None:
    entry = _as_corpus(source).get(name)
    return Path(entry.path) if entry else None
