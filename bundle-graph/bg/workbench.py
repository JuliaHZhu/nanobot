#!/usr/bin/env python3
"""捆捆关系图工作台。只做调度：读库、算数、输出；写库一律经 lib/store。

四组命令
  建  import（导入 registry 版本）新增构念 / 版本：add-version, import
  A 轨 证据：add-edge（有实测就挂）, scan（库外检索，产出候选）
  B 轨 题级判读：plan / sample / walk / judge / migrate / seed
  出 算数、选版、重建视图、交付：count / arrows / overview / select / build / check / brief / pack

分层：库 = projects/<P>/measurement/bundle-graph（唯一可写）；视图 = bundle-wiki。
判读只写库；judge/*.csv 与边卡 semantic 都是库的渲染物，删了重跑 rebuild 就回来。

用法
  python3 workbench.py --project demo select --construct A
  python3 workbench.py --project demo plan
  python3 workbench.py --project demo judge --pair A-Fake2020-2::B-Fake2021-3
  python3 workbench.py --project demo build
  python3 workbench.py overview
"""
from __future__ import annotations

import argparse
import csv
import json
import pathlib
import random
import re
import subprocess
import sys
import unicodedata

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import a_sheet as AS  # noqa: E402
import judgments as JB  # noqa: E402
from lib import profile, store  # noqa: E402
from render import (  # noqa: E402
    KB,
    ITEMS_REG,
    SOURCES_REG,
    full_citation,
    items_of,
    load_items,
    load_sources,
    read_card,
    write_card,
)

VERDICTS = JB.VERDICTS

# 这台机器的 python3 可能没有 PY（deb 包装 / uv shim），子进程一律用这个
PY = sys.executable or "python3"

# 命令分组：一个内核 + 四个 CLI 入口，入口之间只差这张表。
# 三个 skill（menu / a-track / b-track）各自对应一张白名单，命令实现只有这一份。
COMMAND_GROUPS = {
    "q": ("count", "gate", "plan", "overview", "arrows", "versions", "select", "brief", "pack"),
    "b": ("plan", "sample", "walk", "judge", "seed", "b-report", "export", "matrix"),
    "a": ("a-sheet", "add-edge", "ingest-study", "pack"),
    "k": ("add-version", "migrate", "build"),
}
ALL_COMMANDS = tuple(dict.fromkeys(c for group in COMMAND_GROUPS.values() for c in group))

# 模型内 7 条箭头：判读优先级最高，改优先级只改这一处
MODEL_ARROWS = [tuple(x) for x in profile.get("arrows")]

HEADER = JB.SHEET_HEADER
src_label = JB.src_label


def parse_n(s: str) -> int:
    m = re.fullmatch(r"\s*(\d+)\s*[x*×]\s*(\d+)\s*", s)
    if m:
        return int(m.group(1)) * int(m.group(2))
    return int(s)


def load_nodes(vault: pathlib.Path) -> list[dict]:
    """节点从库读（vault 只是视图）。传 vault 或 lib 都能解析。"""
    lib, _ = store.resolve(vault)
    return store.load_nodes(lib)


def _lib(vault: pathlib.Path) -> pathlib.Path:
    return store.resolve(vault)[0]


def edge_key(a: str, b: str) -> str:
    return "::".join(sorted([a, b]))


def edge_exists(vault: pathlib.Path, a: str, b: str) -> bool:
    return store.get_edge(_lib(vault), a, b) is not None


def edge_path(vault: pathlib.Path, a: str, b: str) -> pathlib.Path:
    """仅用于显示：库内该边对应的视图工卡路径。读写一律走 store。"""
    lib, vdir = store.resolve(vault)
    key = "::".join(sorted([a, b]))
    return vdir / "edges" / f"{key.replace('::', '__')}.md"


def resolve_pairs(vault: pathlib.Path, pair: str | None, nodes: list[dict]) -> list[tuple[str, str]]:
    if not pair:
        return []
    if "::" in pair:
        a, b = pair.split("::")
        return [(a, b)] if edge_exists(vault, a, b) else []
    codes = [c.strip().upper() for c in re.split(r"[-×*]", pair) if c.strip()]
    if len(codes) != 2:
        return []
    out = []
    for x, y in [codes]:
        for na in [n for n in nodes if n.get("construct_code") == x]:
            for nb in [n for n in nodes if n.get("construct_code") == y]:
                if na["id"] == nb["id"]:
                    continue
                if edge_exists(vault, na["id"], nb["id"]):
                    out.append((na["id"], nb["id"]))
    # 两个版本都在用时优先只取在用的那对
    inuse = [p for p in out if all(n.get("status") == "in_use" for n in nodes if n["id"] in p)]
    return inuse or out


def cmd_count(args) -> int:
    """组合数口径：跨构念版本对的全集（铺开量上限，不是必要边）。

    必要边以模型箭头为准，见 `arrows`；同构念互配与自环单列、不计入。
    """
    vault = pathlib.Path(args.vault).expanduser()
    nodes = load_nodes(vault)
    dropped = [n for n in nodes if not store.is_active(n)]
    nodes = active_nodes(nodes)
    if not nodes:
        print("没有结点卡", file=sys.stderr)
        return 1
    by: dict[str, list[dict]] = {}
    for n in nodes:
        by.setdefault(n.get("construct_code") or n["id"].split("-")[0], []).append(n)

    def n_items(n: dict) -> int:
        return int(n.get("n_items") or 0)

    codes = sorted(by)
    V = len(nodes)
    whole = V * (V - 1) // 2
    cross_e = cross_g = self_e = self_g = 0
    rows = []
    for i, ca in enumerate(codes):
        na, sa = len(by[ca]), sum(n_items(n) for n in by[ca])
        for cb in codes[i + 1:]:
            nb, sb = len(by[cb]), sum(n_items(n) for n in by[cb])
            cross_e += na * nb
            cross_g += sa * sb
            rows.append((ca, cb, na, nb, na * nb, sa * sb))
        self_e += na * (na - 1) // 2
        self_g += int((sa ** 2 - sum(n_items(n) ** 2 for n in by[ca])) / 2)
    sn = sum(len(v) for v in by.values())
    sq = sum(len(v) ** 2 for v in by.values())
    S = sum(n_items(n) for n in nodes)
    SQc = sum(sum(n_items(n) for n in v) ** 2 for v in by.values())

    print(f"结点 {V} / 构念 {len(codes)}" + (f"（另有停用 {len(dropped)} 个，未计入）" if dropped else ""))
    print(f"全组合 C({V},2) = {whole} 条 / {cross_g + self_g} 格（不含自环；含自环 {cross_g + self_g + S}）")
    print(f"跨构念全集（铺开量上限，非必要边）= {cross_e} 条 / {cross_g} 格")
    print(f"  恒等式 [({sn})² − {sq}] / 2 = ({sn ** 2} − {sq}) / 2 = {cross_e}")
    print(f"  同式在题级（用构念题数平方和）[({S})² − {SQc}] / 2 = {cross_g}")
    print(f"同构念互配 = {self_e} 条 / {self_g} 格（选版用，不计入必要边）")
    print(f"自环 = {V} 条（信度位，不计入）")
    if args.expand:
        print("\n按构念对展开：")
        print(f"{'对':<12}{'版数':>8}{'边':>5}{'格':>8}")
        for ca, cb, na, nb, e, g in rows:
            print(f"{ca+'×'+cb:<12}{f'{na}×{nb}':>8}{e:>5}{g:>8}")
        print(f"{'合计':<12}{'':>8}{cross_e:>5}{cross_g:>8}")
    return 0


def active_nodes(nodes: list[dict]) -> list[dict]:
    """停用版本（retired / dropped / deprecated）不参与必要边与闸门计数。"""
    return [n for n in nodes if store.is_active(n)]


