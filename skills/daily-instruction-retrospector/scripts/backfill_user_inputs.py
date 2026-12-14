#!/usr/bin/env python3
"""回填 user_inputs.log：用 gateway.log 的完整原话替换旧脚本写入的截断行。

规则：
- 只处理 `Processing message from <channel>:<chat_id>: <原话>` 记录（用户手打内容）。
- 旧归档里时间戳能在 gateway.log 找到的 → 用完整版（多行 ` ⏎ ` 拼接）替换。
- 找不到的（gateway.log 已轮转） → 原样保留。
- 备份原文件到 memory/user_inputs.log.bak_<YYYYMMDD-HHMMSS>。
"""
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

GATEWAY_LOG = Path("/home/ubuntu/.nanobot/logs/gateway.log")
ARCHIVE = Path("/home/ubuntu/.nanobot/workspace/memory/user_inputs.log")

# 兼容两种时间戳：`2026-12-03 20:50:54` 与 `2026-12-03T20:50:54.553+0800`。
RECORD_START = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?(?:[+-]\d{4})? \| "
)
TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \| ")
USER_MSG = re.compile(r"Processing message from ([a-z]+):([^:\s]+): ?(.*)$", re.S)
NON_USER_SENDERS = {"user", "cron", "heartbeat", "system", "trigger", "subagent", "channel"}
TOOL_CALL = re.compile(r"^(INFO\s*\| - \| )?Tool call:")


def iter_records(text):
    cur_ts, cur_body = None, []
    for line in text.splitlines():
        match = RECORD_START.match(line)
        if match:
            if cur_ts:
                yield cur_ts, "\n".join(cur_body)
            cur_ts = f"{match.group(1)} {match.group(2)}"
            cur_body = [line[match.end():]]
        elif cur_ts:
            cur_body.append(line)
    if cur_ts:
        yield cur_ts, "\n".join(cur_body)


def user_text(body: str) -> str | None:
    first, *rest = body.splitlines() or [""]
    if TOOL_CALL.match(first.strip()):
        return None
    sender = USER_MSG.search(first)
    if sender is None or sender.group(2) in NON_USER_SENDERS:
        return None
    content = " ⏎ ".join(part.strip() for part in [sender.group(3), *rest] if part.strip())
    return content or None


def main() -> int:
    if not ARCHIVE.exists():
        print(f"nothing to backfill: {ARCHIVE} does not exist")
        return 0

    text = GATEWAY_LOG.read_text(encoding="utf-8", errors="replace")
    derived: dict[str, str] = {}
    for ts, body in iter_records(text):
        content = user_text(body)
        if content is not None:
            derived[ts] = content

    old_lines = [
        line.rstrip("\n")
        for line in ARCHIVE.read_text(encoding="utf-8", errors="replace").splitlines()
        if line.strip()
    ]

    replaced = kept = 0
    merged = []
    for line in old_lines:
        match = TS.match(line)
        ts = match.group(1) if match else ""
        if ts and ts in derived:
            replaced += 1
            continue  # 由 derived 的完整版取代
        kept += 1
        merged.append(line)

    merged.extend(f"{ts} | {content}" for ts, content in derived.items())
    merged.sort(key=lambda line: (TS.match(line).group(1) if TS.match(line) else ""))

    backup = ARCHIVE.with_name(f"user_inputs.log.bak_{datetime.now():%Y%m%d-%H%M%S}")
    shutil.copy2(ARCHIVE, backup)
    ARCHIVE.write_text("\n".join(merged) + "\n", encoding="utf-8")

    print(f"backup      : {backup}")
    print(f"old lines   : {len(old_lines)}  (replaced {replaced} / kept {kept})")
    print(f"derived msgs: {len(derived)} from gateway.log")
    print(f"new lines   : {len(merged)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
