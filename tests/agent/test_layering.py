"""The layering contract: software runs as CLIs, skills are the hands that drive them.

A skill is a pack of instructions plus, often, a script that wraps a real CLI.
The kernel's job is narrow: surface the skill, keep the script addressable, and
expose the shell tool that runs it. These tests pin that contract so a stripped
build cannot quietly lose one of the three.
"""

from __future__ import annotations

from pathlib import Path

from nanobot.agent.skills import SkillsLoader
from nanobot.agent.tools.loader import ToolLoader

SKILL_BODY = """# term-audit

Audit one construct's wording against the source PDFs.

## Commands

```bash
python3 {script} --construct bricolage --sources sources/registry
```
"""


def _workspace_with_skill(tmp_path: Path) -> tuple[Path, Path]:
    workspace = tmp_path / "workspace"
    skill_dir = workspace / "skills" / "term-audit"
    scripts = skill_dir / "scripts"
    scripts.mkdir(parents=True)

    script = scripts / "audit.py"
    script.write_text(
        "import sys\n\n\ndef main() -> int:\n"
        "    print('audit', ' '.join(sys.argv[1:]))\n"
        "    return 0\n\n\n"
        "if __name__ == '__main__':\n    raise SystemExit(main())\n",
        encoding="utf-8",
    )
    (skill_dir / "SKILL.md").write_text(
        "---\nname: term-audit\ndescription: Audit construct wording against sources.\n---\n\n"
        + SKILL_BODY.format(script=script.as_posix()),
        encoding="utf-8",
    )
    return workspace, script


def test_skill_is_discoverable_by_name(tmp_path: Path) -> None:
    workspace, _script = _workspace_with_skill(tmp_path)
    loader = SkillsLoader(workspace, builtin_skills_dir=tmp_path / "builtin")

    names = [entry["name"] for entry in loader.list_skills(filter_unavailable=False)]
    assert names == ["term-audit"]


def test_skill_body_points_at_a_real_script(tmp_path: Path) -> None:
    workspace, script = _workspace_with_skill(tmp_path)
    loader = SkillsLoader(workspace, builtin_skills_dir=tmp_path / "builtin")

    body = loader.load_skill("term-audit") or ""

    assert "audit.py" in body
    # The path the skill advertises must exist, otherwise the hands are broken.
    assert script.is_file()
    assert script.as_posix() in body


def test_shell_tool_is_registered_for_that_script() -> None:
    classes = ToolLoader().discover()

    names = {cls.__name__ for cls in classes}
    assert "ExecTool" in names


def test_evidence_tools_are_registered_next_to_the_hands() -> None:
    classes = ToolLoader().discover()
    names = {cls.__name__ for cls in classes}

    assert {"EvidenceAddTool", "EvidenceMarkTool", "EvidenceProveTool"} <= names