def necessary_edges(vault: pathlib.Path, nodes: list[dict], arrows=None) -> list[dict]:
    """必要边 = 模型箭头上的跨构念版本对。

    arrows=None 时退成全组合（C(n,2) 的跨构念版本对），只用于对照，不作主口径。
    同构念不互配、自环不算；retired / dropped 版本不参与。
    """
    nodes = active_nodes(nodes)
    by: dict[str, list[dict]] = {}
    for n in nodes:
        by.setdefault(n.get("construct_code") or n["id"].split("-")[0], []).append(n)
    codes = sorted(by)
    wanted = {tuple(sorted(x)) for x in arrows} if arrows else None
    jrows = JB.load(vault)
    out = []
    for i, ca in enumerate(codes):
        for cb in codes[i + 1:]:
            if wanted is not None and (ca, cb) not in wanted:
                continue
            for na in by[ca]:
                for nb in by[cb]:
                    fm = store.get_edge(_lib(vault), na["id"], nb["id"]) or {}
                    ev = fm.get("evidence")
                    ev = ev if isinstance(ev, list) else ([ev] if ev else [])
                    s = JB.summary(jrows, na["id"], nb["id"])
                    out.append({
                        "key": "::".join(sorted([na["id"], nb["id"]])),
                        "a": na["id"], "b": nb["id"], "ca": ca, "cb": cb,
                        "cells": int(na.get("n_items") or 0) * int(nb.get("n_items") or 0),
                        "tier": str(fm.get("tier") or "3a"),
                        "judged": s["n_judged"] if s else 0, "evidence": ev,
                    })
    return out


def load_model(vault: pathlib.Path) -> dict:
    """模型箭头只从库的 model.json 读。没有就报 missing，不拿任何项目当默认。"""
    lib, _ = store.resolve(vault)
    mf = lib / "model.json"
    if mf.exists():
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
            return {"arrows": data.get("arrows") or {}, "source": "model.json",
                    "moderators": data.get("moderators") or [],
                    "antecedents": data.get("antecedents"),
                    "estimated": data.get("estimated") or []}
        except Exception:
            pass
    return {"arrows": {}, "source": "missing", "moderators": []}


def arrow_pairs(model: dict) -> list[tuple[str, str]]:
    """模型里的跨构念版本对：arrows（带假设编号）+ estimated（只估计、不作假设）。"""
    out = []
    for k in (model.get("arrows") or {}):
        parts = [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]
        if len(parts) == 2:
            out.append(tuple(sorted(parts)))
    for k in (model.get("estimated") or []):
        if isinstance(k, (list, tuple)) and len(k) == 2:
            out.append(tuple(sorted(str(x).strip() for x in k)))
            continue
        parts = [x.strip() for x in str(k).replace("→", "-").replace("::", "-").split("-") if x.strip()]
        if len(parts) == 2:
            out.append(tuple(sorted(parts)))
    return out


def split_key(k: str) -> list[str]:
    return [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]


def arrow_closure(arrows: dict, antecedents: list[str] | None = None) -> dict[tuple[str, str], list[str]]:
    """箭头 → 必要边：前因节点只管直接下游，其余节点管到链路尽头。

    antecedents 显式列出「前因」构念（只对下一环负责）；不给就按图结构推断
    （无入边的当前因），并在 gate 里提示补齐。中介不单独建边，由链条承载。
    """
    adj: dict[str, set[str]] = {}
    nodes: set[str] = set()
    for k in arrows:
        parts = split_key(k)
        if len(parts) != 2 or parts[0] == parts[1]:
            continue
        a, b = parts
        adj.setdefault(a, set()).add(b)
        nodes.update([a, b])
    if antecedents is None:
        sources = nodes - {b for bs in adj.values() for b in bs}
    else:
        sources = {str(x).strip() for x in antecedents}
    out: dict[tuple[str, str], list[str]] = {}
    for n in sorted(nodes):
        if n in sources:
            paths = [[n, y] for y in sorted(adj.get(n, ()))]
        else:
            paths, stack = [], [[n, y] for y in sorted(adj.get(n, ()))]
            while stack:
                p = stack.pop()
                paths.append(p)
                for z in sorted(adj.get(p[-1], ())):
                    if z not in p:
                        stack.append(p + [z])
        for p in paths:
            out.setdefault(tuple(sorted([p[0], p[-1]])), p)
    return out


NODE_REQUIRED = ("id", "construct", "construct_code", "source", "cite_key",
                 "scale_version_id", "n_items", "level", "status")


def run_gate(vault: pathlib.Path) -> dict:
    """开判前三道闸：P1 构念与版本 / P2 假设 / P3 展开边。P0 缺项拦写库。"""
    nodes = active_nodes(load_nodes(vault))
    model = load_model(vault)
    arrows = model.get("arrows") or {}
    mods = model.get("moderators") or []
    ante = model.get("antecedents")
    codes = {n.get("construct_code") for n in nodes if n.get("construct_code")}
    p0: list[str] = []
    p1: list[str] = []

    # P1 构念与版本
    if not nodes:
        p0.append("P1：库里 0 个版本节点")
    for n in nodes:
        no_bib = n.get("source_status") in ("author-built", "transcribed")
        req = [f for f in NODE_REQUIRED if f != "cite_key"] if no_bib else NODE_REQUIRED
        miss = [f for f in req if not str(n.get(f) or "").strip()]
        if miss:
            p0.append(f"P1：{n.get('id')} 缺 {','.join(miss)}")
        if n.get("source_status") == "author-built":
            p1.append(f"P1：{n.get('id')} 题面作者自建（{n.get('source') or '无外部来源'}），A 轨无 bibliographic 锚")
        elif n.get("source_status") == "transcribed":
            p1.append(f"P1：{n.get('id')} 题面为二手转述（{n.get('source') or '无来源'}），源 PDF 未在库，verbatim 待回核")
        if not int(n.get("n_items") or 0):
            p0.append(f"P1：{n.get('id')} n_items 为空或 0")

    # P2 假设（模型可选：库为多个模型共用，没有模型也照常判题、写库）
    no_model = not arrows
    seen: dict[str, str] = {}
    for k, h in arrows.items():
        parts = split_key(k)
        if len(parts) != 2:
            p0.append(f"P2：箭头键不合法 {k}")
            continue
        for c in parts:
            if c not in codes:
                p0.append(f"P2：箭头 {k} 的 {c} 不在库内节点里")
        hv = str(h or "").strip()
        if not hv:
            p0.append(f"P2：箭头 {k} 没写假设编号")
        elif hv in seen:
            seen[hv].append(k)
        else:
            seen[hv] = [k]
    for i, m in enumerate(mods):
        var = str(m.get("variable") or "").strip()
        path = split_key(m.get("path") or "")
        hv = str(m.get("hypothesis") or "").strip()
        if not var or var not in codes:
            p0.append(f"P2：调节 #{i+1} 的 variable「{var}」不在库内节点里")
        if len(path) != 2 or path[0] not in codes or path[1] not in codes:
            p0.append(f"P2：调节 #{i+1} 的 path「{m.get('path')}」不是库内两端")
        if not hv:
            p0.append(f"P2：调节 #{i+1} 没写假设编号")
        elif hv in seen:
            seen[hv].append(f"调节#{i+1}")
        else:
            seen[hv] = [f"调节#{i+1}"]

    # P3 展开边
    for h, ks in seen.items():
        kinds = {k.startswith("调节") for k in ks}
        if len(kinds) > 1:
            p0.append(f"P2：假设编号 {h} 同时用在路径与调节上（{' / '.join(ks)}）")
    closure = arrow_closure(arrows, ante)
    direct = {tuple(sorted(split_key(k))) for k in arrows if len(split_key(k)) == 2}
    est_pairs = set()
    for k in (model.get("estimated") or []):
        if isinstance(k, (list, tuple)) and len(k) == 2:
            est_pairs.add(tuple(sorted(str(x).strip() for x in k)))
        elif len(split_key(k)) == 2:
            est_pairs.add(tuple(sorted(split_key(k))))
    for a, b in sorted(est_pairs):
        for c in (a, b):
            if c not in codes:
                p0.append(f"P2：estimated 里的「{c}」不在库内节点里")
    if est_pairs:
        p3_notes_est = ("额外 " + str(len(est_pairs)) + " 条估计边（只估计、不作假设）："
                        + "、".join("-".join(p) for p in sorted(est_pairs)))
    else:
        p3_notes_est = ""
    direct = direct | est_pairs
    missing = sorted(set(closure) - direct)
    if not no_model:
        if ante is None:
            p0.append("P2：model.json 没写 antecedents（哪些构念是「前因、只对下一环负责」）")
        elif not isinstance(ante, list):
            p0.append("P2：antecedents 必须是构念代码数组")
        else:
            for c in ante:
                if str(c).strip() not in codes:
                    p0.append(f"P2：antecedents 里的「{c}」不在库内节点里")
    p3_notes: list[str] = []
    if no_model:
        p3_notes.append("无模型：按库级视图跑，任何跨构念版本对都可判，不校验假设编号与必要边")
    if est_pairs:
        p3_notes.append(p3_notes_est + "（计入必要边与判读格数）")
    if missing:
        p3_notes.append(f"闭包比直接箭头多 {len(missing)} 条 → "
                        + "、".join("-".join(p) for p in missing)
                        + "（无假设编号，按链条承载处理，不计入必要边）")
    by: dict[str, list[dict]] = {}
    for n in nodes:
        by.setdefault(n.get("construct_code") or "", []).append(n)
    pairs = cells = 0
    for a, b in direct:
        if a == b:
            continue
        for na in by.get(a, []):
            for nb in by.get(b, []):
                pairs += 1
                cells += int(na.get("n_items") or 0) * int(nb.get("n_items") or 0)
    mod_cells = 0
    for m in mods:
        var = str(m.get("variable") or "").strip()
        for c in split_key(m.get("path") or ""):
            for nv in by.get(var, []):
                for nn in by.get(c, []):
                    if nv["id"] != nn["id"]:
                        mod_cells += int(nv.get("n_items") or 0) * int(nn.get("n_items") or 0)
    return {
        "p0": p0, "p1": p1, "p3_notes": p3_notes,
        "constructs": len({n.get("construct_code") for n in nodes}),
        "versions": len(nodes), "items": sum(int(n.get("n_items") or 0) for n in nodes),
        "arrows": len(arrows), "uniq_hyp": len(seen), "moderators": len(mods),
        "multi": {h: ks for h, ks in seen.items() if len(ks) > 1},
        "mediation": len(missing),
        "closure": len(closure), "pairs": pairs, "cells": cells, "mod_cells": mod_cells,
        "missing": missing,
    }


