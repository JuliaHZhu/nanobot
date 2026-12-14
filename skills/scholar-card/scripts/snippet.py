#!/usr/bin/env python3
"""生成格式正确的空来源括号。用法：

  python3 snippet.py 基金                  -> 〔基金：／2026-12-10〕
  python3 snippet.py 论文 --ref "10.1111/jpim.12801"
  python3 snippet.py --list                -> 列全部合法类型
"""
import argparse
from datetime import date

from validate import SOURCE_TYPES


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("type", nargs="?", help="来源类型")
    ap.add_argument("--ref", default="", help="出处（DOI、基金号、链接等）")
    ap.add_argument("--date", default=date.today().isoformat())
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()

    if a.list or not a.type:
        print("可用的来源类型：" + "、".join(sorted(SOURCE_TYPES)))
        return 0
    if a.type not in SOURCE_TYPES:
        raise SystemExit(f"类型「{a.type}」不在枚举内。可用：{'、'.join(sorted(SOURCE_TYPES))}")
    print(f"〔{a.type}：{a.ref}／{a.date}〕")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
