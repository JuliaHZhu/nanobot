#!/usr/bin/env python3
"""把 PDF 的参考文献接成 citation 图的边，全程只用 Crossref，不碰 OpenAlex。

两段式，前一段不花网络：

1. **本地标题匹配**：把 registry 里 1424 条可用标题（规范化、去空格标点）拿去 PDF 的
   References 区里找整串。命中即建边。这一段零 API、零误配，先跑。
2. **Crossref 解析**：本地没命中的参考文献条目，逐条 `works?query.bibliographic=`
   问 Crossref 要 DOI。命中要同时过三关：标题相似度 ≥ 0.60（`--min-score` 可调）、条目里的年份与记录年份
   相差 ≤ 1、记录第一作者姓出现在条目文本里。三关都过才收。
   拿到的 DOI 若在 registry 里 → 建边；不在 → `--add-nodes` 时按 Crossref 元数据建新节点再建边。

为什么不用 OpenAlex：它的免费额度会打满（429），而且 `referenced_works` 返回的是 W 号，
还要再转一次 DOI。Crossref 单条查询免费稳定，返回的 `reference` 里本来就带 DOI。

用法：

```bash
cd ~/.nanobot/workspace
python3 skills/org-ai-scan/scripts/refs_crossref.py \
  --ledger reading-log/reading-log.json \
  --db citations/citations.sqlite3 \
  --out reading-log/.work/crossref_refs.jsonl \
  --dry-run
```

去掉 `--dry-run` 才写库。`--pdf-timeout` 不用管；`--limit N` 只跑前 N 篇便于试跑。

判据：末行 `[done] P papers, L local edges, C crossref lookups, M crossref edges, N new nodes, E edges`。
`L` 是本地标题匹配的边数（应当 > 0，为 0 说明 References 区没抽到）；`M` 低不是错，
是这批 PDF 引的文献多数不在 1539 条 registry 里。
"""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sqlite3
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API = "https://api.crossref.org/works"
UA = "org-ai-scan/1.0 (mailto:juliahzhu@users.noreply.github.com)"
HEAD_RE = re.compile(
    r"(?im)^[ \t]*(?:\d{1,3}[ \t.]*)?(references|bibliography|literature cited|works cited|参考文献)[ \t]*:?[ \t]*$"
)
YEAR_RE = re.compile(r"\b(1[89]\d{2}|20\d{2})\b")
SLEEP = 0.3


# ---------------------------------------------------------------- 文本

def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    s = re.sub(r"-\s*\n\s*", "", s)          # PDF 断词
    return re.sub(r"[^a-z0-9]", "", s.lower())


def refs_region(text: str) -> str:
    hits = list(HEAD_RE.finditer(text))
    if hits:
        return text[hits[-1].end():]
    return text[int(len(text) * 0.6):]


def split_items(region: str) -> list[str]:
    """行级状态机：行首大写字母开头、该行前 220 字内含年份、且当前条目已经够长 → 切新条目。"""
    items, cur = [], ""
    for ln in region.splitlines():
        t = ln.strip()
        if not t:
            continue
        if re.match(r"^[A-ZÀ-Þ]", t) and YEAR_RE.search(t[:220]) and len(cur) > 40:
            items.append(cur)
            cur = t
        else:
            cur = f"{cur} {t}".strip()
    if cur:
        items.append(cur)
    items = [x for x in items if YEAR_RE.search(x) and len(x) > 40]
    if len(items) < 10:                       # 状态机失灵，退回分块
        flat = re.sub(r"\s+", " ", region)
        items = [flat[i:i + 500] for i in range(0, len(flat), 500)]
    return items


def slug(title: str) -> str:
    words = re.findall(r"[A-Za-z0-9]+", (title or "").lower())
    stop = {"a", "an", "the", "of", "for", "and", "in", "on", "to", "with", "from", "by",
            "is", "are", "how", "why", "what", "do", "does", "can", "when", "it", "its"}
    keep = [w for w in words if w not in stop][:3]
    return "-".join(keep) or "untitled"


# ---------------------------------------------------------------- Crossref

def get_json(url: str, tries: int = 4):
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA,
                                                       "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            last = e
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(3 * (i + 1))
                continue
            raise
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (i + 1))
    print(f"  [warn] 放弃 {url}（{last}）", file=sys.stderr)
    return None


def item_year(item: str) -> set[str]:
    return set(YEAR_RE.findall(item))


def looks_ok(item: str, cand: dict, min_score: float) -> tuple[bool, float, str]:
    """三关：标题相似度、年份、第一作者姓。"""
    title = (cand.get("title") or [""])[0]
    score = difflib.SequenceMatcher(None, norm(item)[:250], norm(title)).ratio()
    if score < min_score:
        return False, score, "title"
    years = item_year(item)
    issued = ((cand.get("issued") or {}).get("date-parts") or [[""]])[0][0]
    if years and issued:
        if not any(abs(int(y) - int(issued)) <= 1 for y in years if str(y).isdigit()):
            return False, score, "year"
    authors = cand.get("author") or []
    family = norm((authors[0].get("family") or "")) if authors else ""
    if len(family) >= 3 and family not in norm(item):
        return False, score, "author"
    return True, score, ""