def cmd_gate(args) -> int:
    vault = pathlib.Path(args.vault).expanduser()
    g = run_gate(vault)
    print(f"【P1 构念与版本】{g['constructs']} 构念 / {g['versions']} 版本 / {g['items']} 题")
    print(f"【P2 假设】箭头 {g['arrows']} 条 + 调节 {g['moderators']} 条，假设编号合计 {g['uniq_hyp']} 个" + ("（无模型视图）" if not g['arrows'] else ""))
    for h, ks in g["multi"].items():
        print(f"  · {h} 承载 {len(ks)} 段：{' / '.join(ks)}")
    print(f"【P3 展开边】箭头 {g['arrows']} → 闭包 {g['closure']}；版本对 {g['pairs']} / 计划 {g['cells']} 格；调节 {g['mod_cells']} 格")
    for x in g["p3_notes"]:
        print(f"  · {x}")
    for x in g["p0"]:
        print(f"  ✗ {x}")
    for x in g["p1"]:
        print(f"  ! {x}")
    print(f"P0 缺项 {len(g['p0'])}，P1 待补 {len(g['p1'])}")
    return 0 if not g["p0"] else 1


def cmd_plan(args) -> int:
    """必要边的两轨进度：A 轨有实测就挂研究，B 轨没实测就逐句核。"""
    vault = pathlib.Path(args.vault).expanduser()
    nodes = load_nodes(vault)
    model = load_model(vault)
    pairs = arrow_pairs(model)
    rows = necessary_edges(vault, nodes, pairs)
    all_rows = necessary_edges(vault, nodes)
    arrows = {tuple(sorted(x)) for x in pairs}
    label = "库级版本对" if not pairs else "必要边"
    for r in rows:
        r["model"] = tuple(sorted([r["ca"], r["cb"]])) in arrows
        r["a_done"] = r["tier"] in ("1", "2") or bool(r["evidence"])
    rows.sort(key=lambda r: (not r["model"], r["a_done"], r["cells"]))
    ainfo = {k: v for k, v in AS.collect(vault).items()
             if k in {tuple(sorted((r["a"], r["b"]))) for r in rows}}

    measured = sum(1 for r in rows if r["tier"] == "1")
    indirect = sum(1 for r in rows if r["tier"] == "2")
    closed = [r for r in rows if r["judged"] >= r["cells"]]
    todo = [r for r in rows if r["judged"] < r["cells"]]
    cells_all = sum(r["cells"] for r in rows)
    cells_done = sum(min(r["judged"], r["cells"]) for r in rows)

    print(f"{label} {len(rows)} 条 / {cells_all:,} 格（模型箭头 {len(pairs)} 条展成跨构念版本对，源：{model['source']}）")
    print(f"A 轨：实测 {measured} ｜间接 {indirect} ｜未查 {len(rows) - measured - indirect}")
    a_has = sum(1 for v in ainfo.values() if v["has_sheet"])
    print(f"A 轨 REF 表：{a_has}/{len(ainfo)} 有表 ｜ {sum(v['rows'] for v in ainfo.values())} 行 "
          f"｜ tier1 {sum(v['tier1'] for v in ainfo.values())} ／ tier2 {sum(v['tier2'] for v in ainfo.values())} "
          f"｜ 库外 {sum(v['outside'] for v in ainfo.values())} 行")
    print(f"B 轨：已判 {cells_done:,} / {cells_all:,} 格（{100 * cells_done / cells_all:.1f}%）")
    print(f"收口 {len(closed)} 条 ｜ 待办 {len(todo)} 条")
    print(f"参考：全部跨构念版本对 {len(all_rows)} 条 / {sum(r['cells'] for r in all_rows):,} 格（非模型必要边，仅对照）")

    show = todo if not args.all else rows
    if args.next:
        show = todo[: args.next]
    print()
    print(f"{'边':<14}{'模':>3}{'题对':>7}{'A':>4}{'已判':>8}  下一步")
    for r in show:
        edge = r["ca"] + "×" + r["cb"]
        a = "实" if r["tier"] == "1" else ("间" if r["tier"] == "2" else "—")
        if not r["judged"]:
            step = f"walk --a {r['a']} --b {r['b']}"
        elif r["judged"] < r["cells"]:
            step = f"续判 剩 {r['cells'] - r['judged']}"
        elif r["a_done"]:
            step = "收口"
        elif not (ainfo.get(tuple(sorted((r["a"], r["b"]))) or {}).get("rows")):
            step = "填 A 表（a-sheet）"
        else:
            step = "A 表已有行，待挂库/补全"
        print(f"{edge:<14}{'●' if r['model'] else '':>3}{r['cells']:>7}{a:>4}{r['judged']:>8}  {step}")

    if args.write:
        p = vault / "PLAN.md"
        lines = [
            f"# 判读计划（{len(rows)} 条{label} / {cells_all:,} 格）", "",
            "A 轨 实测 %d ｜间接 %d ｜未查 %d；B 轨 已判 %s/%s 格；收口 %d 条，待办 %d 条。"
            % (measured, indirect, len(rows) - measured - indirect,
               f"{cells_done:,}", f"{cells_all:,}", len(closed), len(todo)), "",
            "| 边 | 模型内 | 题对 | A 轨 | 已判 | 下一步 |", "|---|---|---|---|---|---|",
        ]
        for r in todo:
            a = "实测" if r["tier"] == "1" else ("间接" if r["tier"] == "2" else "—")
            step = ("挂 study" if r["a_done"] else
                    (f"续判剩 {r['cells'] - r['judged']}" if r["judged"] else
                     f"`walk --a {r['a']} --b {r['b']}`"))
            lines.append(f"| {r['ca']}×{r['cb']} | {'●' if r['model'] else ''} | {r['cells']} | {a} | {r['judged']} | {step} |")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"\n→ {p}")
    return 0


