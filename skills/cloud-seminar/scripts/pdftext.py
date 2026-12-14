#!/usr/bin/env python3
"""按页抽 PDF 文本，给云组会讲义核对页码用。

用法：
  python pdftext.py <file.pdf>                 # 全部页
  python pdftext.py <file.pdf> --pages 1-3,7   # 指定页
  python pdftext.py <file.pdf> --grep "absorptive capacity"
抽不到文字（扫描件）时会明说，别把扫描件当原文引。
"""
import argparse
import re
import subprocess
import sys


def load(path):
    """三条路：PyMuPDF → pdfplumber → 系统 pdftotext。每条失败都留下原因，不把文件不存在说成缺库。"""
    errs = []
    fitz = None
    for name in ("pymupdf", "fitz"):
        try:
            fitz = __import__(name)
            break
        except ImportError:
            continue
    if fitz is not None:
        try:
            doc = fitz.open(path)
            return [(i + 1, p.get_text("text")) for i, p in enumerate(doc)]
        except Exception as e:
            errs.append(f"PyMuPDF: {e}")
    try:
        import pdfplumber
    except ImportError:
        pdfplumber = None
    if pdfplumber is not None:
        try:
            with pdfplumber.open(path) as pdf:
                return [(i + 1, p.extract_text() or "") for i, p in enumerate(pdf.pages)]
        except Exception as e:
            errs.append(f"pdfplumber: {e}")
    try:
        txt = subprocess.run(["pdftotext", "-layout", str(path), "-"],
                             capture_output=True, check=True).stdout.decode("utf-8", "replace")
        return list(enumerate(txt.split("\f"), start=1))
    except Exception as e:
        errs.append(f"pdftotext: {e}")
    sys.exit("抽不出文本：" + "；".join(errs))


def pick(pages, spec):
    want = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            want.update(range(int(a), int(b) + 1))
        else:
            want.add(int(part))
    return [(n, t) for n, t in pages if n in want]


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("--pages", default="")
    ap.add_argument("--grep", default="")
    ap.add_argument("--width", type=int, default=120)
    a = ap.parse_args()

    pages = load(a.pdf)
    if a.pages:
        pages = pick(pages, a.pages)
    empty = [n for n, t in pages if len(t.strip()) < 20]
    print(f"# {a.pdf}  共 {len(pages)} 页（抽到文字 {len(pages) - len(empty)} 页）")
    if empty and len(empty) == len(pages):
        print("! 整份都抽不出文字，多半是扫描件。请人换一份带文字层的 PDF。")
        return 1
    for n, t in pages:
        body = re.sub(r"\n{2,}", "\n", t).strip()
        if a.grep:
            lines = [l for l in body.splitlines() if a.grep.lower() in l.lower()]
            if not lines:
                continue
            body = "\n".join(lines)
        lines = [l[: a.width] for l in body.splitlines() if l.strip()]
        print(f"\n===== p.{n} =====")
        print("\n".join(lines) if lines else "（本页无文字）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
