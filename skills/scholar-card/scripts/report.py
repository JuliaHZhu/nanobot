#!/usr/bin/env python3
"""缺口报表。用法：python3 report.py people/ [-o people/_缺口报表.md]"""
import argparse
from datetime import date, datetime
from pathlib import Path

from _fm import parse, section
from validate import SEC_A, SEC_B, SRC, SOURCE_TYPES

HEADER_WORDS = ("时间", "共同作者", "备注", "字段")


def filled(text):
    """该节是否有实质内容（排除模板占位、表头、分隔行）。"""
    for raw in text.splitlines():
        s = raw.strip()
        if not s:
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            # 首列是行标签；数据格全空则整行算空。表头与分隔行也跳。
            body_cells = [
                c for c in cells
                if c and not set(c) <= set("-: ") and c not in HEADER_WORDS
            ]
            if len(body_cells) <= 1:
                continue
            return True
        s = s.lstrip("-*").strip().replace("[ ]", "").replace("[x]", "").strip()
        if s in ("", "暂无", "无", "—"):
            continue
        if "：" in s or ":" in s:
            _label, _sep, val = s.replace(":", "：").partition("：")
            if not val.strip():
                continue
        return True
    return False


def analyse(p):
    fm, body = parse(p)
    tier = fm.get("tier", "C")
    need = SEC_A if tier == "A" else SEC_B if tier == "B" else []
    have = {n: filled(section(body, n)) for n in SEC_A}

    facts = [
        l.strip() for l in section(body, "事实").splitlines()
        if l.strip().startswith("- ") and "暂无" not in l
    ]
    types = set()
    for l in facts:
        types.update(m.group("type").strip() for m in SRC.finditer(l))

    try:
        overdue = datetime.strptime(fm.get("next_review", ""), "%Y-%m-%d").date() < date.today()
    except ValueError:
        overdue = True

    return {
        "file": p.name,
        "name": fm.get("name", ""),
        "tier": tier,
        "have": have,
        "missing": [n for n in need if not have[n]],
        "facts": len(facts),
        "types": types,
        "overdue": overdue,
        "no_action": not have["我的行动项"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("-o", "--out", default=None)
    a = ap.parse_args()

    files = [f for f in sorted(Path(a.path).expanduser().rglob("*.md")) if not f.name.startswith("_")]
    rows = [analyse(f) for f in files]

    out = ["# 缺口报表", ""]

    out.append("## 一、按卡看缺什么")
    out.append("")
    out.append("| 姓名 | 档 | 事实条数 | 缺节 | 无行动项 | 复核过期 |")
    out.append("|---|---|---|---|---|---|")
    for r in rows:
        out.append(
            f"| {r['name']} | {r['tier']} | {r['facts']} | "
            f"{'、'.join(r['missing']) or '—'} | "
            f"{'是' if r['no_action'] else ''} | {'是' if r['overdue'] else ''} |"
        )

    out += ["", "## 二、按节看覆盖（全库）", "", "| 节 | 已填 / 总数 |", "|---|---|"]
    for n in SEC_A:
        c = sum(1 for r in rows if r["have"][n])
        out.append(f"| {n} | {c} / {len(rows)} |")

    out += ["", "## 三、来源类型覆盖", "", "| 类型 | 出现在几张卡 |", "|---|---|"]
    for t in sorted(SOURCE_TYPES):
        c = sum(1 for r in rows if t in r["types"])
        out.append(f"| {t} | {c}{' ← 全库缺口' if c == 0 else ''} |")

    out += ["", "## 四、优先处理", ""]
    todo = [r for r in rows if r["missing"] or r["no_action"] or r["overdue"]]
    todo.sort(key=lambda r: (r["tier"] != "A", -len(r["missing"])))
    if not todo:
        out.append("无。")
    for r in todo:
        why = []
        if r["missing"]:
            why.append(f"缺「{'、'.join(r['missing'])}」")
        if r["no_action"]:
            why.append("未产出行动项")
        if r["overdue"]:
            why.append("复核过期")
        out.append(f"- **{r['name']}**（{r['tier']}）：{'；'.join(why)}")

    out += ["", f"生成于 {datetime.now():%Y-%m-%d %H:%M}", ""]
    text = "\n".join(out)

    if a.out:
        Path(a.out).expanduser().write_text(text, encoding="utf-8")
        print(a.out)
    else:
        print(text)


if __name__ == "__main__":
    main()