def cmd_sample(args) -> int:
    vault = pathlib.Path(args.vault).expanduser()
    nodes = load_nodes(vault)
    by_id = {n["id"]: n for n in nodes}
    by_version = load_items()

    jobs: list[tuple[str, str, int]] = []
    if args.random_pairs:
        pool = []
        for fm in store.load_edges(_lib(vault)):
            if fm.get("type") != "cross":
                continue
            if fm.get("semantic"):
                continue
            pool.append((fm["a"], fm["b"]))
        rng = random.Random(args.seed)
        jobs = [(a, b, args.n) for a, b in rng.sample(pool, min(args.random_pairs, len(pool)))]
    else:
        pairs = resolve_pairs(vault, args.pair, nodes)
        if not pairs:
            print(f"找不到匹配的版本对：{args.pair}", file=sys.stderr)
            return 2
        jobs = [(a, b, args.n) for a, b in pairs]

    outdir = vault / (args.dirname or "wb")
    outdir.mkdir(exist_ok=True)
    rng = random.Random(args.seed)
    made = []
    for a, b, n in jobs:
        ia = items_of(by_version, by_id[a]["scale_version_id"], by_id[a])
        ib = items_of(by_version, by_id[b]["scale_version_id"], by_id[b])
        cells = [(i, j, x, y) for i, x in enumerate(ia, 1) for j, y in enumerate(ib, 1)]
        pick = rng.sample(cells, min(n, len(cells)))
        pick.sort(key=lambda t: (t[0], t[1]))
        p = outdir / f"{a}__{b}.csv"
        with p.open("w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(HEADER)
            for i, j, x, y in pick:
                w.writerow([
                    a, b, f"{i}×{j}", i, j,
                    x["item_id"], x["text"], src_label(x),
                    y["item_id"], y["text"], src_label(y),
                    "", "",
                ])
        made.append((p, len(pick), len(cells)))
    for p, k, total in made:
        print(f"[worksheet] {p}  抽 {k} / 共 {total} 格")
    if made and args.show:
        print()
        with made[0][0].open(encoding="utf-8") as fh:
            for row in list(csv.reader(fh))[: min(args.show + 1, 8)]:
                print(" | ".join(row[2:6] + row[11:12]))
    return 0


def ledger_path(vault: pathlib.Path, a: str, b: str) -> pathlib.Path:
    return vault / "judge" / f"{a}__{b}.csv"


def write_ledger(path: pathlib.Path, a: str, b: str, pairs: list[tuple],
                 mine: dict | None = None) -> int:
    """工作表是视图：题面来自权威库，verdict 来自判读库。"""
    return JB.write_sheet(path, a, b, [], [], mine, pairs)


def cmd_walk(args) -> int:
    vault = pathlib.Path(args.vault).expanduser()
    nodes = load_nodes(vault)
    by_id = {n["id"]: n for n in nodes}
    by_version = load_items()

    if args.a and args.b:
        pair = (args.a, args.b)
    else:
        found = resolve_pairs(vault, args.pair, nodes)
        if not found:
            print(f"找不到这对：{args.pair}", file=sys.stderr)
            return 2
        pair = found[0]
    a, b = pair
    lp = ledger_path(vault, a, b)
    ep = edge_path(vault, a, b)
    if args.checked == "none" and edge_exists(vault, a, b):
        fm0 = store.get_edge(_lib(vault), a, b) or {}
        mark = "｜题级开工：已查库内三层，无该对实测"
        if mark not in (fm0.get("note") or ""):
            fm0["note"] = (fm0.get("note") or "") + mark
            store.upsert_edge(_lib(vault), fm0)
            print(f"[stamp] {a} × {b}：已查无实测声明已写入库")
    jrows = JB.load(vault)
    mine = JB.for_edge(jrows, a, b)
    frontier = not lp.exists() and not mine
    if frontier:
        fm = store.get_edge(_lib(vault), a, b) or {}
        ev = [e for e in (fm.get("evidence") or []) if isinstance(e, dict)]
        if ev and str(fm.get("tier")) in ("1", "2"):
            print(f"[{a} × {b}] A 轨已挂 tier {fm.get('tier')} 实证 {len(ev)} 条，B 轨照常全量核")
        if not args.checked and not args.force:
            print(f"[{a} × {b}] 提示：A 轨尚未声明检索结果，先按 B 轨全量核，实证事后补")


    ia = items_of(by_version, by_id[a]["scale_version_id"], by_id[a])
    ib = items_of(by_version, by_id[b]["scale_version_id"], by_id[b])
    cells = [(i, j, x, y) for i, x in enumerate(ia, 1) for j, y in enumerate(ib, 1)]
    write_ledger(lp, a, b, cells, mine)
    if frontier:
        print(f"[ledger] 新建 {lp}｜{len(cells)} 格，一格一格过")
    else:
        print(f"[ledger] {lp.name} 从库重写｜已判 {len(mine)} / {len(cells)} 格")

    def first_blank():
        for i, j, x, y in cells:
            prev = mine.get((a, b, int(i), int(j))) or {}
            if (prev.get("verdict") or "").strip().lower() not in VERDICTS:
                return (i, j, x, y)
        return None

    cur = first_blank()
    if args.set and cur is not None:
        v = args.set.strip().lower()
        if v not in VERDICTS:
            print(f"verdict 只能是 {'/'.join(VERDICTS)}", file=sys.stderr)
            return 3
        i, j, _, _ = cur
        JB.put(jrows, a, b, i, j, v, args.note or "")
        JB.save(vault, jrows)
        mine = JB.for_edge(jrows, a, b)
        write_ledger(lp, a, b, cells, mine)
        print(f"[set] {i}×{j} → {v}" + (f"（{args.note}）" if args.note else ""))
        cur = first_blank()
        print()

    if cur is None:
        print(f"[{a} × {b}] 全部 {len(cells)} 格已判完，回写边卡：")
        print(f"  python3 workbench.py judge --vault {vault} --pair {a}::{b}")
        return 0

    i, j, x, y = cur
    print(f"[{a} × {b}] 第 {len(mine) + 1}/{len(cells)} 格｜{i}×{j}")
    print(f"  A {x['item_id']}：{x['text']}")
    print(f"        源：{src_label(x)}")
    print(f"  B {y['item_id']}：{y['text']}")
    print(f"        源：{src_label(y)}")
    print("  判：same（同一件事）/ link（有机制先后或配套）/ none（无关）/ conflict（方向相反）")
    print(f"  回：walk --pair {a}::{b} --set <verdict> [--note \"…\"]")
    return 0


def cmd_judge(args) -> int:
    """判读库 → 边卡 semantic。--file 是外部填的工作表，读入后入库；--pair 直接读库。"""
    vault = pathlib.Path(args.vault).expanduser()
    gate = run_gate(vault)
    if gate["p0"] and not getattr(args, "force", False):
        print("P0 缺项未清，拒绝写库：", file=sys.stderr)
        for x in gate["p0"]:
            print(f"  ✗ {x}", file=sys.stderr)
        print("补完再跑，或加 --force 跳过。", file=sys.stderr)
        return 4
    jrows = JB.load(vault)

    if args.file:
        p = pathlib.Path(args.file)
        rows = list(csv.DictReader(p.open(encoding="utf-8")))
        if not rows:
            print("空表", file=sys.stderr)
            return 2
        bad = [r for r in rows if (r.get("verdict") or "").strip().lower() not in VERDICTS]
        if bad and not args.partial:
            print(f"还有 {len(bad)} 行没填 verdict（允许：{'/'.join(VERDICTS)}）；补完或加 --partial", file=sys.stderr)
            return 3
        done = [r for r in rows if (r.get("verdict") or "").strip().lower() in VERDICTS]
        if not done:
            print("没有可入库的判读", file=sys.stderr)
            return 2
        a, b = done[0]["a"], done[0]["b"]
        for r in done:
            JB.put(jrows, a, b, r["i"], r["j"], r["verdict"], r.get("note") or "", r.get("pred") or "")
        JB.save(vault, jrows)
        print(f"[ingest] {p.name} → 判读库 +{len(done)} 格")
    elif args.pair:
        nodes = load_nodes(vault)
        found = resolve_pairs(vault, args.pair, nodes)
        if not found:
            print(f"找不到这对：{args.pair}", file=sys.stderr)
            return 2
        a, b = found[0]
    else:
        print("给 --pair <A>::<B> 或 --file <工作表>", file=sys.stderr)
        return 2

    nodes = load_nodes(vault)
    by_id = {n["id"]: n for n in nodes}
    total = int(by_id[a].get("n_items") or 0) * int(by_id[b].get("n_items") or 0)
    s = JB.summary(jrows, a, b, total)
    if not s:
        print(f"[{a} × {b}] 库里一格判读也没有", file=sys.stderr)
        return 2

    if not edge_exists(vault, a, b):
        print(f"边不存在：{a} × {b}", file=sys.stderr)
        return 2
    fm = store.get_edge(_lib(vault), a, b) or {}
    old = fm.get("semantic") if isinstance(fm.get("semantic"), dict) else {}
    sem = {
        "cells": s["cells"],
        "judged": s["judged"],
        "mean": s["mean"],
        "peak": old.get("peak"),
        "hot_zone": old.get("hot_zone", ""),
        "conclusion": args.conclusion or s["conclusion"],
    }
    fm["semantic"] = sem
    prev_tier = str(fm.get("tier") or "")
    if prev_tier in ("1", "2"):
        print(f"[note] {a} × {b} A 轨已挂 tier {prev_tier}：B 轨结论并列记录，档位不动")
    else:
        fm["tier"] = "3c" if s["complete"] else "3b"
    if not fm.get("note"):
        fm["note"] = sem["conclusion"]
    store.upsert_edge(_lib(vault), fm)
    print(f"[judged] {a} × {b} → {fm['tier']}｜{sem['conclusion']}")
    if not args.no_build:
        subprocess.run(
            [PY, str(pathlib.Path(__file__).parent / "render.py"), "--vault", str(vault)],
            check=True,
        )
    return 0


def _add_version(vault, vid, code=None, construct=None, authoryear=None, level="construct",
                 status="candidate", note="", source=None, node_id=None, quiet=False, build=True):
    nodes = load_nodes(vault)
    by_version = load_items()
    sources = load_sources()

    items = by_version.get(vid)
    if not items:
        if not quiet:
            print(f"items.json 里没有这个版本：{vid}", file=sys.stderr)
        return 2, None
    if any(n.get("scale_version_id") == vid for n in nodes):
        if not quiet:
            print(f"版本已在库里：{vid}", file=sys.stderr)
        return 3, None

    cid = items[0].get("construct_id") or ""
    code = code or next((n["construct_code"] for n in nodes if n.get("construct_id") == cid), "")
    if not code:
        if not quiet:
            print("这是个新构念，需要 --code 与 --construct", file=sys.stderr)
        return 2, None
    construct = construct or next((n["construct"] for n in nodes if n.get("construct_code") == code), code)
    ck = (items[0].get("source") or {}).get("cite_key") or ""
    if not authoryear:
        m = (re.match(r"([a-z]+)(\d{4})", ck) if ck else None) or re.search(r"-([a-z]+)(\d{4})-v\d+$", vid)
        authoryear = (m.group(1).capitalize() + m.group(2)) if m else ""
    if not authoryear:
        if not quiet:
            print("推不出作者年份，给 --authoryear（如 Fake2020）", file=sys.stderr)
        return 2, None
    n_items = len(items)
    nid = node_id or f"{code}-{authoryear}-{n_items}"
    if any(n["id"] == nid for n in nodes):
        if not quiet:
            print(f"结点已存在：{nid}", file=sys.stderr)
        return 3, None

    node = {
        "id": nid,
        "construct": construct,
        "construct_code": code,
        "construct_id": cid,
        "source": source or (f"{authoryear}（{ck}）" if ck else authoryear),
        "cite_key": ck,
        "scale_version_id": vid,
        "n_items": n_items,
        "level": level,
        "status": status,
        "dropped_items": [],
        "reverse_items": [],
        "reliability": "",
        "note": note or "",
    }
    from render import render_node

    store.upsert_node(_lib(vault), node)
    added = store.ensure_skeleton(_lib(vault))
    if not quiet:
        print(f"[node] {nid}（{n_items} 题，{status}）｜新增 {added} 条骨架边")
    if build:
        subprocess.run(
            [PY, str(pathlib.Path(__file__).parent / "render.py"), "--vault", str(vault)],
            check=True,
        )
        if not quiet:
            print(f"[edges] 骨架已补，新增 {len(nodes) + 1} 条边待挂证据")
    return 0, nid


def cmd_add_version(args) -> int:
    vault = pathlib.Path(args.vault).expanduser()
    rc, _ = _add_version(vault, args.version_id, code=args.code, construct=args.construct,
                         authoryear=args.authoryear, level=args.level, status=args.status,
                         note=args.note or "", source=args.source, node_id=args.id)
    return rc


def _registry_versions():
    """registry 里的全部量表版本 + 题项条数。"""
    reg = KB / "sources/scales/registry"
    versions = json.loads((reg / "scale-versions.json").read_text(encoding="utf-8"))
    items = json.loads((reg / "items.json").read_text(encoding="utf-8"))
    have = {}
    for it in items:
        vid = it.get("scale_version_id")
        have[vid] = have.get(vid, 0) + 1
    out = []
    for v in versions:
        vid = v.get("version_id")
        out.append({
            "version_id": vid,
            "construct_id": v.get("construct_id") or "",
            "label": v.get("label") or "",
            "item_count": v.get("item_count"),
            "items_in_registry": have.get(vid, 0),
            "status_note": v.get("status_note") or "",
        })
    return out


def cmd_versions(args) -> int:
    """版本收集盘点：本库每个构念在 registry 里还有哪些版本没进图。"""
    vault = pathlib.Path(args.vault).expanduser()
    nodes = load_nodes(vault)
    in_vault = {n.get("scale_version_id"): n for n in nodes}
    codes_by_cid = {}
    for n in nodes:
        if n.get("construct_id"):
            codes_by_cid[n["construct_id"]] = n["construct_code"]

    def _match(reg_v):
        vid = reg_v["version_id"]
        if vid in in_vault:
            return in_vault[vid]["construct_code"]
        return codes_by_cid.get(reg_v["construct_id"])

    reg = _registry_versions()
    rows = []
    for v in reg:
        code = _match(v)
        if not code:
            continue
        if args.construct and code.upper() != args.construct.upper():
            continue
        n_items = v["items_in_registry"]
        if v["version_id"] in in_vault:
            state = "已入图"
        elif n_items:
            state = "可入图"
        else:
            state = "无题项"
        rows.append([code, v["version_id"], str(n_items), str(v["item_count"] or "-"), state])
    rows.sort(key=lambda r: (r[0], r[4] != "已入图", r[1]))

    if not rows:
        print("没有可盘的版本：库里没有节点，或 registry 的版本 id 与库对不上")
        return 0

    head = ["构念", "registry 版本", "题项", "声明", "状态"]
    widths = [max(_w(head[i]), *(_w(r[i]) for r in rows)) for i in range(len(head))]
    print("  ".join(_pad(head[i], widths[i]) for i in range(len(head))).rstrip())
    print("  ".join("-" * widths[i] for i in range(len(head))))
    for r in rows:
        print("  ".join(_pad(r[i], widths[i]) for i in range(len(head))).rstrip())

    missing = [r for r in rows if r[4] == "可入图"]
    noitem = [r for r in rows if r[4] == "无题项"]
    print(f"\n已入图 {len(rows) - len(missing) - len(noitem)} ｜可入图未入 {len(missing)} ｜registry 无题项 {len(noitem)}")
    if missing:
        print("补齐：workbench.py versions --missing --apply")
    if args.missing and args.apply:
        done = 0
        for r in missing:
            rc, nid = _add_version(vault, r[1], code=r[0], quiet=True, build=False)
            if rc == 0:
                done += 1
                print(f"  + {nid}")
            else:
                print(f"  ! {r[1]} 跳过（rc={rc}）", file=sys.stderr)
        if done:
            subprocess.run(
                [PY, str(pathlib.Path(__file__).parent / "render.py"), "--vault", str(vault)],
                check=True,
            )
        print(f"已补齐 {done} 个版本，骨架已重建")
    return 0



def cmd_add_edge(args) -> int:
    vault = pathlib.Path(args.vault).expanduser()
    sources = load_sources()
    ep = edge_path(vault, args.a, args.b)
    if not edge_exists(vault, args.a, args.b):
        print(f"边不存在：{args.a} × {args.b}", file=sys.stderr)
        return 2
    if args.study and args.study not in sources:
        print(f"cite-key 不在 sources 注册表：{args.study}", file=sys.stderr)
        return 3
    fm = store.get_edge(_lib(vault), args.a, args.b) or {}
    if args.tier:
        fm["tier"] = args.tier
    if args.dir:
        fm["dir"] = args.dir
    if args.null is not None:
        fm["predicted_null"] = 1 if args.null else None
    if args.drop_study:
        ev = [e for e in (fm.get("evidence") or []) if isinstance(e, dict)
              and str(e.get("study") or "").strip() != args.drop_study]
        fm["evidence"] = ev
    if args.study:
        ev = [e for e in (fm.get("evidence") or []) if isinstance(e, dict)]
        if args.replace:
            ev = [e for e in ev if str(e.get("study") or "").strip() != args.study]
        ev.append({"study": args.study, "r": args.r, "n": args.n, "位置": args.where or ""})
        fm["evidence"] = ev
    if args.note:
        fm["note"] = args.note
    store.upsert_edge(_lib(vault), fm)
    print(f"[edge] {args.a} × {args.b}｜tier={fm.get('tier')}｜dir={fm.get('dir')}｜evidence={len(fm.get('evidence') or [])}")
    if not args.no_build:
        subprocess.run(
            [PY, str(pathlib.Path(__file__).parent / "render.py"), "--vault", str(vault)],
            check=True,
        )
    return 0


def cmd_ingest_study(args) -> int:
    from study_ingest import main as ingest_main
    argv = ["--project", str(args.vault)]
    if args.list:
        return ingest_main(argv + ["list"])
    if args.apply:
        if not args.spec:
            print("apply 需要 --spec <study.json>")
            return 2
        return ingest_main(argv + ["apply", "--spec", args.spec] + (["--set-dir"] if args.set_dir else []))
    if not args.study:
        print("给 --study <cite-key|pdf> 出骨架，或 --spec ... --apply 写库，或 --list")
        return 2
    return ingest_main(argv + ["skeleton", "--study", args.study, "--pdf", args.pdf])


def cmd_migrate(args) -> int:
    """从另一个 vault 复用判读：按 version id + 题 id 匹配，不重判。"""
    from seed_judgments import main as seed_main

    return seed_main(["--from", str(args.from_vault), "--to", str(args.vault)])


def cmd_seed(args) -> int:
    """把 judge/*.csv 视图里已填的判读回收进库（旧库升级 / 工作表导入走这里）。"""
    from migrate_judgments import main as import_main

    return import_main(["--vault", str(args.vault)])


def _w(s: str) -> int:
    """显示宽度：中文等全角字符算 2。"""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in s)


