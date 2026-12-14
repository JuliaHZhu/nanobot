#!/usr/bin/env python3
"""reading-log —— 私人阅读台账：待读 / 在读 / 已读 + 笔记，与本地 citation 图同步。

单一真值：`reading-log.json`。`TODO.md` 和 `READ.md` 是它生成的视图，手改会被下次覆盖。
笔记：`notes/<key>.md`，一篇一个文件，`done` 时自动建模板。

设计约束（写代码时定的，改之前先读这三条）：
1. 同步只做「插缺失、补空字段」，绝不调用 `nanobot citation ingest`。
   原因：ingest 会对每条记录执行 replace_edges，台账条目没有参考文献列表，
   一跑就把对方已有的边清空。
2. 台账不搬 PDF。只记录 `file` 路径，PDF 留在原地（沙盒的留在 sandbox/refs/papers）。
3. 已读条目不许静默删除，必须 `--force`，防止手滑把读过的记录抹掉。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(os.environ.get("READING_LOG_ROOT", "~/.nanobot/workspace/reading-log")).expanduser()
LEDGER = ROOT / "reading-log.json"
NOTES = ROOT / "notes"
WORKSPACE = Path(os.environ.get("NANOBOT_WORKSPACE", "~/.nanobot/workspace")).expanduser()
CITATION_DB = WORKSPACE / "citations" / "citations.sqlite3"

STATUSES = ("todo", "reading", "read")
ARXIV_API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}

# 标签白名单：加新标签先加到这里，防止同一样东西写出五种叫法。
TAGS = {
    "sandbox": "沙盒（人的物理引擎）",
    "thesis": "大论文",
    "sp": "小论文",
    "review": "综述写作",
    "method": "方法（测量、回测、验证）",
    "concept": "概念与理论",
}


# ---------------------------------------------------------------- 台账读写

def load() -> dict:
    if not LEDGER.exists():
        return {"version": 1, "items": []}
    with LEDGER.open(encoding="utf-8") as f:
        data = json.load(f)
    data.setdefault("items", [])
    return data


def save(data: dict) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    items = data["items"]
    items.sort(key=lambda r: (STATUSES.index(r.get("status", "todo")),
                              r.get("finished") or r.get("added") or "", r["key"]))
    tmp = LEDGER.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    tmp.replace(LEDGER)
    render(data)


def find(data: dict, key: str) -> dict:
    k = key.strip()
    for r in data["items"]:
        if r["key"] == k or r.get("arxiv_id") == k or r.get("doi") == k:
            return r
    low = k.lower()
    hits = [r for r in data["items"]
            if low in r["key"].lower() or low in (r.get("title") or "").lower()
            or low in (r.get("arxiv_id") or "")]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        die(f"找不到：{key}（用 `list` 看现有 key）")
    die("这个串命中多条，请给完整 key：\n" + "\n".join(f"  {r['key']}  {r.get('title','')[:60]}" for r in hits))
    raise AssertionError


def die(msg: str, code: int = 1):
    print(msg, file=sys.stderr)
    raise SystemExit(code)


# ---------------------------------------------------------------- 元数据

def slug(title: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", title.lower())
    stop = {"a", "an", "the", "of", "for", "and", "in", "on", "to", "with", "from", "by",
            "is", "are", "how", "why", "what", "do", "does", "can", "when", "it", "its"}
    keep = [w for w in words if w not in stop][:3]
    return "-".join(keep) or "untitled"


def surname(name: str) -> str:
    parts = [p for p in re.split(r"\s+", name.strip()) if p]
    return parts[-1].lower() if parts else "anon"


def arxiv_meta(arxiv_id: str) -> dict:
    q = ARXIV_API + "?" + urllib.parse.urlencode({"id_list": arxiv_id, "max_results": 1})
    for attempt in range(3):
        try:
            req = urllib.request.Request(q, headers={"User-Agent": "reading-log/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                root = ET.fromstring(r.read())
            e = root.find("a:entry", NS)
            if e is None:
                return {}
            return {
                "title": " ".join((e.findtext("a:title", "", NS) or "").split()),
                "authors": [a.findtext("a:name", "", NS).strip() for a in e.findall("a:author", NS)],
                "year": (e.findtext("a:published", "", NS) or "")[:4],
                "journal_ref": (e.findtext("arxiv:journal_ref", "", NS) or "").strip(),
                "doi": (e.findtext("arxiv:doi", "", NS) or "").strip(),
            }
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return {}


def make_key(authors: list[str], year: str, title: str, explicit: str | None) -> str:
    if explicit:
        return explicit
    who = surname(authors[0]) if authors else "anon"
    return f"{who}{year or '0000'}-{slug(title)}"


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())[:60]


def reuse_key_from_graph(authors: list[str], year: str, title: str) -> str | None:
    """图里已经有了同一个人的同一年文章，就沿用那个 key，避免造出第二个节点。"""
    if not (authors and year and CITATION_DB.exists()):
        return None
    who = surname(authors[0])
    needle = norm_title(title)
    con = sqlite3.connect(CITATION_DB, timeout=10.0)
    try:
        rows = con.execute("select key,title from sources where key like ?",
                           (f"{who}{year}-%",)).fetchall()
    finally:
        con.close()
    for key, t in rows:
        if norm_title(t) == needle:
            return key
    return None


# ---------------------------------------------------------------- 视图

def render(data: dict) -> None:
    ROOT.mkdir(parents=True, exist_ok=True)
    items = data["items"]
    todo = [r for r in items if r.get("status") == "todo"]
    reading = [r for r in items if r.get("status") == "reading"]
    read = [r for r in items if r.get("status") == "read"]

    def is_build(r: dict) -> bool:
        return "sandbox" in (r.get("tags") or [])

    build = [r for r in todo if is_build(r)]

    lines = ["# 待读", "", "由 `reading.py` 生成，手改会被覆盖。真值在 `reading-log.json`。", "",
             f"待读 {len(todo)} 条，其中 {len(build)} 条兼作 build 借鉴（带 `sandbox` 标签）。"
             "两类都是研究文献，区别只在读它的目的：沙盒那批除了研究，还要抽出能照着搭的实现。", ""]
    if not todo:
        lines.append("（空）")
    for i, r in enumerate(todo, 1):
        loc = r.get("arxiv_id") or r.get("doi") or ""
        why = r.get("why") or ""
        tags = ",".join(r.get("tags") or [])
        mark = " ｜ 兼 build 借鉴" if is_build(r) else ""
        lines.append(f"{i}. `{r['key']}` ｜ {r.get('year','')} ｜ {r.get('title','')}{mark}")
        lines.append(f"   {loc} ｜ {why} ｜ {tags} ｜ 加入 {r.get('added','')}")
    (ROOT / "TODO.md").write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")

    lines = ["# 已读", "", "由 `reading.py` 生成。笔记在 `notes/<key>.md`。", "",
             "| key | 年 | 标题 | 有用度 | 读完 | 笔记 |", "|---|---|---|---|---|---|"]
    for r in read:
        note = f"notes/{r['key']}.md"
        has = "有" if (ROOT / note).exists() else "无"
        lines.append(f"| `{r['key']}` | {r.get('year','')} | {r.get('title','')[:70]} | "
                     f"{r.get('rating') or '-'} | {r.get('finished') or ''} | {has} |")
    (ROOT / "READ.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if reading:
        with (ROOT / "TODO.md").open("a", encoding="utf-8") as f:
            f.write("\n## 在读\n\n")
            for r in reading:
                f.write(f"- `{r['key']}` ｜ {r.get('title','')} ｜ 开工 {r.get('started','')}\n")

    render_index(data)


def short_names(items: list[dict]) -> dict[str, str]:
    """key → 人读简称（姓首字母大写 + 年；同姓同年按 key 序加 a/b/c）。"""
    out, used = {}, {}
    for r in sorted(items, key=lambda x: x["key"]):
        authors = r.get("authors") or []
        who = authors[0] if authors else r["key"].split("-")[0]
        s = surname(who)
        s = (s[:1].upper() + s[1:]) if s else "Anon"
        base = f"{s}{r.get('year') or '0000'}"
        n = used.get(base, 0) + 1
        used[base] = n
        out[r["key"]] = base if n == 1 else f"{base}{chr(96 + n)}"
    return out


def aliases_of(key: str) -> str:
    """从笔记头读 `- 别名:` 行，去掉反引号后返回。"""
    note = NOTES / f"{key}.md"
    if not note.exists():
        return ""
    for line in note.read_text(encoding="utf-8").splitlines()[:20]:
        if line.startswith("- 别名:"):
            return line.split(":", 1)[1].replace("`", "").strip()
    return ""


def render_index(data: dict) -> None:
    """写 INDEX.md：一张索引卡，说清「哪个叫法对应哪个 key」。"""
    items = data["items"]
    short = short_names(items)
    rows = sorted(items, key=lambda r: (short[r["key"]].lower(), r["key"]))

    lines = [
        "# 索引卡", "",
        "由 `reading.py` 生成，手改会被覆盖。真值在 `reading-log.json`；这张卡只是「叫法 ↔ key」的对照表。", "",
        "## 怎么用", "",
        "1. 嘴里怎么说都行：`Gama2023`、`gama2023`、`gama`、标题里的一段词，都能直接喂给 `reading.py`（子串唯一命中即可）：",
        "   `python3 skills/reading-log/scripts/reading.py show Gama2023`",
        "2. 命中多条时脚本会把候选列出来，那时再改用完整 key。",
        "3. 卡上没的名字，说明这篇还没进台账。",
        "4. 卡过期了（条目数对不上）：跑 `reading.py render` 重生成。", "",
        "## 对照表", "",
        "| 简称 | key | 年 | 标题 | 状态 | DOI | 别名 |",
        "|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        k = r["key"]
        doi = r.get("doi") or ""
        title = (r.get("title") or "").replace("|", "/")[:80]
        al = aliases_of(k).replace("|", "/")
        lines.append(f"| **{short[k]}** | `{k}` | {r.get('year') or ''} | {title} | "
                     f"{r.get('status','todo')} | {doi} | {al} |")
    (ROOT / "INDEX.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def cmd_index(a) -> int:
    data = load()
    render_index(data)
    print(f"重写索引卡：{ROOT/'INDEX.md'}（{len(data['items'])} 条）")
    return 0


# ---------------------------------------------------------------- 同步

def sync(data: dict, dry: bool) -> int:
    if not CITATION_DB.exists():
        die(f"citation 图不存在：{CITATION_DB}（先跑一次 `nanobot citation rank` 建库）")
    con = sqlite3.connect(CITATION_DB, timeout=10.0)
    con.row_factory = sqlite3.Row
    inserted, filled, untouched, no_doi = [], [], [], []
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    try:
        for r in data["items"]:
            key = r["key"]
            row = con.execute("select key,doi,title,year from sources where key=?", (key,)).fetchone()
            doi = (r.get("doi") or "").strip()
            if not doi and r.get("arxiv_id"):
                doi = f"10.48550/arXiv.{r['arxiv_id']}"
            if row is None:
                if not doi:
                    no_doi.append(key)
                    continue
                if not dry:
                    con.execute(
                        "insert into sources(key,doi,title,year,cited_by_count,fetched_at) "
                        "values(?,?,?,?,?,?)",
                        (key, doi, r.get("title") or "", r.get("year") or "", 0, now))
                inserted.append(key)
                r["synced"] = now
            else:
                patch = {}
                if doi and not (row["doi"] or "").strip():
                    patch["doi"] = doi
                if (r.get("title") or "") and not (row["title"] or "").strip():
                    patch["title"] = r["title"]
                if (r.get("year") or "") and not (row["year"] or "").strip():
                    patch["year"] = r["year"]
                if patch:
                    if not dry:
                        sets = ",".join(f"{k}=?" for k in patch)
                        con.execute(f"update sources set {sets} where key=?",
                                    (*patch.values(), key))
                    filled.append((key, sorted(patch)))
                    r["synced"] = now
                else:
                    untouched.append(key)
        if not dry:
            con.commit()
    finally:
        con.close()

    print(f"{'[dry-run] ' if dry else ''}台账 {len(data['items'])} 条"
          f"｜新增 {len(inserted)}｜补空字段 {len(filled)}｜已存在不动 {len(untouched)}｜无 DOI 跳过 {len(no_doi)}")
    for k in inserted:
        print(f"  + {k}")
    for k, f in filled:
        print(f"  ~ {k}（补 {','.join(f)}）")
    for k in no_doi:
        print(f"  ! {k} 没有 DOI 也没有 arXiv 编号，无法入图")
    if not dry:
        save(data)
    return 0 if not no_doi else 1


# ---------------------------------------------------------------- 体检

def check(data: dict) -> int:
    errs, warns, unsynced = [], [], []
    keys = [r["key"] for r in data["items"]]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        errs.append(f"key 重复：{sorted(dup)}")
    dois = [ (r.get("doi") or "").lower() for r in data["items"] if r.get("doi")]
    ddup = {d for d in dois if dois.count(d) > 1}
    if ddup:
        errs.append(f"DOI 重复：{sorted(ddup)}")

    graph = set()
    if CITATION_DB.exists():
        con = sqlite3.connect(CITATION_DB, timeout=10.0)
        graph = {row[0] for row in con.execute("select key from sources")}
        con.close()
    else:
        warns.append(f"citation 图不存在：{CITATION_DB}")

    for r in data["items"]:
        k, st = r["key"], r.get("status", "todo")
        if st not in STATUSES:
            errs.append(f"{k}: status 非法（{st}）")
        if st == "read" and not r.get("finished"):
            errs.append(f"{k}: 已读但没有 finished 日期")
        if st == "reading" and not r.get("started"):
            warns.append(f"{k}: 在读但没有 started 日期")
        note = NOTES / f"{k}.md"
        if st == "read" and not note.exists():
            warns.append(f"{k}: 已读但没有笔记文件 notes/{k}.md")
        if st != "read" and note.exists():
            warns.append(f"{k}: 有笔记但状态是 {st}")
        if graph and k not in graph:
            if st == "read":
                warns.append(f"{k}: 已读但不在 citation 图里（跑 `sync`）")
            else:
                unsynced.append(k)
        f = r.get("file")
        if f and not Path(os.path.expanduser(f)).exists():
            warns.append(f"{k}: file 指向的路径不存在：{f}")

    index = ROOT / "INDEX.md"
    if not index.exists():
        warns.append("INDEX.md 不存在（跑 `render` 或 `index`）")
    else:
        short = short_names(data["items"])
        missing = [k for k in short if f"`{k}`" not in index.read_text(encoding="utf-8")]
        if missing:
            warns.append(f"INDEX.md 少 {len(missing)} 条（跑 `render`）：{missing[:3]}")

    for w in warns:
        print(f"[warn] {w}")
    for e in errs:
        print(f"[error] {e}")
    print(f"台账 {len(data['items'])} 条｜已读 {sum(r.get('status')=='read' for r in data['items'])}"
          f"｜在读 {sum(r.get('status')=='reading' for r in data['items'])}"
          f"｜待读 {sum(r.get('status','todo')=='todo' for r in data['items'])}"
          f"｜未入图 {len(unsynced)}｜警告 {len(warns)}｜错误 {len(errs)}")
    return 1 if errs else 0


# ---------------------------------------------------------------- 命令

def graph_row_by_doi(doi: str):
    """图里已有这个 DOI 的话，把 key/title/year 拿回来，免手填。"""
    if not (doi and CITATION_DB.exists()):
        return None
    con = sqlite3.connect(CITATION_DB, timeout=10.0)
    con.row_factory = sqlite3.Row
    try:
        return con.execute(
            "select key,title,year from sources where lower(doi)=lower(?)", (doi,)).fetchone()
    finally:
        con.close()


def cmd_add(a) -> int:
    data = load()
    ident = (a.id or "").strip()
    if not ident:
        die("要给一个 arXiv 编号或 DOI")
    for r in data["items"]:
        if ident in (r["key"], r.get("arxiv_id"), r.get("doi")):
            die(f"已经在台账里：{r['key']}（状态 {r.get('status')}）")

    meta = {}
    arxiv_id = None
    doi = ""
    m = re.fullmatch(r"10\.48550/arxiv\.(\d{4}\.\d{4,5})(v\d+)?", ident, re.I)
    if re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", ident):
        arxiv_id = ident.split("v")[0]
    elif m:
        arxiv_id = m.group(1)
    elif ident.lower().startswith("10."):
        doi = ident
    else:
        die("看不出这是 arXiv 编号还是 DOI。arXiv 形如 2612.03791，DOI 形如 10.1177/00018392261484887")
    if arxiv_id:
        meta = arxiv_meta(arxiv_id)
        doi = doi or meta.get("doi") or f"10.48550/arXiv.{arxiv_id}"

    key_hint = None
    if not meta.get("title"):
        row = graph_row_by_doi(doi)
        if row is not None:
            meta = {"title": row["title"], "year": row["year"], "authors": []}
            key_hint = row["key"]
            print(f"从 citation 图取到元数据：{key_hint}")

    title = a.title or meta.get("title") or ""
    if not title:
        die("抓不到标题。用 --title 手填，否则台账里会出现一条空壳")
    authors = meta.get("authors") or ([a.author] if a.author else [])
    year = a.year or meta.get("year") or ""
    if not authors and not (a.key or key_hint):
        die("抓不到作者，无法生成 key。用 --author 给第一作者姓，或 --key 直接指定")

    auto = make_key(authors, year, title, None)
    key = key_hint or reuse_key_from_graph(authors, year, title) or make_key(authors, year, title, a.key)
    reused = key_hint is not None or (not a.key and key != auto)
    if any(r["key"] == key for r in data["items"]):
        die(f"key 撞车：{key}。用 --key 换一个 slug")

    tags = []
    for t in (a.tag or []):
        if t not in TAGS:
            die(f"不认识的标签：{t}。可用的：{', '.join(TAGS)}")
        tags.append(t)

    item = {
        "key": key,
        "arxiv_id": arxiv_id,
        "doi": doi,
        "title": title,
        "authors": authors,
        "year": year,
        "venue": a.venue or meta.get("journal_ref") or ("arXiv" if arxiv_id else ""),
        "status": "todo",
        "added": date.today().isoformat(),
        "started": None,
        "finished": None,
        "why": a.why or "",
        "tags": tags,
        "file": a.file or "",
        "rating": None,
        "synced": None,
    }
    data["items"].append(item)
    save(data)
    print(f"已加入待读：{key}" + ("（沿用图里已有的 key）" if reused else ""))
    print(f"  {title[:90]}")
    print(f"  {item['doi']} ｜ {item['venue']} ｜ {item['year']}")
    if item["why"]:
        print(f"  为什么：{item['why']}")
    return 0


def cmd_list(a) -> int:
    data = load()
    want = a.status
    rows = [r for r in data["items"] if want == "all" or r.get("status") == want]
    if not rows:
        print("（空）")
        return 0
    print(f"{'状态':6s} {'key':34s} {'年':4s} {'有用度':4s} 标题")
    for r in rows:
        print(f"{r.get('status','todo'):6s} {r['key'][:34]:34s} {str(r.get('year') or ''):4s} "
              f"{str(r.get('rating') or '-'):4s} {(r.get('title') or '')[:70]}")
    print(f"\n共 {len(rows)} 条")
    return 0


def cmd_show(a) -> int:
    data = load()
    r = find(data, a.key)
    for k in ("key", "arxiv_id", "doi", "title", "authors", "year", "venue", "status",
              "added", "started", "finished", "why", "tags", "file", "rating", "synced"):
        v = r.get(k)
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        print(f"{k:10s} {v if v not in (None, '') else '-'}")
    note = NOTES / f"{r['key']}.md"
    if note.exists():
        print("\n--- 笔记前 40 行 ---")
        print("\n".join(note.read_text(encoding="utf-8").splitlines()[:40]))
    else:
        print(f"\n（还没有笔记：{note}）")
    return 0


def cmd_start(a) -> int:
    data = load()
    r = find(data, a.key)
    if r.get("status") == "read":
        die(f"{r['key']} 已经是已读状态")
    r["status"] = "reading"
    r["started"] = r.get("started") or date.today().isoformat()
    save(data)
    print(f"在读：{r['key']}（开工 {r['started']}）")
    return 0


NOTE_TEMPLATE = """# {title}

