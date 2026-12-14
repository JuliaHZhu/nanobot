#!/usr/bin/env python3
"""thought-trajectory：一次讨论的推理轨迹，兼设计台账（2026-12-05 并成一套）。

数据只有一份：<ROOT>/<slug>.md，一条思路一个文件，只追加。
原 sandbox/design_trajectory.py（按主题分 json、程序合并出树）的视图能力并入本脚本：
    themes / timeline / trace / features / verify / note
json 台账已归档到 sandbox/design/archive-20261205/，脚本不再读它。

根目录：$TRAJ_ROOT，默认 ~/.nanobot/workspace/trajectory。
"""
from __future__ import annotations

import argparse
import collections
import os
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(os.environ.get("TRAJ_ROOT")
            or Path.home() / ".nanobot/workspace/trajectory")

STATUS = ["立住", "待核", "已否", "悬空", "保留gap", "pass", "gap", "暂可接受"]
OPEN = ("待核", "悬空")
LIVE = ("立住", "pass", "暂可接受", "保留gap")
DEAD = ("已否", "gap")
WHO_ALIASES = {"老大": "老大", "她": "老大", "我": "我", "文献": "文献"}
WHO = ["老大", "我", "文献"]
HEAD = re.compile(r"^### (\S+) ｜ (\d\d:\d\d) ｜ (老大|她|我|文献) ｜ (.*)$", re.M)
MAX_DEPTH = 6
MAX_NODES = 20
MAX_OPEN = 3
IMPL_MARK = {"✓": "✓", "△": "△", "✗": "✗", "⚠": "⚠"}
SKIP_FILES = {"trajectory-request.md"}
DEFAULT_CODE_ROOT = Path.home() / ".nanobot/workspace/sandbox"


# ---------- 基础 ----------

def path_of(slug: str) -> Path:
    return Path(ROOT) / f"{slug}.md"


def now_hm() -> str:
    return datetime.now().strftime("%H:%M")


def today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def need(slug: str) -> Path:
    p = path_of(slug)
    if not p.exists():
        sys.exit(f"没有这条轨迹：{slug}（先 new）")
    return p


def set_head(p: Path, key: str, val: str) -> None:
    t = p.read_text(encoding="utf-8")
    t2 = re.sub(rf"^- {key}：.*$", f"- {key}：{val}", t, count=1, flags=re.M)
    p.write_text(t2, encoding="utf-8")


def nodes(p: Path) -> list[dict]:
    t = p.read_text(encoding="utf-8")
    out, marks = [], list(HEAD.finditer(t))
    for i, m in enumerate(marks):
        body = t[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(t)]

        def f(key, body=body):
            mm = re.search(rf"^-?\s*{key}：(.*)$", body, flags=re.M)
            return mm.group(1).strip() if mm else ""

        out.append({
            "id": m.group(1), "time": m.group(2), "who": m.group(3),
            "title": m.group(4).strip(),
            "parent": f("父节点") or "—",
            "branch": f("分支") or "—",
            "status": f("状态") or "?",
            "impl": f("实现"),
            "source": f("来源"),
            "closes": [x.strip() for x in re.findall(r"^收口 ｜ .*$", body, flags=re.M)],
            "file": p.stem,
        })
    return out


def next_child(ns: list[dict], parent: str) -> str:
    used = {n["id"] for n in ns}
    if parent in ("—", "", "-"):
        cand = str(max([int(x) for x in used if re.fullmatch(r"\d+", x)] or [0]) + 1)
    else:
        kids = [n["id"] for n in ns if n["parent"] == parent]
        base = max([int(k.split(".")[-1]) for k in kids] or [0])
        cand = f"{parent}.{base + 1}"
    while cand in used:
        head, _, tail = cand.rpartition(".")
        cand = f"{head}.{int(tail) + 1}" if head else str(int(cand) + 1)
    return cand


def idkey(s: str) -> tuple:
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", s))


def all_files(slug: str = "") -> list[Path]:
    if slug:
        return [need(slug)]
    if not Path(ROOT).exists():
        return []
    return [p for p in sorted(Path(ROOT).glob("*.md")) if p.name not in SKIP_FILES]


def file_theme(p: Path, ns: list[dict] | None = None) -> str:
    """一份文件的主题码：文件头 `- 主题：` > 节点 `分支` 的众数 > 文件名。"""
    t = p.read_text(encoding="utf-8")
    m = re.search(r"^- 主题：(.*)$", t, flags=re.M)
    if m:
        return m.group(1).strip()
    ns = nodes(p) if ns is None else ns
    br = [n["branch"] for n in ns if n["branch"] not in ("—", "")]
    if br:
        return collections.Counter(br).most_common(1)[0][0]
    return p.stem