def _pad(s: str, width: int) -> str:
    return s + " " * max(0, width - _w(s))


def cmd_a_sheet(args) -> int:
    """A 轨 REF 清单：一条必要边一张表（--all-edges 才出全组合）。"""
    vault = pathlib.Path(args.vault).expanduser()
    model = load_model(vault)
    pairs = None if args.all_edges else arrow_pairs(model)
    if args.check:
        return AS.check(vault, args.strict, pairs)
    st = AS.build(vault, pairs)
    print(f"[a-sheet] {st['edges']} 条边 ｜ 新增 {st['new']} 行 ｜ 表内共 {st['rows']} 行")
    if pairs:
        print(f"          必要边 {len(pairs)} 对；要全组合表加 --all-edges")
    return 0


def cmd_arrows(args) -> int:
    """箭头级对账：每条模型箭头展成多少版本对、多少格、A 轨状态。"""
    vault = pathlib.Path(args.vault).expanduser()
    nodes = load_nodes(vault)
    model = load_model(vault)
    pairs = arrow_pairs(model)
    rows = necessary_edges(vault, nodes, pairs)
    groups = {}
    for r in rows:
        groups.setdefault(tuple(sorted([r["ca"], r["cb"]])), []).append(r)

    labels = {}
    for k, h in (model.get("arrows") or {}).items():
        parts = [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]
        if len(parts) == 2:
            labels[tuple(sorted(parts))] = h
    for k in (model.get("estimated") or []):
        if isinstance(k, (list, tuple)) and len(k) == 2:
            key = tuple(sorted(str(x).strip() for x in k))
        else:
            parts = [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]
            if len(parts) != 2:
                continue
            key = tuple(sorted(parts))
        labels.setdefault(key, "—(估计)")

    head = ["箭头", "假设", "版本对", "格数", "A 轨", "REF 表", "B 已判"]
    body = []
    ainfo = AS.collect(vault)
    for pair in sorted(labels, key=lambda p: (pairs.index(p) if p in pairs else 99, p)):
        rs = groups.get(pair, [])
        cells = sum(r["cells"] for r in rs)
        judged = sum(min(r["judged"], r["cells"]) for r in rs)
        tiers = {r["tier"] for r in rs}
        a = "实测" if "1" in tiers else ("间接" if "2" in tiers else "未查")
        infos = [ainfo[k] for k in (tuple(sorted((r["a"], r["b"]))) for r in rs) if k in ainfo]
        n_rows = sum(i["rows"] for i in infos)
        n_t1 = sum(i["tier1"] for i in infos)
        n_sheet = sum(1 for i in infos if i["has_sheet"])
        ref = "—" if not n_sheet else f"{n_rows}" + (f"/t1·{n_t1}" if n_t1 else "")
        body.append([f"{pair[0]}-{pair[1]}", labels[pair] or "-", str(len(rs)),
                     f"{cells:,}", a, ref, f"{judged:,}"])
    total_cells = sum(int(b[3].replace(",", "")) for b in body)
    body.append(["合计", "", str(len(rows)), f"{total_cells:,}", "", "", ""])

    widths = [max(_w(head[i]), *(_w(b[i]) for b in body)) for i in range(len(head))]
    print("  ".join(_pad(head[i], widths[i]) for i in range(len(head))).rstrip())
    print("  ".join("-" * widths[i] for i in range(len(head))))
    for b in body:
        print("  ".join(_pad(b[i], widths[i]) for i in range(len(head))).rstrip())

    nec = {tuple(sorted((r["a"], r["b"]))) for r in rows}
    has = [ainfo[k] for k in nec if k in ainfo and ainfo[k]["has_sheet"]]
    if has:
        t1 = sum(i["tier1"] for i in has)
        t2 = sum(i["tier2"] for i in has)
        out = sum(i["outside"] for i in has)
        print(f"\nA 轨 REF 表：{len(has)}/{len(nec)} 条必要边有表 ｜ 共 {sum(i['rows'] for i in has)} 行 ｜ "
              f"tier1 {t1} / tier2 {t2} ｜ 库外 {out} 行（未挂边）")
    else:
        print(f"\nA 轨 REF 表：0/{len(nec)} 条必要边有表（跑 `workbench.py --project <P> a-sheet`）")

    mods = model.get("moderators") or []
    if mods:
        all_rows = necessary_edges(vault, nodes)
        print()
        for m in mods:
            var = m.get("variable") or ""
            path = (m.get("path") or "").replace("→", "-")
            extra = [r for r in all_rows if var in (r["ca"], r["cb"])]
            print(f"调节位 {var} 挂在 {path}（{m.get('hypothesis') or '-'}）：不新增必要边；"
                  f"但 {var} 自身风险格 {len(extra)} 条 / {sum(r['cells'] for r in extra):,} 格另算，不在本表。")
    return 0


