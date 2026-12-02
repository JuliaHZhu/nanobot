"""Canonical keys for sources: the one tag every record is filed under.

A ledger is only as good as its identity rule. Two entries about the same paper
must share a key or the evidence splits in half; two different papers must not
collide or the evidence merges. So the key is derived, never typed by hand:

* a DOI wins whenever one is known — it is unique, stable, and checkable;
* otherwise the key is a fingerprint of title, year and first author, normalized
  so that casing, punctuation, spacing and subtitle noise cannot fork it.

The key is a *tag*, not a search: retrieval over quotes is `evidence.search`.
Keeping the two apart is what makes "is this already in the library?" an exact
question instead of a similarity guess.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass

_DOI_PREFIX = re.compile(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_DOI_SHAPE = re.compile(r"^10\.\d{4,9}/\S+$")
_NON_WORD = re.compile(r"[^0-9a-z\u3400-\u9fff]+")


def normalize_doi(raw: str) -> str:
    """Reduce a DOI to its bare lowercase form, or return empty when malformed."""
    value = _DOI_PREFIX.sub("", raw.strip()).strip()
    return value.lower() if _DOI_SHAPE.match(value) else ""


def normalize_text(raw: str) -> str:
    """Fold case, width, accents, punctuation and spacing into one comparable form."""
    folded = unicodedata.normalize("NFKD", raw)
    folded = "".join(ch for ch in folded if not unicodedata.combining(ch))
    folded = folded.replace("&", " and ")
    return _NON_WORD.sub(" ", folded.lower()).strip()


def _title_core(title: str) -> str:
    """Drop a subtitle: the part before the first colon or dash carries identity."""
    head = re.split(r"[:：—–]| - ", title, maxsplit=1)[0]
    return head if head.strip() else title


@dataclass(frozen=True, slots=True)
class SourceKey:
    value: str
    kind: str
    title: str = ""
    year: str = ""
    first_author: str = ""

    def as_dict(self) -> dict[str, str]:
        return {"key": self.value, "kind": self.kind}


def source_key(
    *,
    title: str,
    year: str | int | None = None,
    first_author: str = "",
    doi: str = "",
) -> SourceKey:
    """Return the canonical filing key for one source."""
    normalized_doi = normalize_doi(doi)
    if normalized_doi:
        return SourceKey(value=f"doi:{normalized_doi}", kind="doi")

    core = normalize_text(_title_core(title))
    if not core:
        raise ValueError("source_key requires a title or a DOI")
    author = normalize_text(first_author).split(" ")[-1] if first_author.strip() else ""
    year_text = str(year).strip() if year is not None else ""
    fingerprint = f"{core}|{year_text}|{author}"
    digest = hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()[:12]
    return SourceKey(
        value=f"work:{digest}",
        kind="fingerprint",
        title=core,
        year=year_text,
        first_author=author,
    )


def same_source(left: SourceKey, right: SourceKey) -> bool:
    """Two keys identify the same source."""
    return left.value == right.value
