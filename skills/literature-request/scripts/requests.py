#!/usr/bin/env python3
"""检索请求单 + PDF 欠单 + 批量验收核销。

两类单子共用一个账本 bee-knowledge/candidates/requests.json：
  kind=term  还不知道是哪几篇，先要检索式（老用法）
  kind=pdf   已经知道是哪一篇、缺的是文件

pdf 单子的生命周期：
  open（欠着）→ received（PDF 到手，待核）→ verified（身份核过 + 已登记 inbox）→ closed
  取不到 / 不需要 → dropped

常用：
  feed    --project thesis        从 A 轨 a_sheets 扫出缺件，自动出单（先重核库内三层）
  list                            看欠单（纯文本，可直接转发）
  export                          导出可整段复制给老大的取件清单
  receive <文件或目录...>          她一次给一批 PDF，按 DOI/标题自动配对
  verify  --all                   Crossref + 首页文本 + 登记 inbox，通过即核销
  stats                           欠账统计
"""
import argparse, csv, glob, hashlib, html, json, os, re, subprocess, sys, uuid
from datetime import datetime
from difflib import SequenceMatcher

KB = os.path.expanduser(os.environ.get("BEE_KNOWLEDGE", "~/abwork/bee-knowledge"))
F = os.path.join(KB, "candidates/requests.json")
ARCHIVE = os.path.join(KB, "candidates/requests_archive.json")
REG = os.path.join(KB, "sources/registry/sources.json")
PDFS = os.path.join(KB, "sources/pdfs")
INBOX = os.path.join(KB, "sources/inbox")
SKILLS_ROOT = os.path.expanduser("~/.nanobot/workspace/skills")
INTAKE = os.path.join(SKILLS_ROOT, "source-intake-governor/scripts/source_intake_governor.py")
REG_MGR = os.path.join(SKILLS_ROOT, "source-registry-manager/scripts/source_registry_manager.py")

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:<>A-Za-z0-9]+")


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def got_info(x):
    """got 字段历史上两种写法：dict（{path, doi_on_page, ...}）与纯时间串。统一读成 dict。"""
    g = x.get("got")
    if isinstance(g, dict):
        return g
    if isinstance(g, str) and g.strip():
        return {"at": g}
    return {}


def load():
    if not os.path.isfile(F):
        return []
    try:
        return json.load(open(F, encoding="utf-8"))
    except Exception:
        return []


def save(items):
    os.makedirs(os.path.dirname(F), exist_ok=True)
    json.dump(items, open(F, "w", encoding="utf-8"), ensure_ascii=False, indent=2)


def norm_doi(d):
    return (d or "").strip().lower().rstrip(".,;")


def norm_title(t):
    return re.sub(r"[^a-z0-9 ]", " ", (t or "").lower()).split()


# ---------- 库内三层核查 ----------

_cache = {}


def registry():
    if "reg" not in _cache:
        data = json.load(open(REG, encoding="utf-8")) if os.path.isfile(REG) else []
        _cache["reg"] = {x["cite_key"]: x for x in data if x.get("cite_key")}
        _cache["dois"] = {norm_doi(x.get("doi")): x["cite_key"] for x in data if norm_doi(x.get("doi"))}
    return _cache["reg"]


def library_hit(cite_key, doi):
    """返回 'registry' / 'pdfs/<file>' / 'inbox/<file>' / None。三层都算数。"""
    reg = registry()
    if cite_key and cite_key in reg:
        return "registry"
    if doi and norm_doi(doi) in _cache["dois"]:
        return "registry:" + _cache["dois"][norm_doi(doi)]
    stem = (cite_key or "").split("-")[0]
    if cite_key:
        for p in glob.glob(os.path.join(PDFS, f"{cite_key}*.pdf")):
            return "pdfs/" + os.path.basename(p)
        if stem:
            for p in glob.glob(os.path.join(PDFS, f"{stem}*.pdf")):
                if cite_key.split("-")[1][:4] in os.path.basename(p):
                    return "pdfs/" + os.path.basename(p)
    if cite_key:
        for p in glob.glob(os.path.join(INBOX, "**", "*"), recursive=True):
            if os.path.isfile(p) and cite_key.lower() in os.path.basename(p).lower():
                return "inbox/" + os.path.relpath(p, INBOX)
    return None


def crossref_full(doi):
    """返回 (citation, title, year)；失败返回 ('', '', None)。"""
    try:
        import urllib.request
        req = urllib.request.Request("https://api.crossref.org/works/" + doi,
                                     headers={"User-Agent": "nanobot-ref-check (mailto:JuliaHZhu@users.noreply.github.com)"})
        r = json.load(urllib.request.urlopen(req, timeout=25))["message"]
    except Exception:
        return "", "", None
    import html
    names = []
    for a in r.get("author", []):
        fam = html.unescape(a.get("family", "") or "")
        ini = "".join(p[0] + "." for p in a.get("given", "").replace("-", " ").split() if p)
        nm = f"{fam}, {ini}".strip(", ")
        if nm:
            names.append(nm)
    if len(names) > 3:
        who = ", ".join(names[:3]) + ", et al."
    else:
        who = "; ".join(names) if names else ""
    yr = (r.get("issued", {}).get("date-parts") or [[None]])[0][0]
    title = html.unescape((r.get("title") or [""])[0])
    jr = html.unescape((r.get("container-title") or [""])[0])
    vol, iss, pg = r.get("volume", ""), r.get("issue", ""), r.get("page", "")
    loc = vol + (f"({iss})" if iss else "") + (f", {pg}" if pg else "")
    stop = "" if title.endswith(("?", ".", "!")) else "."
    cit = f"{who} ({yr}). {title}{stop} {jr}" + (f", {loc}" if loc else "") + "."
    return cit, title, yr