def impl_mark(text: str) -> str:
    if not text:
        return "·"
    for k in IMPL_MARK:
        if k in text:
            return k
    if "不进代码" in text:
        return "·"
    return "?"


def anchor_lines(n: dict) -> list[int]:
    """从「来源」行里抠出 DESIGN.md 的小节行号：L7 / L639 这种。"""
    out = []
    for seg in re.split(r"[;；,，]", n["source"]):
        if "DESIGN.md" in seg or re.match(r"^\s*L\d+", seg):
            out += [int(x) for x in re.findall(r"\bL(\d+)", seg)]
    return out


def width(s: str) -> int:
    blk = "".join(chr(c) for c in range(0x1100, 0x1160))
    return sum(2 if ch in blk or ord(ch) >= 0x2E80 else 1 for ch in s)


def pad(s, n: int) -> str:
    return str(s) + " " * max(0, n - width(str(s)))


# ---------- 写 ----------

def append_node(p: Path, *, nid: str, who: str, title: str, parent: str,
                branch: str, status: str, claim: str, note: str = "",
                fork: str = "", read: str = "", impl: str = "",
                source: str = "", claim_label: str = "") -> None:
    """往文件尾追加一个节点。add 和 note 共用这一处，格式只有一个来源。"""
    label = claim_label or ("主张（原话）：" if who == "老大" else "主张：")
    lines = [f"### {nid} ｜ {now_hm()} ｜ {who} ｜ {title}", "",
             f"- 父节点：{parent or '—'}",
             f"- 分支：{branch or '—'}",
             f"- 状态：{status}", "",
             label, "", claim.strip(), ""]
    if note:
        lines += [f"我的读法：{note.strip()}", ""]
    if fork:
        lines += ["分叉：", ""]
        lines += [f"- {x.strip()}" for x in fork.split("|") if x.strip()]
        lines += [""]
    if read:
        lines += [f"📖 读了：{read.strip()}", ""]
    if impl:
        lines += [f"实现：{impl.strip()}", ""]
    if source:
        lines += [f"来源：{source.strip()}", ""]
    lines += ["---", ""]
    p.write_text(p.read_text(encoding="utf-8").rstrip("\n") + "\n\n" + "\n".join(lines),
                 encoding="utf-8")
    set_head(p, "最近更新", f"{datetime.now():%Y-%m-%d %H:%M}")


def set_node_status(p: Path, nid: str, new_status: str, close_note: str = "") -> bool:
    """改一个节点的状态行；给了 close_note 就在节点末尾的 --- 之前插一行收口。"""
    t = p.read_text(encoding="utf-8")
    marks = list(HEAD.finditer(t))
    hit = [m for m in marks if m.group(1) == nid]
    if not hit:
        return False
    m = hit[0]
    end = next((x.start() for x in marks if x.start() > m.start()), len(t))
    body = t[m.end():end]
    if re.search(r"^- 状态：", body, flags=re.M):
        body = re.sub(r"^- 状态：.*$", f"- 状态：{new_status}", body, count=1, flags=re.M)
    else:
        body = f"\n- 状态：{new_status}" + body
    if close_note:
        stripped = body.rstrip("\n")
        if stripped.endswith("---"):
            stripped = stripped[:-3].rstrip("\n")
        body = (stripped
                + f"\n\n收口 ｜ {datetime.now():%Y-%m-%d %H:%M} ｜ {new_status} ｜ {close_note.strip()}"
                + "\n\n---\n\n")
    p.write_text(t[:m.end()] + body + t[end:], encoding="utf-8")
    set_head(p, "最近更新", f"{datetime.now():%Y-%m-%d %H:%M}")
    return True


def read_claim(a) -> str:
    if a.claim_file:
        return Path(a.claim_file).read_text(encoding="utf-8").strip()
    if a.claim == "-":
        return sys.stdin.read().strip()
    return a.claim.strip()


# ---------- 记一条 ----------

def cmd_new(a) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    p = path_of(a.slug)
    if p.exists():
        sys.exit(f"已存在：{p}")
    head = [
        f"# {a.title}", "",
        f"- slug：{a.slug}",
        f"- 开始：{datetime.now():%Y-%m-%d %H:%M}",
        f"- 最近更新：{datetime.now():%Y-%m-%d %H:%M}",
        "- 状态：进行中",
    ]
    if a.theme:
        head.append(f"- 主题：{a.theme}")
    head += [
        f"- 一句话：{a.one_line or '（待补）'}",
        "- 记录口径：老大的原话逐字照录；我的回答整段照录，不压缩；我的推断另写「我的读法」。",
        "", "## 轨迹", "",
    ]
    p.write_text("\n".join(head), encoding="utf-8")
    print(f"new {a.slug} -> {p}")