def cmd_overview(args) -> int:
    """所有项目一屏：必要边 / A 轨 / B 轨。不指定 --vault，扫 projects/*/measurement/bundle-wiki。"""
    root = pathlib.Path(args.root).expanduser()
    items_by_version = load_items()
    rows = []
    def _order(vault: pathlib.Path):
        name = vault.parents[1].name
        if name.lower() == profile.get("default_project"):
            return (0, 0, name)
        m = re.search(r"(\d+)", name)
        return (1, int(m.group(1)) if m else 999, name)

    for vdir in sorted(root.glob("*/measurement/bundle-wiki"), key=_order):
        lib, _ = store.resolve(vdir)
        if not (store.root(lib) / "edges.jsonl").exists():
            continue
        project = vdir.parents[1].name
        by_nid = {n["id"]: n for n in store.load_nodes(lib)}
        model = load_model(vdir)
        pairs = arrow_pairs(model)
        wanted = {tuple(sorted(x)) for x in pairs}
        cards_all = [e for e in store.active_edges(lib) if e.get("type") == "cross"]
        def _code(nid):
            return (by_nid.get(nid) or {}).get("construct_code") or nid.split("-")[0]
        cards = [c for c in cards_all
                 if tuple(sorted([_code(c["a"]), _code(c["b"])])) in wanted]
        jrows = JB.load(lib)
        tiers = {"1": 0, "2": 0, "3": 0}
        cells = judged = pending = 0
        for c in cards:
            t = str(c.get("tier") or "3")
            tiers[t[0] if t[0] in "12" else "3"] += 1
            if t == "3a":
                pending += 1
            ia = items_of(items_by_version, (by_nid.get(c["a"]) or {}).get("scale_version_id"), by_nid.get(c["a"]) or {})
            ib = items_of(items_by_version, (by_nid.get(c["b"]) or {}).get("scale_version_id"), by_nid.get(c["b"]) or {})
            cells += len(ia) * len(ib)
            mine = JB.for_edge(jrows, c["a"], c["b"])
            judged += sum(1 for v in mine.values() if (v.get("verdict") or "") in JB.VERDICTS)
        a_wanted = {tuple(sorted((c["a"], c["b"]))) for c in cards}
        ainfo = {k: v for k, v in AS.collect(vdir).items() if k in a_wanted}
        rows.append({
            "project": project,
            "edges": len(cards),
            "all_edges": len(cards_all),
            "arrows": len(pairs),
            "model_source": model["source"],
            "cells": cells,
            "real": tiers["1"],
            "indirect": tiers["2"],
            "unchecked": tiers["3"],
            "judged": judged,
            "pending": pending,
            "pct": (judged / cells * 100) if cells else 0.0,
            "a_sheets": sum(1 for v in ainfo.values() if v["has_sheet"]),
            "a_edges": len(ainfo),
            "a_rows": sum(v["rows"] for v in ainfo.values()),
        })

    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return 0

    head = ["项目", "模型边", "全组合", "格数", "A 轨 实测/间接/未查", "A 轨 REF", "B 轨 已判", "待办"]
    body = [[
        r["project"],
        str(r["edges"]),
        str(r["all_edges"]),
        f"{r['cells']:,}",
        f"{r['real']} / {r['indirect']} / {r['unchecked']}",
        f"{r['a_sheets']}/{r['a_edges']} 表·{r['a_rows']} 行",
        f"{r['judged']:,} ({r['pct']:.1f}%)",
        str(r["pending"]),
    ] for r in rows]
    widths = [max(_w(head[i]), *(_w(b[i]) for b in body)) if body else _w(head[i]) for i in range(len(head))]
    print("  ".join(_pad(head[i], widths[i]) for i in range(len(head))).rstrip())
    print("  ".join("-" * widths[i] for i in range(len(head))))
    for b in body:
        print("  ".join(_pad(b[i], widths[i]) for i in range(len(head))).rstrip())
    return 0


