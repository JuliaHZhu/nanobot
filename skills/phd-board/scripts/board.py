#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""phd-board：博士论文任务看板 CLI（PD 开题 + SP23 论文）。

数据默认放 ~/.nanobot/workspace/board/，用环境变量 BOARD_HOME 可改。

  tasks.json    在看板上的卡片（col = w1..w4 / park / done）
  backlog.json  还没上板的里程碑任务（PD-01..PD-11、S-1.1..S-7.4）
  done.log      完成 / 撤销 / 删除 / 上板日志，一行一条，制表符分隔
  任务看板.html 生成物，浏览器双击打开就是三视图看板

所有写操作都会把 tasks.json 的 revision 加一，version 跟着变成 r<n>；
看板 HTML 里存的 base 版本号跟文件不一致时，页面顶部会提示「文件更新了」。
"""

import argparse
import datetime as dt
import json
import os
import shutil
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = Path(__file__).resolve().parent / "template.html"
HOME = Path(os.environ.get("BOARD_HOME") or (Path.home() / ".nanobot/workspace/board"))
TASKS = HOME / "tasks.json"
BACKLOG = HOME / "backlog.json"
LOG = HOME / "done.log"
HTML_OUT = HOME / "任务看板.html"

WEEK_IDS = ["w1", "w2", "w3", "w4"]
COL_ORDER = WEEK_IDS + ["park", "done"]
PRIO_ORDER = ["P0", "P1", "P2", "P3", "none"]

DEFAULT_TAG_COLORS = {
    "PD": "#4b7bec",
    "SP23": "#26a69a",
    "SP21": "#9b59b6",
    "SP22": "#e67e22",
    "SP24": "#16a085",
    "SP20": "#95a5a6",
    "SP2": "#3498db",
}


# ---------------------------------------------------------------- 基础读写

def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def load(path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        die(f"{path} 不是合法 JSON：{exc}")


def blank_tasks():
    return {
        "revision": 0,
        "version": "r0",
        "plan": {"start": "2026-12-08", "range": "", "weeks": []},
        "tag_colors": dict(DEFAULT_TAG_COLORS),
        "cards": [],
    }


def load_tasks():
    return load(TASKS, blank_tasks())


def save_tasks(data):
    data["revision"] = int(data.get("revision", 0)) + 1
    data["version"] = "r%d" % data["revision"]
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = TASKS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(TASKS)


def write_log(action, card_id, note=""):
    HOME.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%dT%H:%M")
    with LOG.open("a", encoding="utf-8") as fh:
        fh.write(f"{stamp}\t{action}\t{card_id}\t{note}\n")


# ---------------------------------------------------------------- 小工具

def width(text):
    """中文字符按两格算，用来对齐表格。"""
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in str(text))


def pad(text, size):
    text = str(text)
    return text + " " * max(0, size - width(text))


def table(rows, headers=None):
    if not rows:
        print("（空）")
        return
    all_rows = ([headers] if headers else []) + rows
    sizes = [max(width(r[i]) for r in all_rows) for i in range(len(all_rows[0]))]
    for row in all_rows:
        print("  ".join(pad(c, sizes[i]) for i, c in enumerate(row)).rstrip())


def plan_start(data):
    raw = data.get("plan", {}).get("start") or "2026-12-08"
    return dt.date.fromisoformat(raw)


def due_date(data, due):
    """due 写成 MM-DD；跨年时按 plan 起始年 +1 推。"""
    if not due:
        return None
    start = plan_start(data)
    month, day = (int(x) for x in due.split("-")[:2])
    year = start.year if month >= start.month else start.year + 1
    try:
        return dt.date(year, month, day)
    except ValueError:
        return None


def sort_key(data, card):
    col = card.get("col", "park")
    col_i = COL_ORDER.index(col) if col in COL_ORDER else 99
    prio = card.get("prio", "none")
    prio_i = PRIO_ORDER.index(prio) if prio in PRIO_ORDER else 99
    dd = due_date(data, card.get("due"))
    return (col_i, prio_i, dd or dt.date.max, card.get("id", ""))


def today():
    return dt.date.today()


def done_ids(data):
    return {c["id"] for c in data["cards"] if c.get("col") == "done"}


def find(data, card_id):
    for card in data["cards"]:
        if card["id"] == card_id:
            return card
    return None


def fmt_card(data, card):
    dep = card.get("dep") or []
    open_dep = [d for d in dep if d not in done_ids(data)]
    return [
        card["id"],
        card.get("col", ""),
        card.get("prio") or "none",
        str(card.get("min") or 0),
        card.get("due") or "-",
        card.get("tag") or "-",
        card.get("title", ""),
        ("等 " + ",".join(open_dep)) if open_dep else "",
    ]


HEADERS = ["id", "周", "优先", "分钟", "截止", "标签", "任务", "阻塞"]


def print_cards(data, cards):
    table([fmt_card(data, c) for c in cards], HEADERS)


def sel_cards(data, week=None, tag=None, prio=None, col=None, include_done=False):
    out = []
    for card in data["cards"]:
        if not include_done and card.get("col") == "done":
            continue
        if week and card.get("col") != week:
            continue
        if col and card.get("col") != col:
            continue
        if tag and (card.get("tag") or "") != tag:
            continue
        if prio and (card.get("prio") or "none") != prio:
            continue
        out.append(card)
    return sorted(out, key=lambda c: sort_key(data, c))


# ---------------------------------------------------------------- 命令

def cmd_list(args):
    data = load_tasks()
    cards = sel_cards(data, week=args.week, tag=args.tag, prio=args.prio,
                      include_done=args.done)
    print_cards(data, cards)
    mins = sum(c.get("min") or 0 for c in cards if c.get("col") != "done")
    print(f"\n{len(cards)} 张，未完成合计 {mins // 60} h {mins % 60} min")


def cmd_show(args):
    data = load_tasks()
    card = find(data, args.id)
    if not card:
        die(f"没有这张卡：{args.id}")
    for key in ("id", "title", "output", "min", "tag", "due", "col", "prio", "dep",
                "status", "done_at", "note"):
        if key in card:
            print(f"{pad(key, 9)} {card[key]}")


def next_id(data, week):
    prefix = {"w1": "1", "w2": "2", "w3": "3", "w4": "4"}.get(week, "p")
    used = set()
    for card in data["cards"]:
        head, _, tail = card["id"].partition("-")
        if head == prefix and tail.isdigit():
            used.add(int(tail))
    n = 1
    while n in used:
        n += 1
    return f"{prefix}-{n}"


def cmd_add(args):
    data = load_tasks()
    week = args.week or "park"
    if week not in COL_ORDER:
        die(f"周取值只能是 {', '.join(COL_ORDER)}")
    card = {
        "id": args.id or next_id(data, week),
        "title": args.title,
        "output": args.output or "",
        "min": int(args.min or 0),
        "tag": args.tag or "",
        "due": args.due or "",
        "col": week,
        "prio": args.prio or "none",
        "dep": [d for d in (args.dep or "").split(",") if d],
        "status": "todo",
    }
    if find(data, card["id"]):
        die(f"id 已存在：{card['id']}")
    data["cards"].append(card)
    save_tasks(data)
    write_log("add", card["id"], card["title"])
    print(f"加了 {card['id']}　{card['title']}（{week}，{card['min']} 分钟）")


def cmd_update(args):
    data = load_tasks()
    card = find(data, args.id)
    if not card:
        die(f"没有这张卡：{args.id}")
    changed = []
    for field, value in (("title", args.title), ("output", args.output),
                         ("min", args.min), ("tag", args.tag), ("due", args.due),
                         ("prio", args.prio)):
        if value is None:
            continue
        if field == "min":
            value = int(value)
        card[field] = value
        changed.append(field)
    if args.week:
        card["col"] = args.week
        changed.append("col")
    if args.dep is not None:
        card["dep"] = [d for d in args.dep.split(",") if d]
        changed.append("dep")
    save_tasks(data)
    write_log("update", card["id"], ",".join(changed))
    print(f"改了 {card['id']}：{', '.join(changed)}")


def cmd_mv(args):
    data = load_tasks()
    if args.col not in COL_ORDER:
        die(f"目标列只能是 {', '.join(COL_ORDER)}")
    for card_id in args.ids:
        card = find(data, card_id)
        if not card:
            print(f"跳过不存在的 {card_id}")
            continue
        old = card.get("col")
        card["col"] = args.col
        write_log("mv", card_id, f"{old}->{args.col}")
        print(f"{card_id}：{old} → {args.col}")
    save_tasks(data)


def cmd_prio(args):
    data = load_tasks()
    if args.level not in PRIO_ORDER:
        die(f"优先级只能是 {', '.join(PRIO_ORDER)}")
    for card_id in args.ids:
        card = find(data, card_id)
        if not card:
            print(f"跳过不存在的 {card_id}")
            continue
        card["prio"] = args.level
        write_log("prio", card_id, args.level)
        print(f"{card_id} → {args.level}")
    save_tasks(data)


def cmd_done(args):
    data = load_tasks()
    for card_id in args.ids:
        card = find(data, card_id)
        if not card:
            print(f"跳过不存在的 {card_id}")
            continue
        if card.get("col") == "done":
            print(f"{card_id} 早就完成了")
            continue
        card["prev"] = card.get("col")
        card["col"] = "done"
        card["status"] = "done"
        card["done_at"] = today().isoformat()
        write_log("done", card_id, card.get("title", ""))
        print(f"完成 {card_id}　{card.get('title', '')}")
    save_tasks(data)
    left = [c for c in data["cards"] if c.get("col") != "done" and c.get("col") != "park"]
    print(f"剩下未完成 {len(left)} 张")


def cmd_undo(args):
    data = load_tasks()
    for card_id in args.ids:
        card = find(data, card_id)
        if not card:
            print(f"跳过不存在的 {card_id}")
            continue
        if card.get("col") != "done":
            print(f"{card_id} 本来就没完成")
            continue
        card["col"] = card.get("prev") or "park"
        card["status"] = "todo"
        card.pop("done_at", None)
        write_log("undo", card_id, card["col"])
        print(f"退回 {card_id} → {card['col']}")
    save_tasks(data)


def cmd_rm(args):
    data = load_tasks()
    for card_id in args.ids:
        card = find(data, card_id)
        if not card:
            print(f"跳过不存在的 {card_id}")
            continue
        data["cards"] = [c for c in data["cards"] if c["id"] != card_id]
        write_log("rm", card_id, card.get("title", ""))
        print(f"删了 {card_id}")
    save_tasks(data)


def cmd_next(args):
    data = load_tasks()
    live = [c for c in sel_cards(data) if c.get("col") != "park"]
    open_deps = {c["id"]: [d for d in (c.get("dep") or []) if d not in done_ids(data)] for c in live}
    ready = [c for c in live if not open_deps[c["id"]]]
    if not ready:
        print("没有可立刻动手的卡（都有前置没完成，或板上空了）")
        return
    for i, card in enumerate(ready[: args.n]):
        print(f"{i + 1}. {card['id']}  [{card.get('col')}] {card.get('prio') or 'none'} "
              f"{card.get('min') or 0}min  产出：{card.get('output') or '—'}")
        print(f"   {card.get('title')}")
    total = sum(c.get("min") or 0 for c in ready[: args.n])
    print(f"\n合计 {total} 分钟")


def cmd_today(args):
    data = load_tasks()
    now = today()
    live = [c for c in sel_cards(data) if c.get("col") not in ("park",)]
    due_soon, overdue = [], []
    for card in live:
        dd = due_date(data, card.get("due"))
        if not dd:
            continue
        if dd < now:
            overdue.append(card)
        elif dd == now:
            due_soon.append(card)
    print(f"今天 {now.isoformat()}")
    if overdue:
        print("\n过期没做：")
        print_cards(data, overdue)
    if due_soon:
        print("\n今天到期：")
        print_cards(data, due_soon)
    if not overdue and not due_soon:
        print("\n没有今天到期或过期的卡。")
    upcoming = [c for c in live if if_future(data, c, now)][:3]
    if upcoming:
        print("\n接下来三张：")
        print_cards(data, upcoming)


def if_future(data, card, now):
    dd = due_date(data, card.get("due"))
    return dd is not None and dd > now


def week_bounds(data, week_id):
    start = plan_start(data)
    if week_id not in WEEK_IDS:
        return None
    idx = WEEK_IDS.index(week_id)
    first = start + dt.timedelta(days=7 * idx)
    return first, first + dt.timedelta(days=6)


def cmd_week(args):
    data = load_tasks()
    week_id = args.week
    if week_id not in WEEK_IDS:
        die(f"周取值只能是 {', '.join(WEEK_IDS)}")
    cards = sel_cards(data, week=week_id, include_done=True)
    bounds = week_bounds(data, week_id)
    print(f"{week_id}　{bounds[0]} → {bounds[1]}")
    print_cards(data, cards)
    open_cards = [c for c in cards if c.get("col") != "done"]
    mins = sum(c.get("min") or 0 for c in open_cards)
    print(f"\n{len(cards)} 张（完成 {len(cards) - len(open_cards)}），"
          f"未完成 {mins // 60} h {mins % 60} min")


def cmd_plan(args):
    data = load_tasks()
    rows = []
    for week_id in WEEK_IDS:
        cards = [c for c in data["cards"] if c.get("col") == week_id]
        open_cards = [c for c in cards if c.get("col") != "done"]
        mins = sum(c.get("min") or 0 for c in open_cards)
        p0 = len([c for c in open_cards if c.get("prio") == "P0"])
        bounds = week_bounds(data, week_id)
        rows.append([week_id, f"{bounds[0]}~{bounds[1]}", len(cards), len(cards) - len(open_cards),
                     p0, f"{mins // 60}h{mins % 60:02d}"])
    park = [c for c in data["cards"] if c.get("col") == "park"]
    rows.append(["park", "停车场", len(park), 0, len([c for c in park if c.get("prio") == "P0"]),
                 f"{sum(c.get('min') or 0 for c in park) // 60}h"])
    table(rows, ["周", "日期", "张数", "完成", "P0", "剩余"])
    print(f"\n数据版本 {data.get('version')}，计划区间 {data.get('plan', {}).get('range') or '未填'}")


def cmd_stats(args):
    data = load_tasks()
    cards = data["cards"]
    print(f"数据版本 {data.get('version')}　共 {len(cards)} 张")
    for label, key, order in (("按列", "col", COL_ORDER), ("按标签", "tag", None),
                              ("按优先级", "prio", PRIO_ORDER)):
        counts = {}
        for card in cards:
            value = card.get(key) or ("none" if key == "prio" else "未填")
            counts[value] = counts.get(value, 0) + 1
        keys = order if order else sorted(counts)
        line = "　".join(f"{k}:{counts[k]}" for k in keys if k in counts)
        print(f"{label}　{line}")
    open_cards = [c for c in cards if c.get("col") not in ("done", "park")]
    mins = sum(c.get("min") or 0 for c in open_cards)
    print(f"板上未完成 {len(open_cards)} 张，合计 {mins // 60} h {mins % 60} min")


def cmd_blocked(args):
    data = load_tasks()
    done = done_ids(data)
    rows = []
    for card in sel_cards(data):
        open_dep = [d for d in (card.get("dep") or []) if d not in done]
        if open_dep:
            rows.append([card["id"], card.get("col", ""), card.get("title", ""), ",".join(open_dep)])
    if args.all:
        backlog = load(BACKLOG, {"items": []})["items"]
        for item in backlog:
            open_dep = [d for d in (item.get("dep") or []) if d not in done]
            if open_dep:
                rows.append([item["id"], "backlog", item.get("title", ""), ",".join(open_dep)])
    table(rows, ["id", "列", "任务", "等这些"])
    print(f"\n{len(rows)} 张被前置卡着")


def cmd_backlog(args):
    data = load(BACKLOG, {"items": []})
    items = data["items"]
    if args.wp:
        items = [i for i in items if i.get("wp") == args.wp]
    rows = [[i["id"], i.get("wp", ""), str(i.get("min") or 0), i.get("output", ""),
             ",".join(i.get("dep") or []) or "-", i.get("title", "")] for i in items]
    table(rows, ["id", "WP", "分钟", "产出", "依赖", "任务"])
    print(f"\n{len(items)} 项（未上板）")


def cmd_pull(args):
    data = load_tasks()
    back = load(BACKLOG, {"items": []})
    index = {item["id"]: item for item in back["items"]}
    week = args.week or "park"
    for item_id in args.ids:
        item = index.get(item_id)
        if not item:
            print(f"backlog 里没有 {item_id}")
            continue
        if find(data, item_id):
            print(f"板上已经有 {item_id}")
            continue
        card = {
            "id": item_id,
            "title": item.get("title", ""),
            "output": item.get("output", ""),
            "min": int(item.get("min") or 0),
            "tag": item.get("tag", ""),
            "due": item.get("due", ""),
            "col": week,
            "prio": args.prio or item.get("prio") or "P1",
            "dep": list(item.get("dep") or []),
            "status": "todo",
        }
        data["cards"].append(card)
        back["items"] = [i for i in back["items"] if i["id"] != item_id]
        write_log("pull", item_id, week)
        print(f"上板 {item_id} → {week}　{item.get('title', '')}")
    save_tasks(data)
    HOME.mkdir(parents=True, exist_ok=True)
    BACKLOG.write_text(json.dumps(back, ensure_ascii=False, indent=1), encoding="utf-8")


def cmd_log(args):
    if not LOG.exists():
        print("还没有日志")
        return
    lines = [ln.rstrip("\n") for ln in LOG.read_text(encoding="utf-8").splitlines() if ln.strip()]
    for line in lines[-args.n:]:
        parts = line.split("\t")
        print("　".join(parts))


def cmd_html(args):
    data = load_tasks()
    if not TEMPLATE.exists():
        die(f"找不到模板：{TEMPLATE}")
    payload = {
        "version": data.get("version", "r0"),
        "plan": data.get("plan", {}),
        "weeks": data.get("plan", {}).get("weeks", []),
        "tag_colors": data.get("tag_colors", DEFAULT_TAG_COLORS),
        "cards": [
            {k: c.get(k) for k in ("id", "title", "output", "min", "tag", "due", "col", "prio", "dep")}
            for c in data["cards"]
        ],
        "deleted": [],
    }
    text = TEMPLATE.read_text(encoding="utf-8")
    text = text.replace("__TITLE__", args.title or "博士论文任务看板")
    text = text.replace("__DATA__", json.dumps(payload, ensure_ascii=False, indent=1))
    out = Path(args.out) if args.out else HTML_OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"写好 {out}（{len(payload['cards'])} 张卡，{out.stat().st_size} 字节）")


def cmd_import(args):
    data = load_tasks()
    src = Path(args.file)
    payload = load(src, None)
    if not payload or "cards" not in payload:
        die("这个文件不像看板导出的 JSON（缺 cards）")
    by_id = {c["id"]: c for c in data["cards"]}
    added = updated = 0
    for card in payload["cards"]:
        col = card.get("col") or card.get("week") or "park"
        if col not in COL_ORDER:
            col = "park"
        if card["id"] in by_id:
            target = by_id[card["id"]]
            for key in ("title", "output", "min", "tag", "due", "col", "prio", "dep"):
                if key in card and card[key] is not None:
                    target[key] = card[key]
            target["col"] = col
            if col == "done":
                target["status"] = "done"
                target.setdefault("done_at", today().isoformat())
            else:
                target["status"] = "todo"
                target.pop("done_at", None)
            updated += 1
        else:
            card["col"] = col
            card["status"] = "done" if col == "done" else "todo"
            data["cards"].append(card)
            added += 1
    dropped = []
    for card_id in payload.get("deleted") or []:
        if find(data, card_id):
            data["cards"] = [c for c in data["cards"] if c["id"] != card_id]
            dropped.append(card_id)
    save_tasks(data)
    write_log("import", src.name, f"added={added} updated={updated} dropped={len(dropped)}")
    print(f"导入完成：新增 {added}，更新 {updated}，删除 {len(dropped)}")
    if dropped:
        print("删掉的：" + ", ".join(dropped))


def cmd_check(args):
    data = load_tasks()
    problems = []
    ids = [c["id"] for c in data["cards"]]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        problems.append("id 重复：" + ", ".join(sorted(dup)))
    backlog_ids = {i["id"] for i in load(BACKLOG, {"items": []})["items"]}
    for card in data["cards"]:
        if card.get("col") not in COL_ORDER:
            problems.append(f"{card['id']} 的列非法：{card.get('col')}")
        if (card.get("prio") or "none") not in PRIO_ORDER:
            problems.append(f"{card['id']} 的优先级非法：{card.get('prio')}")
        if card.get("due") and due_date(data, card["due"]) is None:
            problems.append(f"{card['id']} 的截止日期解不出：{card.get('due')}")
        for dep in card.get("dep") or []:
            if dep not in ids and dep not in backlog_ids:
                problems.append(f"{card['id']} 依赖了不存在的 {dep}")
        if not isinstance(card.get("min") or 0, int):
            problems.append(f"{card['id']} 的分钟不是整数：{card.get('min')}")
    weeks = [w.get("id") for w in data.get("plan", {}).get("weeks", [])]
    if weeks and weeks != WEEK_IDS + ([] if len(weeks) == 4 else weeks[4:]):
        pass
    if not weeks:
        problems.append("plan.weeks 是空的，看板会没有列")
    if problems:
        for p in problems:
            print("✗ " + p)
        sys.exit(1)
    print(f"✓ {len(data['cards'])} 张卡全部合法（id、列、优先级、日期、依赖、分钟）")


# ---------------------------------------------------------------- 入口

def build_parser():
    ap = argparse.ArgumentParser(prog="board.py", description="博士论文任务看板")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("list", help="列卡片")
    p.add_argument("--week", choices=COL_ORDER)
    p.add_argument("--tag")
    p.add_argument("--prio", choices=PRIO_ORDER)
    p.add_argument("--done", action="store_true", help="连已完成的一起列")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="看一张卡的全文")
    p.add_argument("id")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("add", help="加一张卡")
    p.add_argument("--title", required=True)
    p.add_argument("--output", default="")
    p.add_argument("--min", type=int, default=0)
    p.add_argument("--tag", default="")
    p.add_argument("--due", default="", help="MM-DD")
    p.add_argument("--week", choices=COL_ORDER, default="park")
    p.add_argument("--prio", choices=PRIO_ORDER, default="none")
    p.add_argument("--dep", default="", help="逗号分隔的卡 id")
    p.add_argument("--id", default=None)
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("update", help="改字段")
    p.add_argument("id")
    p.add_argument("--title")
    p.add_argument("--output")
    p.add_argument("--min", type=int)
    p.add_argument("--tag")
    p.add_argument("--due")
    p.add_argument("--week", choices=COL_ORDER)
    p.add_argument("--prio", choices=PRIO_ORDER)
    p.add_argument("--dep")
    p.set_defaults(func=cmd_update)

    p = sub.add_parser("done", help="标记完成")
    p.add_argument("ids", nargs="+")
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("undo", help="撤销完成")
    p.add_argument("ids", nargs="+")
    p.set_defaults(func=cmd_undo)

    p = sub.add_parser("mv", help="挪到别的列")
    p.add_argument("col", choices=COL_ORDER)
    p.add_argument("ids", nargs="+")
    p.set_defaults(func=cmd_mv)

    p = sub.add_parser("prio", help="改优先级")
    p.add_argument("level", choices=PRIO_ORDER)
    p.add_argument("ids", nargs="+")
    p.set_defaults(func=cmd_prio)

    p = sub.add_parser("rm", help="删卡")
    p.add_argument("ids", nargs="+")
    p.set_defaults(func=cmd_rm)

    p = sub.add_parser("next", help="现在能做哪几张")
    p.add_argument("n", nargs="?", type=int, default=3)
    p.set_defaults(func=cmd_next)

    p = sub.add_parser("today", help="今天到期与过期")
    p.set_defaults(func=cmd_today)

    p = sub.add_parser("week", help="某一周的全部卡")
    p.add_argument("week", choices=WEEK_IDS)
    p.set_defaults(func=cmd_week)

    p = sub.add_parser("plan", help="四周总览")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("stats", help="计数")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("blocked", help="被前置卡住的")
    p.add_argument("--all", action="store_true", help="连 backlog 一起看")
    p.set_defaults(func=cmd_blocked)

    p = sub.add_parser("html", help="生成看板 HTML")
    p.add_argument("--out", default=None)
    p.add_argument("--title", default=None)
    p.set_defaults(func=cmd_html)

    p = sub.add_parser("import", help="导入浏览器导出的 JSON")
    p.add_argument("file")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("backlog", help="列未上板的里程碑任务")
    p.add_argument("--wp")
    p.set_defaults(func=cmd_backlog)

    p = sub.add_parser("pull", help="把 backlog 任务拉上板")
    p.add_argument("ids", nargs="+")
    p.add_argument("--week", choices=COL_ORDER, default="park")
    p.add_argument("--prio", choices=PRIO_ORDER)
    p.set_defaults(func=cmd_pull)

    p = sub.add_parser("log", help="最近的日志")
    p.add_argument("-n", type=int, default=15)
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("check", help="体检数据文件")
    p.set_defaults(func=cmd_check)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    HOME.mkdir(parents=True, exist_ok=True)
    args.func(args)


if __name__ == "__main__":
    main()
