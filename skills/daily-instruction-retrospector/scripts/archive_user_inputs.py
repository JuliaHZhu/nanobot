#!/usr/bin/env python3
"""把用户原话增量归档到 memory/user_inputs.log。

数据源（按优先级）：
1. **会话库** `~/.nanobot/sessions/*/sessions.sqlite3`：结构化逐条记录（role/content/timestamp），
   重启、日志轮转、journal 清理都不影响。主数据源。
2. 日志：`journalctl --user -u nanobot-gateway`（systemd 服务 stdout）与
   `~/.nanobot/logs/gateway.log`（手动跑时的文件，可能停更）。兜底。
两者里都有 `Processing message from <channel>:<chat_id>: <原话>` 记录（真原话），
不用 `feishu:user:` 这类系统注入 prompt（截断、非原话）。

日志行格式（本机 0.4.2+cockpit.2）：
    2026-12-03T20:50:54.553+0800 | INFO | - | turn=... session=... | Processing message from feishu:ou_xxx: hi！

格式：`YYYY-MM-DD HH:MM:SS | <原话>`，多行消息用 ` ⏎ ` 连接成一行。
幂等：以已归档最大时间戳为水位，只追加更新的记录；重复运行不重复写、不丢数据。
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
from pathlib import Path

GATEWAY_LOG = Path("/home/ubuntu/.nanobot/logs/gateway.log")
SESSIONS_DIR = Path("/home/ubuntu/.nanobot/sessions")
ARCHIVE = Path("/home/ubuntu/.nanobot/workspace/memory/user_inputs.log")
JOURNAL_UNIT = "nanobot-gateway"

# 会话库里存的是对话记录本身，系统注入的尾巴要剥掉。
RUNTIME_CONTEXT = re.compile(r"\n*\[Runtime Context[^\]]*\].*$", re.S)
# 偶发的进程噪声（比如异步生成器收尾时打印的 traceback）会粘在用户消息尾巴上，一并剥掉。
NOISE_TAIL = re.compile(r"\n+(?:Exception ignored|Traceback \(most recent call last\)).*$", re.S)
# 这些「user」记录不是老大手打的。
SYSTEM_USER_PREFIXES = (
    "Continue the active task",
    "[cron]",
    "[heartbeat]",
    "[system]",
    "[trigger]",
)


def session_inputs() -> list[tuple[str, str]]:
    """从会话库逐条取用户输入（主数据源）。

    重启、日志轮转、清空 journal 都不影响它；`role` 字段天然区分用户与助手。
    """
    entries: list[tuple[str, str]] = []
    if not SESSIONS_DIR.is_dir():
        return entries
    for db_path in sorted(SESSIONS_DIR.glob("*/sessions.sqlite3")):
        try:
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        except sqlite3.Error as error:
            print(f"session db unreadable: {db_path.name}: {error}")
            continue
        try:
            rows = db.execute("select record from messages order by position").fetchall()
        except sqlite3.Error as error:
            print(f"session db unreadable: {db_path.name}: {error}")
            continue
        finally:
            db.close()
        for (record,) in rows:
            try:
                item = json.loads(record)
            except (TypeError, ValueError):
                continue
            if not isinstance(item, dict) or item.get("role") != "user":
                continue
            content = RUNTIME_CONTEXT.sub("", str(item.get("content") or ""))
            content = NOISE_TAIL.sub("", content).strip()
            if not content or content.startswith(SYSTEM_USER_PREFIXES):
                continue
            ts = str(item.get("timestamp") or "")
            match = RECORD_START.match(ts)
            if match is None:
                continue
            entries.append(
                (f"{match.group(1)} {match.group(2)}", " ⏎ ".join(
                    part.strip() for part in content.splitlines() if part.strip()
                )),
            )
    entries.sort()
    return entries

# 兼容两种时间戳：`2026-12-03 20:50:54` 与 `2026-12-03T20:50:54.553+0800`。
RECORD_START = re.compile(
    r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})(?:\.\d+)?(?:[+-]\d{4})? \| "
)
TS = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \| ")
USER_MSG = re.compile(r"Processing message from ([a-z]+):([^:\s]+): ?(.*)$", re.S)
# 系统注入的来源不是用户手打内容。
NON_USER_SENDERS = {"user", "cron", "heartbeat", "system", "trigger", "subagent", "channel"}
# 工具调用记录里常出现 `Processing message ...` 字样（grep / sed 命令体），不是用户原话。
TOOL_CALL = re.compile(r"^(INFO\s*\| - \| )?Tool call:")


def normalize(ts: str) -> str:
    """把日志里的两种时间戳收敛成 `YYYY-MM-DD HH:MM:SS`。"""
    match = RECORD_START.match(ts) or None
    if match is None:
        return ts
    return f"{match.group(1)} {match.group(2)}"


def last_archived_ts() -> str:
    if not ARCHIVE.exists():
        return ""
    ts = ""
    with ARCHIVE.open("r", encoding="utf-8", errors="replace") as f:
        for line in f:
            m = TS.match(line)
            if m:
                ts = m.group(1)
    return ts


def iter_records(text: str):
    """按日志记录切块：新记录从 `时间 | 级别 | ... | 正文` 行开始，后续行属于上一条。"""
    cur_ts, cur_body, cur_raw = None, [], ""
    for line in text.splitlines():
        match = RECORD_START.match(line)
        if match:
            if cur_ts:
                yield cur_ts, "\n".join(cur_body), cur_raw
            cur_ts = f"{match.group(1)} {match.group(2)}"
            cur_raw = match.group(1)
            cur_body = [line[match.end():]]
        elif cur_ts:
            cur_body.append(line)
    if cur_ts:
        yield cur_ts, "\n".join(cur_body), cur_raw


def user_text(body: str) -> str | None:
    """从一条日志记录的正文里取出用户原话，取不到返回 None。"""
    first, *rest = body.splitlines() or [""]
    if TOOL_CALL.match(first.strip()):
        return None
    sender = USER_MSG.search(first)
    if sender is None:
        return None
    if sender.group(2) in NON_USER_SENDERS:
        return None
    content = " ⏎ ".join(
        part.strip() for part in [sender.group(3), *rest] if part.strip()
    )
    return content or None


def journal_text(since: str) -> str:
    """从 journald 取该 unit 的日志；拿不到（非 systemd 环境）就返回空串。"""
    runtime_dir = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    env = dict(os.environ)
    env.setdefault("XDG_RUNTIME_DIR", runtime_dir)
    env.setdefault("DBUS_SESSION_BUS_ADDRESS", f"unix:path={runtime_dir}/bus")
    args = [
        "journalctl", "--user", "-u", JOURNAL_UNIT, "-o", "cat", "--no-pager", "-q",
        "--since", since or "-30days",
    ]
    try:
        result = subprocess.run(args, capture_output=True, text=True, env=env, timeout=120, check=False)
    except (OSError, subprocess.SubprocessError) as error:
        print(f"journald unavailable: {error}")
        return ""
    if result.returncode != 0:
        print(f"journald unavailable: {result.stderr.strip()[:200]}")
        return ""
    return result.stdout


def main() -> int:
    watermark = last_archived_ts()
    seen: set[str] = set()
    out: list[str] = []

    def take(ts: str, content: str) -> None:
        if watermark and ts <= watermark:
            return
        line = f"{ts} | {content}"
        if line in seen:
            return
        seen.add(line)
        out.append(line)

    # 主数据源：会话库。
    for ts, content in session_inputs():
        take(ts, content)

    # 兜底：日志（journald 优先，文件源可能已停更）。手工跑 gateway 或库里查不到时靠它。
    log_sources: list[tuple[str, str]] = []
    if GATEWAY_LOG.exists():
        log_sources.append((str(GATEWAY_LOG), GATEWAY_LOG.read_text(encoding="utf-8", errors="replace")))
    journal = journal_text(watermark)
    if journal:
        log_sources.append(("journald", journal))
    for _name, text in log_sources:
        for ts, body, _raw in iter_records(text):
            content = user_text(body)
            if content is not None:
                take(ts, content)

    if not out:
        print(f"no new user messages (watermark={watermark or '-'})")
        return 0
    out.sort(key=lambda line: line[:19])

    if not out:
        print(f"no new user messages (watermark={watermark or '-'})")
        return 0

    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    with ARCHIVE.open("a", encoding="utf-8") as f:
        for line in out:
            f.write(line + "\n")

    print(f"archived {len(out)} user messages, {out[0][:19]} .. {out[-1][:19]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
