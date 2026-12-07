#!/usr/bin/env python3
"""跨 vault 复用判读：同一 version id 的题序一致，同一对版本的逐格判读可以直接搬。

典型用法：新项目里多数量表版本与老项目重合，已判过的边不必重判。

  python3 bg/seed_judgments.py --from <旧项目>/measurement/bundle-wiki \
                              --to   <新项目>/measurement/bundle-wiki
"""
from __future__ import annotations

import argparse
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import judgments as JB  # noqa: E402
from render import read_card  # noqa: E402


def node_ids(vault: pathlib.Path) -> set[str]:
    out = set()
    for p in sorted((vault / "nodes").glob("*.md")):
        fm = read_card(p)
        if fm.get("id"):
            out.add(fm["id"])
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--to", dest="dst", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    src, dst = pathlib.Path(args.src).expanduser(), pathlib.Path(args.dst).expanduser()
    have = JB.load(dst)
    ids = node_ids(dst)
    added = skipped = 0
    for k, v in JB.load(src).items():
        a, b, i, j = k
        if k in have or (b, a, i, j) in have:
            skipped += 1
            continue
        if a not in ids or b not in ids:
            skipped += 1
            continue
        have[k] = dict(v)
        added += 1
    print(f"可复用 {added} 格｜跳过 {skipped}（已判或版本不在本 vault）")
    if not args.dry_run and added:
        p = JB.save(dst, have)
        print(f"[saved] {p} → 共 {len(have)} 格")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
