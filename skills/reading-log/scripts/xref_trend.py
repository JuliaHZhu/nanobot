#!/usr/bin/env python3
"""Crossref 逐年计数：解决 xref_scan.py 在大词上被 8000 条上限截断的问题。

xref_scan.py 是「一次拉全量再本地筛」，词一大就被 max_items 截断，
年分布会失真（recombination 那种 8000 条里全是老文献就是被截断的迹象）。
这个脚本改成「一年一个查询」，用 Crossref 自己的 from-pub-date/until-pub-date
过滤，每年各自拉、各自本地筛，年份边界由服务器保证，不会串年。

用法：
  python3 xref_trend.py --title inertia --with "organizational|firm|incumbent" --from 2019
  python3 xref_trend.py --title unlearning --with "artificial intelligence|\\bAI\\b" --from 2019
  python3 xref_trend.py --title "artificial intelligence" --with "dynamic capabilit" --from 2019

口径：
  - 只查标题（Crossref 没有摘要检索），所以是下界。
  - 每年最多拉 MAX_PER_YEAR 条；达到上限会在该年后面标 `+`，表示被截断。
  - 标题匹配是「子串」，不区分大小写；--with 是正则。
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
MAX_PER_YEAR = 4000


def _get(url, tries=5):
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


def title_of(it):
    t = it.get("title") or [""]
    return re.sub(r"<[^>]+>", "", t[0]).strip() if t else ""


def year_of(it):
    try:
        return it["issued"]["date-parts"][0][0]
    except Exception:
        return None


def fetch_year(word, year):
    """拉某一年里 query.title 命中的条目，返回 (items, truncated)。"""
    items, cursor, seen = [], "*", set()
    while True:
        params = {
            "query.title": word,
            "filter": f"from-pub-date:{year}-01-01,until-pub-date:{year}-12-31",
            "rows": 500,
            "select": "DOI,title,issued,container-title",
        }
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
        if not cursor or len(items) >= MAX_PER_YEAR:
            break
        time.sleep(0.4)
    return items, len(items) >= MAX_PER_YEAR


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--title", required=True, help="标题须含的词（子串，不分大小写）")
    ap.add_argument("--with", dest="extra", default=None, help="附加正则，可选")
    ap.add_argument("--from", dest="y0", type=int, default=2019)
    ap.add_argument("--to", dest="y1", type=int, default=2026)
    ap.add_argument("--list", dest="n", type=int, default=0, help="列出命中条目前 N 条")
    args = ap.parse_args()

    needle = args.title.lower()
    pat = re.compile(args.extra, re.I) if args.extra else None
    rows, kept = [], []
    for y in range(args.y0, args.y1 + 1):
        items, trunc = fetch_year(args.title, y)
        hits = [x for x in items if needle in title_of(x).lower()]
        if pat:
            hits = [x for x in hits if pat.search(title_of(x))]
        rows.append((y, len(hits), trunc))
        kept.extend(hits)
        time.sleep(0.5)

    label = f"title~{args.title!r}" + (f" & /{args.extra}/" if args.extra else "")
    print(f"Crossref {label}（title-only 下界）")
    print(" | ".join(f"{y}:{c}{'+' if t else ''}" for y, c, t in rows))
    tot = sum(c for _, c, _ in rows)
    print(f"合计 {args.y0}–{args.y1}: {tot}")

    if args.n:
        kept.sort(key=lambda z: (-(year_of(z) or 0), title_of(z)))
        for x in kept[: args.n]:
            venue = (x.get("container-title") or ["?"])[0]
            print(f"  {year_of(x)} | {title_of(x)[:110]} || {venue[:40]} || {x.get('DOI')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
