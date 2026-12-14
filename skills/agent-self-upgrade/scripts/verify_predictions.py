#!/usr/bin/env python3
"""可证伪预测账本：给每条已应用补丁登记一句「应该发生什么」，到期回查，不成立进 revert 候选。

用法：
  python3 verify_predictions.py list
  python3 verify_predictions.py add --id PR-01 --patch P-02 \
      --claim "11-05 起不再需要用户纠『瞎判断』" \
      --metric user_correction --pattern "瞎判断|瞎编|误导" \
      --op max --value 0 --start 2026-11-05 --end 2026-11-12 [--manual]
  python3 verify_predictions.py check [--date YYYY-MM-DD]

判定：check_by 当日或之后跑 check；op=max 表示观测值不得超过 value，op=min 表示不得低于。
结果写回 state/predictions.json，并出 state/prediction-check_<date>.md。
miss 只进「revert 候选」清单，不自动回滚（回滚仍需人工点头）。
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

WS = Path("/home/ubuntu/.nanobot/workspace")
STATE = WS / "skills/agent-self-upgrade/state"
LEDGER = STATE / "predictions.json"
SOURCES = {
    "user_inputs": WS / "memory/user_inputs.log",
    "usage": WS / "skills/.usage.log",
    # gateway.log 自 2026-12-03 20:51 起停更（gateway 改走 journald）；
    # 仅保留作历史兼容，回复类指标一律读会话库。
    "gateway": Path("/home/ubuntu/.nanobot/logs/gateway.log"),
}
SESSIONS_DIR = Path("/home/ubuntu/.nanobot/sessions")
TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2}:\d{2})")
RESP_RE = re.compile(r"\| Response to feishu:([^:]+(?::[^:]+)?): (.*)$")
USER_CHAT = "ou_1db5a116c768a094cef3fe7238c34aaf"  # 旧机器上的 chat id；本机不默认用它
RECORD_TS = re.compile(r"^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2}:\d{2})")


def assistant_rows_in_window(start: date, end: date, chat: str | None = None) -> list[tuple[str, str]]:
    """助手回复，取会话库（~/.nanobot/sessions/*/sessions.sqlite3，只读）。

    gateway.log 已停更，不能当数据源：读它会得到 0 条，op=max 0 会假判 hit。
    """
    out: list[tuple[str, str]] = []
    if not SESSIONS_DIR.is_dir():
        return out
    for db_path in sorted(SESSIONS_DIR.glob("*/sessions.sqlite3")):
        try:
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        except sqlite3.Error:
            continue
        try:
            rows = db.execute("select session_key, record from messages order by position").fetchall()
        except sqlite3.Error:
            continue
        finally:
            db.close()
        for session_key, record in rows:
            if chat and chat not in str(session_key):
                continue
            try:
                item = json.loads(record)
            except (TypeError, ValueError):
                continue
            if not isinstance(item, dict) or item.get("role") != "assistant":
                continue
            m = RECORD_TS.match(str(item.get("timestamp") or ""))
            if m is None:
                continue
            if not (start <= date.fromisoformat(m.group(1)) <= end):
                continue
            body = str(item.get("content") or "").strip()
            if body:
                out.append((f"{m.group(1)} {m.group(2)}", body))
    out.sort()
    return out



def load() -> dict:
    if not LEDGER.exists():
        return {"version": 1, "predictions": []}
    return json.loads(LEDGER.read_text(encoding="utf-8"))


def save(data: dict) -> None:
    STATE.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def rows_in_window(path: Path, start: date, end: date) -> list[tuple[str, str]]:
    """返回 [(timestamp, 行内容)]，只保留 start<=date<=end。"""
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = TS_RE.match(line)
        if not m:
            continue
        d = date.fromisoformat(m.group(1))
        if start <= d <= end:
            out.append((f"{m.group(1)} {m.group(2)}", line))
    return out


