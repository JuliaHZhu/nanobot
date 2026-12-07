#!/usr/bin/env python3
"""题×题矩阵：每一对版本出一张 items × items 表。

行 = A 版题项，列 = B 版题项，格内是 verdict 首字母 + pred：
  S=same  L=link  N=none  C=conflict，后接 pred（+2/+1/0/−1/−2，0 省略）

两条口径分开：
  xlsx   —— 只出模型必要边（业务报表口径）
  CSV    —— 出库里全部可判边（cross + self，loop 不判），每张边卡挂一张

用法：
  python3 matrix_tables.py --vault <项目>/measurement/bundle-wiki [--all-edges] [--csv-dir 路径]

产出：
  evidence/<项目>_B_matrix_<日期>.xlsx   每对一页 + 首页索引 + 列头题项对照
  matrices/<A>__<B>.csv（给了 --csv-dir 才写）
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))

import judgments as JB  # noqa: E402
from lib import store  # noqa: E402
from export import active, items_of, load_rows, pair_list  # noqa: E402

ABBR = {"same": "S", "link": "L", "none": "N", "conflict": "C"}
LEGEND = ("S=same  L=link  N=none  C=conflict（判两题是不是在问同一件事）"
          " ｜ 格内字母后接我给的预测分 +2/+1/0/−1/−2（方向与强度）"
          " ｜ 只有字母 = 未给预测分 ｜ 空格 = 未判")


def cell_text(verdict: str, pred: str) -> str:
    v = ABBR.get((verdict or "").strip().lower(), "")
    if not v:
        return ""
    p = (pred or "").strip().lstrip("+") if (pred or "").strip().startswith("+") else (pred or "").strip()
    if p in ("", "0", "-0"):
        return v + ("0" if p else "")
    return v + ("+" + p if p.isdigit() else p)


def edge_pairs(lib: pathlib.Path, by_id: dict) -> list[tuple[dict, dict]]:
    """库里全部可判边（cross + self），按 key 排序；loop 不判，不出表。"""
    out = []
    for e in sorted(store.active_edges(lib), key=lambda x: x["key"]):
        if str(e.get("type") or "").lower() == "loop":
            continue
        na, nb = by_id.get(e["a"]), by_id.get(e["b"])
        if na and nb:
            out.append((na, nb))
    return out


def make_pair(na, nb, items, jrows) -> dict:
    a_id, b_id = na["id"], nb["id"]
    ia = items_of(items, na.get("scale_version_id") or a_id)
    ib = items_of(items, nb.get("scale_version_id") or b_id)
    ta = {k + 1: it.get("text", "") for k, it in enumerate(ia)}
    tb = {k + 1: it.get("text", "") for k, it in enumerate(ib)}
    ca = {k + 1: (it.get("code") or f"A{k + 1}") for k, it in enumerate(ia)}
    cb = {k + 1: (it.get("code") or f"B{k + 1}") for k, it in enumerate(ib)}
    da = {k + 1: (it.get("dim") or "") for k, it in enumerate(ia)}
    db = {k + 1: (it.get("dim") or "") for k, it in enumerate(ib)}
    n_a = int(na.get("n_items") or len(ia))
    n_b = int(nb.get("n_items") or len(ib))

    grid, cnt = [], {k: 0 for k in "SLNC"}
    for i in range(1, n_a + 1):
        row = []
        for j in range(1, n_b + 1):
            r = jrows.get((a_id, b_id, i, j)) or jrows.get((b_id, a_id, j, i)) or {}
            t = cell_text(r.get("verdict"), r.get("pred"))
            if t:
                cnt[t[0]] += 1
            row.append(t)
        grid.append(row)
    judged = sum(cnt.values())
    return {
        "a_id": a_id, "b_id": b_id, "ta": ta, "tb": tb,
        "ca": ca, "cb": cb, "da": da, "db": db,
        "n_a": n_a, "n_b": n_b, "grid": grid, "cnt": cnt, "judged": judged,
        "title": f"{a_id} × {b_id}   {n_a} × {n_b} = {n_a * n_b} 格，已判 {judged}",
        "codes": f"{na.get('construct_code')}×{nb.get('construct_code')}",
    }


def write_csv(path: pathlib.Path, d: dict) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([d["title"]])
        w.writerow([LEGEND])
        w.writerow([])
        w.writerow(["行键（矩阵的行 = 下列题项）", "序号", "构念题号", "维度", "原文"])
        for i in range(1, d["n_a"] + 1):
            w.writerow([f"A{i}", i, d["ca"].get(i, ""), d["da"].get(i, ""), d["ta"].get(i, "")])
        w.writerow([])
        w.writerow(["列键（矩阵的列 = 下列题项）", "序号", "构念题号", "维度", "原文"])
        for j in range(1, d["n_b"] + 1):
            w.writerow([f"B{j}", j, d["cb"].get(j, ""), d["db"].get(j, ""), d["tb"].get(j, "")])
        w.writerow([])
        w.writerow([f"矩阵：行 A {d['a_id']} ＼ 列 B {d['b_id']}"]
                   + [f"B{j} {d['cb'].get(j, '')}" for j in range(1, d["n_b"] + 1)])
        for i, row in enumerate(d["grid"], 1):
            w.writerow([f"A{i} {d['ca'].get(i, '')}"] + row)


def main() -> int:
    ap = argparse.ArgumentParser(description="题×题矩阵导出")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--all-edges", action="store_true")
    ap.add_argument("--all", action="store_true", help="xlsx 也含非模型箭头上的版本对（默认只出必要边）")
    ap.add_argument("--out")
    ap.add_argument("--csv-dir")
    a = ap.parse_args()

    try:
        import openpyxl
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter
        have_xlsx = True
    except ModuleNotFoundError:
        have_xlsx = False

    vault = pathlib.Path(a.vault)
    lib, _ = store.resolve(vault)
    nodes = load_rows(lib, "nodes.jsonl")
    items = load_rows(lib, "items.jsonl")
    jrows = JB.load(lib)
    by_id = {n["id"]: n for n in nodes}

    # xlsx 口径：必要边（模型箭头展开的版本对）
    pairs = pair_list(lib, nodes, a.all_edges)
    if not a.all:
        sys.path.insert(0, str(pathlib.Path(__file__).parent))
        import workbench as WB
        model = WB.load_model(vault)
        keep = {e["key"] for e in WB.necessary_edges(vault, nodes, WB.arrow_pairs(model))
                if model["arrows"]}
        if keep:
            pairs = [(x, y) for x, y in pairs if "::".join(sorted([x["id"], y["id"]])) in keep]

    proj = lib.parent.parent.name
    csv_dir = pathlib.Path(a.csv_dir) if a.csv_dir else None
    if csv_dir:
        csv_dir.mkdir(parents=True, exist_ok=True)

    # CSV 口径：库里全部可判边（cross + self），一张边卡一张表
    written = []
    if csv_dir:
        for na, nb in edge_pairs(lib, by_id):
            d = make_pair(na, nb, items, jrows)
            name = f"{d['a_id']}__{d['b_id']}.csv"
            write_csv(csv_dir / name, d)
            written.append(name)
        keep_csv = set(written)
        for f in csv_dir.glob("*.csv"):
            if f.name not in keep_csv:
                f.unlink()

    if not have_xlsx:
        print("[skip] 没有 openpyxl：只写 CSV"
              + (f"（{len(written)} 张 → {csv_dir}）" if written else "")
              + "；要看 Excel 就换一个装了 openpyxl 的解释器跑")
        return 0

    wb = openpyxl.Workbook()
    idx = wb.active
    idx.title = "索引"
    idx.append(["序号", "构念对", "版本对", "格数", "已判", "S", "L", "N", "C", "表页"])
    grey = PatternFill("solid", fgColor="D9D9D9")
    for n, (na, nb) in enumerate(pairs, 1):
        d = make_pair(na, nb, items, jrows)
        cnt = d["cnt"]
        tag = lambda nid: (nid.split("-")[1] if len(nid.split("-")) > 1 else nid)[:14]
        sh = wb.create_sheet(f"{n:02d} {tag(d['a_id'])}×{tag(d['b_id'])}"[:31])
        sh.cell(row=1, column=1, value=d["title"]).font = Font(bold=True, size=12)
        sh.cell(row=2, column=1, value=LEGEND)
        sh.cell(row=4, column=1, value=f"A：{d['a_id']}").font = Font(bold=True)
        for j in range(1, d["n_b"] + 1):
            c = sh.cell(row=4, column=j + 1, value=f"B{j}")
            c.font = Font(bold=True)
            c.alignment = Alignment(horizontal="center")
        for i, row in enumerate(d["grid"], 1):
            sh.cell(row=5 + i - 1, column=1, value=f"A{i}  {d['ta'].get(i, '')}")
            for j, t in enumerate(row, 1):
                c = sh.cell(row=5 + i - 1, column=j + 1, value=t)
                c.alignment = Alignment(horizontal="center")
                if t.startswith("C"):
                    c.font = Font(bold=True)
                if t.startswith("L"):
                    c.fill = grey
        start = 6 + d["n_a"]
        sh.cell(row=start, column=1, value="B 题项原文").font = Font(bold=True)
        for j in range(1, d["n_b"] + 1):
            sh.cell(row=start + j, column=1, value=f"B{j}")
            sh.cell(row=start + j, column=2, value=d["tb"].get(j, ""))
        sh.column_dimensions["A"].width = 60
        for j in range(1, d["n_b"] + 1):
            sh.column_dimensions[get_column_letter(j + 1)].width = 6
        sh.freeze_panes = "B5"
        idx.append([n, d["codes"], f"{d['a_id']} :: {d['b_id']}", d["n_a"] * d["n_b"], d["judged"],
                    cnt["S"], cnt["L"], cnt["N"], cnt["C"], sh.title])

    for row in idx.iter_rows(min_row=1, max_row=1):
        for c in row:
            c.font = Font(bold=True)
    idx.freeze_panes = "A2"
    for i, w in enumerate((6, 14, 46, 8, 8, 6, 6, 6, 6, 22), 1):
        idx.column_dimensions[get_column_letter(i)].width = w

    out = pathlib.Path(a.out) if a.out else (
        vault / "evidence" / f"{proj}_B_matrix_{dt.date.today()}.xlsx")
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    print(f"[ok] {out}" + (f"｜CSV {len(written)} 张 → {csv_dir}" if csv_dir else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