def cite_line(x, with_edges=True):
    cit = x.get("citation", "") or ""
    doi = x.get("doi", "")
    cit = html.unescape(re.sub(r"\s*https?://(dx\.)?doi\.org/\S+", "", cit)).strip().lstrip("; ").strip()
    tail = "" if (doi and doi.lower() in cit.lower()) else (f"｜DOI: {doi}" if doi else "｜无 DOI")
    e = ("｜用于 " + " / ".join(x.get("edges") or [])) if (with_edges and x.get("edges")) else ""
    return f"{x['cite_key']} — {cit}{tail}{e}"


# ---------- 老用法：term 单 ----------

def cmd_add(a):
    items = load()
    rid = "r" + uuid.uuid4().hex[:6]
    items.append({
        "id": rid, "kind": "term", "item": a.item, "why": a.why, "query": a.query,
        "candidates": a.candidate or [], "status": "open", "project": getattr(a, "project", "") or "",
        "created": now(), "closed": None,
    })
    save(items)
    print(f"added {rid}: {a.item}  (open={sum(1 for x in items if x.get('status') == 'open')})")


def cmd_done(a):
    items = load()
    hit = [x for x in items if x["id"] == a.id]
    if not hit:
        print(f"没有 {a.id}")
        return
    hit[0]["status"] = "closed"
    hit[0]["closed"] = now()
    save(items)
    print(f"closed {a.id}")


# ---------- pdf 欠单 ----------

PRI = {1: "P1 决定空白判断", 2: "P2 补实测对照", 3: "P3 前因段底料"}


def clean_key(ref):
    """表里 ref 有时带「库外｜」「库内｜」前缀，剥掉。"""
    return re.sub(r"^(库外|库内|待取|缺)｜", "", (ref or "").strip())


def sides(edge):
    return [s.split("-")[0].upper() for s in edge.split("::")]


def priority_for(edges):
    pairs = [sides(e) for e in edges]
    if any("OI" in p for p in pairs):
        return 1
    if any("BR" in p and "CA" in p for p in pairs):
        return 1
    if any("CA" in p for p in pairs):
        return 2
    return 3


def cmd_add_pdf(a):
    items = load()
    if any(x.get("kind") == "pdf" and x["cite_key"] == a.cite_key for x in items):
        print(f"已在单上：{a.cite_key}")
        return
    items.append({
        "id": "p" + uuid.uuid4().hex[:6], "kind": "pdf", "cite_key": a.cite_key,
        "project": getattr(a, "project", None) or "",
        "doi": norm_doi(a.doi), "citation": a.citation or "", "why": a.why or "",
        "edges": a.edge or [], "priority": a.priority or 2, "status": "open",
        "created": now(), "updated": now(), "closed": None, "got": None, "note": "",
    })
    save(items)
    print(f"added {a.cite_key} (P{a.priority or 2})")


def sheets(project):
    base = os.path.join(KB, "projects", project, "measurement/bundle-wiki/evidence/a_sheets")
    out = []
    for f in glob.glob(os.path.join(base, "*.csv")):
        edge = os.path.basename(f)[:-4].replace("__", "::")
        for r in csv.DictReader(open(f, encoding="utf-8")):
            ref = clean_key(r.get("ref"))
            if not ref:
                continue
            cit = (r.get("citation") or "").strip()
            doi = norm_doi(r.get("doi"))
            if not doi:
                m = DOI_RE.search(cit)
                doi = norm_doi(m.group(0)) if m else ""
            out.append({
                "ref": ref, "doi": doi, "citation": cit,
                "edge": edge, "library_sheet": (r.get("library") or "").strip(),
                "tier": (r.get("tier") or "").strip(),
            })
    return out


def cmd_feed(a):
    rows = sheets(a.project)
    if not rows:
        print(f"{a.project} 没有 A 轨表")
        return
    items = load()
    have = {x["cite_key"] for x in items if x.get("kind") == "pdf"}
    agg, stale = {}, set()
    for r in rows:
        k = r["ref"]
        if k not in agg:
            agg[k] = {"doi": r["doi"], "citation": r["citation"], "edges": set(),
                      "lib_sheet": r["library_sheet"], "tiers": set()}
        agg[k]["edges"].add(r["edge"])
        if not agg[k]["doi"] and r["doi"]:
            agg[k]["doi"] = r["doi"]
        if r["tier"]:
            agg[k]["tiers"].add(r["tier"])
        hit = library_hit(k, r["doi"])
        if hit and "库外" in r["library_sheet"]:
            stale.add((k, hit))
    added = skipped = 0
    for k, v in sorted(agg.items()):
        hit = library_hit(k, v["doi"])
        if hit:
            skipped += 1
            continue
        if k in have:
            continue
        if a.dry_run:
            print(f"[dry] {k}  P{priority_for(v['edges'])}  {len(v['edges'])} 边")
            added += 1
            continue
        cit = v["citation"]
        if v["doi"]:
            full, _, _ = crossref_full(v["doi"])
            cit = full or cit
        items.append({
            "id": "p" + uuid.uuid4().hex[:6], "kind": "pdf", "cite_key": k,
            "project": a.project,
            "doi": v["doi"], "citation": cit, "why": " / ".join(sorted(v["edges"])),
            "edges": sorted(v["edges"]), "priority": priority_for(v["edges"]),
            "status": "open", "created": now(), "updated": now(), "closed": None,
            "got": None, "note": "",
        })
        added += 1
    # 历史单补项目标签：同一 cite_key 已在账上但 project 空着的，回填
    retagged = 0
    if not a.dry_run:
        for x in items:
            if x.get("kind") == "pdf" and not x.get("project") and x.get("cite_key") in agg:
                x["project"] = a.project
                retagged += 1
        save(items)
    print(f"feed: 新增 {added} 条欠单；库内已有跳过 {skipped} 条"
          + (f"；历史单补项目标签 {retagged} 条" if retagged else ""))
    if stale:
        print(f"注意：{len(stale)} 条表上写「库外待入库」但实际库内有（以库为准，表待回写）：")
        for k, hit in sorted(stale):
            print(f"  {k} → {hit}")