def tool_activity_in_window(start: date, end: date) -> list[tuple[str, str, str]]:
    """工具调用 → [(时间, 工具名, 参数或回包文本)]，来自会话库。用于 log_scan 类指标。"""
    out: list[tuple[str, str, str]] = []
    if not SESSIONS_DIR.is_dir():
        return out
    for db_path in sorted(SESSIONS_DIR.glob("*/sessions.sqlite3")):
        try:
            db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5)
        except sqlite3.Error:
            continue
        try:
            rows = db.execute("select record from messages order by position").fetchall()
        except sqlite3.Error:
            continue
        finally:
            db.close()
        for (record,) in rows:
            try:
                item = json.loads(record)
            except (TypeError, ValueError):
                continue
            if not isinstance(item, dict):
                continue
            m = RECORD_TS.match(str(item.get("timestamp") or ""))
            if m is None or not (start <= date.fromisoformat(m.group(1)) <= end):
                continue
            ts = f"{m.group(1)} {m.group(2)}"
            if item.get("role") == "assistant" and item.get("tool_calls"):
                for call in item["tool_calls"] or []:
                    fn = (call or {}).get("function") or {}
                    out.append((ts, str(fn.get("name") or ""), str(fn.get("arguments") or "")))
            elif item.get("role") == "tool":
                out.append((ts, "tool_result", str(item.get("content") or "")))
    out.sort()
    return out


def observe(pred: dict) -> tuple[str, list[str], str]:
    """返回 (观测结论, 证据行, 说明)。结论为 done / manual。"""
    metric = pred.get("metric", {})
    kind = metric.get("kind", "manual")
    win = pred["window"]
    start = date.fromisoformat(win["start"])
    end = date.fromisoformat(win["end"])
    thr = pred["threshold"]
    value = thr["value"]

    if kind == "manual":
        return "manual", [], "人工判定项"

    if kind == "user_correction":
        pat = re.compile(metric["pattern"])
        hits = [(ts, ln) for ts, ln in rows_in_window(SOURCES["user_inputs"], start, end)
                if pat.search(ln.split(" | ", 1)[-1])]
        return "done", [f"{ts} | {ln.split(' | ', 1)[-1][:80]}" for ts, ln in hits], f"命中 {len(hits)} 条用户原话"

    if kind in ("skill_run", "skill_read"):
        skill = metric["skill"]
        want = "run" if kind == "skill_run" else "read"
        hits = []
        for ts, ln in rows_in_window(SOURCES["usage"], start, end):
            parts = ln.split("\t")
            if len(parts) >= 3 and parts[1] == skill and parts[2] == want:
                hits.append(f"{ts} | {skill} {want}")
        return "done", hits, f"{skill} 被 {want} {len(hits)} 次"

    if kind == "response_scan":
        pat = re.compile(metric["pattern"])
        max_chars = int(metric.get("max_chars", 40))
        # 默认不按 chat 过滤：旧机器写死的 chat id 在本机不存在，按它过滤会得到 0 条再假判 hit。
        chat = metric.get("chat")
        rows = assistant_rows_in_window(start, end, chat)
        if not rows:
            return "empty", [], "窗口内会话库没有助手回复，源为空不判（不许当 0）"
        hits = []
        for ts, body in rows:
            if len(body) <= max_chars and pat.search(body):
                hits.append(f"{ts} | {body[:max_chars]}")
        return "done", hits, f"回复文本 ≤{max_chars} 字且命中「{metric['pattern']}」：{len(hits)} 条（窗口内共 {len(rows)} 条回复）"

    if kind == "log_scan":
        pat = re.compile(metric["pattern"])
        want_tool = metric.get("tool", "exec")
        rows = [(ts, name, txt) for ts, name, txt in tool_activity_in_window(start, end)
                if name == want_tool]
        if not rows:
            return "empty", [], f"窗口内没有 {want_tool} 调用，源为空不判（不许当 0）"
        excl = metric.get("exclude")
        ex = re.compile(excl) if excl else None
        hits = [f"{ts} | {txt[:100]}" for ts, _name, txt in rows
                if pat.search(txt) and not (ex and ex.search(txt))]
        return "done", hits, f"{want_tool} 命中「{metric['pattern']}」：{len(hits)} 条（窗口内共 {len(rows)} 次 {want_tool}）"

    if kind == "skill_any_run":
        hits = [f"{ts} | {ln.split(chr(9))[1]}" for ts, ln in rows_in_window(SOURCES["usage"], start, end)
                if len(ln.split("\t")) >= 3 and ln.split("\t")[2] == "run"]
        return "done", hits, f"任意 skill 被 run {len(hits)} 次"

    return "manual", [], f"未知指标类型 {kind}"


def judge(observed_n: int, thr: dict) -> str:
    if thr["op"] == "max":
        return "hit" if observed_n <= thr["value"] else "miss"
    return "hit" if observed_n >= thr["value"] else "miss"


