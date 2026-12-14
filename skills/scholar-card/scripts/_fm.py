"""极简 YAML frontmatter 解析，仅支持 key: value 平铺。零第三方依赖。"""
import re
from pathlib import Path

_FM = re.compile(r"^---\s*\n(.*?)\n---\s*\n?(.*)$", re.S)


def parse(path):
    text = Path(path).read_text(encoding="utf-8")
    m = _FM.match(text)
    if not m:
        return {}, text
    fm = {}
    for line in m.group(1).splitlines():
        s = line.strip()
        if not s or s.startswith("#") or ":" not in s:
            continue
        k, v = s.split(":", 1)
        v = v.split("  #", 1)[0].strip().strip('"').strip("'")
        fm[k.strip()] = v
    return fm, m.group(2)


def section(body, title):
    """取 `## title` 到下一个同级标题之间的文本。标题可带编号（`## 1 位置`）。

    找不到返回空串。
    """
    out, hit = [], False
    for line in body.splitlines():
        if line.startswith("## "):
            if hit:
                break
            hit = _heading(line) == title
            continue
        if hit:
            out.append(line)
    return "\n".join(out)


def _heading(line):
    """`## 1 位置` -> `位置`；不是二级标题返回 None。"""
    m = re.match(r"^##\s+(?:\d+[\.、]?\s*)?(.+?)\s*$", line)
    return m.group(1) if m else None


def has_section(body, title):
    return any(_heading(l) == title for l in body.splitlines() if l.startswith("## "))
