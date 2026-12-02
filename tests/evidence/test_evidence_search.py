"""Tests for local evidence retrieval (inverted index + BM25)."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.evidence import EvidenceStore
from nanobot.evidence.search import EvidenceIndex, tokens


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    return tmp_path / "workspace"


@pytest.fixture()
def store(workspace: Path) -> EvidenceStore:
    store = EvidenceStore(workspace)
    store.add_evidence(
        quote="构念的边界条件应当显式写出，否则无法判断适用情境。",
        source_id="paper-a",
        locator="p.12",
    )
    store.add_evidence(
        quote="The boundary conditions of a construct must be stated explicitly.",
        source_id="paper-b",
        locator="p.4",
    )
    store.add_evidence(
        quote="量表题目来自不同版本，不能混用。",
        source_id="paper-c",
        locator="Table 2",
    )
    return store


def test_tokens_index_cjk_bigrams_and_latin_words() -> None:
    terms = tokens("边界条件 boundary")

    assert "边界" in terms
    assert "界条" in terms
    assert "boundary" in terms


def test_search_finds_a_chinese_phrase(workspace: Path, store: EvidenceStore) -> None:
    hits = EvidenceIndex(workspace).search("边界条件")

    assert hits
    assert hits[0].source_id == "paper-a"
    assert hits[0].evidence_id == 1


def test_search_ranks_rare_terms_higher(workspace: Path, store: EvidenceStore) -> None:
    hits = EvidenceIndex(workspace).search("量表 版本")

    assert hits[0].source_id == "paper-c"


def test_source_filter_narrows_before_ranking(workspace: Path, store: EvidenceStore) -> None:
    hits = EvidenceIndex(workspace).search("boundary source:paper-b")

    assert len(hits) == 1
    assert hits[0].source_id == "paper-b"


def test_filter_only_query_selects_documents(workspace: Path, store: EvidenceStore) -> None:
    hits = EvidenceIndex(workspace).search("source:paper-c")

    assert [hit.evidence_id for hit in hits] == [3]


def test_search_is_deterministic(workspace: Path, store: EvidenceStore) -> None:
    index = EvidenceIndex(workspace)
    first = [hit.as_dict() for hit in index.search("construct boundary", limit=3)]
    second = [hit.as_dict() for hit in index.search("construct boundary", limit=3)]

    assert first == second


def test_unmatched_query_is_empty(workspace: Path, store: EvidenceStore) -> None:
    assert EvidenceIndex(workspace).search("zzzz-nothing") == []


def test_limit_is_respected(workspace: Path, store: EvidenceStore) -> None:
    hits = EvidenceIndex(workspace).search("paper", limit=1)
    assert len(hits) <= 1


def test_index_sees_new_evidence(workspace: Path, store: EvidenceStore) -> None:
    index = EvidenceIndex(workspace)
    assert index.search("新加入的引文") == []

    store.add_evidence(quote="新加入的引文内容", source_id="paper-d", locator="p.1")

    hits = index.search("新加入的引文")
    assert hits and hits[0].source_id == "paper-d"