def cmd_check(args) -> int:
    data = load()
    today = date.fromisoformat(args.date) if args.date else date.today()
    due, waiting, lines = [], [], []

    for pred in data["predictions"]:
        if pred.get("status") != "pending":
            continue
        check_by = date.fromisoformat(pred["check_by"])
        if check_by > today:
            waiting.append(pred)
            continue
        state, evidence, note = observe(pred)
        if state == "empty":
            # 源为空不是结论，保持 pending，等源里有数据再判。
            lines.append(f"- {pred['id']}：{note}")
            continue
        if state != "done":
            pred["status"] = "inconclusive"
            pred["verdict"] = {"checked_at": today.isoformat(), "note": note}
            continue
        n = len(evidence)
        verdict = judge(n, pred["threshold"])
        pred["status"] = verdict
        pred["verdict"] = {
            "checked_at": today.isoformat(),
            "observed": n,
            "expected": pred["threshold"],
            "note": note,
            "evidence": evidence[:5],
        }
        due.append(pred)

    save(data)

    lines.append(f"# 预测核查 · {today.isoformat()}")
    lines.append("")
    lines.append(f"- 到期核查：{len(due)} 条｜未到期：{len(waiting)} 条")
    if due:
        lines.append("")
        lines.append("| 预测 | 补丁 | 期望 | 实际 | 判定 |")
        lines.append("|---|---|---|---|---|")
        for p in due:
            exp = f"{p['threshold']['op']} {p['threshold']['value']}"
            lines.append(f"| {p['id']} | {p.get('patch_ref','-')} | {exp} | {p['verdict']['observed']} | **{p['status']}** |")
    misses = [p for p in due if p["status"] == "miss"]
    if misses:
        lines.append("")
        lines.append("## revert 候选（需人工点头，不自动回滚）")
        for p in misses:
            lines.append(f"- {p['id']}｜{p.get('patch_title','-')}｜{p['claim']}")
            lines.append(f"  - 观测：{p['verdict']['note']}")
            for e in p["verdict"]["evidence"][:3]:
                lines.append(f"  - {e}")

    report = STATE / f"prediction-check_{today.isoformat()}.md"
    STATE.mkdir(parents=True, exist_ok=True)
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n报告：{report}")
    return 0


def cmd_add(args) -> int:
    data = load()
    if any(p["id"] == args.id for p in data["predictions"]):
        print(f"id 已存在：{args.id}", file=sys.stderr)
        return 1
    metric = {"kind": "manual"} if args.manual else {"kind": args.metric}
    if not args.manual:
        if args.pattern:
            metric["pattern"] = args.pattern
        if args.skill:
            metric["skill"] = args.skill
        if args.max_chars is not None:
            metric["max_chars"] = args.max_chars
        if args.metric not in ("manual", "user_correction", "skill_run", "skill_read",
                              "skill_any_run", "response_scan"):
            print(f"未知 metric：{args.metric}", file=sys.stderr)
            return 1
    data["predictions"].append({
        "id": args.id,
        "patch_ref": args.patch,
        "patch_title": args.title or "",
        "claim": args.claim,
        "metric": metric,
        "window": {"start": args.start, "end": args.end},
        "threshold": {"op": args.op, "value": args.value},
        "check_by": args.check_by or args.end,
        "status": "pending",
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "verdict": None,
    })
    save(data)
    print(f"已登记 {args.id}")
    return 0


def cmd_list(args) -> int:
    data = load()
    if not data["predictions"]:
        print("账本为空")
        return 0
    print(f"{'ID':<10}{'状态':<14}{'check_by':<12}{'补丁':<10}预测")
    for p in data["predictions"]:
        print(f"{p['id']:<10}{p.get('status',''):<14}{p['check_by']:<12}{p.get('patch_ref','-'):<10}{p['claim']}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list").set_defaults(func=cmd_list)

    a = sub.add_parser("add")
    a.add_argument("--id", required=True)
    a.add_argument("--patch", default="")
    a.add_argument("--title", default="")
    a.add_argument("--claim", required=True)
    a.add_argument("--metric", default="manual")
    a.add_argument("--pattern", default=None)
    a.add_argument("--skill", default=None)
    a.add_argument("--max-chars", dest="max_chars", type=int, default=None)
    a.add_argument("--manual", action="store_true")
    a.add_argument("--op", choices=["max", "min"], default="max", dest="op")
    a.add_argument("--value", type=int, required=True)
    a.add_argument("--start", required=True)
    a.add_argument("--end", required=True)
    a.add_argument("--check-by", dest="check_by", default=None)
    a.set_defaults(func=cmd_add)

    c = sub.add_parser("check")
    c.add_argument("--date", default=None)
    c.set_defaults(func=cmd_check)

    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