def cmd_add(a) -> None:
    p = need(a.slug)
    who = WHO_ALIASES[a.who]
    ns = nodes(p)
    open_n = [n for n in ns if n["status"] in OPEN]
    if len(open_n) >= MAX_OPEN:
        print(f"⚠ 未决已有 {len(open_n)} 条（上限 {MAX_OPEN}），先关旧的再加：")
        for n in open_n:
            print(f"  {n['id']}｜{n['title']}")
        print("  关不掉就说明这一层还没走完，不许新增。确实要加，加 --force。")
        if not a.force:
            raise SystemExit(2)
    if len(ns) >= MAX_NODES:
        print(f"⚠ 文件已有 {len(ns)} 个节点（上限 {MAX_NODES}），到顶只收口、不再往后写；"
              f"真开新线用 new 另起一份。确实要加，加 --force。")
        if not a.force:
            raise SystemExit(2)
    if a.parent and a.parent not in ("—", ""):
        if a.parent not in {n["id"] for n in ns}:
            sys.exit(f"父节点 {a.parent} 不存在")
        if a.parent.count(".") + 1 >= MAX_DEPTH:
            sys.exit(f"父节点 {a.parent} 已在第 {MAX_DEPTH} 层，不许再往下钻；"
                     f"提升成顶层，或用同层兄弟节点。")
    nid = a.id or next_child(ns, a.parent)
    if nid in {n["id"] for n in ns}:
        sys.exit(f"节点号 {nid} 已存在")
    claim = read_claim(a)
    if not claim:
        sys.exit("claim 为空")
    append_node(p, nid=nid, who=who, title=a.title, parent=a.parent,
                branch=a.branch, status=a.status, claim=claim, note=a.note,
                fork=a.fork, read=a.read, impl=a.impl, source=a.source)
    print(f"#{nid} 记入 {a.slug}｜{who}｜{a.status}｜父 {a.parent or '—'}")
    if who == "老大":
        print("回执（逐字核对）：" + claim.replace("\n", " / ")[:100])


def cmd_note(a) -> None:
    """即兴记一条：原话可选写进设计流水（--source-file），条目一定落进轨迹 md。"""
    p = need(a.slug)
    theme = a.theme or file_theme(p)
    ns = nodes(p)
    ids = {n["id"] for n in ns}
    n = 1
    while f"P{n}" in ids:
        n += 1
    nid = a.id or f"P{n}"
    if nid in ids:
        sys.exit(f"节点号 {nid} 已存在")
    if not a.say.strip():
        sys.exit("--say 不能为空")
    sup_owner = None
    if a.supersedes:
        for q in all_files():
            if a.supersedes in {x["id"] for x in nodes(q)}:
                sup_owner = q
                break
        if sup_owner is None:
            sys.exit(f"要推翻的 {a.supersedes} 不存在")

    title = a.say.strip().split("\n")[0].strip()
    short = title if len(title) <= 24 else title[:24] + "…"
    block, source = "", (a.source or "会话")
    if a.source_file:
        sf = Path(a.source_file).expanduser()
        if not sf.exists():
            sys.exit(f"流水文件不存在：{sf}")
        anchor = len(sf.read_text(encoding="utf-8").splitlines()) + 4
        block = (f"\n---\n\n## {today()} · {short}\n\n"
                 f"**原话**（逐字）：\n\n> {a.say.strip()}\n\n"
                 f"**我翻的规则：** {a.rule.strip() or '待补。'}\n")
        source = f"{sf.name} L{anchor} {today()} · {short}"

    if a.dry_run:
        print("（dry-run，不写）")
        if block:
            print(block)
        print(f"节点将写入 {p}：")
        print(f"### {nid} ｜ {now_hm()} ｜ 老大 ｜ {short}")
        print(f"- 父节点：—\n- 分支：{theme}\n- 状态：立住\n\n主张（原话）：\n\n{a.say.strip()}\n")
        print(f"来源：{source}")
        if a.supersedes:
            print(f"并把 {a.supersedes} 标成已否（收口：被 {nid} 改）")
        return 0

    if block:
        with open(Path(a.source_file).expanduser(), "a", encoding="utf-8") as f:
            f.write(block)
    append_node(p, nid=nid, who="老大", title=short, parent="—", branch=theme,
                status="立住", claim=a.say.strip(), note=a.rule.strip(),
                impl=a.impl, source=source)
    if sup_owner:
        set_node_status(sup_owner, a.supersedes, "已否", f"被 {nid} 改")
    print(f"记下 {nid}｜{theme}｜{p.stem}")
    if a.source_file:
        print(f"  原话写进 {a.source_file} 末尾")
    if sup_owner:
        print(f"  推翻 {a.supersedes}（{sup_owner.stem}）")
    return 0


