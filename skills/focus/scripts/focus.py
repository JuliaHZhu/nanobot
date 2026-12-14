#!/usr/bin/env python3
"""专注槽 —— 一句话记住现在在干什么。

用法：
  focus.py                         # 读出当前专注句
  focus.py set "一句话" --by-user   # 写入（只认老大本人的指令）
  focus.py clear --by-user         # 清空（同样只认老大的指令）
  focus.py --json                  # 机器读（含更新时间）

槽只有老大能改：不带 --by-user 的 set / clear 一律拒绝。
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

STATE = Path.home() / ".nanobot/workspace/state/focus.json"
TZ = timezone(timedelta(hours=8))


def load() -> dict:
    if not STATE.exists():
        return {"focus": "", "updated": ""}
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {"focus": "", "updated": ""}


def save(focus: str) -> None:
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(
        json.dumps({"focus": focus, "updated": datetime.now(TZ).strftime("%Y-%m-%d %H:%M")},
                   ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    args = sys.argv[1:]
    if not args or args[0] in ("get", "--json"):
        data = load()
        if "--json" in args:
            print(json.dumps(data, ensure_ascii=False))
        else:
            print(data["focus"] or "（空：直接走当前话题，回复里不要提专注槽）")
        return
    if args[0] in ("set", "clear") and "--by-user" not in args:
        sys.exit("拒绝：只有老大能改专注槽（需要 --by-user）")
    if args[0] == "set":
        text = " ".join(a for a in args[1:] if a != "--by-user").strip().strip('"').strip("'")
        if not text:
            sys.exit('用法：focus.py set "一句话" --by-user')
        save(text)
        print(f"专注槽 → {text}")
        return
    if args[0] == "clear":
        save("")
        print("专注槽已清空")
        return
    sys.exit(f"未知参数：{args[0]}（可用：set / clear / --json）")


if __name__ == "__main__":
    main()
