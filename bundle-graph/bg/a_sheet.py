#!/usr/bin/env python3
"""A 轨 REF 清单：一条边一张表，一行一条文献。

B 轨一条边挂一张题×题语义表；A 轨同一条边挂一张「已被测量过的东西」的 REF 表。
口径（十列 / 三档 / 什么能挂边）见 references/a-track-rules.md。

表落点：<vault>/evidence/a_sheets/<A>__<B>.csv

用法：
  python3 a_sheet.py --vault <bundle-wiki> --all          # 全量出表（已有内容不覆盖，只补新 evidence 行）
  python3 a_sheet.py --vault <bundle-wiki> --pair A::B    # 单条边
  python3 a_sheet.py --vault <bundle-wiki> --check        # 报缺项与漂移，不改文件
"""
from __future__ import annotations

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import store  # noqa: E402
from render import full_citation, load_sources  # noqa: E402

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/"bg-library"))


HEADER = ["ref", "citation", "doi", "constructs", "version_scope", "sample", "n",
          "reported", "es_type", "r", "tier", "evidence", "pdf", "library", "note"]

TIER_NOTE = {"1": "实测", "2": "间接", "3": "未查"}
PDF_ROOT = _bee_kb() / "sources"


# ---------- 路径与读写 ----------
def sheet_dir(vault: Path) -> Path:
    return vault / "evidence" / "a_sheets"


def sheet_path(vault: Path, a: str, b: str) -> Path:
    return sheet_dir(vault) / f"{a}__{b}.csv"


LOG_TPL = """# {a} × {b} · 检索记录

生成时间：{ts}
时效等级：30d
重核条件：开放检索库额度恢复、该边版本增删、入表文献入库后回填

## 1 检索对象

- 边：`{a}` × `{b}`
- 两端构念族：{a_code} × {b_code}
- 要判的事：这两捆题是否被人放在同一个模型里测过（不是这两捆题是否同义）

## 2 检索式与排除词

先写式子再搜，跑完不改式。命中数照实记，0 命中也要留档。

| 序 | 库 | 检索式 | 命中 | 入表 |
|---|---|---|---|---|
| 1 |  |  |  |  |

**排除词**（开工前定好，不在结果里挑了再补）

-

## 3 逐篇筛选

| REF | 标题 | 判为 | 为什么 |
|---|---|---|---|

## 4 本边结论

"""


def log_path(p: Path) -> Path:
    return p.with_suffix(".log.md")


def write_log_stub(p: Path, a: str, b: str, a_code: str, b_code: str) -> None:
    lp = log_path(p)
    if lp.exists():
        return
    lp.parent.mkdir(parents=True, exist_ok=True)
    lp.write_text(LOG_TPL.format(
        a=a, b=b, a_code=a_code, b_code=b_code,
        ts=datetime.now().strftime("%Y-%m-%d %H:%M")), encoding="utf-8")


def read_sheet(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with p.open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f)]


def write_sheet(p: Path, rows: list[dict]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEADER)
        w.writeheader()
        for r in rows:
            w.writerow({k: (r.get(k) or "") for k in HEADER})


# ---------- 由 evidence[] 铺行 ----------
def row_from_evidence(ev: dict, a_code: str, b_code: str, sources: dict, edge_tier: str = "") -> dict:
    study = str(ev.get("study") or "").strip()
    rec = sources.get(study)
    r = ev.get("r")
    where = str(ev.get("位置") or ev.get("anchor") or "").strip()
    outside = "库外待入库" in where
    where = where.replace("库外待入库；", "").replace("库外待入库", "").strip(" ；")
    note = str(ev.get("note") or "").strip()
    if outside and not note:
        note = "库外待入库"
    canon = ((rec or {}).get("files") or {}).get("canonical") or ""
    return {
        "ref": study,
        "citation": full_citation(rec) if rec else "",
        "doi": str((rec or {}).get("doi") or "").strip(),
        "constructs": f"{a_code} × {b_code}",
        "version_scope": str(ev.get("scope") or "").strip(),
        "sample": str(ev.get("sample") or "").strip(),
        "n": "" if (ev.get("n") if ev.get("n") is not None else ev.get("N")) in (None, "")
        else str(ev.get("n") if ev.get("n") is not None else ev.get("N")).strip(),
        "reported": "" if r in (None, "") else f"r={r}",
        "es_type": "r" if r not in (None, "") else "",
        "r": "" if r in (None, "") else str(r).strip(),
        "tier": edge_tier if edge_tier in ("1", "2") else "",
        "evidence": where,
        "pdf": str(PDF_ROOT / canon) if canon else "",
        "library": study if rec else "库外待入库",
        "note": note,
    }