# ---------- 看：单份 ----------

def cmd_show(a) -> None:
    print(need(a.slug).read_text(encoding="utf-8"))


def cmd_tree(a) -> None:
    p = need(a.slug)
    ns = nodes(p)
    if a.branch:
        ns = [n for n in ns if n["branch"] == a.branch]
    tag = {"老大": "老", "我": "我", "文献": "文"}
    ns.sort(key=lambda n: idkey(n["id"]))
    for n in ns:
        depth = n["id"].count(".")
        print(f"{'  ' * depth}{n['id']} [{tag[n['who']]}] {n['time']} {n['status']} ｜ {n['title']}")
    open_f = [n for n in ns if n["status"] in OPEN]
    print(f"\n节点 {len(ns)}｜未决 {len(open_f)}")


def cmd_list(a) -> None:
    files = all_files()
    if not files:
        print("还没有轨迹")
        return
    for p in sorted(files, key=lambda x: x.stat().st_mtime, reverse=True):
        t = p.read_text(encoding="utf-8")
        title = t.splitlines()[0].lstrip("# ").strip()
        st = re.search(r"^- 状态：(.*)$", t, flags=re.M)
        up = re.search(r"^- 最近更新：(.*)$", t, flags=re.M)
        print(f"{p.stem}｜{title}｜{len(HEAD.findall(t))} 节点｜{st.group(1) if st else '?'}｜{up.group(1) if up else '?'}")


def cmd_open(a) -> None:
    files = all_files(a.slug or "")
    total = 0
    for p in files:
        ns = [n for n in nodes(p) if n["status"] in OPEN]
        if not ns:
            continue
        ns.sort(key=lambda n: idkey(n["id"]))
        print(f"## {p.stem}｜未决 {len(ns)}")
        for n in ns:
            print(f"  {n['id']}｜{n['status']}｜{n['title']}")
        total += len(ns)
    print(f"\n合计未决 {total}")


def cmd_freeze(a) -> None:
    p = need(a.slug)
    ns = nodes(p)
    left = [n for n in ns if n["status"] in OPEN]
    if left and not a.force:
        print(f"未决 {len(left)} 条，不能固定：")
        for n in left:
            print(f"  {n['id']}｜{n['title']}")
        raise SystemExit(1)
    top = len([n for n in ns if re.fullmatch(r"\d+", n["id"])])
    deep = max([n["id"].count(".") + 1 for n in ns] or [0])
    set_head(p, "状态", f"已固定（{a.structure}｜{len(ns)} 节点｜{top} 条分支｜最深 {deep} 层）")
    print(f"freeze {a.slug}｜{len(ns)} 节点｜{top} 条分支｜最深 {deep} 层｜未决 {len(left)}")


def cmd_close(a) -> None:
    p = need(a.slug)
    if not set_node_status(p, a.node, a.as_, a.note):
        raise SystemExit(f"没有节点 {a.node}")
    left = len([n for n in nodes(p) if n["status"] in OPEN])
    print(f"close {a.slug}#{a.node} → {a.as_}｜未决剩 {left}")


def cmd_park(a) -> None:
    p = need(a.slug)
    t = p.read_text(encoding="utf-8").rstrip("\n")
    p.write_text(t + f"\n\n停放：{datetime.now():%Y-%m-%d %H:%M}｜{a.why.strip()}\n", encoding="utf-8")
    set_head(p, "状态", "停放")
    set_head(p, "最近更新", f"{datetime.now():%Y-%m-%d %H:%M}")
    print(f"park {a.slug}｜{a.why.strip()}")


# ---------- 看：全库 ----------

