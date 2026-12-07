#!/usr/bin/env python3
"""构念层简报：把库里的版本级边投影成「构念 × 构念」。

只读库（bundle-graph/），写视图 brief.md。不硬编码任何项目的构念与箭头——
构念顺序、中文名、假设号全部从 nodes.jsonl 与 model.json 读。

用法:
  python3 bg/report.py --project <P>
  python3 bg/report.py --project <P> --out /tmp/brief.md
"""
from __future__ import annotations

import argparse
import pathlib
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import judgments as JB  # noqa: E402
from lib import store  # noqa: E402


def pair_key(a: str, b: str, order: list[str]) -> tuple[str, str]:
    idx = {c: i for i, c in enumerate(order)}
    return (a, b) if idx.get(a, 999) <= idx.get(b, 999) else (b, a)


def build(lib: pathlib.Path) -> tuple[str, dict]:
    all_nodes = store.load_nodes(lib)
    nodes = [n for n in all_nodes if store.is_active(n)]
    dropped_n = len(all_nodes) - len(nodes)
    edges = store.active_edges(lib)
    model = store.load_model(lib)
    arrows_raw = model.get("arrows") or {}
    note = model.get("note") or ""
    moderators = model.get("moderators") or []

    code_by_id = {n["id"]: (n.get("construct_code") or "").upper() for n in nodes}
    zh = {}
    n_items = {}
    status = {}
    for n in nodes:
        c = (n.get("construct_code") or "").upper()
        if c:
            zh.setdefault(c, n.get("construct") or c)
            n_items[c] = n.get("n_items")
            status[c] = n.get("status")

    # 构念顺序：先按模型箭头出现的顺序，再补其余
    order: list[str] = []
    arrows: dict[tuple[str, str], str] = {}
    for key, h in arrows_raw.items():
        parts = key.split("-")
        if len(parts) != 2:
            continue
        a, b = parts[0].upper(), parts[1].upper()
        for c in (a, b):
            if c not in order:
                order.append(c)
        arrows[pair_key(a, b, order)] = h
    for c in sorted({v for v in code_by_id.values() if v}):
        if c not in order:
            order.append(c)

    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for e in edges:
        if (e.get("type") or "") != "cross":
            continue
        ca = code_by_id.get(e.get("a"))
        cb = code_by_id.get(e.get("b"))
        if not ca or not cb or ca == cb:
            continue
        groups[pair_key(ca, cb, order)].append(e)

    rows = []
    for k in sorted(groups, key=lambda x: (order.index(x[0]), order.index(x[1]))):
        recs = groups[k]
        tiers = [str(r.get("tier")) for r in recs]
        ev = min((t for t in tiers if t in ("1", "2")), key=lambda t: int(t), default="—")
        cells = sum(int((r.get("semantic") or {}).get("cells") or 0) for r in recs)
        judged = 0
        for r in recs:
            j = (r.get("semantic") or {}).get("judged") or {}
            judged += sum(j.values()) if isinstance(j, dict) else 0
        studies = []
        for r in recs:
            for e in r.get("evidence") or []:
                if isinstance(e, dict) and e.get("study"):
                    studies.append((e["study"], e.get("r"), e.get("scope")))
        null_flag = any(str(r.get("predicted_null")) in ("1", "True", "true") for r in recs)
        dirs = {r.get("dir") for r in recs if r.get("dir") in ("+", "-", "⊥")}
        rows.append({"k": k, "ev": ev, "tiers": tiers, "cells": cells, "judged": judged,
                     "studies": studies, "null_flag": null_flag, "dirs": dirs,
                     "h": arrows.get(k)})

    # ---- markdown ----
    out = [f"# 构念层简报 · {lib.parent.name}", "",
           "由 `report.py` 从库投影。改口径请改库，不要改本文件。", ""]
    if note:
        out += [f"> {note}", ""]
    out += ["| 构念对 | 假设 | A 轨 | 版本对 | 判读格 | 证据 | 方向 |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        a, b = r["k"]
        evtxt = r["ev"]
        if r["ev"] in ("1", "2"):
            evtxt += "(" + ",".join(s[0] for s in r["studies"] if s[0])[:60] + ")"
        out.append(
            f"| {zh.get(a,a)} × {zh.get(b,b)} | {r['h'] or '—'} | {evtxt} | {len(r['tiers'])} "
            f"| {r['judged']}/{r['cells']} | {'是' if r['null_flag'] else ''} "
            f"| {'/'.join(sorted(d for d in r['dirs'] if d)) or '—'} |"
        )
    if moderators:
        out += ["", "## 调节变量（不新增必要边，风险格单列）", ""]
        for m in moderators:
            out.append(f"- {m.get('variable')} 作用于 {m.get('path')}（{m.get('hypothesis','')}）")
    out += ["", "## 版本清单", ""]
    cur = None
    for n in sorted(nodes, key=lambda x: (order.index((x.get("construct_code") or "").upper())
                                          if (x.get("construct_code") or "").upper() in order else 99, x["id"])):
        c = (n.get("construct_code") or "").upper()
        if c != cur:
            out.append(f"\n**{c}**（{zh.get(c, c)}）")
            cur = c
        out.append(f"- {n['id']} · {n.get('n_items')} 题 · {n.get('status')}")
    text = "\n".join(out) + "\n"
    return text, {"rows": len(rows), "nodes": len(nodes), "codes": len(order), "dropped": dropped_n}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", help="项目名或 measurement 目录")
    ap.add_argument("--vault", help="兼容旧用法")
    ap.add_argument("--out", default=None)
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    target = args.project or args.vault
    if not target:
        print("需要 --project", file=sys.stderr)
        return 2
    lib, vault = store.resolve(target)
    text, stats = build(lib)
    dest = pathlib.Path(args.out) if args.out else vault / "brief.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    if not args.quiet:
        print(text)
    print(f"[brief] {stats['rows']} 个构念对 / {stats['nodes']} 个在役版本"
          + (f"（另有 {stats['dropped']} 个停用，未计入）" if stats["dropped"] else "")
          + f" → {dest}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