def acceptable(r: dict) -> bool:
    """缓存或新解析的结果能不能用：挡掉整本 proceedings / 书 / 组件这类「容器」DOI。"""
    if not r.get("ok"):
        return False
    if (r.get("type") or "") in {"proceedings", "book", "monograph", "component", "dataset", "peer-review"}:
        return False
    d = (r.get("doi") or "").lower()
    if re.fullmatch(r"10\.18653/v1/\d{4}\.[a-z-]+", d):   # ACL 整本 proceedings，没有文章号
        return False
    return True


def resolve(item: str, cache: dict, min_score: float) -> dict:
    h = hashlib.sha1(item[:400].encode("utf-8")).hexdigest()
    if h in cache:
        r = cache[h]
        return r if acceptable(r) else {"ok": False, "why": "cached-filtered"}
    q = urllib.parse.urlencode({"query.bibliographic": item[:300], "rows": 3,
                                "select": "DOI,title,issued,author,is-referenced-by-count,type"})
    data = get_json(f"{API}?{q}")
    time.sleep(SLEEP)
    items = ((data or {}).get("message") or {}).get("items") or []
    best = {"ok": False}
    for cand in items:
        ok, score, why = looks_ok(item, cand, min_score)
        if ok and (not best.get("ok") or score > best.get("score", 0)):
            authors = cand.get("author") or []
            best = {
                "ok": True,
                "score": round(score, 3),
                "doi": (cand.get("DOI") or "").lower(),
                "title": (cand.get("title") or [""])[0],
                "year": str(((cand.get("issued") or {}).get("date-parts") or [[""]])[0][0] or ""),
                "cited_by": int(cand.get("is-referenced-by-count") or 0),
                "family": (authors[0].get("family") or "") if authors else "",
                "type": cand.get("type") or "",
            }
        elif not best.get("ok"):
            best = {"ok": False, "score": round(score, 3), "why": why}
    cache[h] = best
    return best if acceptable(best) else {"ok": False, "why": "filtered"}


# ---------------------------------------------------------------- 主流程