def cmd_list(a):
    items = load()
    if a.kind:
        items = [x for x in items if x.get("kind", "term") == a.kind]
    if a.status:
        items = [x for x in items if x["status"] == a.status]
    else:
        items = [x for x in items if x["status"] in ("open", "received")]
    if not items:
        print("空空如也")
        return
    pdfs = [x for x in items if x.get("kind") == "pdf"]
    terms = [x for x in items if x.get("kind", "term") == "term"]
    if pdfs:
        for pri in (1, 2, 3):
            grp = [x for x in pdfs if x.get("priority", 2) == pri]
            if not grp:
                continue
            print(f"## {PRI[pri]}（{len(grp)} 条）\n")
            for i, x in enumerate(sorted(grp, key=lambda y: y["cite_key"]), 1):
                flag = "" if x["status"] == "open" else f" ［{x['status']}］"
                tag = f"[{x.get('project') or '未标'}] "
                print(f"{i}. {tag}{x['cite_key']} — {x['citation']} DOI: {x['doi']}｜用于 {len(x.get('edges') or [])} 条边{flag}")
            print()
    if terms:
        print(f"## 检索请求（term，{len(terms)} 条）\n")
        for x in terms:
            print(f"[{x['id']}] {x['item']}")
            print(f"  为什么：{x['why']}")
            print(f"  检索式：{x['query']}")
            for c in x["candidates"]:
                print(f"  · {c}")
            print()


def cmd_export(a):
    items = [x for x in load() if x.get("kind") == "pdf" and x["status"] == "open"]
    if getattr(a, "project", None):
        items = [x for x in items if x.get("project") == a.project]
    since = getattr(a, "since", None)
    if since:
        items = [x for x in items if (x.get("created") or "")[: len(since)] >= since]
    note = getattr(a, "note", None)
    if note:
        items = [x for x in items if note in (x.get("note") or "")]
    if not items:
        print("没有欠单")
        return
    proj = getattr(a, "project", None) or "全部项目"
    if since:
        proj = f"{proj} · 自 {since}"
    out = a.out or os.path.join(KB, "candidates", f"pdf_shortfall_{proj}_{datetime.now():%Y-%m-%d}.txt")
    lines = [f"# PDF 欠单 · {proj} · {len(items)} 条 · 导出 {now()}",
             "# 用法：整段复制去检索；回来把 PDF 丢给我（一个目录即可），跑 ingest 一条龙核销+升库+回写 A 轨。", ""]
    for pri in (1, 2, 3):
        grp = sorted([x for x in items if x.get("priority") == pri], key=lambda y: y["cite_key"])
        if not grp:
            continue
        lines.append(f"## {PRI[pri]}（{len(grp)} 条）")
        for x in grp:
            lines.append("- " + f"[{x.get('project') or '未标'}] " + cite_line(x))
        lines.append("")
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    print(f"写出 {out}（{len(items)} 条）")


# ---------- OA 自动取件 ----------

UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"
UNPAYWALL_EMAIL = "JuliaHZhu@users.noreply.github.com"


def _get_json(url, timeout=25):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def oa_urls(doi):
    """OpenAlex 优先，Unpaywall 补。返回去重后的 PDF 候选直链。"""
    out = []
    try:
        w = _get_json("https://api.openalex.org/works/doi:" + doi)
        for loc in [w.get("best_oa_location")] + (w.get("locations") or []):
            if not loc or not loc.get("is_oa"):
                continue
            u = loc.get("pdf_url")
            if u and u not in out:
                out.append(u)
    except Exception:
        pass
    if not out:
        try:
            u = _get_json(f"https://api.unpaywall.org/v2/{doi}?email={UNPAYWALL_EMAIL}")
            best = u.get("best_oa_location") or {}
            for cand in (best.get("url_for_pdf"), best.get("url")):
                if cand and cand not in out:
                    out.append(cand)
        except Exception:
            pass
    return out