def cmd_themes(a) -> None:
    """主题清单：一份文件一行。--full 再逐条列节点，--known 标出空枝。"""
    files = all_files(a.slug or "")
    known = [x.strip() for x in (a.known or "").split(",") if x.strip()]
    rows, total = [], 0
    for p in files:
        ns = nodes(p)
        th = file_theme(p, ns)
        live = [n for n in ns if n["status"] in LIVE]
        dead = [n for n in ns if n["status"] in DEAD]
        op = [n for n in ns if n["status"] in OPEN]
        miss = [n for n in ns if impl_mark(n["impl"]) in ("✗", "⚠")]
        rows.append((th, p, ns, live, dead, op, miss))
        total += len(ns)
    rows.sort(key=lambda r: (idkey(r[0]) if r[0][:1].isalpha() else (0,), r[0]))
    seen = {r[0] for r in rows}
    print(f"主题清单  {len(rows)} 份 · 节点 {total}")
    print(pad("主题", 8) + pad("文件", 28) + pad("节点", 6) + pad("生效", 6)
          + pad("已否", 6) + pad("未决", 6) + "未落代码")
    for th, p, ns, live, dead, op, miss in rows:
        print(pad(th, 8) + pad(p.stem, 28) + pad(str(len(ns)), 6) + pad(str(len(live)), 6)
              + pad(str(len(dead)), 6) + pad(str(len(op)), 6) + str(len(miss)))
    for k in known:
        if k not in seen:
            print(pad(k, 8) + pad("（未建）", 28) + pad("0", 6) + pad("0", 6)
                  + pad("0", 6) + pad("0", 6) + "0")
    if a.full:
        for th, p, ns, live, dead, op, miss in rows:
            print(f"\n■ {th}  {p.stem}（{len(ns)} 条）")
            for n in sorted(ns, key=lambda x: idkey(x["id"])):
                print(f"   {pad(n['id'], 5)}{pad(n['status'], 6)}{pad(impl_mark(n['impl']), 3)}"
                      f"{n['title']}")


def cmd_timeline(a) -> None:
    """按设计流水的行号排 —— 同一天里，位置即叙事顺序。"""
    rows = []
    for p in all_files(a.slug or ""):
        ns = nodes(p)
        th = file_theme(p, ns)
        for n in ns:
            al = anchor_lines(n)
            rows.append((min(al) if al else 10 ** 9, th, n))
    if not rows:
        print("还没有轨迹")
        return
    rows.sort(key=lambda r: (r[0], idkey(r[1]), idkey(r[2]["id"])))
    print(pad("行", 8) + pad("文件", 26) + pad("id", 6) + pad("状态", 8) + pad("主题", 6) + "标题")
    for line, th, n in rows:
        mark = f"L{line}" if line != 10 ** 9 else "—"
        print(pad(mark, 8) + pad(n["file"], 26) + pad(n["id"], 6) + pad(n["status"], 8)
              + pad(th, 6) + n["title"])
    miss = [n for _, _, n in rows if n["source"] and not anchor_lines(n)]
    if miss:
        print(f"\n有「来源」但对不上行号的 {len(miss)} 条（不是 DESIGN.md 引用的不用管）：")
        for n in miss:
            print(f"  {n['file']}#{n['id']}  {n['source']}")


def tags(n: dict) -> list[str]:
    """节点标题里保留的旧 id，如「[D1] 自由感…」→ D1。跨文件追链靠它。"""
    return re.findall(r"\[([^\]]+)\]", n["title"])


def knock_tokens(n: dict) -> list[str]:
    return [n["id"]] + [x for x in tags(n) if x != n["id"]]


def find_tag(tag: str, files: list[Path], prefer: Path | None = None):
    """按旧 id 找节点：先本文件，再全库。"""
    order = ([prefer] if prefer else []) + [p for p in files if p != prefer]
    for p in order:
        for n in nodes(p):
            if tag in tags(n) or n["id"] == tag:
                return p, n
    return None, None


def _show_node(n: dict) -> None:
    print(f"{n['id']}  [{n['status']}]  {n['title']}  ←{n['file']}·{n['branch']}")
    print(f"    {n['time']} · {'他的话' if n['who'] == '老大' else ('文献' if n['who'] == '文献' else '我的推断')}")
    if n["impl"]:
        print(f"    实现：{n['impl']}")
    al = anchor_lines(n)
    if al:
        print(f"    来源：L{', L'.join(str(x) for x in al)}")
    for c in n["closes"]:
        print(f"    {c}")
    print()


