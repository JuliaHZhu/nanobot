#!/usr/bin/env python3
"""Crossref 主题检索计数：按标题词拉全量、按年分布、按附加词过滤。

为什么用 Crossref：本机口径是「文献检索、DOI 核验、引用解析一律 Crossref」。
Crossref 没有摘要检索，所以这里只查标题（query.title），是保守的下界；
摘要里提到关键词的文献不会被算进来。要摘要级检索时先说清楚，再谈要不要换库。

用法：
  python3 xref_scan.py --title bricolage
  python3 xref_scan.py --title bricolage --with "learning|AI|artificial intelligence"
  python3 xref_scan.py --title bricolage --with "learning" --since 2020 --list 20
  python3 xref_scan.py --title "artificial intelligence" --with "unlearning"

输出：
  第一段 年分布（标题真含 --title 词的全部条目）
  第二段 每个 --with 正则的命中数 + 前 N 条（年份倒序）

判据：
  - 「年分布」只统计标题里真的出现 --title 词的条目；Crossref 的模糊匹配会带进
    不含该词的条目，脚本已本地过滤。
  - 命中数是最小值，不是真实存量。写进笔记时要注明「Crossref title-only」。
"""
import argparse
import collections
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.crossref.org/works"
UA = "nanobot-research/1.0 (mailto:JuliaHZhu@users.noreply.github.com)"


def _get(url, tries=5):
    """带退避的 GET。Crossref 并发一多就 429，必须串行 + 重试。"""
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return json.load(urllib.request.urlopen(req, timeout=90))
        except urllib.error.HTTPError as e:
            if e.code in (429, 502, 503, 504) and i < tries - 1:
                time.sleep(5 * (i + 1))
                continue
            raise
    raise RuntimeError("unreachable")


def fetch_all(title_query, rows=500, max_items=8000):
    items, cursor, seen = [], "*", set()
    while True:
        params = {"query.title": title_query, "rows": rows,
                  "select": "DOI,title,issued,container-title,type,author"}
        if cursor:
            params["cursor"] = cursor
        msg = _get(API + "?" + urllib.parse.urlencode(params))["message"]
        got = msg.get("items") or []
        if not got:
            break
        for it in got:
            if it.get("DOI") not in seen:
                seen.add(it.get("DOI"))
                items.append(it)
        cursor = msg.get("next-cursor")
        total = msg.get("total-results", 0)
        if not cursor or len(items) >= min(total, max_items):
            break
        time.sleep(0.5)
    return items


def title_of(it):
    t = it.get("title") or [""]
    return re.sub(r"<[^>]+>", "", t[0]).strip() if t else ""


def year_of(it):
    try:
        return it["issued"]["date-parts"][0][0]
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True, help="标题必须含的词或短语")
    ap.add_argument("--with", dest="extra", action="append", default=[],
                    help="附加正则，可重复；在标题里再筛一层")
    ap.add_argument("--since", type=int, default=0, help="只显示该年之后的年分布")
    ap.add_argument("--list", dest="n", type=int, default=15, help="每个正则列前 N 条")
    args = ap.parse_args()

    needle = args.title.lower()
    raw = fetch_all(args.title)
    hits = [x for x in raw if needle in title_of(x).lower()]
    print(f"Crossref query.title={args.title!r}: 拉回 {len(raw)} 条，"
          f"标题真含该词 {len(hits)} 条（title-only 下界）")

    years = collections.Counter(y for y in (year_of(x) for x in hits) if y)
    shown = {k: v for k, v in sorted(years.items()) if k >= args.since}
    print("年分布:", " ".join(f"{k}:{v}" for k, v in shown.items()))

    for pat in args.extra:
        sel = [x for x in hits if re.search(pat, title_of(x), re.I)]
        print(f"\n### 命中 /{pat}/: {len(sel)}")
        sel.sort(key=lambda z: (-(year_of(z) or 0), title_of(z)))
        for x in sel[: args.n]:
            venue = (x.get("container-title") or ["?"])[0]
            print(f"  {year_of(x)} | {title_of(x)[:110]} || {venue[:42]} || {x.get('DOI')}")

    if not args.extra:
        print("\n（没有给 --with，只输出年分布）")


if __name__ == "__main__":
    sys.exit(main())