def cmd_select(args) -> int:
    """选版查询：一个构念的各个版本，拿撞车格数与 A 轨证据比一比。"""
    lib, _ = store.resolve(args.project or args.vault)
    nodes = store.load_nodes(lib)
    edges = store.load_edges(lib)
    jrows = JB.load(lib)
    model = store.load_model(lib)
    codes = sorted({(n.get("construct_code") or "").upper() for n in nodes if n.get("construct_code")})
    code = (args.construct or "").upper()
    if not code:
        print("构念：" + " / ".join(codes))
        print("用法：select --construct A")
        return 0
    mine = [n for n in nodes if (n.get("construct_code") or "").upper() == code]
    if not mine:
        print(f"没有构念 {code}（可选：{' / '.join(codes)}）", file=sys.stderr)
        return 2

    nbr: set[str] = set()
    for key in (model.get("arrows") or {}):
        parts = [p.strip().upper() for p in str(key).replace("→", "-").split("-") if p.strip()]
        if len(parts) != 2:
            continue
        if parts[0] == code:
            nbr.add(parts[1])
        elif parts[1] == code:
            nbr.add(parts[0])

    head = ["版本", "题量", "状态", "模型邻居", "已判格", "link/same/none", "均值", "A轨"]
    rows = []
    for n in mine:
        cells = link = same = none = 0
        means: list[float] = []
        for m in nodes:
            if m["id"] == n["id"]:
                continue
            if (m.get("construct_code") or "").upper() not in nbr:
                continue
            nc = int(n.get("n_items") or 0) * int(m.get("n_items") or 0)
            s = JB.summary(jrows, n["id"], m["id"], nc or None)
            if not s:
                continue
            cells += s["cells"]
            judged = s.get("judged") or {}
            link += judged.get("link", 0)
            same += judged.get("same", 0)
            none += judged.get("none", 0)
            if s.get("mean") is not None:
                means.append(float(s["mean"]))
        done = link + same + none
        ev = sorted({str(e.get("tier")) for e in edges
                     if n["id"] in (e.get("a"), e.get("b")) and str(e.get("tier")) in ("1", "2")})
        rows.append([n["id"], str(n.get("n_items") or ""), str(n.get("status") or ""),
                     "+".join(sorted(nbr)) or "-", f"{done}/{cells}" if cells else "-",
                     f"{link}/{same}/{none}",
                     f"{sum(means)/len(means):.2f}" if means else "-",
                     ",".join(ev) or "-"])

    widths = [max(_w(head[i]), *(_w(r[i]) for r in rows)) for i in range(len(head))]
    print(f"构念 {code}｜模型邻居 {'+'.join(sorted(nbr)) or '(模型里没这条线)'}\n")
    print("  ".join(_pad(head[i], widths[i]) for i in range(len(head))).rstrip())
    print("  ".join("-" * widths[i] for i in range(len(head))))
    for r in rows:
        print("  ".join(_pad(r[i], widths[i]) for i in range(len(head))).rstrip())
    print("\n读懂：已判格 = 与模型邻居已核过的格子；link 多 = 两捆在问同一件事（选版风险高）；"
          "none 多 = 测量上分得开；A轨有 1/2 = 这一版本身已被实证测过。")
    return 0


def cmd_build(args) -> int:
    """从库重建视图（唯一的视图写入口），并重出每对边一份题×题表。"""
    if not getattr(args, "check", False):
        mt = pathlib.Path(__file__).parent / "matrix_tables.py"
        subprocess.run([PY, str(mt), "--vault", str(args.vault),
                        "--csv-dir", str(pathlib.Path(args.vault) / "matrices")],
                       check=False)
    script = pathlib.Path(__file__).parent / "render.py"
    cmd = [PY, str(script), "--vault", str(args.vault)]
    if getattr(args, "check", False):
        cmd.append("--check")
    return subprocess.run(cmd).returncode


def cmd_brief(args) -> int:
    script = pathlib.Path(__file__).parent / "report.py"
    return subprocess.run([PY, str(script), "--vault", str(args.vault)]).returncode


def cmd_breport(args) -> int:
    script = pathlib.Path(__file__).parent / "b_report.py"
    cmd = [PY, str(script), "--vault", str(args.vault)]
    if getattr(args, "all_edges", False):
        cmd.append("--all-edges")
    if getattr(args, "out", None):
        cmd += ["--out", args.out]
    return subprocess.run(cmd).returncode


def cmd_export(args) -> int:
    script = pathlib.Path(__file__).parent / "export.py"
    cmd = [PY, str(script), "--vault", str(args.vault)]
    if getattr(args, "all_edges", False):
        cmd.append("--all-edges")
    if getattr(args, "out", None):
        cmd += ["--out", args.out]
    return subprocess.run(cmd).returncode


def cmd_pack(args) -> int:
    script = pathlib.Path(__file__).parent / "pack.py"
    cmd = [PY, str(script), "--vault", str(args.vault)]
    for flag in ("date", "track", "no_views", "keep_dir", "no_rebuild"):
        v = getattr(args, flag, None)
        if v:
            cmd.append("--" + flag.replace("_", "-"))
            if isinstance(v, str):
                cmd.append(v)
    return subprocess.run(cmd).returncode