def build(vault: Path, pairs: list[tuple[str, str]] | None = None, force: bool = False) -> dict:
    lib, vdir = store.resolve(vault)
    edges = {tuple(sorted((e["a"], e["b"]))): e for e in store.active_edges(lib)}
    nodes = {n["id"]: n for n in store.load_nodes(lib)}
    sources = load_sources()

    # pairs 可以是版本 id 对，也可以是构念码对（arrow_pairs 给的就是码对）
    if pairs:
        by_code: dict[str, list[str]] = {}
        for nid, n in nodes.items():
            by_code.setdefault((n.get("construct_code") or "").upper(), []).append(nid)
        expanded = []
        for x, y in pairs:
            if x in nodes and y in nodes:
                expanded.append(tuple(sorted((x, y))))
                continue
            for a in by_code.get(str(x).upper(), []):
                for b in by_code.get(str(y).upper(), []):
                    expanded.append(tuple(sorted((a, b))))
        targets = sorted(set(expanded))
    else:
        targets = sorted(edges)
    stats = {"edges": 0, "new": 0, "rows": 0}
    for key in targets:
        e = edges.get(key)
        if not e:
            continue
        a, b = key
        p = sheet_path(vdir, a, b)
        rows = read_sheet(p)
        # 表里旧行若已入库（ref 带「库外｜」前缀或 library 列仍写库外），就地刷新，避免同一篇出两行
        for row in rows:
            key_ref = str(row.get("ref") or "").replace("库外|", "").replace("库外｜", "").strip()
            rec = sources.get(key_ref)
            if not key_ref or not rec:
                continue
            row["ref"] = key_ref
            row["library"] = key_ref
            row["citation"] = str(row.get("citation") or "").strip() or full_citation(rec)
            row["doi"] = str(row.get("doi") or "").strip() or str(rec.get("doi") or "").strip()
            canon = (rec.get("files") or {}).get("canonical") or ""
            if canon and not str(row.get("pdf") or "").strip():
                row["pdf"] = str(PDF_ROOT / canon)
            if str(row.get("note") or "").strip() == "库外待入库":
                row["note"] = ""
        have = {r["ref"] for r in rows if r.get("ref")}
        a_code = nodes.get(a, {}).get("construct_code") or a
        b_code = nodes.get(b, {}).get("construct_code") or b
        added = 0
        etier = str(e.get("tier") or "")
        for ev in e.get("evidence") or []:
            row = row_from_evidence(ev, a_code, b_code, sources, etier)
            if not row["ref"] or row["ref"] in have:
                continue
            rows.append(row)
            have.add(row["ref"])
            added += 1
        # 同一 cite-key 只留一行（旧版曾因「库外｜」前缀重复）；空字段互相补齐
        merged: dict[str, dict] = {}
        order: list[str] = []
        for row in rows:
            k = str(row.get("ref") or "").replace("库外|", "").replace("库外｜", "").strip()
            if not k:
                continue
            if k not in merged:
                merged[k] = dict(row, ref=k)
                order.append(k)
            else:
                for f, v in row.items():
                    if str(v or "").strip() and not str(merged[k].get(f) or "").strip():
                        merged[k][f] = v
        rows = [merged[k] for k in order]
        # 边已有档位而表里那行还空着：补上（不覆盖已有值）
        for row in rows:
            if not str(row.get("tier") or "").strip() and etier in ("1", "2"):
                row["tier"] = etier
        write_sheet(p, rows)
        write_log_stub(p, a, b, a_code, b_code)
        stats["edges"] += 1
        stats["new"] += added
        stats["rows"] += len(rows)
    return stats


