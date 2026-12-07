#!/usr/bin/env python3
"""捆捆关系图 wiki 渲染器（v2.0）。

分层：库 = projects/<P>/measurement/bundle-graph；视图 = bundle-wiki。
本脚本只读库、只写视图——vault 整目录可删可重生。

- 库：nodes.jsonl / edges.jsonl / judgments.csv / model.json / spec.json
- 视图：nodes/ edges/ judge/ studies/ matrices/ manifest.yaml home.md brief.md

用法：
  python3 render.py --project <P>     # 从库重建整个 vault
  python3 render.py --project <P> --check
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import combinations
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).parent))
import judgments as JB  # noqa: E402
from lib import profile, store  # noqa: E402

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/"bg-library"))


KB = _bee_kb()
ITEMS_REG = KB / "sources/scales/registry/items.json"
SOURCES_REG = KB / "sources/registry/sources.json"

TIER_LABEL = {1: "实测", 2: "间接", "3a": "空壳", "3b": "待逐格", "3c": "已完成"}


# ---------- 注册表 ----------
def load_items() -> dict[str, list[dict]]:
    by_version = defaultdict(list)
    for it in json.loads(ITEMS_REG.read_text()):
        by_version[it.get("scale_version_id") or it.get("version_id") or ""].append(it)
    return by_version


def count_items(lib: Path) -> int:
    f = store.root(lib) / "items.jsonl"
    if not f.exists():
        return 0
    return sum(1 for l in f.read_text(encoding="utf-8").splitlines() if l.strip())


def load_sources() -> dict[str, dict]:
    return {r["cite_key"]: r for r in json.loads(SOURCES_REG.read_text())}


def full_citation(rec: dict) -> str:
    cit = rec.get("citation") or {}
    if cit.get("full"):
        return cit["full"]
    parts = [f"{cit.get('authors','?')} ({cit.get('year','?')}).", f"{cit.get('title','?')}."]
    if cit.get("journal"):
        parts.append(f"{cit['journal']}" + (f", {cit['volume']}" if cit.get("volume") else "") + (f"({cit['issue']})" if cit.get("issue") else "") + (f", {cit['pages']}" if cit.get("pages") else "") + ".")
    if rec.get("doi"):
        parts.append(f"https://doi.org/{rec['doi']}")
    return " ".join(parts)


# ---------- 卡读写 ----------
def read_card(p: Path) -> dict:
    t = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", t, re.S)
    if not m:
        return {}
    fm = yaml.safe_load(m.group(1)) or {}
    fm["_body"] = m.group(2)
    return fm


def write_card(p: Path, fm: dict, body: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    front = yaml.safe_dump(fm, allow_unicode=True, sort_keys=False, width=100)
    p.write_text(f"---\n{front}---\n\n{body.rstrip()}\n", encoding="utf-8")


# ---------- 引导：旧 bundle-graph -> 节点 ----------
P = profile.load()
CODE_OF = P["code_of"]          # 量表版本 id -> (构念码, 作者年份, construct_id)
DROPS = P["drops"]              # 执行版删掉的题（作者自标淘汰 / 模块可选）
REVERSE = P["reverse"]          # 删题后表内序号需要反计分的题
NAME = P["name"]                # 构念码 -> 中英对照名


def items_of(by_version: dict, vid: str, node: dict) -> list[dict]:
    """该版本在该节点下真正入卷的题：版本题面减去节点声明的 dropped_items。"""
    items = by_version.get(vid, [])
    drops = set((node or {}).get("dropped_items") or [])
    return [it for it in items if it.get("item_id") not in drops]


def bootstrap_nodes(boot: Path, items_by_version) -> list[dict]:
    nodes = []
    for line in (boot / "nodes.jsonl").read_text().splitlines():
        if not line.strip():
            continue
        n = json.loads(line)
        vid = n["version"]
        code, authoryear, cid = CODE_OF.get(vid, (n["id"].upper(), "", ""))
        items = items_by_version.get(vid, [])
        drops = DROPS.get(vid, [])
        n_items = len(items) - len(drops) or int(n.get("items") or 0)
        nodes.append(
            {
                "id": f"{code}-{authoryear}-{n_items}",
                "construct": NAME.get(code, n["construct"]),
                "construct_code": code,
                "construct_id": cid,
                "source": n["source"],
                "cite_key": n.get("cite_key", ""),
                "scale_version_id": vid,
                "n_items": n_items,
                "level": "organization",
                "status": n.get("status", "in_use"),
                "dropped_items": [f"{vid}-i{k:02d}" for k in drops],
                "reverse_items": REVERSE.get(vid, []),
                "reliability": "",
                "note": n.get("note", ""),
            }
        )
    # 额外派生节点（例如某个量表另有加长版）：由 profile 声明，代码不写死
    boot_nodes = [json.loads(l) for l in (boot / "nodes.jsonl").read_text().splitlines() if l.strip()]
    for extra in P.get("bootstrap_extra_nodes") or []:
        req = extra.get("requires_boot_items") or {}
        ok = True
        for code, need in req.items():
            have = next((int(n.get("items") or 0) for n in boot_nodes if n.get("construct") == code), 0)
            if have < int(need):
                ok = False
        if ok:
            nodes.append({k: v for k, v in extra.items() if k != "requires_boot_items"})
    return nodes


# ---------- 节点卡 ----------
def render_node(n: dict, items: list[dict], sources: dict) -> str:
    rows = ["| # | 原# | 题项（verbatim） | 页 | 方向 |", "|---|---|---|---|---|"]
    rev = set(n.get("reverse_items") or [])
    drops = set(n.get("dropped_items") or [])
    seq = 0
    for orig, it in enumerate(items, 1):
        if it.get("item_id") in drops:
            continue
        seq += 1
        page = (it.get("source") or {}).get("anchor", {}).get("page", "")
        flag = "反向" if seq in rev else "正"
        txt = it["text"].replace("|", "\\|")
        rows.append(f"| {seq} | {orig} | {txt} | {page} | {flag} |")
    if drops:
        rows += ["", "**未收题**：" + "、".join(sorted(drops))]
    src = sources.get(n.get("cite_key", ""), {})
    lines = [
        f"# {n['id']} · {n['construct']}",
        "",
        f"**出处**：{n['source']}",
    ]
    if n.get("cite_key"):
        lines.append(f"**cite-key**：`{n['cite_key']}`")
    if src:
        lines.append(f"**full citation**：{full_citation(src)}")
        if src.get("doi"):
            lines.append(f"**DOI**：{src['doi']}")
    lines += [
        f"**层级**：{n.get('level','')}｜**题数**：{n['n_items']}｜**状态**：{n.get('status','')}",
        "",
        "## 题项",
        "",
        *rows,
        "",
        "## 备注",
        "",
        n.get("note", "") or "_无_",
        "",
        "## 相连的边",
        "",
        "```dataview",
        'TABLE tier, dir, type FROM "edges"',
        f'WHERE a = "{n["id"]}" OR b = "{n["id"]}"',
        "SORT tier ASC",
        "```",
        "",
        "_本卡由脚本生成；题项来自 `sources/scales/registry/items.json`，判读字段可手改，重跑不覆盖。_",
    ]
    return "\n".join(lines)


# ---------- 骨架 ----------
def skeleton(nodes: list[dict]) -> list[dict]:
    edges = []
    for a, b in combinations(sorted(n["id"] for n in nodes), 2):
        ca, cb = a.split("-")[0], b.split("-")[0]
        edges.append({"key": f"{a}::{b}", "a": a, "b": b, "type": "self" if ca == cb else "cross"})
    for n in sorted(nodes, key=lambda x: x["id"]):
        edges.append({"key": f"{n['id']}::{n['id']}", "a": n["id"], "b": n["id"], "type": "loop"})
    return edges


# ---------- 旧边证据迁移 ----------
LEVEL_TO_TIER = {"E1": 1, "E2": 2, "GAP": "3a", "UNVERIFIED": "3a"}

# 已知系数（只写能回原文报告值的；N 不确定就留 null）
ENRICH = P["enrich"]  # 已知系数：边 key -> 证据列表（只写能回原文报告值的）


def migrate_edges(boot: Path, nodes: list[dict]) -> dict[str, dict]:
    """构念层边 -> 版本层边。仅当两端都是 in_use version 才继承证据；alternate 一律 3a 空壳。"""
    in_use = defaultdict(list)
    for n in nodes:
        in_use[n["construct_code"]].append(n["id"])
    out = {}
    boot_edges = [json.loads(l) for l in (boot / "edges.jsonl").read_text().splitlines() if l.strip()]
    grids = defaultdict(dict)
    for f in sorted((boot / "grids").glob("*.csv")):
        rows = list(csv.DictReader(f.open()))
        judged = Counter((r.get("relation") or "").strip() for r in rows)
        grids[f.stem] = {"n": len(rows), "judged": sum(v for k, v in judged.items() if k), "counts": dict(judged)}
    for e in boot_edges:
        a, b = e["a"], e["b"]
        ids = sorted([in_use[a][0], in_use[b][0]])
        key = f"{ids[0]}::{ids[1]}"
        lvl = (e.get("level") or "").strip()
        g = grids.get(f"{a}-{b}") or grids.get(f"{b}-{a}") or {}
        tier = LEVEL_TO_TIER.get(lvl, "3b")
        if g.get("n") and g.get("judged") == g.get("n"):
            tier = "3c"  # 逐格核完即 3c，与来源等级无关
        rec = {
            "tier": tier,
            "dir": "?" if not e.get("evidence") and tier == "3a" else ("+" if lvl in ("E1", "E2") else "⊥"),
            "evidence": [],
            "note": (e.get("note") or "").strip(),
            "predicted_null": None,
            "semantic": None,
        }
        if lvl in ("E1", "E2", "E3", "GAP") and g.get("judged") == g.get("n") and g.get("n"):
            cnt = {k: v for k, v in g["counts"].items() if k}
            mean = round((cnt.get("link", 0) * 1 + cnt.get("same", 0) * 2) / g["n"], 4)
            rec["semantic"] = {
                "cells": g["n"],
                "judged": cnt,
                "mean": mean,
                "peak": max([2 if k == "same" else 1 for k in cnt] or [0]),
                "hot_zone": "",
                "conclusion": (e.get("note") or "").strip(),
            }
        for ck in e.get("cite_keys") or []:
            rec["evidence"].append({"study": ck, "r": None, "N": None, "位置": "见 note"})
        if key in ENRICH:
            rec["evidence"] = ENRICH[key]
        out[key] = rec
    return out


def render_matrix(name: str, rows: list[dict], a_lbl: str, b_lbl: str) -> str:
    cells = defaultdict(dict)
    bs = []
    for r in rows:
        ac, bc = r["a_code"], r["b_code"]
        if bc not in bs:
            bs.append(bc)
        cells[ac][bc] = (r.get("relation") or "").strip() or "·"
    head = "| " + a_lbl + " | " + " | ".join(bs) + " |"
    sep = "|---" * (len(bs) + 1) + "|"
    lines = [f"# {name} 题对矩阵", "", head, sep]
    for ac in cells:
        lines.append(f"| {ac} | " + " | ".join(cells[ac].get(b, "·") for b in bs) + " |")
    cnt = Counter((r.get("relation") or "").strip() for r in rows)
    lines += [
        "",
        "## 统计",
        "",
        f"- 格数：{len(rows)}｜已判：{sum(v for k, v in cnt.items() if k)}",
        f"- 计数：{dict((k, v) for k, v in cnt.items() if k)}",
        "",
        "_0 = 无关｜1 = 部分重叠｜2 = 实质重叠。本表由脚本从 grids CSV 生成。_",
    ]
    return "\n".join(lines)


# ---------- manifest / home ----------
def render_moderators(nodes: list[dict], model: dict, jrows: dict) -> str:
    """调节位卡：W 挂在哪条边、要对哪两端负责、查了几格、撞了多少。"""
    mods = model.get("moderators") or []
    if not mods:
        return ""
    by_code = defaultdict(list)
    for n in nodes:
        by_code[n.get("construct_code")].append(n)

    out = ["# 调节位", "",
           "调节变量不承载作用流，只改单条箭头的斜率——所以它不沿链传导，只对被调节路径的两端负责。",
           "判读目的：W 的题捆与 X / Y 两端题捆是否语义重叠到会污染交互项。与主边判「是否同问一件事」共用 verdict 四档，但结论解释不同。",
           ""]
    for m in mods:
        path = str(m.get("path") or "").replace("→", "-")
        var = str(m.get("variable") or "").strip()
        hyp = m.get("hypothesis") or "-"
        parts = [x.strip() for x in path.split("-") if x.strip()]
        out += [f"## {var} 调节 {parts[0] if parts else '?'} → {parts[-1] if parts else '?'}（{hyp}）", ""]
        rows = []
        tot_planned = tot_judged = tot_link = tot_same = 0
        for code in parts:
            for nv in by_code.get(var, []):
                for nn in by_code.get(code, []):
                    if nn["id"] == nv["id"]:
                        continue
                    planned = int(nv.get("n_items") or 0) * int(nn.get("n_items") or 0)
                    mine = JB.for_edge(jrows, nv["id"], nn["id"])
                    c = Counter((v.get("verdict") or "") for v in mine.values())
                    rows.append((f"{nv['id']} × {nn['id']}", planned, len(mine),
                                 c.get("link", 0), c.get("same", 0), c.get("none", 0), c.get("conflict", 0)))
                    tot_planned += planned
                    tot_judged += len(mine)
                    tot_link += c.get("link", 0)
                    tot_same += c.get("same", 0)
        if not rows:
            out += [f"_调节变量 {var} 或两端构念在库中尚无节点，无法建格。_", ""]
            continue
        out += ["| 版本对 | 计划格 | 已判 | link | same | none | conflict |",
                "|---|---|---|---|---|---|---|"]
        for r in rows:
            out.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]} | {r[6]} |")
        out += ["", f"合计 {tot_planned} 格，已判 {tot_judged} 格；link {tot_link} / same {tot_same}。"]
        if tot_same:
            out.append(f"same {tot_same} 格意味着题面已在问同一件事，交互项写出来会和主效应混作一测。")
        if tot_judged < tot_planned:
            out.append(f"尚缺 {tot_planned - tot_judged} 格未判。")
        out.append("")
    return "\n".join(out)


def render_manifest(nodes, edges, stats) -> str:
    doc = {
        "schema": "bundle-wiki/v1.0",
        "generated": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "note": "本文件为生成物：骨架由 nodes 清单算出，判读字段以边卡为准。禁止手工建边。",
        "counts": stats,
        "nodes": [{k: n[k] for k in ("id", "construct", "construct_code", "source", "n_items", "level", "status")} for n in sorted(nodes, key=lambda x: x["id"])],
        "edges": [{"key": e["key"], "type": e["type"], "tier": e.get("tier", "3a")} for e in sorted(edges, key=lambda x: x["key"])],
    }
    return yaml.safe_dump(doc, allow_unicode=True, sort_keys=False, width=120)


HOME = """# 捆捆关系图 wiki

