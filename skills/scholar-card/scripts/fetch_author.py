#!/usr/bin/env python3
"""从 Crossref 拉一个作者的文章清单，做同名排重、年份分层、共同作者分层。

  python3 fetch_author.py --family Barbe --given "Anne-Sophie"
  python3 fetch_author.py --family Millo --given Yuval --facts

输出两类：屏幕上的分析（给人看），和 --facts 的可粘贴事实行。
Crossref 的作者名是模糊匹配，**同名必须人工排**；脚本会把歧义提示出来。
"""
import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from datetime import date

UA = "nanobot-scholar-card/1.0 (mailto:JuliaHZhu@users.noreply.github.com)"
API = "https://api.crossref.org/works"


def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z ]", " ", s.lower()).strip()


def get(url, tries=3):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if i == tries - 1:
                raise SystemExit(f"Crossref 请求失败：{e}")


S2 = "https://api.semanticscholar.org/graph/v1"


def s2(path, params):
    url = f"{S2}/{path}?{urllib.parse.urlencode(params)}"
    last = None
    for wait in (0, 4, 8, 16, 30):
        if wait:
            time.sleep(wait)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last = e
            if e.code not in (429, 500, 502, 503):
                raise
    raise SystemExit(f"S2 限速且重试耗尽：{last}")


def via_s2(name, affil):
    """Semantic Scholar 定人，返回 (作者记录, 候选列表)。"""
    res = s2("author/search", {"query": name, "fields": "name,affiliations,paperCount,hIndex"})
    cands = res.get("data") or []
    if not cands:
        raise SystemExit(f"S2 没找到 {name}")
    for c in cands:
        affs = " ".join(c.get("affiliations") or []).lower()
        if affil and affil.lower() in affs:
            return c, cands

    def score(c):
        same = 1 if norm(c["name"]).replace(" ", "") == norm(name).replace(" ", "") else 0
        return (same, c.get("paperCount") or 0)

    return max(cands, key=score), cands


def s2_facts(name, affil, today):
    who, cands = via_s2(name, affil)
    d = today.isoformat()
    papers = s2(f"author/{who['authorId']}/papers", {
        "fields": "title,year,authors,venue,externalIds",
        "limit": 500,
    }).get("data") or []
    papers = [p for p in papers if p.get("year")]
    papers.sort(key=lambda p: p["year"])
    if not papers:
        raise SystemExit("S2 作者页没文章")

    co = {}
    for p in papers:
        for au in p.get("authors") or []:
            if norm(au.get("name", "")) == norm(who["name"]):
                continue
            co.setdefault(au["name"], set()).add(p["year"])

    recent = {today.year, today.year - 1}
    new_co = sorted([k for k, v in co.items() if min(v) in recent], key=lambda k: -len(co[k]))
    long_co = sorted([k for k, v in co.items() if len(v) >= 2 and max(v) - min(v) >= 5], key=lambda k: -len(co[k]))

    def jr(ps):
        c = {}
        for p in ps:
            j = p.get("venue") or "?"
            c[j] = c.get(j, 0) + 1
        return sorted(c.items(), key=lambda kv: -kv[1])

    out = []
    out.append(f"- S2 作者页署名 {len(papers)} 篇，年份 {papers[0]['year']}–{papers[-1]['year']}；h-index {(who.get('hIndex') if isinstance(who.get('hIndex'), int) else '未给')}（h-index 不作为地位判断依据）〔数据库：Semantic Scholar author={who['authorId']}／{d}〕")
    for label, ps in (("早期五篇", papers[:5]), ("最近五篇", papers[-5:])):
        j = jr(ps)
        if j:
            out.append(f"- {label}所在期刊：{'、'.join(f'{a}×{n}' for a, n in j[:3])}〔数据库：Semantic Scholar／{d}〕")
    if new_co:
        out.append(f"- 最近两年新出现的共同作者：{'、'.join(new_co[:6])}〔数据库：Semantic Scholar／{d}〕")
    if long_co:
        out.append(f"- 长期合作者（≥2 年且跨度≥5 年）：{'、'.join(long_co[:6])}〔数据库：Semantic Scholar／{d}〕")
    for label, p in (("最早", papers[0]), ("最近", papers[-1])):
        doi = (p.get("externalIds") or {}).get("DOI")
        src = f"论文：{doi}" if doi else f"数据库：Semantic Scholar {p.get('paperId')}"
        out.append(f"- {label}一篇：{p['title']}（{p.get('venue') or '?'}，{p['year']}）〔{src}／{d}〕")
    if len(cands) > 1:
        others = "、".join(f"{c['name']}({c.get('paperCount')}篇,h{c.get('hIndex')})" for c in cands[:4])
        out.append(f"- 待核：S2 同名候选 {len(cands)} 个（{others}），已按{'机构' if affil else '文章数'}选「{who['name']}」")
    return out


def year_of(it):
    try:
        return it["issued"]["date-parts"][0][0]
    except Exception:
        return None


def match(a, fam, giv):
    """no / family / weak（只有缩写）/ full"""
    if norm(a.get("family", "")) != fam:
        return "no"
    g = norm(a.get("given", ""))
    if not giv:
        return "family"
    if not g:
        return "weak"
    if len(g) <= 2:
        return "weak"  # "A." 无法排重
    return "full" if (g == giv or g.startswith(giv) or giv.startswith(g)) else "no"


