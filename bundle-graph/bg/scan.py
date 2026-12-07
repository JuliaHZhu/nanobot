#!/usr/bin/env python3
"""A 轨（实证）：每个构念对去检索「有没有人测过」，输出 full citation + DOI。

一条命令跑模型里的全部构念对（C(n,2)，n = 构念数）。三个来源按 --source 选，auto = openalex → s2 → crossref 依次降级：

  openalex  摘要级（title_and_abstract.search），最强，但免费预算按 IP 共享，用完当天不恢复
  s2        Semantic Scholar，摘要级，无 key 时也是共享限流
  crossref  书目级（query.bibliographic），稳、无预算限制，但只匹配题名/作者/刊名/年份，不搜摘要

报告里每条都标了来源与证据档，别把 crossref 的书目命中当「测过」。

用法：
  python3 bg/scan.py --project demo --out /tmp/a_scan.json --cache /tmp/a_scan_cache.json
  python3 ~/bundle-graph/bg/scan.py --pair A,B --source crossref --per-page 5 --json /tmp/x.json
"""
import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from lib import profile
import html
import itertools
import json
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request

# 联系方式只从环境变量取，不写进仓库：邮箱 / QQ 号属实名级标识，公开仓库里可被反查、加好友、做社工
MAILTO = os.environ.get("BG_MAILTO", "").strip()
# Crossref / OpenAlex 的 polite pool 靠 User-Agent 里的 mailto 认人；没设置就不带，照样能用，只是限速更紧
UA = "bundle-graph-scan" + (f" (mailto:{MAILTO})" if MAILTO else "")

# 构念 → 英文同义词族（增补后旧缓存要 --refresh；族越宽，命中越杂）
FAMILY = profile.get("families")  # 构念码 -> 英文同义词族（增补后旧缓存要 --refresh）


ORDER = list(FAMILY)
GRADE = {"openalex": "摘要级", "s2": "摘要级", "crossref": "书目级"}


def _get(url, tries=3, wait=8):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code in (429, 503) and k < tries - 1:
                time.sleep(wait * (k + 1))
                continue
            raise
        except Exception:
            if k < tries - 1:
                time.sleep(wait * (k + 1))
                continue
            raise


def _names(auths):
    out = [a for a in auths if a]
    if not out:
        return ""
    return ", ".join(out) if len(out) <= 3 else ", ".join(out[:3]) + " et al."


def _quote(terms):
    return " OR ".join(f'"{t}"' for t in terms)


# ---------- openalex ----------
def scan_openalex(ta, tb, n):
    q = f"({_quote(ta)}) AND ({_quote(tb)})"
    params = {"filter": f"title_and_abstract.search:{q}", "per-page": str(n),
              "select": "doi,title,publication_year,cited_by_count,authorships,primary_location,biblio,type"}
    if MAILTO:
        params["mailto"] = MAILTO
    d = _get(f"https://api.openalex.org/works?{urllib.parse.urlencode(params)}")
    recs = []
    for w in d.get("results", []):
        b = w.get("biblio") or {}
        recs.append({
            "cite": _cite(_names([a.get("author", {}).get("display_name") for a in w.get("authorships") or []]),
                          w.get("publication_year"), w.get("title"),
                          ((w.get("primary_location") or {}).get("source") or {}).get("display_name"),
                          b.get("volume"), b.get("issue"), b.get("first_page"), b.get("last_page"),
                          (w.get("doi") or "").replace("https://doi.org/", "").lower()),
            "doi": (w.get("doi") or "").replace("https://doi.org/", "").lower(),
            "title": (w.get("title") or "").strip(),
            "year": w.get("publication_year"), "type": w.get("type"), "cited": w.get("cited_by_count"),
        })
    return d["meta"]["count"], recs


