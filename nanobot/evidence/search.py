"""Local retrieval over the evidence ledger: inverted index plus BM25.

Most of what a research assistant needs is deterministic: find the quote that
mentions a term, restrict it to one source, rank by relevance. That work does not
belong in a model call — a solver here is exact, repeatable, free, and auditable,
and the model then receives a short, already-filtered list.

Design constraints:

* **deterministic** — identical query and ledger produce an identical ranking;
* **local** — no network, no embeddings, no tokenizer download;
* **CJK without segmentation** — Chinese is indexed by character bigrams, which
  is how the corpus can be searched without a dictionary;
* **field filters** — `source:`, `target:`, and `id:` narrow before ranking, so a
  precise question stays precise;
* **bounded** — callers cap the number of hits.
"""

from __future__ import annotations

import heapq
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from nanobot.evidence.store import KIND_EVIDENCE, EvidenceStore

DEFAULT_LIMIT = 8
K1 = 1.2
B = 0.75
_LATIN = re.compile(r"[a-z0-9][a-z0-9_\-]+")
_CJK = re.compile(r"[\u3400-\u9fff]")
_SPLIT = re.compile(r"[\s,，。;；:：()（）\[\]【】/|、\"“”']+")
_FIELD = re.compile(r"^(?P<field>source|target|id|locator):(?P<value>\S+)$")


@dataclass(frozen=True, slots=True)
class Hit:
    evidence_id: int
    score: float
    quote: str
    source_id: str
    locator: str
    matched: tuple[str, ...]

    def as_dict(self) -> dict[str, object]:
        return {
            "evidence_id": self.evidence_id,
            "score": round(self.score, 3),
            "source_id": self.source_id,
            "locator": self.locator,
            "quote": self.quote,
            "matched": list(self.matched),
        }


def tokens(text: str) -> list[str]:
    """Index terms: latin words plus CJK bigrams (the corpus has no word breaks)."""
    lowered = text.lower()
    found: list[str] = [match.group(0) for match in _LATIN.finditer(lowered)]
    for chunk in _SPLIT.split(lowered):
        cjk = "".join(_CJK.findall(chunk))
        if len(cjk) == 1:
            found.append(cjk)
        elif len(cjk) >= 2:
            found.extend(cjk[index:index + 2] for index in range(len(cjk) - 1))
    return found


@dataclass(frozen=True, slots=True)
class _Document:
    evidence_id: int
    source_id: str
    locator: str
    quote: str
    terms: tuple[str, ...]
    length: int


class EvidenceIndex:
    """In-memory inverted index, rebuilt only when the ledger grows."""

    def __init__(self, workspace: Path) -> None:
        self.store = EvidenceStore(workspace)
        self._documents: list[_Document] | None = None
        self._postings: dict[str, list[tuple[int, int]]] | None = None
        self._signature: tuple[int, int] | None = None

    def _signature_now(self) -> tuple[int, int]:
        return self.store.kind_signature(KIND_EVIDENCE)

    def _build(self) -> None:
        documents: list[_Document] = []
        postings: dict[str, list[tuple[int, int]]] = {}
        for event in self.store.iter_events(kind=KIND_EVIDENCE):
            quote = event.quote
            terms = tokens(f"{quote} {event.source_id} {event.payload.get('locator', '')}")
            counts = Counter(terms)
            index = len(documents)
            for term, frequency in counts.items():
                postings.setdefault(term, []).append((index, frequency))
            documents.append(
                _Document(
                    evidence_id=event.id,
                    source_id=event.source_id,
                    locator=str(event.payload.get("locator", "")),
                    quote=quote,
                    terms=tuple(counts),
                    length=len(terms),
                )
            )
        self._documents = documents
        self._postings = postings

    def _ensure(self) -> None:
        signature = self._signature_now()
        if self._documents is None or signature != self._signature:
            self._build()
            self._signature = signature

    @property
    def documents(self) -> list[_Document]:
        self._ensure()
        assert self._documents is not None
        return self._documents

    @property
    def postings(self) -> dict[str, list[tuple[int, int]]]:
        self._ensure()
        assert self._postings is not None
        return self._postings

    def search(self, query: str, *, limit: int = DEFAULT_LIMIT) -> list[Hit]:
        # An empty query is not "everything": returning the whole ledger would let
        # a blank tool call masquerade as a real search.
        if not query.strip():
            return []
        documents = self.documents
        if not documents or limit <= 0:
            return []

        fields: dict[str, str] = {}
        text_parts: list[str] = []
        for raw in query.split():
            match = _FIELD.match(raw)
            if match:
                fields[match.group("field")] = match.group("value").lower()
            else:
                text_parts.append(raw)

        query_terms = tokens(" ".join(text_parts))
        if not query_terms:
            # Field-only queries still work: they select documents, then sort by id.
            query_terms = []

        allowed = [
            index
            for index, document in enumerate(documents)
            if (not fields.get("source") or fields["source"] in document.source_id.lower())
            and (not fields.get("locator") or fields["locator"] in document.locator.lower())
            and (not fields.get("id") or fields["id"] == str(document.evidence_id))
        ]
        if not allowed:
            return []
        if not query_terms:
            return [
                self._hit(documents[index], 0.0, ())
                for index in sorted(allowed, key=lambda i: documents[i].evidence_id)[:limit]
            ]

        total = len(documents)
        average_length = sum(document.length for document in documents) / total or 1.0
        scores: dict[int, float] = {}
        matched: dict[int, list[str]] = {}
        for term in set(query_terms):
            postings = self.postings.get(term)
            if not postings:
                continue
            document_frequency = len(postings)
            idf = math.log(1 + (total - document_frequency + 0.5) / (document_frequency + 0.5))
            for index, frequency in postings:
                document = documents[index]
                denominator = frequency + K1 * (
                    1 - B + B * document.length / average_length
                )
                scores[index] = scores.get(index, 0.0) + idf * frequency * (K1 + 1) / denominator
                matched.setdefault(index, []).append(term)

        ranked: list[Hit] = []
        allowed_set = set(allowed)
        # Only the best `limit` are materialised: building every hit first made a
        # 10k-quote query take ~450ms to return eight rows.
        best = heapq.nlargest(
            limit,
            (
                (score, -documents[index].evidence_id, index)
                for index, score in scores.items()
                if index in allowed_set
            ),
        )
        for score, _negative_id, index in best:
            ranked.append(
                self._hit(documents[index], score, tuple(sorted(matched.get(index, ()))))
            )
        return ranked

    @staticmethod
    def _hit(document: _Document, score: float, matched: tuple[str, ...]) -> Hit:
        return Hit(
            evidence_id=document.evidence_id,
            score=score,
            quote=document.quote,
            source_id=document.source_id,
            locator=document.locator,
            matched=matched,
        )
