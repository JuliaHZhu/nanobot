#!/usr/bin/env python3
"""B 轨分析报告：把逐题判读里的问题汇总成人能读的一份。

只读库（bundle-graph/），写 <vault>/evidence/B_report_<日期>.md。
不硬编码项目构念——构念名、假设号、箭头都从 nodes.jsonl 与 model.json 读。

查七类问题：
  P0  同指撞车（跨构念 same>0）、全 link 边（两捆题分不开）
  P1  conflict 格、link 但无影响落点、层级/主语混题、泛题（对多数对面题都给强预期）
  P2  pred 覆盖缺口

用法:
  python3 bg/b_report.py --project <P>
  python3 bg/b_report.py --project <P> --out /tmp/b.md
"""
from __future__ import annotations

import argparse
import datetime
import pathlib
import re
import sys
from collections import defaultdict

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import judgments as JB  # noqa: E402
from lib import store  # noqa: E402

SELF_PERSONAL = re.compile(r"\b(I|I'm|I've|my|me|myself|mine)\b")
SELF_ORG = re.compile(r"\b(we|we're|our|ours|us)\b", re.I)

PRED_ORDER = ["2", "1", "0", "-1", "-2"]
PRED_LABEL = {"2": "+2 强正", "1": "+1 中正", "0": "0 无", "-1": "-1 中负", "-2": "-2 强负"}


def _layer(text: str) -> str:
    """粗判主语层级：个人层 / 组织层 / 不明。"""
    p = bool(SELF_PERSONAL.search(text or ""))
    o = bool(SELF_ORG.search(text or ""))
    if p and not o:
        return "个人"
    if o:
        return "组织"
    return "不明"


