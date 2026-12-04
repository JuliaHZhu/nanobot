#!/usr/bin/env python3
"""两轨交付包：B 轨判读库 + A 轨 REF 表 + 报告 + 视图，打成一个 zip。

口径
  B 轨默认全集：所有 non-loop 版本对（cross + self），一张边一张 CSV，空网格也出。
  A 轨按必要边出 REF 表（一条边一张），库外与未填的保留原样。

产出
  projects/<P>/deliverables/<P>_tracks_<日期>/
    00_判读口径.md
    01_report/B_report_<日期>.md
    02_items_by_items/*.csv
    03_excel/<P>_B_matrix_<日期>.xlsx, <P>_B_tables_<日期>.xlsx
    04_judgment_library/judgments.csv, judge/*.csv
    05_views/edges/*.md, nodes/*.md
    06_a_track/00_A轨口径.md, sheets/*.csv, search_logs/*.log.md
    A_track_<日期>.md
    README.md
  projects/<P>/deliverables/<P>_tracks_<日期>.zip

  --track a 只打 A 轨：<P>_A_track_<日期>/ 与同名 zip（口径 + REF 表 + 检索记录 + 逐边状态表）
  --track b 只打 B 轨：<P>_B_track_<日期>/ 与同名 zip

用法
  python3 pack.py --vault <bundle-wiki 路径>
  python3 pack.py --vault ... --date 2026-11-17 --keep-dir --no-views
  python3 pack.py --vault ... --track a
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import pathlib
import shutil
import subprocess
import sys
import zipfile
from collections import Counter

PY = sys.executable or "python3"
HERE = pathlib.Path(__file__).parent
SKILL = HERE.parent

sys.path.insert(0, str(HERE))
import a_sheet as AS  # noqa: E402
from lib import store  # noqa: E402


def run(cmd: list[str]) -> None:
    r = subprocess.run(cmd)
    if r.returncode != 0:
        sys.exit(f"[fail] {' '.join(cmd)}")


def load_edges(lib: pathlib.Path) -> list[dict]:
    p = store.root(lib) / "edges.jsonl"
    if not p.exists():
        sys.exit(f"[fail] 缺 {p}")
    return [json.loads(l) for l in p.open() if l.strip()]


def load_nodes(lib: pathlib.Path) -> dict[str, dict]:
    p = store.root(lib) / "nodes.jsonl"
    return {n["id"]: n for n in (json.loads(l) for l in p.open() if l.strip())}


def model_pairs(lib: pathlib.Path, nodes: dict[str, dict]) -> set[tuple[str, str]]:
    p = lib / "model.json"
    if not p.exists():
        return set()
    arrows = json.loads(p.read_text())["arrows"]
    pairs: set[tuple[str, str]] = set()
    for a in arrows:
        x, y = a.split("-")
        vx = [i for i, n in nodes.items() if n.get("construct_code") == x
              and n.get("status") != "retired"]
        vy = [i for i, n in nodes.items() if n.get("construct_code") == y
              and n.get("status") != "retired"]
        for i in vx:
            for j in vy:
                pairs.add(tuple(sorted((i, j))))
    return pairs


def read_lib(lib: pathlib.Path) -> list[dict]:
    p = store.root(lib) / "judgments.csv"
    if not p.exists():
        sys.exit(f"[fail] 缺 {p}")
    rows = list(csv.DictReader(p.open()))
    sc = store.scope(lib)
    if sc is not None:
        rows = [r for r in rows if r["a"] in sc and r["b"] in sc]
    return rows


def log_filled(p: pathlib.Path) -> bool:
    """检索记录里有没有真填过检索式（库 / 式两格有字即算）。"""
    if not p.exists():
        return False
    for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].isdigit() and (cells[1] or cells[2]):
            return True
    return False


def a_stats(info: dict) -> dict:
    return {
        "edges": len(info),
        "sheets": sum(1 for i in info.values() if i["has_sheet"]),
        "rows": sum(i["rows"] for i in info.values()),
        "tier1": sum(i["tier1"] for i in info.values()),
        "tier2": sum(i["tier2"] for i in info.values()),
        "outside": sum(i["outside"] for i in info.values()),
        "analyzable": sum(i["analyzable"] for i in info.values()),
        "num_gap": sum(i["num_gap"] for i in info.values()),
        "unhooked": sum(len(i["unhooked"]) for i in info.values()),
        "no_citation": sum(i["no_citation"] for i in info.values()),
    }


def write_a_report(out: pathlib.Path, name: str, date: str, info: dict) -> pathlib.Path:
    """逐边状态表：行数 / 档位 / 可入元分析 / 缺数值 / 检索记录是否空模板。"""
    st = a_stats(info)
    lines = [
        f"生成时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')} (UTC+8)",
        "时效等级：30d",
        "重核条件：A 轨补检索 / 版本增删 / 模型箭头变更（重跑 `workbench.py --project <P> pack --track a`）",
        "",
        f"# {name} A 轨状态表 {date}",
        "",
        f"必要边 {st['edges']} 条，有表 {st['sheets']} 条，共 {st['rows']} 行"
        f"（tier1 实测 {st['tier1']} / tier2 间接 {st['tier2']} / 库外 {st['outside']}）",
        f"可入元分析（r 与 N 齐全）{st['analyzable']} 行；判了档但缺数值 {st['num_gap']} 行；"
        f"表里有且在库、没挂边 {st['unhooked']} 行；缺全引 {st['no_citation']} 行",
        "",
        "| 边 | 行 | tier1 | tier2 | 库外 | 可入元分析 | 缺数值 | 检索记录 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for key in sorted(info):
        i = info[key]
        log = i["path"].with_suffix(".log.md")
        state = "无" if not i["has_log"] else ("有" if log_filled(log) else "空模板")
        lines.append(f"| {key[0]} × {key[1]} | {i['rows']} | {i['tier1']} | {i['tier2']} | "
                     f"{i['outside']} | {i['analyzable']} | {i['num_gap']} | {state} |")
    stubs = [f"{k[0]} × {k[1]}" for k, i in sorted(info.items())
             if i["has_log"] and not log_filled(i["path"].with_suffix(".log.md"))]
    if stubs:
        lines += ["", "## 待补", "",
                  f"以下 {len(stubs)} 条边的检索记录仍是空模板，表内行数不代表这一边已重新搜过：", ""]
        lines += [f"- {s}" for s in stubs]
    p = out / f"A_track_{date}.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def write_a_readme(out: pathlib.Path, name: str, date: str, info: dict) -> pathlib.Path:
    st = a_stats(info)
    lines = [
        f"生成时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')} (UTC+8)",
        "时效等级：30d",
        "重核条件：A 轨补检索 / 版本增删 / 模型箭头变更（重跑 `workbench.py --project <P> pack --track a`）",
        "",
        f"# {name} A 轨交付包 {date}",
        "",
        "A 轨只干一件事：同一条模型边挂一张 REF 表，记「这对构念被人测过没有、用什么版本、报了什么数」。",
        "题面是否重复归 B 轨；本包不跑数据、不替人选版本。",
        "",
        "## 关键数字",
        "",
        f"- 必要边 {st['edges']} 条，有表 {st['sheets']} 条",
        f"- REF 行 {st['rows']} 行（tier1 实测 {st['tier1']} / tier2 间接 {st['tier2']} / 库外 {st['outside']}）",
        f"- 可入元分析（r 与 N 齐全）{st['analyzable']} 行；判了档但缺数值 {st['num_gap']} 行",
        f"- 表里有且在库、没挂边 {st['unhooked']} 行；缺全引 {st['no_citation']} 行",
        "",
        "## 目录里是什么",
        "",
        "| 位置 | 是什么 |",
        "|---|---|",
        "| `00_A轨口径.md` | 十五列定义、三档判据、什么不能挂边、与 B 轨怎么配合 |",
        "| `sheets/*.csv` | 一条必要边一张 REF 表，一行一篇文献 |",
        "| `search_logs/*.log.md` | 每条边的检索式、命中数、排除词、逐篇取舍 |",
        f"| `A_track_{date}.md` | 逐边状态表：行数、档位分布、可入元分析、缺数值、检索记录是否空模板 |",
        "",
        "## 三档只看证据形态",
        "",
        "1 = 实测（原文报了 r / β / 相关矩阵）；2 = 间接（有人测过相邻路径，这一对没直接数）；3 = 未查。",
        "文献档次不改变 tier；库外文献只进表、不挂边。",
        "",
    ]
    p = out / "README.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p


def main() -> int:
    ap = argparse.ArgumentParser(description="两轨交付包（全集 zip）")
    ap.add_argument("--vault", required=True, help="bundle-wiki 路径")
    ap.add_argument("--date", default=None, help="覆盖日期，默认今天")
    ap.add_argument("--track", choices=("both", "a", "b"), default="both",
                    help="打哪条轨：both 两轨（默认）/ a 只打 A 轨 / b 只打 B 轨")
    ap.add_argument("--no-views", action="store_true", help="不打包边卡与节点卡")
    ap.add_argument("--keep-dir", action="store_true", help="保留解包后的目录（默认也保留）")
    ap.add_argument("--no-rebuild", action="store_true", help="不重跑 matrix / export / b-report")
    a = ap.parse_args()
    want_a = a.track in ("both", "a")
    want_b = a.track in ("both", "b")
    stem = {"both": "tracks", "a": "A_track", "b": "B_track"}[a.track]

    vault = pathlib.Path(a.vault).resolve()
    lib = vault.parent / "bundle-graph"
    proj = vault.parent.parent
    name = proj.name
    date = a.date or dt.date.today().isoformat()

    if not lib.exists():
        sys.exit(f"[fail] 缺库目录 {lib}")

    # 1 重跑派生物：全集口径（--all-edges）
    if want_b and not a.no_rebuild:
        run([PY, str(HERE / "b_report.py"), "--vault", str(vault), "--all-edges"])
        run([PY, str(HERE / "export.py"), "--vault", str(vault), "--all-edges"])
        run([PY, str(HERE / "matrix_tables.py"), "--vault", str(vault),
             "--all-edges",
             "--out", str(vault / "evidence" / f"{name}_B_matrix_{date}.xlsx"),
             "--csv-dir", str(vault / "matrices")])

    edges = store.active_edges(lib)
    nodes = load_nodes(lib)
    rows = read_lib(lib)
    nonloop = [e for e in edges if e.get("type") in ("cross", "self")]
    pair_keys = {tuple(sorted((e["a"], e["b"]))) for e in nonloop}
    m_pairs = model_pairs(lib, nodes)
    model_path = lib / "model.json"
    model = json.loads(model_path.read_text(encoding="utf-8")) if model_path.exists() else {}

    # 1.5 A 轨 REF 表（必要边；已有的手填内容不覆盖，只补新行）
    if want_a:
        AS.build(vault, sorted(m_pairs))
    a_info = {k: v for k, v in AS.collect(vault).items() if k in m_pairs}

    # 2 建目录
    out = proj / "deliverables" / f"{name}_{stem}_{date}"
    if out.exists():
        shutil.rmtree(out)
    subs = []
    if want_b:
        subs += ["01_report", "02_items_by_items", "03_excel", "04_judgment_library/judge"]
    if want_a:
        subs += ["06_a_track/sheets", "06_a_track/search_logs"]
    for sub in subs:
        (out / sub).mkdir(parents=True)

    if want_b:
        shutil.copy2(SKILL / "references" / "judging-rules.md", out / "00_判读口径.md")

    report = None
    if want_b:
        report = vault / "evidence" / f"B_report_{date}.md"
        if not report.exists():
            cands = sorted((vault / "evidence").glob("B_report_*.md"))
            if not cands:
                sys.exit("[fail] 没有 B_report，先跑 b-report")
            report = cands[-1]
        shutil.copy2(report, out / "01_report" / report.name)

        mtx = sorted((vault / "matrices").glob("*.csv"))
        mtx = [f for f in mtx if tuple(sorted(f.stem.split("__"))) in pair_keys]
        for f in mtx:
            shutil.copy2(f, out / "02_items_by_items" / f.name)

        for f in (vault / "evidence" / f"{name}_B_matrix_{date}.xlsx",
                  vault / "evidence" / f"{name}_B_tables_{date}.xlsx"):
            if f.exists():
                shutil.copy2(f, out / "03_excel" / f.name)

        lp = out / "04_judgment_library" / "judgments.csv"
        with lp.open("w", newline="", encoding="utf-8") as fh:
            cols = ["a", "b", "i", "j", "verdict", "pred", "note", "ts"]
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)
        judged_sheets = [f for f in sorted((vault / "judge").glob("*.csv"))
                         if tuple(sorted(f.stem.split("__"))) in pair_keys]
        for f in judged_sheets:
            shutil.copy2(f, out / "04_judgment_library" / "judge" / f.name)
    else:
        mtx = []
        judged_sheets = []

    a_sheets: list[pathlib.Path] = []
    if want_a:
        shutil.copy2(SKILL / "references" / "a-track-rules.md", out / "06_a_track" / "00_A轨口径.md")
        a_sheets = [f for f in sorted((vault / "evidence" / "a_sheets").glob("*.csv"))
                    if tuple(sorted(f.stem.split("__"))) in m_pairs]
        for f in a_sheets:
            shutil.copy2(f, out / "06_a_track" / "sheets" / f.name)
        for f in sorted((vault / "evidence" / "a_sheets").glob("*.log.md")):
            key = tuple(sorted(f.name[:-len(".log.md")].split("__")))
            if key in m_pairs:
                shutil.copy2(f, out / "06_a_track" / "search_logs" / f.name)
        write_a_report(out, name, date, a_info)

    n_edge_cards = n_node_cards = 0
    if want_b and not a.no_views:
        for d in ("edges", "nodes"):
            (out / "05_views" / d).mkdir(parents=True)
            for f in sorted((vault / d).glob("*.md")):
                shutil.copy2(f, out / "05_views" / d / f.name)
        if (out / "05_views/edges").exists():
            n_edge_cards = len(list((out / "05_views/edges").glob("*.md")))
        n_node_cards = len(list((out / "05_views/nodes").glob("*.md")))

    # 3 统计
    vc = Counter(r["verdict"].strip().lower() for r in rows if r["verdict"].strip())
    pc = Counter(r["pred"].strip() for r in rows if (r.get("pred") or "").strip())
    notes = sum(1 for r in rows if (r.get("note") or "").strip())
    key = lambda r: tuple(sorted((r["a"], r["b"])))
    m_rows = [r for r in rows if key(r) in m_pairs]
    judged_edges = {key(r) for r in rows}
    pair_ids = {tuple(sorted((e["a"], e["b"]))) for e in nonloop}

    mods = model.get("moderators") or []
    a_rows = sum(i["rows"] for i in a_info.values())
    a_t1 = sum(i["tier1"] for i in a_info.values())
    a_t2 = sum(i["tier2"] for i in a_info.values())
    a_out = sum(i["outside"] for i in a_info.values())
    a_line = (f"- A 轨 REF 表：{len(a_sheets)}/{len(m_pairs)} 条必要边有表，共 {a_rows} 行 "
              f"（tier1 {a_t1} / tier2 {a_t2} / 库外 {a_out} 行）")
    mod_line = []
    if mods:
        by_code = {}
        for n in nodes.values():
            if n.get("status") in ("retired", "dropped"):
                continue
            by_code.setdefault((n.get("construct_code") or "").upper(), []).append(n)
        tp = tj = 0
        for m in mods:
            var = str(m.get("variable") or "").strip().upper()
            ends = [x.strip().upper() for x in str(m.get("path") or "").replace("→", "-").split("-") if x.strip()]
            for nv in by_code.get(var, []):
                for code in ends:
                    for nn in by_code.get(code, []):
                        if nn["id"] == nv["id"]:
                            continue
                        tp += int(nv.get("n_items") or 0) * int(nn.get("n_items") or 0)
                        tj += sum(1 for r in rows if {r["a"], r["b"]} == {nv["id"], nn["id"]})
        if tp:
            mod_line = [f"- 调节位（W×X / W×Y）：{len(mods)} 条调节 / {tp:,} 格，已判 {tj:,} 格"]

    # 4 README
    lines = [] if not want_b else [
        f"生成时间：{dt.datetime.now().strftime('%Y-%m-%d %H:%M')} (UTC+8)",
        "时效等级：30d",
        "重核条件：判读库更新 / 版本增删 / 模型箭头变更（重跑 `workbench.py --project <P> pack`）",
        "",
        f"# {name} 两轨交付包",
        "",
        "B 轨 = 只读题面，逐题判「两捆题是不是在问同一件事」并给方向预期，不看文献、不看数据。",
        "A 轨 = 同一条边挂一张 REF 表，记「这对构念被人测过没有、用什么版本、报了什么数」。",
        "一个 edge = 两个构念版本的配对：B 轨一张题×题表，A 轨一张文献表。",
        "",
        "## 关键数字",
        "",
        f"- 全集边：{len(nonloop)} 条 non-loop 版本对（cross {sum(1 for e in nonloop if e.get('type')=='cross')} / self {sum(1 for e in nonloop if e.get('type')=='self')}），题×题 CSV {len(mtx)} 张",
        f"- 必要边（模型箭头展开）：{len(m_pairs)} 对，其中已判 {len({p for p in m_pairs if p in judged_edges})} 对",
        f"- 判读库：{len(rows)} 格有判读，verdict = none {vc.get('none',0)} / link {vc.get('link',0)} / same {vc.get('same',0)} / conflict {vc.get('conflict',0)}",
        f"- 带方向预期（pred）：{sum(pc.values())} 格（{'、'.join(f'{k} {v}' for k, v in sorted(pc.items())) or '无'}）；带判据说明（note）：{notes} 格",
        f"- 有判读的边 {len(judged_edges & pair_ids)} 条，其余 {len(pair_ids - judged_edges)} 条为空网格（表头齐、格内空）",
        *mod_line,
        a_line,
        "",
        "## 目录里是什么",
        "",
        "| 位置 | 是什么 | 怎么用 |",
        "|---|---|---|",
        "| `00_判读口径.md` | 打分法全文：判读三问、link 必须共享同一动作、跨层主语一律 none、verdict 与 pred 互不推导、验证方式、必要边与全集边的口径 | 要复用或给合作者看方法，读这份 |",
        f"| `01_report/{report.name}` | 九节分析报告：结论编号在前，含 same 撞车 / 全 link 边 / 高撞车率 / 层级混题 / 必盯格 | 先看这份 |",
        f"| `02_items_by_items/*.csv` | {len(mtx)} 张题×题矩阵，全集口径（含未判的空网格）。每张顶部「行键 / 列键」表给出 A1=题号=维度=原文，下方矩阵格内是 `字母+预测分` | 想核某一格怎么判的，查这里 |",
        "| `03_excel/*_matrix*` | 同批矩阵的 Excel 版，一格一 sheet | 需要配色或给导师看时用 |",
        "| `03_excel/*_tables*` | 长表版：逐格一行（行题、列题、verdict、pred、note），另有汇总与必盯格页 | 要排序、过滤、数格子时用 |",
        "| `04_judgment_library/judgments.csv` | 判读库唯一真相源，一格一行：pair / 行题 / 列题 / verdict / pred / note / 时间 | 一切图表都由它重算 |",
        f"| `04_judgment_library/judge/*.csv` | {len(judged_sheets)} 张按边导出的判读底表（只有真判过的边） | 按边回看判读过程 |",
        f"| `05_views/edges/*.md` | {n_edge_cards} 张边卡：两版本、前提条件、语义、行列对应哪些题、verdict 分布 | 快速看某条边状态 |",
        f"| `05_views/nodes/*.md` | {n_node_cards} 张节点卡：构念 / 版本 / 题数 / 逐题原文 | 查题面原文 |",
        "| `06_a_track/00_A轨口径.md` | A 轨方法：十列、三档、什么不能挂边、与 B 轨怎么配合 | 填表前读这份 |",
        f"| `06_a_track/sheets/*.csv` | {len(a_sheets)} 张 REF 表，一条必要边一张（列齐、行可空） | 查某条边被人测过没有 |",
        f"| `A_track_{date}.md` | 逐边 A 轨状态表：行数、档位分布、可入元分析、缺数值、检索记录是否空模板 | 一眼看哪条边证据最薄 |",
        "",
        "## 读表前先记住三条",
        "",
        "1. `verdict` 与 `pred` 互不推导：`none + +2` 很常见（题面不重复，但机制落在这两题上）。",
        "2. 全集 CSV 张数 ≠ 判过的边数：没判过的边照样出表，格内为空。",
        "3. 矩阵格 `L+1` = verdict link、pred +1；只有字母 = 未给预期；空格 = 未判。",
        "",
        "## 唯验证方式",
        "",
        "预调研 N=100 出题级相关矩阵回核：`pred` ≥ +2 的格，实测相关应系统性高于 `pred` = 0 的格。不成立说明机制句写错，改判读而不是改数据。",
        "",
    ]
    if want_b:
        (out / "README.md").write_text("\n".join(lines), encoding="utf-8")
    else:
        write_a_readme(out, name, date, a_info)

    # 5 打包
    zpath = proj / "deliverables" / f"{name}_{stem}_{date}.zip"
    if zpath.exists():
        zpath.unlink()
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(out.parent))

    print(f"[ok] {a.track} / {len(nonloop)} 条边 / {len(rows)} 格 / B 表 {len(mtx)} 张 / "
          f"A 轨 {len(a_sheets)} 张表 {a_rows} 行 → {zpath} ({zpath.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
