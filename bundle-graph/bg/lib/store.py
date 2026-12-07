#!/usr/bin/env python3
"""库读写唯一通道。

三层
----
源   sources/scales/registry/*.json   跨项目共享，本模块只读
库   projects/<P>/measurement/bundle-graph/  本模块独占写入
视图 projects/<P>/measurement/bundle-wiki/   由 render.py 生成，本模块不写

库内六个文件，一个文件一个写者：
  nodes.jsonl       版本节点（含 n_items / dropped_items）
  edges.jsonl       版本对边（含 tier / scope / evidence / semantic）
  judgments.csv     逐格判读
  model.json        模型箭头（必要边唯一来源，人写）
  spec.json         项目元信息
  evidence.jsonl    A 轨检索候选（scan 产出，未入库的）
"""
from __future__ import annotations

import json
import pathlib

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/"bg-library"))


KB = _bee_kb()
ITEMS_REG = KB / "sources/scales/registry/items.json"
SOURCES_REG = KB / "sources/registry/sources.json"
SCALES_REG = KB / "sources/scales/registry"

LIB_FILES = ("nodes.jsonl", "items.jsonl", "edges.jsonl", "judgments.csv",
             "model.json", "spec.json", "evidence.jsonl")


# ---------- 路径 ----------
def resolve(target: str | pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
    """把 --project / --vault 解析成 (lib_dir, vault_dir)。

    接受：项目名（demo / 任意名）、measurement 目录、bundle-graph、
    bundle-wiki、任意上级目录。
    """
    p = pathlib.Path(target).expanduser()
    if p.name == "bundle-wiki":
        return p.parent / "bundle-graph", p
    if p.name == "bundle-graph":
        return p, p.parent / "bundle-wiki"
    if (p / "bundle-graph").is_dir():
        return p / "bundle-graph", p / "bundle-wiki"
    if (p / "bundle-wiki").is_dir():
        return p / "bundle-graph", p / "bundle-wiki"
    cand = KB / "projects" / p.name / "measurement"
    if (cand / "bundle-graph").is_dir():
        return cand / "bundle-graph", cand / "bundle-wiki"
    # 尚未建：按项目名给默认位置
    return cand / "bundle-graph", cand / "bundle-wiki"


def ensure(lib: pathlib.Path) -> pathlib.Path:
    lib.mkdir(parents=True, exist_ok=True)
    return lib


# ---------- 共享库指针 ----------
def root(lib: pathlib.Path) -> pathlib.Path:
    """数据目录。lib/LIBROOT 存在时指向全项目共用的唯一库（2026-11-20 起）。

    项目目录只留 model.json / spec.json（项目身份），四份数据文件集中在
    <KB>/measurement/bundle-graph/，新项目写一个 LIBROOT 就能接入。
    """
    lib = pathlib.Path(lib)
    ptr = lib / "LIBROOT"
    if ptr.exists():
        target = ptr.read_text(encoding="utf-8").strip()
        if target:
            return (lib / target).resolve()
    return lib


def scope(lib: pathlib.Path) -> set[str] | None:
    """项目工作集：scope.json 的 versions。没有该文件则不限定（库级操作）。"""
    p = pathlib.Path(lib) / "scope.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None
    vs = data.get("versions") if isinstance(data, dict) else data
    return set(vs) if isinstance(vs, list) else None


def item_space(lib: pathlib.Path) -> set[str] | None:
    """题项级的项目工作集：scope 里各节点的 scale_version_id（登记册的版本 slug）。"""
    sc = scope(lib)
    if sc is None:
        return None
    return {n.get("scale_version_id") for n in load_nodes(lib) if n.get("scale_version_id")}


# ---------- jsonl ----------
def _load_jsonl(p: pathlib.Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def _save_jsonl(p: pathlib.Path, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


# ---------- 节点 ----------
def load_nodes(lib: pathlib.Path) -> list[dict]:
    rows = _load_jsonl(root(lib) / "nodes.jsonl")
    sc = scope(lib)
    if sc is not None:
        rows = [r for r in rows if r.get("id") in sc]
    return sorted(rows, key=lambda r: r.get("id", ""))


def save_nodes(lib: pathlib.Path, nodes: list[dict]) -> None:
    _upsert(lib, "nodes.jsonl", nodes, "id")


def load_items(lib: pathlib.Path) -> list[dict]:
    rows = _load_jsonl(root(lib) / "items.jsonl")
    sc = item_space(lib)
    if sc is not None:
        rows = [r for r in rows if r.get("version") in sc]
    return rows


def save_items(lib: pathlib.Path, items: list[dict]) -> None:
    _upsert(lib, "items.jsonl", items, "item_id")


def upsert_node(lib: pathlib.Path, node: dict) -> dict:
    nodes = [n for n in load_nodes(lib) if n.get("id") != node.get("id")]
    nodes.append(node)
    save_nodes(lib, nodes)
    return node


# ---------- 边 ----------
def edge_key(a: str, b: str) -> str:
    return "::".join(sorted([a, b]))


RETIRED_STATUSES = {"retired", "dropped", "deprecated"}


def is_active(node: dict | None) -> bool:
    """在役版本：状态不在 RETIRED_STATUSES 里。"""
    return str((node or {}).get("status") or "").lower() not in RETIRED_STATUSES


def active_edges(lib: pathlib.Path) -> list[dict]:
    """库里的边，去掉任一端为 retired/dropped 的版本对。

    只给视图与交付包用；判读库（edges.jsonl / judgments.csv）照旧全留，作追溯。
    """
    nodes = {n["id"]: n for n in load_nodes(lib)}
    return [e for e in load_edges(lib)
            if is_active(nodes.get(e["a"])) and is_active(nodes.get(e["b"]))]


def load_edges(lib: pathlib.Path) -> list[dict]:
    rows = _load_jsonl(root(lib) / "edges.jsonl")
    sc = scope(lib)
    if sc is not None:
        rows = [r for r in rows if r.get("a") in sc and r.get("b") in sc]
    return sorted(rows, key=lambda r: r.get("key", ""))


def save_edges(lib: pathlib.Path, edges: list[dict]) -> None:
    _upsert(lib, "edges.jsonl", edges, "key")


def _upsert(lib: pathlib.Path, name: str, rows: list[dict], key: str) -> None:
    """共享库里只覆盖本项目的行，其他项目的行原样保留。"""
    dst = root(lib) / name
    if dst == pathlib.Path(lib) / name:
        _save_jsonl(dst, sorted(rows, key=lambda r: r.get(key, "")))
        return
    merged = {r.get(key): r for r in _load_jsonl(dst)}
    for r in rows:
        merged[r.get(key)] = r
    _save_jsonl(dst, sorted(merged.values(), key=lambda r: r.get(key, "")))


def get_edge(lib: pathlib.Path, a: str, b: str) -> dict | None:
    key = edge_key(a, b)
    for e in load_edges(lib):
        if e.get("key") == key:
            return e
    return None


def upsert_edge(lib: pathlib.Path, edge: dict) -> dict:
    edge.setdefault("key", edge_key(edge.get("a", ""), edge.get("b", "")))
    edges = [e for e in load_edges(lib) if e.get("key") != edge["key"]]
    edges.append(edge)
    save_edges(lib, edges)
    return edge


def drop_edge(lib: pathlib.Path, a: str, b: str) -> bool:
    """已停用：库全项目共用，直删行会删掉别的项目在用的边。停用靠节点 status。"""
    raise RuntimeError("drop_edge 已停用：库只增不减，停用请改节点 status")


# ---------- model / spec ----------
def load_model(lib: pathlib.Path) -> dict:
    p = lib / "model.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save_model(lib: pathlib.Path, model: dict) -> None:
    (lib / "model.json").write_text(
        json.dumps(model, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def load_spec(lib: pathlib.Path) -> dict:
    p = lib / "spec.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {}


def save_spec(lib: pathlib.Path, spec: dict) -> None:
    (lib / "spec.json").write_text(
        json.dumps(spec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# ---------- 骨架 ----------
def ensure_skeleton(lib: pathlib.Path) -> int:
    """按库内节点补全版本对：跨构念 = cross，同构念不同版本 = self，自环 = loop。

    只补缺、不覆盖已有边。返回新增条数。
    """
    nodes = load_nodes(lib)
    edges = {e.get("key"): e for e in load_edges(lib)}
    code_of = {n["id"]: (n.get("construct_code") or n["id"].split("-")[0]) for n in nodes}
    ids = sorted(code_of)
    added = 0
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            key = edge_key(a, b)
            if key in edges:
                continue
            typ = "cross" if code_of[a] != code_of[b] else "self"
            edges[key] = {"key": key, "a": a, "b": b, "type": typ, "tier": "3a",
                          "dir": "?", "predicted_null": None, "evidence": [],
                          "semantic": None, "note": ""}
            added += 1
    for n in ids:
        key = edge_key(n, n)
        if key in edges:
            continue
        edges[key] = {"key": key, "a": n, "b": n, "type": "loop", "tier": "3a",
                      "dir": "?", "predicted_null": None, "evidence": [],
                      "semantic": None, "note": ""}
        added += 1
    if added:
        save_edges(lib, list(edges.values()))
    return added


# ---------- 源（只读） ----------
def load_registry_items() -> dict[str, list[dict]]:
    if not ITEMS_REG.exists():
        return {}
    data = json.loads(ITEMS_REG.read_text(encoding="utf-8"))
    items = data if isinstance(data, list) else data.get("items", [])
    out: dict[str, list[dict]] = {}
    for it in items:
        out.setdefault(it.get("scale_version_id") or it.get("version_id") or "", []).append(it)
    for v in out.values():
        v.sort(key=lambda x: x.get("order") or 0)
    return out


def load_registry_sources() -> dict[str, dict]:
    if not SOURCES_REG.exists():
        return {}
    data = json.loads(SOURCES_REG.read_text(encoding="utf-8"))
    rows = data if isinstance(data, list) else data.get("sources", [])
    return {r.get("cite_key", ""): r for r in rows if r.get("cite_key")}


def items_of(by_version: dict, vid: str, node: dict) -> list[dict]:
    """节点实际入卷的题：registry 全题减 dropped_items。"""
    allitems = by_version.get(vid or "", [])
    dropped = set((node or {}).get("dropped_items") or [])
    kept = [it for it in allitems if it.get("item_id") not in dropped]
    if kept:
        return kept
    n = int((node or {}).get("n_items") or 0)
    return allitems[:n] if n else allitems