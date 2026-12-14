#!/usr/bin/env python3
"""云组会讲义 ref_list 对账：把「已到库」的条目从待取单据里摘出来，并把 ref_list.md 的状态列改正。

判定走 libmatch.Library（registry → sources/pdfs → inbox 三层 + ambiguous 中间档）：
  ref_list.md  唯一状态源：状态列 库外 → 库内（只改这一档）

rerun 安全：状态行原地替换，不叠加。

  refsync.py --all
  refsync.py --slug bricolage
  refsync.py --all --apply
  refsync.py --all --detail /tmp/refsync_detail.tsv
"""
import argparse
import glob
import os
import re
import sys

SK = str(pathlib.Path(__file__).resolve().parents[2])
sys.path.insert(0, os.path.join(SK, "source-registry-manager/scripts"))
from libmatch import Library, DOI_RE, strip_title  # noqa: E402

def _bee_kb():
    """库根（重建后由 BEE_KNOWLEDGE 指定；默认占位，库未建时报 file not found 是正常）"""
    import os as _os, pathlib as _pl
    return _pl.Path(_os.environ.get("BEE_KNOWLEDGE") or (_pl.Path.home()/".nanobot/library"))


SEM = str(_bee_kb() / "personal-experience/that-julia-cares/seminars")
TODAY = "2026-11-25"
STOP_HEAD = re.compile(r"已升主库|已到库|已在库|采购优先级|到手未登记|不再取")
BULLET = re.compile(r"^\s*(?:[-*]\s+|\d+\.\s+)")
HEAD = re.compile(r"^(#{2,4})\s+(.*)$")
MARK = re.compile(r"^\s*(?:\[[A-Z0-9/& ]{1,8}\]\s*)+")
ARRIVED = ("registry", "pdfs")


def body_of(line):
    b = MARK.sub("", BULLET.sub("", line)).strip()
    return b.lstrip("*").strip()


def is_item(line):
    if not BULLET.match(line):
        return False
    b = body_of(line)
    if len(b) < 12 or b.startswith(("（", "(", "本单", "注：", "按 ", "已", "|", "｜")):
        return False
    head = re.sub(r"\s*DOI[:：]?\s*10\.\S+.*$", "", b)
    if re.match(r"^[A-ZÀ-Ž`][^()]{1,240}\(\d{4}[a-z]?(?:,[^()]*)?\)", head):
        return True
    if re.match(r"^`?[a-z][a-z\-]{1,20}\d{4}[a-z0-9\-]*`?", b.split("｜")[0].split()[0]):
        return True
    return False


def key_of(line):
    b = body_of(line)
    m = re.match(r"^`([^`]+)`", b) or re.match(r"^\*\*([a-z][a-z\-]*\d{4}[a-z0-9\-]*)\*\*", b)
    if m:
        return m.group(1)
    m = re.match(r"^([a-z][a-z\-]{1,20}\d{4}[a-z0-9\-]*)\b", b)
    if m:
        return m.group(1)
    if "｜" in b or "|" in b:
        left = re.split(r"[｜|]", b)[0].strip().strip("`")
        if re.fullmatch(r"[a-z][a-z\-]{1,20}\d{4}[a-z0-9\-]*", left):
            return left
    return ""


def doi_of(line):
    m = DOI_RE.search(line)
    return m.group(0).rstrip(".,;)") if m else ""


def norm_state(s):
    return re.sub(r"[*_\s]", "", s)


def process_full(path, lib, apply, log):
    slug = os.path.basename(os.path.dirname(path))
    lines = open(path, encoding="utf-8").read().split("\n")
    out, flipped, wrong = [], [], []
    for ln in lines:
        m = re.match(r"^\s*[-*]\s*\[(P\d)\]\s*([^｜|]+?)\s*[｜|](.*)$", ln.strip())
        if not m:
            out.append(ln)
            continue
        parts = re.split(r"[｜|]", m.group(3))
        state = norm_state(parts[-1])
        k = m.group(2).strip().strip("`")
        st, ev = lib.hit(key=k, doi=doi_of(ln), title=strip_title(parts[0]))
        if state.startswith("库外") and st in ARRIVED:
            parts[-1] = f" 库内（{TODAY} 对账：{ev}）"
            out.append(f"- [{m.group(1)}] {m.group(2).strip()} ｜" + "｜".join(parts))
            flipped.append((k, ev))
            log.append((slug, "ref_list", "库外→库内", k, st, ev, ""))
        elif state.startswith("库外") and st in ("inbox", "ambiguous"):
            log.append((slug, "ref_list", "留库外待核", k, st, ev, ""))
            out.append(ln)
        elif state.startswith("库内") and not st:
            wrong.append((k, strip_title(parts[0])[:70]))
            log.append((slug, "ref_list", "标库内但查无", k, "none", "", strip_title(parts[0])[:70]))
            out.append(ln)
        elif state.startswith("库内") and st in ("inbox", "ambiguous"):
            wrong.append((k, f"{strip_title(parts[0])[:60]}（{st}: {ev}）"))
            log.append((slug, "ref_list", "标库内但只是 inbox/判不准", k, st, ev, ""))
            out.append(ln)
        else:
            out.append(ln)
    if apply and flipped:
        open(path, "w", encoding="utf-8").write("\n".join(out))
    return flipped, wrong


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", action="append")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--detail", default="")
    a = ap.parse_args()
    lib = Library()
    slugs = a.slug or []
    if a.all or not slugs:
        slugs = sorted(os.path.basename(p) for p in glob.glob(os.path.join(SEM, "*")) if os.path.isdir(p))
    log, problems, tot_flip = [], [], 0
    for s in slugs:
        d = os.path.join(SEM, s)
        full = os.path.join(d, "ref_list.md")
        fl, wrong = process_full(full, lib, a.apply, log) if os.path.isfile(full) else ([], [])
        problems += [(s, k, t) for k, t in wrong]
        if fl:
            print(f"{s:34s} 库外→库内 {len(fl):3d}")
        tot_flip += len(fl)
    print(f"\n合计：ref_list.md 库外→库内 {tot_flip} 条 ｜ "
          f"全量清单报错 {len(problems)} 条 ｜ {'已写入' if a.apply else 'dry-run，未写'}")
    if a.detail:
        with open(a.detail, "w", encoding="utf-8") as f:
            f.write("slug\tfile\taction\tkey\tstate\tevidence\titem\n")
            for row in log:
                f.write("\t".join(str(x) for x in row) + "\n")
        print(f"逐条明细 → {a.detail}（{len(log)} 行）")


if __name__ == "__main__":
    main()