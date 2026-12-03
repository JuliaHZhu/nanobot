"""Lean onboarding profile for this checkout: DeepSeek + Feishu only.

`nanobot onboard` without `--wizard` writes this profile instead of the full
default schema. Everything else (other providers, other channels) stays out of
the file and is only added back if the user asks for it explicitly.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

DEFAULT_PROVIDER = "deepseek"
DEFAULT_MODEL = "deepseek/deepseek-v4-pro"
PROFILE_CHANNELS: tuple[str, ...] = ("feishu",)


def minimal_profile(*, workspace: str | None = None) -> dict[str, Any]:
    """The whole config file for a fresh install."""
    defaults: dict[str, Any] = {
        "provider": DEFAULT_PROVIDER,
        "model": DEFAULT_MODEL,
    }
    if workspace:
        defaults["workspace"] = workspace
    return {
        "agents": {"defaults": defaults},
        "providers": {
            DEFAULT_PROVIDER: {"apiKey": os.environ.get("DEEPSEEK_API_KEY", "")},
        },
        "channels": {
            "feishu": {"enabled": True, "appId": "", "appSecret": ""},
        },
    }


def write_minimal_profile(config_path: Path, *, workspace: str | None = None) -> None:
    """Write and validate the lean profile."""
    from nanobot.config.schema import Config
    from nanobot.utils.file_io import write_text_atomic

    data = minimal_profile(workspace=workspace)
    Config.model_validate(data)  # fail before touching the file
    config_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_atomic(
        config_path,
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
    )


__all__ = ["DEFAULT_MODEL", "DEFAULT_PROVIDER", "PROFILE_CHANNELS", "minimal_profile", "write_minimal_profile"]