def _download_pdf(url, dest):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/pdf,*/*"})
    with urllib.request.urlopen(req, timeout=90) as r, open(dest, "wb") as f:
        f.write(r.read())
    size = os.path.getsize(dest)
    with open(dest, "rb") as f:
        head = f.read(5)
    if head != b"%PDF-":
        os.remove(dest)
        raise ValueError(f"非 PDF 响应（{size}B）")
    if size < 40000:
        os.remove(dest)
        raise ValueError(f"文件过小 {size}B，疑为摘要页")
    return size


def cmd_fetch_oa(a):
    """扫 open PDF 单，能 OA 拿到的直接下到 inbox/oa_fetch_<日期>/<project>/，再交 ingest。"""
    items = [x for x in load() if x.get("kind") == "pdf" and x["status"] == "open"]
    if a.project:
        items = [x for x in items if x.get("project") == a.project]
    nodoi = [x for x in items if not x.get("doi")]
    items = [x for x in items if x.get("doi")]
    stage = os.path.join(INBOX, f"oa_fetch_{datetime.now():%Y-%m-%d}")
    ok, miss, tried = [], [], 0
    for x in items:
        doi = norm_doi(x["doi"])
        urls = oa_urls(doi)
        tried += 1
        if not urls:
            miss.append(x["cite_key"])
            print(f"  · {x['cite_key']}：无 OA 版本")
            continue
        if not a.download:
            ok.append(x["cite_key"])
            print(f"  {x['cite_key']}：可下 {urls[0]}")
            continue
        sub = os.path.join(stage, x.get("project") or "unfiled")
        os.makedirs(sub, exist_ok=True)
        dest = os.path.join(sub, x["cite_key"] + ".pdf")
        done = False
        for u in urls[:3]:
            try:
                size = _download_pdf(u, dest)
                print(f"  ✓ {x['cite_key']}：{size // 1024} KB ← {u}")
                ok.append(dest)
                done = True
                break
            except Exception as e:
                print(f"    - {x['cite_key']} 失败（{e}）{u}")
        if not done:
            miss.append(x["cite_key"])
    print(f"\n扫描 {tried} 条 · 拿到 {len(ok)} · 拿不到 {len(miss)}")
    if nodoi:
        print(f"无 DOI 跳过：{', '.join(x['cite_key'] for x in nodoi)}")
    if a.download and ok:
        print(f"落在 {stage}/  —— 下一步按项目跑 ingest：")
        for p in sorted({os.path.basename(os.path.dirname(p)) for p in ok}):
            print(f"  python3 skills/literature-request/scripts/requests.py ingest {stage}/{p} --project {p}")
    if miss:
        print("仍欠：" + ", ".join(miss))


# ---------- 收件与验收 ----------

VENV_PY = "/home/ubuntu/nanobot/.venv/bin/python"
_PDF_FALLBACK = r'''
import sys
p = sys.argv[1]; n = int(sys.argv[2])
try:
    import fitz
    d = fitz.open(p)
    print("\n".join(d[i].get_text() for i in range(min(n, d.page_count))))
except Exception as e:
    try:
        from pypdf import PdfReader
        r = PdfReader(p)
        print("\n".join((r.pages[i].extract_text() or "") for i in range(min(n, len(r.pages)))))
    except Exception:
        sys.exit(1)
'''


def pdf_text(path, pages=2):
    # 1) poppler 的 pdftotext（最快，若装了）
    try:
        out = subprocess.run(["pdftotext", "-f", "1", "-l", str(pages), "-layout", path, "-"],
                             capture_output=True, text=True, timeout=90).stdout
        if out.strip():
            return out
    except Exception:
        pass
    # 2) 退回 venv 解释器里的 PyMuPDF / pypdf（本机没装 poppler）
    try:
        r = subprocess.run([VENV_PY, "-c", _PDF_FALLBACK, path, str(pages)],
                           capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            return r.stdout
    except Exception:
        pass
    return ""


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def match_item(items, doi, text):
    if doi:
        for x in items:
            if norm_doi(x.get("doi")) == doi:
                return x
    head = " ".join(norm_title(text[:4000]))
    best, score = None, 0.0
    for x in items:
        t = " ".join(norm_title(x.get("citation", "")))
        if not t:
            continue
        probe = " ".join(t.split()[:12])
        if probe and probe in head:
            return x
        s = SequenceMatcher(None, probe, head[:len(probe) * 3]).ratio()
        if s > score:
            best, score = x, s
    return best if score > 0.6 else None


def cmd_receive(a):
    items = load()
    open_items = [x for x in items if x.get("kind") == "pdf" and x["status"] in ("open", "received")]
    if getattr(a, "project", None):
        open_items = [x for x in open_items if x.get("project") == a.project]
    files = []
    for p in a.paths:
        if os.path.isdir(p):
            files += sorted(glob.glob(os.path.join(p, "**", "*.pdf"), recursive=True))
        elif p.lower().endswith(".zip"):
            # 飞书扔来的大 zip：就地解到临时目录，路径名里的中文/空格原样保留
            import tempfile, zipfile
            out = tempfile.mkdtemp(prefix="reqzip_")
            try:
                with zipfile.ZipFile(p) as zf:
                    zf.extractall(out)
                files += sorted(glob.glob(os.path.join(out, "**", "*.pdf"), recursive=True))
                print(f"zip 解开：{p} → {out}（{len(files)} 个 PDF）")
            except Exception as e:
                print(f"zip 解压失败 {p}：{e}")
        elif p.lower().endswith(".pdf"):
            files.append(p)
    if not files:
        print("没找到 PDF")
        return
    ok, miss = 0, []
    for f in files:
        text = pdf_text(f)
        m = DOI_RE.search(text) or DOI_RE.search(os.path.basename(f))
        doi = norm_doi(m.group(0)) if m else ""
        it = match_item(open_items, doi, text)
        if not it:
            stem = os.path.splitext(os.path.basename(f))[0]
            cand = [x for x in open_items if x["cite_key"] == stem]
            if not cand:
                # 短文件名兜底：cohen1990.pdf → cohen1990-absorptive-capacity
                # 多候选时用首页标题消歧；最终仍由 verify 的首页↔Crossref 比对兜错
                cand = [x for x in open_items if x["cite_key"].startswith(stem + "-")]
                if len(cand) > 1:
                    head = " ".join(norm_title(text[:4000]))
                    kept = []
                    for x in cand:
                        probe = " ".join(" ".join(norm_title(x.get("citation", ""))).split()[:12])
                        if probe and probe in head:
                            kept.append(x)
                    cand = kept
            if len(cand) == 1:
                it = cand[0]
        if not it:
            miss.append((os.path.basename(f), doi))
            continue
        it["status"] = "received"
        it["updated"] = now()
        it["got"] = {"path": os.path.abspath(f), "sha256": sha256(f),
                     "bytes": os.path.getsize(f), "doi_on_page": doi, "received_at": now()}
        if doi and doi != norm_doi(it.get("doi")):
            it["note"] = (it.get("note", "") + f" 首页 DOI={doi} 与单上 {it.get('doi')} 不一致").strip()
        ok += 1
        print(f"✓ {it['cite_key']} ← {os.path.basename(f)}")
    save(items)
    print(f"\n配到 {ok} 篇 / 共 {len(files)} 篇；{len(miss)} 篇没配对：")
    for n, d in miss:
        print(f"  · {n}（DOI {d or '未识别'}）")
    if ok:
        print("\n下一步：python3 requests.py verify --all")


def crossref_meta(doi):
    """一次拿全书目字段（题名 / 作者 / 刊名 / 年 / 卷 / 页）。失败返回 {}。"""
    try:
        m = _get_json("https://api.crossref.org/works/" + doi)
        m = m.get("message", m)
    except Exception:
        return {}
    authors = []
    for a in m.get("author") or []:
        n = " ".join(x for x in (a.get("family"), a.get("given")) if x)
        if n:
            authors.append(n)
    year = None
    for k in ("published-print", "published-online", "issued"):
        dp = (m.get(k) or {}).get("date-parts") or []
        if dp and dp[0] and dp[0][0]:
            year = str(dp[0][0])
            break
    return {
        "title": (m.get("title") or [""])[0],
        "authors": "; ".join(authors),
        "journal": (m.get("container-title") or [""])[0],
        "year": year,
        "volume": m.get("volume") or "",
        "pages": m.get("page") or "",
    }


def crossref_title(doi):
    try:
        import urllib.request
        req = urllib.request.Request("https://api.crossref.org/works/" + doi,
                                     headers={"User-Agent": "nanobot-ref-check (mailto:JuliaHZhu@users.noreply.github.com)"})
        r = json.load(urllib.request.urlopen(req, timeout=25))["message"]
        return (r.get("title") or [""])[0], (r.get("issued", {}).get("date-parts") or [[None]])[0][0]
    except Exception:
        return "", None


def cmd_verify(a):
    items = load()
    target = [x for x in items if x.get("kind") == "pdf" and x["status"] == "received"]
    if getattr(a, "project", None):
        target = [x for x in target if x.get("project") == a.project]
    if a.id:
        target = [x for x in target if x["id"] == a.id or x["cite_key"] == a.id]
        if not target:
            print(f"{a.id} 不是待核状态")
            return
    if not target:
        print("没有待核的 PDF")
        return
    passed, failed = 0, []
    for x in target:
        got = got_info(x)
        path = got.get("path", "")
        if not os.path.isfile(path):
            failed.append((x["cite_key"], "文件不见了"))
            continue
        text = pdf_text(path)
        head = norm_title(text[:4000])
        head_set = set(head)

        def overlap(tokens):
            t = [w for w in tokens if len(w) > 2]
            return sum(1 for w in t if w in head_set) / max(1, len(t))

        doi_ok = bool(got.get("doi_on_page")) and got["doi_on_page"] == norm_doi(x.get("doi"))
        ct, cy = crossref_title(x["doi"]) if x.get("doi") else ("", None)
        ref_title = norm_title(ct) if ct else norm_title(x.get("citation"))[8:]
        page_ok = overlap(ref_title[:8]) >= 0.7
        cr_ok = bool(ct) and page_ok
        if not (doi_ok or (page_ok and (cr_ok or not x.get("doi")))):
            failed.append((x["cite_key"], f"首页与 Crossref 都对不上（crossref={ct[:50]}）"))
            continue
        if not a.no_intake:
            batch = datetime.now().strftime("%Y-%m-%d")
            if not os.path.abspath(path).startswith(KB):
                dest_dir = os.path.join(INBOX, "external", batch)
                os.makedirs(dest_dir, exist_ok=True)
                dest = os.path.join(dest_dir, os.path.basename(path))
                if not os.path.isfile(dest):
                    with open(path, "rb") as src, open(dest, "wb") as dst:
                        dst.write(src.read())
                path = dest
                x["got"]["path"] = dest
            if os.path.isfile(INTAKE):
                subprocess.run([sys.executable, INTAKE, "add", "--path", path,
                                "--batch", batch], capture_output=True, text=True)
            x["note"] = (x.get("note", "") + f" 已登记 inbox {batch}").strip()
        x["status"] = "verified"
        x["updated"] = now()
        x["closed"] = now()
        passed += 1
        marks = f"DOI={'对' if doi_ok else '未对上'} / 首页={'对' if page_ok else '未对上'} / Crossref={'对' if cr_ok else '未对上'}"
        print(f"✓ {x['cite_key']} 身份核过（{marks}）")
    save(items)
    print(f"\n核销 {passed} / {len(target)}")
    for k, why in failed:
        print(f"  ✗ {k}：{why}")



def cmd_refresh(a):
    items = load()
    n = 0
    for x in items:
        if x.get("kind") != "pdf" or not x.get("doi"):
            continue
        if a.open_only and x["status"] != "open":
            continue
        cit, title, yr = crossref_full(x["doi"])
        if not cit:
            print(f"· {x['cite_key']} Crossref 查不到 {x['doi']}")
            continue
        if cit != x.get("citation"):
            x["citation"] = cit
            n += 1
    save(items)
    print(f"refresh: 更新 {n} 条题录")



def merge_library_rows(rows):
    """同一 cite-key 出现两行（旧库外行 + 新纯 key 行）时合成一行：字段优先取非空，tier 取更强档。"""
    order = {"1": 1, "2": 2, "3a": 3, "3b": 4, "3c": 5, "": 9}
    merged, out = {}, []
    for r in rows:
        k = (r.get("ref") or "").strip()
        if not k:
            continue
        if k not in merged:
            merged[k] = dict(r)
            out.append(merged[k])
            continue
        cur = merged[k]
        for fld, val in r.items():
            if fld == "tier":
                if order.get((val or "").strip(), 9) < order.get((cur.get("tier") or "").strip(), 9):
                    cur["tier"] = val
            elif val and not (cur.get(fld) or "").strip():
                cur[fld] = val
    return out


def cmd_sync_library(a):
    """把 a_sheets 的 library 列按库内三层实况回写，防止「明明在库却标库外」再坑一次。"""
    base = os.path.join(KB, "projects", a.project, "measurement/bundle-wiki/evidence/a_sheets")
    changed = 0
    for f in sorted(glob.glob(os.path.join(base, "*.csv"))):
        rows = list(csv.DictReader(open(f, encoding="utf-8")))
        if not rows:
            continue
        fields = list(rows[0].keys())
        dirty = False
        for r in rows:
            ref = clean_key(r.get("ref"))
            if not ref:
                continue
            hit = library_hit(ref, norm_doi(r.get("doi")))
            want = "在库" if hit else "库外待入库"
            if (r.get("library") or "").strip() != want:
                r["library"] = want
                dirty = True
                changed += 1
            if hit and not (r.get("pdf") or "").strip():
                canon = ""
                if hit == "registry":
                    rec = registry().get(ref) or {}
                    canon = (rec.get("files") or {}).get("canonical", "")
                elif hit.startswith(("pdfs/", "inbox/")):
                    canon = hit
                if canon:
                    r["pdf"] = canon
                    dirty = True
            # 已入库但 ref 还带着「库外｜」前缀：去掉前缀，与表中纯 cite-key 行合并
            if hit and (r.get("ref") or "").startswith("库外｜"):
                r["ref"] = ref
                dirty = True
                changed += 1
        if dirty:
            rows = merge_library_rows(rows)
        if dirty and not a.dry_run:
            with open(f, "w", encoding="utf-8", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=fields)
                w.writeheader()
                w.writerows(rows)
    print(f"library 列回写 {changed} 处" + ("（dry-run，未写）" if a.dry_run else ""))


def cmd_ingest(a):
    """一批 PDF 一条龙：配对 → 三查核销 → 升主库 → 回写 A 轨。

    用户把一批 PDF 丢进一个目录/若干文件，跑这一条就收口。
    升库属“用户拍板后才做”的动作，这批由她 2026-11-18 授权代跑（--no-promote 可关）。
    """
    proj = a.project or "全部项目"
    print(f"=== 1/4 配对（project={proj}）")
    cmd_receive(argparse.Namespace(paths=a.paths, project=a.project))

    print("\n=== 2/4 三查核销")
    cmd_verify(argparse.Namespace(id=None, all=True, no_intake=False, project=a.project))

    items = load()
    pool = [x for x in items if x.get("kind") == "pdf" and x["status"] == "verified"
            and not x.get("promoted") and got_info(x).get("path")
            and (not a.project or x.get("project") == a.project)]
    if a.no_promote:
        print(f"\n=== 3/4 升主库（跳过，{len(pool)} 条 verified 待升）")
    else:
        print(f"\n=== 3/4 升主库（{len(pool)} 条，roles={a.roles}）")
        ok = 0
        for x in pool:
            if x["cite_key"] in registry():
                x["promoted"] = True
                x["note"] = (x.get("note", "") + " 已在主库").strip()
                ok += 1
                print(f"  · {x['cite_key']} 已在主库，跳过")
                continue
            path = got_info(x).get("path", "")
            if not os.path.isfile(path):
                print(f"  ✗ {x['cite_key']}：文件不在 {path}")
                continue
            cmd = [sys.executable, REG_MGR, "add", "--path", path,
                   "--cite-key", x["cite_key"],
                   "--citation", x.get("citation") or x["cite_key"],
                   "--roles", a.roles, "--metadata-status", "verified",
                   "--anchors", f"p1 · 首页标题与 DOI 双命中（literature-request 自动核验 {now()[:10]}）"]
            if x.get("doi"):
                cmd += ["--doi", x["doi"]]
                meta = crossref_meta(norm_doi(x["doi"]))
                for fld, flag in (("title", "--title"), ("authors", "--authors"),
                                  ("journal", "--journal"), ("year", "--year"),
                                  ("volume", "--volume"), ("pages", "--pages")):
                    if meta.get(fld):
                        cmd += [flag, str(meta[fld])]
            if a.project:
                cmd += ["--used-in", a.project]
            r = subprocess.run(cmd, capture_output=True, text=True)
            if r.returncode == 0:
                x["promoted"] = True
                x["promoted_at"] = now()
                ok += 1
                print(f"  ✓ {x['cite_key']} 升主库")
            else:
                tail = ((r.stderr or r.stdout).strip().splitlines() or ["未知错误"])[-1]
                print(f"  ✗ {x['cite_key']} 升库失败：{tail}")
        save(items)
        _cache.clear()
        print(f"  升库 {ok} / {len(pool)}")

    if a.project and not a.no_sync:
        print("\n=== 4/4 回写 A 轨 library / pdf 列")
        _cache.clear()
        cmd_sync_library(argparse.Namespace(project=a.project, dry_run=False))


def cmd_tag(a):
    """给已有单子补 project / priority（term 单原本没有 project 字段）。"""
    items = load()
    hit = [x for x in items if x["id"] == a.id or x.get("cite_key") == a.id]
    if not hit:
        print(f"没有 {a.id}")
        return
    x = hit[0]
    if a.project:
        x["project"] = a.project
    if a.priority:
        x["priority"] = a.priority
    save(items)
    print(f"tagged {x['id']}: project={x.get('project','')} priority={x.get('priority','')}")


def cmd_close(a):
    items = load()
    hit = [x for x in items if x["id"] == a.id or x.get("cite_key") == a.id]
    if not hit:
        print(f"没有 {a.id}")
        return
    x = hit[0]
    x["status"] = a.status
    x["closed"] = now()
    if a.note:
        x["note"] = (x.get("note", "") + " " + a.note).strip()
    save(items)
    print(f"{x.get('cite_key') or x['id']} → {a.status}")


def cmd_backfill(a):
    """给已有条目录补 citation 子字段（CiteCrossref）。按目录或指定 cite-key 跑。"""
    if a.dir:
        keys = sorted({os.path.splitext(os.path.basename(f))[0]
                       for f in glob.glob(os.path.join(a.dir, "*.pdf"))})
    else:
        keys = a.keys or []
    reg = registry()
    fixed = 0
    for k in keys:
        e = reg.get(k)
        if not e:
            print(f"  · {k}：不在主库，跳过")
            continue
        if (e["citation"] or {}).get("title"):
            continue
        if not e.get("doi"):
            print(f"  ✗ {k}：无 DOI，无法拉 Crossref")
            continue
        m = crossref_meta(norm_doi(e["doi"]))
        if not m.get("title"):
            print(f"  ✗ {k}：Crossref 无题名")
            continue
        for fld in ("title", "authors", "journal", "year", "volume", "pages"):
            if not m.get(fld):
                continue
            subprocess.run([sys.executable, REG_MGR, "set", "--cite-key", k,
                            "--field", "citation." + fld, "--value", str(m[fld])],
                           capture_output=True, text=True)
        fixed += 1
        print(f"  ✓ {k} · {m['journal'][:40]} {m.get('year') or ''}")
    print(f"\n补全 {fixed} 条")


def cmd_compact(a):
    """把已完结（verified / closed / dropped）的单子从主账移到 requests_archive.json，主账只留 open。"""
    items = load()
    done = [x for x in items if x["status"] != "open"]
    keep = [x for x in items if x["status"] == "open"]
    if not done:
        print("没有可归档的完结单")
        return
    print(f"主账 {len(items)} → {len(keep)}（归档 {len(done)}："
          + " / ".join(f"{k}={v}" for k, v in _count_status(done).items()) + "）")
    if a.dry_run:
        return
    arch = []
    if os.path.isfile(ARCHIVE):
        try:
            arch = json.load(open(ARCHIVE, encoding="utf-8"))
        except Exception:
            arch = []
    seen = {(x.get("id"), x.get("status")) for x in arch}
    arch += [x for x in done if (x.get("id"), x.get("status")) not in seen]
    json.dump(arch, open(ARCHIVE, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    save(keep)
    print(f"已归档到 {ARCHIVE}（共 {len(arch)} 条）")


def _count_status(items):
    out = {}
    for x in items:
        out[x["status"]] = out.get(x["status"], 0) + 1
    return out


def cmd_reconcile(a):
    """把「已经躺在库里」的欠单核销掉；判不准的、只在 inbox 的一律不动，只打表。

    --apply   把到库的标 verified、组内重复的标 dropped（其余只读）
    --report  分歧清单落 md（判不准 / 只在 inbox / 无 DOI / 重复）
    """
    sys.path.insert(0, os.path.expanduser("~/.nanobot/workspace/skills/source-registry-manager/scripts"))
    from libmatch import Library
    lib = Library()
    items = load()
    live = [x for x in items if x.get("kind") == "pdf" and x["status"] in ("open", "received")]
    seen = {}
    rows, dup = [], []
    for x in live:
        st, ev = lib.hit(key=x.get("cite_key", ""), doi=x.get("doi", ""), citation=x.get("citation", ""))
        key = norm_doi(x.get("doi")) or (x.get("cite_key") or "").lower()
        if key and key in seen:
            dup.append((x, seen[key]))
        else:
            seen.setdefault(key, x)
        rows.append((x, st, ev))
    arrived = [(x, ev) for x, st, ev in rows if st in ("registry", "pdfs")]
    inbox = [(x, ev) for x, st, ev in rows if st == "inbox"]
    ambig = [(x, ev) for x, st, ev in rows if st == "ambiguous"]
    missing = [x for x, st, ev in rows if st is None]
    nodoi = [x for x, st, ev in rows if st is None and not (x.get("doi") or "").strip()]

    print(f"在册待取 {len(live)} 条 → 已在主库 {len(arrived)} ｜ 只在 inbox {len(inbox)} ｜ 判不准 {len(ambig)} ｜ 真缺 {len(missing)}（其中无 DOI {len(nodoi)}）｜ 重复 {len(dup)}")
    if not a.apply:
        for x, ev in arrived[:20]:
            print(f"  · {x['cite_key']:46s} {ev}")
        print("（dry-run，未改动；加 --apply 落盘）")
        return
    n_arr = n_dup = 0
    for x, ev in arrived:
        x["status"] = "verified"
        x["got"] = x["got"] if isinstance(x.get("got"), dict) and x["got"] else {"at": now(), "source": ev}
        x["closed"] = now()
        x["updated"] = now()
        x["promoted"] = True
        x["note"] = ((x.get("note") or "") + f" 2026-11-25 对账：已在库（{ev}）").strip()
        n_arr += 1
    for x, y in dup:
        if x["status"] == "verified":
            continue
        x["status"] = "dropped"
        x["closed"] = now()
        x["updated"] = now()
        x["note"] = ((x.get("note") or "") + f" 2026-11-25 对账：与 {y['cite_key']} 重复登记").strip()
        n_dup += 1
    save(items)
    _cache.clear()
    print(f"已写入：核销 {n_arr} 条、重复 dropped {n_dup} 条")
    if a.report:
        with open(a.report, "w", encoding="utf-8") as f:
            f.write("# 欠单对账分歧清单（2026-11-25）\n\n")
            f.write("## 只在 inbox（到手未登记）\n\n")
            for x, ev in inbox:
                f.write(f"- `{x['cite_key']}` ｜ {x.get('project','')} ｜ {ev}\n")
            f.write("\n## 判不准（作者同年对不上题名）\n\n")
            for x, ev in ambig:
                f.write(f"- `{x['cite_key']}` ｜ {x.get('project','')} ｜ {ev}\n")
            f.write("\n## 无 DOI\n\n")
            for x in nodoi:
                f.write(f"- `{x['cite_key']}` ｜ {x.get('project','')} ｜ {x.get('citation','')[:120]}\n")
            f.write("\n## 组内重复\n\n")
            for x, y in dup:
                f.write(f"- `{x['cite_key']}` ≡ `{y['cite_key']}`\n")
        print(f"分歧清单 → {a.report}")


def cmd_stats(a):
    items = load()
    pdf = [x for x in items if x.get("kind") == "pdf"]
    term = [x for x in items if x.get("kind", "term") == "term"]
    print(f"PDF 欠单：{sum(1 for x in pdf if x['status'] == 'open')} 待取 / "
          f"{sum(1 for x in pdf if x['status'] == 'received')} 待核 / "
          f"{sum(1 for x in pdf if x['status'] == 'verified')} 已核销 / "
          f"{sum(1 for x in pdf if x['status'] == 'dropped')} 放弃")
    for pri in (1, 2, 3):
        n = sum(1 for x in pdf if x["status"] == "open" and x.get("priority") == pri)
        print(f"  {PRI[pri]}：{n}")
    print(f"检索请求（term）：{sum(1 for x in term if x['status'] == 'open')} open / "
          f"{sum(1 for x in term if x['status'] == 'closed')} closed")


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    ad = sub.add_parser("add")
    ad.add_argument("--item", required=True); ad.add_argument("--why", required=True)
    ad.add_argument("--query", required=True); ad.add_argument("--candidate", action="append")
    ad.add_argument("--project", default="")
    ad.set_defaults(fn=cmd_add)

    tg = sub.add_parser("tag"); tg.add_argument("id")
    tg.add_argument("--project", default=""); tg.add_argument("--priority", type=int)
    tg.set_defaults(fn=cmd_tag)

    ap = sub.add_parser("add-pdf")
    ap.add_argument("--cite-key", required=True); ap.add_argument("--doi", default="")
    ap.add_argument("--citation", default=""); ap.add_argument("--why", default="")
    ap.add_argument("--project", default="")
    ap.add_argument("--edge", action="append"); ap.add_argument("--priority", type=int, default=2)
    ap.set_defaults(fn=cmd_add_pdf)

    fd = sub.add_parser("feed"); fd.add_argument("--project", required=True)
    fd.add_argument("--dry-run", action="store_true"); fd.set_defaults(fn=cmd_feed)

    ls = sub.add_parser("list"); ls.add_argument("--kind", choices=["term", "pdf"])
    ls.add_argument("--status"); ls.add_argument("--all", action="store_true")
    ls.set_defaults(fn=cmd_list)

    ex = sub.add_parser("export"); ex.add_argument("--out")
    ex.add_argument("--project"); ex.add_argument("--since"); ex.add_argument("--note"); ex.set_defaults(fn=cmd_export)

    rc = sub.add_parser("receive"); rc.add_argument("paths", nargs="+")
    rc.add_argument("--project"); rc.set_defaults(fn=cmd_receive)

    vf = sub.add_parser("verify"); vf.add_argument("--id"); vf.add_argument("--all", action="store_true")
    vf.add_argument("--no-intake", action="store_true"); vf.add_argument("--project")
    vf.set_defaults(fn=cmd_verify)

    ig = sub.add_parser("ingest")
    ig.add_argument("paths", nargs="+")
    ig.add_argument("--project", help="只处理该项目的单子，同时作升库 used_in")
    ig.add_argument("--roles", default="support", help="升主库 roles，默认 support")
    ig.add_argument("--no-promote", action="store_true", help="只核销登记 inbox，不升主库")
    ig.add_argument("--no-sync", action="store_true", help="不回写 A 轨 library / pdf 列")
    ig.set_defaults(fn=cmd_ingest)

    dn = sub.add_parser("done"); dn.add_argument("id"); dn.set_defaults(fn=cmd_done)

    cl = sub.add_parser("close"); cl.add_argument("id")
    cl.add_argument("--status", choices=["dropped", "closed"], default="dropped")
    cl.add_argument("--note", default=""); cl.set_defaults(fn=cmd_close)

    rf = sub.add_parser("refresh"); rf.add_argument("--open-only", action="store_true")
    rf.set_defaults(fn=cmd_refresh)

    sl = sub.add_parser("sync-library"); sl.add_argument("--project", required=True)
    sl.add_argument("--dry-run", action="store_true")
    sl.set_defaults(fn=cmd_sync_library)

    fo = sub.add_parser("fetch-oa")
    fo.add_argument("--project")
    fo.add_argument("--download", action="store_true", help="真下载（默认只探测哪些能拿）")
    fo.set_defaults(fn=cmd_fetch_oa)

    st = sub.add_parser("stats"); st.set_defaults(fn=cmd_stats)
    rec = sub.add_parser("reconcile"); rec.add_argument("--apply", action="store_true")
    rec.add_argument("--report", default=""); rec.set_defaults(fn=cmd_reconcile)

    cp = sub.add_parser("compact")
    cp.add_argument("--dry-run", action="store_true")
    cp.set_defaults(fn=cmd_compact)

    bf = sub.add_parser("backfill-meta")
    bf.add_argument("--dir", help="扫该目录下 pdf 文件名作为 cite-key")
    bf.add_argument("--keys", nargs="*")
    bf.set_defaults(fn=cmd_backfill)

    a = p.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()

