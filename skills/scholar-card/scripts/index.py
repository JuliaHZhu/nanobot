#!/usr/bin/env python3
"""生成人物索引页。用法：python3 index.py people/ [-o people/_人物索引.md]

索引只放四列：姓名、档、为什么需要他、下次复核。逾期行标 ⚠。
"""
import argparse
from datetime import date, datetime
from pathlib import Path

from _fm import parse


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("-o", "--out", default=None, help="默认写到 <path>/_人物索引.md")
    a = ap.parse_args()

    root = Path(a.path).expanduser()
    today = date.today()
    rows = []
    for f in sorted(root.rglob("*.md")):
        if f.name.startswith("_"):
            continue
        fm, _ = parse(f)
        try:
            due = datetime.strptime(fm.get("next_review", ""), "%Y-%m-%d").date()
        except ValueError:
            due = None
        rows.append((due or date(9999, 12, 31), fm, f))

    rows.sort(key=lambda r: r[0])
    lines = [
        "# 人物索引",
        "",
        "| 姓名 | 档 | 为什么需要他 | 下次复核 |",
        "|---|---|---|---|",
    ]
    overdue = 0
    for due, fm, f in rows:
        is_overdue = due < today
        overdue += is_overdue
        due_s = fm.get("next_review", "") or "—"
        lines.append(
            f"| {fm.get('name', f.stem)} | {fm.get('tier', '')} "
            f"| {fm.get('why', '')} | {'⚠ ' if is_overdue else ''}{due_s} |"
        )

    tier_a = sum(1 for _, fm, _ in rows if fm.get("tier") == "A")
    lines += [
        "",
        f"共 {len(rows)} 张卡；A 档 {tier_a} 张（上限 6）；复核过期 {overdue} 张。",
        f"生成于 {datetime.now():%Y-%m-%d %H:%M}",
        "",
    ]

    out = Path(a.out).expanduser() if a.out else root / "_人物索引.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