def cmd_trace(a) -> None:
    """一条节点的上下游：挂在谁下面、谁挂在它下面、谁在收口里说被它改。"""
    files = all_files(a.slug or "")
    target = rest = None
    for p in files:
        ns = nodes(p)
        for n in ns:
            if n["id"] == a.node:
                target, rest = n, (p, ns)
    if target is None:
        have = []
        for p in files:
            have += [f"{p.stem}#{n['id']}" for n in nodes(p)]
        sys.exit(f"没有节点 {a.node}。现有：{', '.join(have[:40])}")
    p, ns = rest
    idx = {n["id"]: n for n in ns}
    print(f"== {p.stem} · 主题 {file_theme(p, ns)} ==")
    chain, cur = [], target["parent"]
    while cur in idx and cur not in [x["id"] for x in chain]:
        chain.append(idx[cur])
        cur = idx[cur]["parent"]
    print("== 上游（它挂在谁下面 / 谁把它改掉）==")
    if chain:
        for n in reversed(chain):
            _show_node(n)
    else:
        print("  （无父节点）")
    for c in target["closes"]:
        m = re.search(r"被\s*(\S+?)\s*改", c)
        if m:
            qp, qn = find_tag(m.group(1), files, p)
            if qn:
                print(f"  被 {m.group(1)} 改 → {qp.stem}#{qn['id']}  {qn['title']}")
            else:
                print(f"  被 {m.group(1)} 改（本库里没找到那个节点）")
    print()
    print("== 本条 ==")
    _show_node(target)
    print("== 下游（谁挂在它下面）==")
    kids = [n for n in ns if n["parent"] == target["id"] and n["id"] != target["id"]]
    if kids:
        for n in kids:
            _show_node(n)
    else:
        print("  （无）\n")
    print("== 谁推翻了它（跨文件找收口行）==")
    knocked, pat = [], "|".join(re.escape(x) for x in knock_tokens(target))
    for q in files:
        for n in nodes(q):
            for c in n["closes"]:
                if re.search(rf"被\s*({pat})\s*改", c) and not (
                        q == p and n["id"] == target["id"]):
                    knocked.append((q.stem, n))
    if knocked:
        for stem, n in knocked:
            print(f"  → {stem}#{n['id']}  {n['status']}  {n['title']}")
    else:
        print("  （无）")


def cmd_features(a) -> None:
    """设计 → 代码实现对应表。冲突是要改代码的信号，设计不动。"""
    rows = []
    for p in all_files(a.slug or ""):
        ns = nodes(p)
        th = file_theme(p, ns)
        for n in ns:
            if n["status"] in DEAD:
                continue
            rows.append((th, n))
    rows.sort(key=lambda r: (idkey(r[0]), idkey(r[1]["id"])))
    print(pad("id", 6) + pad("主题", 8) + pad("代码", 6) + pad("设计", 44) + "实现位置")
    print("-" * 100)
    for th, n in rows:
        print(pad(n["id"], 6) + pad(th, 8) + pad(impl_mark(n["impl"]), 6)
              + pad(n["title"], 44) + (n["impl"] or "—"))
    bad = [(th, n) for th, n in rows if impl_mark(n["impl"]) in ("✗", "⚠")]
    if bad:
        print(f"\n要动代码的 {len(bad)} 条（设计不变）：")
        for th, n in bad:
            print(f"  {n['id']}  {impl_mark(n['impl'])}  {n['title']}  ←{th}")


def cmd_verify(a) -> None:
    """对账：结构 + 设计流水锚点 + 实现路径。零问题才返回 0。"""
    files = all_files(a.slug or "")
    problems, all_nodes = [], []
    for p in files:
        ns = nodes(p)
        ids = [n["id"] for n in ns]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            problems.append(f"编号重复 {p.stem}: {', '.join(dup)}")
        for n in ns:
            if n["status"] not in STATUS:
                problems.append(f"{p.stem}#{n['id']} 状态词不在名单：{n['status']}")
            if n["parent"] not in ("—", "", "-") and n["parent"] not in ids:
                problems.append(f"{p.stem}#{n['id']} 父节点 {n['parent']} 不存在")
            if n["id"].count(".") + 1 > MAX_DEPTH:
                problems.append(f"{p.stem}#{n['id']} 超过 {MAX_DEPTH} 层")
        if len(ns) > MAX_NODES:
            problems.append(f"{p.stem} 节点 {len(ns)} 个，超过 {MAX_NODES}")
        op = [n for n in ns if n["status"] in OPEN]
        if len(op) > MAX_OPEN:
            problems.append(f"{p.stem} 未决 {len(op)} 条，超过 {MAX_OPEN}")
        all_nodes += ns

    anchored, heads = {}, []
    if a.design:
        src = Path(a.design).expanduser()
        if not src.exists():
            problems.append(f"设计流水不存在：{src}")
        else:
            heads = [(i, ln[3:].strip())
                     for i, ln in enumerate(src.read_text(encoding="utf-8").splitlines(), 1)
                     if ln.startswith("## ")]
            hlines = {i for i, _ in heads}
            for n in all_nodes:
                for ln in anchor_lines(n):
                    anchored.setdefault(ln, []).append(f"{n['file']}#{n['id']}")
            for i, title in heads:
                if i not in anchored:
                    problems.append(f"未登记小节 L{i} {title}")
            for ln, who in sorted(anchored.items()):
                if ln not in hlines:
                    problems.append(f"锚点失效 {'/'.join(who)} → L{ln}（设计流水里已无此小节）")

    root = Path(a.code_root).expanduser() if a.code_root else DEFAULT_CODE_ROOT
    for n in all_nodes:
        if not n["impl"]:
            continue
        for piece in re.split(r"[+＋]", n["impl"]):
            path = piece.split("｜")[0].split(":")[0].strip()
            if not path or path in ("—", "-") or "不进代码" in piece:
                continue
            if "." not in path and "/" not in path:
                continue
            if not (root / path).exists():
                problems.append(f"实现路径不存在 {n['file']}#{n['id']} → {path}（在 {root} 下找不到）")

    for p in files:
        ns = nodes(p)
        print(f"{'✓' if not [x for x in problems if x.startswith(p.stem)] else '✗'} {p.stem}"
              f"｜{len(ns)} 节点｜未决 {len([n for n in ns if n['status'] in OPEN])}"
              f"｜最深 {max([n['id'].count('.') + 1 for n in ns] or [0])} 层")
    if a.design and heads:
        print(f"设计流水 {Path(a.design).expanduser().name}：{len(heads)} 个小节，"
              f"已被 {len(anchored)} 行锚定")
    if problems:
        print(f"\n对账失败 {len(problems)} 处：")
        for x in problems:
            print("  ✗ " + x)
        raise SystemExit(1)
    print(f"\n对账通过：{len(files)} 份轨迹，{len(all_nodes)} 节点，结构、锚点、实现路径均无问题。")


