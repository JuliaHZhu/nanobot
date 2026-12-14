#!/usr/bin/env python3
"""建空卡。用法：

  python3 new_card.py --name "Cudennec Christophe" --tier A \
      --org "Université de Tours" --why "ST59 召集人" --out ~/.nanobot/workspace/people

复核间隔按档位自动算：A=6 个月、B=12 个月、C=24 个月；`--months` 可覆盖。
"""
import argparse
import calendar
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
TPL = HERE.parent / "assets" / "card-template.md"
MONTHS_BY_TIER = {"A": 6, "B": 12, "C": 24}


def add_months(d, n):
    y = d.year + (d.month - 1 + n) // 12
    m = (d.month - 1 + n) % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def slug(name):
    s = "-".join(name.split())
    return "".join(c for c in s if c not in r'\/:*?"<>|')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help='按「姓 名」写，中文名写全名')
    ap.add_argument("--tier", choices=list("ABC"), default="B")
    ap.add_argument("--org", default="")
    ap.add_argument("--why", default="", help="我最近一次为什么需要他（索引用）")
    ap.add_argument("--out", default="~/.nanobot/workspace/people")
    ap.add_argument("--months", type=int, default=None)
    a = ap.parse_args()

    today = date.today()
    months = a.months or MONTHS_BY_TIER[a.tier]
    text = TPL.read_text(encoding="utf-8")
    for k, v in {
        "{{name}}": a.name,
        "{{tier}}": a.tier,
        "{{org}}": a.org,
        "{{why}}": a.why,
        "{{date}}": today.isoformat(),
        "{{next_review}}": add_months(today, months).isoformat(),
    }.items():
        text = text.replace(k, v)

    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{slug(a.name)}.md"
    if p.exists():
        raise SystemExit(f"已存在，未覆盖：{p}")
    p.write_text(text, encoding="utf-8")
    print(p)


if __name__ == "__main__":
    main()