def build(lib: pathlib.Path, all_edges: bool = False) -> tuple[str, dict]:
    nodes = store.load_nodes(lib)
    items = store.load_items(lib)
    edges = store.load_edges(lib)
    model = store.load_model(lib)
    jrows = JB.load(lib)

    today = datetime.date.today().isoformat()
    proj = lib.parent.parent.name

    node_by_id = {n["id"]: n for n in nodes}
    zh = {}
    for n in nodes:
        c = (n.get("construct_code") or "").upper()
        if c:
            zh.setdefault(c, n.get("construct") or c)

    text_by: dict[tuple[str, int], dict] = {}
    vid_by_node = {n["id"]: n.get("scale_version_id") for n in nodes}
    for it in items:
        num = None
        m = re.search(r"-i(\d+)$", it.get("item_id") or "")
        if m:
            num = int(m.group(1))
        else:
            m = re.search(r"(\d+)$", it.get("code") or "")
            if m:
                num = int(m.group(1))
        if num is None:
            continue
        text_by[(it["version"], num)] = it

    def item(vid: str, n: int) -> dict:
        return text_by.get((vid_by_node.get(vid), n)) or {}

    arrows: dict[frozenset, str] = {}
    orient: dict[frozenset, tuple] = {}
    for key, h in (model.get("arrows") or {}).items():
        parts = key.split("-")
        if len(parts) == 2:
            arrows[frozenset((parts[0].upper(), parts[1].upper()))] = h
            orient[frozenset((parts[0].upper(), parts[1].upper()))] = (parts[0].upper(), parts[1].upper())
    for item_key in (model.get("estimated") or []):
        if isinstance(item_key, (list, tuple)) and len(item_key) == 2:
            parts = [str(x) for x in item_key]
        else:
            parts = str(item_key).split("-")
        if len(parts) == 2:
            key = frozenset((parts[0].upper(), parts[1].upper()))
            arrows.setdefault(key, "—(估计)")
            orient.setdefault(key, (parts[0].upper(), parts[1].upper()))

    def name(vid: str) -> str:
        n = node_by_id.get(vid) or {}
        c = (n.get("construct_code") or "").upper()
        return f"{zh.get(c, c)}[{vid}]"

    # ---- 按模型边（跨构念版本对）聚合 ----
    RETIRED = {"retired", "dropped"}

    def _retired(vid: str) -> bool:
        return str((node_by_id.get(vid) or {}).get("status") or "").lower() in RETIRED

    cross = [e for e in edges if (e.get("type") or "") == "cross"
             and not _retired(e["a"]) and not _retired(e["b"])]
    if not all_edges:
        keep = []
        for e in cross:
            ca = (node_by_id.get(e["a"], {}).get("construct_code") or "").upper()
            cb = (node_by_id.get(e["b"], {}).get("construct_code") or "").upper()
            if frozenset((ca, cb)) in arrows:
                keep.append(e)
        cross = keep
    per_edge = []
    for e in cross:
        a, b = e["a"], e["b"]
        mine = {k: v for k, v in jrows.items() if {k[0], k[1]} == {a, b}}
        planned = (int((node_by_id.get(a) or {}).get("n_items") or 0)
                   * int((node_by_id.get(b) or {}).get("n_items") or 0))
        counts = defaultdict(int)
        preds = defaultdict(int)
        for v in mine.values():
            counts[v["verdict"]] += 1
            pv = (v.get("pred") or "").strip()
            if pv:
                preds[pv] += 1
        n = planned or len(mine)
        ca = (node_by_id.get(a, {}).get("construct_code") or "").upper()
        cb = (node_by_id.get(b, {}).get("construct_code") or "").upper()
        pred_mean = None
        if preds:
            tot = sum(preds.values())
            pred_mean = round(sum(int(k) * c for k, c in preds.items()) / tot, 2)
        per_edge.append({
            "a": a, "b": b, "ca": ca, "cb": cb, "h": arrows.get(frozenset((ca, cb))),
            "n": n, "counts": dict(counts), "preds": dict(preds), "pred_mean": pred_mean,
            "judged": sum(counts.values()), "tier": e.get("tier"),
            "rows": mine,
        })

    # ---- 按构念对聚合（供高撞车率 / 影响预期两节共用） ----
    per_pair: dict[frozenset, dict] = {}
    for r in per_edge:
        pk = frozenset((r["ca"], r["cb"]))
        d = per_pair.setdefault(pk, {
            "ca": r["ca"], "cb": r["cb"], "h": r["h"], "n": 0, "judged": 0,
            "counts": defaultdict(int), "preds": defaultdict(int),
            "versions": 0, "tiers": [],
        })
        d["n"] += r["n"]
        d["judged"] += r["judged"]
        d["versions"] += 1
        if r["h"] and not d["h"]:
            d["h"] = r["h"]
        if r["tier"]:
            d["tiers"].append(str(r["tier"]))
        for k, v in r["counts"].items():
            d["counts"][k] += v
        for k, v in r["preds"].items():
            d["preds"][k] += v

    out = [
        f"# B 轨分析报告 · {proj}",
        "",
        f"生成时间：{today}",
        "时效等级：30d",
        "重核条件：判读库更新 / 版本增删 / 模型箭头变更",
        "",
        "由 `b_report.py` 从判读库逐格算出，改判读请改库后重跑本脚本。",
        "",
    ]

    total_cells = sum(r["n"] for r in per_edge)
    total_judged = sum(r["judged"] for r in per_edge)
    pred_cells = sum(sum(r["preds"].values()) for r in per_edge)
    n_arrows = len({frozenset((r["ca"], r["cb"])) for r in per_edge})
    scope = (f"全集 {len(per_edge)} 条非自环边（含非模型边，只作铺开量，不进必要边）"
             if all_edges else
             f"模型箭头 {n_arrows} 条，展开 {len(per_edge)} 个版本对")
    out += [
        f"覆盖：{scope} / {total_cells:,} 格，"
        f"已判 {total_judged:,} 格，其中带影响预期（pred）{pred_cells:,} 格。",
        "",
    ]
    summary_at = len(out)

    # ---- P0-1 跨构念同指撞车 ----
    p0_same = []
    for r in per_edge:
        same_cells = [
            (k, v, item(k[0], k[2]), item(k[1], k[3]))
            for k, v in r["rows"].items() if v["verdict"] == "same"
        ]
        if same_cells:
            p0_same.append((r, same_cells))

    out += ["## 一、P0 同指撞车（跨构念 same）", ""]
    if not p0_same:
        out += ["无。跨构念边没有任何一格被判为同指。", ""]
    else:
        for r, cells in p0_same:
            out += [f"### {name(r['a'])} × {name(r['b'])}（{r['h'] or '无假设号'}）", "",
                    f"same {len(cells)}/{r['n']} 格。这两捆题里有题在问同一件事，测量上必然共线。", ""]
            out += ["| 格 | A 题面 | B 题面 |", "|---|---|---|"]
            for k, v, ta, tb in cells[:20]:
                sa = (ta or {}).get("text") or ""
                sb = (tb or {}).get("text") or ""
                out.append(f"| {k[2]}×{k[3]} | {sa[:70]} | {sb[:70]} |")
            if len(cells) > 20:
                out.append(f"| … | 其余 {len(cells)-20} 格见判读库 | |")
            out.append("")

    # ---- P0-2 全 link 边 ----
    p0_link = [r for r in per_edge if r["judged"] and r["counts"].get("link", 0) == r["judged"]]
    out += ["## 二、P0 全 link 边（两捆题分不开）", ""]
    if not p0_link:
        out += ["无。", ""]
    else:
        out += ["整条边每一格都判 link，说明这两捆题在语义上找不到可分界的证据。", ""]
        out += ["| 边 | 假设 | 格数 | 处理方向 |", "|---|---|---|---|"]
        for r in p0_link:
            out.append(f"| {name(r['a'])} × {name(r['b'])} | {r['h'] or '—'} | {r['n']} | "
                       f"换版本、或只靠预调研 HTMT 判 |")
        out.append("")

    # ---- 逐格 link 清单 ----
    link_cells = []
    for r in per_edge:
        for k, v in r["rows"].items():
            if v["verdict"] == "link":
                link_cells.append((r, k, v))
    out += ["## 二·五、逐格 link 清单（两捆题局部重叠）", ""]
    if not link_cells:
        out += ["无。", ""]
    else:
        out += [f"共 {len(link_cells)} 格。预调研出题级相关矩阵时，这几对的相关应高于同边其他格。", ""]
        out += ["| 边 | 假设 | 格 | A 题面 | B 题面 | pred | 判据 |", "|---|---|---|---|---|---|---|"]
        for r, k, v in link_cells:
            a_it, b_it = item(k[0], k[2]), item(k[1], k[3])
            out.append(f"| {name(r['a'])} × {name(r['b'])} | {r['h'] or '—'} | {k[2]}×{k[3]} "
                       f"| {a_it.get('text') or ''} | {b_it.get('text') or ''} "
                       f"| {v.get('pred') or '—'} | {v.get('note') or ''} |")
        out.append("")

    # ---- P1 高撞车率 ----
    hot_pairs = []
    for d in per_pair.values():
        if d["judged"] < 8:
            continue
        link_n = d["counts"].get("link", 0)
        rate = link_n / d["judged"]
        if rate >= 2 / 3:
            hot_pairs.append((rate, d, link_n))
    hot_pairs.sort(key=lambda x: -x[0])
    out += ["## 三、P1 高撞车率（link ≥ 2/3）", ""]
    if not hot_pairs:
        out.append("无。")
    else:
        out += ["两捆题大半都在讲同一件事。同一模型里相邻的两个构念这样，预调研要专核这一对的 HTMT。", ""]
        out += ["| 构念对 | 假设 | link | 已判 | 占比 |", "|---|---|---|---|---|"]
        for rate, d, link_n in hot_pairs:
            o = orient.get(frozenset((d["ca"], d["cb"]))) or (d["ca"], d["cb"])
            out.append(f"| {zh.get(o[0], o[0])} → {zh.get(o[1], o[1])} | {d['h'] or '—'} "
                       f"| {link_n} | {d['judged']} | {rate*100:.0f}% |")
    out.append("")

    # ---- P1 方向冲突格 ----
    out += ["## 四、P1 方向冲突格（conflict）", ""]
    any_conf = False
    for r in per_edge:
        cf = [(k, v) for k, v in r["rows"].items() if v["verdict"] == "conflict"]
        if not cf:
            continue
        any_conf = True
        out += [f"- {name(r['a'])} × {name(r['b'])}：{len(cf)} 格", "  "]
        for k, v in cf[:10]:
            ta = item(k[0], k[2])
            tb = item(k[1], k[3])
            out.append(f"  - {k[2]}×{k[3]}：{(ta.get('text') or '')[:60]} ‖ {(tb.get('text') or '')[:60]}")
    if not any_conf:
        out.append("无。")
    out.append("")

    # ---- P1-2 link 但无影响落点 ----
    out += ["## 五、P1 判了 link 却没有影响落点（pred=0）", ""]
    odd = []
    for r in per_edge:
        cells = [(k, v) for k, v in r["rows"].items()
                 if v["verdict"] == "link" and (v.get("pred") or "").strip() == "0"]
        if cells:
            odd.append((r, cells))
    if not odd:
        out.append("无。")
    else:
        out += ["边上来往密切，但对假设检验不预期任何相关——要么判宽了，要么只是措辞像。", ""]
        for r, cells in odd:
            out.append(f"- {name(r['a'])} × {name(r['b'])}：{len(cells)} 格")
    out.append("")

    # ---- P1-3 层级混题 ----
    out += ["## 六、P1 层级混题（一边个人层、一边组织层）", ""]
    mix = []
    for r in per_edge:
        hits = []
        for k, v in r["rows"].items():
            ta = item(k[0], k[2])
            tb = item(k[1], k[3])
            la, lb = _layer(ta.get("text") or ""), _layer(tb.get("text") or "")
            if {la, lb} == {"个人", "组织"}:
                hits.append((k, la, lb, ta.get("text") or "", tb.get("text") or ""))
        if hits:
            mix.append((r, hits))
    layer_items: dict[tuple, dict] = {}
    if not mix:
        out.append("无。")
    else:
        # 按「出问题的题项」聚合：同一道个人层题通常同时撞多条对面边，
        # 按边铺表会把同一件事写三遍，人读不动。
        by_item: dict[tuple, dict] = {}
        cell_total = 0
        for r, hits in mix:
            cell_total += len(hits)
            for k, la, lb, ta, tb in hits:
                if la == "个人":
                    key, text = (k[0], k[2]), ta
                else:
                    key, text = (k[1], k[3]), tb
                d = by_item.setdefault(key, {"text": text, "edges": defaultdict(int)})
                o = orient.get(frozenset((r["ca"], r["cb"]))) or (r["ca"], r["cb"])
                d["edges"][f"{zh.get(o[0], o[0])}→{zh.get(o[1], o[1])}"] += 1
        out += [f"{len(by_item)} 道个人层题项混在组织层量表里，波及 {cell_total} 格（{len(mix)} 条边）。", ""]
        out += ["处理：问卷导语统一改成企业整体指代（our firm / the company），方法部分声明；"
                "指代改不掉的题就换组织层版本。", ""]
        out += ["| 题 | 题面 | 撞到哪些边 | 格数 |", "|---|---|---|---|"]
        for (vid, num), d in sorted(by_item.items()):
            ps = "；".join(f"{p} {c}" for p, c in d["edges"].items())
            out.append(f"| {vid}#{num} | {d['text']} | {ps} | {sum(d['edges'].values())} |")
        out.append("")
        layer_items = by_item
    out.append("")
    # ---- P1-4 泛题（跨构念对重复出现才算问题） ----
    out += ["## 七、P1 泛题（同一题在多个构念对上都给正预期）", ""]
    incident: dict[str, int] = defaultdict(int)
    for key in (model.get("arrows") or {}):
        parts = key.split("-")
        if len(parts) == 2:
            incident[parts[0].upper()] += 1
            incident[parts[1].upper()] += 1
    for m in (model.get("moderators") or []):
        for k in (m.get("path", ""), m.get("variable", "")):
            for part in k.split("-"):
                if part:
                    incident[part.upper()] += 1
    fan_item: dict[str, list] = defaultdict(list)
    code_of_node = {nid: (nd.get("construct_code") or "").upper() for nid, nd in node_by_id.items()}
    for r in per_edge:
        by_item = defaultdict(lambda: [0, 0])
        for k, v in r["rows"].items():
            pv = (v.get("pred") or "").strip()
            if not pv:
                continue
            for node_id, idx in ((k[0], k[2]), (k[1], k[3])):
                key = f"{node_id}#{idx}"
                by_item[key][1] += 1
                if pv in ("2", "1"):
                    by_item[key][0] += 1
        for key, (pos, tot) in by_item.items():
            # 终点的多个预测变量会让同一题在每条入边都给正预期，这是模型结构不是题面太泛
            # 一个构念在模型里挂了两条以上边时，它的核心题必然跟两侧都对上，这是结构不是题面太泛
            if incident.get(code_of_node.get(key.rsplit("#", 1)[0], ""), 0) >= 2:
                continue
            if tot >= 4 and pos / tot >= 0.85:
                pair = f"{zh.get(r['ca'], r['ca'])}×{zh.get(r['cb'], r['cb'])}"
                fan_item[key].append((pair, pos, tot))
    fan = [(k, v) for k, v in fan_item.items() if len({p for p, _, _ in v}) >= 2]
    if not fan:
        out.append("无。")
    else:
        out += ["一道题对整捆对面题都给正预期，而且在不止一条构念对上都这样，大概率是这题问得太泛。", ""]
        out += ["| 题 | 出现构念对 | 正预期 | 题面 |", "|---|---|---|---|"]
        for key, recs in fan:
            vid, num = key.rsplit("#", 1)
            tx = (item(vid, int(num)).get("text") or "")[:55]
            ps = "; ".join(f"{p} {a}/{b}" for p, a, b in recs)
            out.append(f"| {key} | {ps} | — | {tx} |")
    out.append("")

    # ---- 按构念对聚合的影响预期 ----
    out += ["## 八、每个构念对的影响预期（对照预调研用）", ""]
    out += ["A 轨列：实测 = 有研究测过对这一对；间接 = 只有邻近研究；未查 = 本轮没检索。", ""]
    out += ["| 构念对 | 假设 | 版本对 | 格数 | A 轨 | verdict 分布 | pred 均值 | pred 分布 |",
            "|---|---|---|---|---|---|---|---|"]
    def _pm(d):
        tot = sum(d["preds"].values())
        if not tot:
            return None
        return round(sum(int(k) * c for k, c in d["preds"].items()) / tot, 2)
    for d in sorted(per_pair.values(), key=lambda x: -( _pm(x) if _pm(x) is not None else -9)):
        vd = " / ".join(f"{k} {v}" for k, v in sorted(d["counts"].items(), key=lambda x: -x[1]))
        pd = " / ".join(f"{PRED_LABEL.get(k,k)} {v}" for k, v in
                        sorted(d["preds"].items(), key=lambda x: PRED_ORDER.index(x[0]))) or "—"
        m = _pm(d)
        pm = f"{m:+.2f}" if m is not None else "—"
        ev = min((t for t in d["tiers"] if t in ("1", "2")), default=None)
        ev_txt = {"1": "实测", "2": "间接"}.get(ev, "未查")
        o = orient.get(frozenset((d["ca"], d["cb"]))) or (d["ca"], d["cb"])
        out.append(f"| {zh.get(o[0], o[0])} → {zh.get(o[1], o[1])} | {d['h'] or '—'} "
                   f"| {d['versions']} | {d['n']} | {ev_txt} | {vd} | {pm} | {pd} |")
    out.append("")

    # ---- 预调研盯测清单 ----
    hot = []
    for r in per_edge:
        for k, v in r["rows"].items():
            pv = (v.get("pred") or "").strip()
            if pv in ("2", "-2", "-1"):
                ta = item(k[0], k[2])
                tb = item(k[1], k[3])
                hot.append((pv, r, k, ta.get("text") or "", tb.get("text") or ""))
    out += ["## 九、预调研必盯的格（pred ±2 或负向）", ""]
    if not hot:
        out += ["无（当前多数格尚未填 pred）。", ""]
    else:
        out += ["预试 N=100 出题级相关矩阵后，逐格对回来；这几格相关不显著或反号，说明机制句写错了。", ""]
        out += ["| pred | 边 | 格 | A 题面 | B 题面 |", "|---|---|---|---|---|"]
        for pv, r, k, ta, tb in sorted(hot, key=lambda x: PRED_ORDER.index(x[0]))[:30]:
            out.append(f"| {PRED_LABEL[pv]} | {zh.get(r['ca'],r['ca'])}×{zh.get(r['cb'],r['cb'])} "
                       f"| {k[2]}×{k[3]} | {ta} | {tb} |")
        if len(hot) > 30:
            out.append(f"| … | 其余 {len(hot)-30} 格见判读库 | | | |")
    out.append("")

    # ---- 结论摘要（插到覆盖度之后） ----
    conf_n = sum(v for r in per_edge for k, v in r["counts"].items() if k == "conflict")
    link_n = sum(1 for r in per_edge for k, v in r["rows"].items() if v["verdict"] == "link")
    issues = []
    if link_n:
        issues.append(f"逐格 link {link_n} 处，两捆题在同一动作/对象上局部重叠，见「逐格 link 清单」")
    if p0_same:
        issues.append(f"P0 同指撞车 {len(p0_same)} 条边")
    if p0_link:
        issues.append(f"P0 全 link 边 {len(p0_link)} 条")
    if conf_n:
        issues.append(f"P1 方向冲突 {conf_n} 格")
    if odd:
        issues.append(f"P1 判 link 却无影响落点 {sum(len(c) for _, c in odd)} 格")
    if mix:
        if layer_items:
            first = next(iter(sorted(layer_items)))
            issues.append(f"P1 层级混题：{len(layer_items)} 道个人层题（{first[0]}#{first[1]} 等）"
                          f"混在组织层量表里，波及 {sum(len(h) for _, h in mix)} 格")
        else:
            issues.append(f"P1 层级/主语混题 {len(mix)} 条边")
    if hot_pairs:
        issues.append("P1 高撞车率 " + "、".join(
            f"{zh.get(d['ca'], d['ca'])}×{zh.get(d['cb'], d['cb'])} {r*100:.0f}%" for r, d, _ in hot_pairs))
    if fan:
        issues.append(f"P1 泛题 {len(fan)} 道")
    if pred_cells < total_cells:
        issues.append(f"影响预期（pred）只填了 {pred_cells:,}/{total_cells:,} 格，"
                      f"剩下 {total_cells - pred_cells:,} 格无法逐格对照预调研")
    clear = []
    if not p0_same:
        clear.append("同指撞车")
    if not p0_link:
        clear.append("全 link 边")
    if not conf_n:
        clear.append("方向冲突")
    if not odd:
        clear.append("link 却无 pred")
    if not mix:
        clear.append("层级混题")
    if not hot_pairs:
        clear.append("高撞车率")
    if not fan:
        clear.append("泛题")

    if issues:
        summary = ["## 结论", ""] + [f"{i}. {s}。" for i, s in enumerate(issues, 1)]
        if clear:
            summary += ["", f"其余检查为零：{'、'.join(clear)}。"]
        summary.append("")
    else:
        summary = ["## 结论", "", "模型边范围内未见结构性问题。", ""]
    out[summary_at:summary_at] = summary

    # ---- 九、调节位判读覆盖 ----
    mods = model.get("moderators") or []
    if mods:
        by_code = defaultdict(list)
        for n in nodes:
            if not _retired(n["id"]):
                by_code[(n.get("construct_code") or "").upper()].append(n)
        out += ["## 十、调节位判读覆盖（W×X / W×Y）", "",
                "调节只改单条箭头斜率，不沿链传导；判读只查 W 的题捆与被调节路径两端是否语义重叠。", ""]
        for m in mods:
            var = str(m.get("variable") or "").strip()
            path = str(m.get("path") or "").replace("→", "-")
            hyp = m.get("hypothesis") or "-"
            ends = [x.strip().upper() for x in path.split("-") if x.strip()]
            wnodes = by_code.get(var.upper(), [])
            out += [f"### {var} 调节 {path}（{hyp}）", ""]
            if not wnodes:
                out += [f"调节变量 {var} 在库中无在用节点，无法建格。", ""]
                continue
            out += ["| 版本对 | 计划格 | 已判 | link | same | none | conflict |",
                    "|---|---|---|---|---|---|---|"]
            tp = tj = tl = ts = 0
            for code in ends:
                for nv in wnodes:
                    for nn in by_code.get(code, []):
                        if nn["id"] == nv["id"]:
                            continue
                        planned = int(nv.get("n_items") or 0) * int(nn.get("n_items") or 0)
                        mine = {k: v for k, v in jrows.items() if {k[0], k[1]} == {nv["id"], nn["id"]}}
                        c = defaultdict(int)
                        for v in mine.values():
                            c[v["verdict"]] += 1
                        out.append(f"| {nv['id']} × {nn['id']} | {planned} | {len(mine)} | "
                                   f"{c['link']} | {c['same']} | {c['none']} | {c['conflict']} |")
                        tp += planned
                        tj += len(mine)
                        tl += c["link"]
                        ts += c["same"]
            out += ["", f"合计 {tp:,} 格，已判 {tj:,} 格；link {tl} / same {ts}。"]
            if ts:
                out.append(f"same {ts} 格：题面已在问同一件事，交互项写出来会和主效应混作一测。")
            if tp and tl / max(tp, 1) >= 0.5:
                out.append(f"P1 风险：link 占 {tl / tp * 100:.0f}%，W 与端点大半同问一件事，交互项解释要预先声明。")
            if tj < tp:
                out.append(f"尚缺 {tp - tj:,} 格未判。")
            out.append("")

    stats = {
        "edges": len(per_edge),
        "cells": total_cells,
        "judged": total_judged,
        "pred_cells": pred_cells,
        "p0_same_edges": len(p0_same),
        "p0_link_edges": len(p0_link),
        "conflict": sum(v for r in per_edge for k, v in r["counts"].items() if k == "conflict"),
        "mixed_layer_edges": len(mix),
        "hot": len(hot),
        "hot_pairs": len(hot_pairs),
    }
    return re.sub(r"## ([^\n]+)\n\n(无。)[^\n]*\n\n", r"## \1：无\n\n", "\n".join(out)) + "\n", stats


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--project", help="项目名或 measurement 目录")
    g.add_argument("--vault", help="直接给 bundle-wiki 路径")
    ap.add_argument("--out", default=None)
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--all-edges", action="store_true",
                    help="连非模型边（全组合）一起出，默认只出模型箭头覆盖的构念对")
    args = ap.parse_args()
    if args.vault:
        lib, vault = store.resolve(args.vault)
    else:
        lib, vault = store.resolve(args.project)
    text, stats = build(lib, all_edges=args.all_edges)
    dest = pathlib.Path(args.out) if args.out else vault / "evidence" / f"B_report_{datetime.date.today().isoformat()}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    if not args.quiet:
        print(f"[ok] {dest}")
        print(
            f"边 {stats['edges']} / 格 {stats['cells']:,} / 已判 {stats['judged']:,} / "
            f"带 pred {stats['pred_cells']:,}\n"
            f"P0 同指边 {stats['p0_same_edges']} / P0 全 link 边 {stats['p0_link_edges']} / "
            f"conflict {stats['conflict']} / 层级混题边 {stats['mixed_layer_edges']} / 必盯格 {stats['hot']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
