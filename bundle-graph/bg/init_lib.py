#!/usr/bin/env python3
"""bundle-graph CLI — 把一组构念拆到题级，出「题对判读表 + 捆间矩阵图」。

一本书（book）= 一个目录，里面固定四份数据：
  spec.json     构念与量表版本映射、tier0 名单、淘汰/可选/维度覆盖
  nodes.jsonl   结点卡（一个量表版本一张）
  edges.jsonl   边卡（一对构念一条）
  items.jsonl   题卡（init 从 sources 注册表自动拉 verbatim）
  grids/*.csv   题对判读表（m×n，relation 列填 same/link/none/conflict）
  index.md + bundle_matrix.png/.pdf   产物（build 生成）

子命令：
  init    --dir DIR --spec spec.json        拉题、写 nodes/edges 骨架
  grid    --dir DIR [--pairs A-B,...|--tier 0,1]
  build   --dir DIR                         出 index.md + 矩阵图
  status  --dir DIR                         进度表（终端）
  check   --dir DIR                         数据自检，返回非 0 表示有问题
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import store  # noqa: E402

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/"bg-library"))


REG_DEFAULT = _bee_kb() / "sources/scales/registry/items.json"
SRC_DEFAULT = _bee_kb() / "sources/registry/sources.json"
PDF_ROOT = _bee_kb() / "sources"
VOCAB = ("same", "link", "none", "conflict")
LEVELS = ("E1", "E2", "E3", "GAP", "UNVERIFIED")
SHADE = {"E1": 0.18, "E2": 0.44, "E3": 0.68, "GAP": 0.82, "UNVERIFIED": 1.0}
CODE = {"E1": "E1", "E2": "E2", "E3": "E3", "GAP": "GAP", "UNVERIFIED": "—"}


# ---------------------------------------------------------------- io helpers
def jload(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def jdump(path: Path, rows):
    with open(path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def item_number(item_id: str) -> int:
    """从 item_id 里取题号。见过的格式：OM1-sinkula1997 / BL-LO1-yoo2000 / xxx-v1-i03。"""
    last = item_id.rsplit("-", 1)[-1]
    m = re.fullmatch(r"i?(\d+)", last)
    if m:
        return int(m.group(1))
    head = item_id.rsplit("-", 1)[0]  # 去掉 cite-key 尾巴
    digits = ""
    for ch in reversed(head):
        if ch.isdigit():
            digits = ch + digits
        else:
            break
    if not digits:
        raise ValueError(f"取不到题号：{item_id}")
    return int(digits)


def locator(anchor: dict) -> str:
    """把注册表里五花八门的 anchor 写成一个人看的定位串。

    见过的形式：page / pdf_page / table / appendix / section / 只有 file（指向 scales 侧车 md）。
    """
    if not anchor:
        return ""
    parts = []
    if anchor.get("page") is not None:
        parts.append(f"p.{anchor['page']}")
    if anchor.get("pdf_page") is not None:
        parts.append(f"PDF p.{anchor['pdf_page']}")
    if anchor.get("printed_page") is not None and anchor.get("printed_page") != anchor.get("pdf_page"):
        parts.append(f"刊页 {anchor['printed_page']}")
    for k in ("table", "appendix", "section"):
        if anchor.get(k):
            parts.append(str(anchor[k]))
    if not parts and anchor.get("file"):
        parts.append(anchor["file"])
    return " · ".join(parts)


def load_sources(d: Path | None = None) -> dict:
    """cite_key -> 条目。sources 注册表是书目唯一真相源，本工具只读不写。"""
    src = SRC_DEFAULT
    if d and (d / "spec.json").exists():
        spec = json.loads((d / "spec.json").read_text(encoding="utf-8"))
        src = Path(spec.get("sources", SRC_DEFAULT))
    if not src.exists():
        return {}
    rows = json.loads(src.read_text(encoding="utf-8"))
    return {r["cite_key"]: r for r in rows}


def resolve_ref(sources: dict, cite_key: str) -> dict:
    """把 cite-key 解析成可引用的完整信息 + 文件是否真在盘上。"""
    r = sources.get(cite_key)
    if not r:
        return {"cite_key": cite_key, "found": False}
    canon = ((r.get("files") or {}).get("canonical") or "").strip()
    pdf = PDF_ROOT / canon if canon else None
    return {
        "cite_key": cite_key,
        "found": True,
        "full": ((r.get("citation") or {}).get("full") or "").strip(),
        "doi": (r.get("doi") or "").strip(),
        "canonical": canon,
        "pdf_exists": bool(pdf and pdf.exists()),
        "metadata_status": r.get("metadata_status", ""),
        "pdf_status": r.get("pdf_status", ""),
    }


def book_paths(d: Path):
    return {
        "spec": d / "spec.json",
        "nodes": d / "nodes.jsonl",
        "edges": d / "edges.jsonl",
        "items": d / "items.jsonl",
        "grids": d / "grids",
        "index": d / "index.md",
    }


def constructs_of(nodes):
    seen = []
    for n in nodes:
        if n["status"] == "in_use" and n["construct"] not in seen:
            seen.append(n["construct"])
    return seen


def grid_file(d: Path, a: str, b: str):
    for name in (f"{a}-{b}.csv", f"{b}-{a}.csv"):
        p = d / "grids" / name
        if p.exists():
            return p
    return None


def read_grid(p: Path):
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def grid_stats(d: Path, a, b):
    p = grid_file(d, a, b)
    if not p:
        return None
    rows = read_grid(p)
    cnt = Counter((r.get("relation") or "").strip() for r in rows if (r.get("relation") or "").strip())
    return {"coded": sum(cnt.values()), "total": len(rows), "counts": dict(cnt), "file": p.name}


# ---------------------------------------------------------------- init
def cmd_init(args):
    d = Path(args.dir).resolve()
    if (d / "nodes.jsonl").exists() and not getattr(args, "force", False):
        sys.exit(f"[init] {d} 已有库（nodes.jsonl）。重建是破坏性动作，加 --force 才跑")
    d.mkdir(parents=True, exist_ok=True)
    dd = book_paths(d)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    reg_path = Path(spec.get("registry", REG_DEFAULT))
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    by_version = {}
    for it in reg:
        by_version.setdefault(it["scale_version_id"], []).append(it)

    drop = spec.get("drop", {})
    dims = spec.get("dims", {})

    nodes, items = [], []
    for entry in spec["constructs"]:
        code, vid = entry["code"], entry["version"]
        rows = sorted(by_version.get(vid, []), key=lambda i: i["item_id"])
        if not rows:
            sys.exit(f"[init] 注册表里没有 {vid} 的题项，先补 items.json")
        n_items = sum(1 for i in rows if i["item_id"] not in drop)
        fields = {k: entry.get(k, "") for k in
                  ("construct", "version", "source", "items", "dims", "scale", "status", "note", "level")}
        fields["construct"] = fields["construct"] or code
        nodes.append(fields
                     | {"id": vid, "construct_code": code, "scale_version_id": vid,
                        "n_items": n_items, "dropped_items": [],
                        "cite_key": rows[0]["source"]["cite_key"]})
        for i in rows:
            n = item_number(i["item_id"])
            scoring = drop.get(i["item_id"], "scored")
            items.append({
                "item_id": i["item_id"],
                "code": f"{code}{n}",
                "construct": code,
                "version": vid,
                "dim": dims.get(code, {}).get(str(n), ""),
                "text": i["text"].strip(),
                "scoring": scoring,
                "cite_key": i["source"]["cite_key"],
                "page": (i["source"].get("anchor") or {}).get("page"),
                "locator": locator(i["source"].get("anchor") or {}),
                "evidence_status": i.get("evidence_status"),
                "reverse": "reverse" in ((i.get("notes") or "") + (i.get("adaptation") or "")).lower()
                           or i["text"].rstrip().endswith("(R)"),
            })

    for alt in spec.get("alternates", []):
        rows = by_version.get(alt["version"], [])
        nodes.append({"id": alt["version"], "construct": alt.get("construct", alt["code"]),
                      "construct_code": alt["code"], "scale_version_id": alt["version"],
                      "n_items": len(rows), "dropped_items": [],
                      "source": alt.get("source", ""), "items": alt.get("items", ""),
                      "dims": alt.get("dims", ""), "scale": alt.get("scale", ""),
                      "status": "alternate", "note": alt.get("note", ""),
                      "cite_key": rows[0]["source"]["cite_key"] if rows else alt.get("cite_key", "")})

    codes = constructs_of(nodes)
    store.save_nodes(d, nodes)
    store.save_items(d, items)
    # 骨架：跨构念 = cross，同构念不同版本 = self，自环 = loop。只补缺，不覆盖已有边。
    added = 0
    if not dd["edges"].exists():
        added = store.ensure_skeleton(d)
    else:
        print(f"[init] 已有 edges.jsonl，不重建骨架（新建请先清空库）")
    print(f"[init] nodes={len(nodes)} items={len(items)} "
          f"scored={sum(1 for i in items if i['scoring']=='scored')} edges+={added} -> {d}")
    return


# ---------------------------------------------------------------- grid
def cmd_grid(args):
    d = Path(args.dir).resolve()
    dd = book_paths(d)
    edges = jload(dd["edges"])
    items = jload(dd["items"])
    if args.pairs:
        want = [tuple(p.split("-")) for p in args.pairs.split(",")]
        pairs = [(a, b) for a, b in ((e["a"], e["b"]) for e in edges)
                 if (a, b) in want or (b, a) in want]
    elif args.tier:
        tiers = {int(t) for t in args.tier.split(",")}
        pairs = [(e["a"], e["b"]) for e in edges if e["tier"] in tiers]
    else:
        sys.exit("[grid] 给 --pairs 或 --tier")

    dd["grids"].mkdir(exist_ok=True)
    by_c = {}
    for it in items:
        # 量表维度全收，不切维：凡未标 drop 的题都进题对表
        if it["scoring"] == "scored":
            by_c.setdefault(it["construct"], []).append(it)

    made = kept = 0
    for a, b in pairs:
        if not by_c.get(a) or not by_c.get(b):
            sys.exit(f"[grid] {a} 或 {b} 没有计分题")
        if grid_file(d, a, b):
            kept += 1
            continue
        with open(dd["grids"] / f"{a}-{b}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["a_code", "a_text", "a_loc", "b_code", "b_text", "b_loc", "relation", "expect", "note"])
            for ia in by_c[a]:
                for ib in by_c[b]:
                    w.writerow([ia["code"], ia["text"], ia["locator"],
                                ib["code"], ib["text"], ib["locator"], "", "", ""])
        made += 1
        print(f"[grid] {a}-{b}: {len(by_c[a])}x{len(by_c[b])} = {len(by_c[a])*len(by_c[b])} 题对")
    print(f"[grid] new={made} kept={kept}")


# ---------------------------------------------------------------- build
def collect_refs(d: Path, nodes, items, edges):
    """把书里每个 cite-key 的用法汇总起来，并查回 sources 注册表。

    返回 (usage: cite_key -> {kind: [描述]}, problems: [字符串])。
    用法只做三处：node（量表版本）、item（题）、edge（边卡证据）。
    """
    sources = load_sources(d)
    usage, problems = {}, []
    for nd in nodes:
        ck = (nd.get("cite_key") or "").strip()
        if not ck:
            problems.append(f"node {nd['construct']} 没挂 cite_key")
            continue
        usage.setdefault(ck, {}).setdefault("node", []).append(f"{nd['construct']}（{nd['version']}）")
    pages = {}
    for it in items:
        ck = (it.get("cite_key") or "").strip()
        if not ck:
            problems.append(f"题 {it['code']} 没挂 cite_key")
            continue
        if not (it.get("locator") or it.get("page")):
            problems.append(f"题 {it['code']} 没有任何定位（页码 / 表 / 附录）")
        usage.setdefault(ck, {}).setdefault("item", []).append(it["code"])
        if it.get("page"):
            pages.setdefault(ck, set()).add(it["page"])
    for e in edges:
        for ck in e.get("cite_keys", []) or []:
            usage.setdefault(ck, {}).setdefault("edge", []).append(f"{e['a']}–{e['b']}")
        if e["level"] in ("E1", "E2") and not (e.get("cite_keys") or []):
            problems.append(f"边 {e['a']}–{e['b']} 标了 {e['level']} 但没挂 cite_keys")

    for ck, kinds in usage.items():
        r = resolve_ref(sources, ck)
        if not r["found"]:
            problems.append(f"cite-key 不在 sources 注册表：{ck}")
            continue
        if not r["pdf_exists"]:
            problems.append(f"{ck} 的 canonical PDF 不在盘上：{r['canonical'] or '(空)'}")
        if r["metadata_status"] not in ("verified", "needs-verification"):
            problems.append(f"{ck} metadata_status={r['metadata_status'] or '(空)'}")
        kinds["pages"] = sorted(p for p in pages.get(ck, set()) if p)
    return usage, problems


def refs_markdown(d: Path, usage, problems, title="参考文献（从 sources 注册表解析）"):
    sources = load_sources(d)
    out = [title, "", f"共 {len(usage)} 条。每条给出 full citation + DOI + canonical PDF + 用在哪，找不到的直接单列。", ""]
    for ck in sorted(usage):
        kinds = usage[ck]
        r = resolve_ref(sources, ck)
        if not r["found"]:
            out.append(f"- `{ck}` — **不在 sources 注册表**，{', '.join(sorted(kinds))} 引用了它")
            continue
        used = []
        if kinds.get("node"):
            used.append("结点 " + " / ".join(kinds["node"]))
        if kinds.get("item"):
            its = kinds["item"]
            pages = kinds.get("pages") or []
            if not pages:
                span = ""
            elif min(pages) == max(pages):
                span = f"（p.{min(pages)}）"
            else:
                span = f"（p.{min(pages)}–{max(pages)}）"
            used.append(f"题项 {len(its)} 题 `{its[0]}`…`{its[-1]}`{span}")
        if kinds.get("edge"):
            used.append("边卡 " + " / ".join(kinds["edge"]))
        flag = "" if r["pdf_exists"] else " ⚠️PDF 缺失"
        out.append(f"- `{ck}`{flag} — {r['full']}")
        out.append(f"  - DOI: {r['doi'] or '（无）'}｜PDF: `{r['canonical'] or '（未登记）'}`｜"
                   f"metadata: {r['metadata_status'] or '（空）'}｜用于: {'；'.join(used)}")
    if problems:
        out += ["", f"### 待补锚（{len(problems)} 条）", ""] + [f"- {p}" for p in problems]
    return out


def cmd_refs(args):
    d = Path(args.dir).resolve()
    dd = book_paths(d)
    nodes, edges, items = jload(dd["nodes"]), jload(dd["edges"]), jload(dd["items"])
    usage, problems = collect_refs(d, nodes, items, edges)
    md = refs_markdown(d, usage, problems)
    (d / "refs.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"[refs] {len(usage)} 条引用，待补锚 {len(problems)} 条 -> refs.md")
    for p in problems[:20]:
        print("  -", p)


def cmd_build(args):
    d = Path(args.dir).resolve()
    dd = book_paths(d)
    nodes, edges, items = jload(dd["nodes"]), jload(dd["edges"]), jload(dd["items"])
    codes = constructs_of(nodes)
    inuse = {n["construct"]: n for n in nodes if n["status"] == "in_use"}
    pair_items = {frozenset((e["a"], e["b"])): inuse[e["a"]]["items"] * inuse[e["b"]]["items"] for e in edges}
    n = len(codes)

    shade = [[None] * n for _ in range(n)]
    label = [[""] * n for _ in range(n)]
    work = [[None] * n for _ in range(n)]
    for e in edges:
        i, j = codes.index(e["a"]), codes.index(e["b"])
        shade[i][j] = shade[j][i] = SHADE[e["level"]]
        label[i][j] = label[j][i] = CODE[e["level"]]
        work[i][j] = work[j][i] = pair_items[frozenset((e["a"], e["b"]))]

    fig_ok = True
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
        from matplotlib.colors import LinearSegmentedColormap
    except Exception as exc:  # noqa: BLE001
        fig_ok = False
        print(f"[build] 跳过作图（缺 matplotlib: {exc}）")

    if fig_ok:
        cmap = LinearSegmentedColormap.from_list("bw", [(0.0, "#1a1a1a"), (1.0, "#ffffff")])
        fig, axes = plt.subplots(1, 2, figsize=(13.2, 0.62 * n + 1.9), dpi=300)
        for ax, data, title, fmt, vmax in (
            (axes[0], [[1 - (s if s is not None else 1.0) for s in row] for row in shade],
             "(a) Evidence level per construct pair", None, 1),
            (axes[1], None, "(b) Item pairs to inspect if checked item by item", "int", None),
        ):
            if data is None:
                vals = [w for row in work for w in row if w]
                vmax = max(vals)
                arr = np.array([[math.log10(w) / math.log10(vmax) if w else np.nan for w in row] for row in work],
                               dtype=float)
                cm = cmap.copy()
                cm.set_bad("white")
                ax.imshow(arr, cmap=cm, vmin=0, vmax=1)
            else:
                ax.imshow(data, cmap=cmap, vmin=0, vmax=1)
            for i in range(n):
                for j in range(n):
                    if i == j:
                        continue
                    if fmt is None:
                        if shade[i][j] is None:
                            continue
                        ax.text(j, i, label[i][j], ha="center", va="center", fontsize=7.5,
                                color="white" if shade[i][j] < 0.5 else "black")
                    else:
                        if work[i][j] is None:
                            continue
                        dark = math.log10(work[i][j]) / math.log10(vmax) > 0.72
                        ax.text(j, i, str(work[i][j]), ha="center", va="center", fontsize=6.2,
                                color="white" if dark else "black")
            for i in range(n):
                ax.add_patch(plt.Rectangle((i - 0.5, i - 0.5), 1, 1, facecolor="#d0d0d0", edgecolor="white"))
            ax.set_xticks(range(n))
            ax.set_xticklabels(codes, fontsize=9)
            ax.set_yticks(range(n))
            ax.set_yticklabels(codes, fontsize=9)
            ax.set_title(title, fontsize=10, pad=10)
            for s in ax.spines.values():
                s.set_visible(False)
            ax.tick_params(length=0)
            ax.set_xticks([x - 0.5 for x in range(1, n)], minor=True)
            ax.set_yticks([y - 0.5 for y in range(1, n)], minor=True)
            ax.grid(which="minor", color="white", linewidth=1.4)
            ax.tick_params(which="minor", length=0)
        fig.text(0.012, 0.012,
                 "E1 published coefficient on this exact pair   E2 published at construct-family level or without "
                 "coefficient   E3 no anchor, semantic check only   GAP documented absence   - not yet checked",
                 fontsize=7)
        fig.tight_layout(rect=(0, 0.035, 1, 1))
        for ext in ("png", "pdf"):
            fig.savefig(d / f"bundle_matrix.{ext}", bbox_inches="tight", facecolor="white")
        plt.close(fig)

    # index.md
    from datetime import datetime

    by_tier = {0: [], 1: [], 2: []}
    for e in edges:
        by_tier[e["tier"]].append(e)
    for t in by_tier:
        by_tier[t].sort(key=lambda e: (codes.index(e["a"]), codes.index(e["b"])))
    total_pairs = sum(pair_items.values())
    per = {}
    for it in items:
        per.setdefault(it["construct"], []).append(it)

    out = [f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')} (UTC+8)",
           "时效等级：12m",
           "重核条件：量表版本变更 / 预调研数据到手 / 边卡证据新增",
           "",
           f"# 捆间关系图（{d.name}）", "",
           "结点卡 = 一个量表版本；边卡 = 一对构念之间那两捆的关系；判读单位是题对。", "",
           f"- 构念 {n} 个，两两组合 **{len(edges)} 条边**",
           f"- 若全部逐题核对，需查 **{total_pairs} 个题对**",
           f"- 结点卡 {len(nodes)} 张（在用 {len(inuse)} / 备选 {len(nodes)-len(inuse)}）",
           f"- 题级资产 {len(items)} 题（计分 {sum(1 for i in items if i['scoring']=='scored')}），"
           f"已知判读表见 `grids/`", ""]
    if fig_ok:
        out += ["![bundle matrix](bundle_matrix.png)", ""]

    out += ["## 1. 证据档（构念级能查到的全部）", "",
            "| 档 | 含义 | 现在能不能做 |", "|---|---|---|",
            "| E1 | 已发表研究在同一模型里测过这两捆并报了系数 | 能，查文献即可 |",
            "| E2 | 同一文献族/框架出现过，但报的是构念族层面或没报系数 | 能，但要降级表述 |",
            "| E3 | 无任何文献锚 | 语义核对能做；真正的题项相关要样本数据才算得出来 |",
            "| GAP | 有实锤证明两派互不引用 | 只能自建机制 + 用预调研数据补 |", "",
            "逐题核对分两件事，不能混：",
            "1. **语义核对**（现在能做）：两边的题是不是在问同一件事 → 撞车；是不是在问彼此相关的事 → 关系能立。",
            "2. **数值相关**（数据到手后）：m×n 相关矩阵。没数据前任何数字都是猜。", "",
            "## 2. 题级层", "",
            "| 构念 | 题 | 计分 | 维度 | 反向题 |", "|---|---:|---:|---|---|"]
    for c in codes:
        g = per.get(c, [])
        dims = sorted({x["dim"] for x in g if x["dim"]})
        rev = [x["code"] for x in g if x["reverse"]]
        out.append(f"| {c} | {len(g)} | {sum(1 for x in g if x['scoring']=='scored')} | "
                   f"{' / '.join(dims) if dims else '（未定位）'} | {', '.join(rev) if rev else '—'} |")
    out += ["", "判读词表：`same` 撞车（同题两问）/ `link` 可立（不同事但机制相连）/ `none` 无关 / "
                "`conflict` 方向相反。预期相关带 same=high、link=low–mid、none≈0。", "",
            "## 3. 结点卡", "", "| 构念 | 状态 | 版本 | cite-key | 题数 | 维度 | 量尺 | 来源 |",
            "|---|---|---|---|---:|---|---|---|"]
    for c in codes:
        for nd in [x for x in nodes if x["construct"] == c]:
            out.append(f"| {c} | {nd['status']} | `{nd['version']}` | `{nd.get('cite_key','')}` | {nd['items']} | {nd['dims']} | "
                       f"{nd['scale']} | {nd['source']} |")
    out += ["", "## 4. 边卡", ""]
    titles = {0: f"Tier 0 模型内（必做，{len(by_tier[0])} 条）",
              1: f"Tier 1 高危对（撞车或空位，{len(by_tier[1])} 条）",
              2: f"Tier 2 其余（构念级判断，{len(by_tier[2])} 条）"}
    for t in (0, 1, 2):
        out += [f"### {titles[t]}", "", "| 边 | 题对 | 逐题已判 | 证据档 | 撞车风险 | 状态 | 证据 | 备注 |",
                "|---|---:|---:|---|---|---|---|---|"]
        for e in by_tier[t]:
            ip = pair_items[frozenset((e["a"], e["b"]))]
            gs = grid_stats(d, e["a"], e["b"])
            prog = f"{gs['coded']}/{gs['total']}" if gs else "未建表"
            out.append(f"| {e['a']}–{e['b']} | {ip} | {prog} | {e['level']} | {e['collapse']} | {e['status']} | "
                       f"{(e['evidence'] or '').replace('|','/')} | {(e['note'] or '').replace('|','/')} |")
        out.append("")

    done = sum((grid_stats(d, e["a"], e["b"]) or {"coded": 0})["coded"] for e in edges)
    tot = sum((grid_stats(d, e["a"], e["b"]) or {"total": 0})["total"] for e in edges)
    out += [f"逐题层进度：{done} / {tot} 个题对已判。", "",
            "## 5. 怎么读这张图", "",
            "- 面板 (a) 的深色格 = 已发表系数支撑的边；空白格 = 还没查，不代表没关系。",
            "- 面板 (b) 的数是逐题核对要看的题对数；题多的构念会把相邻边全部拉贵。",
            "- 两面板合看：证据最弱、题对最多的格子，就是下一步该先动的地方。", "",
            "## 6. 下一步（固定顺序）", "",
            "1. Tier 0 每条边写机制句（一箭头一机制句），把 E3 / GAP 缺口说清。",
            "2. E2 的边补 cite-key + 页码 + 系数，够不到就降回 E3。",
            "3. Tier 1 做逐题判读（`bundle.py grid --tier 1` 后填 relation 列）。",
            "4. 样本数据到手后，只对 Tier 0 + Tier 1 跑 m×n 相关矩阵，出实测热图替换本图。", ""]

    usage, ref_problems = collect_refs(d, nodes, items, edges)
    out += ["## 7. 参考文献（从 sources 注册表解析，不手写）", ""]
    out += refs_markdown(d, usage, ref_problems, title=f"共 {len(usage)} 条")[2:]
    dd["index"].write_text("\n".join(out), encoding="utf-8")
    print(f"[build] edges={len(edges)} items={len(items)} coded={done}/{tot}")
    print(f"[build] wrote {dd['index'].name}" + (", bundle_matrix.png/.pdf" if fig_ok else ""))


# ---------------------------------------------------------------- status / check
def cmd_status(args):
    d = Path(args.dir).resolve()
    dd = book_paths(d)
    nodes, edges = jload(dd["nodes"]), jload(dd["edges"])
    codes = constructs_of(nodes)
    rows = []
    for e in edges:
        gs = grid_stats(d, e["a"], e["b"]) or {"coded": 0, "total": 0, "counts": {}}
        rows.append((e["tier"], e["a"], e["b"], e["level"], e["collapse"], gs["coded"], gs["total"], gs["counts"]))
    rows.sort(key=lambda r: (r[0], -r[5], -r[6]))
    print(f"{'tier':>4} {'edge':<10} {'level':<10} {'collapse':<9} {'coded':>10}  breakdown")
    for t, a, b, lv, co, c, tot, cnt in rows:
        print(f"{t:>4} {a+'-'+b:<10} {lv:<10} {co:<9} {f'{c}/{tot}':>10}  "
              f"{' '.join(f'{k}={v}' for k, v in sorted(cnt.items()))}")
    done = sum(r[5] for r in rows)
    tot = sum(r[6] for r in rows)
    print(f"\nconstructs={len(codes)} edges={len(edges)} coded_cells={done}/{tot}")


def cmd_check(args):
    d = Path(args.dir).resolve()
    dd = book_paths(d)
    problems = []
    nodes, edges, items = jload(dd["nodes"]), jload(dd["edges"]), jload(dd["items"])
    codes = constructs_of(nodes)
    item_code = {i["code"]: i for i in items}
    if len({i["code"] for i in items}) != len(items):
        problems.append("items.jsonl 里 code 有重复")
    for e in edges:
        if e["level"] not in LEVELS:
            problems.append(f"{e['a']}-{e['b']}: level 非法 {e['level']}")
        if e["tier"] not in (0, 1, 2):
            problems.append(f"{e['a']}-{e['b']}: tier 非法 {e['tier']}")
        p = grid_file(d, e["a"], e["b"])
        if not p:
            continue
        rows = read_grid(p)
        for r in rows:
            rel = (r.get("relation") or "").strip()
            if rel and rel not in VOCAB:
                problems.append(f"{p.name}: relation 非法 {rel!r} @ {r['a_code']}x{r['b_code']}")
                break
            ia, ib = item_code.get(r["a_code"]), item_code.get(r["b_code"])
            if not ia or not ib:
                problems.append(f"{p.name}: 题码不在 items.jsonl：{r['a_code']} / {r['b_code']}")
                break
            if ia["text"].strip() != r["a_text"].strip() or ib["text"].strip() != r["b_text"].strip():
                problems.append(f"{p.name}: 题面与注册表不一致 @ {r['a_code']}x{r['b_code']}（表被手改过？）")
                break
        expect = len([i for i in items if i["construct"] == e["a"] and i["scoring"] == "scored"]) * \
                 len([i for i in items if i["construct"] == e["b"] and i["scoring"] == "scored"])
        if len(rows) != expect:
            problems.append(f"{p.name}: 行数 {len(rows)} 与计分题对数 {expect} 不符")
    if problems:
        print(f"[check] {len(problems)} 个问题")
        for p in problems[:40]:
            print("  -", p)
        sys.exit(1)
    usage, ref_problems = collect_refs(d, nodes, items, edges)
    if ref_problems:
        print(f"[check] 引用链 {len(ref_problems)} 个问题（{len(usage)} 条引用已解析）")
        for p in ref_problems[:40]:
            print("  -", p)
        sys.exit(1)
    print(f"[check] OK：{len(codes)} 构念 / {len(edges)} 边 / {len(items)} 题 / {len(usage)} 条引用已挂锚")


def main():
    ap = argparse.ArgumentParser(prog="bundle.py", description="构念捆间关系图（题级）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="从量表注册表拉题并写 nodes/items/骨架边")
    p.add_argument("--dir", required=True)
    p.add_argument("--spec", required=True)
    p.add_argument("--force", action="store_true", help="库已存在时仍重建（破坏性）")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("grid", help="生成题对判读表")
    p.add_argument("--dir", required=True)
    p.add_argument("--pairs", help="A-B,C-D")
    p.add_argument("--tier", help="0,1")

    p.set_defaults(func=cmd_grid)

    p = sub.add_parser("refs", help="从 sources 注册表解析引用清单")
    p.add_argument("--dir", required=True)
    p.set_defaults(func=cmd_refs)

    p = sub.add_parser("build", help="出 index.md 与矩阵图")
    p.add_argument("--dir", required=True)
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("status", help="进度表")
    p.add_argument("--dir", required=True)
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("check", help="数据自检")
    p.add_argument("--dir", required=True)
    p.set_defaults(func=cmd_check)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()