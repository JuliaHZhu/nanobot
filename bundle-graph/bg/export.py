#!/usr/bin/env python3
"""B 轨表格导出：把逐格判读摊成一本可读的 Excel。

用法：
  python3 export.py --vault <项目>/measurement/bundle-wiki [--all-edges] [--out 路径]

产出：evidence/<项目>_B_tables_<日期>.xlsx
  索引   — 每对版本：题数 / 格数 / 已判 / verdict 分布 / pred 分布 / A 轨档
  汇总   — 构念对级别的同一套数
  必盯格 — pred 为 ±2 或负向的格，等预调研题级相关矩阵回核
  每对一页 — 题号 + 题干原文 + verdict + pred + note
"""
from __future__ import annotations

import argparse
import datetime as dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import judgments as JB  # noqa: E402
from lib import store  # noqa: E402

RETIRED = {"retired", "dropped", "deprecated"}
PRED_ORDER = ["2", "1", "0", "-1", "-2"]
VERDICTS = ["same", "link", "none", "conflict"]


def load_rows(lib: pathlib.Path, name: str) -> list[dict]:
    import json
    f = store.root(lib) / name
    if not f.exists():
        return []
    return [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]


def active(nodes):
    return [n for n in nodes if str(n.get("status") or "").lower() not in RETIRED]


def arrow_pairs(lib: pathlib.Path):
    import json
    mf = lib / "model.json"
    if not mf.exists():
        return []
    m = json.loads(mf.read_text(encoding="utf-8"))
    out = []
    for k in (m.get("arrows") or {}):
        parts = [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]
        if len(parts) == 2:
            out.append(tuple(sorted(parts)))
    return out


def pair_list(lib, nodes, all_edges: bool):
    """必要边 = 模型箭头上的跨构念版本对；all_edges 时退成全组合。"""
    nodes = active(nodes)
    by = {}
    for n in nodes:
        by.setdefault(n.get("construct_code") or n["id"].split("-")[0], []).append(n)
    codes = sorted(by)
    wanted = {tuple(sorted(p)) for p in arrow_pairs(lib)} if not all_edges else None
    out = []
    for i, ca in enumerate(codes):
        for cb in codes[i + 1:]:
            if wanted is not None and (ca, cb) not in wanted:
                continue
            for na in by[ca]:
                for nb in by[cb]:
                    out.append((na, nb))
    return out


def items_of(items, vid):
    return [it for it in items if it.get("version") == vid]