# ---------- semantic scholar ----------
def scan_s2(ta, tb, n):
    q = f"{ta[0]} {tb[0]}"
    params = {"query": q, "limit": str(n),
              "fields": "title,year,venue,authors,externalIds,citationCount,journal,publicationTypes"}
    d = _get(f"https://api.semanticscholar.org/graph/v1/paper/search?{urllib.parse.urlencode(params)}")
    recs = []
    for p in d.get("data", []):
        doi = (p.get("externalIds") or {}).get("DOI") or ""
        j = p.get("journal") or {}
        recs.append({
            "cite": _cite(_names([a.get("name") for a in p.get("authors") or []]), p.get("year"), p.get("title"),
                          p.get("venue") or j.get("name"), j.get("volume"), None, j.get("pages"), None, doi),
            "doi": doi.lower(), "title": (p.get("title") or "").strip(), "year": p.get("year"),
            "type": (p.get("publicationTypes") or [""])[0] if p.get("publicationTypes") else "",
            "cited": p.get("citationCount"),
        })
    return d.get("total", len(recs)), recs


# ---------- crossref ----------
def _hit(title: str, terms) -> bool:
    """词组命中：某个族词的所有词都出现在题名里（不看语序，容忍连字符 / 复数）。"""
    low = re.sub(r"[^a-z0-9 ]+", " ", title.lower())
    words = set(low.split()) | {w.rstrip("s") for w in low.split()}
    for t in terms:
        toks = [x for x in re.sub(r"[^a-z0-9 ]+", " ", t.lower()).split()]
        if toks and all(x in words or x.rstrip("s") in words for x in toks):
            return True
    return False


def scan_crossref(ta, tb, n):
    params = {"query.bibliographic": " ".join(ta + tb), "rows": "100",
              "select": "DOI,title,author,container-title,issued,volume,issue,page,is-referenced-by-count,type"}
    if MAILTO:
        params["mailto"] = MAILTO
    d = _get(f"https://api.crossref.org/works?{urllib.parse.urlencode(params)}")
    msg = d["message"]
    recs = []
    for w in msg.get("items", []):
        title = html.unescape((w.get("title") or [""])[0] or "")
        # 客户端硬筛：题名里两族各至少命中一个词，否则不算这对构念的候选
        if not _hit(title, ta) or not _hit(title, tb):
            continue
        auths = [" ".join(x for x in [a.get("given"), a.get("family")] if x) for a in w.get("author") or []]
        issued = (w.get("issued") or {}).get("date-parts") or [[None]]
        recs.append({
            "cite": _cite(_names(auths), issued[0][0], title,
                          (w.get("container-title") or [""])[0], w.get("volume"), w.get("issue"),
                          w.get("page"), None, (w.get("DOI") or "").lower()),
            "doi": (w.get("DOI") or "").lower(), "title": title,
            "year": issued[0][0], "type": w.get("type"), "cited": w.get("is-referenced-by-count"),
        })
        if len(recs) >= n:
            break
    return None, recs  # crossref 的 total-results 不是共存计数，不拿来报


def _cite(auth, year, title, source, vol, iss, fp, lp, doi):
    year = year or "n.d."
    parts = [f"{auth} ({year})." if auth else f"({year}).", f"{html.unescape((title or '').strip())}."]
    tail = html.unescape((source or "").strip())
    if vol:
        tail += f", {vol}"
        if iss:
            tail += f"({iss})"
    pages = f"{fp}–{lp}" if fp and lp and fp != lp else (fp or "")
    if pages:
        tail += f", {pages}"
    if tail:
        parts.append(f"{tail}.")
    if doi:
        parts.append(f"https://doi.org/{doi}")
    return " ".join(p for p in parts if p).strip()


SCANNERS = {"openalex": scan_openalex, "s2": scan_s2, "crossref": scan_crossref}
AUTO_ORDER = ["openalex", "s2", "crossref"]


def _hits(h) -> str:
    return "—" if h is None or h < 0 else str(h)