- key: `{key}`
- 别名: （老大嘴里怎么叫，用顿号隔开；例如 `Gama2023_研究地图`、`Gama 研究地图`。`INDEX.md` 的「别名」列从这里读）
- arXiv: {arxiv_id} ｜ DOI: {doi}
- 年份 / 出处: {year} ｜ {venue}
- 读完: {finished}
- 有用度（1-5）: {rating}

## 一句结论


## 原句（verbatim，带页码）

> 

## 能用在哪

- 

## 存疑

- 
"""


def cmd_done(a) -> int:
    data = load()
    r = find(data, a.key)
    r["status"] = "read"
    r["finished"] = a.date or date.today().isoformat()
    r["started"] = r.get("started") or r["finished"]
    if a.rating is not None:
        r["rating"] = a.rating
    NOTES.mkdir(parents=True, exist_ok=True)
    note = NOTES / f"{r['key']}.md"
    if not note.exists():
        note.write_text(NOTE_TEMPLATE.format(
            title=r.get("title", ""), key=r["key"], arxiv_id=r.get("arxiv_id") or "-",
            doi=r.get("doi") or "-", year=r.get("year") or "-", venue=r.get("venue") or "-",
            finished=r["finished"], rating=r.get("rating") or "-"), encoding="utf-8")
        made = "（新建）"
    else:
        made = "（已存在，未覆盖）"
    save(data)
    print(f"已读：{r['key']} ｜ 笔记 {note} {made}")
    return 0


def cmd_note(a) -> int:
    data = load()
    r = find(data, a.key)
    NOTES.mkdir(parents=True, exist_ok=True)
    note = NOTES / f"{r['key']}.md"
    if not note.exists():
        note.write_text(NOTE_TEMPLATE.format(
            title=r.get("title", ""), key=r["key"], arxiv_id=r.get("arxiv_id") or "-",
            doi=r.get("doi") or "-", year=r.get("year") or "-", venue=r.get("venue") or "-",
            finished=r.get("finished") or "-", rating=r.get("rating") or "-"), encoding="utf-8")
        print(f"建了空笔记：{note}")
    print(str(note))
    return 0


def cmd_drop(a) -> int:
    data = load()
    r = find(data, a.key)
    if r.get("status") == "read" and not a.force:
        die(f"{r['key']} 是已读条目。要删加 --force，笔记文件不会跟着删")
    data["items"] = [x for x in data["items"] if x["key"] != r["key"]]
    save(data)
    print(f"已从台账移除：{r['key']}")
    if a.purge:
        gone = []
        f = r.get("file")
        if f:
            p = Path(os.path.expanduser(f))
            if p.exists():
                p.unlink()
                gone.append(f"PDF {p}")
        note = NOTES / f"{r['key']}.md"
        if note.exists() and (a.force or r.get("status") != "read"):
            note.unlink()
            gone.append(f"笔记 {note}")
        if CITATION_DB.exists():
            con = sqlite3.connect(CITATION_DB, timeout=10.0)
            try:
                e = con.execute("delete from edges where src=? or dst=?", (r["key"], r["key"])).rowcount
                n = con.execute("delete from sources where key=?", (r["key"],)).rowcount
                con.commit()
            finally:
                con.close()
            if n or e:
                gone.append(f"citation 图（节点 {n}／边 {e}）")
        print("一并清掉：" + ("; ".join(gone) if gone else "没有可清的"))
    return 0


def cmd_sync(a) -> int:
    return sync(load(), a.dry_run)


def download(url: str, dest: Path, retries: int = 2) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    for i in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 reading-log/1.0"})
            with urllib.request.urlopen(req, timeout=120) as r:
                blob = r.read()
            if blob[:4] != b"%PDF":
                time.sleep(3)
                continue
            dest.write_bytes(blob)
            return True
        except Exception:  # noqa: BLE001
            time.sleep(3 * (i + 1))
    return False


def cmd_fetch(a) -> int:
    """下载 PDF 到 papers/<key>.pdf，只限有 arXiv 编号的条目。"""
    data = load()
    targets = []
    if a.all:
        for r in data["items"]:
            if a.status and r.get("status") != a.status:
                continue
            if r.get("file") and Path(os.path.expanduser(r["file"])).exists():
                continue
            targets.append(r)
    else:
        for k in a.keys:
            r = find(data, k)
            f = r.get("file")
            if f and Path(os.path.expanduser(f)).exists():
                print(f"  skip {r['key']}  file 已有：{f}（要重下先手动删那个文件）")
                continue
            targets.append(r)
    if not targets:
        print("没有要下的（file 都已经有且存在，或过滤条件排空）")
        return 0

    ok, fail, skip = [], [], []
    for r in targets:
        aid = r.get("arxiv_id")
        if not aid:
            skip.append((r["key"], "没有 arXiv 编号"))
            continue
        dest = ROOT / "papers" / f"{r['key']}.pdf"
        if dest.exists() and dest.stat().st_size > 10240:
            r["file"] = str(dest)
            skip.append((r["key"], "已存在"))
            continue
        if download(f"https://arxiv.org/pdf/{aid}", dest):
            r["file"] = str(dest)
            ok.append((r["key"], dest.stat().st_size))
        else:
            fail.append((r["key"], aid))
        time.sleep(1)   # arXiv 礼貌限制

    save(data)
    for k, s in ok:
        print(f"  ok   {k}  {s//1024}KB")
    for k, why in skip:
        print(f"  skip {k}  {why}")
    for k, aid in fail:
        print(f"  FAIL {k}  ({aid})")
    print(f"下载 {len(ok)}｜跳过 {len(skip)}｜失败 {len(fail)}")
    return 0 if not fail else 1


def cmd_ingest(a) -> int:
    """把台账里已有 PDF 的论文接成 citation 图的边（只增边，不删边）。"""
    data = load()
    papers = []
    meta, keymap = {}, {}
    for r in data["items"]:
        f = r.get("file")
        if not f:
            continue
        p = Path(os.path.expanduser(f))
        if not p.exists():
            continue
        papers.append(p)
        chain = r.get("arxiv_id") or r["key"]
        meta[chain] = {"title": r.get("title", ""), "authors": r.get("authors") or [""],
                       "year": r.get("year", "")}
        keymap[chain] = r["key"]
    if not papers:
        print("台账里没有任何指向现存 PDF 的条目")
        return 0

    work = ROOT / ".work"
    work.mkdir(parents=True, exist_ok=True)
    for p in papers:
        link = work / p.name
        if not link.exists():
            link.symlink_to(p)
    (work / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (work / "keymap.json").write_text(json.dumps(keymap, ensure_ascii=False, indent=1), encoding="utf-8")

    script = WORKSPACE / "skills" / "org-ai-scan" / "scripts" / "ingest_refs.py"
    if not script.exists():
        die(f"找不到抽引用脚本：{script}")
    py = os.environ.get("INGEST_PYTHON", str(Path.home() / "nanobot/.venv/bin/python"))
    out = work / "refs.jsonl"
    cmd = [py, str(script), "--pdfs", str(work), "--meta", str(work / "meta.json"),
           "--keymap", str(work / "keymap.json"), "--db", str(CITATION_DB), "--out", str(out)]
    print(f"抽引用：{len(papers)} 篇 PDF …")
    import subprocess
    proc = subprocess.run(cmd, capture_output=True, text=True)
    tail = [l for l in (proc.stderr or proc.stdout).strip().splitlines() if l.startswith("[")][-3:]
    for l in tail:
        print("  " + l)
    if proc.returncode != 0:
        print(proc.stderr[-1500:])
        die("抽引用失败")

    added_nodes, added_edges = 0, 0
    con = sqlite3.connect(CITATION_DB, timeout=10.0)
    try:
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for rec in [json.loads(l) for l in out.read_text(encoding="utf-8").splitlines() if l.strip()]:
            key = rec.get("key")
            if not key:
                continue
            cur = con.execute("select 1 from sources where key=?", (key,)).fetchone()
            if not cur:
                con.execute("insert into sources(key,doi,title,year,cited_by_count,fetched_at) "
                            "values(?,?,?,?,0,?)",
                            (key, rec.get("doi") or "", rec.get("title") or "", rec.get("year") or "", now))
                added_nodes += 1
            for ref in rec.get("references") or []:
                if ref == key:
                    continue
                before = con.execute("select 1 from edges where src=? and dst=?", (key, ref)).fetchone()
                if before:
                    continue
                con.execute("insert or ignore into edges(src,dst) values(?,?)", (key, ref))
                added_edges += 1
        if a.dry_run:
            con.rollback()
        else:
            con.commit()
    finally:
        con.close()
    print(f"{'[dry-run] ' if a.dry_run else ''}新增节点 {added_nodes}｜新增边 {added_edges}")
    return 0


def cmd_check(a) -> int:
    return check(load())


def cmd_render(a) -> int:
    data = load()
    save(data)
    print(f"重写视图：{ROOT/'TODO.md'} {ROOT/'READ.md'} {ROOT/'INDEX.md'}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="reading.py", description="私人阅读台账")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("add", help="加一条到待读")
    p.add_argument("id", help="arXiv 编号（2612.03791）或 DOI（10.1177/...）")
    p.add_argument("--key", help="指定 cite_key，默认 第一作者姓+年-slug")
    p.add_argument("--title", help="抓不到时手填")
    p.add_argument("--author", help="第一作者，抓不到时手填")
    p.add_argument("--year")
    p.add_argument("--venue")
    p.add_argument("--why", help="为什么读它，一句话")
    p.add_argument("--tag", action="append", help=f"可重复，取值：{', '.join(TAGS)}")
    p.add_argument("--file", help="PDF 路径（不搬文件，只记路径）")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("list", help="列台账")
    p.add_argument("--status", choices=[*STATUSES, "all"], default="all")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("show", help="看一条的全部字段与笔记开头")
    p.add_argument("key")
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("start", help="待读 → 在读")
    p.add_argument("key")
    p.set_defaults(func=cmd_start)

    p = sub.add_parser("done", help="→ 已读，并建笔记模板")
    p.add_argument("key")
    p.add_argument("--rating", type=int, choices=[1, 2, 3, 4, 5])
    p.add_argument("--date", help="读完日期，默认今天")
    p.set_defaults(func=cmd_done)

    p = sub.add_parser("note", help="打印笔记路径（不存在就建模板）")
    p.add_argument("key")
    p.set_defaults(func=cmd_note)

    p = sub.add_parser("drop", help="从台账移除；--purge 连 PDF、笔记、图上的节点与边一起清")
    p.add_argument("key")
    p.add_argument("--force", action="store_true", help="允许删已读条目及其笔记")
    p.add_argument("--purge", action="store_true", help="连 PDF / 笔记 / citation 图的节点和边一起删")
    p.set_defaults(func=cmd_drop)

    p = sub.add_parser("sync", help="把台账同步进 citation 图（只插缺失、补空字段）")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("check", help="一致性体检")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("render", help="重建 TODO.md / READ.md / INDEX.md")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("index", help="只看索引卡：重建 INDEX.md")
    p.set_defaults(func=cmd_index)

    p = sub.add_parser("fetch", help="下载 arXiv PDF 到 papers/<key>.pdf")
    p.add_argument("keys", nargs="*")
    p.add_argument("--all", action="store_true", help="所有没有 PDF 的条目")
    p.add_argument("--status", choices=STATUSES, help="配合 --all，只下这个状态")
    p.set_defaults(func=cmd_fetch)

    p = sub.add_parser("ingest", help="把 PDF 的参考文献接成 citation 的边（只增不删）")
    p.add_argument("--dry-run", action="store_true")
    p.set_defaults(func=cmd_ingest)

    a = ap.parse_args()
    return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