def build(vault: pathlib.Path, out: pathlib.Path, all_edges: bool) -> pathlib.Path:
    import openpyxl
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    lib, _ = store.resolve(vault)
    nodes = load_rows(lib, "nodes.jsonl")
    items = load_rows(lib, "items.jsonl")
    jrows = JB.load(lib)
    edges = {}
    for e in store.active_edges(lib):
        edges[(e["a"], e["b"])] = e
        edges[(e["b"], e["a"])] = e

    wb = openpyxl.Workbook()
    idx = wb.active
    idx.title = "索引"
    hot = wb.create_sheet("必盯格")

    header = ["序号", "构念对", "版本对", "题数A", "题数B", "格数", "已判",
              "same", "link", "none", "conflict", "pred+", "pred−", "证据档", "A 轨证据", "表页"]
    idx.append(header)
    hot.append(["构念对", "版本对", "题号A", "题B", "题号B", "pred", "verdict", "note"])

    agg = {}
    n = 0
    for na, nb in pair_list(lib, nodes, all_edges):
        n += 1
        a, b = na["id"], nb["id"]
        ia = items_of(items, na.get("scale_version_id") or a)
        ib = items_of(items, nb.get("scale_version_id") or b)
        ta = {k + 1: it.get("text", "") for k, it in enumerate(ia)}
        tb = {k + 1: it.get("text", "") for k, it in enumerate(ib)}
        n_a = int(na.get("n_items") or len(ia))
        n_b = int(nb.get("n_items") or len(ib))

        cells = []
        for i in range(1, n_a + 1):
            for j in range(1, n_b + 1):
                r = jrows.get((a, b, i, j)) or jrows.get((b, a, j, i)) or {}
                cells.append({
                    "i": i, "j": j,
                    "ta": ta.get(i, ""), "tb": tb.get(j, ""),
                    "verdict": (r.get("verdict") or "").strip(),
                    "pred": (r.get("pred") or "").strip(),
                    "note": (r.get("note") or "").strip(),
                })

        cnt = {v: sum(1 for c in cells if c["verdict"] == v) for v in VERDICTS}
        pp = sum(1 for c in cells if c["pred"].startswith("+") or c["pred"] in ("2", "1"))
        pn = sum(1 for c in cells if c["pred"].startswith("-") or c["pred"] in ("-2", "-1"))
        e = edges.get((a, b)) or {}
        tier = str(e.get("tier") or "—")
        ev = e.get("evidence")
        ev = ev if isinstance(ev, list) else ([ev] if ev else [])
        tag = lambda nid: (nid.split("-")[1] if len(nid.split("-")) > 1 else nid)[:14]
        sheet_name = f"{n:02d} {tag(a)}×{tag(b)}"[:31]

        sh = wb.create_sheet(sheet_name)
        sh.append(["题号A", "题A 原文", "题号B", "题B 原文", "verdict", "pred", "note"])
        for c in cells:
            sh.append([f"A{c['i']}", c["ta"], f"B{c['j']}", c["tb"],
                       c["verdict"], c["pred"], c["note"]])
        sh.freeze_panes = "A2"
        for col, w in zip("ABCDEFG", (7, 62, 7, 62, 10, 6, 40)):
            sh.column_dimensions[col].width = w
        for row in sh.iter_rows(min_row=1, max_row=1):
            for cell in row:
                cell.font = Font(bold=True)
        for row in sh.iter_rows(min_row=2):
            for cell in (row[1], row[3], row[6]):
                cell.alignment = Alignment(wrap_text=True, vertical="top")

        idx.append([n, f"{na.get('construct_code')}×{nb.get('construct_code')}", f"{a} :: {b}",
                    n_a, n_b, n_a * n_b, sum(cnt.values()),
                    cnt["same"], cnt["link"], cnt["none"], cnt["conflict"], pp, pn,
                    tier, len(ev), sheet_name])

        for c in cells:
            if c["pred"] in ("2", "-2", "-1"):
                hot.append([f"{na.get('construct_code')}×{nb.get('construct_code')}",
                            f"{a} :: {b}", f"A{c['i']}", c["ta"], f"B{c['j']}",
                            c["pred"], c["verdict"], c["note"]])

        k = (na.get("construct_code"), nb.get("construct_code"))
        d = agg.setdefault(k, {"pairs": 0, "cells": 0, "judged": 0,
                               "same": 0, "link": 0, "none": 0, "conflict": 0, "pred": 0})
        d["pairs"] += 1
        d["cells"] += n_a * n_b
        d["judged"] += sum(cnt.values())
        for v in VERDICTS:
            d[v] += cnt[v]
        d["pred"] += pp + pn

    sm = wb.create_sheet("汇总", 1)
    sm.append(["构念对", "版本对", "格数", "已判", "same", "link", "none", "conflict",
               "link 占比", "带 pred"])
    for k in sorted(agg, key=lambda x: str(x)):
        d = agg[k]
        link_rate = f"{d['link'] / d['judged']:.0%}" if d["judged"] else "—"
        sm.append([f"{k[0]}×{k[1]}", d["pairs"], d["cells"], d["judged"],
                   d["same"], d["link"], d["none"], d["conflict"], link_rate, d["pred"]])
    for row in sm.iter_rows(min_row=1, max_row=1):
        for cell in row:
            cell.font = Font(bold=True)

    for ws, widths in ((idx, (6, 14, 46, 7, 7, 7, 7, 7, 7, 7, 9, 7, 7, 8, 9, 22)),
                       (sm, (14, 8, 8, 8, 7, 7, 7, 10, 10, 9)),
                       (hot, (14, 46, 7, 56, 7, 7, 10, 40))):
        ws.freeze_panes = "A2"
        for row in ws.iter_rows(min_row=1, max_row=1):
            for cell in row:
                cell.font = Font(bold=True)
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    for row in hot.iter_rows(min_row=2):
        for cell in (row[3], row[7]):
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="B 轨表格导出（xlsx）")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--all-edges", action="store_true", help="含非必要边（全组合，仅对照）")
    ap.add_argument("--out", help="输出路径")
    a = ap.parse_args()

    vault = pathlib.Path(a.vault)
    lib, _ = store.resolve(vault)
    out = pathlib.Path(a.out) if a.out else (
        vault / "evidence" / f"{lib.parent.parent.name}_B_tables_{dt.date.today()}.xlsx")
    p = build(vault, out, a.all_edges)
    print(f"[ok] {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