def is_me(a, fam, giv):
    return match(a, fam, giv) in ("full", "family")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", required=True)
    ap.add_argument("--given", default="")
    ap.add_argument("--rows", type=int, default=200)
    ap.add_argument("--facts", action="store_true", help="只输出可粘贴的事实行")
    ap.add_argument("--s2", action="store_true", help="用 Semantic Scholar（能算共同作者）代替 Crossref")
    ap.add_argument("--affil", default="", help="机构关键词，用于 S2 消歧")
    a = ap.parse_args()

    if a.s2:
        for line in s2_facts(f"{a.given} {a.family}".strip(), a.affil, date.today()):
            print(line)
        return 0

    fam, giv = norm(a.family), norm(a.given)
    q = urllib.parse.urlencode({
        "query.author": f"{a.given} {a.family}".strip(),
        "rows": a.rows,
        "select": "DOI,title,author,issued,container-title,type",
        "filter": "type:journal-article",
    })
    items = get(f"{API}?{q}")["message"]["items"]

    hits, givens, weak = [], set(), 0
    for it in items:
        ms = [match(au, fam, giv) for au in it.get("author", [])]
        if "full" in ms or "family" in ms:
            hits.append(it)
            for au, m in zip(it.get("author", []), ms):
                if m in ("full", "family"):
                    givens.add(norm(au.get("given", "")))
            break
        if "weak" in ms:
            weak += 1

    if not hits:
        print(f"Crossref 没匹配到 {a.family}。查作者名拼写，或改用 ORCID。")
        return 1

    years = sorted(y for y in (year_of(h) for h in hits) if y)
    today = date.today()
    recent = {today.year, today.year - 1}

    co = {}
    for h in hits:
        y = year_of(h)
        for au in h.get("author", []):
            if is_me(au, fam, giv):
                continue
            key = f"{au.get('family','?')} {au.get('given','')[:1]}".strip()
            co.setdefault(key, set())
            if y:
                co[key].add(y)

    new_co = sorted([k for k, v in co.items() if v and min(v) in recent], key=lambda k: -len(co[k]))
    long_co = sorted(
        [k for k, v in co.items() if len(v) >= 2 and max(v) - min(v) >= 5],
        key=lambda k: -len(co[k]),
    )
    old_co = sorted([k for k, v in co.items() if v and max(v) < today.year - 1], key=lambda k: -len(co[k]))

    def journals(sub):
        c = {}
        for h in sub:
            j = (h.get("container-title") or ["?"])[0]
            c[j] = c.get(j, 0) + 1
        return sorted(c.items(), key=lambda kv: -kv[1])

    by_year = sorted(hits, key=lambda h: year_of(h) or 0)
    early_j = journals(by_year[:5])
    late_j = journals(by_year[-5:])

    if a.facts:
        d = today.isoformat()
        print(f"- Crossref 找能找到署名文章 {len(hits)} 篇，年份跨度 {years[0]}–{years[-1]}〔数据库：Crossref query.author=\"{a.given} {a.family}\"／{d}〕")
        if early_j:
            print(f"- 早期五篇所在期刊：{'、'.join(f'{j}×{n}' for j, n in early_j[:3])}〔数据库：Crossref／{d}〕")
        if late_j:
            print(f"- 最近五篇所在期刊：{'、'.join(f'{j}×{n}' for j, n in late_j[:3])}〔数据库：Crossref／{d}〕")
        if new_co:
            print(f"- 最近两年新出现的共同作者：{'、'.join(new_co[:6])}〔数据库：Crossref／{d}〕")
        if long_co:
            print(f"- 长期合作者（≥2 年且跨度≥5 年）：{'、'.join(long_co[:6])}〔数据库：Crossref／{d}〕")
        first, last = by_year[0], by_year[-1]
        for label, h in (("最早", first), ("最近", last)):
            t = (h.get("title") or ["?"])[0]
            print(f"- {label}一篇：{t}（{(h.get('container-title') or ['?'])[0]}，{year_of(h)}）〔论文：{h['DOI']}／{d}〕")
        return 0

    print(f"匹配文章：{len(hits)} 篇，年份 {years[0]}–{years[-1]}")
    if weak:
        print(f"另有 {weak} 篇只写了缩写 given 名，无法排重，已排除。")
    print(f"署名 given 名的写法：{', '.join(sorted(g for g in givens if g)) or '（无）'}")
    if len([g for g in givens if g]) > 1:
        print("⚠ 出现多个 given 名，可能有同名混入。用 --given 缩小，或核 ORCID 后再用。")
    print(f"\n早期五篇期刊：{['%s×%d' % kv for kv in early_j[:4]]}")
    print(f"最近五篇期刊：{['%s×%d' % kv for kv in late_j[:4]]}")
    print(f"\n最近两年新出现：{', '.join(new_co[:8]) or '无'}")
    print(f"长期合作者：{', '.join(long_co[:8]) or '无'}")
    print(f"早期合作者：{', '.join(old_co[:8]) or '无'}")
    print(f"\n最早：{by_year[0].get('DOI')} {(by_year[0].get('title') or ['?'])[0][:70]}")
    print(f"最近：{by_year[-1].get('DOI')} {(by_year[-1].get('title') or ['?'])[0][:70]}")
    print("\n加 --facts 出可粘贴的事实行。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