def cmd_check(a) -> None:
    """只读体检：编号、父节点、深度、节点数、未决数、状态词。"""
    files = all_files(a.slug or "")
    if not files:
        print("还没有轨迹")
        return 0
    bad = 0
    stray = [p for p in Path(ROOT).iterdir()
             if p.is_file() and p.suffix != ".md" and not p.name.startswith(".")] if Path(ROOT).exists() else []
    if stray:
        print(f"✗ 数据根 {ROOT} 下多了非 md 文件（台账只允许 *.md）：")
        for p in sorted(stray):
            print(f"   - {p.name}")
        bad += len(stray)
    for p in files:
        ns = nodes(p)
        problems = []
        ids = [n["id"] for n in ns]
        if len(ids) != len(set(ids)):
            problems.append("编号重复")
        for n in ns:
            if n["status"] not in STATUS:
                problems.append(f"{n['id']} 状态词不在名单：{n['status']}")
            if n["parent"] not in ("—", "", "-") and n["parent"] not in ids:
                problems.append(f"{n['id']} 父节点 {n['parent']} 不存在")
            if n["id"].count(".") + 1 > MAX_DEPTH:
                problems.append(f"{n['id']} 超过 {MAX_DEPTH} 层")
        if len(ns) > MAX_NODES:
            problems.append(f"节点 {len(ns)} 个，超过 {MAX_NODES}")
        op = [n for n in ns if n["status"] in OPEN]
        if len(op) > MAX_OPEN:
            problems.append(f"未决 {len(op)} 条，超过 {MAX_OPEN}")
        flag = "✗" if problems else "✓"
        print(f"{flag} {p.stem}｜{len(ns)} 节点｜未决 {len(op)}｜最深 "
              f"{max([n['id'].count('.') + 1 for n in ns] or [0])} 层")
        for x in problems:
            print(f"   - {x}")
        bad += len(problems)
    print(f"\n{'通过' if bad == 0 else f'{bad} 处问题'}")
    return 0 if bad == 0 else 1