变量 = 捆，关系 = 捆 × 捆。存储最细粒度（量表 version 对），构念层只是查询。

## 入口

- [[manifest.yaml|全量边骨架]]（生成物）
- 卡只有两种：`nodes/` 量表卡（节点）｜`edges/` 边卡（边）
- 边卡末尾挂该对的题×题表 `matrices/<A>__<B>.csv`；研究证据见 `evidence/studies.md`（索引，非卡）
- `templates/` 两种卡模板

## 常用查询（需 Dataview 插件）

```dataview
TABLE tier, type, dir FROM "edges" WHERE tier = 3c SORT key ASC
```

```dataview
TABLE tier, dir FROM "edges" WHERE type = "self" SORT key ASC
```

```dataview
TABLE rows.length AS "边数" FROM "nodes" SORT construct_code ASC
```

```dataview
TABLE tier, dir FROM "edges" WHERE (a = "<节点ID>" OR b = "<节点ID>") SORT tier ASC
```

## 规范

- 键 `{小ID}::{大ID}`，字典序，无向；自环 `A::A`
- tier：1 实测 / 2 间接 / 3a 空壳（预测 ≤1 格有分）/ 3b 待逐格 / 3c 已完成
- 3b 产出写进边卡 `semantic`；热点集中区记入 `loop` 卡与 discussion
"""


def render_judge_matrix(jrows, na, nb, csv_exists: bool = True,
                        ia: list | None = None, ib: list | None = None) -> list[str]:
    """边卡只连到题×题表（CSV），不把矩阵嵌进卡片正文；但行列对应哪些题要写在这里。"""
    ABBR = {"same": "S", "link": "L", "none": "N", "conflict": "C"}
    a_id, b_id = na["id"], nb["id"]
    n_a = int(na.get("n_items") or 0)
    n_b = int(nb.get("n_items") or 0)
    codes_a = [(it.get("code") or f"{na.get('construct_code')}{i}") for i, it in enumerate(ia or [], 1)]
    codes_b = [(it.get("code") or f"{nb.get('construct_code')}{j}") for j, it in enumerate(ib or [], 1)]
    rows_a = "、".join(f"A{i} {c}" for i, c in enumerate(codes_a, 1)) or f"A1–A{n_a}"
    rows_b = "、".join(f"B{j} {c}" for j, c in enumerate(codes_b, 1)) or f"B1–B{n_b}"
    cnt = Counter()
    for i in range(1, n_a + 1):
        for j in range(1, n_b + 1):
            r = jrows.get((a_id, b_id, i, j)) or jrows.get((b_id, a_id, j, i)) or {}
            v = ABBR.get((r.get("verdict") or "").strip().lower())
            if v:
                cnt[v] += 1
    judged = sum(cnt.values())
    link = (f"- 表：[`{a_id}__{b_id}.csv`](../matrices/{a_id}__{b_id}.csv)" if csv_exists
            else "- 表：未生成（跑 `workbench.py --project <P> build` 重出）")
    return [
        "## 题×题表",
        "",
        link,
        f"- 规模：{n_a} × {n_b} = {n_a * n_b} 格｜已判 {judged}｜"
        f"S {cnt['S']} / L {cnt['L']} / N {cnt['N']} / C {cnt['C']}",
        f"- 行（{a_id} 的 {n_a} 题）：{rows_a}",
        f"- 列（{b_id} 的 {n_b} 题）：{rows_b}",
        "- 格内：字母 = verdict（S=same L=link N=none C=conflict，判两题是否在问同一件事）；"
        "字母后数字 = 我给的预测分 +2/+1/0/−1/−2；只有字母 = 未给预测分；空格 = 未判",
        "- 题面与维度：CSV 顶部『行键 / 列键』两表逐题给出",
        "- 生成：`workbench.py --project <P> matrix`（重跑覆盖，不手改）",
        "- 逐格理由：[`judge/" + f"{a_id}__{b_id}.csv`](../judge/{a_id}__{b_id}.csv)",
    ]


def prune_views(vault, nodes: list[dict], edges: list[dict]) -> list[str]:
    """删孤儿视图：退役版本对、已不在库里的版本对、以及构念层的非题对文件。

    视图全部是派生物，删了重跑即再生；库（nodes / items / edges / judgments）不动。
    """
    keep_nodes = {n["id"] for n in nodes if store.is_active(n)}
    keep_edges = set()
    for e in edges:
        stem = e["key"].replace("::", "__")
        keep_edges.add(stem)
        keep_edges.add("__".join(reversed(stem.split("__"))))  # 方向不敏感
    removed = []
    for sub, suffix in (("edges", ".md"), ("judge", ".csv"), ("matrices", ".csv")):
        d = vault / sub
        if not d.is_dir():
            continue
        for f in d.iterdir():
            if f.is_dir():
                continue
            if f.suffix != suffix or f.stem not in keep_edges:
                f.unlink()
                removed.append(f"{sub}/{f.name}")
    nd = vault / "nodes"
    if nd.is_dir():
        for f in nd.iterdir():
            if f.is_file() and f.stem not in keep_nodes:
                f.unlink()
                removed.append(f"nodes/{f.name}")
    return removed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", help="项目名或 measurement 目录")
    ap.add_argument("--vault", help="兼容旧用法：直接给 vault 路径")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    target = args.project or args.vault
    if not target:
        print("需要 --project（或 --vault 兼容）", file=sys.stderr)
        return 2

    lib, vault = store.resolve(target)
    items_by_version = load_items()
    sources = load_sources()

    # 1) 节点：从库读（vault 只是视图，整目录可删重生）
    nodes = store.load_nodes(lib)
    if not nodes:
        print(f"库里没有节点：{lib / 'nodes.jsonl'}（先跑 import）", file=sys.stderr)
        return 2
    ndir = vault / "nodes"
    ndir.mkdir(parents=True, exist_ok=True)
    for n in nodes:
        if not store.is_active(n):
            continue
        write_card(
            ndir / f"{n['id']}.md", n,
            render_node(n, items_by_version.get(n.get("scale_version_id") or "", []), sources),
        )

    # 2) 边：从库读。库里就是版本级，tier / evidence / semantic 都在库里。
    #    retired / dropped 版本不进视图（库仍保留，作追溯）。
    edges = store.active_edges(lib)
    jrows = JB.load(lib)
    by_nid = {n["id"]: n for n in nodes}

    # 模型箭头：只在库的 model.json 里定义，卡片上标出该版本对承的是哪条假设
    model = store.load_model(lib)
    arrow_h = {}
    for k, h in (model.get("arrows") or {}).items():
        parts = [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]
        if len(parts) == 2:
            arrow_h[tuple(sorted(parts))] = h

    def _code(nid: str) -> str:
        return (by_nid.get(nid) or {}).get("construct_code") or nid.split("-")[0]

    edir = vault / "edges"
    edir.mkdir(parents=True, exist_ok=True)
    for e in edges:
        p = edir / f"{e['key'].replace('::', '__')}.md"
        na, nb = by_nid.get(e["a"]), by_nid.get(e["b"])
        ncells = int((na or {}).get("n_items") or 0) * int((nb or {}).get("n_items") or 0)
        jsum = JB.summary(jrows, e["a"], e["b"], ncells or None) if e["a"] != e["b"] else None
        old_sem = e.get("semantic") if isinstance(e.get("semantic"), dict) else {}
        tier = e.get("tier") or "3a"
        if jsum:
            sem = {
                "cells": jsum["cells"],
                "judged": jsum["judged"],
                "mean": jsum["mean"],
                "peak": old_sem.get("peak"),
                "hot_zone": old_sem.get("hot_zone", ""),
                "conclusion": old_sem.get("conclusion") or jsum["conclusion"],
            }
        else:
            sem = old_sem or None
        card = {
            "key": e["key"],
            "a": e["a"],
            "b": e["b"],
            "type": e["type"],
            "tier": tier,
            "dir": e.get("dir", "?"),
            "predicted_null": e.get("predicted_null"),
            "evidence": e.get("evidence") or [],
            "semantic": sem,
            "model": arrow_h.get(tuple(sorted([_code(e["a"]), _code(e["b"])]))) if e["type"] == "cross" else None,
            "note": e.get("note", ""),
        }
        asheet = vault / "evidence" / "a_sheets" / f"{e['key'].replace('::', '__')}.csv"
        n_a = 0
        if asheet.exists():
            with asheet.open(encoding="utf-8") as fh:
                n_a = sum(1 for _ in csv.DictReader(fh))
        body = [
            f"# {e['key']}",
            "",
            f"- 类型：{e['type']}｜证据档：{card['tier']}｜方向：{card['dir']}",
            f"- 模型箭头：{card['model'] or '—（非模型必需边）'}",
            (f"- A 轨 REF 表：{n_a} 行（`evidence/a_sheets/{asheet.name}`）" if n_a
             else ("- A 轨 REF 表：空表（`evidence/a_sheets/%s`）" % asheet.name if asheet.exists()
                   else "- A 轨 REF 表：未出表")),
            "",
            "## 语义判读",
            "",
        ]
        sem = card.get("semantic")
        if sem:
            jj = sem.get("judged") if isinstance(sem.get("judged"), dict) else {}
            ab = {"same": "S", "link": "L", "none": "N", "conflict": "C"}
            tally = " / ".join(f"{ab[k]} {jj.get(k, 0)}" for k in ab)
            body.append(f"- 格数 {sem.get('cells')}｜已判 {sum(jj.values())}｜{tally}")
            if sem.get("hot_zone"):
                body.append(f"- 热点区：{sem.get('hot_zone')}")
            body.append(f"- 结论：{sem.get('conclusion') or '—'}")
        else:
            body += ["_未核。3b 逐格核完后把 cells / judged / mean / hot_zone / conclusion 写进 frontmatter。_"]
        body += ["", "## 备注", "", (card.get("note") or "").lstrip("｜| ") or "_无_"]
        if sem and (sem.get("conclusion") or "") == (card.get("note") or ""):
            body = body[: body.index("## 备注")]  # 结论与备注重复时不重复
        if e["type"] in ("cross", "self") and na and nb:
            csv_path = vault / "matrices" / f"{e['key'].replace('::', '__')}.csv"
            body += [""] + render_judge_matrix(
                jrows, na, nb, csv_exists=csv_path.exists(),
                ia=items_of(items_by_version, na.get("scale_version_id") or na["id"], na),
                ib=items_of(items_by_version, nb.get("scale_version_id") or nb["id"], nb),
            )
        write_card(p, card, "\n".join(body))
        if e["a"] != e["b"] and jsum:
            na, nb = by_nid.get(e["a"]) or {}, by_nid.get(e["b"]) or {}
            mine = JB.for_edge(jrows, e["a"], e["b"])
            first = next(iter(mine), None)
            # 工作表方向跟随库里实际存的 a/b，否则 seed 回收时会出现同一格正反两行
            ea, eb = (first[0], first[1]) if first else (e["a"], e["b"])
            ia = items_of(
                items_by_version,
                (by_nid.get(ea) or {}).get("scale_version_id"),
                by_nid.get(ea) or {},
            )
            ib = items_of(
                items_by_version,
                (by_nid.get(eb) or {}).get("scale_version_id"),
                by_nid.get(eb) or {},
            )
            if ia and ib:
                JB.write_sheet(
                    vault / "judge" / f"{e['key'].replace('::', '__')}.csv",
                    ea, eb, ia, ib, mine,
                )
            elif mine:
                # 题面不在 items.json（如 alternate 版本未录题）：仍按库里的格出表，题面留空
                sheet = vault / "judge" / f"{e['key'].replace('::', '__')}.csv"
                sheet.parent.mkdir(parents=True, exist_ok=True)
                with sheet.open("w", encoding="utf-8", newline="") as fh:
                    w = csv.writer(fh)
                    w.writerow(JB.SHEET_HEADER)
                    for (ka, kb, ki, kj) in sorted(mine):
                        v = mine[(ka, kb, ki, kj)]
                        w.writerow([ka, kb, f"{ki}×{kj}", ki, kj,
                                    "", "", "", "", "",
                                    v.get("verdict", ""), v.get("note", "")])

    # 3) 证据索引（不是卡：卡只有节点卡与边卡两种）
    pairs_by_key = defaultdict(list)
    for e in edges:
        for ev in e.get("evidence") or []:
            ck = ev.get("study") if isinstance(ev, dict) else ev
            if ck:
                pairs_by_key[ck].append(e["key"])
    pend = vault / "evidence" / "pending_sources.json"
    pending = json.loads(pend.read_text()) if pend.exists() else {}
    rows = []
    for ck, pairs in sorted(pairs_by_key.items()):
        if ck in sources:
            rec, outside = sources[ck], False
        elif ck in pending:
            rec, outside = dict(pending[ck]), True
        else:
            continue
        cit = rec.get("citation") or {}
        full = cit.get("full") if isinstance(cit, dict) else str(cit)
        full = html.unescape(full or "")
        links = ", ".join(f"[[{p}]]" for p in sorted(set(pairs)))
        rows.append(f"| `{ck}` | {full or '—'} | {rec.get('doi') or '无'} | "
                    f"{'库外待入库' if outside else '在库'} | {len(set(pairs))} | {links} |")
    idx = ["# 研究证据索引", "",
           "边卡 frontmatter 的 `evidence[]` 是本表的源；本页只是索引，不是卡。", "",
           "| cite-key | 完整题录 | DOI | 状态 | 测过的边数 | 边 |",
           "|---|---|---|---|---|---|"] + (rows or ["| _无_ | | | | | |"])
    (vault / "evidence").mkdir(parents=True, exist_ok=True)
    (vault / "evidence" / "studies.md").write_text("\n".join(idx) + "\n", encoding="utf-8")
    sdir = vault / "studies"
    if sdir.is_dir():
        for f in sdir.glob("*.md"):
            f.unlink()
        sdir.rmdir()

    # 4) 清孤儿视图：退役版本对 / 构念层残留一律删（视图是派生物，重跑可再生）
    prune_views(vault, nodes, edges)

    # 4.5) moderators
    mod_text = render_moderators(nodes, model, jrows)
    if mod_text:
        (vault / "moderators.md").write_text(mod_text, encoding="utf-8")

    # 5) templates
    tdir = vault / "templates"
    tdir.mkdir(parents=True, exist_ok=True)
    if not (tdir / "node.md").exists():
        (tdir / "node.md").write_text("---\nid: \nconstruct: \nconstruct_code: \nsource: \ncite_key: \nscale_version_id: \nn_items: \nlevel: \nstatus: \nreverse_items: []\nreliability: \"\"\nnote: \"\"\n---\n\n## 题项\n\n## 备注\n", encoding="utf-8")
    if not (tdir / "edge.md").exists():
        (tdir / "edge.md").write_text("---\nkey: \na: \nb: \ntype: cross\ntier: 3a\ndir: \"?\"\npredicted_null: null\nevidence: []\nsemantic: null\nnote: \"\"\n---\n", encoding="utf-8")
    if (tdir / "study.md").exists():
        (tdir / "study.md").unlink()

    # 6) manifest + home
    tiers = Counter(str(e.get("tier") or "3a") for e in edges)
    stats = {
        "nodes": len(nodes),
        "edges": len(edges),
        "by_type": dict(Counter(e["type"] for e in edges)),
        "by_tier": {str(k): v for k, v in sorted(tiers.items(), key=lambda x: str(x[0]))},
    }
    (vault / "manifest.yaml").write_text(render_manifest(nodes, edges, stats), encoding="utf-8")
    # home 每次重写：数字从库算，避免人工维护滞后
    RETIRED = {"retired", "dropped", "deprecated"}
    by_code = defaultdict(list)
    for n in nodes:
        if str(n.get("status") or "").lower() not in RETIRED:
            by_code[n.get("construct_code") or n["id"].split("-")[0]].append(n)
    nec_pairs = nec_cells = nec_judged = 0
    for ca, cb in arrow_h:
        for na in by_code.get(ca, []):
            for nb in by_code.get(cb, []):
                nec_pairs += 1
                cells = int(na.get("n_items") or 0) * int(nb.get("n_items") or 0)
                nec_cells += cells
                nec_judged += len(JB.for_edge(jrows, na["id"], nb["id"]))
    csv_n = sum(1 for e in edges if str(e.get("type")) in ("cross", "self")
                and (vault / "matrices" / f"{e['key'].replace('::', '__')}.csv").exists())
    judged_all = sum(1 for r in jrows.values() if (r.get("verdict") or "").strip())
    now_block = [
        "## 现状（生成时实测，勿手改）",
        "",
        f"- 节点 {len(nodes)} 张｜题项 {count_items(lib)} 条｜边 {len(edges)} 条"
        f"（cross {stats['by_type'].get('cross', 0)} / self {stats['by_type'].get('self', 0)}"
        f" / loop {stats['by_type'].get('loop', 0)}）",
        f"- 必要边 {nec_pairs} 对｜{nec_cells} 格｜已判 {nec_judged}｜待判 {nec_cells - nec_judged}",
        f"- 全库判读 {judged_all} 格｜题×题表 {csv_n} 张（覆盖全部 cross + self 边）",
    ]
    (vault / "home.md").write_text(HOME + "\n" + "\n".join(now_block) + "\n", encoding="utf-8")

    if args.check:
        ids = [n["id"] for n in nodes]
        keys = [e["key"] for e in edges]
        dup = [k for k, v in Counter(keys).items() if v > 1]
        bad = [e["key"] for e in edges if e["key"] != "::".join(sorted([e["a"], e["b"]]))]
        print(json.dumps({"nodes": len(ids), "edges": len(keys), "dup_keys": dup, "unsorted_keys": bad, "stats": stats}, ensure_ascii=False, indent=1))
        return 1 if dup or bad else 0

    print(json.dumps({"vault": str(vault), **stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())