def probe(src: str) -> bool:
    """开局探一次：OpenAlex 免费预算按 IP 共享，用完了当天整轮都 429。"""
    try:
        SCANNERS[src](FAMILY[ORDER[0]], FAMILY[ORDER[-1]], 1)
        return True
    except Exception as e:
        print(f"[probe] {src} 不可用：{e}", flush=True)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", help="写 markdown 报告")
    ap.add_argument("--json", dest="json_out", help="写机器可读 JSON")
    ap.add_argument("--pair", help="只跑一对，如 A,B")
    ap.add_argument("--vault", help="只跑该 vault 里存在的跨构念边（取边卡的 a/b 前缀作构念代码）")
    ap.add_argument("--per-page", type=int, default=3)
    ap.add_argument("--source", default="auto", choices=["auto"] + list(SCANNERS))
    ap.add_argument("--cache", default=None)
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    cache_path = pathlib.Path(args.cache) if args.cache else None
    cache = json.loads(cache_path.read_text()) if (cache_path and cache_path.exists()) else {}
    pairs = [tuple(args.pair.split(","))] if args.pair else list(itertools.combinations(ORDER, 2))
    if args.vault:
        vp = pathlib.Path(args.vault) / "edges"
        pairs = []
        for p in sorted(vp.glob("*__*.md")):
            t = p.read_text(encoding="utf-8")
            if not re.search(r"^type:\s*cross", t, re.M):
                continue
            ma = re.search(r"^a:\s*(\S+)", t, re.M)
            mb = re.search(r"^b:\s*(\S+)", t, re.M)
            if not (ma and mb):
                continue
            ca = ma.group(1).strip('"').split("-")[0]
            cb = mb.group(1).strip('"').split("-")[0]
            pairs.append(tuple(sorted([ca, cb])))

    order = [args.source] if args.source != "auto" else None
    if order is None:
        order = [s for s in AUTO_ORDER if probe(s)] or ["crossref"]
        print(f"[source] 本轮用：{' → '.join(order)}", flush=True)

    rows = []
    for a, b in pairs:
        ck = f"{a}::{b}"
        if ck in cache and not args.refresh:
            rows.append(cache[ck])
            cached = cache[ck]
            print(f"{a:4}×{b:4} {_hits(cached['hits'])}  [{cached['source']}] cached", flush=True)
            continue
        row = None
        for src in order:
            try:
                hits, recs = SCANNERS[src](FAMILY[a], FAMILY[b], args.per_page)
                row = {"a": a, "b": b, "hits": hits, "records": recs, "source": src, "grade": GRADE[src]}
                break
            except Exception as e:
                print(f"{a:4}×{b:4} [{src}] 失败：{e}", flush=True)
        if row is None:
            row = {"a": a, "b": b, "hits": -1, "records": [], "source": "none", "grade": "无"}
        rows.append(row)
        if cache_path:
            cache[ck] = row
        print(f"{a:4}×{b:4} {_hits(row['hits'])}  [{row['source']}]", flush=True)
        time.sleep(1.0)

    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.json_out:
        p = pathlib.Path(args.json_out)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"[json] {p}")

    if not args.out:
        return
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    srcs = sorted({r["source"] for r in rows})
    lines = [
        f"生成时间：{datetime.datetime.now():%Y-%m-%d} (本地时区)",
        "时效等级：30d",
        "重核条件：满 30 天 / 同义词族增补 / 转 Scopus 复核前",
        "",
        f"# A 轨扫描：{len(rows)} 个构念对（full citation + DOI）",
        "",
        f"来源：{' / '.join(srcs)}。证据档：摘要级（openalex / s2）强于书目级（crossref）。",
        "命中数只说明有人提过，判定「测过」要看摘要里有没有把这对变量放进模型并报系数。命中 0 也是结论。",
        "",
    ]
    for r in rows:
        lines.append(f"## {r['a']} × {r['b']}｜命中 {_hits(r['hits'])}｜{r['source']}（{r['grade']}）")
        lines.append("")
        if not r["records"]:
            lines.append("_无命中_")
        for k, x in enumerate(r["records"], 1):
            t = f" `{x['type']}`" if x.get("type") else ""
            c = f"｜被引 {x['cited']}" if x.get("cited") is not None else ""
            lines.append(f"{k}. {x.get('cite') or x.get('title')}{t}{c}")
        lines.append("")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[out] {out}")


if __name__ == "__main__":
    main()
