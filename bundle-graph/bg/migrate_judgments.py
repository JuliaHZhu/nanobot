#!/usr/bin/env python3
"""一次性迁移：vault/judge/*.csv → vault/judgments.csv（判读库）。

判读库成为唯一存储后，judge/*.csv 降级为可重算的视图。

  python3 migrate_judgments.py --vault <vault>
"""
from __future__ import annotations

import argparse
import csv
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import judgments as JB  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", required=True)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    vault = pathlib.Path(args.vault).expanduser()
    rows = JB.load(vault)
    before = len(rows)

    files = sorted((vault / "judge").glob("*.csv"))
    conflicts = 0
    for p in files:
        with p.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                v = (r.get("verdict") or "").strip().lower()
                if v not in JB.VERDICTS:
                    continue
                a, b, i, j = r.get("a"), r.get("b"), r.get("i"), r.get("j")
                if not (a and b and i and j):
                    continue
                old = rows.get((a, b, int(i), int(j)))
                if old and (old.get("verdict") or "") != v:
                    conflicts += 1
                # 方向无关：反向键已有判读就以库里的为准，不再新增一行
                if (b, a, int(j), int(i)) in rows:
                    continue
                JB.put(rows, a, b, i, j, v, r.get("note") or "", r.get("pred") or "")

    added = len(rows) - before
    print(f"工作表 {len(files)} 张 → 库 {before} 条 + {added} = {len(rows)} 条")
    if conflicts:
        print(f"重复键不同 verdict：{conflicts} 处（以本次读到的为准）")
    if args.dry_run:
        print("dry-run，未写入")
        return 0
    p = JB.save(vault, rows)
    print(f"[saved] {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
