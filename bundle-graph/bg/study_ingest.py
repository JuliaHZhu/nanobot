#!/usr/bin/env python3
"""把一篇定量实证写回捆捆图：节点测量表现 + 边证据行。

三个动作
  skeleton --study <cite-key|pdf>   生成 study.json 骨架（要填的数位先摆好）
  apply    --spec <study.json>      写回 nodes.jsonl（measurement / reliability）与 edges.jsonl（evidence）
  list                              看已经消化的研究

口径
  节点的 measurement 只记实测表现（α / CR / AVE / 题量 / N / 样本），不记定义与题项。
  边的 evidence 一行一篇研究；库外文献照旧只写位置、不挂 cite-key。
  方向只给真显著的路径（p<.05），p<.10 的边缘效应只记系数、不给 dir。
"""
from __future__ import annotations

import argparse
import datetime as dt
import itertools
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lib.store as store  # noqa: E402

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/"bg-library"))


KB = _bee_kb()


# ---------- 路径 ----------
def studies_dir(lib: pathlib.Path, study: str) -> pathlib.Path:
    d = pathlib.Path(lib) / "studies" / study
    d.mkdir(parents=True, exist_ok=True)
    return d


def _registry_entry(study: str):
    """cite-key 就回查主库题录，避免手抄 citation。"""
    p = _bee_kb() / "sources/registry/sources.json"
    if not p.exists():
        return None
    try:
        for it in json.loads(p.read_text(encoding="utf-8")):
            if it.get("cite_key") == study:
                return it
    except Exception:
        return None
    return None


def skeleton(lib: pathlib.Path, study: str, pdf: str) -> pathlib.Path:
    out = studies_dir(lib, study) / "study.json"
    if out.exists():
        print(f"[skeleton] 已存在：{out}")
        return out
    reg = _registry_entry(study)
    citation = ""
    if reg:
        citation = ((reg.get("citation") or {}).get("full") or "").strip()
        canonical = ((reg.get("files") or {}).get("canonical") or "").strip()
        if canonical and not pdf:
            pdf = str(_bee_kb() / "sources" / canonical)
    spec = {
        "study": study,
        "citation": citation,
        "design": {"n": None, "sample": "", "unit": "firm", "method": "",
                   "country": "", "year": None},
        "tier": "1",
        "constructs": [
        ],
        "paths": [
        ],
        "map": {},
        "source_pdf": pdf,
        "filled_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    template = {
        "constructs": [
            {"code": "示例代码（研究里怎么叫）", "construct": "库内构念代码（如 A）",
             "version": "库内版本 id（可选）", "n_items": 0,
             "alpha": None, "cr": None, "ave": None, "note": ""}
        ],
        "paths": [
            {"x": "AITA", "y": "EKS", "beta": 0.0, "p": "<.001", "p_value": 0.001,
             "ci": [0.0, 0.0], "where": "p.2144 Table VII", "kind": "path",
             "scope": "construct", "dir": ""}
        ],
        "map": {"研究里的代码": "库内构念代码或版本 id"},
    }
    out.write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
    hint = studies_dir(lib, study) / "SPEC.md"
    hint.write_text(
        "# 填法\n\n"
        "1. 每个 construct：`code` 写研究里的叫法，`construct` 写库内构念代码（如 A / B / C）。\n"
        "2. `version` 填库内版本 id 就精确挂节点；留空则挂该构念的在役版本。\n"
        "3. 每行 path 必须有 `where`（页码 + 表号），没有锚点不要写进来。\n"
        "4. `kind`：path 为结构路径，interaction 为交互项，indirect 为间接效应。\n"
        "5. `scope`：`construct` 构念族级证据（默认），`version` 测的正是库内这一版量表。\n"
        "6. `p_value` 写数值（.005），`p` 写报告原样（<.001）；只有数值版能被 --set-dir 判成显著。\n"
        "7. 边缘显著（.05<p<.10）照记系数，但别标 dir。\n", encoding="utf-8")
    print(f"[skeleton] {out}")
    print(f"           示例（删掉再填）：{json.dumps(template, ensure_ascii=False)[:160]}…")
    return out


