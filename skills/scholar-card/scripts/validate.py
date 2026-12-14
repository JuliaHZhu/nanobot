#!/usr/bin/env python3
"""校验学者卡。用法：python3 validate.py people/ [--strict]

来源格式唯一合法写法：〔类型：出处／YYYY-MM-DD〕
类型枚举见 SOURCE_TYPES；新增类型要同步 references/sources.md。
"""
import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

from _fm import has_section, parse, section

REQUIRED = ["name", "tier", "org", "last_verified", "next_review"]
SEC_A = ["位置", "谱系", "合作面", "资源与余量", "通道", "我的行动项"]
SEC_B = ["位置", "合作面", "通道"]

SOURCE_TYPES = {"论文", "学位论文", "基金", "官网", "会议", "数据库", "邮件", "当面"}

SRC = re.compile(
    r"〔(?P<type>[^：〕]{1,8})：(?P<ref>[^〕／]{0,200})／(?P<date>\d{4}-\d{2}-\d{2})〕"
)

# 红线词表：人际传言与私人评价。命中就报 ERROR，改写后才能过。
REDLINE_WORDS = [
    "不合", "关系好", "关系不好", "派系", "站队", "穿小鞋", "排挤", "打压",
    "难打交道", "人很好", "听说", "据说", "传闻", "有人说", "小道消息",
]


def check_redline(line):
    return [w for w in REDLINE_WORDS if w in line]


def check_source(line):
    """行内含〔 则必须整体合格式。返回 (errs, warns, types)。"""
    errs, warns, types = [], [], []
    if "〔" not in line:
        return errs, warns, types
    if line.count("〔") != line.count("〕"):
        errs.append(f"括号不配对：{line[:50]}")
        return errs, warns, types

    found = list(SRC.finditer(line))
    if len(found) != line.count("〔"):
        errs.append(f"来源须为〔类型：出处／YYYY-MM-DD〕：{line[:60]}")
        return errs, warns, types

    for m in found:
        t = m.group("type").strip()
        types.append(t)
        if t not in SOURCE_TYPES:
            errs.append(f"来源类型「{t}」不在枚举内")
        try:
            d = datetime.strptime(m.group("date"), "%Y-%m-%d").date()
        except ValueError:
            errs.append(f"来源日期非法：{m.group('date')}")
            continue
        if d > date.today():
            warns.append(f"来源日期在未来：{m.group('date')}")
        if m.group("ref").strip() in ("", "待补", "?"):
            errs.append(f"出处为空：{line[:50]}")
    return errs, warns, types


def check(p, strict):
    fm, body = parse(p)
    errs, warns = [], []

    for k in REQUIRED:
        if not fm.get(k):
            errs.append(f"缺字段 {k}")
    if fm.get("tier") not in ("A", "B", "C"):
        errs.append("tier 须为 A/B/C")
    for k in ("last_verified", "next_review"):
        try:
            datetime.strptime(fm.get(k, ""), "%Y-%m-%d")
        except ValueError:
            errs.append(f"{k} 须为 YYYY-MM-DD，当前 {fm.get(k)!r}")

    for name in ("事实", "推断"):
        if not has_section(body, name):
            errs.append(f"缺「## {name}」段（事实与推断必须分离）")

    tier = fm.get("tier")
    need = SEC_A if tier == "A" else SEC_B if tier == "B" else []
    for name in need:
        if not has_section(body, name):
            errs.append(f"{tier} 档缺第「{name}」节")

    for line in section(body, "事实").splitlines():
        s = line.strip()
        if not s.startswith("- ") or "暂无" in s:
            continue
        e, w, _ = check_source(s)
        errs += e
        warns += w
        if "〔" not in s:
            (errs if strict else warns).append(f"事实无来源：{s[:40]}")
        elif not s.endswith("〕"):
            warns.append(f"来源未置于行末，格式建议统一：{s[:40]}")

    try:
        if datetime.strptime(fm.get("next_review", ""), "%Y-%m-%d").date() < date.today():
            warns.append("复核已过期")
    except ValueError:
        pass

    for line in body.splitlines():
        hits = check_redline(line)
        if hits:
            errs.append(
                f"红线「{'、'.join(hits)}」：{line.strip()[:50]}"
                "（传言或私人评价，删掉或改成可操作表述）"
            )

    return errs, warns


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--strict", action="store_true", help="warning 视为失败；事实必须全部带来源")
    a = ap.parse_args()

    files = [f for f in sorted(Path(a.path).expanduser().rglob("*.md")) if not f.name.startswith("_")]
    if not files:
        print(f"{a.path} 下没有卡片，跳过。")
        return 0

    bad = 0
    for f in files:
        errs, warns = check(f, a.strict)
        if errs or warns:
            print(f"\n{f}")
            for e in errs:
                print(f"  ERROR {e}")
            for w in warns:
                print(f"  warn  {w}")
        if errs or (a.strict and warns):
            bad += 1
    print(f"\n共 {len(files)} 张卡，{bad} 张未通过。")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