def load_items(args) -> list[dict]:
    if args.pdfs:
        meta = json.loads(Path(args.meta).expanduser().read_text(encoding="utf-8")) if args.meta else {}
        keymap = json.loads(Path(args.keymap).expanduser().read_text(encoding="utf-8")) if args.keymap else {}
        out = []
        con0 = sqlite3.connect(args.db, timeout=15.0)
        known = {r[0] for r in con0.execute("select key from sources")}
        con0.close()
        for p in sorted(Path(args.pdfs).expanduser().glob("*.pdf")):
            aid = p.stem
            if re.fullmatch(r"\d{4}\.\d{4,5}(v\d+)?", aid):
                m = meta.get(aid) or {}
                key = keymap.get(aid) or re.sub(r"[^a-zA-Z0-9-]", "", aid)
                doi = f"10.48550/arXiv.{aid}"
                title = m.get("title", "")
                year = m.get("year", "")
            else:
                # 文件名就是 cite_key（reading-log 的 .work 软链就是这样）
                if aid not in known:
                    print(f"[skip ] {p.name}: 既不是 arXiv 编号，也不在 sources 里", file=sys.stderr)
                    continue
                key, doi, title, year = aid, "", "", ""
            out.append({"key": key, "arxiv_id": aid if aid != key else "",
                        "doi": doi, "title": title, "year": year, "file": str(p)})
        return out
    if args.ledger:
        data = json.loads(Path(args.ledger).expanduser().read_text(encoding="utf-8"))
    else:
        data = json.loads(Path(args.items).expanduser().read_text(encoding="utf-8"))
    return data["items"] if isinstance(data, dict) else data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", help="reading-log.json")
    ap.add_argument("--items", help="或一个 items 列表 JSON")
    ap.add_argument("--pdfs", help="或是 PDF 目录；配合 --meta / --keymap 自动合成 items")
    ap.add_argument("--meta", help="--pdfs 模式下的 meta.json（arXiv id → title/authors/year）")
    ap.add_argument("--keymap", help="--pdfs 模式下的 keymap.json（arXiv id → cite_key）")
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True, help="输出 JSONL（每条一篇论文的解析结果）")
    ap.add_argument("--cache", default="~/.nanobot/workspace/reading-log/.work/crossref_cache.json")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--add-nodes", action="store_true", help="库里没有的被引 DOI 建新节点")
    ap.add_argument("--no-crossref", action="store_true", help="只跑本地标题匹配")
    ap.add_argument("--min-score", type=float, default=0.60, help="标题相似度下限，默认 0.60")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    if not (args.ledger or args.items or args.pdfs):
        ap.error("要给 --ledger、--items 或 --pdfs")

    import pymupdf  # 延迟导入：--no-crossref 时也仍然要读 PDF

    items = load_items(args)
    if args.limit:
        items = items[: args.limit]

    db = Path(args.db).expanduser()
    con = sqlite3.connect(db, timeout=20.0)
    by_doi: dict[str, str] = {}
    titles: list[tuple[str, str]] = []
    for key, doi, title in con.execute("select key, doi, title from sources"):
        if doi:
            by_doi.setdefault(doi.strip().rstrip(".,;)").lower(), key)
        nt = norm(title or "")
        if len(nt) >= 30:
            titles.append((key, nt))
    print(f"[registry] {con.execute('select count(*) from sources').fetchone()[0]} sources, "
          f"{len(by_doi)} with DOI, {len(titles)} usable titles", file=sys.stderr)

    cache_path = Path(args.cache).expanduser()
    cache = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records = []
    n_local = n_lookup = n_cr_edges = n_new = n_edges = 0
    seen_new: set[str] = set()

    for n, it in enumerate(items, 1):
        f = it.get("file")
        key = it.get("key") or it.get("arxiv_id") or f"item{n}"
        if not f or not Path(f).expanduser().exists():
            continue
        if not con.execute("select 1 from sources where key=?", (key,)).fetchone():
            print(f"[skip ] {key}: 不在 sources 里，不建悬空边", file=sys.stderr)
            continue
        doc = pymupdf.open(str(Path(f).expanduser()))
        text = "\n".join(p.get_text("text") or "" for p in doc)
        doc.close()
        region = refs_region(text)
        entries = split_items(region)
        nregion = norm(region)

        matched: list[tuple[str, str]] = []          # (dst_key, 来源)
        for rk, rt in titles:
            if rk == key:
                continue
            if rt in nregion:
                matched.append((rk, "local-title"))
        n_local += len(matched)
        local_keys = {k for k, _ in matched}

        cr = []
        if not args.no_crossref:
            for e in entries:
                n_lookup += 1
                r = resolve(e, cache, args.min_score)
                if not r.get("ok"):
                    continue
                d = r["doi"]
                cr.append({"doi": d, "score": r["score"], "title": r["title"],
                           "year": r["year"], "cited_by": r["cited_by"], "entry": e[:200]})
                if d in by_doi:
                    dst = by_doi[d]
                elif args.add_nodes:
                    dst = f"{(r['family'] or 'anon').lower()}{r['year']}-{slug(r['title'])}"
                    dst = re.sub(r"[^a-z0-9-]", "", dst)
                    if dst in local_keys or dst == key:
                        continue
                    exists = con.execute("select doi from sources where key=?", (dst,)).fetchone()
                    if exists:
                        # key 已存在：用现有节点（DOI 可能不同），不再插行
                        dst = dst
                    elif dst not in seen_new:
                        seen_new.add(dst)
                        n_new += 1
                        if not args.dry_run:
                            con.execute(
                                "insert or ignore into sources(key,doi,title,year,cited_by_count,fetched_at) "
                                "values(?,?,?,?,?,?)",
                                (dst, d, r["title"], r["year"], r["cited_by"], now))
                    by_doi[d] = dst
                else:
                    continue
                if dst == key or dst in local_keys:
                    continue
                matched.append((dst, "crossref"))
                n_cr_edges += 1

        matched = list(dict.fromkeys(matched))
        if not args.dry_run:
            for dst, _src in matched:
                if dst == key:
                    continue
                if con.execute("select 1 from edges where src=? and dst=?", (key, dst)).fetchone():
                    continue
                con.execute("insert or ignore into edges(src,dst) values(?,?)", (key, dst))
                n_edges += 1

        records.append({"key": key, "entries": len(entries),
                        "local": [k for k, s in matched if s == "local-title"],
                        "crossref": [k for k, s in matched if s == "crossref"],
                        "crossref_raw": cr, "fetched_at": now})
        print(f"[{n}/{len(items)}] {key}: entries={len(entries)} local={len([1 for _,s in matched if s=='local-title'])} "
              f"cr={len([1 for _,s in matched if s=='crossref'])}", file=sys.stderr)

    if args.dry_run:
        con.rollback()
    else:
        con.commit()
    con.close()

    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n", encoding="utf-8")
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")

    print(f"{'[dry-run] ' if args.dry_run else ''}[done] {len(records)} papers, {n_local} local edges, "
          f"{n_lookup} crossref lookups, {n_cr_edges} crossref edges, {n_new} new nodes, {n_edges} edges → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