# ---------- 显著性 ----------
def p_numeric(p: dict) -> float | None:
    """p_value 优先；没有数值就把 p 的字符串（<.001 / .005 / n.s.）翻译成一个数。"""
    v = p.get("p_value")
    if isinstance(v, (int, float)):
        return float(v)
    raw = str(p.get("p") or "").strip()
    if not raw:
        return None
    s = raw.replace("<", "").replace("=", "").replace("p", "").replace("*", "").strip()
    if s in {"n.s.", "ns", "n.s", "-"}:
        return 1.0
    try:
        return float(s)
    except ValueError:
        return None


# ---------- 证据档 ----------
_TIER_RANK = {"1": 0, "2": 1, "3a": 2, "3b": 3, "3c": 4}


def _stronger_tier(old, new):
    """档位只升不降：实测（1/2）进来就把未查（3a/3b/3c）抬上去，反之不动。"""
    if new not in _TIER_RANK:
        return old
    if old not in _TIER_RANK:
        return new
    return new if _TIER_RANK[new] < _TIER_RANK[old] else old


# ---------- 解析目标节点 ----------
def resolve_targets(nodes: list[dict], ref: str) -> list[dict]:
    by_id = {n["id"]: n for n in nodes}
    if ref in by_id:
        return [by_id[ref]]
    hits = [n for n in nodes if (n.get("construct_code") or "") == ref]
    active = [n for n in hits if store.is_active(n)]
    pool = active or hits
    in_use = [n for n in pool if str(n.get("status", "")).lower() in {"in_use", "in-use", "model"}]
    return in_use or pool


