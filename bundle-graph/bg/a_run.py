#!/usr/bin/env python3
"""A 轨批量跑器：edge by edge 把各项目的 A 轨表填完。

子命令
  start --project P    开工：报下一条边 + 给出滚动执行/收口命令（A 轨全流程入口）
  tick --project P     一个 tick 的固定动作单：报下一条边 + log/CSV/档位/收口/欠单命令；队列空则给收口指令
  next                 报下一条待跑边（含项目、箭号、格数、已有行数、口诀清单）
  done <project> <edge> --note "一句话结论"   标记该边收口（行数/档位从表里重算）
  status               全队列进度
  finish               收口检查 + 出交付报告（md）到 projects/<P>/deliverables/
  job <cron_job_id>    记录定时任务 id，便于收口后删除
  reset --project P    清掉某项目进度（重跑用）

状态文件：<root>/<project>/measurement/A_track_state.json
队列配置：<KB>/measurement/bundle-graph/a-run-queue.json（跨项目运行态，与判读库同层）
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import pathlib
import subprocess
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import a_sheet as AS        # noqa: E402
import workbench as WB      # noqa: E402
from lib import profile      # noqa: E402

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/"bg-library"))


DEFAULT_ROOT = _bee_kb() / "projects"
LIB_ROOT = _bee_kb() / "measurement" / "bundle-graph"
QUEUE_CFG = LIB_ROOT / "a-run-queue.json"
REQUESTS = HERE.parent.parent / "literature-request" / "scripts" / "requests.py"


def load_queue() -> dict:
    if QUEUE_CFG.exists():
        return json.loads(QUEUE_CFG.read_text(encoding="utf-8"))
    return {"projects": [profile.get("default_project")], "minutes_per_run": 15}


RULE_HEADER = (
    "=== A 轨规则（固定，不用每轮重读会话）===\n"
    "顺序：只跑队列里点名的项目与顺序，未点名的项目不动；单轮 15 分钟预算，不问不确认。\n"
    "输出：BUSY / SKIP 一字不发；进行中只回一行「<project>｜<edge>｜tier1 X/tier2 Y/tier3 Z｜剩余 N」；"
    "QUEUE_EMPTY 不沉默——finish → 报告发出 → 报边数/行数/档位分布/欠单数 → 删 cron。\n"
    "红线：不 commit / 不 push / 不改 skill 脚本。"
)


def print_rule_header() -> None:
    print(RULE_HEADER)
    print()



def state_note(st: dict, r: dict) -> str:
    """收口记录可能用简写（PU::TR）也可能用全 id；两处都试，避免报表空白。"""
    for cand in (edge_key(r), edge_key(r).replace("__", "::"), f"{r['ca']}::{r['cb']}", f"{r['cb']}::{r['ca']}",
                 f"{r['a']}__{r['b']}", f"{r['b']}__{r['a']}"):
        note = st["edges"].get(cand, {}).get("note")
        if note:
            return note
    return ""

def vault_of(root: pathlib.Path, project: str) -> pathlib.Path:
    """A 轨表与检索记录落在视图 vault（bundle-wiki/evidence/a_sheets）；
    库侧文件（model/nodes/judgments）由 store.resolve 从 lib 读。"""
    return root / project / "measurement" / "bundle-wiki"


def state_path(root: pathlib.Path, project: str) -> pathlib.Path:
    return root / project / "measurement" / "A_track_state.json"


def load_state(root: pathlib.Path, project: str) -> dict:
    p = state_path(root, project)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"project": project, "edges": {}, "cron_job_id": None}


def save_state(root: pathlib.Path, project: str, st: dict) -> None:
    p = state_path(root, project)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def project_edges(root: pathlib.Path, project: str) -> list[dict]:
    vault = vault_of(root, project)
    if not vault.exists():
        return []
    nodes = WB.load_nodes(vault)
    model = WB.load_model(vault)
    pairs = WB.arrow_pairs(model)
    return WB.necessary_edges(vault, nodes, pairs)


def edge_key(r: dict) -> str:
    return "::".join(sorted([r["a"], r["b"]]))


def h_label(model: dict, r: dict) -> str:
    key = tuple(sorted([r["ca"], r["cb"]]))
    for k, h in (model.get("arrows") or {}).items():
        parts = [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()]
        if len(parts) == 2 and tuple(sorted(parts)) == key:
            return str(h)
    for k in (model.get("estimated") or []):
        parts = ([str(x).strip() for x in k] if isinstance(k, (list, tuple))
                 else [x.strip() for x in str(k).replace("→", "-").split("-") if x.strip()])
        if len(parts) == 2 and tuple(sorted(parts)) == key:
            return "—(估计)"
    return "—"


def sheet_stats(root: pathlib.Path, project: str) -> dict[tuple[str, str], dict]:
    return AS.collect(vault_of(root, project))


def cmd_next(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    q = load_queue()
    for project in q["projects"]:
        vault = vault_of(root, project)
        if not vault.exists():
            continue
        st = load_state(root, project)
        rows = project_edges(root, project)
        if not rows:
            continue
        stats = sheet_stats(root, project)
        model = WB.load_model(vault)
        pending = [r for r in rows if edge_key(r) not in st["edges"]]
        arrow_cells = {}
        for r in rows:
            k = tuple(sorted([r["ca"], r["cb"]]))
            arrow_cells[k] = arrow_cells.get(k, 0) + r["cells"]
        # 先按整条箭头的格数（重箭先跑），同一箭头内的版本对按格数降序
        pending.sort(key=lambda r: (-arrow_cells[tuple(sorted([r["ca"], r["cb"]]))], -r["cells"]))
        proj_left = sum(arrow_cells[k] for k in {tuple(sorted([x["ca"], x["cb"]])) for x in pending})
        if not pending:
            continue
        r = pending[0]
        info = stats.get(tuple(sorted([r["a"], r["b"]])), {})
        done_n = len(rows) - len(pending)
        print("=== NEXT ===")
        print(f"项目      {project}")
        print(f"边        {r['a']} × {r['b']}")
        print(f"箭头      {r['ca']}×{r['cb']}  {h_label(model, r)}")
        print(f"格数      {r['cells']}（B 已判 {r['judged']}）")
        print(f"进度      {done_n}/{len(rows)} 条边已收口｜剩余 {len(pending)} 条 / {proj_left} 格")
        print(f"表        现有 {info.get('rows', 0)} 行 / tier1 {info.get('tier1', 0)} / tier2 {info.get('tier2', 0)} / 库外 {info.get('outside', 0)}")
        print(f"检索记录  {'有' if info.get('has_log') else '无'}")
        print(f"路径      {info.get('path')}")
        print()
        print("动作：先写 3 条式子 + 排除词进 log → 摘要级筛 → Crossref 核书目 → 填行 → 写结论 → done")
        print(f"收口命令：python3 {pathlib.Path(__file__)} done {project} '{edge_key(r)}' --note \"一句话结论\"")
        return 0
    print("QUEUE_EMPTY")
    return 0


def _next_out(args) -> str:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cmd_next(args)
    return buf.getvalue().rstrip()


def _pick(out: str, label: str) -> str:
    for line in out.splitlines():
        if line.startswith(label):
            return line[len(label):].strip()
    return ""


def _ensure_queued(project: str) -> None:
    """start / tick 点名的项目一定在队列里，否则 next 永远看不到它。"""
    q = load_queue()
    if project in q.get("projects", []):
        return
    q.setdefault("projects", []).append(project)
    QUEUE_CFG.write_text(json.dumps(q, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def cmd_start(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    project = args.project
    _ensure_queued(project)
    rows = project_edges(root, project)
    st = load_state(root, project)
    left = [r for r in rows if edge_key(r) not in st["edges"]]
    print_rule_header()
    print(f"A 轨范围：{project} · {len(rows)} 条边（剩 {len(left)}）")
    print()
    out = _next_out(args)
    print(out)
    print()
    if not left:
        print("队列已空 → 收口：")
        print(f"  python3 {pathlib.Path(__file__).resolve()} finish")
        return 0
    print("滚动执行：建 cron 每 15 分钟跑一次")
    print(f"  python3 {pathlib.Path(__file__).resolve()} tick --project {project}")
    print(f"一条边收口：done → {REQUESTS} feed --project {project}")
    return 0


def cmd_tick(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    _ensure_queued(args.project)
    print_rule_header()
    out = _next_out(args)
    print(out)
    print()
    me = pathlib.Path(__file__).resolve()
    if "QUEUE_EMPTY" in out:
        print("=== 收口 ===")
        print(f"  python3 {me} finish")
        print("  报告 projects/<P>/deliverables/<P>_A_track_<日期>.md → 飞书附件")
        print("  删 cron（job id 见 projects/<P>/measurement/A_track_state.json）")
        return 0
    project = _pick(out, "项目") or args.project
    edge = _pick(out, "边").replace(" × ", "::")
    path = _pick(out, "路径")
    log = path[:-4] + ".log.md" if path.endswith(".csv") else path + ".log.md"
    print("=== 本 tick 固定动作 ===")
    print(f"1. 写 3 条检索式 + 排除词 → {log}")
    print("2. web_search 摘要级筛 → 有 DOI 的 Crossref 核书目（题名/年份/刊名/卷期页）")
    print(f"3. 逐行填 {path}")
    print("   列 ref,citation,doi,constructs,version_scope,sample,n,reported,es_type,r,tier,evidence,pdf,library,note")
    print("   tier：1 报了 r/β/相关矩阵的实测 / 2 间接 / 3 未查；库外文献只进表不挂边")
    print(f"4. 结论写 log → python3 {me} done {project} '{edge}' --note \"一句话结论\"")
    print(f"5. 欠单：python3 {REQUESTS} feed --project {project}（只登记，不下载）")
    print("6. 库里已有实测顺手挂边：workbench.py --project <P> add-edge --a <A> --b <B> --tier 1 --dir + --study <cite-key>")
    return 0


def cmd_done(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    project = args.project
    key = args.edge
    stats = sheet_stats(root, project)
    # 允许简写（PU::TR）与全 id（PU-Davis1989-6::TR-Mcknight2002-11）两种写法
    edges = project_edges(root, project)
    ids = {r[k] for r in edges for k in ("a", "b")}

    def resolve(part: str) -> str:
        if part in ids:
            return part
        for r in edges:
            if part in (r.get("ca"), r.get("cb")):
                return r["a"] if part == r.get("ca") else r["b"]
        return part

    # 全 id 写法（A-v1__B-v1）按 "__" 拆；简写写法（PU::TR）按 "::" 拆
    parts = key.split("__") if "__" in key else key.split("::")
    info = stats.get(tuple(sorted(resolve(p) for p in parts)), {})
    st = load_state(root, project)
    st["edges"][key] = {
        "status": "done",
        "done_at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M"),
        "rows": info.get("rows", 0),
        "tier1": info.get("tier1", 0),
        "tier2": info.get("tier2", 0),
        "outside": info.get("outside", 0),
        "analyzable": info.get("analyzable", 0),
        "note": args.note or "",
    }
    save_state(root, project, st)
    rows = project_edges(root, project)
    left = len(rows) - len(st["edges"])
    print(f"[ok] {project} {key} 收口（表内 {info.get('rows', 0)} 行 / tier1 {info.get('tier1', 0)} / tier2 {info.get('tier2', 0)} / 库外 {info.get('outside', 0)}）｜剩余 {left} 条")
    if left == 0:
        print(f"PROJECT_DONE {project}")
        nxt = [p for p in load_queue()["projects"] if p != project and vault_of(root, p).exists()
               and len(project_edges(root, p)) > len(load_state(root, p)["edges"])]
        if nxt:
            print(f"NEXT_PROJECT {nxt[0]}")
        else:
            print("ALL_DONE")
    return 0


def cmd_status(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    q = load_queue()
    for project in q["projects"]:
        rows = project_edges(root, project)
        if not rows:
            continue
        st = load_state(root, project)
        done = [k for k in st["edges"]]
        print(f"{project}: {len(done)}/{len(rows)} 条边收口")
        for r in sorted(rows, key=lambda x: -x["cells"]):
            k = edge_key(r)
            mark = "✓" if k in st["edges"] else "·"
            note = state_note(st, r)
            print(f"  {mark} {r['cells']:>5} 格  {r['a']} × {r['b']}  {note}")
    return 0


def cmd_finish(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    q = load_queue()
    today = datetime.now().astimezone().strftime("%Y-%m-%d")
    out_files = []
    print_rule_header()
    for project in q["projects"]:
        vault = vault_of(root, project)
        if not vault.exists():
            continue
        rows = project_edges(root, project)
        if not rows:
            continue
        st = load_state(root, project)
        stats = sheet_stats(root, project)
        model = WB.load_model(vault)
        lines = [f"# {project} · A 轨实证对照汇总（{today}）", "",
                 "生成时间：" + datetime.now().astimezone().strftime("%Y-%m-%d %H:%M (UTC+8)"),
                 "时效等级：30d", "重核条件：检索库额度变化 / 版本增删 / 模型箭头变更", "",
                 f"必要边 {len(rows)} 条，已收口 {len(st['edges'])} 条。", "",
                 "| 箭头 | 假设 | 边（版本对） | 格数 | 行数 | t1 | t2 | 库外 | 结论 |",
                 "|---|---|---|---|---|---|---|---|---|"]
        detail = []
        for r in sorted(rows, key=lambda x: -x["cells"]):
            k = edge_key(r)
            info = stats.get(tuple(sorted([r["a"], r["b"]])), {})
            note = state_note(st, r)
            lines.append(f"| {r['ca']}×{r['cb']} | {h_label(model, r)} | {r['a']} × {r['b']} | {r['cells']} | "
                         f"{info.get('rows', 0)} | {info.get('tier1', 0)} | {info.get('tier2', 0)} | "
                         f"{info.get('outside', 0)} | {note} |")
            p = info.get("path")
            studies = []
            if p and pathlib.Path(p).exists():
                for row in AS.read_sheet(pathlib.Path(p)):
                    if not row.get("ref"):
                        continue
                    studies.append(f"- `{row.get('tier', '—')}` {row.get('ref', '')} — "
                                   f"{str(row.get('citation', '')).split('. http')[0]}"
                                   + (f"｜N={row.get('n')}" if str(row.get("n") or "").strip() else "")
                                   + (f"｜r={row.get('r')}" if str(row.get("r") or "").strip() else ""))
            detail.append(f"\n### {r['ca']}×{r['cb']} {h_label(model, r)} — {r['a']} × {r['b']}"
                          f"（{r['cells']} 格）\n")
            detail.append(note or "（未填结论）")
            detail.append("")
            detail.extend(studies or ["- 无入表文献"])
        body = "\n".join(lines + detail) + "\n"
        d = root / project / "deliverables"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"{project}_A_track_{today}.md"
        f.write_text(body, encoding="utf-8")
        out_files.append((project, f, len(rows), len(st["edges"])))
        print(f"[ok] {f}")
        # 顺带跑一遍 a_sheet 自查
        rc = AS.check(vault)
        print(f"     a-sheet --check rc={rc}")
    print("\n=== 收口汇总 ===")
    for project, f, total, done in out_files:
        print(f"{project}: {done}/{total} 条边 · {f}")
    return 0


def cmd_job(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    for project in load_queue()["projects"]:
        if vault_of(root, project).exists():
            st = load_state(root, project)
            st["cron_job_id"] = args.job_id
            save_state(root, project, st)
    print(f"[ok] 记录定时任务 {args.job_id}")
    return 0


def cmd_reset(args) -> int:
    root = pathlib.Path(args.root).expanduser()
    p = state_path(root, args.project)
    if p.exists():
        p.unlink()
    print(f"[ok] 清空 {args.project} 进度")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(DEFAULT_ROOT))
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("start")
    p.add_argument("--project", required=True)
    p.set_defaults(fn=cmd_start)
    p = sub.add_parser("tick")
    p.add_argument("--project", required=True)
    p.set_defaults(fn=cmd_tick)
    sub.add_parser("next").set_defaults(fn=cmd_next)
    p = sub.add_parser("done")
    p.add_argument("project")
    p.add_argument("edge")
    p.add_argument("--note", default="")
    p.set_defaults(fn=cmd_done)
    sub.add_parser("status").set_defaults(fn=cmd_status)
    sub.add_parser("finish").set_defaults(fn=cmd_finish)
    p = sub.add_parser("job")
    p.add_argument("job_id")
    p.set_defaults(fn=cmd_job)
    p = sub.add_parser("reset")
    p.add_argument("--project", required=True)
    p.set_defaults(fn=cmd_reset)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())