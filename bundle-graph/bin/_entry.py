"""四个 CLI 入口共用的引导：同一份内核，只是命令白名单不同。

入口文件名决定分组：bgq=查询 / bgb=B 轨 / bga=A 轨 / bgk=建库维护。
"""
from __future__ import annotations

import argparse
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "bg"))

import workbench as WB  # noqa: E402

GROUP_BY_ENTRY = {"bgq": "q", "bgb": "b", "bga": "a", "bgk": "k"}


def _prune(ap: argparse.ArgumentParser, allow: set[str]) -> None:
    sub = next(a for a in ap._actions if isinstance(a, argparse._SubParsersAction))
    for name in list(sub.choices):
        if name not in allow:
            sub.choices.pop(name)
            sub._choices_actions = [a for a in sub._choices_actions if a.dest != name]


def run(entry: str) -> int:
    group = GROUP_BY_ENTRY[entry]
    allow = set(WB.COMMAND_GROUPS[group])
    argv = sys.argv[1:]
    rejected = [t for t in argv if t in WB.ALL_COMMANDS and t not in allow]
    if rejected:
        sys.stderr.write(
            f"{entry} 不做 {rejected[0]}（那是别的入口）。本入口只做：{' '.join(WB.COMMAND_GROUPS[group])}\n"
        )
        return 2
    ap = WB.build_parser()
    _prune(ap, allow)
    ap.prog = entry
    return WB.dispatch(ap.parse_args(argv))
