#!/usr/bin/env python3
"""一次性迁移：vault md（库+视图混在一起）→ lib jsonl（纯库）+ 视图待重生成。

跑法：python3 tools/migrate_v2.py --project <P> [--project <P2>]

做什么
  1. vault/nodes/*.md      → lib/nodes.jsonl
  2. vault/edges/*.md      → lib/edges.jsonl（版本级；evidence 补 scope 字段）
  3. 旧 lib/edges.jsonl    → lib/edges_construct_level.jsonl（构念级 A 轨证据，保留）
  4. vault/judgments.csv   → lib/judgments.csv（已存在则不覆盖）
  5. vault/model.json      → lib/model.json（已存在则不覆盖）
  6. spec.json 补 lib 元信息

幂等：已有的 lib 文件不覆盖，只补缺。
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import sys

import yaml

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "scripts"))
from lib import store  # noqa: E402


def read_card(p: pathlib.Path) -> dict:
    t = p.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n?(.*)$", t, re.S)
    if not m:
        return {}
    fm = yaml.safe_load(m.group(1)) or {}
    fm["_body"] = m.group(2)
    return fm


def clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if not k.startswith("_")}


def scope_of(ev: dict) -> str:
    """证据层级：落到具体量表版本 = version；只有构念层结论 = construct。"""
    where = str(ev.get("位置") or ev.get("where") or "")
    if ev.get("scope") in ("version", "construct"):
        return ev["scope"]
    if re.search(r"-v\d+\b|::i\d+\b|题项", where):
        return "version"
    return "construct"


def migrate(project: str) -> dict:
    lib, vault = store.resolve(project)
    if not vault.exists():
        return {"project": project, "error": "vault 不存在", "vault": str(vault)}
    store.ensure(lib)
    stats = {"project": project, "lib": str(lib)}

    # 1) 节点
    nodes = []
    for p in sorted((vault / "nodes").glob("*.md")):
        d = clean(read_card(p))
        if d.get("id"):
            nodes.append(d)
    if nodes:
        existing = {n["id"]: n for n in store.load_nodes(lib)}
        existing.update({n["id"]: n for n in nodes})
        store.save_nodes(lib, list(existing.values()))
    stats["nodes"] = len(nodes)

    # 2) 边（版本级）
    old_construct = lib / "edges.jsonl"
    if old_construct.exists():
        rows = store._load_jsonl(old_construct)
        # 旧格式是构念级（无 key 字段）。整份留档，然后清空，避免两套粒度并存。
        if any("key" not in r for r in rows):
            target = lib / "edges_construct_level.jsonl"
            if not target.exists():
                shutil.copy2(old_construct, target)
            stats["construct_level_archived"] = len(rows)
            old_construct.unlink()
    edges = []
    for p in sorted((vault / "edges").glob("*.md")):
        d = clean(read_card(p))
        if not d.get("key"):
            continue
        ev = d.get("evidence") or []
        if isinstance(ev, dict):
            ev = [ev]
        for e in ev:
            if isinstance(e, dict):
                e.setdefault("scope", scope_of(e))
        d["evidence"] = ev
        d.setdefault("type", "cross")
        edges.append(d)
    if edges:
        existing = {e["key"]: e for e in store.load_edges(lib)}
        existing.update({e["key"]: e for e in edges})
        store.save_edges(lib, list(existing.values()))
    stats["edges"] = len(edges)

    # 3) 判读库
    src_j = vault / "judgments.csv"
    dst_j = lib / "judgments.csv"
    if src_j.exists() and not dst_j.exists():
        shutil.copy2(src_j, dst_j)
        stats["judgments_copied"] = True

    # 4) model
    for name in ("model.json",):
        s, d = vault / name, lib / name
        if s.exists() and not d.exists():
            shutil.copy2(s, d)
            stats[name] = "copied"

    # 5) spec 补 lib 元信息
    spec = store.load_spec(lib)
    spec.setdefault("lib_format", "v2")
    spec["lib_files"] = list(store.LIB_FILES)
    spec["note"] = "库为唯一可写层；vault 由 render.py 生成，可整体删除重建"
    store.save_spec(lib, spec)

    stats["lib_counts"] = {
        "nodes": len(store.load_nodes(lib)),
        "edges": len(store.load_edges(lib)),
        "judgments": len(open(dst_j, encoding="utf-8").readlines()) - 1 if dst_j.exists() else 0,
    }
    return stats


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", action="append", required=True)
    a = ap.parse_args()
    out = [migrate(p) for p in a.project]
    print(json.dumps(out, ensure_ascii=False, indent=2))
