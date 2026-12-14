#!/usr/bin/env python3
"""往卡片里追加一条事实 / 推断 / 待核，格式自动合法。

  fill.py fact  people/x.md "2025 年在 JPIM 发文……" --type 论文 --ref 10.1111/jpim.12801
  fill.py infer people/x.md "连续两篇用实验法，猜偏好可识别策略" --basis "两篇设计都是 vignette"
  fill.py todo  people/x.md "下次问：他现在手上几个项目"
  fill.py resolve people/x.md 2 --type 官网 --ref "https://..."

事实行的括号由脚本生成，不手写，避免半角斜杠、类型拼错这类错。
"""
import argparse
import re
import sys
from datetime import date
from pathlib import Path

from _fm import has_section, parse
from validate import SOURCE_TYPES, check_source

SECTIONS = {"fact": "事实", "infer": "推断", "todo": "待核"}


def insert(path, section, line):
    text = Path(path).expanduser().read_text(encoding="utf-8")
    if not has_section(text, section):
        raise SystemExit(f"卡片里没有「## {section}」段：{path}")

    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines):
        if ln.startswith("## ") and re.match(rf"^##\s+(?:\d+[\.、]?\s*)?{section}\s*$", ln):
            start = i
            break
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if lines[j].startswith("## "):
            end = j
            break

    block = lines[start + 1:end]
    kept = [b for b in block if b.strip() not in ("- 暂无", "")]
    if not kept:
        kept = [""]
    kept.append(line)
    new_block = [""] + kept + [""]
    lines[start + 1:end] = new_block
    Path(path).expanduser().write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- 子命令

def cmd_fact(a):
    if a.type not in SOURCE_TYPES:
        raise SystemExit(f"类型「{a.type}」不在枚举内。可用：{'、'.join(sorted(SOURCE_TYPES))}")
    ref = a.ref or ""
    line = f"- {a.text.strip()}〔{a.type}：{ref}／{a.date}〕"
    errs, _, _ = check_source(line)
    if errs:
        raise SystemExit("生成的来源不合规：" + "；".join(errs))
    if a.ref is None and not a.allow_empty_ref:
        pass  # 空出处允许（当面、邮件类），validate 会提醒
    insert(a.card, "事实", line)
    print(line)


def cmd_infer(a):
    line = f"- {a.text.strip()}（依据：{a.basis.strip()}）"
    insert(a.card, "推断", line)
    print(line)


def cmd_todo(a):
    line = f"- {a.text.strip()}"
    insert(a.card, "待核", line)
    print(line)


def cmd_resolve(a):
    """把「待核」第 n 条改成事实，并给出来源。"""
    p = Path(a.card).expanduser()
    text = p.read_text(encoding="utf-8")
    lines = text.splitlines()
    start = next(
        (i for i, ln in enumerate(lines)
         if ln.startswith("## ") and re.match(r"^##\s+(?:\d+[\.、]?\s*)?待核\s*$", ln)),
        None,
    )
    if start is None:
        raise SystemExit("卡片里没有「## 待核」段")
    end = next((j for j in range(start + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
    items = [i for i in range(start + 1, end) if lines[i].strip().startswith("- ")]
    if len(items) < a.index:
        raise SystemExit(f"待核只有 {len(items)} 条，找不到第 {a.index} 条")
    target = items[a.index - 1]
    body = lines[target].strip()[2:].strip()
    del lines[target]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")

    class N:
        pass

    n = N()
    n.card, n.text, n.type, n.ref, n.date = a.card, body, a.type, a.ref, a.date
    n.allow_empty_ref = True
    cmd_fact(n)


def cmd_raw(a):
    """从 stdin 读已经写完来源的整行，逐行追加。

      python3 fetch_author.py ... --s2 | python3 fill.py raw people/x.md
    """
    n = 0
    for line in sys.stdin:
        s = line.rstrip("\n")
        if not s.strip():
            continue
        if not s.startswith("- "):
            s = "- " + s.strip()
        errs, _, _ = check_source(s)
        bad = [e for e in errs if "括号不配对" in e or "来源须为" in e]
        if bad:
            raise SystemExit(f"行内来源不合规，已停：{s[:80]}\n{'；'.join(bad)}")
        insert(a.card, "事实", s)
        n += 1
    print(f"写入 {n} 条到 {a.card}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    f = sub.add_parser("fact", help="加一条事实")
    f.add_argument("card")
    f.add_argument("text")
    f.add_argument("--type", required=True, help="来源类型枚举")
    f.add_argument("--ref", default="", help="DOI / URL / 基金号 / 致谢页码")
    f.add_argument("--date", default=date.today().isoformat())
    f.set_defaults(fn=cmd_fact)

    i = sub.add_parser("infer", help="加一条推断")
    i.add_argument("card")
    i.add_argument("text")
    i.add_argument("--basis", required=True, help="推断依据")
    i.set_defaults(fn=cmd_infer)

    t = sub.add_parser("todo", help="加一条待核")
    t.add_argument("card")
    t.add_argument("text")
    t.set_defaults(fn=cmd_todo)

    r = sub.add_parser("resolve", help="把待核第 n 条转成事实")
    r.add_argument("card")
    r.add_argument("index", type=int)
    r.add_argument("--type", required=True)
    r.add_argument("--ref", default="")
    r.add_argument("--date", default=date.today().isoformat())
    r.set_defaults(fn=cmd_resolve)

    w = sub.add_parser("raw", help="从 stdin 读整行写入事实段（配合 fetch_author.py）")
    w.add_argument("card")
    w.set_defaults(fn=cmd_raw)

    a = ap.parse_args()
    a.fn(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