# ---------- 应用 ----------
def apply_spec(lib: pathlib.Path, spec_path: pathlib.Path, set_dir: bool) -> int:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    study = spec.get("study") or spec_path.parent.name
    nodes = store.load_nodes(lib)
    if not nodes:
        print("库是空的，先 workbench.py init")
        return 2

    changed_nodes: dict[str, dict] = {}
    unresolved: list[str] = []

    for c in spec.get("constructs", []):
        ref = c.get("version") or c.get("construct") or c.get("code")
        targets = resolve_targets(nodes, ref) or resolve_targets(nodes, c.get("construct", ""))
        if not targets:
            unresolved.append(f"{c.get('code')} → {ref}")
            continue
        for node in targets:
            if c.get("n_items") and node.get("n_items") and int(c["n_items"]) != int(node["n_items"]):
                unresolved.append(f"{c.get('code')} 用了 {c['n_items']} 题，库内 {node['id']} 是 {node['n_items']} 题（版本不同，不写）")
                continue
            node.setdefault("measurement", [])
            node["measurement"] = [m for m in node["measurement"] if (m or {}).get("study") != study]
            node["measurement"].append({
                "study": study,
                "n_items_used": c.get("n_items"),
                "alpha": c.get("alpha"), "cr": c.get("cr"), "ave": c.get("ave"),
                "N": (spec.get("design") or {}).get("n"),
                "sample": (spec.get("design") or {}).get("sample"),
                "note": c.get("note", ""),
            })
            if not (node.get("reliability") or "").strip():
                bits = []
                for k, lab in (("alpha", "α"), ("cr", "CR"), ("ave", "AVE")):
                    if c.get(k) is not None:
                        bits.append(f"{lab}={c[k]}")
                if bits:
                    node["reliability"] = " / ".join(bits) + f"（N={spec['design'].get('n')}, {study}）"
            nodes = [n if n["id"] != node["id"] else node for n in nodes]
            changed_nodes[node["id"]] = node

    for node in changed_nodes.values():
        store.upsert_node(lib, node)

    ev_added, ev_skipped, dir_set = 0, [], 0
    edges = store.load_edges(lib)
    edge_by_key = {e["key"]: e for e in edges}

    for p in spec.get("paths", []):
        xv = resolve_targets(nodes, (spec.get("map") or {}).get(p["x"], p["x"]))
        yv = resolve_targets(nodes, (spec.get("map") or {}).get(p["y"], p["y"]))
        if not xv or not yv:
            ev_skipped.append(f"{p['x']}→{p['y']}（构念不在图里）")
            continue
        hit_any = False
        for a, b in itertools.product(xv, yv):
            if a["id"] == b["id"]:
                continue
            key = store.edge_key(a["id"], b["id"])
            edge = edge_by_key.get(key)
            if edge is None:
                continue
            hit_any = True
            edge.setdefault("evidence", [])
            edge["evidence"] = [x for x in edge["evidence"] if (x or {}).get("study") != study]
            edge["evidence"].append({
                "study": study,
                "r": p.get("r", p.get("beta")),
                "beta": p.get("beta"),
                "N": (spec.get("design") or {}).get("n"),
                "p": p.get("p"),
                "位置": p.get("where", ""),
                "kind": p.get("kind", "path"),
                "scope": p.get("scope", "construct"),
                "dir": p.get("dir"),
            })
            pv = p_numeric(p)
            if set_dir and p.get("dir") in {"+", "-"} and pv is not None and pv < 0.05:
                edge["dir"] = p["dir"]
                dir_set += 1
            edge["tier"] = _stronger_tier(edge.get("tier"), spec.get("tier"))
            store.upsert_edge(lib, edge)
            edge_by_key[key] = edge
            ev_added += 1
        if not hit_any:
            ev_skipped.append(f"{p['x']}→{p['y']}（版本对边不存在，先 build）")

    # 研究账本
    ledger = store.root(lib) / "studies.jsonl"
    rows = []
    if ledger.exists():
        for line in ledger.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    rows = [r for r in rows if r.get("study") != study]
    rows.append({
        "study": study,
        "citation": spec.get("citation", ""),
        "design": spec.get("design", {}),
        "tier": spec.get("tier", ""),
        "constructs": [{k: c.get(k) for k in ("code", "construct", "n_items", "alpha", "cr", "ave")}
                       for c in spec.get("constructs", [])],
        "paths": len(spec.get("paths", [])),
        "source_pdf": spec.get("source_pdf", ""),
        "ingested_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
    })
    ledger.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")

    print(f"[apply] {study}")
    print(f"  节点测量表现：{len(changed_nodes)} 个版本 ← {len(spec.get('constructs', []))} 个构念")
    print(f"  边证据行：新增 {ev_added} 条；方向写入 {dir_set} 条")
    if unresolved:
        print(f"  图里没有的构念：{len(unresolved)} → {', '.join(unresolved)}")
    if ev_skipped:
        print(f"  跳过的路径：{len(ev_skipped)}")
        for s in ev_skipped[:8]:
            print("    -", s)
    print("  下一步：workbench.py --project <P> build（重出视图与卡）")
    return 0


def cmd_list(lib: pathlib.Path) -> int:
    ledger = store.root(lib) / "studies.jsonl"
    if not ledger.exists():
        print("还没有消化过任何研究")
        return 0
    rows = [json.loads(l) for l in ledger.read_text(encoding="utf-8").splitlines() if l.strip()]
    for r in rows:
        d = r.get("design") or {}
        print(f"{r['study']}｜tier {r.get('tier','')}｜N={d.get('n')}｜{d.get('sample','')}"
              f"｜构念 {len(r.get('constructs', []))}｜路径 {r.get('paths',0)}")
    print(f"共 {len(rows)} 篇")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", default="demo", help="项目名或 measurement 目录")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("skeleton")
    s.add_argument("--study", required=True)
    s.add_argument("--pdf", default="")

    a = sub.add_parser("apply")
    a.add_argument("--spec", required=True)
    a.add_argument("--set-dir", action="store_true", help="把 p<.05 的路径方向写进边")

    sub.add_parser("list")
    args = ap.parse_args(argv)

    lib, _ = store.resolve(args.project)
    if args.cmd == "skeleton":
        return 0 if skeleton(lib, args.study, args.pdf) else 1
    if args.cmd == "apply":
        return apply_spec(lib, pathlib.Path(args.spec).expanduser(), args.set_dir)
    return cmd_list(lib)


if __name__ == "__main__":
    sys.exit(main())