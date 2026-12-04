"""领域配置：构念码表、必要箭头、已知系数等全部从 JSON 读，代码里不留具体构念。

查找顺序：
  1. 环境变量 $BG_PROFILE
  2. bg/lib/profile.json         本地真实配置（.gitignore，不入库）
  3. bg/lib/profile.example.json 示例配置（入库，全是假构念）

代码只认 key，不认词：换一套构念只需换 profile，不改 .py。
"""
from __future__ import annotations

import json
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
EXAMPLE = HERE / "profile.example.json"
LOCAL = HERE / "profile.json"

DEFAULTS: dict = {
    "default_project": "demo",
    "code_of": {},
    "drops": {},
    "reverse": {},
    "name": {},
    "enrich": {},
    "families": {},
    "arrows": [],
    "bootstrap_extra_nodes": [],
}

_cache: dict | None = None


def source() -> pathlib.Path:
    env = os.environ.get("BG_PROFILE")
    if env:
        return pathlib.Path(env).expanduser()
    return LOCAL if LOCAL.exists() else EXAMPLE


def load(reload: bool = False) -> dict:
    global _cache
    if _cache is not None and not reload:
        return _cache
    data = dict(DEFAULTS)
    p = source()
    if not p.exists():
        raise SystemExit(f"[profile] 找不到配置：{p}")
    data.update(json.loads(p.read_text(encoding="utf-8")))
    data["_source"] = str(p)
    _cache = data
    return data


def get(key: str, default=None):
    return load().get(key, DEFAULTS.get(key, default))
