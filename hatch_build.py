"""Hatch build hook that bundles the nanobot skill documentation.

Triggered automatically by `python -m build` (and any other hatch-driven build)
so published wheels and sdists ship the current docs/ tree inside the
nanobot-document skill. Documentation is refreshed on every build, including
editable installs. The commit stamp is only written for packaged builds.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))


class DocumentationBundleHook(BuildHookInterface):
    PLUGIN_NAME = "docs-bundle"

    def initialize(self, version: str, build_data: dict) -> None:
        root = Path(self.root)
        docs_dir = root / "docs"
        references_dir = root / "nanobot" / "skills" / "nanobot-document" / "references"
        if not (docs_dir / "README.md").is_file():
            raise RuntimeError("[nanobot-document] docs/README.md is required to bundle documentation")
        # Refresh generated files without removing directories that Windows
        # editors or file watchers may hold open during editable installs.
        current_docs: set[Path] = set()
        for source in docs_dir.rglob("*.md"):
            relative = source.relative_to(docs_dir)
            if relative.parts[0] in {"plans", "superpowers"}:
                continue
            current_docs.add(relative)
            destination = references_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, destination)
        for generated in references_dir.rglob("*.md"):
            if generated.relative_to(references_dir) not in current_docs:
                generated.unlink()
        build_data.setdefault("artifacts", []).append(
            "nanobot/skills/nanobot-document/references/**/*.md"
        )

        # Editable installs are not packaged, so there is nothing to stamp.
        if self.target_name == "wheel" and version == "editable":
            return

        from nanobot.build_info import read_commit

        commit = read_commit(root)
        if commit:
            commit_file = root / "nanobot" / "_build_commit.txt"
            commit_file.write_text(commit + "\n", encoding="utf-8")
            build_data.setdefault("force_include", {})[str(commit_file)] = "nanobot/_build_commit.txt"
