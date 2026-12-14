#!/usr/bin/env python3
"""org-ai-scan v2 —— arXiv「组织 × AI」抓取、去重、粗排。

分工写死：脚本只负责「抓全 + 去重 + 粗排 + 打主题命中」；A/B 层的最终判读由 agent 读摘要做，
脚本给的 tier 只是建议，可被推翻。

三个模式：
  weekly     最近 N 天（默认 7）：3 条关键词式 + 3 个小分类全量（cs.MA / cs.CY / econ.GN）
  landscape  最近 N 天（默认 365）：主题词查询，按相关度排序，用来捞「这条线的存量」
  micro      「人」这一层的存量：人格 / 出身与成长史 / 人际摩擦 / 关系状态 / 情绪累积 / 微观决策 /
             社会网络 / 双人互动。给沙盒的 person 模型找文献，不查组织层。

用法：
  python3 scan.py --mode weekly    --days 7   --out ~/.nanobot/workspace/scans/2026-12-05
  python3 scan.py --mode landscape --days 365 --out ~/.nanobot/workspace/scans/landscape
  python3 scan.py --mode micro     --days 1095 --out ~/.nanobot/workspace/scans/micro

输出：candidates.json / candidates.tsv / query_log.json
判据：query_log 每条 raw>0；candidates.tsv 行数 = kept。
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom",
      "os": "http://a9.com/-/spec/opensearch/1.1/"}
UA = "org-ai-scan/2.0 (academic literature scan)"

ORG = ('abs:organization OR abs:organizational OR abs:organisation OR abs:firm OR abs:firms '
       'OR abs:hierarchy OR abs:hierarchical OR abs:bureaucracy OR abs:bureaucratic '
       'OR abs:coordination OR abs:team OR abs:teams OR abs:governance '
       'OR abs:"division of labor" OR abs:"organizational behavior" OR abs:workforce '
       'OR abs:employee OR abs:employees')
AI = ('abs:"large language model" OR abs:"large language models" OR abs:LLM OR abs:LLMs '
      'OR abs:"multi-agent" OR abs:multiagent OR abs:"generative agents" '
      'OR abs:"agent-based" OR abs:"synthetic population" OR abs:"AI agent" OR abs:"AI agents"')

# 主题词：每条单独查，命中即进 theme_hits。这是「这条线」的指纹。
THEMES = {
    "org_sim": '(abs:"simulated organization" OR abs:"simulated firm" OR abs:"simulated company" '
               'OR abs:"simulated team" OR abs:"organization simulation" OR abs:"organizational simulation" '
               'OR abs:"synthetic organization" OR abs:"synthetic firm" OR abs:"virtual company" '
               'OR abs:"AI workforce" OR abs:"LLM-as-organization" OR abs:"silicon samplers")',
    "hierarchy": '(abs:hierarchy OR abs:hierarchical OR abs:bureaucracy OR abs:"organizational structure" '
                 'OR abs:"org design" OR abs:"organizational design" OR abs:"division of labor" '
                 'OR abs:"role assignment")',
    "emergent_org": '(abs:"emergent organization" OR abs:"self-organizing" OR abs:"self-organization" '
                    'OR abs:"emergent structure" OR abs:"organizational emergence")',
    "validity": '(abs:"algorithmic fidelity" OR abs:"simulation validity" OR abs:"model validation" '
                'OR abs:calibration OR abs:fidelity OR abs:"ground truth" OR abs:"measurement invariance")',
    "org_behavior": '(abs:"organizational behavior" OR abs:"organisational behaviour" '
                     'OR abs:"organization theory" OR abs:"organizational theory" '
                    'OR abs:"organizational learning" OR abs:inertia OR abs:"corporate culture")',
    "gen_agents": '(abs:"generative agents" OR abs:"generative agent-based" OR abs:"agent society" '
                  'OR abs:"agent-based modeling" OR abs:"agent-based simulation")',
}

# micro 模式的主题词：每一条对应沙盒 person 模型里的一个槽。命中即打标，一条论文可打多个标。
MICRO_THEMES = {
    # 出身与成长史：人是「装东西的小盒子」，盒子里装的东西来自哪一年、怎么进来的
    "life_history": '(abs:"life history" OR abs:backstory OR abs:"back story" OR abs:biography '
                    'OR abs:"personal history" OR abs:"developmental history" OR abs:"life course" '
                    'OR abs:upbringing OR abs:"childhood experience")',
    # 人格：稳定倾向，决定同样的碰撞对不同人留下不同东西
    "personality": '(abs:"big five" OR abs:"five-factor" OR abs:personality OR abs:MBTI '
                   'OR abs:"psychological traits" OR abs:temperament OR abs:"cognitive-affective personality" '
                   'OR abs:"persona stability" OR abs:"personality consistency")',
    # 人际摩擦：两个人一相处就磨
    "friction": '(abs:"interpersonal conflict" OR abs:friction OR abs:incivility OR abs:misunderstanding '
                'OR abs:"interpersonal" OR abs:disagreement OR abs:"social conflict" OR abs:rudeness '
                'OR abs:"relationship breakdown")',
    # 关系状态：摩擦之后留下的是关系本身，不是一次性事件
    "relationship_state": '(abs:trust OR abs:rapport OR abs:"social tie" OR abs:friendship '
                          'OR abs:"relationship dynamics" OR abs:alliance OR abs:"social capital" '
                          'OR abs:"tie strength")',
    # 状态累积与磨损：血条、倦怠、情绪残留。
    # 注：不能写裸 abs:affect / abs:stress，arXiv 会匹配到 safety 里的 "affects"、压测里的 "stress test"。
    "affect_accum": '(abs:burnout OR abs:"emotional exhaustion" OR abs:"emotional state" OR abs:mood '
                    'OR abs:"affective state" OR abs:somatic OR abs:"emotional contagion" OR abs:fatigue '
                    'OR abs:"emotional labor" OR abs:"psychological safety" OR abs:"emotion regulation")',
    # 微观决策：人在具体一刻怎么选，而不是组织怎么选
    "micro_decision": '(abs:"micro-decision" OR abs:"decision-making" OR abs:"choice behavior" '
                      'OR abs:heuristic OR abs:"bounded rationality")',
    # 多元互动：同一批人跨时间的互动，不是一次性配对
    "multi_party": '(abs:multi-party OR abs:"group discussion" OR abs:"group dynamics" OR abs:"social interaction" '
                   'OR abs:"dyadic" OR abs:"two agents" OR abs:"pairwise interaction")',
}

WEEKLY_QUERIES = {
    "llm_x_org": f"({AI}) AND ({ORG})",
    "org_simulation": ('(abs:"simulated firm" OR abs:"simulated organization" OR abs:"simulated company" '
                       'OR abs:"simulated team" OR abs:"synthetic organization" OR abs:"synthetic firm" '
                       'OR abs:"emergent organization" OR abs:"AI workforce" OR abs:"LLM-as-organization" '
                       'OR abs:"organization simulation" OR abs:"organizational simulation")'),
    "abm_theory": ('(abs:"agent-based model" OR abs:"agent-based models" OR abs:"agent-based simulation") '
                   'AND (abs:organization OR abs:organizational OR abs:firm OR abs:team OR abs:coordination '
                   'OR abs:hierarchy OR abs:management)'),
}
WEEKLY_CATS = ["cs.MA", "cs.CY", "econ.GN"]   # 一周几十篇，可扫全量

# 明显非社科的分类：不是直接丢，只是不许靠分类升 B
OFFTOPIC_CATS = re.compile(r"^(cs\.RO|cs\.CV|cs\.GR|cs\.AR|cs\.ET|cs\.NI|cs\.MM|cs\.PL|cs\.DB|cs\.DC|"
                           r"eess\.|physics\.|cond-mat\.|q-bio\.|math\.|astro-ph|stat\.ME|nlin\.|quant-ph)")

STRONG_ORG = re.compile(r"organi[sz]ation(al)?|firm|hierarch|bureaucra|division of labor|"
                        r"employe|workforce|personnel|\bHR\b|governance|incentive|"
                        r"team structure|role assignment|management|decision[- ]making|"
                        r"coordinat|collaborat", re.I)
AI_HIT = re.compile(r"large language model|\bLLMs?\b|multi-?agent|generative agent|"
                    r"agent-based|synthetic population|AI agent|GPT|language model", re.I)
SIM_HIT = re.compile(r"simulat|synthetic|sandbox|digital twin|agent-based|virtual", re.I)
VALID_HIT = re.compile(r"validat|validity|fidelity|calibrat|benchmark|evaluat|ground truth|"
                       r"replicat|robustness|ablation", re.I)
NOISE = re.compile(r"robot|robot|navigation|vision-language|3D|molecul|protein|clinical|medical|"
                   r"jailbreak|backdoor|prompt injection|RTL|chip|transformer operations|"
                   r"recommendation|retrieval-augmented|time series forecasting", re.I)


def fetch(query, start=0, max_results=200, sort="submittedDate", retries=4):
    params = {"search_query": query, "start": start, "max_results": max_results,
              "sortBy": sort, "sortOrder": "descending"}
    url = API + "?" + urllib.parse.urlencode(params)
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                root = ET.fromstring(r.read())
            total = int(root.findtext("os:totalResults", "0", NS) or 0)
            return root.findall("a:entry", NS), total
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(3 * (i + 1))
    print(f"[warn] query failed: {query[:90]}… ({last})", file=sys.stderr)
    return [], 0


def parse_entry(e):
    aid = e.findtext("a:id", "", NS).strip()
    m = re.search(r"abs/([^v]+)(v\d+)?$", aid)
    arxiv_id = m.group(1) if m else aid
    cats = [c.get("term") for c in e.findall("a:category", NS)]
    primary = e.find("{arxiv:primary_category}", NS)
    return {
        "arxiv_id": arxiv_id,
        "title": " ".join((e.findtext("a:title", "", NS) or "").split()),
        "abstract": " ".join((e.findtext("a:summary", "", NS) or "").split()),
        "authors": [a.findtext("a:name", "", NS).strip() for a in e.findall("a:author", NS)],
        "affiliations": [x.text.strip() for a in e.findall("a:author", NS)
                         for x in a.findall("{http://arxiv.org/schemas/atom}affiliation") if x.text],
        "published": e.findtext("a:published", "", NS),
        "updated": e.findtext("a:updated", "", NS),
        "primary_category": primary.get("term") if primary is not None else (cats[0] if cats else ""),
        "categories": cats,
        "comment": " ".join((e.findtext("{http://arxiv.org/schemas/atom}comment", "", NS) or "").split()),
        "journal_ref": (e.findtext("{http://arxiv.org/schemas/atom}journal_ref", "", NS) or "").strip(),
        "doi": (e.findtext("{http://arxiv.org/schemas/atom}doi", "", NS) or "").strip(),
        "abs_url": f"https://arxiv.org/abs/{arxiv_id}",
        "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
    }


def score(rec, themes_hit):
    text = rec["title"] + " " + rec["abstract"]
    a, b = 0, 0
    s = 0
    if AI_HIT.search(text):
        s += 3
    if STRONG_ORG.search(text):
        s += 3
    if SIM_HIT.search(text):
        s += 2
    if rec["primary_category"] == "cs.MA":
        s += 1
    if OFFTOPIC_CATS.match(rec["primary_category"] or ""):
        s -= 4
    if NOISE.search(text):
        s -= 3
    a = s + 2 * len(themes_hit)
    b = len(VALID_HIT.findall(text))
    if a >= 9 and (STRONG_ORG.search(text) and AI_HIT.search(text)) and not OFFTOPIC_CATS.match(rec["primary_category"] or ""):
        tier = "A"
    elif a >= 6:
        tier = "B"
    elif a >= 3:
        tier = "C?"
    else:
        tier = "C"
    return tier, a, b


def score_micro(rec, themes_hit):
    """micro 模式的粗排：不奖励组织词，奖励「人 + 模拟 + 多智能体」。"""
    text = rec["title"] + " " + rec["abstract"]
    s = 2 * len(themes_hit)
    if AI_HIT.search(text):
        s += 3
    if SIM_HIT.search(text):
        s += 2
    if rec["primary_category"] in ("cs.MA", "cs.CY", "cs.CL", "cs.AI", "econ.GN", "cs.HC"):
        s += 2
    if OFFTOPIC_CATS.match(rec["primary_category"] or ""):
        s -= 4
    if NOISE.search(text):
        s -= 3
    if re.search(r"prompt engineering|fine-tuning cost|quantization|inference speed", text, re.I):
        s -= 2
    b = len(VALID_HIT.findall(text))
    if s >= 11 and AI_HIT.search(text) and not OFFTOPIC_CATS.match(rec["primary_category"] or ""):
        tier = "A"
    elif s >= 7:
        tier = "B"
    elif s >= 4:
        tier = "C?"
    else:
        tier = "C"
    return tier, s, b


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["weekly", "landscape", "micro"], default="weekly")
    ap.add_argument("--days", type=int, default=None)
    ap.add_argument("--out", required=True)
    ap.add_argument("--max-per-query", type=int, default=300)
    ap.add_argument("--until", default=None, help="窗口右端 UTC 日期 YYYY-MM-DD，默认今天")
    args = ap.parse_args()

    days = args.days if args.days is not None \
        else {"weekly": 7, "landscape": 365, "micro": 1095}[args.mode]
    end = datetime.strptime(args.until, "%Y-%m-%d").replace(tzinfo=timezone.utc) if args.until \
        else datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    win = f"submittedDate:[{start:%Y%m%d%H%M} TO {end:%Y%m%d%H%M}]"
    print(f"[window] {start:%Y-%m-%d} → {end:%Y-%m-%d} UTC  mode={args.mode}", file=sys.stderr)

    log, pool = [], {}

    def absorb(entries, source, theme=None, sort="submittedDate"):
        added = 0
        for e in entries:
            rec = parse_entry(e)
            if not rec["arxiv_id"]:
                continue
            if rec["arxiv_id"] in pool:
                pool[rec["arxiv_id"]]["sources"].append(source)
                if theme:
                    pool[rec["arxiv_id"]]["themes"].add(theme)
                continue
            pub = rec["published"][:10]
            if pub < f"{start:%Y-%m-%d}" or pub > f"{end:%Y-%m-%d}":
                continue
            rec["sources"] = [source]
            rec["themes"] = {theme} if theme else set()
            pool[rec["arxiv_id"]] = rec
            added += 1
        return added

    if args.mode == "weekly":
        plan = [("kw:" + k, f"({q}) AND {win}", None, "submittedDate") for k, q in WEEKLY_QUERIES.items()]
        plan += [("cat:" + c, f"cat:{c} AND {win}", None, "submittedDate") for c in WEEKLY_CATS]
    elif args.mode == "landscape":
        # landscape：主题词各自查（按相关度），加一条大网
        plan = [("theme:" + k, f"{q} AND {win}", k, "relevance") for k, q in THEMES.items()]
        plan += [("theme:llm_org_wide", f"({AI}) AND ({ORG}) AND {win}", "org_wide", "relevance")]
    else:
        # micro：每个 person 槽各自查，再与 AI 求交，避免把人文学科的老文献全捞进来
        plan = [("micro:" + k, f"{q} AND ({AI}) AND {win}", k, "relevance") for k, q in MICRO_THEMES.items()]

    for name, q, theme, sort in plan:
        entries, total = fetch(q, 0, args.max_per_query, sort=sort)
        n = absorb(entries, name, theme, sort)
        log.append({"query": name, "expr": q[:220], "sort": sort, "total_reported": total,
                    "fetched": len(entries), "new_in_window": n})
        print(f"[{name}] reported={total} fetched={len(entries)} new={n}", file=sys.stderr)
        time.sleep(3)

    for rec in pool.values():
        rec["themes"] = sorted(rec["themes"])
        rec["tier"], rec["score"], rec["valid_hits"] = \
            score_micro(rec, rec["themes"]) if args.mode == "micro" else score(rec, rec["themes"])

    keep = [r for r in pool.values() if r["tier"] != "C"]
    keep.sort(key=lambda r: ({"A": 0, "B": 1, "C?": 2}[r["tier"]], -r["score"], r["published"]), reverse=False)
    keep.sort(key=lambda r: ({"A": 0, "B": 1, "C?": 2}[r["tier"]], -r["score"], r["published"]))

    os.makedirs(args.out, exist_ok=True)
    with open(os.path.join(args.out, "candidates.json"), "w", encoding="utf-8") as f:
        json.dump({"mode": args.mode, "window": [f"{start:%Y-%m-%d}", f"{end:%Y-%m-%d}"],
                   "total_scanned": len(pool), "kept": len(keep), "items": keep},
                  f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "candidates.tsv"), "w", encoding="utf-8") as f:
        f.write("tier\tscore\tpublished\tarxiv_id\tprimary\tthemes\ttitle\n")
        for r in keep:
            f.write(f'{r["tier"]}\t{r["score"]}\t{r["published"][:10]}\t{r["arxiv_id"]}\t'
                    f'{r["primary_category"]}\t{",".join(r["themes"])}\t{r["title"]}\n')
    with open(os.path.join(args.out, "query_log.json"), "w", encoding="utf-8") as f:
        json.dump(log, f, ensure_ascii=False, indent=1)

    from collections import Counter
    c = Counter(r["tier"] for r in keep)
    print(f"[done] scanned={len(pool)} kept={len(keep)} " +
          " ".join(f"{k}={v}" for k, v in sorted(c.items())) + f" → {args.out}")


if __name__ == "__main__":
    main()
