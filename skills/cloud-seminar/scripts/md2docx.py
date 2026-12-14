#!/usr/bin/env python3
"""极简 markdown -> docx（不依赖 pandoc）。

支持：# / ## / ### 标题、段落、- 与 1. 列表、| 表格、**粗体**、*斜体*。
排版：Times New Roman（中文宋体），正文 10.5 pt，1.5 倍行距，表格黑白三线。
"""
import re
import sys
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt


def set_font(run, size=10.5, bold=False, italic=False):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), "宋体")


def add_runs(par, text, size=10.5):
    for tok in re.split(r"(\*\*.+?\*\*|\*.+?\*)", text):
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            set_font(par.add_run(tok[2:-2]), size, bold=True)
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            set_font(par.add_run(tok[1:-1]), size, italic=True)
        else:
            set_font(par.add_run(tok), size)


def bottom_border(cell, sz=6):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement("w:tcBorders")
    for edge in ("top", "bottom"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(12 if edge == "top" else sz))
        el.set(qn("w:color"), "000000")
        borders.append(el)
    for edge in ("left", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tcPr.append(borders)


def convert(md_path, docx_path):
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    st.paragraph_format.line_spacing = 1.5
    st.paragraph_format.space_after = Pt(6)

    lines = open(md_path, encoding="utf-8").read().split("\n")
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        if not ln.strip():
            i += 1
            continue
        if ln.startswith("|") and ln.count("|") >= 3:
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append(lines[i])
                i += 1
            rows = [[c.strip() for c in r.strip().strip("|").split("|")] for r in block]
            rows = [r for r in rows if not re.fullmatch(r"[\s\-:|]+", "".join(r))]
            if not rows:
                continue
            ncol = max(len(r) for r in rows)
            table = doc.add_table(rows=0, cols=ncol)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            for ri, r in enumerate(rows):
                cells = table.add_row().cells
                for ci in range(ncol):
                    txt = r[ci] if ci < len(r) else ""
                    par = cells[ci].paragraphs[0]
                    par.paragraph_format.line_spacing = 1.0
                    par.paragraph_format.space_after = Pt(2)
                    add_runs(par, txt, size=9)
                    for run in par.runs:
                        run.bold = run.bold or (ri == 0)
                    bottom_border(cells[ci], sz=12 if ri == 0 else 0)
            doc.add_paragraph()
            continue
        if ln.startswith("#"):
            m = re.match(r"(#+)\s*(.*)", ln)
            level, text = len(m.group(1)), m.group(2).strip()
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14 if level <= 2 else 10)
            p.paragraph_format.space_after = Pt(6)
            if level == 1:
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                add_runs(p, text, size=14)
            elif level == 2:
                add_runs(p, text, size=13)
            elif level == 3:
                add_runs(p, text, size=11.5)
            else:
                add_runs(p, text, size=10.5)
            i += 1
            continue
        if ln.startswith("> "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(18)
            add_runs(p, ln[2:], size=9.5)
            i += 1
            continue
        if re.match(r"^\d+\.\s", ln) or ln.startswith("- "):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Pt(18)
            p.paragraph_format.first_line_indent = Pt(-9)
            add_runs(p, ln)
            i += 1
            continue
        p = doc.add_paragraph()
        add_runs(p, ln)
        i += 1

    doc.save(docx_path)
    return docx_path


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: md2docx.py <in.md> <out.docx>")
    print("wrote", convert(sys.argv[1], sys.argv[2]))