def cmd_matrix(args) -> int:
    script = pathlib.Path(__file__).parent / "matrix_tables.py"
    cmd = [PY, str(script), "--vault", str(args.vault)]
    if getattr(args, "all_edges", False):
        cmd.append("--all-edges")
    if getattr(args, "out", None):
        cmd += ["--out", args.out]
    if getattr(args, "csv_dir", None):
        cmd += ["--csv-dir", args.csv_dir]
    else:
        cmd += ["--csv-dir", str(pathlib.Path(args.vault) / "matrices")]
    return subprocess.run(cmd).returncode


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="捆捆关系图工作台（只调度，写库走 lib/store）")
    ap.add_argument("--project", help="项目名（demo 或任意名）或 measurement 目录")
    ap.add_argument("--vault", help="兼容：直接给 bundle-wiki 路径")
    sub = ap.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("count", help="算组合数：必要边 = 跨构念版本对")
    c.add_argument("--expand", action="store_true", help="按构念对逐行展开")
    c.set_defaults(func=cmd_count)

    g = sub.add_parser("gate", help="开判前三道闸：构念 / 假设 / 展开边")
    g.set_defaults(func=cmd_gate)

    p = sub.add_parser("plan", help="必要边的两轨进度与下一步")
    p.add_argument("--all", action="store_true", help="列出全部边（默认只列待办）")
    p.add_argument("--next", type=int, default=0, help="只列下 N 条")
    p.add_argument("--write", action="store_true", help="写 PLAN.md")
    p.set_defaults(func=cmd_plan)

    s = sub.add_parser("sample")
    s.add_argument("--pair", help="A-B 或 A版本id::B版本id")
    s.add_argument("--random-pairs", type=int, help="随机抽 K 条未判的边")
    s.add_argument("--n", type=parse_n, default=30, help="抽多少格，支持 9x8")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--dirname", default="wb")
    s.add_argument("--show", type=int, default=0, help="打印前几行预览")
    s.set_defaults(func=cmd_sample)

    w = sub.add_parser("walk")
    w.add_argument("--pair")
    w.add_argument("--a")
    w.add_argument("--b")
    w.add_argument("--checked", choices=["none"], help="声明已查库内三层、无该对实测")
    w.add_argument("--force", action="store_true")
    w.add_argument("--set", dest="set")
    w.add_argument("--note")
    w.set_defaults(func=cmd_walk)

    j = sub.add_parser("judge")
    j.add_argument("--file", help="外部填好的工作表 CSV（读入后写入判读库）")
    j.add_argument("--pair", help="直接从判读库聚合这一对版本，如 A-Fake2020-2::B-Fake2021-3")
    j.add_argument("--partial", action="store_true")
    j.add_argument("--force", action="store_true", help="P0 缺项也写库")
    j.add_argument("--conclusion")
    j.add_argument("--no-build", action="store_true")
    j.set_defaults(func=cmd_judge)

    ing = sub.add_parser("ingest-study", help="把一篇定量实证写回图：节点测量表现 + 边证据行")
    ing.add_argument("--study", help="cite-key 或 PDF 路径（skeleton 用）")
    ing.add_argument("--pdf", default="")
    ing.add_argument("--spec", help="填好的 study.json（apply 用）")
    ing.add_argument("--apply", action="store_true", help="按 --spec 写库；不给则只出骨架")
    ing.add_argument("--set-dir", action="store_true", help="把 p<.05 的路径方向写进边")
    ing.add_argument("--list", action="store_true", help="列出已消化的研究")
    ing.set_defaults(func=cmd_ingest_study)

    ash = sub.add_parser("a-sheet", help="A 轨 REF 清单：一条必要边一张表")
    ash.add_argument("--check", action="store_true", help="只报缺项与漂移")
    ash.add_argument("--strict", action="store_true", help="配合 --check：有问题返回 1")
    ash.add_argument("--all-edges", action="store_true", help="全组合边都出表（默认只出必要边）")
    ash.set_defaults(func=cmd_a_sheet)

    v = sub.add_parser("add-version")
    v.add_argument("--version-id", required=True)
    v.add_argument("--code")
    v.add_argument("--construct")
    v.add_argument("--id")
    v.add_argument("--authoryear")
    v.add_argument("--source")
    v.add_argument("--status", default="alternate", choices=["in_use", "alternate", "retired", "dropped"])
    v.add_argument("--level", default="organization")
    v.add_argument("--note")
    v.set_defaults(func=cmd_add_version)

    e = sub.add_parser("add-edge")
    e.add_argument("--a", required=True)
    e.add_argument("--b", required=True)
    e.add_argument("--tier", choices=["1", "2", "3a", "3b", "3c"])
    e.add_argument("--dir", choices=["+", "-", "⊥", "?"])
    e.add_argument("--study")
    e.add_argument("--r", type=float)
    e.add_argument("--n", type=int)
    e.add_argument("--where")
    e.add_argument("--note")
    e.add_argument("--null", dest="null", action="store_true")
    e.add_argument("--replace", action="store_true", help="同一 study 已有 evidence 时覆盖而不是追加")
    e.add_argument("--drop-study", default=None, help="从该边移除某 cite-key 的 evidence")
    e.add_argument("--no-build", action="store_true")
    e.set_defaults(func=cmd_add_edge)

    ov = sub.add_parser("overview", help="所有项目一屏：必要边 / A 轨 / B 轨")
    ov.add_argument("--root", default=str(KB / "projects"))
    ov.add_argument("--json", action="store_true")
    ov.set_defaults(func=cmd_overview)

    ar = sub.add_parser("arrows", help="箭头级对账：每条模型箭头的版本对 / 格数 / A 轨")
    ar.set_defaults(func=cmd_arrows)

    vs = sub.add_parser("versions", help="版本收集盘点：registry 里有但未入图的版本")
    vs.add_argument("--construct", default=None)
    vs.add_argument("--missing", action="store_true")
    vs.add_argument("--apply", action="store_true")
    vs.set_defaults(func=cmd_versions)

    mg = sub.add_parser("migrate", help="从另一个 vault 复用判读（版本 id + 题 id 一致才搬）")
    mg.add_argument("--from", dest="from_vault", required=True)
    mg.set_defaults(func=cmd_migrate)

    sd = sub.add_parser("seed", help="把 judge/*.csv 视图里已填的判读回收进库")
    sd.set_defaults(func=cmd_seed)

    sel = sub.add_parser("select", help="选版：一个构念各版本的撞车格与 A 轨证据")
    sel.add_argument("--construct", help="构念码，如 A；不填则列可选构念")
    sel.set_defaults(func=cmd_select)

    bd = sub.add_parser("build", help="从库重建整个 vault（唯一的视图写入口）")
    bd.add_argument("--check", action="store_true")
    bd.set_defaults(func=cmd_build)

    bf = sub.add_parser("brief", help="出构念层简报（brief.md）")
    bf.set_defaults(func=cmd_brief)

    br = sub.add_parser("b-report", help="出 B 轨分析报告（问题清单 + 影响预期）")
    br.add_argument("--all-edges", action="store_true", help="含非模型边（全组合）")
    br.add_argument("--out", default=None)
    br.set_defaults(func=cmd_breport)

    ex = sub.add_parser("export", help="把逐格判读导出成一本 Excel（索引 + 汇总 + 必盯格 + 每对一页）")
    ex.add_argument("--all-edges", action="store_true", help="含非模型边（全组合）")
    ex.add_argument("--out", default=None)
    ex.set_defaults(func=cmd_export)

    pk = sub.add_parser("pack", help="交付包：全集边一张一 CSV + 报告 + Excel + 判读库 + 视图，打 zip")
    pk.add_argument("--date", default=None, help="覆盖日期，默认今天")
    pk.add_argument("--track", choices=("both", "a", "b"), default="both",
                    help="打哪条轨：both 两轨（默认）/ a 只打 A 轨 / b 只打 B 轨")
    pk.add_argument("--no-views", action="store_true", help="不打包边卡与节点卡")
    pk.add_argument("--keep-dir", action="store_true", help="保留解包目录（默认保留）")
    pk.add_argument("--no-rebuild", action="store_true", help="不重跑 matrix / export / b-report")
    pk.set_defaults(func=cmd_pack)

    mx = sub.add_parser("matrix", help="题×题矩阵：每对一页 items×items 表")
    mx.add_argument("--all-edges", action="store_true", help="含非模型边（全组合）")
    mx.add_argument("--out", default=None)
    mx.add_argument("--csv-dir", default=None, help="同时把每对矩阵写成 CSV")
    mx.set_defaults(func=cmd_matrix)

    return ap


def dispatch(args) -> int:
    """把解析好的参数落到具体命令：项目名 → vault 路径 → cmd_*。四个 CLI 入口共用。"""
    # --project 优先；两者都没给用 profile 的 default_project；再统一成 vault 路径交给各 cmd
    target = args.project or args.vault or profile.get("default_project")
    lib, vault = store.resolve(target)
    args.vault = str(vault)
    args.project = args.project or lib.parent.name
    return args.func(args)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return dispatch(args)


if __name__ == "__main__":
    raise SystemExit(main())