# ---------- 盘点 ----------
def collect(vault: Path) -> dict[tuple[str, str], dict]:
    """每条 active 边的 A 轨表状态。供 arrows / pack / plan 复用。"""
    lib, vdir = store.resolve(vault)
    sources = load_sources()
    edges = {tuple(sorted((e["a"], e["b"]))): e for e in store.active_edges(lib)}
    out = {}
    for key, e in edges.items():
        p = sheet_path(vdir, *key)
        rows = read_sheet(p)
        t1 = sum(1 for r in rows if str(r.get("tier")).strip() == "1")
        t2 = sum(1 for r in rows if str(r.get("tier")).strip() == "2")
        # 缺全引只针对已判实测/间接的行；tier 3（未查/概念档）不强制全引
        no_cit = sum(1 for r in rows
                     if r.get("ref") and str(r.get("tier")).strip() in ("1", "2")
                     and not str(r.get("citation")).strip())
        outside = sum(1 for r in rows if "库外" in str(r.get("library")))
        # 可入元分析：有 r 与 N 两格数值
        anal = sum(1 for r in rows
                   if str(r.get("r") or "").strip() and str(r.get("n") or "").strip())
        # 已判实测/间接、但数值不全 → 元分析缺口
        gaps = sum(1 for r in rows
                   if str(r.get("tier")).strip() in ("1", "2")
                   and not (str(r.get("r") or "").strip() and str(r.get("n") or "").strip()))
        hooked = {str(ev.get("study") or "").replace("库外|", "").replace("库外｜", "").strip()
                  for ev in (e.get("evidence") or [])}
        sheet_refs = {str(r["ref"]).replace("库外|", "").replace("库外｜", "").strip()
                      for r in rows if r.get("ref")}
        # 只把已判实测/间接的在库行算作「该挂而没挂」；tier 3 与库外行本就不挂边
        inlib_refs = {str(r["ref"]).replace("库外|", "").replace("库外｜", "").strip()
                      for r in rows
                      if r.get("ref") and str(r.get("tier")).strip() in ("1", "2")}
        inlib_refs = {r for r in inlib_refs if r in sources}
        out[key] = {
            "has_sheet": p.exists(),
            "has_log": log_path(p).exists(),
            "path": p,
            "rows": len(rows),
            "tier1": t1,
            "tier2": t2,
            "no_citation": no_cit,
            "outside": outside,
            "analyzable": anal,
            "num_gap": gaps,
            "unhooked": sorted(inlib_refs - hooked),   # 表里有且在库、库里没挂
            "unlisted": sorted(hooked - sheet_refs),   # 库里挂了、表里没有
        }
    return out


