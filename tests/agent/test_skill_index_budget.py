"""The skills index loads every turn, so its per-entry cost is a budget."""

from __future__ import annotations

from pathlib import Path

from nanobot.agent.skills import (
    SKILL_SUMMARY_DESC_CHARS,
    SkillsLoader,
    _short_description,
)

TRIGGER_DESCRIPTION = (
    "学术文献检索与阅读分析。给检索式（布尔 / PICO / 概念图 / 引文链）、选库、"
    "拆方法论与研究缺口，产出检索策略或文献综述骨架。"
    "当用户说「找文献」「怎么搜这篇」「检索式怎么写」时激活。"
    "不适用于：文献元数据核验（走 source-metadata-verifier）。"
)


def test_short_descriptions_are_left_alone() -> None:
    assert _short_description("Audit construct wording.") == "Audit construct wording."


def test_long_descriptions_keep_the_trigger_phrase() -> None:
    rendered = _short_description(TRIGGER_DESCRIPTION)

    assert len(rendered) <= SKILL_SUMMARY_DESC_CHARS
    # The phrase that selects the skill must survive the cut.
    assert "当用户说" in rendered
    assert "找文献" in rendered
    # Whitespace is collapsed, so a description cannot smuggle in line breaks.
    assert "\n" not in rendered


def test_description_without_a_trigger_keeps_both_ends() -> None:
    text = "A" * 200 + " MIDDLE " + "Z" * 60

    rendered = _short_description(text)

    assert len(rendered) <= SKILL_SUMMARY_DESC_CHARS
    assert rendered.startswith("A")
    assert rendered.rstrip().endswith("Z")


def test_summary_lines_stay_bounded(tmp_path: Path) -> None:
    skills_dir = tmp_path / "workspace" / "skills"
    skill_dir = skills_dir / "long-skill"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: long-skill\ndescription: " + TRIGGER_DESCRIPTION.replace(":", " ") + "\n---\n",
        encoding="utf-8",
    )
    for index in range(5):
        other = skills_dir / f"skill-{index}"
        other.mkdir()
        (other / "SKILL.md").write_text(
            "---\nname: skill\n" + "description: " + "说明" * 200 + "\n---\n",
            encoding="utf-8",
        )

    loader = SkillsLoader(tmp_path / "workspace", builtin_skills_dir=tmp_path / "builtin")
    summary = loader.build_skills_summary(workspace=tmp_path / "workspace")

    for line in summary.splitlines():
        if line.startswith("- **"):
            assert len(line) < SKILL_SUMMARY_DESC_CHARS + 40, line
