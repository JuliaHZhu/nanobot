"""Tests for the canonical source key."""

from __future__ import annotations

import pytest

from nanobot.evidence.source_key import normalize_doi, same_source, source_key


def test_doi_wins_and_is_normalized() -> None:
    key = source_key(title="Anything at all", doi="https://doi.org/10.1111/JOMS.12345")

    assert key.value == "doi:10.1111/joms.12345"
    assert key.kind == "doi"


def test_bare_and_prefixed_dois_agree() -> None:
    assert normalize_doi("doi: 10.1000/AbC") == normalize_doi("https://doi.org/10.1000/abc") == "10.1000/abc"


def test_malformed_doi_falls_back_to_the_fingerprint() -> None:
    key = source_key(title="A study of things", year=2024, doi="not-a-doi")

    assert key.kind == "fingerprint"
    assert key.value.startswith("work:")


def test_fingerprint_ignores_case_punctuation_and_spacing() -> None:
    left = source_key(title="Bricolage:  A Theory", year=2023, first_author="Lévi-Strauss")
    right = source_key(title="bricolage — a theory", year="2023", first_author="levi strauss")

    assert same_source(left, right)


def test_subtitle_does_not_fork_the_identity() -> None:
    left = source_key(title="Bricolage: a theory", year=2020, first_author="Smith")
    right = source_key(title="Bricolage", year=2020, first_author="Smith")

    assert same_source(left, right)


def test_different_years_are_different_sources() -> None:
    left = source_key(title="Organizational inertia", year=2019, first_author="Hannan")
    right = source_key(title="Organizational inertia", year=2022, first_author="Hannan")

    assert not same_source(left, right)


def test_different_titles_are_different_sources() -> None:
    left = source_key(title="Absorptive capacity", year=1990, first_author="Cohen")
    right = source_key(title="Dynamic capabilities", year=1990, first_author="Cohen")

    assert not same_source(left, right)


def test_chinese_title_is_supported() -> None:
    key = source_key(title="组织惰性与惯例：一个理论综述", year=2021, first_author="张三")

    assert key.kind == "fingerprint"
    assert "组织惰性" in key.title


def test_missing_title_without_doi_is_refused() -> None:
    with pytest.raises(ValueError, match="title or a DOI"):
        source_key(title="   ", year=2020)