def main() -> None:
    ap = argparse.ArgumentParser(prog="traj.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new"); n.add_argument("--slug", required=True)
    n.add_argument("--title", required=True); n.add_argument("--one-line", default="")
    n.add_argument("--theme", default="", help="主题码，如 L1 / meta；写进文件头")
    n.set_defaults(fn=cmd_new)

    d = sub.add_parser("add"); d.add_argument("--slug", required=True)
    d.add_argument("--who", required=True, choices=list(WHO_ALIASES))
    d.add_argument("--claim", default="", help="主张全文；写 - 从 stdin 读")
    d.add_argument("--claim-file", default="", help="从文件读全文")
    d.add_argument("--title", default="", help="节点短标题")
    d.add_argument("--parent", default="", help="父节点号，如 1 或 1.1")
    d.add_argument("--branch", default="", help="所属分支名")
    d.add_argument("--status", default="待核", choices=STATUS)
    d.add_argument("--note", default="", help="我的读法（只在 who=我/文献 时用）")
    d.add_argument("--fork", default="", help="分叉，多条用 | 分隔")
    d.add_argument("--read", default="", help="读了哪些 skill / 文献")
    d.add_argument("--impl", default="", help="实现落地：文件:函数 ｜ ✓ 已落 / △ 部分 / ✗ 未落 / ⚠ 冲突")
    d.add_argument("--source", default="", help="原话出处：DESIGN.md 行号 / 会话 / 文献 cite-key")
    d.add_argument("--id", default="", help="指定节点号（默认自动算）")
    d.add_argument("--force", action="store_true", help="越过未决数 / 节点数上限")
    d.set_defaults(fn=cmd_add)

    t = sub.add_parser("note", help="即兴记一条：可选同时写进设计流水")
    t.add_argument("--slug", required=True)
    t.add_argument("--say", default="", help="他的原话，逐字")
    t.add_argument("--say-file", default="", help="原话从文件读")
    t.add_argument("--theme", default="", help="主题码；不给就取文件头的主题")
    t.add_argument("--rule", default="", help="我翻成的规则")
    t.add_argument("--supersedes", default="", help="被它推翻的旧节点号，可跨文件")
    t.add_argument("--id", default="", help="指定节点号，默认 P<n>")
    t.add_argument("--source-file", default="", help="把原话追加到这本流水，如 sandbox/DESIGN.md")
    t.add_argument("--source", default="", help="出处写在节点里；给了 --source-file 就自动生成")
    t.add_argument("--impl", default="", help="实现落地：文件:函数 ｜ 状态")
    t.add_argument("--dry-run", action="store_true")
    t.set_defaults(fn=cmd_note)

    s = sub.add_parser("show"); s.add_argument("--slug", required=True); s.set_defaults(fn=cmd_show)
    tr = sub.add_parser("tree"); tr.add_argument("--slug", required=True)
    tr.add_argument("--branch"); tr.set_defaults(fn=cmd_tree)
    l = sub.add_parser("list"); l.set_defaults(fn=cmd_list)
    o = sub.add_parser("open"); o.add_argument("--slug"); o.set_defaults(fn=cmd_open)
    f = sub.add_parser("freeze"); f.add_argument("--slug", required=True)
    f.add_argument("--structure", required=True, help="最终结构的一句话：几层几个变量")
    f.add_argument("--force", action="store_true"); f.set_defaults(fn=cmd_freeze)
    c = sub.add_parser("close"); c.add_argument("--slug", required=True)
    c.add_argument("--node", required=True)
    c.add_argument("--as", dest="as_", required=True,
                   choices=["立住", "已否", "保留gap", "悬空", "pass", "gap", "暂可接受"])
    c.add_argument("--note", required=True); c.set_defaults(fn=cmd_close)
    k = sub.add_parser("park"); k.add_argument("--slug", required=True)
    k.add_argument("--why", required=True); k.set_defaults(fn=cmd_park)
    ck = sub.add_parser("check"); ck.add_argument("--slug"); ck.set_defaults(fn=cmd_check)

    th = sub.add_parser("themes", help="主题清单（原 --themes / --layer）")
    th.add_argument("--slug"); th.add_argument("--full", action="store_true")
    th.add_argument("--known", default="", help="逗号分隔，列出应存在但还没建的主题码")
    th.set_defaults(fn=cmd_themes)
    ly = sub.add_parser("layers", help="同 themes --full，按层逐条列")
    ly.add_argument("--slug"); ly.add_argument("--full", action="store_true")
    ly.add_argument("--known", default="")
    ly.set_defaults(fn=lambda a: cmd_themes(argparse.Namespace(
        slug=a.slug, known=a.known, full=True)))
    tl = sub.add_parser("timeline", help="按设计流水行号排")
    tl.add_argument("--slug"); tl.set_defaults(fn=cmd_timeline)
    tc = sub.add_parser("trace", help="一条节点的上下游")
    tc.add_argument("--node", required=True); tc.add_argument("--slug")
    tc.set_defaults(fn=cmd_trace)
    ft = sub.add_parser("features", help="设计 → 代码实现对应表")
    ft.add_argument("--slug"); ft.set_defaults(fn=cmd_features)
    vf = sub.add_parser("verify", help="对账：结构 + 设计流水锚点 + 实现路径")
    vf.add_argument("--slug"); vf.add_argument("--design", default="")
    vf.add_argument("--code-root", default="")
    vf.set_defaults(fn=cmd_verify)

    a = ap.parse_args()
    if a.cmd == "note" and a.say_file:
        a.say = Path(a.say_file).read_text(encoding="utf-8").strip()
    try:
        rc = a.fn(a)
    except BrokenPipeError:          # 接 head / less 时正常结束，不吐 traceback
        try:
            sys.stdout.close()
        finally:
            os._exit(0)
    if isinstance(rc, int):
        raise SystemExit(rc)


if __name__ == "__main__":
    main()
