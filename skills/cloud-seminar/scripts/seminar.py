#!/usr/bin/env python3
"""cloud-seminar — 云组会综合讲义的骨架、进度、体检与合成。

CLI：`seminar <子命令>`（`cs` 是短别名）。默认工作区 = seminars 目录，
当前期 = `.current`（`seminar use <slug>` 写）。
子命令：new / ls / use / status / stage / search / refs / inbox / verify / check
        pdftext / assemble / log / snap / restore / outline / read / bump
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/".nanobot/library"))


SECTIONS = [
    ("01", "concepts", "概念骨架", 0.22),
    ("02", "measurement", "测量", 0.20),
    ("03", "empirics", "定量实证与 F1 定位", 0.26),
    ("04", "ai-it", "AI 冲击下的研究点位", 0.32),
]

BANNED = ["值得注意的是", "综上所述", "由此可见", "至关重要", "pivotal", "crucial",
          "furthermore", "moreover", "notably", "———", "——"]

# 本科线判据（2026-11-20 加）：缩写免解释白名单
ABBR_WHITELIST = {"AI", "IT", "DOI", "CEO", "CFO", "CTO", "R&D", "RQ",
                  "PLS", "SEM", "ISBN", "ISSN", "URL", "PDF", "GDP", "SME",
                  "XX", "MDPI", "SPSS", "AMOS"}
ABBR_RE = re.compile(r"\b([A-Z]{2,6})\b")
BRACKET_RE = re.compile(r"[（(][^）)\n]{2,90}[）)]")

# —— 三阶段进度（2026-11-23 建，同日晚改）——
# 用户口径：1 理论核心 / 2 量表流派 / 3 最新定量实证。
# 阶段3 横跨两个文件：03 是高影响实证（要求带 PDF 页码），04 的 4.3 是近三年清单（多数没页码）。
# 04 的其余部分（行业叙事 / AI 落点 / 可做点位）属当期点位，不计入任何一轮搜索。
STAGES = [
    ("阶段1 理论核心", "01", ["01"]),
    ("阶段2 量表流派", "02", ["02"]),
    ("阶段3 最新实证", "03", ["03", "04.recent"]),
]
ANCHOR_MIN = {"01": 6, "02": 6, "03": 8, "04": 6}
# 检索留痕规则生效日（2026-11-23 立）。此日之前建的项目，search/ 为空只记
# 「历史欠账」，不追溯扣成 S1；此日之后建的项目照常按检索闸卡。
SEARCH_GATE_SINCE = "2026-11-23"
# 贯穿案例若以这些类名收尾且不长于 6 字，多半是泛指类名（「定制软件小厂」），
# 回扣计数会虚高，new 时直接拦下。
GENERIC_SUFFIX = ("公司", "厂", "平台", "企业", "机构", "商店", "店铺",
                  "软件", "工厂", "集团", "团队", "品牌")
# 去掉类名后缀后若还剩这些词，说明前缀也不是专名（「企业软件公司」「定制软件小厂」）。
GENERIC_WORDS = ("企业", "公司", "集团", "平台", "软件", "硬件", "工厂",
                 "团队", "品牌", "机构", "定制", "科技", "服务", "制造",
                 "行业", "传统", "中小", "微型", "大型", "某")
GAP_RE = re.compile(r"待核|待补|未报|未取到|待回原文|未核|再补|被拦截")
PAGE_RE = re.compile(r"(?:pp?\.\s*\d+|\bp\.\s*\d+)")
CITE_RE = re.compile(r"待核[：:]\s*([^（(）)\n]{2,240})")
KEY_RE = re.compile(r"[a-z][a-z\-]*\d{4}(?:-[a-z0-9\-]+)*")
LEDGER = "bee-knowledge/candidates/requests.json"
# 默认工作区：所有期次住这里，命令里不用再写 --workspace。
DEFAULT_WS = str(_bee_kb() / "personal-experience/that-julia-cares/seminars")
REGISTRY = "bee-knowledge/sources/registry/sources.json"
SEARCH_KEYS = ("检索库", "检索式", "命中数", "排除词")

# —— 三轮取件单（2026-11-23 建）——
# 一轮一张单，P1 没到库就不许生成该轮正文（旧项目按历史欠账豁免）。
REF_ROUNDS = [("1", "01-core", "第一轮 理论核心", "01"),
              ("2", "02-scales", "第二轮 量表流派", "02"),
              ("3", "03-empirics", "第三轮 最新实证", "03")]
REF_LINE_RE = re.compile(r"^\s*[-*]\s*\[(P[12])\]\s*(.+)$", re.M)
DOI_RE = re.compile(r"10\.\d{4,9}/\S+")
# 自动开单的行带这个尾巴，重跑 --from-refs 时据此区分「可重生成的」与「手工追加的」。
AUTO_MARK = "<!-- auto -->"
AUTO_MARK_RE = re.compile(r"\s*<!--\s*auto\s*-->\s*$")
MANUAL_HEAD = "## 手工追加（`--from-refs` 不覆盖）"


def norm_doi(s):
    """DOI 归一：去 URL 前缀与尾随标点；SICI 一类内部括号保留（否则两篇会撞成同一个键）。"""
    s = str(s).strip().replace("https://doi.org/", "").replace("http://dx.doi.org/", "")
    s = s.rstrip(".,;:，。；、")
    while s.endswith((")", "]", "）", "》")) and s.count("(") + s.count("（") < s.count(")") + s.count("）"):
        s = s[:-1].rstrip(".,;:，。；、")
    return s


def ws_dir(args):
    return Path(args.workspace).expanduser().resolve() / args.slug


def kb_root():
    return Path(__file__).resolve().parents[3]


def count_cn(text):
    """中文字符 + 英文词，去掉 markdown 标记与空白。"""
    body = re.sub(r"```.*?```", "", text, flags=re.S)
    body = re.sub(r"^#{1,6}\s*", "", body, flags=re.M)
    body = re.sub(r"\|[\s\-:|]+", "", body)
    cn = len(re.findall(r"[\u4e00-\u9fff]", body))
    en = len(re.findall(r"[A-Za-z][A-Za-z\-']*", body))
    return cn + en


def ai_tells(body):
    """去 AI 味的机器判据：装饰性加粗、not-X-but-Y、em dash。表格行不计加粗。"""
    lines = [l for l in body.splitlines() if not l.lstrip().startswith("|")]
    text = "\n".join(lines)
    bold_lines = sum(1 for l in lines if re.match(r"^\s*\*\*[^*]+\*\*\s*$", l))
    bold_inline = len(re.findall(r"\*\*[^*\n]{2,40}\*\*", text)) - bold_lines
    return {
        "bold_labels": bold_lines,
        "bold_inline": max(bold_inline, 0),
        "not_x_but_y": len(re.findall(r"不是[^。；\n]{1,30}[，,]?\s*而是", text)),
        "em_dash": text.count("—"),
    }


def readability(body):
    """本科线四条：节首导语、缩写解释、贯穿案例回扣、中文长句。"""
    blocks = re.split(r"^## +", body, flags=re.M)[1:]
    if len(blocks) < 2:
        blocks = re.split(r"^### +", body, flags=re.M)[1:]
    short_intro = []
    list_start = re.compile(r"^(?:\||>|[-*+]\s|\d+[.)]\s)")
    for b in blocks:
        ls = b.splitlines()
        title = ls[0].strip() if ls else "?"
        rest = "\n".join(ls[1:]).strip()
        first = rest.split("\n\n")[0].strip() if rest else ""
        # 开头是 **加粗小标题** 的仍然是段落，不是列表（早前把 ** 误判成 bullet）。
        cn = len(re.findall(r"[\u4e00-\u9fff]", first))
        is_list = bool(list_start.match(first)) and not first.startswith("**")
        if is_list or cn < 30:
            short_intro.append(title)

    seen, gaps = set(), []
    for m in ABBR_RE.finditer(body):
        a = m.group(1)
        if a in ABBR_WHITELIST or a in seen or re.fullmatch(r"H\d+", a):
            continue
        seen.add(a)
        window = body[max(0, m.start() - 60): m.end() + 90]
        if not BRACKET_RE.search(window):
            gaps.append(a)

    # 长句：按中文句读切，统计汉字 > 70 的句子
    plain = "\n".join(l for l in body.splitlines() if not l.lstrip().startswith("|"))
    sents = re.split(r"[。！？\n]", plain)
    long_sents = [s.strip() for s in sents
                  if len(re.findall(r"[\u4e00-\u9fff]", s)) > 70]

    return {"short_intro": short_intro, "glossary_gaps": gaps,
            "long_sentences": len(long_sents),
            "long_samples": [s[:40] + "…" for s in long_sents[:3]]}


def ledger_stats(slug):
    """欠单：按 project==slug 统计 open/closed，P1/P2 分开。账本不在就当没有。"""
    root = Path(__file__).resolve().parents[3]
    p = root / LEDGER
    if not p.exists():
        return None
    raw = json.loads(p.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else (raw.get("items") or raw.get("requests") or [])
    mine = [x for x in items if (x.get("project") or "") == slug]
    out = {"total": len(mine), "open_p1": 0, "open_p2": 0, "open_other": 0, "closed": 0, "other": 0}
    for x in mine:
        st = (x.get("status") or "open").lower()
        if st == "open":
            pr = str(x.get("priority") or "")
            out[{"1": "open_p1", "2": "open_p2"}.get(pr, "open_other")] += 1
        elif st in ("closed", "done", "verified"):
            out["closed"] += 1
        else:
            out["other"] += 1
    return out


def ledger_items(slug):
    """账本里属于本项目的单子（原样，不筛状态）。"""
    root = Path(__file__).resolve().parents[3]
    p = root / LEDGER
    if not p.exists():
        return []
    raw = json.loads(p.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else (raw.get("items") or raw.get("requests") or [])
    return [x for x in items if (x.get("project") or "") == slug]


def ledger_evidence(items):
    """按证据态分，不拿 status 一个词糊过去。
    verified = 核过且已登记；received = PDF 到手待核；open = 欠着；
    closed_no_file = 已关单但没有取件记录（不等于核销，多半是没拿到就关了）。"""
    out = {"verified": [], "received": [], "open": [], "closed_no_file": []}
    for x in items:
        st = (x.get("status") or "open").lower()
        key = x.get("cite_key") or x.get("id")
        has_file = bool((x.get("got") or {}).get("path"))
        if st == "verified":
            out["verified"].append(key)
        elif st == "received":
            out["received"].append(key)
        elif st == "open":
            out["open"].append(key)
        else:
            out["verified" if has_file else "closed_no_file"].append(key)
    return out


def key_state_map(items):
    ev = ledger_evidence(items)
    m = {}
    for k in ev["verified"]:
        m[k] = "已核"
    for k in ev["received"]:
        m[k] = "到手待核"
    for k in ev["open"]:
        m[k] = "欠着"
    for k in ev["closed_no_file"]:
        m[k] = "关单未取件"
    return m


def match_key(k, kmap):
    """正文 cite-key 与账本 cite-key 常不同名（如 shane2000-venkataraman-promise vs
    shane2000-promise-entrepreneurship），先精确匹配，再回退到「作者+年份」前缀。"""
    if k in kmap:
        return kmap[k]
    head = (re.match(r"^[a-z][a-z\-]*\d{4}", k) or re.match(r"[a-z][a-z\-]*\d{4}", k))
    head = head.group(0) if head else k
    for kk, v in kmap.items():
        if kk.startswith(head):
            return v + "（同名族）"
    return None


def pending_keys(text):
    """正文里（待核：a；b）形式的 cite-key，去重保序。"""
    out = []
    for m in CITE_RE.finditer(text):
        for k in KEY_RE.findall(m.group(1)):
            if k not in out:
                out.append(k)
    return out


def section_text(text, num):
    """取某个二级节（如 4.3）的正文，到下一个二级标题为止。"""
    m = re.search(r"^##\s*" + re.escape(num) + r"[^\n]*\n(.*?)(?=^##\s|\Z)", text,
                  flags=re.S | re.M)
    return m.group(1) if m else ""


ITEM_RE = re.compile(r"^\s*(?:#{2,4}\s*\d+[.、]|\d+[.、]|第[一二三四五六七八九十]+[篇条])\s*(.+)$",
                     flags=re.M)
MARK_RE = re.compile(r"^\s*(?:#{2,4}\s*\d+[.、]|\d+[.、]|第[一二三四五六七八九十]+[篇条])\s*",
                     flags=re.M)
YEAR_RE = re.compile(r"\b(20\d\d)\b")
# 只数「讲文献的那一节」，不问点位 / 现场描述节：标题得带上这几个词。
SCOPE_RE = re.compile(r"近三年|近 3 年|近五年|十篇|这十条|已有研究|文献")


def recent_items_04(text, since):
    """04 里的近三年文献条目——不要求挂在 ## 4.3 下、也不要求写「第 X 篇」。
    五形态都算：### 1.、1.、第X篇、第X条、无编号的正文段（数（年））。
    返回 (条数, 命中节, 带页码条数)。判据是「这一条里出现了 >= since 的年份」。"""
    heads = [(m.start(), m.group(0).strip("# "))
             for m in re.finditer(r"^##(?!#)[^\n]*$", text, flags=re.M)]
    bounds = []
    for i, (pos, title) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(text)
        bounds.append((title[:14], text[pos:end]))
    total, anchored, where = 0, 0, []
    for head, b in bounds:
        if not SCOPE_RE.search(head):
            continue
        cnt = 0
        marks = [m.start() for m in MARK_RE.finditer(b)]
        chunks = ([b[marks[i]:marks[i + 1]] for i in range(len(marks) - 1)]
                  + [b[marks[-1]:]]) if marks else [b]
        if marks:
            for ch in chunks:
                ys = [int(y) for y in YEAR_RE.findall(ch)]
                if any(y >= since for y in ys):
                    cnt += 1
                    if PAGE_RE.search(ch):
                        anchored += 1
        else:
            # 正文段形式：每出现一个（年）算一条，排除开头的「下面十篇」声明句
            for ln in b.splitlines():
                if any(int(y) >= since for y in re.findall(r"[（(](20\d\d)[)）]", ln)):
                    cnt += 1
                    if PAGE_RE.search(ln):
                        anchored += 1
        if cnt:
            total += cnt
            where.append(f"{head}({cnt})")
    return total, where, anchored


def case_is_generic(case):
    """贯穿案例是不是泛指类名：去掉类名后缀后，剩下的是空、单字或又一个通用词。
    云枢软件 / 越信软件 这类（前缀是专名）不算；定制软件小厂 / 企业软件公司 / 软件公司 算。"""
    if not case or len(case) > 8:
        return False
    for suf in GENERIC_SUFFIX:
        if case.endswith(suf):
            stem = case[: -len(suf)]
            return len(stem) < 2 or any(w in stem for w in GENERIC_WORDS)
    return False


def search_log_state(d, s):
    """检索记录：缺 / 空模板 / 齐。四栏都要有内容，括号占位不算。"""
    p = d / "search" / f"{s['id']}-{s['slug']}.md"
    if not p.exists():
        return "缺", p
    t = p.read_text(encoding="utf-8")
    filled = 0
    for k in SEARCH_KEYS:
        m = re.search(r"^.*" + k + r".*[：:][ \t]*(.*)$", t, flags=re.M)
        if not m:
            continue
        v = m.group(1).strip()
        if v and not v.startswith(("（", "(", "待")):
            filled += 1
    return ("齐" if filled == len(SEARCH_KEYS) else f"空模板{filled}/{len(SEARCH_KEYS)}"), p


def registry_index():
    """主库索引：cite-key 与 DOI 各一张表。注册表不在就当全空。"""
    p = kb_root() / REGISTRY
    if not p.exists():
        return {}, {}
    raw = json.loads(p.read_text(encoding="utf-8"))
    items = raw if isinstance(raw, list) else (raw.get("sources") or raw.get("items") or [])
    by_key, by_doi = {}, {}
    for x in items:
        k = x.get("cite_key")
        if k:
            by_key[k.lower()] = x
        cit = x.get("citation")
        full = cit.get("full", "") if isinstance(cit, dict) else str(cit or "")
        dois = {norm_doi(d) for d in DOI_RE.findall(full)}
        if x.get("doi"):
            dois.add(norm_doi(x["doi"]))
        for d in dois:
            by_doi[d.lower()] = x
    return by_key, by_doi


def ref_ident(e):
    """一条条目的身份：DOI 优先，其次 cite-key，最后题录前 60 字。用于去重与合并。"""
    dos = {norm_doi(d).lower().rstrip(".") for d in (e.get("dois") or [])}
    if e.get("doi"):
        dos.add(norm_doi(e["doi"]).lower().rstrip("."))
    dos.discard("")
    if dos:
        return "doi:" + sorted(dos)[0]
    if e.get("key"):
        return "key:" + e["key"].lower()
    txt = e.get("citation") or e.get("text") or ""
    return "cit:" + re.sub(r"\s+", " ", txt).strip()[:60].lower()


def split_entry(s, pr_default="P1"):
    """一行取件单 → {pr, key, cite, use}。带 `- [P1]` 前缀与裸题录两种写法都收。"""
    s = s.strip()
    pr = pr_default
    m = REF_LINE_RE.match(s)
    if m:
        pr, s = m.group(1), m.group(2).strip()
    segs = [x.strip() for x in re.split(r"[｜|]", s)]
    if segs and segs[0] and KEY_RE.fullmatch(segs[0]):
        key, cite, use = segs[0], (segs[1] if len(segs) > 1 else ""), "｜".join(segs[2:])
    else:
        key, cite, use = "", segs[0] if segs else "", "｜".join(segs[1:])
    return {"pr": pr, "key": key, "cite": cite.strip(),
            "use": use.strip() or "待填",
            "dois": [norm_doi(x) for x in DOI_RE.findall(cite)]}


def entry_line(e):
    """拼回一行：`- [P1] key ｜ citation ｜ use`。"""
    head = f"{e['key']} \uFF5C " if e["key"] else ""
    return f"- [{e['pr']}] {head}{e['cite']} \uFF5C {e['use']}"


def parse_refs(p):
    """读一张取件单：每行 `- [P1] cite-key ｜ full citation ｜ 填哪一句`。

    `auto` 标记这行是不是 `--from-refs` 自动开的（可重生成）；`raw` 保留原行，
    重跑时手工追加的行按原文照放。
    """
    out = []
    for m in REF_LINE_RE.finditer(p.read_text(encoding="utf-8")):
        raw = m.group(0).strip()
        pr, rest = m.group(1), AUTO_MARK_RE.sub("", m.group(2)).strip()
        segs = [s.strip() for s in re.split(r"[｜|]", rest)]
        if segs and segs[0] and KEY_RE.fullmatch(segs[0]):
            key, rest_segs = segs[0], segs[1:]
        else:
            key, rest_segs = "", [s for s in segs if s]
        cite = rest_segs[0] if rest_segs else rest
        use = "｜".join(rest_segs[1:]) if len(rest_segs) > 1 else ""
        dois = [norm_doi(d) for d in DOI_RE.findall(rest)]
        out.append({"pr": pr, "key": key, "citation": cite, "use": use, "dois": dois,
                    "raw": auto_mark_strip(raw), "auto": bool(AUTO_MARK_RE.search(m.group(0)))})
    return out


def auto_mark_strip(s):
    return AUTO_MARK_RE.sub("", s).rstrip()


def ref_status(e, by_key, by_doi, kmap):
    """到库 = registry 命中（cite-key 或 DOI）；到手 = 账本记为已核/到手待核；缺 = 都没有。"""
    key = (e.get("key") or "").lower()
    if key and key in by_key:
        return "到库"
    for d in e.get("dois") or []:
        if d.lower().rstrip(".") in by_doi:
            return "到库"
    if e.get("key"):
        v = match_key(e["key"], kmap)
        if v and v.startswith(("已核", "到手待核")):
            return "到手"
    for d in e.get("dois") or []:
        for kk, st in kmap.items():
            if d.lower() in kk.lower():
                return "到手"
    return "缺"


def ref_gate(d, strict=False):
    """三轮取件单的闸：P1 全部有落点才开。strict 只认主库。"""
    by_key, by_doi = registry_index()
    kmap = key_state_map(ledger_items(d.name))
    out = []
    for num, fname, label, sid in REF_ROUNDS:
        p = d / "refs" / f"{fname}.md"
        rec = {"round": num, "label": label, "file": f"refs/{fname}.md", "sid": sid,
               "exists": p.exists(), "p1": 0, "in_lib": 0, "have": 0,
               "missing": [], "open": False}
        if p.exists():
            p1 = [e for e in parse_refs(p) if e["pr"] == "P1"]
            rec["p1"] = len(p1)
            for e in p1:
                s = ref_status(e, by_key, by_doi, kmap)
                if s == "到库":
                    rec["in_lib"] += 1
                    rec["have"] += 1
                elif s == "到手":
                    rec["have"] += 1
                else:
                    rec["missing"].append(e.get("key") or e["citation"][:32])
            rec["open"] = bool(p1) and not rec["missing"]
            if strict:
                rec["open"] = bool(p1) and rec["in_lib"] == len(p1)
        out.append(rec)
    return out


BIB_RE = re.compile(r"^(\d+)\.\s+(.+?)(?=\n\d+\.\s|\n#{1,6}\s|\Z)", re.S | re.M)
YEAR_PAREN_RE = re.compile(r"\((\d{4})[a-z]?\)")
SURNAME_RE = re.compile(r"^([A-Z\u00c0-\u00d6\u00d8-\u00de][A-Za-z\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u00ff\u2019'\-]+)")
# 「无 DOI」可接受的前提：同一条里给了替代标识（URL / ISBN / 出版社）。
ALT_ID_RE = re.compile(r"https?://(?!doi\.org)|ISBN|Press|Publishing|Springer|Wiley|Sage"
                       r"|Routledge|Emerald|Elsevier|Pearson|McGraw")
SEC_FILE = {s[0]: f"{s[0]}-{s[1]}.md" for s in SECTIONS}
ROUND_FILES = {"1": ["01"], "2": ["02"], "3": ["03", "04"]}


def biblio_entries(d):
    """99-references.md → [{n, text, doi, year, surname}]；跨行条目合回一行。"""
    p = d / "99-references.md"
    if not p.exists():
        return []
    out = []
    for m in BIB_RE.finditer(p.read_text(encoding="utf-8")):
        body = " ".join(m.group(2).split())
        if len(body) < 25:
            continue
        y = YEAR_PAREN_RE.search(body)
        s = SURNAME_RE.match(body)
        dois = DOI_RE.findall(body)
        out.append({"n": int(m.group(1)), "text": body,
                    "year": y.group(1) if y else "",
                    "surname": s.group(1) if s else "",
                    "doi": norm_doi(dois[0]) if dois else ""})
    return out


def mention_spots(text, surname, year):
    """正文里这条文献出现的位置：年份前后 90 字内出现该姓氏算一次，带所在小节标题。"""
    if not surname or not year:
        return []
    heads = [(m.start(), m.group(1).strip())
             for m in re.finditer(r"^##(?!#)\s*(.+)$", text, flags=re.M)]
    out = []
    for m in re.finditer(year, text):
        if surname not in text[max(0, m.start() - 90):m.end() + 90]:
            continue
        title = ""
        for pos, t in heads:
            if pos <= m.start():
                title = t
        out.append((m.start(), title))
    return out


def registry_authoryear():
    """registry 的 (首作者姓, 年份) → cite-key，给无 DOI 的书 / 会议文对照用。"""
    by_key, _ = registry_index()
    idx = {}
    for k, x in by_key.items():
        cit = x.get("citation")
        full = cit.get("full", "") if isinstance(cit, dict) else str(cit or "")
        s, y = SURNAME_RE.match(full.strip()), YEAR_PAREN_RE.search(full)
        if s and y:
            idx.setdefault((s.group(1).lower(), y.group(1)), k)
    return idx


def norm_pages(s):
    return re.sub(r"\s*[–—\-]\s*", "-", str(s).strip())


def registry_year_pages():
    """(年份, 页) → [cite-key]：中文题录与英译题名对不上时，用刊期页兑回来。"""
    by_key, _ = registry_index()
    idx = {}
    for k, x in by_key.items():
        cit = x.get("citation")
        if not isinstance(cit, dict):
            continue
        y = YEAR_PAREN_RE.search(cit.get("full", ""))
        pg = norm_pages(cit.get("pages", ""))
        if y and pg:
            idx.setdefault((y.group(1), pg), []).append(k)
    return idx


def entry_pages(text):
    pairs = re.findall(r"(\d+)\s*[–—\-]\s*(\d+)", text)
    return f"{pairs[-1][0]}-{pairs[-1][1]}" if pairs else ""


def filename_key(p):
    """文件名里的「姓+年」（shane2000-… / Shane_2000.pdf 都认）。核不到返回 None。"""
    m = re.search(r"([A-Za-z][A-Za-z'\-]{2,})[ _\-]?((?:19|20)\d{2})", Path(p).name)
    return (m.group(1).lower(), m.group(2)) if m else None


def library_files():
    """(姓, 年) → [文件路径]：pdfs/ 与 inbox/external 两边都扫，判「到手但未升库」并给出文件。"""
    out = {}
    base = kb_root() / "bee-knowledge" / "sources"
    for root in (base / "pdfs", base / "inbox" / "external"):
        if not root.exists():
            continue
        for p in sorted(root.rglob("*.pdf")):
            k = filename_key(p)
            if k:
                out.setdefault(k, []).append(p)
    return out


def library_file_keys():
    """只要键，不要路径。"""
    return set(library_files())


def refs_auto_header(fname, label):
    return (
        f"# {fname} · {label} · 取件清单\n\n"
        f"更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        "口径（自动开单）：`[P1]` 正文已引、库里与 inbox 都没有 → 要取；"
        "`[P2]` 正文已引、到库或到手 → 不用取（到手未升库的写读数仍须核页码）。\n"
        "归轮：按 99-references × 正文引用位置（引用最多那一轮；持平取较早一轮）。\n"
        "格式：`- [P1] cite-key ｜ full citation ｜ 填哪一句 ｜ 库内状态`\n\n"
        "## 条目\n"
    )


def fill_refs(d):
    """从 99-references 与正文引用位置生成三张取件单。返回各轮条数与未引条数。"""
    entries = biblio_entries(d)
    by_key, by_doi = registry_index()
    ay = registry_authoryear()
    yp = registry_year_pages()
    files = library_file_keys()
    buckets = {r[0]: [] for r in REF_ROUNDS}
    uncited = []
    for e in entries:
        per = {}
        for num, _f, _l, _s in REF_ROUNDS:
            cnt, spots = 0, []
            for fid in ROUND_FILES[num]:
                p = d / SEC_FILE[fid]
                if not p.exists():
                    continue
                got = mention_spots(p.read_text(encoding="utf-8"), e["surname"], e["year"])
                cnt += len(got)
                spots += [(fid, t) for _, t in got]
            per[num] = (cnt, spots)
        num, (cnt, spots) = max(per.items(), key=lambda kv: (kv[1][0], -int(kv[0])))
        if cnt == 0:
            uncited.append(e)
            continue
        item = by_doi.get(e["doi"].lower()) if e["doi"] else None
        key = (item or {}).get("cite_key", "") if item else ""
        if not key:
            key = ay.get((e["surname"].lower(), e["year"]), "")
        if not key:
            cand = yp.get((e["year"], entry_pages(e["text"])), [])
            key = cand[0] if len(cand) == 1 else ""
        status = "到库" if (item or key) else "缺"
        if not (item or key) and (e["surname"].lower(), e["year"]) in files:
            status = "到手"
        fid, title = spots[0]
        usage = f"{fid} §{title[:14]}（引 {cnt} 次）" if title else f"{fid}（引 {cnt} 次）"
        buckets[num].append({**e, "key": key, "status": status, "usage": usage,
                             "pr": "P2" if status != "缺" else "P1", "cnt": cnt})
    for num, _f, _l, _s in REF_ROUNDS:
        rows = sorted(buckets[num], key=lambda x: (x["pr"], -x["cnt"], x["text"]))
        p = d / "refs" / f"{REF_ROUNDS[int(num) - 1][1]}.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        # 手工追加的行（`--add` 加的、或手写补上去的）重跑时一律保留：自动那一遍只重生成
        # 带 `<!-- auto -->` 标记的行，同一条文献手工版优先（判重按 DOI → cite-key → 前 60 字）。
        # 无标记的旧行：题录与某条自动行完全一致就当成旧版开单、按新规则重出（不重复列）。
        old = parse_refs(p) if p.exists() else []
        auto_by_id = {ref_ident(x): x for x in rows}
        manual = []
        for e in old:
            if e["auto"]:
                continue
            hit = auto_by_id.get(ref_ident(e))
            same = hit is not None and re.sub(r"\s+", "", e["citation"]) == re.sub(r"\s+", "", hit["text"])
            if not same:
                manual.append(e)
        manual_ids = {ref_ident(e) for e in manual}
        body = refs_auto_header(REF_ROUNDS[int(num) - 1][1], REF_ROUNDS[int(num) - 1][2])
        written = 0
        for x in rows:
            if ref_ident(x) in manual_ids:
                continue
            head = f"{x['key']} \uFF5C " if x["key"] else ""
            body += (f"- [{x['pr']}] {head}{x['text']} \uFF5C {x['usage']} \uFF5C {x['status']} "
                     f"{AUTO_MARK}\n")
            written += 1
        if not rows and not manual:
            body += "（本轮暂无条目）\n"
        elif written == 0:
            body += "（自动条目均已在手工追加里，不重复列）\n"
        if manual:
            body += "\n" + MANUAL_HEAD + "\n\n" + "\n".join(e["raw"] for e in manual) + "\n"
        strip = lambda s: re.sub(r"^更新时间：.*$", "", s, flags=re.M)
        if p.exists() and strip(p.read_text(encoding="utf-8")) == strip(body):
            continue          # 内容没变就不重写、不重复记日志
        p.write_text(body, encoding="utf-8")
        logline(d, f"change \uFF5C refs/{p.name} 从 99-references 自动开单 {written} 条"
                    f"（P1 {sum(1 for x in rows if x['pr'] == 'P1' and ref_ident(x) not in manual_ids)}）"
                    + (f"，保留手工 {len(manual)} 条" if manual else ""))
    return {num: len(v) for num, v in buckets.items()}, uncited


def refs_template(num, fname, label):
    return (
        f"# {fname} · {label} · 取件清单\n\n"
        f"更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        "口径：一行一篇。`[P1]` 没它写不了这一轮；`[P2]` 只是更 solid。"
        "P1 必须先进主库（或至少到手），否则该轮正文不许往下写。\n"
        "格式：`- [P1] cite-key ｜ full citation（带 DOI） ｜ 填哪一句`\n\n"
        "<!-- 例：- [P1] shane2000 ｜ Shane, S., & Venkataraman, S. (2000). The promise of "
        "entrepreneurship as a field of research. Academy of Management Review, 25(1), 217–226. "
        "doi:10.5465/amr.2000.2791611 ｜ 1.2 定义句 -->\n\n"
        "## 条目\n\n"
    )


def add_manual(d, folder, a):
    """手工往某轮取件单追加条目：已在三张单里（任一轮）的不重复加。返回退出码。"""
    if a.stage in ("", "all"):
        sys.exit("--add 要指定轮次：--stage 1 / 2 / 3")
    num = a.stage.lstrip("0")
    tgt = next((r for r in REF_ROUNDS if r[0] == num), None)
    if not tgt:
        sys.exit(f"没有第 {a.stage} 轮；可用：1 / 2 / 3")
    lines = []
    if getattr(a, "cite", ""):
        lines.append(a.cite)
    src = getattr(a, "from_txt", "")
    if src:
        sp = Path(src).expanduser()
        if not sp.exists():
            sys.exit(f"文件不存在：{sp}")
        lines += [l for l in sp.read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.lstrip().startswith("#")]
    if not lines:
        sys.exit('--add 需要 --cite "<full citation>" 或 --from-txt <一行一篇的文件>')
    seen = {}
    for _n, fname, _l, _s in REF_ROUNDS:
        p = folder / f"{fname}.md"
        if p.exists():
            for e in parse_refs(p):
                seen.setdefault(ref_ident(e), fname)
    p = folder / f"{tgt[1]}.md"
    if not p.exists():
        p.write_text(refs_template(tgt[0], tgt[1], tgt[2]), encoding="utf-8")
    added, dup = [], []
    for ln in lines:
        e = split_entry(ln, pr_default=(getattr(a, "pr", "") or "P1").upper())
        if getattr(a, "key", ""):
            e["key"] = a.key.strip()
        if getattr(a, "use", ""):
            e["use"] = a.use.strip()
        if not e["cite"]:
            sys.exit(f"这一行没有题录：{ln.strip()[:60]}")
        if not e["key"] and not e["dois"]:
            sys.exit(f"既没 cite-key 也没 DOI，核不了身份：{e['cite'][:60]}")
        ident = ref_ident(e)
        if ident in seen:
            dup.append((e["cite"][:50], seen[ident]))
            continue
        seen[ident] = tgt[1]
        added.append(e)
    if added:
        body = p.read_text(encoding="utf-8")
        if MANUAL_HEAD.split("（")[0] not in body:
            body = body.rstrip() + "\n\n" + MANUAL_HEAD + "\n"
        body = body.rstrip() + "\n" + "\n".join(entry_line(e) for e in added) + "\n"
        p.write_text(body, encoding="utf-8")
        logline(d, f"add \uFF5C refs/{p.name} 手工追加 {len(added)} 条"
                    f"（{'、'.join(e['key'] or e['cite'][:24] for e in added[:4])}）")
    print(f"== 追加到 refs/{p.name} ==")
    print(f"  新增 {len(added)} 条，已存在跳过 {len(dup)} 条")
    for c, where in dup:
        print(f"    跳过（已在 {where}）：{c}")
    for e in added:
        print(f"    + [{e['pr']}] {e['key'] or '(按 DOI)'} ｜ {e['cite'][:60]}")
    return 0


def cmd_refs(a):
    """三轮取件单：建模板、手工追加、看闸、导纯文本（一行一篇，直接发出去取件）。"""
    d = ws_dir(a)
    load_state(d)
    folder = d / "refs"
    folder.mkdir(parents=True, exist_ok=True)
    want = [r for r in REF_ROUNDS
            if a.stage in ("", "all") or a.stage.lstrip("0") == r[0]]
    if not want:
        sys.exit(f"没有第 {a.stage} 轮；可用：1 / 2 / 3 / all")
    if getattr(a, "add", False):
        return add_manual(d, folder, a)
    if getattr(a, "all_p1", False):
        rows, seen, seen_dup = [], set(), 0
        for d in sorted(p for p in ws_dir(a).parent.iterdir() if (p / "refs").is_dir()):
            for fname in ("01-core.md", "02-scales.md", "03-empirics.md"):
                p = d / "refs" / fname
                if not p.exists():
                    continue
                for e in parse_refs(p):
                    if e["pr"] != "P1":
                        continue
                    tag = re.search(r"10\.\d{4,9}/\S+", e["citation"])
                    k = norm_doi(tag.group(0)).lower() if tag else e["citation"][:60].lower()
                    if k in seen:
                        seen_dup += 1
                        continue
                    seen.add(k)
                    rows.append((d.name, e["citation"]))
        out = ws_dir(a).parent / f"_refs_all_P1_{datetime.now():%Y-%m-%d}.txt"
        lines = [f"# 全部期次 P1 待取件 · 生成 {datetime.now():%Y-%m-%d %H:%M} ｜ 共 {len(rows)} 篇"
                 f"（跨期重复 {seen_dup} 条已合并；来源 specs: refs/*.md，可重生成）", ""]
        last = None
        for name, cite in rows:
            if name != last:
                lines.append(f"\n## {name}")
                last = name
            lines.append(f"- {cite}")
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"写出 {out}：{len(rows)} 篇 P1（合并跨期重复 {seen_dup} 条）")
        return 0
    if getattr(a, "from_refs", False):
        counts, uncited = fill_refs(d)
        print("== 自动开单（按正文引用位置归轮）==")
        for num, fname, label, _sid in REF_ROUNDS:
            p = folder / f"{fname}.md"
            rows = parse_refs(p) if p.exists() else []
            p1 = sum(1 for e in rows if e["pr"] == "P1")
            print(f"  第{num}轮 {fname}: {len(rows)} 条（P1 {p1} 要取 / P2 {len(rows) - p1} 已到库或到手）")
        if uncited:
            print(f"  99-references 里 {len(uncited)} 条正文没引（要么补引，要么删）：")
            for e in uncited[:8]:
                print(f"    - {e['text'][:70]}")
        return 0
    for num, fname, label, _sid in want:
        p = folder / f"{fname}.md"
        if not p.exists():
            p.write_text(refs_template(num, fname, label), encoding="utf-8")
            logline(d, f"add ｜ 补 refs/{p.name} 空模板")
    if a.show:
        for num, fname, _label, _sid in want:
            p = folder / f"{fname}.md"
            print(p.read_text(encoding="utf-8"))
        return 0
    if a.text:
        total = 0
        for num, fname, _label, _sid in want:
            for e in parse_refs(folder / f"{fname}.md"):
                line = f"[{e['pr']}] {e['citation']}".strip()
                print(line)
                total += 1
        if not total:
            print("（三轮都还是空模板：先填条目再导）")
        return 0
    gates = {g["round"]: g for g in ref_gate(d, strict=a.strict)}
    print("== 三轮取件单 ==")
    for num, fname, label, _sid in want:
        g = gates[num]
        if not g["p1"]:
            state = "未开单（0 条 P1）"
        elif g["open"]:
            state = "闸开"
        else:
            state = f"闸关，缺 {len(g['missing'])}：{'、'.join(short_ref(m) for m in g['missing'][:4])}"
        print(f"  第{num}轮 {fname}: P1 {g['p1']} 条，到库 {g['in_lib']}，到手 {g['have']} → {state}")
    print("  strict 口径：P1 必须全部在 registry（主库），到手但未升库不算开闸")
    return 0


def next_action(p, slog, pk, mins, prose=0):
    if slog != "齐":
        return f"补检索记录：search --stage {p['id']}"
    if pk:
        return f"先处理 {len(pk)} 条待核（取回 / 核页码 / 降为 B 档只写机制）"
    if prose:
        return f"补 {prose} 处缺口（原文未取 / 待补块）"
    if p["anchors"] < mins:
        return f"回原文补页码（{p['anchors']}/{mins}）"
    if p["pct"] < 90:
        return f"补字数（现 {p['pct']:.0f}%）"
    return "无"


def parse_outline(text):
    """把一段正文按 `##` 拆成节，`###` 记为子节。行号 1-based，end 含末行。"""
    lines = text.splitlines()
    out, cur = [], None
    for i, line in enumerate(lines, 1):
        m = re.match(r"^(#{2,3})\s+(.+?)\s*$", line)
        if m:
            lvl, title = len(m.group(1)), m.group(2)
            num, rest = "", title
            mm = re.match(r"^(\d+(?:\.\d+)*)[.、]?\s+(.*)$", title)
            if mm:
                num, rest = mm.group(1), mm.group(2)
            if lvl == 2:
                if cur:
                    cur["end"] = i - 1
                    out.append(cur)
                cur = {"num": num, "title": rest, "level": 2, "start": i,
                       "end": len(lines), "subs": []}
            elif cur is not None:
                cur["subs"].append({"num": num, "title": rest, "level": 3, "start": i})
        elif cur is not None and not line.strip():
            continue
    if cur:
        out.append(cur)
    for s in out:
        s["words"] = count_cn("\n".join(lines[s["start"] - 1: s["end"]]))
    return out


def pick_section(st, sid):
    sid = str(sid).strip().zfill(2)
    for s in st["sections"]:
        if s["id"] == sid:
            return s
    sys.exit(f"没有第 {sid} 段；可选 {', '.join(s['id'] for s in st['sections'])}")


def chapter_meta(st, sid):
    return st.setdefault("chapters", {}).get(str(sid).zfill(2), {})


def section_probe(d, s):
    """单段的证据面：字数、页码锚、缺口标记、检索记录。"""
    t = (d / s["file"]).read_text(encoding="utf-8")
    n = count_cn(t)
    pct = n / s["target"] * 100 if s["target"] else 0
    gaps = [l.strip() for l in t.splitlines() if GAP_RE.search(l)]
    log = d / "search" / f"{s['id']}-{s['slug']}.md"
    return {"id": s["id"], "slug": s["slug"], "file": s["file"], "title": s["title"],
            "words": n, "target": s["target"], "pct": pct,
            "anchors": len(PAGE_RE.findall(t)),
            "headings": len(re.findall(r"^#{2,3} ", t, flags=re.M)),
            "gaps": len(gaps), "gap_samples": gaps[:3],
            "search_log": log.exists()}


def write_state(p):
    """段级写作状态（只描述写到哪，不冒充项目 S 档）。"""
    if p["pct"] < 40:
        return "空"
    if p["pct"] < 90:
        return "起草中"
    return "写满" if p["gaps"] == 0 else "写满·留缺口"


def load_state(d):
    p = d / "state.json"
    if not p.exists():
        sys.exit(f"no state.json in {d}; run: new --slug {d.name}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_state(d, st):
    (d / "state.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")


# ---------- 变更记录：正本一份就地改，回滚靠 history/ 快照 ----------
CHANGELOG = "CHANGELOG.md"
HISTORY = "history"


def logline(d, text):
    """往 CHANGELOG.md 追加一行：时间 ｜ 动作 ｜ 说明。

    正本永远只有一份、就地改；回滚靠 snap / restore 打在 history/ 里的快照。
    日志记事实（改了什么、删了什么），快照记内容（能整份退回去）。
    """
    p = d / CHANGELOG
    if not p.exists():
        p.write_text(
            "# 变更记录\n\n"
            "只记事实：改了什么、删了什么。正本就一份、就地改，"
            "要退回去用 `snap` 存一份快照、`restore` 退回来。\n\n", encoding="utf-8")
    with p.open("a", encoding="utf-8") as f:
        f.write(f"- {datetime.now().strftime('%Y-%m-%d %H:%M')} ｜ {text}\n")


def _snap_files(d, only=""):
    """正本范围内要进快照的文件：顶层 md/json + refs/ + search/，跳过 history/ 与 docx。

    only 给段号时只收那一段的正本 md（如 03 → 03-empirics.md），用于单章回滚。
    """
    out = [p for p in d.iterdir() if p.is_file() and p.suffix in (".md", ".json")]
    for sub in ("refs", "search"):
        folder = d / sub
        if folder.is_dir():
            out += [p for p in folder.rglob("*") if p.is_file()]
    if only:
        pre = f"{str(only).strip().zfill(2)}-"
        out = [p for p in out if p.name.startswith(pre)]
    return out


def _do_snap(d, label="", note="", only=""):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tag = f"-{label.strip().replace(' ', '_')}" if label else ""
    if only:
        tag = f"{tag}-sec{str(only).strip().zfill(2)}"
    dest = d / HISTORY / f"{stamp}{tag}"
    dest.mkdir(parents=True, exist_ok=False)
    files = _snap_files(d, only)
    for f in files:
        rel = f.relative_to(d)
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        (dest / rel).write_bytes(f.read_bytes())
    meta = {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "label": label, "note": note,
            "files": [str(f.relative_to(d)) for f in files]}
    if only:
        sid = str(only).strip().zfill(2)
        sp = d / "state.json"
        if sp.exists():
            meta["chapter"] = json.loads(sp.read_text(encoding="utf-8")).get("chapters", {}).get(sid)
    (dest / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest, len(files)


def cmd_snap(a):
    d = ws_dir(a)
    if not d.exists():
        sys.exit(f"{d} 不存在；先 new 或核对 --slug / --workspace")
    dest, n = _do_snap(d, a.label, a.note, getattr(a, "section", ""))
    where = f" ｜ 只第 {str(a.section).zfill(2)} 段" if getattr(a, "section", "") else ""
    logline(d, f"snap ｜ {dest.name}（{n} 个文件）{where}" + (f" ｜ {a.label}" if a.label else ""))
    print(f"已存快照 {dest.name}（{n} 个文件）")
    print(f"  回滚：seminar.py restore --slug {d.name} --workspace {d.parent} --to {dest.name}")
    return 0


def cmd_restore(a):
    d = ws_dir(a)
    if not d.exists():
        sys.exit(f"{d} 不存在；先 new 或核对 --slug / --workspace")
    hist = d / HISTORY
    snaps = sorted([p for p in hist.iterdir() if p.is_dir()], reverse=True) if hist.is_dir() else []
    if a.list or not a.to:
        if not snaps:
            print("没有快照；先 snap 存一份")
            return 0 if a.list else 1
        print(f"快照 {len(snaps)} 份（新 → 旧）：")
        for p in snaps:
            meta = {}
            mp = p / "meta.json"
            if mp.exists():
                try:
                    meta = json.loads(mp.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    meta = {}
            print(f"  {p.name:<28} {meta.get('at', '?')}  {len(meta.get('files') or [])} 文件  {meta.get('label', '')}")
        if not a.to:
            print("\n退回某一份：--to <快照名>")
            return 0 if a.list else 1
        return 0
    target = hist / a.to
    if not target.is_dir():
        sys.exit(f"找不到快照 {a.to}；用 --list 看有哪些")
    # 退之前先把当前状态也存一份，回滚本身也能反悔
    safety = hist / f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-pre-restore"
    safety.mkdir(parents=True, exist_ok=False)
    cur = _snap_files(d)
    for f in cur:
        rel = f.relative_to(d)
        (safety / rel).parent.mkdir(parents=True, exist_ok=True)
        (safety / rel).write_bytes(f.read_bytes())
    (safety / "meta.json").write_text(json.dumps(
        {"at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
         "label": f"auto before restore {target.name}", "note": "",
         "files": [str(f.relative_to(d)) for f in cur]}, ensure_ascii=False, indent=2), encoding="utf-8")
    meta = json.loads((target / "meta.json").read_text(encoding="utf-8")) if (target / "meta.json").exists() else {}
    files = meta.get("files") or [str(p.relative_to(target)) for p in target.rglob("*") if p.is_file() and p.name != "meta.json"]
    only = getattr(a, "section", "")
    if only:
        pre = f"{str(only).strip().zfill(2)}-"
        files = [f for f in files if Path(f).name.startswith(pre)]
        if not files:
            sys.exit(f"快照 {a.to} 里没有第 {str(only).zfill(2)} 段的文件；用 --list 看有哪些")
    restored = 0
    for rel in files:
        src = target / rel
        if not src.exists():
            print(f"  ! 快照缺文件，跳过：{rel}")
            continue
        dst = d / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(src.read_bytes())
        restored += 1
    if only and meta.get("chapter"):
        st = load_state(d)
        st.setdefault("chapters", {})[str(only).zfill(2)] = meta["chapter"]
        save_state(d, st)
    logline(d, f"restore ｜ 回到 {target.name}（恢复 {restored} 个文件；退前状态已存 {safety.name}）")
    print(f"已回到 {target.name}：恢复 {restored} 个文件")
    print(f"  反悔：restore --slug {d.name} --workspace {d.parent} --to {safety.name}")
    return 0


def cmd_outline(a):
    """列章节：每段一行 + 每节一行（节号 / 标题 / 行区间 / 字数），带该段版本号。"""
    d = ws_dir(a)
    st = load_state(d)
    picks = [pick_section(st, a.section)] if a.section else st["sections"]
    data = []
    for s in picks:
        text = (d / s["file"]).read_text(encoding="utf-8")
        secs = parse_outline(text)
        meta = chapter_meta(st, s["id"])
        data.append({"id": s["id"], "file": s["file"], "title": s["title"],
                     "ver": meta.get("ver", 1), "note": meta.get("note", ""),
                     "updated": meta.get("updated", ""),
                     "words": count_cn(text), "target": s["target"], "sections": secs})
    if a.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0
    for g in data:
        print(f"{g['id']} {g['file']}  v{g['ver']}  {g['words']} 字 / {g['target']}  （{len(g['sections'])} 节）"
              + (f"  最近：{g['note']}" if g["note"] else ""))
        for x in g["sections"]:
            label = f"{x['num']}" if x["num"] else "·"
            print(f"    {label:<6} {x['title'][:34]:<36} {x['start']:>4}–{x['end']:<4} {x['words']:>5} 字")
    print("\n只读一节：read --section 03 --heading 3.2")
    return 0


def cmd_read(a):
    """只打印指定段（或其中一节），不读全篇。"""
    d = ws_dir(a)
    st = load_state(d)
    s = pick_section(st, a.section)
    text = (d / s["file"]).read_text(encoding="utf-8")
    if not a.heading:
        print(text)
        return 0
    hit = None
    for x in parse_outline(text):
        if a.heading in (x["num"], str(x["num"])) or a.heading == x["title"]:
            hit = x
            break
    if not hit:
        avail = ", ".join(x["num"] or x["title"] for x in parse_outline(text))
        sys.exit(f"第 {s['id']} 段没有这一节：{a.heading}；可选 {avail}")
    lines = text.splitlines()
    print("\n".join(lines[hit["start"] - 1: hit["end"]]))
    return 0


def cmd_bump(a):
    """按段升版本号：每段各自记 v1/v2…，不跟着整份讲义走。"""
    d = ws_dir(a)
    st = load_state(d)
    s = pick_section(st, a.section)
    ch = st.setdefault("chapters", {})
    cur = ch.get(s["id"], {})
    ver = int(cur.get("ver", 1)) + 1
    ch[s["id"]] = {"ver": ver, "note": a.note, "updated": datetime.now().strftime("%Y-%m-%d %H:%M")}
    save_state(d, st)
    logline(d, f"bump ｜ 第 {s['id']} 段 → v{ver}" + (f" ｜ {a.note}" if a.note else ""))
    print(f"第 {s['id']} 段（{s['file']}）→ v{ver}" + (f" ｜ {a.note}" if a.note else ""))
    return 0


def cmd_case(a):
    """给已建好的期次改贯穿案例（重写旧讲义时用，不新建目录）。"""
    d = ws_dir(a)
    st = load_state(d)
    if case_is_generic(a.case) and not getattr(a, "case_generic", False):
        sys.exit(f"贯穿案例 '{a.case}' 看起来是泛指类名（以 {'/'.join(GENERIC_SUFFIX)} 收尾、≤6 字）。\n"
                 f"  换成专名（如「越信软件」），确实要用类名就加 --case-generic 显式确认。")
    old = st.get("case") or "（未设）"
    st["case"] = a.case
    save_state(d, st)
    logline(d, f"case ｜ 贯穿案例 {old} → {a.case}")
    print(f"贯穿案例：{old} → {a.case}（{d.name}）")
    return 0


def cmd_log(a):
    d = ws_dir(a)
    if not d.exists():
        sys.exit(f"{d} 不存在；先 new 或核对 --slug / --workspace")
    logline(d, f"{a.kind} ｜ {a.text}")
    print(f"已记：{a.kind} ｜ {a.text}")
    return 0


def cmd_new(a):
    if getattr(a, "slug_pos", ""):
        a.slug = a.slug_pos
    d = ws_dir(a)
    if (d / "state.json").exists():
        sys.exit(f"这一期已经存在：{d}\n  要改就到里面改（seminar use {a.slug}），想重建就先换名。")
    if case_is_generic(a.case) and not a.case_generic:
        sys.exit(f"贯穿案例 '{a.case}' 看起来是泛指类名（以 {'/'.join(GENERIC_SUFFIX)} 收尾、≤6 字）。\n"
                 f"  回扣计数会被这类串虚高（如「定制软件小厂」每段恰好 2 次）。\n"
                 f"  换成专名（如「越信」），确实要用类名就加 --case-generic 显式确认。")
    d.mkdir(parents=True, exist_ok=True)
    sections = []
    for sid, slug, title, ratio in SECTIONS:
        f = d / f"{sid}-{slug}.md"
        if not f.exists():
            f.write_text(
                f"# {sid} {title}\n\n> 目标字数：约 {int(a.target * ratio)} 字。写完跑 check。\n\n",
                encoding="utf-8")
        sections.append({"id": sid, "slug": slug, "title": title,
                         "file": f.name, "target": int(a.target * ratio)})
    refs = d / "99-references.md"
    if not refs.exists():
        refs.write_text("# References\n\n", encoding="utf-8")
    rfolder = d / "refs"
    rfolder.mkdir(parents=True, exist_ok=True)
    for num, fname, label, _sid in REF_ROUNDS:
        rp = rfolder / f"{fname}.md"
        if not rp.exists():
            rp.write_text(refs_template(num, fname, label), encoding="utf-8")
    state = {"slug": a.slug, "title": a.title, "target_words": a.target,
             "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
             "case": a.case or "",
             "sections": sections}
    (d / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    logline(d, f"new ｜ 建骨架 {len(sections)} 段 + refs ×3，目标 {a.target} 字"
            + (f"，贯穿案例「{a.case}」" if a.case else ""))
    print("created " + str(d))
    print(f"  target {a.target} words / {len(sections)} sections + 99-references.md + refs/ ×3")
    for s in sections:
        print(f"  {s['file']:<18} {s['title']:<18} ~{s['target']} 字")


def cmd_status(a):
    d = ws_dir(a)
    st = load_state(d)
    total = done = 0
    print(f"{st['title']}  (target {st['target_words']})")
    for s in st["sections"]:
        n = count_cn((d / s["file"]).read_text(encoding="utf-8"))
        total += n
        done += s["target"]
        pct = n / s["target"] * 100 if s["target"] else 0
        flag = "ok" if pct >= 90 else ("thin" if pct >= 40 else "empty")
        print(f"  {s['file']:<18} {n:>6} / {s['target']:<6} {pct:5.0f}%  {flag}")
    refs = d / "99-references.md"
    nrefs = len(re.findall(r"^\d+\.|^-\s", refs.read_text(encoding="utf-8"), flags=re.M))
    print(f"  refs entries: {nrefs}")
    print(f"  progress: {total} / {done} = {total / done * 100:.0f}%")


def cmd_stage(a):
    """三阶段进度：每轮搜到哪、写到哪、还欠哪几条、下一步先动哪一件。
    只读不写；--snapshot 存一份进度快照，--diff 报与上一版的差。"""
    d = ws_dir(a)
    st = load_state(d)
    legacy = (st.get("created") or "9999")[:10] < SEARCH_GATE_SINCE
    probes = [section_probe(d, s) for s in st["sections"]]
    by_id = {p["id"]: p for p in probes}
    items = ledger_items(a.slug)
    kmap = key_state_map(items)
    ev = ledger_evidence(items)
    texts = {p["id"]: (d / p["file"]).read_text(encoding="utf-8") for p in probes}
    pend = {sid: pending_keys(t) for sid, t in texts.items()}

    rows = []
    for label, sid, files in STAGES:
        p = by_id[sid]
        slog, _ = search_log_state(d, p)
        pk = list(pend[sid])
        if "04.3" in files:
            pk += [k for k in pend["04"] if k not in pk]
        mins = ANCHOR_MIN.get(sid, 6)
        prose_n = len([l for l in texts[sid].splitlines()
                       if GAP_RE.search(l) and not CITE_RE.search(l)])
        # 检索闸只卡 2026-11-23 之后建的项目；此前的 search/ 空白记历史欠账，不追溯扣 S1。
        log_owes = slog != "齐" and not legacy
        if p["pct"] < 45:
            status, nxt = "未开工", f"先起草 {p['file']}"
        else:
            gate = []
            if p["headings"] < 2:
                gate.append("骨架")
            if log_owes:
                gate.append("检索")
            if p["anchors"] < mins:
                gate.append("证据")
            if pk:
                gate.append("待核")
            if prose_n:
                gate.append("缺口")
            status = "闭环" if not gate else "卡在" + "/".join(gate)
            nxt = next_action(p, "齐" if not log_owes else slog, pk, mins, prose_n)
        rows.append({"label": label, "sid": sid, "files": files, "p": p,
                     "log": slog, "log_owes": log_owes, "legacy": legacy,
                     "pend": pk, "min": mins, "prose": prose_n,
                     "status": status, "next": nxt})

    this_year = datetime.now().year
    n43, where43, a43 = recent_items_04(texts["04"], this_year - 2)
    refs_txt = (d / "99-references.md").read_text(encoding="utf-8")
    years = [int(y) for y in re.findall(r"^\(?\d+\.\s+.*?\((\d{4})\)", refs_txt, flags=re.M)]
    recent = [y for y in years if y >= this_year - 2]

    if a.snapshot:
        hist = st.setdefault("history", [])
        hist.append({"at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                     "stages": {r["sid"]: {"words": r["p"]["words"],
                                             "pct": round(r["p"]["pct"]),
                                             "anchors": r["p"]["anchors"],
                                             "pending": len(r["pend"]),
                                             "search_log": r["log"],
                                             "status": r["status"]} for r in rows}})
        (d / "state.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"snapshot 已存（history {len(hist)} 条）")

    if a.json:
        print(json.dumps({"slug": st["slug"], "title": st["title"],
                          "stages": [{k: r[k] for k in ("label", "sid", "files", "log", "status", "next")}
                                     | {"words": r["p"]["words"], "target": r["p"]["target"],
                                        "pct": round(r["p"]["pct"]), "anchors": r["p"]["anchors"],
                                        "min_anchors": r["min"], "pending": r["pend"]} for r in rows],
                          "ledger": {k: len(v) for k, v in ev.items()},
                          "refs_gate": ref_gate(d),
                          "recent_refs": len(recent), "sec43_entries": n43,
                          "sec43_anchors": a43, "sec43_where": where43},
                         ensure_ascii=False, indent=2))
        return 0

    print(f"{st['title']}  (target {st['target_words']})")
    print("== 三阶段 ==")
    print(f"{'阶段':<14}{'字数':>16}{'锚/下限':>10}{'检索':>10}{'待核':>6}{'散文':>5}  状态")
    for r in rows:
        p = r["p"]
        logcell = r["log"] if r["log"] == "齐" else ("缺*" if r["legacy"] else r["log"])
        print(f"{r['label']:<12}{p['words']:>7}/{p['target']:<6}"
              f"{str(p['anchors']) + '/' + str(r['min']):>10}{logcell:>11}"
              f"{len(r['pend']):>6}{r['prose']:>5}  {r['status']}")
    p4 = by_id["04"]
    print(f"{'（附）当期点位':<12}{p4['words']:>7}/{p4['target']:<6}"
          f"{'0/—':>10}{'—':>11}{0:>6}{0:>5}  不计入三阶段")

    print("== 阶段3 细分 ==")
    print(f"  03 高影响实证：锚 {by_id['03']['anchors']} 处，{write_state(by_id['03'])}")
    where_s = " / ".join(where43) if where43 else "无"
    print(f"  04 近三年清单：条 {n43} 条（{where_s}），带 PDF 页码 {a43} 处；"
          f"refs 里 {this_year - 2}–{this_year} 年共 {len(recent)} 条")
    if n43 and not a43:
        print("    ! 近三年清单一条页码锚也没有——卷期可查不等于读数可核")

    print("== 待核条目对账 ==")
    any_pend = False
    for r in rows:
        if not r["pend"]:
            continue
        any_pend = True
        print(f"  {r['label']}：{len(r['pend'])} 条")
        for k in r["pend"]:
            print(f"    {k:<44}{match_key(k, kmap) or '账上无单'}")
    if not any_pend:
        print("  0 条")

    print("== 检索记录 ==")
    short = [r for r in rows if r["log"] != "齐"]
    for r in short:
        tag = "历史欠账（规则立前，不追溯）" if r["legacy"] else "卡闸"
        print(f"  {r['sid']} {r['log']} [{tag}]：search/{r['sid']}-{r['p']['file'].split('-', 1)[1]}；"
              f"模板 seminar.py search --stage {r['sid']}")
    if not short:
        print("  三阶段记录齐")
    elif all(r["legacy"] for r in short):
        print(f"  → 全部是 {SEARCH_GATE_SINCE} 之前建的项目的历史欠账，不计入 S1；新开工项目照常卡闸")

    print("== 三轮取件单（refs 闸）==")
    gates = ref_gate(d)
    for g in gates:
        tag = "历史欠账" if legacy else ("闸开" if g["open"] else "闸关")
        if not g["p1"]:
            tag = "未开单" + ("·历史欠账" if legacy else "")
        print(f"  第{g['round']}轮 {g['file']}: P1 {g['p1']} / 到库 {g['in_lib']}"
              f" / 到手 {g['have']} [{tag}]"
              + (f"；缺：{', '.join(g['missing'][:5])}" if g["missing"] else ""))

    print("== 欠单 ==")
    if not items:
        print(f"  账本里没有 project={a.slug} 的单子（不代表不缺文献）")
    else:
        print(f"  共 {len(items)} 条：已核 {len(ev['verified'])} / 到手待核 {len(ev['received'])}"
              f" / 关单未取件 {len(ev['closed_no_file'])} / 欠着 {len(ev['open'])}")
        if ev["closed_no_file"]:
            print(f"  ! {len(ev['closed_no_file'])} 条 status=closed 但 got.path 为空——不是核销，是没取件就关了单")
    print("== 项目档 ==")
    if any(r["status"] == "未开工" for r in rows):
        band = "S0（还有阶段没起草）"
    elif any(r["log_owes"] for r in rows):
        band = "S1 在搜（骨架都在，检索记录未留）"
    elif any(r["pend"] for r in rows):
        band = "S2 补证（检索已留痕，待核未闭环）"
    elif not legacy and any(not g["open"] for g in gates):
        band = "S2 补证（取件单闸未开：该轮 P1 还没全部落到主库）"
    elif any(r["status"] != "闭环" for r in rows):
        band = "S2 补证（证据未达下限）"
    else:
        band = "S3 可出稳定版"
    print(f"  {band}")
    if legacy and any(r["log"] != "齐" for r in rows):
        print(f"  （历史欠账：本项目建于 {SEARCH_GATE_SINCE} 之前，检索记录缺失不降档；补上转正常档）")

    print("== 下一步（按此顺序）==")
    for i, r in enumerate(rows, 1):
        print(f"  {i}. {r['label']}：{r['next']}")
    print("== 核验（写读数 / 出稿前必过）==")
    print("  seminar verify            # 本地三道：书目 / 页码锚 / 待核对账")
    print("  seminar verify --write    # 同上，并落一份 verification.md")
    print("  source-metadata-verifier --doi <DOI>   # 书目联网复核（本地不做联网）")

    hist = st.get("history") or []
    if a.diff and len(hist) >= 2:
        prev, cur = hist[-2]["stages"], hist[-1]["stages"]
        print(f"== 增量（{hist[-2]['at']} → {hist[-1]['at']}）==")
        for sid, now in cur.items():
            old = prev.get(sid, {})
            d_w = now["words"] - old.get("words", 0)
            d_p = now["pending"] - old.get("pending", 0)
            d_a = now["anchors"] - old.get("anchors", 0)
            print(f"  {sid}: 字数 {d_w:+d} / 锚 {d_a:+d} / 待核 {d_p:+d}  {now['status']}")
    return 0


def cmd_search(a):
    """生成或查看某阶段的检索记录。四栏（检索库 / 检索式 / 命中数 / 排除词）填了才算齐。"""
    d = ws_dir(a)
    st = load_state(d)
    sid = a.stage.zfill(2) if a.stage.isdigit() else a.stage
    s = next((x for x in st["sections"] if x["id"] == sid), None)
    if not s:
        sys.exit(f"没有第 {a.stage} 段；可用：{[x['id'] for x in st['sections']]}")
    folder = d / "search"
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{s['id']}-{s['slug']}.md"
    if a.show:
        print(p.read_text(encoding="utf-8") if p.exists() else f"（无记录：{p}）")
        return 0
    if p.exists() and not a.force:
        state, _ = search_log_state(d, s)
        print(f"已有 {p}（{state}）")
        return 0
    p.write_text(
        f"# {s['id']} 检索记录 · {s['title']}\n\n"
        f"更新时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
        "检索库：（Scopus / WoS / OpenAlex / 库内 registry / Crossref）\n"
        "检索式（原样粘，不美化）：\n"
        "命中数：\n"
        "排除词（开工前定，事后补的写「事后」）：\n\n"
        "## 纳入流水\n\n"
        "| # | 文献（作者·年·短题名） | 判定 | 理由 | 落到哪一节 |\n"
        "| - | ---- | ---- | ---- | ---- |\n",
        encoding="utf-8")
    logline(d, f"add ｜ 建检索记录模板 search/{p.name}")
    print(f"wrote {p}")
    print("填完四栏后跑 stage 看是否记为「齐」")
    return 0


def cmd_check(a):
    d = ws_dir(a)
    st = load_state(d)
    only = {x.strip() for x in (a.only or "").split(",") if x.strip()}
    if only:
        st = {**st, "sections": [s for s in st["sections"] if s["id"] in only]}
        print(f"== 只查 {sorted(only)}（演进期体检，不判其余段 THIN）==")
    # 两档分开计：结构（写法与骨架）/ 证据（锚与待核）。PASS 不再遮住空锚。
    struct, evidence = 0, 0
    body = ""
    print("== words ==")
    for s in st["sections"]:
        t = (d / s["file"]).read_text(encoding="utf-8")
        body += t
        n = count_cn(t)
        pct = n / s["target"] * 100 if s["target"] else 0
        if pct < 90:
            print(f"  THIN {s['file']}: {n}/{s['target']} ({pct:.0f}%)")
            struct += 1
        else:
            print(f"  ok   {s['file']}: {n}/{s['target']}")
    print("== 证据锚（页码锚 / ANCHOR_MIN，不是卷期） ==")
    for s in st["sections"]:
        t = (d / s["file"]).read_text(encoding="utf-8")
        anchors = len(PAGE_RE.findall(t))
        mins = ANCHOR_MIN.get(s["id"], 6)
        if anchors < mins:
            print(f"  LOW  {s['file']}: {anchors}/{mins} 处页码锚")
            evidence += 1
        else:
            print(f"  ok   {s['file']}: {anchors}/{mins}")
    print("== banned ==")
    for w in BANNED:
        c = body.count(w)
        if c:
            print(f"  {w}: {c}")
            struct += 1
    print("== ai-tells (humanizer 验收) ==")
    tells = ai_tells(body)
    for k, v in tells.items():
        print(f"  {k}: {v}")
    if tells["bold_labels"] or tells["not_x_but_y"] or tells["em_dash"]:
        print("  -> 先过 humanizer 再出稿（bold_labels / not_x_but_y / em_dash 必须为 0）")
        struct += 1
    print("== refs ==")
    refs = (d / "99-references.md").read_text(encoding="utf-8")
    entries = re.findall(r"^\d+\.\s*(.+)$", refs, flags=re.M)
    print(f"  entries: {len(entries)}")
    no_doi, alt_ok, bare = [], 0, 0
    for e in entries:
        if "doi" in e.lower():
            continue
        if "无 DOI" not in e:
            no_doi.append(e[:60])
        elif ALT_ID_RE.search(e) or re.search(r"Press|Prentice|Harvard|Proceedings|Conference|Symposium", e):
            alt_ok += 1          # 无 DOI 但给了替代标识（URL / ISBN / 出版社 / 会议库）
        else:
            bare += 1            # 写了「无 DOI」但没给替代标识：软提醒，不扣分
    if alt_ok:
        print(f"  no DOI 但带替代标识: {alt_ok}")
    if bare:
        print(f"  no DOI 且未给替代标识: {bare}（建议补 ISBN / 出版社 / 会议库链接）")
    if no_doi:
        print(f"  no DOI 且未标明无 DOI: {len(no_doi)}")
        for e in no_doi[:5]:
            print(f"    - {e}")
        struct += 1
    keys = set()
    for e in entries:
        head = e.split("(")[0]
        for w in re.findall(r"[A-Z][A-Za-z\-']+", head):
            keys.add(w.lower())
    cited = set()
    for m in re.finditer(r"([A-Z][A-Za-z\-']+)\s*(?:et al\.)?[,\s(]+(?:19|20)\d\d", body):
        cited.add(m.group(1).lower())
    missing = sorted(c for c in cited if c not in keys)
    if missing:
        print(f"  cited-but-not-in-refs: {len(missing)} -> {missing[:8]}")
        struct += 1
    print("== 待核 vs 账本 ==")
    alltext = "".join((d / s["file"]).read_text(encoding="utf-8")
                      for s in load_state(d)["sections"])
    pend = pending_keys(alltext)
    kmap = key_state_map(ledger_items(a.slug))
    stale, nofile, orphan = [], [], []
    for k in pend:
        v = match_key(k, kmap)
        if v is None:
            orphan.append(k)
        elif v.startswith(("已核", "到手待核")):
            stale.append(k)
        elif v.startswith("关单未取件"):
            nofile.append(k)
    print(f"  正文待核 {len(pend)} 条：账已取·文未更 {len(stale)}"
          f" / 关单未取件 {len(nofile)} / 账上无单 {len(orphan)}")
    for label, arr in (("账已取、文未更（硬缺陷）", stale), ("关单未取件（要么去取，要么降为 B 档只写机制）", nofile),
                       ("账上无单（漏开）", orphan)):
        if arr:
            print(f"    {label}: {arr[:10]}")
            if label.startswith("账已取"):
                struct += 1
            else:
                evidence += 1
    if pend:
        print(f"  → 待核 {len(pend)} 条不归零不得裸报 PASS（EVIDENCE-WARN）")
    print("== 三轮取件单（P1 未到库 = 该轮不许写正文）==")
    legacy = (st.get("created") or "9999")[:10] < SEARCH_GATE_SINCE
    started = {s["id"]: (count_cn((d / s["file"]).read_text(encoding="utf-8")) / s["target"] * 100
                          if s["target"] else 0) for s in load_state(d)["sections"]}
    for g in ref_gate(d):
        if not g["p1"]:
            print(f"  {g['file']}: 未开单（0 条 [P1]）" + (" ·历史欠账，不扣分" if legacy else ""))
            if not legacy and started.get(g["sid"], 0) >= 45:
                print("    → 这一轮已经在写了却没有取件单（该轮 P1 必须先在单上、再进 registry）")
                evidence += 1
            continue
        if g["open"]:
            print(f"  {g['file']}: P1 {g['p1']} 条全有落点（到库 {g['in_lib']}）→ 闸开")
            continue
        print(f"  {g['file']}: P1 {g['p1']} 条，缺 {len(g['missing'])}：{', '.join(g['missing'][:6])}")
        if g["in_lib"] < g["p1"]:
            print(f"    未升主库 {g['p1'] - g['in_lib']} 条（到手可写机制与情境，写读数须回 PDF 核页码）")
        if legacy:
            print("    → 历史欠账，不扣分；新开工项目闸关即不许生成该轮正文")
        elif started.get(g["sid"], 0) >= 45:
            evidence += 1
    print("== readability (本科线) ==")
    rd = readability(body)
    if rd["short_intro"]:
        print(f"  short_intro: {len(rd['short_intro'])} 节缺导语（首段 < 30 字，或以表格/列表开头）")
        for t in rd["short_intro"][:6]:
            print(f"    - {t}")
        struct += 1
    else:
        print("  short_intro: 0")
    if rd["glossary_gaps"]:
        print(f"  glossary_gaps: {len(rd['glossary_gaps'])} 个缩写首次出现没带括号解释")
        print(f"    {rd['glossary_gaps'][:10]}")
        struct += 1
    else:
        print("  glossary_gaps: 0")
    case = st.get("case") or ""
    if case:
        rows, bad = [], []
        for s in st["sections"]:
            t = (d / s["file"]).read_text(encoding="utf-8")
            n = t.count(case)
            rows.append(f"{s['id']}={n}")
            if n < 2:
                bad.append(s["id"])
        print(f"  case_callbacks [{case}]: {' '.join(rows)}")
        if case_is_generic(case):
            print(f"    ! 案例串疑似泛指类名，回扣计数可能虚高（真专名如「越信」）")
        if bad:
            print(f"    -> 回扣不足 2 次的段: {bad}")
            struct += 1
    else:
        print("  case_callbacks: 未设贯穿案例（new --case \"专名\"）")
    print(f"  long_sentences(>70 汉字): {rd['long_sentences']}")
    if rd["long_sentences"] > 8:
        print(f"    -> 长句偏多，拆短：{rd['long_samples']}")
        struct += 1
    struct_s = "PASS" if struct == 0 else f"{struct} issue(s)"
    evid_s = "PASS" if evidence == 0 else f"WARN {evidence} 项"
    verdict = ("PASS" if struct == 0 and evidence == 0
               else ("FAIL" if struct else "EVIDENCE-WARN"))
    print(f"== result: 结构 {struct_s} / 证据 {evid_s} → {verdict} ==")
    if evidence:
        print("   下一步：seminar verify   # 三道本地对账（书目 / 页码 / 待核）")
    if struct:
        return 2
    return 0 if evidence == 0 else 3


def workspace_dir(a):
    """工作区：没给就用默认目录（所有期次住这里）。"""
    raw = getattr(a, "workspace", "") or DEFAULT_WS
    return Path(raw).expanduser().resolve()


def resolve_scope(a):
    """--slug / --workspace 都可省：workspace 走默认目录，slug 走 .current。"""
    ws = workspace_dir(a)
    if not ws.exists():
        sys.exit(f"工作区不存在：{ws}")
    slug = (getattr(a, "slug", "") or "").strip()
    if not slug:
        cur = ws / ".current"
        if cur.exists():
            slug = cur.read_text(encoding="utf-8").strip()
    if not slug:
        have = sorted(x.name for x in ws.iterdir() if (x / "state.json").exists())
        hint = ("；现有期次：" + ", ".join(have)) if have else ""
        sys.exit(f"没说做哪一期：先 `seminar use <slug>` 记住当前期，或加 --slug <slug>{hint}")
    a.workspace, a.slug = str(ws), slug
    return a


def cmd_use(a):
    """记住当前期次，之后所有命令都不再要 --slug。"""
    ws = workspace_dir(a)
    d = ws / a.slug
    if not (d / "state.json").exists():
        sys.exit(f"没有这一期：{d}（先 new 或 ls 看现有）")
    (ws / ".current").write_text(a.slug + "\n", encoding="utf-8")
    st = json.loads((d / "state.json").read_text(encoding="utf-8"))
    print(f"当前期次 → {a.slug}（{st.get('title', '')}）；之后命令可省 --slug")
    return 0


def cmd_ls(a):
    """列全部期次 + 字数 + 当前标记。"""
    ws = workspace_dir(a)
    if not ws.exists():
        print(f"工作区不存在：{ws}")
        print("库尚未重建时属正常。设定 BEE_KNOWLEDGE 指向库根，或先 seminar new 建期次。")
        return 1
    cur_p = ws / ".current"
    cur = cur_p.read_text(encoding="utf-8").strip() if cur_p.exists() else ""
    rows = []
    for x in sorted(ws.iterdir()):
        sp = x / "state.json"
        if not sp.exists():
            continue
        st = json.loads(sp.read_text(encoding="utf-8"))
        total = sum(count_cn((x / s["file"]).read_text(encoding="utf-8"))
                    if (x / s["file"]).exists() else 0 for s in st["sections"])
        target = sum(s["target"] for s in st["sections"])
        rows.append((x.name, st.get("title", ""), total, target))
    if not rows:
        print(f"{ws} 下没有期次")
        return 0
    print(f"{ws}\n")
    for slug, title, total, target in rows:
        mark = "*" if slug == cur else " "
        pct = f"{total / target * 100:.0f}%" if target else "-"
        print(f" {mark} {slug:<34}{total:>7} / {target:<6}{pct:>6}  {title}")
    print("\n* = 当前期次（seminar use <slug> 切换）")
    return 0


VERIFY_ROUND_TAG = {"缺": "缺", "到手": "到手未升库", "到库": "到库"}


def short_ref(s):
    """把一条 citation 压成「姓 年份」，够在清单里认人。"""
    s = s.strip()
    m = re.search(r"\((\d{4})[a-z]?\)", s)
    year = m.group(1) if m else ""
    head = re.split(r"[,，]", s, 1)[0].strip()
    head = re.sub(r"\s*\(.*$", "", head)
    return f"{head} {year}".strip()


def cmd_verify(a):
    """三道本地核验：书目（P1 落点）/ 页码锚 / 待核对账。--write 落 verification.md。
    联网核书目这一层不在本命令里做，交给 source-metadata-verifier。"""
    d = ws_dir(a)
    st = load_state(d)
    probes = [section_probe(d, s) for s in st["sections"]]
    items = ledger_items(a.slug)
    kmap = key_state_map(items)
    ev = ledger_evidence(items)
    texts = {p["id"]: (d / p["file"]).read_text(encoding="utf-8") for p in probes}
    gates = ref_gate(d)
    legacy = (st.get("created") or "9999")[:10] < SEARCH_GATE_SINCE

    out, warn = [], []
    out.append(f"核验清单 · {st['slug']} · {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    out.append("== 1 书目：每轮 P1 有没有落点 ==")
    for g in gates:
        head = f"  第{g['round']}轮 {g['file']}: P1 {g['p1']} / 到库 {g['in_lib']} / 到手 {g['have']}"
        if not g["p1"]:
            tag = "未开单" + ("（历史欠账）" if legacy else "")
            if not legacy:
                warn.append(f"第{g['round']}轮 P1 还没开单")
        elif g["missing"]:
            tag = "缺 " + "、".join(short_ref(m) for m in g["missing"][:3])
            if len(g["missing"]) > 3:
                tag += f" 等 {len(g['missing'])} 条"
            warn.append(f"第{g['round']}轮 P1 缺 {len(g['missing'])} 条")
        elif g["in_lib"] < g["p1"]:
            tag = "到手未升库：写读数前回 PDF 核页码"
        else:
            tag = "齐"
        out.append(f"{head} [{tag}]")
    if ev["closed_no_file"]:
        out.append(f"  账本：{len(ev['closed_no_file'])} 条关单未取件（不等于核销）—— "
                   + ", ".join(ev["closed_no_file"][:6]))
        warn.append(f"账本有 {len(ev['closed_no_file'])} 条关单未取件")

    out.append("== 2 页码锚：读数能不能指回 PDF 页 ==")
    for p in probes:
        mins = ANCHOR_MIN.get(p["id"], 6)
        flag = "OK" if p["anchors"] >= mins else f"差 {mins - p['anchors']}"
        out.append(f"  {p['id']} {p['file']}: {p['anchors']}/{mins} [{flag}]")
        if p["anchors"] < mins:
            warn.append(f"{p['id']} 页码锚 {p['anchors']}/{mins}")

    out.append("== 3 待核：正文还挂着几条 ==")
    total_pend = 0
    for sid, body in texts.items():
        pk = pending_keys(body)
        total_pend += len(pk)
        if not pk:
            continue
        out.append(f"  {sid}: {len(pk)} 条")
        for k in pk:
            out.append(f"    {k:<44}{match_key(k, kmap) or '账上无单'}")
    if not total_pend:
        out.append("  0 条")
    else:
        warn.append(f"正文待核 {total_pend} 条")

    out.append("== 结论 ==")
    if warn:
        out.append(f"  WARN {len(warn)} 项：" + "；".join(warn[:6]))
        out.append("  先做：缺件进 literature-request，到手后回 PDF 核页码；"
                   "书目 DOI 逐步核对交 source-metadata-verifier --doi")
    else:
        out.append("  PASS：三道都过")

    text = "\n".join(out)
    print(text)
    if a.write:
        body = (f"# 核验清单\n\n生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
                f"时效等级：30d\n重核条件：补检索 / 取回 PDF / 改读数\n\n" + text + "\n")
        f = d / "verification.md"
        old = f.read_text(encoding="utf-8") if f.exists() else ""
        f.write_text(body, encoding="utf-8")
        changed = body.split("== 结论 ==")[-1] != old.split("== 结论 ==")[-1]
        if changed or not old:
            logline(d, f"verify ｜ 三道核验 WARN {len(warn)} 项")
        print(f"\n已写 {f}" + ("" if changed or not old else "（结论未变，日志不重复记）"))
    return 0 if not warn else 3


def entry_authoryear(e):
    """取件单一行 → (姓, 年)：先认 cite-key 前缀，再认题录首作者，作文件名对账用。"""
    key = (e.get("key") or "").strip()
    m = re.match(r"^([A-Za-z][A-Za-z'\-]+?)(19|20)\d{2}", key)
    if m:
        return (m.group(1).lower(), re.search(r"(19|20)\d{2}", key).group(0))
    s, y = SURNAME_RE.match(e["citation"].strip()), YEAR_PAREN_RE.search(e["citation"])
    return ((s.group(1).lower(), y.group(1)) if s and y else (None, None))


def cmd_inbox(a):
    """收件对账：这轮 P1 哪些到了、哪些还缺、刚收到的这批里哪些对不上任何一张单。"""
    d = ws_dir(a)
    by_key, by_doi = registry_index()
    kmap = key_state_map(ledger_items(d.name))
    files = library_files()
    stages = [r for r in REF_ROUNDS if a.stage in ("", "all") or r[0] == a.stage.lstrip("0")]
    if not stages:
        sys.exit(f"没有第 {a.stage} 轮；可用：1 / 2 / 3 / all")

    # 三张单里出现过的全部「姓+年」，判野文件用
    on_list = set()
    for num, _f, _l, _s in REF_ROUNDS:
        p = d / "refs" / f"{_f}.md"
        if p.exists():
            on_list |= {kk for kk in (entry_authoryear(e) for e in parse_refs(p)) if kk[0]}

    print(f"== 收件对账 · {d.name} ==")
    total_missing = 0
    for num, fname, label, _sid in stages:
        p = d / "refs" / f"{fname}.md"
        if not p.exists():
            print(f"第 {num} 轮 · refs/{fname}.md ｜ 单子还没建（seminar refs）")
            continue
        p1 = [e for e in parse_refs(p) if e["pr"] == "P1"]
        inlib, have, missing, novel = 0, 0, [], []
        for e in p1:
            s = ref_status(e, by_key, by_doi, kmap)
            if s == "到库":
                inlib += 1
                have += 1
                continue
            if s == "到手":
                have += 1
            ay = entry_authoryear(e)
            hits = files.get(ay) if ay[0] else None
            if hits and s != "到手":
                novel.append((e, hits))
                have += 1
            elif not hits:
                missing.append(e)
        print(f"第 {num} 轮 · refs/{fname}.md ｜ P1 {len(p1)} 条 ｜ 到库 {inlib} ｜ "
              f"到手 {have - inlib} ｜ 缺 {len(missing)}")
        for e in missing:
            where = (e["use"].split("｜")[0] or "待填").strip()
            print(f"   缺  {e.get('key') or e['citation'][:28]} ｜ {where[:40]}")
        for e, hits in novel:
            where = (e["use"].split("｜")[0] or "待填").strip()
            print(f"   ✓ 文件在、未登记  {e.get('key') or e['citation'][:28]} ｜ {where[:30]}  ← {hits[0].name}")
        total_missing += len(missing)

    if a.dir:
        folder = Path(a.dir).expanduser()
        if not folder.exists():
            sys.exit(f"没有这个目录：{folder}")
        pdfs = sorted(folder.rglob("*.pdf"))
        stray = [p for p in pdfs if filename_key(p) not in on_list]
        print(f"\n--dir {folder} ｜ PDF {len(pdfs)} 份 ｜ 对不上任何一张单 {len(stray)} 份")
        for p in stray[:40]:
            print(f"   野  {p.name}")
        if len(stray) > 40:
            print(f"   …… 另 {len(stray) - 40} 份")

    print("\n合计：P1 还缺 %d 条%s" % (
        total_missing, "（有缺就不许写该轮正文，只写机制与情境）" if total_missing else "，该轮可往下写"))
    return 0


def cmd_pdftext(a):
    """按页抽 PDF 文本（核页码锚用）。抽不出文字多半是扫描件，得说明而不是硬猜。"""
    script = Path(__file__).resolve().parent / "pdftext.py"
    cmd = [sys.executable, str(script), a.pdf]
    if a.pages:
        cmd += ["--pages", a.pages]
    if a.grep:
        cmd += ["--grep", a.grep]
    return subprocess.call(cmd)


def cmd_assemble(a):
    d = ws_dir(a)
    st = load_state(d)
    merged_old = d / f"{st['slug']}_cloud_seminar.md"
    parts = [f"# {st['title']}\n",
             f"> 生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n> 时效等级：12m\n> 重核条件：满 12 个月 / 换测量版本 / 进 Ch2 前\n"]
    readme = d / "00-README.md"
    if readme.exists():
        parts.append(readme.read_text(encoding="utf-8"))
    for s in st["sections"]:
        parts.append((d / s["file"]).read_text(encoding="utf-8"))
    parts.append((d / "99-references.md").read_text(encoding="utf-8"))
    out = merged_old
    out.write_text("\n\n".join(parts), encoding="utf-8")
    save_state(d, st)
    words = count_cn(out.read_text(encoding="utf-8"))
    print(f"wrote {out}  ({words} 字)")
    logline(d, f"assemble ｜ 合成正本 {words} 字" + (f"（{a.label}）" if getattr(a, "label", "") else ""))
    if a.docx:
        sys.path.insert(0, str(Path(__file__).parent))
        from md2docx import convert
        print("wrote", convert(str(out), str(out.with_suffix(".docx"))))
        logline(d, "assemble ｜ 重出 docx")
    if getattr(a, "snap", False):
        dest, n = _do_snap(d, a.label or "", "assemble")
        logline(d, f"snap ｜ {dest.name}（{n} 个文件，assemble 自动存）")
        print(f"已存快照 {dest.name}（{n} 个文件）")


# —— 队列：一次丢一批构念，15 分钟一个后台 tick 取一条做到阶段 1（2026-11-23 建）——
QUEUE_FILE = "_queue.json"
Q_MAX_TRIES = 5
Q_LOCK_MIN = 25


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _has_body(path, min_chars=600):
    """01 是否真有正文——只有 `# 标题` + `> 目标字数` 的骨架不算。"""
    try:
        t = path.read_text(encoding="utf-8")
    except OSError:
        return False
    body = [ln for ln in t.splitlines()
            if ln.strip() and not ln.startswith("#") and not ln.startswith(">")]
    return len(t) >= min_chars and len(body) >= 3


def _queue_path(a):
    return workspace_dir(a) / QUEUE_FILE


def _queue_load(p):
    if not p.exists():
        return {"created": _now(), "items": []}
    try:
        q = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        sys.exit(f"队列文件坏了：{p}（{e}）")
    q.setdefault("items", [])
    return q


def _queue_save(p, q):
    p.write_text(json.dumps(q, ensure_ascii=False, indent=2), encoding="utf-8")


def _ascii_slug(text):
    return re.sub(r"[^0-9a-zA-Z]+", "-", text or "").strip("-").lower()


def _queue_find(items, slug):
    for it in items:
        if it.get("slug") == slug:
            return it
    return None


def _parse_queue_line(line):
    """清单一行：`slug ｜ 中文名 ｜ 贯穿案例`；只给英文名也行，只给中文名会报错（没 slug）。"""
    raw = line.strip()
    if not raw or raw.startswith("#"):
        return None
    raw = raw.replace("｜", "|").replace("\t", "|")
    parts = [x.strip() for x in raw.split("|") if x.strip()]
    if not parts:
        return None
    if len(parts) >= 2 and _ascii_slug(parts[0]):
        return {"slug": _ascii_slug(parts[0]), "title": parts[1],
                "case": parts[2] if len(parts) > 2 else ""}
    slug = _ascii_slug(parts[0])
    if not slug:
        return {"error": line.strip()}
    return {"slug": slug, "title": parts[0], "case": ""}


def cmd_queue(a):
    p = _queue_path(a)
    q = _queue_load(p)
    items = q["items"]
    act = a.action

    def _append(slug, title, case, target):
        items.append({"slug": slug, "title": title or slug, "case": case or "",
                      "target": target, "status": "pending", "stage": 1, "tries": 0,
                      "added": _now(), "started": "", "finished": "", "note": ""})

    if act == "add":
        slug = _ascii_slug(a.slug) or _ascii_slug(a.title)
        if not slug:
            sys.exit("给一个能当目录名的 slug（英文/数字），或用 --title 传英文名")
        if _queue_find(items, slug):
            sys.exit(f"队列里已有 {slug}（要重排先 queue reset）")
        _append(slug, a.title, a.case, a.target)
        _queue_save(p, q)
        print(f"added {slug} ｜ {a.title or slug} ｜ 队列 {len(items)} 条")
        return 0

    if act == "load":
        if not a.file:
            sys.exit("用法：seminar queue load <清单文件>（一行一条：slug ｜ 中文名 ｜ 贯穿案例）")
        f = Path(a.file).expanduser()
        if not f.exists():
            sys.exit(f"没有这个文件：{f}")
        added, dup, bad = [], [], []
        for line in f.read_text(encoding="utf-8").splitlines():
            r = _parse_queue_line(line)
            if r is None:
                continue
            if "error" in r:
                bad.append(r["error"])
                continue
            if _queue_find(items, r["slug"]):
                dup.append(r["slug"])
                continue
            _append(r["slug"], r["title"], r["case"], a.target)
            added.append(r["slug"])
        _queue_save(p, q)
        print(f"load ｜ 新增 {len(added)} 条 ｜ 已在队列 {len(dup)} 条 ｜ 无 slug {len(bad)} 行")
        for s in added:
            print(f"  + {s}")
        for s in bad:
            print(f"  ! 没 slug：{s}")
        print(f"队列共 {len(items)} 条")
        return 0

    if act in ("list", "status"):
        if not items:
            print("队列是空的")
            return 0
        cnt = {}
        for it in items:
            cnt[it.get("status", "pending")] = cnt.get(it.get("status", "pending"), 0) + 1
        print(f"队列 {len(items)} 条 ｜ " +
              " ｜ ".join(f"{k} {v}" for k, v in sorted(cnt.items())))
        print(f"{'#':<3}{'slug':<34}{'status':<9}{'tries':<6}{'title'}")
        for i, it in enumerate(items, 1):
            print(f"{i:<3}{it['slug']:<34}{it.get('status', ''):<9}"
                  f"{str(it.get('tries', 0)):<6}{it.get('title', '')}"
                  + (f"  ⟵ {it['note']}" if it.get("note") else ""))
        return 0

    if act == "next":
        lock = p.parent / "_tick.lock"
        if lock.exists():
            age = (datetime.now() - datetime.fromtimestamp(lock.stat().st_mtime)).total_seconds()
            if age < Q_LOCK_MIN * 60:
                print(f"BUSY：上一 tick 还没收口（{int(age // 60)} 分钟前开工），本 tick 跳过")
                return 0
            lock.unlink()
        cands = [it for it in items if it.get("status") in ("running", "pending")]
        if not cands:
            print("QUEUE_EMPTY")
            return 0
        run = [it for it in cands if it.get("status") == "running"]
        it = run[0] if run else cands[0]
        if it.get("tries", 0) >= Q_MAX_TRIES and it.get("status") == "running":
            it["status"] = "failed"
            it["finished"] = _now()
            tail = f"；连跑 {it['tries']} 次未完，标 failed"
            it["note"] = (it.get("note") + tail) if it.get("note") else tail.lstrip("；")
            _queue_save(p, q)
            print(f"SKIP {it['slug']}：已连跑 {it['tries']} 次未完 → failed；再跑一次 next 取下一条")
            return 0
        it["status"] = "running"
        it["tries"] = it.get("tries", 0) + 1
        it["started"] = it.get("started") or _now()
        _queue_save(p, q)
        lock.write_text(_now())

        slug, title = it["slug"], it.get("title") or it["slug"]
        case = it.get("case") or ""
        ws = workspace_dir(a)
        d = ws / slug
        exist = (d / "state.json").exists()
        has01_file = (d / "01-concepts.md").exists()
        has01 = _has_body(d / "01-concepts.md")
        cur_case = (load_state(d).get("case") if exist else "") or case
        newcmd = (f'seminar new {slug} --title "{title}" --target {it.get("target", 20000)}'
                  + (f' --case "{case}"' if case else ""))
        print("== NEXT ==")
        print(f"slug    : {slug}")
        print(f"title   : {title}")
        print(f"case    : {(cur_case or case) or '（未设；立贯穿案例时补 --case）'}")
        print(f"dir     : {d}")
        print(f"已有骨架 : {'是' if exist else '否'}"
              + ("（已有 01：本轮按重写处理）" if has01 else ""))
        print(f"阶段     : {it.get('stage', 1)}（1 = 理论核心）")
        print(f"第几次   : {it['tries']}/{Q_MAX_TRIES}")
        print("---")
        print("本轮只做阶段 1（01-concepts + refs/01-core.md），不碰 02/03/04。预算 15 分钟，没写完就停手，下一 tick 从断点续。")
        if not exist:
            print(f"1) {newcmd}")
        elif has01:
            print(f"1) 01 已有正文：先 seminar snap --slug {slug} --workspace {ws} --label rewrite-01，"
                  "再就地重写 01-concepts.md（不新建目录、不动 02/03/04 与 docx）")
        else:
            print("1) 骨架已在、01 只有标题模板：直接写 01 正文，不重跑 new、不用 snap"
                  + ("（文件在但没正文，别当已写完）" if has01_file else ""))
        if not cur_case or case_is_generic(cur_case):
            print(f"   另：贯穿案例现为「{cur_case or '未设'}」，重写前用 "
                  f"seminar case --slug {slug} --case 专名 换掉")
        print(f"2) seminar search --stage 1 --slug {slug}    # 建检索记录，四栏（检索库/检索式/命中数/排除词）填满")
        print("3) 检索核心理论：定义锚（defined as / conceptualized as 原句）→ 概念移动 → 边界扩缩 → 争议三方")
        print("4) 写 refs/01-core.md：每行 `- [P1] cite-key ｜ full citation（带 DOI） ｜ 填哪一句 ｜ 库内状态`；DOI 逐条 Crossref 核")
        print("5) 写 01-concepts.md：每节首段一句核心判断（≤40 字）；能核的带页码，核不到标（待核：cite-key）")
        print(f"6) seminar verify --slug {slug} && seminar check --only 01 --slug {slug}")
        print(f"7) seminar queue done --slug {slug} --note \"P1 N 条 / 到库 M 条 / 01 字数\"")
        print("== END ==")
        return 0

    if act in ("done", "fail", "reset", "rm"):
        slug = _ascii_slug(a.slug)
        it = _queue_find(items, slug)
        if not it:
            sys.exit(f"队列里没有 {slug or '（没给 --slug）'}")
        if act == "done":
            it["status"] = "done"
            it["finished"] = _now()
            it["note"] = a.note or it.get("note", "")
        elif act == "fail":
            it["status"] = "failed"
            it["finished"] = _now()
            it["note"] = a.reason or a.note or "failed"
        elif act == "reset":
            it["status"] = "pending"
            it["tries"] = 0
            it["started"] = ""
            it["note"] = ""
        else:
            items.remove(it)
        _queue_save(p, q)
        lock = p.parent / "_tick.lock"
        if lock.exists():
            lock.unlink()
        left = sum(1 for x in items if x.get("status") in ("pending", "running"))
        print(f"{act} {slug} ｜ 剩 {left} 条未完成 ｜ 共 {len(items)} 条")
        return 0

    sys.exit(f"不认识的 queue 动作：{act}")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("new", cmd_new), ("status", cmd_status), ("stage", cmd_stage),
                     ("search", cmd_search), ("refs", cmd_refs),
                     ("check", cmd_check), ("verify", cmd_verify),
                     ("inbox", cmd_inbox), ("pdftext", cmd_pdftext),
                     ("assemble", cmd_assemble),
                     ("log", cmd_log), ("snap", cmd_snap), ("restore", cmd_restore),
                     ("outline", cmd_outline), ("read", cmd_read), ("bump", cmd_bump),
                     ("case", cmd_case),
                     ("use", cmd_use), ("ls", cmd_ls), ("queue", cmd_queue)):
        sp = sub.add_parser(name)
        if name == "queue":
            sp.add_argument("action",
                            choices=["add", "load", "list", "status", "next",
                                     "done", "fail", "reset", "rm"],
                            help="add 加一条 / load 读清单 / list 看 / status 看 / next 取一条做"
                                 " / done 标完成 / fail 标失败 / reset 重排 / rm 删")
            sp.add_argument("file", nargs="?", default="", help="load 用的清单文件")
            sp.add_argument("--slug", default="", help="队列条目的 slug（= 期次目录名）")
            sp.add_argument("--workspace", default="", help=f"默认 {DEFAULT_WS}")
            sp.add_argument("--title", default="", help="构念中文名（写进讲义标题）")
            sp.add_argument("--case", default="", help="这一期的贯穿案例专名")
            sp.add_argument("--target", type=int, default=20000, help="目标字数（默认 20000）")
            sp.add_argument("--reason", default="", help="fail 的原因")
            sp.add_argument("--note", default="", help="done / fail 的一句话备注")
            sp.set_defaults(func=fn)
            continue
        if name == "use":
            sp.add_argument("slug", help="哪一期（写进 .current，之后命令可省 --slug）")
            sp.add_argument("--workspace", default="")
            sp.set_defaults(func=fn)
            continue
        sp.add_argument("--slug", default="",
                        help="期次目录名；不填就用 `seminar use` 记住的当前期")
        sp.add_argument("--workspace", default="", help=f"默认 {DEFAULT_WS}")
        if name == "verify":
            sp.add_argument("--write", action="store_true",
                            help="落一份 verification.md（可重出）")
        if name == "new":
            sp.add_argument("slug_pos", nargs="?", default="",
                            help="新期次目录名（如 oric）；也可用 --slug")
            sp.add_argument("--title", required=True)
            sp.add_argument("--target", type=int, default=20000)
            sp.add_argument("--case", default="",
                            help="贯穿案例关键词（如 '越信'），每段需回扣 >=2 次")
            sp.add_argument("--case-generic", action="store_true",
                            help="案例确实是泛指类名（如 '定制软件小厂'）时显式确认")
        if name == "assemble":
            sp.add_argument("--docx", action="store_true")
            sp.add_argument("--snap", action="store_true",
                            help="出完正本顺手存一份快照（每版都存就填这个）")
            sp.add_argument("--label", default="", help="给这一版起个标签（如 'v2 补近三年实证'）")
        if name == "log":
            sp.add_argument("--kind", default="change",
                            choices=["add", "change", "del"],
                            help="add 新增 / change 改动 / del 删除（默认 change）")
            sp.add_argument("--text", required=True,
                            help="一句话说清改了什么：文件 + 具体内容（如 '01-concepts.md 删掉 Senyard 2013 那条错引，原文无此版'）")
        if name == "snap":
            sp.add_argument("--label", default="", help="给这份快照起名（如 'v2-before-rewrite'）")
            sp.add_argument("--note", default="", help="一句话说明为什么存这份")
            sp.add_argument("--section", default="", help="只快照这一段（如 03），用于单章回滚")
        if name == "restore":
            sp.add_argument("--list", action="store_true", help="只列快照，不动文件")
            sp.add_argument("--to", default="", help="回到哪一份（快照目录名；不带则只列清单）")
            sp.add_argument("--section", default="", help="只回退这一段（如 03）")
        if name == "outline":
            sp.add_argument("--section", default="", help="只看某一段（如 03）")
            sp.add_argument("--json", action="store_true")
        if name == "read":
            sp.add_argument("--section", required=True, help="读哪一段（如 03）")
            sp.add_argument("--heading", default="", help="只读其中一节（节号如 3.2）")
        if name == "bump":
            sp.add_argument("--section", required=True, help="哪一段升版本（如 03）")
            sp.add_argument("--note", default="", help="一句话说清这版改了什么")
        if name == "case":
            sp.add_argument("--case", required=True,
                            help="贯穿案例专名（如「越信软件」），每段需回扣 >=2 次")
            sp.add_argument("--case-generic", action="store_true",
                            help="案例确实是泛指类名时显式确认")
        if name == "stage":
            sp.add_argument("--json", action="store_true")
            sp.add_argument("--snapshot", action="store_true",
                            help="存一份阶段快照到 state.json 的 history[]")
            sp.add_argument("--diff", action="store_true",
                            help="报与上一份快照的差（需 history >= 2）")
        if name == "search":
            sp.add_argument("--stage", required=True,
                            help="段号：1/2/3/4 或 01/02/03/04")
            sp.add_argument("--show", action="store_true")
            sp.add_argument("--force", action="store_true")
        if name == "refs":
            sp.add_argument("--stage", default="", help="第几轮：1/2/3/all（默认 all）")
            sp.add_argument("--show", action="store_true", help="打印取件单原文")
            sp.add_argument("--text", action="store_true",
                            help="导纯文本，一行一篇，直接发出去取件")
            sp.add_argument("--strict", action="store_true",
                            help="更严：P1 必须全在 registry（主库），到手但未升库不算开闸")
            sp.add_argument("--from-refs", action="store_true",
                            help="从 99-references × 正文引用位置自动开单（只重生成自动行，手工追加的行原样保留）")
            sp.add_argument("--add", action="store_true",
                            help="手工追加条目到 --stage 指定的那一轮（按 DOI/cite-key 去重）")
            sp.add_argument("--cite", default="", help="--add 用：一行 full citation（带 DOI）")
            sp.add_argument("--from-txt", default="",
                            help="--add 用：从一个文件批量追加，一行一篇（带不带 `- [P1]` 前缀都行）")
            sp.add_argument("--key", default="", help="--add 用：cite-key（题录里核不到时补）")
            sp.add_argument("--pr", default="P1", help="--add 用：优先级 P1（默认）/ P2")
            sp.add_argument("--use", default="", help="--add 用：这条填哪一句（默认「待填」）")
            sp.add_argument("--all", dest="all_p1", action="store_true",
                            help="汇总全部期次的 P1 到 <workspace>/_refs_all_P1_<date>.txt（按 DOI 去重）")
        if name == "inbox":
            sp.add_argument("--stage", default="all", help="哪一轮：1/2/3/all（默认 all）")
            sp.add_argument("--dir", default="",
                            help="顺手扫一个 PDF 目录，列出对不上任何一张单的文件（如刚下载的那批）")
        if name == "pdftext":
            sp.add_argument("pdf", help="PDF 路径")
            sp.add_argument("--pages", default="", help="页范围，如 1-5 / 12 / 3,7,9")
            sp.add_argument("--grep", default="", help="只打含这个词的行（大小写不敏感）")
        if name == "check":
            sp.add_argument("--only", default="",
                            help="只查指定段（逗号分隔，如 01,02），演进期用")
        sp.set_defaults(func=fn)
    a = p.parse_args()
    if a.cmd not in ("use", "ls", "queue"):
        a = resolve_scope(a)
    try:
        sys.exit(a.func(a) or 0)
    except BrokenPipeError:      # `seminar ls | head` 不该吐 traceback
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(0)


if __name__ == "__main__":
    main()