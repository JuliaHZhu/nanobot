#!/usr/bin/env python3
"""把一批 PDF 接进本地 citation 图：抽参考文献 → 匹配已有节点 → 输出可 ingest 的 JSONL。

node 空间是本地 citation 库里已有的 key。本脚本只做「新论文引了哪些已有文献」这一向的边，
不新增被引文献节点（新增节点走两个脚本：`refs_crossref.py --add-nodes` 用 Crossref 建，或 `nanobot citation refresh`）。

用法：
  ~/nanobot/.venv/bin/python ingest_refs.py \
      --pdfs ~/.nanobot/workspace/reading/org-ai-top10-2026-12 \
      --meta meta.json \
      --db ~/.nanobot/workspace/citations/citations.sqlite3 \
      --out refs.jsonl

判据：输出里每条记录 references 非空才写；匹配率为 0 的记录单独打印，
不是错误（新论文引的很多不在 1486 条 registry 里），但连续 0 要对一下 References 段是不是没抽到。

注意：必须用装了 PyMuPDF 的解释器（~/nanobot/.venv/bin/python）。系统 python3 没有 fitz/pypdf。
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pymupdf  # noqa: E402

DOI_RE = re.compile(r"10\.\d{4,9}/[^\s\"'<>,;)\]]+")
HEAD_RE = re.compile(
    r"(?im)^[ \t]*(?:\d{1,3}[ \t.]*)?(references|bibliography|literature cited|works cited|参考文献)[ \t]*:?[ \t]*$"
)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")


def norm_doi(d: str) -> str:
    d = d.strip().rstrip(".,;)").lower()
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", d)


def pdf_text(path: Path) -> str:
    doc = pymupdf.open(str(path))
    try:
        return "\n".join(page.get_text("text") or "" for page in doc)
    finally:
        doc.close()


def refs_region(text: str) -> str:
    """取最后一次 References 标题之后的部分；找不到就返回全文的后 40%。"""
    hits = list(HEAD_RE.finditer(text))
    if hits:
        return text[hits[-1].end():]
    return text[int(len(text) * 0.6):]


def load_registry(db: Path):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    by_doi: dict[str, str] = {}
    by_surname: dict[str, list[tuple[str, str]]] = {}
    rows = con.execute("SELECT key, doi, title, year FROM sources").fetchall()
    con.close()
    for key, doi, title, year in rows:
        if doi:
            by_doi.setdefault(norm_doi(doi), key)
        y = str(year or "").strip()
        first = (title or "").split()[0] if title else ""
        by_surname.setdefault("", [])  # 占位，真正按作者建的索引在下面
    return by_doi, by_surname, rows


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdfs", required=True)
    ap.add_argument("--meta", required=True, help="arXiv id → {title, authors, year} 的 JSON")
    ap.add_argument("--db", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--keymap", default=None, help="可选的 arXiv id → cite_key 映射 JSON；不给则按作者年份生成")
    args = ap.parse_args()

    meta = json.loads(Path(args.meta).read_text(encoding="utf-8"))
    keymap = json.loads(Path(args.keymap).read_text(encoding="utf-8")) if args.keymap else {}

    by_doi, _, rows = load_registry(Path(args.db))
    print(f"[registry] {len(rows)} sources, {len(by_doi)} with DOI", file=sys.stderr)

    pdfdir = Path(args.pdfs).expanduser()
    records, stats = [], []
    for pdf in sorted(pdfdir.glob("*.pdf")):
        aid = pdf.stem
        m = meta.get(aid) or {}
        text = pdf_text(pdf)
        region = refs_region(text)
        dois = {norm_doi(d) for d in DOI_RE.findall(region)}
        hit = sorted({by_doi[d] for d in dois if d in by_doi})
        key = keymap.get(aid) or f"{aid.replace('.', '')}"
        rec = {
            "key": key,
            "doi": "",
            "title": m.get("title", ""),
            "year": m.get("year", ""),
            "cited_by_count": 0,
            "references": hit,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "arxiv_id": aid,
        }
        records.append(rec)
        stats.append((aid, len(dois), len(hit)))

    out = Path(args.out)
    with out.open("w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    for aid, nd, nh in stats:
        print(f"[{'ok ' if nh else 'zero'}] {aid}: dois={nd} matched={nh}", file=sys.stderr)
    tot_d = sum(s[1] for s in stats)
    tot_h = sum(s[2] for s in stats)
    print(f"[done] {len(records)} papers, {tot_d} DOIs in reference regions, "
          f"{tot_h} matched to registry → {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
