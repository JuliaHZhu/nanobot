"""Tests for deterministic skill search and section reading."""

from __future__ import annotations

from pathlib import Path

import pytest

from nanobot.agent.skill_search import outline, search, section
from nanobot.agent.skills import SkillsLoader


def _skill(base: Path, name: str, *, description: str, body: str) -> None:
    directory = base / name
    directory.mkdir(parents=True)
    (directory / "SKILL.md").write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n\n{body}\n", encoding="utf-8"
    )


@pytest.fixture()
def loader(tmp_path: Path) -> SkillsLoader:
    workspace = tmp_path / "workspace"
    skills = workspace / "skills"
    skills.mkdir(parents=True)
    _skill(
        skills,
        "scale-verbatim-auditor",
        description="逐项核验量表定义与题项的 PDF 证据锚。",
        body="# 用法\n\n步骤一。\n\n## 核验流程\n\n逐项比对原文。\n\n## 输出格式\n\n表格。\n",
    )
    _skill(
        skills,
        "metaanalysis-coding",
        description="元分析编码：把编码方案落成一张每行一个效应量的表。",
        body="# 用法\n\n## 编码表\n\n一行一个效应量。\n",
    )
    _skill(
        skills,
        "journal-selector",
        description="Select and compare candidate journals.",
        body="# Usage\n\n## Selection\n\nCompare by five criteria.\n",
    )
    return SkillsLoader(workspace, builtin_skills_dir=tmp_path / "builtin")


def test_search_matches_a_cjk_term(loader: SkillsLoader) -> None:
    matches = search(loader, "核验量表")

    assert matches
    assert matches[0].name == "scale-verbatim-auditor"
    assert "description" in matches[0].matched_on or "headings" in matches[0].matched_on


def test_search_matches_an_english_query(loader: SkillsLoader) -> None:
    matches = search(loader, "journal selection")

    assert matches[0].name == "journal-selector"


def test_search_is_deterministic_and_bounded(loader: SkillsLoader) -> None:
    first = [match.as_dict() for match in search(loader, "核验 编码 期刊", limit=2)]
    second = [match.as_dict() for match in search(loader, "核验 编码 期刊", limit=2)]

    assert first == second
    assert len(first) <= 2
    scores = [match["score"] for match in first]
    assert scores == sorted(scores, reverse=True)


def test_unmatched_query_returns_nothing(loader: SkillsLoader) -> None:
    assert search(loader, "zzzz-no-such-term") == []


def test_outline_lists_sections(loader: SkillsLoader) -> None:
    headings = outline(loader, "scale-verbatim-auditor")

    assert "核验流程" in headings
    assert "输出格式" in headings


def test_section_returns_only_that_section(loader: SkillsLoader) -> None:
    body = section(loader, "scale-verbatim-auditor", "核验流程")

    assert "逐项比对原文" in body
    assert "输出格式" not in body


def test_section_of_unknown_heading_is_empty(loader: SkillsLoader) -> None:
    assert section(loader, "scale-verbatim-auditor", "不存在的章节") == ""
    assert outline(loader, "no-such-skill") == ()