def check(vault: Path, strict: bool = False, pairs: list[tuple[str, str]] | None = None) -> int:
    lib, vdir = store.resolve(vault)
    info = collect(vault)
    if pairs:
        nodes = {n["id"]: n for n in store.load_nodes(lib)}
        by_code: dict[str, set[str]] = {}
        for nid, n in nodes.items():
            by_code.setdefault((n.get("construct_code") or "").upper(), set()).add(nid)
        keep = set()
        for x, y in pairs:
            if x in nodes and y in nodes:
                keep.add(tuple(sorted((x, y))))
                continue
            for a in by_code.get(str(x).upper(), []):
                for b in by_code.get(str(y).upper(), []):
                    keep.add(tuple(sorted((a, b))))
        info = {k: v for k, v in info.items() if k in keep}
    if not info:
        print("[a-sheet] 没有 active 边")
        return 0

    head = ["边", "表", "检索记录", "行", "tier1", "tier2", "缺全引", "库外", "未挂库", "缺行", "可入元分析", "缺数值"]
    body = []
    bad = 0
    for key in sorted(info):
        d = info[key]
        drift = len(d["unhooked"]) + len(d["unlisted"])
        flag = "—" if not d["has_sheet"] else str(d["rows"])
        body.append([f"{key[0]}×{key[1]}", "有" if d["has_sheet"] else "无",
                     "有" if d.get("has_log") else "无", flag,
                     str(d["tier1"]), str(d["tier2"]), str(d["no_citation"]),
                     str(d["outside"]), str(len(d["unhooked"])), str(len(d["unlisted"])),
                     str(d["analyzable"]), str(d["num_gap"])])
        if not d["has_sheet"] or drift or d["no_citation"]:
            bad += 1

    widths = [max(_w(head[i]), *(_w(r[i]) for r in body)) for i in range(len(head))]
    print("  ".join(_pad(head[i], widths[i]) for i in range(len(head))).rstrip())
    print("  ".join("-" * w for w in widths))
    for r in body:
        print("  ".join(_pad(r[i], widths[i]) for i in range(len(head))).rstrip())

    n = len(info)
    with_sheet = sum(1 for d in info.values() if d["has_sheet"])
    rows = sum(d["rows"] for d in info.values())
    t1 = sum(d["tier1"] for d in info.values())
    t2 = sum(d["tier2"] for d in info.values())
    outside = sum(d["outside"] for d in info.values())
    print()
    anal = sum(d["analyzable"] for d in info.values())
    gaps = sum(d["num_gap"] for d in info.values())
    print(f"A 轨 REF 表：{with_sheet}/{n} 条边有表 ｜ 共 {rows} 行 ｜ tier1 {t1} ｜ tier2 {t2} ｜ 库外 {outside} ｜ 有问题 {bad} 条边")
    print(f"元分析底料：可入分析（r+N 齐全）{anal} 行 ｜ 判了档但缺数值 {gaps} 行")
    if t1 or t2:
        print("提示：表里 tier1/2 的行必须能用 `add-edge --tier --study` 回挂到库；未挂库的行不算实证档。")
    if strict and bad:
        return 1
    return 0


def _w(s: str) -> int:
    return sum(2 if ord(c) > 127 else 1 for c in str(s))


def _pad(s: str, width: int) -> str:
    return str(s) + " " * max(0, width - _w(s))


# ---------- CLI ----------
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="A 轨 REF 清单（一条边一张表）")
    ap.add_argument("--vault", required=True)
    ap.add_argument("--pair", help="A::B（版本 id）")
    ap.add_argument("--all", action="store_true", help="所有 active 边")
    ap.add_argument("--check", action="store_true", help="只报缺项与漂移，不写文件")
    ap.add_argument("--strict", action="store_true", help="配合 --check：有问题返回 1")
    ap.add_argument("--force", action="store_true", help="有表也重写（会覆盖手填内容，慎用）")
    a = ap.parse_args(argv)

    vault = Path(a.vault).expanduser()
    if a.check:
        return check(vault, a.strict)
    if not a.pair and not a.all:
        print("要出表请指定 --pair A::B 或 --all（必要边请用 `workbench.py --project <P> a-sheet`）")
        return 2

    pairs = None
    if a.pair:
        parts = [x.strip() for x in a.pair.split("::") if x.strip()]
        if len(parts) != 2:
            sys.exit("[fail] --pair 要写成 A::B")
        pairs = [tuple(sorted(parts))]
    st = build(vault, pairs, force=a.force)
    print(f"[a-sheet] {st['edges']} 条边 ｜ 新增 {st['new']} 行 ｜ 表内共 {st['rows']} 行 → {sheet_dir(store.resolve(vault)[1])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())